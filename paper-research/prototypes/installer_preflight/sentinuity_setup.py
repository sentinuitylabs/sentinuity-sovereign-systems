#!/usr/bin/env python3
"""Sentinuity Labs private setup (INSTALLER_CANDIDATE_20261206_R5). Standard library only. Per-user, no admin.

PRIVATE BUILD: not for public release until the package runs without the signer and passes clean-machine tests.

Commands:
  preflight      check this machine (no network calls)
  install        install a payload directory (verifies checksums, signer scan, atomic, rolls back on failure)
  rescan         re-check machine and verify installed files
  rollback       switch back to the previous installed version (data kept)
  uninstall      remove app files (data kept unless --remove-data --yes)
  providers      optional provider setup (names and keys stored locally, values never printed)
  replay         run the offline replay of the pinned sample (no network)
  open-dashboard open the local coverage view (never starts paper)
  start-paper    start paper mode (this private build: offline replay only; never opens the dashboard)
  wizard         interactive: preflight -> install -> optional providers -> two separate choices
Global: --root <dir> overrides the install location (default: per-user data directory).
"""
from __future__ import annotations

import argparse, datetime as dt, hashlib, json, os, platform, re, shutil, socket, stat, subprocess, sys, tempfile

PRODUCT = "SentinuityLabs"
SUPPORTED_PY = ((3, 10), (3, 14))
MIN_FREE_MB = 500
PORTS = {"dashboard": 8501, "hive": 8787}

# ---- signer / live-path exclusion ---------------------------------------------------------------
FORBIDDEN_NAMES = re.compile(r"(^|/)(live_trading\.py|substrate_live_guard\.py|\.env(\..*)?|.*keypair.*\.json|id\.json)$", re.I)
FORBIDDEN_TEXT = [
    (re.compile(r"^\s*(from|import)\s+solders\b", re.M), "Solana signing library import"),
    (re.compile(r"execute_live_(buy|sell)"), "live order function"),
    (re.compile(r"SOLANA_PRIVATE_KEY"), "private key variable"),
    (re.compile(r"_load_keypair"), "keypair loader"),
    (re.compile(r"stage_live_order"), "live order staging"),
    (re.compile(r"sendTransaction|send_raw_transaction"), "transaction send"),
    (re.compile(r"SENTINUITY_PRIVATE_LIVE_ENABLE|LIVE_TRADING_ENABLED"), "live enable flag"),
]
FORBIDDEN_PROVIDER_KEY = re.compile(r"(PRIVATE_KEY|SECRET_KEY|SEED|MNEMONIC|KEYPAIR|LIVE_ENABLE|LIVE_ACK|WALLET)", re.I)
PROVIDERS = {  # name -> (role, env var for its key or URL)
    "jupiter": ("exit quote (paper)", "JUPITER_API_KEY"),
    "helius": ("Solana RPC", "HELIUS_RPC_URL"),
    "chainstack": ("Solana RPC", "CHAINSTACK_RPC_URL"),
    "quicknode": ("Solana RPC / Metis quote", "QUICKNODE_RPC_URL"),
    "birdeye": ("market context (not executable)", "BIRDEYE_API_KEY"),
    "dexscreener": ("market context (not executable)", ""),
    "coingecko": ("reference prices (not executable)", "COINGECKO_API_KEY"),
    "openclaw": ("optional local agent runtime", "OPENCLAW_GATEWAY_URL"),
}
# What each provider adds, and what is lost without it. Offline replay needs none of them.
PROVIDER_INFO = {
    "jupiter": ("Exact-size sell quotes for most tokens: the main source of executable exit prices in connected paper.",
                "Connected paper would have executable exit quotes only for Pump-curve tokens (via an RPC)."),
    "helius": ("Solana RPC: reads Pump curve accounts for exact curve quotes and confirms on-chain state.",
               "Without any RPC (Helius, Chainstack or QuickNode) there are no Pump-curve exact quotes."),
    "chainstack": ("Solana RPC alternative to Helius.", "Same as Helius if no other RPC is set."),
    "quicknode": ("Solana RPC, plus Metis quotes where your plan includes them.", "Same as Helius if no other RPC is set; no Metis quotes."),
    "birdeye": ("Market context: prices, volume and holder data. Observation only, never an executable quote.",
                "Less market context for research views; executable quotes are unaffected."),
    "dexscreener": ("Market context: pairs and price changes. Observation only.", "Less market context; executable quotes are unaffected."),
    "coingecko": ("Reference prices such as SOL/USD for reporting.", "USD conversions fall back to quote-derived SOL prices where available."),
    "openclaw": ("Optional local agent runtime for the Council. Not needed for paper or replay.", "No local agent runtime; everything else works."),
}
FEATURES = [  # (feature, needs any of, note)
    ("Offline replay of the pinned sample", [], "always available"),
    ("Executable exit quotes, most tokens (connected paper)", ["jupiter"], "connected paper is not in this private build yet"),
    ("Executable exit quotes, Pump-curve tokens (connected paper)", ["helius", "chainstack", "quicknode"], "connected paper is not in this private build yet"),
    ("Metis quotes", ["quicknode"], "only if your QuickNode plan includes Metis"),
    ("Market context in research views", ["birdeye", "dexscreener"], "observations, never executable"),
    ("USD reference prices", ["coingecko"], "falls back to quote-derived prices"),
    ("Local agent runtime (OpenClaw)", ["openclaw"], "optional"),
]
DEFAULT_ACCENT = "#7ce8d8"
NAME_RX = re.compile(r"^[\w .'\-]{1,40}$", re.U)


