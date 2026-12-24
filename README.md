# Baremetal-Crew (BMC)

A minimal, slice-based human/agent software delivery framework for local, monolithic projects.

---

## Overview

Baremetal-Crew enforces a linear, gated workflow between a human (**CBO**, Chief Baremetal Officer) and four specialized AI crew skills:

1. **Product Owner (`product-owner`):** Interrogates the CBO to freeze observable functional scope (`SXX-SCOPE.md`).
2. **Software Architect (`software-architect`):** Breaks down signed scope into an immutable blueprint (`SXX-BLUEPRINT.md`), coordinates Phase 2 test-plan alignment, orchestrates Phase 3 Build, and delivers Phase 5 Validation (`SXX-DEMO.md`).
3. **Fullstack Developer (`fullstack-developer`):** Implements one task at a time with unit/integration tests and testability hooks (`data-testid`, readiness, seed/reset), marking each task `Implemented`.
4. **QA Engineer (`qa-engineer`):** Owns `SXX-TESTPLAN.md` in Phase 2 and executes black-box E2E + regression verification (`SXX-REG`) against the assembled slice in Phase 4.

For full governance, role boundaries, and precedence rules, see [knowledge/MANIFESTO.md](knowledge/MANIFESTO.md).

### Slice Execution Lifecycle

```mermaid
sequenceDiagram
    autonumber
    actor CBO as CBO (Human)
    participant PO as Product Owner
    participant SA as Software Architect
    participant Dev as Fullstack Dev
    participant QA as QA Engineer

    Note over CBO,PO: Phase 1 - The Grill
    CBO->>PO: Feature request
    PO->>CBO: SXX-SCOPE.md (Draft)
    CBO->>PO: Approve (bmc-log cbo-sign SXX)

    Note over PO,SA: Phase 2 - Design
    PO->>SA: Signed scope handoff
    SA->>QA: SXX-BLUEPRINT.md (Draft)
    QA->>SA: SXX-TESTPLAN.md (Draft + Testability Contract)
    SA->>CBO: SXX-BLUEPRINT.md + SXX-TESTPLAN.md + Recommended Skills
    CBO->>SA: Approve both (bmc-log cbo-sign SXX)

    Note over SA,Dev: Phase 3 - Build
    loop Each Task (SXX-01..N)
        SA->>Dev: Assign task
        Dev-->>SA: Implemented (code + unit tests + testability hooks)
    end
    SA->>QA: Transition Phase 3: Build -> Phase 4: QA

    Note over QA,Dev: Phase 4 - QA (Black-Box E2E + Regression)
    QA->>QA: Boot clean app, run SXX-TC* + SXX-REG
    alt 100% Passed
        QA->>SA: Transition Phase 4: QA -> Phase 5: Validation
    else Failure Found
        QA->>Dev: bmc-log reject SXX (1 round -> Phase 3: Build, blocks at max_ping_pong)
    end

    Note over CBO,SA: Phase 5 - Validation
    SA->>SA: Update root docs (slice-agnostic)
    SA->>CBO: SXX-DEMO.md (+ PR if feature branch)
    alt CBO Green Light
        CBO->>SA: bmc-log cbo-sign SXX (Completed -> work/completed/)
    else Validation Bug
        SA->>CBO: SXX-FIX-01.md (Draft: SXX-F01 + optional SXX-FTC01)
        CBO->>SA: Approve (bmc-log revert SXX -> Phase 3: Build)
    end
```

