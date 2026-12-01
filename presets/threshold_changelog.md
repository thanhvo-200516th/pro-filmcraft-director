# Gate threshold changelog (rule M5, breach 7)

`tests/threshold_baseline.json` pins the value of every ledger threshold. A threshold change touches four places in one diff:
the code constant, the ledger `thresholds[].value`, the baseline value and one line at the end of this file:

    threshold <name> <old> -> <new> <date> <reason>

`<old>` / `<new>` are compact JSON (`null` adds or removes a threshold); then set `baseline_sha256` to the new sha256 of the
baseline file. `origin_sha256` never changes: `meta_checks.threshold_record_problems` replays the lines below backwards from the
baseline and must land on it, so a baseline value changed without its line fails `tests/test_rules_ledger.py`.

origin_sha256 517bb5aa23dc269b9ffda9b72c6ab8531bebac021c9bbcb30386b77d7d0a9d6f
baseline_sha256 758709fbe62a28f04bef5ddc4a0bd88c0f864032f03e789ebf59559f87d40d58

## Changes