def _lum(hexcol):
    def ch(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def coverage_report(configured):
    rows = []
    for feat, needs, note in FEATURES:
        have = not needs or any(n in configured for n in needs)
        rows.append({"feature": feat, "available": have, "needs_one_of": needs, "note": note})
    return rows


def signer_scan(root: str) -> list[str]:
    hits = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in ("__pycache__",)]
        for fn in fns:
            p = os.path.join(dp, fn); rel = os.path.relpath(p, root).replace(os.sep, "/")
            if FORBIDDEN_NAMES.search(rel):
                hits.append(f"{rel}: forbidden file"); continue
            if os.path.getsize(p) > 5_000_000 or not fn.endswith((".py", ".js", ".json", ".html", ".txt", ".md", ".cfg", ".toml", ".ini", ".bat", ".ps1", ".sh")):
                continue
            text = open(p, encoding="utf-8", errors="replace").read()
            for rx, why in FORBIDDEN_TEXT:
                if rx.search(text):
                    hits.append(f"{rel}: {why}")
    return hits


# ---- helpers ------------------------------------------------------------------------------------
def default_root(os_name=None, env=None, plat=None) -> str:
    os_name, env, plat = os_name or os.name, env if env is not None else os.environ, plat or sys.platform
    if os_name == "nt":
        import ntpath
        base = env.get("LOCALAPPDATA") or ntpath.join(env.get("USERPROFILE", "C:\\Users\\Default"), "AppData", "Local")
        return ntpath.join(base, PRODUCT)
    if plat == "darwin":
        return os.path.expanduser(f"~/Library/Application Support/{PRODUCT}")
    return os.path.join(env.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "sentinuity-labs")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 16), b""):
            h.update(b)
    return h.hexdigest()


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def redact(text: str, secrets: list[str]) -> str:
    for s in sorted((s for s in secrets if s and len(s) >= 4), key=len, reverse=True):
        text = text.replace(s, "[redacted]")
    return re.sub(r"(api[_-]?key=)[^&\s]+", r"\1[redacted]", text, flags=re.I)


