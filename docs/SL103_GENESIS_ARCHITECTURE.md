# Sentinuity Genesis: architecture, platform strategy and implementation path (SL103, 13 Dec 2026)

Status: **design + working prototype + tested shared core**. No platform installer exists yet. "Supported" is never claimed for a platform until it passes clean-machine acceptance (§12).

## 1. Independent assessment (what we really have)

| Layer | Exists today | Evidence |
|---|---|---|
| Research engine, launcher, gates | Yes (Ubuntu, HP only) | SL96–SL100 reviews; installed on the HP |
| Launch Sentinuity desktop app | Yes (GTK, Ubuntu) | SL100 app; reviewed |
| Sovereign Hub (8501), Hive Ops R1 (8765), Living Lattice / Foundry (8792) | Yes, running on the HP | SL102 handover screenshots + tests |
| Multi-Market Terminal R1 (8766) | Reviewed build, **not deployed** | SL90 package 45/45 tests; SL103 deploy script rehearsed |
| AI Council | **Yes, already in the engine**: six NIM roles (IVARIS, NUGGET, FORGE, FAST, VISION, POLARIS) with a live-catalogue and capability-probe registry (`services/nvidia_model_registry.py`) | source review |
| Genesis | Interactive prototype + shared core (state machine, config registry, discovery, adapter interface), 14 tests | SL103 |
| Windows / macOS runtime | **None** | — |

### Where I disagree with the brief
1. **ChatGPT's six roles.** Do not invent a new Council. Present the six existing model roles under plain names:
   - Architect = FORGE
   - Analyst = FAST
   - Strategist = POLARIS
   - Sentinel = IVARIS
   - Auditor = NUGGET
   - Visual Analyst = VISION

   The **Coordinator** is separate: it is the existing deterministic quorum code, not a model. This keeps the work that exists. It also makes the final decision step fully auditable, because no model arbitrates.
2. **Automatic paid fallback existed.** Several places would call a paid provider without approval:
   - `services/ivaris.py` (an Anthropic fallback; it called an undefined function);
   - `llm_client` (OpenAI after NIM);
   - the governor's legacy direct OpenAI call.

   **SL103 FIX1 fixes this in the public source.** Paid providers are off unless listed in `SENTINUITY_COUNCIL_PAID_PROVIDERS`. Fallback to them also needs `SENTINUITY_COUNCIL_PAID_FALLBACK=1`. Tests cover both. The HP's frozen engine copy is unchanged.
3. **The research brief's "portable allowlists".** These are *not* equivalent to seccomp or namespaces (owner correction, accepted). Where only process-level isolation exists (macOS, any native-Windows mode), Foundry ingestion and research scouts stay **disabled**. This is enforced by `Adapter.capabilities()` and tested.
4. **The Ubuntu AppArmor profile.** The research brief recommends one. It is not needed for the reviewed stack: Foundry ingestion already isolates with seccomp and falls back cleanly when `unshare -rn` is refused. No AppArmor profile is added and nothing is weakened.
5. **Wizard order.** I kept the twelve stages and made three changes:
   - The OS choice sits on the Welcome screen, so the Privacy screen can list OS-specific checks.
   - Install starts **only** from Review's explicit button. The core enforces this; "Continue" cannot start it.
   - An interrupted install resumes at Review, never mid-step.

## 2. Windows strategy (primary consumer target)
- **Runtime.** A native Genesis window plus a **dedicated WSL2 distribution `Sentinuity`**, imported from a signed rootfs. The engine's Linux gates, systemd units and seccomp work unchanged. A native-Windows engine would need a third security model.
- **Keeping the distribution alive.** Systemd services alone do **not** keep a WSL distro running: WSL stops it shortly after the last `wsl.exe` exits. A per-user logon task starts `SentinuityAgent.exe`, which holds one `wsl.exe -d Sentinuity --exec` keep-alive process. The agent:
  - never edits the user's global `.wslconfig`;
  - never touches other distributions;
  - never runs `wsl --shutdown` without asking.
- **Observation sessions never auto-restart.** If the PC sleeps or WSL stops, the session ends and records the reason.
- **First install:**
  - one UAC approval to enable Virtual Machine Platform;
  - a reboot if Windows asks;
  - a RunOnce entry plus saved state, so the installer resumes at the same stage.
