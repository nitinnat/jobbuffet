import re
import shutil
from datetime import datetime
from pathlib import Path

import db
import importer

folder = Path('backups/daily')
kept = 14


def daily(now=None):
    """One folder a day that mirrors the data directory: the database, the résumé PDFs and the JSON of the stores not in the
    database yet. Settings with API keys, sign-ins, models and research downloads are never in it."""
    day = folder / f'{now or datetime.now():%Y-%m-%d}'
    if day.exists():
        return False
    partial = day.with_suffix('.partial')
    shutil.rmtree(partial, ignore_errors=True)
    db.copy(partial / db.file)
    for path in [*Path('resumes').glob('*.pdf'), *(path for name, found in importer.stores.items() if not found.ported for path in importer.matching(name))]:
        (partial / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, partial / path)
    partial.rename(day)
    for old in sorted(path for path in folder.iterdir() if re.fullmatch(r'\d{4}-\d\d-\d\d', path.name))[:-kept]:
        shutil.rmtree(old)
    print('[backup] saved', day)
    return True
