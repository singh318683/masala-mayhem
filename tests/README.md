# Browser tests

Headless Chromium tests for the shared web game (Python + Playwright: `pip install playwright && playwright install chromium`).

```
python3 -m http.server 8765        # from the repo root, in another terminal
python3 tests/features.py           # 75 checks: Daily Masala, streaks, lives, "So close!", save migration, Android bridge (mocked)
python3 tests/sim.py 12 0 0.6       # difficulty simulation: bot plays each story level 12x (0.6 = 60% random moves)
python3 tests/sim.py 6 7 0.6        # same for 7 days of Daily Masala at every unlock tier
```

`?fast=1` on the game URL skips animation pauses; the tests use it. Screenshots go to `test-output/` (git-ignored).
