import base64
import ctypes
import json
import re
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from threading import Lock
from xml.sax.saxutils import escape

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

import paths
import quality
import user

folder = Path('resume-history')
# PDFium is not thread-safe: every use of it holds this
pdf_lock = Lock()
navy = '#142D43'
teal = '#006962'


def master_pdf():
    """The newest master's PDF beside the data, named for the user."""
    return Path(user.file_stem('Resume') + '.pdf')


def save_file(path, content):
    tmp = path.with_suffix('.tmp')
    tmp.write_bytes(content)
    tmp.replace(path)


def record(number, document, label, content, request_id=None):
    entry = dict(number=number, label=label, created=datetime.now(timezone.utc).isoformat(),
                 document=document, requestId=request_id)
    save_file(folder / f'{number}.pdf', content)
    save_file(folder / f'{number}.json', json.dumps(entry, ensure_ascii=False, indent=2).encode())
    save_file(master_pdf(), content)
    return entry


def bootstrap():
    """Seeds version 1 from the private original when there is one; a clean clone starts with no versions."""
    folder.mkdir(exist_ok=True)
    if not (folder / '1.json').exists() and Path('original.json').exists() and master_pdf().exists():
        record(1, json.loads(Path('original.json').read_text()), 'Original résumé', master_pdf().read_bytes())


class Missing(FileNotFoundError):
    pass


def latest():
    if not (numbers := versions()):
        raise Missing('no master résumé')
    return numbers[0]


def versions():
    return sorted((int(p.stem) for p in folder.glob('*.json')), reverse=True)


def read(number):
    return json.loads((folder / f'{number}.json').read_text())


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
    past 0.15 em); boxes are measured from the top of the page."""
    text_page = page.get_textpage()
    text, height = text_page.raw, page.get_height()
    order = {address(item.raw): n for n, item in enumerate(page.get_objects())}
    box, x, y, name = pdfium_c.FS_RECTF(), ctypes.c_double(), ctypes.c_double(), ctypes.create_string_buffer(128)
    found, end = [], None
    for i in range(pdfium_c.FPDFText_CountChars(text)):
        if pdfium_c.FPDFText_IsGenerated(text, i):
            continue
        pdfium_c.FPDFText_GetLooseCharBox(text, i, box)
        pdfium_c.FPDFText_GetCharOrigin(text, i, x, y)
        pdfium_c.FPDFText_GetFontInfo(text, i, name, len(name), None)
        size, char = pdfium_c.FPDFText_GetFontSize(text, i), chr(pdfium_c.FPDFText_GetUnicode(text, i))
        key = name.value, size, y.value
        if end and end[0] == key and abs(gap := (x.value - end[1]) / size) < 0.8:
            span = found[-1][1]
            span['text'] += ' ' * (gap > 0.15) + char
            span['box'][2] = box.right
        else:
            found.append((order[address(pdfium_c.FPDFText_GetTextObject(text, i))],
                          dict(text=char, box=[x.value, height - box.top, box.right, height - box.bottom], size=size,
                               font=name.value.decode())))
        end = key, box.right
    return [span for _, span in sorted(found, key=lambda item: item[0])]


def preview(number=None):
    numbers = versions()
    number = number or numbers[0]
    entry = read(number)
    entry['latest'] = numbers[0]
    entry['history'] = [{k:v for k,v in read(n).items() if k != 'document'} for n in numbers]
    with pdf_lock, pdfium.PdfDocument(folder / f'{number}.pdf') as file:
        page = file[0]
        entry['image'] = page_image(page)
        entry['lines'] = [span for span in spans(page) if span['text'].strip()]
    return entry


# none ship (trademarks): a user who wants them drops <Skill>.png files into DATA_DIR/skill-logos/
logos = {p.stem:p for p in paths.config('skill-logos').glob('*.png')}


def skill_logo(match):
    name = match.group()
    return f'<img src="{logos[name]}" width="9" height="9" valign="-1"/> {name}' if name in logos else name


def draw(doc, boxes=None):
    """The page and the points left above the bottom margin, negative when the content runs past it. Given a list,
    boxes gets each editor line's address and its [left, top, right, bottom] on the page, in points from the top left."""
    buf = BytesIO()
    canvas = Canvas(buf,pagesize=(612,792))
    canvas.setTitle(doc['name']+' | Résumé')
    y = 749

    def place(key, left, top, right, bottom):
        if boxes is not None and key:
            boxes.append(dict(line=key, box=[round(v, 1) for v in (left, 792-top, right, 792-bottom)]))

    def text(value, size, bold=False, color=navy, x=40, width=532, show_logos=False, key=None):
        nonlocal y
        markup = re.sub(r'&lt;(/?[bi])&gt;',r'<\1>',escape(value))
        if show_logos:
            markup = re.sub(r'\b\w+\b', skill_logo, markup)
        style = ParagraphStyle('resume',fontName='Helvetica-Bold' if bold else 'Helvetica',
                               fontSize=size,leading=max(14,size+2),textColor=color)
        para = Paragraph(markup,style)
        _,height = para.wrap(width,792)
        para.drawOn(canvas,x,y+size-height)
        place(key, x, y+size, x+max(para.getActualLineWidths0(), default=0), y+size-height)
        y -= height

    text(doc['name'],26,True)
    y += 9
    text(doc['headline'],12,True,teal,key='headline')
    y -= 6
    x = 40
    canvas.setFont('Helvetica',10.2)
    for i,(label,url) in enumerate(doc['contact']):
        width=canvas.stringWidth(label,'Helvetica',10.2)
        place(f'contact.{i}', x, y+10, x+width, y-3)
        if x+width>574:
            raise ValueError('Contact row exceeds page width')
        canvas.setFillColor(teal if url else navy)
        canvas.drawString(x,y,label)
        if url:
            if not url.startswith(('https://','mailto:','tel:')):
                raise ValueError('Unsupported contact URL')
            canvas.linkURL(url,(x,y-2,x+width,y+11))
        x+=width+16
    y-=21
    text(doc['summary'],10.6,key='summary')
    for s,section in enumerate(doc['sections']):
        y-=14
        text(section['title'],10,True,teal)
        canvas.setStrokeColor('#AAC7C6')
        canvas.line(40,y+9,572,y+9)
        y-=8
        for b,block in enumerate(section['blocks']):
            if block['kind']=='role':
                date=block['date']
                canvas.setFont('Helvetica',10)
                canvas.setFillColor(navy)
                canvas.drawRightString(572,y,date)
                place(f'{s}.{b}.date', 572-canvas.stringWidth(date,'Helvetica',10), y+10, 572, y-3)
                text(block['text'],11.6,True,width=522-canvas.stringWidth(date,'Helvetica',10),key=f'{s}.{b}')
                y-=2
            elif block['kind']=='line':
                text(block['text'],14,True,key=f'{s}.{b}')
                y-=3
            else:
                bullet=block.get('bullet')
                if bullet:
                    canvas.setFillColor(teal)
                    canvas.setFont('Helvetica',11)
                    canvas.drawString(40,y,'•')
                skills = section['title']=='TECHNICAL SKILLS'
                text(block['text'],10 if skills else 10.6,x=53 if bullet else 40,width=518 if bullet else 532,
                     show_logos=skills and section.get('logos'),key=f'{s}.{b}')
                y-=1 if skills else 3
    canvas.save()
    return buf.getvalue(),y-9


