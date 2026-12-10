# DEMO: Delivery Validation - Slice [SLICE-ID]

> [!IMPORTANT]
> **Runtime Mode:** `[docker | local]` (match `.bmc-stuff/bin/bmc-config get runtime`).
> **Worktree Note:** If developed in a git worktree, run commands from `.bmc-stuff/worktrees/[SLICE-ID]` (or branch `feature/[SLICE-ID]`).

## 1. QA Certification Summary
- **Test Plan:** `.bmc-stuff/work/[SLICE-ID]-TESTPLAN.md`
- **E2E & Regression Command:** `[e.g., npx playwright test | pytest tests/e2e]`
- **Result:** All slice cases (`[SLICE-ID]-TC*`) and full regression (`[SLICE-ID]-REG`) passed (100%).

## 2. Environment Preparation & Fresh Build
If `runtime` is `docker`:
```bash
docker compose down
docker compose build --no-cache
docker compose up -d
```

If `runtime` is `local`:
```bash
# Run clean local install/build and start command
```

## 3. Mounts, Ports & Test Conditions
- **Service URL / Entrypoint:** `[http://localhost:PORT or CLI entrypoint]`
- **Test Credentials / Seed Data:** `[test user or initial state, if applicable]`

## 4. Step-by-Step Human Validation Checklist (CBO)
- [ ] **Step 1 (Startup & Health):** Start the application and confirm healthy status.
- [ ] **Step 2 (Product & UX Check):** Validate user experience, layout, and business fit.
- [ ] **Step 3 (Cleanup):** Stop local services (`docker compose down` or stop local process).
