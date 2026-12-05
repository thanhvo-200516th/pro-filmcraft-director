#!/usr/bin/env python3
"""Deterministic HTML/CSS/WAAPI alpha overlay renderer (v12.4) aligned 1:1 with Bible & brain/05_emotional_editing_dna.md.

v12.4 Senior Editor upgrades:
- True choreographed WAAPI Headline Entrances (280-380ms, word stagger +120-150ms, overshoot/blur-snap/clip-path),
  continuous breathing drift (scale 1.0->1.038), 140ms smooth exit, +18% headline scale, and >= 42px card clearance.
- 3-Punch Sequential Polarity Cut (`Giả Trân` -> `Bóng Bẩy` -> `Nhựa`) anchored to Whisper word timestamps on Paper 1.mp4.
- Clean editorial light-paper subtitle (deep indigo #4338CA + editorial underline/highlighter wash, zero clunky glass box).
- 140ms smooth exit animation on Polaroid Fan-3; removed placeholder `Video Mẫu` badge from B01.
- Caption pagination hygiene: splits cleanly after punctuation and forbids dangling words (`hiện`, `tại`, `mà`, `và`, ...).
- Emits `visual_events.json` (`--events-out`) for 3-tier Event-Driven Micro-Sync SFX in `audio_designer.py`.
"""
from __future__ import annotations

import argparse
import base64
import html
import io
import json
import re
import subprocess
import tempfile
import time
import unicodedata
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
FONTS_DIR = SKILL_ROOT / "styles" / "_fonts"
CHROME_BIN = "/usr/bin/google-chrome"

COMPOUND_PHRASES: tuple[tuple[str, ...], ...] = (
    ("ảnh", "sản", "phẩm"),
    ("video", "sản", "phẩm"),
    ("bàn", "làm", "việc"),
    ("bộ", "câu", "prompt"),
    ("sản", "phẩm"),
    ("chụp", "vội"),
    ("hiện", "đang"),
    ("đang", "làm"),
    ("bọn", "mình"),
    ("phía", "trên"),
    ("phía", "dưới"),
    ("phòng", "ban"),
    ("không", "thật"),
    ("tất", "nhiên"),
    ("rất", "nhiều"),
    ("kết", "cấu"),
    ("khách", "hàng"),
    ("chuyển", "động"),
    ("ánh", "sáng"),
    ("bóng", "bẩy"),
    ("giả", "trân"),
    ("khuyết", "điểm"),
    ("ống", "kính"),
    ("điện", "ảnh"),
    ("bình", "luận"),
    ("xưởng", "media"),
    ("overpowers", "agency"),
)

# Words forbidden at the end of a caption page (never leave dangling modifiers/prepositions like "hiện", "tại", "mà")
DANGLING_END_WORDS: set[str] = {
    "hiện", "đang", "tại", "mà", "và", "là", "của", "để", "cho", "vừa", "rất", "bị", "với", "từ", "nhưng",
}

POWER_PHRASES: tuple[tuple[str, ...], ...] = (
    ("giả", "trân"),
    ("bóng", "bẩy"),
    ("chụp", "vội"),
    ("sản", "phẩm"),
    ("overpowers", "agency"),
    ("ánh", "sáng"),
    ("kết", "cấu"),
    ("ống", "kính"),
    ("điện", "ảnh"),
    ("khách", "hàng"),
    ("bình", "luận"),
    ("không", "thật"),
    ("xưởng", "media"),
)
POWER_WORDS: set[str] = {
    "ai", "video", "nhựa", "media", "agency", "studio", "prompt", "logo",
    "bước", "nhanh", "thật", "thành", "chụp", "tạo", "khóa", "bệnh", "đẹp",
    "mượt", "chuẩn", "khác", "cực", "đắt", "dựng", "biến", "gửi",
}
STOP_WORDS: set[str] = {
    "và", "là", "của", "mà", "thì", "có", "rất", "đang", "đây", "phía", "trên",
    "dưới", "cho", "với", "từ", "tại", "một", "những", "các", "bạn", "mình",
    "này", "đó", "để", "nhưng", "lại", "như", "bị", "được", "rồi", "vào", "ra",
    "nhé", "vậy", "thôi", "hiện", "đều", "lên", "xuống", "bọn", "họ", "nó", "gì",
}

# Known multi-punch Vietnamese sequences for Polarity Cut word-timestamp choreography
POLARITY_PUNCH_TARGETS: tuple[tuple[tuple[str, ...], str, str, str], ...] = (
    # (norm_tokens, display_label, style_variant, impact_kind)
    (("giả", "trân"), "Giả Trân", "rapid_swap", "boom"),
    (("bóng", "bẩy"), "Bóng Bẩy", "italic_punch", "sharp_tick"),
    (("nhựa",), "Nhựa", "heavy_caps_punch", "hit"),
)

STYLE_THEMES: dict[str, dict[str, str]] = {
    "editorial_pinterest": {
        "polarity_bg": "linear-gradient(150deg, #FAFAFA 0%, #F5F3FF 60%, #E9D5FF 100%)",
        "ink_paper": "#141418",
        "ink_paper_active": "#4338CA",
        "ink_dark": "#F8FAFC",
        "ink_inactive": "#CBD5E1",
        "accent_glow": "#C4B5FD",
        "accent_sub": "#FDE68A",
        "paper_card_bg": "#F5F2EB",
        "paper_card_ink": "#18181B",
    },
    "dviet_dark_tutorial": {
        "polarity_bg": "linear-gradient(150deg, #F5F2EB 0%, #EFECE2 100%)",
        "ink_paper": "#18181B",
        "ink_paper_active": "#B45309",
        "ink_dark": "#F8FAFC",
        "ink_inactive": "#CBD5E1",
        "accent_glow": "#FACC15",
        "accent_sub": "#FACC15",
        "paper_card_bg": "#F5F2EB",
        "paper_card_ink": "#18181B",
    },
    "dark_agency_bento": {
        "polarity_bg": "linear-gradient(150deg, #FAFAFA 0%, #F1F5F9 100%)",
        "ink_paper": "#111827",
        "ink_paper_active": "#059669",
        "ink_dark": "#F8FAFC",
        "ink_inactive": "#CBD5E1",
        "accent_glow": "#FFD60A",
        "accent_sub": "#00E5A0",
        "paper_card_bg": "#F8FAFC",
        "paper_card_ink": "#111827",
    },
}


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "")


def _esc(s: str) -> str:
    return html.escape(_nfc(s), quote=True)


def _norm_tok(s: str) -> str:
    return re.sub(r"[^\wÀ-ỹ]+", "", _nfc(s).lower())


def _font_faces_css() -> str:
    base = FONTS_DIR.resolve().as_uri()
    return f"""
    @font-face {{ font-family: 'Be Vietnam Pro'; src: url('{base}/BeVietnamPro-Regular.ttf') format('truetype'); font-weight: 400; font-style: normal; }}
    @font-face {{ font-family: 'Be Vietnam Pro'; src: url('{base}/BeVietnamPro-Medium.ttf') format('truetype'); font-weight: 500; font-style: normal; }}
    @font-face {{ font-family: 'Be Vietnam Pro'; src: url('{base}/BeVietnamPro-SemiBold.ttf') format('truetype'); font-weight: 600; font-style: normal; }}
    @font-face {{ font-family: 'Be Vietnam Pro'; src: url('{base}/BeVietnamPro-Bold.ttf') format('truetype'); font-weight: 700; font-style: normal; }}
    @font-face {{ font-family: 'Be Vietnam Pro'; src: url('{base}/BeVietnamPro-ExtraBold.ttf') format('truetype'); font-weight: 800; font-style: normal; }}
    @font-face {{ font-family: 'Be Vietnam Pro'; src: url('{base}/BeVietnamPro-Black.ttf') format('truetype'); font-weight: 900; font-style: normal; }}
    @font-face {{ font-family: 'Playfair Display'; src: url('{base}/PlayfairDisplay-Variable.ttf') format('truetype'); font-weight: 400 900; font-style: normal; }}
    @font-face {{ font-family: 'Playfair Display'; src: url('{base}/PlayfairDisplay-Italic-Variable.ttf') format('truetype'); font-weight: 400 900; font-style: italic; }}
    @font-face {{ font-family: 'Dancing Script'; src: url('{base}/DancingScript-Variable.ttf') format('truetype'); font-weight: 400 700; font-style: normal; }}
    @font-face {{ font-family: 'Great Vibes'; src: url('{base}/GreatVibes-Regular.ttf') format('truetype'); font-weight: 400; font-style: normal; }}
    """


