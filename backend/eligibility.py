import re
from functools import lru_cache

import immigration
import user

us = r'(?:u\.?s\.?a?|united states)'
citizenship = re.compile(
    rf"\b{us} citizen(?:s|ship)?\b[^;!?|]{{0,80}}?(?<!not )\b(?:required|only|mandatory)\b"
    rf"|\bmust be (?:an? )?{us} citizen|\brequires? {us} citizenship|\bcitizenship (?:is )?required", re.I)
us_persons = re.compile(rf"\bitar\b|\b{us} persons? (?:only|required|status)|\bmust be an? {us} person", re.I)
denial = (r"(?:unable to|cannot|can.t|will not|won.t|do not|don.t|does not|doesn.t|(?:not|n.t) able to) "
          r"(?:currently |presently )?(?:consider(?:ing)? )?"
          r"(?:(?:offer |provide |support )?(?:visa |immigration |h-?1b )?sponsor|(?:support |accept |do |offer )?(?:visa |h-?1b )+transfer)"
          r"|(?<!whether or )(?:\bnot\b|\bnever\b|\bno longer\b|n.t\b)(?:\s+[\w-]+){0,4}?\s+(?:sponsor|(?:visa |h-?1b )+transfer)"
          r"|(?:visa |immigration |h-?1b )?sponsorship (?:is )?(?:not|un) ?(?:available|offered|provided|possible)"
          r"|\bsponsorship\s*:\s*(?:no|not|none|n/?a)\b"
          r"|h-?1b (?:visa )?transfers?(?: are| is|:)? (?:not |un)(?:available|supported|accepted|possible)"
          r"|not (?:offering|providing) (?:visa |immigration )?sponsorship"
          r"|\bonly (?:sponsor|support|offer)s? (?:the )?(?:o-?1|tn|e-?3)\b|\bsponsor (?:the )?(?:o-?1|tn|e-?3)(?: visas?)? only\b")
no_sponsorship = re.compile(
    rf"(?:{denial})(?![^.]{{0,120}}(?:outside of engineering|\bevery\b|\ball (?:roles|positions|candidates)))"
    r"|without (?:the need for )?(?:visa )?sponsorship|\bno (?:visa |h-?1b |immigration |work )*sponsorship(?! statement)"
    r"|\bno (?:visa |h-?1b )+transfers?\b", re.I)
clearance = re.compile(r"(?:security|secret|ts/sci)\s+(?:security\s+)?clearance|\bts/sci\b|polygraph"
                       r"|\bclearance (?:is )?required", re.I)
optional = re.compile(r"beneficial|not (?:necessary|required)|preferred|a plus|nice to have|bonus|desired", re.I)
section = re.compile(r"(preferred qualifications?|nice[- ]to[- ]haves?|bonus points|strong candidates may|ideally,? you)"
                     r"|minimum qualifications?|basic qualifications?|required qualifications?|requirements|must[- ]haves?"
                     r"|you.ll thrive|you may be a good fit|what you.ll (?:need|bring)", re.I)
export_boilerplate = re.compile(r"[^.;]{0,80}export.control.{0,160}?\bmay (?:need|require|be required)\b"
                                r"|subject to (?:u\.?s\.? )?export.control|non-technical jobs\..{0,400}", re.I)
# in every match of export_boilerplate, which is slow to search a whole posting
export_talk = re.compile(r"export.control|non-technical jobs", re.I)
sponsorship_doubt = re.compile(r"may not be able to.{0,200}?sponsorship", re.I)
visa_talk = re.compile(r"visas?\b|h-?1b|immigration|green card|(?:work|employment) authori[sz]ation"
                       r"|sponsor\w* (?:\w+ ){0,3}(?:applicants?|candidates?|talent|employees)\b", re.I)
hedged = re.compile(r"\bconsider\w*|case[- ]by[- ]case|if possible|depend\w* on|for the right (?:person|candidate)|in some cases", re.I)
transfer = re.compile(r"(?:h-?1b|visa) (?:visa )?transfers?|transfer (?:of )?(?:an? |your |existing )*(?:h-?1b|visas?)"
                      r"|continuing (?:work )?visa sponsorship"
                      r"|take over (?:your |an existing )?(?:visa )?sponsorship|sponsors? (?:your )?h-?1b", re.I)
affirms = re.compile(r"\b(?:we|will|do|does|can|happy to|glad to)\b[^.]{0,30}\bsponsor|sponsorship (?:is )?(?:available|offered|provided)"
                     r"|(?:offer|provide)s?[^.]{0,20}sponsorship|^\W*visa sponsorship\b(?!\s*:\s*(?:no|not|none|n/?a)\b)|immigration support", re.I)
negation = re.compile(r"\b(?:not|never|no longer|unable|cannot|no)\b|n't\b|n’t\b", re.I)
boundary = re.compile(r"(?<=[.!?])(?<!\bU\.S\.)(?<!\be\.g\.)(?<!\bi\.e\.)\s+(?=[A-Z])|\n|\s[-•|]\s")
visa_line = re.compile(r"sponsor(?:ship|s?\b(?: \w+){0,3} (?:visas?|h-?1b|candidates?|applicants?|employment|immigration))|visas?\b"
                       r"|h-?1b|immigration|green card|work authori[sz]ation|authori[sz]ed to work|citizen|clearance"
                       r"|\bu\.?s\.? persons?\b|\bitar\b|export control", re.I)
