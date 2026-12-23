# Data

Everything you create is in one folder, `DATA_DIR`. The app is moving it from JSON files into one SQLite database, store by store.

| In `DATA_DIR` | What it is |
| --- | --- |
| `jobbasaur.db` | the database |
| `*.json`, `resume-history/`, `vetted/`, `applications/` | stores not in the database yet, and the originals of those that are; the app never changes or deletes an original |
| `resumes/` | résumé PDFs; the `pdfs` table holds each file's name and SHA-256 |
| `uploads/`, `models/`, `research/` | imported files, speech models, downloads |
| `llm-settings.json` | provider settings and API keys; never in the database or a backup |
| `backups/` | `daily/<date>/`, and a copy of the database from before each migration, setup save or immigration change |
| `sources.json`, `sponsors.json`, ... | your own version of a list shipped in `defaults/` |

## Tables

`backend/migrations/` is the schema. A column holds the JSON field of the same name, and `NULL` means the field is absent. Columns starting with `_` belong to the table: `_id` is the key of a JSON map, `_order` the place in a list, `_extra` every field without a column. A dict written with `db.put` comes back equal from `db.rows`.

| Store | Tables |
| --- | --- |
| Leads (in the database) | `leads`, `lead_events`, `lead_interviews`, `lead_resumes` |
| Openings (in the database) | `openings`, `openings_excluded`, `openings_sources`, `posting_details`, `decisions`, document `feed` |
| AI (in the database) | `judgments`, `screens`, `cascade_reads`, `usage` |
| People and companies | `connections`, `conversations`, `team_reads`, `companies`, `contacts`, `captures`, document `network` |
| Form answers (in the database) | `answer_drafts`, `answer_edits` |
| Preparation | `prep_stories`, `prep_companies`, `prep_practice`, `prep_questions` |
| Company reports (in the database) | `reports` |
| Résumé (in the database) | `resume_versions`, `resume_layers`, `studio_edits`, `pdfs`, document `original` |
| Settings | `documents`: preferences, profile, resume-targets, portfolio, insights-inputs, voice-settings |
| Research (imported from its files) | `research_jobs`, `community_notes`; not shown yet: `research_sources`, `research_updates`, `feedback`, `opportunity_evidence` |

## Résumé PDFs

A row of `pdfs` names a file in `resumes/` and holds its SHA-256. `resume.keeping` writes the file and then commits the row together with what refers to it, and removes the file if that fails, so a row never lacks its PDF. `resume.stored` checks the hash on every read: a file that is missing or altered is an error that names it, and is never served.

- `master-<number>.pdf` is a master version, exactly as published. `resume_versions._pdf` names it.
- `<hash>.pdf` is the résumé sent with one application. `lead_events.resumePdf` on its `applied` event names it, and `lead_resumes` holds its file name, target and master version and the posting as it was. Undoing the application or deleting the role deletes it, unless something else refers to it.

Versions of a target's or a role's own edits are rows of `resume_layers`; their PDFs are rendered when asked for.

## Importing

A store marked `ported` in `backend/importer.py` is imported when the database is first opened, in one transaction, and never again. If its file cannot be read nothing is imported, and every request that needs the database reports the file until it is fixed. Until a store is ported its JSON is what the app reads and writes.

The research files are input: another program writes them, and the app shows what is in the database. A file is imported again on the first page load after it changes (`importer.refresh`), and all of them are checked hourly. Rows are updated or added. A row that disappears from its file is kept but no longer shown (`importer.listing` returns the rows its latest import saw), unless the job was saved or applied to. A file that is broken or half-written changes nothing until it is whole. A note is recognised by its link and title and an update by its date and text, so rewording one adds a row.

To see the counts for a folder without importing anything, or which files would be left out:

```sh
docker compose exec dashboard python /app/backend/importer.py
```

## Porting a module

`backend/pipeline.py` (`load`, `save`) is the example.

1. Add `ported=True` to the store's `@moves(...)` in `backend/importer.py`. For a single document set its line in the loop to `True` and write it with `db.put_document`; `importer.document(name)` already reads it from either place.
2. Read with `db.keyed` (a map), `db.rows` (a list or a query) and `db.lists` (children by owner). Put several reads that must agree inside `with db.reading():`.
3. Write inside `with db.transaction():` with `db.put` (one row), `db.fill` (a whole list) or SQL. Write the rows that changed, not the whole store. Transactions nest, and take `store.lock` themselves.
4. Keep `@store.locked` on a function that reads, checks a version and then writes. Delete files only after the transaction.
5. Replace checks on a file's time or content with `importer.stamp(name)`.
6. In tests, write the JSON file before the first use of the database, or save through the module.
7. Run `scripts/compare-data.py DATA_FOLDER BASE_CHECKOUT NEW_CHECKOUT`. It must report `0 differ`.

A schema change is a new numbered file in `backend/migrations/`; never edit one that has shipped.

## Journal mode

The database uses SQLite's rollback journal, not WAL. With the folder shared from macOS into Docker Desktop:

| Writing at the same time, 5 s | WAL | Rollback journal |
| --- | --- | --- |
| Threads of one container | nothing lost | nothing lost |
| Two containers | about half the writes lost, no error | nothing lost |
| A container and the Mac | database corrupted | database corrupted, with I/O errors |

File locks do not cross between macOS and the container, so never write to `jobbasaur.db` from the Mac while the app runs. To look at it, open a copy from `backups/daily/`, or run Python's `sqlite3` in the container.

## Backups

Once a day the app writes `backups/daily/<date>/`, which mirrors `DATA_DIR`: the database, `resumes/` and the files of the stores not in the database yet. It keeps the last 14. `llm-settings.json`, sign-ins, `models/` and `research/` are not in it.

To restore one, from `DATA_DIR`:

```sh
docker compose -f <checkout>/compose.yaml stop dashboard
mkdir -p backups/replaced
mv jobbasaur.db* backups/replaced/
cp -R backups/daily/<date>/. .
docker compose -f <checkout>/compose.yaml start dashboard
```

Always move `jobbasaur.db-journal` away together with the database. `backups/before-migration-*.db` is restored the same way, copied to `jobbasaur.db`, with the version of the app that wrote it. `backups/setup-*.db` and `backups/before-immigration-*.db` are restored likewise.
