CREATE TABLE movement_reports (id TEXT PRIMARY KEY, client_id TEXT NOT NULL REFERENCES users(id), exercise_id TEXT, region TEXT NOT NULL, side TEXT NOT NULL, notice TEXT NOT NULL, note TEXT, reply TEXT, seen_at TEXT, at TEXT NOT NULL);
CREATE TABLE rest_days (client_id TEXT NOT NULL REFERENCES users(id), day TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY (client_id, day));
CREATE INDEX i_mrep ON movement_reports(client_id);
