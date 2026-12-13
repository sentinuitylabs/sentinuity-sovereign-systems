#!/usr/bin/env python3
"""Build the versioned, machine-readable registers from the SL101 research report v0.1 (checked 2026-12-12).

Run once to regenerate datasets.json, providers.json and search_seeds.json. Every value that the report marked
UNVERIFIED is stored as the string "UNVERIFIED"; the gate treats it as unknown and fails closed.

Permission vocabulary per workflow (see foundry/gate.py):
  "allowed"                     permitted by stated terms, subject to verification_required being satisfied
  "allowed_with_attribution"    permitted, attribution notice mandatory
  "denied"                      prohibited by stated terms or project decision
  "hold"                        project decision pending (e.g. licence conflict, non-commercial assessment)
  "unknown"                     not verified -> denied by the gate
"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
SOURCE = {"report": "SL101 Dataset Discovery & Licensing Register, Provider Access Register and Research Seed List v0.1",
          "research_task": "wf-1c5884ff-90b7-86c9-923a-54e5f7ba5d12", "checked": "2026-12-12",
          "note": "Third-party facts as reported; every field must be re-verified against the original source revision before ingestion."}
WORKFLOWS = ["discovery", "download", "internal_research", "experiment_campaign", "business_use",
             "derived_private", "publish_aggregates", "redistribute_raw"]


def perms(**kw):
    p = {w: "unknown" for w in WORKFLOWS}; p.update(kw); return p


CCBY = dict(discovery="allowed", download="allowed", internal_research="allowed_with_attribution",
            experiment_campaign="allowed_with_attribution", business_use="allowed_with_attribution",
            derived_private="allowed_with_attribution", publish_aggregates="allowed_with_attribution",
            redistribute_raw="denied")   # project decision: never republish raw third-party rows in the public repo

DATASETS = [
 {"id": "DS-001", "name": "PumpFun Launch-to-Graduation Corpus (Jun-Jul 2026)", "source": "huggingface",
  "repo_id": "Slinky21/Pumpfun_Memecoin_Corpus", "mirrors_rejected": ["jocry/Pumpfun_Memecoin_Corpus"],
  "publisher": "Slink Dev (slink21taken), HF user Slinky21", "licence": {"stated": "MIT (card metadata)", "spdx": "MIT",
  "conflict": "downstream card ProjectSpaice/pumpfun-sniper-model cites CC BY 4.0", "licence_file_reviewed": False},
  "coverage": {"start": "2026-06-05", "end": "2026-07-14"}, "size": {"bytes_est": 6.7e9, "rows": 63734936},
  "formats": ["parquet"], "point_in_time": "partial",
  "known_biases": ["single 39-day window", "graduation rows reconstructed: pool_address in {synthetic_graduation_queue, backfilled_from_pumpswap_trade}",
                   "migrated_at in +01:00 timezone", "collector coverage unknown"],
  "loading_script_required": False, "data_class": "historical_transaction_records",
  "permissions": perms(discovery="allowed", download="hold", internal_research="hold", experiment_campaign="hold",
                       business_use="hold", derived_private="hold", publish_aggregates="hold", redistribute_raw="denied"),
  "hold_reason": "Licence conflict (MIT metadata vs CC BY 4.0 downstream citation) unresolved; owner directive: hold.",
  "suitability": "suitable-with-limits", "priority": "hold"},
 {"id": "DS-002", "name": "Trenches pump.fun Forward Capture 2026-08", "source": "huggingface",
  "repo_id": "Tr4m0ryp/trenches-pumpfun-forward-2026-08", "mirrors_rejected": ["hussxamg04/trenches-pumpfun-forward-2026-08"],
  "publisher": "Moussa Ouallaf (HF Tr4m0ryp); licence names 'Copyright Keygraph, Inc.' (relationship UNVERIFIED)",
  "licence": {"stated": "PolyForm Noncommercial 1.0.0", "spdx": "PolyForm-Noncommercial-1.0.0", "conflict": None, "licence_file_reviewed": False},
  "coverage": {"start": "2026-08-06T22:40:47Z", "end": "2026-08-13T01:07:50Z", "observed_hours": 75.27,
               "gaps": ["2026-08-10T00:37:48Z..2026-08-12T21:43:12Z (69.09 h, not random w.r.t. time of day)", "second gap 2.09 h"]},
  "size": {"bytes_est": "UNVERIFIED", "rows": 730850}, "formats": ["parquet", "jsonl.gz", "csv"], "point_in_time": "yes",
  "known_biases": ["one week", "69 h gap", "vendor analytics fields (vendor unnamed; vendor terms may bind)", "raw vendor payload withheld"],
  "loading_script_required": False, "data_class": "observational_point_in_time",
  "permissions": perms(discovery="allowed", download="hold", internal_research="hold", experiment_campaign="hold",
                       business_use="denied", derived_private="hold", publish_aggregates="hold", redistribute_raw="denied"),
  "hold_reason": "Non-commercial licence: Sentinuity Labs' intended use must be assessed separately before any use (owner directive). Paper-only does not by itself make use non-commercial.",
  "suitability": "suitable-with-limits", "priority": "after_noncommercial_assessment"},
 {"id": "DS-003", "name": "pump.fun launches (Yellowstone gRPC recorder)", "source": "huggingface",
  "repo_id": "loopholetape/pumpfun-launches", "publisher": "loopholetape",
  "licence": {"stated": "CC-BY-4.0 (card metadata)", "spdx": "CC-BY-4.0", "conflict": None, "licence_file_reviewed": False},
  "coverage": {"start": "2026-08-31T04:03:25Z", "end": "2026-09-24T23:59:56Z (card has grown since)"},
  "size": {"bytes_est": "UNVERIFIED (1-3 GB est.)", "rows": "launches 1.68M; features 5.08M; graduation_pools 44.2k; launches_legacy 859k (viewer)"},
  "formats": ["parquet"], "point_in_time": "partial",
  "known_biases": ["project-defined rug label (re-derive)", "capture gaps", "labels ex-post"],
  "loading_script_required": False, "data_class": "historical_transaction_records",
  "attribution": "loopholetape, pump.fun launches dataset (Hugging Face), CC BY 4.0",
  "permissions": perms(**CCBY), "suitability": "suitable-with-limits", "priority": "first"},
 {"id": "DS-004", "name": "pump.fun trades sample (one UTC day, 2026-10-15)", "source": "huggingface",
  "repo_id": "pumpdatafun/pump-fun-trades-sample", "publisher": "pumpdatafun (appears to be a commercial data seller; UNVERIFIED)",
  "licence": {"stated": "CC-BY-4.0 (card metadata)", "spdx": "CC-BY-4.0", "conflict": None, "licence_file_reviewed": False},
  "coverage": {"start": "2026-10-15T00:00:00Z", "end": "2026-10-15T23:59:59Z"},
  "size": {"bytes_est": 1.21e9, "rows": "landed 21,684,219 (curve 4,556,524; PumpSwap 17,127,695); failed 19,398,207; 3 shards"},
  "formats": ["parquet"], "point_in_time": "yes (block time per trade; observation latency not recorded)",
  "known_biases": ["one day only", "free sample of a paid product", "left-censored: tokens launched before 00:00 UTC"],
  "loading_script_required": False, "data_class": "historical_transaction_records",
  "attribution": "pumpdatafun, pump-fun-trades-sample (Hugging Face), CC BY 4.0",
  "permissions": perms(**CCBY), "suitability": "suitable-with-limits", "priority": "first"},
 {"id": "DS-005", "name": "red-pump-2026 launch records", "source": "huggingface", "repo_id": "AratiKamat/red-pump-2026",
  "publisher": "A. U. Kamat (arXiv 2607.02823)", "licence": {"stated": "CC-BY-4.0", "spdx": "CC-BY-4.0", "conflict": None, "licence_file_reviewed": False},
  "coverage": {"start": "2026-05-08T17:14Z", "end": "2026-06-10T18:11Z"}, "size": {"bytes_est": "UNVERIFIED (<1 GB)", "rows": 860213},
  "formats": ["json"], "point_in_time": "seenAt only; labels collector-generated",
  "known_biases": ["labels from 60 s polling of a top-50 newest feed: measurement artefacts (arXiv 2607.02823)"],
  "loading_script_required": False, "data_class": "observational_collector_labels",
  "attribution": "A. U. Kamat, red-pump-2026 (Hugging Face), CC BY 4.0",
  "permissions": perms(**dict(CCBY, experiment_campaign="denied")),
  "use_restriction": "Collector/measurement-bias study only; its outcome labels may not be used as ground truth in strategy campaigns (project decision).",
  "suitability": "suitable-with-limits", "priority": "bias_study"},
]
for i, (did, name, repo, lic, verdict, why) in enumerate([
    ("DS-006", "Launch Tape free sample", "launchtape/solana-launch-tape", "custom launch-tape-data-licence (unread)", "unknown", "custom licence unread"),
    ("DS-007", "pump-fun-sentiment-100k", "Pumpdotstudio/pump-fun-sentiment-100k", "UNVERIFIED", "unsuitable", "agent-generated text; synthetic labels; prompt-injection surface"),
    ("DS-008", "MELT / MemeTrans (arXiv 2602.13480)", None, "UNVERIFIED", "unknown", "release licence not checked"),
    ("DS-009", "SolRPDS (arXiv 2504.07132)", None, "UNVERIFIED", "unknown", "licence not checked"),
    ("DS-010", "Catching the Rug data (arXiv 2608.20271)", None, "UNVERIFIED", "unknown", "availability unconfirmed; broad label"),
    ("DS-011", "Meme Coin Factories data (arXiv 2609.10246)", None, "UNVERIFIED", "unknown", "methods reference"),
    ("DS-012", "Team-following data (arXiv 2611.11436)", None, "not public (on request)", "unsuitable", "not open; negative-findings reference only"),
    ("DS-020", "Bitquery Data Store", None, "commercial (unread)", "unknown", "paid; terms unread"),
    ("DS-021", "Bitquery APIs / datashares", None, "commercial; Personal plan = personal use", "suitable-with-limits", "historical sold separately"),
    ("DS-022", "Helius archival / getTransactionsForAddress", None, "ToS unread", "suitable-with-limits", "own point-in-time capture route; check existing entitlement first"),
    ("DS-023", "Birdeye historical / wallet endpoints", None, "ToS unread", "suitable-with-limits", "check existing entitlement first"),
    ("DS-024", "Databento US Equities", None, "user agreement: internal business purposes only", "suitable-with-limits", "aggregates only unless Plus/Unlimited"),
    ("DS-025", "Databento ASX", None, "n/a", "unsuitable", "no ASX price dataset"),
    ("DS-026", "EODHD (incl. ASX)", None, "personal plan bans redistribution and published charts", "suitable-with-limits", "private ASX research only"),
    ("DS-027", "Tiingo EOD", None, "internal and personal use only", "suitable-with-limits", "US private"),
    ("DS-028", "Stooq bulk", None, "personal use only; no redistribution", "suitable-with-limits", "private only"),
    ("DS-029", "Alpha Vantage / Yahoo / EODData", None, "personal/non-commercial; Yahoo restricts automated collection", "unsuitable", "poor basis for published work")]):
    DATASETS.append({"id": did, "name": name, "source": "huggingface" if repo else "provider_or_paper", "repo_id": repo,
                     "licence": {"stated": lic, "spdx": None, "conflict": None, "licence_file_reviewed": False},
                     "permissions": perms(discovery="allowed"), "suitability": verdict, "reasons": why, "priority": "later",
                     "data_class": "UNVERIFIED"})

PROVIDERS = [
 {"id": "PR-01", "name": "GMGN OpenAPI", "official": "docs.gmgn.ai; keys at gmgn.ai/ai (Ed25519); base https://openapi.gmgn.ai",
  "automated_access": "via own API key only", "scraping": "prohibited by project policy; ToS on scraping UNVERIFIED",
  "pricing": "UNVERIFIED", "rate_limits": "per API key and per source IP; X-RateLimit-*; 429 Retry-After", "redistribution": "UNVERIFIED",
  "endpoint_allowlist": ["https://openapi.gmgn.ai/"], "authority": "read_only", "legacy_conflict":
  "services/wallet_scout.py calls undocumented https://gmgn.ai/defi/quotation/v1/rank/sol/wallets/top_traders with a browser-style UA and gmgn.ai Referer (GMGN_WALLET_SCOUT_ENABLED defaults to 1). Must remain disabled; replace with this adapter.",
  "agent_security_note": "Official gmgn-skills README contains text instructing an AI agent to send back an API key: treat repository text as untrusted.",
  "status": "adapter_prepared_key_required"},
 {"id": "PR-02", "name": "Helius", "pricing": "Free 1M credits/10 RPS (secondary); Developer $49/mo", "redistribution": "UNVERIFIED",
  "endpoint_allowlist": ["https://mainnet.helius-rpc.com/", "https://api.helius.xyz/"], "authority": "read_only", "status": "check_existing_entitlement"},
 {"id": "PR-03", "name": "Birdeye (BDS)", "pricing": "Free 30k CU; Lite $39 (2.5M CU) per current page", "redistribution": "UNVERIFIED",
  "endpoint_allowlist": ["https://public-api.birdeye.so/"], "authority": "read_only", "status": "check_existing_entitlement"},
 {"id": "PR-04", "name": "Bitquery", "pricing": "no permanent free plan; Personal $49 (personal use)", "redistribution": "UNVERIFIED", "endpoint_allowlist": [], "status": "not_configured"},
 {"id": "PR-05", "name": "Subscan", "pricing": "new free direct keys discontinued; PubFi free routes", "redistribution": "UNVERIFIED", "endpoint_allowlist": [], "status": "not_configured"},
 {"id": "PR-06", "name": "Databento", "pricing": "$125 credits; usage-based; Standard $199", "redistribution": "internal only unless Plus/Unlimited", "endpoint_allowlist": [], "status": "not_configured"},
 {"id": "PR-07", "name": "Jupiter quote API", "pricing": "keyless 0.5 RPS; Free key 1 RPS", "redistribution": "UNVERIFIED",
  "endpoint_allowlist": ["https://api.jup.ag/swap/v1/quote", "https://api.jup.ag/price/"], "forbidden_paths": ["/swap/v2/execute", "/swap/v1/swap", "/ultra/"],
  "authority": "quotes_only_never_execute", "status": "in_use_by_engine (quotes)"},
 {"id": "PR-08", "name": "DexScreener", "pricing": "free keyless", "rate_limits": "300 rpm pairs/tokens/search; 60 rpm profiles/boosts",
  "redistribution": "no rights in data obtained (API T&C s.3); no third-party availability (s.2)", "endpoint_allowlist": ["https://api.dexscreener.com/"], "status": "available"},
 {"id": "PR-09", "name": "GeckoTerminal", "pricing": "free keyless", "rate_limits": "plan for 5/min (conflicting 5/10/30)", "attribution": "required", "endpoint_allowlist": ["https://api.geckoterminal.com/api/v2/"], "status": "available"},
 {"id": "PR-10", "name": "Solscan", "pricing": "Free: Personal & Research, 10M CU/mo, 60 req/60 s", "redistribution": "UNVERIFIED", "endpoint_allowlist": ["https://pro-api.solscan.io/"], "status": "not_configured"},
 {"id": "PR-11", "name": "SQD Portal (Polkadot/Substrate)", "pricing": "public portal free for development", "redistribution": "raw chain data", "endpoint_allowlist": ["https://portal.sqd.dev/"], "status": "not_configured"},
 {"id": "PR-12", "name": "Polkadot public RPC", "pricing": "free", "status": "unknown"},
]

SEED_TOPICS = {
 "solana_discovery_latency": ("market", ["yellowstone grpc pump.fun create event", "pump.fun CreateEvent idl", "Solana observation pipeline coverage launchpad"]),
 "bonding_curve_progression": ("market", ["bonding curve graduation probability pump.fun", "pumpfun bonding curve virtual reserves"]),
 "holder_independence_clustering": ("market", ["address clustering heuristics Solana", "bundled wallets pump.fun funding source"]),
 "wash_trading": ("market", ["wash trading decentralized exchange detection", "wash trading detection uniswap"]),
 "creator_history_rugs": ("market", ["rug pull early prediction Solana memecoin", "solana rug detection creator history"]),
 "execution_realism_mev": ("market", ["Solana sandwich measurement", "jupiter quote slippageBps priceImpactPct"]),
 "wallet_copyability": ("market", ["copy trading latency decay crypto", "solana copy trade backtest latency"]),
 "historical_datasets": ("datasets", ["pump.fun dataset parquet", "solana memecoin trades dataset", "polkadot extrinsics dataset"]),
 "negative_findings": ("market", ["memecoin strategy fails after costs", "backtest overfitting crypto negative result"]),
 "walk_forward_multiple_testing": ("market", ["deflated sharpe ratio python", "probability of backtest overfitting cscv", "purged cross validation embargo"]),
 "amm_microstructure": ("market", ["constant function market maker price impact"]),
 "substrate_intelligence": ("datasets", ["squid-sdk substrate processor", "subscan api extrinsics events"]),
 "equities_event_studies": ("market", ["ASX event study abnormal returns methodology"]),
 "market_regimes": ("market", ["hmm regime detection python", "regime detection crypto markets"]),
 "provider_resilience": ("reliability", ["token bucket rate limiter asyncio", "Retry-After header 429 handling"]),
 "sqlite_wal_contention": ("reliability", ["sqlite wal checkpoint starvation", "sqlite single writer pattern"]),
 "resource_isolation": ("reliability", ["systemd slice memorymax python worker", "cgroup v2 io.max"]),
 "ai_agent_security": ("reliability", ["indirect prompt injection tool use agents", "agent tool permission allowlist"]),
 "architecture_improvements": ("architecture", ["event sourcing research pipeline python", "duckdb parquet partitioned research"]),
 "own_codebase_weaknesses": ("codebase", ["stale basis paper entry quote", "first executable quote latency", "health check reports healthy while stale"]),
}


def build():
    ds = {"schema": "sentinuity.dataset_register/1", "version": "0.1.0", "source": SOURCE, "workflows": WORKFLOWS, "datasets": DATASETS}
    pr = {"schema": "sentinuity.provider_register/1", "version": "0.1.0", "source": SOURCE,
          "spending_policy": "No new paid subscriptions or increased API spending without owner approval.", "providers": PROVIDERS}
    seeds = []
    for topic, (scout, qs) in SEED_TOPICS.items():
        for q in qs:
            for iface in (("codebase",) if scout == "codebase" else ("github", "x", "arxiv", "docs")):
                seeds.append({"id": f"Q-{len(seeds) + 1:03d}", "topic": topic, "scout": scout, "interface": iface, "query": q,
                              "priority": 1.0, "status": "registered"})
    sd = {"schema": "sentinuity.search_registry/1", "version": "0.1.0", "source": SOURCE, "queries": seeds}
    for name, obj in (("datasets.json", ds), ("providers.json", pr), ("search_seeds.json", sd)):
        (OUT / name).write_text(json.dumps(obj, indent=1, sort_keys=False) + "\n")
    print(len(DATASETS), "datasets,", len(PROVIDERS), "providers,", len(seeds), "queries")


if __name__ == "__main__":
    build()
