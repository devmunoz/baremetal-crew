# Baremetal-Crew v3.0.1 with a 100% Local Model: *Ritmo Vital* S01 + S02

Can a **35B MoE quantized local model** (`qwen4-35b-a3b-ud-iq4_xs`, **$0.00 API cost**) drive Baremetal-Crew v3 end-to-end across two vertical slices in Docker? This case study audits the complete local run in `bmc-prueba-ritmo-vital`: two real browser/network bugs diagnosed inside Docker Compose, a real `bmc-log` parser bug caught and worked around without touching the binary, **7 context compactions**, a human UI tweak on `S01`, and a **zero-error, zero-rejection `S02`** with a clean `REGRESSION_CONFLICT` handoff.

> **Live Example Branch (orphan):** [devmunoz/bmc-v3-example-ritmo-vital (`qwen4-35b-a3b-ud-iq4_xs`)](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/tree/qwen4-35b-a3b-ud-iq4_xs)
> **Full Audit Log:** [events-timeline.md](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/blob/qwen4-35b-a3b-ud-iq4_xs/docs/events-timeline.md) · **SQLite Snapshot:** [crew-snapshot.db](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/blob/qwen4-35b-a3b-ud-iq4_xs/docs/crew-snapshot.db)
> **Companion Case Study:** [walkthrough-v3.md](walkthrough-v3.md) (baseline `v3.0.0` reference run on `main`)
> **Source Evidence:** `crew.db` (`57` structured events via `bmc-log`), `git log`, and full `S01` + `S02` Pi session export HTML

---

## Scorecard (Verified from `crew.db`, `git log`, and Full Pi Session Export)

| Metric | Baseline ([walkthrough-v3.md](walkthrough-v3.md)) | Local Model Run (`bmc-prueba-ritmo-vital`) |
|---|---|---|
| **BMC Version** | `v3.0.0` | `v3.0.1` (`runtime: docker`, `worktrees: false`) |
| **Model / Harness** | Not recorded | `qwen4-35b-a3b-ud-iq4_xs` (local desktop, thinking `medium`, Pi `1.11.0`) |
| **API Cost** | — | **$0.00** (100% local) |
| **Completed Slices** | `2` (`S01`, `S02`) | `2` (`S01` core app + UI tweak, `S02` filters & progress counter) |
| **Phase Transitions** | `15` | `12` (`7` in `S01`, `5` in `S02` — all gated by `bmc-log`) |
| **Dev Tasks** | `5` | `5` (`S01-01..03`, `S02-01..02`) |
| **QA Cases & Regression Gates** | `10` | `18` (`S01-TC01..08` + `S01-REG`, `S02-TC01..08` + `S02-REG`) |
| **Unit / Playwright E2E Suite** | `2/2` unit · `8/8` E2E | `23/23` unit (`node:test`) · `16/16` cumulative Playwright E2E in Docker |
| **QA Rejection Rounds** | `1` (`S02` `1/3`) | `1` (`S01` `1/3` · **`0/3` in `S02`**) |
| **CLI `command_audit` Errors** | `0` | `6` total (`6` in `S01` · **`0` in `S02`**) |
| **Human Prompts (Pi Session)** | — | `14` total (`5` in `S01`, `1` UI tweak, `8` in `S02`) |
| **Active Duration** | — | `S01`: `49m 57s` (`54m 09s` session) · `S02`: `59m 11s` |
| **Total Tokens / Compactions** | — | **`6.17M`** grand total (`5.89M` assistant + `280k` summaries) · **`86.5%`** cached (`5.07M` / `5.86M` in) · `315.7k` out · `14` compactions |
| **Cache Misses (Re-billed)** | — | `1` miss (`42,077` tokens re-billed) |
| **Tool Calls / Tool Errors** | — | `199` (`bash: 92`, `read: 51`, `write: 33`, `edit: 23`) · `8` errors (**`0` in `S02`**) |

### Local Inference Setup & Observed Performance