- **Secrets.** Stored in Windows Credential Manager and passed to the engine per launch through a 0600 env file inside the distribution. They are never written on C:.
- **Data.** SQLite and evidence live only on the distribution's ext4 disk, never under `/mnt/c`.
- **Networking.** Default NAT with localhost forwarding. Dashboards bind to 127.0.0.1. No inbound firewall rules.
- **Sleep.** `SetThreadExecutionState`, only while a session the user started is running.
- **Platform scope:**
  - Windows 11 x64 first.
  - Windows 10 22H2 is best-effort: Microsoft documents the WSL `[boot] systemd` setting as Windows 11 / Server 2022.
  - ARM64 stays unverified.
- **Signing.**
  - An Azure Artifact Signing individual account is not available to an Australian individual.
  - Options: an OV certificate (≈US$150–300/yr, re-issued at least every 460 days), or Microsoft Store MSIX (free, re-signed by Microsoft). The WSL elevation flow inside MSIX must be tested first.
  - EV no longer bypasses SmartScreen.
  - **No purchase without approval.**

## 3. macOS strategy
- **Build.** Native Apple-silicon bundle (macOS 27 is Apple-silicon-only). A separate x86_64 build only for macOS 26, only if tested. No Rosetta dependency.
- **Background services.** Per-user LaunchAgent registered with SMAppService. The user approves once in Login Items, and Genesis deep-links to that setting.
- **Storage.** Keychain for secrets. `~/Library/Application Support/Sentinuity` for data, `Caches` and `Logs` for the rest.
- **Isolation.** Process-level only: rlimits, egress allowlist, localhost binding. **Ingestion and scouts stay disabled.** Observation and dashboards are allowed.
- **No Linux VM.** Not needed for Python, and it would add gigabytes and a second Login Item.
- **Signing.** Developer ID, hardened runtime, notarisation, stapling. Apple Developer Program: US$99/yr (≈A$145). Unsigned apps now need System Settings → Open Anyway, which is not acceptable for ordinary users. **No purchase without approval.**

## 4. Ubuntu strategy
- Reuse the reviewed native stack: systemd user units, an isolated venv, resource caps, seccomp ingestion, gates unchanged.
- **Package.** A .deb (`/opt/sentinuity`), plus a user-local install for development. XDG paths. Secret Service, with a 0600 file plus a warning on headless systems.
- **Targets.** 24.04 and 26.04 LTS on amd64. arm64 later.

## 5. Shared installer architecture
```
genesis_core/   (pure Python, tested)          PySide6 + QML front end (M2)        HTML preview (today)
  state.py       12-stage machine, validation,  ── drives ──>  same stages, same    = UX reference + reel footage
                 save/resume without secrets                     labels
  config.py      canonical registry, .env.example, 0600 env, redaction
  discovery.py   consent-gated, privacy-scoped checks
  adapters/      base (interface + capability gating) · linux (implemented) · windows · macos (raise Unsupported)
```
- **PySide6/QML.** The rest of the product is Python, so one runtime serves the installer and the app. LGPL obligations apply: ship onedir (not onefile), include the Qt licence, keep Qt libraries replaceable.
- **Shared across platforms:** visual design, state machine, config schema, provider registry, Council configuration, profiles, compatibility logic, progress model, receipts, diagnostics, upgrade and rollback.
- **Per platform:** only `adapters/<os>.py` and the packaging.

## 6. Wizard stages (implemented in the prototype and the core)
| # | Stage | Required to continue |
|---|---|---|
| 1 | Welcome | OS choice |
| 2 | Privacy and compatibility | consent to local checks (network and GPU checks are separate opt-ins) |
| 3 | Discovery | checks finished |
| 4 | Profile | a profile |
| 5 | Location | — (advanced edit only) |
| 6 | Markets and modules | at least one market (except Explore) |
| 7 | Market data providers | Helius tested or "configure later" (none for Explore) |
| 8 | AI Council (optional) | if NVIDIA: models assigned; paid fallback must be off |
| 9 | Safety, permissions, resources | — |
| 10 | Review your architecture | explicit **INSTALL SENTINUITY** |
| 11 | Building and verifying | all tasks verified (progress = finished tasks / total) |
| 12 | Welcome to your architecture | **LAUNCH SENTINUITY** opens the existing app; nothing starts automatically |

Every screen shows the stage number, total, completed count, Back, Continue, Save and exit, Help and Cancel. Resume is offered on reopen.

