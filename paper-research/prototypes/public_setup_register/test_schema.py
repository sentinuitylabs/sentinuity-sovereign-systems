"""Schema load check for the public-setup register spec. Usage: python3 -I test_schema.py"""
import os, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__))
c = sqlite3.connect(":memory:"); c.execute("PRAGMA foreign_keys=ON")
c.executescript(open(os.path.join(HERE, "schema.sql"), encoding="utf-8").read())
R = []
def check(n, ok): R.append(ok); print(("PASS " if ok else "FAIL ") + n)
def refused(sql, args=()):
    try:
        c.execute(sql, args); return False
    except sqlite3.DatabaseError:
        return True
c.execute("INSERT INTO psr_setup(canonical_key, kind, created_by, created_at_utc) VALUES('github:owner/repo','repo','scout','2026-12-06T09:00:00Z')")
c.execute("INSERT INTO psr_sighting(setup_id, raw_url, canonical_url, platform, access_mode, sq_attempt_id, captured_at_utc, capture_clock) VALUES(1,'https://github.com/owner/repo?utm=x','https://github.com/owner/repo','github','authorised_api',7,'2026-12-06T09:00:00Z','HP system clock')")
check("schema loads and a setup with a scout sighting is recorded", c.execute("SELECT count(*) FROM psr_sighting").fetchone()[0] == 1)
check("a second setup with the same canonical key is refused (exact dedupe)", refused("INSERT INTO psr_setup(canonical_key, kind, created_by, created_at_utc) VALUES('github:owner/repo','repo','x','2026-12-06T09:01:00Z')"))
check("a sighting needs a scout attempt or a named person", refused("INSERT INTO psr_sighting(setup_id, raw_url, canonical_url, platform, access_mode, captured_at_utc, capture_clock) VALUES(1,'u','u','web','public_link','2026-12-06T09:00:00Z','c')"))
check("captured_at must be UTC with Z", refused("INSERT INTO psr_sighting(setup_id, raw_url, canonical_url, platform, access_mode, entered_by, captured_at_utc, capture_clock) VALUES(1,'u2','u2','web','public_link','reviewer_1','2026-12-06 20:00 AEDT','c')"))
check("excerpts longer than 300 characters are refused", refused("INSERT INTO psr_snapshot(sighting_id, content_sha256, excerpt, captured_at_utc) VALUES(1, ?, ?, '2026-12-06T09:00:00Z')", ("a" * 64, "x" * 301)))
check("an agent cannot accept a setup", refused("INSERT INTO psr_review_event(setup_id, from_status, to_status, actor, actor_role, reason, decided_at_utc) VALUES(1,'UNDER_REVIEW','ACCEPTED_AS_RESEARCH_INPUT','COUNCIL','agent','looks promising for later study','2026-12-06T09:05:00Z')"))
check("a human decision needs a reason of at least 20 characters", refused("INSERT INTO psr_review_event(setup_id, from_status, to_status, actor, actor_role, reason, decided_at_utc) VALUES(1,'UNDER_REVIEW','REJECTED','reviewer_1','human','no','2026-12-06T09:05:00Z')"))
c.execute("INSERT INTO psr_review_event(setup_id, from_status, to_status, actor, actor_role, reason, decided_at_utc) VALUES(1,'NEW','TRIAGED','SCOUT','agent','pinned commit and logs present in repo','2026-12-06T09:05:00Z')")
check("the review log is append-only", refused("UPDATE psr_review_event SET reason='changed later by someone else' WHERE event_id=1") and refused("DELETE FROM psr_review_event"))
check("setups are never deleted", refused("DELETE FROM psr_setup WHERE setup_id=1"))
check("DUPLICATE status requires duplicate_of", refused("UPDATE psr_setup SET status='DUPLICATE' WHERE setup_id=1"))
print("\nSUMMARY %d/%d PASS" % (sum(R), len(R))); sys.exit(0 if all(R) else 1)
