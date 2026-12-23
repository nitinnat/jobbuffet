import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import wave
from array import array
from io import BytesIO
from pathlib import Path
from threading import Lock, Thread
from time import monotonic, sleep
from urllib.parse import urlsplit
from urllib.request import urlopen

import db
import importer
import paths
import store

route = re.compile(r'/voice/(settings|download|remove)')
transcribe_path = '/voice/transcribe'
config = json.loads(paths.config('voice.json').read_text())
folder = Path('models')
kinds = {'audio/webm': '.webm', 'audio/ogg': '.ogg', 'audio/wav': '.wav', 'audio/x-wav': '.wav', 'audio/wave': '.wav', 'audio/mp4': '.m4a'}
rate = 16000
hotkey = re.compile(r'(?:(?:Ctrl|Alt|Shift|Meta)\+){0,3}[A-Za-z0-9 ]{1,9}|')
engine = dict(model=None, run=None, used=0.0, watcher=None)
engine_lock = Lock()
download = dict(model=None, done=0, total=0, error=None, failed=None)


class Failed(Exception):
    pass


def settings():
    with store.lock:
        stored = importer.document('voice-settings', {})
    return {'enabled': True, 'model': config['default'], 'idleMinutes': config['idleMinutes'], **stored,
            'hotkeys': {**config['hotkeys'], **stored.get('hotkeys', {})}}


@store.locked
def save(item):
    current = importer.document('voice-settings', {})
    if 'enabled' in item and type(item['enabled']) is not bool:
        raise ValueError('enabled must be true or false')
    if 'model' in item and item['model'] not in config['models']:
        raise ValueError('model must be one of ' + ', '.join(config['models']))
    if 'idleMinutes' in item and item['idleMinutes'] is not None and not (type(item['idleMinutes']) is int and 0 <= item['idleMinutes'] <= 1440):
        raise ValueError('idleMinutes must be a whole number from 0 to 1440, or null for never')
    if 'hotkeys' in item and not (isinstance(item['hotkeys'], dict) and set(item['hotkeys']) <= set(config['hotkeys'])
                                  and all(isinstance(key, str) and hotkey.fullmatch(key) for key in item['hotkeys'].values())):
        raise ValueError('hotkeys must name dictate and command keys such as Alt+D')
    current.update({key: item[key] for key in ('enabled', 'model', 'idleMinutes', 'hotkeys') if key in item})
    db.put_document('voice-settings', current)
    print('[voice] settings saved', {key: value for key, value in current.items() if key != 'hotkeys'})


def files(model):
    return {role: folder / model / name for role, (name, _, _) in config['models'][model]['files'].items()}


def downloaded(model):
    return all(path.exists() for path in files(model).values())


def limit(model):
    return config['models'][model].get('seconds', config['seconds'])


def size(model):
    return sum(entry[1] for entry in config['models'][model]['files'].values())


def status():
    chosen = settings()
    model = chosen['model']
    state = ('downloading' if download['model'] == model else 'error' if download['error'] and download.get('failed') == model
             else 'loaded' if engine['model'] == model else 'ready' if downloaded(model) else 'missing')
    progress = 1.0 if state in ('ready', 'loaded') else download['done'] / download['total'] if state == 'downloading' and download['total'] else 0.0
    return dict(enabled=chosen['enabled'], model=model, state=state, wav=not shutil.which('ffmpeg'), progress=round(progress, 3),
                error=download['error'] if state == 'error' else None)


def public():
    return dict(settings(), models=[dict(id=key, name=entry['name'], about=entry['about'], credit=entry['credit'], bytes=size(key),
                                         seconds=limit(key), downloaded=downloaded(key)) for key, entry in config['models'].items()],
                status=status(), bytes=config['bytes'])


def start_download(model):
    with engine_lock:
        if download['model'] or downloaded(model):
            return
        download.update(model=model, done=0, total=size(model), error=None, failed=None)
    Thread(target=fetch, args=(model,), daemon=True, name='voice-download').start()


def fetch(model):
    entry = config['models'][model]
    print('[voice] downloading', model, size(model), 'bytes')
    try:
        (folder / model).mkdir(parents=True, exist_ok=True)
        (folder / '.gitignore').write_text('*\n')
        for path, (name, length, digest) in zip(files(model).values(), entry['files'].values()):
            if path.exists():
                download['done'] += length
                continue
            part, hashed = path.with_suffix(path.suffix + '.part'), hashlib.sha256()
            with urlopen(entry['base'] + name, timeout=60) as response, part.open('wb') as out:
                while chunk := response.read(1 << 20):
                    hashed.update(chunk)
                    out.write(chunk)
                    download['done'] += len(chunk)
            if hashed.hexdigest() != digest:
                part.unlink()
                raise Failed(f'{name} did not match its pinned checksum')
            part.replace(path)
        print('[voice] downloaded', model)
    except (OSError, Failed) as error:
        print('[voice] download failed', model, error)
        download.update(error=str(error), failed=model)
    finally:
        download['model'] = None