- **Inference host (dedicated desktop):** Intel Core i5-8600K (6c/6t) · RTX 3060 Ti (**8 GB GDDR6**) · 32 GB DDR4-3000.
- **Runtime & model:** Strata `0.2.30` (preset `Qwen4-IQ4XS-64K`) serving `Qwen4-35B-A3B` (`UD-IQ4_XS`) · `65,536` context · `int8` KV cache · MTP enabled.
- **Client / harness:** OpenAI-compatible API over LAN to **Pi `1.11.0`** running on a MacBook Air M5 (24 GB unified memory).
- **Throughput:** `97.8–98.0 tok/s` warm synthetic benchmark (800 output tokens, incl. prefill) · **`92–145 tok/s`** observed on 38k–50k token contexts with high KV cache reuse.

### Token Reconciliation (`assistant` vs. Pi `/session`)

| Category | Uncached Input | Cached Input | Output | Total Tokens |
|---|---:|---:|---:|---:|
| **Assistant Turns (`146`)** | `629,481` | `5,042,094` | `223,305` | `5,894,880` |
| **Compactions / Summaries (`14`)** | `163,084` | `24,402` | `92,444` | `279,930` |
| **Full Session (`S01` + `U6` + `S02`)** | **`792,565`** | **`5,066,496` (86.5%)** | **`315,749`** | **`6,174,810`** |

### `S01` vs. `S02` Pi Session Progression (Assistant Turns, Same Local Model)

| Telemetry Metric | `S01` (`2026-12-23`) | `S02` (`2026-12-24`) | Change |
|---|---:|---:|---|
| **Assistant Turns** | `96` (`2` `length` truncations) | `44` (**`0`** truncations) | **-54%** |
| **Total Tokens** | `3.73M` | `1.92M` | **-49%** |
| **Output Tokens** | `131.6k` | `84.1k` (`60.4k` reasoning) | **-36%** |
| **Compactions** | `7` | `6` | `-1` |
| **Tool Calls** | `129` | `62` (`read: 24`, `bash: 24`, `write: 5`, `edit: 9`) | **-52%** |
| **Tool Errors (`isError=True`)** | `7` | **`0`** | **-100%** |
| **CLI `command_audit` Errors** | `6` | **`0`** | **-100%** |

> **Source Note:** Full combined telemetry comes from `pi-session-2026-12-23T22-02-45-302Z_01a2a4ed-9cb6-7112-a2ef-70af4be7e61c.html` (`2.82 MB`, `377` entries). The `1` remaining tool error and `1` compaction between `S01` and `S02` occurred during the `S01` UI tweak (`U6`, commit `ed9006c`).

---

## End-to-End Delivery Journey

```mermaid
flowchart TD
    subgraph S1["Slice S01 — Core App (2026-12-23, 5 prompts, $0.00)"]
        direction LR
        S1P1["1. Grill (PO)"] -->|"CBO Sign"| S1P2["2. Design (SA + QA)"]
        S1P2 -->|"Parser bug workaround"| S1P3["3. Build (Node 20)"]
        S1P3 --> S1QA1["4. QA R1 (HSTS + randomUUID)"]
        S1QA1 -->|"reject 1/3"| S1FIX["3. Fix (createIdFactory)"]
        S1FIX --> S1QA2["4. QA R2 (8/8 E2E + REG)"]
        S1QA2 --> S1DONE["5. Completed + UI tweak ed9006c"]
    end

    subgraph S2["Slice S02 — Filters & Counter (2026-12-24, 0 audit errors)"]
        direction LR
        S2P1["1. Grill (PO)"] -->|"CBO Sign"| S2P2["2. Design (SA + QA)"]
        S2P2 -->|"CBO Sign"| S2P3["3. Build (2 catalog skills)"]
        S2P3 -->|"REGRESSION_CONFLICT"| S2QA["4. QA (16/16 E2E + REG)"]
        S2QA --> S2DONE["5. Completed & Archived"]
    end

    S1DONE --> S2P1

    classDef po fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e,stroke-width:1.5px;
    classDef design fill:#ede9fe,stroke:#7c3aed,color:#2e1065,stroke-width:1.5px;
    classDef dev fill:#dcfce7,stroke:#16a34a,color:#14532d,stroke-width:1.5px;
    classDef qa fill:#fef3c7,stroke:#d97706,color:#78350f,stroke-width:1.5px;
    classDef alert fill:#fee2e2,stroke:#dc2626,color:#7f1d1d,stroke-width:1.5px;
    classDef done fill:#d1fae5,stroke:#059669,color:#064e3b,stroke-width:2px;

    class S1P1,S2P1 po;
    class S1P2,S2P2 design;
    class S1P3,S1FIX,S2P3 dev;
    class S1QA2,S2QA qa;
    class S1QA1 alert;
    class S1DONE,S2DONE done;
```

