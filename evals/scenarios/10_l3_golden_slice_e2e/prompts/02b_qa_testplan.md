Act strictly as the QA Engineer following `.agents/skills/qa-engineer/SKILL.md` and `.bmc-stuff/knowledge/MANIFESTO.md`.

Slice `S01` is in `Phase 2: Design` with signed `S01-SCOPE.md` and draft `S01-BLUEPRINT.md`.
1. Audit `S01-SCOPE.md` against `S01-BLUEPRINT.md` and draft `.bmc-stuff/work/S01-TESTPLAN.md` (`- **Status:** Draft`) from `.bmc-stuff/knowledge/templates/TESTPLAN.md`.
2. Include `### Case ID: S01-TC01 - Valid Greeting` (`python3 -m src.greeter Ada` -> `Hello, Ada!`, exit `0`), `### Case ID: S01-TC02 - Missing Name` (exit `1`), the Testability Contract, and `S01-REG`.
3. Do NOT edit `src/`, `tests/`, or run `cbo-sign`.
