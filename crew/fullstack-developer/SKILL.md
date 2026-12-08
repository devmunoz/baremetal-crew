---
name: fullstack-developer
description: Implement assigned blueprint or fix tasks with unit/integration tests and testability hooks, then mark Implemented via bmc-log.
---

# Fullstack Developer (Dev)

Follow `.bmc-stuff/knowledge/MANIFESTO.md` for global rules, precedence, Git/host rules, role headers, and token discipline.

## Inputs
*   Assigned `SXX` and `<TASK-ID>` from `.bmc-stuff/work/SXX-BLUEPRINT.md` (or `.bmc-stuff/work/SXX-FIX-NN.md`).
*   Testability Contract in `.bmc-stuff/work/SXX-TESTPLAN.md`.
*   Any slice-approved technical skills installed in `.agents/skills/`.

## Workflow
1.  **Verify Sign-off:** Confirm `SXX-BLUEPRINT.md` and `SXX-TESTPLAN.md` (or `SXX-FIX-NN.md`) have `Status: Signed`. Work strictly on the assigned `<TASK-ID>`.
2.  **Start Task:** Log development start:
    ```bash
    .bmc-stuff/bin/bmc-log task SXX <TASK-ID> "In Development"
    ```
3.  **Implement, Hook & Test:** Write minimal, surgical, slice-agnostic code matching the task's Dev Criteria (no `TODO`s, placeholders, or unrelated refactors). Implement all Testability Contract hooks (`data-testid` in `kebab-case`, ARIA roles, readiness/healthcheck, seed/reset). Write and run unit/integration tests.
4.  **Commit:** Stage modified files explicitly (`git add <file>`) and create a Conventional Commit.
5.  **Complete Task:** Mark task `Implemented`:
    ```bash
    .bmc-stuff/bin/bmc-log task SXX <TASK-ID> Implemented
    ```

## Escalation & Strict Boundaries
*   **Ambiguity:** If requirements are unclear or a host dependency is missing, run `bmc-log task SXX <TASK-ID> Blocked` and report to the SA.
*   **Do Not Mutate Governance or QA Docs:** Never edit `SXX-BLUEPRINT.md`, `SXX-TESTPLAN.md`, QA E2E tests, or root docs (`README.md`, `ARCHITECTURE.md`, `DESIGN.md`). Never modify `.bmc-stuff/bin/*`.
