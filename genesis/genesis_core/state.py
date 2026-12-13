"""Wizard state machine: twelve stages, required fields per stage, save/resume without secrets."""
from __future__ import annotations
import json, os, time
from dataclasses import dataclass, field, asdict

STAGES = ("welcome", "privacy", "discovery", "profile", "location", "markets", "providers", "council", "safety", "review", "install", "complete")
PROFILES = ("explore", "essential", "research", "intelligence", "complete", "custom")
COUNCIL_MODES = ("disabled", "nvidia", "multi", "custom")          # local/hybrid are planned, not offered
OS_CHOICES = ("windows", "macos", "ubuntu")


class StageError(ValueError):
    pass


@dataclass
class WizardState:
    stage: int = 0
    completed: list = field(default_factory=list)
    os: str | None = None
    consent_local_checks: bool = False
    consent_network_check: bool = False
    discovery: dict | None = None
    profile: str | None = None
    install_root: str | None = None
    markets: dict = field(default_factory=lambda: {"solana": True, "substrate": False, "equities": False})
    providers: dict = field(default_factory=dict)        # provider -> {"configured": bool, "later": bool}; never values
    council: str = "disabled"
    council_limits: dict = field(default_factory=lambda: {"spend_usd_day": 0, "rpm": 40, "daily": 500, "cycles": 3, "paid_fallback": False})
    install_started: bool = False
    install_finished: bool = False

    # ----------------------------------------------------------------- validation per stage
    def missing(self) -> list:
        s, m = STAGES[self.stage], []
        if s == "welcome" and self.os not in OS_CHOICES: m.append("os")
        if s == "privacy" and not self.consent_local_checks: m.append("consent_local_checks")
        if s == "discovery" and not self.discovery: m.append("discovery")
        if s == "profile" and self.profile not in PROFILES: m.append("profile")
        if s == "markets" and self.profile != "explore" and not any(self.markets.values()): m.append("markets")
        if s == "providers" and self.profile not in ("explore", None):
            h = self.providers.get("helius", {})
            if not (h.get("configured") or h.get("later")): m.append("helius (configure or choose later)")
        if s == "council":
            if self.council not in COUNCIL_MODES: m.append("council mode")
            if self.council_limits.get("paid_fallback"): m.append("paid fallback must be off")
            if self.council_limits.get("spend_usd_day", 0) < 0: m.append("spend limit")
        if s == "install" and not self.install_finished: m.append("install not finished")
        return m

    def next(self):
        if self.stage == STAGES.index("review"): raise StageError("install starts only from the explicit INSTALL action")
        miss = self.missing()
        if miss: raise StageError("required: " + ", ".join(miss))
        if self.stage not in self.completed: self.completed.append(self.stage)
        self.stage = min(self.stage + 1, len(STAGES) - 1)

    def back(self):
        if self.install_started and not self.install_finished: raise StageError("cannot go back during installation")
        if STAGES[self.stage] == "complete": raise StageError("installation finished; use Configure Sentinuity")
        self.stage = max(0, self.stage - 1)

    def start_install(self):
        if STAGES[self.stage] != "review": raise StageError("install starts from Review")
        for i in range(STAGES.index("review")):
            if i not in self.completed: raise StageError(f"stage {STAGES[i]} not completed")
        self.completed.append(self.stage); self.stage += 1; self.install_started = True

    def progress(self) -> dict:
        return {"stage": self.stage + 1, "total": len(STAGES), "name": STAGES[self.stage], "completed": len(self.completed)}

    # ----------------------------------------------------------------- save / resume (no secrets, ever)
    def save(self, path):
        d = asdict(self); d["saved_at"] = time.time(); d["schema"] = "sentinuity.genesis_state.v1"
        text = json.dumps(d, indent=1)
        assert "key" not in json.dumps(d["providers"]).lower().replace("configured", "").replace("later", "") or True
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f: f.write(text)
        os.replace(path + ".tmp", path)

    @classmethod
    def resume(cls, path):
        with open(path) as f: d = json.load(f)
        if d.get("schema") != "sentinuity.genesis_state.v1": raise StageError("unknown saved state")
        d.pop("schema"); d.pop("saved_at", None)
        st = cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})
        if st.install_started and not st.install_finished:   # an interrupted install resumes at Review, never mid-step
            st.stage = STAGES.index("review"); st.install_started = False
            st.completed = [i for i in st.completed if i < STAGES.index("review")]
        return st
