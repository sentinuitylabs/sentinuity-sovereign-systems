-- 0001_synthetic_paper_ledger.sql
-- Minimal paper-only ledger used by the offline quickstart. Synthetic data only.
-- The outbox (exit_evidence_outbox, v_close_evidence_status) is created by services/evidence_outbox.py
-- and the evidence tables (exit_quote_evidence, exit_close_evidence) by services/exit_quote_gate.py.
CREATE TABLE IF NOT EXISTS paper_positions (
  id INTEGER PRIMARY KEY,
  token_symbol TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('OPEN','CLOSED')),
  size_usd REAL NOT NULL,
  entry_price REAL NOT NULL,
  exit_price REAL,
  realised_pnl_usd REAL,
  exit_reason TEXT,
  opened_at REAL NOT NULL,
  closed_at REAL);
CREATE TABLE IF NOT EXISTS paper_trades (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  position_id INTEGER NOT NULL REFERENCES paper_positions(id),
  side TEXT NOT NULL CHECK (side IN ('BUY','SELL')),
  price REAL NOT NULL,
  value_usd REAL NOT NULL,
  ts REAL NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS uq_paper_trades_side ON paper_trades(position_id, side);
