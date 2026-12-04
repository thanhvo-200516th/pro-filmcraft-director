#!/usr/bin/env python3
"""font_vietnamese_guard.py — Pro FilmCraft Director v9.5.0 Pure-Python 134/134 Vietnamese Font Guard.

Capabilities:
1. Pure-Python binary TrueType/OpenType (`sfnt` / `OTTO` / `ttcf`) `cmap` Format 4 & Format 12
   parser verifying ALL 134/134 precomposed Vietnamese NFC characters (`ăâđêôơưĂÂĐÊÔƠƯ` + all 5 tones
   across all 12 Vietnamese vowels, upper & lower case) with ZERO `fontTools` dependency.
2. Blacklists broken / non-Vietnamese / fragile fonts (`Anton`, `Bebas Neue`, `Great Vibes`,
   `Instrument Serif`, `Satisfy`, `Pinyon Script`, `Signora`, `Bodoni`, `TF Whispers`,
   un-localized `Poppins` / `AbrilFatface-Regular`, icon/dingbat fonts).
3. Dynamic discovery across `~/.local/share/fonts` and `/usr/share/fonts` (zero hardcoded user
   paths) + deterministic offline `file://` `@font-face` CSS generator for Headless Chrome.
"""
from __future__ import annotations

import argparse
import functools
import json
import os
import re
import struct
import sys
import unicodedata
from pathlib import Path
from typing import Any, Sequence

# ---------------------------------------------------------------------------
# 1. Exact 134/134 Precomposed Vietnamese NFC Codepoint Constitution
# ---------------------------------------------------------------------------
VN_UNTONED_SPECIAL: str = "ăâđêôơưĂÂĐÊÔƠƯ"  # 14 chars
VN_TONED_VOWELS: str = (
    "áàảãạÁÀẢÃẠ"  # a (10)
    "ắằẳẵặẮẰẲẴẶ"  # ă (10)
    "ấầẩẫậẤẦẨẪẬ"  # â (10)
    "éèẻẽẹÉÈẺẼẸ"  # e (10)
    "ếềểễệẾỀỂỄỆ"  # ê (10)
    "íìỉĩịÍÌỈĨỊ"  # i (10)
    "óòỏõọÓÒỎÕỌ"  # o (10)
    "ốồổỗộỐỒỔỖỘ"  # ô (10)
    "ớờởỡợỚỜỞỠỢ"  # ơ (10)
    "úùủũụÚÙỦŨỤ"  # u (10)
    "ứừửữựỨỪỬỮỰ"  # ư (10)
    "ýỳỷỹỵÝỲỶỸỴ"  # y (10)
)  # 120 chars -> 14 + 120 = 134 precomposed Vietnamese NFC chars

VN_134_CHARS: str = unicodedata.normalize("NFC", VN_UNTONED_SPECIAL + VN_TONED_VOWELS)
VN_134_CODEPOINTS: frozenset[int] = frozenset(ord(ch) for ch in VN_134_CHARS)
assert len(VN_134_CHARS) == 134 and len(VN_134_CODEPOINTS) == 134

BASIC_ASCII_ALNUM_CPS: frozenset[int] = frozenset(
    ord(c) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
)