def remove(model):
    with engine_lock:
        if download['model'] == model:
            raise Failed('the model is downloading')
        if engine['model'] == model:
            unload()
        shutil.rmtree(folder / model, ignore_errors=True)
    print('[voice] removed', model)


def load(model):
    import sherpa_onnx
    found, kind = {role: str(path) for role, path in files(model).items()}, config['models'][model]['kind']
    if kind == 'whisper':
        recognizer = sherpa_onnx.OfflineRecognizer.from_whisper(found['encoder'], found['decoder'], found['tokens'],
                                                                num_threads=config['threads'], language='en')
    else:
        recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(found['encoder'], found['decoder'], found['joiner'], found['tokens'],
                                                                   num_threads=config['threads'], model_type='nemo_transducer')

    def run(samples):
        stream = recognizer.create_stream()
        stream.accept_waveform(rate, samples)
        recognizer.decode_stream(stream)
        return stream.result.text.strip()
    return run


def unload():
    print('[voice] unloaded', engine['model'])
    engine.update(model=None, run=None)


def expire():
    minutes = settings()['idleMinutes']
    with engine_lock:
        if engine['model'] and minutes is not None and monotonic() - engine['used'] > minutes * 60:
            unload()


def watch_idle():
    while True:
        sleep(5)
        expire()


def pcm(content):
    """The one format readable without ffmpeg: the 16 kHz mono 16-bit WAV that the page records when status() says wav."""
    try:
        with wave.open(BytesIO(content)) as audio:
            if (audio.getframerate(), audio.getnchannels(), audio.getsampwidth()) != (rate, 1, 2):
                raise Failed('ffmpeg is not installed, so only 16 kHz mono 16-bit WAV can be read')
            return array('f', (sample / 32768 for sample in array('h', audio.readframes(audio.getnframes()))))
    except (wave.Error, EOFError, ValueError):
        raise Failed('the recording could not be read') from None


def ffmpeg(content, kind, seconds):
    with tempfile.NamedTemporaryFile(suffix=kinds[kind], delete_on_close=False) as source:
        source.write(content)
        source.close()
        done = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-i', source.name, '-t', str(seconds + 1),
                               '-ac', '1', '-ar', str(rate), '-f', 'f32le', 'pipe:1'], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    if done.returncode or not done.stdout:
        raise Failed('the recording could not be read')
    samples = array('f')
    samples.frombytes(done.stdout[:len(done.stdout) // 4 * 4])
    return samples


def decode(content, kind, seconds):
    samples = ffmpeg(content, kind, seconds) if shutil.which('ffmpeg') else pcm(content)
    if len(samples) > seconds * rate:
        raise Failed(f'recordings are limited to {seconds} seconds')
    return samples


def transcribe(kind, content):
    chosen = settings()
    if not chosen['enabled']:
        return dict(error='off', reason='Voice is turned off in Settings.'), 409
    model = chosen['model']
    if not downloaded(model):
        start_download(model)
        return dict(error='no_model', reason='The speech model is downloading.', status=status()), 409
    started = monotonic()
    try:
        samples = decode(content, kind, limit(model))
    except Failed as error:
        return dict(error='audio', reason=str(error)), 422
    with engine_lock:
        if engine['model'] != model:
            engine.update(model=None, run=None)
            engine.update(run=load(model), model=model)
            print('[voice] loaded', model, f'{monotonic() - started:.1f}s')
            if not engine['watcher']:
                engine['watcher'] = Thread(target=watch_idle, daemon=True, name='voice-idle')
                engine['watcher'].start()
        text = engine['run'](samples)
        engine['used'] = monotonic()
        if chosen['idleMinutes'] == 0:
            unload()
    took = round((monotonic() - started) * 1000)
    print('[voice] transcribed', f'{len(samples) / rate:.1f}s of audio in {took}ms,', len(text), 'characters')
    return dict(text=text, ms=took), 200


def kind(header):
    found = (header or '').partition(';')[0].strip().lower()
    return found if found in kinds else None


def get(url):
    path = urlsplit(url).path
    if path == '/voice/settings':
        return public(), 200
    if path == '/voice/status':
        return status(), 200
    return None


def post(url, item):
    action = route.fullmatch(url)[1]
    if action == 'settings':
        try:
            save(item)
        except ValueError as error:
            return dict(error=str(error)), 422
        return public(), 200
    model = item.get('model', settings()['model'])
    if model not in config['models']:
        raise ValueError('unknown model')
    if action == 'download':
        start_download(model)
        return status(), 202
    try:
        remove(model)
    except Failed as error:
        return dict(error=str(error)), 409
    return public(), 200
