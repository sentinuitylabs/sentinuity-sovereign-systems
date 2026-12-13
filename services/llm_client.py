"""
services/llm_client.py
======================
Council/Polaris model client using NVIDIA NIM first and OpenAI second.

Public contract:
- polaris_complete(...) -> routing/result dict or None
- get_last_error() -> stable diagnostic for last failed call

Safety: model routing never changes trading configuration or authorises live execution.
"""
from __future__ import annotations

import logging
import os
import sys
import time
import re
from pathlib import Path
from typing import Optional


try:  # SL103 paid-provider policy (default: no paid calls)
    from services import paid_provider_policy as _ppp
except ImportError:
    try:
        import paid_provider_policy as _ppp
    except ImportError:
        _ppp = None


def _paid_ok(provider: str, fallback: bool = False) -> bool:
    return bool(_ppp) and _ppp.allowed(provider, fallback)

BASE_DIR = Path(__file__).resolve().parent.parent
try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env", override=True)
except Exception:
    pass
if str(BASE_DIR) not in sys.path:
    sys.path.append(str(BASE_DIR))

from services.model_router import choose_model, log_routing_decision

logger = logging.getLogger("llm_client")
_LAST_ERROR: Optional[str] = None
_PROVIDER_FAILS = {"nim": 0, "openai": 0}
_PROVIDER_BACKOFF_UNTIL = {"nim": 0.0, "openai": 0.0}

def _provider_ready(name: str) -> bool:
    return time.time() >= float(_PROVIDER_BACKOFF_UNTIL.get(name, 0.0))

def _provider_success(name: str) -> None:
    _PROVIDER_FAILS[name] = 0
    _PROVIDER_BACKOFF_UNTIL[name] = 0.0

def _provider_failure(name: str) -> float:
    failures = int(_PROVIDER_FAILS.get(name, 0)) + 1
    _PROVIDER_FAILS[name] = failures
    delay = min(1800.0, 60.0 * (2 ** min(failures - 1, 5)))
    _PROVIDER_BACKOFF_UNTIL[name] = time.time() + delay
    return delay

def _safe_error(exc: Exception) -> str:
    text = str(exc)
    for secret in (os.getenv("NVIDIA_NIM_API_KEY", ""), os.getenv("OPENAI_API_KEY", "")):
        if secret:
            text = text.replace(secret, "<redacted>")
    text = re.sub(r"([?&](?:api[-_]?key|token|key)=)[^&\s]+", r"\1<redacted>", text, flags=re.I)
    return " ".join(text.split())[:220]

def _reload_env() -> None:
    try:
        from dotenv import load_dotenv
        load_dotenv(BASE_DIR / ".env", override=True)
    except Exception:
        pass

def _set_last_error(value: Optional[str]) -> None:
    global _LAST_ERROR
    _LAST_ERROR = value

def get_last_error() -> Optional[str]:
    return _LAST_ERROR

def available_providers() -> list[str]:
    _reload_env()
    out=[]
    if os.getenv("NVIDIA_NIM_API_KEY", "").strip(): out.append("nim")
    if os.getenv("OPENAI_API_KEY", "").strip() and _paid_ok("openai"): out.append("openai")
    return out

def _http_error(resp) -> str:
    status = getattr(resp, "status_code", None)
    detail = ""
    try:
        body = resp.json()
        err = body.get("error", {}) if isinstance(body, dict) else {}
        detail = str(err.get("code") or err.get("type") or err.get("message") or "")
    except Exception:
        detail = str(getattr(resp, "text", ""))
    detail = " ".join(detail.split())[:220]
    return f"HTTP_{status}:{detail}" if detail else f"HTTP_{status}"

