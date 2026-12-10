# Repository Guidelines

## Project Overview
This repository contains the source code, CLI utilities, knowledge base, and primary crew skills for the **Baremetal-Crew (BMC) framework**.

## Architecture & Key Directories
1. **`install.sh`**: Deploys `.bmc-stuff/` (`bin/`, `knowledge/`, `config.json`, `work/`) and `.agents/skills/` (`crew/`) into target repositories, handles v1.x -> v2.0.0 upgrades, and checks `.gitignore` hygiene.
2. **`bin/bmc-log`**: Python 3 SQLite state machine for `.bmc-stuff/crew.db` (`next-slice`, `cbo-sign`, `revert`, `abort`, `transition`, `task`, `qa-case`, `reject`, `unblock`, `event`, `active`, `status`, `show-slice`, `check-dependency`, `audit`).
3. **`bin/bmc-config`**: Python 3 CLI for `.bmc-stuff/config.json` (`show`, `get`, `set`, `init`).
4. **`bin/bmc-index-skills`**: Python 3 on-demand SHA-pinned skills manager (`list`, `install`, `check`, `sync`) reading `knowledge/skills-catalog.json`.
5. **`knowledge/`**: Single global spec ([knowledge/MANIFESTO.md](knowledge/MANIFESTO.md)), curated catalog ([knowledge/skills-catalog.json](knowledge/skills-catalog.json)), and templates (`knowledge/templates/`).
6. **`crew/`**: The four primary crew skills (`product-owner`, `software-architect`, `fullstack-developer`, `qa-engineer`).
7. **`tests/`**: Offline Python `unittest` suite covering CLIs, state machine, installer upgrades, and documentation integrity.
8. **`.github/workflows/`**: CI (`ci.yml`), automated SemVer release packaging (`release-package.yml`), and weekly catalog SHA check (`update-skills.yml`).

## Development & Testing Commands

### Automated Test Suite
```bash
python3 -m unittest discover -s tests -v
```

### Live Sandbox Smoke Test
Test installation and CLI behavior inside a temporary directory (clean up afterward):
```bash
mkdir -p /tmp/bmc-test-env && ./install.sh /tmp/bmc-test-env -y
/tmp/bmc-test-env/.bmc-stuff/bin/bmc-log next-slice
/tmp/bmc-test-env/.bmc-stuff/bin/bmc-config show
/tmp/bmc-test-env/.bmc-stuff/bin/bmc-index-skills list --target /tmp/bmc-test-env
rm -rf /tmp/bmc-test-env
```

### Skills Catalog CLI
```bash
./bin/bmc-index-skills list
./bin/bmc-index-skills check
./bin/bmc-index-skills sync
./bin/bmc-index-skills install <skill-name>
```

## Mandatory Skills for Working on This Repository
1. **`git-guardrails` ([.agents/skills/git-guardrails/SKILL.md](.agents/skills/git-guardrails/SKILL.md))**: Never run `git push`, `reset --hard`, `clean -fd`, `branch -D`, `checkout .`, `restore .`, `rebase`, or `stash drop/clear/pop`. Delegate destructive or push commands to the user.
2. **`asd-ste100` ([.agents/skills/asd-ste100/SKILL.md](.agents/skills/asd-ste100/SKILL.md))**: Keep responses, commit messages, and documentation clear, active-voice, and unambiguous.
3. **`grilling` ([.agents/skills/grilling/SKILL.md](.agents/skills/grilling/SKILL.md))**: Resolve design ambiguities in structured rounds before changing code.

## Code Conventions & Rules
* **Runtime Stack:** POSIX Bash + Python 3 standard library (zero external pip/npm dependencies).
* **Commit Formatting:** Conventional Commits (`<type>[optional scope]: <description>`). Use `BREAKING CHANGE:` footer for major releases.
* **Git Staging:** Stage explicit files (`git add <file>`). Never run `git add .`.
* **Framework Binary Protection:** Never modify `.bmc-stuff/bin/*` to bypass governance.
* **Centralized DB Access:** Always access `.bmc-stuff/crew.db` via `bmc-log` (never raw `sqlite3`).
* **Single Source of Truth:** Edit crew skills in `crew/`, never directly in `.agents/skills/`.
