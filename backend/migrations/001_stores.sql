-- A column holds the JSON field of the same name; NULL means the field is absent. Columns starting with _ belong to the
-- table: _id is a map's key, _order a list's order, _extra the fields without a column (db.put, db.rows).

-- counts the changes to each table, so a cache can tell when to rebuild (importer.stamp)
CREATE TABLE revisions (name TEXT PRIMARY KEY, count INTEGER NOT NULL DEFAULT 0);
-- the stores whose JSON files have been imported; `file` is the content last read, for files imported again when they change
CREATE TABLE imports (store TEXT PRIMARY KEY, at TEXT NOT NULL, file TEXT, counts TEXT NOT NULL);
-- single documents: preferences, profile, resume-targets, portfolio, insights-inputs, voice-settings, original, feed, network
CREATE TABLE documents (name TEXT PRIMARY KEY, value TEXT NOT NULL);

-- a résumé PDF kept in resumes/
CREATE TABLE pdfs (file TEXT PRIMARY KEY, sha256 TEXT NOT NULL);

CREATE TABLE leads (
    id TEXT PRIMARY KEY NOT NULL, _order INTEGER NOT NULL, version INTEGER, stage TEXT,
    company TEXT, title TEXT, location TEXT, pay TEXT, visa TEXT, url TEXT, next TEXT, notes TEXT, source TEXT, draft TEXT,
    description TEXT, descriptionCut BOOLEAN, caution TEXT, visaText TEXT, posted TEXT, postingId TEXT, firstSeen TEXT,
    lastSeen TEXT, updated TEXT, archiveReason TEXT, recruiter TEXT, due TEXT, appliedAt TEXT,
    cities JSON TEXT, tags JSON TEXT, locations JSON TEXT, alternates JSON TEXT, followUp JSON TEXT, link JSON TEXT,
    unlinked JSON TEXT, edits JSON TEXT, _extra JSON TEXT);
CREATE TABLE lead_events (
    _lead TEXT NOT NULL REFERENCES leads(id) ON DELETE CASCADE, _order INTEGER NOT NULL,
    at TEXT, type TEXT, note TEXT, stage TEXT, request TEXT,
    resumePdf TEXT REFERENCES pdfs(file), -- the exact résumé sent with an application
    _extra JSON TEXT, PRIMARY KEY (_lead, _order));
CREATE TABLE lead_interviews (
    _lead TEXT NOT NULL REFERENCES leads(id) ON DELETE CASCADE, _order INTEGER NOT NULL,
    id TEXT, at TEXT, kind TEXT, interviewers JSON TEXT, notes TEXT, outcome TEXT, _extra JSON TEXT, PRIMARY KEY (_lead, _order));
CREATE TABLE lead_resumes (
    _lead TEXT NOT NULL REFERENCES leads(id) ON DELETE CASCADE, _order INTEGER NOT NULL,
    file TEXT, fileName TEXT, version INTEGER, target TEXT, targetName TEXT, length TEXT, request TEXT, posting JSON TEXT,
    _extra JSON TEXT, PRIMARY KEY (_lead, _order));

CREATE TABLE openings (
    id TEXT PRIMARY KEY NOT NULL, _order INTEGER NOT NULL, postingId TEXT, company TEXT, title TEXT, url TEXT, location TEXT,
    cities JSON TEXT, tags JSON TEXT, source TEXT, pay TEXT, visa TEXT, visaText TEXT, posted TEXT, updated TEXT, description TEXT,
    descriptionCut BOOLEAN, notes TEXT, stage TEXT, next TEXT, firstSeen TEXT, lastSeen TEXT, locations JSON TEXT,
    alternates JSON TEXT, dol JSON TEXT, sponsor JSON TEXT, jev JSON TEXT, caution TEXT, stale BOOLEAN, archiveReason TEXT, _extra JSON TEXT);
CREATE TABLE openings_excluded (
    _order INTEGER PRIMARY KEY, id TEXT, company TEXT, title TEXT, url TEXT, reasons JSON TEXT, _extra JSON TEXT);
