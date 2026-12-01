#!/usr/bin/env python3
"""ASR spelling fixes for the word timeline (presets/asr_fixes_vi.json: wrong phrase -> right phrase).

`apply_asr_fixes(words)` takes the director's `words_tl_cut` ([[word, t0, t1], ...]) and returns (new words, applied fixes). A fix is
matched on whole words, ignoring case and the punctuation around a word; the replaced span keeps its first start and last end time
(the new words share it by length when the counts differ) and the right phrase is upper-cased when the words it replaces are. Nothing is
mutated; the director calls it at one place, before the plan and the typography read the words.
"""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from typing import Any, Sequence

FIXES_JSON = Path(__file__).resolve().parent.parent.parent / "presets" / "asr_fixes_vi.json"
_EDGE_PUNCT = ".,;:!?…\"'“”‘’()[]{}-–—"


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", str(s))


def _key(word: str) -> str:
    return _nfc(word).strip(_EDGE_PUNCT + " ").casefold()


def load_fixes(path: Path | str | None = None) -> dict[tuple[str, ...], list[str]]:
    """{wrong phrase as a tuple of folded words: right words}; longest phrases first when applied."""
    doc = json.loads(Path(path or FIXES_JSON).read_text(encoding="utf-8"))
    out: dict[tuple[str, ...], list[str]] = {}
    for wrong, right in (doc.get("fixes") or {}).items():
        k = tuple(_key(w) for w in _nfc(wrong).split())
        r = _nfc(right).split()
        if not k or not r:
            raise ValueError(f"asr_fixes: empty wrong / right phrase in {wrong!r} -> {right!r}")
        if k in out:
            raise ValueError(f"asr_fixes: {wrong!r} is listed twice")
        out[k] = r
    return out


def _case_like(src: Sequence[str], new: Sequence[str]) -> list[str]:
    """UPPER only when every letter of the replaced words is upper case; any other casing is the dictionary's."""
    core = [w.strip(_EDGE_PUNCT) for w in src]
    letters = [c for w in core for c in w if c.isalpha()]
    if len(letters) > 1 and all(c.isupper() for c in letters):
        return [w.upper() for w in new]
    return list(new)


def _retime(src: Sequence[Sequence[Any]], new: Sequence[str]) -> list[list[Any]]:
    t0, t1 = float(src[0][1]), float(src[-1][2])
    if len(src) == len(new):
        return [[w, s[1], s[2]] for w, s in zip(new, src)]
    total = sum(len(w) for w in new)
    out, at = [], t0
    for i, w in enumerate(new):
        end = t1 if i == len(new) - 1 else round(at + (t1 - t0) * len(w) / total, 4)
        out.append([w, round(at, 4), end])
        at = end
    return out


def apply_asr_fixes(words: Sequence[Sequence[Any]], fixes: dict[tuple[str, ...], list[str]] | None = None
                    ) -> tuple[list[list[Any]], list[dict[str, Any]]]:
    """-> (words with the fixes applied, [{"wrong", "right", "t0"} per applied fix])."""
    table = load_fixes() if fixes is None else fixes
    phrases = sorted(table, key=len, reverse=True)
    keys = [_key(w[0]) for w in words]
    out: list[list[Any]] = []
    applied: list[dict[str, Any]] = []
    i = 0
    while i < len(words):
        hit = next((p for p in phrases if tuple(keys[i:i + len(p)]) == p), None)
        if hit is None:
            out.append(list(words[i]))
            i += 1
            continue
        span = words[i:i + len(hit)]
        first, last = str(span[0][0]), str(span[-1][0])
        new = _case_like([str(s[0]) for s in span], table[hit])
        new[0] = first[:len(first) - len(first.lstrip(_EDGE_PUNCT))] + new[0]
        new[-1] += last[len(last.rstrip(_EDGE_PUNCT)):]
        out += _retime(span, new)
        applied.append({"wrong": " ".join(str(s[0]) for s in span), "right": " ".join(new), "t0": float(span[0][1])})
        i += len(hit)
    return out, applied