# ---------------------------------------------------------------------------
# 2. Broken / Non-Vietnamese Font Hard-Blacklist
# ---------------------------------------------------------------------------
_HARD_BLACKLIST_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bbebas(?:\s*neue)?\b|bebasneue", re.I), "Bebas/Bebas Neue breaks Vietnamese diacritics"),
    (re.compile(r"(?:^|[^a-z])anton(?:[-_ ]regular|\b)", re.I), "Anton drops/breaks compound Vietnamese tones"),
    (re.compile(r"instrument\s*serif|instrumentserif", re.I), "Instrument Serif lacks full Vietnamese glyphs"),
    (re.compile(r"great\s*vibes|greatvibes", re.I), "Great Vibes fragile loops & poor Vietnamese legibility"),
    (re.compile(r"\bsatisfy\b", re.I), "Satisfy lacks full Vietnamese diacritic support"),
    (re.compile(r"pinyon\s*script|pinyonscript", re.I), "Pinyon Script hairline calligraphy breaks on mobile"),
    (re.compile(r"\bsignora\b|\bbodoni\b", re.I), "Extreme hairline serif contrast fails on mobile video"),
    (re.compile(r"tf[\s_-]*whispers|\bwhispers\b", re.I), "TF Whispers thin strokes break Vietnamese marks"),
    (re.compile(r"abril\s*fatface[-_ ]*regular|abrilfatface[-_ ]*regular", re.I), "Un-localized AbrilFatface-Regular"),
    (re.compile(r"birds\s*of\s*paradise|\bavante\b|mytupi", re.I), "Partial Vietnamese coverage font"),
    (re.compile(r"ornament|dingbat|nettoicons|\bicons?\b|symbol|emoji|webdings|wingdings", re.I), "Non-text icon/symbol font"),
    (re.compile(r"\bcaveat\b|\bvirgil\b|lxgwwenkai", re.I), "Non-Vietnamese subset font"),
)
_LOCALIZED_PREFIX_RE = re.compile(r"(?:\bsvn\b|\b1ftv\b|\bdfvn\b|\butm\b|\bvn[-_ ])", re.I)
_RAW_POPPINS_RE = re.compile(r"\bpoppins\b", re.I)


def normalize_vn_text(text: str) -> str:
    """Normalize Vietnamese text to precomposed Unicode NFC and strip zero-width chars."""
    return unicodedata.normalize("NFC", str(text).replace("\u200b", "").replace("\ufeff", ""))


def check_font_blacklist(
    font_path: str | Path,
    family_name: str = "",
    full_name: str = "",
) -> tuple[bool, str | None]:
    """Return `(is_blacklisted, reason)` against known broken Vietnamese fonts."""
    p = Path(font_path)
    probe = normalize_vn_text(f"{p.stem} | {family_name} | {full_name}")
    for pat, reason in _HARD_BLACKLIST_RULES:
        if pat.search(probe):
            return True, reason
    if _RAW_POPPINS_RE.search(probe) and not _LOCALIZED_PREFIX_RE.search(probe):
        return True, "Raw un-localized Poppins banned for Vietnamese"
    return False, None


# ---------------------------------------------------------------------------
# 3. Pure-Python Binary SFNT (`cmap` Format 4/12 & `name`) Parser
# ---------------------------------------------------------------------------
def _read_sfnt_tables(data: bytes, face_index: int = 0) -> dict[bytes, tuple[int, int]]:
    if len(data) < 12:
        raise ValueError("File too small to be a valid TrueType/OpenType font")
    magic = data[:4]
    base_offset = 0
    if magic == b"ttcf":
        if len(data) < 16:
            raise ValueError("Truncated TTC header")
        _, _, num_fonts = struct.unpack_from(">HHI", data, 4)
        if num_fonts == 0 or face_index >= num_fonts:
            raise ValueError(f"Invalid TTC face_index {face_index}")
        (base_offset,) = struct.unpack_from(">I", data, 12 + 4 * face_index)
        if base_offset + 12 > len(data):
            raise ValueError("Truncated TTC face offset")
        magic = data[base_offset : base_offset + 4]
    if magic not in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"typ1"):
        raise ValueError(f"Unsupported SFNT magic: {magic!r}")
    num_tables = struct.unpack_from(">H", data, base_offset + 4)[0]
    rec_pos = base_offset + 12
    if rec_pos + num_tables * 16 > len(data):
        raise ValueError("Truncated SFNT table directory")
    tables: dict[bytes, tuple[int, int]] = {}
    for i in range(num_tables):
        tag, _csum, offset, length = struct.unpack_from(">4sIII", data, rec_pos + i * 16)
        if offset + length <= len(data):
            tables[tag] = (offset, length)
    return tables


