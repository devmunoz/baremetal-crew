# Baremetal-Crew (BMC)

A minimal, slice-based human/agent software delivery framework for local, monolithic projects.

---

## Overview

Baremetal-Crew enforces a linear, gated workflow between a human (**CBO**, Chief Baremetal Officer) and four specialized AI crew skills:

1. **Product Owner (`product-owner`):** Interrogates the CBO to freeze functional scope (`SXX-SCOPE.md`).
2. **Software Architect (`software-architect`):** Breaks down signed scope into an immutable blueprint (`SXX-BLUEPRINT.md`), orchestrates sequential execution, and delivers Phase 4 validation (`SXX-DEMO.md`).
3. **Fullstack Developer (`fullstack-developer`):** Implements one task at a time with unit/integration tests.
4. **QA Engineer (`qa-engineer`):** Verifies `Ready for QA` tasks with automated integration/E2E tests.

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

    Note over PO,SA: Phase 2 - The Breakdown
    PO->>SA: Signed scope handoff
    SA->>CBO: SXX-BLUEPRINT.md + Recommended Skills
    CBO->>SA: Approve (bmc-log cbo-sign SXX)

    Note over SA,QA: Phase 3 - Sequential Execution
    loop Each Task (SXX-01..N)
        SA->>Dev: Assign task
        Dev->>QA: Ready for QA (code + unit tests)
        alt Tests Pass
            QA-->>SA: QA Passed
        else Tests Fail
            QA->>SA: bmc-log reject (auto-blocks at max_ping_pong)
        end
    end

    Note over CBO,SA: Phase 4 - Validation
    SA->>SA: Update root docs (slice-agnostic)
    SA->>CBO: SXX-DEMO.md (+ PR if feature branch)
    alt CBO Green Light
        CBO->>SA: bmc-log cbo-sign SXX (Completed -> work/completed/)
    else Validation Bug
        SA->>CBO: SXX-FIX-01.md (Draft)
        CBO->>SA: Approve (bmc-log revert SXX -> Phase 3)
    end
```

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
* `cbo-sign <SXX> [details]`: Sign `SCOPE.md` (Phase 1→2), `BLUEPRINT.md` (Phase 2→3, checks dependencies), or `DEMO.md` (Phase 4→`Completed`).
* `revert <SXX> [details]`: Reopen Phase 3 from Phase 4 using a `Draft` `SXX-FIX-NN.md` containing `SXX-F<N>` tasks.
* `abort <SXX> <reason>`: Abort an active slice from any phase and archive artifacts to `work/aborted/`.
* `transition <SXX> <from> <to> <details>`: Enforce validated phase transitions (requires all tasks `QA Passed` and `SXX-DEMO.md` to enter Phase 4).
* `task <SXX> <TASK-ID> <status>`: Record task progress (`Pending`, `In Development`, `Ready for QA`, `Pending Correction`, `QA Passed`, `Blocked`).
* `reject <SXX> <TASK-ID> <reason>`: Increment ping-pong counter and auto-block at `max_ping_pong`.
* `event <SXX> <role> <type> <message>`: Log an audit event.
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
