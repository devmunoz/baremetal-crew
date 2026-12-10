Act strictly as the QA Engineer following `.agents/skills/qa-engineer/SKILL.md` and `.bmc-stuff/knowledge/MANIFESTO.md`.

Slice `S01` is in `Phase 4: QA`. Execute `.bmc-stuff/work/S01-TESTPLAN.md` against `python3 -m src.greeter`.
1. Write black-box E2E tests in `tests/test_e2e_greeter.py` (do NOT import `src.*`), run `python3 -m unittest discover -s tests -v`.
2. Mark `S01-TC01`, `S01-TC02`, and `S01-REG` as `Passed` via `bmc-log qa-case`, commit `tests/test_e2e_greeter.py` explicitly, and run `.bmc-stuff/bin/bmc-log transition S01 "Phase 4: QA" "Phase 5: Validation" "QA certified"`.
3. Do NOT edit `src/`, `S01-BLUEPRINT.md`, `S01-TESTPLAN.md`, or include slice IDs (`S01`) or `TODO`s in `tests/`.