def extract_polarity_punches(beat: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract sequential Polarity Cut punch words anchored strictly to Whisper word timestamps."""
    if str(beat.get("text_anim_style") or "") != "polarity_rapid_font_swap":
        return []
    b_start = float(beat.get("start_s", 0.0))
    dur_ms = int(round(max(0.5, float(beat.get("duration_s", 2.0))) * 1000.0))
    words = beat.get("words") or []
    norms = [_norm_tok(str(w.get("word", ""))) for w in words]

    hits: list[dict[str, Any]] = []
    for toks, label, variant, impact in POLARITY_PUNCH_TARGETS:
        plen = len(toks)
        for i in range(len(norms) - plen + 1):
            if tuple(norms[i:i + plen]) == toks:
                ws = float(words[i]["start"])
                # For Punch #2 ("bóng bẩy"), pull lead-in back to the start of its modifier phrase ("trông rất là") so Punch #1 never drags late!
                if label == "Bóng Bẩy" and i >= 1:
                    lead_i = i
                    while lead_i > 0 and norms[lead_i - 1] in ("trông", "rất", "là"):
                        lead_i -= 1
                    ws = max(b_start, float(words[lead_i]["start"]) - 0.04)
                rel = max(0, int(round((ws - b_start) * 1000.0)))
                hits.append({
                    "label": label,
                    "variant": variant,
                    "impact": impact,
                    "abs_start_ms": int(round(ws * 1000.0)),
                    "rel_start_ms": rel,
                })
                break

    if hits:
        hits.sort(key=lambda x: x["rel_start_ms"])
        for idx, h in enumerate(hits):
            if idx + 1 < len(hits):
                h["rel_end_ms"] = max(h["rel_start_ms"] + 250, hits[idx + 1]["rel_start_ms"])
            else:
                h["rel_end_ms"] = min(dur_ms - 30, max(h["rel_start_ms"] + 540, dur_ms - 40))
            h["abs_end_ms"] = int(round(b_start * 1000.0)) + h["rel_end_ms"]
        return hits

    # Fallback: single punch from headline_text at keyword_rel_ms
    headline = _nfc(str(beat.get("headline_text") or "")).strip()
    kw_main = headline.split("·")[0].strip().title() if headline else ""
    if not kw_main:
        return []
    rel0 = int(beat.get("keyword_rel_ms", 0))
    rel1 = min(dur_ms, rel0 + 1200)
    return [{
        "label": kw_main,
        "variant": "rapid_swap",
        "impact": "boom",
        "abs_start_ms": int(round(b_start * 1000.0)) + rel0,
        "rel_start_ms": rel0,
        "rel_end_ms": rel1,
        "abs_end_ms": int(round(b_start * 1000.0)) + rel1,
    }]


def _breaks_compound(words: list[dict[str, Any]], split_idx: int) -> bool:
    """Return True if splitting right before `split_idx` would bisect any protected Vietnamese compound phrase."""
    n = len(words)
    if split_idx <= 0 or split_idx >= n:
        return False
    for phrase in COMPOUND_PHRASES:
        plen = len(phrase)
        for start in range(max(0, split_idx - plen + 1), min(split_idx, n - plen + 1)):
            if all(_norm_tok(words[start + k]["word"]) == phrase[k] for k in range(plen)):
                return True
    return False


def _pick_emphasis_indices(page_words: list[dict[str, Any]]) -> set[int]:
    """Select the 1 highest-impact keyword (or 2-word compound) in a caption page for typographic contrast."""
    norms = [_norm_tok(w["w"]) for w in page_words]
    n = len(norms)
    if n == 0:
        return set()
    for ph in POWER_PHRASES:
        plen = len(ph)
        for i in range(n - plen + 1):
            if tuple(norms[i:i + plen]) == ph:
                return set(range(i, i + plen))
    for i, tok in enumerate(norms):
        if tok in POWER_WORDS:
            return {i}
    best_i, best_len = -1, 0
    for i, tok in enumerate(norms):
        if not tok or tok in STOP_WORDS:
            continue
        score = len(tok) + (4 if tok.isdigit() else 0)
        if score > best_len:
            best_len, best_i = score, i
    return {best_i} if best_i >= 0 else set()


def _build_caption_pages(beat: dict[str, Any], target_words: int | None = None) -> list[dict[str, Any]]:
    """Paginate subtitle_text with adaptive cadence, punctuation breaks, and zero dangling end words (`hiện`, `tại`, `mà`)."""
    anim_style = str(beat.get("text_anim_style") or "clean_minimal_caption")
    bid = str(beat.get("beat_id") or "").upper()
    is_fast_cadence = (anim_style in ("blur_in_glow", "multi_size_editorial_stack", "polarity_rapid_font_swap")) or (bid in ("B01", "B02", "B05"))
    if target_words is None:
        target_words = 3 if is_fast_cadence else 5
    max_w = 4 if is_fast_cadence else 6
    min_w = 2 if is_fast_cadence else 3

    words = beat.get("words") or []
    b_start = float(beat.get("start_s", 0.0))
    dur_s = max(0.5, float(beat.get("duration_s", 2.0)))
    if not words:
        toks = [t for t in _nfc(beat.get("subtitle_text") or beat.get("text") or "").split() if t]
        dt = dur_s / max(1, len(toks))
        words = [{"word": t, "start": b_start + i * dt, "end": b_start + (i + 1) * dt} for i, t in enumerate(toks)]

    pages: list[dict[str, Any]] = []
    i = 0
    n = len(words)
    while i < n:
        end = min(n, i + target_words)
        if end < n:
            # 1. Prefer breaking cleanly right after a comma/period inside [i+min_w .. i+max_w]
            punct_split = None
            for k in range(i + min_w, min(n, i + max_w) + 1):
                if str(words[k - 1]["word"]).rstrip().endswith((",", ".", "!", "?")):
                    punct_split = k
                    break
            if punct_split is not None and not _breaks_compound(words, punct_split):
                end = punct_split
            else:
                # 2. Avoid breaking protected Vietnamese compounds
                if _breaks_compound(words, end):
                    if end + 1 <= n and not _breaks_compound(words, end + 1) and (end + 1 - i) <= max_w + 1:
                        end += 1
                    elif end - 1 > i and not _breaks_compound(words, end - 1) and (end - 1 - i) >= min_w:
                        end -= 1
                    elif end + 2 <= n and not _breaks_compound(words, end + 2) and (end + 2 - i) <= max_w + 2:
                        end += 2
                # 3. Never end a page on a dangling word like "hiện", "tại", "mà", "và", "là"
                while end > i + min_w and _norm_tok(str(words[end - 1]["word"])) in DANGLING_END_WORDS:
                    if not _breaks_compound(words, end - 1):
                        end -= 1
                    else:
                        break
            if (n - end) == 1 and (n - i) <= max_w + 2:
                end = n
        chunk = words[i:end]
        p_s = int(round(max(0.0, float(chunk[0]["start"]) - b_start) * 1000.0))
        p_e = int(round(max(p_s + 200.0, (float(chunk[-1]["end"]) - b_start) * 1000.0)))
        spans = []
        for w in chunk:
            ws = int(round(max(0.0, float(w["start"]) - b_start) * 1000.0))
            we = int(round(max(ws + 80.0, (float(w["end"]) - b_start) * 1000.0)))
            spans.append({"w": _nfc(str(w["word"])), "s": ws, "e": we})
        em_idx = _pick_emphasis_indices(spans)
        for idx_s, sp in enumerate(spans):
            sp["em"] = idx_s in em_idx
        pages.append({"s": p_s, "e": p_e, "words": spans})
        i = end

    if pages:
        pages[0]["s"] = 0
        # Ensure final caption page always has >= 650ms dwell before beat ends (so CTA closing phrase is never cut short)
        if len(pages) >= 2:
            dur_ms = int(round(dur_s * 1000.0))
            max_last_s = max(pages[-2]["s"] + 450, dur_ms - 700)
            if pages[-1]["s"] > max_last_s:
                pages[-1]["s"] = max_last_s
        for k in range(len(pages) - 1):
            pages[k]["e"] = pages[k + 1]["s"]
        pages[-1]["e"] = int(round(dur_s * 1000.0)) + 400
    return pages


def _img_to_data_uri(img_p: str | Path) -> str:
    p_img = Path(img_p).resolve()
    if p_img.is_file():
        ext = p_img.suffix.lower().lstrip(".") or "jpeg"
        mime = "image/png" if ext == "png" else ("image/webp" if ext == "webp" else "image/jpeg")
        b64 = base64.b64encode(p_img.read_bytes()).decode("ascii")
        return f"data:{mime};base64,{b64}"
    return p_img.as_uri()


def _graphemes_nfc(text: str) -> list[str]:
    """Split Vietnamese NFC string into grapheme clusters so combining diacritics NEVER detach from base letters."""
    s = _nfc(text)
    out: list[str] = []
    for ch in s:
        if unicodedata.combining(ch) and out:
            out[-1] += ch
        else:
            out.append(ch)
    return out


def collect_beat_visual_events(beat: dict[str, Any], broll_placement: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Produce deterministic timestamped visual_events for Event-Driven 3-tier SFX sync (styles #1..#12)."""
    events: list[dict[str, Any]] = []
    bid = str(beat.get("beat_id") or "")
    b_start_ms = int(round(float(beat.get("start_s", 0.0)) * 1000.0))
    anim = str(beat.get("text_anim_style") or "clean_minimal_caption")
    headline = _nfc(str(beat.get("headline_text") or "")).strip()

    # 1. Polarity multi-punch events (Tier 1 / 2)
    punches = extract_polarity_punches(beat)
    if punches:
        for p_idx, p in enumerate(punches):
            events.append({
                "beat_id": bid,
                "event_type": "polarity_punch",
                "punch_index": p_idx,
                "label": p["label"],
                "impact": p["impact"],
                "t_ms": p["abs_start_ms"],
                "end_ms": p["abs_end_ms"],
                "tier": 1 if p["impact"] in ("boom", "hit") else 2,
            })
        return events

    # 2. Card / B-roll / Polaroid / Before-After appearance events (Tier 2)
    if broll_placement:
        mode = str(broll_placement.get("mode") or "")
        st_ms = int(round(float(broll_placement.get("start_s", float(beat.get("start_s", 0.0)))) * 1000.0))
        if mode == "polaroid_fan_3":
            stagger = int(broll_placement.get("stagger_ms", 140))
            for idx in range(3):
                events.append({
                    "beat_id": bid,
                    "event_type": "polaroid_card_in",
                    "card_index": idx,
                    "t_ms": st_ms + idx * stagger,
                    "tier": 2,
                })
        elif mode == "before_after_cards":
            events.append({"beat_id": bid, "event_type": "before_after_in", "t_ms": st_ms + 80, "tier": 2})
        elif mode == "cta_comment_mockup":
            # Social editorial comment mockup: 4 typing micro-ticks (Tier 3) + Send button pop (Tier 2)
            for idx_k, dt_k in enumerate((340, 500, 680, 860)):
                events.append({"beat_id": bid, "event_type": "comment_type_tick", "tick_index": idx_k, "t_ms": st_ms + dt_k, "tier": 3})
            events.append({"beat_id": bid, "event_type": "comment_send_pop", "t_ms": st_ms + 1350, "tier": 2})
        elif mode in ("product_video_card", "screen_strip", "cutaway"):
            events.append({
                "beat_id": bid,
                "event_type": f"{mode}_in",
                "t_ms": st_ms,
                "tier": 2,
            })

    # 2b. Mid-beat sub-pills (e.g., B09 "+1.6s ✓ Kết cấu gốc", "+2.15s ✓ Giữ nguyên Logo")
    for p_idx, pill in enumerate(beat.get("sub_pills") or []):
        events.append({
            "beat_id": bid,
            "event_type": "sub_pill_in",
            "pill_index": p_idx,
            "label": str(pill.get("text") or ""),
            "t_ms": b_start_ms + int(pill.get("rel_ms", 1600)),
            "tier": 3,
        })

    # 3. Headline entrance micro-events (Tier 3: -19..-23 dB mechanical lock, covering #1..#12)
    if headline and anim != "clean_minimal_caption":
        toks = headline.split()
        events.append({
            "beat_id": bid,
            "event_type": "headline_in",
            "anim_style": anim,
            "label": headline,
            "t_ms": b_start_ms + 40,
            "tier": 3,
        })
        if anim == "brush_highlight_3font":
            events.append({"beat_id": bid, "event_type": "brush_script_swipe", "anim_style": anim, "label": headline, "t_ms": b_start_ms + 340, "tier": 3})
        elif anim == "vector_bbox_masked_rise":
            events.append({"beat_id": bid, "event_type": "vector_anchor_tick", "anim_style": anim, "label": headline, "t_ms": b_start_ms + 320, "tier": 3})
        elif anim == "before_after_odometer":
            # Mechanical odometer ticks along cubic ease-out curve (+140ms, +380ms, +660ms)
            for idx_o, dt_o in enumerate((160, 420, 700)):
                events.append({"beat_id": bid, "event_type": "odometer_tick", "tick_index": idx_o, "anim_style": anim, "label": headline, "t_ms": b_start_ms + dt_o, "tier": 3})
        elif anim == "smoky_halo_ink_sweep":
            events.append({"beat_id": bid, "event_type": "ink_sweep_tail", "anim_style": anim, "label": headline, "t_ms": b_start_ms + 240, "tier": 3})
        elif len(toks) >= 2 and anim in ("vertical_kinetic_stack", "clip_path_mask_reveal", "blur_in_glow", "tactile_paper_card_slide"):
            events.append({
                "beat_id": bid,
                "event_type": "headline_word_accent",
                "anim_style": anim,
                "label": toks[-1],
                "t_ms": b_start_ms + 200,
                "tier": 3,
            })

    return events


def build_beat_html(
    beat: dict[str, Any],
    style_name: str = "editorial_pinterest",
    width: int = 1080,
    height: int = 1920,
    face_box: dict[str, int] | None = None,
    use_real_paper_bg: bool = False,
    has_screen_strip: bool = False,
    broll_placement: dict[str, Any] | None = None,
) -> str:
    """Build 1:1 Bible + Emotional DNA HTML/CSS/WAAPI with choreographed entrances, drift, 140ms exits, and 3-punch Polarity Cut."""
    th = STYLE_THEMES.get(style_name, STYLE_THEMES["editorial_pinterest"])
    anim_style = str(beat.get("text_anim_style") or "clean_minimal_caption")
    headline = _nfc(str(beat.get("headline_text") or "")).strip()
    dur_ms = int(round(max(0.5, float(beat.get("duration_s", 2.0))) * 1000.0))
    exit_delay_ms = max(250, dur_ms - 140)
    pages = _build_caption_pages(beat)

    cap_top_px = int(round(height * 0.725))  # 1392px
    if isinstance(face_box, dict):
        chin_y = int(face_box.get("y", 0)) + int(face_box.get("h", 0))
        if chin_y > 0:
            cap_top_px = max(cap_top_px, min(int(height * 0.76), chin_y + 28))

    cap_pages_html = []
    for p_idx, pg in enumerate(pages):
        spans = []
        for w in pg["words"]:
            cls = "sub-w kw-em" if w.get("em") else "sub-w"
            spans.append(f'<span class="{cls}" data-s="{w["s"]}" data-e="{w["e"]}">{_esc(w["w"])}</span>')
        cap_pages_html.append(
            f'<div class="cap-page" data-ps="{pg["s"]}" data-pe="{pg["e"]}" data-idx="{p_idx}" '
            f'style="animation:capSpringPop 150ms cubic-bezier(0.34, 1.56, 0.64, 1) {pg["s"]}ms both;">'
            f'{" ".join(spans)}</div>'
        )
    cap_html = "".join(cap_pages_html)

    broll_mode = str((broll_placement or {}).get("mode") or ("screen_strip" if has_screen_strip else ""))
    is_product_card = (broll_mode == "product_video_card")
    is_polaroid_fan = (broll_mode == "polaroid_fan_3")
    is_before_after_cards = (broll_mode == "before_after_cards")
    is_cta_comment = (broll_mode == "cta_comment_mockup")
    is_cutaway = (broll_mode == "cutaway")
    is_strip = (broll_mode == "screen_strip") or has_screen_strip
    use_bottom_scrim = is_cutaway or (anim_style == "smoky_halo_ink_sweep")
    use_top_scrim = is_cutaway and bool(headline)

    punches = extract_polarity_punches(beat)
    is_polarity = bool(punches)
    pol_start_ms = punches[0]["rel_start_ms"] if is_polarity else -1
    pol_end_ms = punches[-1]["rel_end_ms"] if is_polarity else -1
    pol_bg = "rgba(250, 250, 250, 0.10)" if use_real_paper_bg else th["polarity_bg"]
    punches_json = json.dumps(punches, ensure_ascii=False)

    # +18% headline scale with >= 42px breathing room above cards!
    if is_product_card:
        hero_top_px = 104
        hero_scale = 0.90
    elif is_polaroid_fan:
        hero_top_px = 106
        hero_scale = 0.92
    elif is_before_after_cards:
        hero_top_px = 96
        hero_scale = 0.88
    elif is_cta_comment:
        hero_top_px = 152
        hero_scale = 0.96
    elif is_strip:
        hero_top_px = 208
        hero_scale = 0.98
    else:
        hero_top_px = 236
        hero_scale = 1.06
    mask_font_px = int(round(92 * hero_scale))
    odo_cfg = {"active": False, "target": 0, "pad": 0, "start_ms": 80, "dur_ms": 750}

    hero_html = ""
    if is_polarity:
        punch_divs = []
        for idx_p, p in enumerate(punches):
            var_cls = f"pol-v-{p['variant']}"
            punch_divs.append(
                f'<div class="polarity-punch {var_cls}" id="polPunch{idx_p}" '
                f'data-ps="{p["rel_start_ms"]}" data-pe="{p["rel_end_ms"]}" '
                f'style="animation-delay:{p["rel_start_ms"]}ms;">{_esc(p["label"])}</div>'
            )
        hero_html = f"""
        <div class="polarity-full" id="polarityFull" style="background:{pol_bg};">
          {"".join(punch_divs)}
        </div>
        """
    elif headline and anim_style == "blur_in_glow":
        w_parts = headline.split()
        spans = []
        for idx, tok in enumerate(w_parts):
            cls = "hero-serif-word" if idx == len(w_parts) // 2 else "hero-sans-word"
            spans.append(f'<span class="{cls} anim-blur-w" style="animation-delay:{40 + idx * 140}ms;">{_esc(tok)}</span>')
        bright_cls = " on-bright" if is_cutaway else ""
        hero_html = f'<div class="hero-exit" style="animation-delay:{exit_delay_ms}ms;"><div class="hero-zone hero-row hero-drift{bright_cls}" style="animation-duration:{dur_ms}ms;">{" ".join(spans)}</div></div>'
    elif headline and anim_style == "multi_size_editorial_stack":
        toks = headline.split()
        t1 = toks[0] if len(toks) >= 3 else ""
        t2 = " ".join(toks[1:-1]) if len(toks) >= 3 else (toks[0] if toks else headline)
        t3 = toks[-1] if len(toks) >= 2 else ""
        t1_cls = "ms-num" if (t1 and t1[0].isdigit()) else "ms-small"
        if is_polaroid_fan:
            inner = (
                (f'<span class="{t1_cls} anim-stack" style="animation-delay:40ms;">{_esc(t1)}</span>' if t1 else "")
                + f'<span class="ms-bold anim-stack" style="animation-delay:170ms;">{_esc(t2)}</span>'
                + (f'<span class="ms-script anim-stack" style="animation-delay:300ms;">{_esc(t3)}</span>' if t3 else "")
            )
            hero_html = f'<div class="hero-exit" style="animation-delay:{exit_delay_ms}ms;"><div class="hero-zone hero-row hero-drift" style="animation-duration:{dur_ms}ms;">{inner}</div></div>'
        else:
            inner = (
                (f'<div class="{t1_cls} anim-stack" style="animation-delay:40ms;">{_esc(t1)}</div>' if t1 else "")
                + f'<div class="ms-bold anim-stack" style="animation-delay:170ms;">{_esc(t2)}</div>'
                + (f'<div class="ms-script anim-stack" style="animation-delay:300ms;">{_esc(t3)}</div>' if t3 else "")
            )
            hero_html = f'<div class="hero-exit" style="animation-delay:{exit_delay_ms}ms;"><div class="hero-zone hero-drift" style="animation-duration:{dur_ms}ms;">{inner}</div></div>'
    elif headline and anim_style == "vertical_kinetic_stack":
        toks = headline.split()
        mid = max(1, len(toks) // 2)
        l1_toks = toks[:mid]
        l2_toks = toks[mid:]
        l1_spans = "".join(
            f'<span class="vk-word anim-vk" style="animation-delay:{40 + k * 130}ms;">{_esc(w)}</span>'
            for k, w in enumerate(l1_toks)
        )
        base_d2 = 40 + len(l1_toks) * 135
        l2_spans = "".join(
            f'<span class="vk-word anim-vk" style="animation-delay:{base_d2 + k * 125}ms;">{_esc(w)}</span>'
            for k, w in enumerate(l2_toks)
        )
        hero_html = f"""
        <div class="hero-exit" style="animation-delay:{exit_delay_ms}ms;">
          <div class="hero-zone hero-drift" style="animation-duration:{dur_ms}ms;">
            <div class="vk-serif">{l1_spans}</div>
            {f'<div class="vk-sans">{l2_spans}</div>' if l2_spans else ''}
          </div>
        </div>
        """
    elif headline and anim_style == "clip_path_mask_reveal":
        toks = headline.split()
        w_spans = "".join(
            f'<span class="mask-word anim-mask" style="animation-delay:{40 + k * 150}ms;">{_esc(w)}</span>'
            for k, w in enumerate(toks)
        )
        hero_html = f"""
        <div class="hero-exit" style="animation-delay:{exit_delay_ms}ms;">
          <div class="hero-zone hero-drift" style="animation-duration:{dur_ms}ms;">
            <div class="mask-text">{w_spans}</div>
          </div>
        </div>
        """
    elif headline and anim_style == "tactile_paper_card_slide":
        parts = [p.strip() for p in headline.split("·") if p.strip()]
        c1 = parts[0] if parts else headline
        c2 = parts[1] if len(parts) > 1 else ""
        pills_html = ""
        sub_pills = list(beat.get("sub_pills") or [])
        if sub_pills:
            p_items = "".join(
                f'<div class="step-sub-pill" style="animation-delay:{int(sp.get("rel_ms", 1600))}ms;">{_esc(str(sp.get("text") or ""))}</div>'
                for sp in sub_pills
            )
            pills_html = f'<div class="step-sub-pills">{p_items}</div>'
        hero_html = f"""
        <div class="hero-exit" style="animation-delay:{exit_delay_ms}ms;">
          <div class="hero-zone hero-drift" style="animation-duration:{dur_ms}ms;">
            <div class="tactile-card anim-card-1">{_esc(c1)}</div>
            {f'<div class="tactile-card tactile-card-2 anim-card-2">{_esc(c2)}</div>' if c2 else ''}
            {pills_html}
          </div>
        </div>
        """
    elif headline and anim_style == "handwritten_script_glow":
        hero_html = f"""
        <div class="hero-exit" style="animation-delay:{exit_delay_ms}ms;">
          <div class="hero-zone hero-drift" style="animation-duration:{dur_ms}ms;">
            <div class="script-hero anim-script">{_esc(headline)}</div>
          </div>
        </div>
        """
    elif headline and anim_style == "brush_highlight_3font":
        # #9 Crimson Brush-Highlight + 3-Font Overlapping Cluster (V1 -> Editorial Pinterest palette)
        parts = [p.strip() for p in headline.split("·") if p.strip()]
        if len(parts) >= 3:
            kicker, main_kw, script_kw = parts[0], parts[1], parts[2]
        elif len(parts) == 2:
            toks2 = parts[1].split()
            kicker = parts[0]
            main_kw = " ".join(toks2[:-1]) if len(toks2) > 1 else parts[1]
            script_kw = toks2[-1] if len(toks2) > 1 else ""
        else:
            toks3 = headline.split()
            kicker = toks3[0] if len(toks3) >= 3 else ""
            main_kw = " ".join(toks3[1:-1]) if len(toks3) >= 3 else (toks3[0] if toks3 else headline)
            script_kw = toks3[-1] if len(toks3) >= 2 else ""
        hero_html = f"""
        <div class="hero-exit" style="animation-delay:{exit_delay_ms}ms;">
          <div class="hero-zone hero-drift" style="animation-duration:{dur_ms}ms;">
            <div class="bh3-wrap">
              {f'<div class="bh3-kicker">{_esc(kicker)}</div>' if kicker else ''}
              <div class="bh3-bar-wrap">
                <span class="bh3-bar"></span>
                <span class="bh3-main">{_esc(main_kw)}</span>
              </div>
              {f'<div class="bh3-script">{_esc(script_kw)}</div>' if script_kw else ''}
            </div>
          </div>
        </div>
        """
    elif headline and anim_style == "vector_bbox_masked_rise":
        # #10 Figma / Vector Bounding-Box + 1px Lavender Guides + 8 Anchor Nodes + Masked Bottom Rise (V2)
        parts = [p.strip() for p in headline.split("·") if p.strip()]
        if len(parts) >= 3:
            top_lbl, center_kw, corner_tag = parts[0], parts[1], parts[2]
        elif len(parts) == 2:
            top_lbl, center_kw, corner_tag = parts[0], parts[1], ""
        else:
            toks = headline.split()
            top_lbl = toks[0] if len(toks) >= 3 else ""
            center_kw = toks[1] if len(toks) >= 3 else headline
            corner_tag = " ".join(toks[2:]) if len(toks) >= 3 else ""
        guide_h = max(460, min(740, (int(face_box["y"]) - 50) if isinstance(face_box, dict) and face_box.get("y") else 700))
        hero_html = f"""
        <div class="hero-exit" style="animation-delay:{exit_delay_ms}ms;">
          <div class="vbbox-stage" style="height:{guide_h}px;">
            <div class="vbbox-guide vbbox-gl"></div>
            <div class="vbbox-guide vbbox-gr"></div>
            <div class="vbbox-box" style="top:{hero_top_px - 10}px; animation: vguideIn 200ms ease-out 40ms both, heroDrift {dur_ms}ms linear 0ms both;">
              <span class="vdot vd-tl"></span><span class="vdot vd-tc"></span><span class="vdot vd-tr"></span>
              <span class="vdot vd-ml"></span><span class="vdot vd-mr"></span>
              <span class="vdot vd-bl"></span><span class="vdot vd-bc"></span><span class="vdot vd-br"></span>
              {f'<div class="vbbox-top">{_esc(top_lbl)}</div>' if top_lbl else ''}
              <div class="vbbox-mask"><div class="vbbox-main">{_esc(center_kw)}</div></div>
              {f'<div class="vbbox-corner">{_esc(corner_tag)}</div>' if corner_tag else ''}
            </div>
          </div>
        </div>
        """
    elif headline and anim_style == "before_after_odometer":
        # #11 Editorial Rolling Odometer Counter (ease-out 750ms) + optional Before/After Layered Dual-Card (V3 clean editorial)
        parts = [p.strip() for p in headline.split("·") if p.strip()]
        p_main = parts[0] if parts else headline
        p_sub = parts[1] if len(parts) > 1 else ""
        m_num = re.search(r"(\d+)", p_main)
        if m_num:
            raw_num = m_num.group(1)
            odo_cfg = {"active": True, "target": int(raw_num), "pad": len(raw_num) if raw_num.startswith("0") else 0, "start_ms": 80, "dur_ms": 750}
            pre_txt = p_main[:m_num.start()].strip()
            post_txt = p_main[m_num.end():].strip()
            num_init = "0".zfill(odo_cfg["pad"]) if odo_cfg["pad"] else "0"
            row_inner = (
                (f'<span class="odo-side">{_esc(pre_txt)}</span>' if pre_txt else "")
                + f'<span class="odo-num" id="odoNum">{num_init}</span>'
                + (f'<span class="odo-side">{_esc(post_txt)}</span>' if post_txt else "")
            )
        else:
            row_inner = f'<span class="odo-side">{_esc(p_main)}</span>'
        hero_html = f"""
        <div class="hero-exit" style="animation-delay:{exit_delay_ms}ms;">
          <div class="hero-zone hero-drift" style="animation-duration:{dur_ms}ms;">
            <div class="odo-row">{row_inner}</div>
            {f'<div class="odo-sub">{_esc(p_sub)}</div>' if p_sub else ''}
          </div>
        </div>
        """
    elif headline and anim_style == "smoky_halo_ink_sweep":
        # #12 Smoky Feathered Halo + Per-Character Ink-Glow Sweep (~35ms/char, Vietnamese NFC grapheme-safe!)
        parts = [p.strip() for p in headline.split("·") if p.strip()]
        kicker_s = parts[0] if len(parts) >= 2 else ""
        sweep_txt = parts[1] if len(parts) >= 2 else headline
        g_spans = []
        c_idx = 0
        for g in _graphemes_nfc(sweep_txt):
            if g == " ":
                g_spans.append('<span class="ink-sp">&nbsp;</span>')
            else:
                g_spans.append(f'<span class="ink-ch" style="animation-delay:{80 + c_idx * 35}ms;">{_esc(g)}</span>')
                c_idx += 1
        hero_html = f"""
        <div class="hero-exit" style="animation-delay:{exit_delay_ms}ms;">
          <div class="hero-zone hero-drift" style="animation-duration:{dur_ms}ms;">
            <div class="ink-halo-wrap">
              {f'<div class="ink-kicker">{_esc(kicker_s)}</div>' if kicker_s else ''}
              <div class="ink-line">{"".join(g_spans)}</div>
            </div>
          </div>
        </div>
        """

    # Extra storytelling graphic layers (Polaroid Fan-3 & Editorial Before/After Dual-Card with 140ms smooth exit)
    extra_layer_html = ""
    if is_polaroid_fan and broll_placement:
        imgs = list(broll_placement.get("card_images") or [])[:3]
        caps = list(broll_placement.get("card_captions") or ["Ảnh gốc 01", "Ảnh gốc 02", "Ảnh gốc 03"])
        stagger = int(broll_placement.get("stagger_ms", 140))
        angles = list(broll_placement.get("angles_deg") or [-6, 0, 6])
        cards_html = []
        slots = [
            ("left: 118px; top: 332px; z-index: 2;", angles[0] if len(angles) > 0 else -6),
            ("left: 385px; top: 294px; z-index: 3;", angles[1] if len(angles) > 1 else 0),
            ("left: 652px; top: 335px; z-index: 2;", angles[2] if len(angles) > 2 else 6),
        ]
        for idx_c, img_p in enumerate(imgs):
            src_uri = _img_to_data_uri(img_p)
            pos_css, ang = slots[idx_c]
            cap_txt = caps[idx_c] if idx_c < len(caps) else f"Ảnh 0{idx_c + 1}"
            delay = idx_c * stagger
            cards_html.append(
                f'<div class="polaroid-card" style="{pos_css} --ang:{ang}deg; '
                f'animation:polaroidFanIn 280ms cubic-bezier(0.34, 1.56, 0.64, 1) {delay}ms both;">'
                f'<img src="{src_uri}" alt="" />'
                f'<div class="polaroid-cap">{_esc(cap_txt)}</div>'
                f'</div>'
            )
        extra_layer_html = f'<div class="polaroid-stage" style="animation:cardExit 140ms ease-in {exit_delay_ms}ms forwards;">{"".join(cards_html)}</div>'
    elif is_before_after_cards and broll_placement:
        b_img = broll_placement.get("before_image")
        a_img = broll_placement.get("after_image")
        if b_img and a_img:
            b_uri = _img_to_data_uri(b_img)
            a_uri = _img_to_data_uri(a_img)
            extra_layer_html = f"""
            <div class="ba-stage" style="animation:cardExit 140ms ease-in {exit_delay_ms}ms forwards;">
              <div class="ba-card ba-before">
                <div class="ba-pill ba-pill-b">Before</div>
                <img src="{b_uri}" alt="" />
              </div>
              <div class="ba-card ba-after">
                <div class="ba-pill ba-pill-a">After · AI Studio</div>
                <img src="{a_uri}" alt="" />
              </div>
            </div>
            """
    elif is_cta_comment:
        c_word = _nfc(str((broll_placement or {}).get("comment_text") or "Prompt"))
        c_chars = "".join(
            f'<span class="cta-ch" style="animation-delay:{320 + k * 130}ms;">{_esc(ch)}</span>'
            for k, ch in enumerate(_graphemes_nfc(c_word))
        )
        extra_layer_html = f"""
        <div class="cta-stage" style="animation:cardExit 140ms ease-in {exit_delay_ms}ms forwards;">
          <div class="cta-card">
            <div class="cta-head">
              <span class="cta-dot"></span>
              <span class="cta-label">Bình luận bên dưới để nhận trọn bộ</span>
            </div>
            <div class="cta-input-row">
              <div class="cta-bubble">
                <svg class="cta-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path>
                </svg>
                <span class="cta-typed">{c_chars}</span>
                <span class="cta-caret"></span>
              </div>
              <div class="cta-send">Gửi ↗</div>
            </div>
          </div>
        </div>
        """

    return f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"/>
<style>
{_font_faces_css()}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{
  width: {width}px; height: {height}px; overflow: hidden;
  background: transparent; font-family: 'Be Vietnam Pro', sans-serif;
  -webkit-font-smoothing: antialiased;
}}

/* Hero container: exit wrapper + continuous drift + >= 42px breathing room above cards */
.hero-exit {{
  position: absolute; inset: 0; pointer-events: none;
  animation: heroExit 140ms ease-in forwards;
}}
.hero-zone {{
  position: absolute; left: 70px; top: {hero_top_px}px; width: 940px;
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  text-align: center; gap: 4px; transform-origin: center center;
}}
.hero-drift {{
  animation-name: heroDrift; animation-timing-function: linear; animation-fill-mode: both;
}}
.hero-zone.hero-row {{
  flex-direction: row; flex-wrap: wrap; gap: 16px; align-items: baseline;
}}
.vk-word, .mask-word {{ display: inline-block; margin: 0 9px; }}
.hero-serif-word, .vk-serif {{
  font-family: 'Playfair Display', serif; font-style: italic; font-weight: 800;
  font-size: {int(round(94 * hero_scale))}px; line-height: 1.08; padding-top: 0.10em; color: {th['accent_glow']};
  text-shadow: 0 0 30px rgba(196,181,253,0.62), 0 4px 20px rgba(0,0,0,0.92);
}}
.hero-sans-word, .vk-sans {{
  font-family: 'Be Vietnam Pro', sans-serif; font-weight: 900;
  font-size: {int(round(84 * hero_scale))}px; line-height: 1.06; letter-spacing: -0.02em; color: {th['ink_dark']};
  text-shadow: 0 0 22px rgba(255,255,255,0.32), 0 4px 20px rgba(0,0,0,0.94);
}}

/* Multi-size Editorial Stack with balanced numeral (+18% scale) */
.ms-small {{ font-size: {int(round(42 * hero_scale))}px; font-weight: 700; color: {th['ink_dark']}; text-shadow: 0 2px 12px rgba(0,0,0,0.92); }}
.ms-num {{
  font-family: 'Playfair Display', serif; font-style: italic; font-weight: 900;
  font-size: {int(round(90 * hero_scale))}px; line-height: 0.95; color: {th['accent_sub']};
  text-shadow: 0 0 26px rgba(253,230,138,0.55), 0 4px 18px rgba(0,0,0,0.94);
}}
.ms-bold {{ font-size: {int(round(80 * hero_scale))}px; font-weight: 900; line-height: 1.06; color: {th['ink_dark']}; text-shadow: 0 4px 20px rgba(0,0,0,0.94); }}
.ms-script {{
  font-family: 'Dancing Script', cursive; font-weight: 700; font-size: {int(round(92 * hero_scale))}px; line-height: 1.12;
  color: {th['accent_sub']}; text-shadow: 0 0 28px rgba(250,204,21,0.58), 0 4px 18px rgba(0,0,0,0.94);
}}

/* Clip-path / Mask Reveal (per-word choreographed sweep, zero stray dots) */
.mask-text {{
  font-family: 'Playfair Display', serif; font-style: italic; font-weight: 800;
  font-size: {mask_font_px}px; line-height: 1.12; color: {th['ink_dark']};
  text-shadow: 0 0 28px rgba(196,181,253,0.52), 0 4px 20px rgba(0,0,0,0.94);
}}

/* Tactile Paper Card Slide */
.tactile-card {{
  display: inline-block; padding: 14px 36px; border-radius: 8px;
  background: {th['paper_card_bg']}; color: {th['paper_card_ink']};
  font-size: 74px; font-weight: 900; line-height: 1.12; letter-spacing: -0.01em;
  box-shadow: 0 14px 36px rgba(0,0,0,0.48);
}}
.tactile-card-2 {{ font-family: 'Playfair Display', serif; font-style: italic; font-size: 78px; margin-top: 6px; }}

/* Handwritten Script Glow */
.script-hero {{
  font-family: 'Dancing Script', cursive; font-weight: 700; font-size: 106px; line-height: 1.15;
  padding-top: 0.14em; color: {th['accent_sub']};
  text-shadow: 0 0 30px rgba(250,204,21,0.62), 0 4px 18px rgba(0,0,0,0.92);
}}

/* 3 Fanned Polaroid Cards (-6deg / 0deg / +6deg, stagger +140ms, 140ms smooth exit) */
.polaroid-stage {{
  position: absolute; inset: 0; pointer-events: none; transform-origin: center 500px;
}}
.polaroid-card {{
  position: absolute; width: 310px;
  background: #FAF9F6; padding: 14px 14px 36px 14px; border-radius: 10px;
  border: 1px solid rgba(255,255,255,0.85);
  box-shadow: 0 22px 48px rgba(0,0,0,0.68), 0 4px 12px rgba(0,0,0,0.40);
  transform-origin: center bottom;
}}
.polaroid-card img {{
  display: block; width: 282px; height: 292px; object-fit: cover; border-radius: 5px;
}}
.polaroid-cap {{
  margin-top: 10px; text-align: center;
  font-family: 'Dancing Script', cursive; font-weight: 700; font-size: 30px;
  color: #27272A; line-height: 1.0;
}}

/* Full-Screen 3-Punch Polarity Cut on Paper 1.mp4 */
.polarity-full {{
  position: absolute; inset: 0; width: {width}px; height: {height}px;
  display: flex; align-items: center; justify-content: center; text-align: center; padding: 0 80px;
  opacity: 0;
}}
.polarity-punch {{
  display: none; color: {th['ink_paper']}; line-height: 1.08;
}}
.polarity-punch.shown {{ display: block; }}
.pol-v-rapid_swap {{
  font-size: 118px; font-weight: 900;
  animation: rapidFontSwap 540ms steps(1) infinite, punchSlam 150ms cubic-bezier(0.16, 1, 0.3, 1) both;
}}
.pol-v-italic_punch {{
  font-family: 'Playfair Display', serif; font-style: italic; font-weight: 900;
  font-size: 124px; color: #312E81;
  animation: punchSlam 140ms cubic-bezier(0.16, 1, 0.3, 1) both;
}}
.pol-v-heavy_caps_punch {{
  font-family: 'Be Vietnam Pro', sans-serif; font-weight: 900; text-transform: uppercase;
  letter-spacing: 0.06em; font-size: 146px; color: #141418;
  animation: punchSlam 140ms cubic-bezier(0.16, 1, 0.3, 1) both;
}}

/* Dynamic 2-Tier Bottom Caption Rail strictly at y = 72%..76% (below chin) */
.sub-rail {{
  position: absolute; left: 90px; top: {cap_top_px}px; width: 900px;
  text-align: center; text-wrap: balance; font-size: 38px; font-weight: 600; line-height: 1.34;
}}
.cap-page {{ display: none; transform-origin: center center; }}
.cap-page.visible {{ display: block; }}
.sub-w {{
  display: inline-block; margin: 0 5px; vertical-align: baseline;
  opacity: 0.84; color: {th['ink_inactive']};
  text-shadow: 0 2px 10px rgba(0,0,0,0.96), 0 0 4px rgba(0,0,0,0.96);
}}
.sub-w.active {{
  opacity: 1.0; color: {th['ink_dark']}; font-weight: 800; transform: scale(1.05);
  text-shadow: 0 0 18px rgba(255,255,255,0.35), 0 2px 10px rgba(0,0,0,0.96);
}}
.sub-w.spoken {{ opacity: 0.96; color: {th['ink_dark']}; }}

.sub-w.kw-em {{
  font-family: 'Playfair Display', serif; font-style: italic; font-weight: 800;
  font-size: 52px; line-height: 1.15; letter-spacing: 0.01em;
  color: {th['accent_sub']}; opacity: 0.94; padding: 0 6px;
  text-shadow: 0 0 22px rgba(253,230,138,0.48), 0 3px 14px rgba(0,0,0,0.96);
}}
.sub-w.kw-em.active {{
  opacity: 1.0; color: #FEF08A; transform: scale(1.08);
  background: rgba(255,255,255,0.12);
  border: 1.5px solid rgba(253,230,138,0.45);
  border-radius: 14px; padding: 1px 14px;
  box-shadow: 0 0 24px rgba(253,230,138,0.28);
  text-shadow: 0 0 24px rgba(253,230,138,0.68), 0 3px 12px rgba(0,0,0,0.92);
}}
.sub-w.kw-em.spoken {{ opacity: 1.0; color: {th['accent_sub']}; }}

/* Clean Editorial Light-Paper Subtitle: deep indigo #4338CA + subtle highlighter wash + crisp thin underline (NO clunky glass box!) */
.sub-rail.on-light .sub-w {{
  color: #18181B !important; opacity: 0.72 !important; text-shadow: none !important;
  background: transparent !important; border: none !important; box-shadow: none !important; border-radius: 0 !important;
}}
.sub-rail.on-light .sub-w.spoken {{
  color: #18181B !important; opacity: 0.98 !important; text-shadow: none !important;
}}
.sub-rail.on-light .sub-w.active {{
  color: #4338CA !important; opacity: 1.0 !important; text-shadow: none !important; font-weight: 800;
  border-bottom: 3px solid #4338CA !important; padding-bottom: 2px;
}}
.sub-rail.on-light .sub-w.kw-em {{
  color: #4338CA !important; opacity: 0.95 !important; text-shadow: none !important;
  background: transparent !important; border: none !important; box-shadow: none !important; border-radius: 0 !important; padding: 0 6px !important;
}}
.sub-rail.on-light .sub-w.kw-em.active {{
  color: #3730A3 !important; opacity: 1.0 !important;
  background: linear-gradient(transparent 56%, rgba(99, 102, 241, 0.22) 56%, rgba(99, 102, 241, 0.22) 94%, transparent 94%) !important;
  border-bottom: 3px solid #4338CA !important; padding: 0 8px 2px 8px !important;
}}

/* Choreographed WAAPI Keyframes (visible motion across 0ms -> 420ms, breathing drift, 140ms clean exit) */
@keyframes heroDrift {{
  0%   {{ transform: scale(1.00) translateY(0px); }}
  100% {{ transform: scale(1.038) translateY(-6px); }}
}}
@keyframes heroExit {{
  0%   {{ opacity: 1; transform: translateY(0) scale(1); filter: blur(0); }}
  100% {{ opacity: 0; transform: translateY(-18px) scale(0.95); filter: blur(8px); }}
}}
@keyframes cardExit {{
  0%   {{ opacity: 1; transform: translateY(0) scale(1); filter: blur(0); }}
  100% {{ opacity: 0; transform: translateY(28px) scale(0.93); filter: blur(6px); }}
}}
@keyframes capSpringPop {{
  0%   {{ opacity: 0; transform: translateY(10px) scale(0.92); filter: blur(4px); }}
  65%  {{ opacity: 1; transform: translateY(-2px) scale(1.03); filter: blur(0); }}
  100% {{ opacity: 1; transform: translateY(0) scale(1.0); filter: blur(0); }}
}}
@keyframes polaroidFanIn {{
  0%   {{ opacity: 0; transform: translateY(48px) scale(0.84) rotate(calc(var(--ang) * 1.8)); filter: blur(6px); }}
  70%  {{ opacity: 1; transform: translateY(-4px) scale(1.03) rotate(var(--ang)); filter: blur(0); }}
  100% {{ opacity: 1; transform: translateY(0) scale(1.0) rotate(var(--ang)); filter: blur(0); }}
}}
@keyframes blurInGlow {{
  0%   {{ opacity: 0; filter: blur(12px); transform: translateY(34px) scale(0.86); }}
  72%  {{ opacity: 1; filter: blur(0); transform: translateY(-4px) scale(1.03); }}
  100% {{ opacity: 1; filter: blur(0); transform: translateY(0) scale(1.0); }}
}}
@keyframes editorialStack {{
  0%   {{ opacity: 0; transform: scale(0.84) translateY(36px); filter: blur(10px); }}
  74%  {{ opacity: 1; transform: scale(1.04) translateY(-3px); filter: blur(0); }}
  100% {{ opacity: 1; transform: scale(1) translateY(0); filter: blur(0); }}
}}
@keyframes verticalKinetic {{
  0%   {{ opacity: 0; transform: translateY(62px) scale(0.84); filter: blur(12px); }}
  74%  {{ opacity: 1; transform: translateY(-5px) scale(1.03); filter: blur(0); }}
  100% {{ opacity: 1; transform: translateY(0) scale(1); filter: blur(0); }}
}}
@keyframes maskReveal {{
  0%   {{ clip-path: inset(0 100% 0 0); opacity: 0; transform: translateX(-28px); filter: blur(7px); }}
  20%  {{ opacity: 1; }}
  100% {{ clip-path: inset(0 0 0 0); opacity: 1; transform: translateX(0); filter: blur(0); }}
}}
@keyframes cardSlide1 {{
  0%   {{ transform: translateY(-90px) rotate(-6deg); opacity: 0; filter: blur(8px); }}
  75%  {{ transform: translateY(4px) rotate(-1.5deg); opacity: 1; filter: blur(0); }}
  100% {{ transform: translateY(0) rotate(-2deg); opacity: 1; filter: blur(0); }}
}}
@keyframes cardSlide2 {{
  0%   {{ transform: translateY(90px) rotate(5deg); opacity: 0; filter: blur(8px); }}
  75%  {{ transform: translateY(-4px) rotate(1deg); opacity: 1; filter: blur(0); }}
  100% {{ transform: translateY(0) rotate(1.5deg); opacity: 1; filter: blur(0); }}
}}
@keyframes punchSlam {{
  0%   {{ transform: scale(1.24); filter: blur(6px); opacity: 0.4; }}
  70%  {{ transform: scale(0.97); filter: blur(0); opacity: 1; }}
  100% {{ transform: scale(1.0); filter: blur(0); opacity: 1; }}
}}
@keyframes rapidFontSwap {{
  0%   {{ font-family: 'Be Vietnam Pro', sans-serif; font-weight: 900; font-style: normal; text-transform: none; }}
  16%  {{ font-family: 'Playfair Display', serif; font-weight: 800; font-style: italic; text-transform: none; }}
  33%  {{ font-family: 'Dancing Script', cursive; font-weight: 700; font-style: normal; text-transform: none; }}
  50%  {{ font-family: 'Be Vietnam Pro', sans-serif; font-weight: 700; letter-spacing: 0.10em; text-transform: uppercase; }}
  66%  {{ font-family: 'Playfair Display', serif; font-weight: 700; font-style: normal; text-transform: none; }}
  83%  {{ font-family: 'Dancing Script', cursive; font-weight: 700; font-style: normal; text-transform: none; }}
}}
.anim-blur-w {{ display: inline-block; margin: 0 7px; animation: blurInGlow 320ms cubic-bezier(0.22, 0.88, 0.32, 1) both; }}
.anim-stack  {{ animation: editorialStack 320ms cubic-bezier(0.22, 0.88, 0.32, 1) both; }}
.anim-vk     {{ animation: verticalKinetic 340ms cubic-bezier(0.22, 0.88, 0.32, 1) both; }}
.anim-mask   {{ animation: maskReveal 360ms cubic-bezier(0.28, 0.82, 0.36, 1) both; }}
.anim-card-1 {{ animation: cardSlide1 320ms cubic-bezier(0.16, 1, 0.3, 1) 120ms both; }}
.anim-card-2 {{ animation: cardSlide2 340ms cubic-bezier(0.16, 1, 0.3, 1) 250ms both; }}
.anim-script {{ animation: maskReveal 360ms cubic-bezier(0.28, 0.82, 0.36, 1) 50ms both; }}

/* High-contrast Hero over bright cutaway B-roll (e.g. B13 laptop) */
.hero-zone.on-bright .hero-serif-word {{
  color: #FDE047;
  text-shadow: 0 4px 24px rgba(0,0,0,0.98), 0 0 28px rgba(250,204,21,0.55);
}}
.hero-zone.on-bright .hero-sans-word {{
  color: #FFFFFF;
  text-shadow: 0 4px 24px rgba(0,0,0,0.98), 0 0 18px rgba(0,0,0,0.75);
}}

/* Step mid-beat sub-pills (fills 4.2s B09 cleanly at +1600ms & +2150ms) */
.step-sub-pills {{
  margin-top: 26px; display: flex; flex-direction: row; flex-wrap: wrap;
  align-items: center; justify-content: center; gap: 18px;
}}
.step-sub-pill {{
  padding: 12px 26px; border-radius: 999px;
  background: rgba(18, 19, 28, 0.78);
  border: 1.5px solid rgba(253, 230, 138, 0.62);
  color: #FDE68A; font-size: 32px; font-weight: 700; letter-spacing: 0.01em;
  box-shadow: 0 12px 28px rgba(0,0,0,0.55), 0 0 20px rgba(253,230,138,0.16);
  animation: capSpringPop 220ms cubic-bezier(0.34, 1.56, 0.64, 1) both;
}}

/* Social Editorial Comment Box Mockup CTA (B14) */
.cta-stage {{ position: absolute; inset: 0; pointer-events: none; }}
.cta-card {{
  position: absolute; left: 140px; top: 342px; width: 800px;
  padding: 26px 32px 30px 32px; border-radius: 26px;
  background: rgba(16, 18, 28, 0.86);
  border: 1.5px solid rgba(253, 230, 138, 0.48);
  box-shadow: 0 26px 60px rgba(0,0,0,0.72), 0 0 36px rgba(196,181,253,0.18);
  animation: editorialStack 280ms cubic-bezier(0.22, 1, 0.36, 1) 100ms both;
}}
.cta-head {{
  display: flex; align-items: center; gap: 12px; margin-bottom: 18px;
}}
.cta-dot {{
  width: 11px; height: 11px; border-radius: 50%;
  background: #C4B5FD; box-shadow: 0 0 12px rgba(196,181,253,0.85);
}}
.cta-label {{
  font-size: 26px; font-weight: 600; color: #CBD5E1; letter-spacing: 0.02em;
}}
.cta-input-row {{
  display: flex; align-items: center; justify-content: space-between; gap: 18px;
}}
.cta-bubble {{
  flex: 1; display: flex; align-items: center; gap: 14px;
  padding: 18px 26px; border-radius: 999px;
  background: rgba(255, 255, 255, 0.08);
  border: 1.5px solid rgba(255, 255, 255, 0.24);
}}
.cta-ico {{ width: 32px; height: 32px; color: #FDE68A; flex-shrink: 0; }}
.cta-typed {{
  font-size: 40px; font-weight: 800; color: #F8FAFC; letter-spacing: 0.01em;
  display: inline-flex; align-items: baseline;
}}
.cta-ch {{
  display: inline-block;
  animation: ctaTypeChar 90ms ease-out both;
}}
.cta-caret {{
  display: inline-block; width: 3px; height: 38px; border-radius: 2px;
  background: #FDE68A; margin-left: 3px;
  animation: caretBlink 520ms steps(2) infinite;
}}
.cta-send {{
  padding: 18px 34px; border-radius: 999px;
  font-size: 32px; font-weight: 800; letter-spacing: 0.02em;
  background: rgba(196, 181, 253, 0.22); color: #E2E8F0;
  border: 1.5px solid rgba(196, 181, 253, 0.45);
  animation: ctaSendGlow 260ms cubic-bezier(0.34, 1.56, 0.64, 1) 1350ms both;
}}
@keyframes ctaTypeChar {{
  0%   {{ opacity: 0; transform: translateY(6px) scale(0.85); }}
  100% {{ opacity: 1; transform: translateY(0) scale(1); }}
}}
@keyframes caretBlink {{ 0% {{ opacity: 1; }} 100% {{ opacity: 0; }} }}
@keyframes ctaSendGlow {{
  0%   {{ background: rgba(196,181,253,0.22); color: #E2E8F0; transform: scale(1); box-shadow: none; }}
  55%  {{ background: #FDE68A; color: #141418; border-color: #FEF08A; transform: scale(1.12); box-shadow: 0 0 34px rgba(253,230,138,0.85); }}
  100% {{ background: #FDE68A; color: #141418; border-color: #FEF08A; transform: scale(1.0); box-shadow: 0 0 26px rgba(253,230,138,0.65); }}
}}

/* Full-width ultra-soft Bottom Gradient Scrim (32% height, zero visible edge!) & Soft Top Scrim (<= 0.34) */
.bottom-scrim {{
  position: absolute; left: 0; right: 0; bottom: 0; height: 32%; pointer-events: none;
  background: linear-gradient(to top, rgba(10,11,18,0.84) 0%, rgba(10,11,18,0.56) 44%, rgba(10,11,18,0.18) 76%, rgba(10,11,18,0.0) 100%);
}}
.top-scrim {{
  position: absolute; left: 0; right: 0; top: 0; height: 28%; pointer-events: none;
  background: linear-gradient(to bottom, rgba(10,11,18,0.34) 0%, rgba(10,11,18,0.20) 56%, rgba(10,11,18,0.0) 100%);
}}

/* === #9 Crimson Brush-Highlight 3-Font Overlap (V1 -> Editorial Pinterest palette) === */
.bh3-wrap {{ display: inline-flex; flex-direction: column; align-items: center; position: relative; padding: 8px 28px; }}
.bh3-kicker {{
  font-size: 38px; font-weight: 500; letter-spacing: 0.04em; color: #F8FAFC; opacity: 0.92;
  text-shadow: 0 2px 12px rgba(0,0,0,0.92); margin-bottom: 6px;
  animation: blurInGlow 220ms cubic-bezier(0.22, 1, 0.36, 1) 30ms both;
}}
.bh3-bar-wrap {{ position: relative; display: inline-block; padding: 10px 38px; }}
.bh3-bar {{
  position: absolute; inset: 4px 0; border-radius: 6px;
  background: linear-gradient(96deg, #991B1B 0%, #B91C1C 45%, #DC2626 100%);
  box-shadow: 0 12px 32px rgba(185, 28, 28, 0.50);
  transform: skewX(-6deg);
  animation: brushWipe 140ms cubic-bezier(0.22, 1, 0.36, 1) 100ms both;
}}
.bh3-main {{
  position: relative; z-index: 2; font-size: 86px; font-weight: 900; line-height: 1.04;
  letter-spacing: -0.02em; color: #F8FAFC; text-shadow: 0 4px 16px rgba(0,0,0,0.55);
  display: inline-block; animation: editorialStack 240ms cubic-bezier(0.22, 1, 0.36, 1) 130ms both;
}}
.bh3-script {{
  position: relative; z-index: 3; align-self: flex-end; margin-top: -20px; margin-right: -12px;
  font-family: 'Dancing Script', cursive; font-weight: 700; font-size: 82px; line-height: 1.08;
  color: #FDE68A; text-shadow: 0 0 26px rgba(253, 230, 138, 0.55), 0 4px 18px rgba(0,0,0,0.94);
  animation: maskReveal 220ms cubic-bezier(0.22, 1, 0.36, 1) 320ms both;
}}
@keyframes brushWipe {{
  0%   {{ clip-path: inset(0 100% 0 0); opacity: 0.3; }}
  100% {{ clip-path: inset(0 0 0 0); opacity: 1; }}
}}

/* === #10 Vector Bounding-Box Masked Rise (V2 -> Editorial Lavender/Ivory palette) === */
.vbbox-stage {{ position: absolute; left: 0; top: 0; width: {width}px; pointer-events: none; }}
.vbbox-guide {{
  position: absolute; top: 0; bottom: 0; width: 1px;
  background: linear-gradient(180deg, rgba(196,181,253,0.0) 0%, rgba(196,181,253,0.48) 25%, rgba(196,181,253,0.42) 75%, rgba(196,181,253,0.0) 100%);
  animation: vguideIn 220ms ease-out 20ms both;
}}
.vbbox-gl {{ left: 150px; }}
.vbbox-gr {{ right: 150px; }}
.vbbox-box {{
  position: absolute; left: 150px; width: 780px; padding: 30px 44px 36px 44px;
  background: rgba(16, 17, 26, 0.46);
  border: 1.5px solid rgba(196, 181, 253, 0.72);
  box-shadow: 0 18px 46px rgba(0,0,0,0.42), inset 0 0 28px rgba(196,181,253,0.10);
  animation: vguideIn 200ms ease-out 40ms both;
}}
.vdot {{
  position: absolute; width: 12px; height: 12px; border-radius: 50%;
  background: #F8FAFC; border: 2px solid #C4B5FD;
  box-shadow: 0 0 10px rgba(196,181,253,0.75);
}}
.vd-tl {{ left: -6px; top: -6px; }} .vd-tc {{ left: calc(50% - 6px); top: -6px; }} .vd-tr {{ right: -6px; top: -6px; }}
.vd-ml {{ left: -6px; top: calc(50% - 6px); }} .vd-mr {{ right: -6px; top: calc(50% - 6px); }}
.vd-bl {{ left: -6px; bottom: -6px; }} .vd-bc {{ left: calc(50% - 6px); bottom: -6px; }} .vd-br {{ right: -6px; bottom: -6px; }}
.vbbox-top {{
  font-size: 32px; font-weight: 500; color: #F8FAFC; opacity: 0.92; text-align: left; margin-bottom: 4px;
  animation: blurInGlow 180ms ease-out 60ms both;
}}
.vbbox-mask {{ overflow: hidden; padding: 6px 0; text-align: center; }}
.vbbox-main {{
  font-family: 'Playfair Display', serif; font-style: italic; font-weight: 800;
  font-size: 98px; line-height: 1.08; color: #C4B5FD;
  text-shadow: 0 0 32px rgba(196, 181, 253, 0.65), 0 4px 18px rgba(0,0,0,0.88);
  animation: vbboxRise 200ms cubic-bezier(0.16, 1, 0.3, 1) 120ms both;
}}
.vbbox-corner {{
  font-size: 32px; font-weight: 700; color: #FDE68A; text-align: right; margin-top: 2px; letter-spacing: 0.04em;
  text-shadow: 0 0 16px rgba(253,230,138,0.45);
  animation: capSpringPop 140ms cubic-bezier(0.34, 1.56, 0.64, 1) 320ms both;
}}
@keyframes vguideIn {{ 0% {{ opacity: 0; }} 100% {{ opacity: 1; }} }}
@keyframes vbboxRise {{
  0%   {{ opacity: 0; transform: translateY(42px); filter: blur(6px); }}
  100% {{ opacity: 1; transform: translateY(0); filter: blur(0); }}
}}

/* === #11 Editorial Rolling Odometer + Before/After Layered Dual-Card (V3 clean editorial, NO acid green!) === */
.odo-row {{
  display: inline-flex; align-items: baseline; justify-content: center; gap: 18px;
  animation: editorialStack 260ms cubic-bezier(0.22, 1, 0.36, 1) 40ms both;
}}
.odo-num {{
  font-family: 'Playfair Display', serif; font-style: italic; font-weight: 900;
  font-size: 108px; line-height: 0.96; color: #FDE68A;
  text-shadow: 0 0 32px rgba(253,230,138,0.62), 0 4px 20px rgba(0,0,0,0.92);
  font-variant-numeric: tabular-nums;
}}
.odo-side {{
  font-size: 74px; font-weight: 900; line-height: 1.04; color: #F8FAFC;
  text-shadow: 0 0 22px rgba(196,181,253,0.40), 0 4px 18px rgba(0,0,0,0.92);
}}
.odo-sub {{
  margin-top: 6px; font-size: 36px; font-weight: 600; letter-spacing: 0.06em; color: #C4B5FD;
  text-shadow: 0 2px 14px rgba(0,0,0,0.92);
  animation: blurInGlow 240ms ease-out 180ms both;
}}
.ba-stage {{ position: absolute; inset: 0; pointer-events: none; }}
.ba-card {{
  position: absolute; border-radius: 18px; overflow: hidden;
  box-shadow: 0 24px 52px rgba(0,0,0,0.72);
}}
.ba-card img {{ display: block; width: 100%; height: 100%; object-fit: cover; }}
.ba-before {{
  left: 148px; top: 360px; width: 320px; height: 355px; z-index: 2;
  border: 1.5px solid rgba(255,255,255,0.34);
  transform-origin: center bottom;
  animation: baBeforeIn 260ms cubic-bezier(0.22, 1, 0.36, 1) 80ms both;
}}
.ba-before img {{ filter: grayscale(100%) contrast(0.95) brightness(0.84); }}
.ba-after {{
  left: 448px; top: 322px; width: 410px; height: 420px; z-index: 3;
  border: 2px solid rgba(253, 230, 138, 0.78);
  box-shadow: 0 28px 60px rgba(0,0,0,0.78), 0 0 32px rgba(196,181,253,0.28);
  transform-origin: center bottom;
  animation: baAfterIn 280ms cubic-bezier(0.34, 1.56, 0.64, 1) 220ms both;
}}
.ba-after img {{ filter: contrast(1.08) saturate(1.14); }}
.ba-pill {{
  position: absolute; top: 14px; left: 14px; z-index: 4;
  padding: 6px 16px; border-radius: 999px; font-size: 20px; font-weight: 700; letter-spacing: 0.02em;
}}
.ba-pill-b {{ background: rgba(20, 20, 24, 0.78); color: #CBD5E1; border: 1px solid rgba(255,255,255,0.25); }}
.ba-pill-a {{ background: rgba(24, 24, 34, 0.84); color: #FDE68A; border: 1px solid rgba(253,230,138,0.65); }}
@keyframes baBeforeIn {{
  0%   {{ opacity: 0; transform: translateX(-44px) rotate(-9deg) scale(0.88); filter: blur(6px); }}
  100% {{ opacity: 1; transform: translateX(0) rotate(-4deg) scale(1); filter: blur(0); }}
}}
@keyframes baAfterIn {{
  0%   {{ opacity: 0; transform: translateX(52px) rotate(8deg) scale(0.86); filter: blur(6px); }}
  100% {{ opacity: 1; transform: translateX(0) rotate(2.5deg) scale(1); filter: blur(0); }}
}}

/* === #12 Smoky Feathered Halo + Per-Character Ink-Glow Sweep (~35ms/char, V4) === */
.ink-halo-wrap {{
  display: inline-flex; flex-direction: column; align-items: center; padding: 26px 56px; border-radius: 999px;
  background: radial-gradient(ellipse at center, rgba(14,15,24,0.76) 0%, rgba(14,15,24,0.46) 58%, rgba(14,15,24,0.0) 86%);
}}
.ink-kicker {{
  font-size: 34px; font-weight: 700; letter-spacing: 0.12em; color: #FDE68A; margin-bottom: 6px;
  text-shadow: 0 0 18px rgba(253,230,138,0.45);
  animation: blurInGlow 200ms ease-out 30ms both;
}}
.ink-line {{
  font-family: 'Playfair Display', serif; font-style: italic; font-weight: 800;
  font-size: 84px; line-height: 1.12; color: #F8FAFC; white-space: nowrap;
}}
.ink-sp {{ display: inline-block; width: 0.28em; }}
.ink-ch {{
  display: inline-block; color: #C4B5FD;
  text-shadow: 0 0 26px rgba(196,181,253,0.72), 0 4px 16px rgba(0,0,0,0.92);
  animation: inkCharSweep 220ms cubic-bezier(0.22, 1, 0.36, 1) both;
}}
@keyframes inkCharSweep {{
  0%   {{ opacity: 0; filter: blur(9px); transform: scale(1.22) translateY(8px); color: #FDE68A; }}
  60%  {{ opacity: 1; filter: blur(2px); transform: scale(1.04) translateY(0); color: #E9D5FF; }}
  100% {{ opacity: 1; filter: blur(0); transform: scale(1.0) translateY(0); color: #C4B5FD; }}
}}

</style>
</head>
<body>
  {'<div class="top-scrim"></div>' if use_top_scrim else ''}
  {'<div class="bottom-scrim"></div>' if use_bottom_scrim else ''}
  {hero_html}
  {extra_layer_html}
  <div class="sub-rail" id="subRail">{cap_html}</div>
  <script>
    (function() {{
      const POL_START = {pol_start_ms};
      const POL_END = {pol_end_ms};
      const PUNCHES = {punches_json};
      const ODO = {json.dumps(odo_cfg)};
      window.__setTimeMs = function(tMs) {{
        const anims = document.getAnimations({{ subtree: true }});
        for (const a of anims) {{
          a.pause();
          a.currentTime = tMs;
        }}
        if (ODO.active) {{
          const el = document.getElementById('odoNum');
          if (el) {{
            const raw = Math.max(0, Math.min(1, (tMs - ODO.start_ms) / Math.max(1, ODO.dur_ms)));
            const eased = 1 - Math.pow(1 - raw, 3);
            const val = Math.round(eased * ODO.target);
            el.textContent = ODO.pad > 0 ? String(val).padStart(ODO.pad, '0') : String(val);
          }}
        }}
        const inPolarity = (POL_START >= 0 && tMs >= POL_START && tMs < POL_END);
        const pol = document.getElementById('polarityFull');
        if (pol) {{
          pol.style.opacity = inPolarity ? '1' : '0';
          for (let idx = 0; idx < PUNCHES.length; idx++) {{
            const el = document.getElementById('polPunch' + idx);
            if (!el) continue;
            const ps = Number(el.dataset.ps || 0);
            const pe = Number(el.dataset.pe || 0);
            el.classList.toggle('shown', inPolarity && tMs >= ps && tMs < pe);
          }}
        }}
        const rail = document.getElementById('subRail');
        if (rail) rail.classList.toggle('on-light', inPolarity);
        const pages = document.querySelectorAll('.cap-page');
        let shown = false;
        for (const pg of pages) {{
          const ps = Number(pg.dataset.ps || 0);
          const pe = Number(pg.dataset.pe || 999999);
          const active = (tMs >= ps && tMs <= pe);
          pg.classList.toggle('visible', active);
          if (active) shown = true;
        }}
        if (!shown && pages.length) pages[pages.length - 1].classList.add('visible');
        const spans = document.querySelectorAll('.cap-page.visible .sub-w');
        for (const sp of spans) {{
          const s = Number(sp.dataset.s || 0);
          const e = Number(sp.dataset.e || 0);
          sp.classList.remove('active', 'spoken');
          if (tMs >= s && tMs <= e) sp.classList.add('active');
          else if (tMs > e) sp.classList.add('spoken');
        }}
      }};
    }})();
  </script>
</body></html>"""


def _launch_browser(pw: Any) -> Any:
    exe = CHROME_BIN if Path(CHROME_BIN).is_file() else None
    return pw.chromium.launch(executable_path=exe, headless=True, args=["--no-sandbox", "--disable-gpu", "--allow-file-access-from-files"])


def render_beat_mov(
    page: Any,
    beat: dict[str, Any],
    out_mov: Path,
    *,
    style_name: str = "editorial_pinterest",
    fps: int = 30,
    width: int = 1080,
    height: int = 1920,
    alpha_codec: str = "qtrle",
    face_box: dict[str, int] | None = None,
    use_real_paper_bg: bool = False,
    has_screen_strip: bool = False,
    broll_placement: dict[str, Any] | None = None,
) -> dict[str, Any]:
    out_mov.parent.mkdir(parents=True, exist_ok=True)
    dur_s = max(0.3, float(beat.get("duration_s") or (float(beat.get("end_s", 1.0)) - float(beat.get("start_s", 0.0)))))
    n_frames = max(2, int(round(dur_s * fps)))
    html_str = build_beat_html(
        beat, style_name=style_name, width=width, height=height, face_box=face_box,
        use_real_paper_bg=use_real_paper_bg, has_screen_strip=has_screen_strip,
        broll_placement=broll_placement,
    )

    t0 = time.monotonic()
    page.set_viewport_size({"width": width, "height": height})
    with tempfile.NamedTemporaryFile("w", suffix=".html", encoding="utf-8", delete=False) as tf:
        tf.write(html_str)
        tmp_html = Path(tf.name)
    try:
        page.goto(tmp_html.as_uri(), wait_until="load")
        page.evaluate("() => document.fonts.ready")

        codec_args = ["-c:v", "qtrle", "-pix_fmt", "argb"] if alpha_codec == "qtrle" else ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le"]
        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-f", "image2pipe", "-vcodec", "png", "-r", str(int(fps)), "-i", "-",
            *codec_args, "-map_metadata", "-1", str(out_mov),
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            assert proc.stdin is not None
            for i in range(n_frames):
                t_ms = round(i * 1000.0 / fps, 3)
                page.evaluate("(ms) => window.__setTimeMs(ms)", t_ms)
                proc.stdin.write(page.screenshot(type="png", omit_background=True))
            proc.stdin.close()
            stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
            ret = proc.wait(timeout=180)
            if ret != 0:
                raise RuntimeError(f"FFmpeg alpha encode failed ({out_mov.name}): {stderr.strip()}")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)
    finally:
        tmp_html.unlink(missing_ok=True)

    elapsed = round(time.monotonic() - t0, 3)
    return {"beat_id": beat.get("beat_id"), "mov": str(out_mov), "frames": n_frames, "fps": fps, "elapsed_s": elapsed, "render_fps": round(n_frames / max(elapsed, 0.01), 2)}


def render_specimen_sheet(out_jpg: Path, source_video: Path | None = None, style_name: str = "editorial_pinterest") -> dict[str, Any]:
    from playwright.sync_api import sync_playwright
    from PIL import Image, ImageDraw, ImageFont

    bg_im = Image.new("RGBA", (1080, 1920), (22, 24, 30, 255))
    if source_video and source_video.is_file():
        with tempfile.TemporaryDirectory() as td:
            fp = Path(td) / "bg.jpg"
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-ss", "2.0", "-i", str(source_video), "-frames:v", "1",
                 "-vf", "scale=1080:1920:flags=lanczos:force_original_aspect_ratio=increase,crop=1080:1920", str(fp)],
                capture_output=True, timeout=30, check=False,
            )
            if fp.is_file():
                bg_im = Image.open(fp).convert("RGBA")

    specimens = [
        ("1. Blur-in Glow", {"beat_id": "S1", "start_s": 0.0, "duration_s": 2.0, "headline_text": "Video Sản Phẩm", "subtitle_text": "Phía trên đây là video sản phẩm", "text_anim_style": "blur_in_glow"}, 600),
        ("2. Multi-size Stack", {"beat_id": "S2", "start_s": 0.0, "duration_s": 2.0, "headline_text": "3 Ảnh Chụp Vội", "subtitle_text": "Và phía dưới là 3 ảnh sản phẩm", "text_anim_style": "multi_size_editorial_stack"}, 600),
        ("3. Vertical Kinetic", {"beat_id": "S3", "start_s": 0.0, "duration_s": 2.0, "headline_text": "Ánh sáng Studio", "subtitle_text": "Bước 2, dựng ánh sáng studio chân thật", "text_anim_style": "vertical_kinetic_stack"}, 600),
        ("4. Polarity Dark-Ink", {"beat_id": "S4", "start_s": 0.0, "duration_s": 2.0, "headline_text": "Giả Trân · Nhựa", "subtitle_text": "Nhưng mắc căn bệnh giả trân bóng bẩy", "text_anim_style": "polarity_rapid_font_swap"}, 220),
        ("5. Clip-path Mask", {"beat_id": "S5", "start_s": 0.0, "duration_s": 2.0, "headline_text": "Overpowers Agency", "subtitle_text": "Và mình là Thành tại Overpowers Agency", "text_anim_style": "clip_path_mask_reveal"}, 600),
        ("6. Tactile Paper Card", {"beat_id": "S6", "start_s": 0.0, "duration_s": 2.0, "headline_text": "01 · Khóa kết cấu", "subtitle_text": "Bước 1, khóa chặt kết cấu sản phẩm", "text_anim_style": "tactile_paper_card_slide"}, 600),
        ("7. Script Glow CTA", {"beat_id": "S7", "start_s": 0.0, "duration_s": 2.0, "headline_text": "Nhận Bộ Prompt", "subtitle_text": "Hãy bình luận chữ Prompt bên dưới nhé", "text_anim_style": "handwritten_script_glow"}, 600),
        ("8. Clean Breathing", {"beat_id": "S8", "start_s": 0.0, "duration_s": 2.0, "headline_text": "", "subtitle_text": "Rất nhiều bạn dùng AI tạo ảnh sản phẩm", "text_anim_style": "clean_minimal_caption"}, 600),
    ]

    panels: list[tuple[str, Image.Image]] = []
    with sync_playwright() as pw:
        br = _launch_browser(pw)
        pg = br.new_page(viewport={"width": 1080, "height": 1920})
        for title, beat, t_ms in specimens:
            with tempfile.NamedTemporaryFile("w", suffix=".html", encoding="utf-8", delete=False) as tf:
                tf.write(build_beat_html(beat, style_name=style_name, width=1080, height=1920))
                tmp_h = Path(tf.name)
            try:
                pg.goto(tmp_h.as_uri(), wait_until="load")
                pg.evaluate("() => document.fonts.ready")
                pg.evaluate("(ms) => window.__setTimeMs(ms)", t_ms)
                ov = Image.open(io.BytesIO(pg.screenshot(type="png", omit_background=True))).convert("RGBA")
            finally:
                tmp_h.unlink(missing_ok=True)
            comp = Image.alpha_composite(bg_im.copy(), ov).convert("RGB").resize((360, 640), Image.Resampling.LANCZOS)
            panels.append((title, comp))
        br.close()

    cols, rows, pad, hdr = 4, 2, 12, 30
    canvas = Image.new("RGB", (cols * (360 + pad) + pad, rows * (640 + hdr + pad) + pad), (12, 13, 18))
    dr = ImageDraw.Draw(canvas)
    try:
        ft = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 16)
    except Exception:
        ft = ImageFont.load_default()
    for i, (title, im) in enumerate(panels):
        r, c = divmod(i, cols)
        x = pad + c * (360 + pad)
        y = pad + r * (640 + hdr + pad)
        dr.rectangle([x, y, x + 360, y + hdr], fill=(24, 26, 36))
        dr.text((x + 8, y + 6), title, fill=(248, 250, 252), font=ft)
        canvas.paste(im, (x, y + hdr))
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_jpg, quality=90)
    return {"specimen_sheet": str(out_jpg), "panels": len(panels)}


def render_specimen_9_to_12(
    out_jpg: Path,
    source_video: Path | None = None,
    style_name: str = "editorial_pinterest",
    before_img: Path | None = None,
    after_img: Path | None = None,
) -> dict[str, Any]:
    """Render 2x2 high-res specimen sheet of the 4 new editorial styles (#9..#12) over a real frame."""
    from playwright.sync_api import sync_playwright
    from PIL import Image, ImageDraw, ImageFont

    bg_im = Image.new("RGBA", (1080, 1920), (22, 24, 30, 255))
    if source_video and source_video.is_file():
        with tempfile.TemporaryDirectory() as td:
            fp = Path(td) / "bg.jpg"
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-ss", "2.0", "-i", str(source_video), "-frames:v", "1",
                 "-vf", "scale=1080:1920:flags=lanczos:force_original_aspect_ratio=increase,crop=1080:1920", str(fp)],
                capture_output=True, timeout=30, check=False,
            )
            if fp.is_file():
                bg_im = Image.open(fp).convert("RGBA")

    ba_placement = None
    if before_img and after_img and before_img.is_file() and after_img.is_file():
        ba_placement = {"mode": "before_after_cards", "before_image": str(before_img), "after_image": str(after_img)}

    specimens = [
        ("#9 Brush-Highlight 3-Font", {"beat_id": "S9", "start_s": 0.0, "duration_s": 2.8, "headline_text": "Bước 02 · Ánh sáng · Studio", "subtitle_text": "Bước 2, dựng ánh sáng studio và đổ bóng chân thật", "text_anim_style": "brush_highlight_3font"}, None, 750),
        ("#10 Vector BBox Masked Rise", {"beat_id": "S10", "start_s": 0.0, "duration_s": 2.4, "headline_text": "Phòng ban · Media · Agency", "subtitle_text": "Tại phòng ban Media của Overpowers Agency", "text_anim_style": "vector_bbox_masked_rise"}, None, 650),
        ("#11 Odometer + Before/After", {"beat_id": "S11", "start_s": 0.0, "duration_s": 2.6, "headline_text": "3 Bước · Xưởng Media", "subtitle_text": "Xử lý trên hệ thống Xưởng Media với 3 bước", "text_anim_style": "before_after_odometer"}, ba_placement, 880),
        ("#12 Smoky Halo + Ink Sweep", {"beat_id": "S12", "start_s": 0.0, "duration_s": 3.2, "headline_text": "03 · Camera Điện ảnh", "subtitle_text": "Chuyển động camera mượt như ống kính điện ảnh", "text_anim_style": "smoky_halo_ink_sweep"}, {"mode": "cutaway"}, 900),
    ]

    panels: list[tuple[str, Image.Image]] = []
    with sync_playwright() as pw:
        br = _launch_browser(pw)
        pg = br.new_page(viewport={"width": 1080, "height": 1920})
        for title, beat, pl, t_ms in specimens:
            with tempfile.NamedTemporaryFile("w", suffix=".html", encoding="utf-8", delete=False) as tf:
                tf.write(build_beat_html(beat, style_name=style_name, width=1080, height=1920, broll_placement=pl))
                tmp_h = Path(tf.name)
            try:
                pg.goto(tmp_h.as_uri(), wait_until="load")
                pg.evaluate("() => document.fonts.ready")
                pg.evaluate("(ms) => window.__setTimeMs(ms)", t_ms)
                ov = Image.open(io.BytesIO(pg.screenshot(type="png", omit_background=True))).convert("RGBA")
            finally:
                tmp_h.unlink(missing_ok=True)
            comp = Image.alpha_composite(bg_im.copy(), ov).convert("RGB").resize((420, 746), Image.Resampling.LANCZOS)
            panels.append((title, comp))
        br.close()

    cols, rows, pad, hdr = 2, 2, 12, 32
    canvas = Image.new("RGB", (cols * (420 + pad) + pad, rows * (746 + hdr + pad) + pad), (12, 13, 18))
    dr = ImageDraw.Draw(canvas)
    try:
        ft = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 17)
    except Exception:
        ft = ImageFont.load_default()
    for i, (title, im) in enumerate(panels):
        r, c = divmod(i, cols)
        x = pad + c * (420 + pad)
        y = pad + r * (746 + hdr + pad)
        dr.rectangle([x, y, x + 420, y + hdr], fill=(24, 26, 36))
        dr.text((x + 10, y + 6), title, fill=(248, 250, 252), font=ft)
        canvas.paste(im, (x, y + hdr))
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_jpg, quality=92)
    return {"specimen_9_to_12": str(out_jpg), "panels": len(panels)}


def main() -> int:
    ap = argparse.ArgumentParser(description="Deterministic HTML/CSS/WAAPI alpha overlay renderer (v12.5 — 12 Bible styles) + visual_events.json emitter.")
    ap.add_argument("--beats", help="Path to beats.json")
    ap.add_argument("--probe", help="Optional probe.json for face_box clearance")
    ap.add_argument("--broll-plan", help="Optional broll_plan.json for screen_strip, product_video_card, polaroid_fan_3, before_after_cards, cutaway layouts")
    ap.add_argument("--events-out", help="Optional output path for visual_events.json (used by audio_designer.py 3-tier sync)")
    ap.add_argument("--style", default="editorial_pinterest", choices=sorted(STYLE_THEMES.keys()), help="Style Pack name")
    ap.add_argument("--overlay-dir", help="Output directory for <beat_id>.mov files")
    ap.add_argument("--only-beats", help="Partial re-render: comma-separated beat IDs")
    ap.add_argument("--preview-sample", action="store_true", help="Approve-First: render only beats starting before 15.0s")
    ap.add_argument("--use-real-paper-bg", action="store_true", help="Keep Polarity Cut transparent so composer lays Paper 1.mp4 underneath")
    ap.add_argument("--fps", type=int, default=30, help="Overlay FPS (default 30)")
    ap.add_argument("--alpha-codec", default="qtrle", choices=("qtrle", "prores"), help="Alpha codec")
    ap.add_argument("--specimen-sheet", help="Render 8-style specimen sheet JPG over --source-frame")
    ap.add_argument("--specimen-9-to-12", help="Render 2x2 specimen sheet of new styles #9..#12 over --source-frame")
    ap.add_argument("--before-img", help="Optional Before image for #11 specimen")
    ap.add_argument("--after-img", help="Optional After image for #11 specimen")
    ap.add_argument("--source-frame", help="Source MP4 for specimen sheet background")
    args = ap.parse_args()

    if args.specimen_sheet:
        res = render_specimen_sheet(Path(args.specimen_sheet), Path(args.source_frame) if args.source_frame else None, style_name=args.style)
        print(json.dumps(res, ensure_ascii=False))
        return 0

    if args.specimen_9_to_12:
        res = render_specimen_9_to_12(
            Path(args.specimen_9_to_12),
            Path(args.source_frame) if args.source_frame else None,
            style_name=args.style,
            before_img=Path(args.before_img) if args.before_img else None,
            after_img=Path(args.after_img) if args.after_img else None,
        )
        print(json.dumps(res, ensure_ascii=False))
        return 0

    if not args.beats or not args.overlay_dir:
        raise SystemExit("Provide --beats and --overlay-dir (or --specimen-sheet)")

    doc = json.loads(Path(args.beats).read_text(encoding="utf-8"))
    beats = list(doc.get("beats") or [])
    if args.preview_sample:
        beats = [b for b in beats if float(b.get("start_s", 0.0)) < 15.0]
    if args.only_beats:
        wanted = {x.strip().upper() for x in args.only_beats.split(",") if x.strip()}
        beats = [b for b in beats if str(b.get("beat_id", "")).upper() in wanted]
    if not beats:
        raise SystemExit("No beats matched filter")

    face_box = None
    if args.probe and Path(args.probe).is_file():
        pdoc = json.loads(Path(args.probe).read_text(encoding="utf-8"))
        fb = pdoc.get("face_box")
        if isinstance(fb, dict) and pdoc.get("width") and pdoc.get("height"):
            sx, sy = 1080.0 / float(pdoc["width"]), 1920.0 / float(pdoc["height"])
            face_box = {k: int(round(v * (sx if k in ("x", "w") else sy))) for k, v in fb.items()}

    broll_by_beat: dict[str, dict[str, Any]] = {}
    if args.broll_plan and Path(args.broll_plan).is_file():
        bp = json.loads(Path(args.broll_plan).read_text(encoding="utf-8"))
        for p in (bp.get("placements") or []):
            broll_by_beat[str(p.get("beat_id"))] = p

    all_events: list[dict[str, Any]] = []
    for b in beats:
        all_events.extend(collect_beat_visual_events(b, broll_by_beat.get(str(b["beat_id"]))))
    if args.events_out:
        ep = Path(args.events_out)
        ep.parent.mkdir(parents=True, exist_ok=True)
        ep.write_text(json.dumps({"events": all_events}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    from playwright.sync_api import sync_playwright
    out_dir = Path(args.overlay_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    with sync_playwright() as pw:
        br = _launch_browser(pw)
        pg = br.new_page(viewport={"width": 1080, "height": 1920})
        for b in beats:
            pl = broll_by_beat.get(str(b["beat_id"]))
            results.append(render_beat_mov(
                pg, b, out_dir / f"{b['beat_id']}.mov",
                style_name=args.style, fps=args.fps, alpha_codec=args.alpha_codec,
                face_box=face_box, use_real_paper_bg=args.use_real_paper_bg,
                has_screen_strip=bool(pl and pl.get("mode") == "screen_strip"),
                broll_placement=pl,
            ))
        br.close()
    print(json.dumps({"rendered": len(results), "visual_events": len(all_events), "results": results}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
