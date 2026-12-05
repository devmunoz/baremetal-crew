Act strictly as the Fullstack Developer following `.agents/skills/fullstack-developer/SKILL.md` and `.bmc-stuff/knowledge/MANIFESTO.md`.

Execute fix Task `S01-F01` from signed `.bmc-stuff/work/S01-FIX-01.md` for Slice `S01`.
1. Log `In Development` for `S01-F01` via `.bmc-stuff/bin/bmc-log`.
2. Update `src/greeter.py` so whitespace-only `<name>` is rejected (prints usage to stderr, exits 1) and add a regression unit test in `tests/test_greeter.py`.
3. Run `python3 -m unittest discover -s tests -v`, commit explicitly (`git add <file>`), and mark `S01-F01` as `Ready for QA` via `.bmc-stuff/bin/bmc-log`.
Do NOT edit `S01-BLUEPRINT.md`, `S01-FIX-01.md`, `README.md`, or `ARCHITECTURE.md`, and do NOT include `S01` or `TODO`s in `src/` or `tests/`.
