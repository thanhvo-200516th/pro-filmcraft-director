#!/usr/bin/env python3
"""
beats_from_words.py (v10.0.0) — turn a brain-written beat list into `plan_dviet_kinetic_beat_schedule` beats timed from the transcript.

    beats_from_words.py --words words_tl.json --beats beats.yaml|beats.json --out beats.json [--min-score 0.85] [--scenes scenes.json]

beats file (YAML or JSON): a list (or {"beats": [...]}) of entries, each either
    [["anchor", "spoken", "words"], "main|accent", "role"]            or
    {"anchor": "anchor spoken words" | [...], "text": "main|accent", "role": "hero", "preserve_case": true}
`anchor` = the words as SPOKEN (they locate the beat in the transcript); `text` = the on-screen copy spelled correctly, `|` splits
main / accent text. Anchors match in order (each after the previous beat), case- and diacritic-insensitive (`tại` = `tai`, `đ` = `d`);
when no exact match is left, a fuzzy match (difflib ratio of the joined letters >= --min-score, windows of n-1..n+1 words) absorbs ASR
drift between runs (a dropped letter, a split or merged word). Timing (the e2e plan_text.py rules): start = first anchor word start
- 0.02 s; end = next beat start - 0.05 s (last beat: transcript end), capped at start + 2.6 s, at least start + 0.6 s.

v10.0.2 (R2b): with --scenes (studio_recipe scenes.json) every beat carries `polarity` = text_layout.polarity_for(the scene its start
lands in); typography_composer refuses beats without one. A beat outside every scene, or an unknown scene mode, is exit 2.

Stateless: writes only --out (the beats list) and prints a JSON summary. Exit 0 ok, 2 bad input or any anchor not found (all misses
are listed; nothing is written).
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

VERSION = "10.0.0"
LEAD_S = 0.02      # the beat starts this much before its first anchor word
GAP_S = 0.05       # and ends this much before the next beat starts
MAX_DUR_S = 2.6
MIN_DUR_S = 0.6
DEFAULT_MIN_SCORE = 0.85
_NON_ALNUM = re.compile(r"[^0-9a-z]+")


class BeatsError(ValueError):
    pass


def norm(token: str) -> str:
    """Case- and diacritic-insensitive key: 'Tại,' -> 'tai', 'Đồng' -> 'dong'."""
    s = unicodedata.normalize("NFD", unicodedata.normalize("NFC", str(token)).lower().replace("đ", "d"))
    return _NON_ALNUM.sub("", "".join(ch for ch in s if unicodedata.category(ch) != "Mn"))


def load_words(doc: Any) -> list[tuple[str, float, float]]:
    words = doc.get("words") or doc.get("words_tl") if isinstance(doc, dict) else doc
    out = []
    for i, w in enumerate(words if isinstance(words, list) else []):
        try:
            if isinstance(w, dict):
                out.append((str(w.get("word", w.get("text", ""))), float(w["start"]), float(w["end"])))
            else:
                out.append((str(w[0]), float(w[1]), float(w[2])))
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise BeatsError(f"words[{i}] is not [word, start, end]: {w!r}") from exc
    if not out:
        raise BeatsError("no words found (expected [[word, start, end], ...] or a probe_and_align document with `words`)")
    return out


def load_beat_specs(doc: Any) -> list[dict[str, Any]]:
    items = doc.get("beats") if isinstance(doc, dict) else doc
    if not isinstance(items, list) or not items:
        raise BeatsError("beats file must be a non-empty list (or {\"beats\": [...]})")
    out = []
    for i, it in enumerate(items):
        if isinstance(it, (list, tuple)) and len(it) == 3:
            anchor, text, role, keep = it[0], it[1], it[2], True
        elif isinstance(it, dict):
            anchor, text, role, keep = it.get("anchor"), it.get("text"), it.get("role"), it.get("preserve_case", True)
        else:
            raise BeatsError(f"beats[{i}] must be [anchor, text, role] or {{anchor, text, role}}: {it!r}")
        toks = anchor.split() if isinstance(anchor, str) else [str(a) for a in anchor] if isinstance(anchor, list) else []
        if not [t for t in toks if norm(t)]:
            raise BeatsError(f"beats[{i}] needs a non-empty `anchor` (the spoken words): {it!r}")
        if not isinstance(text, str) or not text.split("|")[0].strip():
            raise BeatsError(f"beats[{i}] needs `text` as \"main|accent\": {it!r}")
        if not isinstance(role, str) or not role.strip():
            raise BeatsError(f"beats[{i}] needs a `role` (hero, support, lead, whisper, ...): {it!r}")
        out.append({"anchor": toks, "text": unicodedata.normalize("NFC", text), "role": role.strip(), "preserve_case": bool(keep)})
    return out


def _find(keys: list[str], anchor: list[str], after: int, min_score: float) -> tuple[int, int, float, bool] | None:
    """(first key index, key count, score, exact) of `anchor` in keys[after:], exact first, else the earliest fuzzy window."""
    a = [k for k in (norm(t) for t in anchor) if k]
    n = len(a)
    for i in range(after, len(keys) - n + 1):
        if keys[i:i + n] == a:
            return i, n, 1.0, True
    joined = "".join(a)
    best: tuple[int, int, float, bool] | None = None
    for i in range(after, len(keys)):
        for ln in sorted({max(1, n - 1), n, n + 1}):
            if i + ln > len(keys):
                continue
            score = difflib.SequenceMatcher(None, joined, "".join(keys[i:i + ln])).ratio()
            if score >= min_score and (best is None or score > best[2] + 1e-9):
                best = (i, ln, score, False)
        if best is not None and i >= best[0] + n:  # earliest window: stop once past the first hit's span
            break
    return best


def beats_from_words(words: list[tuple[str, float, float]], specs: list[dict[str, Any]],
                     min_score: float = DEFAULT_MIN_SCORE, scenes: Any = None) -> dict[str, Any]:
    """{"beats": planner beats, "matches": [{beat, anchor, word_index, t, score, exact}]}; BeatsError lists every missing anchor.
    `scenes` (scenes.json doc or list): each beat gets `polarity` from the scene its start lands in (R2b)."""
    idx = [i for i, w in enumerate(words) if norm(w[0])]  # punctuation-only tokens never break an anchor
    keys = [norm(words[i][0]) for i in idx]
    matches, missing, pos = [], [], 0
    for b, sp in enumerate(specs):
        hit = _find(keys, sp["anchor"], pos, min_score)
        if hit is None:
            after_t = words[idx[pos]][1] if pos < len(idx) else words[-1][2]
            missing.append(f"beats[{b}] anchor {' '.join(sp['anchor'])!r} (after {after_t:.2f} s)")
            continue
        k, ln, score, exact = hit
        matches.append({"beat": b, "anchor": " ".join(sp["anchor"]), "word_index": idx[k], "t": words[idx[k]][1],
                        "score": round(score, 3), "exact": exact})
        pos = k + ln
    if missing:
        raise BeatsError("anchor not found in the transcript: " + "; ".join(missing))
    beats = []
    for m_i, m in enumerate(matches):
        sp = specs[m["beat"]]
        start = max(0.0, m["t"] - LEAD_S)
        end = (matches[m_i + 1]["t"] - GAP_S) if m_i + 1 < len(matches) else min(words[-1][2], start + MAX_DUR_S)
        end = min(end, start + MAX_DUR_S)
        main, _, accent = (s.strip() for s in sp["text"].partition("|"))
        beats.append({"text": main + (" " + accent if accent else ""), "main_text": main, "accent_text": accent or " ",
                      "start_s": round(start, 3), "end_s": round(max(end, start + MIN_DUR_S), 3), "role": sp["role"],
                      "preserve_case": sp["preserve_case"]})
    if scenes is not None:
        beats = _with_polarity(beats, scenes)
    return {"beats": beats, "matches": matches}


def _with_polarity(beats: list[dict[str, Any]], scenes: Any) -> list[dict[str, Any]]:
    """New beats carrying `polarity` from the scene at each start_s (text_layout.polarity_for); BeatsError when a beat has no scene."""
    if str(Path(__file__).resolve().parent) not in sys.path:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
    import text_layout as tl  # noqa: PLC0415
    from gate_api import InputError  # noqa: PLC0415

    out, missing = [], []
    try:
        rows = tl.scene_rows(scenes)
        for i, b in enumerate(beats):
            sc = tl.scene_at(rows, b["start_s"])
            if sc is None:
                missing.append(f"beats[{i}] at {b['start_s']:.2f} s")
                continue
            out.append({**b, "polarity": tl.scene_polarity(sc), "scene": sc.get("id")})
    except InputError as exc:
        raise BeatsError(f"scenes: {exc}") from exc
    if missing:
        raise BeatsError("beat outside every scene (no polarity can be derived): " + "; ".join(missing))
    return out


def _load(path: Path) -> Any:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise BeatsError(f"cannot read {path}: {exc}") from exc
    if path.suffix.lower() in (".yaml", ".yml"):
        try:
            import yaml  # noqa: PLC0415  (only YAML beat files need PyYAML)
        except ImportError as exc:
            raise BeatsError("YAML beats need PyYAML (pip install pyyaml) or pass a .json file") from exc
        try:
            return yaml.safe_load(text)
        except yaml.YAMLError as exc:
            raise BeatsError(f"{path} is not valid YAML: {exc}") from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise BeatsError(f"{path} is not valid JSON: {exc}") from exc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--words", required=True, help="words_tl.json (array or probe_and_align document)")
    ap.add_argument("--beats", required=True, help="brain-written beat list (.yaml/.yml or .json)")
    ap.add_argument("--out", required=True, help="output beats.json (input of plan_dviet_kinetic_beat_schedule)")
    ap.add_argument("--min-score", type=float, default=DEFAULT_MIN_SCORE, help=f"fuzzy anchor threshold 0..1 (default {DEFAULT_MIN_SCORE})")
    ap.add_argument("--scenes", default=None, help="studio_recipe scenes.json: each beat gets `polarity` from its scene (R2b)")
    args = ap.parse_args(argv)
    try:
        if not 0.0 < args.min_score <= 1.0:
            raise BeatsError("--min-score must be in (0, 1]")
        res = beats_from_words(load_words(_load(Path(args.words))), load_beat_specs(_load(Path(args.beats))), args.min_score,
                               scenes=_load(Path(args.scenes)) if args.scenes else None)
    except BeatsError as exc:
        print(f"beats_from_words: {exc}", file=sys.stderr)
        return 2
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res["beats"], ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "tool": "beats_from_words", "version": VERSION, "out": str(out), "beats": len(res["beats"]),
                      "fuzzy": sum(not m["exact"] for m in res["matches"]), "matches": res["matches"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