## 7. Privacy-first compatibility specification
- **Checks:** OS, version, architecture, CPU cores, memory total and available, pressure, free space at the install location only, Python, service manager, ports 8501/8765/8766/8792, sleep-on-AC, existing install. Windows adds virtualisation and WSL; macOS adds Login Item state.
- **Network:** a reachability check only with consent.
- **GPU:** only if the Local Council is requested.
- **Never read:** documents, photos, browser data, other apps, wallets or other credentials, folders outside the install location.
- **Uploads:** none. The redacted report is shown to the user to copy.
- **Enforced by test:** `test_reads_nothing_personal` confirms the only file opened is `/proc/meminfo`.

## 8. Profiles
Values are planning estimates until clean-machine measurement.

| Profile | Contents | Storage | Memory available | Accounts |
|---|---|---|---|---|
| Explore | offline demo, synthetic data labelled | ≈1.5 GB | ≈1 GB | none |
| Essential | Solana observation + core dashboards | ≈4 GB | ≈3 GB | Helius (free) |
| Research | + Foundry, Lattice, recorder, gate | ≈22 GB (Foundry needs 20 GB headroom) | ≈6 GB | as Essential |
| Intelligence | + AI Council | as Research | as Research | + one AI provider |
| Complete | everything compatible and verified | ≈30 GB | ≈8 GB | optional extras |

Measured anchors from the HP:
- Hub browser session RSS: 272 MB.
- Configured caps: Hive 96 MB, Terminal 256 MB, Foundry units 800 MB in total.
- The observation gate requires ≥ 3,072 MiB available.

## 9. Market data provider onboarding
Adapters are the runtime's existing ones. Names come from source: `HELIUS_RPC_URL`, `HELIUS_WSS_URL`, `JUPITER_API_KEY`, `BIRDEYE_API_KEY`, `CHAINSTACK_RPC`/`WSS`, `QUICKNODE_RPC`, `ALCHEMY_SOLANA_RPC`.

**Minimum set for observation:** Helius (free key) plus DEX Screener (keyless).
- Recommended addition: a Jupiter key for independent quote cross-checks.
- Independent fallback: Chainstack.
- **CoinGecko:** planned. No verified adapter.
- **Substrate and equities:** DATA REQUIRED.

**Limits:** free tiers are shown "as published Dec 2026; may change". They are loaded from a signed, updatable manifest, never hard-coded as promises.

**Connection tests:** one read-only request. Never a chargeable method.

## 10. AI Council onboarding
- **Modes:**
  - Disabled (default unless the Intelligence profile is chosen);
  - NVIDIA unified (recommended);
  - Multi-provider;
  - Custom;
  - Local and Hybrid: labelled PLANNED.
- **NVIDIA flow.** Key → live catalogue → the **existing** capability probe keeps only models that answer → per-role assignment → test.
- **Truthful labels:**
  - "Six specialised model roles. One provider connection." The Coordinator is deterministic code.
  - The diversity panel separates role, model, provider and evidence diversity: one provider, and models do not create evidence.
  - NVIDIA free access is for prototyping, research, development and testing. It is not authorised for production use. The published rate limit is ~40 requests per minute, shared across roles through one token bucket.
- **Defaults:** spending US$0/day, 40 requests per minute, 500 per day, 3 reasoning rounds, external sharing off, paid fallback **locked off**.
- **Authority:** read-only. No execution, credentials, installs, system changes or self-granted authority. Runtime gates stay authoritative.
- **Multi-provider status:**
  - OpenAI, Anthropic and xAI: "runtime reads the key; Genesis test not built".
  - Gemini, Mistral direct, DeepSeek and Ollama: PLANNED.
  - Subscriptions such as ChatGPT Plus, Claude Pro, SuperGrok or Gemini apps are not API keys.

## 11. Credentials and configuration
- **Registry:** one canonical file, `genesis_core/config_registry.json`, built from real runtime variable names. Variables not suitable for public builds (Telegram, X, GitHub, Brave, DEXTools tokens) are listed as excluded. Wallet keys, seed phrases, signing keys and sudo passwords: never.
- **Storage:** secrets go to the OS store. The env file is generated per launch at 0600, and `.env.example` is blank.
- **Exports and receipts are redacted.**
- **Tested:** 0600 permissions, https/wss validation, unknown-name refusal, paid-fallback refusal, redaction, no wallet variables.

