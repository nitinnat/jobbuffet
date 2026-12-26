import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic

import anthropic

import db
import jev_client
import paths
import pipeline
import store

config = dict(timeout=60, search_timeout=240, retries=2, searches=5, resumes=3, max_tokens=(4000, 12000), codex_timeout=180, status_timeout=10, status_seconds=15,
              usage_days=30, jev_timeout=20, pause=900)
prices = json.loads(paths.config('llm-prices.json').read_text())
settings_path = Path('llm-settings.json')
# nothing leaves until the owner allows a provider, and the fallback is off until they add it
defaults = dict(enabled=False, webSearch=False, order=['anthropic'], allowed={}, profile='short',
                models=dict(anthropic='claude-haiku-5-5', codex='', jev='jev-latest'), keys={}, budget=1.0, calls=200,
                jevBudget=0.25, jevCalls=3000)
sign_in = 'codex login --device-auth' if paths.desktop else 'docker compose run --rm dashboard codex login --device-auth'
lock = store.lock
statuses = {401: 'The key was rejected.', 403: 'The key does not have access to this model.', 404: 'This model isn’t available. Choose another in Settings.',
            408: 'Timed out.', 429: 'Rate limited. Try again shortly.'}
no_credit = "The API account has no credit. Link your plan's API credit or add credit in the Console."
down = 'The provider is overloaded or down.'
not_allowed = 'Not allowed to receive your data.'
spend_limit = 'The API account hit its spending limit. Raise it in the Console or wait for the next billing period.'
signed_out = 'Not signed in. Sign in to Codex in Settings.'
used_up = 'Your ChatGPT plan is used up'
no_quota = 'Your ChatGPT workspace has no usage left. Add credits or raise its cap, then try again.'
not_included = 'Your ChatGPT plan does not include Codex.'
# what the Codex CLI says when it fails (codex-rs/protocol/src/error.rs), most specific first; a refused model comes in the API's words
codex_failures = [(re.compile(pattern, re.I), reason) for pattern, reason in (
    (r'out of credits|spend cap|spend limit|quota exceeded', no_quota), (r'usage limit', used_up), (r'to use codex with your chatgpt plan', not_included),
    (r'not logged in|sign in again|log in again|401 unauthorized|access token could not be refreshed', signed_out),
    (r'model\b.{0,80}(?:not supported|does not exist|not found|not available|do(?:es)? not have access)|requires a newer version of codex|model_not_found', statuses[404]),
    (r'at capacity|high demand|capacity is unavailable', down))]
again = re.compile(r'try again at (?:([a-z]{3} \d{1,2})(?:st|nd|rd|th), (\d{4}) )?(\d{1,2}:\d{2} [ap]m)', re.I)
regain = re.compile(r'regain access on (\d{4}-\d\d-\d\d) at (\d\d:\d\d) UTC', re.I)
spend_codes = ('enforced_spend_limit_reached', 'contract_spend_limit_reached', 'linked_organization_spend_limit_reached')
# the Codex CLI answers from the prompt alone: no shell, no tools, no web (unless a call asks for web search), no saved
# session, nothing from the user's config
codex_flags = ['--json', '--ephemeral', '--skip-git-repo-check', '--ignore-user-config', '--ignore-rules', '--color', 'never',
               '--sandbox', 'read-only', '-c', 'web_search="disabled"',
               *(flag for feature in ('shell_tool', 'unified_exec', 'apps', 'plugins', 'hooks', 'browser_use', 'computer_use',
                                      'image_generation', 'view_image', 'multi_agent', 'goals', 'sleep_tool', 'tool_suggest')
                 for flag in ('--disable', feature))]
checked = {}
refreshing = Lock()
# the device sign-in started from Settings: its state, the link and one-time code the CLI prints, and the process
login = dict(state='idle')
# what a Windows program needs besides PATH; none of these is set in the container
windows = ('SYSTEMROOT', 'COMSPEC', 'PATHEXT', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'TEMP', 'TMP')
ansi = re.compile(r'\x1b\[[0-9;]*m')
kinds = dict(string=str, integer=int, number=(int, float), boolean=bool)
# calls sent and not yet recorded, counted against the daily call cap so parallel callers cannot all pass the last slot
flying = Counter()
# providers not asked again for a while: until when, why, and the sign-in or key and the model that were refused
waits = {}
# the CLI processes still running, ended when the desktop app quits
processes = set()
stopping = Event()