def render(doc):
    content,room=draw(doc)
    if room<0:
        raise ValueError('Content exceeds one page. Shorten the edit and retry.')
    return content


def text_field(value, limit=5000):
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError('text')
    return value


limits = dict(name=80, headline=200, summary=800, label=120, url=300, title=60, text=600, date=60)
schemes = ('https://', 'mailto:', 'tel:')


def problems(doc):
    """Fields of a cleaned document the page cannot take: over their length limit, or a link the renderer refuses."""
    fields = [('name', doc['name'], 'name'), ('headline', doc['headline'], 'headline'), ('summary', doc['summary'], 'summary')]
    for i, (label, url) in enumerate(doc['contact']):
        fields += [(f'contact.{i}', label, 'label'), (f'contact.{i}.url', url, 'url')]
    for s, section in enumerate(doc['sections']):
        fields.append((f'section.{s}', section['title'], 'title'))
        for b, block in enumerate(section['blocks']):
            fields += [(f'{s}.{b}', block['text'], 'text'), (f'{s}.{b}.date', block['date'], 'date')]
    found = [dict(at=at, text=f'Too long: {len(value)} of {limits[kind]} characters')
             for at, value, kind in fields if len(value) > limits[kind]]
    return found + [dict(at=f'contact.{i}.url', text='A link must start with https://, mailto: or tel:')
                    for i, (_, url) in enumerate(doc['contact']) if url and not url.startswith(schemes)]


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
        sections.append(dict(title=text_field(section.get('title')), blocks=blocks))
    return dict(name=text_field(doc.get('name')), headline=text_field(doc.get('headline')), contact=contact,
                summary=text_field(doc.get('summary')), sections=sections)


def publish(item):
    latest=max(versions(),default=0)
    if item['base']!=latest:
        raise FileExistsError('Version changed. Reload the latest résumé.')
    if 'restore' in item:
        number=int(item['restore'])
        document=read(number)['document']
        content=(folder / f'{number}.pdf').read_bytes()
        label=f'Restored version {number}'
    else:
        document=clean(item['document'])
        label=text_field(item['label'],80).strip()
        if not label:
            raise ValueError('label')
        violations=[problem['text'] for problem in problems(document)]+quality.check(document)
        if violations:
            raise quality.Rejected(violations)
        content=render(document)
    return record(latest+1,document,label,content,item.get('requestId'))