def _parse_cmap_format4(data: bytes, sub_offset: int) -> set[int]:
    if sub_offset + 14 > len(data):
        return set()
    fmt, length, _lang, seg_count_x2 = struct.unpack_from(">HHHH", data, sub_offset)
    if fmt != 4 or seg_count_x2 < 2:
        return set()
    seg_count = seg_count_x2 // 2
    if sub_offset + 16 + 8 * seg_count > len(data):
        return set()
    sub_end = min(len(data), sub_offset + length) if length >= 16 else len(data)
    end_codes = struct.unpack_from(f">{seg_count}H", data, sub_offset + 14)
    start_codes = struct.unpack_from(f">{seg_count}H", data, sub_offset + 16 + 2 * seg_count)
    id_deltas = struct.unpack_from(f">{seg_count}h", data, sub_offset + 16 + 4 * seg_count)
    iro_base = sub_offset + 16 + 6 * seg_count
    id_range_offsets = struct.unpack_from(f">{seg_count}H", data, iro_base)

    cps: set[int] = set()
    for i in range(seg_count):
        sc, ec = start_codes[i], end_codes[i]
        if sc > ec or (sc == 0xFFFF and ec == 0xFFFF):
            continue
        delta, ro = id_deltas[i], id_range_offsets[i]
        if ro == 0:
            for cp in range(sc, ec + 1):
                if ((cp + delta) & 0xFFFF) != 0:
                    cps.add(cp)
        else:
            iro_item = iro_base + 2 * i
            for cp in range(sc, ec + 1):
                gpos = iro_item + ro + 2 * (cp - sc)
                if gpos + 2 <= sub_end:
                    (gid,) = struct.unpack_from(">H", data, gpos)
                    if gid != 0 and ((gid + delta) & 0xFFFF) != 0:
                        cps.add(cp)
    return cps


def _parse_cmap_format12(data: bytes, sub_offset: int, max_cp: int = 0x2FFFF) -> set[int]:
    if sub_offset + 16 > len(data):
        return set()
    fmt, _res, length, _lang, num_groups = struct.unpack_from(">HHIII", data, sub_offset)
    if fmt != 12:
        return set()
    grp_pos = sub_offset + 16
    sub_end = min(len(data), sub_offset + length) if length >= 16 else len(data)
    cps: set[int] = set()
    for i in range(num_groups):
        p = grp_pos + i * 12
        if p + 12 > sub_end:
            break
        start_cc, end_cc, start_gid = struct.unpack_from(">III", data, p)
        if start_cc > end_cc or start_cc > max_cp:
            continue
        hi_cc = min(end_cc, max_cp)
        lo_cc = start_cc + 1 if start_gid == 0 else start_cc
        if hi_cc >= lo_cc:
            cps.update(range(lo_cc, hi_cc + 1))
    return cps


def _parse_name_table(data: bytes, name_offset: int, name_length: int) -> dict[int, str]:
    end = min(len(data), name_offset + name_length)
    if name_offset + 6 > end:
        return {}
    _fmt, count, str_offset = struct.unpack_from(">HHH", data, name_offset)
    storage_base = name_offset + str_offset
    rec_base = name_offset + 6
    names: dict[int, str] = {}
    prios: dict[int, int] = {}
    for i in range(count):
        rp = rec_base + i * 12
        if rp + 12 > end:
            break
        plat_id, enc_id, lang_id, name_id, length, offset = struct.unpack_from(">HHHHHH", data, rp)
        if name_id not in (1, 2, 4, 6, 16, 17):
            continue
        sp = storage_base + offset
        if sp + length > end:
            continue
        raw = data[sp : sp + length]
        prio, decoded = 0, ""
        try:
            if plat_id == 3 and enc_id in (1, 10):
                decoded = raw.decode("utf-16-be", errors="ignore").strip("\x00").strip()
                prio = 3 if lang_id == 0x0409 else 2
            elif plat_id == 0:
                decoded = raw.decode("utf-16-be", errors="ignore").strip("\x00").strip()
                prio = 2
            elif plat_id == 1 and enc_id == 0:
                decoded = raw.decode("mac_roman", errors="ignore").strip("\x00").strip()
                prio = 1
        except Exception:
            continue
        if decoded and prio > prios.get(name_id, 0):
            names[name_id] = normalize_vn_text(decoded)
            prios[name_id] = prio
    return names