equal_opportunity = re.compile(r"regardless of|without regard to|on the basis of|equal (?:employment )?opportunit", re.I)
cautions = dict(doubt='Sponsorship may be unavailable', conditional='Sponsorship is conditional', denied='Says it does not sponsor visas')
cap_exempt = re.compile(r"\bcap[- ]exempt\b", re.I)
cap_exempt_employer = re.compile(r"\b(?:university|college)\b|national lab|research institute|\bhospital\b|medical center", re.I)

# the title exclusions that turn on whether the role is an individual contributor's, which a reading of the posting can settle
rescuable = {'People-management title', 'Non-engineering lead title'}
management = re.compile(r"\b(?:manager|director|vp|vice president|head of)\b", re.I)
individual = re.compile(r"(?<!not an )individual contributor (?:role|position)|(?<!not an )\bIC (?:role|position)\b"
                        r"|(?:role|position) is an? [^.]{0,30}individual contributor|no direct reports"
                        r"|not a people manage", re.I)
engineer = re.compile(r"\bengineers?\b|\bdevelopers?\b|technical staff", re.I)
technical = re.compile(r"\b(?:engineers?|scientists?|architects?|researchers?)\b|technical staff|\btech(?:nical)? lead"
                       r"|\bdevelopers?\b(?! (?:relations|platform|experience|tools|productivity))", re.I)
graduate = re.compile(r"new[- ]?grad|\bgraduates?\b|early[- ]career|entry[- ]level", re.I)
early_career = re.compile(r"\bintern(?:ship)?\b|trainee|new grad|early career", re.I)
off_family = re.compile(
    r"solutions engineer|\bsales\b|supply chain|recruiter|marketing|business development|customer success|partnerships"
    r"|\b(?:quantum|hardware|silicon|chip design|firmware|asic|fpga|electrical|mechanical|pcba?|technician)\b", re.I)
us_token = r"(?<![A-Za-z])(?:USA?|U\.S\.A?)(?![A-Za-z])|United States"
states = ("Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa"
          "|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada"
          "|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island"
          "|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming|District of Columbia")
metros = '|'.join(rf"\b(?:{market['pattern']})\b" for market in user.catalogue)
us_location = re.compile(
    us_token + rf"|(?i:\b(?:united states|{states})\b|{metros})"
    r"|, (?:AL|AK|AZ|AR|CA|CO|CT|DC|FL|GA|HI|ID|IL|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK"
    r"|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY)\b")
us_evidence = re.compile(us_token)
unnamed_region = re.compile(r"(?:remote|hybrid|friendly|first|\W)*", re.I)
elsewhere_only = re.compile(r"(?:resid\w*|located|based|live|living|eligible to work|authori[sz]ed to work|remote) (?:anywhere )?"
                            r"(?:in|within) canada\b(?!,?\s*(?:or|and|/)?\s*(?:in )?(?:the )?(?:us\b|u\.s|united states))|\bcanada[- ]only\b", re.I)


def off_family_title(title):
    role = title if not engineer.search(title) else re.split(r",| [-–—] ", title)[0]
    return bool(early_career.search(title) and user.band() != 'entry' or off_family.search(role)
                or re.search(r"research scientist", title, re.I) and not engineer.search(title))


def management_title(title):
    roles = re.split(r"[,;]", re.sub(r"\([^)]*\)", "", title))
    return bool(management.search(title)) and not any(
        re.search(r'\bengineers?\b', role, re.I) and not management.search(role) for role in roles)


def non_engineering_lead(title):
    return bool(re.search(r"\blead\b", title, re.I)) and not technical.search(title)


def outside_us(title, location, body):
    if (not re.search(r"remote", location, re.I) or us_location.search(location)
            or any(re.search(market['pattern'], location, re.I) for market in user.current()['markets'])):
        return False
    if re.search(r"north america", location, re.I):
        return bool(elsewhere_only.search(body))
    return not (unnamed_region.fullmatch(location) and us_evidence.search(title + " " + body)
                and not elsewhere_only.search(body))


def transfers(sentence):
    """A clause of the sentence that accepts an H-1B transfer without negating it: "unable to sponsor new petitions,
    but can support H-1B transfers"."""
    return any(transfer.search(part) and not negation.search(part)
               for part in re.split(r"\b(?:but|however|except)\b|[;,]", sentence, flags=re.I))


