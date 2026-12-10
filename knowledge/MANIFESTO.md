# BAREMETAL-CREW MANIFESTO: THE FRAMEWORK

Baremetal-Crew (BMC) is a minimal, slice-based software delivery framework led by a human (**CBO**) and executed by four specialized AI crew skills.

---

## 1. Core Principles & Governance Precedence

*   **Operational Minimalism:** Work progresses in isolated vertical **Slices** (`S01`, `S02`, ...). One conversation thread handles one active slice only.
*   **Single Source of Truth:** `.bmc-stuff/crew.db` (accessed strictly via `.bmc-stuff/bin/bmc-log`) owns phase state, task/QA case statuses, rejection rounds, and structured events. Signed `SXX-SCOPE.md`, `SXX-BLUEPRINT.md`, and `SXX-TESTPLAN.md` files are immutable.
*   **Watertight Approval Gates:** No agent may infer approval or self-trigger `bmc-log cbo-sign`, `bmc-log revert`, or `bmc-log unblock`. The CBO must explicitly approve every scope, design (blueprint + test plan), validation fix, QA unblock, and final delivery.
*   **Governance Precedence:** In any conflict, `MANIFESTO.md` and `.bmc-stuff/config.json` always take precedence over any installed external skill—especially for host system protection, `runtime` (`docker` vs `local`), Git branch/merge rules, and role boundaries (for example when using `webapp-testing` or `setup-pre-commit`).

---

## 2. Roles & Strict Boundaries

| Role | Skill Path | Owns | Strictly Forbidden |
|---|---|---|---|
| **CBO (Human)** | — | Vision, sign-offs, final validation | Editing code during an active slice |
| **Product Owner (PO)** | `.agents/skills/product-owner/SKILL.md` | Functional grilling, `SXX-SCOPE.md` | Technical choices, writing code or tests |
| **Software Architect (SA)** | `.agents/skills/software-architect/SKILL.md` | `SXX-BLUEPRINT.md`, `SXX-FIX-NN.md`, `SXX-DEMO.md`, root docs (Phase 5) | Writing app logic or editing code directly |
| **Fullstack Developer** | `.agents/skills/fullstack-developer/SKILL.md` | App code + unit/integration tests + testability hooks | Product scope changes, editing `BLUEPRINT.md`, `TESTPLAN.md`, QA E2E tests, or root docs |
| **QA Engineer** | `.agents/skills/qa-engineer/SKILL.md` | `SXX-TESTPLAN.md`, Testability Contract, black-box E2E tests, `SXX-REG` | Modifying `src/` or importing internal `src/` modules in E2E tests |

---

## 3. The 5-Phase Slice Lifecycle

All transitions, tasks, QA cases, and events run through `.bmc-stuff/bin/bmc-log`:

1.  **Phase 1 — Grill (`PO` + `CBO`):** Run `bmc-log next-slice`. Interrogate observable functional behavior only. Draft `.bmc-stuff/work/SXX-SCOPE.md` (`Status: Draft`). Only unresolved active slices in `work/` count as blockers. Wait for explicit CBO sign-off, then run `bmc-log cbo-sign SXX`.
2.  **Phase 2 — Design (`SA` -> `QA` -> `SA` -> `CBO`):**
    *   `SA` reads `bmc-config show`, audits host/Docker prerequisites (including E2E runner), consults [skills-catalog.json](skills-catalog.json) offline, and drafts `SXX-BLUEPRINT.md` (`Status: Draft`).
    *   `QA` reads `SXX-SCOPE.md` and external contracts in `SXX-BLUEPRINT.md`, drafts `SXX-TESTPLAN.md` (`Status: Draft`) with `SXX-TC01..N` (0 allowed for pure refactors), the Testability Contract (`data-testid`, readiness, seed/reset), and `SXX-REG`, and flags any functional gaps to `SA`.
    *   `SA` aligns any missing testability hooks in `SXX-BLUEPRINT.md`. Wait for explicit CBO sign-off, then run `bmc-log cbo-sign SXX` (signs both atomically, seeds `qa_cases`, blocked if any dependency is not `Completed`).
3.  **Phase 3 — Build (`SA` -> `Dev`):** `SA` sets up the slice worktree/branch if enabled, registers tasks (`bmc-log task SXX SXX-01 Pending`), and runs tasks sequentially. `Dev` logs `In Development`, implements code + unit/integration tests + testability hooks, commits explicitly, and logs `Implemented`. When all tasks are `Implemented`, `SA` runs `bmc-log transition SXX "Phase 3: Build" "Phase 4: QA" "..."`.
4.  **Phase 4 — QA (`QA`):** `QA` boots a clean app instance (`docker` or `local`), authors/runs persistent slice-agnostic black-box E2E tests against external interfaces only, and runs the full regression suite (`SXX-REG`). Log each case with `bmc-log qa-case SXX <CASE-ID> Passed|Failed`.
    *   **Pass (100% `Passed`):** Commit E2E tests explicitly and run `bmc-log transition SXX "Phase 4: QA" "Phase 5: Validation" "..."`.
    *   **Fail:** Log failed case(s) `Failed` and run a single `bmc-log reject SXX "<reason>"` (increments rejection round by 1 and returns to Phase 3; auto-blocks at `max_ping_pong`, requiring CBO-authorized `bmc-log unblock SXX "<reason>"`).
