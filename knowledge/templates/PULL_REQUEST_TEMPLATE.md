<!-- Baremetal-Crew (BMC) Pull Request Template -->
# Pull Request: [Feature Title]

## 1. Summary
- **Slice Reference:** `[SXX]`
- **Target Branch:** `main` (or `master`)
- **Source Branch:** `feature/[SXX]`

## 2. Key Deliverables & Changes
- Deliverable 1: Description of change
- Deliverable 2: Description of change

## 3. Verification & Validation
<!--
Format based on `pr_demo_mode` in `.bmc-stuff/config.json`:
- embed: include the manual checklist from `.bmc-stuff/work/[SLICE-ID]-DEMO.md`
- reference: link `.bmc-stuff/work/[SLICE-ID]-DEMO.md` + test summary
- minimal: keep only automated test status
-->

### Automated Test Status
- Unit, integration, and E2E tests pass (100%).

### Manual Verification Checklist (CBO)
- [ ] **Step 1 (Startup):** Clean build and start succeed.
- [ ] **Step 2 (Execution):** Primary flow runs without errors.
- [ ] **Step 3 (Cleanup):** Local environment stopped cleanly.

## 4. Governance Checklist
- [ ] All Dev tasks in `bmc-log show-slice [SLICE-ID]` are `Implemented`.
- [ ] `[SLICE-ID]-TESTPLAN.md` is signed and all QA cases (`[SLICE-ID]-TC*` + `[SLICE-ID]-REG`) are `Passed`.
- [ ] Root docs (`README.md`, `ARCHITECTURE.md`, optional `DESIGN.md`) are updated and slice-agnostic.
- [ ] No secrets, `.env` files, or `crew.db` committed.
