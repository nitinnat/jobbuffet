# Data

Everything you create is in one folder, `DATA_DIR`. Almost all of it is in one SQLite database.

| In `DATA_DIR` | What it is |
| --- | --- |
| `jobbasaur.db` | the database |
| `boardsearch.json`, `marketsearch.json`, `startupsearch.json`, `websearch.json` (written by the app's own web search), `community.json`, `updates.json`, `feedback.json`, `opportunity-evidence.json` | research files another program writes; the app reads them again when they change |
| other `*.json`, `resume-history/`, `vetted/`, `applications/` | originals from versions before the database, imported once; the app never changes or deletes them |
| `resumes/` | résumé PDFs; the `pdfs` table holds each file's name and SHA-256 |
| `uploads/`, `models/`, `research/` | imported files, speech models, downloads |
| `llm-settings.json` | provider settings and API keys; never in the database or a backup |
| `gmail.key` | the Google client and the Gmail sign-in; never in the database or a backup |
| `backups/` | `daily/<date>/`, and a copy of the database from before each migration or setup save |
| `sources.json`, `sponsors.json`, ... | your own version of a list shipped in `defaults/` |

## Tables

`backend/migrations/` is the schema. A column holds the JSON field of the same name, and `NULL` means the field is absent. Columns starting with `_` belong to the table: `_id` is the key of a JSON map, `_order` the place in a list, `_extra` every field without a column. A dict written with `db.put` comes back equal from `db.rows`.

| Store | Tables |
| --- | --- |
| Leads | `leads`, `lead_events`, `lead_interviews`, `lead_resumes` |
| Openings | `openings`, `openings_excluded`, `openings_sources`, `posting_details`, `decisions`, document `feed` (no `checked` until the first scan ends; `draft` until setup does; `first`, the end of the first scan under the current targets, which `kept` identifies) |
| AI | `judgments`, `screens`, `cascade_reads`, `usage` |
| People and companies | `connections`, `conversations`, `team_reads`, `companies`, `contacts`, `captures`, document `network` |
| Gmail | `mail` (job messages that wait on you; a dismissed one is deleted), document `gmail` (account, last check, ids already read) |
| Form answers | `answer_drafts`, `answer_edits` |
| Preparation | `prep_stories`, `prep_companies`, `prep_practice`, `prep_questions` |
| Company reports | `reports` |
| Résumé | `resume_versions`, `resume_layers`, `studio_edits`, `pdfs`, document `original` |
| Job boards | document `sources`: `added` boards and the ones turned `off` (id prefixes), over the shipped list or your `sources.json`. The feed keeps the postings of a board that is off, unseen |
| Settings | `documents`: preferences, profile, resume-targets, portfolio, insights-inputs (the relocation figures, and the offers typed without an application), voice-settings, setup (the wizard's progress until it is finished), timezone (the browser's, until a profile is saved), searches (the filters saved in Find: at most 20, each with the scan its matches were last looked at from), resume-choices (per role, the target and length last picked or shown, and a hash of what that résumé held), dismissed-suggestions (the wording suggestions dismissed in the résumé editor, each by its text) |
| Research (imported from its files) | `research_jobs`, `community_notes`; not shown yet: `research_sources`, `research_updates`, `feedback`, `opportunity_evidence` |

An offer's base pay is the lead's `pay` and its deadline is `due`. `leads.offer` holds the rest (bonus, sign-on, equity, vesting, hours, place); `offers.py` reads and writes all three.

## Résumé PDFs

A row of `pdfs` names a file in `resumes/` and holds its SHA-256. `resume.keeping` writes the file and then commits the row together with what refers to it, and removes the file if that fails, so a row never lacks its PDF. `resume.stored` checks the hash on every read: a file that is missing or altered is an error that names it, and is never served.

- `master-<number>.pdf` is a master version, exactly as saved. `resume_versions._pdf` names it.
- `<hash>.pdf` is the résumé sent with one application. `lead_events.resumePdf` on its `applied` event names it, and `lead_resumes` holds its file name, target and master version and the posting as it was. Undoing the application or deleting the role deletes it, unless something else refers to it.
- A lead's `uploaded` is the résumé last given to its application form: the file, its name, target and master version. Recording the application copies it; another upload or deleting the role deletes it.

Versions of a target's or a role's own edits are rows of `resume_layers`; their PDFs are rendered when asked for.

A target or a role's copy prints every bullet of the master that fits its pages, and lists the ones that do not (`left` in `kit.compose`). Before `kit.rule` 2 it stopped at four a job. A row of `lead_resumes` without a `rule` was sent under rule 1, so that role is still composed that way until its own copy's lines are edited, and a stored sequence of lines keeps the ones it was made with.

A section's `title` is what tailoring and the edits of targets find it by, so it never changes. A section renamed in the editor has a `name` as well, which is what the page and the exports show. `blank` marks one with nothing in it, which is not printed.

A document may have a `layout`: `pages`, 1 or 2, and `tight`, a step of `resume.looks` from 0 to the tightest (9 pt text, 0.44 in side margins). Without one it is drawn on one page at step 0, exactly as before layouts existed; `tests/fakes/golden.json` holds the hashes that prove it, so never change step 0. A layer keeps a layout only once that copy was given its own.

A document whose every character the PDF standard fonts have (`script.simple`) is drawn with those alone. In any other, `backend/script.py` draws the lines Helvetica lacks a letter for, with the fonts in `backend/fonts/` that it names in order. HarfBuzz joins the letters, `backend/bidi.py` orders right-to-left text, and the PDF carries each shape once with the letters it stands for, so that programs read the text back. A document with more right-to-left letters than others is mirrored. A character none of the fonts has stops a save.

## Importing

The JSON files of older versions are imported when the database is first opened, in one transaction, and never again. If a file cannot be read nothing is imported and the app does not start; its log names the file. Fix it or move it out of the folder, then start the app again.

The research files are input: another program writes them, and the app shows what is in the database. A file is imported again on the first page load after it changes (`importer.refresh`), and all of them are checked hourly. Rows are updated or added. A row that disappears from its file is kept but no longer shown (`importer.listing` returns the rows its latest import saw), unless the job was saved or applied to. A file that is broken or half-written changes nothing until it is whole. A note is recognised by its link and title and an update by its date and text, so rewording one adds a row.

To see the counts for a folder without importing anything, or which files would be left out:

```sh
docker compose exec dashboard python /app/backend/importer.py
```

## Working with the database

`backend/pipeline.py` (`load`, `save`) is the example.

- Read with `db.keyed` (a map), `db.rows` (a list or a query), `db.lists` (children by owner) and `importer.document(name)` (a single document). Put several reads that must agree inside `with db.reading():`.
- Write inside `with db.transaction():` with `db.put` (one row), `db.put_document`, `db.fill` (a whole list) or SQL. Write the rows that changed, not the whole store. Transactions nest, and take `store.lock` themselves.
- Keep `@store.locked` on a function that reads, checks a version and then writes. Delete files only after the transaction.
- `importer.stamp(name)` changes whenever a store does; use it to keep a cache fresh.
- In tests, write a JSON file before the first use of the database, or save through the module.
- `scripts/compare-data.py DATA_FOLDER BASE_CHECKOUT NEW_CHECKOUT` checks a change against real data. It must report `0 differ`.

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

Once a day the app writes `backups/daily/<date>/`, which mirrors `DATA_DIR`: the database and `resumes/`. It keeps the last 14. `llm-settings.json`, `gmail.key`, sign-ins, `models/` and `research/` are not in it.

To restore one, from `DATA_DIR`:

```sh
docker compose -f <checkout>/compose.yaml stop dashboard
mkdir -p backups/replaced
mv jobbasaur.db* backups/replaced/
cp -R backups/daily/<date>/. .
docker compose -f <checkout>/compose.yaml start dashboard
```

Always move `jobbasaur.db-journal` away together with the database. `backups/before-migration-*.db` is restored the same way, copied to `jobbasaur.db`, with the version of the app that wrote it. `backups/setup-*.db` is restored likewise.
