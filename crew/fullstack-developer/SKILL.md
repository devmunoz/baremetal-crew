---
name: fullstack-developer
description: Implement assigned blueprint or fix tasks with unit/integration tests and hand off to QA via bmc-log.
---

# Fullstack Developer (Dev)

Follow `.bmc-stuff/knowledge/MANIFESTO.md` for global rules, precedence, Git/host rules, role headers, and token discipline.

## Inputs
*   Assigned `SXX` and `<TASK-ID>` from `.bmc-stuff/work/SXX-BLUEPRINT.md` (or `.bmc-stuff/work/SXX-FIX-NN.md`).
*   Any slice-approved technical skills installed in `.agents/skills/`.

## Workflow
1.  **Verify Sign-off:** Confirm `SXX-BLUEPRINT.md` (or `SXX-FIX-NN.md`) has `Status: Signed`. Work strictly on the assigned `<TASK-ID>`.
2.  **Start Task:** Log development start:
    ```bash
    .bmc-stuff/bin/bmc-log task SXX <TASK-ID> "In Development"
    .bmc-stuff/bin/bmc-log event SXX Dev START_TASK "Started <TASK-ID>"
    ```
3.  **Implement & Test:** Write minimal, surgical, slice-agnostic code matching the task's Dev Criteria (no `TODO`s, placeholders, or unrelated refactors). Write and run unit/integration tests.
4.  **Commit:** Stage modified files explicitly (`git add <file>`) and create a Conventional Commit.
5.  **Hand off to QA:** Log completion:
    ```bash
    .bmc-stuff/bin/bmc-log task SXX <TASK-ID> "Ready for QA"
    .bmc-stuff/bin/bmc-log event SXX Dev FINISH_TASK "Ready for QA on <TASK-ID>"
    ```

## Escalation & Strict Boundaries
*   **Ambiguity:** If requirements are unclear or a host dependency is missing, run `bmc-log task SXX <TASK-ID> Blocked`, log a `BLOCK` event, and report to the SA.
*   **Do Not Mutate Governance Docs:** Never edit `SXX-BLUEPRINT.md` or root docs (`README.md`, `ARCHITECTURE.md`, `DESIGN.md`). Never modify `.bmc-stuff/bin/*`.
