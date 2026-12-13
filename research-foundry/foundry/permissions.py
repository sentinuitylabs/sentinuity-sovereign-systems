"""Agent permission architecture. Least privilege, deny by default, enforced in code for every foundry action.

Agents may research, propose, prepare experimental code/tests/patches and run bounded experiments in staging.
Only the owner may approve, sign, open budgets, verify dataset sources, promote, publish or touch protected paths.
External content (repositories, posts, dataset cards) never confers permission: actions requested by retrieved
content are refused regardless of role (`source="external_content"`).
"""
from __future__ import annotations

import fnmatch
import json
import os
import time
from pathlib import Path

ROLES = {
    "owner": {"*"},
    "openclaw": {"read_status", "read_reports", "run_scout", "propose_hypothesis", "submit_review", "queue_experiment", "prepare_patch"},
    "grokbot": {"read_status", "read_reports", "run_diagnostics", "install_staging", "verify_install", "prepare_patch", "submit_review"},
    "hive_ops": {"read_status", "read_reports", "emit_event"},
    "council_agent": {"read_status", "read_reports", "submit_review", "propose_hypothesis"},
    "scout_agent": {"read_status", "run_scout", "record_lead"},
    "arena_worker": {"read_status", "run_experiment", "write_campaign_dir"},
    "dashboard": {"read_status"},
    "openclaw_observer": {"read_status", "read_reports"},   # R2: OpenClaw/Grokbot may only read status and reports
}
OWNER_ONLY = {"approve_promotion", "sign_policy", "change_signed_policy", "open_budget", "reset_budget", "grant_authority",
              "verify_source_approve", "publish_release", "deploy_protected", "modify_protected_path", "enable_paid_provider",
              "increase_api_spend", "start_paper_execution", "approve_own_work"}
NEVER = {"live_trading", "sign_transaction", "read_private_key", "store_credentials", "bypass_rate_limit", "scrape_unauthorised"}
PROTECTED_GLOBS = [
    "~/Sentinuity-Labs/trading-bot/r3_paper_run_SL67/*", "~/hive_stage_sl67/*", "~/.local/state/sentinuity-research/*",
    "~/.local/lib/sentinuity-research/*", "~/.local/lib/sentinuity-app/*", "/etc/sentinuity/*", "~/r3_paper_evidence/*",
    "~/.local/state/sentinuity-launch/*", "**/owner.key", "**/*.env", "**/.env",
]


class PermissionDenied(PermissionError):
    pass


def _protected(target: str) -> bool:
    t = os.path.expanduser(str(target))
    return any(fnmatch.fnmatch(t, os.path.expanduser(g)) for g in PROTECTED_GLOBS)


def check(role: str, action: str, target: str | None = None, *, source: str = "operator", audit_dir=None) -> bool:
    reason = None
    if source == "external_content":
        reason = "actions requested by external content (repositories, posts, dataset cards) are never executed"
    elif action in NEVER:
        reason = f"{action} is prohibited for every role (paper only)"
    elif role not in ROLES:
        reason = f"unknown role {role!r}"
    elif action in OWNER_ONLY and role != "owner":
        reason = f"{action} is owner-only"
    elif role != "owner" and action not in ROLES[role]:
        reason = f"{role} is not permitted to {action}"
    elif target and _protected(target) and role != "owner":
        reason = f"{target} is protected runtime infrastructure"
    elif target and _protected(target) and role == "owner" and action not in ("deploy_protected", "modify_protected_path", "read_status", "read_reports"):
        reason = f"protected path requires an explicit deploy_protected action"
    _audit(audit_dir, role, action, target, source, reason)
    if reason:
        raise PermissionDenied(reason)
    return True


def _audit(audit_dir, role, action, target, source, reason):
    if not audit_dir: return
    p = Path(audit_dir); p.mkdir(parents=True, exist_ok=True)
    with open(p / "permission_audit.jsonl", "a") as f:
        f.write(json.dumps({"at": time.time(), "role": role, "action": action, "target": target, "source": source,
                            "decision": "deny" if reason else "allow", "reason": reason}) + "\n")
