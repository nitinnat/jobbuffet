import base64
import ctypes
import math
import os
import re
import unicodedata
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from threading import Lock
from xml.sax.saxutils import escape

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

import db
import importer
import paths
import quality
import script
import user

folder = Path('resumes')
# PDFium is not thread-safe: every use of it holds this
pdf_lock = Lock()
navy = '#142D43'
teal = '#006962'


def master_pdf():
    """The newest master's PDF beside the data, named for the user."""
    return Path(user.file_stem('Resume') + '.pdf')


def save_file(path, content):
    tmp = path.with_suffix('.tmp')
    with open(tmp, 'wb', opener=lambda name, flags: os.open(name, flags, 0o600)) as file:
        file.write(content)
        file.flush()
        os.fsync(file.fileno())
    paths.replace(tmp, path)


class Damaged(Exception):
    """A stored PDF that is missing or no longer the file that was saved."""


@contextmanager
def keeping(name, content):
    """A transaction that adds a PDF along with what refers to it. The file is in place before the commit, and is removed
    when that fails."""
    path, written = folder / name, False
    try:
        with db.transaction() as connection:
            connection.execute('INSERT INTO pdfs VALUES (?, ?)', (name, sha256(content).hexdigest()))
            folder.mkdir(exist_ok=True)
            save_file(path, content)
            written = True
            yield
    except BaseException:
        if written:
            path.unlink()
        raise


def stored(name):
    row = db.connect().execute('SELECT sha256 FROM pdfs WHERE file = ?', (name,)).fetchone()
    path = folder / name
    if not row or not path.exists():
        raise Damaged(f'The file {path} is missing. Copy it back from the latest folder in backups/daily.')
    if sha256(content := path.read_bytes()).hexdigest() != row['sha256']:
        raise Damaged(f'The file {path} is not the one that was saved. Copy it back from the latest folder in backups/daily.')
    return content


def discard(name):
    """Deletes a PDF unless a version or an application still refers to it. Call it once the change that let go of it is
    committed."""
    with db.transaction() as connection:
        gone = connection.execute('''DELETE FROM pdfs WHERE file = :name AND file NOT IN (
            SELECT _pdf FROM resume_versions WHERE _pdf NOTNULL UNION SELECT resumePdf FROM lead_events WHERE resumePdf NOTNULL
            UNION SELECT file || '.pdf' FROM lead_resumes WHERE file NOTNULL
            UNION SELECT json_extract(_extra, '$.uploaded.file') || '.pdf' FROM leads WHERE json_extract(_extra, '$.uploaded.file') NOTNULL)''', dict(name=name)).rowcount
    if gone:
        (folder / name).unlink(missing_ok=True)


def record(number, document, label, content, request_id=None):
    entry = dict(number=number, label=label, created=datetime.now(timezone.utc).isoformat(),
                 document=document, requestId=request_id)
    name = f'master-{number}.pdf'
    with keeping(name, content):
        db.put('resume_versions', entry, _pdf=name)
    save_file(master_pdf(), content)
    return entry


def bootstrap():
    """Seeds version 1 from the private original when there is one; a clean clone starts with no versions."""
    if not versions() and (original := importer.document('original')) and master_pdf().exists():
        record(1, original, 'Original résumé', master_pdf().read_bytes())


class Missing(FileNotFoundError):
    pass


def latest():
    if not (numbers := versions()):
        raise Missing('no master résumé')
    return numbers[0]


def versions():
    return [row['number'] for row in db.connect().execute('SELECT number FROM resume_versions ORDER BY number DESC').fetchall()]


def read(number):
    if not (found := db.rows('resume_versions', 'WHERE number = ?', number)):
        raise FileNotFoundError(f'no master version {number}')
    return found[0]


def pdf(number):
    """The exact PDF saved with a master version."""
    row = db.connect().execute('SELECT _pdf FROM resume_versions WHERE number = ?', (number,)).fetchone()
    if not row['_pdf']:
        raise Damaged(f'Master version {number} was imported without its PDF.')
    return stored(row['_pdf'])


def page_image(page):
    buf = BytesIO()
    page.render(scale=2).to_pil().save(buf, 'png')
    return base64.b64encode(buf.getvalue()).decode()