CREATE TABLE openings_sources (
    _order INTEGER PRIMARY KEY, name TEXT, key TEXT, url TEXT, checked TEXT, total INTEGER, result TEXT, ok BOOLEAN, ids JSON TEXT,
    requests INTEGER, seconds INTEGER, partial BOOLEAN, since TEXT, _extra JSON TEXT);
CREATE TABLE posting_details (
    _id TEXT PRIMARY KEY NOT NULL, checked TEXT, retry TEXT, postings JSON TEXT, facets JSON TEXT, _extra JSON TEXT);
CREATE TABLE decisions (_id TEXT PRIMARY KEY NOT NULL, reason TEXT, date TEXT, keys JSON TEXT, _extra JSON TEXT);

CREATE TABLE judgments (
    _id TEXT PRIMARY KEY NOT NULL, posting TEXT, candidate TEXT, at TEXT, model TEXT, provider TEXT, fit TEXT, score INTEGER,
    reason TEXT, gaps JSON TEXT, seniority TEXT, handsOn BOOLEAN, evidence JSON TEXT, flags JSON TEXT, failed TEXT, fingerprint TEXT,
    _extra JSON TEXT);
CREATE TABLE screens (
    _id TEXT PRIMARY KEY NOT NULL, posting TEXT, candidate TEXT, at TEXT, model TEXT, fit TEXT, level REAL, confidence REAL, poor REAL,
    good REAL, family TEXT, seniority TEXT, handsOn REAL, open REAL, _extra JSON TEXT);
CREATE TABLE cascade_reads (_id TEXT PRIMARY KEY NOT NULL, at TEXT, model TEXT, stance JSON TEXT, level REAL, _extra JSON TEXT);
CREATE TABLE usage (
    _id TEXT PRIMARY KEY NOT NULL, usd REAL, input INTEGER, output INTEGER, calls JSON TEXT, features JSON TEXT, costs JSON TEXT,
    _extra JSON TEXT);

CREATE TABLE connections (
    _order INTEGER PRIMARY KEY, name TEXT, url TEXT, company TEXT, position TEXT, "on" TEXT, _extra JSON TEXT);
CREATE TABLE conversations (_order INTEGER PRIMARY KEY, name TEXT, url TEXT, count INTEGER, last TEXT, _extra JSON TEXT);
CREATE TABLE team_reads (_id TEXT PRIMARY KEY NOT NULL, hash TEXT, prompt TEXT, at TEXT, read JSON TEXT, _extra JSON TEXT);
CREATE TABLE companies (
    _id TEXT PRIMARY KEY NOT NULL, version INTEGER, target BOOLEAN, note TEXT, updated TEXT, _extra JSON TEXT);
CREATE TABLE contacts (
    _company TEXT NOT NULL REFERENCES companies(_id) ON DELETE CASCADE, _order INTEGER NOT NULL,
    id TEXT, name TEXT, relationship TEXT, via TEXT, url TEXT, status TEXT, contactedOn TEXT, notes TEXT, headline TEXT, degree TEXT,
    source TEXT, roles JSON TEXT, _extra JSON TEXT, PRIMARY KEY (_company, _order));
CREATE TABLE captures (
    _box TEXT NOT NULL, _order INTEGER NOT NULL, id TEXT, at TEXT, url TEXT, page TEXT, text TEXT, _extra JSON TEXT,
    PRIMARY KEY (_box, _order));

CREATE TABLE answer_drafts (
    _id TEXT PRIMARY KEY NOT NULL, key TEXT, at TEXT, model TEXT, provider TEXT, drafts JSON TEXT, _extra JSON TEXT);
CREATE TABLE answer_edits (_id TEXT NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL, _extra JSON TEXT, PRIMARY KEY (_id, kind));
CREATE TABLE prep_stories (
    _id TEXT PRIMARY KEY NOT NULL, version INTEGER, bullet TEXT, tags JSON TEXT, dismissed JSON TEXT, updated TEXT, _extra JSON TEXT);