@functools.lru_cache(maxsize=1024)
def _extract_cmap_codepoints(font_path_str: str) -> frozenset[int]:
    data = Path(font_path_str).read_bytes()
    tables = _read_sfnt_tables(data, face_index=0)
    if b"cmap" not in tables:
        return frozenset()
    cmap_off, cmap_len = tables[b"cmap"]
    cmap_end = min(len(data), cmap_off + cmap_len)
    if cmap_off + 4 > cmap_end:
        return frozenset()
    _ver, num_sub = struct.unpack_from(">HH", data, cmap_off)
    cps: set[int] = set()
    for i in range(num_sub):
        ep = cmap_off + 4 + i * 8
        if ep + 8 > cmap_end:
            break
        plat_id, enc_id, rel_off = struct.unpack_from(">HHI", data, ep)
        if not (plat_id == 0 or (plat_id == 3 and enc_id in (1, 10))):
            continue
        sub_pos = cmap_off + rel_off
        if sub_pos + 2 > cmap_end:
            continue
        (sub_fmt,) = struct.unpack_from(">H", data, sub_pos)
        if sub_fmt == 4:
            cps |= _parse_cmap_format4(data, sub_pos)
        elif sub_fmt == 12:
            cps |= _parse_cmap_format12(data, sub_pos)
    return frozenset(cps)


# ---------------------------------------------------------------------------
# 4. Public Verification, Discovery & Offline @font-face CSS API
# ---------------------------------------------------------------------------
def font_family_names(font_path: str | Path) -> list[str]:
    """v10.0.2 R8b: the distinct family names a renderer may report for a font file, in order: typographic family (name ID 16),
    legacy family (ID 1, e.g. 'Be Vietnam Pro ExtraBold' for a static weight) and full name (ID 4). OSError / ValueError when the
    file is unreadable or not an sfnt font."""
    data = Path(font_path).expanduser().read_bytes()
    tables = _read_sfnt_tables(data, face_index=0)
    names = _parse_name_table(data, *tables[b"name"]) if b"name" in tables else {}
    out: list[str] = []
    for nid in (16, 1, 4):
        v = names.get(nid)
        if v and v not in out:
            out.append(v)
    return out


def verify_font_vietnamese_134(font_path: str | Path) -> dict[str, Any]:
    """Verify a `.ttf`/`.otf`/`.ttc` font file for exact 134/134 Vietnamese NFC `cmap` coverage."""
    p = Path(font_path).expanduser()
    res: dict[str, Any] = {
        "path": str(p),
        "filename": p.name,
        "family": p.stem,
        "style": "Regular",
        "full_name": p.stem,
        "vn_supported_count": 0,
        "vn_total_required": 134,
        "cmap_134_complete": False,
        "basic_ascii_complete": False,
        "missing_vn_sample": [],
        "blacklisted": False,
        "blacklist_reason": None,
        "verified_safe": False,
        "error": None,
    }
    try:
        data = p.read_bytes()
        tables = _read_sfnt_tables(data, face_index=0)
        names = _parse_name_table(data, *tables[b"name"]) if b"name" in tables else {}
        family = names.get(16) or names.get(1) or p.stem
        style = names.get(17) or names.get(2) or "Regular"
        full_name = names.get(4) or f"{family} {style}".strip()
        res.update({"family": family, "style": style, "full_name": full_name})

        is_bl, bl_reason = check_font_blacklist(p, family, full_name)
        res["blacklisted"] = is_bl
        res["blacklist_reason"] = bl_reason

        cps = _extract_cmap_codepoints(str(p.resolve()))
        present_vn = VN_134_CODEPOINTS & cps
        missing_vn = sorted(VN_134_CODEPOINTS - cps)
        res["vn_supported_count"] = len(present_vn)
        res["cmap_134_complete"] = len(present_vn) == 134
        res["basic_ascii_complete"] = BASIC_ASCII_ALNUM_CPS.issubset(cps)
        res["missing_vn_sample"] = [chr(c) for c in missing_vn[:12]]
        res["verified_safe"] = bool(
            res["cmap_134_complete"] and res["basic_ascii_complete"] and not is_bl
        )
    except Exception as exc:
        res["error"] = f"{type(exc).__name__}: {exc}"
    return res


