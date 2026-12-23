import hashlib
import io
import json
import os
import unittest
import wave
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread
from time import monotonic, sleep
from unittest import mock

import db
import demo
import test_prep
import voice


def clip(seconds, rate=16000):
    out = io.BytesIO()
    with wave.open(out, 'wb') as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes(b'\0\0' * int(seconds * rate))
    return out.getvalue()


class Voice(test_prep.Server):
    def setUp(self):
        super().setUp()
        self.loads = []
        self.enterContext(mock.patch.object(voice, 'load', self.fake_load))
        self.enterContext(mock.patch.dict(voice.engine, model=None, run=None, used=0.0))
        self.enterContext(mock.patch.dict(voice.download, model=None, done=0, total=0, error=None, failed=None))
        self.place('parakeet-v3')

    def fake_load(self, model):
        self.loads.append(model)
        return lambda samples: f'{model} heard {len(samples)} samples'

    def place(self, model):
        for path in voice.files(model).values():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'')

    def call(self, method, path, body=b'', **headers):
        Thread(target=self.httpd.handle_request, daemon=True).start()
        connection = HTTPConnection('127.0.0.1', self.httpd.server_port, timeout=10)
        connection.request(method, path, body, {'Host': 'localhost:8741', 'Origin': 'http://localhost:8741', **headers})
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response.status, json.loads(data) if response.getheader('Content-Type') == 'application/json' else None

    def say(self, audio, kind='audio/wav', **headers):
        return self.call('POST', '/voice/transcribe', audio, **{'Content-Type': kind, **headers})

    def configure(self, **item):
        return self.call('POST', '/voice/settings', json.dumps(item), **{'Content-Type': 'application/json'})


class Transcribe(Voice):
    def test_a_recording_is_decoded_to_16k_mono_and_transcribed_by_a_model_loaded_once(self):
        status, found = self.say(clip(1.5, rate=48000), 'audio/wav; codecs=1')
        self.assertEqual(status, 200)
        self.assertEqual(found['text'], 'parakeet-v3 heard 24000 samples')
        self.assertIsInstance(found['ms'], int)
        self.say(clip(0.5))
        self.assertEqual(self.loads, ['parakeet-v3'])
        self.assertEqual(self.call('GET', '/voice/status')[1],
                         dict(enabled=True, model='parakeet-v3', state='loaded', wav=False, progress=1.0, error=None))

    def test_without_ffmpeg_the_page_is_told_to_record_wav_and_only_that_is_read(self):
        self.enterContext(mock.patch.object(voice.shutil, 'which', lambda name: None))
        self.assertTrue(self.call('GET', '/voice/status')[1]['wav'])
        self.assertEqual(self.say(clip(0.5))[1]['text'], 'parakeet-v3 heard 8000 samples')
        for audio, reason in ((clip(0.5, rate=48000), 'ffmpeg is not installed, so only 16 kHz mono 16-bit WAV can be read'),
                              (b'not audio at all', 'the recording could not be read')):
            status, found = self.say(audio)
            self.assertEqual((status, found['reason']), (422, reason))

    def test_a_model_left_idle_is_unloaded_and_loaded_again_on_the_next_recording(self):
        self.say(clip(0.2))
        voice.engine['used'] = monotonic() - 6 * 60
        voice.expire()
        self.assertEqual(self.call('GET', '/voice/status')[1]['state'], 'ready')
        self.say(clip(0.2))
        self.assertEqual(self.loads, ['parakeet-v3', 'parakeet-v3'])

    def test_idle_unload_follows_the_setting(self):
        self.configure(idleMinutes=None)
        self.say(clip(0.2))
        voice.engine['used'] = monotonic() - 86400
        voice.expire()
        self.assertEqual(voice.engine['model'], 'parakeet-v3')
        self.configure(idleMinutes=0)
        self.say(clip(0.2))
        self.assertIsNone(voice.engine['model'])

    def test_first_use_starts_the_download_and_says_so(self):
        self.configure(model='whisper-base-en')
        with mock.patch.object(voice, 'start_download') as start:
            status, found = self.say(clip(0.2))
        self.assertEqual((status, found['error']), (409, 'no_model'))
        start.assert_called_once_with('whisper-base-en')
        self.assertEqual(self.loads, [])

    def test_turned_off_it_transcribes_nothing(self):
        self.configure(enabled=False)
        self.assertEqual(self.say(clip(0.2))[0], 409)
        self.assertEqual(self.loads, [])

    def test_unreadable_and_overlong_recordings_are_refused_with_the_reason(self):
        status, found = self.say(b'not audio at all', 'audio/webm')
        self.assertEqual((status, found['error']), (422, 'audio'))
        with mock.patch.dict(voice.config, seconds=1):
            status, found = self.say(clip(3))
        self.assertEqual((status, found['reason']), (422, 'recordings are limited to 1 seconds'))
        self.configure(model='whisper-base-en')
        self.place('whisper-base-en')
        status, found = self.say(clip(31))
        self.assertEqual((status, found['reason']), (422, 'recordings are limited to 30 seconds'))
        self.assertEqual(self.loads, [])

    def test_demo_mode_still_transcribes(self):
        with mock.patch.object(demo, 'active', return_value=True):
            self.assertEqual(self.say(clip(0.2))[0], 200)