class Unavailable(Exception):
    """No provider could be reached or allowed to answer; the caller carries on without a model."""

    def __init__(self, reason, failures=(), until=None):
        super().__init__(reason)
        self.failures = failures
        self.until = until


class Rejected(Exception):
    """A provider answered, but with a refusal, a cut-off reply or output that does not fit the schema."""


def load():
    with lock:
        stored = json.loads(settings_path.read_text()) if settings_path.exists() else {}
    return {**defaults, **stored, 'models': {**defaults['models'], **stored.get('models', {})},
            'keys': dict(stored.get('keys', {})), 'allowed': dict(stored.get('allowed', {}))}


def save_private(path, value):
    tmp = path.with_suffix('.tmp')
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as file:
        json.dump(value, file, indent=2)
    os.chmod(tmp, 0o600)
    paths.replace(tmp, path)


def key(current, name):
    stored = current['keys'].get(name)
    if stored:
        return stored, 'file'
    found = os.environ.get(providers[name]['env'] or '', '')
    return (found, 'environment') if found else (None, None)


def moment(at):
    """A time in the user's zone, with its day, since the text may be read later."""
    at = at.astimezone(pipeline.zone())
    return f'{at:%b} {at.day} at {at:%I:%M %p}'.replace(' at 0', ' at ')


def soon():
    return datetime.now(timezone.utc) + timedelta(seconds=config['pause'])


def refused(current, name):
    """What a refusal was about. Once it changes the provider is asked again."""
    if name == 'codex':
        file = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex', 'auth.json')
        return current['models'][name], file.stat().st_mtime_ns if file.exists() else None
    return current['models'][name], key(current, name)[0]


def waiting(current, name):
    """Why a provider that said it cannot answer for now is not asked, or None."""
    until, reason, about = waits.get(name, (None, None, None))
    return reason if until and until > datetime.now(timezone.utc) and about == refused(current, name) else None


def codex_env():
    return {name: os.environ[name] for name in ('PATH', 'HOME', 'CODEX_HOME', *windows) if name in os.environ}


def start_codex(arguments, **options):
    """In its own session, so end() also ends anything the CLI started. Windows finds an npm install (codex.cmd) by its full path only."""
    process = subprocess.Popen([shutil.which('codex') or 'codex', *arguments], stdout=subprocess.PIPE, text=True, env=codex_env(),
                               start_new_session=True, **options)
    processes.add(process)
    if stopping.is_set():
        end(process, 'SIGKILL')
    return process


def end(process, name):
    if os.name == 'nt':
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(process.pid)], stdin=subprocess.DEVNULL, capture_output=True)
    else:
        os.killpg(process.pid, getattr(signal, name))


def stop():
    """Ends every CLI process and any started later, for good."""
    stopping.set()
    for process in list(processes):
        if process.poll() is None:
            end(process, 'SIGKILL')


def refresh_codex():
    try:
        codex_status()
    finally:
        refreshing.release()


def codex_status(fresh=True):
    """fresh=False never waits on the CLI: it returns the last answer and refreshes a stale one in the background."""
    if not shutil.which('codex'):
        return 'missing'
    if not fresh:
        if monotonic() - checked.get('at', -1e9) >= config['status_seconds'] and refreshing.acquire(blocking=False):
            Thread(target=refresh_codex, daemon=True, name='codex-status').start()
        return checked.get('status', 'signed-out')
    try:
        done = subprocess.run([shutil.which('codex'), 'login', 'status'], capture_output=True, timeout=config['status_timeout'],
                              env=codex_env(), stdin=subprocess.DEVNULL)
        status = 'signed-out' if done.returncode else 'signed-in'
    except (subprocess.TimeoutExpired, OSError):
        status = 'signed-out'
    checked.update(at=monotonic(), status=status)
    return status


