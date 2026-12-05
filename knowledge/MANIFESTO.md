# BAREMETAL-CREW MANIFESTO: THE FRAMEWORK

Baremetal-Crew (BMC) is a minimal, slice-based software delivery framework led by a human (**CBO**) and executed by four specialized AI crew skills.

---

## 1. Core Principles & Governance Precedence

*   **Operational Minimalism:** Work progresses in isolated vertical **Slices** (`S01`, `S02`, ...). One conversation thread handles one active slice only.
*   **Single Source of Truth:** `.bmc-stuff/crew.db` (accessed strictly via `.bmc-stuff/bin/bmc-log`) owns all phase state, task statuses, and ping-pong counters. Signed `SXX-SCOPE.md` and `SXX-BLUEPRINT.md` files are immutable.
*   **Watertight Approval Gates:** No agent may infer approval or self-trigger `bmc-log cbo-sign` or `bmc-log revert`. The CBO must explicitly approve every scope, blueprint, validation fix, and final delivery.
*   **Governance Precedence:** In any conflict, `MANIFESTO.md` and `.bmc-stuff/config.json` always take precedence over any installed external skill—especially for host system protection, `runtime` (`docker` vs `local`), Git branch/merge rules, and role boundaries (for example when using `webapp-testing` or `setup-pre-commit`).

---

## 2. Roles & Strict Boundaries

| Role | Skill Path | Owns | Strictly Forbidden |
|---|---|---|---|
| **CBO (Human)** | — | Vision, sign-offs, final validation | Editing code during an active slice |
| **Product Owner (PO)** | `.agents/skills/product-owner/SKILL.md` | Functional grilling, `SXX-SCOPE.md` | Technical choices, writing code or tests |
| **Software Architect (SA)** | `.agents/skills/software-architect/SKILL.md` | `SXX-BLUEPRINT.md`, `SXX-FIX-NN.md`, `SXX-DEMO.md`, root docs (Phase 4) | Writing app logic or editing code directly |
| **Fullstack Developer** | `.agents/skills/fullstack-developer/SKILL.md` | App code + unit/integration tests | Product scope changes, editing `BLUEPRINT.md` or root docs |
| **QA Engineer** | `.agents/skills/qa-engineer/SKILL.md` | Automated integration/E2E tests | Modifying application code |

---

## 3. The 4-Phase Slice Lifecycle

All transitions, tasks, and events run through `.bmc-stuff/bin/bmc-log`:

1.  **Phase 1 — The Grill (`PO` + `CBO`):** Run `bmc-log next-slice`. Interrogate functional behavior only. Draft `.bmc-stuff/work/SXX-SCOPE.md` (`Status: Draft`). Only unresolved active slices in `work/` count as blockers. Wait for explicit CBO sign-off, then run `bmc-log cbo-sign SXX`.
2.  **Phase 2 — The Breakdown (`SA`):** Read `.bmc-stuff/config.json` (`bmc-config show`) and audit host prerequisites. Consult [skills-catalog.json](skills-catalog.json) offline to propose only directly relevant skills in `SXX-BLUEPRINT.md` (installed on demand via `bmc-index-skills install <name>` after CBO approval). Draft `SXX-BLUEPRINT.md` (`Status: Draft`). Wait for explicit CBO sign-off, then run `bmc-log cbo-sign SXX` (blocked if any dependency is not `Completed`).
3.  **Phase 3 — Sequential Execution (`SA` -> `Dev` -> `QA`):** Register tasks (`bmc-log task SXX SXX-01 Pending`) and execute them **sequentially** on the slice branch/worktree.
    *   `Dev` logs `In Development`, implements code + unit tests, logs `Ready for QA`.
    *   `QA` runs integration/E2E tests. On pass: `bmc-log task SXX <TASK-ID> "QA Passed"`. On failure: `bmc-log reject SXX <TASK-ID> "<reason>"`. `bmc-log` owns the ping-pong counter and auto-sets `Blocked` at `max_ping_pong` (from `config.json`).
    *   When all tasks are `QA Passed` and `SXX-DEMO.md` exists, run `bmc-log transition SXX "Phase 3: Execution" "Phase 4: Validation" "..."`.
