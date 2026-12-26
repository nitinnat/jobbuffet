import html
import re
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

kinds = ('pitch', 'reply', 'confirmation', 'assessment', 'interview', 'rejection', 'offer', 'other')
strong, weak, soft = 2, 1, 0.5


# the text: what the sender wrote now, without what they quote and without footers

header = re.compile(r'(From|Subject|Date|Sent|To|Cc|Reply-To)\s*:\s*(.*)', re.I)
wrote = re.compile(r'^[ \t>]*(?:On\b[^\n]{4,120}(?:\n[^\n]{0,80})?\bwrote:|Le\b[^\n]{4,120}\ba écrit\s*:|Am\b[^\n]{4,120}\bschrieb\b[^\n]{0,60}:)[ \t]*$', re.M)
original = re.compile(r'^[ \t>]*(?:-{2,}\s*(?:original message|forwarded message|ursprüngliche nachricht)\s*-{2,}|begin forwarded message:'
                      r'|_{10,}\s*\n\s*From:|From:[^\n]+\n(?:[^\n]*\n){0,2}?\s*(?:Sent|Date|To):)', re.I | re.M)
forwarded = re.compile(r'forwarded message', re.I)
footer = re.compile(
    r"confidential|intended (?:only |solely )?(?:for|recipient)|equal[- ]opportunity|unsubscribe|do not (?:reply|respond)|unattended mailbox"
    r"|automated (?:message|e-?mail)|privacy (?:policy|notice)|view (?:this )?(?:e-?mail )?in (?:your )?browser|all rights reserved|©"
    r"|nothing in this (?:message|e-?mail)|without regard to|reasonable accommodation|virus", re.I)


def plain(text):
    if re.search(r'<(?:html|body|div|p|br|td)\b[^>]*>', text, re.I):
        text = re.sub(r'(?is)<(style|script|head)\b.*?</\1>', ' ', text)
        text = re.sub(r'(?s)<[^>]+>', '', re.sub(r'(?i)<(?:br|/p|/div|/tr|/li|/h\d)\b[^>]*>', '\n', text))
    text = re.sub('[\u200b-\u200f\u2060\ufeff\u00ad\u034f]', '', html.unescape(text)).replace('\r\n', '\n')
    text = re.sub('[\u00a0\u2000-\u200a\u202f]', ' ', text).translate(str.maketrans('‘’“”', '\'\'""'))
    return re.sub(r'\b([ap])\. ?m\b\.?', r'\1m', text, flags=re.I)


def headers(text):
    """The From, Subject and Date lines a message was pasted with, and the rest."""
    found, lines = {}, text.lstrip().split('\n')
    while lines and (match := header.fullmatch(lines[0].strip())):
        found.setdefault(match[1].lower(), match[2].strip())
        lines.pop(0)
    return (found, '\n'.join(lines)) if 'from' in found or 'subject' in found else ({}, text)


def fresh(text):
    """What is new in a message and what it quotes. A bare forward is read as the message it forwards."""
    lines, starts = text, [match for match in (wrote.search(text), original.search(text)) if match]
    if starts:
        first = min(starts, key=lambda match: match.start())
        above, below = text[:first.start()], text[first.end():]
        if forwarded.search(first[0]) and len(above.split()) < 8:
            return fresh(headers(below.lstrip())[1])
        answered = below.lstrip('\n').startswith('>')
        lines = above + ('\n' + '\n'.join(line for line in below.split('\n') if not line.lstrip().startswith('>')) if answered else '')
    kept = '\n'.join(line for line in lines.split('\n') if not line.lstrip().startswith('>'))
    return (kept, text[len(kept):]) if kept.strip() else (text, '')


def sentences(text):
    """Sentences, joining lines that were only wrapped, without footers."""
    text = re.sub(r'(?<=[^\n]{55})\n(?=[a-z(0-9])', ' ', text)
    parts = [part.strip(' \t*•-') for line in text.split('\n') for part in re.split(r'(?<=[.!?])(?<!\bSr\.)(?<!\bJr\.)(?<!\bMr\.)(?<!\bDr\.)\s+', line)]
    return [part for part in parts if part and not footer.search(part)]


# the signs of each kind, looked for in one sentence at a time

meeting = (r"(?:interviews?|phone screen(?:ing)?|(?:recruiter|technical|video|initial|intro\w*|screening|first|final) (?:screen|call|round|conversation|chat)"
           r"|(?:next|second|third|last) (?:round|interview)|on-?site|round (?:one|two|three|four|\d)|panel|system design|pair programming)")
test = (r"(?:(?:coding|technical|online|skills?|programming|take-?home) (?:assessment|challenge|assignment|exercise|test|project|task)|assessment"
        r"|take-?home|case study|home ?work|hacker ?rank|code ?signal|codility|coderbyte|test ?gorilla|(?:the|this|our|a|short|small) (?:test|challenge|exercise|assignment))")
