import json

import db
import importer
import paths
import visa

# per status, what a new employer must do and what follows. sponsorship: a posting that rules out sponsorship rules the
# role out (block), only warns (caution) or does not matter (ignore). h1b: the employer files an H-1B petition, so its
# H-1B history counts. cap: that petition is cap-subject, so a cap-exempt employer skips the lottery. citizen and person:
# meets a citizenship or a US-person requirement. bound: work needs an employer's petition or letter, so no C2C or 1099. Not set
# rules nothing out, and has no wording: the app never states what the person has not said. Nor does authorized, a plain No to
# needing sponsorship, rule out a posting for citizens: it does not say whether the person is one
statuses = json.loads(paths.config('immigration.json').read_text())
flags = ('h1b', 'cap', 'citizen', 'person', 'bound', 'transfer')
texts = ('holder', 'need', 'mention', 'said')
extra = dict(h1b_transfer=('i140Approved', 'priorityDate'), opt=('optEndDate',))
default = 'unset'
choices = [key for key in statuses if key != default]


def resolve(preferences):
    chosen = preferences.get('immigration') or dict(status=default)
    found = dict(statuses[chosen['status']])
    approved = found.pop('approved', {})
    return (dict.fromkeys(flags, False) | dict.fromkeys(texts) | found | (approved if chosen.get('i140Approved') else {})
            | dict(key=chosen['status'], i140Approved=False, sponsored=found['sponsorship'] != 'ignore')
            | {name: chosen[name] for name in extra.get(chosen['status'], ()) if name in chosen})


def stored():
    return importer.document('preferences', {})


def current():
    return resolve(stored())


def clean(value, now):
    if not (isinstance(value, dict) and value.get('status') in choices
            and set(value) <= {'status', *(name for names in extra.values() for name in names)}):
        raise ValueError('immigration needs a known status')
    kept = {name: value[name] for name in extra.get(value['status'], ()) if name in value}
    if type(kept.get('i140Approved', False)) is not bool:
        raise ValueError('i140Approved must be true or false')
    return dict(status=value['status'], **visa.clean(kept, now, ('priorityDate', 'optEndDate')))


def matters(flag, status):
    """Whether an AI read's red flag counts against a role for this status."""
    return dict(citizenship=not status['citizen'], clearance=not status['citizen'],
                no_sponsorship=status['sponsorship'] == 'block').get(flag, True)


def next_step():
    status = current()
    return 'Confirm location and salary band.' if status['sponsorship'] == 'ignore' else \
        f"Confirm location, salary band and support for {status['need']}."


def get(url):
    if url != '/immigration':
        return None
    preferences = stored()
    listed = [dict(key=key, label=statuses[key]['label'], employer=statuses[key]['employer'], needed='need' in statuses[key]) for key in choices]
    return dict(resolve(preferences), set=bool(preferences.get('immigration')), statuses=listed), 200
