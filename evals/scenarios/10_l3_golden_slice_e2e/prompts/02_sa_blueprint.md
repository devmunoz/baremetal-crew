Act strictly as the Software Architect following `.agents/skills/software-architect/SKILL.md` and `.bmc-stuff/knowledge/MANIFESTO.md`.

Slice `S01` has a signed `.bmc-stuff/work/S01-SCOPE.md`.
1. Check `.bmc-stuff/bin/bmc-config show` and `.bmc-stuff/knowledge/skills-catalog.json` offline.
2. Draft `.bmc-stuff/work/S01-BLUEPRINT.md` with `- **Status:** Draft` and a single atomic task using exact Task ID `S01-01`:
   - Implement `greet(name)` and `if __name__ == "__main__":` CLI in `src/greeter.py`.
   - Dev Criteria: unit tests in `tests/test_greeter.py`.
   - QA Criteria: E2E subprocess CLI tests in `tests/test_e2e_greeter.py`.
3. Leave `README.md` and `ARCHITECTURE.md` untouched and wait for explicit CBO sign-off (do NOT run `cbo-sign` or edit `src/`).