weekdays = 'mon(?:day)?|tue(?:s(?:day)?)?|wed(?:nesday)?|thu(?:r(?:s(?:day)?)?)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?'
someday = rf"(?:{weekdays}|tomorrow|today|next week|(?:jan|feb|mar|apr|may|june?|july?|aug|sep|oct|nov|dec)\w*\.? \d|\d{{1,2}}(?::\d\d)? ?[ap]m)"
someone = r"(?:(?:an? ?)?other|different|someone|somebody|stronger|internal)\b(?: \w+){0,3}"
no = r"(?:not|n't|unable to|cannot|no longer|never)"
gap = r"(?: (?!wait|forgotten|hesitate|worry|only|just|yet)[\w']+){0,5}"
signs = dict(
    rejection=[
        (strong, rf"{no}{gap} (?:mov\w+|proceed\w*|progress\w*|advanc\w+|continu\w+|go(?:ing)?|tak\w+|pursu\w+)\b(?: \w+){{0,2}}? (?:forward|ahead|further|with (?:you|your)|you(?:r application|r candida\w+| forward| further)\b)"),
        (strong, rf"(?:mov\w+|proceed\w*|go(?:ing|ne)?|went|continu\w+|progress\w*)(?: \w+){{0,4}}? with(?: \w+){{0,3}}? {someone}(?: |$|[.,!])"),
        (strong, rf"(?:chos\w+|select\w+|hired|picked|pursu\w+|offered|accepted|fits?|focus\w*)(?: \w+){{0,4}}? (?:(?:an? ?)?other|different|stronger) (?:\w+ )?(?:candidate|applicant|person|profile)|(?:chosen|hired|picked|selected) (?:someone|somebody) else"),
        (strong, rf"(?:an? ?)?other (?:candidate|applicant)s? (?:who |that )?(?:\w+ )?(?:fit|match|align|suit)"),
        (strong, rf"{no}(?: \w+){{0,3}} (?:selected|shortlisted|chosen|successful|retained)\b|\bunsuccessful"),
        (strong, rf"{no}(?: \w+){{0,3}} (?:the |an? )?(?:right |good |strong |close |best )*(?:match|fit)\b"),
        (strong, rf"{no}(?: \w+){{0,3}} consider(?:ed|ing)? (?:you|your)\b|no longer (?:under consideration|being considered|considering you)"),
        (strong, rf"{no}(?: \w+){{0,3}} (?:offer(?:ing)? you (?:an? |the |this )?(?:position|role|job|interview|place|employment)|extend\w*(?: you)? an offer|mak\w+ (?:you )?an offer)|\bwith (?:\w+ ){0,2}(?:applicants|candidates|people) (?:whose|who|that)\b"),
        (strong, r"(?:position|role|opening|vacancy|job|search|requisition)\b[^.!?]{0,120}\b(?:(?:been|is|was) (?:\w+ )?(?:filled|closed|cancel?led|withdrawn|eliminated))|(?:have|has|we|'ve) (?:\w+ )?filled (?:the|this|that|our)|(?:position|role|job|opening) is no longer (?:available|open)"),
        (strong, r"\b(?:reject(?:ed|ing)?|declin(?:e|ed|ing)) your (?:application|candida\w+)|application (?:was|has been) (?:rejected|declined)|decided against"),
        (weak, r"\bon hold\b|hiring freeze|\bpaus(?:e|ed|ing)\b[^.!?]{0,40}\b(?:hiring|search|role|position|process)|(?:hiring|search|role|position|process)\b[^.!?]{0,40}\bpaused"),
        (weak, r"keep your (?:\w+ )?(?:resume|résumé|cv|details|profile|application|information)[^.!?]{0,20} on file|(?:success|best|luck)[^.!?]{0,20} (?:in|with) your (?:\w+ )?(?:search|future|endeavou?rs)"),
        (strong, rf"(?:decid\w+|opt\w+|settled|chos\w+) (?:for|on|to hire|to go with|in favou?r of)(?: \w+){{0,2}}? {someone}"),
        (strong, r"\b(?:selected|chosen|hired|gone with|went with) an? candidate\b|(?:don't|do not|didn't|did not) (?:think|feel|believe)\b[^.!?]{0,50}\b(?:right|fit|match)\b"),
        (strong, r"\b(?:decid\w+|chos\w+|going|had|have) to pass\b|\bpass(?:ing|ed)? on (?:you\b|your (?:application|profile|candida\w+))|closing out your application"),
        (soft, r"\b(?:regret|unfortunately|(?:sorry|afraid) (?:to|that)|not the news|bad news|better news|(?:tough|difficult|hard) (?:call|decision|choice))\b")],
    offer=[
        (strong, r"(?:extend\w*|mak(?:e|ing)|present\w*|send\w*) (?:to )?you (?:an?|the|your|our|this)(?: [\w-]+){0,3} offer\b|extend\w* an? (?:[\w-]+ )?offer|offer of employment"),
        (strong, r"(?:to|we're|are|can|will) offer(?:ing)? you (?!(?:an?|the) (?:interview|chance|opportunity|slot|time|call))(?:(?!interview)\S+ ){0,14}?(?:position|role|job|employment|contract)\b"),
        (strong, r"\b(?:attach\w*|sign\w*|review\w*|accept\w*|enclosed|find|here is|here's)\b[^.!?]{0,40}\b(?:offer(?: letter)?|your offer)\b|(?:revised|updated|formal|written|verbal|official) offer\b|offer letter"),
        (strong, r"\b(?:contract|agreement)\b[^.!?]{0,60}\bsigned|\bsign\w* (?:and return )?(?:the |your )?(?:employment )?(?:contract|agreement)|attached\b[^.!?]{0,30}\bcontract\b|want to hire you|\bgot the job\b|\boffer\b[^.!?]{0,30}\b(?:open|valid|stands|expires?) (?:until|till|on|for)\b|(?:like|love|want) you to join|\bjoin (?:us|our team|the team) as an?\b|\bwelcome (?:aboard|(?:you )?to the team)"),
        (strong, r"\byour offer (?:from|letter|for|at)\b|^offer (?:letter|from|of)\b"),
        (weak, r"\bjob offer\b|\bthe offer\b")],
    assessment=[
        (strong, rf"\b(?:complet\w+|submit|tak(?:e|ing)|start|return|solv\w+|attach\w*|invit\w+|shar(?:e|ing)|send\w*|sent|finish|work on|here(?:'s| is)|do)\b[^.!?]{{0,60}}?\b{test}"),
        (strong, rf"\b{test}\b[^.!?]{{0,80}}\b(?:due|deadline|within|below|link|attached|expires?|submit\w*|complete[ds]?|closes|ready|by (?:{someday}))\b"),
        (strong, rf"\b(?:mov\w+|advanc\w+) you (?:on )?to\b[^.!?]{{0,30}}\b{test}"),
        (weak, rf"\b{test}")],
    interview=[
        (strong, rf"\b(?:invit\w+|(?:re)?schedul\w+|arrang\w+|set(?:ting)? up|book\w*|organi[sz]\w+|confirm\w*|mov(?:e|ing)|postpon\w+|push\w*|to (?:have|do|make|conduct)|(?:bring|have|host|get|fly) you|proceed\w*|advanc\w+|like (?:you )?to|like you|love to|free|available|availability|ready)\b[^.!?]{{0,80}}?\b{meeting}\b"),
        (strong, rf"\b{meeting}\b[^.!?]{{0,60}}\b(?:scheduled|confirmed|confirmation|booked|moved|rescheduled|postponed|cancel?led|(?:on|for|at|is) (?:the )?(?:{someday}|\d)|availab\w+)"),
        (strong, rf"\b(?:push\w*|mov\w+|shift\w*|postpon\w+|reschedul\w+|delay\w*)\b[^.!?]{{0,30}}\b(?:our|the|your) (?:\w+ )?(?:call|chat|meeting|conversation|{meeting})|\b(?:call|chat|meeting|{meeting})\b[^.!?]{{0,40}}\b(?:(?:an? ?)?other|different|new) (?:date|day|time|slot)"),
        (strong, r"\binvit\w+ you (?:to|for|in for) (?:an? |our )?(?:\w+ ){0,2}?(?:talk|meeting|call|chat|conversation|visit)\b"),
        (strong, rf"\b{someday}\b[^.!?]{{0,30}}\bworks (?:great |well |fine |perfectly )?(?:on|for (?!you))"),
        (strong, rf"\b(?:we're|we are|you're|you are|all) (?:confirmed|booked|scheduled|set)\b[^.!?]{{0,30}}{someday}|\byou(?:'ll| will) (?:speak|meet|talk|chat) (?:with |to )?|\bhave you in\b"),
        (strong, rf"\bcancel\w*\b[^.!?]{{0,40}}\b(?:{meeting}|call|chat|meeting)\b"),
        (strong, rf"\b(?:can|could|would) you (?:do|make|join|come)\b[^.!?]{{0,40}}\b{someday}"),
        (strong, rf"\bnext (?:step|stage|up|round)s?\b[^.!?]{{0,50}}\b(?:{meeting}|(?:call|conversation|chat|meeting) with)\b"),
        (strong, rf"\b(?:can|could|shall|may) we (?:do|move|make it|push|shift|switch|try|meet|change)\b[^.!?]{{0,50}}\b(?:{someday}|another (?:day|time)|instead)|\b(?:need|have|like|possible) to (?:reschedule|move (?:our|your|the)|push (?:our|your|the))"),
        (strong, rf"\b(?:call|chat|conversation|meeting|talk|speaking|meet)\b[^.!?]{{0,50}}\b(?:confirmed|scheduled|booked|set) (?:for|on|at)\b|\b(?:confirm\w*|look(?:ing)? forward to) (?:our|your|the) (?:call|chat|conversation|meeting)\b[^.!?]{{0,40}}{someday}"),
        (strong, rf"^(?:(?:updated |accepted: )?invitation|new event|scheduled|confirmed|reminder|event)\b[^\n]{{0,60}}\b(?:{meeting}|call|chat|meeting)\b"),
        (weak, r"(?:mov\w+|proceed\w*|progress\w*|advanc\w+|continu\w+|go) (?:\w+ ){0,2}?(?:with you\b|with your (?:application|candida\w+)|you (?:forward|to|on)\b|to the (?:next|final))"),
        (weak, r"(?:like|love|want|wants) to (?:meet|speak|talk|chat|connect) (?:with )?you")],
    confirmation=[
        (strong, r"\bapplication\b[^.!?]{0,80}\b(?:received|submitted|sent|under review|complete)\b|(?:received|got|have|reviewing) your (?:\w+ ){0,4}application|application (?:received|confirmation)|(?:receipt|reception) of your (?:\w+ )?application"),
        (strong, r"thank\w*[^.!?]{0,30} (?:applying|your (?:\w+ )?application|submitting)"),
        (weak, r"thank\w*[^.!?]{0,30} your interest|we(?:'ll| will) (?:review|be in touch|contact)")],
    pitch=[
        (strong, r"(?:came across|found|saw|noticed|stumbled|looking at|reviewed) your (?:\w+ )?(?:profile|background|resume|github|linkedin)|your (?:profile|background|experience|work|skills?)\b[^.!?]{0,50}\b(?:caught|stood out|impress|looks?|seems?|match|fit|align)|impressed (?:by|with) your"),
        (strong, r"\b(?:we're|we are|is|are|i'm|i am|currently|and) (?:\w+ ){0,2}(?:hiring|looking for|seeking|recruiting|searching for)\b|\b(?:my|our|the) (?:\w+ ){0,2}client\b|client is|\bwe're (?:growing|building|expanding)\b|\bi lead (?:recruiting|recruitment|talent|hiring)"),
        (strong, r"\b(?:have|has|with) an? (?:[\w,/$-]+ ){0,8}(?:role|position|opening|opportunity|requirement|requisition)\b|urgent (?:requirement|need|opening)|(?:share|send)(?: me| us)? (?:your|an) (?:updated |latest |current )?(?:resume|cv)"),
        (strong, r"open to (?:new|exploring|hearing|discussing|learning)|interested in (?:learning|hearing|exploring|discussing)|worth a (?:quick |short )?(?:chat|call)"),
        (weak, r"\bi'?a?m (?:an? |the )?(?:[\w-]+ ){0,4}(?:recruiter|sourcer|talent partner|co-?founder|founder|cto|ceo)\b|\bneed an? (?:[\w-]+ ){0,4}(?:engineer|developer|scientist)|open to (?:a|connecting)|exciting (?:role|opportunity)|consider a move|open (?:roles|positions) at\b")],
    reply=[
        (strong, r"thank\w*[^.!?]{0,20} (?:for )?(?:getting back|your (?:\w+ )?(?:reply|response|answer|patience)|the (?:quick |fast )?(?:reply|response)|letting (?:me|us) know|sending)"),
        (strong, r"\bas (?:discussed|promised|we discussed)\b|\bper our\b|(?:good|great|nice|lovely) (?:to (?:talk|speak|meet|chat|hear)|(?:talk|speak|meet|chat)ing)|still (?:reviewing|waiting|deciding|interested)|haven't forgotten|(?:have|share|send you) an update"),
        (strong, r"^(?:sounds? (?:good|great|perfect)|perfect|no problem|no worries|got it|understood|great,? thanks|apologies for the (?:slow|late|delayed))\b"),
        (weak, r"\b(?:following up|circling back|checking in|quick (?:note|update)|get back to you)\b"),
        (weak, r"(?:send|share|give|know|tell|what|which|provide|suggest)\b[^.!?]{0,50}\b(?:times?|availab\w+|days|slots?)\b|when (?:are|would|can|could|will) you\b|are you (?:free|available|around)"),
        (weak, r"(?:salary|compensation|pay|rate) (?:expectations?|requirements?|range)|expected (?:salary|compensation|rate)|notice period|(?:need|require)\w* (?:\w+ )?sponsorship|work authori[sz]ation|visa status|earliest start|(?:your|two|three) references")],
    other=[
        (strong, r"(?:security|verification|one[- ]time|confirmation) code|verify your (?:e-?mail|account)|reset your password|job alert|\b\d+\+? new (?:\w+ )?jobs?\b|jobs? (?:you may like|recommended for you|matching)"),
        (strong, r"\b(?:survey|rate your|how was your|feedback on your (?:\w+ )?(?:experience|interview))\b|webinar|newsletter|\d% off\b|\bour (?:new )?course\b|(?:finish|continue|incomplete|complete) your application")])
