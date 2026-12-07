#!/usr/bin/env python3
"""release_check.py - content gate for the public candidate (not a version-only check).

    python release_check.py [--root DIR] [--json out.json]

Fails (exit 1) if any file in the tree matches a forbidden file name, signer/order-execution pattern or
secret/identifier pattern that is not listed, with a reason, in RELEASE_ALLOWLIST.json. Matches are
printed masked. Also runs the installer prototype's own signer_scan as a second, independent scan.
Patterns are assembled from fragments so this file does not match itself.
"""
from __future__ import annotations
import argparse, importlib.util, json, os, re, sys

J = "".join
FORBIDDEN_NAME = re.compile(J([r"(^|/)(\.env(\..*)?|.*key", r"pair.*|id\.json|.*\.(db|db-wal|db-shm|db-journal|sqlite3?|wal|log|pem|key|p12|pfx)|live_", r"trading\.py|substrate_live_guard\.py|family", r"_live\.enable)$"]), re.I)
SIGNER = [
    (J(["sol", "ders"]), "signer library"), (J([r"\bKey", r"pair\b"]), "keypair type"), (J(["nacl", r"\.sign"]), "ed25519 signing"),
    (J(["from_", "secret_key"]), "secret-key loader"), (J([r"sign_", r"(versioned_)?transaction"]), "transaction signing"),
    (J([r"send_", r"(raw_)?transaction|send", r"Transaction"]), "transaction submission"),
    (J(["Versioned", "Transaction"]), "transaction object"), (J(["swap", "Transaction"]), "swap transaction"),
    (J(["quote-api", r"\.jup"]), "swap API"), (J(["trade", "-local"]), "trade API"), (J([r"/api/", "trade"]), "trade API"),
    (J([r"LIVE_", "ENABLE"]), "live-enable flag"), (J(["family_", "live"]), "live-enable flag"),
]
SECRET = [
    (J([r"-----BEGIN [A-Z ]*PRIV", r"ATE KEY-----"]), "private key block"), (J([r"\bgh[pousr]_", r"[A-Za-z0-9]{30,}"]), "GitHub token"),
    (J([r"github_", r"pat_[A-Za-z0-9_]{20,}"]), "GitHub token"), (J([r"\bsk-", r"[A-Za-z0-9_-]{20,}"]), "API key"),
    (J([r"\bxai-", r"[A-Za-z0-9]{20,}"]), "API key"), (J([r"\bAKI", r"A[0-9A-Z]{16}\b"]), "AWS key"),
    (J([r"(?i)bearer\s+", r"[A-Za-z0-9._-]{20,}"]), "bearer token"),
    (J([r"(?i)(api[_-]?key|secret|token|passw(or)?d)\s*[:=]\s*['\"]", r"[^'\"\s]{8,}"]), "assigned credential"),
    (J([r"\b[1-9A-HJ-NP-Za-km-z]{", r"32,44}\b"]), "base58 id (wallet/mint/account)"),
    (J([r"\b[1-9A-HJ-NP-Za-km-z]{", r"86,90}\b"]), "base58 secret"),
    (J([r"\b[0-9a-f]{", r"32}\b"]), "32-hex id (account id?)"),
    (J([r"[A-Za-z0-9._%+-]+@", r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}"]), "email address"),
    (J([r"/home/", r"[A-Za-z0-9_.-]+"]), "home path"), (J([r"/Users/", r"[A-Za-z0-9_.-]+"]), "home path"),
    (J([r"(?i)[A-Z]:\\\\?Users\\\\?", r"[A-Za-z0-9_.-]+"]), "home path"),
    (J([r"\b(?!127\.|0\.0\.|10\.|192\.168\.)", r"\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"]), "IPv4 address"),
    (J([r"(?i)sentinuity", "labs-HP"]), "host name"),
]
TEXT_EXT = (".py", ".md", ".sql", ".json", ".txt", ".html", ".cfg", ".toml", ".ini", ".sh", ".bat", ".ps1", ".cmd", ".csv", ".yml", ".yaml")


def mask(s):
    return s if len(s) <= 6 else s[:3] + "*" * min(8, len(s) - 5) + s[-2:]


def scan(root):
    allow = {}
    ap = os.path.join(root, "RELEASE_ALLOWLIST.json")
    if os.path.exists(ap):
        allow = {(a["file"], a["category"]): a["reason"] for a in json.load(open(ap, encoding="utf-8"))}
    hits, files = [], 0
    for dp, dns, fns in os.walk(root):
        # Scan what would be committed: skip caches, git metadata, quickstart output and any virtualenv.
        dns[:] = [d for d in dns if d not in ("__pycache__", ".git", "quickstart_out")
                  and not os.path.exists(os.path.join(dp, d, "pyvenv.cfg"))]
        for fn in fns:
            p = os.path.join(dp, fn); rel = os.path.relpath(p, root).replace(os.sep, "/"); files += 1
            if FORBIDDEN_NAME.search(rel):
                hits.append({"file": rel, "line": 0, "category": "forbidden file", "match": fn}); continue
            if not fn.endswith(TEXT_EXT) and fn != "LICENSE":  # LICENSE is plain text: scan it like any other
                if not fn.endswith((".png", ".gitignore")):
                    hits.append({"file": rel, "line": 0, "category": "unreviewed binary/unknown file", "match": fn})
                continue
            for i, line in enumerate(open(p, encoding="utf-8", errors="replace"), 1):
                for kind, pats in (("signer/order", SIGNER), ("secret/identifier", SECRET)):
                    for rx, why in pats:
                        for m in re.finditer(rx, line):
                            hits.append({"file": rel, "line": i, "category": "%s: %s" % (kind, why), "match": mask(m.group(0))})
    for h in hits:
        h["allowed"] = allow.get((h["file"], h["category"]))
    return files, hits


def installer_signer_scan(root):
    p = os.path.join(root, "prototypes", "installer_preflight", "sentinuity_setup.py")
    if not os.path.exists(p):
        return None
    spec = importlib.util.spec_from_file_location("sentinuity_setup_rc", p); m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.signer_scan(root)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--root", default=os.path.dirname(os.path.abspath(__file__))); ap.add_argument("--json")
    a = ap.parse_args()
    files, hits = scan(a.root)
    inst = installer_signer_scan(a.root)
    blocking = [h for h in hits if not h["allowed"]]
    # The installer's signer_scan matches its own deny-list; any hit in another file blocks.
    self_f = "prototypes/installer_preflight/sentinuity_setup.py:"
    for x in (inst or []):
        if not x.startswith(self_f):
            blocking.append({"file": x.split(":")[0], "line": 0, "category": "installer signer_scan", "match": x, "allowed": None})
    allowed = [h for h in hits if h["allowed"]]
    for h in blocking:
        print("BLOCK %s:%d  %s  [%s]" % (h["file"], h["line"], h["category"], h["match"]))
    for h in allowed:
        print("allow %s:%d  %s  -> %s" % (h["file"], h["line"], h["category"], h["allowed"]))
    print("installer signer_scan: %s" % ("not run" if inst is None else ("%d hit(s): %s" % (len(inst), inst) if inst else "0 hits")))
    verdict = "PASS" if not blocking else "FAIL"
    print("RELEASE_CHECK %s files=%d blocking=%d allowed=%d" % (verdict, files, len(blocking), len(allowed)))
    if a.json:
        json.dump({"verdict": verdict, "files": files, "blocking": blocking, "allowed": allowed, "installer_signer_scan": inst},
                  open(a.json, "w", encoding="utf-8"), indent=1)
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
