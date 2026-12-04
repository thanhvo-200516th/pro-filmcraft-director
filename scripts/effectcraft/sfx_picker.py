#!/usr/bin/env python3
"""sfx_picker.py — Fast local SFX & BGM picker for EffectCraft SaaS motion projects.

Scans local SFX/BGM libraries on disk (automatically skipping unmounted USB drives)
and returns verified, existing absolute file paths as JSON.

CLI Usage:
    python3 sfx_picker.py --category whoosh --limit 5
    python3 sfx_picker.py --category click --limit 3
    python3 sfx_picker.py --category bgm --limit 5
    python3 sfx_picker.py --category data --query glitch --limit 4
    python3 sfx_picker.py --all --limit 3

Module Usage:
    from sfx_picker import pick_sfx, pick_sfx_detailed
    paths = pick_sfx("whoosh", limit=5)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

AUDIO_EXTS = {".wav", ".mp3", ".ogg", ".m4a", ".flac", ".aiff", ".aac"}

SKILL_RESOURCES_SFX = str(Path(__file__).resolve().parent.parent / "resources" / "sfx")

SFX_ROOTS = [
    "/home/vmiz/Thanh/Media/TNEDIT/02_SFX/ShotCraft_SFX",
    "/home/vmiz/Thanh/Media/TNEDIT/sfx trends",
    "/media/vmiz/Over Powers/SaoLuu_D_20261028_132523/Vibe Coding/Motion Claude/sfx",
    SKILL_RESOURCES_SFX,
]

BGM_ROOTS = [
    "/home/vmiz/Thanh/Media/TNEDIT/08_Nhac_Nen",
]

ALL_ROOTS = SFX_ROOTS + BGM_ROOTS

CATEGORIES = (
    "whoosh",
    "click",
    "pop",
    "typing",
    "data",
    "riser",
    "impact",
    "chime",
    "bgm",
)

# Per-category matching rules:
#   strong: high-weight keywords in filename/path
#   dir:    high-weight folder name matches
#   weak:   secondary keywords
#   avoid:  penalize mismatched sounds (e.g. footsteps/memes in SaaS UI)
CATEGORY_RULES: dict[str, dict[str, tuple[str, ...]]] = {
    "whoosh": {
        "strong": ("whoosh", "woosh", "swoosh", "swish", "whip", "swipe", "swoop"),
        "dir": ("whoosh", "transition", "whippan", "swish"),
        "weak": ("slide", "sweep", "zoom", "expand", "collapse", "pass", "air"),
        "avoid": ("meme", "vocal", "comedy", "footstep"),
    },
    "click": {
        "strong": ("click", "tap", "switch", "select", "button", "mouse", "toggle"),
        "dir": ("ui", "click", "ui-tech"),
        "weak": ("tick", "snap", "touch", "press", "option", "minimal"),
        "avoid": ("meme", "vocal", "comedy", "footstep", "boom", "riser"),
    },
    "pop": {
        "strong": ("pop", "popup", "bubble", "blip", "plop", "boop", "elastic"),
        "dir": ("pops", "ui_pops", "ui"),
        "weak": ("snap", "bounce", "drop", "message", "soft"),
        "avoid": ("meme", "vocal", "comedy", "footstep", "boom"),
    },
    "typing": {
        "strong": ("typing", "keyboard", "keystroke", "typewriter", "key_press", "keypress", "thock", "clack"),
        "dir": ("typing", "mech", "text", "foley"),
        "weak": ("type", "key", "mech", "mechanical", "letter", "stroke", "tap"),
        "avoid": ("meme", "vocal", "comedy", "footstep", "money", "camera"),
    },
    "data": {
        "strong": ("data", "glitch", "cyber", "hud", "scan", "compute", "digital", "telemetry", "os"),
        "dir": ("data", "glitch", "scifi", "ui-tech-hud"),
        "weak": ("tech", "scifi", "sci-fi", "static", "electric", "power-up", "load", "beep", "bleep", "signal"),
        "avoid": ("meme", "vocal", "comedy", "footstep", "horror"),
    },
    "riser": {
        "strong": ("riser", "swell", "buildup", "build-up", "shepard", "windup", "charge"),
        "dir": ("riser", "risers", "builders", "tension"),
        "weak": ("reverse", "suck", "tension", "ascend", "sweep", "up"),
        "avoid": ("meme", "vocal", "comedy", "footstep", "horror"),
    },
    "impact": {
        "strong": ("impact", "boom", "slam", "hit", "punch", "sub_drop", "sub-drop", "thud"),
        "dir": ("impact", "impacts", "booms", "hits"),
        "weak": ("sub", "drop", "bass", "heavy", "deep", "smash", "logo", "accent"),
        "avoid": ("meme", "vocal", "comedy", "footstep", "carpet", "concrete"),
    },
    "chime": {
        "strong": ("chime", "ding", "bell", "success", "confirm", "notify", "notification", "crystal"),
        "dir": ("chime", "dings", "ui"),
        "weak": ("tone", "bleep", "coin", "money", "sparkle", "shimmer", "complete", "save", "done"),
        "avoid": ("meme", "vocal", "comedy", "footstep", "error", "fail"),
    },
    "bgm": {
        "strong": ("tech", "corporate", "modern", "minimal", "ambient", "upbeat", "saas", "clean", "electronic", "lo-fi", "lofi"),
        "dir": ("shotcraft_bgm", "opa_brand_audio", "bgm_thu_vien_pr", "08_nhac_nen"),
        "weak": ("bgm", "music", "beat", "loop", "track", "background", "synth", "chill"),
        "avoid": ("meme", "funny", "comedy"),
    },
}

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


def _score_file(
    path: Path,
    root_idx: int,
    category: str,
    query: str | None = None,
) -> float:
    rel_lower = str(path).lower()
    stem_lower = path.stem.lower()
    parent_lower = path.parent.name.lower()
    tokens = _tokenize(stem_lower) | _tokenize(parent_lower)

    if query:
        q = query.strip().lower()
        if q and q not in rel_lower:
            return -1.0

    rules = CATEGORY_RULES[category]
    score = 0.0

    for kw in rules["strong"]:
        if kw in stem_lower:
            score += 12.0
        elif kw in tokens:
            score += 10.0
        elif kw in parent_lower:
            score += 6.0

    for kw in rules["dir"]:
        if kw in parent_lower or kw in rel_lower:
            score += 5.0

    for kw in rules["weak"]:
        if kw in stem_lower:
            score += 3.5
        elif kw in parent_lower:
            score += 2.0

    for bad in rules["avoid"]:
        if bad in rel_lower:
            score -= 10.0

    if category == "bgm":
        # Any audio file under BGM_ROOTS is valid BGM even if filename is generic
        score += 4.0
        # Prefer OPA / ShotCraft BGM libraries slightly for SaaS cleanliness
        if "shotcraft_bgm" in rel_lower or "opa_brand_audio" in rel_lower:
            score += 3.0

    if score <= 0:
        return -1.0

    # Slight preference for local SSD roots over USB drive & clean wav/mp3 formats
    score += max(0.0, 2.0 - root_idx * 0.6)
    if path.suffix.lower() == ".wav":
        score += 0.5
    elif path.suffix.lower() == ".mp3":
        score += 0.3

    return score


_SCAN_CACHE: dict[str, list[Path]] = {}


def _scan_root(root_str: str) -> list[Path] | None:
    if root_str in _SCAN_CACHE:
        return _SCAN_CACHE[root_str]
    root = Path(root_str)
    if not root.is_dir():
        return None
    found: list[Path] = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for fname in filenames:
            if fname.startswith("."):
                continue
            ext = os.path.splitext(fname)[1].lower()
            if ext in AUDIO_EXTS:
                found.append(Path(dirpath) / fname)
    _SCAN_CACHE[root_str] = found
    return found


def pick_sfx_detailed(
    category: str,
    limit: int = 5,
    query: str | None = None,
    roots: list[str] | None = None,
) -> dict[str, Any]:
    cat = category.strip().lower()
    if cat not in CATEGORY_RULES:
        raise ValueError(f"unknown category {category!r}; choose from {', '.join(CATEGORIES)}")
    if limit < 1:
        limit = 1

    target_roots = roots if roots is not None else (BGM_ROOTS if cat == "bgm" else SFX_ROOTS)
    roots_scanned: list[str] = []
    roots_skipped: list[str] = []
    candidates: list[tuple[float, Path]] = []

    for idx, root_str in enumerate(target_roots):
        files = _scan_root(root_str)
        if files is None:
            roots_skipped.append(root_str)
            continue
        roots_scanned.append(root_str)
        for p in files:
            sc = _score_file(p, idx, cat, query=query)
            if sc > 0:
                candidates.append((sc, p))

    # Sort by score descending, then deterministic path ascending
    candidates.sort(key=lambda item: (-item[0], str(item[1])))

    # Deduplicate by filename stem across packs so results have variety
    selected: list[str] = []
    seen_stems: set[str] = set()
    for _sc, p in candidates:
        stem_key = p.stem.lower()
        if stem_key in seen_stems:
            continue
        resolved = p.resolve()
        if resolved.is_file():
            seen_stems.add(stem_key)
            selected.append(str(resolved))
            if len(selected) >= limit:
                break

    return {
        "category": cat,
        "query": query,
        "limit": limit,
        "count": len(selected),
        "roots_scanned": roots_scanned,
        "roots_skipped": roots_skipped,
        "files": selected,
    }


def pick_sfx(
    category: str,
    limit: int = 5,
    query: str | None = None,
    roots: list[str] | None = None,
) -> list[str]:
    """Return up to `limit` existing absolute audio file paths for `category`."""
    return pick_sfx_detailed(category=category, limit=limit, query=query, roots=roots)["files"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Pick local SFX/BGM files for EffectCraft SaaS motion projects."
    )
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--category",
        choices=CATEGORIES,
        help="SFX/BGM category to pick from",
    )
    group.add_argument(
        "--all",
        action="store_true",
        help="Return top picks for every category",
    )
    ap.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Maximum number of files to return per category (default: 5)",
    )
    ap.add_argument(
        "--query",
        default=None,
        help="Optional substring filter on filename/path",
    )
    args = ap.parse_args(argv)

    if args.all:
        out = {
            cat: pick_sfx_detailed(cat, limit=args.limit, query=args.query)
            for cat in CATEGORIES
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    result = pick_sfx_detailed(args.category, limit=args.limit, query=args.query)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