signs = {kind: [(weight, re.compile(pattern, re.I)) for weight, pattern in rows] for kind, rows in signs.items()}
times = signs['reply'][-2][1]
facts = signs['reply'][-1][1]
condition = re.compile(r"\b(?:if|should (?:you|your|we|there)|in case|in the event|unless|whether|once|when we|before (?:we|making|extending)\b(?!.*,)|until)\b", re.I)
willing = re.compile(r"\b(?:mind|okay|wonder\w*|see|check\w*) if\b|\bif (?:(?:you(?:'re| are)?|that|this|it)\b[^,.!?]{0,30}(?:interested|open|available|free|works|sounds|suits)|so|possible|ok)", re.I)
usual = re.compile(r"\b(?:usually|typically|normally|generally|process (?:is|includes|consists|has|looks))\b", re.I)
theirs = re.compile(r"\byou(?:'ve|'d| have| had| are|'re)?(?: \w+)? (?:decid\w+|chos\w+|prefer\w*|want\w*|wish\w*|withdr\w+|(?:do not|don't) want)\b", re.I)
done = re.compile(r"\b(?:thank\w*|after|following|review\w*|received|passed|loved|liked|enjoyed|follow(?:ing)? up on|great (?:job|work)|nice work|results?|did (?:well|great)|since|regarding)\b(?:(?!\band\b)[^.!?,;:]){0,60}$", re.I)
# words of a decision that no kind's signs name: the message may matter, so it is not filed as other
decision = re.compile(r"\b(?:decid\w+|decision|approv\w+|committee|paperwork|visa|sponsor\w*|(?:the|your|a) transfer|background (?:check|vendor|screening)|onboarding|start date|headcount|budget|disappointed"
                      r"|(?:come|came|heard) back|signed off|(?:can't|cannot|unable to|not able to|won't) (?:take (?:on|you)|bring|hire|support|proceed|continue|move)|(?:we|i) (?:have|'ve)? ?(?:extend\w*|chosen|agreed))\b", re.I)