> **See v3 in Action:** Read the baseline case study in [docs/walkthroughs/walkthrough-v3.md](docs/walkthroughs/walkthrough-v3.md) (backed by [devmunoz/bmc-v3-example-ritmo-vital](https://github.com/devmunoz/bmc-v3-example-ritmo-vital)), or the 100% local-model run (`qwen4-35b-a3b-ud-iq4_xs`, `$0.00`, `S01` + `S02`) in [docs/walkthroughs/walkthrough-v3-local-model.md](docs/walkthroughs/walkthrough-v3-local-model.md).

---

## Installation & Setup

### Option 1: Local Clone
```bash
./install.sh /path/to/target/project -y
```

### Option 2: Standalone Remote Install
```bash
curl -L "https://raw.githubusercontent.com/devmunoz/baremetal-crew/master/install.sh" | bash -s -- /path/to/target/project -y
```

### Installer Flags

| Flag | Short | Description |
| :--- | :--- | :--- |
| `--help` | `-h` | Show help message and exit. |
| `--yes` | `-y` | Non-interactive mode (skips all confirmation prompts). |
| `--runtime <docker\|local>` | — | Set target runtime environment (default: `docker`). |
| `--worktrees` / `--no-worktrees` | — | Enable or disable `.bmc-stuff/worktrees/SXX` isolation (default: `false`). |
| `--max-ping-pong <N>` | — | Set max QA rejections before auto-blocking a task (default: `3`). |
| `--communication <direct\|ste100\|caveman>` | — | Set communication mode (default: `direct`). |
| `--pr-demo-mode <embed\|reference\|minimal>` | — | Set DEMO placement in Pull Requests (default: `embed`). |
| `--clean-v1-cache` | — | Remove legacy `.bmc-stuff/skills-cache/` automatically during a v1.x→v2 migration. |
| `--adopt-skills` | — | Re-install matching unmanaged v1 skills into v2 SHA-pinned management during migration. |
| `--index-skills` *(deprecated)* | `-i` | Prints a v2 deprecation note (bulk cloning removed; use `bmc-index-skills install`). |

---

## CLI Utilities (`.bmc-stuff/bin/`)

### 1. State Machine & Database (`.bmc-stuff/bin/bmc-log`)
* `next-slice`: Calculate the next unused `SXX` ID across `work/`, `work/completed/`, `work/aborted/`, and `crew.db`.
* `cbo-sign <SXX> [details]`: Sign `SCOPE.md` (Phase 1→2), `BLUEPRINT.md` + `TESTPLAN.md` atomically (Phase 2→3, checks dependencies & seeds `qa_cases`), or `DEMO.md` (Phase 5→`Completed`).
* `revert <SXX> [details]`: Reopen Phase 3 from Phase 5 using a `Draft` `SXX-FIX-NN.md` containing `SXX-F<N>` tasks (and optional `SXX-FTC<N>` cases), resetting `SXX-REG` to `Pending`.
* `abort <SXX> <reason>`: Abort an active slice from any phase and archive artifacts to `work/aborted/`.
* `transition <SXX> <from> <to> <details>`: Enforce validated phase transitions (`Build→QA` requires all tasks `Implemented`; `QA→Validation` requires all `SXX-TC*`, `SXX-FTC*`, and `SXX-REG` `Passed`).
* `task <SXX> <TASK-ID> <status> [--role <role>]`: Record Dev task progress (`Pending`, `In Development`, `Implemented`, `Pending Correction`, `Blocked`).
* `qa-case <SXX> <CASE-ID> <Pending|Passed|Failed>`: Record Phase 4 QA case or regression (`SXX-REG`) results.
* `reject <SXX> <reason>`: Increment slice QA rejection round, return to `Phase 3: Build`, and auto-block at `max_ping_pong`.
* `unblock <SXX> <reason>`: CBO-authorized escape hatch to reset a QA-blocked slice and return to `Phase 3: Build`.
* `event <SXX> <role> <type> <message> [--entity <id>]`: Log a structured audit event (`PO`, `SA`, `Dev`, `QA`, `CBO`).
* `active` / `status [SXX]` / `show-slice <SXX>` / `check-dependency <SXX>` / `audit [limit]`: Query active slices, slice details, dependency completion, and invalid CLI invocations.

### 2. Configuration (`.bmc-stuff/bin/bmc-config`)
* `show`: Print `.bmc-stuff/config.json`.
* `get <key>` / `set <key> <value>`: Read or update `version`, `runtime`, `worktrees`, `max_ping_pong`, `communication_mode`, or `pr_demo_mode`.
* `init [flags]`: Initialize or update configuration.

### 3. On-Demand Skills (`.bmc-stuff/bin/bmc-index-skills`)
* `list [--target <dir>] [--json]`: List the 15 curated SHA-pinned skills in [knowledge/skills-catalog.json](knowledge/skills-catalog.json) offline.
* `install <skill...> [--target <dir>] [--force]`: Download and install specific skills at their pinned commit SHA.
* `check [--target <dir>]`: Read-only check comparing installed `.bmc-skill.json` SHAs against the catalog.
* `sync [--target <dir>]`: Update already-installed BMC-managed skills to catalog SHAs.

---

## Migration Guide (v2.x -> v3.0.0)

* **Prerequisite (Close Active Slices):** Complete (`bmc-log cbo-sign`) or abort (`bmc-log abort`) all active slices on v2 before upgrading. `install.sh` halts cleanly without modifying files if active slices exist in `.bmc-stuff/crew.db`.
* **5-Phase Lifecycle & QA Ownership:** `Phase 2: Design` now pairs `SXX-BLUEPRINT.md` with `SXX-TESTPLAN.md`; `Phase 3: Build` ends when Dev tasks reach `Implemented`; `Phase 4: QA` runs black-box E2E + `SXX-REG`; `Phase 5: Validation` delivers `SXX-DEMO.md`.
* **Automatic Safe DB Migration:** Once all slices are `Completed` or `Aborted`, `install.sh` creates a preventive backup in `/tmp/<repo>-bmc-backup-<timestamp>/` and runs `bmc-log active` to upgrade `.bmc-stuff/crew.db` to schema v3 while preserving full historical audit data.
* **Breaking CLI Changes:** `bmc-log task` retires `Ready for QA` and `QA Passed` in favor of `Implemented` + `bmc-log qa-case`; `bmc-log reject <SXX> <reason>` now operates at slice-round granularity.

## Migration Guide (v1.x -> v2.0.0)

### 1. Run the Upgrade
When `install.sh` detects a v1.x installation, it automatically creates a selective preventive backup in `/tmp/<repo>-bmc-backup-<timestamp>/` (backing up `crew.db*`, `config.json`, `work/`, `knowledge/`, and excluding `worktrees/` and `skills-cache/`), verifies `crew.db` + `config.json`, and offers interactive cleanup prompts (or opt-in `--clean-v1-cache` / `--adopt-skills` flags under `-y`):

```bash
# Local clone
./install.sh /path/to/project -y

# Or standalone remote upgrade inside the target project root
curl -L "https://raw.githubusercontent.com/devmunoz/baremetal-crew/master/install.sh" | bash -s -- . -y
```

Ensure your `.gitignore` covers BMC runtime files (the installer warns if any are missing):
```gitignore
.bmc-stuff/crew.db*
.bmc-stuff/worktrees/
.bmc-stuff/skills-cache/
```

### 2. What Migrates Automatically
* **Consolidated Governance:** `guardrails.md`, `principles.md`, and `tech.md` are merged into [knowledge/MANIFESTO.md](knowledge/MANIFESTO.md) and removed during upgrade.
* **Removed `tech-guru` Role:** `.agents/skills/tech-guru/` (when BMC-managed) is removed; the SA consults `skills-catalog.json` offline in Phase 2. Custom user skills are preserved.
* **No Root Symlinks:** Legacy `bmc-log` and `bmc-config` symlinks in the project root are removed cleanly; invoke `.bmc-stuff/bin/bmc-log` and `.bmc-stuff/bin/bmc-config` directly.
* **SQLite & Config Cleanup:** `bmc-log` migrates v1.x `tasks` tables automatically, and `bmc-config` strips retired keys (`tg_auto_check_blueprint`).

### 3. Breaking Changes & Optional Cleanup
* **Deprecated `-i` / `--index-skills`:** Emits a soft `[NOTE]` instead of cloning all upstream repos. Remove legacy v1 cache if no longer needed (`rm -rf .bmc-stuff/skills-cache`), and adopt any previously installed external skills into v2 SHA-pinned management with `.bmc-stuff/bin/bmc-index-skills install <skill> --force`.
* **Stricter `bmc-log` CLI:** `bmc-log task` no longer accepts a manual 4th `ping_pong_count` argument (use `bmc-log reject <SXX> <TASK-ID> "<reason>"`), and `bmc-log cbo-sign` no longer skips `Phase 4: Validation` from `Phase 3: Execution`.
* **Target `AGENTS.md`:** Review your project's `AGENTS.md` and remove any manual references to retired files (`guardrails.md`, `principles.md`, `tech.md`).

---

## Credits & Curated Skill Sources

* [obra/superpowers](https://github.com/obra/superpowers) (`test-driven-development`, `systematic-debugging`)
* [JuliusBrussee/caveman](https://github.com/JuliusBrussee/caveman) (`safe-refactor`, `caveman`)
* [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills) (`api-and-interface-design`, `security-and-hardening`, `performance-optimization`, `accessibility-engineering`)
* [mattpocock/skills](https://github.com/mattpocock/skills) (`domain-modeling`, `setup-pre-commit`)
* [anthropics/skills](https://github.com/anthropics/skills) (`frontend-design`, `webapp-testing`, `mcp-builder`)
* [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills) (`vercel-react-best-practices`)
* [danyuchn/asd-ste100-skill](https://github.com/danyuchn/asd-ste100-skill) (`asd-ste100`)
