# [SLICE-ID] BLUEPRINT AND BACKLOG: [Slice Name]

## 1. Slice Architecture
- **Status:** Draft
- **Dependencies / Blockers:** None
- **Recommended Skills:** None
- **Testability & E2E Infra:**
  - Runner & clean boot command matching `runtime` (`docker` or `local`), readiness/healthcheck endpoint, and test state seed/reset hooks aligned with `[SXX]-TESTPLAN.md`.
- **Directory Structure:**
  - Directories/files created or modified in this slice.
- **Database / Data Model:**
  ```sql
  -- Schema changes if applicable
  ```
- **Interfaces / Endpoints:**
  - `[METHOD] /route/endpoint` -> Input / Output + status codes (or CLI/module interface).

## 2. Atomic Task Backlog
> Note: Task statuses and QA cases are tracked exclusively in `.bmc-stuff/crew.db` via `bmc-log`. This document stays immutable once signed.

### Task ID: [SXX-01] - [Module]
- **Description:** Exact scope of the task.
- **Expected Input:** Starting code, mocks, or data.
- **Expected Outcome:** Target state upon completion.
- **Dev Criteria (Code + Unit/Integration Tests + Testability Hooks):**
  - [ ] Implementation in `path/to/file`.
  - [ ] Testability hooks (`data-testid`, readiness, seed/reset) per `[SXX]-TESTPLAN.md`.
  - [ ] Unit/integration tests in `tests/test_file`.