def _post_chat(url: str, key: str, model: str, system_prompt: str, user_message: str,
               max_tokens: int, temperature: float, provider: str) -> tuple[Optional[str], Optional[str]]:
    if not _provider_ready(provider):
        remaining = max(0.0, _PROVIDER_BACKOFF_UNTIL[provider] - time.time())
        return None, f"CIRCUIT_OPEN:{remaining:.0f}s"
    try:
        import requests
        body={
            "model": model,
            "messages": [
                {"role":"system","content":system_prompt},
                {"role":"user","content":user_message},
            ],
            "temperature": temperature,
        }
        if provider == "openai":
            body["max_completion_tokens"] = max_tokens
        else:
            body["max_tokens"] = max_tokens
        resp=requests.post(url, headers={"Authorization":f"Bearer {key}","Content-Type":"application/json"},
                           json=body, timeout=35)
        if not resp.ok:
            return None, _http_error(resp)
        payload=resp.json(); choices=payload.get("choices") or []
        text=str(((choices[0].get("message") or {}).get("content") if choices else "") or "").strip()
        if text:
            _provider_success(provider)
            return text, None
        delay = _provider_failure(provider)
        return None, f"EMPTY_CONTENT_200:backoff={delay:.0f}s"
    except Exception as exc:
        name=exc.__class__.__name__.upper()
        code="TIMEOUT" if "TIMEOUT" in name or "timed out" in str(exc).lower() else "MODEL_REQUEST_ERROR"
        delay = _provider_failure(provider)
        return None, f"{code}:backoff={delay:.0f}s:{_safe_error(exc)}"

def polaris_complete(system_prompt: str, user_message: str, *, task_type: str="routine_summary",
                     risk_level: str="low", live_trade: bool=False, code_touch: bool=False,
                     code_touch_file: Optional[str]=None, stalemate: bool=False, confidence_gap: float=0.0,
                     max_tokens: int=600, temperature: float=1.0) -> Optional[dict]:
    _set_last_error(None); _reload_env()
    try:
        decision=choose_model(task_type=task_type, risk_level=risk_level, confidence_gap=confidence_gap,
                              live_trade=live_trade, code_touch=code_touch, code_touch_file=code_touch_file,
                              stalemate=stalemate, prompt_hint=(user_message or "")[:120])
    except Exception as exc:
        _set_last_error(f"MODEL_ROUTER_ERROR:{str(exc)[:220]}"); return None
    try:
        log_routing_decision(decision, extra={"task_type":task_type,"risk_level":risk_level,
            "live_trade":live_trade,"code_touch":code_touch,"code_touch_file":code_touch_file or "",
            "stalemate":stalemate})
    except Exception:
        pass

    errors=[]
    nim_key=os.getenv("NVIDIA_NIM_API_KEY", "").strip()
    openai_key=os.getenv("OPENAI_API_KEY", "").strip()
    nim_model=os.getenv("COUNCIL_NIM_MODEL", os.getenv("FAST_NIM_MODEL", "meta/llama-3.3-70b-instruct")).strip()
    openai_model=decision["model"]

    # Polaris is the final planner/coordinator, so Council build/rebuttal work
    # prefers OpenAI when available. NIM remains a real automatic fallback.
    # Other routine workloads retain NIM-first economics unless overridden.
    default_order = "openai,nim" if task_type in {"council_build", "council_rebuttal", "signoff"} else "nim,openai"
    raw_order = os.getenv("POLARIS_PROVIDER_ORDER", default_order)
    order=[]
    for name in (x.strip().lower() for x in raw_order.split(",")):
        if name in {"openai","nim"} and name not in order:
            order.append(name)
    for name in ("openai","nim"):
        if name not in order:
            order.append(name)

    logger.info("POLARIS_PROVIDER_ROUTE task_type=%s order=%s openai=%s nim=%s",
                task_type, ",".join(order), bool(openai_key), bool(nim_key))

    tried_free = False
    for provider in order:
        if provider == "openai" and openai_key and not _paid_ok("openai", fallback=tried_free):
            errors.append("openai=PAID_PROVIDER_NOT_ENABLED"); logger.info("POLARIS_PROVIDER_SKIP provider=openai reason=paid provider not enabled by owner")
            continue
        if provider == "nim" and nim_key: tried_free = True
        if provider == "openai" and openai_key:
            text,err=_post_chat("https://api.openai.com/v1/chat/completions",openai_key,openai_model,
                                system_prompt,user_message,max_tokens,temperature,"openai")
            if text:
                logger.info("POLARIS_PROVIDER_SUCCESS provider=openai model=%s task_type=%s", openai_model, task_type)
                return {"text":text,"model":openai_model,"tier":decision.get("tier"),"reason":decision.get("reason"),
                        "request_id":decision.get("request_id"),"provider":"openai"}
            errors.append(f"openai={err}")
            logger.warning("POLARIS_PROVIDER_FAIL provider=openai model=%s error=%s", openai_model, err)
        elif provider == "nim" and nim_key:
            text,err=_post_chat(os.getenv("NVIDIA_NIM_BASE_URL","https://integrate.api.nvidia.com/v1").rstrip("/")+"/chat/completions",
                                nim_key,nim_model,system_prompt,user_message,max_tokens,temperature,"nim")
            if text:
                logger.info("POLARIS_PROVIDER_SUCCESS provider=nim model=%s task_type=%s", nim_model, task_type)
                return {"text":text,"model":nim_model,"tier":decision.get("tier"),"reason":"nim fallback-safe",
                        "request_id":decision.get("request_id"),"provider":"nim"}
            errors.append(f"nim={err}")
            logger.warning("POLARIS_PROVIDER_FAIL provider=nim model=%s error=%s", nim_model, err)

    if not errors:
        errors.append("NO_PROVIDER_KEYS:NVIDIA_NIM_API_KEY and OPENAI_API_KEY both missing")
    _set_last_error("MODEL_PROVIDERS_UNAVAILABLE:"+" | ".join(errors)[:500])
    logger.warning("polaris_complete unavailable: %s", _LAST_ERROR)
    return None