def _infer_weight_style(filename: str, style_name: str) -> tuple[str, str]:
    probe = f"{filename} {style_name}".lower()
    is_italic = "italic" in probe or "oblique" in probe
    css_style = "italic" if is_italic else "normal"
    if "[wght]" in probe or "variable" in probe:
        return "100 900", css_style
    if "black" in probe or "heavy" in probe:
        return "900", css_style
    if "extrabold" in probe or "extra-bold" in probe or "extra_bold" in probe or "ultrabold" in probe:
        return "800", css_style
    if "semibold" in probe or "semi-bold" in probe or "demibold" in probe:
        return "600", css_style
    if "bold" in probe:
        return "700", css_style
    if "medium" in probe:
        return "500", css_style
    if "extralight" in probe or "ultralight" in probe or "thin" in probe:
        return "200", css_style
    if "light" in probe:
        return "300", css_style
    return "400", css_style


def _filename_matches_family(fname: str, family: str) -> bool:
    fn_clean = re.sub(r"[^a-z0-9]", "", fname.lower())
    fam_clean = re.sub(r"[^a-z0-9]", "", family.lower())
    return bool(fam_clean) and fam_clean in fn_clean


@functools.lru_cache(maxsize=8)
def _discover_verified_vn_fonts_cached(roots_tuple: tuple[str, ...]) -> tuple[tuple[str, str], ...]:
    verified: dict[str, str] = {}
    seen_paths: set[str] = set()
    valid_exts = {".ttf", ".otf", ".ttc"}

    for root_str in roots_tuple:
        root = Path(root_str)
        if not root.is_dir():
            continue
        for dirpath, _dirnames, filenames in os.walk(root):
            for fname in sorted(filenames):
                ext = Path(fname).suffix.lower()
                if ext not in valid_exts:
                    continue
                fpath = Path(dirpath) / fname
                rstr = str(fpath.resolve())
                if rstr in seen_paths:
                    continue
                seen_paths.add(rstr)
                # Fast pre-filter on filename blacklist before reading binary cmap
                bl_fast, _ = check_font_blacklist(fpath)
                if bl_fast:
                    continue
                info = verify_font_vietnamese_134(fpath)
                if not info["verified_safe"]:
                    continue
                fam = info["family"]
                style = info["style"]
                full_key = f"{fam} {style}".strip() if style and style.lower() != "regular" else fam
                fn_match = _filename_matches_family(fname, fam)
                if full_key not in verified or (fn_match and not _filename_matches_family(Path(verified[full_key]).name, fam)):
                    verified[full_key] = rstr
                # Also index canonical family key (prefer filename-consistent Regular/Variable)
                prev_fam = verified.get(fam)
                if prev_fam is None:
                    verified[fam] = rstr
                else:
                    prev_match = _filename_matches_family(Path(prev_fam).name, fam)
                    is_pref_weight = "regular" in style.lower() or "medium" in style.lower() or "[wght]" in fname.lower()
                    if (fn_match and not prev_match) or (fn_match == prev_match and is_pref_weight):
                        verified[fam] = rstr
    return tuple(verified.items())


def discover_verified_vn_fonts(
    search_dirs: Sequence[str | Path] | None = None,
) -> dict[str, str]:
    """Scan user & system font dirs dynamically and return `{font_key: abs_path}` for 134/134 safe VN fonts."""
    if search_dirs is None:
        roots = (
            str(Path.home() / ".local" / "share" / "fonts"),
            "/usr/share/fonts",
        )
    else:
        roots = tuple(str(Path(d).expanduser()) for d in search_dirs)
    return dict(_discover_verified_vn_fonts_cached(roots))


_CURATED_FAMILIES: tuple[str, ...] = (
    "Be Vietnam Pro",
    "Montserrat",
    "Inter",
    "SF Pro Display",
    "SVN-Aaron Script",
    "DFVN West West",
    "JetBrains Mono",
    "Liga SFMono Nerd Font",
    "DejaVu Sans",
    "Noto Sans",
)