class Ctx:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.app = os.path.join(self.root, "app"); self.config = os.path.join(self.root, "config")
        self.data = os.path.join(self.root, "data"); self.logs = os.path.join(self.root, "logs")
        self.state_file = os.path.join(self.config, "install_state.json")

    def state(self):
        try:
            return json.load(open(self.state_file, encoding="utf-8"))
        except (OSError, ValueError):
            return {"current": None, "previous": None, "history": []}

    def save_state(self, st):
        os.makedirs(self.config, exist_ok=True)
        tmp = self.state_file + ".tmp"
        json.dump(st, open(tmp, "w", encoding="utf-8"), indent=1)
        os.replace(tmp, self.state_file)

    def log(self, msg, secrets=()):
        os.makedirs(self.logs, exist_ok=True)
        with open(os.path.join(self.logs, "setup.log"), "a", encoding="utf-8") as f:
            f.write(f"{now()} {redact(msg, list(secrets))}\n")

    def current_app(self):
        cur = self.state().get("current")
        return os.path.join(self.app, cur) if cur else None


# ---- preflight ----------------------------------------------------------------------------------
def port_free(port: int) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", port)); return True
    except OSError:
        return False
    finally:
        s.close()


def preflight(root: str, py_version=None, required_modules=("sqlite3", "json", "venv")) -> dict:
    checks = []
    add = lambda name, status, detail: checks.append({"check": name, "status": status, "detail": detail})
    v = py_version or sys.version_info[:2]
    lo, hi = SUPPORTED_PY
    add("python_version", "pass" if lo <= tuple(v) <= hi else "fail",
        f"{v[0]}.{v[1]} (supported {lo[0]}.{lo[1]}–{hi[0]}.{hi[1]})")
    osn, arch = platform.system(), platform.machine().lower()
    tested = {("Windows", "amd64"), ("Linux", "x86_64")}
    add("os_arch", "pass" if (osn, arch) in tested else "warn", f"{osn} {arch}" + ("" if (osn, arch) in tested else " (untested platform)"))
    for m in required_modules:
        try:
            __import__(m); add(f"module:{m}", "pass", "available")
        except ImportError:
            add(f"module:{m}", "fail", "missing from this Python")
    try:
        import sqlite3
        add("sqlite_version", "pass" if tuple(int(x) for x in sqlite3.sqlite_version.split(".")[:2]) >= (3, 31) else "fail", sqlite3.sqlite_version)
    except ImportError:
        pass
    # install location: writable, unicode/space-safe, free space
    created_top = None  # preflight leaves no folders behind
    anc = os.path.abspath(root)
    while not os.path.exists(anc):
        created_top, anc = anc, os.path.dirname(anc)
    try:
        os.makedirs(root, exist_ok=True)
        probe_dir = tempfile.mkdtemp(prefix="probe ünï ", dir=root)
        with open(os.path.join(probe_dir, "probé file.txt"), "w", encoding="utf-8") as f:
            f.write("ok")
        shutil.rmtree(probe_dir)
        add("install_location", "pass", f"{root} is writable (spaces and non-ASCII names OK)")
    except OSError as e:
        add("install_location", "fail", f"{root} not writable: {e.strerror or e}")
    try:
        free_mb = shutil.disk_usage(anc).free // (1 << 20)
        add("free_space", "pass" if free_mb >= MIN_FREE_MB else "fail", f"{free_mb} MB free (need {MIN_FREE_MB})")
    except OSError as e:
        add("free_space", "warn", f"could not measure: {e}")
    for name, port in PORTS.items():
        add(f"port:{name}", "pass" if port_free(port) else "warn",
            f"127.0.0.1:{port} " + ("free" if port_free(port) else "in use; another port will be needed"))
    for pkg in ("streamlit", "requests", "dotenv", "pandas"):
        try:
            __import__(pkg); add(f"optional:{pkg}", "pass", "installed")
        except ImportError:
            add(f"optional:{pkg}", "info", "not installed; only needed for the full dashboard, not for offline replay")
    node = shutil.which("node")
    if node:
        try:
            out = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=5).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            out = "present (version unreadable)"
        add("optional:node", "info", f"{out}; OpenClaw stays optional")
    else:
        add("optional:node", "info", "not found; OpenClaw is optional and not required")
    if created_top and os.path.isdir(created_top):
        shutil.rmtree(created_top, ignore_errors=True)
    ctx = Ctx(root); st = ctx.state()
    add("existing_install", "info", f"current={st.get('current')} previous={st.get('previous')}" if st.get("current") else "none")
    add("network", "info", "not required; preflight made no network calls")
    ok = not any(c["status"] == "fail" for c in checks)
    return {"ok": ok, "root": root, "checks": checks, "at_utc": now()}


