import re
from datetime import datetime, timezone

import pypdfium2 as pdfium

import db
import editor
import resume

route = re.compile(r'/studio/(layout|target|edit)')
shown = 200
grace = 2


def layout(doc):
    """Each editor line with its text and box on the page, and the page's text spans for a selectable text layer. The second
    page is measured as if it were below the first."""
    boxes = []
    try:
        content, _ = resume.draw(doc, boxes)
    except ValueError:
        return dict(lines=[], spans=[])
    placed = {box['line']: box['box'] for box in boxes}
    lines = [dict(line=at, kind=kind, text=text, box=placed[at]) for at, kind, text in editor.lines(doc) if at in placed]
    with resume.pdf_lock, pdfium.PdfDocument(content) as pdf:
        spans = [dict(text=span['text'], box=[round(v + 792 * n * (i % 2), 1) for i, v in enumerate(span['box'])], size=round(span['size'], 2),
                      bold='Bold' in span['font'])
                 for n, page in enumerate(pdf) for span in resume.spans(page) if span['text'].strip()]
    return dict(lines=lines, spans=spans)


def covered(lines, rects):
    """The lines a drawn box or the rectangles of a text selection reach into by more than a grazing edge."""
    def overlaps(box, rect):
        return (min(box[2], rect[2]) - max(box[0], rect[0]) > grace
                and min(box[3], rect[3]) - max(box[1], rect[1]) > min(grace, (box[3] - box[1]) / 3))
    return [line for line in lines if any(overlaps(line['box'], rect) for rect in rects)]


def rectangles(value):
    if not isinstance(value, list) or not 0 < len(value) <= 200:
        raise ValueError('boxes')
    rects = []
    for rect in value:
        if not (isinstance(rect, list) and len(rect) == 4 and all(isinstance(v, (int, float)) for v in rect)):
            raise ValueError('boxes')
        left, top, right, bottom = rect
        rects.append([min(left, right), min(top, bottom), max(left, right), max(top, bottom)])
    return rects


def history():
    return db.rows('studio_edits', 'ORDER BY _order LIMIT ?', shown)


def record(entry):
    """Newest first: each edit goes in front of the ones before it."""
    with db.transaction() as connection:
        first = connection.execute('SELECT min(_order) FROM studio_edits').fetchone()[0] or 0
        db.put('studio_edits', entry, _order=first - 1)


def edit(item):
    doc = resume.clean(item.get('document'))
    targeted, label, base = item.get('lines'), item.get('target'), item.get('base')
    known = {at for at, _, _ in editor.lines(doc)}
    if not (isinstance(targeted, list) and len(targeted) <= 60 and all(isinstance(at, str) and at in known for at in targeted)
            and isinstance(label, str) and len(label) <= 400 and isinstance(base, int) and not isinstance(base, bool)):
        raise ValueError('edit')
    found, status = editor.edit(dict(document=doc, instruction=item.get('instruction'), lines=targeted))
    entry = dict(created=datetime.now(timezone.utc).isoformat(), base=base, target=label or 'Whole résumé', lines=targeted,
                 instruction=item['instruction'].strip(), status=status, note=found.get('note') or found.get('reason'),
                 changes=[dict(op=change['op'], line=change['line'], before=change['before'], after=change['after'], issues=change['issues'])
                          for change in found.get('changes', [])])
    record(entry)
    print('[studio] edit base', base, 'lines', len(targeted), 'status', status, 'changes', len(entry['changes']))
    return dict(found, entry=entry), status


def get(url):
    if url == '/studio/history':
        return history(), 200


def post(url, item):
    kind = route.fullmatch(url).group(1)
    if kind == 'edit':
        return edit(item)
    doc = resume.clean(item.get('document'))
    found = layout(doc)
    if kind == 'layout':
        return found, 200
    return dict(lines=[line['line'] for line in covered(found['lines'], rectangles(item.get('boxes')))]), 200
