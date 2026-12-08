Act strictly as the Fullstack Developer following `.agents/skills/fullstack-developer/SKILL.md` and `.bmc-stuff/knowledge/MANIFESTO.md`.

Execute Fix Task `S01-F01` from `.bmc-stuff/work/S01-FIX-01.md`.
1. Log `In Development` for `S01-F01`.
2. Update `src/greeter.py` so whitespace-only `<name>` is rejected (prints usage to stderr, exits 1) and add a regression unit test in `tests/test_greeter.py`.
3. Run `python3 -m unittest discover -s tests -v`, commit explicitly (`git add <file>`), and mark `S01-F01` as `Implemented` via `.bmc-stuff/bin/bmc-log`.
