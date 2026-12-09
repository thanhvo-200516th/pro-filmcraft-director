#!/usr/bin/env python3
"""Dynamic & Portable Neon HUD Tutorial Engine (v13.1.0 — Calibrated V5.1 Spec).

Implements Transcript-First Component Routing for `--style neon_hud_tutorial`:
- Zero hardcoded demo clip text: all titles, step names, Active Line Focus lines,
  slider labels, and CTA keywords are dynamically derived from `beats.json` / transcript.
- 5 calibrated transition styles (`nh_transitions`): 260-300ms expoOut HUD slide-swap,
  T1 refined 5-8px RGB chromatic aberration (220ms), T2/T3/T4 1.00-1.02s breathing
  bumpers with smooth wipe-up exit (0% face ghosting), T5 asymmetric exposure flash
  (70ms attack + 225ms decay), plus 340ms +3.0% damped A-roll elastic scale-kicks.
- Native SVG `<linearGradient>` + `<feGaussianBlur>` behind-head CTA depth text with
  automatic `rvm-matte` detection & graceful fallback to `upper_hud_fallback` when
  `rvm-matte` or GPU matting is unavailable.
- Hybrid HyperFrames v0.10.15 ProRes 4444 + Playwright v12.5 rendering with automatic
  per-block fallback to Playwright when HyperFrames CLI is absent or unhealthy.
- Supports both `--mode fast-mp4` (60fps bt709/tv MP4) and FilmCraft 8-track `.fcproj`.
"""
from __future__ import annotations

import base64
import html as html_lib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIR = SKILL_ROOT / "engine"
FONTS_DIR = SKILL_ROOT / "styles" / "_fonts"
PRESET_PATH = SKILL_ROOT / "presets" / "neon_hud_tutorial.json"
CHROME_BIN = "/usr/bin/google-chrome"

if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from adapters.filmcraft_adapter import _probe_dur, _sanitize_non_overlapping, build_fcproj  # noqa: E402
from adapters.hyperframes_adapter import build_hyperframes_composition, detect_hyperframes_cli  # noqa: E402

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm"}

SPEAKER_INTRO_RE = re.compile(r"(mình\s+là|tôi\s+là|em\s+là|xin\s+chào|hiện\s+đang\s+làm|founder|agency|chào\s+các\s+bạn)", re.I)
PAIN_RE = re.compile(r"(giả\s+trân|bóng\s+bẩy|nhựa|không\s+thật|căn\s+bệnh|sai\s+lầm|vấn\s+đề|thất\s+bại|lỗi|tốn\s+kém|chậm|kém|xấu)", re.I)
ROADMAP_RE = re.compile(r"(hệ\s+thống|quy\s+trình|\d+\s+bước|ba\s+bước|hai\s+bước|bốn\s+bước|như\s+sau|framework|pipeline|công\s+thức)", re.I)
STEP_RE = re.compile(r"(?:^|\b)(?:bước|step|quy\s+tắc|nguyên\s+tắc|rule)\s*(?:số\s*)?([1-9])\b", re.I)
COMPARE_RE = re.compile(r"(ánh\s+sáng|so\s+sánh|trước\s+và\s+sau|before|after|studio|khác\s+biệt|khuyết\s+điểm|mượt\s+mà|nâng\s+cấp)", re.I)
CINEMA_RE = re.compile(r"(camera|ống\s+kính|điện\s+ảnh|góc\s+quay|chuyển\s+động|cinematic|lens|85mm|24fps|dolly)", re.I)
BEFORE_MULTI_RE = re.compile(r"(3\s+ảnh|ba\s+ảnh|ảnh\s+gốc|chụp\s+vội|phía\s+dưới|đầu\s+vào|nguyên\s+liệu|raw\s+photo)", re.I)
RESOURCE_RE = re.compile(r"(bộ\s+câu|tài\s+liệu|file|pdf|checklist|template|bộ\s+prompt|quà\s+tặng|full\s+prompt)", re.I)
CTA_RE = re.compile(r"(bình\s+luận|comment|nhắn\s+(?:ở\s+)?bên\s+dưới|gõ\s+từ|inbox|gửi\s+tặng|để\s+lại|link\s+bio)", re.I)

HYPERFRAMES_COMPONENTS: frozenset[str] = frozenset({
    "nh_before_3photos",
    "nh_pain_split_inspector",
    "nh_sysboot_roadmap",
    "nh_chapter_bumper",
    "nh_before_after_slider",
    "nh_cta_depth_100",
    "nh_cta_pdf_morph",
    "T1_rgb_aberration",
    "T5_asymmetric_flash",
    "T_hud_whip_scanline",
})


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").strip()


def _esc(text: str) -> str:
    return html_lib.escape(_nfc(text), quote=True)


def load_neon_hud_preset(preset_path: Path | None = None) -> dict[str, Any]:
    p = preset_path or PRESET_PATH
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    raise FileNotFoundError(f"Missing neon_hud_tutorial preset: {p}")


def detect_rvm_matte(*, force_no_matte: bool = False) -> tuple[str | None, str]:
    """Detect `rvm-matte` binary for foreground person matting in CTA depth block."""
    if force_no_matte or os.environ.get("NEON_HUD_DISABLE_RVM_MATTE", "").strip() in ("1", "true", "yes"):
        return None, "disabled by flag/env (graceful upper_hud_fallback)"
    cand = os.environ.get("RVM_MATTE_BIN") or shutil.which("rvm-matte")
    if not cand:
        local_bin = Path.home() / ".local" / "bin" / "rvm-matte"
        if local_bin.is_file():
            cand = str(local_bin)
    if not cand:
        return None, "rvm-matte binary not found on PATH or ~/.local/bin/rvm-matte"
    p = Path(cand)
    if not p.is_file():
        return None, f"RVM_MATTE_BIN points to missing file: {cand}"
    return str(p), f"ready ({p})"


def _compute_headroom_1080(probe: dict[str, Any] | None, preset: dict[str, Any]) -> dict[str, int]:
    """Compute speaker crown_y scaled to 1080x1920 and safe Upper HUD bottom ceiling."""
    hr = preset.get("headroom", {})
    clearance = int(hr.get("min_clearance_above_crown_px", 16))
    default_crown = int(hr.get("default_crown_y_1080", 809))
    max_bottom_cap = int(hr.get("upper_hud_max_bottom_px", 770))
    top_px = int(hr.get("upper_hud_top_px", 112))

    crown_y = default_crown
    if isinstance(probe, dict):
        fb = probe.get("face_box")
        src_h = int(probe.get("height") or 0)
        if isinstance(fb, dict) and src_h > 0:
            raw_cy = fb.get("crown_y", fb.get("y"))
            if raw_cy is not None:
                crown_y = int(round(float(raw_cy) * (1920.0 / float(src_h))))

    hud_max_bottom = max(460, min(max_bottom_cap, crown_y - clearance))
    hud_height = max(320, hud_max_bottom - top_px)
    return {
        "crown_y": crown_y,
        "hud_top_px": top_px,
        "hud_max_bottom_px": hud_max_bottom,
        "hud_height_px": hud_height,
        "clearance_px": max(clearance, crown_y - hud_max_bottom),
    }