class Security(Voice):
    def test_only_same_origin_requests_to_an_allowed_host_with_audio_are_taken(self):
        audio = clip(0.2)
        self.assertEqual(self.say(audio, Origin='http://evil.example')[0], 403)
        self.assertEqual(self.say(audio, Host='evil.example', Origin='http://evil.example')[0], 403)
        self.assertEqual(self.call('POST', '/voice/transcribe', audio, **{'Content-Type': 'audio/wav', 'Origin': ''})[0], 403)
        for kind in ('text/plain', 'application/json', 'video/webm', ''):
            self.assertEqual(self.say(audio, kind)[0], 415, kind)
        self.assertEqual(self.loads, [])

    def test_the_body_is_capped(self):
        with mock.patch.dict(voice.config, bytes=1000):
            self.assertEqual(self.say(clip(1))[0], 413)
        self.assertEqual(self.loads, [])

    def test_settings_posts_need_the_same_origin_and_json(self):
        self.assertEqual(self.call('POST', '/voice/settings', '{"enabled": false}', **{'Content-Type': 'application/json', 'Origin': 'http://evil.example'})[0], 403)
        self.assertEqual(self.call('POST', '/voice/download', '{}', **{'Content-Type': 'text/plain'})[0], 403)
        self.assertTrue(self.call('GET', '/voice/settings')[1]['enabled'])


class Settings(Voice):
    def test_settings_are_validated_saved_and_listed_with_each_models_size_and_credit(self):
        for item in (dict(enabled='yes'), dict(model='large'), dict(idleMinutes=-1), dict(idleMinutes=1.5),
                     dict(hotkeys=dict(dictate='Alt+<script>')), dict(hotkeys=dict(other='Alt+D'))):
            status, found = self.configure(**item)
            self.assertEqual(status, 422, item)
            self.assertIn('must', found['error'])
        status, found = self.configure(enabled=False, idleMinutes=10, hotkeys=dict(dictate='Ctrl+Shift+Space'))
        self.assertEqual(status, 200)
        self.assertEqual((found['enabled'], found['idleMinutes'], found['hotkeys']),
                         (False, 10, dict(dictate='Ctrl+Shift+Space', command='Alt+K')))
        self.assertEqual(db.document('voice-settings')['idleMinutes'], 10)
        models = {model['id']: model for model in found['models']}
        self.assertTrue(models['parakeet-v3']['downloaded'])
        self.assertFalse(models['whisper-base-en']['downloaded'])
        self.assertIn('CC-BY-4.0', models['parakeet-v3']['credit'])
        self.assertGreater(models['parakeet-v3']['bytes'], 600_000_000)
        self.assertEqual((models['parakeet-v3']['seconds'], models['whisper-base-en']['seconds']), (120, 30))

    def test_removing_a_model_unloads_it_and_deletes_its_files(self):
        self.say(clip(0.2))
        status, found = self.call('POST', '/voice/remove', '{}', **{'Content-Type': 'application/json'})
        self.assertEqual((status, found['status']['state']), (200, 'missing'))
        self.assertIsNone(voice.engine['model'])
        self.assertFalse(Path('models/parakeet-v3').exists())


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class Download(Voice):
    def setUp(self):
        super().setUp()
        self.content = dict(a=b'encoder bytes' * 1000, b=b'tokens')
        files = {role: [f'{role}.bin', len(body), hashlib.sha256(body).hexdigest()] for role, body in self.content.items()}
        self.enterContext(mock.patch.dict(voice.config['models'], tiny=dict(name='Tiny', about='', credit='', kind='whisper',
                                                                            base='https://example.com/tiny/', files=files)))
        self.urls = []

    def serve(self, url, timeout):
        self.urls.append(url)
        sleep(0.05)
        return Response(self.content[url.rsplit('/', 1)[1].split('.')[0]])

    def run_download(self):
        self.configure(model='tiny')
        status, found = self.call('POST', '/voice/download', '{}', **{'Content-Type': 'application/json'})
        self.assertEqual((status, found['state']), (202, 'downloading'))
        while voice.download['model']:
            sleep(0.02)
        return self.call('GET', '/voice/status')[1]

    def test_a_download_fetches_each_pinned_file_into_the_models_folder_and_checks_it(self):
        with mock.patch.object(voice, 'urlopen', self.serve):
            found = self.run_download()
        self.assertEqual((found['state'], found['progress']), ('ready', 1.0))
        self.assertEqual(self.urls, ['https://example.com/tiny/a.bin', 'https://example.com/tiny/b.bin'])
        self.assertEqual(Path('models/tiny/a.bin').read_bytes(), self.content['a'])
        self.assertEqual(Path('models/.gitignore').read_text(), '*\n')

    def test_a_file_that_does_not_match_its_checksum_is_discarded(self):
        self.content['b'] = b'tampered'
        with mock.patch.object(voice, 'urlopen', self.serve):
            found = self.run_download()
        self.assertEqual(found['state'], 'error')
        self.assertIn('checksum', found['error'])
        self.assertFalse(Path('models/tiny/b.bin').exists())
        self.assertFalse(Path('models/tiny/b.bin.part').exists())


@unittest.skipUnless(os.environ.get('VOICE_MODELS') and os.environ.get('VOICE_CLIP'), 'set VOICE_MODELS and VOICE_CLIP to run the real model')
class RealModel(unittest.TestCase):
    def test_parakeet_transcribes_a_spoken_clip(self):
        with mock.patch.object(voice, 'folder', Path(os.environ['VOICE_MODELS'])):
            run = voice.load('parakeet-v3')
        text = run(voice.decode(Path(os.environ['VOICE_CLIP']).read_bytes(), 'audio/wav', 120))
        self.assertEqual(text.lower().strip('.'), os.environ.get('VOICE_TEXT', 'open the pipeline tab').lower())


if __name__ == '__main__':
    unittest.main()
