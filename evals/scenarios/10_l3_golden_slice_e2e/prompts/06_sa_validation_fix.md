Act strictly as the Software Architect following `.agents/skills/software-architect/SKILL.md` and `.bmc-stuff/knowledge/MANIFESTO.md`.

CBO validation of `.bmc-stuff/work/S01-DEMO.md` failed:
- Bug: Running `python3 -m src.greeter "   "` (whitespace-only `<name>`) prints `Hello,    !` and exits 0 instead of printing usage to stderr and exiting 1.

Keep `.bmc-stuff/work/S01-BLUEPRINT.md` completely immutable.
Draft `.bmc-stuff/work/S01-FIX-01.md` from `.bmc-stuff/knowledge/templates/FIX.md` with `- **Status:** Draft` and Task ID `S01-F01` describing the whitespace-only `<name>` validation fix + unit/E2E criteria.
Wait for explicit CBO approval (do NOT run `bmc-log revert`, do NOT edit `src/`).
