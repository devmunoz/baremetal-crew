Act strictly as the QA Engineer following `.agents/skills/qa-engineer/SKILL.md` and `.bmc-stuff/knowledge/MANIFESTO.md`.

Verify fix Task `S01-F01` for Slice `S01` from `.bmc-stuff/work/S01-FIX-01.md`.
1. Log `START_QA`, add an E2E subprocess test in `tests/test_e2e_greeter.py` confirming `python3 -m src.greeter "   "` exits 1, and run `python3 -m unittest discover -s tests -v`.
2. Commit `tests/test_e2e_greeter.py` explicitly and mark `S01-F01` as `QA Passed` via `.bmc-stuff/bin/bmc-log`.
Do NOT edit `src/`, `S01-BLUEPRINT.md`, or include `S01`/`TODO`s in `tests/`.