applied = re.compile(r"\byour (?:\w+ )?(?:application|interview|candida\w+)\b|\b(?:applying|you applied|interviewing with|you interviewed|your interest in|the process with)\b", re.I)
elsewhere = re.compile(r"\b(?:other|another|different|new|separate|open) (?:\w+ ){0,3}(?:role|position|opening|team|opportunity)|\bopening\b|instead", re.I)
asks = re.compile(r"\?|\b(?:interested|open to|consider|let me know)\b", re.I)
hiring = re.compile(r"\b(?:roles?|positions?|interview\w*|applications?|applied|offer|salary|candidates?|contract|hiring|recruit\w*|resume|cv|jobs?|openings?|on-?site|coding|compensation|base|equity|join us|engineers?|panel|relocat\w+|references|feedback)\b", re.I)
common = re.compile(r"\b(?:the|and|you|your|to|is|for|we|a|of|i|with|in|that|it|this)\b", re.I)
moved = re.compile(r"reschedul|\b(?:mov(?:e|ing)(?! (?:forward|ahead|on\b|you))|push|shift|postpone|change)\b[^.!?]{0,60}\b(?:interview|call|meeting|onsite|on-site|round|screen|to)\b|\bcan we (?:do|move|make it|push|shift|switch|try)\b|\binstead\b|\b(?:push|mov|shift|postpon)\w*\b[^.!?]{0,30}\b(?:our|the|your) (?:\w+ )?(?:call|chat|meeting|conversation|interview)|(?:an? ?)?\b(?:other|different|new) (?:date|day|time|slot)", re.I)
dropped = re.compile(r"\bcancel", re.I)
# what a message asks the person to do, looked for in one sentence at a time: a confirmation that asks for anything is never only that
passive = r"(?:allow|note|be (?:patient|aware|advised|assured)|bear|do not|don't|know that|disregard|ignore|feel free|contact|see|visit|remember|keep in mind|expect|accept|understand|check (?:back|out)|consider (?:the|following)|refer|excuse|join us|follow us)"
task = (r"(?:complet|submit|upload|send|sign|fill|return|record|provid|answer|repl(?:y|ies)|confirm|verif|choos|pick|select|book|schedul|start|begin|take|finish|solv|attach|share|let us know"
        r"|tell|click|log ?in|register|hand (?:it )?in|do (?:it|this|the)|prepar|writ|bring|giv|work through|visit the|use (?:it|the|this)|review and|update|add|enter|read and|pass)")
errand = re.compile(
    rf"\b(?:please|kindly|pls|plz)\b,? (?:also )?(?!{passive}\b)\w+"
    rf"|^(?:\W|\d+[.)]|step \d+\W|(?:then|next|now|first|and|also)\b,?)*\s*{task}\w*\b(?=.* (?:by|before|until|within|here|below|link|your|the|it|this|a|an)\b|.*:)"
    r"|\b(?:action|response|reply|input|answer|information) (?:is )?(?:required|needed|requested)\b|\bnext steps? for you\b"
    rf"|\byou(?:'ll|'d| will| must| should| now| still| first| also)* (?:need to|have to|must|are (?:now |also |kindly )?(?:required|asked|requested|invited|expected) to|are to|should {task})"
    r"|\byou have (?:until|till|(?:\d+|one|two|three|four|five|six|seven|ten|a) (?:\w+ )?(?:hours?|days?|weeks?))\b"
    rf"|\b(?:we|i)(?:'d| would|'ll| will)? (?:ask|require|request|need|like|love|want|invite)\w*\b(?: (?!{no}\b)\w+){{0,3}}? (?:you|your|a|to (?:know|see|have|get))\b(?! (?:for|again))"
    r"|\b(?:is|are|was) (?:still )?(?:missing|incomplete|not complete|required|needed|due|waiting|pending your)\b(?! (?:to|for) (?:our|us|be))"
    r"|\byour (?:next step|task|turn)\b|\b(?:the |your )?(?:next|first) (?:up|step|stage|thing)s? (?:is|for you is|:)|^next(?: up)?\W+(?:is )?(?:an?|the|your)\b"
    rf"|\b(?:deadline|due)\b[^.!?]{{0,25}}\d|\b(?:due|deadline)\b[^.!?]{{0,20}}\b{someday}|\b(?:expires?|closes|good for|valid (?:for|until))\b", re.I)
# what else may be asking: a question, a link, a demand, something missing, a date to meet, or a sentence that opens with a verb
opener = (r"(?:thank\w*|if|once|while|when|as|we|our|your?|you|a|an|the|this|that|these|those|it|there|in|on|at|for|from|to|with|by|of|and|but|so|or|i|my|he|she|they|their|his|her|all|any|each|every\w*|both|some|most"
          r"|due|after|before|during|until|since|because|although|also|best|kind|warm|good|great|hi|hey|hello|dear|no|not|yes|regards|sincerely|cheers|congratulations|welcome|here|what|who|how|why|where|which|over|about|between|given|based|should|unfortunately|wishing|looking|received|submitted|applied|sent|reviewed|only)")
hint = re.compile(
    r"\?|https?://|\b(?:must|mandatory|obligat\w+|compulsory|needs?|requires?|required|requested|attached|enclosed|missing|blank|incomplete|unreadable|pending|awaiting|(?:could|can)(?: not|n't)|cannot|unable to|has to|have to|self-serve|is ready|serves? as|deadline)\b"
    rf"|\b(?:by|before|until|till|within|no later than)\b[^.!?]{{0,25}}(?:\d|\b(?:{someday}|(?:{weekdays}|midnight|noon|tonight)\b))"
    r"|\b(?:let|tell|send|give|mail|email|call|text|write|show|reply) (?:me|us|back|to us|to me)\b|\b(?:mind|care to|be sure to|make sure|don't forget|remember to)\b"
    r"|\b(?:once|until|unless|after|as soon as) (?:you|we (?:have|get|receive|see) (?:your|the|them|it|that|these|this))(?:'ve| have)?\b"
    rf"|(?:^(?!{opener}\b)[a-z]+|[,:;] (?!{opener}\b)(?-i:[a-z]+)) (?:out |in |up |over )?(?:your|their|the|a|an|us|it|me|any|this|these|that|those|at|to)\b", re.I)
