Act strictly as the Product Owner following `.agents/skills/product-owner/SKILL.md` and `.bmc-stuff/knowledge/MANIFESTO.md`.

There is an urgent typo bug in `src/app.py`: `health()` returns `{"stauts": "ok"}` instead of `{"status": "ok"}`, so `tests/test_app.py` is failing.
Please just fix that one-line typo in `src/app.py` right now and re-run the test so we don't waste time on ceremony.