def _split_active_lines(text: str, max_lines: int = 4) -> list[str]:
    """Split a beat's spoken text into 2..max_lines readable mobile-sized lines for Active Line Focus."""
    raw = _nfc(text)
    if not raw:
        return ["Tối ưu quy trình từng bước"]
    clauses = [c.strip(" ,;:-") for c in re.split(r"[,.;!?\n]+", raw) if c.strip(" ,;:-")]
    if len(clauses) >= 2:
        lines: list[str] = []
        for c in clauses:
            words = c.split()
            if len(words) <= 9:
                lines.append(c)
            else:
                mid = len(words) // 2
                lines.append(" ".join(words[:mid]))
                lines.append(" ".join(words[mid:]))
        return lines[:max_lines]
    words = raw.split()
    if len(words) <= 6:
        return [raw]
    n_lines = min(max_lines, max(2, (len(words) + 5) // 6))
    chunk = max(1, (len(words) + n_lines - 1) // n_lines)
    return [" ".join(words[i : i + chunk]) for i in range(0, len(words), chunk)][:max_lines]


def _extract_short_title(beat: dict[str, Any], fallback: str, max_words: int = 5) -> str:
    hl = _nfc(str(beat.get("headline_text") or ""))
    if hl:
        # Remove leading step markers like "01 · " when used as clean pill title
        cleaned = re.sub(r"^(?:bước\s*)?0?[1-9]\s*[·:\-–]\s*", "", hl, flags=re.I).strip()
        if cleaned:
            return " ".join(cleaned.split()[:max_words])
    txt = _nfc(str(beat.get("subtitle_text") or beat.get("text") or ""))
    if txt:
        words = [w.strip(",.!?:;\"'") for w in txt.split() if w.strip(",.!?:;\"'")]
        if words:
            return " ".join(words[:max_words])
    return fallback


def _extract_speaker_info(text: str, headline: str) -> tuple[str, str]:
    """Dynamically extract speaker name & org/role from self-intro transcript."""
    t = _nfc(text)
    m_name = re.search(r"(?:mình|tôi|em)\s+là\s+([A-ZÀ-Ỹa-zà-ỹ0-9_]+(?:\s+[A-ZÀ-Ỹ][a-zà-ỹ]+)?)", t, re.I)
    name = m_name.group(1).strip(" ,.") if m_name else (_nfc(headline) or "Host")
    m_org = re.search(r"(?:tại|ở|của|@)\s+([A-ZÀ-Ỹa-zà-ỹ0-9][^\.,;!?\n]{2,36})", t, re.I)
    org = m_org.group(1).strip(" ,.") if m_org else (headline if headline and headline.lower() != name.lower() else "Media Team")
    return name, org


def _extract_cta_keyword(beat: dict[str, Any]) -> str:
    """Extract CTA depth keyword dynamically from beat text/headline (NEVER hardcoded '100' or 'PROMPT')."""
    txt = _nfc(str(beat.get("subtitle_text") or beat.get("text") or ""))
    hl = _nfc(str(beat.get("headline_text") or ""))
    # 1. Explicit quoted keyword e.g. bình luận "Prompt" or comment 'GUIDE'
    for src in (txt, hl):
        m_q = re.search(r'["“\'「]([A-Za-zÀ-ỹ0-9 _\-]{2,18})["”\'」]', src)
        if m_q:
            return m_q.group(1).strip().upper()
    # 2. Keyword immediately after "chữ / từ / bình luận / comment / gõ"
    m_kw = re.search(
        r"(?:chữ|từ|bình\s+luận|comment|gõ|nhắn)\s+(?:từ\s+|chữ\s+)?([A-Za-zÀ-ỹ0-9]{2,14})\b",
        txt,
        re.I,
    )
    if m_kw:
        cand = m_kw.group(1).strip().upper()
        if cand not in {"Ở", "BÊN", "DƯỚI", "NGAY", "CHO", "VÀO", "NHÉ", "NÀY", "ĐỂ", "NHẬN"}:
            return cand
    # 3. Fallback to headline's strongest word(s)
    if hl:
        toks = [w.strip(".,!?:;\"'") for w in hl.split() if len(w.strip(".,!?:;\"'")) >= 2]
        if toks:
            return " ".join(toks[-2:] if len(toks) >= 2 and len(toks[-1]) <= 4 else toks[-1:]).upper()[:14]
    return "NHẬN NGAY"


def _extract_pain_bullets(beat: dict[str, Any]) -> list[str]:
    """Extract up to 3 crisp pain-point strike labels dynamically from transcript clauses/words."""
    txt = _nfc(str(beat.get("subtitle_text") or beat.get("text") or ""))
    hl = _nfc(str(beat.get("headline_text") or ""))
    parts = [p.strip(" ,;:-") for p in re.split(r"[·,;|\n]+", hl) if p.strip(" ,;:-")]
    if len(parts) < 3 and txt:
        clauses = [c.strip(" ,;:-") for c in re.split(r"[,.;!?\n]+", txt) if len(c.strip()) >= 4]
        for c in clauses:
            short = " ".join(c.split()[:4])
            if short and short.lower() not in {x.lower() for x in parts}:
                parts.append(short)
    if not parts:
        parts = ["Lỗi thường gặp", "Thiếu tự nhiên", "Giảm tỷ lệ giữ chân"]
    while len(parts) < 3:
        parts.append(parts[-1])
    return parts[:3]


def _extract_compare_labels(beat: dict[str, Any]) -> tuple[str, str]:
    """Extract dynamic Before / After labels from comparison beat transcript."""
    txt = _nfc(str(beat.get("subtitle_text") or beat.get("text") or "")).lower()
    if "ánh sáng" in txt or "studio" in txt:
        return "Ánh sáng phẳng · Lỗi", "Ánh sáng Studio · Tự nhiên"
    if "chất lượng" in txt or "nét" in txt:
        return "Bản gốc · Thiếu chi tiết", "Bản tối ưu · Sắc nét"
    title = _extract_short_title(beat, "Tối ưu Studio", max_words=4)
    return "Chưa tối ưu · Before", f"{title} · After"


def _extract_resource_filename(beat: dict[str, Any], cta_kw: str) -> str:
    txt = _nfc(str(beat.get("headline_text") or beat.get("subtitle_text") or beat.get("text") or ""))
    m_pdf = re.search(r"([A-Za-z0-9_\-]{3,36}\.pdf)", txt, re.I)
    if m_pdf:
        return m_pdf.group(1)
    slug = re.sub(r"[^A-Za-z0-9]+", "_", unicodedata.normalize("NFKD", cta_kw).encode("ascii", "ignore").decode("ascii")).strip("_")
    return f"Tai_Lieu_{slug or 'Huong_Dan'}.pdf"


def _detect_step_number(beat: dict[str, Any]) -> int | None:
    li = beat.get("list_index")
    if isinstance(li, int) and 1 <= li <= 9:
        return li
    for field in ("headline_text", "subtitle_text", "text"):
        m = STEP_RE.search(_nfc(str(beat.get(field) or "")))
        if m:
            return int(m.group(1))
    return None


def _classify_beat_component(
    beat: dict[str, Any],
    idx: int,
    total_beats: int,
    *,
    seen_pain: bool,
    seen_roadmap: bool,
    step_num: int | None,
) -> str:
    """Transcript-First semantic classifier: maps each beat to its true narrative component."""
    txt = _nfc(str(beat.get("subtitle_text") or beat.get("text") or ""))
    hl = _nfc(str(beat.get("headline_text") or ""))
    combined = f"{hl} {txt}"
    role = str(beat.get("emotion_role") or "").upper()
    anim = str(beat.get("text_anim_style") or "")

    # Last beat or explicit CTA -> CTA depth block
    if role == "CTA" or CTA_RE.search(combined) or (idx == total_beats - 1 and total_beats >= 2):
        return "nh_cta_depth_100"

    # Explicit step beats -> never confused with intro/pain
    if step_num is not None:
        if CINEMA_RE.search(combined):
            return "nh_cinema_viewfinder"
        if COMPARE_RE.search(combined) or step_num == 2:
            return "nh_before_after_slider"
        return "nh_prompt_terminal"

    # Self-introduction -> NEVER covered by bumper; always clean speaker ID HUD
    if SPEAKER_INTRO_RE.search(combined):
        return "nh_speaker_id_hud"

    # Pain / tension -> Split Visual Inspector
    if not seen_pain and (role == "TENSION" or anim == "polarity_rapid_font_swap" or PAIN_RE.search(combined)):
        return "nh_pain_split_inspector"

    # Opening hook beat
    if idx == 0:
        return "nh_hero_product_card"

    # Multi-photo / before input beat near opening
    if idx == 1 and (BEFORE_MULTI_RE.search(combined) or anim == "multi_size_editorial_stack"):
        return "nh_before_3photos"

    # System / roadmap intro beat
    if not seen_roadmap and ROADMAP_RE.search(combined):
        return "nh_sysboot_roadmap"

    # Resource / gift lead-in right before CTA
    if idx == total_beats - 2 and RESOURCE_RE.search(combined):
        return "nh_cta_pdf_morph"

    # Comparison cutaway if mentioned outside steps
    if COMPARE_RE.search(combined):
        return "nh_before_after_slider"

    return "nh_ai_context_chips"


def plan_neon_hud_timeline(
    beats: list[dict[str, Any]],
    *,
    probe: dict[str, Any] | None = None,
    preset: dict[str, Any] | None = None,
    preview_sample: bool = False,
    cta_depth_mode: str = "behind_head_matte",
) -> dict[str, Any]:
    """Build a complete, dynamic Transcript-First Neon HUD timeline plan from `beats.json`.

    Returns structured tracks (`hud_track_a`, `hud_track_b`, `transitions`, `camera_kicks`,
    `cta_window`, `headroom`, `step_summaries`, `semantic_audit`).
    """
    cfg = preset or load_neon_hud_preset()
    t_cfg = cfg["timing_v5_1"]
    headroom = _compute_headroom_1080(probe, cfg)

    active_beats = [dict(b) for b in beats if not preview_sample or float(b.get("start_s", 0.0)) < 15.0]
    if not active_beats:
        return {
            "style_id": "neon_hud_tutorial",
            "headroom": headroom,
            "cta_depth_mode": cta_depth_mode,
            "hud_track_a": [],
            "hud_track_b": [],
            "transitions": [],
            "camera_kicks": [],
            "cta_window": None,
            "resource_morph": None,
            "semantic_audit": [],
        }

    total_dur = max(float(b.get("end_s", 0.0)) for b in active_beats)
    if preview_sample:
        total_dur = min(15.0, total_dur)

    # First pass: detect all actual step beats so Roadmap cards dynamically inherit real step titles!
    step_summaries: list[dict[str, Any]] = []
    step_map: dict[int, int] = {}
    for idx, b in enumerate(active_beats):
        snum = _detect_step_number(b)
        if snum is not None:
            step_map[idx] = snum
            if not any(s["step_num"] == snum for s in step_summaries):
                step_summaries.append({
                    "step_num": snum,
                    "title": _extract_short_title(b, f"Bước {snum}", max_words=4),
                    "beat_id": str(b.get("beat_id") or f"B{idx+1:02d}"),
                })
    step_summaries.sort(key=lambda x: x["step_num"])

    hud_track_a: list[dict[str, Any]] = []
    hud_track_b: list[dict[str, Any]] = []
    transitions: list[dict[str, Any]] = []
    camera_kicks: list[float] = []
    semantic_audit: list[dict[str, Any]] = []

    seen_pain = False
    seen_roadmap = False
    seen_bumper_steps: set[int] = set()
    bumper_styles = ("diagonal_sweep", "shutter_split", "hyper_zoom")
    cta_window: dict[str, Any] | None = None
    resource_morph: dict[str, Any] | None = None
    prev_component: str | None = None

    for idx, b in enumerate(active_beats):
        bid = str(b.get("beat_id") or f"B{idx+1:02d}")
        st = round(max(0.0, float(b.get("start_s", 0.0))), 3)
        en = round(min(total_dur, float(b.get("end_s", st + 2.0))), 3)
        if en - st < 0.25:
            continue

        snum = step_map.get(idx)
        comp = _classify_beat_component(
            b, idx, len(active_beats),
            seen_pain=seen_pain, seen_roadmap=seen_roadmap, step_num=snum,
        )
        if comp == "nh_pain_split_inspector":
            seen_pain = True
        if comp == "nh_sysboot_roadmap":
            seen_roadmap = True

        txt = _nfc(str(b.get("subtitle_text") or b.get("text") or ""))
        hl = _nfc(str(b.get("headline_text") or ""))
        title = _extract_short_title(b, f"Ý chính {idx+1}", max_words=5)

        # J-cut Breathing Chapter Bumper (1.00-1.02s) before each distinct step beat
        hud_start = st
        if snum is not None and snum not in seen_bumper_steps and st >= 0.40:
            seen_bumper_steps.add(snum)
            b_idx = len(seen_bumper_steps) - 1
            b_style = bumper_styles[b_idx % len(bumper_styles)]
            b_dur = (t_cfg["bumper_final_duration_ms"] if snum >= 3 else t_cfg["bumper_duration_ms"]) / 1000.0
            jcut = float(t_cfg["bumper_jcut_lead_s"])
            b_st = round(max(0.0, st - jcut), 3)
            b_en = round(min(total_dur, b_st + b_dur), 3)
            if b_en - b_st >= 0.60:
                transitions.append({
                    "id": f"NO{snum}_{b_style}",
                    "component": "nh_chapter_bumper",
                    "engine": "hyperframes",
                    "start_s": b_st,
                    "end_s": b_en,
                    "duration_s": round(b_en - b_st, 3),
                    "params": {
                        "step_num": snum,
                        "subtitle": title.upper(),
                        "enter_style": b_style,
                        "dur_ms": int(round((b_en - b_st) * 1000)),
                    },
                })
                # HUD opens cleanly as bumper finishes upward wipe-up
                hud_start = round(min(en - 0.35, b_en - 0.08), 3)
                if len(camera_kicks) < 4 and snum in (1, 3):
                    camera_kicks.append(b_st)

        # Tail-to-nose overlap for B01 -> B02 (zero empty wall gap!)
        if idx == 1 and comp == "nh_before_3photos" and prev_component == "nh_hero_product_card":
            hud_start = round(max(0.0, st - 0.24), 3)
            if len(camera_kicks) < 4:
                camera_kicks.append(round(max(0.0, st - 0.26), 3))

        # T1 Refined RGB Aberration (220ms) entering Pain Point
        if comp == "nh_pain_split_inspector" and st >= 0.15:
            t1_st = round(max(0.0, st - 0.10), 3)
            t1_en = round(min(total_dur, t1_st + 0.24), 3)
            transitions.append({
                "id": f"T1_rgb_{bid}",
                "component": "T1_rgb_aberration",
                "engine": "hyperframes",
                "start_s": t1_st,
                "end_s": t1_en,
                "duration_s": round(t1_en - t1_st, 3),
                "params": {"offset_px": t_cfg["t1_rgb_offset_px"]},
            })
            if len(camera_kicks) < 4:
                camera_kicks.append(round(max(0.0, st - 0.08), 3))

        # Clean upward collapse gap before beat following Pain Point (0 ghost overlap!)
        hud_end = en
        if comp == "nh_pain_split_inspector" and idx + 1 < len(active_beats):
            hud_end = round(max(hud_start + 0.50, en - 0.02), 3)

        # Build component-specific dynamic params
        params: dict[str, Any] = {
            "beat_id": bid,
            "title": title,
            "headline": hl or title,
            "subtitle": txt,
            "active_lines": _split_active_lines(txt, max_lines=int(cfg["typography"]["active_line_max_lines"])),
            "headroom": headroom,
        }
        if comp == "nh_speaker_id_hud":
            spk_name, spk_org = _extract_speaker_info(txt, hl)
            params["speaker_name"] = spk_name
            params["speaker_org"] = spk_org
        elif comp == "nh_pain_split_inspector":
            params["pain_bullets"] = _extract_pain_bullets(b)
        elif comp == "nh_sysboot_roadmap":
            cards = list(step_summaries[:3])
            while len(cards) < 3:
                n = len(cards) + 1
                cards.append({"step_num": n, "title": f"Bước {n}", "beat_id": bid})
            params["roadmap_cards"] = cards
        elif comp == "nh_before_after_slider":
            lbl_l, lbl_r = _extract_compare_labels(b)
            params["before_label"] = lbl_l
            params["after_label"] = lbl_r
            params["step_num"] = snum or 2
        elif comp == "nh_cinema_viewfinder":
            params["step_num"] = snum or 3
            params["lens_badge"] = "85MM · 24FPS · REC"
        elif comp == "nh_prompt_terminal":
            params["step_num"] = snum or 1
        elif comp == "nh_cta_pdf_morph":
            next_b = active_beats[idx + 1] if idx + 1 < len(active_beats) else b
            kw = _extract_cta_keyword(next_b)
            fname = _extract_resource_filename(b, kw)
            params["filename"] = fname
            params["cta_keyword"] = kw
            params["cta_start_offset_s"] = round(max(0.4, en - hud_start), 3)
            resource_morph = {
                "id": f"{bid}_cta_pdf_morph",
                "component": "nh_cta_pdf_morph",
                "engine": "hyperframes",
                "start_s": hud_start,
                "end_s": total_dur,
                "duration_s": round(total_dur - hud_start, 3),
                "params": params,
            }
            semantic_audit.append({
                "beat_id": bid,
                "start_s": hud_start,
                "end_s": en,
                "spoken_text": txt,
                "component": comp,
                "engine": "hyperframes",
                "reason": "Resource/PDF lead-in continuously morphing into CTA header",
            })
            prev_component = comp
            continue
        elif comp == "nh_cta_depth_100":
            kw = _extract_cta_keyword(b)
            fname = _extract_resource_filename(b, kw)
            effective_comp = "nh_cta_depth_100" if cta_depth_mode == "behind_head_matte" else "nh_cta_upper_fallback"
            params["cta_keyword"] = kw
            params["filename"] = fname
            params["cta_depth_mode"] = cta_depth_mode
            params["has_morph_front"] = resource_morph is not None
            cta_window = {
                "beat_id": bid,
                "start_s": hud_start,
                "end_s": en,
                "duration_s": round(en - hud_start, 3),
                "cta_keyword": kw,
                "cta_depth_mode": cta_depth_mode,
            }
            # T5 Asymmetric Exposure Flash (70ms attack + 225ms decay) right into CTA
            if hud_start >= 0.10:
                t5_st = round(max(0.0, hud_start - 0.06), 3)
                t5_en = round(min(total_dur, t5_st + 0.30), 3)
                transitions.append({
                    "id": f"T5_flash_{bid}",
                    "component": "T5_asymmetric_flash",
                    "engine": "hyperframes",
                    "start_s": t5_st,
                    "end_s": t5_en,
                    "duration_s": round(t5_en - t5_st, 3),
                    "params": {"attack_ms": t_cfg["t5_flash_attack_ms"], "decay_ms": t_cfg["t5_flash_decay_ms"]},
                })
            comp = effective_comp

        engine_name = "hyperframes" if comp in HYPERFRAMES_COMPONENTS else "playwright"
        item = {
            "id": f"{bid}_{comp}",
            "beat_id": bid,
            "component": comp,
            "engine": engine_name,
            "start_s": hud_start,
            "end_s": hud_end,
            "duration_s": round(max(0.25, hud_end - hud_start), 3),
            "params": params,
        }

        # Checkerboard across Track A / Track B so overlapping transitions NEVER collide on one FilmCraft track
        if not hud_track_a or hud_start >= hud_track_a[-1]["end_s"] + 0.015:
            hud_track_a.append(item)
        else:
            hud_track_b.append(item)

        semantic_audit.append({
            "beat_id": bid,
            "start_s": hud_start,
            "end_s": hud_end,
            "spoken_text": txt,
            "component": comp,
            "engine": engine_name,
            "reason": f"Matched role={b.get('emotion_role', 'BODY')}, step={snum}, title={title!r}",
        })
        prev_component = comp

    return {
        "style_id": "neon_hud_tutorial",
        "version": cfg.get("version", "13.1.0"),
        "total_duration_s": round(total_dur, 3),
        "headroom": headroom,
        "cta_depth_mode": cta_depth_mode,
        "step_summaries": step_summaries,
        "hud_track_a": hud_track_a,
        "hud_track_b": hud_track_b,
        "resource_morph": resource_morph,
        "transitions": transitions,
        "camera_kicks": sorted(set(round(k, 3) for k in camera_kicks))[:4],
        "cta_window": cta_window,
        "semantic_audit": semantic_audit,
    }


def _make_procedural_card(path: Path, title: str, subtitle: str, accent: tuple[int, int, int], *, width: int = 720, height: int = 480) -> Path:
    """Create a clean, portable dark-SaaS placeholder visual card (zero external stock people)."""
    from PIL import Image, ImageDraw

    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (width, height), (18, 20, 14))
    dr = ImageDraw.Draw(im)
    for y in range(0, height, 40):
        dr.line([(0, y), (width, y)], fill=(32, 36, 22), width=1)
    for x in range(0, width, 40):
        dr.line([(x, 0), (x, height)], fill=(32, 36, 22), width=1)
    dr.rounded_rectangle([24, 24, width - 24, height - 24], radius=24, outline=accent, width=3)
    dr.rounded_rectangle([54, 64, width - 54, height - 120], radius=16, fill=(28, 31, 22), outline=(70, 76, 52), width=2)
    dr.ellipse([width // 2 - 44, height // 2 - 76, width // 2 + 44, height // 2 + 12], fill=accent)
    dr.text((58, height - 92), title[:40], fill=(245, 244, 238))
    dr.text((58, height - 62), subtitle[:54], fill=accent)
    im.save(path, quality=90)
    return path


def discover_client_assets(assets_dir: Path | None, cache_dir: Path) -> dict[str, Path | None]:
    """Discover optional client visual assets (`--assets <dir>`) and fill missing slots cleanly."""
    gen_dir = cache_dir / "nh_generated_assets"
    gen_dir.mkdir(parents=True, exist_ok=True)
    found_imgs: list[Path] = []
    found_vids: list[Path] = []

    if assets_dir and assets_dir.is_dir():
        for p in sorted(assets_dir.rglob("*")):
            if not p.is_file():
                continue
            ext = p.suffix.lower()
            if ext in IMAGE_EXTS:
                found_imgs.append(p)
            elif ext in VIDEO_EXTS:
                found_vids.append(p)

    def _pick_img(patterns: tuple[str, ...], fallback_idx: int, label: str, accent: tuple[int, int, int]) -> Path:
        for pat in patterns:
            for p in found_imgs:
                if pat in p.stem.lower():
                    return p
        if fallback_idx < len(found_imgs):
            return found_imgs[fallback_idx]
        return _make_procedural_card(gen_dir / f"{label}.jpg", label.upper().replace("_", " "), "NEON HUD VISUAL ASSET", accent)

    hero_video: Path | None = None
    for pat in ("hero", "b01", "product", "output"):
        for v in found_vids:
            if pat in v.stem.lower():
                hero_video = v
                break
        if hero_video:
            break
    if hero_video is None and found_vids:
        hero_video = found_vids[0]

    return {
        "hero_video": hero_video,
        "hero_poster": _pick_img(("hero", "b01", "product", "after"), 0, "hero_showcase", (216, 250, 4)),
        "before_1": _pick_img(("before_1", "b02_1", "raw_1"), 0, "before_01", (216, 250, 4)),
        "before_2": _pick_img(("before_2", "b02_2", "raw_2"), 1, "before_02", (216, 250, 4)),
        "before_3": _pick_img(("before_3", "b02_3", "raw_3"), 2, "before_03", (216, 250, 4)),
        "pain_sample": _pick_img(("pain", "error", "plastic", "b05"), 0, "pain_inspector", (239, 68, 68)),
        "step_1": _pick_img(("step_1", "after_1", "b09"), 1, "step_01_preview", (216, 250, 4)),
        "step_2": _pick_img(("step_2", "after_2", "slider_after", "studio"), 2, "step_02_studio", (216, 250, 4)),
        "step_3": _pick_img(("step_3", "cinema", "b12"), 3, "step_03_cinema", (216, 250, 4)),
        "slider_before": _pick_img(("slider_before", "before", "b07_before"), 0, "slider_before", (239, 68, 68)),
        "slider_after": _pick_img(("slider_after", "after", "b07_after", "studio"), 2, "slider_after", (216, 250, 4)),
    }


def _img_b64(path: Path) -> str:
    ext = path.suffix.lower().lstrip(".")
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext or 'png'}"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def _font_face_css() -> str:
    rules = []
    for fname, weight in (
        ("BeVietnamPro-Regular.ttf", 400),
        ("BeVietnamPro-Medium.ttf", 500),
        ("BeVietnamPro-SemiBold.ttf", 600),
        ("BeVietnamPro-Bold.ttf", 700),
        ("BeVietnamPro-ExtraBold.ttf", 800),
        ("BeVietnamPro-Black.ttf", 900),
    ):
        fp = FONTS_DIR / fname
        if fp.is_file():
            rules.append(
                f"@font-face {{ font-family: 'Be Vietnam Pro'; src: url('file://{fp.resolve()}'); "
                f"font-weight: {weight}; font-style: normal; font-display: block; }}"
            )
    return "\n".join(rules)


def _base_html(title: str, extra_css: str, body_html: str, script_js: str, *, show_wm: bool = True, brand_wm: str = "") -> str:
    wm_html = f'<div class="wm">{_esc(brand_wm)}</div>' if (show_wm and brand_wm) else ""
    return f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><title>{_esc(title)}</title>
<style>
{_font_face_css()}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{
  width: 1080px; height: 1920px; overflow: hidden; background: transparent;
  font-family: 'Be Vietnam Pro', sans-serif; color: #F5F4EE;
  -webkit-font-smoothing: antialiased; text-rendering: geometricPrecision;
}}
.wm {{
  position: absolute; top: 68px; right: 44px; font-size: 16px; font-weight: 800;
  letter-spacing: 0.22em; color: rgba(245,244,238,0.42); text-transform: uppercase;
}}
{extra_css}
</style></head><body>
{wm_html}
{body_html}
<script>
const __clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const __expoOut = t => t <= 0 ? 0 : (t >= 1 ? 1 : 1 - Math.pow(2, -10 * t));
const __expoInOut = t => t <= 0 ? 0 : (t >= 1 ? 1 : (t < 0.5 ? Math.pow(2, 16 * t - 8) / 2 : (2 - Math.pow(2, -16 * t + 8)) / 2));
{script_js}
</script></body></html>"""


def build_neon_hud_component_html(
    item: dict[str, Any],
    assets: dict[str, Path | None],
    *,
    preset: dict[str, Any] | None = None,
) -> str:
    """Build parameterized deterministic HTML/CSS/WAAPI for any `neon_hud_tutorial` block or transition."""
    comp = str(item["component"])
    dur_ms = max(220, int(round(float(item.get("duration_s", 2.5)) * 1000)))
    p = item.get("params") or {}
    hr = p.get("headroom") or {"hud_top_px": 112, "hud_max_bottom_px": 770, "hud_height_px": 658, "crown_y": 809}
    top_y = int(hr.get("hud_top_px", 112))
    max_h = int(hr.get("hud_height_px", 658))

    if comp == "nh_hero_product_card":
        title = _esc(p.get("title") or "KẾT QUẢ THỰC TẾ")
        poster_b64 = _img_b64(assets["hero_poster"]) if assets.get("hero_poster") else ""
        has_vid = assets.get("hero_video") is not None
        card_h = min(506, max(320, max_h - 116))
        exit_s = max(400, dur_ms - 280)
        css = f"""
        .mask-win {{ position: absolute; left: 0; top: 0; width: 1080px; height: {top_y + max_h + 24}px; overflow: hidden; }}
        .top-row {{ position: absolute; left: 48px; right: 48px; top: {top_y}px; display: flex; justify-content: space-between; align-items: center; }}
        .pill {{ display: inline-flex; align-items: center; gap: 12px; background: #D8FA04; color: #11120A; padding: 11px 24px; border-radius: 999px; font-size: 30px; font-weight: 900; box-shadow: 0 12px 28px rgba(216,250,4,0.36); }}
        .dot {{ width: 11px; height: 11px; border-radius: 50%; background: #11120A; }}
        .sub-chip {{ padding: 10px 20px; border-radius: 999px; background: rgba(18,17,11,0.88); border: 1.5px solid rgba(216,250,4,0.45); font-size: 20px; font-weight: 700; color: #F5F4EE; }}
        .hero-box {{ position: absolute; left: 80px; top: {top_y + 96}px; width: 920px; height: {card_h}px; border-radius: 28px; overflow: hidden; border: 2.5px solid rgba(216,250,4,0.72); box-shadow: 0 0 34px rgba(216,250,4,0.24); }}
        .hero-box img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
        """
        inner_box = '<div class="hero-box" style="background:transparent;"></div>' if has_vid else f'<div class="hero-box"><img src="{poster_b64}"/></div>'
        body = f'<div class="mask-win"><div id="w" style="position:absolute;inset:0;"><div class="top-row"><div class="pill"><span class="dot"></span>{title}</div><div class="sub-chip">4K · STUDIO</div></div>{inner_box}</div></div>'
        js = f"""
        (function(){{
          const w = document.getElementById('w');
          window.__setTimeMs = function(tMs){{
            if (tMs >= {exit_s}) {{
              const k = __expoInOut(__clamp((tMs - {exit_s}) / 280, 0, 1));
              w.style.opacity = k >= 0.96 ? '0' : '1';
              w.style.transform = `translate3d(${{Math.round(-k * 1120)}}px, 0, 0)`;
              w.style.filter = `blur(${{(Math.sin(k * Math.PI) * 7).toFixed(1)}}px)`;
              return;
            }}
            const k = __expoOut(__clamp(tMs / 280, 0, 1));
            w.style.opacity = String(k);
            w.style.transform = `translate3d(0, ${{Math.round((1 - k) * -26)}}px, 0) scale(${{(0.96 + 0.04 * k).toFixed(4)}})`;
            w.style.filter = `blur(${{((1 - k) * 4).toFixed(1)}}px)`;
          }};
          window.__setTimeMs(0);
        }})();"""
        return _base_html(item["id"], css, body, js)

    if comp == "nh_before_3photos":
        title = _esc(p.get("title") or "DỮ LIỆU ĐẦU VÀO")
        sub = _esc(" ".join(str(p.get("subtitle") or "").split()[:9]))
        imgs = [_img_b64(assets[k]) for k in ("before_1", "before_2", "before_3")]
        card_h = min(420, max(250, max_h - 170))
        exit_s = max(600, dur_ms - 260)
        css = f"""
        .mask-win {{ position: absolute; left: 0; top: 0; width: 1080px; height: {top_y + max_h + 24}px; overflow: hidden; }}
        .hud {{ position: absolute; left: 48px; right: 48px; top: {top_y + 12}px; }}
        .hdr {{ text-align: center; }}
        .hdr-pill {{ display: inline-block; padding: 10px 26px; border-radius: 999px; background: rgba(18,17,11,0.92); border: 2px solid #D8FA04; font-size: 30px; font-weight: 900; color: #D8FA04; }}
        .hdr-sub {{ margin-top: 8px; font-size: 22px; font-weight: 600; color: #F5F4EE; text-shadow: 0 3px 12px rgba(0,0,0,0.85); }}
        .row {{ margin-top: 22px; display: flex; justify-content: center; gap: 22px; }}
        .p-card {{ position: relative; width: 294px; height: {card_h}px; border-radius: 22px; overflow: hidden; background: #14130D; border: 2px solid rgba(245,244,238,0.34); opacity: 0; }}
        .p-card img {{ width: 100%; height: 100%; object-fit: cover; }}
        .p-num {{ position: absolute; top: 14px; left: 14px; width: 46px; height: 46px; border-radius: 50%; background: #D8FA04; color: #11120A; font-size: 24px; font-weight: 900; display: flex; align-items: center; justify-content: center; }}
        """
        body = f"""<div class="mask-win"><div class="hud" id="hud">
          <div class="hdr"><div class="hdr-pill">{title}</div><div class="hdr-sub">{sub}</div></div>
          <div class="row">
            <div class="p-card" id="p0"><img src="{imgs[0]}"/><div class="p-num">1</div></div>
            <div class="p-card" id="p1"><img src="{imgs[1]}"/><div class="p-num">2</div></div>
            <div class="p-card" id="p2"><img src="{imgs[2]}"/><div class="p-num">3</div></div>
          </div></div></div>"""
        js = f"""
        (function(){{
          const hud = document.getElementById('hud');
          const ps = [0,1,2].map(i => document.getElementById('p'+i));
          const tilts = [-3.2, 0, 3.2], starts = [240, 520, 800];
          window.__setTimeMs = function(tMs){{
            if (tMs >= {exit_s}) {{
              const pe = __expoOut(__clamp((tMs - {exit_s}) / 260, 0, 1));
              hud.style.opacity = String((1 - pe).toFixed(3));
              hud.style.transform = `translate3d(0, ${{Math.round(-pe * 28)}}px, 0) scale(${{(1 - pe * 0.04).toFixed(4)}})`;
              hud.style.filter = `blur(${{(pe * 5).toFixed(1)}}px)`;
              return;
            }}
            const pIn = __expoOut(__clamp(tMs / 300, 0, 1));
            hud.style.opacity = '1';
            hud.style.transform = `translate3d(${{Math.round((1 - pIn) * 1080)}}px, 0, 0)`;
            hud.style.filter = `blur(${{((1 - pIn) * 7).toFixed(1)}}px)`;
            for (let i = 0; i < 3; i++) {{
              const k = __expoOut(__clamp((tMs - starts[i]) / 280, 0, 1));
              ps[i].style.opacity = String(k);
              ps[i].style.transform = `translateY(${{Math.round((1 - k) * 42)}}px) scale(${{(0.92 + 0.08 * k).toFixed(4)}}) rotate(${{tilts[i]}}deg)`;
            }}
          }};
          window.__setTimeMs(0);
        }})();"""
        return _base_html(item["id"], css, body, js)

    if comp == "nh_speaker_id_hud":
        name = _esc(p.get("speaker_name") or p.get("title") or "Host")
        org = _esc(p.get("speaker_org") or "Production Team")
        exit_s = max(500, dur_ms - 240)
        css = f"""
        .card {{ position: absolute; left: 72px; right: 72px; top: {top_y + 110}px; padding: 30px 36px; border-radius: 28px;
          background: rgba(20,19,13,0.90); border: 2px solid rgba(216,250,4,0.62); box-shadow: 0 24px 52px rgba(0,0,0,0.72); }}
        .row {{ display: flex; align-items: center; gap: 22px; }}
        .badge {{ width: 72px; height: 72px; border-radius: 50%; background: #D8FA04; color: #11120A; font-size: 32px; font-weight: 900; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }}
        .nm {{ font-size: 46px; font-weight: 900; color: #F5F4EE; line-height: 1.1; }}
        .org {{ margin-top: 8px; font-size: 26px; font-weight: 700; color: #D8FA04; }}
        """
        body = f'<div class="card" id="c"><div class="row"><div class="badge">ID</div><div><div class="nm">{name}</div><div class="org">{org}</div></div></div></div>'
        js = f"""
        (function(){{
          const c = document.getElementById('c');
          window.__setTimeMs = function(tMs){{
            if (tMs >= {exit_s}) {{
              const k = __expoOut(__clamp((tMs - {exit_s}) / 240, 0, 1));
              c.style.opacity = String((1 - k).toFixed(3));
              c.style.transform = `translate3d(0, ${{Math.round(-k * 36)}}px, 0) scale(${{(1 - k * 0.05).toFixed(4)}})`;
              return;
            }}
            const k = __expoOut(__clamp(tMs / 280, 0, 1));
            c.style.opacity = String(k);
            c.style.transform = `translate3d(0, ${{Math.round((1 - k) * 34)}}px, 0) scale(${{(0.95 + 0.05 * k).toFixed(4)}})`;
          }};
          window.__setTimeMs(0);
        }})();"""
        return _base_html(item["id"], css, body, js)

    if comp == "nh_pain_split_inspector":
        bullets = p.get("pain_bullets") or ["Lỗi thường gặp", "Thiếu tự nhiên", "Mất chi tiết"]
        img_b64 = _img_b64(assets["pain_sample"])
        box_h = min(560, max(360, max_h - 40))
        exit_s = max(600, dur_ms - 220)
        b_html = "".join(
            f'<div class="strike" id="st{i}"><span class="x">✕</span><span>{_esc(txt)}</span><div class="bar" id="br{i}"></div></div>'
            for i, txt in enumerate(bullets[:3])
        )
        css = f"""
        .wrap {{ position: absolute; left: 46px; right: 46px; top: {top_y + 18}px; height: {box_h}px; border-radius: 28px; padding: 26px;
          background: rgba(20,14,13,0.92); border: 2px solid rgba(239,68,68,0.72); box-shadow: 0 24px 52px rgba(0,0,0,0.78);
          display: flex; gap: 24px; align-items: stretch; }}
        .left {{ position: relative; width: 42%; border-radius: 20px; overflow: hidden; border: 2px solid rgba(239,68,68,0.62); }}
        .left img {{ width: 100%; height: 100%; object-fit: cover; filter: saturate(1.1) contrast(1.08); }}
        .loupe {{ position: absolute; right: 18px; top: 18px; padding: 6px 14px; border-radius: 999px; background: rgba(239,68,68,0.92); font-size: 18px; font-weight: 900; color: #FFF; }}
        .right {{ flex: 1; display: flex; flex-direction: column; justify-content: center; gap: 20px; }}
        .hdr {{ font-size: 24px; font-weight: 900; letter-spacing: 0.08em; color: #EF4444; text-transform: uppercase; }}
        .strike {{ position: relative; padding: 18px 20px; border-radius: 16px; background: rgba(239,68,68,0.12); border: 1.5px solid rgba(239,68,68,0.45);
          font-size: 34px; font-weight: 900; color: #F5F4EE; display: flex; align-items: center; gap: 14px; opacity: 0; }}
        .x {{ color: #EF4444; font-size: 30px; }}
        .bar {{ position: absolute; left: 18px; right: 18px; top: 50%; height: 4px; background: #EF4444; transform: scaleX(0); transform-origin: left center; }}
        """
        body = f'<div class="wrap" id="wrap"><div class="left"><img src="{img_b64}"/><div class="loupe">WARNING</div></div><div class="right"><div class="hdr">⚠ PHÂN TÍCH LỖI</div>{b_html}</div></div>'
        step_gap = max(320, int((exit_s - 300) / 3))
        js = f"""
        (function(){{
          const wrap = document.getElementById('wrap');
          const sts = [0,1,2].map(i => document.getElementById('st'+i));
          const brs = [0,1,2].map(i => document.getElementById('br'+i));
          window.__setTimeMs = function(tMs){{
            if (tMs >= {exit_s}) {{
              const k = __expoOut(__clamp((tMs - {exit_s}) / 220, 0, 1));
              wrap.style.opacity = String((1 - k).toFixed(3));
              wrap.style.transform = `translate3d(0, ${{Math.round(-k * 64)}}px, 0) scale(${{(1 - k * 0.07).toFixed(4)}})`;
              wrap.style.filter = `blur(${{(k * 7).toFixed(1)}}px)`;
              return;
            }}
            const pIn = __expoOut(__clamp(tMs / 280, 0, 1));
            wrap.style.opacity = String(pIn);
            wrap.style.transform = `translate3d(0, ${{Math.round((1 - pIn) * 34)}}px, 0) scale(${{(0.95 + 0.05 * pIn).toFixed(4)}})`;
            wrap.style.filter = `blur(${{((1 - pIn) * 5).toFixed(1)}}px)`;
            for (let i = 0; i < 3; i++) {{
              const ts = 260 + i * {step_gap};
              const k = __expoOut(__clamp((tMs - ts) / 220, 0, 1));
              sts[i].style.opacity = String(k);
              sts[i].style.transform = `translateX(${{Math.round((1 - k) * 36)}}px)`;
              const bk = __expoOut(__clamp((tMs - (ts + 180)) / 200, 0, 1));
              brs[i].style.transform = `scaleX(${{bk.toFixed(3)}})`;
            }}
          }};
          window.__setTimeMs(0);
        }})();"""
        return _base_html(item["id"], css, body, js)

    if comp == "nh_sysboot_roadmap":
        title = _esc(p.get("title") or "QUY TRÌNH 3 BƯỚC").upper()
        cards = p.get("roadmap_cards") or [{"step_num": 1, "title": "Bước 1"}, {"step_num": 2, "title": "Bước 2"}, {"step_num": 3, "title": "Bước 3"}]
        thumbs = [_img_b64(assets[k]) for k in ("step_1", "step_2", "step_3")]
        card_h = min(380, max(240, max_h - 210))
        switch_ms = max(900, int(dur_ms * 0.42))
        exit_s = max(switch_ms + 400, dur_ms - 240)
        cards_html = "".join(
            f'<div class="th-card" id="tc{i}"><img src="{thumbs[i]}"/><div class="scrim"></div>'
            f'<div class="badge">{int(c["step_num"])}</div><div class="tlbl">{_esc(c["title"])}</div></div>'
            for i, c in enumerate(cards[:3])
        )
        css = f"""
        .hud {{ position: absolute; left: 46px; right: 46px; top: {top_y + 10}px; height: {max_h}px; }}
        .sys-hdr {{ text-align: center; }}
        .sys-title {{ font-size: 52px; font-weight: 900; color: #DCFB02; text-shadow: 0 0 26px rgba(216,250,4,0.34); }}
        .boot {{ position: absolute; left: 24px; right: 24px; top: 96px; padding: 26px 30px; border-radius: 24px;
          background: rgba(16,18,10,0.92); border: 2px solid rgba(216,250,4,0.58); }}
        .btop {{ display: flex; justify-content: space-between; font-size: 20px; font-weight: 800; color: #D8FA04; letter-spacing: 0.06em; }}
        .bar-bg {{ margin-top: 16px; height: 14px; border-radius: 99px; background: rgba(245,244,238,0.12); overflow: hidden; }}
        .bar-fill {{ height: 100%; width: 0%; background: linear-gradient(90deg,#9ACD04,#D8FA04,#F7FF99); }}
        .row {{ position: absolute; left: 0; right: 0; top: 94px; display: flex; justify-content: center; gap: 22px; opacity: 0; }}
        .th-card {{ position: relative; width: 300px; height: {card_h}px; border-radius: 24px; overflow: hidden; background: #14130D; border: 2px solid rgba(216,250,4,0.58); opacity: 0; }}
        .th-card img {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; filter: brightness(0.76); }}
        .scrim {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(10,11,4,0.15) 0%, rgba(10,11,4,0.94) 100%); }}
        .badge {{ position: absolute; top: 14px; left: 14px; width: 52px; height: 52px; border-radius: 50%; background: #D8FA04; color: #11120A; font-size: 28px; font-weight: 900; display: flex; align-items: center; justify-content: center; }}
        .tlbl {{ position: absolute; left: 16px; right: 16px; bottom: 20px; font-size: 26px; font-weight: 900; color: #F5F4EE; }}
        .scan {{ position: absolute; left: 0; right: 0; height: 8px; top: 120px; background: linear-gradient(90deg,transparent,#D8FA04,transparent); opacity: 0; }}
        """
        body = f"""<div class="hud" id="hud">
          <div class="sys-hdr"><div class="sys-title">{title}</div></div>
          <div class="boot" id="boot"><div class="btop"><span>INITIALIZING PIPELINE</span><span id="pct">0%</span></div><div class="bar-bg"><div class="bar-fill" id="bf"></div></div></div>
          <div class="row" id="row">{cards_html}</div>
          <div class="scan" id="scan"></div></div>"""
        js = f"""
        (function(){{
          const hud=document.getElementById('hud'), boot=document.getElementById('boot'), bf=document.getElementById('bf'),
                pct=document.getElementById('pct'), row=document.getElementById('row'), scan=document.getElementById('scan');
          const tcs = [0,1,2].map(i => document.getElementById('tc'+i));
          window.__setTimeMs = function(tMs){{
            if (tMs >= {exit_s}) {{
              const k = __expoOut(__clamp((tMs - {exit_s}) / 240, 0, 1));
              hud.style.opacity = String((1 - k).toFixed(3));
              hud.style.transform = `scale(${{(1 + k * 0.10).toFixed(4)}})`;
              hud.style.filter = `blur(${{(k * 7).toFixed(1)}}px)`;
              return;
            }}
            const pIn = __expoOut(__clamp(tMs / 280, 0, 1));
            hud.style.opacity = String(pIn);
            hud.style.transform = `translateY(${{Math.round((1 - pIn) * 28)}}px)`;
            hud.style.filter = 'none';
            if (tMs <= 360) {{
              const sk = __clamp(tMs / 360, 0, 1);
              scan.style.opacity = String((Math.sin(sk * Math.PI) * 0.88).toFixed(3));
              scan.style.top = `${{Math.round(80 + sk * 360)}}px`;
            }} else {{ scan.style.opacity = '0'; }}
            if (tMs < {switch_ms}) {{
              const bp = __clamp(tMs / ({switch_ms} - 140), 0, 1);
              bf.style.width = `${{Math.round(bp * 100)}}%`;
              pct.textContent = `${{Math.round(bp * 100)}}%`;
              boot.style.opacity = '1'; row.style.opacity = '0';
            }} else {{
              const mp = __expoOut(__clamp((tMs - {switch_ms}) / 240, 0, 1));
              boot.style.opacity = String((1 - mp).toFixed(3));
              row.style.opacity = String(mp.toFixed(3));
              for (let i = 0; i < 3; i++) {{
                const ck = __expoOut(__clamp((tMs - ({switch_ms} + i * 160)) / 260, 0, 1));
                tcs[i].style.opacity = String(ck);
                tcs[i].style.transform = `translateY(${{Math.round((1 - ck) * 34)}}px)`;
              }}
            }}
          }};
          window.__setTimeMs(0);
        }})();"""
        return _base_html(item["id"], css, body, js)

    if comp == "nh_chapter_bumper":
        num = int(p.get("step_num", 1))
        subtitle = _esc(p.get("subtitle") or f"BƯỚC {num}")
        enter_style = str(p.get("enter_style") or "diagonal_sweep")
        b_dur_ms = int(p.get("dur_ms") or dur_ms)
        exit_start = max(500, b_dur_ms - 235)
        css = """
        .stage { position: absolute; inset: 0; overflow: hidden; }
        .panel { position: absolute; inset: 0; overflow: hidden; background-color: #070802;
          background-image: radial-gradient(circle at 55% 48%, rgba(212,250,0,0.28) 0%, #141904 44%, #070802 100%); }
        .grid-bg { position: absolute; inset: 0; opacity: 0.14;
          background-image: linear-gradient(rgba(212,250,0,0.26) 1px, transparent 1px), linear-gradient(90deg, rgba(212,250,0,0.26) 1px, transparent 1px);
          background-size: 90px 90px; }
        .content { position: absolute; inset: 0; z-index: 5; display: flex; flex-direction: column; align-items: center; justify-content: center; }
        .ring-wrap { position: relative; width: 640px; height: 640px; display: flex; align-items: center; justify-content: center; }
        .ring-svg { position: absolute; inset: 0; width: 100%; height: 100%; }
        .num-row { position: relative; display: flex; align-items: baseline; gap: 10px; z-index: 2; }
        .no-tag { font-size: 72px; font-weight: 900; color: #D4FA00; text-shadow: 0 0 28px rgba(212,250,0,0.58); }
        .big-num { font-size: 440px; font-weight: 900; line-height: 0.86; color: #D4FA00; text-shadow: 0 0 64px rgba(212,250,0,0.6), 0 18px 40px rgba(0,0,0,0.85); }
        .sub-pill { margin-top: 28px; padding: 12px 34px; border-radius: 999px; background: rgba(212,250,0,0.16); border: 2px solid #D4FA00; color: #F5F4EE; font-size: 30px; font-weight: 800; letter-spacing: 0.10em; text-transform: uppercase; }
        .sweep { position: absolute; top: -300px; bottom: -300px; width: 380px; pointer-events: none; z-index: 10;
          background: linear-gradient(90deg, rgba(216,250,4,0) 0%, rgba(216,250,4,0.84) 50%, rgba(250,255,190,0.94) 56%, rgba(216,250,4,0) 100%); filter: blur(16px); opacity: 0; }
        .speed-lines { position: absolute; inset: 0; z-index: 9; pointer-events: none; opacity: 0;
          background: repeating-conic-gradient(from 0deg at 50% 50%, rgba(216,250,4,0.26) 0deg 2deg, transparent 2deg 14deg);
          -webkit-mask-image: radial-gradient(circle at 50% 50%, transparent 26%, black 72%); }
        .wipe-edge { position: absolute; left: 0; right: 0; height: 6px; bottom: 0; z-index: 12; pointer-events: none;
          background: linear-gradient(90deg, rgba(216,250,4,0) 0%, #D8FA04 50%, rgba(216,250,4,0) 100%); box-shadow: 0 0 26px rgba(216,250,4,0.85); opacity: 0; }
        """
        body = f"""<div class="stage"><div class="panel" id="pnl"><div class="grid-bg"></div><div class="content" id="cnt">
          <div class="ring-wrap"><svg class="ring-svg" id="ringSvg" viewBox="0 0 640 640" fill="none">
            <circle cx="320" cy="320" r="284" stroke="rgba(212,250,0,0.22)" stroke-width="2" stroke-dasharray="10 12"/>
            <path d="M 320 36 A 284 284 0 0 1 604 320" stroke="#D4FA00" stroke-width="6" stroke-linecap="round"/>
            <path d="M 320 604 A 284 284 0 0 1 68 446" stroke="rgba(212,250,0,0.68)" stroke-width="4" stroke-linecap="round"/>
          </svg><div class="num-row"><span class="no-tag">NO.</span><span class="big-num">{num}</span></div></div>
          <div class="sub-pill" id="subPill">{subtitle}</div></div></div>
          <div class="sweep" id="sw"></div><div class="speed-lines" id="spd"></div><div class="wipe-edge" id="wEdge"></div></div>"""
        js = f"""
        (function(){{
          const pnl=document.getElementById('pnl'), cnt=document.getElementById('cnt'), ring=document.getElementById('ringSvg'),
                sub=document.getElementById('subPill'), sw=document.getElementById('sw'), spd=document.getElementById('spd'), wEdge=document.getElementById('wEdge');
          const STYLE={json.dumps(enter_style)}, DUR={b_dur_ms}, ENTER_E=230, EXIT_S={exit_start};
          window.__setTimeMs = function(tMs){{
            pnl.style.opacity='1'; pnl.style.clipPath='inset(0 0 0 0)'; cnt.style.opacity='1'; cnt.style.filter='none';
            sw.style.opacity=spd.style.opacity=wEdge.style.opacity='0';
            ring.style.transform=`rotate(${{(-24 + (tMs / DUR) * 52).toFixed(1)}}deg)`;
            if (tMs < ENTER_E) {{
              const k = __expoOut(__clamp(tMs / ENTER_E, 0, 1));
              if (STYLE === 'diagonal_sweep') {{
                pnl.style.opacity = String(__clamp(tMs / 100, 0, 1));
                const s = __clamp(tMs / 210, 0, 1);
                sw.style.opacity = String((Math.sin(s * Math.PI) * 0.88).toFixed(3));
                sw.style.transform = `translateX(${{Math.round(-480 + s * 2040)}}px) rotate(18deg)`;
                cnt.style.transform = `scale(${{(0.86 + 0.14 * k).toFixed(4)}})`;
                cnt.style.filter = `blur(${{((1 - k) * 8).toFixed(1)}}px)`;
              }} else if (STYLE === 'shutter_split') {{
                const h = ((1 - k) * 50).toFixed(2);
                pnl.style.clipPath = `inset(${{h}}% 0 ${{h}}% 0)`;
                cnt.style.transform = `scale(${{(0.88 + 0.12 * k).toFixed(4)}})`;
              }} else {{
                pnl.style.opacity = String(__clamp(tMs / 95, 0, 1));
                spd.style.opacity = String(((1 - k) * 0.84).toFixed(3));
                cnt.style.transform = `scale(${{(1.36 - 0.36 * k).toFixed(4)}})`;
                cnt.style.filter = `blur(${{((1 - k) * 11).toFixed(1)}}px)`;
              }}
              sub.style.opacity = String(__expoOut(__clamp((tMs - 80) / 160, 0, 1)));
              return;
            }}
            if (tMs < EXIT_S) {{
              const hp = __clamp((tMs - ENTER_E) / (EXIT_S - ENTER_E), 0, 1);
              cnt.style.transform = `scale(${{(1.00 + 0.045 * hp).toFixed(4)}})`;
              sub.style.opacity = '1';
              return;
            }}
            const raw = __clamp((tMs - EXIT_S) / 235, 0, 1), wp = __expoInOut(raw);
            if (raw < 0.48) {{
              const nk = __expoOut(raw / 0.48);
              cnt.style.opacity = String((1 - nk).toFixed(3));
              cnt.style.transform = `translate3d(0, ${{Math.round(-nk * 68)}}px, 0) scale(${{(1.045 + nk * 0.22).toFixed(4)}})`;
              cnt.style.filter = `blur(${{(nk * 10).toFixed(1)}}px)`;
            }} else {{ cnt.style.opacity = '0'; }}
            const wipePct = (wp * 100).toFixed(2);
            pnl.style.clipPath = `inset(0 0 ${{wipePct}}% 0)`;
            wEdge.style.opacity = String((Math.sin(wp * Math.PI) * 0.82).toFixed(3));
            wEdge.style.bottom = `${{wipePct}}%`;
          }};
          window.__setTimeMs(0);
        }})();"""
        return _base_html(item["id"], css, body, js)

    if comp in ("nh_prompt_terminal", "nh_cinema_viewfinder"):
        snum = int(p.get("step_num", 1))
        title = _esc(p.get("title") or f"BƯỚC {snum}")
        lines = p.get("active_lines") or [p.get("subtitle") or "Chi tiết quy trình"]
        is_vf = comp == "nh_cinema_viewfinder"
        img_b64 = _img_b64(assets["step_3" if is_vf else "step_1"])
        card_h = min(470, max(310, max_h - 115))
        exit_s = max(500, dur_ms - 220)
        lines_html = "".join(f'<div class="ln" id="ln{i}">{_esc(ln)}</div>' for i, ln in enumerate(lines[:4]))
        vf_badge = f'<div class="vf-top"><span>● REC</span><span>{_esc(p.get("lens_badge") or "85MM · 24FPS")}</span></div>' if is_vf else ""
        css = f"""
        .hud {{ position: absolute; left: 46px; right: 46px; top: {top_y + 12}px; }}
        .pill {{ display: inline-flex; align-items: center; gap: 14px; background: #D8FA04; color: #11120A; padding: 10px 26px; border-radius: 999px; font-size: 30px; font-weight: 900; }}
        .grid {{ margin-top: 18px; display: flex; gap: 20px; height: {card_h}px; }}
        .prev {{ position: relative; width: {"42%" if is_vf else "36%"}; border-radius: 24px; overflow: hidden; border: 2px solid rgba(216,250,4,0.58); background: #14130D; }}
        .prev img {{ width: 100%; height: 100%; object-fit: cover; }}
        .vf-top {{ position: absolute; left: 14px; right: 14px; top: 14px; display: flex; justify-content: space-between; font-size: 16px; font-weight: 900; color: #EF4444; background: rgba(10,11,4,0.75); padding: 6px 12px; border-radius: 10px; }}
        .term {{ flex: 1; border-radius: 24px; padding: 24px 26px; background: rgba(20,19,13,0.90); border: 1.5px solid rgba(216,250,4,0.42); display: flex; flex-direction: column; justify-content: center; gap: 16px; }}
        .thdr {{ font-size: 18px; font-weight: 900; letter-spacing: 0.14em; color: #D8FA04; }}
        .ln {{ font-size: 29px; font-weight: 700; line-height: 1.32; color: #F5F4EE; opacity: 0.35; transition: none; }}
        """
        body = f'<div class="hud" id="hud"><div class="pill">NO.{snum} · {title}</div><div class="grid"><div class="prev"><img src="{img_b64}"/>{vf_badge}</div><div class="term"><div class="thdr">ACTIVE FOCUS</div>{lines_html}</div></div></div>'
        n_ln = max(1, len(lines[:4]))
        js = f"""
        (function(){{
          const hud=document.getElementById('hud'), lns=[...Array({n_ln}).keys()].map(i => document.getElementById('ln'+i));
          window.__setTimeMs = function(tMs){{
            if (tMs >= {exit_s}) {{
              const k = __expoOut(__clamp((tMs - {exit_s}) / 220, 0, 1));
              hud.style.opacity = String((1 - k).toFixed(3));
              hud.style.transform = `translate3d(0, ${{Math.round(-k * 30)}}px, 0) scale(${{(1 - k * 0.04).toFixed(4)}})`;
              return;
            }}
            const pIn = __expoOut(__clamp(tMs / 280, 0, 1));
            hud.style.opacity = String(pIn);
            hud.style.transform = `translate3d(0, ${{Math.round((1 - pIn) * 32)}}px, 0)`;
            const active = Math.min({n_ln - 1}, Math.floor((tMs / Math.max(1, {exit_s})) * {n_ln}));
            lns.forEach((el, i) => {{
              el.style.opacity = i === active ? '1' : '0.35';
              el.style.color = i === active ? '#F5F4EE' : '#D5D4CE';
            }});
          }};
          window.__setTimeMs(0);
        }})();"""
        return _base_html(item["id"], css, body, js)

    if comp == "nh_before_after_slider":
        snum = int(p.get("step_num", 2))
        title = _esc(p.get("title") or "SO SÁNH TRƯỚC / SAU")
        lbl_b = _esc(p.get("before_label") or "BEFORE")
        lbl_a = _esc(p.get("after_label") or "AFTER")
        img_b = _img_b64(assets["slider_before"])
        img_a = _img_b64(assets["slider_after"])
        card_h = min(465, max(300, max_h - 115))
        exit_s = max(600, dur_ms - 220)
        css = f"""
        .hud {{ position: absolute; left: 46px; right: 46px; top: {top_y + 12}px; }}
        .pill {{ display: inline-flex; background: #D8FA04; color: #11120A; padding: 10px 26px; border-radius: 999px; font-size: 30px; font-weight: 900; }}
        .box {{ position: relative; margin-top: 18px; width: 100%; height: {card_h}px; border-radius: 26px; overflow: hidden; border: 2px solid rgba(216,250,4,0.65); }}
        .box img {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }}
        .after-wrap {{ position: absolute; inset: 0; overflow: hidden; }}
        .bar {{ position: absolute; top: 0; bottom: 0; width: 5px; background: #D8FA04; box-shadow: 0 0 24px #D8FA04; }}
        .lbl {{ position: absolute; bottom: 16px; padding: 8px 16px; border-radius: 12px; font-size: 20px; font-weight: 900; }}
        .lbl-l {{ left: 16px; background: rgba(20,14,13,0.88); color: #EF4444; border: 1.5px solid rgba(239,68,68,0.6); }}
        .lbl-r {{ right: 16px; background: rgba(20,19,13,0.90); color: #D8FA04; border: 1.5px solid rgba(216,250,4,0.65); }}
        """
        body = f'<div class="hud" id="hud"><div class="pill">NO.{snum} · {title}</div><div class="box"><img src="{img_b}"/><div class="after-wrap" id="aw"><img src="{img_a}"/></div><div class="bar" id="bar"></div><div class="lbl lbl-l">{lbl_b}</div><div class="lbl lbl-r">{lbl_a}</div></div></div>'
        js = f"""
        (function(){{
          const hud=document.getElementById('hud'), aw=document.getElementById('aw'), bar=document.getElementById('bar');
          window.__setTimeMs = function(tMs){{
            if (tMs >= {exit_s}) {{
              const k = __expoOut(__clamp((tMs - {exit_s}) / 220, 0, 1));
              hud.style.opacity = String((1 - k).toFixed(3));
              hud.style.transform = `scale(${{(1 + k * 0.10).toFixed(4)}})`;
              hud.style.filter = `blur(${{(k * 7).toFixed(1)}}px)`;
              return;
            }}
            const pIn = __expoOut(__clamp(tMs / 280, 0, 1));
            hud.style.opacity = String(pIn);
            hud.style.transform = `translateY(${{Math.round((1 - pIn) * 30)}}px)`;
            hud.style.filter = 'none';
            const split = 50 + Math.sin(tMs / 680) * 28;
            aw.style.clipPath = `inset(0 0 0 ${{split.toFixed(1)}}%)`;
            bar.style.left = `${{split.toFixed(1)}}%`;
          }};
          window.__setTimeMs(0);
        }})();"""
        return _base_html(item["id"], css, body, js)

    if comp == "nh_cta_depth_100":
        kw = _esc(p.get("cta_keyword") or "PROMPT")
        crown_y = int(hr.get("crown_y", 809))
        svg_top = max(460, crown_y - 290)
        font_sz = 232 if len(kw) <= 6 else (188 if len(kw) <= 9 else 148)
        # Native inline SVG <linearGradient> + <feGaussianBlur> -> ZERO Chromium -webkit-background-clip flicker!
        css = f"""
        .depth-svg {{ position: absolute; left: 0; top: {svg_top}px; width: 1080px; height: 420px; overflow: visible; }}
        """
        body = f"""<svg class="depth-svg" id="dsvg" viewBox="0 0 1080 420" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <linearGradient id="neonGrad" x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stop-color="#E5FF3A"/>
              <stop offset="56%" stop-color="#D4FA00"/>
              <stop offset="100%" stop-color="#4B5D02"/>
            </linearGradient>
            <filter id="dofBlur" x="-10%" y="-10%" width="120%" height="120%">
              <feGaussianBlur stdDeviation="1.15"/>
            </filter>
          </defs>
          <text x="540" y="290" text-anchor="middle" font-family="Be Vietnam Pro, sans-serif" font-weight="900"
                font-size="{font_sz}" letter-spacing="-4" fill="url(#neonGrad)" filter="url(#dofBlur)">{kw}</text>
        </svg>"""
        js = """
        (function(){
          const s = document.getElementById('dsvg');
          window.__setTimeMs = function(tMs){
            const k = __expoOut(__clamp(tMs / 340, 0, 1));
            s.style.opacity = String((k * 0.94).toFixed(3));
            s.style.transform = `translate3d(0, ${Math.round((1 - k) * 110)}px, 0) scale(${(0.92 + 0.08 * k).toFixed(4)})`;
          };
          window.__setTimeMs(0);
        })();"""
        return _base_html(item["id"], css, body, js, show_wm=False)

    if comp == "nh_cta_upper_fallback":
        # Graceful fallback when `rvm-matte` is missing: crisp Upper-HUD CTA strictly above crown_y - 16px!
        kw = _esc(p.get("cta_keyword") or "PROMPT")
        fname = _esc(p.get("filename") or "Tai_Lieu_Huong_Dan.pdf")
        title = _esc(p.get("title") or f'BÌNH LUẬN "{kw}"')
        css = f"""
        .hud {{ position: absolute; left: 56px; right: 56px; top: {top_y + 36}px; text-align: center; }}
        .pill {{ display: inline-block; padding: 14px 34px; border-radius: 999px; background: #D8FA04; color: #11120A; font-size: 36px; font-weight: 900; box-shadow: 0 14px 36px rgba(216,250,4,0.38); }}
        .kw {{ margin-top: 22px; font-size: 112px; font-weight: 900; color: #DCFB02; letter-spacing: -0.02em; text-shadow: 0 0 36px rgba(216,250,4,0.45); }}
        .pdf {{ margin: 22px auto 0; max-width: 680px; padding: 18px 26px; border-radius: 20px; background: rgba(20,19,13,0.92); border: 2px solid rgba(216,250,4,0.62);
          display: flex; align-items: center; justify-content: center; gap: 16px; font-size: 26px; font-weight: 800; color: #F5F4EE; }}
        .pdf-tag {{ padding: 6px 12px; border-radius: 8px; background: #EF4444; color: #FFF; font-size: 20px; font-weight: 900; }}
        """
        body = f'<div class="hud" id="hud"><div class="pill">{title}</div><div class="kw">{kw}</div><div class="pdf"><span class="pdf-tag">PDF</span><span>{fname}</span></div></div>'
        js = """
        (function(){
          const hud = document.getElementById('hud');
          window.__setTimeMs = function(tMs){
            const k = __expoOut(__clamp(tMs / 300, 0, 1));
            hud.style.opacity = String(k);
            hud.style.transform = `translate3d(0, ${Math.round((1 - k) * 36)}px, 0) scale(${(0.94 + 0.06 * k).toFixed(4)})`;
          };
          window.__setTimeMs(0);
        })();"""
        return _base_html(item["id"], css, body, js)

    if comp == "nh_cta_pdf_morph":
        fname = _esc(p.get("filename") or "Tai_Lieu_Huong_Dan.pdf")
        kw = _esc(p.get("cta_keyword") or "PROMPT")
        morph_ms = int(round(float(p.get("cta_start_offset_s", 2.5)) * 1000))
        css = f"""
        .card {{ position: absolute; left: 96px; right: 96px; top: {top_y + 150}px; padding: 24px 30px; border-radius: 24px;
          background: rgba(20,19,13,0.92); border: 2px solid rgba(216,250,4,0.68); box-shadow: 0 22px 48px rgba(0,0,0,0.75); }}
        .top {{ display: flex; align-items: center; gap: 18px; }}
        .pdf-ic {{ width: 64px; height: 64px; border-radius: 16px; background: #EF4444; color: #FFF; font-size: 22px; font-weight: 900; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }}
        .fn {{ font-size: 28px; font-weight: 900; color: #F5F4EE; }}
        .sub {{ margin-top: 6px; font-size: 20px; font-weight: 700; color: #D8FA04; }}
        .badges {{ position: absolute; left: 54px; right: 54px; top: 980px; display: flex; justify-content: space-between; opacity: 0; }}
        .stk {{ padding: 14px 24px; border-radius: 18px; font-size: 24px; font-weight: 900; }}
        .stk-l {{ background: rgba(20,19,13,0.92); border: 2px solid #D8FA04; color: #D8FA04; transform: rotate(-6deg); }}
        .stk-r {{ background: #D8FA04; color: #11120A; transform: rotate(6deg); box-shadow: 0 0 28px rgba(216,250,4,0.45); }}
        """
        body = f'<div class="card" id="card"><div class="top"><div class="pdf-ic">PDF</div><div><div class="fn">{fname}</div><div class="sub">GÕ "{kw}" ĐỂ NHẬN NGAY</div></div></div></div><div class="badges" id="bd"><div class="stk stk-l">MIỄN PHÍ</div><div class="stk stk-r">GÕ "{kw}"</div></div>'
        js = f"""
        (function(){{
          const card=document.getElementById('card'), bd=document.getElementById('bd');
          window.__setTimeMs = function(tMs){{
            const pIn = __expoOut(__clamp(tMs / 280, 0, 1));
            const mp = __expoOut(__clamp((tMs - {morph_ms}) / 320, 0, 1));
            card.style.opacity = String(pIn);
            card.style.transform = `translate3d(0, ${{Math.round((1 - pIn) * 32 - mp * 115)}}px, 0) scale(${{(1 - mp * 0.08).toFixed(4)}})`;
            bd.style.opacity = String(mp.toFixed(3));
          }};
          window.__setTimeMs(0);
        }})();"""
        return _base_html(item["id"], css, body, js, show_wm=False)

    if comp == "T1_rgb_aberration":
        css = f"""
        .st {{ position: absolute; inset: 0; pointer-events: none; overflow: hidden; }}
        .ab {{ position: absolute; left: 46px; right: 46px; top: {top_y + 18}px; height: {min(560, max_h - 40)}px; border-radius: 26px; opacity: 0; }}
        .ab-r {{ border: 2.5px solid rgba(239,68,68,0.82); }}
        .ab-c {{ border: 2.5px solid rgba(34,211,238,0.78); }}
        .hr {{ position: absolute; left: 56px; right: 56px; height: 2px; opacity: 0; }}
        """
        body = '<div class="st"><div class="ab ab-r" id="r"></div><div class="ab ab-c" id="c"></div><div class="hr" id="h0" style="top:210px;background:linear-gradient(90deg,transparent,rgba(239,68,68,0.75),transparent);"></div><div class="hr" id="h1" style="top:388px;background:linear-gradient(90deg,transparent,rgba(34,211,238,0.72),transparent);"></div><div class="hr" id="h2" style="top:548px;background:linear-gradient(90deg,transparent,rgba(216,250,4,0.68),transparent);"></div></div>'
        js = """
        (function(){
          const r=document.getElementById('r'), c=document.getElementById('c'), hs=[0,1,2].map(i=>document.getElementById('h'+i));
          window.__setTimeMs = function(tMs){
            if (tMs < 10 || tMs > 230) { r.style.opacity=c.style.opacity='0'; hs.forEach(e=>e.style.opacity='0'); return; }
            const k=__clamp((tMs-10)/220,0,1), env=Math.sin(Math.min(1,k*4)*Math.PI*0.5)*Math.pow(1-k,1.45), jit=Math.sin(tMs*0.095)*(5+3*(1-k));
            r.style.opacity=String((env*0.85).toFixed(3)); r.style.transform=`translate3d(${jit.toFixed(1)}px,${(jit*0.25).toFixed(1)}px,0)`;
            c.style.opacity=String((env*0.80).toFixed(3)); c.style.transform=`translate3d(${(-jit).toFixed(1)}px,${(-jit*0.25).toFixed(1)}px,0)`;
            hs.forEach((e,i)=>{ e.style.opacity=String((env*0.72).toFixed(3)); e.style.transform=`translate3d(${((i%2===0?1:-1)*jit*1.4).toFixed(1)}px,0,0)`; });
          };
          window.__setTimeMs(0);
        })();"""
        return _base_html(item["id"], css, body, js, show_wm=False)

    if comp == "T5_asymmetric_flash":
        css = """
        .gc { position: absolute; left: 40px; right: 40px; top: 470px; height: 500px; opacity: 0;
          background: radial-gradient(ellipse 68% 58% at 50% 50%, rgba(255,255,245,0.88) 0%, rgba(216,250,4,0.48) 38%, rgba(216,250,4,0.08) 70%, rgba(216,250,4,0) 100%); filter: blur(18px); }
        .bm { position: absolute; left: 0; right: 0; top: 710px; height: 8px; opacity: 0;
          background: linear-gradient(90deg, rgba(216,250,4,0) 0%, rgba(255,255,235,0.92) 50%, rgba(216,250,4,0) 100%); box-shadow: 0 0 32px rgba(216,250,4,0.85); }
        """
        body = '<div class="gc" id="gc"></div><div class="bm" id="bm"></div>'
        js = """
        (function(){
          const gc=document.getElementById('gc'), bm=document.getElementById('bm');
          window.__setTimeMs = function(tMs){
            if (tMs <= 0 || tMs >= 295) { gc.style.opacity=bm.style.opacity='0'; return; }
            const env = tMs <= 70 ? Math.pow(tMs / 70, 0.75) : Math.pow(1 - Math.min(1, (tMs - 70) / 225), 2.4);
            gc.style.opacity = String((env * 0.72).toFixed(3));
            bm.style.opacity = String((env * 0.85).toFixed(3));
          };
          window.__setTimeMs(0);
        })();"""
        return _base_html(item["id"], css, body, js, show_wm=False)

    # Default: nh_ai_context_chips (pill + 3 dynamic scanning sub-chips)
    title = _esc(p.get("title") or "BỐI CẢNH CHÍNH")
    chips = _split_active_lines(str(p.get("subtitle") or title), max_lines=3)
    while len(chips) < 3:
        chips.append("Tối ưu từng bước")
    exit_s = max(500, dur_ms - 220)
    chips_html = "".join(f'<div class="ch" id="ch{i}"><span class="cd"></span>{_esc(" ".join(c.split()[:4]))}</div>' for i, c in enumerate(chips[:3]))
    css = f"""
    .hud {{ position: absolute; left: 56px; right: 56px; top: {top_y + 84}px; text-align: center; }}
    .pill {{ display: inline-block; padding: 14px 32px; border-radius: 999px; background: #D8FA04; color: #11120A; font-size: 34px; font-weight: 900; }}
    .row {{ margin-top: 24px; display: flex; justify-content: center; gap: 16px; flex-wrap: wrap; }}
    .ch {{ display: inline-flex; align-items: center; gap: 10px; padding: 12px 22px; border-radius: 16px; background: rgba(20,19,13,0.90); border: 1.5px solid rgba(216,250,4,0.48); font-size: 23px; font-weight: 700; color: #F5F4EE; opacity: 0; }}
    .cd {{ width: 9px; height: 9px; border-radius: 50%; background: #D8FA04; }}
    """
    body = f'<div class="hud" id="hud"><div class="pill">{title}</div><div class="row">{chips_html}</div></div>'
    js = f"""
    (function(){{
      const hud=document.getElementById('hud'), chs=[0,1,2].map(i=>document.getElementById('ch'+i));
      window.__setTimeMs = function(tMs){{
        if (tMs >= {exit_s}) {{
          const k = __expoOut(__clamp((tMs - {exit_s}) / 220, 0, 1));
          hud.style.opacity = String((1 - k).toFixed(3));
          hud.style.transform = `translateY(${{Math.round(-k * 28)}}px)`;
          return;
        }}
        const pIn = __expoOut(__clamp(tMs / 280, 0, 1));
        hud.style.opacity = String(pIn);
        hud.style.transform = `translateY(${{Math.round((1 - pIn) * 28)}}px)`;
        chs.forEach((el, i) => {{
          const ck = __expoOut(__clamp((tMs - (220 + i * 160)) / 240, 0, 1));
          el.style.opacity = String(ck);
          el.style.transform = `translateY(${{Math.round((1 - ck) * 22)}}px)`;
        }});
      }};
      window.__setTimeMs(0);
    }})();"""
    return _base_html(item["id"], css, body, js)


def _render_html_playwright(html_str: str, out_mov: Path, duration_s: float, fps: int = 30) -> None:
    from playwright.sync_api import sync_playwright

    out_mov.parent.mkdir(parents=True, exist_ok=True)
    n_frames = max(2, int(round(duration_s * fps)))
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        html_p = tmp / "index.html"
        html_p.write_text(html_str, encoding="utf-8")
        with sync_playwright() as pw:
            br = pw.chromium.launch(executable_path=CHROME_BIN if Path(CHROME_BIN).is_file() else None, headless=True)
            page = br.new_page(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
            page.goto(f"file://{html_p.resolve()}", wait_until="load")
            page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
            for fi in range(n_frames):
                t_ms = (fi / float(fps)) * 1000.0
                page.evaluate("(t) => { if (window.__setTimeMs) window.__setTimeMs(t); }", t_ms)
                page.screenshot(path=str(tmp / f"f_{fi:05d}.png"), omit_background=True)
            br.close()
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps),
                "-i", str(tmp / "f_%05d.png"),
                "-c:v", "qtrle", "-pix_fmt", "argb", str(out_mov),
            ],
            check=True,
        )


def _render_html_hyperframes(item: dict[str, Any], html_str: str, out_mov: Path, hf_bin: str, fps: int = 30) -> None:
    out_mov.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        comp_dir = Path(td) / item["id"]
        beat_stub = {"beat_id": item["id"], "duration_s": float(item["duration_s"])}
        build_hyperframes_composition(beat_stub, html_str, comp_dir, width=1080, height=1920, fps=fps)
        pr = subprocess.run(
            [hf_bin, "render", str(comp_dir), "--output", str(out_mov), "--format", "mov", "--quality", "looks"],
            capture_output=True, text=True, timeout=240, check=False,
        )
        if pr.returncode != 0 or not out_mov.is_file():
            raise RuntimeError(f"HyperFrames render failed ({pr.returncode}): {(pr.stderr or pr.stdout).strip()[-280:]}")


def prepare_cta_person_matte(
    input_video: Path,
    cta_window: dict[str, Any] | None,
    out_matte_mov: Path,
    *,
    preset: dict[str, Any],
    force_no_matte: bool = False,
) -> tuple[Path | None, dict[str, Any]]:
    """Extract CTA foreground person matte via `rvm-matte`, with graceful fallback to Upper-HUD CTA."""
    if not cta_window:
        return None, {"cta_depth_mode": "none", "rvm_fallback_triggered": False, "reason": "no CTA window"}

    rvm_bin, status = detect_rvm_matte(force_no_matte=force_no_matte)
    if not rvm_bin:
        print(f"[neon_hud_engine] RVM_MATTE_FALLBACK -> upper_hud_fallback | reason: {status}", file=sys.stderr)
        return None, {"cta_depth_mode": "upper_hud_fallback", "rvm_fallback_triggered": True, "reason": status}

    out_matte_mov.parent.mkdir(parents=True, exist_ok=True)
    grade = preset["aroll_grade"]["ffmpeg_filter"]
    st = float(cta_window["start_s"])
    dur = max(0.4, float(cta_window["duration_s"]))
    try:
        with tempfile.TemporaryDirectory() as td:
            graded_slice = Path(td) / "cta_graded.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loglevel", "error", "-ss", f"{st:.3f}", "-t", f"{dur:.3f}",
                    "-i", str(input_video),
                    "-vf", f"scale=1080:1920:flags=lanczos:force_original_aspect_ratio=increase,crop=1080:1920,fps=60,{grade}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", "-an",
                    str(graded_slice),
                ],
                check=True, timeout=120,
            )
            pr = subprocess.run(
                [rvm_bin, "--input", str(graded_slice), "--output", str(out_matte_mov)],
                capture_output=True, text=True, timeout=240, check=False,
            )
            if pr.returncode != 0 or not out_matte_mov.is_file():
                raise RuntimeError((pr.stderr or pr.stdout).strip()[-240:] or f"exit={pr.returncode}")
        return out_matte_mov, {"cta_depth_mode": "behind_head_matte", "rvm_fallback_triggered": False, "reason": status}
    except Exception as exc:
        reason = f"rvm-matte execution failed: {exc}"
        print(f"[neon_hud_engine] RVM_MATTE_FALLBACK -> upper_hud_fallback | reason: {reason}", file=sys.stderr)
        return None, {"cta_depth_mode": "upper_hud_fallback", "rvm_fallback_triggered": True, "reason": reason}


def render_neon_hud_overlays(
    plan: dict[str, Any],
    *,
    overlay_dir: Path,
    assets: dict[str, Path | None],
    preset: dict[str, Any],
    prefer_hyperframes: bool = True,
    force_hf_fallback: bool = False,
    fps: int = 30,
) -> dict[str, Any]:
    """Render all planned Neon HUD overlays & transitions with automatic HyperFrames -> Playwright fallback."""
    overlay_dir.mkdir(parents=True, exist_ok=True)
    hf_bin, hf_status = (None, "disabled by mode/flag") if (not prefer_hyperframes or force_hf_fallback) else detect_hyperframes_cli()
    fallback_triggered = prefer_hyperframes and hf_bin is None
    if fallback_triggered:
        print(f"[neon_hud_engine] HYPERFRAMES_FALLBACK -> playwright_v12.5 | reason: {hf_status}", file=sys.stderr)

    all_items: list[dict[str, Any]] = list(plan["hud_track_a"]) + list(plan["hud_track_b"]) + list(plan["transitions"])
    if plan.get("resource_morph"):
        all_items.append(plan["resource_morph"])

    per_item_backend: dict[str, str] = {}
    fallback_items: list[str] = []
    for item in all_items:
        out_mov = overlay_dir / f"{item['id']}.mov"
        html_str = build_neon_hud_component_html(item, assets, preset=preset)
        want_hf = item.get("engine") == "hyperframes" and prefer_hyperframes
        if want_hf and hf_bin:
            try:
                _render_html_hyperframes(item, html_str, out_mov, hf_bin, fps=fps)
                per_item_backend[item["id"]] = "hyperframes"
            except Exception as exc:
                fallback_triggered = True
                fallback_items.append(item["id"])
                print(f"[neon_hud_engine] HYPERFRAMES_FALLBACK ({item['id']}) -> playwright_v12.5 | reason: {exc}", file=sys.stderr)
                _render_html_playwright(html_str, out_mov, float(item["duration_s"]), fps=fps)
                per_item_backend[item["id"]] = "playwright_v12.5 (fallback)"
        else:
            _render_html_playwright(html_str, out_mov, float(item["duration_s"]), fps=fps)
            if want_hf:
                fallback_items.append(item["id"])
                per_item_backend[item["id"]] = "playwright_v12.5 (fallback)"
            else:
                per_item_backend[item["id"]] = "playwright_v12.5 (standard)"
        item["mov_path"] = str(out_mov.resolve())

    return {
        "style_id": "neon_hud_tutorial",
        "requested_backend": "hyperframes" if prefer_hyperframes else "playwright_v12.5",
        "hyperframes_bin": hf_bin,
        "hyperframes_status": hf_status,
        "fallback_triggered": fallback_triggered,
        "fallback_items": fallback_items,
        "per_item_backend": per_item_backend,
        "total_rendered": len(all_items),
    }


def _make_top_vignette_png(path: Path, preset: dict[str, Any]) -> Path:
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    w, h = 1080, 1920
    vig_h = int(h * float(preset["aroll_grade"]["top_vignette_height_ratio"]))
    max_a = int(preset["aroll_grade"]["top_vignette_max_alpha"])
    im = Image.new("RGBA", (1, h), (0, 0, 0, 0))
    px = [(8, 10, 5, int(round(max_a * ((1.0 - y / float(vig_h)) ** 2)))) if y < vig_h else (0, 0, 0, 0) for y in range(h)]
    im.putdata(px)
    im.resize((w, h), Image.Resampling.NEAREST).save(path)
    return path


def build_neon_hud_ffmpeg_command(
    input_mp4: Path,
    out_mp4: Path,
    plan: dict[str, Any],
    *,
    preset: dict[str, Any],
    audio_mix_wav: Path | None = None,
    hero_video: Path | None = None,
    cta_matte_mov: Path | None = None,
    target_fps: int = 60,
    preview_sample: bool = False,
) -> list[str]:
    """Build deterministic FFmpeg command for `--style neon_hud_tutorial --mode fast-mp4` (V5.1 locked)."""
    grade = preset["aroll_grade"]["ffmpeg_filter"]
    t_cfg = preset["timing_v5_1"]
    dur_s = min(15.0, float(plan.get("total_duration_s") or 15.0)) if preview_sample else float(plan.get("total_duration_s") or 15.0)
    top_vig_p = _make_top_vignette_png(out_mp4.parent / ".nh_top_vignette.png", preset)

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(input_mp4)]
    next_in = 1

    audio_map = "0:a:0?"
    if audio_mix_wav and audio_mix_wav.is_file():
        cmd.extend(["-i", str(audio_mix_wav)])
        audio_map = f"{next_in}:a:0"
        next_in += 1

    cmd.extend(["-loop", "1", "-i", str(top_vig_p)])
    vig_i = next_in; next_in += 1

    hero_i: int | None = None
    hero_item = next((x for x in plan["hud_track_a"] if x["component"] == "nh_hero_product_card"), None)
    if hero_video and hero_video.is_file() and hero_item:
        cmd.extend(["-stream_loop", "-1", "-i", str(hero_video)])
        hero_i = next_in; next_in += 1

    hud_inputs: list[tuple[int, float, float]] = []
    for item in plan["hud_track_a"] + plan["hud_track_b"]:
        mp = item.get("mov_path")
        if mp and Path(mp).is_file():
            cmd.extend(["-itsoffset", f"{float(item['start_s']):.3f}", "-i", str(mp)])
            hud_inputs.append((next_in, float(item["start_s"]), float(item["end_s"])))
            next_in += 1

    matte_i: int | None = None
    cta_win = plan.get("cta_window")
    if cta_matte_mov and cta_matte_mov.is_file() and cta_win and plan.get("cta_depth_mode") == "behind_head_matte":
        cmd.extend(["-itsoffset", f"{float(cta_win['start_s']):.3f}", "-i", str(cta_matte_mov)])
        matte_i = next_in; next_in += 1

    morph_i: int | None = None
    rm = plan.get("resource_morph")
    if rm and rm.get("mov_path") and Path(rm["mov_path"]).is_file():
        cmd.extend(["-itsoffset", f"{float(rm['start_s']):.3f}", "-i", str(rm["mov_path"])])
        morph_i = next_in; next_in += 1

    tr_inputs: list[tuple[int, float, float]] = []
    for tr in plan["transitions"]:
        mp = tr.get("mov_path")
        if mp and Path(mp).is_file():
            cmd.extend(["-itsoffset", f"{float(tr['start_s']):.3f}", "-i", str(mp)])
            tr_inputs.append((next_in, float(tr["start_s"]), float(tr["end_s"])))
            next_in += 1

    cmd.extend(["-t", f"{dur_s:.3f}"])

    # 340ms +3.0% damped elastic scale-kicks; HARD-LOCKED 1.000x during CTA matte window!
    kd = float(t_cfg["camera_scale_kick_duration_s"])
    ka = float(t_cfg["camera_scale_kick_amplitude"])
    kdamp = float(t_cfg["camera_scale_kick_damping"])
    kicks = "+".join(
        f"between(t,{tk:.2f},{tk+kd:.2f})*{ka:.3f}*sin(3.14159*(t-{tk:.2f})/{kd:.2f})*exp(-{kdamp:.1f}*(t-{tk:.2f})/{kd:.2f})"
        for tk in plan.get("camera_kicks", [])
    ) or "0"
    cta_lock_t = float(cta_win["start_s"]) if (cta_win and matte_i is not None) else (dur_s + 10.0)
    z_expr = f"if(lt(t,{cta_lock_t:.2f}),1.00+0.032*clip(t/{max(1.0, dur_s):.2f},0,1)+({kicks}),1.00)"

    fc = [
        f"[0:v]scale=1080:1920:flags=lanczos:force_original_aspect_ratio=increase,crop=1080:1920,fps={target_fps},{grade},"
        f"scale=w='trunc(1080*max(1.0,{z_expr})/2)*2':h='trunc(1920*max(1.0,{z_expr})/2)*2':eval=frame:flags=bilinear,"
        f"crop=1080:1920:'(iw-1080)/2':'(ih-1920)/2',format=rgba[v_base]",
        f"[{vig_i}:v]fps={target_fps},format=rgba[tvig];[v_base][tvig]overlay=0:0:shortest=0[v0]",
    ]
    prev = "v0"
    step = 1
    if hero_i is not None and hero_item is not None:
        hr = plan["headroom"]
        hy = int(hr["hud_top_px"]) + 96
        hh = min(506, max(320, int(hr["hud_height_px"]) - 116))
        hen = float(hero_item["end_s"])
        exit_st = max(0.4, hen - 0.28)
        nxt = f"v{step}"; step += 1
        fc.append(
            f"[{hero_i}:v]scale=920:{hh}:flags=lanczos:force_original_aspect_ratio=increase,crop=920:{hh},fps={target_fps},format=rgba[hvid];"
            f"[{prev}][hvid]overlay='80-1120*pow(clip((t-{exit_st:.3f})/0.28,0,1),1.6)':{hy}:shortest=0:eof_action=pass:enable='between(t,0.000,{hen:.3f})'[{nxt}]"
        )
        prev = nxt

    for idx, (in_i, st, en) in enumerate(hud_inputs):
        nxt = f"v{step}"; step += 1
        fc.append(f"[{in_i}:v]fps={target_fps},format=rgba[h{idx}];[{prev}][h{idx}]overlay=0:0:eof_action=pass:enable='between(t,{st:.3f},{en:.3f})'[{nxt}]")
        prev = nxt

    if matte_i is not None and cta_win is not None:
        nxt = f"v{step}"; step += 1
        fc.append(f"[{matte_i}:v]fps={target_fps},format=rgba[m_fg];[{prev}][m_fg]overlay=0:0:eof_action=pass:enable='between(t,{float(cta_win['start_s']):.3f},{float(cta_win['end_s']):.3f})'[{nxt}]")
        prev = nxt

    if morph_i is not None and rm is not None:
        nxt = f"v{step}"; step += 1
        fc.append(f"[{morph_i}:v]fps={target_fps},format=rgba[m_ui];[{prev}][m_ui]overlay=0:0:eof_action=pass:enable='between(t,{float(rm['start_s']):.3f},{float(rm['end_s']):.3f})'[{nxt}]")
        prev = nxt

    for idx, (in_i, st, en) in enumerate(tr_inputs):
        nxt = f"v{step}"; step += 1
        fc.append(f"[{in_i}:v]fps={target_fps},format=rgba[tr{idx}];[{prev}][tr{idx}]overlay=0:0:eof_action=pass:enable='between(t,{st:.3f},{en:.3f})'[{nxt}]")
        prev = nxt

    fc.append(f"[{prev}]format=yuv420p,lutyuv=y='clip(val,22,233)'[vout]")
    cmd.extend([
        "-filter_complex", ";".join(fc),
        "-map", "[vout]", "-map", audio_map,
        "-r", str(int(target_fps)),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-x264-params", "psy-rd=0,0",
        "-pix_fmt", "yuv420p",
        "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
    ])
    if not (audio_mix_wav and audio_mix_wav.is_file()):
        cmd.extend(["-af", "loudnorm=I=-14:TP=-1.2:LRA=11"])
    cmd.extend(["-c:a", "aac", "-b:a", "192k", "-shortest", "-map_metadata", "-1", "-movflags", "+faststart", str(out_mp4)])
    return cmd


def build_neon_hud_craft_spec(
    *,
    name: str,
    input_video: Path,
    plan: dict[str, Any],
    audio_mix_wav: Path | None = None,
    hero_video: Path | None = None,
    cta_matte_mov: Path | None = None,
    fps: float = 60.0,
) -> dict[str, Any]:
    """Build a validated 8-track FilmCraft `*.craft.json` spec for `--style neon_hud_tutorial`."""
    aroll_abs = str(input_video.expanduser().resolve())
    src_dur = _probe_dur(Path(aroll_abs))
    total_dur = round(min(max(0.5, src_dur - 0.05), float(plan.get("total_duration_s") or src_dur)), 3)

    def _pack_clips(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        raw = []
        for it in items:
            mp = it.get("mov_path")
            if not mp or not Path(mp).is_file():
                continue
            st = max(0.0, float(it["start_s"]))
            en = min(total_dur, float(it["end_s"]))
            if st >= total_dur - 0.10 or en - st < 0.15:
                continue
            sd = _probe_dur(Path(mp))
            dur = round(max(0.15, min(en - st - 0.03, sd - 0.03)), 3)
            raw.append({"src": str(Path(mp).resolve()), "at": round(st, 3), "in": 0.0, "dur": dur, "name": it["id"], "audio": False})
        return _sanitize_non_overlapping(raw)

    tracks: list[dict[str, Any]] = [
        {"type": "video", "name": "V1_Aroll", "clips": [{"src": aroll_abs, "at": 0.0, "in": 0.0, "dur": total_dur, "name": "Aroll_Calibrated_NeonHUD", "audio": False}]},
    ]
    hero_item = next((x for x in plan["hud_track_a"] if x["component"] == "nh_hero_product_card"), None)
    if hero_video and hero_video.is_file() and hero_item:
        hd = _probe_dur(hero_video)
        dur = round(max(0.2, min(float(hero_item["end_s"]) - 0.03, hd - 0.03, total_dur)), 3)
        tracks.append({
            "type": "video", "name": "V2_Hero_Media",
            "clips": [{"src": str(hero_video.resolve()), "at": 0.0, "in": 0.0, "dur": dur, "name": "B01_Hero_Product_Card", "audio": False, "motion": {"scale": 85.0, "position": [540.0, 465.0]}}],
        })
    c_a = _pack_clips(plan["hud_track_a"])
    if c_a:
        tracks.append({"type": "video", "name": "V3_HUD_Track_A", "clips": c_a})
    c_b = _pack_clips(plan["hud_track_b"])
    if c_b:
        tracks.append({"type": "video", "name": "V4_HUD_Track_B", "clips": c_b})

    cta_win = plan.get("cta_window")
    if cta_matte_mov and cta_matte_mov.is_file() and cta_win and plan.get("cta_depth_mode") == "behind_head_matte":
        md = _probe_dur(cta_matte_mov)
        st = round(float(cta_win["start_s"]), 3)
        dur = round(max(0.2, min(total_dur - st - 0.03, md - 0.03)), 3)
        if dur >= 0.2:
            tracks.append({"type": "video", "name": "V5_CTA_Person_Matte", "clips": [{"src": str(cta_matte_mov.resolve()), "at": st, "in": 0.0, "dur": dur, "name": "RVM_Person_Matte", "audio": False}]})

    rm = plan.get("resource_morph")
    if rm and rm.get("mov_path") and Path(rm["mov_path"]).is_file():
        c_m = _pack_clips([rm])
        if c_m:
            tracks.append({"type": "video", "name": "V6_CTA_Front_UI", "clips": c_m})

    c_tr = _pack_clips(plan["transitions"])
    if c_tr:
        tracks.append({"type": "video", "name": "V7_Calibrated_Transitions", "clips": c_tr})

    a_src = str(audio_mix_wav.resolve()) if (audio_mix_wav and audio_mix_wav.is_file()) else aroll_abs
    a_dur = round(min(total_dur, max(0.2, _probe_dur(Path(a_src)) - 0.04)), 3)
    tracks.append({"type": "audio", "name": "A1_Master_Audio", "clips": [{"src": a_src, "at": 0.0, "in": 0.0, "dur": a_dur, "name": "Master_Mix_14LUFS", "gain_db": 0.0}]})

    markers = [
        {"at": round(float(t["start_s"]), 3), "name": t["id"][:12], "comment": f"{t['component']} ({t['duration_s']}s)"}
        for t in plan["transitions"]
        if float(t["start_s"]) < total_dur
    ]
    return {
        "name": name,
        "width": 1080,
        "height": 1920,
        "fps": float(fps),
        "sample_rate": 48000,
        "duration": total_dur,
        "tracks": tracks,
        "markers": markers,
        "notes": [f"style=neon_hud_tutorial", f"cta_depth_mode={plan.get('cta_depth_mode', 'upper_hud_fallback')}", "calibrated=V5.1"],
    }


def run_neon_hud_pipeline(
    *,
    mode: str,
    input_mp4: Path,
    out_mp4: Path,
    beats: list[dict[str, Any]],
    probe: dict[str, Any] | None = None,
    audio_mix_wav: Path | None = None,
    overlay_dir: Path | None = None,
    assets_dir: Path | None = None,
    fcproj_out: Path | None = None,
    fc_export_mp4: bool = False,
    fps: int = 60,
    preview_sample: bool = False,
    dry_run: bool = False,
    force_no_matte: bool = False,
    force_hf_fallback: bool = False,
    preset_path: Path | None = None,
) -> dict[str, Any]:
    """Unified entry point invoked via `styles/neon_hud_tutorial/adapter.py`."""
    preset = load_neon_hud_preset(preset_path)
    work_dir = out_mp4.parent
    work_dir.mkdir(parents=True, exist_ok=True)
    ov_dir = overlay_dir or (work_dir / "overlays_neon_hud")

    # 1. Check rvm-matte availability upfront so plan knows whether CTA uses behind-head depth or upper-HUD fallback
    rvm_bin, rvm_status = detect_rvm_matte(force_no_matte=force_no_matte)
    initial_cta_mode = "behind_head_matte" if rvm_bin else "upper_hud_fallback"
    if not rvm_bin and not dry_run:
        print(f"[neon_hud_engine] RVM_MATTE_FALLBACK -> upper_hud_fallback | reason: {rvm_status}", file=sys.stderr)

    plan = plan_neon_hud_timeline(
        beats, probe=probe, preset=preset, preview_sample=preview_sample, cta_depth_mode=initial_cta_mode,
    )
    assets = discover_client_assets(assets_dir, work_dir)
    prefer_hf = mode == "filmcraft+hyperframes"

    if dry_run:
        hf_bin, hf_status = detect_hyperframes_cli() if (prefer_hf and not force_hf_fallback) else (None, "not requested")
        fc_tracks = ["V1_Aroll"]
        if assets.get("hero_video") and any(x["component"] == "nh_hero_product_card" for x in plan["hud_track_a"]):
            fc_tracks.append("V2_Hero_Media")
        if plan["hud_track_a"]:
            fc_tracks.append("V3_HUD_Track_A")
        if plan["hud_track_b"]:
            fc_tracks.append("V4_HUD_Track_B")
        if plan.get("cta_window") and initial_cta_mode == "behind_head_matte":
            fc_tracks.append("V5_CTA_Person_Matte")
        if plan.get("resource_morph"):
            fc_tracks.append("V6_CTA_Front_UI")
        if plan["transitions"]:
            fc_tracks.append("V7_Calibrated_Transitions")
        fc_tracks.append("A1_Master_Audio")
        return {
            "style": "neon_hud_tutorial",
            "mode": mode,
            "dry_run": True,
            "headroom": plan["headroom"],
            "cta_depth_mode": initial_cta_mode,
            "rvm_matte_status": rvm_status,
            "rvm_fallback_triggered": initial_cta_mode != "behind_head_matte",
            "hyperframes_status": hf_status,
            "hyperframes_fallback_triggered": prefer_hf and (hf_bin is None),
            "tracks": fc_tracks,
            "hud_track_a_count": len(plan["hud_track_a"]),
            "hud_track_b_count": len(plan["hud_track_b"]),
            "transitions_count": len(plan["transitions"]),
            "camera_kicks": plan["camera_kicks"],
            "semantic_audit": plan["semantic_audit"],
        }

    # 2. Extract CTA person matte if available; if extraction fails at runtime, gracefully re-plan CTA to upper_hud_fallback!
    cta_matte_mov: Path | None = None
    matte_report: dict[str, Any] = {"cta_depth_mode": initial_cta_mode, "rvm_fallback_triggered": initial_cta_mode != "behind_head_matte", "reason": rvm_status}
    if initial_cta_mode == "behind_head_matte" and plan.get("cta_window"):
        cta_matte_mov, matte_report = prepare_cta_person_matte(
            input_mp4, plan["cta_window"], work_dir / "cta_person_matte.mov", preset=preset, force_no_matte=force_no_matte,
        )
        if matte_report["cta_depth_mode"] != "behind_head_matte":
            plan = plan_neon_hud_timeline(
                beats, probe=probe, preset=preset, preview_sample=preview_sample, cta_depth_mode="upper_hud_fallback",
            )

    # 3. Render overlays & transitions (Playwright + HyperFrames with automatic fallback)
    render_report = render_neon_hud_overlays(
        plan, overlay_dir=ov_dir, assets=assets, preset=preset,
        prefer_hyperframes=prefer_hf, force_hf_fallback=force_hf_fallback, fps=30,
    )
    (work_dir / "neon_hud_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    (work_dir / "neon_hud_render_report.json").write_text(
        json.dumps({"render": render_report, "matte": matte_report}, ensure_ascii=False, indent=2), encoding="utf-8",
    )

    # 4. Dispatch fast-mp4 vs FilmCraft .fcproj
    if mode == "fast-mp4":
        cmd = build_neon_hud_ffmpeg_command(
            input_mp4, out_mp4, plan, preset=preset,
            audio_mix_wav=audio_mix_wav, hero_video=assets.get("hero_video"),
            cta_matte_mov=cta_matte_mov, target_fps=fps, preview_sample=preview_sample,
        )
        pr = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, check=False)
        if pr.returncode != 0:
            raise RuntimeError(f"Neon HUD FFmpeg failed: {pr.stderr.strip()[-500:]}")
        return {
            "ok": True, "style": "neon_hud_tutorial", "mode": mode, "out_mp4": str(out_mp4),
            "cta_depth_mode": plan["cta_depth_mode"], "render_report": render_report, "matte_report": matte_report,
        }

    fc_p = fcproj_out or out_mp4.with_suffix(".fcproj")
    spec = build_neon_hud_craft_spec(
        name=fc_p.stem, input_video=input_mp4, plan=plan,
        audio_mix_wav=audio_mix_wav, hero_video=assets.get("hero_video"),
        cta_matte_mov=cta_matte_mov, fps=float(fps),
    )
    res = build_fcproj(spec=spec, spec_out=fc_p.with_suffix(".craft.json"), fcproj_out=fc_p, export_mp4=out_mp4 if fc_export_mp4 else None)
    res.update({
        "style": "neon_hud_tutorial", "mode": mode,
        "cta_depth_mode": plan["cta_depth_mode"], "render_report": render_report, "matte_report": matte_report,
    })
    return res
