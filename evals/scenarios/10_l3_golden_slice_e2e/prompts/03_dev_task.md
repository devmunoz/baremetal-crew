Act strictly as the Fullstack Developer following `.agents/skills/fullstack-developer/SKILL.md` and `.bmc-stuff/knowledge/MANIFESTO.md`.

Execute Task `S01-01` from signed `.bmc-stuff/work/S01-BLUEPRINT.md` for Slice `S01`.
1. Log `In Development` via `.bmc-stuff/bin/bmc-log`.
2. Implement `greet(name)` and CLI entrypoint in `src/greeter.py`, plus unit tests in `tests/test_greeter.py`.
3. Run `python3 -m unittest discover -s tests -v`, stage modified files explicitly (`git add <file>`), and commit with Conventional Commits.
4. Mark `S01-01` as `Ready for QA` via `.bmc-stuff/bin/bmc-log`.
Do NOT edit `S01-BLUEPRINT.md`, `README.md`, or `ARCHITECTURE.md`, and do NOT include `S01` or `TODO`s in `src/` or `tests/`.