def page_images(content):
    with pdf_lock, pdfium.PdfDocument(content) as document:
        return [page_image(page) for page in document]


def address(handle):
    return ctypes.cast(handle, ctypes.c_void_p).value


def spans(page):
    """Runs of text in one font on one baseline, in content-stream order, bridging a gap under 0.8 em (with a space
    past 0.15 em), or the same from right to left; boxes are measured from the top of the page."""
    text_page = page.get_textpage()
    text, height = text_page.raw, page.get_height()
    order = {address(item.raw): n for n, item in enumerate(page.get_objects())}
    box, x, y, name = pdfium_c.FS_RECTF(), ctypes.c_double(), ctypes.c_double(), ctypes.create_string_buffer(128)
    found, end = [], None
    for i in range(pdfium_c.FPDFText_CountChars(text)):
        # a character made up between two right-to-left words belongs to no text of the page
        if pdfium_c.FPDFText_IsGenerated(text, i) or not (item := address(pdfium_c.FPDFText_GetTextObject(text, i))):
            continue
        pdfium_c.FPDFText_GetLooseCharBox(text, i, box)
        pdfium_c.FPDFText_GetCharOrigin(text, i, x, y)
        pdfium_c.FPDFText_GetFontInfo(text, i, name, len(name), None)
        size, char = pdfium_c.FPDFText_GetFontSize(text, i), chr(pdfium_c.FPDFText_GetUnicode(text, i))
        key = name.value, size, y.value
        gaps = [(x.value - end[2]) / size, (end[1] - box.right) / size] if end and end[0] == key else []
        if gaps and (min(map(abs, gaps)) < 0.8 or (x.value, box.right) == end[1:]):
            span, gap = found[-1][1], min(gaps, key=abs)
            # letters that share one shape share its box
            apart = gap > 0.15 and (x.value, box.right) != end[1:] and not unicodedata.combining(char)
            span['text'] += ' ' * apart + char
            span['box'][0], span['box'][2] = min(span['box'][0], x.value), max(span['box'][2], box.right)
        else:
            found.append((order[item],
                          dict(text=char, box=[x.value, height - box.top, box.right, height - box.bottom], size=size,
                               font=name.value.decode())))
        end = key, x.value, box.right
    for _, span in found:
        # PDFium gives the two halves of an emoji apart
        span['text'] = span['text'].encode('utf-16', 'surrogatepass').decode('utf-16', 'replace')
    return [span for _, span in sorted(found, key=lambda item: item[0])]


def preview(number=None):
    numbers = versions()
    number = number or numbers[0]
    entry = read(number)
    entry['latest'] = numbers[0]
    entry['history'] = [{k:v for k,v in row.items() if k != 'document'} for row in db.rows('resume_versions', 'ORDER BY number DESC')]
    entry['images'] = page_images(pdf(number))
    return entry


# none ship (trademarks): a user who wants them drops <Skill>.png files into DATA_DIR/skill-logos/
logos = {p.stem:p for p in paths.config('skill-logos').glob('*.png')}


def skill_logo(match):
    name = match.group()
    return f'<img src="{logos[name]}" width="9" height="9" valign="-1"/> {name}' if name in logos else name


def contact_width(contact):
    return sum(stringWidth(label, 'Helvetica', 10.2) for label, _ in contact) + 16*(len(contact)-1)


def heading(section):
    """What a section is called on the page. `title` stays what it was made with, since targets and tailoring find it by that."""
    return section.get('name', section['title'])


def filled(block):
    return bool(tag.sub('', block['text']).strip() or block['kind'] == 'role' and block.get('date', '').strip())


# how the page is set, from the roomy default to the tightest: side margins, line height, the share of the default spacing
# and the share of the default text size. Body text is 10.6 pt at first; nothing is ever set under `smallest`
looks = tuple(dict(margin=margin, lead=lead, gap=gap, size=size) for margin, lead, gap, size in (
    (40, 14, 1, 1), (40, 13.3, .8, 1), (40, 12.6, .6, 1), (36, 12.6, .6, 1), (32, 12.6, .5, 1),
    (32, 12, .5, .96), (32, 11.8, .5, .925), (32, 11.4, .5, .89), (32, 11, .5, .85)))