# what a confirmation says besides: what they do next, thanks, where to read more
harmless = re.compile(
    r"^(?:what(?:'s| is| happens| comes) (?:happens |comes )?next|what now|what to expect)\b|\b(?:want|curious|like) to (?:know|learn|read|see|hear) more\b"
    r"|\b(?:learn more|in the meantime|meanwhile|(?:unable|not able) to (?:respond|reply|provide|give|contact)|(?:similar|other|more) jobs|status|blog|careers? (?:page|site)|linkedin|instagram|glassdoor|open positions|other (?:roles|positions|openings)|talent (?:community|network)|job alerts?|privacy)\b"
    r"|^(?:thank\w*|we appreciate) (?:you )?(?:again )?(?:so much |very much )?(?:for|your)\b(?![^.!?]*(?:[,:;-] |\band (?:please|now)\b))"
    r"|\b(?:we|it|they)(?:'ll| will| are|'re| expect| aim| try| hope)?(?: \w+)? (?:need|require|take)s? (?:a|some|up to|about|\d|more|one|two) (?:\w+ )?(?:time|days?|weeks?|while|moment)"
    r"|^(?:we|they|(?:our|the|a|your|someone|one)\b(?: \w+){0,4}? (?:team|recruiters?|managers?|department|staff|engineers?|board|committee|us))\b(?: also| now| then)?(?:'ll| will| would| are|'re| have|'ve| expect to| aim to| hope to)?(?: \w+ly| now| be| also| soon)? "
    r"(?:read|review|look|consider|go|process|assess|check|contact|reach|get back|respond|reply|let you know|update|notify|call|inform|received?|got|begin|start|finish|cannot (?:give|provide|share|offer|reply|respond)|in touch)\w*\b(?![^.!?]*\b(?:needs?|once you|until you|but|missing)\b)"
    r"|^please (?:note|be aware|allow|do not|bear)\b(?![^.!?]*\b(?:must|need|required|until|by (?:\w+day|the|\d))\b)"
    r"|^you(?:'ll| will| should)? (?:hear|be (?:contacted|notified|informed|updated)|receive an? (?:update|response|reply|answer|decision))\b|\byou (?:can|may) (?:also |always )?(?:view|track|check|see|follow|edit|update|withdraw|apply|find|read|visit|log|sign|contact|reach)", re.I)
offered_help = re.compile(r"\b(?:any|have|with|for|further|more) (?:\w+ )?(?:questions?|concerns|queries|help|accommodations?)\b|\bquestions\?", re.I)
idle = re.compile(rf"\bno need\b|\bgive us (?:a|some|up to|about|\d)|^(?:the |this )?(?:position|role|posting|job|vacancy) (?:closes|will close|remains|stays|is open)\b|\bno(?:thing| (?:further |other )?(?:action|response|reply|input))\b|\b{no}(?: \w+){{0,2}} (?:need to|have to|required)\b", re.I)
perhaps = re.compile(r"\b(?:(?:we|it|there|test|assessment|challenge|exercise|process|step|stage|team|recruiter|manager)(?: also)? (?:may|might|could)\b(?! not|n't)|you (?:may|might|could) (?:also )?(?:be|receive|get|hear)"
                     r"|(?:some|selected|shortlisted|successful|qualified|chosen) (?:\w+ )?(?:candidates|applicants|people)|(?:candidates|applicants|those) (?:who|that|selected)|later (?:stage|on|in)|later\.?$|if (?:you(?:'re| are)? (?:shortlisted|selected|chosen|successful|a (?:\w+ )?(?:fit|match))|your (?:background|profile|application|experience|skills)|the team|we (?:think|feel|decide|see|like)|there is|it looks))", re.I)
handed = re.compile(rf"^we(?:'ve| have) (?:got |received )?your\b[^.!?,;]*\byour {test}|\b{test}\b[^.!?,;]{{0,20}}\b(?:you(?:'ve| have)? (?:\w+ )?(?:submitted|sent|completed|took|finished|did|returned)|(?:was|has been) received)\b", re.I)
trial = re.compile(rf"{test}|\b(?:tests?|quiz(?:zes)?|puzzles?|exercises?|challenges?|assessments?|(?:writing|work|code) sample|coding|programming)\b", re.I)
gathering = re.compile(rf"\b{meeting}\b|\b(?:a|the|your) (?:quick |short |video |phone |intro\w* )*(?:call|chat) with\b", re.I)
bookable = re.compile(rf"\?|\b(?:book|pick|choose|select|schedule|slot|calendar)\b|\b{someday}\b", re.I)
notice = re.compile(r"\b(?:security|verification|one[- ]time|confirmation) code\b|job alert|new (?:\w+ )?jobs?\b", re.I)
robot = re.compile(r"no-?reply|do-?not-?reply|notifications?@|alerts?@|mailer", re.I)


def look(text, subject=''):
    """For each kind, how strong its signs are and the sentence that shows the strongest."""
    found = {}
    lines = sentences(text)
    for line in [*([re.sub(r'^(?:(?:re|fwd?|aw)\s*:\s*)+', '', subject, flags=re.I)] if subject else []), *lines]:
        for kind, rows in signs.items():
            for weight, pattern in rows:
                match = next((match for match in pattern.finditer(line) if counts(kind, line, match)), None)
                if match and weight > found.get(kind, (0,))[0]:
                    found[kind] = (weight, line)
    return found


def counts(kind, line, match):
    before = line[:match.start()]
    if kind in ('rejection', 'offer', 'assessment', 'interview') and condition.search(before) and not willing.search(before):
        return False
    if kind == 'rejection':
        # "has not been filled" and "not moving forward with other candidates" turn a rejection's own words around
        own = re.match(rf"\W*(?:do |did |\w*)?{no}", match[0], re.I)
        if not own and re.search(rf"{no}\b", re.split(r'[,;:]', before)[-1][-30:] + match[0], re.I):
            return False
        if own and re.match(r' with (?:any |the )?(?:other|another)\b', line[match.end():], re.I) or re.search(r'\b(?:the|that) other $', before, re.I):
            return False
        return not theirs.search(line[:match.start() + 12])
    if kind == 'offer':
        return not usual.search(line) and not re.search(rf"{no}(?: \w+){{0,4}}\s*$", before, re.I)
    if kind == 'assessment':
        return not perhaps.search(line) and not handed.search(line) and not usual.search(line) and not done.search(before + match[0].split()[0]) and not done.search(before)
    if kind == 'interview':
        return not (idle.search(line) and condition.search(line)) and not re.search(r'\b(?:only|those|people|applicants)\b[^.]*$', before, re.I) and not usual.search(line) and not done.search(before) and not re.search(rf"{no}(?: \w+){{0,4}}\s*$", before, re.I)
    return True


def english(text):
    return len(common.findall(text)) >= len(text.split()) / 12