def council_role_review(role: str, proposal: dict) -> Optional[dict]:
    """Conservative adapter used by debate_quorum.

    Uses the already-configured Polaris provider route.  Malformed or unavailable
    model output returns None so debate_quorum substitutes its deterministic
    structural critic.  A model response never authorises an apply by itself.
    """
    import json
    files = proposal.get("files") or []
    system_prompt = (
        f"You are {role}, one reviewer in a guarded software council. "
        "Return JSON only with keys approve (boolean), confidence (0..1), notes (string). "
        "Reject missing tests, backups, bounded target files, or unverifiable claims."
    )
    user_message = json.dumps({
        "proposal_id": proposal.get("proposal_id"),
        "text": proposal.get("proposal_text") or proposal.get("text") or "",
        "action": proposal.get("suggested_action") or proposal.get("action") or "",
        "files": files,
        "test_cmd": proposal.get("test_cmd"),
        "compile_ok": proposal.get("compile_ok"),
        "diff_chars": proposal.get("diff_chars"),
    }, default=str)[:12000]
    result = polaris_complete(
        system_prompt, user_message, task_type="council_build",
        risk_level="high", code_touch=True,
        code_touch_file=(str(files[0]) if files else None),
        max_tokens=450, temperature=0.2)
    if not result or not result.get("text"):
        return None
    text = str(result["text"]).strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I | re.S).strip()
    try:
        payload = json.loads(text)
    except Exception:
        return None
    approve = payload.get("approve")
    confidence = payload.get("confidence")
    if not isinstance(approve, bool):
        return None
    try:
        confidence = max(0.0, min(1.0, float(confidence)))
    except Exception:
        return None
    return {
        "role": role, "provider": result.get("provider", "model"),
        "approve": approve, "confidence": confidence,
        "notes": str(payload.get("notes") or "")[:1000],
        "model": result.get("model"),
    }