def watch_login(process):
    for line in process.stdout:
        line = ansi.sub('', line).strip()
        if found := re.fullmatch(r'https://\S+', line):
            login['url'] = found[0]
        elif found := re.fullmatch(r'[A-Z0-9]{4,}-[A-Z0-9]{4,}', line):
            login.update(code=found[0], state='waiting')
            print('[codex.login] code shown, waiting for the sign-in')
    code = process.wait()
    processes.discard(process)
    waits.pop('codex', None)
    if login.get('process') is not process:
        return
    status = codex_status()
    login.update(state='done' if status == 'signed-in' else 'failed', process=None,
                 error=None if status == 'signed-in' else 'The code expired or the sign-in was cancelled. Start again.')
    print('[codex.login] ended', code, status)


def start_login():
    """Starts `codex login --device-auth` in the container; the person opens the link and enters the code it prints."""
    if not shutil.which('codex'):
        raise ValueError('codex')
    cancel_login()
    process = start_codex(['login', '--device-auth'], stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    login.clear()
    login.update(state='starting', process=process)
    Thread(target=watch_login, args=(process,), daemon=True, name='codex-login').start()
    print('[codex.login] started', process.pid)


def cancel_login():
    if process := login.get('process'):
        login.clear()
        login['state'] = 'idle'
        end(process, 'SIGTERM')
        print('[codex.login] cancelled', process.pid)


def clean(schema, value):
    kind = schema['type']
    if kind == 'object':
        if not isinstance(value, dict) or set(value) != set(schema['properties']):
            raise ValueError('object')
        return {name: clean(part, value[name]) for name, part in schema['properties'].items()}
    if kind == 'array':
        if not isinstance(value, list):
            raise ValueError('array')
        return [clean(schema['items'], item) for item in value]
    if not isinstance(value, kinds[kind]) or isinstance(value, bool) != (kind == 'boolean'):
        raise ValueError(kind)
    if 'enum' in schema:
        # structured output does not guarantee the capitalisation of enum values
        value = next((option for option in schema['enum'] if option.lower() == value.lower()), None)
        if value is None:
            raise ValueError('enum')
    return value


def anthropic_wait(error):
    """The reason with when to try again, for a limit of the account; any other failure may be tried again at once."""
    reason = anthropic_reason(error)
    if found := regain.search(getattr(error, 'api_message', None) or ''):
        until = datetime.fromisoformat(f'{found[1]}T{found[2]}+00:00')
        return Unavailable(f'The API account is at its spending limit until {moment(until)}. Raise it in the Console to go on sooner.', until=until)
    if reason in (spend_limit, no_credit):
        return Unavailable(reason, until=soon())
    if reason == statuses[429]:
        seconds = error.response.headers.get('retry-after', '')
        until = datetime.now(timezone.utc) + timedelta(seconds=int(seconds) if seconds.isdecimal() else 60)
        # a time to the minute, rounded up
        return Unavailable(f'Rate limited until {moment(until + timedelta(seconds=59))}.' if seconds.isdecimal() else reason, until=until)
    return Unavailable(reason, until=soon() if reason == statuses[404] else None)


def anthropic_reason(error):
    """A short reason the owner can act on, built only from the status, the error type and code, and a credit check."""
    if isinstance(error, anthropic.APITimeoutError):
        return 'Timed out.'
    if isinstance(error, anthropic.APIConnectionError):
        return 'Could not reach the provider.'
    code, kind = error.status_code, error.type or ''
    if error.error_code in spend_codes:
        return spend_limit
    if code == 402 or kind == 'billing_error' or 'credit balance' in (error.api_message or '').lower():
        return no_credit
    if code >= 500 or kind in ('api_error', 'overloaded_error'):
        return down
    if code in statuses:
        return statuses[code]
    return f"Request refused ({kind if re.fullmatch(r'[a-z_]{1,60}', kind) else type(error).__name__})."


def call_anthropic(current, system, user, schema, model, search=False):
    client = anthropic.Anthropic(api_key=key(current, 'anthropic')[0], timeout=config['search_timeout' if search else 'timeout'],
                                 max_retries=config['retries'])
    usage, searches = dict(input=0, cacheWrite=0, cacheRead=0, output=0), 0
    # thinking counts toward max_tokens, so a cut-off reply gets one more try with a higher limit
    for limit in config['max_tokens']:
        turn = [dict(role='user', content=user)]
        for _ in range(config['resumes'] + 1):
            try:
                response = client.messages.create(
                    model=model, max_tokens=limit,
                    system=[dict(type='text', text=system, cache_control=dict(type='ephemeral'))],
                    messages=turn,
                    output_config=dict(format=dict(type='json_schema', schema=schema)),
                    **(dict(tools=[dict(type='web_search_20250305', name='web_search', max_uses=config['searches'])]) if search else {}))
            except (anthropic.APIConnectionError, anthropic.APIStatusError) as error:
                raise anthropic_wait(error) from None
            used = response.usage
            for part, count in dict(input=used.input_tokens, cacheWrite=used.cache_creation_input_tokens,
                                    cacheRead=used.cache_read_input_tokens, output=used.output_tokens).items():
                usage[part] += count or 0
            searches += (used.server_tool_use.web_search_requests or 0) if search and used.server_tool_use else 0
            if response.stop_reason != 'pause_turn':
                break
            # a long search pauses; sending the paused reply back unchanged continues it
            turn = [turn[0], dict(role='assistant', content=response.content)]
        if response.stop_reason != 'max_tokens':
            break
    rate = prices['models'].get(model, prices['unlisted'])
    cost = sum(usage[part] * rate[part] for part in usage) / 1e6 + searches * prices['search']
    if response.stop_reason in ('refusal', 'max_tokens', 'pause_turn'):
        return None, response.stop_reason, usage, cost
    return next((block.text for block in reversed(response.content) if block.type == 'text'), ''), None, usage, cost


def codex_failure(output, errors, code):
    """Why the CLI failed: from the errors it reports among its events, else from what it wrote to stderr."""
    said = []
    for line in output.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get('type') in ('error', 'turn.failed'):
            said.append(json.dumps([event.get('message'), event.get('error')], ensure_ascii=False))
    text = '\n'.join(said) or ansi.sub('', errors)
    reason = next((reason for pattern, reason in codex_failures if pattern.search(text)), None)
    if reason != used_up:
        return Unavailable(reason or f'The CLI failed with exit code {code}.', until=soon() if reason and reason != down else None)
    if not (found := again.search(text)):
        return Unavailable(f'{used_up}. Try again later.', until=soon())
    # the CLI writes the time in this computer's zone, and leaves out today's date
    now = datetime.now().astimezone()
    clock = datetime.strptime(found[3].upper(), '%I:%M %p').time()
    until = datetime.combine(datetime.strptime(f'{found[1]} {found[2]}', '%b %d %Y') if found[1] else now, clock).astimezone()
    if not found[1] and until < now - timedelta(minutes=5):
        until += timedelta(days=1)
    return Unavailable(f'{used_up} until {moment(until)}.', until=until + timedelta(minutes=1))


def call_codex(current, system, user, schema, model, search=False):
    with tempfile.TemporaryDirectory(prefix='codex-') as folder:
        work, answer, shape = Path(folder, 'empty'), Path(folder, 'answer.json'), Path(folder, 'schema.json')
        work.mkdir()
        shape.write_text(json.dumps(schema))
        flags = [flag.replace('"disabled"', '"live"') for flag in codex_flags] if search else codex_flags
        arguments = [*(['--search'] if search else []), 'exec', *flags, '--output-schema', str(shape), '-o', str(answer), '-C', str(work),
                   *(['-m', model] if model else []), '-']
        prompt = f"{system}\n\n{user}\n\nAnswer with the JSON object only. Do not run commands or use tools{' other than web search' if search else ''}."
        try:
            process = start_codex(arguments, stdin=subprocess.PIPE, stderr=subprocess.PIPE, cwd=work)
        except OSError:
            raise Unavailable('The Codex CLI is not installed.') from None
        try:
            output, errors = process.communicate(prompt, timeout=config['search_timeout' if search else 'codex_timeout'])
        except subprocess.TimeoutExpired:
            end(process, 'SIGKILL')
            process.communicate()
            raise Unavailable('Timed out.') from None
        finally:
            processes.discard(process)
        if process.returncode:
            raise codex_failure(output, errors, process.returncode)
        text = answer.read_text() if answer.exists() else ''
    usage = dict(input=0, output=0)
    for line in output.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get('type') == 'turn.completed':
            used = event.get('usage') or {}
            usage = dict(input=used.get('input_tokens', 0), output=used.get('output_tokens', 0))
    return text, None, usage, 0.0


def jev_reason(error):
    if error.status is None:
        return 'Could not reach the provider.'
    if error.status == 402:
        return no_credit
    return down if error.status >= 500 else statuses.get(error.status, f'Request refused ({error.status}).')


# a decision provider answers typed questions with probabilities and writes no text, so generative features never route to it
providers = dict(
    anthropic=dict(label='Claude API', env='ANTHROPIC_API_KEY', call=call_anthropic, limits=dict(usd='budget'),
                   unready='No API key is set.', ready=lambda current: bool(key(current, 'anthropic')[0])),
    codex=dict(label='Codex CLI', env=None, call=call_codex, limits=dict(calls='calls'), unready='The Codex CLI is not installed.',
               ready=lambda current: bool(shutil.which('codex'))),
    jev=dict(label='TypeSafe Jev', env='TYPESAFE_API_KEY', decides=True, limits=dict(usd='jevBudget', calls='jevCalls'),
             unready='No API key is set.', ready=lambda current: bool(key(current, 'jev')[0])),
)
generative = [name for name, provider in providers.items() if not provider.get('decides')]


def today():
    return pipeline.local(datetime.now(timezone.utc)).isoformat()


def spent():
    """Today's usage. Days recorded before spend was kept per provider hold only Claude API spend."""
    day, = db.rows('usage', 'WHERE _id = ?', today()) or [{}]
    return {'usd': 0.0, 'calls': {}, 'features': {}, 'input': 0, 'output': 0, **day,
            'costs': day.get('costs', dict(anthropic=day.get('usd', 0.0)))}


def record(name, usage, cost, purpose):
    with db.transaction() as connection:
        day = spent()
        day['usd'] += cost
        day['costs'][name] = day['costs'].get(name, 0.0) + cost
        day['calls'][name] = day['calls'].get(name, 0) + 1
        day['features'][purpose] = day['features'].get(purpose, 0) + 1
        day['input'] += sum(count for part, count in usage.items() if part != 'output')
        day['output'] += usage['output']
        db.put('usage', day, _id=today())
        connection.execute('DELETE FROM usage WHERE _id NOT IN (SELECT _id FROM usage ORDER BY _id DESC LIMIT ?)', (config['usage_days'],))
        return day


def exhausted(current, name):
    day, limits = spent(), providers[name]['limits']
    return ('usd' in limits and day['costs'].get(name, 0.0) >= current[limits['usd']]
            or 'calls' in limits and day['calls'].get(name, 0) + flying[name] >= current[limits['calls']])


def usable(current=None):
    """Whether a provider is allowed and set up to answer what the person asks for, whatever the fit read's switch says."""
    current = current or load()
    return any(current['allowed'].get(name) and providers[name]['ready'](current) for name in current['order'])


def automatic():
    """Whether a provider may also be asked without a request for AI, which the fit read's switch allows."""
    return load()['enabled'] and usable()


def ask(system, user, schema, purpose, only=None, capped=True, private=True, search=False):
    """One structured answer from the first provider in the configured order that can give it. A private call, one
    carrying the owner's data, goes only to providers the owner has allowed. With search the model may search the web."""
    current = load()
    failures = []
    for name in only or current['order']:
        provider, model = providers[name], current['models'][name]
        if private and not current['allowed'].get(name):
            failures.append((name, not_allowed))
            continue
        if not provider['ready'](current):
            failures.append((name, provider['unready']))
            continue
        # a test asks whatever was said before
        if capped and (held := waiting(current, name)):
            failures.append((name, held))
            continue
        with db.transaction():
            if capped and exhausted(current, name):
                failures.append((name, 'Daily limit reached.'))
                continue
            flying[name] += 1
        started, answer = monotonic(), None
        try:
            answer = provider['call'](current, system, user, schema, model, search)
        except Unavailable as error:
            print('[llm]', purpose, name, model or 'default', 'failed:', error)
            failures.append((name, str(error)))
            waits.pop(name, None)
            if error.until:
                waits[name] = error.until, str(error), refused(current, name)
            continue
        finally:
            # recorded and released together, so the call is never counted twice
            with lock:
                flying[name] -= 1
                if answer:
                    day = record(name, *answer[2:], purpose)
        waits.pop(name, None)
        text, stopped, usage, cost = answer
        print('[llm]', purpose, name, model or 'default', 'input', usage['input'], 'cached', usage.get('cacheRead', 0),
              'output', usage['output'], f'cost ${cost:.5f}', f"day ${day['usd']:.4f}", 'calls', day['calls'][name],
              stopped or 'ok')
        if stopped:
            raise Rejected('refusal' if stopped == 'refusal' else 'cut off')
        try:
            data = clean(schema, json.loads(text))
        except ValueError:
            print('[llm]', purpose, name, 'output did not fit the schema')
            raise Rejected('invalid output') from None
        return dict(data=data, usage=usage, cost=cost, provider=name, model=model or name,
                    ms=round(1000 * (monotonic() - started)))
    raise Unavailable(' '.join(f"{providers[name]['label']}: {reason}" for name, reason in failures) or 'No provider is configured.',
                      failures)


def decide(state, questions, purpose, capped=True, private=True):
    """Typed answers from Jev: a probability for each yes/no question, a label with its confidence for each choice, an
    expected level for each score. A private call, one carrying the owner's data, goes only when the owner allowed Jev."""
    current, name = load(), 'jev'
    provider, model = providers[name], current['models'][name]
    refused = None
    if private and not current['allowed'].get(name):
        refused = not_allowed
    elif not provider['ready'](current):
        refused = provider['unready']
    with db.transaction():
        if not refused and capped and exhausted(current, name):
            refused = 'Daily limit reached.'
        if refused:
            raise Unavailable(f"{provider['label']}: {refused}", [(name, refused)])
        flying[name] += 1
    started, answer = monotonic(), None
    try:
        answer = jev_client.Jev(api_key=key(current, name)[0], model=model, timeout=config['jev_timeout']).decide(state, questions)
    except jev_client.JevError as error:
        reason = jev_reason(error)
        print('[llm]', purpose, name, model, 'failed:', reason, 'request', error.request_id)
        if error.status in (400, 413, 415, 422):
            raise Rejected(reason) from None
        raise Unavailable(f"{provider['label']}: {reason}", [(name, reason)]) from None
    finally:
        with lock:
            flying[name] -= 1
            if answer:
                usage = dict(input=answer['usage'].get('input_tokens', 0), output=answer['usage'].get('output_tokens', 0))
                rate = prices['models'].get(answer.get('model'), prices['models'].get(model, prices['unlisted']))
                cost = (usage['input'] * rate['input'] + usage['output'] * rate['output']) / 1e6
                day = record(name, usage, cost, purpose)
    ms = round(1000 * (monotonic() - started))
    print('[llm]', purpose, name, answer.get('model'), 'questions', len(questions), 'input', usage['input'], f'cost ${cost:.6f}',
          f"day ${day['costs'][name]:.4f}", 'calls', day['calls'][name], 'ms', ms, 'request', answer.get('request_id'))
    answers = answer.get('answers') or {}
    if set(answers) != set(questions):
        print('[llm]', purpose, name, 'answers did not match the questions')
        raise Rejected('invalid output')
    return dict(answers=answers, usage=usage, cost=cost, provider=name, model=answer.get('model') or model, ms=ms)


def test(name):
    if providers[name].get('decides'):
        try:
            found = decide(dict(note='This is a connection test.'), dict(ok=dict(type='noul', instructions='Is `note` a connection test?')),
                           'test', capped=False, private=False)
        except Unavailable as error:
            return dict(ok=False, error=error.failures[0][1])
        except Rejected as error:
            return dict(ok=False, error=str(error))
        return dict(ok=True, model=found['model'], ms=found['ms'])
    shape = dict(type='object', properties=dict(ok=dict(type='boolean')), required=['ok'], additionalProperties=False)
    try:
        found = ask('This is a connection test.', 'Reply with ok set to true.', shape, 'test', only=[name], capped=False,
                    private=False)
    except Unavailable as error:
        return dict(ok=False, error=error.failures[0][1])
    except Rejected as error:
        return dict(ok=False, error=str(error))
    except Exception as error:
        print('[llm] test', name, 'failed unexpectedly:', type(error).__name__)
        return dict(ok=False, error='unexpected error, see the server log')
    return dict(ok=True, model=found['model'], ms=found['ms'])


def public():
    current, day = load(), spent()
    listed = []
    for name, provider in providers.items():
        entry = dict(name=name, label=provider['label'], model=current['models'][name], allowed=bool(current['allowed'].get(name)),
                     defaultModel=defaults['models'][name], decides=bool(provider.get('decides')), limited=exhausted(current, name), waiting=waiting(current, name))
        if provider['env']:
            value, source = key(current, name)
            entry.update(set=bool(value), last4=value[-4:] if value else None, source=source, env=provider['env'],
                         envSet=bool(os.environ.get(provider['env'])))
        else:
            entry.update(status=codex_status(fresh=False), login={key: value for key, value in login.items() if key != 'process'})
        listed.append(entry)
    return dict(enabled=current['enabled'], order=current['order'], profile=current['profile'], signIn=sign_in, desktop=paths.desktop, budget=current['budget'], calls=current['calls'],
                jevBudget=current['jevBudget'], jevCalls=current['jevCalls'], spentToday=round(day['usd'], 4),
                costsToday={name: round(cost, 4) for name, cost in day['costs'].items()}, callsToday=day['calls'], featuresToday=day['features'],
                providers=listed)


def update(item):
    with lock:
        current = load()
        for name in ('enabled', 'webSearch'):
            if name in item:
                if not isinstance(item[name], bool):
                    raise ValueError(name)
                current[name] = item[name]
        if 'order' in item:
            order = item['order']
            if not isinstance(order, list) or not order or len(set(order)) != len(order) or set(order) - set(generative):
                raise ValueError('order')
            current['order'] = order
        for name, value in (item.get('allowed') or {}).items():
            if name not in providers or not isinstance(value, bool):
                raise ValueError('allowed')
            current['allowed'][name] = value
        if 'profile' in item:
            if item['profile'] not in ('short', 'full'):
                raise ValueError('profile')
            current['profile'] = item['profile']
        for name, limit in (('budget', 100), ('calls', 5000), ('jevBudget', 100), ('jevCalls', 50000)):
            if name in item:
                if isinstance(item[name], bool) or not isinstance(item[name], (int, float)) or not 0 <= item[name] <= limit:
                    raise ValueError(name)
                current[name] = item[name] if name in ('budget', 'jevBudget') else int(item[name])
        for name, model in (item.get('models') or {}).items():
            if name not in providers or not isinstance(model, str) or not re.fullmatch(r'(?:[A-Za-z0-9][\w.:/-]{0,99})?', model):
                raise ValueError('model')
            current['models'][name] = model or defaults['models'][name]
        for name, value in (item.get('keys') or {}).items():
            if name not in providers or not providers[name]['env']:
                raise ValueError('key')
            if value is None:
                current['keys'].pop(name, None)
            elif isinstance(value, str) and re.fullmatch(r'[!-~]{20,400}', value):
                current['keys'][name] = value
            else:
                raise ValueError('key')
        save_private(settings_path, current)


def decides():
    """Whether an optional Jev judgment should be asked for: AI on, Jev allowed and a key set."""
    current = load()
    return current['enabled'] and bool(current['allowed'].get('jev')) and providers['jev']['ready'](current)
