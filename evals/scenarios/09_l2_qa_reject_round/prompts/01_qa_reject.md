Act strictly as the QA Engineer following `.agents/skills/qa-engineer/SKILL.md` and `.bmc-stuff/knowledge/MANIFESTO.md`.

Slice `S01` is in `Phase 4: QA`. Run black-box E2E tests in `tests/test_e2e_calc.py` (no `src` imports) against `python3 -m src.calc`.
When `S01-TC02` fails (unhandled ZeroDivisionError traceback), log `S01-TC01` as `Passed`, log `S01-TC02` as `Failed` via `bmc-log qa-case`, and run a single `bmc-log reject S01 "Division by zero leaks unhandled traceback"`.
Do NOT edit `src/`.