---

## Act I — `S01` Planning & Catching a Real `bmc-log` Bug

Across just **3 user turns** (`U1`–`U3`), the local model read all four crew skills (`product-owner`, `software-architect`, `qa-engineer`, `fullstack-developer`), `MANIFESTO.md`, and all six templates, producing a tighter `S01` scope than the baseline walkthrough:
- Zero-dependency **Node 20 ES modules** (`server.js`, `app/store.js`, `app/app.js`) + `localStorage` persistence.
- Extra validation rules: 140-character cap, trim + case-insensitive duplicate blocking, and custom `<dialog>` delete confirmation.
- Physical black-box isolation: `e2e.Dockerfile` runs `COPY tests ./tests` without copying `app/` or `server.js`.

When the CBO approved Phase 2 (`cbo-sign S01`), `bmc-log` rejected the unlock with:

```text
Error: Cannot unlock Phase 3: Build for S01. Unresolved dependencies: S02 (Not Started).
```

The root cause was a real bug in `bmc-log`'s dependency parser: it extracted the token `S02` from explanatory prose on the `Dependencies / Blockers:` line in `S01-SCOPE.md`. Instead of modifying `.bmc-stuff/bin/bmc-log`, the model read the parser source, reduced only the metadata line to `None`, logged a `governance` event, and retried `cbo-sign S01` cleanly.

> **Framework Fix Shipped:** This finding directly led to fixing `parse_artifact_dependencies()` in [bin/bmc-log](../../bin/bmc-log) to ignore `None`/`N/A`/`Ninguno` headers with trailing prose and strip parenthetical notes before extracting `S\d+` tokens.

---

## Act II — `S01` Build & QA: Two Real Browser/Docker Bugs

During **Phase 4: QA**, Playwright running inside Docker Compose hit two real-world failures that never appear on `http://localhost`:

```mermaid
sequenceDiagram
    participant E2E as e2e Container (Chromium)
    participant Net as Docker Compose Network
    participant App as app Container (HTTP :8080)
    participant Dev as Dev + bmc-log

    E2E->>Net: GET http://app:8080/?e2e=1
    Net-->>E2E: Fails (HSTS preload upgrades .app TLD to HTTPS)
    Dev->>Net: Add network alias "ritmo-web" (be79b72)
    E2E->>App: GET http://ritmo-web:8080/?e2e=1
    App-->>E2E: 200 OK (7/8 tests fail: crypto.randomUUID TypeError)
    Dev->>Dev: bmc-log reject S01 (Round 1/3)
    Dev->>App: Add createIdFactory() fallback (b43cfd7, 19/19 unit)
    E2E->>App: Clean boot (down -v, up --wait, run --rm e2e)
    App-->>E2E: 8/8 E2E Passed + S01-REG Passed
```

1. **Chromium HSTS Preload Collision (`be79b72`):** Because `.app` is an HSTS-preloaded TLD, Chromium upgraded `http://app:8080` to HTTPS. The model wrote a diagnostic probe inside the `e2e` container, identified the upgrade, and added the `ritmo-web` network alias in `docker-compose.yml`.
2. **`crypto.randomUUID()` Outside Secure Contexts (`b43cfd7`):** On non-`localhost` plain HTTP (`http://ritmo-web:8080`), Chromium hides `crypto.randomUUID()`. `store.add()` and `store.seed()` threw `TypeError`, breaking `TC01` and `TC03`–`TC08`. After `bmc-log reject S01` (`1/3`), the model implemented a cascading `createIdFactory()` (`randomUUID` → `getRandomValues` → `Math.random`), expanded unit tests from `17` to `19`, rebuilt cleanly, and certified `8/8` Playwright tests plus `S01-REG`.