CREATE TABLE prep_companies (
    _id TEXT PRIMARY KEY NOT NULL, version INTEGER, notes TEXT, checklist JSON TEXT, updated TEXT, _extra JSON TEXT);
CREATE TABLE prep_practice (_id TEXT PRIMARY KEY NOT NULL, rating TEXT, count INTEGER, updated TEXT, _extra JSON TEXT);
CREATE TABLE prep_questions (
    _id TEXT PRIMARY KEY NOT NULL, hash TEXT, prompt TEXT, model TEXT, at TEXT, questions JSON TEXT, _extra JSON TEXT);

-- company reports from Vet
CREATE TABLE reports (
    key TEXT PRIMARY KEY NOT NULL, input TEXT, status TEXT, started TEXT, finished TEXT, resolved JSON TEXT, identity JSON TEXT,
    sections JSON TEXT, evidence JSON TEXT, timeline JSON TEXT, read JSON TEXT, _extra JSON TEXT);

CREATE TABLE resume_versions (
    number INTEGER PRIMARY KEY NOT NULL, label TEXT, created TEXT, requestId TEXT, document JSON TEXT, _pdf TEXT REFERENCES pdfs(file),
    _extra JSON TEXT);
-- _copy is the layer's folder under resume-history/: targets/<target> or postings/<hash of the posting id>
CREATE TABLE resume_layers (
    _copy TEXT NOT NULL, number INTEGER NOT NULL, target TEXT, posting TEXT, label TEXT, created TEXT, master INTEGER, requestId TEXT,
    layer JSON TEXT, _extra JSON TEXT, PRIMARY KEY (_copy, number));
CREATE TABLE studio_edits (
    _order INTEGER PRIMARY KEY, created TEXT, base INTEGER, target TEXT, lines JSON TEXT, instruction TEXT, status INTEGER, note TEXT,
    changes JSON TEXT, _extra JSON TEXT);

-- research the app does not show yet. A daily task keeps writing some of it as JSON: importing again adds and updates rows
-- and never deletes one; _seen is the import that last found the row in its file
CREATE TABLE research_jobs (
    _row INTEGER PRIMARY KEY, _file TEXT NOT NULL, _order INTEGER NOT NULL, _seen TEXT NOT NULL,
    id TEXT, company TEXT, title TEXT, pay TEXT, location TEXT, visa TEXT, url TEXT, notes TEXT, source TEXT, stage TEXT, next TEXT,
    posted TEXT, description TEXT, tags JSON TEXT, _extra JSON TEXT);
CREATE TABLE research_sources (
    _row INTEGER PRIMARY KEY, _file TEXT NOT NULL, _order INTEGER NOT NULL, _seen TEXT NOT NULL,
    name TEXT, url TEXT, result TEXT, _extra JSON TEXT);
CREATE TABLE community_notes (
    _row INTEGER PRIMARY KEY, _file TEXT NOT NULL, _order INTEGER NOT NULL, _seen TEXT NOT NULL,
    source TEXT, date TEXT, title TEXT, insight TEXT, action TEXT, url TEXT, _extra JSON TEXT);
CREATE TABLE research_updates (
    _row INTEGER PRIMARY KEY, _file TEXT NOT NULL, _order INTEGER NOT NULL, _seen TEXT NOT NULL,
    date TEXT, summary TEXT, _extra JSON TEXT);
CREATE TABLE feedback (
    _row INTEGER PRIMARY KEY, _file TEXT NOT NULL, _order INTEGER NOT NULL, _seen TEXT NOT NULL,
    id TEXT, version INTEGER, status TEXT, created TEXT, message TEXT, annotation JSON TEXT, response TEXT, answered TEXT,
    links JSON TEXT, _extra JSON TEXT);
CREATE TABLE opportunity_evidence (
    _row INTEGER PRIMARY KEY, _file TEXT NOT NULL, _order INTEGER NOT NULL, _seen TEXT NOT NULL,
    _id TEXT NOT NULL, date TEXT, visa TEXT, visaNote TEXT, location TEXT, locationNote TEXT, fit TEXT, risk TEXT, next TEXT,
    cities JSON TEXT, _extra JSON TEXT);