@lru_cache(maxsize=4096)
def sponsorship(text):
    """What a posting says about sponsoring an H-1B holder, and the sentence that says it: denied, doubt, conditional,
    transfer, offered, or None when it says nothing. A denial followed by accepted transfers reads as transfer."""
    if not re.search(r'sponsor|h-?1b|transfer', text, re.I):
        return None, ''
    for stance, pattern in [('denied', no_sponsorship), ('doubt', sponsorship_doubt)]:
        if match := pattern.search(text):
            start = max((stop.end() for stop in boundary.finditer(text) if stop.end() <= match.start()), default=0)
            stops = [stop for stop in boundary.finditer(text, match.end())]
            end = stops[0].start() if stops else len(text)
            following = text[end:stops[1].start() if len(stops) > 1 else len(text)].strip()
            for sentence in (text[start:end].strip(), following):
                if transfers(sentence):
                    return 'transfer', sentence
            return stance, text[start:end].strip()
    sentences = [part.strip() for part in boundary.split(text)
                 if visa_talk.search(part) and re.search(r'sponsor|h-?1b|transfer|immigration support', part, re.I)]
    for stance, pattern in [('conditional', hedged), ('transfer', transfer), ('offered', affirms)]:
        if sentence := next((sentence for sentence in sentences if pattern.search(sentence)), None):
            return stance, sentence
    return None, ''


def stance(text, status, said=None):
    """sponsorship() for a status: a denial that still accepts transfers rules out anyone who is not transferring, and
    accepted transfers otherwise read as sponsorship offered."""
    found = said or sponsorship(text)[0]
    if found != 'transfer' or status['transfer']:
        return found
    return 'denied' if not said and no_sponsorship.search(text) else 'offered'


def visa_sentences(text, most=6):
    """The sentences of a posting about visas, work authorization, citizenship or clearance, leaving out equal-opportunity
    statements."""
    return [part.strip()[:300] for part in boundary.split(text)
            if visa_line.search(part) and not equal_opportunity.search(part)][:most]


def decisive(text):
    """The sentences of a posting that can rule a role in or out: citizenship, clearance and sponsorship."""
    if not visa_line.search(text) and not re.search(r'sponsor|transfer|polygraph|ts/sci', text, re.I):
        return []
    return [part.strip() for part in boundary.split(text) if not equal_opportunity.search(part)
            and any(pattern.search(part) for pattern in (citizenship, us_persons, clearance, no_sponsorship, sponsorship_doubt, transfer))]


def exempt(company, text):
    return bool(cap_exempt.search(text) or cap_exempt_employer.search(company))


def clearance_levels(text):
    required = preferred = False
    for match in clearance.finditer(text):
        headers = list(section.finditer(text, 0, match.start()))
        clause = re.split(r'\. | - |[;•]', text[match.end():match.end() + 140])[0]
        if optional.search(clause) or headers and headers[-1].group(1):
            preferred = True
        else:
            required = True
    return required, preferred


def without_boilerplate(text):
    return export_boilerplate.sub(' ', text) if export_talk.search(text) else text


def check(company, title, location, body='', status=None):
    status = status or immigration.current()
    text = without_boilerplate(' | '.join([title, location, body]))
    reasons = []
    name = user.bare(company)
    if any(name.startswith(entry) for entry in user.blocked()):
        reasons.append('Blocked company')
    if not status['citizen'] and citizenship.search(text):
        reasons.append('Citizenship required')
    if not status['citizen'] and clearance_levels(text)[0]:
        reasons.append('Security clearance required')
    if not status['person'] and us_persons.search(text):
        reasons.append('ITAR or U.S. persons only')
    if status['sponsorship'] == 'block' and stance(text, status) == 'denied':
        reasons.append('No visa sponsorship')
    if management_title(title) and not individual.search(body):
        reasons.append('People-management title')
    if off_family_title(title):
        reasons.append('Off-family title')
    elif non_engineering_lead(title):
        reasons.append('Non-engineering lead title')
    if outside_us(title, location, body):
        reasons.append('Remote without a US location')
    return not reasons, reasons


def caution(title, location, body='', status=None):
    status = status or immigration.current()
    text = ' | '.join([title, location, body])
    notes = []
    trimmed = without_boilerplate(text)
    if trimmed != text:
        notes.append('Export-control eligibility may apply')
    if clearance_levels(trimmed)[1]:
        notes.append('Clearance preferred')
    found = status['sponsorship'] != 'ignore' and stance(text, status)
    if found in ('doubt', 'conditional') or found == 'denied' and status['sponsorship'] == 'caution':
        notes.append(cautions[found])
    return ' · '.join(notes)


def screen(jobs, status=None):
    status = status or immigration.current()
    kept, excluded = [], []
    for job in jobs:
        body = job.pop('body', None) or job.get('description') or job.get('notes') or ''
        eligible, reasons = check(job['company'], job['title'], job['location'], body, status)
        # excluded only for a manager or lead title, a role is kept when Jev read it as an individual contributor's at the target level
        if reasons and set(reasons) <= rescuable and job.get('jev', {}).get('rescue'):
            eligible, job['rescued'] = True, reasons
        if eligible:
            note = caution(job['title'], job['location'], body, status)
            if note:
                job['caution'] = note
            kept.append(job)
        else:
            excluded.append(dict(id=job['id'], company=job['company'], title=job['title'], url=job['url'], reasons=reasons))
    return kept, excluded
