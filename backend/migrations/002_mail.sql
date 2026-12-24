-- job messages found in Gmail that wait on the user; the text goes when one is dismissed (gmail.py)
CREATE TABLE mail (
    id TEXT PRIMARY KEY NOT NULL, received TEXT, sender TEXT, subject TEXT, text TEXT, kind TEXT, "by" TEXT, lead TEXT,
    company TEXT, title TEXT, recruiter TEXT, _extra JSON TEXT);