def build_offline_font_face_css(
    verified_fonts: dict[str, str] | None = None,
) -> str:
    """Emit offline `file://` `@font-face` CSS rules strictly for verified 134/134 Vietnamese fonts."""
    fonts_map = verified_fonts if verified_fonts is not None else discover_verified_vn_fonts()
    rules: list[str] = []
    emitted: set[tuple[str, str, str]] = set()

    # Collect curated families first (all weight/style variants), then up to 24 extra verified fonts
    ordered_items: list[tuple[str, str]] = []
    curated_low = tuple(f.lower() for f in _CURATED_FAMILIES)
    for k, pstr in fonts_map.items():
        if any(k.lower().startswith(cf) for cf in curated_low):
            ordered_items.append((k, pstr))
    for k, pstr in fonts_map.items():
        if not any(k.lower().startswith(cf) for cf in curated_low):
            ordered_items.append((k, pstr))
            if len(ordered_items) >= 80:
                break

    for _key, path_str in ordered_items:
        p = Path(path_str)
        if not p.is_file():
            continue
        info = verify_font_vietnamese_134(p)
        if not info["verified_safe"]:
            continue
        fam = info["family"].replace("'", "\\'")
        weight, style = _infer_weight_style(p.name, info["style"])
        sig = (fam, weight, style)
        if sig in emitted:
            continue
        emitted.add(sig)
        fmt = "opentype" if p.suffix.lower() == ".otf" else "truetype"
        rules.append(
            f"@font-face {{ font-family: '{fam}'; src: url('{p.as_uri()}') format('{fmt}'); "
            f"font-weight: {weight}; font-style: {style}; font-display: block; }}"
        )
    return "\n".join(rules)


# ---------------------------------------------------------------------------
# 5. Self-Test & CLI
# ---------------------------------------------------------------------------
def run_self_test() -> dict[str, Any]:
    errors: list[str] = []
    src = Path(__file__).resolve().read_text(encoding="utf-8")
    home_probe = "/" + "home" + "/" + "thanh"
    if home_probe in src:
        errors.append("Hardcoded user home path found in source")

    if len(VN_134_CODEPOINTS) != 134:
        errors.append(f"Expected 134 VN codepoints, got {len(VN_134_CODEPOINTS)}")

    # Verify blacklist catches broken fonts
    for bad_name in ("Anton-Regular.ttf", "BebasNeue-Regular.ttf", "GreatVibes-Regular.ttf", "InstrumentSerif-Regular.ttf"):
        is_bl, _ = check_font_blacklist(bad_name)
        if not is_bl:
            errors.append(f"Blacklist failed to block {bad_name}")

    discovered = discover_verified_vn_fonts()
    if len(discovered) < 3:
        errors.append(f"Expected >= 3 verified Vietnamese fonts on host, got {len(discovered)}")

    # Re-verify a sample of discovered fonts have exact 134/134 coverage
    checked_sample: list[dict[str, Any]] = []
    for k, pstr in list(discovered.items())[:8]:
        v = verify_font_vietnamese_134(pstr)
        if not v["verified_safe"] or v["vn_supported_count"] != 134:
            errors.append(f"Discovered font failed re-verify: {k} -> {v}")
        checked_sample.append({"key": k, "family": v["family"], "vn_count": v["vn_supported_count"]})

    css = build_offline_font_face_css(discovered)
    if "@font-face" not in css or "file://" not in css:
        errors.append("build_offline_font_face_css did not emit file:// @font-face rules")
    if re.search(r"https?://", css, re.I):
        errors.append("External HTTP URL leaked into @font-face CSS")

    return {
        "ok": len(errors) == 0,
        "vn_required_codepoints": len(VN_134_CODEPOINTS),
        "discovered_count": len(discovered),
        "css_rule_count": css.count("@font-face"),
        "sample_verified": checked_sample,
        "errors": errors,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pro FilmCraft Director v11.0.0 — 134/134 Vietnamese Font Guard")
    parser.add_argument("--self-test", action="store_true", help="Run pure-Python cmap & blacklist self-test")
    parser.add_argument("--verify", type=str, default=None, help="Verify a single .ttf/.otf/.ttc font path")
    parser.add_argument("--discover", action="store_true", help="List discovered verified 134/134 Vietnamese fonts")
    args = parser.parse_args(argv)

    if args.self_test:
        rep = run_self_test()
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0 if rep["ok"] else 1
    if args.verify:
        print(json.dumps(verify_font_vietnamese_134(args.verify), indent=2, ensure_ascii=False))
        return 0
    if args.discover:
        print(json.dumps(discover_verified_vn_fonts(), indent=2, ensure_ascii=False))
        return 0
    print(json.dumps({"usage": "Run with --self-test, --verify <font_path>, or --discover"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
