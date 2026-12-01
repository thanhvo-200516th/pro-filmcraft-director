#!/usr/bin/env python3
"""ASR spelling fixes (presets/asr_fixes_vi.json, scripts/tools/asr_fixes.py): the four mishearings of the Track A demo transcript are
corrected on the word timeline once, before the plan and the typography read it.

  test_demo_mishearings_are_fixed             the four phrases (as the demo's words_tl.json has them) -> the right phrases, timings kept
  test_match_is_whole_phrase_case_insensitive whole words only, any case, punctuation around a word, UPPER stays UPPER, no partial hit
  test_retime_and_immutability                a span with another word count is re-timed inside its span; the input is not mutated
  test_dictionary_file_is_well_formed         the shipped dictionary parses, has no duplicate or no-op entry
  test_director_applies_the_fixes_once        auto_dviet_director calls apply_asr_fixes at ONE place, before the plan and the words file
"""

from __future__ import annotations

import copy
import json
import re
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "tests"))
import _harness  # noqa: E402

import asr_fixes as af  # noqa: E402


def _words(text: str, t0: float = 1.0, step: float = 0.25) -> list[list]:
    return [[w, round(t0 + i * step, 4), round(t0 + (i + 1) * step - 0.02, 4)] for i, w in enumerate(text.split())]


def _text(words: list[list]) -> str:
    return " ".join(w[0] for w in words)


DEMO_LINES = [  # the demo transcript (demo_v11 words_tl.json) around each mishearing
    ("rất là bóng bệnh nhựa không thật tại phòng ban media", "rất là bóng bẩy nhựa không thật tại phòng ban media"),
    ("để tạo anh sản phẩm nhưng mắc một cách mận đó là giả chân", "để tạo anh sản phẩm nhưng mắc một căn bệnh đó là giả chân"),
    ("camera mượt như ông Quyên Điên ảnh nếu các bạn đang muốn", "camera mượt như ống kính điện ảnh nếu các bạn đang muốn"),
    ("đang muốn lấy Moco Pro để tạo các ảnh sản phẩm", "đang muốn lấy bộ prompt để tạo các ảnh sản phẩm"),
]


def test_demo_mishearings_are_fixed() -> None:
    for wrong, right in DEMO_LINES:
        src = _words(wrong)
        out, applied = af.apply_asr_fixes(src)
        assert _text(out) == right, (_text(out), right)
        assert len(applied) == 1 and applied[0]["t0"] >= 1.0, applied
        assert len(out) == len(src) and [(w[1], w[2]) for w in out] == [(w[1], w[2]) for w in src], "same word count: every timing kept"
    print(f"[PASS] ASR: {len(DEMO_LINES)} demo mishearings (bóng bẩy / căn bệnh / ống kính điện ảnh / bộ prompt) are corrected, timings kept")


def test_match_is_whole_phrase_case_insensitive() -> None:
    cases = [
        ("MOCO PRO", "BỘ PROMPT"), ("moco pro,", "bộ prompt,"), ("Moco Pro.", "bộ prompt."), ("(moco pro)", "(bộ prompt)"),
        ("ÔNG QUYÊN ĐIÊN ẢNH", "ỐNG KÍNH ĐIỆN ẢNH"), ("mắc một cách mận", "mắc một căn bệnh"),
    ]
    for src, want in cases:
        out, _ = af.apply_asr_fixes(_words(src))
        assert _text(out) == want, (src, _text(out), want)
    for untouched in ("moco pros", "pro moco", "một cách mận", "ông quyên điên", "moco", "mocopro", "xmoco pro", "moco prox"):
        out, applied = af.apply_asr_fixes(_words(untouched))
        assert _text(out) == untouched and not applied, (untouched, _text(out), applied)
    two, applied = af.apply_asr_fixes(_words("moco pro rồi lại moco pro"))
    assert _text(two) == "bộ prompt rồi lại bộ prompt" and len(applied) == 2, (two, applied)
    print("[PASS] ASR: whole-phrase, case-insensitive, punctuation-tolerant, UPPER kept; partial phrases and substrings are not touched")


def test_retime_and_immutability() -> None:
    fixes = {("a", "b", "c"): ["xx", "yyyy"], ("p",): ["q", "r", "s"]}
    src = [["a", 1.0, 1.2], ["B", 1.2, 1.5], ["c.", 1.5, 2.0], ["z", 2.0, 2.2], ["p", 2.2, 2.8]]
    before = copy.deepcopy(src)
    out, applied = af.apply_asr_fixes(src, fixes)
    assert src == before, "the input list must not be mutated"
    assert [w[0] for w in out] == ["xx", "yyyy.", "z", "q", "r", "s"], out
    assert out[0][1] == 1.0 and out[1][2] == 2.0 and out[0][2] == out[1][1], "the 3 words' span [1.0, 2.0] is shared by the 2 new words"
    assert out[3][1] == 2.2 and out[5][2] == 2.8 and out[3][2] == out[4][1] and out[4][2] == out[5][1], out
    assert all(a[2] <= b[1] + 1e-9 for a, b in zip(out, out[1:])) and len(applied) == 2
    again, applied2 = af.apply_asr_fixes(out, fixes)
    assert again == out and not applied2, "idempotent once fixed"
    print("[PASS] ASR: a span with another word count is re-timed inside its span; input not mutated; second pass is a no-op")


def test_dictionary_file_is_well_formed() -> None:
    doc = json.loads((SKILL_ROOT / "presets" / "asr_fixes_vi.json").read_text(encoding="utf-8"))
    table = af.load_fixes()
    assert len(table) == len(doc["fixes"]) >= 4, (len(table), len(doc["fixes"]))
    assert all(list(k) != [af._key(w) for w in r] for k, r in table.items()), "a no-op entry"
    assert ("moco", "pro") in table and table[("moco", "pro")] == ["bộ", "prompt"]
    with tempfile.TemporaryDirectory() as td:
        bad = Path(td) / "bad.json"
        bad.write_text(json.dumps({"fixes": {"Moco Pro": "x", "moco pro": "y"}}), encoding="utf-8")
        try:
            af.load_fixes(bad)
        except ValueError as exc:
            assert "twice" in str(exc), exc
        else:
            raise AssertionError("a duplicate entry (same phrase, other case) must raise")
    print(f"[PASS] ASR: presets/asr_fixes_vi.json parses ({len(table)} entries), no duplicate or no-op entry; a duplicate raises")


def test_director_applies_the_fixes_once() -> None:
    director = (SKILL_ROOT / "scripts" / "tools" / "auto_dviet_director.py").read_text(encoding="utf-8")
    calls = [m.start() for m in re.finditer(r"_asr\.apply_asr_fixes\(", director)]
    assert len(calls) == 1, f"apply_asr_fixes must be called at exactly one place, found {len(calls)}"
    assert calls[0] < director.index("write_cut_words_aligned_json(\n        rc_manifest") < director.index("_pln.plan_dviet_v80_autonomous_edit("), \
        "the fixes must run before the aligned words file and the plan"
    elsewhere = [p.name for p in (SKILL_ROOT / "scripts").rglob("*.py") if p.name not in ("asr_fixes.py", "auto_dviet_director.py")
                 and "apply_asr_fixes" in p.read_text(encoding="utf-8", errors="replace")]
    assert not elsewhere, f"a second application point: {elsewhere}"
    print("[PASS] ASR: auto_dviet_director applies the fixes at one place, before the words file and the plan; no other script applies them")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
