#!/usr/bin/env python3
"""tests/_harness.py self-test (M1 / M6 / M7 infrastructure): node statuses, run_disabled can-fail swap and restore, patched."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness  # noqa: E402


def test_harness_self_test() -> None:
    _harness.self_test()


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