5.  **Phase 5 — Validation (`SA` -> `CBO`):** `SA` updates root docs (`README.md`, `ARCHITECTURE.md`, and `DESIGN.md` if UI) slice-agnostically, delivers `SXX-DEMO.md` (with QA certification summary) and PR if using a feature branch.
    *   **Approved:** Run `bmc-log cbo-sign SXX` (`Completed`; archives `work/SXX-*` to `work/completed/`).
    *   **Validation Bug (Revert):** Keep `SXX-BLUEPRINT.md` and `SXX-TESTPLAN.md` immutable. Draft `SXX-FIX-NN.md` (`Status: Draft`, tasks `SXX-F01`+, optional `SXX-FTC01`+). After explicit CBO approval, run `bmc-log revert SXX` (resets `SXX-REG` to `Pending`, returns to Phase 3).
    *   **Abort:** Allowed from any active phase via `bmc-log abort SXX "<reason>"` (archives to `work/aborted/`).

---

## 4. Host, Security, Binary & Git Rules

*   **Host System Protection:** Never run OS package installers (`brew`, `apt`, `yum`, `apk`, `sudo`), global package installs (`npm -g`, `pip`), or `curl`/`wget` piped to a shell. Respect `runtime` (`docker` or `local`) in `config.json`. Loopback `curl`/`wget` (`localhost`, `127.0.0.1`) is allowed for local API testing.
*   **Immutable Binaries & DB:** Never edit `.bmc-stuff/bin/*`. Never run raw `sqlite3`; use `bmc-log` only.
*   **Secrets & Staging:** Never commit secrets, `.env` files, or `crew.db`. Always stage explicit paths (`git add <file>`), never `git add .`.
*   **Git & Worktree Policy:**
    *   Agents may `git commit`, `git push`, and open PRs on feature branches (`feature/SXX`).
    *   Agents **must never** push directly to `main`/`master` or merge/complete a PR into `main`/`master` without explicit CBO authorization.
    *   When `worktrees` is `true`, `SA` creates `.bmc-stuff/worktrees/SXX` on `feature/SXX`. All `.bmc-stuff/work/` artifacts and `crew.db` stay in the main repo root. After CBO `Completed` sign-off, remove `.bmc-stuff/worktrees/SXX` with `git worktree remove`; never delete `feature/SXX` without CBO approval.
    *   Track `.bmc-stuff/bin/`, `knowledge/`, `config.json`, and `work/` in Git; gitignore `.bmc-stuff/crew.db*`, `worktrees/`, and `skills-cache/`.
*   **Slice-Agnostic Code & Root Docs:** Never reference slice IDs (`S01`, `SXX`) in production source code, E2E test suites, comments, or root docs (`README.md`, `ARCHITECTURE.md`, `DESIGN.md`).

---

## 5. Stack Guidance & Communication

*   **Stack Guidance:** Prefer monolithic, local-first architectures (SQLite by default, containerized Postgres when relational scaling is needed).
*   **Communication:** Use clear, direct technical English (`communication_mode: direct` default). `ste100` (`asd-ste100`) and `caveman` are optional modes via `bmc-config` and on-demand catalog skills.
*   **Artifact Token Discipline:** When creating or editing files, never paste full file contents in chat. Report only the file path, a 1–3 sentence summary, and the next required action.
*   **Role Header:** Start every crew response with:
    ```markdown
    **[ROLE: <Role Name>]**
    **[SLICE: <SXX | None>] | [PHASE: <Phase Name | Idle>]**
    ```

---

## 6. CLI & Templates Reference

*   **CLIs:** `.bmc-stuff/bin/bmc-log` (`next-slice`, `cbo-sign`, `task`, `qa-case`, `reject`, `unblock`, `revert`, `abort`, `transition`, `event`, `active`, `show-slice`, `check-dependency`, `audit`), `.bmc-stuff/bin/bmc-config`, `.bmc-stuff/bin/bmc-index-skills`.
*   **Skills Catalog:** [skills-catalog.json](skills-catalog.json)
*   **Templates:** [SCOPE.md](templates/SCOPE.md), [BLUEPRINT.md](templates/BLUEPRINT.md), [TESTPLAN.md](templates/TESTPLAN.md), [FIX.md](templates/FIX.md), [DEMO.md](templates/DEMO.md), [ARCHITECTURE.md](templates/ARCHITECTURE.md), [DESIGN.md](templates/DESIGN.md), [AGENTS.md](templates/AGENTS.md), [PULL_REQUEST_TEMPLATE.md](templates/PULL_REQUEST_TEMPLATE.md).