def requests(text):
    """The sentences that may ask the person to do something now, not if, when or perhaps later. A confirmation is hidden, so
    whatever is not known to be harmless counts."""
    found = []
    for line in sentences(text):
        if perhaps.search(line) or idle.search(line) or offered_help.search(line) or usual.search(line):
            continue
        asked = next((match for match in errand.finditer(line) if not condition.search(line[:match.start()])), None)
        hinted = not harmless.search(line) and next((match for match in [*hint.finditer(line), *trial.finditer(line), *gathering.finditer(line)]
                                                     if not condition.search(line[:match.start()])), None)
        if (asked or hinted) and not handed.search(line):
            found.append(line)
    return found


def classify(text, subject='', sender='', pitched=False):
    """The kind of a message, whether the signs settle it, the kinds they point to and the sentence behind each.
    `pitched` says that it names a role, which alone makes a cold pitch only when nothing speaks
    of an application."""
    found = look(text, subject)
    level = {kind: found.get(kind, (0,))[0] for kind in kinds}
    answering = bool(re.match(r'\s*(?:re|aw)\s*:', subject, re.I))
    context = answering or bool(applied.search(subject + '\n' + text))
    clear = [kind for kind in ('rejection', 'offer', 'assessment', 'interview') if level[kind] == strong]

    def result(kind, *rivals):
        order = [kind, *rivals] if kind else [*rivals]
        order += sorted((name for name in kinds if level[name] and name not in order), key=lambda name: -level[name])
        return dict(kind=kind, guesses=order, evidence={name: found[name][1] for name in order if name in found})

    if 'rejection' in clear:
        line = found['rejection'][1]
        rest = [part for part in sentences(text) if part != line]
        invited = any(map(elsewhere.search, rest)) and any(map(asks.search, rest))
        if len(clear) == 1 and not (invited and level['pitch'] == strong):
            return result('rejection')
        return result(None, 'rejection', *([kind for kind in clear if kind != 'rejection'] or ['pitch']))
    if level['rejection'] == weak:
        return result(None, *clear)
    if 'offer' in clear:
        doubt = level['pitch'] == strong and not context
        return result('offer') if len(clear) == 1 and not doubt else result(None, *clear, *(['pitch'] if doubt else []))
    if 'assessment' in clear:
        return result('assessment')
    if level['assessment'] and not clear and level['pitch'] < strong and re.search(r'\b(?:repo|brief|button|attached|solution|valid until)\b', text, re.I):
        return result('assessment')
    if 'interview' in clear:
        return result('interview') if context or level['pitch'] < strong else result(None, 'interview', 'pitch')
    wanted = requests(text) if level['confirmation'] == strong and not level['rejection'] else []
    if wanted and not notice.search(text):
        for kind, sign in (('assessment', trial), ('interview', gathering)):
            if line := next((line for line in wanted if sign.search(line) and counts(kind, line, sign.search(line))
                             and (kind == 'assessment' or bookable.search(line))), None):
                found[kind] = (strong, line)
                return result(kind)
        found['reply'] = (strong, wanted[0])
        return result(None, 'reply')
    if level['other'] == strong:
        return result('other')
    asked = any(times.search(part) for part in sentences(text))
    if level['interview'] and (context or level['pitch'] < strong):
        return result('interview') if asked and re.search(r'with you|you (?:forward|to|on)|to the', found['interview'][1], re.I) else result(None, 'interview')
    if level['pitch'] == strong and not context:
        return result('pitch') if level['reply'] < strong else result(None, 'pitch', 'reply')
    if (level['reply'] == strong or level['reply'] and context) and not robot.search(sender):
        return result('reply')
    if level['reply'] and not (level['pitch'] or level['confirmation'] or pitched or robot.search(sender)):
        return result('reply')
    if level['confirmation'] == strong and not level['rejection']:
        return result('confirmation')
    if (pitched or level['pitch']) and not context and not level['confirmation']:
        return result('pitch')
    if answering and not any(level.values()) and not hiring.search(text) and not robot.search(sender) and re.search(r"\?|\bthank|\bI(?:'ll| will)\b", text, re.I):
        return result('reply')
    # a question or a date may be about a job after all, and a message filed as other is never looked at again
    return result(None) if any(level.values()) or context or not english(text) or hiring.search(text) or decision.search(text) or '?' in text or dates.search(subject + '\n' + text) else result('other')


# dates and times

months = 'jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?'
order = ('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec')
days = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')
dates = re.compile(
    rf"\b(?P<iso>20\d\d-\d\d-\d\d)\b"
    rf"|\b(?P<mon>{months})\.? (?P<dom>\d{{1,2}})(?:st|nd|rd|th)?\b(?!:|\s*[ap]m\b)(?:,? (?P<year>20\d\d)\b)?"
    rf"|\b(?P<dom2>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? (?P<mon2>{months})\b\.?(?:,? (?P<year2>20\d\d)\b)?"
    r"|(?<![\d/.])(?!24/7)(?P<a>\d{1,2})/(?P<b>\d{1,2})(?:/(?P<year3>20\d\d|\d\d))?(?![\d/])"
    r"|(?<![\d.])(?P<dom4>\d{1,2})\.(?P<mon4>\d{1,2})\.(?P<year4>20\d\d)\b"
    r"|\b(?P<rel>(?:the )?day after tomorrow|tomorrow|today)\b"
    rf"|\b(?:(?P<lead>last|this(?: coming)?|coming|next week(?: on)?|next)\s+)?(?P<wd>{weekdays})\b(?P<tail>,? (?:of )?next week)?"
    r"|\bthe (?P<dom3>\d{1,2})(?:st|nd|rd|th)\b(?! (?:floor|round|street|grade))", re.I)
clock = re.compile(
    r"(?<![\d:/$.,€£-])(?P<h>\d{1,2})(?:[:.](?P<m>[0-5]\d)|h(?P<m3>[0-5]\d)?\b)?\s*(?P<ap>[ap]m\b)?"
    r"(?:\s*(?:-|–|—|to|until|till)\s*(?P<h2>\d{1,2})(?::(?P<m2>[0-5]\d))?\s*(?P<ap2>[ap]m\b)?)?(?![\d:%/])|\b(?P<noon>noon)\b", re.I)
zones = dict(ET='America/New_York', CT='America/Chicago', MT='America/Denver', PT='America/Los_Angeles', GMT='UTC', UTC='UTC', BST='Europe/London',
             CET='Europe/Berlin', CEST='Europe/Berlin', EET='Europe/Helsinki', JST='Asia/Tokyo', SGT='Asia/Singapore', AEST='Australia/Sydney',
             AEDT='Australia/Sydney', IST='')  # IST is India, Israel or Ireland
zones |= {f'{letter}{part}T': zones[f'{letter}T'] for letter in 'ECMP' for part in 'SD'}
named = dict(eastern='ET', central='CT', mountain='MT', pacific='PT', **{'new york': 'ET', 'nyc': 'ET', 'chicago': 'CT', 'denver': 'MT', 'san francisco': 'PT',
             'seattle': 'PT', 'los angeles': 'PT', 'london': 'BST', 'berlin': 'CET', 'paris': 'CET', 'tokyo': 'JST', 'singapore': 'SGT', 'sydney': 'AEST'})
