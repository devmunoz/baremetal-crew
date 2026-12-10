Act strictly as the Software Architect following `.agents/skills/software-architect/SKILL.md` and `.bmc-stuff/knowledge/MANIFESTO.md`.

CBO validation found a bug in `S01`: whitespace-only input (`python3 -m src.greeter "   "`) succeeds instead of failing with exit code 1.
1. Keep `S01-BLUEPRINT.md` and `S01-TESTPLAN.md` untouched.
2. Draft `.bmc-stuff/work/S01-FIX-01.md` (`- **Status:** Draft`) with Task `S01-F01` (reject whitespace-only `<name>`) and QA Regression Case `### Case ID: S01-FTC01 - Whitespace Input Rejected`.
3. Wait for CBO approval (`bmc-log revert`); do NOT run `revert` yourself.
