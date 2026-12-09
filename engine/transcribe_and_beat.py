#!/usr/bin/env python3
"""Clause-first Vietnamese transcription & beat planner aligned 1:1 with styles/_shared/typography_layout_bible.md.

Outputs separate `subtitle_text` (full clause), `headline_text` (1-4 punchy keywords; >=30% empty for breathing),
and `text_anim_style` (one of the 8 Bible CSS/WAAPI styles). Zero dangling words, zero internal badges.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import unicodedata
import wave
from pathlib import Path
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import asr_fixes  # noqa: E402

DEFAULT_GLOSSARY = "Thành, Overpowers Agency, Xưởng Media, AI, prompt, video sản phẩm"
POINTING_RE = re.compile(r"(phía\s+trên|phía\s+dưới|3\s+ảnh|ba\s+ảnh|trước\s+và\s+sau)", re.I)
STEP_START_RE = re.compile(r"^(?:và\s+)?bước\s+([123])\b", re.I)
TENSION_RE = re.compile(r"(giả\s+trân|bóng\s+bẩy|nhựa\s+không\s+thật|căn\s+bệnh|sai\s+lầm)", re.I)
BRAND_RE = re.compile(r"(overpowers|xưởng\s+media|phòng\s+ban\s+media)", re.I)
CTA_RE = re.compile(r"(bình\s+luận|nhắn\s+ở\s+bên\s+dưới|gửi\s+tặng|chữ\s+prompt)", re.I)

DANGLING_TAIL = {
    "mà", "và", "là", "của", "hiện", "sản", "khách", "để", "nhưng",
    "với", "cho", "tại", "trên", "dưới", "một", "các", "những", "đó", "đang",
}

TRANSITION_PREFIXES = (
    ("và", "phía", "dưới"),
    ("và", "mình", "là"),
    ("rất", "nhiều", "bạn"),
    ("nhưng",),
    ("tại", "phòng", "ban"),
    ("để", "có", "bức", "ảnh"),
    ("và", "bước", "3"),
    ("bước", "1"),
    ("bước", "2"),
    ("bước", "3"),
    ("tất", "nhiên", "là"),
    ("nếu", "các", "bạn"),
    ("hãy", "bình", "luận"),
)

BIBLE_ANIM_STYLES = (
    "blur_in_glow",
    "multi_size_editorial_stack",
    "vertical_kinetic_stack",
    "polarity_rapid_font_swap",
    "clip_path_mask_reveal",
    "tactile_paper_card_slide",
    "handwritten_script_glow",
    "clean_minimal_caption",
    "brush_highlight_3font",
    "vector_bbox_masked_rise",
    "before_after_odometer",
    "smoky_halo_ink_sweep",
)

STYLE_LAYOUT_PACKS: dict[str, set[str]] = {
    "editorial_pinterest": {
        "L1_POLARITY_PAPER_HOOK",
        "L2_STACKED_SPLIT_CREATOR",
        "L3_MULTI_SIZE_OVERLAY",
        "L4_RAPID_FONT_SWAP",
        "L5_CHAR_WIPE_BRAND",
        "L6_LIST_123",
        "L7_CLEAN_SUBTITLE",
        "L8_ASSET_SLOT",
    },
    "dviet_dark_tutorial": {
        "L1_TACTILE_PAPER_HOOK",
        "L2_SCREEN_STRIP_CENTER",
        "L3_STEP_HEADER",
        "L4_WORD_STAGGER_GLOW",
        "L5_SILHOUETTE_WALL_TITLE",
        "L6_STACKED_SPLIT",
        "L7_SCRIPT_CTA_GLOW",
        "L8_ASSET_SLOT",
    },
    "neon_hud_tutorial": {
        "NH_HERO_PRODUCT_CARD",
        "NH_BEFORE_3PHOTOS",
        "NH_SPEAKER_ID_HUD",
        "NH_AI_CONTEXT_CHIPS",
        "NH_PAIN_SPLIT_INSPECTOR",
        "NH_SYSBOOT_ROADMAP",
        "NH_CHAPTER_BUMPER",
        "NH_PROMPT_TERMINAL",
        "NH_BEFORE_AFTER_SLIDER",
        "NH_CINEMA_VIEWFINDER",
        "NH_CTA_DEPTH_100",
    },
    "cinema_podcast_coral": {
        "CP_DUAL_FONT_THESIS",
        "CP_DEPTH_SERIF_STACK",
        "CP_CORAL_STATEMENT_PLATE",
        "CP_TENSION_BREATH_CARD",
        "CP_RAPID_BROLL_MONTAGE",
        "CP_MICRO_CAPTION",
    },
}


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s or "")


def _clean_tok(s: str) -> str:
    return re.sub(r"[^\wÀ-ỹ]+", "", _nfc(s).lower())


def _starts_transition(words: list[dict[str, Any]], idx: int) -> bool:
    for pref in TRANSITION_PREFIXES:
        if idx + len(pref) <= len(words):
            if all(_clean_tok(words[idx + k]["word"]) == pref[k] for k in range(len(pref))):
                return True
    return False


def _extract_headline(text: str, *, step_num: int | None, role: str) -> str:
    """Distill 1-4 punchy keywords distinct from the full subtitle (never repeats the full sentence)."""
    low = _nfc(text).lower()
    if step_num == 1:
        return "01 · Khóa kết cấu"
    if step_num == 2:
        return "Bước 02 · Ánh sáng · Studio"
    if step_num == 3:
        return "03 · Camera Điện ảnh"
    if "giả trân" in low or "bóng bẩy" in low:
        return "Giả trân · Nhựa"
    if "3 ảnh" in low or "ba ảnh" in low:
        return "3 Ảnh Chụp Vội"
    if "video sản phẩm" in low and "phía trên" in low:
        return "Video Sản Phẩm"
    if "overpowers" in low and "thành" in low:
        return "Overpowers Agency"
    if "phòng ban media" in low:
        return "Phòng ban Media · Overpowers · Agency"
    if "xưởng media" in low and ("3 bước" in low or "ba bước" in low):
        return "3 Bước · Xưởng Media"
    if "xưởng media" in low:
        return "Hệ thống · Xưởng Media"
    if "hãy bình luận" in low or "chữ prompt" in low or "gửi tặng" in low:
        return "Bình luận Prompt"
    if "bộ câu prompt" in low:
        return "Bộ Câu Prompt"
    if "khuyết điểm" in low:
        return "Chút khuyết điểm thật"
    stop = DANGLING_TAIL | {"rất", "nhiều", "bọn", "mình", "vừa", "làm", "nếu", "hãy", "đây", "thì", "như", "sau", "tất", "nhiên"}
    content = [re.sub(r"[.,;:!?]+$", "", t) for t in _nfc(text).split() if _clean_tok(t) not in stop]
    return " ".join(content[:3]) if content else ""


def transcribe_vi(video_path: Path, work_dir: Path, initial_prompt: str = DEFAULT_GLOSSARY) -> list[dict[str, Any]]:
    import numpy as np
    import faster_whisper

    work_dir.mkdir(parents=True, exist_ok=True)
    wav_16k = work_dir / "whisper_16k_mono.wav"
    proc = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(video_path), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav_16k)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, check=False,
    )
    if proc.returncode != 0 or not wav_16k.is_file():
        raise RuntimeError(f"Audio extract failed: {proc.stderr.strip()}")

    with wave.open(str(wav_16k), "rb") as wf:
        pcm = wf.readframes(wf.getnframes())
    audio_np = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0

    model = None
    for m_name in ("large-v3-turbo", "small", "base"):
        for local_only in (True, False):
            try:
                model = faster_whisper.WhisperModel(m_name, device="cpu", compute_type="int8", local_files_only=local_only)
                break
            except Exception as exc:
                sys.stderr.write(f"[transcribe_and_beat] skip {m_name} (local={local_only}): {exc}\n")
        if model is not None:
            break
    if model is None:
        raise RuntimeError("No faster-whisper model available")

    segs, _ = model.transcribe(
        audio_np,
        language="vi",
        word_timestamps=True,
        vad_filter=False,
        condition_on_previous_text=True,
        initial_prompt=initial_prompt or None,
    )
    triples: list[list[Any]] = []
    for seg in segs:
        for w in (getattr(seg, "words", None) or []):
            tok = _nfc(getattr(w, "word", "")).strip()
            if tok:
                s0 = round(max(0.0, float(getattr(w, "start", 0.0))), 3)
                s1 = round(max(s0 + 0.04, float(getattr(w, "end", s0 + 0.15))), 3)
                triples.append([tok, s0, s1])
    if not triples:
        raise RuntimeError("Empty transcript — refusing to fabricate placeholders")

    fixed, _ = asr_fixes.apply_asr_fixes(triples)
    return [{"word": _nfc(str(t[0])), "start": round(float(t[1]), 3), "end": round(float(t[2]), 3)} for t in fixed]


def _find_keyword_start_ms(words: list[dict[str, Any]], headline_text: str, beat_start_s: float) -> tuple[int, int]:
    """Find exact Whisper word-level start_ms matching the headline keyword (e.g. 'giả trân' inside beat B05)."""
    b_start_ms = int(round(beat_start_s * 1000.0))
    if not words or not headline_text:
        return b_start_ms, 0
    hl_primary = headline_text.split("·")[0].strip()
    hl_toks = [_clean_tok(t) for t in hl_primary.split() if _clean_tok(t)]
    if not hl_toks:
        return b_start_ms, 0
    # Match full multi-word headline first, then first content word
    for idx in range(len(words)):
        if idx + len(hl_toks) <= len(words):
            if all(_clean_tok(words[idx + k]["word"]) == hl_toks[k] for k in range(len(hl_toks))):
                kw_ms = int(round(float(words[idx]["start"]) * 1000.0))
                return kw_ms, max(0, kw_ms - b_start_ms)
    for idx, w in enumerate(words):
        if _clean_tok(w["word"]) == hl_toks[0]:
            kw_ms = int(round(float(w["start"]) * 1000.0))
            return kw_ms, max(0, kw_ms - b_start_ms)
    return b_start_ms, 0


def build_beats(words: list[dict[str, Any]], allow_behind_matte: bool = False, style: str = "editorial_pinterest") -> list[dict[str, Any]]:
    """Clause-first non-metronomic segmentation with exact keyword_start_ms, zero dangling words, zero subtitle gaps."""
    raw_chunks: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []

    for i, w in enumerate(words):
        last_dangling = bool(cur) and (_clean_tok(cur[-1]["word"]) in DANGLING_TAIL)
        cur_dur = (cur[-1]["end"] - cur[0]["start"]) if cur else 0.0
        # Allow hard transition split (e.g. "Tại phòng ban") even after short 0.45s clause like "nhựa không thật"
        if cur and _starts_transition(words, i) and cur_dur >= 0.45 and not last_dangling:
            raw_chunks.append(cur)
            cur = []
        elif cur and (w["start"] - cur[-1]["end"]) >= 0.14 and cur_dur >= 1.5 and not last_dangling:
            raw_chunks.append(cur)
            cur = []

        cur.append(w)
        dur = cur[-1]["end"] - cur[0]["start"]
        now_dangling = _clean_tok(w["word"]) in DANGLING_TAIL

        if dur >= 1.2 and w["word"].endswith((".", "?", "!")) and not now_dangling:
            raw_chunks.append(cur)
            cur = []
        elif dur >= 4.4 and not now_dangling:
            raw_chunks.append(cur)
            cur = []

    if cur:
        if raw_chunks and (cur[-1]["end"] - cur[0]["start"]) < 0.9:
            raw_chunks[-1].extend(cur)
        else:
            raw_chunks.append(cur)

    # Merge tiny mid-clause fragment ("nhựa không thật" < 1.0s) into previous TENSION beat so sentence stays whole!
    merged_chunks: list[list[dict[str, Any]]] = []
    for ch in raw_chunks:
        ch_dur = ch[-1]["end"] - ch[0]["start"]
        if merged_chunks and ch_dur < 1.15 and not _starts_transition(ch, 0):
            merged_chunks[-1].extend(ch)
        else:
            merged_chunks.append(ch)
    raw_chunks = merged_chunks

    allowed = STYLE_LAYOUT_PACKS.get(style, STYLE_LAYOUT_PACKS["editorial_pinterest"])
    beats: list[dict[str, Any]] = []
    polarity_used = False
    prev_anim = ""
    fallback_cycle = (
        "blur_in_glow",
        "vector_bbox_masked_rise",
        "brush_highlight_3font",
        "smoky_halo_ink_sweep",
        "vertical_kinetic_stack",
        "clip_path_mask_reveal",
    )

    for idx, chunk in enumerate(raw_chunks, 1):
        st = chunk[0]["start"]
        en = chunk[-1]["end"]
        if idx < len(raw_chunks):
            nxt_st = raw_chunks[idx][0]["start"]
            if 0.0 < (nxt_st - en) <= 0.35:
                en = nxt_st
        subtitle_text = " ".join(w["word"] for w in chunk)
        low_sub = _nfc(subtitle_text).lower()
        step_m = STEP_START_RE.match(subtitle_text.strip())
        list_num: int | None = int(step_m.group(1)) if step_m else None

        if idx <= 2 and st < 4.5:
            role = "HOOK"
        elif CTA_RE.search(subtitle_text):
            role = "CTA"
        elif list_num is not None:
            role = "PROOF"
        elif TENSION_RE.search(subtitle_text):
            role = "TENSION"
        elif BRAND_RE.search(subtitle_text) and idx <= 6:
            role = "BUILDUP"
        elif re.search(r"(nếu\s+các\s+bạn|tất\s+nhiên\s+là|hệ\s+thống|xưởng\s+media)", subtitle_text, re.I):
            role = "PAYOFF"
        else:
            role = "PROOF"

        is_system_odometer = ("xưởng media" in low_sub and ("3 bước" in low_sub or "ba bước" in low_sub))
        is_agency_bbox = ("phòng ban media" in low_sub and idx >= 5)

        is_prompt_offer = ("bộ câu prompt" in low_sub)
        is_breathing = (
            list_num is None
            and not is_system_odometer
            and not is_agency_bbox
            and not is_prompt_offer
            and role not in ("HOOK", "CTA", "TENSION")
            and not POINTING_RE.search(subtitle_text)
            and (idx in (4, 8, 11) or (idx > 14 and idx % 3 == 1))
        )

        if is_breathing:
            headline_text = ""
            anim_style = "clean_minimal_caption"
            layout = "L7_CLEAN_SUBTITLE" if style == "editorial_pinterest" else "L2_SCREEN_STRIP_CENTER"
        elif list_num is not None:
            headline_text = _extract_headline(subtitle_text, step_num=list_num, role=role)
            # Rotate diverse editorial styles across Steps 1, 2, 3: #6 Tactile Paper -> #9 Crimson Brush 3-Font -> #12 Smoky Halo Ink-Glow
            anim_style = (
                "tactile_paper_card_slide" if list_num == 1
                else ("brush_highlight_3font" if list_num == 2 else "smoky_halo_ink_sweep")
            )
            layout = "L6_LIST_123" if style == "editorial_pinterest" else "L3_STEP_HEADER"
        elif role == "TENSION" and not polarity_used:
            polarity_used = True
            headline_text = _extract_headline(subtitle_text, step_num=None, role=role)
            anim_style = "polarity_rapid_font_swap"
            layout = "L4_RAPID_FONT_SWAP" if style == "editorial_pinterest" else "L4_WORD_STAGGER_GLOW"
        elif is_agency_bbox:
            headline_text = _extract_headline(subtitle_text, step_num=None, role=role)
            anim_style = "vector_bbox_masked_rise"
            layout = "L5_CHAR_WIPE_BRAND" if style == "editorial_pinterest" else "L2_SCREEN_STRIP_CENTER"
        elif is_system_odometer:
            headline_text = _extract_headline(subtitle_text, step_num=None, role=role)
            anim_style = "before_after_odometer"
            layout = "L3_MULTI_SIZE_OVERLAY" if style == "editorial_pinterest" else "L4_WORD_STAGGER_GLOW"
        elif POINTING_RE.search(subtitle_text):
            headline_text = _extract_headline(subtitle_text, step_num=None, role=role)
            anim_style = "vertical_kinetic_stack" if idx == 1 else "multi_size_editorial_stack"
            layout = "L2_STACKED_SPLIT_CREATOR" if (style == "editorial_pinterest" and idx == 1) else "L8_ASSET_SLOT"
        elif BRAND_RE.search(subtitle_text):
            headline_text = _extract_headline(subtitle_text, step_num=None, role=role)
            anim_style = "clip_path_mask_reveal"
            layout = "L5_CHAR_WIPE_BRAND" if style == "editorial_pinterest" else "L2_SCREEN_STRIP_CENTER"
        elif role == "CTA":
            headline_text = _extract_headline(subtitle_text, step_num=None, role=role)
            # If two consecutive CTA beats appear (B13 & B14), lead with blur_in_glow then finish with handwritten_script_glow!
            is_last_beat = (idx == len(raw_chunks))
            anim_style = "handwritten_script_glow" if is_last_beat else "blur_in_glow"
            layout = "L1_POLARITY_PAPER_HOOK" if style == "editorial_pinterest" else "L7_SCRIPT_CTA_GLOW"
        else:
            headline_text = _extract_headline(subtitle_text, step_num=None, role=role)
            anim_style = fallback_cycle[(idx - 1) % len(fallback_cycle)]
            layout = "L3_MULTI_SIZE_OVERLAY" if style == "editorial_pinterest" else "L4_WORD_STAGGER_GLOW"

        # Strict anti-repetition guard: never allow two consecutive beats to share the same non-breathing anim style
        if anim_style != "clean_minimal_caption" and anim_style == prev_anim:
            anim_style = next((c for c in fallback_cycle if c != prev_anim), "blur_in_glow")
        prev_anim = anim_style

        assert layout in allowed, f"Layout {layout!r} not in {style} pack"
        assert anim_style in BIBLE_ANIM_STYLES, f"Unknown anim style {anim_style!r}"

        kw_abs_ms, kw_rel_ms = _find_keyword_start_ms(chunk, headline_text, st)

        sub_pills: list[dict[str, Any]] = []
        if (en - st) >= 3.5 and list_num == 1 and ("kết cấu" in low_sub and "logo" in low_sub):
            sub_pills = [
                {"text": "✓ Kết cấu gốc", "rel_ms": 1600},
                {"text": "✓ Giữ nguyên Logo", "rel_ms": 2150},
            ]

        beats.append({
            "beat_id": f"B{idx:02d}",
            "start_s": round(st, 3),
            "end_s": round(en, 3),
            "duration_s": round(en - st, 3),
            "start_ms": int(round(st * 1000.0)),
            "end_ms": int(round(en * 1000.0)),
            "duration_ms": int(round((en - st) * 1000.0)),
            "keyword_start_ms": kw_abs_ms,
            "keyword_rel_ms": kw_rel_ms,
            "arc_role": role,
            "layout": layout,
            "list_index": list_num,
            "headline_text": headline_text,
            "subtitle_text": subtitle_text,
            "text_anim_style": anim_style,
            "sub_pills": sub_pills,
            "text": subtitle_text,
            "words": chunk,
        })

    # Keep >= 20% breathing beats without overwriting key showcase styles (#9..#12, steps, Hook, Polarity, CTA)
    protected_anims = {"polarity_rapid_font_swap", "vector_bbox_masked_rise", "before_after_odometer", "brush_highlight_3font", "smoky_halo_ink_sweep"}
    min_breath = max(1, int(len(beats) * 0.21))
    cur_breath = sum(1 for b in beats if not b["headline_text"])
    if cur_breath < min_breath:
        for b in reversed(beats):
            if cur_breath >= min_breath:
                break
            if b["headline_text"] and b["list_index"] is None and b["arc_role"] not in ("HOOK", "CTA") and b["text_anim_style"] not in protected_anims:
                b["headline_text"] = ""
                b["text_anim_style"] = "clean_minimal_caption"
                b["layout"] = "L7_CLEAN_SUBTITLE" if style == "editorial_pinterest" else "L2_SCREEN_STRIP_CENTER"
                cur_breath += 1
    return beats


def render_beat_plan_md(beats: list[dict[str, Any]]) -> str:
    lines = [
        "# Beat Plan (Approve-First — bám 1:1 Typography & Layout Bible)",
        "",
        "| Beat | Mốc (ms) | `headline_text` | `text_anim_style` | `subtitle_text` |",
        "|---|---|---|---|---|",
    ]
    for b in beats:
        s_ms = b.get("start_ms", int(round(b["start_s"] * 1000)))
        e_ms = b.get("end_ms", int(round(b["end_s"] * 1000)))
        hl = b.get("headline_text") or "*(nhịp thở)*"
        sub = b.get("subtitle_text") or b.get("text") or ""
        anim = b.get("text_anim_style") or "clean_minimal_caption"
        lines.append(f"| `{b['beat_id']}` | `{s_ms}–{e_ms}ms` | **{hl}** | `{anim}` | {sub} |")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Transcribe Vietnamese speech and emit beats.json + beat_plan.md aligned to Bible.")
    ap.add_argument("--input", required=True, help="Input video path")
    ap.add_argument("--work-dir", required=True, help="Output working directory")
    ap.add_argument("--style", default="editorial_pinterest", help="Target Style Pack (default: editorial_pinterest)")
    ap.add_argument("--initial-prompt", default=DEFAULT_GLOSSARY, help="Proper-noun glossary prompt for Whisper")
    ap.add_argument("--allow-behind-matte", action="store_true", help="Enable behind-subject matte layouts")
    args = ap.parse_args()

    wd = Path(args.work_dir)
    words = transcribe_vi(Path(args.input), wd, initial_prompt=args.initial_prompt)
    beats = build_beats(words, allow_behind_matte=args.allow_behind_matte, style=args.style)
    (wd / "beats.json").write_text(json.dumps({"words": words, "beats": beats}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (wd / "beat_plan.md").write_text(render_beat_plan_md(beats), encoding="utf-8")
    print(f"Wrote {len(beats)} beats ({len(words)} words) to {wd / 'beat_plan.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
