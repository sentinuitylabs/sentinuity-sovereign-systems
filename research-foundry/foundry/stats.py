"""Statistics for the Strategy Arena: bootstrap CIs, one-sided tests against a control, Benjamini-Hochberg,
Deflated Sharpe Ratio (Bailey & Lopez de Prado 2014) and Probability of Backtest Overfitting via CSCV
(Bailey, Borwein, Lopez de Prado & Zhu 2017). Deterministic (seeded) and standard library only."""
from __future__ import annotations

import itertools
import math
import random
import statistics


def mean(x): return math.fsum(x) / len(x) if x else None


def bootstrap_ci(x, n=2000, seed=0, alpha=0.05):
    if len(x) < 2: return None
    rng = random.Random(seed); m = len(x)
    ms = sorted(math.fsum(x[int(rng.random() * m)] for _ in range(m)) / m for _ in range(n))
    return [ms[int(alpha / 2 * n)], ms[int((1 - alpha / 2) * n) - 1]]


def p_better_than(x, control, n=4000, seed=1):
    """One-sided bootstrap p-value for H0: mean(x) <= mean(control). Resamples both groups independently."""
    if len(x) < 2 or len(control) < 2: return None
    rng = random.Random(seed); obs = mean(x) - mean(control)
    pooled_shift_x = [v - mean(x) for v in x]; pooled_shift_c = [v - mean(control) for v in control]
    cnt = 0
    for _ in range(n):
        bx = math.fsum(pooled_shift_x[int(rng.random() * len(x))] for _ in range(len(x))) / len(x)
        bc = math.fsum(pooled_shift_c[int(rng.random() * len(control))] for _ in range(len(control))) / len(control)
        if bx - bc >= obs: cnt += 1
    return (cnt + 1) / (n + 1)


def benjamini_hochberg(pvals: dict) -> dict:
    items = [(k, p) for k, p in pvals.items() if p is not None]
    m = len(items); out = {k: None for k in pvals}
    if not m: return out
    items.sort(key=lambda kv: kv[1]); prev = 1.0
    for rank in range(m, 0, -1):
        k, p = items[rank - 1]; q = min(prev, p * m / rank); out[k] = q; prev = q
    return out


def _norm_cdf(z): return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def _norm_ppf(p):
    lo, hi = -10.0, 10.0
    for _ in range(100):
        mid = (lo + hi) / 2
        if _norm_cdf(mid) < p: lo = mid
        else: hi = mid
    return (lo + hi) / 2


def deflated_sharpe(returns, n_trials, sr_trials_var=None):
    """Probability that the true per-trade Sharpe exceeds the expected maximum Sharpe of n_trials unskilled trials."""
    n = len(returns)
    if n < 30 or n_trials < 1: return None
    mu = mean(returns); sd = statistics.pstdev(returns)
    if sd == 0: return None
    sr = mu / sd
    skew = math.fsum(((r - mu) / sd) ** 3 for r in returns) / n
    kurt = math.fsum(((r - mu) / sd) ** 4 for r in returns) / n
    var_sr = sr_trials_var if sr_trials_var is not None else 1.0 / n
    emc = 0.5772156649
    if n_trials > 1:
        sr0 = math.sqrt(var_sr) * ((1 - emc) * _norm_ppf(1 - 1 / n_trials) + emc * _norm_ppf(1 - 1 / (n_trials * math.e)))
    else:
        sr0 = 0.0
    denom = math.sqrt(max(1e-12, 1 - skew * sr + (kurt - 1) / 4 * sr ** 2))
    return {"sharpe_per_trade": round(sr, 6), "sr0_expected_max": round(sr0, 6), "dsr": round(_norm_cdf((sr - sr0) * math.sqrt(n - 1) / denom), 6),
            "skew": round(skew, 4), "kurtosis": round(kurt, 4), "n": n, "trials": n_trials}


def pbo_cscv(perf_blocks: dict, s=8):
    """perf_blocks: {strategy: [block_mean_return x S]} for S chronological blocks. Returns PBO and logits.
    For each split of the S blocks into equal train/test halves, pick the best strategy in-sample and record the
    relative rank of that strategy out-of-sample; PBO = share of splits where it ranks below the median."""
    names = [k for k, v in perf_blocks.items() if v and len(v) == s and all(b is not None for b in v)]
    if len(names) < 4: return None
    logits = []
    for train in itertools.combinations(range(s), s // 2):
        test = [i for i in range(s) if i not in train]
        is_ = {k: mean([perf_blocks[k][i] for i in train]) for k in names}
        oos = {k: mean([perf_blocks[k][i] for i in test]) for k in names}
        best = max(names, key=lambda k: is_[k])
        ranked = sorted(names, key=lambda k: oos[k])
        w = (ranked.index(best) + 1) / (len(names) + 1)
        logits.append(math.log(w / (1 - w)))
    return {"pbo": round(sum(1 for l in logits if l <= 0) / len(logits), 4), "splits": len(logits), "strategies": len(names), "blocks": s}


def max_drawdown(pnls):
    cum = peak = dd = 0.0
    for p in pnls:
        cum += p; peak = max(peak, cum); dd = max(dd, peak - cum)
    return dd
