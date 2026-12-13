"""Council Chamber: structured, evidence-linked reviews. Deterministic reviewers check a subject (a campaign result,
a dataset, a proposed patch) against nine review dimensions; agents may add proposals or reviews, which are labelled
as agent-authored. Verdicts never grant authority: promotion requires the owner (permissions.OWNER_ONLY).

Records show concise decision rationales and evidence references, not private model reasoning, and are redacted
of secrets, private hosts/paths and raw restricted data before display.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from . import events, gate, permissions

DIMENSIONS = ("data_provenance", "scientific_validity", "statistical_weaknesses", "execution_realism", "security",
              "ip_licensing", "infrastructure", "counterarguments", "negative_findings")
VERDICTS = ("ACCEPT_FOR_FURTHER_RESEARCH", "REVISE", "REJECT", "BLOCKED", "INCONCLUSIVE")
REDACT = [(re.compile(r"(?i)(api[_-]?key|token|secret|password|bearer)\s*[:=]\s*\S+"), r"\1=[REDACTED]"),
          (re.compile(r"/home/[A-Za-z0-9._-]+"), "~"), (re.compile(r"\b(?:127\.0\.0\.1|localhost):\d+"), "[local-service]"),
          (re.compile(r"\b[1-9A-HJ-NP-Za-km-z]{32,44}\b"), lambda m: m.group(0)[:4] + "…" + m.group(0)[-4:])]


def redact(text: str) -> str:
    t = str(text)
    for rx, rep in REDACT: t = rx.sub(rep, t)
    return t


def _f(dim, severity, claim, evidence):
    assert dim in DIMENSIONS and severity in ("info", "concern", "blocking")
    return {"dimension": dim, "severity": severity, "claim": redact(claim), "evidence": evidence}


def review_campaign(result_path) -> dict:
    p = Path(result_path); r = json.loads(p.read_text()); ev = f"{p.name}#digest={r['digest'][:16]}"
    F = []; strat = r["strategies"]; ctrl = next((k for k in strat if "random" in k), None)
    if "SYNTHETIC" in r["evidence_label"]:
        F.append(_f("data_provenance", "blocking", "Campaign ran on a synthetic test fixture; results are not evidence about markets.", ev))
    else:
        F.append(_f("data_provenance", "info", f"Dataset {r['dataset']['id']} passed the gate ({'; '.join(r['dataset']['gate'])}); verification record {str(r['dataset']['verification_sha256'])[:12]}.", ev))
    for o in r["dataset"].get("obligations", []): F.append(_f("ip_licensing", "info", f"Obligation carried forward: {o}", ev))
    F.append(_f("execution_realism", "concern", "Fills are reconstructed from historical trades and reserves with declared latency, fees, tips and landing failure; they are not executable quotes and omit adverse selection by faster bots.", ev))
    ff = {k: m["failed_fills"] for k, m in strat.items()}
    if any(ff.values()): F.append(_f("execution_realism", "info", f"Failed fills counted per strategy: {ff}", ev))
    sig = []
    for k, m in strat.items():
        if k == ctrl: continue
        n = m["n"]
        if n < 30: F.append(_f("statistical_weaknesses", "concern", f"{k}: only {n} evaluation trades; below the 30-trade minimum for any view.", ev))
        q = m.get("q_bh")
        if q is not None and q < 0.10 and n >= 30:
            dsr = (m.get("deflated_sharpe") or {}).get("dsr")
            folds = [x for x in m.get("dev_walk_forward_fold_means") or [] if x is not None]
            stable = folds and all(x > 0 for x in folds) or (folds and all(x < 0 for x in folds))
            sig.append(k)
            F.append(_f("scientific_validity", "info" if (dsr or 0) > 0.95 and stable else "concern",
                        f"{k}: BH q={q:.3f} vs random; DSR={dsr}; dev folds {['%.2f' % x for x in folds]} ({'consistent' if stable else 'unstable'}).", ev))
    if r.get("pbo") and r["pbo"]["pbo"] > 0.5:
        F.append(_f("statistical_weaknesses", "concern", f"Probability of backtest overfitting {r['pbo']['pbo']:.2f} over {r['pbo']['splits']} CSCV splits: in-sample winners tend to underperform out of sample.", ev))
    neg = [k for k, m in strat.items() if m["mean_return_pct"] is not None and m["mean_return_pct"] < 0]
    if neg: F.append(_f("negative_findings", "info", f"Negative mean return after reconstructed costs: {', '.join(neg)}. Published, not discarded.", ev))
    for b, info in r.get("blocked", {}).items(): F.append(_f("data_provenance", "concern", f"{b} BLOCKED: {info['why']}", ev))
    F.append(_f("counterarguments", "info", "One trading day is one regime; any apparent edge may be specific to 2026-10-15 conditions and to the collector's coverage.", ev))
    F.append(_f("infrastructure", "info", f"Runtime {r['runtime_s']} s; bucketed rows {r['bucketing']['rows']}; arena authority: NONE.", ev))
    F.append(_f("security", "info", "No network, signing or execution path exists in the arena; results cannot change runtime configuration.", ev))
    blocking = [f for f in F if f["severity"] == "blocking"]
    if blocking: verdict, why = "BLOCKED", blocking[0]["claim"]
    elif sig: verdict, why = "ACCEPT_FOR_FURTHER_RESEARCH", f"{', '.join(sig)} beat the random control after multiple-testing correction; next step is a forward observation-only test, not promotion."
    else: verdict, why = "INCONCLUSIVE", "No strategy beat the random control after multiple-testing correction on the evaluation period."
    gaps = [{"creator_history": "creator_history_rugs", "funding_diversity": "holder_independence_clustering"}[i["requires"]] for i in r.get("blocked", {}).values()]
    return _record("campaign", r["campaign_id"], F, verdict, why, gaps, author="council:deterministic")


def review_dataset(ds_id, state=None) -> dict:
    _, by_id = gate._load(); ds = by_id[ds_id]; F = []
    for wf in ("download", "internal_research", "experiment_campaign", "publish_aggregates", "business_use"):
        d = gate.decide(ds_id, wf, state=state)
        F.append(_f("ip_licensing" if wf in ("publish_aggregates", "business_use") else "data_provenance",
                    "info" if d.allowed else "concern", f"{wf}: {'allowed' if d.allowed else 'denied'} - {'; '.join(d.reasons)[:180]}", "registry/datasets.json"))
    for b in ds.get("known_biases", []): F.append(_f("scientific_validity", "concern", f"Known bias: {b}", "registry/datasets.json"))
    allowed = gate.decide(ds_id, "experiment_campaign", state=state).allowed
    verdict = "ACCEPT_FOR_FURTHER_RESEARCH" if allowed else "BLOCKED"
    return _record("dataset", ds_id, F, verdict, "gate permits campaigns" if allowed else "gate denies campaigns until the listed conditions are met", [], author="council:deterministic")


def agent_review(subject_kind, subject_id, findings, verdict, rationale, *, role) -> dict:
    permissions.check(role, "submit_review")
    if verdict == "ACCEPT_FOR_FURTHER_RESEARCH" and subject_kind == "promotion":
        raise permissions.PermissionDenied("agents cannot recommend their own promotion")
    F = [_f(f["dimension"], f["severity"], f["claim"], f.get("evidence", "agent")) for f in findings]
    return _record(subject_kind, subject_id, F, verdict, rationale, [], author=f"agent:{role}")


def _record(kind, sid, findings, verdict, rationale, gaps, author):
    assert verdict in VERDICTS
    rec = {"schema": "sentinuity.council.review/1", "subject": {"kind": kind, "id": sid}, "author": author, "at": time.time(),
           "findings": findings, "verdict": verdict, "rationale": redact(rationale), "research_gaps": gaps,
           "human_approval_required": True, "approval": None,
           "covered_dimensions": sorted({f["dimension"] for f in findings})}
    rec["record_id"] = hashlib.sha256(json.dumps(rec, sort_keys=True, default=str).encode()).hexdigest()[:16]
    return rec


def save(rec, state=None):
    d = Path(state or gate.STATE) / "council"; d.mkdir(parents=True, exist_ok=True)
    with open(d / "reviews.jsonl", "a") as f: f.write(json.dumps(rec) + "\n")
    events.emit("council>owner", "review", f"{rec['subject']['kind']}:{rec['subject']['id']} {rec['verdict']}", state=state)
    return rec


def approve(record_id, *, role, decision, note, state=None):
    permissions.check(role, "approve_promotion")
    d = Path(state or gate.STATE) / "council"; d.mkdir(parents=True, exist_ok=True)
    with open(d / "approvals.jsonl", "a") as f:
        f.write(json.dumps({"record_id": record_id, "decision": decision, "note": redact(note), "by": role, "at": time.time()}) + "\n")