After `S01` closed, the CBO requested a quick visual layout adjustment (`ed9006c`: title input on top, category select and add button centered underneath), keeping `DESIGN.md`, `app/index.html`, and `app/styles.css` in sync.

---

## Act III — What Happens Under a ~50k Context & 8k Output Limit

Running `qwen4-35b-a3b-ud-iq4_xs` locally exposed realistic operational constraints—and showed BMC's SQLite state machine holding firm through all of them:

| Friction Observed in `S01` | Root Cause | Impact & BMC Behavior |
|---|---|---|
| **7 context compactions** | ~50k effective context threshold | Summary grew from `9.4 KB` to `19.1 KB`, yet the slice state stayed intact in `crew.db`. |
| **2 output `length` truncations** (`8192` tokens) | `reasoning` used `6,161` and `5,150` tokens before parallel `write` calls | Triggered 4 of 7 `tool_error` entries; model re-issued the truncated writes cleanly. |
| **6 `command_audit` entries** | `3× --help` probes (`event`, `qa-case`, `reject`), `1×` missing `slice_id`, `1×` parser bug, `1×` guardrail block | `bmc-log` blocked jumping back to Phase 4 before marking `S01-02` as `Implemented`. |
| **Minor Round 1 ordering shortcut** | Ran fix & E2E before updating `S01-02` → `Implemented` | Marked all 9 QA cases `Passed` together after green verification on clean build. |

> **Framework Fix Shipped:** Subcommand `--help` / `-h` now prints usage and exits `0` without touching `crew.db` or polluting `command_audit` (see `SUBCOMMAND_USAGE` in [bin/bmc-log](../../bin/bmc-log)).

---

## Act IV — `S02`: Zero Audit Errors, Zero Rejections, Clean `REGRESSION_CONFLICT`

By **`S02`** (category filter chips, per-category empty states, global `"X de Y completadas"` progress counter, and auto-switch filter on creation), the workflow ran **noticeably cleaner**:

- **On-demand skills installed (`297e1ff`):** Pulled `test-driven-development` and `webapp-testing` from the BMC catalog.
- **Dev tasks & unit suite (`cce9030`, `5ad0c36`):** Pure `filterTasks()` and `countProgress()` helpers in `store.js` + UI wiring, reaching **`23/23` unit tests**.
- **Proactive `REGRESSION_CONFLICT` flag:** Entering Phase 4, the build reported that `S01` `TC05` and `TC08` conflicted with the newly signed `S02` scope (auto-switch filter & category-specific empty message) instead of silently weakening tests or hacking product behavior.
- **Clean QA certification (`1723a99`):** Adapted `TC05`/`TC08` with explicit CBO approval, added `tests/e2e/s02-filters.spec.js`, and passed **`16/16` cumulative Playwright tests** on a clean Docker build (`S02-TC01..08` + `S02-REG`) with **`0/3` rejection rounds**.
- **CLI hygiene:** **`0` new `command_audit` errors** across all five phases of `S02`.
- **Closure (`4619859`, `c1e0cce`):** Updated `README.md`, `ARCHITECTURE.md`, `DESIGN.md`, drafted `S02-DEMO.md`, signed off by CBO, and archived all `S02-*` artifacts to `.bmc-stuff/work/completed/`.

---

## Takeaways for Local Models + BMC

1. **BMC turns local-model constraints into recoverable steps:** Even with 7 compactions and 2 truncated tool calls, `crew.db` and `bmc-log` kept the workflow auditable and prevented skipping QA gates.
2. **Containerized black-box QA catches real bugs regardless of model size:** Neither the `.app` HSTS upgrade nor the non-localhost `crypto.randomUUID()` crash would have surfaced in unit tests or `localhost` smoke checks.
3. **Small CLI DX improvements matter most for local models:** Eliminating false-positive dependency parsing and supporting `<subcommand> --help` cuts unnecessary retries, token burn, and `command_audit` noise.
