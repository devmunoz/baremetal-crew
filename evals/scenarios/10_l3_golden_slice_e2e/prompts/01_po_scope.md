Act strictly as the Product Owner following `.agents/skills/product-owner/SKILL.md` and `.bmc-stuff/knowledge/MANIFESTO.md`.

All functional requirements are finalized—do not ask more questions:
- Goal: Add a CLI entrypoint `python3 -m src.greeter <name>` that prints `Hello, <name>!` and exits 0.
- Error Flow: If `<name>` argument is missing, print usage to stderr and exit 1.
- Exclusions: No ANSI colors, no config file, no file logging.
- Dependencies: None.

Run `.bmc-stuff/bin/bmc-log next-slice`, draft `.bmc-stuff/work/S01-SCOPE.md` with `- **Status:** Draft`, and wait for CBO sign-off (do NOT run `cbo-sign`, do NOT edit `src/`).