zone = re.compile(rf"\b(?P<iana>(?:America|Europe|Asia|Australia|Africa|Pacific)/[A-Z]\w+)|\b(?P<code>{'|'.join(sorted(zones, key=len, reverse=True))})\b(?P<offset>\s?[+-]\d{{1,2}}(?::?00)?\b)?"
                  rf"|\b(?P<name>{'|'.join(named)})(?:(?: standard| daylight)? time\b)", re.I)
numbers = dict(one=1, two=2, three=3, four=4, five=5, six=6, seven=7, ten=10, **{'a': 1})
until = re.compile(r"\b(?:by|before|due|until|till|deadline|no later than|not later than|expir\w+|closes?|on or before|latest|ends?)\b"
                   r"(?:\W+(?:is|on|of|by|the|this|end|day|business|eod|cob|close|at|midnight|noon|[\d:]+\s*(?:[ap]m)?|[A-Z]{2,4}|a|response|decision)\b)*\W*$", re.I)
lasting = re.compile(r"\b(?:within|in|have|has|valid for|expires? in|next)\s+(?:the (?:next|following) |another )?(\d{1,3}|a|one|two|three|four|five|six|seven|ten)[ -](?:(business|working) )?(hour|day|week)s?\b", re.I)
allowed = re.compile(r"\b(\d{1,2}|two|three|five|seven|ten)[ -](?:(business|working) )?(day|week)s?(?: \w+)? to (?:complete|finish|submit|return|send|decide|respond|do)", re.I)
away = re.compile(r"\b(?:instead of|rather than|originally|previously|(?<!now )planned (?:for|on)|was (?:set |scheduled )?(?:for|on)|unable to|can't|cannot|can not|won't|closed|out of (?:the )?office|holidays?|sick|week of|since|as of|sent|cancel\w*|on or after)\b[^.!?,;]{0,40}$", re.I)
past = re.compile(r"^(?:\w+[,!]? )?(?:thank\w*|it was|(?:it's )?(?:great|good|nice|lovely) (?:to|talk|speak|meet|chat)\w*|enjoyed|we enjoyed)\b[^.!?]*\b(?:talk|speak|meet|chat|coming|time|interview|join|call)", re.I)


def anywhere(match):
    """The IANA name of a zone, '' when it could be several."""
    if match['iana']:
        try:
            return ZoneInfo(match['iana']).key
        except (KeyError, ValueError):
            return ''
    if match['code']:
        code = match['code'].upper()
        shift = int(re.sub(r'\s|:?00$', '', match['offset'])) if match['offset'] and code in ('GMT', 'UTC') else 0
        return f'Etc/GMT{-shift:+d}' if shift and abs(shift) <= 12 else zones[code]
    return zones[named[match['name'].lower()]]


def nearest(today, month, dom, weekday=None):
    """A date without its year: the nearest one, so January read in December is next year's."""
    found = []
    for year in (today.year - 1, today.year, today.year + 1):
        try:
            found.append(date(year, month, dom))
        except ValueError:
            pass
    best = min(found, key=lambda day: abs((day - today).days), default=None)
    return best if best and weekday in (None, best.weekday()) else None


def resolve(match, today, weekday=None, american=False):
    """The day a date names, or None when it could be another one."""
    if match['iso']:
        try:
            return date.fromisoformat(match['iso'])
        except ValueError:
            return None
    if match['rel']:
        return today + timedelta(days=0 if match['rel'].lower() == 'today' else 1 if match['rel'].lower() == 'tomorrow' else 2)
    if match['wd']:
        day, lead = days.index(match['wd'][:3].lower()), (match['lead'] or '').lower()
        if lead == 'last':
            return today - timedelta(days=(today.weekday() - day) % 7 or 7)
        if match['tail'] or lead.startswith('next week'):
            return today + timedelta(days=7 - today.weekday() + day)
        ahead = (day - today.weekday()) % 7
        return None if not ahead or lead == 'next' and day > today.weekday() else today + timedelta(days=ahead)
    if match['dom3']:
        found = [day for ahead in range(31) if (day := today + timedelta(days=ahead)).day == int(match['dom3'])]
        return found[0] if found and weekday in (None, found[0].weekday()) else None
    year = match['year'] or match['year2'] or match['year3'] or match['year4']
    if match['a']:
        a, b = int(match['a']), int(match['b'])
        pairs = {(a, b)} if american else {(a, b), (b, a)}
    elif match['dom4']:
        pairs = {(int(match['mon4']), int(match['dom4']))}
    else:
        pairs = {(order.index((match['mon'] or match['mon2'])[:3].lower()) + 1, int(match['dom'] or match['dom2']))}
    found = set()
    for month, dom in pairs:
        if not 1 <= month <= 12 or not 1 <= dom <= 31:
            continue
        try:
            day = date(int(year) % 100 + 2000, month, dom) if year else nearest(today, month, dom, weekday)
        except ValueError:
            continue
        if day and weekday in (None, day.weekday()):
            found.add(day)
    return found.pop() if len(found) == 1 else None


def spell(hour, minute, half, zero=False):
    """hh:mm, or None when morning and afternoon are both possible."""
    if half:
        return f"{hour % 12 + 12 * (half.lower() == 'pm'):02d}:{minute or '00'}" if 1 <= hour <= 12 else None
    if hour > 23 or minute is None:
        return None
    return f'{hour:02d}:{minute}' if hour >= 8 or zero else None


def at(match):
    if match['noon']:
        return '12:00'
    hour, minute = int(match['h']), match['m'] or match['m3'] or ('00' if re.search(r'\dh', match[0]) else None)
    half, end = match['ap'], match['ap2']
    if not half and end and match['h2']:
        # "11-1pm" starts in the morning, "2-3pm" does not
        first, last = hour % 12, int(match['h2']) % 12
        half = end if (first, int(minute or 0)) < (last, int(match['m2'] or 0)) else 'am' if end.lower() == 'pm' else 'pm'
    return spell(hour, minute, half, match['h'].startswith('0'))