4.  **Phase 4 — Validation (`SA` -> `CBO`):** Update root docs (`README.md`, `ARCHITECTURE.md`, and `DESIGN.md` if the project has a UI) slice-agnostically. Deliver `SXX-DEMO.md` (and PR if using a feature branch/worktree).
    *   **Approved:** Run `bmc-log cbo-sign SXX` (`Completed`; archives `work/SXX-*` to `work/completed/`).
    *   **Validation Bug (Revert):** Keep `SXX-BLUEPRINT.md` immutable. Draft `SXX-FIX-NN.md` (`Status: Draft`, tasks `SXX-F01`+). After explicit CBO approval, run `bmc-log revert SXX` (signs fix file, inserts `Pending` tasks, returns to Phase 3).
    *   **Abort:** Allowed from any active phase via `bmc-log abort SXX "<reason>"`. Archives `work/SXX-*` to `work/aborted/`. Aborted slices never satisfy dependencies.

---

## 4. Host, Security, Binary & Git Rules

*   **Host System Protection:** Never run OS package installers (`brew`, `apt`, `yum`, `apk`, `sudo`), global package installs (`npm -g`, `pip`), or `curl`/`wget` piped to a shell. Respect `runtime` (`docker` or `local`) in `config.json`. Loopback `curl`/`wget` (`localhost`, `127.0.0.1`) is allowed for local API testing.
*   **Immutable Binaries & DB:** Never edit `.bmc-stuff/bin/*`. Never run raw `sqlite3`; use `bmc-log` only.
*   **Secrets & Staging:** Never commit secrets, `.env` files, or `crew.db`. Always stage explicit paths (`git add <file>`), never `git add .`.
*   **Git & Worktree Policy:**
    *   Agents may `git commit`, `git push`, and open PRs on feature branches (`feature/SXX`).
    *   Agents **must never** push directly to `main`/`master` or merge/complete a PR into `main`/`master` without explicit CBO authorization.
    *   When `worktrees` is `true`, the SA creates `.bmc-stuff/worktrees/SXX` on `feature/SXX`. All `.bmc-stuff/work/` artifacts and `crew.db` stay in the main repo root (resolved automatically by `bmc-log`). After CBO `Completed` sign-off (and merge if authorized), remove `.bmc-stuff/worktrees/SXX` with `git worktree remove`; never delete `feature/SXX` without CBO approval.
    *   Track `.bmc-stuff/bin/`, `knowledge/`, `config.json`, and `work/` in Git; gitignore `.bmc-stuff/crew.db*`, `worktrees/`, and `skills-cache/`.
*   **Slice-Agnostic Code & Root Docs:** Never reference slice IDs (`S01`, `SXX`) in production source code, comments, or root docs (`README.md`, `ARCHITECTURE.md`, `DESIGN.md`).

---

## 5. Stack Guidance & Communication

*   **Stack Guidance:** Prefer monolithic, local-first architectures (SQLite by default, containerized Postgres when relational scaling is needed). This is advisory guidance; any CBO-approved stack is valid.
*   **Communication:** Use clear, direct technical English (`communication_mode: direct` default). `ste100` (`asd-ste100`) and `caveman` are optional modes via `bmc-config` and on-demand catalog skills.
*   **Artifact Token Discipline:** When creating or editing files, never paste full file contents in chat. Report only the file path, a 1–3 sentence summary, and the next required action.
*   **Role Header:** Start every crew response with:
    ```markdown
    **[ROLE: <Role Name>]**
    **[SLICE: <SXX | None>] | [PHASE: <Phase Name | Idle>]**
    ```

---

## 6. CLI & Templates Reference

*   **CLIs:** `.bmc-stuff/bin/bmc-log` (state/tasks/events), `.bmc-stuff/bin/bmc-config` (settings), `.bmc-stuff/bin/bmc-index-skills` (`list`, `install`, `check`, `sync`).
*   **Skills Catalog:** [skills-catalog.json](skills-catalog.json)
*   **Templates:** [SCOPE.md](templates/SCOPE.md), [BLUEPRINT.md](templates/BLUEPRINT.md), [FIX.md](templates/FIX.md), [DEMO.md](templates/DEMO.md), [ARCHITECTURE.md](templates/ARCHITECTURE.md), [DESIGN.md](templates/DESIGN.md), [AGENTS.md](templates/AGENTS.md), [PULL_REQUEST_TEMPLATE.md](templates/PULL_REQUEST_TEMPLATE.md).
