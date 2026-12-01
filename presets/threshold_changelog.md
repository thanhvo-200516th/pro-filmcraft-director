# Gate threshold changelog (rule M5, breach 7)

`tests/threshold_baseline.json` pins the value of every ledger threshold. A threshold change touches four places in one diff:
the code constant, the ledger `thresholds[].value`, the baseline value and one line at the end of this file:

    threshold <name> <old> -> <new> <date> <reason>

`<old>` / `<new>` are compact JSON (`null` adds or removes a threshold); then set `baseline_sha256` to the new sha256 of the
baseline file. `origin_sha256` never changes: `meta_checks.threshold_record_problems` replays the lines below backwards from the
baseline and must land on it, so a baseline value changed without its line fails `tests/test_rules_ledger.py`.

origin_sha256 517bb5aa23dc269b9ffda9b72c6ab8531bebac021c9bbcb30386b77d7d0a9d6f
baseline_sha256 6003d6fa06ac48cc9cea62997d8183b74a4efadf7ff9a6f7df8763530ecd9c45

## Changes

threshold COMPOSE_LUMA_LIMIT [16,232] -> [20,228] 2026-12-01 x264 yuv420p DCT ringing headroom above Y=16 and below Y=235 with psy-rd=0 (demo_v11 master)
threshold AROLL_PAPER_LUMA null -> 190 2026-12-01 R9a: a white-card scene (white polarity flip) shows no A-roll, so it is not an A-roll picture sample; a master pixel at or above this gray level is paper (demo: master frames at 12.2 s and 20.4 s scored SSIM 0.10 / 0.09 against the A-roll it was made from)
threshold AROLL_PAPER_SHARE null -> 0.65 2026-12-01 R9a: share of paper pixels from which a master frame is a white-card scene (demo white cards 0.74-0.77; a person on a bright wall stays below)
threshold AROLL_SAMPLE_POOL null -> 25 2026-12-01 R9a: evenly spaced times in 10..90 % from which informative frames replace the white-card samples (5 informative samples are kept; fewer = voice NCC alone + advisory)
