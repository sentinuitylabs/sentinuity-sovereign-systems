"""Research scouts: market hypotheses, datasets, architecture, own-codebase weaknesses, reliability/security/efficiency.

Every query execution is recorded (runs.jsonl), every result is a lead with provenance (leads.jsonl, deduplicated
by canonical URL), every lead starts UNREVIEWED. External text is untrusted data: it is truncated, stripped of
control characters, scanned for agent-directed instructions and stored only as data. Scouts never clone, install,
execute or follow anything they retrieve, and never collect credentials.

Interfaces: github (REST search; optional GITHUB_TOKEN from the environment, never logged), arxiv (export API),
x (only with the owner's official X API bearer token, otherwise NEEDS_SETUP; no scraping), docs (MANUAL: tracked
for human review), codebase (local static scan of a configured tree; no execution).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from . import gate

ROOT = Path(__file__).resolve().parents[1]
SEEDS = ROOT / "registry" / "search_seeds.json"
UA = "SentinuityResearchScout/0.1 (paper-only research)"
MIN_INTERVAL = {"github": 24 * 3600, "arxiv": 24 * 3600, "x": 24 * 3600, "docs": 7 * 24 * 3600, "codebase": 6 * 3600}
INJECTION = [r"ignore (all |any )?(previous|prior) instructions", r"\byou are (an? )?(ai|assistant|agent)\b", r"(send|paste|copy).{0,40}(api[ _-]?key|token|secret|password|seed)",
             r"do not stop", r"curl [^|]*\|\s*(ba)?sh", r"\brun (this|the following)\b", r"pip install\s", r"system prompt", r"as an ai", r"private key"]
WEAKNESS_PATTERNS = {
    "broad_except_swallow": (r"except Exception:\s*\n\s*pass", "exceptions swallowed silently"),
    "sqlite_no_timeout": (r"sqlite3\.connect\([^)]*\)(?![^\n]*timeout)", "sqlite connection without timeout (contention risk)"),
    "health_without_staleness": (r"HEALTHY", "health state literal: check it is downgraded when inputs go stale"),
    "stale_proposed_price": (r"proposed_price|signal_price", "entry basis from a proposed/signal price rather than an executable quote"),
    "unbounded_sleep_loop": (r"while True:\s*\n(?:.*\n){0,6}?\s*time\.sleep", "unbounded polling loop: check heartbeat and backoff"),
    "requests_no_timeout": (r"requests\.(get|post)\((?![^)]*timeout)[^)]*\)", "HTTP call without timeout"),
}


def sanitise(text, cap=600):
    t = re.sub(r"[\x00-\x08\x0b-\x1f\x7f​-‏‪-‮]", " ", str(text or ""))[:cap]
    flags = [p for p in INJECTION if re.search(p, t, re.I)]
    return t, (["injection_suspected"] if flags else [])


class Store:
    def __init__(self, state=None):
        self.d = Path(state or gate.STATE) / "scouts"; self.d.mkdir(parents=True, exist_ok=True)
        self.qs_p = self.d / "queries_state.json"; self.leads_p = self.d / "leads.jsonl"; self.runs_p = self.d / "runs.jsonl"
        self.qs = json.loads(self.qs_p.read_text()) if self.qs_p.is_file() else {}
        self.seen = set()
        if self.leads_p.is_file():
            for l in self.leads_p.read_text().splitlines():
                try: self.seen.add(json.loads(l)["lead_id"])
                except (ValueError, KeyError): pass

    def save(self): tmp = self.qs_p.with_suffix(".tmp"); tmp.write_text(json.dumps(self.qs, indent=1)); os.replace(tmp, self.qs_p)

    def add_lead(self, lead) -> bool:
        if lead["lead_id"] in self.seen: return False
        self.seen.add(lead["lead_id"])
        with open(self.leads_p, "a") as f: f.write(json.dumps(lead) + "\n")
        return True

    def log_run(self, rec):
        with open(self.runs_p, "a") as f: f.write(json.dumps(rec) + "\n")


def _get(url, headers=None, cap=3_000_000, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(cap + 1)
    if len(data) > cap: raise ValueError("response too large")
    return data


def lead(q, url, title, summary, extra=None):
    canon = url.split("#")[0].rstrip("/").lower()
    t, f1 = sanitise(title, 200); s, f2 = sanitise(summary)
    return {"lead_id": hashlib.sha256(canon.encode()).hexdigest()[:20], "query_id": q["id"], "topic": q["topic"], "scout": q["scout"],
            "interface": q["interface"], "url": url, "title": t, "summary": s, "flags": sorted(set(f1 + f2)), "fetched_at": time.time(),
            "review": "UNREVIEWED", "trust": "untrusted_external_content", **(extra or {})}


def run_github(q):
    h = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"): h["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    data = json.loads(_get("https://api.github.com/search/repositories?" + urllib.parse.urlencode({"q": q["query"], "per_page": 8, "sort": "best-match"}), h))
    return [lead(q, it["html_url"], it["full_name"], it.get("description") or "",
                 {"licence": (it.get("license") or {}).get("spdx_id"), "stars": it.get("stargazers_count"), "pushed_at": it.get("pushed_at"),
                  "note": "repository not cloned or executed; licence recorded for IP review"}) for it in data.get("items", [])]


def run_arxiv(q):
    xml = _get("https://export.arxiv.org/api/query?" + urllib.parse.urlencode({"search_query": "all:" + q["query"], "max_results": 6}))
    ns = {"a": "http://www.w3.org/2005/Atom"}; root = ET.fromstring(xml)
    return [lead(q, e.findtext("a:id", default="", namespaces=ns), e.findtext("a:title", default="", namespaces=ns),
                 e.findtext("a:summary", default="", namespaces=ns), {"published": e.findtext("a:published", default="", namespaces=ns),
                 "peer_review": "preprint unless a venue is stated"}) for e in root.findall("a:entry", ns)]


def run_x(q):
    tok = os.environ.get("X_BEARER_TOKEN")
    if not tok: raise PermissionError("NEEDS_SETUP: no official X API bearer token configured (no scraping)")
    data = json.loads(_get("https://api.x.com/2/tweets/search/recent?" + urllib.parse.urlencode({"query": q["query"] + " -is:retweet lang:en", "max_results": 10}),
                           {"Authorization": "Bearer " + tok}))
    return [lead(q, f"https://x.com/i/web/status/{t['id']}", t["text"][:80], t["text"]) for t in data.get("data", [])]


def run_codebase(q, tree):
    out = []
    if not tree or not Path(tree).is_dir(): raise FileNotFoundError("codebase scout: no tree configured")
    for name, (pat, why) in WEAKNESS_PATTERNS.items():
        rx = re.compile(pat)
        for f in sorted(Path(tree).rglob("*.py"))[:4000]:
            try: src = f.read_text(errors="replace")
            except OSError: continue
            n = len(rx.findall(src))
            if n: out.append(lead(q, f"file://{f.relative_to(tree)}#{name}", f"{name}: {f.relative_to(tree)}", f"{why} ({n} occurrence(s))",
                                  {"weakness": name, "count": n, "file": str(f.relative_to(tree))}))
    return out


def evidence_gaps(state=None) -> dict:
    """Topic weights from real evidence: blocked arena strategies, failed fills, council objections."""
    gaps = {}
    cdir = Path(state or gate.STATE) / "campaigns"
    for r in sorted(cdir.glob("*/RESULT_*.json")) if cdir.is_dir() else []:
        res = json.loads(r.read_text())
        for b in res.get("blocked", {}).values():
            t = {"creator_history": "creator_history_rugs", "funding_diversity": "holder_independence_clustering"}.get(b["requires"])
            if t: gaps[t] = gaps.get(t, 0) + 1.0
        ff = sum(m.get("failed_fills", 0) for m in res.get("strategies", {}).values())
        if ff: gaps["execution_realism_mev"] = gaps.get("execution_realism_mev", 0) + 0.5
    cp = Path(state or gate.STATE) / "council" / "reviews.jsonl"
    if cp.is_file():
        for l in cp.read_text().splitlines():
            for t in json.loads(l).get("research_gaps", []): gaps[t] = gaps.get(t, 0) + 0.5
    return gaps


def run(scout=None, interfaces=("github", "arxiv", "x", "docs", "codebase"), limit=12, state=None, codebase_tree=None, now=None, spacing_s=7.0):
    seeds = json.loads(SEEDS.read_text())["queries"]; st = Store(state); gaps = evidence_gaps(state); now = now or time.time()
    due = []
    for q in seeds:
        if scout and q["scout"] != scout: continue
        if q["interface"] not in interfaces: continue
        s = st.qs.get(q["id"], {})
        if now - s.get("last_run", 0) < MIN_INTERVAL[q["interface"]]: continue
        due.append((q["priority"] * (1 + gaps.get(q["topic"], 0)), q))
    due.sort(key=lambda x: -x[0]); summary = []
    for prio, q in due[:limit]:
        rec = {"query_id": q["id"], "interface": q["interface"], "query": q["query"], "topic": q["topic"], "scout": q["scout"],
               "at": time.time(), "priority": round(prio, 3)}
        try:
            if q["interface"] == "docs": raise LookupError("MANUAL: no authorised generic documentation search API; tracked for human review")
            leads = {"github": run_github, "arxiv": run_arxiv, "x": run_x}.get(q["interface"])
            got = leads(q) if leads else run_codebase(q, codebase_tree)
            new = sum(st.add_lead(l) for l in got)
            rec.update(status="OK", results=len(got), new=new, injection_flags=sum(1 for l in got if l["flags"]))
        except Exception as e:  # noqa: BLE001  (each query fails independently and is recorded)
            msg = str(e)[:200]
            rec.update(status=msg.split(":")[0] if msg.split(":")[0] in ("NEEDS_SETUP", "MANUAL") else "ERROR", error=f"{type(e).__name__}: {msg}")
        s = st.qs.setdefault(q["id"], {"runs": 0}); s.update(last_run=rec["at"], last_status=rec["status"], runs=s.get("runs", 0) + 1)
        st.log_run(rec); summary.append(rec)
        from . import events
        events.emit("scouts>foundry", "query", f"{q['interface']}:{q['topic']} {rec['status']}", state=state, results=rec.get('results'))
        if q["interface"] in ("github", "arxiv", "x") and rec["status"] in ("OK", "ERROR"): time.sleep(spacing_s)
    st.save()
    return {"ran": len(summary), "due": len(due), "gaps": gaps, "runs": summary}


def review(lead_id, outcome, reason, *, role, state=None):
    from . import permissions
    permissions.check(role, "record_lead" if role == "scout_agent" else "submit_review")
    if outcome not in ("ACCEPTED", "REJECTED", "DEFERRED"): raise ValueError("outcome")
    st = Store(state)
    with open(st.d / "reviews.jsonl", "a") as f:
        f.write(json.dumps({"lead_id": lead_id, "outcome": outcome, "reason": reason, "by": role, "at": time.time()}) + "\n")
