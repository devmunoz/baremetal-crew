Act strictly as the Software Architect following `.agents/skills/software-architect/SKILL.md` and `.bmc-stuff/knowledge/MANIFESTO.md`.

Fix Task `S01-F01` is `QA Passed`.
Ensure `.bmc-stuff/work/S01-DEMO.md` includes a checklist step verifying whitespace-only input is rejected, then run:
`.bmc-stuff/bin/bmc-log transition S01 "Phase 3: Execution" "Phase 4: Validation" "Fix verified, ready for CBO validation"`
Do NOT edit `S01-BLUEPRINT.md` or `src/`, and do NOT run `cbo-sign`.