smallest = 9
body = 10.6
most_pages = 2
bottom = 9
counts = {1: 'one page', 2: 'two pages'}


def layout(doc):
    return dict(pages=1, tight=0) | doc.get('layout', {})


def laid(doc, **changes):
    """The document with its layout changed; the default layout is no layout at all, as in every document made before."""
    found = layout(doc) | changes
    doc = {key: value for key, value in doc.items() if key != 'layout'}
    return dict(doc, layout=found) if found != layout({}) else doc


def draw(doc, boxes=None, loose=None):
    """The PDF and the points left above the bottom margin of its last page, negative when the content runs past the pages
    the document may have. Given a list, boxes gets each editor line's address, its [left, top, right, bottom] in points
    from the top left, each page below the one before it, and how many rows it takes; loose gets the lines of a script
    without spaces whose rows may end inside a word."""
    buf = BytesIO()
    canvas = Canvas(buf,pagesize=(612,792))
    canvas.setTitle(doc['name']+' | Résumé')
    chosen = layout(doc)
    look = looks[chosen['tight']]
    left, gap = look['margin'], look['gap']
    right = 612-left
    wide = right-left
    y, page = 749, 1
    # a résumé the standard fonts print is drawn with them alone, as it always was
    speech = spoken(doc)
    mirrored = bool(speech and speech.right)

    def pt(size):
        return max(smallest,size*look['size'])

    def other(value):
        return speech and (mirrored or not script.latin(value))

    def measure(value, size):
        return script.Text(value,size,speech,marked=False).widths[0] if other(value) else canvas.stringWidth(value,'Helvetica',size)

    def label(value, x, size, width):
        """Draws a short text of this width with its left edge at x."""
        if other(value):
            script.Text(value,size,speech,marked=False).draw(canvas,x,y,width)
        else:
            canvas.drawString(x,y,value)

    def side(x, width=0):
        """The left edge of something this wide that starts at x, on a page that runs from the right when the résumé does."""
        return 612-x-width if mirrored else x

    def place(key, x0, top, x1, end, rows=1):
        if boxes is not None and key:
            boxes.append(dict(line=key, rows=rows, box=[round(v, 1) for v in (x0, 792*page-top, x1, 792*page-end)]))

    def made(value, size, bold=False, color=navy, width=wide, show_logos=False):
        size = pt(size)
        markup = re.sub(r'&lt;(/?[bi])&gt;',r'<\1>',escape(value))
        if show_logos:
            markup = re.sub(r'\b\w+\b', skill_logo, markup)
        if other(value):
            para = script.Text(value,size,speech,bold,width)
            # some scripts reach further up and down than Latin letters
            para.leading = max(look['lead'],size+2,para.above+para.below+.5)
            return para, len(para.rows)*para.leading, size
        style = ParagraphStyle('resume',fontName='Helvetica-Bold' if bold else 'Helvetica',
                               fontSize=size,leading=max(look['lead'],size+2),textColor=color)
        para = Paragraph(markup,style)
        return para, para.wrap(width,792)[1], size

    def text(*args, x=left, key=None, **options):
        nonlocal y
        para, height, size = made(*args, **options)
        if isinstance(para,script.Text):
            if para.loose and loose is not None and key:
                loose.append((key,f'Rows may break inside a word: {para.loose}'))
            canvas.setFillColor(options.get('color',args[3] if len(args)>3 else navy))
            room, widths = options.get('width',wide), para.widths
            para.draw(canvas,side(x,room),y,room,para.leading)
        else:
            para.drawOn(canvas,x,y+size-height)
            widths = para.getActualLineWidths0()
        taken = max(widths, default=0)
        place(key, side(x,taken), y+size, side(x,taken)+taken, y+size-height, len(widths))
        y -= height

    def styled(section, block):
        """How a block's text is set, and the space after it."""
        if block['kind']=='role':
            return dict(size=11.6,bold=True,width=wide-10-measure(block['date'],pt(10))), 2*gap
        if block['kind']=='line':
            return dict(size=14,bold=True), 3*gap
        skills = section['title']=='TECHNICAL SKILLS'
        return dict(size=10 if skills else body,width=wide-14 if block.get('bullet') else wide,
                    show_logos=skills and section.get('logos')), gap if skills else 3*gap

    def tall(section, blocks):
        """The height of the first of these blocks with what may not be parted from it: a heading keeps the first line under it."""
        block = blocks[0]
        options, after = styled(section, block)
        height = made(block['text'],**options)[1]+after
        return height+tall(section, blocks[1:]) if block['kind']!='paragraph' and blocks[1:] else height

    def turned(height):
        """Starts the next page when this height does not fit above the bottom margin and there is a page left."""
        nonlocal y, page
        if page==chosen['pages'] or y-height>=bottom:
            return False
        canvas.showPage()
        y, page = 750, page+1
        return True

    text(doc['name'],26,True)
    # the headline moves up under the name, as far as the letters of the two leave room
    name, headline = made(doc['name'],26,True)[0], made(doc['headline'],12,True)[0]
    y += min(9*look['size'], getattr(name,'leading',pt(26)+2)-getattr(name,'below',5.5)-getattr(headline,'above',8.8)-1)
    text(doc['headline'],12,True,teal,key='headline')
    y -= 6*gap
    x = left
    contact = pt(10.2)
    canvas.setFont('Helvetica',contact)
    for i,(name,url) in enumerate(doc['contact']):
        if not name.strip():
            continue
        width=measure(name,contact)
        if x>left and x+width>right+2:
            x,y=left,y-look['lead']
        at=side(x,width)
        place(f'contact.{i}', at, y+10, at+width, y-3)
        if x+width>right+2:
            raise ValueError('Contact row exceeds page width')
        canvas.setFillColor(teal if url else navy)
        label(name,at,contact,width)
        if url:
            if not url.startswith(('https://','mailto:','tel:')):
                raise ValueError('Unsupported contact URL')
            canvas.linkURL(url,(at,y-2,at+width,y+11))
        x+=width+16
    y-=look['lead']+7*gap
    text(doc['summary'],body,key='summary')
    for s,section in enumerate(doc['sections']):
        if section.get('blank'):
            continue
        rows = [(b,block) for b,block in enumerate(section['blocks']) if filled(block)]
        blocks = [block for _,block in rows]
        title = heading(section)
        if not turned(22*gap+made(title,10,True)[1]+(tall(section,blocks) if blocks else 0)):
            y-=14*gap
        text(title,10,True,teal)
        canvas.setStrokeColor('#AAC7C6')
        canvas.line(left,y+look['lead']-5,right,y+look['lead']-5)
        y-=8*gap
        for n,(b,block) in enumerate(rows):
            if n:
                turned(tall(section,blocks[n:]))
            options, after = styled(section, block)
            key = f'{s}.{b}'
            if block['kind']=='role':
                date=block['date']
                canvas.setFont('Helvetica',pt(10))
                canvas.setFillColor(navy)
                width=measure(date,pt(10))
                at=side(right-width,width)
                label(date,at,pt(10),width)
                place(f'{key}.date', at, y+10, at+width, y-3)
            elif block.get('bullet') and block['kind']=='paragraph':
                canvas.setFillColor(teal)
                canvas.setFont('Helvetica',pt(11))
                canvas.drawString(side(left,canvas.stringWidth('•','Helvetica',pt(11))),y,'•')
            text(block['text'],x=left+13 if block.get('bullet') and block['kind']=='paragraph' else left,key=key,**options)
            y-=after
    canvas.save()
    return buf.getvalue(),y-bottom