# ---- install / rollback / uninstall ---------------------------------------------------------------
class InstallError(Exception):
    pass


# PAYLOAD_SHA_BINDING_R5_20261206: the payload's identity is the sha256 of its manifest.json. The manifest lists the
# sha256 of every file and unlisted files are refused, so this one value pins the whole payload. The manifest used to
# attest only to itself: a payload with a changed file and a regenerated manifest verified cleanly.
PAYLOAD_PIN_NAME = "PAYLOAD_SHA256"


def payload_sha256(payload: str) -> str:
    return sha256(os.path.join(payload, "manifest.json"))


def expected_payload_sha256(payload: str, explicit: str | None = None):
    """(value, source): an explicit value wins, else the PAYLOAD_SHA256 pin beside the payload (bundle root)."""
    if explicit:
        return explicit.strip().lower(), "argument"
    pin = os.path.join(os.path.dirname(os.path.abspath(payload)), PAYLOAD_PIN_NAME)
    if os.path.isfile(pin):
        v = open(pin, encoding="utf-8").read().split()
        return (v[0].strip().lower() if v else ""), "bundle pin"
    return None, None


def verify_payload(payload: str, expect_sha256: str | None = None) -> dict:
    mpath = os.path.join(payload, "manifest.json")
    if not os.path.isfile(mpath):
        raise InstallError("payload has no manifest.json")
    if expect_sha256 is not None:
        got = payload_sha256(payload)
        if got != expect_sha256:
            raise InstallError(f"payload sha256 {got[:16]} does not match the pinned {expect_sha256[:16]}: refusing")
    man = json.load(open(mpath, encoding="utf-8"))
    for rel, digest in man["files"].items():
        p = os.path.join(payload, rel)
        if not os.path.isfile(p):
            raise InstallError(f"missing file: {rel}")
        if sha256(p) != digest:
            raise InstallError(f"checksum mismatch: {rel}")
    listed = set(man["files"]) | {"manifest.json"}
    extra = [os.path.relpath(os.path.join(dp, f), payload).replace(os.sep, "/") for dp, _, fs in os.walk(payload) for f in fs]
    extra = [x for x in extra if x not in listed and "__pycache__" not in x]
    if extra:
        raise InstallError(f"unlisted files in payload: {extra[:5]}")
    hits = signer_scan(payload)
    if hits:
        raise InstallError("signer/live-path material found: " + "; ".join(hits[:5]))
    return man


def install(ctx: Ctx, payload: str, fail_at: str | None = None, expect_sha256: str | None = None) -> dict:
    exp, exp_src = expected_payload_sha256(payload, expect_sha256)
    man = verify_payload(payload, exp)
    psha = payload_sha256(payload)
    ver = man["version"]
    if not re.fullmatch(r"[0-9A-Za-z._-]+", ver):
        raise InstallError("bad version string")
    target = os.path.join(ctx.app, ver)
    if os.path.exists(target):
        raise InstallError(f"version {ver} already installed")
    for d in (ctx.app, ctx.config, ctx.data, ctx.logs, os.path.join(ctx.root, "exports"), os.path.join(ctx.root, "backups")):
        os.makedirs(d, exist_ok=True)
    staging = os.path.join(ctx.app, f".staging-{ver}")
    shutil.rmtree(staging, ignore_errors=True)
    st_before = ctx.state()
    try:
        shutil.copytree(payload, staging)
        if fail_at == "after_copy":
            raise InstallError("simulated interruption after copy")
        for rel, digest in man["files"].items():
            if sha256(os.path.join(staging, rel)) != digest:
                raise InstallError(f"post-copy checksum mismatch: {rel}")
        os.replace(staging, target)
        if fail_at == "before_state":
            raise InstallError("simulated interruption before state commit")
        st = dict(st_before)
        st["previous"], st["current"] = st_before.get("current"), ver
        st["history"] = st_before.get("history", []) + [{"at_utc": now(), "action": "install", "version": ver,
                                                          "payload_sha256": psha, "payload_pin": exp_src}]
        ctx.save_state(st)
    except BaseException as e:
        shutil.rmtree(staging, ignore_errors=True)
        if ctx.state().get("current") != ver:
            shutil.rmtree(target, ignore_errors=True)
        ctx.log(f"install {ver} rolled back: {e}")
        raise
    ctx.log(f"installed {ver} (distribution={man.get('distribution')}) payload_sha256={psha} pin={exp_src or 'none'}")
    return {"installed": ver, "previous": st_before.get("current"), "distribution": man.get("distribution"),
            "public_release_allowed": man.get("public_release_allowed", False), "payload_sha256": psha,
            "payload_pin": exp_src}


