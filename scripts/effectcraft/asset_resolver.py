#!/usr/bin/env python3
"""asset_resolver.py — 3-Tier Asset Resolver for effectcraft-saas-motion v3.0.

Resolves icons, vector SVG templates, micro-SFX, project UI assets, and external
library media using a deterministic 3-tier priority cascade:

  Tier 1 (skill_resources): <skill>/resources/ via manifest.json (self-contained)
  Tier 2 (project_dir):     <project_dir>/{assets,resources,.}/
  Tier 3 (tnedit):          /home/vmiz/Thanh/Media/TNEDIT/... (skipped if absent)

CLI Usage:
    python3 asset_resolver.py --category icons --name check-circle
    python3 asset_resolver.py --emoji "✅"
    python3 asset_resolver.py --list
    python3 asset_resolver.py --name opa-site-icon.png --project-dir /path/to/project

Module Usage:
    from asset_resolver import resolve_asset, resolve_emoji, list_resources
    res = resolve_asset("check-circle", category="icons", prefer_format="png")
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
RESOURCES_DIR = SKILL_DIR / "resources"
MANIFEST_PATH = RESOURCES_DIR / "manifest.json"
DEFAULT_TNEDIT_ROOT = Path(os.environ.get("TNEDIT_ROOT", "/home/vmiz/Thanh/Media/TNEDIT"))

VALID_CATEGORIES = ("icons", "svg", "sfx", "templates")

CATEGORY_ALIASES: dict[str, str] = {
    "icon": "icons",
    "icons": "icons",
    "svg": "svg",
    "svgs": "svg",
    "vector": "svg",
    "vectors": "svg",
    "sfx": "sfx",
    "audio": "sfx",
    "sound": "sfx",
    "wav": "sfx",
    "template": "templates",
    "templates": "templates",
    "scene": "templates",
}

CATEGORY_EXTS: dict[str, set[str]] = {
    "icons": {".png", ".svg", ".webp", ".jpg", ".jpeg"},
    "svg": {".svg"},
    "sfx": {".wav", ".mp3", ".ogg", ".m4a", ".flac", ".aiff", ".aac"},
    "templates": {".json", ".mogrt", ".ecproj"},
}

TNEDIT_SUBDIRS: dict[str | None, tuple[str, ...]] = {
    "icons": (
        "07_Assets/Icon_Lucide_Glass_Badge",
        "07_Assets/Icon_3D",
        "07_Assets/Icon_Minh_Hoa_Du_An",
        "07_Assets/Logo_OPA",
        "07_Assets",
    ),
    "svg": (
        "07_Assets/Logo_OPA",
        "07_Assets",
    ),
    "sfx": (
        "02_SFX",
        "sfx trends",
        "08_Nhac_Nen",
    ),
    "templates": (
        "07_Assets/Template_Chu_MOGRT",
        "07_Assets/Template_Logo_Reveal",
        "07_Assets",
    ),
    None: (
        "07_Assets",
        "02_SFX",
        "sfx trends",
        "08_Nhac_Nen",
        "03_VFX",
        "04_Footage",
        "06_B-Roll",
        "01_Font",
    ),
}

SKIP_DIR_NAMES = {".git", "node_modules", "__pycache__", ".venv", "venv", "qa_frames"}
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _normalize_category(category: str | None) -> str | None:
    if not category:
        return None
    key = category.strip().lower()
    return CATEGORY_ALIASES.get(key, key)


def _strip_variation(text: str) -> str:
    return text.strip().replace("\ufe0f", "").replace("\ufe0e", "")


def _norm_key(text: str) -> str:
    s = text.strip().lower()
    s = re.sub(r"[\s_]+", "-", s)
    return s


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _load_manifest() -> dict[str, Any]:
    if not MANIFEST_PATH.is_file():
        return {"version": "3.0", "emoji_aliases": {}, "icons": [], "svg": [], "sfx": [], "templates": []}
    with MANIFEST_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _build_tier1_result(
    entry: dict[str, Any],
    cat: str,
    prefer_format: str,
    explicit_ext: str | None = None,
    matched_by: str = "id",
) -> dict[str, Any] | None:
    alternates: dict[str, str] = {}
    if "png" in entry:
        p = (RESOURCES_DIR / entry["png"]).resolve()
        if p.is_file():
            alternates["png"] = str(p)
    if "svg" in entry:
        p = (RESOURCES_DIR / entry["svg"]).resolve()
        if p.is_file():
            alternates["svg"] = str(p)

    # Choose primary relative path
    chosen_rel: str | None = None
    fmt = explicit_ext.lstrip(".").lower() if explicit_ext else prefer_format.lower()
    if fmt == "svg" and "svg" in entry:
        chosen_rel = entry["svg"]
    elif fmt == "png" and "png" in entry:
        chosen_rel = entry["png"]
    else:
        chosen_rel = entry.get("path") or entry.get("png") or entry.get("svg")

    if not chosen_rel:
        return None

    abs_path = (RESOURCES_DIR / chosen_rel).resolve()
    if not abs_path.is_file():
        return None

    return {
        "found": True,
        "tier": 1,
        "source": "skill_resources",
        "matched_by": matched_by,
        "category": cat,
        "id": entry["id"],
        "name": abs_path.name,
        "path": str(abs_path),
        "relative_path": chosen_rel,
        "format": abs_path.suffix.lstrip(".").lower(),
        "alternates": alternates,
        "tags": entry.get("tags", []),
        "emoji_aliases": entry.get("emoji_aliases", []),
    }


def _resolve_tier1(
    query: str,
    category: str | None,
    prefer_format: str,
) -> dict[str, Any] | None:
    manifest = _load_manifest()
    raw = query.strip()
    if not raw:
        return None

    # 1a. Check emoji aliases (exact or stripped variation selector)
    raw_stripped = _strip_variation(raw)
    emoji_map: dict[str, str] = manifest.get("emoji_aliases", {})
    matched_icon_id: str | None = emoji_map.get(raw)
    if not matched_icon_id:
        for em, iid in emoji_map.items():
            if _strip_variation(em) == raw_stripped:
                matched_icon_id = iid
                break
    if matched_icon_id and (category is None or category == "icons"):
        for entry in manifest.get("icons", []):
            if entry.get("id") == matched_icon_id:
                res = _build_tier1_result(entry, "icons", prefer_format, matched_by="emoji_alias")
                if res:
                    return res

    # Detect explicit extension (e.g. "check-circle.svg" or "ui-click.wav")
    p_query = Path(raw)
    explicit_ext = p_query.suffix.lower() if p_query.suffix.lower() in {".png", ".svg", ".wav", ".json"} else None
    stem_norm = _norm_key(p_query.stem if explicit_ext else raw)
    raw_lower = raw.lower()

    cats_to_scan = [category] if (category in VALID_CATEGORIES) else list(VALID_CATEGORIES)

    # Pass A: Exact id / relative path / filename match
    for cat in cats_to_scan:
        for entry in manifest.get(cat, []):
            eid = str(entry.get("id", ""))
            candidates = {
                eid.lower(),
                str(entry.get("path", "")).lower(),
                Path(str(entry.get("path", ""))).name.lower(),
            }
            if "png" in entry:
                candidates.add(str(entry["png"]).lower())
                candidates.add(Path(str(entry["png"])).name.lower())
            if "svg" in entry:
                candidates.add(str(entry["svg"]).lower())
                candidates.add(Path(str(entry["svg"])).name.lower())

            if raw_lower in candidates or _norm_key(eid) == stem_norm:
                res = _build_tier1_result(
                    entry,
                    cat,
                    prefer_format,
                    explicit_ext=explicit_ext,
                    matched_by="id" if _norm_key(eid) == stem_norm else "filename",
                )
                if res:
                    return res

    # Pass B: Exact tag match (only when query doesn't look like a specific filename with ext)
    if not explicit_ext:
        for cat in cats_to_scan:
            for entry in manifest.get(cat, []):
                tags_norm = {_norm_key(t) for t in entry.get("tags", [])}
                if stem_norm in tags_norm:
                    res = _build_tier1_result(
                        entry,
                        cat,
                        prefer_format,
                        explicit_ext=explicit_ext,
                        matched_by="tag",
                    )
                    if res:
                        return res

    return None


def _iter_files_prioritized(roots: list[Path], max_depth: int = 5) -> list[Path]:
    found: list[Path] = []
    seen: set[Path] = set()
    for root in roots:
        if not root.is_dir():
            continue
        root_resolved = root.resolve()
        # Walk with bounded depth
        for dirpath, dirnames, filenames in os.walk(root_resolved):
            cur = Path(dirpath)
            rel_parts = cur.relative_to(root_resolved).parts
            if len(rel_parts) >= max_depth:
                dirnames[:] = []
            else:
                dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIR_NAMES and not d.startswith("."))
            for fn in sorted(filenames):
                if fn.startswith("."):
                    continue
                fp = cur / fn
                if fp not in seen:
                    seen.add(fp)
                    found.append(fp)
    return found


def _score_disk_candidate(
    fp: Path,
    query: str,
    category: str | None,
    prefer_format: str,
) -> tuple[int, str] | None:
    q_raw = query.strip()
    q_lower = q_raw.lower()
    q_path = Path(q_raw)
    has_ext = bool(q_path.suffix) and len(q_path.suffix) <= 6
    q_stem = (q_path.stem if has_ext else q_raw).lower()
    q_stem_norm = _norm_key(q_stem)
    q_tokens = _tokenize(q_stem)

    fn_lower = fp.name.lower()
    stem_lower = fp.stem.lower()
    stem_norm = _norm_key(fp.stem)
    ext = fp.suffix.lower()
    pref_ext = "." + prefer_format.lstrip(".").lower()

    # Exact filename match
    if fn_lower == q_lower:
        return (1000, "exact_filename")

    # Exact stem match
    if stem_lower == q_stem or stem_norm == q_stem_norm:
        score = 850
        if has_ext and ext == q_path.suffix.lower():
            score += 100
        elif ext == pref_ext:
            score += 40
        if category and ext in CATEGORY_EXTS.get(category, set()):
            score += 20
        return (score, "exact_stem")

    # If user passed a specific filename with extension, don't fuzzy-match unrelated extensions
    if has_ext and ext != q_path.suffix.lower():
        return None

    # Token / substring match
    if not q_tokens:
        return None

    haystack_tokens = set(_tokenize(fp.stem))
    if all(tok in haystack_tokens for tok in q_tokens):
        score = 600 - abs(len(haystack_tokens) - len(q_tokens)) * 10
        if ext == pref_ext:
            score += 25
        if category and ext in CATEGORY_EXTS.get(category, set()):
            score += 35
        return (score, "token_match")

    if len(q_stem_norm) >= 4 and q_stem_norm in stem_norm:
        score = 450
        if ext == pref_ext:
            score += 20
        if category and ext in CATEGORY_EXTS.get(category, set()):
            score += 30
        return (score, "substring_match")

    return None


def _resolve_tier2(
    query: str,
    category: str | None,
    project_dir: str | Path | None,
    prefer_format: str,
) -> dict[str, Any] | None:
    if not project_dir:
        return None
    pdir = Path(project_dir).expanduser().resolve()
    if not pdir.is_dir():
        return None

    # Direct relative path inside project_dir
    direct = (pdir / query).resolve()
    if direct.is_file() and str(direct).startswith(str(pdir)):
        return {
            "found": True,
            "tier": 2,
            "source": "project_dir",
            "matched_by": "direct_path",
            "category": category or _guess_category(direct),
            "id": direct.stem,
            "name": direct.name,
            "path": str(direct),
            "relative_path": str(direct.relative_to(pdir)),
            "format": direct.suffix.lstrip(".").lower(),
            "alternates": _find_sibling_alternates(direct),
        }

    search_roots = [pdir / "assets", pdir / "resources", pdir]
    files = _iter_files_prioritized(search_roots, max_depth=4)
    best: tuple[int, str, Path] | None = None
    for fp in files:
        scored = _score_disk_candidate(fp, query, category, prefer_format)
        if scored is None:
            continue
        score, matched_by = scored
        # Slight boost for assets/ or resources/ subdirectory
        rel_str = str(fp.relative_to(pdir))
        if rel_str.startswith("assets/") or rel_str.startswith("resources/"):
            score += 15
        if best is None or score > best[0]:
            best = (score, matched_by, fp)

    if best is None:
        return None

    _, matched_by, fp = best
    return {
        "found": True,
        "tier": 2,
        "source": "project_dir",
        "matched_by": matched_by,
        "category": category or _guess_category(fp),
        "id": fp.stem,
        "name": fp.name,
        "path": str(fp),
        "relative_path": str(fp.relative_to(pdir)),
        "format": fp.suffix.lstrip(".").lower(),
        "alternates": _find_sibling_alternates(fp),
    }


def _resolve_tier3(
    query: str,
    category: str | None,
    prefer_format: str,
    tnedit_root: str | Path | None = None,
) -> dict[str, Any] | None:
    root = Path(tnedit_root).expanduser().resolve() if tnedit_root else DEFAULT_TNEDIT_ROOT
    if not root.is_dir():
        return None

    subdirs = TNEDIT_SUBDIRS.get(category, TNEDIT_SUBDIRS[None])
    search_roots = [root / sd for sd in subdirs if (root / sd).is_dir()]
    if not search_roots:
        search_roots = [root]

    files = _iter_files_prioritized(search_roots, max_depth=5)
    best: tuple[int, str, Path] | None = None
    for fp in files:
        if category and fp.suffix.lower() not in CATEGORY_EXTS.get(category, set()):
            # Still allow exact filename match across extensions
            if fp.name.lower() != query.strip().lower():
                continue
        scored = _score_disk_candidate(fp, query, category, prefer_format)
        if scored is None:
            continue
        score, matched_by = scored
        if best is None or score > best[0]:
            best = (score, matched_by, fp)

    if best is None:
        return None

    _, matched_by, fp = best
    return {
        "found": True,
        "tier": 3,
        "source": "tnedit",
        "matched_by": matched_by,
        "category": category or _guess_category(fp),
        "id": fp.stem,
        "name": fp.name,
        "path": str(fp),
        "relative_path": str(fp.relative_to(root)),
        "format": fp.suffix.lstrip(".").lower(),
        "alternates": _find_sibling_alternates(fp),
    }


def _guess_category(fp: Path) -> str:
    ext = fp.suffix.lower()
    if ext in CATEGORY_EXTS["sfx"]:
        return "sfx"
    if ext == ".svg":
        return "svg"
    if ext == ".json":
        return "templates"
    return "icons"


def _find_sibling_alternates(fp: Path) -> dict[str, str]:
    alts: dict[str, str] = {}
    for ext in (".png", ".svg", ".webp"):
        cand = fp.with_suffix(ext)
        if cand.is_file():
            alts[ext.lstrip(".")] = str(cand)
    return alts


def resolve_asset(
    name: str,
    category: str | None = None,
    project_dir: str | Path | None = None,
    prefer_format: str = "png",
    tnedit_root: str | Path | None = None,
) -> dict[str, Any]:
    """Resolve an asset across Tier 1 (skill/resources) -> Tier 2 (project_dir) -> Tier 3 (TNEDIT)."""
    query = (name or "").strip()
    cat = _normalize_category(category)

    # Support shorthand "category:id" like "icons:check-circle" or "sfx:ui-pop"
    if ":" in query and not Path(query).is_absolute():
        prefix, rest = query.split(":", 1)
        norm_pref = _normalize_category(prefix)
        if norm_pref in VALID_CATEGORIES and rest.strip():
            cat = cat or norm_pref
            query = rest.strip()

    searched_tiers: list[str] = []

    # Tier 1: skill/resources/
    searched_tiers.append("skill_resources")
    t1 = _resolve_tier1(query, cat, prefer_format)
    if t1 is not None:
        return t1

    # Tier 2: project_dir
    if project_dir:
        searched_tiers.append("project_dir")
        t2 = _resolve_tier2(query, cat, project_dir, prefer_format)
        if t2 is not None:
            return t2

    # Tier 3: TNEDIT external library
    effective_tnedit = Path(tnedit_root).expanduser() if tnedit_root else DEFAULT_TNEDIT_ROOT
    if effective_tnedit.is_dir():
        searched_tiers.append("tnedit")
        t3 = _resolve_tier3(query, cat, prefer_format, tnedit_root=effective_tnedit)
        if t3 is not None:
            return t3

    return {
        "found": False,
        "tier": None,
        "source": None,
        "query": name,
        "category": cat,
        "prefer_format": prefer_format,
        "searched_tiers": searched_tiers,
    }


def resolve_emoji(emoji: str, prefer_format: str = "png") -> dict[str, Any]:
    """Resolve an emoji character directly to a bundled icon in resources/icons/."""
    return resolve_asset(emoji, category="icons", prefer_format=prefer_format)


def list_resources(category: str | None = None) -> dict[str, Any]:
    """Return the bundled resources catalog from resources/manifest.json."""
    manifest = _load_manifest()
    cat = _normalize_category(category)
    cats = [cat] if (cat in VALID_CATEGORIES) else list(VALID_CATEGORIES)
    out: dict[str, Any] = {
        "version": manifest.get("version", "3.0"),
        "resources_dir": str(RESOURCES_DIR),
        "counts": {},
    }
    total = 0
    for c in cats:
        items = manifest.get(c, [])
        enriched = []
        for entry in items:
            rel = entry.get("path", "")
            abs_p = (RESOURCES_DIR / rel).resolve() if rel else None
            row = dict(entry)
            row["abs_path"] = str(abs_p) if abs_p else None
            row["exists"] = bool(abs_p and abs_p.is_file())
            enriched.append(row)
        out[c] = enriched
        out["counts"][c] = len(enriched)
        total += len(enriched)
    out["total"] = total
    if cat is None or cat == "icons":
        out["emoji_aliases"] = manifest.get("emoji_aliases", {})
    return out


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="3-Tier Asset Resolver for effectcraft-saas-motion v11.0.0 (skill/resources -> project_dir -> TNEDIT)"
    )
    p.add_argument("--name", help="Asset ID, filename, tag, or shorthand 'category:id'")
    p.add_argument("--category", choices=list(VALID_CATEGORIES), help="Optional asset category filter")
    p.add_argument("--emoji", help="Resolve an emoji alias (e.g. '✅') to a bundled icon")
    p.add_argument("--project-dir", help="Tier 2 project directory containing assets/ or resources/")
    p.add_argument("--format", dest="prefer_format", default="png", choices=["png", "svg"], help="Preferred icon format (default: png)")
    p.add_argument("--tnedit-root", help=f"Override Tier 3 TNEDIT root (default: {DEFAULT_TNEDIT_ROOT})")
    p.add_argument("--list", action="store_true", help="List all bundled assets in resources/manifest.json")
    p.add_argument("--path-only", action="store_true", help="Print only the resolved absolute file path")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.list:
        data = list_resources(category=args.category)
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0

    if args.emoji:
        result = resolve_emoji(args.emoji, prefer_format=args.prefer_format)
    elif args.name:
        result = resolve_asset(
            args.name,
            category=args.category,
            project_dir=args.project_dir,
            prefer_format=args.prefer_format,
            tnedit_root=args.tnedit_root,
        )
    else:
        parser.print_help()
        return 2

    if args.path_only:
        if result.get("found"):
            print(result["path"])
            return 0
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("found") else 1


if __name__ == "__main__":
    sys.exit(main())
