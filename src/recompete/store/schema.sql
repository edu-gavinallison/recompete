CREATE TABLE IF NOT EXISTS notices (
  rowid INTEGER PRIMARY KEY,
  id TEXT NOT NULL UNIQUE,
  source TEXT NOT NULL, native_id TEXT NOT NULL,
  title TEXT NOT NULL, kind TEXT NOT NULL, type_label TEXT NOT NULL,
  url TEXT NOT NULL, posted TEXT NOT NULL,
  deadline TEXT NOT NULL, deadline_utc TEXT NOT NULL,
  solicitation TEXT NOT NULL,
  agency TEXT NOT NULL, subagency TEXT NOT NULL, office TEXT NOT NULL,
  set_aside_code TEXT NOT NULL, set_aside TEXT NOT NULL,
  naics TEXT NOT NULL, psc TEXT NOT NULL,
  state TEXT NOT NULL, city TEXT NOT NULL, country TEXT NOT NULL,
  description TEXT NOT NULL,
  award_number TEXT NOT NULL, award_amount REAL, awardee TEXT NOT NULL,
  contact_name TEXT NOT NULL, contact_email TEXT NOT NULL, contact_phone TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1,
  -- 0 when another notice is listed for the same solicitation, usually a newer one.
  latest INTEGER NOT NULL DEFAULT 1,
  first_seen TEXT NOT NULL, changed_at TEXT NOT NULL, last_run INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS notices_deadline ON notices (active, latest, kind, deadline_utc);
CREATE INDEX IF NOT EXISTS notices_posted ON notices (active, latest, posted);
CREATE INDEX IF NOT EXISTS notices_solicitation ON notices (solicitation, posted);

CREATE TABLE IF NOT EXISTS notice_changes (
  notice_id TEXT NOT NULL, at TEXT NOT NULL,
  field TEXT NOT NULL, old TEXT NOT NULL, new TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS notice_changes_id ON notice_changes (notice_id, at);

CREATE TABLE IF NOT EXISTS contracts (
  rowid INTEGER PRIMARY KEY,
  id TEXT NOT NULL UNIQUE,
  source TEXT NOT NULL, native_id TEXT NOT NULL,
  award_id TEXT NOT NULL, incumbent TEXT NOT NULL, url TEXT NOT NULL,
  start_date TEXT NOT NULL, end_date TEXT NOT NULL, amount REAL,
  description TEXT NOT NULL,
  agency TEXT NOT NULL, subagency TEXT NOT NULL,
  funding_agency TEXT NOT NULL, funding_subagency TEXT NOT NULL,
  naics TEXT NOT NULL, naics_label TEXT NOT NULL,
  psc TEXT NOT NULL, psc_label TEXT NOT NULL,
  state TEXT NOT NULL, award_type TEXT NOT NULL, last_modified TEXT NOT NULL,
  first_seen TEXT NOT NULL, changed_at TEXT NOT NULL, last_run INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS contracts_end ON contracts (end_date);

CREATE TABLE IF NOT EXISTS sync_runs (
  id INTEGER PRIMARY KEY,
  source TEXT NOT NULL, started TEXT NOT NULL, finished TEXT,
  status TEXT NOT NULL,  -- running, done, failed
  message TEXT NOT NULL DEFAULT '',
  added INTEGER NOT NULL DEFAULT 0, changed INTEGER NOT NULL DEFAULT 0,
  removed INTEGER NOT NULL DEFAULT 0, total INTEGER NOT NULL DEFAULT 0,
  -- What the run covered, and whether it fetched everything or only changes.
  scope TEXT NOT NULL DEFAULT '', complete INTEGER NOT NULL DEFAULT 1
);

CREATE VIRTUAL TABLE IF NOT EXISTS notices_fts USING fts5(
  title, description, agency, subagency, office, solicitation,
  content='notices', content_rowid='rowid', tokenize='porter unicode61'
);
CREATE TRIGGER IF NOT EXISTS notices_ai AFTER INSERT ON notices BEGIN
  INSERT INTO notices_fts (rowid, title, description, agency, subagency, office, solicitation)
  VALUES (new.rowid, new.title, new.description, new.agency, new.subagency, new.office, new.solicitation);
END;
CREATE TRIGGER IF NOT EXISTS notices_au
AFTER UPDATE OF title, description, agency, subagency, office, solicitation ON notices BEGIN
  INSERT INTO notices_fts (notices_fts, rowid, title, description, agency, subagency, office, solicitation)
  VALUES ('delete', old.rowid, old.title, old.description, old.agency, old.subagency, old.office, old.solicitation);
  INSERT INTO notices_fts (rowid, title, description, agency, subagency, office, solicitation)
  VALUES (new.rowid, new.title, new.description, new.agency, new.subagency, new.office, new.solicitation);
END;

CREATE VIRTUAL TABLE IF NOT EXISTS contracts_fts USING fts5(
  description, incumbent, award_id, agency, subagency, funding_agency, funding_subagency,
  naics_label, psc_label,
  content='contracts', content_rowid='rowid', tokenize='porter unicode61'
);
CREATE TRIGGER IF NOT EXISTS contracts_ai AFTER INSERT ON contracts BEGIN
  INSERT INTO contracts_fts (rowid, description, incumbent, award_id, agency, subagency,
    funding_agency, funding_subagency, naics_label, psc_label)
  VALUES (new.rowid, new.description, new.incumbent, new.award_id, new.agency, new.subagency,
    new.funding_agency, new.funding_subagency, new.naics_label, new.psc_label);
END;
CREATE TRIGGER IF NOT EXISTS contracts_ad AFTER DELETE ON contracts BEGIN
  INSERT INTO contracts_fts (contracts_fts, rowid, description, incumbent, award_id, agency,
    subagency, funding_agency, funding_subagency, naics_label, psc_label)
  VALUES ('delete', old.rowid, old.description, old.incumbent, old.award_id, old.agency,
    old.subagency, old.funding_agency, old.funding_subagency, old.naics_label, old.psc_label);
END;
CREATE TRIGGER IF NOT EXISTS contracts_au
AFTER UPDATE OF description, incumbent, award_id, agency, subagency, funding_agency,
  funding_subagency, naics_label, psc_label ON contracts BEGIN
  INSERT INTO contracts_fts (contracts_fts, rowid, description, incumbent, award_id, agency,
    subagency, funding_agency, funding_subagency, naics_label, psc_label)
  VALUES ('delete', old.rowid, old.description, old.incumbent, old.award_id, old.agency,
    old.subagency, old.funding_agency, old.funding_subagency, old.naics_label, old.psc_label);
  INSERT INTO contracts_fts (rowid, description, incumbent, award_id, agency, subagency,
    funding_agency, funding_subagency, naics_label, psc_label)
  VALUES (new.rowid, new.description, new.incumbent, new.award_id, new.agency, new.subagency,
    new.funding_agency, new.funding_subagency, new.naics_label, new.psc_label);
END;

-- Notices that name an expiring contract or look like its replacement.
-- Rebuilt after every update.
CREATE TABLE IF NOT EXISTS links (
  notice_id TEXT NOT NULL,
  contract_id TEXT NOT NULL,
  kind TEXT NOT NULL,  -- named (gives the contract's number) or likely
  score REAL NOT NULL,
  reasons TEXT NOT NULL,
  PRIMARY KEY (contract_id, notice_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS links_notice ON links (notice_id);

-- One row: what the user's company does, as JSON.
CREATE TABLE IF NOT EXISTS profile (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  data TEXT NOT NULL, updated TEXT NOT NULL
);
-- How each record fits that profile. Rebuilt whenever the profile or data changes.
CREATE TABLE IF NOT EXISTS matches (
  record_id TEXT PRIMARY KEY,
  level INTEGER NOT NULL,  -- 3 strong, 2 good, 1 possible
  hits INTEGER NOT NULL,
  reasons TEXT NOT NULL,
  grade INTEGER  -- 0 to 100, for contracts AI has graded. It decides their level.
) WITHOUT ROWID;

-- AI's grades, kept by what the company does and what the contract says.
CREATE TABLE IF NOT EXISTS grades (
  company TEXT NOT NULL, work TEXT NOT NULL, grade INTEGER NOT NULL,
  PRIMARY KEY (company, work)
) WITHOUT ROWID;
-- One row: the last time contracts were sent for grading.
CREATE TABLE IF NOT EXISTS grading (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  batch TEXT NOT NULL, company TEXT NOT NULL, works TEXT NOT NULL, started TEXT NOT NULL,
  status TEXT NOT NULL,  -- running, done, failed
  message TEXT NOT NULL
);
