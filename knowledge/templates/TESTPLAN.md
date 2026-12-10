# [SLICE-ID] TEST PLAN: [Slice Name]

## 1. Meta-information
- **Slice ID:** [SXX]
- **Status:** Draft
- **Target Surface:** [Web UI | HTTP API | CLI | Worker | Mixed]
- **E2E Runner & Command:** `[e.g., npx playwright test | pytest tests/e2e]`
- **Dependencies / Blockers:** None

## 2. Scope Coverage Audit
- [ ] Every functional flow and exclusion in `[SXX]-SCOPE.md` maps to one or more E2E cases below (or is a pure refactor verified by `[SXX]-REG`).
- [ ] External interfaces in `[SXX]-BLUEPRINT.md` are testable black-box without importing `src/`.

## 3. Testability Contract (Dev Must Implement)
- **Stable Selectors (UI):** Use semantic ARIA `role`/`label` and `data-testid` in `kebab-case` (e.g., `data-testid="submit-order-btn"`) on interactive elements, forms, lists, and status messages.
- **Readiness / Healthcheck:** Deterministic startup signal (e.g., `GET /health` -> `200 OK` or CLI exit readiness; no blind `sleep`).
- **Test State Isolation:** Clean seed/reset mechanism using isolated test DB/temp directory.
- **External Boundary Fakes:** Stub only third-party boundaries outside the host; never use internal mocks in E2E tests.

## 4. E2E Test Cases
> Note: Pure refactoring or migration slices with no new user-facing behavior may define 0 cases here and rely on `[SXX]-REG`.

### Case ID: [SXX]-TC01 - [Short Flow Title]
- **Scope Flow:** Flow 1
- **Preconditions:** Clean app boot and deterministic seed state.
- **Black-Box Steps:**
  1. [User/client action on external surface]
  2. [Next action]
- **Expected Observable Result:** [Visible UI state, HTTP status/payload, CLI output, and persistence on reload]

## 5. Regression Gate ([SXX]-REG)
- **Case ID:** `[SXX]-REG`
- **Requirement:** Execute the full persistent E2E suite across all prior slices on a clean build and confirm 100% pass rate.
