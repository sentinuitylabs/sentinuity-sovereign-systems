#!/usr/bin/env python3
"""Public paper-only boundary check (run in CI).

1. services/live_trading.py: every signing/submission function must be bound LAST by the
   PUBLIC_GITHUB_PAPER_ONLY_HARD_STUB block, and each stub must refuse (return a blocked result,
   None/False, or raise). Nothing after the block may rebind those names.
2. No other module in the historical framework may contain a raw sendTransaction RPC call or a
   transaction-signing call outside the stubbed module.
3. The supported research preview folders contain no signer, order, wallet or network code
   (research-commons is checked strictly; the paper labs reuse their own release_check.py).
Exit 0 = PASS, 1 = FAIL. Standard library only; reads files, runs nothing.
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARDED = ["_real_submission_contract", "_real_exit_contract", "_load_keypair", "get_live_wallet_balance",
           "preflight_live_buy", "execute_live_buy", "execute_live_sell", "_execute_jupiter_swap", "is_live_mode"]
MARK = "PUBLIC_GITHUB_PAPER_ONLY_HARD_STUB_20261002"
fails: list[str] = []


def check_stub() -> None:
    p = ROOT / "services" / "live_trading.py"
    src = p.read_text(encoding="utf-8")
    start = next((i for i, l in enumerate(src.splitlines(), 1) if f"=== {MARK} ===" in l), None)
    end = next((i for i, l in enumerate(src.splitlines(), 1) if f"=== END {MARK} ===" in l), None)
    if not start or not end or end < start:
        fails.append("live_trading.py: hard-stub block markers missing"); return
    tree = ast.parse(src)
    last: dict[str, ast.AST] = {}
    for node in tree.body:                                   # module-level bindings, in order
        names = []
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)): names = [node.name]
        elif isinstance(node, ast.Assign): names = [t.id for t in node.targets if isinstance(t, ast.Name)]
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)) and isinstance(node.target, ast.Name): names = [node.target.id]
        elif isinstance(node, (ast.Import, ast.ImportFrom)): names = [(a.asname or a.name).split(".")[0] for a in node.names]
        for n in names: last[n] = node
    for n in GUARDED:
        node = last.get(n)
        if node is None: fails.append(f"live_trading.py: {n} not defined"); continue
        if not (start < node.lineno < end): fails.append(f"live_trading.py: final binding of {n} (line {node.lineno}) is outside the hard stub"); continue
        if not isinstance(node, ast.FunctionDef): fails.append(f"live_trading.py: {n} stub is not a function"); continue
        body = [b for b in node.body if not (isinstance(b, ast.Expr) and isinstance(getattr(b, "value", None), ast.Constant))]
        ok = len(body) == 1 and (isinstance(body[0], ast.Raise) or isinstance(body[0], ast.Return))
        if ok and isinstance(body[0], ast.Return):
            v = body[0].value; seg = ast.get_source_segment(src, v) or ""
            ok = (isinstance(v, ast.Constant) and v.value in (None, False)) or \
                 (isinstance(v, ast.Tuple) and isinstance(v.elts[0], ast.Constant) and v.elts[0].value is False) or \
                 (isinstance(v, ast.Dict) and re.search(r'"blocked":\s*True', seg) and not re.search(r'"(?:ok|success|submitted|allowed)":\s*True', seg))
        if not ok: fails.append(f"live_trading.py: stub for {n} does not clearly refuse")
    tail = src.splitlines()[end:]
    if any(l.strip() and not l.strip().startswith("#") for l in tail):
        fails.append("live_trading.py: code after the hard-stub block")


def check_framework() -> None:
    raw_send = re.compile(r'["\']sendTransaction["\']|send_raw_transaction|\.send_transaction\(|sign_transaction\(|VersionedTransaction\(')
    files = sorted(f for d in ("core", "services", "ui", "wallets", "launch", "tools") for f in ROOT.joinpath(d).rglob("*.py"))
    for f in files:
            rel = f.relative_to(ROOT).as_posix()
            if rel in ("services/live_trading.py", "tools/public_boundary_check.py"): continue
            src = f.read_text(encoding="utf-8", errors="replace")
            for m in raw_send.finditer(src):
                line = src[:m.start()].count("\n") + 1; text = src.splitlines()[line - 1]
                if re.search(r"re\.compile|r[\"']\\b", text): continue        # detection patterns, not calls
                fails.append(f"{rel}:{line}: transaction submission/signing outside the stubbed module")


def check_preview() -> None:
    signer = re.compile(r"(?i)private[_ ]?key|keypair|send_?transaction|sign_?transaction|place_?order|create_?order|seed[_ ]phrase|mnemonic|solders|web3|ccxt")
    netmod = re.compile(r"^\s*(?:import|from)\s+(?:requests|urllib|http|aiohttp|websocket|subprocess|ftplib|smtplib|asyncio)\b", re.M)
    for f in sorted((ROOT / "research-commons").rglob("*")):
        if f.suffix not in (".py", ".json") or "tests" in f.parts: continue
        src = f.read_text(encoding="utf-8", errors="replace"); rel = f.relative_to(ROOT).as_posix()
        if signer.search(src): fails.append(f"{rel}: signer/order/wallet term present")
        if f.suffix == ".py" and netmod.search(src): fails.append(f"{rel}: network or process module imported")


check_stub(); check_framework(); check_preview()
for m in fails: print("[FAIL]", m)
print("PUBLIC BOUNDARY CHECK:", "PASS" if not fails else f"FAIL ({len(fails)})")
sys.exit(1 if fails else 0)
