# Public-setup register: specification (PROTOTYPE R5, 6 Dec 2026)

**Status: specification and schema only. Nothing is collected or stored by this package.**

## Purpose

A durable record of public trading setups found outside Sentinuity: a bot, strategy, repo, thread or claim. It records:
- when each setup was seen, and where;
- what it claims;
- what evidence backs the claim;
- what a named person decided about it.

Everything in it is **research input**. Nothing in the register changes a query rotation, a strategy, a setting or a trade.

## Relationship to what already exists

| Existing piece | Reused for |
|---|---|
| R3 Scout Search Quality (`5_scout_quality`) | Discovery attempts (`sq_attempts`): each sighting links to the attempt that found it. Lead canonicalisation (`leads.py`). Prompt and execution screening. Evidence levels. |
| R3 `PLATFORM_SUPPORT.md` | Which platforms allow authorised search, public link discovery or manual intake only |
| R3 Council rules | A named human reviews and decides; agents and the proposer cannot |

The register is a new table set beside `sq_*`, in its own database file. It never goes in the engine's databases.

## Timestamps

| Field | Meaning | Rule |
|---|---|---|
| `captured_at_utc` | When we fetched or recorded it | ISO 8601 UTC with `Z`, from the recording machine's clock. The clock source is stored in `capture_clock`. |
| `source_published_at_utc` | When the source says it was published | Copied from the platform's own field. NULL if absent. **Never inferred** from text such as "2 days ago". |
| `source_edited_at_utc` | The source's own last-edit time | Same rule |
| `first_seen_utc` / `last_seen_utc` | Per setup, over all sightings | Derived from sightings. Never edited by hand. |
| `decided_at_utc` | When a review decision was made | Written by the review function |

Displays may convert to Australia/Melbourne. Storage is always UTC.

## Records

- **setup:** one canonical thing.
  - Its key is the canonical lead key: a GitHub repo, with a fork mapped to its parent; a canonical URL; or a normalised-text hash.
  - It holds a title, family (trend, breakout, mean reversion, copy-trade, market making, other), markets, venue and timeframe.
  - It holds the evidence level and review status.
- **sighting:** every time a setup is seen.
  - Raw URL and canonical URL.
  - Platform and access mode (`authorised_api` / `public_link` / `manual_intake`).
  - `sq_attempt_id` when a scout found it, or the name of the person who entered it.
  - `captured_at_utc`.
- **snapshot:** what we kept from a sighting.
  - `content_sha256` of the full fetched text, which is not stored.
  - An excerpt of at most **300 characters**, with its character offset.
  - For a repo: the pinned commit SHA. Platform terms decide what may be kept; for X, only what the authorised API terms allow.
- **claim:** a statement the setup makes, kept apart from what we can show.
  - Claim kind: performance, risk, method or other.
  - The claimed value as text.
  - Where it was claimed (snapshot id and offset).
  - Whether anyone has reproduced it: `NOT_TESTED` / `REPRODUCED` / `NOT_REPRODUCED` / `NOT_REPRODUCIBLE`.
- **review_event:** an append-only log of every status change, with actor, role, reason and time.

## Evidence levels

Same names as Scout Search Quality, lowest first:
- `CLAIM_ONLY`: words only.
- `PINNED_REVISION`: a specific commit or immutable version.
- `REPRODUCIBLE_LOGS`: logs at a pinned revision.
- `REPLAY_EVIDENCE`: a replay we could run.

A setup's level is the highest level supported by its own snapshots. A reviewer may lower it with a reason, never raise it.

## Deduplication

1. **Exact key:** the canonical key from `leads.py`:
   - x.com, twitter.com and mobile hosts are unified, and tracking parameters are stripped;
   - a GitHub fork maps to its parent;
   - a post linking a repo maps to that repo.

   A new sighting with an existing key is attached to that setup. No new setup is created.
2. **Same content:** an identical `content_sha256` under another key creates a `DUPLICATE_CANDIDATE` link between the two setups.
3. **Near duplicate:** a 64-bit SimHash of the normalised text within Hamming distance 3 also creates a `DUPLICATE_CANDIDATE` link.
4. **Never automatic beyond step 1.** Candidate links are shown to a reviewer, who confirms with `MERGE` (one survivor; the other becomes `DUPLICATE` pointing at it) or rejects with `DISTINCT`.
5. **Nothing is deleted.** A merged setup keeps every sighting, snapshot and claim, so "first seen" stays honest.

## Human review

The state machine (`review_event` holds every step):
```
NEW -> TRIAGED -> UNDER_REVIEW -> ACCEPTED_AS_RESEARCH_INPUT
                              \-> REJECTED (reason required)
any -> DUPLICATE (via MERGE)      any -> QUARANTINED (automatic on unsafe text; leaving it needs a human)
```

Rules:
- **Agents may propose; they may not decide.** Agents, scouts and the Council can create `NEW` setups, attach sightings and propose `TRIAGED`. Only a named human can move a setup to `ACCEPTED_AS_RESEARCH_INPUT`, `REJECTED`, `DUPLICATE` or out of `QUARANTINED`. The agent list is the R3 `COUNCIL_AGENTS` set.
- **The decider is not the proposer.**
- Every decision needs a reason of at least 20 characters. The reason is stored verbatim.
- `ACCEPTED_AS_RESEARCH_INPUT` means "worth studying", never "adopt". Turning research into a strategy change goes through the existing Strategy Lab and Council gates, with their own approvals.

## Safety

- Fetched text is data. It is never executed or followed, and it is never passed to a tool as an instruction.
- It is screened with the existing prompt and execution patterns. A hit sets `QUARANTINED`, and only the 300-character excerpt is kept, with the matched pattern name.
- No credentials, cookies or private messages are ever stored. Private groups and channels are out of scope.
- Personal data: keep public handles only, as on the platform. No real names unless the platform shows them as the author, no contact details, no wallet addresses. Wallet-like strings are replaced with a salted alias, the same as E2.

## Platform access

Follows R3 `PLATFORM_SUPPORT.md` (checked 6 Dec 2026):
- GitHub, Hacker News and the web are searchable within their terms.
- X requires the authorised API: paid credits, 7-day recent search.
- Reddit goes to manual intake only: its public API is closing for unregistered apps.
- Bluesky search is unverified, so manual intake.
- Telegram, Discord and YouTube are unverified, so manual intake of public links only.

## Metrics the register must answer

- New setups per week, by platform and by discovery query version. This joins to `sq_attempts`, so query changes can be judged on unique setups, not raw hits.
- Duplicate rate, and the share of candidate links confirmed.
- Time from `NEW` to a decision.
- Share of setups at each evidence level.
- Claims tested versus untested.

## Gaps (labelled)

- Not built: no collector, review UI or tests beyond the schema load check in `test_schema.py`.
- The SimHash threshold (3 bits) is a proposal, to be checked on real sightings.
- Retention and the excerpt length are owner decisions. They should be checked against each platform's terms before any collection.
- X access, Bluesky and Reddit status need the owner's confirmation at collection time.
