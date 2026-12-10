# Baremetal-Crew v3.0.0 in Action: The *Ritmo Vital* Walkthrough

How a minimalist single-page personal wellness app went from an empty folder to two completed vertical slices—surviving a real human validation revert, a genuine Playwright-caught JavaScript crash, and a round-based QA rejection—with **zero host installs**, **zero white-box E2E coupling**, and **zero CLI audit errors**.

> **Live Example Repository:** [devmunoz/bmc-v3-example-ritmo-vital](https://github.com/devmunoz/bmc-v3-example-ritmo-vital)
> **Full Audit Log:** [events-timeline.md](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/blob/main/docs/events-timeline.md) · **SQLite Snapshot:** [crew-snapshot.db](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/blob/main/docs/crew-snapshot.db)

---

## Scorecard (Verified from `crew-snapshot.db`)

| Metric | Observed Result |
|---|---|
| **Completed Slices** | `2` (`S01` core app, `S02` filters & progress counter) |
| **Phase Transitions** | `15` (all gated by `bmc-log`) |
| **Dev Tasks** | `5` (`S01-01..03`, `S01-F01`, `S02-01`) |
| **QA Cases & Regression Gates** | `10` (`S01-TC01..05`, `S01-REG`, `S02-TC01..03`, `S02-REG`) |
| **Accumulated Playwright E2E Suite** | `8` Chromium tests passing in `2.875s` |
| **QA Rejection Rounds** | `1` (`S02` Round `1/3` across 4 failing cases — no premature block) |
| **Validation Reverts** | `1` (`S01-FIX-01` cosmetic CSS fix with 0 artificial `FTC` cases) |
| **Structured WAL Events** | `53` (`PO`, `SA`, `Dev`, `QA`, `CBO` with `entity_id`) |
| **CLI `command_audit` Errors** | `0` |

---

## The End-to-End Delivery Journey

### Slice `S01` — Core Wellness App & Cosmetic Revert

```mermaid
flowchart TD
    subgraph S1Main["Main Delivery Track"]
        direction LR
        S1P1["1. Grill (PO)"] -->|"CBO Sign"| S1P2["2. Design (SA + QA)"]
        S1P2 -->|"CBO Sign"| S1P3["3. Build (Dev x3)"]
        S1P3 --> S1P4["4. QA (5/5 E2E)"]
        S1P4 --> S1P5["5. Validation (CBO)"]
    end

    subgraph S1Fix["Validation Fix Loop (S01-FIX-01)"]
        direction LR
        S1F1["Build S01-F01 (CSS)"] --> S1REG["4. QA (S01-REG 5/5)"]
        S1REG --> S1DONE["Completed & Archived"]
    end

    S1P5 -->|"bmc-log revert S01"| S1F1

    classDef po fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e,stroke-width:1.5px;
    classDef design fill:#ede9fe,stroke:#7c3aed,color:#2e1065,stroke-width:1.5px;
    classDef dev fill:#dcfce7,stroke:#16a34a,color:#14532d,stroke-width:1.5px;
    classDef qa fill:#fef3c7,stroke:#d97706,color:#78350f,stroke-width:1.5px;
    classDef cbo fill:#f3e8ff,stroke:#9333ea,color:#3b0764,stroke-width:1.5px;
    classDef done fill:#d1fae5,stroke:#059669,color:#064e3b,stroke-width:2px;

    class S1P1 po;
    class S1P2 design;
    class S1P3,S1F1 dev;
    class S1P4,S1REG qa;
    class S1P5 cbo;
    class S1DONE done;
```

### Slice `S02` — Filters, Progress Counter & QA Rejection Round

```mermaid
flowchart TD
    subgraph S2R1["Round 1 (Depends on S01 Completed)"]
        direction LR
        S2P1["1. Grill (PO)"] -->|"CBO Sign"| S2P2["2. Design (SA + QA)"]
        S2P2 -->|"CBO Sign"| S2P3["3. Build (Dev)"]
        S2P3 --> S2QA1["4. QA Round 1 (4 Failed)"]
    end

    subgraph S2R2["Round 2 (After Reject 1/3)"]
        direction LR
        S2FIX["3. Dev Fix (974ead1)"] -->|"Auto-reset Pending"| S2QA2["4. QA Round 2 (8/8 E2E)"]
        S2QA2 --> S2P5["5. Validation (CBO)"]
        S2P5 --> S2DONE["Completed & Archived"]
    end

    S2QA1 -->|"bmc-log reject (Round 1/3)"| S2FIX

    classDef po fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e,stroke-width:1.5px;
    classDef design fill:#ede9fe,stroke:#7c3aed,color:#2e1065,stroke-width:1.5px;
    classDef dev fill:#dcfce7,stroke:#16a34a,color:#14532d,stroke-width:1.5px;
    classDef qa fill:#fef3c7,stroke:#d97706,color:#78350f,stroke-width:1.5px;
    classDef alert fill:#fee2e2,stroke:#dc2626,color:#7f1d1d,stroke-width:1.5px;
    classDef cbo fill:#f3e8ff,stroke:#9333ea,color:#3b0764,stroke-width:1.5px;
    classDef done fill:#d1fae5,stroke:#059669,color:#064e3b,stroke-width:2px;

    class S2P1 po;
    class S2P2 design;
    class S2P3,S2FIX dev;
    class S2QA1 alert;
    class S2QA2 qa;
    class S2P5 cbo;
    class S2DONE done;
```

---

## Act I — Slice `S01`: Designing for Testability Before Writing a Single Line of Code

In BMC v3.0.0, QA stops being a reactive checker at the end of each micro-task and owns test design from **Phase 2: Design**.

1. **Phase 1 (`PO` → `CBO`):** The Product Owner grilled the CBO in 4 questions to freeze observable behavior in [S01-SCOPE.md](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/blob/main/.bmc-stuff/work/completed/S01-SCOPE.md): empty state on `/`, creating tasks across `Cuerpo`, `Mente`, and `Hogar`, rejecting blank titles with a visible error, toggling completion across reloads, and deleting tasks—while explicitly excluding filters and counters for `S02`.
2. **Phase 2 (`SA` → `QA` → `CBO`):**
   - The Software Architect drafted [S01-BLUEPRINT.md](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/blob/main/.bmc-stuff/work/completed/S01-BLUEPRINT.md) (Python 3 stdlib HTTP server + SQLite WAL + Docker Compose `e2e` profile), containing **only Dev Criteria**.
   - The QA Engineer audited `S01-SCOPE.md` against the external API surface and authored [S01-TESTPLAN.md](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/blob/main/.bmc-stuff/work/completed/S01-TESTPLAN.md), freezing `S01-TC01`..`S01-TC05`, `S01-REG`, and the **Testability Contract**:
     - Stable `data-testid` selectors (`task-form`, `task-title-input`, `task-category-select`, `task-submit-btn`, `task-error` with `role="alert"`, `empty-state`, `task-item`, `task-toggle`, `task-delete-btn`).
     - Deterministic readiness (`GET /health` → `200 {"status": "ok"}`).
     - Isolated test state reset (`POST /api/test/reset` enabled only when `TEST_MODE=1`).
   - One `bmc-log cbo-sign S01` signed both `S01-BLUEPRINT.md` and `S01-TESTPLAN.md` atomically and seeded all 6 QA rows in `crew.db`.
3. **Phase 3 (`Dev`):** The Developer implemented `S01-01` ([`e38a39a`](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/commit/e38a39a)), `S01-02` ([`387cbfa`](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/commit/387cbfa)), and `S01-03` ([`96a6a75`](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/commit/96a6a75)), marking each `Implemented` with unit/API tests (`2/2 OK`) and every contracted `data-testid` hook in place.

### Physical Black-Box Isolation in Phase 4

Because Playwright was not installed on the host, the QA Engineer never touched host packages (`Host System Protection`). Instead, Docker Compose mounted **only `./e2e` read-only** into the Playwright container—making `src/` physically unreachable to E2E tests:

```mermaid
flowchart LR
    subgraph Host["Host Machine (Zero Browser Installs)"]
        E2EDir["./e2e (Mounted Read-Only)"]
    end

    subgraph ComposeNet["Docker Compose Profile: e2e"]
        E2E["e2e Container (Chromium + Playwright)"]
        APPTEST["app-test Container (TEST_MODE=1)"]
        TMPDB["Ephemeral SQLite (/tmp/wellness-test.db)"]
        E2E -->|"POST /api/test/reset + UI Actions (APP_URL)"| APPTEST
        APPTEST -->|"HEALTHCHECK /health"| APPTEST
        APPTEST --> TMPDB
    end

    E2EDir -.->|":ro volume (no src/)"| E2E

    classDef host fill:#f1f5f9,stroke:#64748b,color:#0f172a,stroke-width:1.5px;
    classDef qa fill:#fef3c7,stroke:#d97706,color:#78350f,stroke-width:1.5px;
    classDef dev fill:#dcfce7,stroke:#16a34a,color:#14532d,stroke-width:1.5px;
    class E2EDir host;
    class E2E qa;
    class APPTEST,TMPDB dev;
```

All 5 Chromium E2E tests in [e2e/test_wellness_e2e.py](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/blob/main/e2e/test_wellness_e2e.py) passed on the first run (`1.287s`, commit [`226b36f`](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/commit/226b36f)), advancing `S01` to **Phase 5: Validation**.

---

## Act II — The Human Eye in Phase 5 (`S01-FIX-01` Cosmetic Revert)

Because QA had already certified every functional flow and persistence rule, the human CBO spent Phase 5 doing what humans do best: **visual craft and product feel** on `http://localhost:8000`.

The CBO spotted a subtle UI flaw: the category `<select>` dropdown arrow sat flush against the right border. Rather than editing code directly or mutating the signed Blueprint, BMC triggered a clean validation revert:

```mermaid
sequenceDiagram
    actor CBO as CBO (Human)
    participant SA as Software Architect
    participant Dev as Fullstack Dev
    participant QA as QA Engineer (Docker)

    CBO->>SA: Dropdown arrow sits flush on right border
    SA->>CBO: Draft S01-FIX-01.md (S01-F01, 0 artificial FTCs)
    CBO->>SA: Approve (bmc-log revert S01)
    Note over SA,QA: S01-REG automatically resets to Pending
    SA->>Dev: Assign S01-F01
    Dev->>SA: Style select + SVG chevron (7f77a47 -> Implemented)
    SA->>QA: Transition Phase 3: Build -> Phase 4: QA
    QA->>QA: Run full Playwright suite (5/5 OK in 1.268s)
    QA->>SA: bmc-log qa-case S01 S01-REG Passed -> Phase 5
    CBO->>SA: Refresh localhost:8000 & approve (cbo-sign S01 -> Completed)
```

Notice how `S01-FIX-01.md` ([`dc526f8`](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/commit/dc526f8)) defined `S01-F01` **without** forcing artificial `S01-FTC01` test cases for a pure CSS fix, while `bmc-log revert` still reset `S01-REG` to `Pending` so the full Playwright suite proved zero regressions before closing `S01` ([`72c126a`](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/commit/72c126a)).

---

## Act III — Slice `S02`: A Real QA Rejection Round & Regression Safety Net

`S02` added status filters (`Todas`, `Pendientes`, `Hechas`), a live `"X de Y completadas"` counter, and contextual empty states—declaring `Dependencies / Blockers: S01` (verified via `bmc-log check-dependency S01`).

During **Phase 4: QA (Round 1)** on [`5f13164`](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/commit/5f13164), the Playwright runner in Docker uncovered **three** defects at once:
1. An **unintended real JavaScript crash**: `index.html` missed `id="progress-counter"`, causing `document.getElementById("progress-counter")` to return `null` and break initial rendering.
2. The progress counter summed `visibleTasks` instead of `allTasks`.
3. Contextual empty states rendered `"Sin tareas"` instead of the contracted messages in [S02-TESTPLAN.md](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/blob/main/.bmc-stuff/work/completed/S02-TESTPLAN.md).

In v2, rejecting 4 failing items would have tripped `max_ping_pong = 3` immediately. In **v3.0.0**, ping-pong counts **rejection rounds**:

```mermaid
stateDiagram-v2
    [*] --> P3_R1: "Dev marks S02-01 Implemented"
    P3_R1 --> P4_R1: "transition Build -> QA"
    P4_R1 --> P3_R2: "4 Failed cases -> 1 bmc-log reject (Round 1/3)"
    P3_R2: "Phase 3: awaiting_fix=1 (cannot bypass QA)"
    P3_R2 --> P4_R2: "Fix commit 974ead1 -> Implemented -> Auto-reset Failed + REG"
    P4_R2 --> P5: "8/8 Playwright OK (2.875s) -> QA_CERTIFIED"
```

After commit [`974ead1`](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/commit/974ead1) fixed all three issues, re-entering `Phase 4: QA` automatically reset `S02-TC01..03` and `S02-REG` to `Pending` with structured WAL events. In Round 2, all **8 Playwright tests** (the 5 existing `S01` tests + the 3 new `S02` tests in [e2e/test_filters_and_progress_e2e.py](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/blob/main/e2e/test_filters_and_progress_e2e.py)) passed in `2.875s` ([`d9c7ae8`](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/commit/d9c7ae8)), and the CBO signed off `S02` ([`7ce80a0`](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/commit/7ce80a0)).

---

## Act IV — Passive Real-Time Observability (`crew.db` WAL Stream)

Every state mutation in `bmc-log` writes an append-only row to `events` with canonical `agent_role`, `event_type`, and `entity_id`—allowing external dashboards or virtual office UIs to tail `.bmc-stuff/crew.db` in SQLite `mode=ro` without coupling to framework internals:

```mermaid
flowchart LR
    Agents["Crew Agents (PO / SA / Dev / QA / CBO)"] -->|"CLI Calls"| BMC["bmc-log (WAL Writer)"]
    BMC -->|"Atomic Writes"| DB[(".bmc-stuff/crew.db (SQLite WAL)")]
    DB -.->|"Read-Only Tail (mode=ro)"| UI["External Dashboard / Virtual Office"]

    classDef design fill:#ede9fe,stroke:#7c3aed,color:#2e1065,stroke-width:1.5px;
    classDef dev fill:#dcfce7,stroke:#16a34a,color:#14532d,stroke-width:1.5px;
    classDef done fill:#d1fae5,stroke:#059669,color:#064e3b,stroke-width:1.5px;
    classDef po fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e,stroke-width:1.5px;
    class Agents design;
    class BMC dev;
    class DB done;
    class UI po;
```

Real excerpt from `S02` (events `#33`–`#52` in [events-timeline.md](https://github.com/devmunoz/bmc-v3-example-ritmo-vital/blob/main/docs/events-timeline.md)):

| ID | Role | Event Type | Entity | Message |
|---:|---|---|---|---|
| `33` | `Dev` | `TASK_IMPLEMENTED` | `S02-01` | Task S02-01 -> Implemented |
| `34` | `SA` | `PHASE_TRANSITION` | `S02` | Build complete; ready for Playwright QA |
| `35`–`38` | `QA` | `QA_CASE_FAILED` / `REGRESSION_FAILED` | `S02-TC01..03`, `S02-REG` | Cases marked `Failed` in Round 1 |
| `39` | `QA` | `QA_REJECTED` | `S02` | QA rejected (1/3): Missing id=progress-counter breaks JS render... |
| `40`–`42` | `SA` / `Dev` | `TASK_REOPENED` → `TASK_IMPLEMENTED` | `S02-01` | Reopened and fixed (`974ead1`) |
| `43`–`46` | `QA` | `QA_CASE_PENDING` / `REGRESSION_PENDING` | `S02-TC01..03`, `S02-REG` | Auto-reset to `Pending` on Phase 4 re-entry |
| `48`–`51` | `QA` | `QA_CASE_PASSED` / `REGRESSION_PASSED` | `S02-TC01..03`, `S02-REG` | Round 2 `8/8` Playwright pass |
| `52` | `QA` | `QA_CERTIFIED` | `S02` | Round 2 passed: all 8 Playwright E2E and regression tests green |

Inspect the snapshot yourself in read-only mode:

```bash
git clone https://github.com/devmunoz/bmc-v3-example-ritmo-vital.git
cd bmc-v3-example-ritmo-vital

# Boot the app on http://localhost:8000
docker compose up -d --build app

# Run the isolated black-box Playwright suite (8/8 tests)
docker compose --profile e2e run --rm e2e

# Query the read-only SQLite snapshot
python3 -c "import sqlite3; c=sqlite3.connect('file:docs/crew-snapshot.db?mode=ro', uri=True); print('\n'.join(str(r) for r in c.execute('SELECT id, slice_id, agent_role, event_type, entity_id FROM events ORDER BY id'))); c.close()"
```