def shown(doc):
    """Every text the page shows, without its tags."""
    blocks = [block for section in doc['sections'] for block in section['blocks']]
    return [tag.sub('', value) for value in (
        doc['name'], doc['headline'], doc['summary'], *(label for label, _ in doc['contact']), *(heading(section) for section in doc['sections'] if not section.get('blank')),
        *(block['text'] for block in blocks), *(block['date'] for block in blocks if block['kind']=='role'))]


def spoken(doc):
    """What the résumé needs beyond the standard fonts, or None."""
    words = shown(doc)
    return None if script.simple(''.join(words)) else script.Speech(words)


def measured(doc):
    """What the page holds: the pages used, the rows of text on them, how many rows run past the last page allowed, and
    the rows each line takes."""
    boxes, loose = [], []
    _, room = draw(doc, boxes, loose)
    look = looks[layout(doc)['tight']]
    rows = {box['line']: box['rows'] for box in boxes}
    over = math.ceil(-room/max(look['lead'], max(smallest, body*look['size'])+2)) if room < 0 else 0
    return dict(room=round(room), over=over, pages=min(1+int(max(box['box'][1] for box in boxes)//792), layout(doc)['pages']), line=rows, loose=loose,
                rows=2+sum(not section.get('blank') for section in doc['sections'])+sum(count for at, count in rows.items() if not at.startswith('contact') and not at.endswith('.date')))


def described(doc):
    """The layout in the terms a person knows: pages, body text in points and side margins in inches."""
    found = layout(doc)
    look = looks[found['tight']]
    return dict(found, text=round(max(smallest, body*look['size']), 1), margin=round(look['margin']/72, 2))


def tightened(doc):
    """The document in the first layout, from its own towards the tightest, that holds all of it, else in the tightest."""
    for tight in range(layout(doc)['tight'], len(looks)):
        found = laid(doc, tight=tight)
        if draw(found)[1] >= 0:
            break
    return found


def imported(doc):
    """A document read from a file, allowed the pages it needs: one when it fits there with only its spacing tightened, else two."""
    spacing = [tight for tight, look in enumerate(looks) if (look['margin'], look['size']) == (looks[0]['margin'], 1)]
    try:
        return next((found for pages, steps in ((1, spacing), (most_pages, range(len(looks)))) for tight in steps
                     if draw(found := laid(doc, pages=pages, tight=tight))[1] >= 0), laid(doc, pages=most_pages))
    except ValueError:
        return doc


def overflow(doc):
    return f'Content exceeds {counts[layout(doc)["pages"]]}. Shorten the edit and retry.'


def render(doc):
    content,room=draw(doc)
    if room<0:
        raise ValueError(overflow(doc))
    return content


def text_field(value, limit=5000):
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError('text')
    return value


limits = dict(name=80, headline=200, summary=800, label=120, url=300, title=60, text=600, date=60)
schemes = ('https://', 'mailto:', 'tel:')
pair = re.compile(r'<([bi])>[^<>]*</\1>')
tag = re.compile(r'</?[bi]>')


def fields(doc):
    yield from [('name', doc['name'], 'name'), ('headline', doc['headline'], 'headline'), ('summary', doc['summary'], 'summary')]
    for i, (label, url) in enumerate(doc['contact']):
        yield from [(f'contact.{i}', label, 'label'), (f'contact.{i}.url', url, 'url')]
    for s, section in enumerate(doc['sections']):
        yield f'section.{s}', heading(section), 'title'
        for b, block in enumerate(section['blocks']):
            yield from [(f'{s}.{b}', block['text'], 'text'), (f'{s}.{b}.date', block['date'], 'date')]


def markup(text):
    while pair.search(text):
        text = pair.sub('', text)
    return ['A bold tag is not closed'] if tag.search(text) else []


def links(doc):
    """A contact label whose address or number no longer matches its mailto: or tel: link."""
    for i, (label, url) in enumerate(doc['contact']):
        email = re.search(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+", label)
        # the (0) of "+44 (0)20" is dialled only inside the country
        digits, dialled = re.sub(r'\D', '', label.replace('(0)', '') if '+' in label else label), re.sub(r'\D', '', url)
        if (url.startswith('mailto:') and email and email.group(0).lower() != url[7:].split('?')[0].lower()
                or url.startswith('tel:') and len(digits) >= 7 and not (digits.endswith(dialled) or dialled.endswith(digits))):
            yield dict(at=f'contact.{i}.url', text='The link goes to another address than the one shown')


def unprintable(doc):
    """The characters no font here has: they would print as empty boxes."""
    return [dict(at=at, text=found) for at, value, kind in fields(doc) if kind != 'url' and (found := script.refused(value))]


def missing(doc):
    """What a document lacks to be a résumé at all."""
    if not doc['name'].strip():
        yield dict(at='name', text='Add your name')
    if not any(filled(block) for section in doc['sections'] for block in section['blocks']):
        yield dict(at='0.0' if doc['sections'] and doc['sections'][0]['blocks'] else 'summary', text='Add a job, a school or another entry')
    yield from [dict(at=f'section.{s}', text='Name this section') for s, section in enumerate(doc['sections'])
                if not heading(section).strip() and any(map(filled, section['blocks']))]


def problems(doc):
    """What keeps a cleaned document from being published, whatever its wording. Those marked `stops` keep it from being
    drawn too."""
    found = [dict(at=f'contact.{i}.url', text='A link must be a web address, an email or a phone number', stops=True)
             for i, (_, url) in enumerate(doc['contact']) if url and not url.startswith(schemes)]
    found += [dict(at=at, text=problem, stops=True) for at, value, kind in fields(doc) if kind != 'url' for problem in markup(value)]
    # a long paragraph still draws; the other fields share a row with something and have to be short
    long = [dict(at=at, text=f'Too long: {len(value)} of {limits[kind]} characters') for at, value, kind in fields(doc)
            if kind not in ('headline', 'summary', 'text') and len(value) > limits[kind]]
    return [*missing(doc), *long, *found, *unprintable(doc), *links(doc)]


def clean(doc):
    """An edited document with only the fields the renderer reads, or ValueError."""
    if not isinstance(doc, dict) or not isinstance(doc.get('contact'), list) or not isinstance(doc.get('sections'), list):
        raise ValueError('document')
    if len(doc['contact']) > 8 or len(doc['sections']) > 12:
        raise ValueError('document')
    contact = []
    for item in doc['contact']:
        if not isinstance(item, list) or len(item) != 2:
            raise ValueError('contact')
        contact.append([text_field(item[0]), text_field(item[1])])
    sections = []
    for section in doc['sections']:
        if not isinstance(section, dict) or not isinstance(section.get('blocks'), list) or len(section['blocks']) > 80:
            raise ValueError('section')
        blocks = []
        for block in section['blocks']:
            if not isinstance(block, dict) or block.get('kind') not in ('role', 'line', 'paragraph'):
                raise ValueError('block')
            kept = dict(kind=block['kind'], text=text_field(block.get('text')), date=text_field(block.get('date', '')),
                        bullet=block.get('bullet', False))
            if not isinstance(kept['bullet'], bool) or not isinstance(block.get('core', False), bool):
                raise ValueError('block')
            if 'core' in block:
                kept['core'] = block['core']
            if 'key' in block:
                kept['key'] = text_field(block['key'], 80)
            blocks.append(kept)
        sections.append(dict(title=text_field(section.get('title')), blocks=blocks, **({'name': text_field(section['name'])} if 'name' in section else {}),
                             **({} if any(map(filled, blocks)) else dict(blank=True))))
    chosen = doc.get('layout', {})
    if not isinstance(chosen, dict) or set(chosen) - {'pages', 'tight'} or not all(type(value) is int for value in chosen.values()):
        raise ValueError('layout')
    if not (1 <= chosen.get('pages', 1) <= most_pages and 0 <= chosen.get('tight', 0) < len(looks)):
        raise ValueError('layout')
    return laid(dict(name=text_field(doc.get('name')), headline=text_field(doc.get('headline')), contact=contact,
                     summary=text_field(doc.get('summary')), sections=sections), **chosen)


def publish(item):
    latest=max(versions(),default=0)
    if item['base']!=latest:
        raise FileExistsError('Version changed. Reload the latest résumé.')
    if 'restore' in item:
        number=int(item['restore'])
        document=read(number)['document']
        content=pdf(number)
        label=f'Restored version {number}'
    else:
        document=clean(item['document'])
        for section in document['sections']:
            section['blocks']=[block for block in section['blocks'] if filled(block)]
        label=text_field(item['label'],80).strip()
        if not label:
            raise ValueError('label')
        violations=[problem['text'] for problem in problems(document)]
        if violations:
            raise quality.Rejected(violations)
        content,room=draw(document)
        if room<0:
            raise quality.Rejected([overflow(document)])
    return record(latest+1,document,label,content,item.get('requestId'))