def rollback(ctx: Ctx) -> dict:
    st = ctx.state()
    prev = st.get("previous")
    if not prev or not os.path.isdir(os.path.join(ctx.app, prev)):
        raise InstallError("no previous version to roll back to")
    st["current"], st["previous"] = prev, st.get("current")
    st["history"] = st.get("history", []) + [{"at_utc": now(), "action": "rollback", "version": prev}]
    ctx.save_state(st)
    ctx.log(f"rolled back to {prev}")
    return {"current": prev, "previous": st["previous"]}


def rescan(ctx: Ctx) -> dict:
    pf = preflight(ctx.root)
    app = ctx.current_app()
    integrity = {"installed": bool(app)}
    if app:
        man = json.load(open(os.path.join(app, "manifest.json"), encoding="utf-8"))
        bad = [rel for rel, d in man["files"].items() if not os.path.isfile(os.path.join(app, rel)) or sha256(os.path.join(app, rel)) != d]
        integrity.update({"version": man["version"], "files_checked": len(man["files"]), "changed_or_missing": bad,
                          "signer_scan": signer_scan(app)})
    ok = pf["ok"] and (not app or (not integrity["changed_or_missing"] and not integrity["signer_scan"]))
    ctx.log(f"rescan ok={ok}")
    return {"ok": ok, "preflight": pf, "integrity": integrity}


def uninstall(ctx: Ctx, remove_data=False, yes=False) -> dict:
    if remove_data and not yes:
        raise InstallError("--remove-data needs --yes")
    removed = []
    for d in ("app",) + (("data", "config", "logs", "exports", "backups") if remove_data else ()):
        p = os.path.join(ctx.root, d)
        if os.path.isdir(p):
            shutil.rmtree(p); removed.append(d)
    if not remove_data:
        st = ctx.state(); st.update({"current": None, "previous": None})
        st["history"] = st.get("history", []) + [{"at_utc": now(), "action": "uninstall_keep_data"}]
        ctx.save_state(st)
    return {"removed": removed, "data_kept": not remove_data}


