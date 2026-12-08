# AGENTS.md

Instructions for AI coding agents working in this repository.

## Setup & Build
*   **Requirements:** [e.g. Python 3.11+, Node.js v20, Docker]
*   **Install:** `[e.g. npm install]`
*   **Run:** `[e.g. npm run dev]`

## Testing
*   **Unit/Integration Tests (Dev):** `[e.g. pytest tests/unit / npm test]`
*   **E2E & Regression Suite (QA):** `[e.g. npx playwright test / pytest tests/e2e]` (black-box against running app; use `data-testid` / ARIA roles)

## Coding Conventions
*   **Style:** [Specify conventions]
*   **Docs:** Keep `README.md`, `ARCHITECTURE.md`, and `DESIGN.md` (if UI) aligned with validated code.

## Baremetal-Crew (BMC) Integration
*   This project uses the Baremetal-Crew framework.
*   Refer to `.bmc-stuff/knowledge/MANIFESTO.md` when executing crew roles or logging slices.
*   Check active slices with `.bmc-stuff/bin/bmc-log active`.