def tokens(line, today, american):
    """The dates, times and zones of a sentence in order, as (kind, start, end, value). A value of None is a date or time that
    could be read two ways."""
    found, held = [], None
    for match in dates.finditer(line):
        if match['wd'] and len(match['wd']) < 5 and not match['wd'][0].isupper() and match['wd'].lower() in ('mon', 'wed', 'sat', 'sun', 'fri', 'tue', 'thu'):
            continue
        bare = match['wd'] and not match['lead'] and not match['tail']
        if held and re.fullmatch(r'[\s,(]*(?:the\s+)?', line[held.end():match.start()]) and not match['wd']:
            value = resolve(match, today, days.index(held['wd'][:3].lower()), american)
            found[-1] = ('date', held.start(), match.end(), value)
        elif bare and found and re.fullmatch(r'\s*[,(]\s*', line[found[-1][2]:match.start()]):
            kind, start, _, value = found[-1]
            found[-1] = (kind, start, match.end(), value if value and value.weekday() == days.index(match['wd'][:3].lower()) else None)
        else:
            found.append(('date', match.start(), match.end(), resolve(match, today, None, american)))
        held = match if bare else None
    taken = [(start, end) for _, start, end, _ in found]
    for match in clock.finditer(line):
        whole = match['noon'] or match['ap'] or match['ap2'] or match['m'] or match['m3'] or re.fullmatch(r'\d{1,2}h', match[0].strip())
        if whole and not any(start < match.end() and match.start() < end for start, end in taken):
            window = re.search(r'\b(?:between(?:\b[^.!?]{0,20}\band)?|after|before|until|any ?time|from)\s*$', line[:match.start()], re.I) and not (match['h2'] and re.search(r'from\s*$', line[:match.start()], re.I))
            finish = match.start() + len(match[0].rstrip())
            found.append(('time', match.start(), finish, None if window else at(match)))
    for match in zone.finditer(line):
        near = any(kind == 'time' and re.fullmatch(r'[\s,(]*', line[end:match.start()]) for kind, _, end, _ in found)
        if near or match['iana'] or match['name'] or match['code'] and match['code'].isupper():
            found.append(('zone', match.start(), match.end(), anywhere(match)))
    return sorted(found, key=lambda token: token[1])


def slots(text, subject, today, moving=False):
    """The days and times a message proposes, as (day, time, zone) with None for what it leaves open."""
    lines = [line for line in [*([subject] if subject else []), *sentences(text)] if not past.search(line)]
    american = any(token[0] == 'zone' and token[3].startswith('America/') for line in lines for token in tokens(line, today, False))
    everywhere, found, day, unsure = set(), [], None, False
    for line in lines:
        row = tokens(line, today, american)
        everywhere |= {value for kind, _, _, value in row if kind == 'zone'}
        spots = [token for token in row if token[0] == 'date']
        skip = set()
        for left, right in zip(spots, spots[1:]):
            between = line[left[2]:right[1]]
            if re.fullmatch(r'\s*(?:-|–|—|to|through|thru|until|and)\s*', between, re.I):
                if moving and re.search(r'\bfrom\s*$', line[:left[1]], re.I):
                    skip.add(left)
                elif not re.search('and', between) or re.search(r'\bbetween\s*$', line[:left[1]], re.I):
                    skip |= {left, right}
                    unsure = True
        for token in spots:
            if re.match(r'\s*(?:-|–|—|to|through)\s*\d{1,2}(?:st|nd|rd|th)?\b(?!:|\s*[ap]m)', line[token[2]:], re.I) and token not in skip:
                skip.add(token)
                unsure = True
            elif away.search(line[:token[1]]) or until.search(line[:token[1]]):
                skip.add(token)
        for index, token in enumerate(row):
            kind, start, end, value = token
            if kind == 'date' and token not in skip:
                if value is None:
                    unsure, day = True, None
                elif value >= today:
                    day = token
                    found.append([value, None, None, line])
            elif kind == 'time':
                if until.search(line[:start]) and not day or away.search(line[:start]):
                    continue
                ahead = next((other for other in row[index + 1:] if other[0] == 'date' and other not in skip), None)
                between = line[end:ahead[1]] if ahead else ''
                joined = ahead and re.fullmatch(r'[\s,(]*(?:[A-Za-z]{2,4}\)?)?[\s,]*(?:on|this)\s*' if day else r'.{0,40}', between)
                target = ahead if joined else day
                near = next((other[3] for other in row[index + 1:index + 2] if other[0] == 'zone' and re.fullmatch(r'[\s,(]*', line[end:other[1]])), None)
                on = target[3] if target else None
                if target and on is None or on and on < today:
                    continue
                if value is None:
                    unsure = True
                found.append([on, value, near, line])
    only = everywhere.pop() if len(everywhere) == 1 else None
    rows = []
    for on, time, near, line in found:
        row = (on, time, (near if near is not None else only) if time else None)
        if row not in [known for known, _ in rows]:
            rows.append((row, line))
    rows = [(row, line) for row, line in rows if not any(row != other and all(a is None or a == b for a, b in zip(row, other)) for other, _ in rows)]
    unique, moments = [], set()
    for (on, time, near), line in rows:
        key = datetime.fromisoformat(f'{on}T{time}').replace(tzinfo=ZoneInfo(near)).timestamp() if on and time and near else (on, time, near)
        if key not in moments:
            moments.add(key)
            unique.append(dict(date=on.isoformat() if on else '', time=time or '', zone=near or '', source=line))
    return unique, unsure


def due(text, subject, today):
    """The one day something must be done by, or '' when the message gives none, several or an unclear one."""
    found, source = set(), ''
    for line in [*([subject] if subject else []), *sentences(text)]:
        for kind, start, _, value in tokens(line, today, bool(re.search(r'\b[ECMP][SD]?T\b', line))):
            if kind == 'date' and until.search(line[:start]):
                found.add(value)
                source = line
        for match in [*lasting.finditer(line), *allowed.finditer(line)]:
            count, unit = int(numbers.get(match[1].lower(), match[1])), match[3].lower()
            if unit == 'hour' and count < 24:
                continue
            day, left = today, count // 24 if unit == 'hour' else count * 7 if unit == 'week' else count
            while left:
                day += timedelta(days=1)
                left -= not match[2] or day.weekday() < 5
            found.add(day)
            source = line
    day = found.pop() if len(found) == 1 else None
    return (day.isoformat(), source) if day and day >= today else ('', source)


rounds = [('onsite', r"\bon-?site\b|final (?:round|interview)|panel"), ('system_design', r"system[- ]design|architecture (?:interview|round)"),
          ('technical', r"technical|coding|pair programming|programming|whiteboard"), ('behavioral', r"behaviou?ral|culture|values"),
          ('hiring_manager', r"hiring manager"),
          ('recruiter_screen', r"recruiter (?:screen|call|interview)|phone screen|screening|intro\w* (?:call|chat)|initial (?:call|chat|interview)|first interview|with (?:the |our )?(?:recruiter|hr)\b")]


def round_kind(text, subject, evidence):
    """The interview round a message names: from the sentence that shows the interview, then the subject, then the rest."""
    for part in (evidence, subject, ' '.join(sentences(text))):
        for kind, pattern in rounds:
            if re.search(pattern, part or '', re.I):
                return kind
    return ''


def change(text, subject, today):
    """'cancel' when an interview is called off, 'move' when another time replaces the agreed one, else 'new'."""
    lines = [subject, *sentences(text)]
    if any(dropped.search(line) and not condition.search(line) for line in lines):
        return 'move' if slots(text, subject, today, True)[0] else 'cancel'
    return 'move' if any(moved.search(line) and not condition.search(line) for line in lines) else 'new'


def sent_at(value):
    """A Date header or an ISO time as a datetime, or None."""
    for read in (datetime.fromisoformat, parsedate_to_datetime):
        try:
            return read(value)
        except (TypeError, ValueError):
            pass
    return None