# ---- providers ----------------------------------------------------------------------------------
def providers_set(ctx: Ctx, name: str, value: str | None) -> dict:
    name = name.lower()
    if name not in PROVIDERS:
        raise InstallError(f"unknown provider '{name}'. Choose from: {', '.join(PROVIDERS)}")
    role, var = PROVIDERS[name]
    if FORBIDDEN_PROVIDER_KEY.search(var or ""):
        raise InstallError("refused: signing or live-enable settings are not accepted here")
    os.makedirs(ctx.config, exist_ok=True)
    reg_path = os.path.join(ctx.config, "providers.json")
    reg = json.load(open(reg_path, encoding="utf-8")) if os.path.isfile(reg_path) else {}
    reg[name] = {"role": role, "enabled": True, "has_secret": bool(var and value), "set_at_utc": now()}
    json.dump(reg, open(reg_path, "w", encoding="utf-8"), indent=1)
    if var and value:
        if "\n" in value or "\r" in value:
            raise InstallError("value contains a line break")
        if name == "openclaw" and not re.fullmatch(r"(http|ws)://(127\.0\.0\.1|localhost):\d{2,5}/?", value):
            raise InstallError("OpenClaw gateway must be a loopback address (127.0.0.1 or localhost)")
        if var.endswith("_URL") and name != "openclaw" and not value.startswith("https://"):
            raise InstallError(f"{name} URL must start with https://")
        sec = os.path.join(ctx.config, "providers.env")
        lines = [l for l in (open(sec, encoding="utf-8").read().splitlines() if os.path.isfile(sec) else []) if not l.startswith(var + "=")]
        fd = os.open(sec + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("\n".join(lines + [f"{var}={value}"]) + "\n")
        os.replace(sec + ".tmp", sec)
        if os.name != "nt":
            os.chmod(sec, stat.S_IRUSR | stat.S_IWUSR)
    ctx.log(f"provider {name} configured (secret {'stored' if var and value else 'not needed'})", secrets=[value or ""])
    return {"provider": name, "role": role, "secret_stored": bool(var and value), "value": "[redacted]" if value else None}


def providers_list(ctx: Ctx) -> dict:
    reg_path = os.path.join(ctx.config, "providers.json")
    reg = json.load(open(reg_path, encoding="utf-8")) if os.path.isfile(reg_path) else {}
    return {"configured": reg, "available": {k: v[0] for k, v in PROVIDERS.items()},
            "note": "All providers are optional. Offline replay needs none. OpenClaw is optional."}


# ---- instance branding ----------------------------------------------------------------------------
def instance_set(ctx: Ctx, name: str, accent: str = DEFAULT_ACCENT) -> dict:
    name = " ".join((name or "").split())
    if not NAME_RX.fullmatch(name):
        raise InstallError("instance name: 1-40 letters, digits, spaces, . _ ' -")
    accent = (accent or DEFAULT_ACCENT).lower()
    if not re.fullmatch(r"#[0-9a-f]{6}", accent):
        raise InstallError("accent must look like #7ce8d8")
    ratio = contrast(accent, "#090e18")
    if ratio < 3.0:
        raise InstallError(f"accent too dark to see on the Sentinuity Labs background (contrast {ratio:.1f}:1, need 3:1)")
    os.makedirs(ctx.config, exist_ok=True)
    rec = {"brand": "Sentinuity Labs", "instance_name": name, "accent": accent, "contrast_vs_background": round(ratio, 2), "set_at_utc": now()}
    json.dump(rec, open(os.path.join(ctx.config, "instance.json"), "w", encoding="utf-8"), indent=1)
    ctx.log(f"instance named '{name}' accent {accent}")
    return rec


def instance_get(ctx: Ctx) -> dict:
    try:
        return json.load(open(os.path.join(ctx.config, "instance.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return {"brand": "Sentinuity Labs", "instance_name": None, "accent": DEFAULT_ACCENT}


def openclaw_status() -> dict:
    """Detect only. Never installs or starts OpenClaw."""
    node, oc = shutil.which("node"), shutil.which("openclaw")
    ver = lambda exe: (subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=5).stdout.strip() or "present") if exe else None
    try:
        return {"node": ver(node), "openclaw": ver(oc), "required": False,
                "note": "OpenClaw is optional. Paper, replay and the dashboard work without it."}
    except (OSError, subprocess.TimeoutExpired):
        return {"node": "present" if node else None, "openclaw": "present" if oc else None, "required": False, "note": "version check failed"}


def providers_coverage(ctx: Ctx) -> dict:
    reg_path = os.path.join(ctx.config, "providers.json")
    configured = set(json.load(open(reg_path, encoding="utf-8"))) if os.path.isfile(reg_path) else set()
    return {"configured": sorted(configured), "features": coverage_report(configured),
            "explanations": {k: {"contributes": v[0], "if_skipped": v[1]} for k, v in PROVIDER_INFO.items()}}


# ---- run choices (kept separate) ------------------------------------------------------------------
def replay(ctx: Ctx) -> dict:
    app = ctx.current_app()
    if not app:
        raise InstallError("not installed")
    out = os.path.join(ctx.data, "replay")
    inst = instance_get(ctx)
    r = subprocess.run([sys.executable, "-I", os.path.join(app, "replay.py"), app, out, inst.get("instance_name") or ""], capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise InstallError("replay failed: " + r.stderr.strip()[-400:])
    res = json.loads(r.stdout.strip().splitlines()[-1])
    expected = json.load(open(os.path.join(app, "manifest.json"), encoding="utf-8")).get("replay_expected_sha256")
    res.update({"expected_sha256": expected, "matches_reference": res["replay_sha256"] == expected, "output_dir": out})
    ctx.log(f"replay sha={res['replay_sha256']} match={res['matches_reference']}")
    return res


def open_dashboard(ctx: Ctx, launch=True) -> dict:
    """Open the local coverage view. Never starts paper or any runner."""
    view = os.path.join(ctx.data, "replay", "index.html")
    if not os.path.isfile(view):
        view = os.path.join(ctx.data, "replay", "strategy_lab_coverage.html")
    if not os.path.isfile(view):
        return {"opened": False, "reason": "no view yet: run 'replay' (or 'start-paper') first", "started_paper": False}
    if launch:
        import webbrowser
        webbrowser.open("file://" + view.replace(os.sep, "/"))
    return {"opened": launch, "path": view, "started_paper": False}


def start_paper(ctx: Ctx, mode="offline-replay") -> dict:
    """Start paper. This private build supports offline replay only. Never opens the dashboard."""
    if mode != "offline-replay":
        return {"started": False, "dashboard_opened": False,
                "reason": "connected paper is not available in this private build: the trading engine is not packaged signer-free yet"}
    res = replay(ctx)
    res.update({"started": True, "mode": mode, "dashboard_opened": False})
    return res


# ---- CLI ----------------------------------------------------------------------------------------
def ask(prompt, default=False, inp=input):
    a = inp(f"{prompt} [{'Y/n' if default else 'y/N'}] ").strip().lower()
    return default if not a else a in ("y", "yes")


def wizard(ctx: Ctx, payload: str, inp=input, out=print) -> dict:
    out("Sentinuity Labs setup · PRIVATE BUILD · paper and research only; no live trading, no signer.")
    pf = preflight(ctx.root)
    for c in pf["checks"]:
        out(f"  [{c['status']}] {c['check']}: {c['detail']}")
    if not pf["ok"]:
        out("Preflight failed. Nothing was installed."); return {"installed": False, "preflight": pf}
    if not ask(f"Install to {ctx.root}?", True, inp):
        out("Cancelled. Nothing was installed."); return {"installed": False}
    res = install(ctx, payload)
    out(f"Installed {res['installed']}.")
    name = inp("Name this instance (shown as 'Sentinuity Labs · <name>') [Home]: ").strip() or "Home"
    while True:
        accent = inp(f"Accent colour [{DEFAULT_ACCENT}]: ").strip() or DEFAULT_ACCENT
        try:
            inst = instance_set(ctx, name, accent); break
        except InstallError as x:
            out(f"  {x}")
            if accent == DEFAULT_ACCENT:
                inst = instance_set(ctx, "Home", DEFAULT_ACCENT); break
    out(f"Instance: Sentinuity Labs · {inst['instance_name']} · accent {inst['accent']}")
    if ask("Set up optional data providers now? (not needed for offline replay)", False, inp):
        for pname in [p for p in PROVIDERS if p != "openclaw"]:
            out(f"  {pname}: {PROVIDER_INFO[pname][0]}")
            out(f"    If skipped: {PROVIDER_INFO[pname][1]}")
            if ask(f"  Configure {pname}?", False, inp):
                var = PROVIDERS[pname][1]
                providers_set(ctx, pname, inp(f"  {var} (stored locally, never shown again): ") if var else None)
    cov = providers_coverage(ctx)
    for f in cov["features"]:
        out(f"  [{'on ' if f['available'] else 'off'}] {f['feature']}" + ("" if f["available"] else f" — needs one of: {', '.join(f['needs_one_of'])}"))
    oc = openclaw_status()
    out(f"OpenClaw (optional): node={oc['node'] or 'not found'}, openclaw={oc['openclaw'] or 'not found'}. {oc['note']}")
    if ask("Connect a local OpenClaw gateway?", False, inp):
        providers_set(ctx, "openclaw", inp("  Gateway address [http://127.0.0.1:18789]: ").strip() or "http://127.0.0.1:18789")
    choices = {"start_paper": ask("Start paper now (offline replay of the pinned sample)?", False, inp)}
    if choices["start_paper"]:
        r = start_paper(ctx); out(f"Replay checksum {'matches' if r['matches_reference'] else 'DOES NOT match'} the reference.")
    choices["open_dashboard"] = ask("Open the dashboard now?", False, inp)
    if choices["open_dashboard"]:
        out(json.dumps(open_dashboard(ctx)))
    return {"installed": True, "instance": inst["instance_name"], **choices}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sentinuity Labs private setup")
    ap.add_argument("--root", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("preflight"); sub.add_parser("rescan"); sub.add_parser("rollback"); sub.add_parser("replay")
    p = sub.add_parser("install"); p.add_argument("payload"); p.add_argument("--expect-payload-sha256", default=None)
    p = sub.add_parser("uninstall"); p.add_argument("--remove-data", action="store_true"); p.add_argument("--yes", action="store_true")
    p = sub.add_parser("providers"); p.add_argument("action", choices=["list", "set", "coverage"]); p.add_argument("name", nargs="?")
    p = sub.add_parser("instance"); p.add_argument("--name"); p.add_argument("--accent", default=DEFAULT_ACCENT)
    sub.add_parser("openclaw")
    p.add_argument("--from-env", metavar="VAR", help="read the secret from this environment variable instead of typing it")
    p = sub.add_parser("open-dashboard"); p.add_argument("--no-launch", action="store_true")
    p = sub.add_parser("start-paper"); p.add_argument("--mode", default="offline-replay", choices=["offline-replay", "connected-paper"])
    p = sub.add_parser("wizard"); p.add_argument("payload")
    a = ap.parse_args(argv)
    ctx = Ctx(a.root or default_root())
    try:
        if a.cmd == "preflight":
            res = preflight(ctx.root)
        elif a.cmd == "install":
            res = install(ctx, a.payload, expect_sha256=a.expect_payload_sha256)
        elif a.cmd == "rescan":
            res = rescan(ctx)
        elif a.cmd == "rollback":
            res = rollback(ctx)
        elif a.cmd == "uninstall":
            res = uninstall(ctx, a.remove_data, a.yes)
        elif a.cmd == "providers":
            if a.action == "list":
                res = providers_list(ctx)
            elif a.action == "coverage":
                res = providers_coverage(ctx)
            else:
                if not a.name:
                    raise InstallError("providers set needs a name")
                var = PROVIDERS.get(a.name.lower(), ("", ""))[1]
                val = os.environ.get(a.from_env) if a.from_env else (__import__("getpass").getpass(f"{var}: ") if var else None)
                res = providers_set(ctx, a.name, val)
        elif a.cmd == "instance":
            res = instance_set(ctx, a.name, a.accent) if a.name else instance_get(ctx)
        elif a.cmd == "openclaw":
            res = openclaw_status()
        elif a.cmd == "replay":
            res = replay(ctx)
        elif a.cmd == "open-dashboard":
            res = open_dashboard(ctx, launch=not a.no_launch)
        elif a.cmd == "start-paper":
            res = start_paper(ctx, a.mode)
        elif a.cmd == "wizard":
            res = wizard(ctx, a.payload)
    except InstallError as e:
        print(json.dumps({"ok": False, "error": str(e)})); return 2
    print(json.dumps(res, indent=1, default=str))
    return 0 if res.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