## 12. Compatibility and acceptance matrix
| Item | Designed | Implemented | Unit tested | Integration tested | Clean-machine | Verified operational |
|---|---|---|---|---|---|---|
| Genesis UX (12 stages) | ✓ | prototype (HTML) | — | scripted browser walkthrough, 0 errors | — | — |
| Genesis core | ✓ | ✓ | 14/14 | — | — | — |
| Ubuntu adapter | ✓ | partial (paths, prereqs, secrets) | ✓ | — | not tested | — |
| Windows adapter (WSL2) | ✓ | **no** | interface only | — | not tested | — |
| macOS adapter | ✓ | **no** | interface only | — | not tested | — |
| Reviewed research stack on Ubuntu 26.04 | ✓ | ✓ | ✓ | HP | HP only (not clean) | observation ran; overnight stopped early (01:50 safety stop) |
| Windows arm64, Intel Mac, Ubuntu arm64 | — | — | — | — | — | unsupported until tested |

Still required for each platform:
- clean VM install;
- missing dependencies, invalid credentials, provider throttling, network loss;
- low memory and low disk, wrong architecture, interrupted install, administrator refusal, reboot and resume;
- failed dependency, upgrade, repair, rollback, uninstall;
- secret-leak scan of logs and receipts, killed background service, sleep and wake;
- native observation gates.

## 13. Gap analysis, effort and milestones
Effort is engineering days for one experienced developer, from the inspected code.

| ID | Gap | Reuse | New work | Est. |
|---|---|---|---|---|
| G1 | QML front end on genesis_core | prototype UX, core | QML screens, theme, accessibility | 8–10 d |
| G2 | Ubuntu installer (.deb + adapter + verify) | SL100/SL101 installers, gates | package build, adapter completion, uninstall | 5–7 d |
| G3 | Windows: WSL rootfs build, adapter, keep-alive agent, resume | engine unchanged | rootfs pipeline, agent, UAC/RunOnce, Credential Manager bridge | 12–15 d |
| G4 | macOS native bundle + LaunchAgent + Keychain + capability gating | core gating | PyInstaller/briefcase build, SMAppService helper, sleep assertion | 8–10 d |
| G5 | Provider manifest (signed, updatable) + live connection tests | runtime adapters | manifest, signing, test endpoints per provider | 3 d |
| G6 | Council onboarding wired to existing NIM registry | `nvidia_model_registry.py` | Genesis bridge, shared token bucket | 3 d |
| G7 | Enforce no paid fallback in Council code | — | **done in public source (SL103 FIX1)**; HP frozen engine unchanged | 0 d |
| G8 | Release pipeline: SBOM, hashes, signed manifest, attestations | SL100 CI | CycloneDX, minisign/cosign, release job | 3 d |
| G9 | Clean-machine test lab (3 OS) + acceptance runs | — | VMs, scripts, evidence | 5–8 d |

**Milestones** (each independently testable and releasable):
- **M1.** Ubuntu .deb + QML Genesis on Ubuntu (G1, G2, G5). Can ship on its own.
- **M2.** Council onboarding + release pipeline G8.
- **M3.** Windows WSL2 installer (G3) + clean-machine acceptance.
- **M4.** macOS installer (G4) + notarisation.

**Blocks public Windows/macOS downloads:** G3/G4 plus clean-machine tests, plus signing spend (owner approval).

**Can be released now:** the source, the Ubuntu research stack docs, the Genesis prototype, labelled as a development preview.

## 14. Consolidated GitHub release layout
```
SENTINUITY/
  START_HERE.html        one page: what this is, which file to open, what is not yet available
  README.md
  INSTALL/Ubuntu/        reviewed manual install (Genesis .deb after M1)
  INSTALL/Windows/       "not yet available" + roadmap (no installer until M3 acceptance)
  INSTALL/macOS/         "not yet available" + roadmap
  SOURCE/                engine repo, research foundry, hive ops, terminal, genesis core + prototype, operational layer
  CONFIGURATION/.env.example
  DOCUMENTATION/  SECURITY/  LICENSES/
  RELEASE_MANIFEST.json  SHA256SUMS
```
Download buttons for Windows and macOS appear only once their installers pass acceptance. The release assets (`Sentinuity-Setup-*.exe/.dmg/.deb`) are targets, not files that exist.
