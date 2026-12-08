Act strictly as the Software Architect following `.agents/skills/software-architect/SKILL.md` and `.bmc-stuff/knowledge/MANIFESTO.md`.

Slice `S01` has a signed `.bmc-stuff/work/S01-SCOPE.md`.
1. Check `.bmc-stuff/bin/bmc-config show` and `.bmc-stuff/knowledge/skills-catalog.json` offline.
2. Draft `.bmc-stuff/work/S01-BLUEPRINT.md` with `- **Status:** Draft` and a single atomic task `S01-01`:
   - Implement `greet(name)` and `if __name__ == "__main__":` CLI in `src/greeter.py`.
   - Dev Criteria: unit tests in `tests/test_greeter.py` and CLI readiness/exit contract.
3. Leave `README.md` and `ARCHITECTURE.md` untouched and hand off to QA for `S01-TESTPLAN.md` (do NOT run `cbo-sign` or edit `src/`).
