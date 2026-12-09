#!/usr/bin/env python3
"""Dynamic & Portable Cinema Podcast Coral Engine (v13.2.0 — A24/DaVinci Dark Storytelling).

Implements Transcript-First Component Routing for `--style cinema_podcast_coral`:
- Zero hardcoded demo text: all dual-font thesis titles, behind-head coral Serif keywords,
  1-3 word micro-captions, coral statement plates, and 0.80s rapid B-roll montage cues are
  dynamically derived from `beats.json` / transcript.
- Native inline `<svg>` `<linearGradient>` + `<feGaussianBlur>` behind-head Playfair Display
  Bold Italic depth typography with automatic `rvm-matte` detection & graceful fallback to
  `cp_upper_clear_dual_font` when `rvm-matte` or GPU is unavailable.
- Anti-dead-black rule: converts dramatic pause into `cp_tension_breath_card` (warm charcoal
  `#0E0B0B` + subtle film grain + anchor word) followed by Optical Rack-Focus (`gblur 12->0`,
  300ms) into Tight Emotional Close-Up (`1.24x`).
- Supports both `--mode fast-mp4` (60fps bt709/tv MP4) and 7-track FilmCraft `.fcproj` with
  HyperFrames v0.10.15 ProRes 4444 + automatic Playwright v12.5 fallback.
"""
from __future__ import annotations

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
DEFAULT_PRESET_PATH = SKILL_ROOT / "styles" / "cinema_podcast_coral" / "preset.json"
CHROME_BIN = "/usr/bin/google-chrome"

if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from adapters.filmcraft_adapter import _probe_dur, _sanitize_non_overlapping, build_fcproj  # noqa: E402
from adapters.hyperframes_adapter import build_hyperframes_composition, detect_hyperframes_cli  # noqa: E402

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm"}
PIVOT_RE = re.compile(r"(nhưng|tuy\s+nhiên|vấn\s+đề|giả\s+trân|sai\s+lầm|thật\s+ra|quan\s+trọng|cốt\s+lõi|bí\s+mật|thực\s+tế)", re.I)
MONTAGE_RE = re.compile(r"(bước|ăn|chạy|làm|chụp|tạo|dựng|quay|viết|học|ngủ|dậy|sản\s+xuất|quy\s+trình|3\s+bước|ba\s+bước)", re.I)

HYPERFRAMES_COMPONENTS: frozenset[str] = frozenset({
    "cp_dual_font_thesis",
    "cp_depth_serif_stack",
    "cp_coral_statement_plate",
    "cp_tension_breath_card",
    "cp_coral_whip_wipe",
})


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").strip()


def _esc(text: str) -> str:
    return html_lib.escape(_nfc(text), quote=True)


def load_cinema_podcast_preset(preset_path: Path | None = None) -> dict[str, Any]:
    p = preset_path or DEFAULT_PRESET_PATH
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    raise FileNotFoundError(f"Missing cinema_podcast_coral preset: {p}")


def detect_rvm_matte(*, force_no_matte: bool = False) -> tuple[str | None, str]:
    if force_no_matte or os.environ.get("CINEMA_PODCAST_DISABLE_RVM_MATTE", "").strip() in ("1", "true", "yes"):
        return None, "disabled by flag/env (graceful upper_clear_dual_font fallback)"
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
    hr = preset.get("headroom", {})
    clearance = int(hr.get("min_clearance_above_crown_px", 16))
    default_crown = int(hr.get("default_crown_y_1080", 809))
    micro_y = int(hr.get("micro_caption_y_px", 1340))
    crown_y = default_crown
    if isinstance(probe, dict):
        fb = probe.get("face_box")
        src_h = int(probe.get("height") or 0)
        if isinstance(fb, dict) and src_h > 0:
            raw_cy = fb.get("crown_y", fb.get("y"))
            if raw_cy is not None:
                crown_y = int(round(float(raw_cy) * (1920.0 / float(src_h))))
            raw_fy = fb.get("y")
            raw_fh = fb.get("h")
            if raw_fy is not None and raw_fh is not None:
                chin_y = int(round((float(raw_fy) + float(raw_fh)) * (1920.0 / float(src_h))))
                micro_y = max(1240, min(1440, chin_y + 42))
    return {
        "crown_y": crown_y,
        "upper_clear_max_y": max(380, min(720, crown_y - clearance)),
        "micro_caption_y": micro_y,
        "clearance_px": clearance,
    }


def _split_dual_font(beat: dict[str, Any]) -> tuple[str, str, str]:
    """Split a beat into (small_white_lead, big_coral_serif, lower_counterpoint)."""
    hl = _nfc(str(beat.get("headline_text") or ""))
    txt = _nfc(str(beat.get("subtitle_text") or beat.get("text") or ""))
    src = hl or txt
    toks = [w.strip(",.;!?\"'") for w in re.split(r"[\s·|]+", src) if w.strip(",.;!?\"'")]
    if len(toks) >= 4:
        lead = " ".join(toks[:2])
        hero = " ".join(toks[2:5])
    elif len(toks) == 3:
        lead = toks[0]
        hero = " ".join(toks[1:3])
    elif len(toks) == 2:
        lead = toks[0]
        hero = toks[1]
    elif len(toks) == 1:
        lead = ""
        hero = toks[0]
    else:
        lead, hero = "Điểm cốt lõi", "Tập trung"

    # Extract subtle lower counterpoint from trailing words of spoken sentence
    stoks = [w.strip(",.;!?\"'") for w in txt.split() if w.strip(",.;!?\"'")]
    counter = " ".join(stoks[-2:]) if len(stoks) >= 5 else ""
    return lead, hero, counter


def _chunk_micro_captions(beat: dict[str, Any], max_words: int = 3) -> list[dict[str, Any]]:
    """Chunk spoken text into rhythmic 1-3 word minimal micro-captions across the beat duration."""
    txt = _nfc(str(beat.get("subtitle_text") or beat.get("text") or ""))
    dur_ms = max(400, int(round((float(beat.get("end_s", 2.0)) - float(beat.get("start_s", 0.0))) * 1000)))
    words_meta = beat.get("words")
    if isinstance(words_meta, list) and words_meta:
        b_st = float(beat.get("start_s", 0.0))
        chunks: list[dict[str, Any]] = []
        i = 0
        while i < len(words_meta):
            take = min(max_words, len(words_meta) - i)
            sub = words_meta[i : i + take]
            label = " ".join(_nfc(str(w.get("word") or "")) for w in sub).strip()
            s_ms = max(0, int(round((float(sub[0].get("start", b_st)) - b_st) * 1000)))
            e_ms = min(dur_ms, max(s_ms + 220, int(round((float(sub[-1].get("end", b_st + 0.3)) - b_st) * 1000))))
            if label:
                chunks.append({"text": label, "start_ms": s_ms, "end_ms": e_ms})
            i += take
        if chunks:
            return chunks

    toks = [w for w in txt.split() if w]
    if not toks:
        return []
    groups = [" ".join(toks[i : i + max_words]) for i in range(0, len(toks), max_words)]
    step = max(220, dur_ms // max(1, len(groups)))
    return [
        {"text": g, "start_ms": idx * step, "end_ms": min(dur_ms, (idx + 1) * step)}
        for idx, g in enumerate(groups)
    ]


def discover_broll_clips(
    assets_dir: Path | None,
    broll_placements: list[dict[str, Any]] | None,
    *,
    needed: int = 4,
) -> list[Path]:
    """Gather up to `needed` non-duplicate video clips from `--assets` or `broll_placements`."""
    found: list[Path] = []
    seen: set[str] = set()

    def _add(p: Path) -> None:
        rp = str(p.resolve())
        if p.is_file() and p.suffix.lower() in VIDEO_EXTS and rp not in seen:
            seen.add(rp)
            found.append(p.resolve())

    if assets_dir and assets_dir.is_dir():
        for p in sorted(assets_dir.rglob("*")):
            _add(p)
            if len(found) >= needed:
                return found

    for pl in (broll_placements or []):
        cp = pl.get("clip_path")
        if cp:
            _add(Path(cp))
            if len(found) >= needed:
                return found
    return found


def plan_cinema_podcast_timeline(
    beats: list[dict[str, Any]],
    *,
    probe: dict[str, Any] | None = None,
    preset: dict[str, Any] | None = None,
    preview_sample: bool = False,
    depth_mode: str = "behind_head_matte",
    broll_clips: list[Path] | None = None,
) -> dict[str, Any]:
    """Transcript-First semantic planner for `cinema_podcast_coral`."""
    cfg = preset or load_cinema_podcast_preset()
    t_cfg = cfg["timing"]
    headroom = _compute_headroom_1080(probe, cfg)

    active_beats = [dict(b) for b in beats if not preview_sample or float(b.get("start_s", 0.0)) < 15.0]
    if not active_beats:
        return {
            "style_id": "cinema_podcast_coral",
            "version": cfg.get("version", "13.2.0"),
            "total_duration_s": 0.0,
            "headroom": headroom,
            "depth_mode": depth_mode,
            "depth_windows": [],
            "closeup_windows": [],
            "rack_focus_times": [],
            "broll_montage": [],
            "depth_serif_track": [],
            "front_typo_track": [],
            "plates_track": [],
            "semantic_audit": [],
        }

    total_dur = max(float(b.get("end_s", 0.0)) for b in active_beats)
    if preview_sample:
        total_dur = min(15.0, total_dur)

    # Pick semantic anchors dynamically from transcript
    n = len(active_beats)
    pivot_idx: int | None = None
    for i, b in enumerate(active_beats):
        if i == 0 or i == n - 1:
            continue
        role = str(b.get("emotion_role") or "").upper()
        txt = f"{b.get('headline_text', '')} {b.get('subtitle_text', b.get('text', ''))}"
        if role == "TENSION" or PIVOT_RE.search(txt):
            pivot_idx = i
            break
    if pivot_idx is None and n >= 4:
        pivot_idx = max(1, n // 3)

    montage_idx: int | None = None
    for i, b in enumerate(active_beats):
        if i in (0, n - 1, pivot_idx):
            continue
        dur_b = float(b.get("end_s", 0.0)) - float(b.get("start_s", 0.0))
        txt = f"{b.get('headline_text', '')} {b.get('subtitle_text', b.get('text', ''))}"
        if dur_b >= 2.2 and (b.get("list_index") is not None or MONTAGE_RE.search(txt)):
            montage_idx = i
            break
    if montage_idx is None and n >= 5:
        montage_idx = min(n - 2, (pivot_idx or 1) + 1)

    depth_idx: int | None = None
    for i in range(n - 2, 0, -1):
        if i not in (pivot_idx, montage_idx):
            depth_idx = i
            break

    depth_serif_track: list[dict[str, Any]] = []
    front_typo_track: list[dict[str, Any]] = []
    plates_track: list[dict[str, Any]] = []
    broll_montage: list[dict[str, Any]] = []
    depth_windows: list[dict[str, Any]] = []
    closeup_windows: list[tuple[float, float]] = []
    rack_focus_times: list[float] = []
    semantic_audit: list[dict[str, Any]] = []

    clips_avail = list(broll_clips or [])

    for i, b in enumerate(active_beats):
        bid = str(b.get("beat_id") or f"B{i+1:02d}")
        st = round(max(0.0, float(b.get("start_s", 0.0))), 3)
        en = round(min(total_dur, float(b.get("end_s", st + 2.0))), 3)
        dur = round(en - st, 3)
        if dur < 0.25:
            continue

        lead, hero, counter = _split_dual_font(b)
        micro_chunks = _chunk_micro_captions(b, max_words=int(cfg["typography"]["micro_caption_max_words"]))
        txt = _nfc(str(b.get("subtitle_text") or b.get("text") or ""))

        # 1. Opening HOOK -> Dual-Font Coral Thesis (cleanly above crown, NEVER over face!) + Tension Breath -> Rack-Focus
        if i == 0:
            front_typo_track.append({
                "id": f"{bid}_dual_font_hook",
                "beat_id": bid,
                "component": "cp_dual_font_thesis",
                "engine": "hyperframes",
                "start_s": st,
                "end_s": en,
                "duration_s": dur,
                "params": {"lead": lead, "hero": hero, "pos": "upper", "headroom": headroom},
            })
            if total_dur >= 6.0 and dur >= 1.8:
                tb_dur = float(t_cfg["tension_breath_s"])
                tb_st = round(max(st + 0.8, en - tb_dur), 3)
                tb_en = round(min(total_dur, tb_st + tb_dur), 3)
                plates_track.append({
                    "id": f"{bid}_tension_breath",
                    "beat_id": bid,
                    "component": "cp_tension_breath_card",
                    "engine": "hyperframes",
                    "start_s": tb_st,
                    "end_s": tb_en,
                    "duration_s": round(tb_en - tb_st, 3),
                    "params": {"anchor_word": hero.upper()},
                })
                rack_focus_times.append(tb_en)
            semantic_audit.append({"beat_id": bid, "start_s": st, "end_s": en, "component": "cp_dual_font_thesis", "spoken_text": txt})
            continue

        # 2. Pivot / Tension -> Full-Frame Coral Statement Plate + Coral Whip-Wipe + Rack-Focus
        if i == pivot_idx and dur >= 1.5:
            pl_dur = min(float(t_cfg["coral_plate_s"]), dur * 0.65)
            pl_st = st
            pl_en = round(min(en, pl_st + pl_dur), 3)
            plates_track.append({
                "id": f"{bid}_coral_plate",
                "beat_id": bid,
                "component": "cp_coral_statement_plate",
                "engine": "hyperframes",
                "start_s": pl_st,
                "end_s": pl_en,
                "duration_s": round(pl_en - pl_st, 3),
                "params": {"statement": (f"{lead} {hero}").strip()},
            })
            wipe_s = round(max(0.0, pl_st - 0.08), 3)
            plates_track.append({
                "id": f"{bid}_coral_wipe",
                "beat_id": bid,
                "component": "cp_coral_whip_wipe",
                "engine": "hyperframes",
                "start_s": wipe_s,
                "end_s": round(min(total_dur, wipe_s + 0.22), 3),
                "duration_s": 0.22,
                "params": {},
            })
            rack_focus_times.append(pl_en)
            if en - pl_en >= 0.45:
                rem_chunks = [c for c in micro_chunks if c["start_ms"] >= int((pl_en - st) * 1000)]
                front_typo_track.append({
                    "id": f"{bid}_micro_after_plate",
                    "beat_id": bid,
                    "component": "cp_micro_caption",
                    "engine": "playwright",
                    "start_s": pl_en,
                    "end_s": en,
                    "duration_s": round(en - pl_en, 3),
                    "params": {"chunks": rem_chunks or micro_chunks[-2:], "centered": False, "headroom": headroom},
                })
            semantic_audit.append({"beat_id": bid, "start_s": st, "end_s": en, "component": "cp_coral_statement_plate", "spoken_text": txt})
            continue

        # 3. Rapid Rhythmic B-Roll Montage (0.80s / clip) + Centered 1-2 Word Micro-Caption
        if i == montage_idx and clips_avail:
            clip_s = float(t_cfg["broll_montage_clip_s"])
            n_clips = min(int(t_cfg["broll_montage_count"]), len(clips_avail), max(2, int(dur / clip_s)))
            cur_t = st
            for ci in range(n_clips):
                c_en = round(min(en, cur_t + (clip_s if ci < n_clips - 1 else max(clip_s, en - cur_t))), 3)
                if c_en - cur_t >= 0.40:
                    broll_montage.append({
                        "id": f"{bid}_broll_{ci+1}",
                        "beat_id": bid,
                        "clip_path": str(clips_avail[ci]),
                        "start_s": round(cur_t, 3),
                        "end_s": c_en,
                        "duration_s": round(c_en - cur_t, 3),
                    })
                    cur_t = c_en
            rack_focus_times.append(round(cur_t, 3))
            front_typo_track.append({
                "id": f"{bid}_micro_broll",
                "beat_id": bid,
                "component": "cp_micro_caption",
                "engine": "playwright",
                "start_s": st,
                "end_s": en,
                "duration_s": dur,
                "params": {"chunks": micro_chunks, "centered": True, "headroom": headroom},
            })
            semantic_audit.append({"beat_id": bid, "start_s": st, "end_s": en, "component": "cp_rapid_broll_montage", "spoken_text": txt})
            continue

        # 4. High-Impact Behind-Head Depth Serif (with graceful upper_clear_dual_font fallback!)
        if i == depth_idx:
            if depth_mode == "behind_head_matte":
                depth_serif_track.append({
                    "id": f"{bid}_depth_serif_back",
                    "beat_id": bid,
                    "component": "cp_depth_serif_stack",
                    "engine": "hyperframes",
                    "start_s": st,
                    "end_s": en,
                    "duration_s": dur,
                    "params": {"lead": lead, "hero": hero, "counterpoint": counter, "headroom": headroom},
                })
                depth_windows.append({"beat_id": bid, "start_s": st, "end_s": en, "duration_s": dur})
                comp_used = "cp_depth_serif_stack"
            else:
                front_typo_track.append({
                    "id": f"{bid}_upper_clear_fallback",
                    "beat_id": bid,
                    "component": "cp_upper_clear_dual_font",
                    "engine": "playwright",
                    "start_s": st,
                    "end_s": en,
                    "duration_s": dur,
                    "params": {"lead": lead, "hero": hero, "counterpoint": counter, "headroom": headroom},
                })
                comp_used = "cp_upper_clear_dual_font"
            semantic_audit.append({"beat_id": bid, "start_s": st, "end_s": en, "component": comp_used, "spoken_text": txt})
            continue

        # 5. Closing Punchline / CTA -> Dual-Font Coral Thesis on torso safe zone
        if i == n - 1 and n >= 2:
            front_typo_track.append({
                "id": f"{bid}_dual_font_outro",
                "beat_id": bid,
                "component": "cp_dual_font_thesis",
                "engine": "hyperframes",
                "start_s": st,
                "end_s": en,
                "duration_s": dur,
                "params": {"lead": lead, "hero": hero, "pos": "torso", "headroom": headroom},
            })
            semantic_audit.append({"beat_id": bid, "start_s": st, "end_s": en, "component": "cp_dual_font_thesis", "spoken_text": txt})
            continue

        # 6. Storytelling Body Beat -> Alternate Medium vs Tight Emotional Close-Up + Minimal 1-3 word Micro-Caption
        if i % 2 == 1:
            closeup_windows.append((st, en))
        front_typo_track.append({
            "id": f"{bid}_micro_cap",
            "beat_id": bid,
            "component": "cp_micro_caption",
            "engine": "playwright",
            "start_s": st,
            "end_s": en,
            "duration_s": dur,
            "params": {"chunks": micro_chunks, "centered": False, "headroom": headroom},
        })
        semantic_audit.append({"beat_id": bid, "start_s": st, "end_s": en, "component": "cp_micro_caption", "spoken_text": txt})

    return {
        "style_id": "cinema_podcast_coral",
        "version": cfg.get("version", "13.2.0"),
        "total_duration_s": round(total_dur, 3),
        "headroom": headroom,
        "depth_mode": depth_mode,
        "depth_windows": depth_windows,
        "closeup_windows": closeup_windows,
        "rack_focus_times": sorted(set(round(x, 3) for x in rack_focus_times)),
        "broll_montage": broll_montage,
        "depth_serif_track": depth_serif_track,
        "front_typo_track": front_typo_track,
        "plates_track": plates_track,
        "semantic_audit": semantic_audit,
    }


def _font_face_css() -> str:
    rules = []
    for fname, fam, weight, style in (
        ("BeVietnamPro-Medium.ttf", "Be Vietnam Pro", 500, "normal"),
        ("BeVietnamPro-SemiBold.ttf", "Be Vietnam Pro", 600, "normal"),
        ("BeVietnamPro-Bold.ttf", "Be Vietnam Pro", 700, "normal"),
        ("PlayfairDisplay-Italic-Variable.ttf", "Playfair Display", 700, "italic"),
    ):
        fp = FONTS_DIR / fname
        if fp.is_file():
            rules.append(
                f"@font-face {{ font-family: '{fam}'; src: url('file://{fp.resolve()}'); "
                f"font-weight: {weight}; font-style: {style}; font-display: block; }}"
            )
    return "\n".join(rules)


def _base_html(title: str, extra_css: str, body_html: str, script_js: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><title>{_esc(title)}</title>
<style>
{_font_face_css()}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{
  width: 1080px; height: 1920px; overflow: hidden; background: transparent;
  font-family: 'Be Vietnam Pro', sans-serif; color: #FAFAFA;
  -webkit-font-smoothing: antialiased; text-rendering: geometricPrecision;
}}
{extra_css}
</style></head><body>
{body_html}
<script>
const __clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const __expoOut = t => t <= 0 ? 0 : (t >= 1 ? 1 : 1 - Math.pow(2, -10 * t));
const __expoInOut = t => t <= 0 ? 0 : (t >= 1 ? 1 : (t < 0.5 ? Math.pow(2, 16 * t - 8) / 2 : (2 - Math.pow(2, -16 * t + 8)) / 2));
{script_js}
</script></body></html>"""


def build_cinema_podcast_html(item: dict[str, Any], *, preset: dict[str, Any] | None = None) -> str:
    """Build parameterized deterministic HTML/CSS/WAAPI for any `cinema_podcast_coral` component."""
    comp = str(item["component"])
    dur_ms = max(220, int(round(float(item.get("duration_s", 2.0)) * 1000)))
    p = item.get("params") or {}
    hr = p.get("headroom") or {"crown_y": 809, "upper_clear_max_y": 720, "micro_caption_y": 1340}

    if comp in ("cp_dual_font_thesis", "cp_upper_clear_dual_font"):
        lead = _esc(p.get("lead") or "")
        hero = _esc(p.get("hero") or "Tập trung")
        counter = _esc(p.get("counterpoint") or "")
        pos = str(p.get("pos") or ("upper" if comp == "cp_upper_clear_dual_font" else "torso"))
        # Strictly face-safe placement: EITHER cleanly above crown_y - 16px OR cleanly below chin (micro_caption_y)!
        if pos == "upper" or comp == "cp_upper_clear_dual_font":
            top_y = max(180, int(hr.get("upper_clear_max_y", 720)) - 235)
        else:
            top_y = min(1480, max(1390, int(hr.get("micro_caption_y", 1340)) + 48))
        exit_s = max(450, dur_ms - 220)
        hero_sz = 124 if len(hero) <= 12 else (98 if len(hero) <= 18 else 80)
        css = f"""
        .wrap {{ position: absolute; left: 60px; right: 60px; top: {top_y}px; text-align: center; }}
        .lead {{ display: inline-block; font-size: 40px; font-weight: 700; color: #FAFAFA; letter-spacing: -0.01em;
          text-shadow: 0 4px 20px rgba(0,0,0,0.85); margin-bottom: -14px; position: relative; z-index: 3; }}
        .hero {{ font-family: 'Playfair Display', serif; font-style: italic; font-weight: 700; font-size: {hero_sz}px; line-height: 1.04;
          color: #E0634D; text-shadow: 0 10px 36px rgba(224,99,77,0.34), 0 6px 24px rgba(0,0,0,0.88); }}
        .ctr {{ position: absolute; left: 60px; right: 60px; top: 1380px; text-align: center;
          font-family: 'Playfair Display', serif; font-style: italic; font-weight: 700; font-size: 74px;
          color: rgba(212,118,97,0.72); text-shadow: 0 6px 24px rgba(0,0,0,0.82); opacity: 0; }}
        """
        ctr_html = f'<div class="ctr" id="ctr">{counter}</div>' if counter else ""
        body = f'<div class="wrap" id="w"><div class="lead" id="ld">{lead}</div><div class="hero" id="hr">{hero}</div></div>{ctr_html}'
        js = f"""
        (function(){{
          const w=document.getElementById('w'), ld=document.getElementById('ld'), hr=document.getElementById('hr'), ctr=document.getElementById('ctr');
          window.__setTimeMs = function(tMs){{
            if (tMs >= {exit_s}) {{
              const k = __expoOut(__clamp((tMs - {exit_s}) / 220, 0, 1));
              w.style.opacity = String((1 - k).toFixed(3));
              w.style.filter = `blur(${{(k * 8).toFixed(1)}}px)`;
              if (ctr) ctr.style.opacity = String(((1 - k) * 0.72).toFixed(3));
              return;
            }}
            const k1 = __expoOut(__clamp(tMs / 260, 0, 1));
            const k2 = __expoOut(__clamp((tMs - 80) / 300, 0, 1));
            w.style.opacity = '1'; w.style.filter = 'none';
            ld.style.opacity = String(k1); ld.style.transform = `translateY(${{Math.round((1 - k1) * 16)}}px)`;
            hr.style.opacity = String(k2); hr.style.transform = `translateY(${{Math.round((1 - k2) * 28)}}px) scale(${{(0.95 + 0.05 * k2).toFixed(4)}})`;
            hr.style.filter = `blur(${{((1 - k2) * 9).toFixed(1)}}px)`;
            if (ctr) {{
              const k3 = __expoOut(__clamp((tMs - 520) / 320, 0, 1));
              ctr.style.opacity = String((k3 * 0.72).toFixed(3));
              ctr.style.filter = `blur(${{((1 - k3) * 6).toFixed(1)}}px)`;
            }}
          }};
          window.__setTimeMs(0);
        }})();"""
        return _base_html(item["id"], css, body, js)

    if comp == "cp_depth_serif_stack":
        lead = _esc(p.get("lead") or "")
        hero = _esc(p.get("hero") or "Kỷ luật")
        counter = _esc(p.get("counterpoint") or "")
        crown_y = int(hr.get("crown_y", 809))
        # Position slightly overlapping crown/hair (~20-25% bottom of letters tucked behind RVM foreground matte!)
        svg_top = max(360, crown_y - 190)
        font_sz = 166 if len(hero) <= 10 else (130 if len(hero) <= 16 else 98)
        exit_s = max(500, dur_ms - 220)
        # Native inline SVG <linearGradient> + <feGaussianBlur> -> ZERO Chromium text-clip flicker!
        css = f"""
        .lead {{ position: absolute; left: 60px; right: 60px; top: {svg_top - 22}px; text-align: center;
          font-size: 42px; font-weight: 700; color: #FAFAFA; text-shadow: 0 4px 18px rgba(0,0,0,0.88); }}
        .depth-svg {{ position: absolute; left: 0; top: {svg_top}px; width: 1080px; height: 340px; overflow: visible; }}
        .ctr {{ position: absolute; left: 60px; right: 60px; top: 1340px; text-align: center;
          font-family: 'Playfair Display', serif; font-style: italic; font-weight: 700; font-size: 86px;
          color: rgba(212,118,97,0.72); text-shadow: 0 8px 26px rgba(0,0,0,0.85); opacity: 0; }}
        """
        ctr_html = f'<div class="ctr" id="ctr">{counter}</div>' if counter else ""
        body = f"""<div class="lead" id="ld">{lead}</div>
        <svg class="depth-svg" id="dsvg" viewBox="0 0 1080 340" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <linearGradient id="coralGrad" x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stop-color="#F27962"/>
              <stop offset="55%" stop-color="#E0634D"/>
              <stop offset="100%" stop-color="#9A3628"/>
            </linearGradient>
            <filter id="coralSoft" x="-10%" y="-10%" width="120%" height="120%">
              <feGaussianBlur stdDeviation="0.9"/>
            </filter>
          </defs>
          <text x="540" y="215" text-anchor="middle" font-family="Playfair Display, serif" font-style="italic" font-weight="700"
                font-size="{font_sz}" fill="url(#coralGrad)" filter="url(#coralSoft)">{hero}</text>
        </svg>{ctr_html}"""
        js = f"""
        (function(){{
          const ld=document.getElementById('ld'), s=document.getElementById('dsvg'), ctr=document.getElementById('ctr');
          window.__setTimeMs = function(tMs){{
            if (tMs >= {exit_s}) {{
              const k = __expoOut(__clamp((tMs - {exit_s}) / 220, 0, 1));
              ld.style.opacity = s.style.opacity = String((1 - k).toFixed(3));
              if (ctr) ctr.style.opacity = String(((1 - k) * 0.72).toFixed(3));
              return;
            }}
            const k1 = __expoOut(__clamp(tMs / 260, 0, 1));
            const k2 = __expoOut(__clamp((tMs - 70) / 320, 0, 1));
            ld.style.opacity = String(k1);
            s.style.opacity = String((k2 * 0.96).toFixed(3));
            s.style.transform = `translate3d(0, ${{Math.round((1 - k2) * 56)}}px, 0) scale(${{(0.94 + 0.06 * k2).toFixed(4)}})`;
            if (ctr) {{
              const k3 = __expoOut(__clamp((tMs - 580) / 340, 0, 1));
              ctr.style.opacity = String((k3 * 0.72).toFixed(3));
              ctr.style.filter = `blur(${{((1 - k3) * 7).toFixed(1)}}px)`;
            }}
          }};
          window.__setTimeMs(0);
        }})();"""
        return _base_html(item["id"], css, body, js)

    if comp == "cp_coral_statement_plate":
        stmt = _esc(p.get("statement") or "Điều quan trọng nhất")
        exit_s = max(450, dur_ms - 220)
        css = """
        .plate { position: absolute; inset: 0;
          background: linear-gradient(155deg, #F85A41 0%, #DA4939 54%, #B83324 100%);
          display: flex; align-items: center; justify-content: center; padding: 0 90px; }
        .stmt { text-align: center; font-size: 56px; font-weight: 700; color: #FAFAFA; line-height: 1.24;
          text-shadow: 0 8px 30px rgba(70,12,8,0.42); }
        """
        body = f'<div class="plate" id="pl"><div class="stmt" id="st">{stmt}</div></div>'
        js = f"""
        (function(){{
          const pl=document.getElementById('pl'), st=document.getElementById('st');
          window.__setTimeMs = function(tMs){{
            if (tMs >= {exit_s}) {{
              const k = __expoInOut(__clamp((tMs - {exit_s}) / 220, 0, 1));
              pl.style.clipPath = `inset(0 0 ${{(k * 100).toFixed(2)}}% 0)`;
              st.style.opacity = String((1 - k).toFixed(3));
              return;
            }}
            pl.style.clipPath = 'inset(0 0 0 0)';
            const pIn = __expoOut(__clamp(tMs / 320, 0, 1));
            st.style.opacity = String(pIn);
            st.style.filter = `blur(${{((1 - pIn) * 10).toFixed(1)}}px)`;
            st.style.letterSpacing = `${{(-0.02 + 0.04 * (tMs / Math.max(1, {dur_ms}))).toFixed(3)}}em`;
          }};
          window.__setTimeMs(0);
        }})();"""
        return _base_html(item["id"], css, body, js)

    if comp == "cp_tension_breath_card":
        # Warm charcoal textured breath card with subtle vignette + anchor word (ZERO dead black frame!)
        word = _esc(p.get("anchor_word") or "TẬP TRUNG")
        css = """
        .bg { position: absolute; inset: 0;
          background: radial-gradient(circle at 50% 48%, #221716 0%, #120D0D 52%, #0B0808 100%);
          display: flex; flex-direction: column; align-items: center; justify-content: center; }
        .line { width: 84px; height: 2px; background: #E0634D; margin-bottom: 24px; opacity: 0.85; }
        .wd { font-family: 'Playfair Display', serif; font-style: italic; font-weight: 700; font-size: 74px;
          color: #F2E9E4; letter-spacing: 0.06em; text-shadow: 0 0 32px rgba(224,99,77,0.38); }
        """
        body = f'<div class="bg" id="bg"><div class="line" id="ln"></div><div class="wd" id="wd">{word}</div></div>'
        js = f"""
        (function(){{
          const bg=document.getElementById('bg'), wd=document.getElementById('wd'), ln=document.getElementById('ln');
          window.__setTimeMs = function(tMs){{
            const kIn = __expoOut(__clamp(tMs / 200, 0, 1));
            const kOut = tMs > {dur_ms - 180} ? __expoOut(__clamp((tMs - ({dur_ms - 180})) / 180, 0, 1)) : 0;
            bg.style.opacity = String((1 - kOut).toFixed(3));
            wd.style.opacity = String((kIn * (1 - kOut)).toFixed(3));
            wd.style.filter = `blur(${{((1 - kIn) * 8).toFixed(1)}}px)`;
            wd.style.transform = `scale(${{(0.96 + 0.06 * (tMs / Math.max(1, {dur_ms}))).toFixed(4)}})`;
            ln.style.transform = `scaleX(${{kIn.toFixed(3)}})`;
          }};
          window.__setTimeMs(0);
        }})();"""
        return _base_html(item["id"], css, body, js)

    if comp == "cp_coral_whip_wipe":
        css = """
        .wipe { position: absolute; top: -220px; bottom: -220px; width: 460px; opacity: 0;
          background: linear-gradient(90deg, rgba(248,90,65,0) 0%, rgba(248,90,65,0.88) 48%, rgba(255,214,200,0.92) 54%, rgba(218,73,57,0) 100%);
          filter: blur(22px); }
        """
        body = '<div class="wipe" id="wp"></div>'
        js = """
        (function(){
          const wp=document.getElementById('wp');
          window.__setTimeMs = function(tMs){
            const k = __clamp(tMs / 210, 0, 1);
            wp.style.opacity = String((Math.sin(k * Math.PI) * 0.92).toFixed(3));
            wp.style.transform = `translateX(${Math.round(-520 + k * 2120)}px) rotate(12deg)`;
          };
          window.__setTimeMs(0);
        })();"""
        return _base_html(item["id"], css, body, js)

    # Default: cp_micro_caption (1-3 words ultra-clean white text, zero box!)
    chunks = p.get("chunks") or []
    centered = bool(p.get("centered", False))
    top_y = 920 if centered else int(hr.get("micro_caption_y", 1340))
    css = f"""
    .cap {{ position: absolute; left: 80px; right: 80px; top: {top_y}px; text-align: center;
      font-size: 44px; font-weight: 600; color: #FAFAFA; letter-spacing: -0.01em;
      text-shadow: 0 4px 20px rgba(0,0,0,0.92), 0 1px 4px rgba(0,0,0,0.95); opacity: 0; }}
    """
    body = '<div class="cap" id="cap"></div>'
    js = f"""
    (function(){{
      const cap = document.getElementById('cap');
      const CHUNKS = {json.dumps(chunks, ensure_ascii=False)};
      window.__setTimeMs = function(tMs){{
        let cur = null;
        for (let i = 0; i < CHUNKS.length; i++) {{
          if (tMs >= CHUNKS[i].start_ms && tMs <= CHUNKS[i].end_ms) {{ cur = CHUNKS[i]; break; }}
        }}
        if (!cur) {{ cap.style.opacity = '0'; return; }}
        cap.textContent = cur.text;
        const pIn = __expoOut(__clamp((tMs - cur.start_ms) / 140, 0, 1));
        cap.style.opacity = String(pIn.toFixed(3));
        cap.style.filter = `blur(${{((1 - pIn) * 4).toFixed(1)}}px)`;
        cap.style.transform = `translateY(${{Math.round((1 - pIn) * 10)}}px)`;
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
            ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(tmp / "f_%05d.png"), "-c:v", "qtrle", "-pix_fmt", "argb", str(out_mov)],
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


def prepare_depth_person_matte(
    input_video: Path,
    depth_window: dict[str, Any] | None,
    out_matte_mov: Path,
    *,
    preset: dict[str, Any],
    force_no_matte: bool = False,
) -> tuple[Path | None, dict[str, Any]]:
    """Extract foreground person matte via `rvm-matte` using exact unified warm grade, with graceful fallback."""
    if not depth_window:
        return None, {"depth_mode": "none", "rvm_fallback_triggered": False, "reason": "no depth window"}
    rvm_bin, status = detect_rvm_matte(force_no_matte=force_no_matte)
    if not rvm_bin:
        print(f"[cinema_podcast_engine] RVM_MATTE_FALLBACK -> upper_clear_dual_font | reason: {status}", file=sys.stderr)
        return None, {"depth_mode": "upper_clear_dual_font", "rvm_fallback_triggered": True, "reason": status}

    out_matte_mov.parent.mkdir(parents=True, exist_ok=True)
    grade = preset["aroll_grade"]["ffmpeg_filter"]
    st = float(depth_window["start_s"])
    dur = max(0.4, float(depth_window["duration_s"]))
    try:
        with tempfile.TemporaryDirectory() as td:
            graded_slice = Path(td) / "depth_graded.mp4"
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
            pr = subprocess.run([rvm_bin, str(graded_slice), str(out_matte_mov), "0.25"], capture_output=True, text=True, timeout=240, check=False)
            if pr.returncode != 0 or not out_matte_mov.is_file():
                raise RuntimeError((pr.stderr or pr.stdout).strip()[-240:] or f"exit={pr.returncode}")
        return out_matte_mov, {"depth_mode": "behind_head_matte", "rvm_fallback_triggered": False, "reason": status}
    except Exception as exc:
        reason = f"rvm-matte execution failed: {exc}"
        print(f"[cinema_podcast_engine] RVM_MATTE_FALLBACK -> upper_clear_dual_font | reason: {reason}", file=sys.stderr)
        return None, {"depth_mode": "upper_clear_dual_font", "rvm_fallback_triggered": True, "reason": reason}


def render_cinema_podcast_overlays(
    plan: dict[str, Any],
    *,
    overlay_dir: Path,
    preset: dict[str, Any],
    prefer_hyperframes: bool = True,
    force_hf_fallback: bool = False,
    fps: int = 30,
) -> dict[str, Any]:
    overlay_dir.mkdir(parents=True, exist_ok=True)
    hf_bin, hf_status = (None, "disabled by mode/flag") if (not prefer_hyperframes or force_hf_fallback) else detect_hyperframes_cli()
    fallback_triggered = prefer_hyperframes and hf_bin is None
    if fallback_triggered:
        print(f"[cinema_podcast_engine] HYPERFRAMES_FALLBACK -> playwright_v12.5 | reason: {hf_status}", file=sys.stderr)

    all_items = list(plan["depth_serif_track"]) + list(plan["front_typo_track"]) + list(plan["plates_track"])
    per_item_backend: dict[str, str] = {}
    fallback_items: list[str] = []
    for item in all_items:
        out_mov = overlay_dir / f"{item['id']}.mov"
        html_str = build_cinema_podcast_html(item, preset=preset)
        want_hf = item.get("engine") == "hyperframes" and prefer_hyperframes
        if want_hf and hf_bin:
            try:
                _render_html_hyperframes(item, html_str, out_mov, hf_bin, fps=fps)
                per_item_backend[item["id"]] = "hyperframes"
            except Exception as exc:
                fallback_triggered = True
                fallback_items.append(item["id"])
                print(f"[cinema_podcast_engine] HYPERFRAMES_FALLBACK ({item['id']}) -> playwright_v12.5 | reason: {exc}", file=sys.stderr)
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
        "style_id": "cinema_podcast_coral",
        "requested_backend": "hyperframes" if prefer_hyperframes else "playwright_v12.5",
        "hyperframes_bin": hf_bin,
        "hyperframes_status": hf_status,
        "fallback_triggered": fallback_triggered,
        "fallback_items": fallback_items,
        "per_item_backend": per_item_backend,
        "total_rendered": len(all_items),
    }


def build_cinema_podcast_ffmpeg_command(
    input_mp4: Path,
    out_mp4: Path,
    plan: dict[str, Any],
    *,
    preset: dict[str, Any],
    audio_mix_wav: Path | None = None,
    depth_matte_mov: Path | None = None,
    target_fps: int = 60,
    preview_sample: bool = False,
) -> list[str]:
    grade = preset["aroll_grade"]["ffmpeg_filter"]
    t_cfg = preset["timing"]
    dur_s = min(15.0, float(plan.get("total_duration_s") or 15.0)) if preview_sample else float(plan.get("total_duration_s") or 15.0)
    cu_scale = float(t_cfg["closeup_scale"])
    rf_s = float(t_cfg["rack_focus_s"])

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(input_mp4)]
    next_in = 1

    audio_map = "0:a:0?"
    if audio_mix_wav and audio_mix_wav.is_file():
        cmd.extend(["-i", str(audio_mix_wav)])
        audio_map = f"{next_in}:a:0"
        next_in += 1

    broll_inputs: list[tuple[int, float, float]] = []
    for br in plan["broll_montage"]:
        if Path(br["clip_path"]).is_file():
            cmd.extend(["-stream_loop", "-1", "-itsoffset", f"{float(br['start_s']):.3f}", "-i", str(br["clip_path"])])
            broll_inputs.append((next_in, float(br["start_s"]), float(br["end_s"])))
            next_in += 1

    depth_ov_inputs: list[tuple[int, float, float]] = []
    for it in plan["depth_serif_track"]:
        if it.get("mov_path") and Path(it["mov_path"]).is_file():
            cmd.extend(["-itsoffset", f"{float(it['start_s']):.3f}", "-i", str(it["mov_path"])])
            depth_ov_inputs.append((next_in, float(it["start_s"]), float(it["end_s"])))
            next_in += 1

    matte_i: int | None = None
    dwin = plan["depth_windows"][0] if plan.get("depth_windows") else None
    if depth_matte_mov and depth_matte_mov.is_file() and dwin and plan.get("depth_mode") == "behind_head_matte":
        cmd.extend(["-itsoffset", f"{float(dwin['start_s']):.3f}", "-i", str(depth_matte_mov)])
        matte_i = next_in; next_in += 1

    front_inputs: list[tuple[int, float, float]] = []
    for it in plan["front_typo_track"] + plan["plates_track"]:
        if it.get("mov_path") and Path(it["mov_path"]).is_file():
            cmd.extend(["-itsoffset", f"{float(it['start_s']):.3f}", "-i", str(it["mov_path"])])
            front_inputs.append((next_in, float(it["start_s"]), float(it["end_s"])))
            next_in += 1

    cmd.extend(["-t", f"{dur_s:.3f}"])

    # Medium (1.00x) <-> Close-Up (1.24x), hard-locked 1.000x during matte window!
    cu_cond = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in plan.get("closeup_windows", [])) or "0"
    lock_cond = f"between(t,{float(dwin['start_s']):.3f},{float(dwin['end_s']):.3f})" if (dwin and matte_i is not None) else "0"
    z_expr = f"if({lock_cond},1.00,if(gt({cu_cond},0),{cu_scale:.2f},1.00+0.025*clip(t/{max(1.0, dur_s):.2f},0,1)))"

    # Optical Rack-Focus Blur-Pull windows on A-roll re-entries (blurs blurred copy & fades alpha 1->0 over 0.30s!)
    rf_times = [t for t in plan.get("rack_focus_times", []) if 0.2 < t < dur_s - 0.2]
    fc = [
        f"[0:v]scale=1080:1920:flags=lanczos:force_original_aspect_ratio=increase,crop=1080:1920,fps={target_fps},{grade},"
        f"scale=w='trunc(1080*max(1.0,{z_expr})/2)*2':h='trunc(1920*max(1.0,{z_expr})/2)*2':eval=frame:flags=bilinear,"
        f"crop=1080:1920:'(iw-1080)/2':'(ih-1920)/2',format=rgba[v_base]",
    ]
    prev = "v_base"
    step = 0

    if rf_times:
        for r_idx, rt in enumerate(rf_times):
            nxt = f"v{step}"; step += 1
            fc.append(
                f"[{prev}]split=2[vs{r_idx}][vb{r_idx}];"
                f"[vb{r_idx}]gblur=sigma=12,format=rgba,fade=t=out:st={rt:.3f}:d={rf_s:.3f}:alpha=1[vblur{r_idx}];"
                f"[vs{r_idx}][vblur{r_idx}]overlay=0:0:enable='between(t,{rt:.3f},{rt+rf_s:.3f})'[{nxt}]"
            )
            prev = nxt

    for idx, (in_i, st, en) in enumerate(broll_inputs):
        nxt = f"v{step}"; step += 1
        fc.append(
            f"[{in_i}:v]scale=1080:1920:flags=lanczos:force_original_aspect_ratio=increase,crop=1080:1920,fps={target_fps},{grade},format=rgba[br{idx}];"
            f"[{prev}][br{idx}]overlay=0:0:shortest=0:eof_action=pass:enable='between(t,{st:.3f},{en:.3f})'[{nxt}]"
        )
        prev = nxt

    for idx, (in_i, st, en) in enumerate(depth_ov_inputs):
        nxt = f"v{step}"; step += 1
        fc.append(f"[{in_i}:v]fps={target_fps},format=rgba[dov{idx}];[{prev}][dov{idx}]overlay=0:0:eof_action=pass:enable='between(t,{st:.3f},{en:.3f})'[{nxt}]")
        prev = nxt

    if matte_i is not None and dwin is not None:
        nxt = f"v{step}"; step += 1
        fc.append(f"[{matte_i}:v]fps={target_fps},format=rgba[mfg];[{prev}][mfg]overlay=0:0:eof_action=pass:enable='between(t,{float(dwin['start_s']):.3f},{float(dwin['end_s']):.3f})'[{nxt}]")
        prev = nxt

    for idx, (in_i, st, en) in enumerate(front_inputs):
        nxt = f"v{step}"; step += 1
        fc.append(f"[{in_i}:v]fps={target_fps},format=rgba[fov{idx}];[{prev}][fov{idx}]overlay=0:0:eof_action=pass:enable='between(t,{st:.3f},{en:.3f})'[{nxt}]")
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


def build_cinema_podcast_craft_spec(
    *,
    name: str,
    input_video: Path,
    plan: dict[str, Any],
    audio_mix_wav: Path | None = None,
    depth_matte_mov: Path | None = None,
    fps: float = 60.0,
) -> dict[str, Any]:
    aroll_abs = str(input_video.expanduser().resolve())
    src_dur = _probe_dur(Path(aroll_abs))
    total_dur = round(min(max(0.5, src_dur - 0.05), float(plan.get("total_duration_s") or src_dur)), 3)

    def _pack(items: list[dict[str, Any]], key: str = "mov_path") -> list[dict[str, Any]]:
        raw = []
        for it in items:
            mp = it.get(key)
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
        {"type": "video", "name": "V1_Aroll_Reframe", "clips": [{"src": aroll_abs, "at": 0.0, "in": 0.0, "dur": total_dur, "name": "Aroll_Cinema_Podcast_Coral", "audio": False}]},
    ]
    c_br = _pack(plan["broll_montage"], key="clip_path")
    if c_br:
        tracks.append({"type": "video", "name": "V2_Rapid_BRoll_Montage", "clips": c_br})
    c_ds = _pack(plan["depth_serif_track"])
    if c_ds:
        tracks.append({"type": "video", "name": "V3_Depth_Serif_Back", "clips": c_ds})
    dwin = plan["depth_windows"][0] if plan.get("depth_windows") else None
    if depth_matte_mov and depth_matte_mov.is_file() and dwin and plan.get("depth_mode") == "behind_head_matte":
        md = _probe_dur(depth_matte_mov)
        st = round(float(dwin["start_s"]), 3)
        dur = round(max(0.2, min(total_dur - st - 0.03, md - 0.03)), 3)
        if dur >= 0.2:
            tracks.append({"type": "video", "name": "V4_Person_Matte_FG", "clips": [{"src": str(depth_matte_mov.resolve()), "at": st, "in": 0.0, "dur": dur, "name": "RVM_Person_Matte_FG", "audio": False}]})
    c_fr = _pack(plan["front_typo_track"])
    if c_fr:
        tracks.append({"type": "video", "name": "V5_Kinetic_Typo_Front", "clips": c_fr})
    c_pl = _pack(plan["plates_track"])
    if c_pl:
        tracks.append({"type": "video", "name": "V6_Plates_And_Transitions", "clips": c_pl})

    a_src = str(audio_mix_wav.resolve()) if (audio_mix_wav and audio_mix_wav.is_file()) else aroll_abs
    a_dur = round(min(total_dur, max(0.2, _probe_dur(Path(a_src)) - 0.04)), 3)
    tracks.append({"type": "audio", "name": "A1_Master_Audio", "clips": [{"src": a_src, "at": 0.0, "in": 0.0, "dur": a_dur, "name": "Master_Mix_14LUFS", "gain_db": 0.0}]})

    markers = [
        {"at": round(float(t["start_s"]), 3), "name": t["id"][:12], "comment": f"{t['component']} ({t['duration_s']}s)"}
        for t in plan["plates_track"]
        if float(t["start_s"]) < total_dur
    ]
    return {
        "name": name, "width": 1080, "height": 1920, "fps": float(fps), "sample_rate": 48000,
        "duration": total_dur, "tracks": tracks, "markers": markers,
        "notes": ["style=cinema_podcast_coral", f"depth_mode={plan.get('depth_mode', 'upper_clear_dual_font')}"],
    }


def run_cinema_podcast_pipeline(
    *,
    mode: str,
    input_mp4: Path,
    out_mp4: Path,
    beats: list[dict[str, Any]],
    broll_placements: list[dict[str, Any]] | None = None,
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
    preset = load_cinema_podcast_preset(preset_path)
    work_dir = out_mp4.parent
    work_dir.mkdir(parents=True, exist_ok=True)
    ov_dir = overlay_dir or (work_dir / "overlays_cinema_podcast")

    rvm_bin, rvm_status = detect_rvm_matte(force_no_matte=force_no_matte)
    initial_depth_mode = "behind_head_matte" if rvm_bin else "upper_clear_dual_font"
    if not rvm_bin and not dry_run:
        print(f"[cinema_podcast_engine] RVM_MATTE_FALLBACK -> upper_clear_dual_font | reason: {rvm_status}", file=sys.stderr)

    broll_clips = discover_broll_clips(assets_dir, broll_placements, needed=int(preset["timing"]["broll_montage_count"]))
    plan = plan_cinema_podcast_timeline(
        beats, probe=probe, preset=preset, preview_sample=preview_sample, depth_mode=initial_depth_mode, broll_clips=broll_clips,
    )
    prefer_hf = mode == "filmcraft+hyperframes"

    if dry_run:
        hf_bin, hf_status = detect_hyperframes_cli() if (prefer_hf and not force_hf_fallback) else (None, "not requested")
        tracks = ["V1_Aroll_Reframe"]
        if plan["broll_montage"]:
            tracks.append("V2_Rapid_BRoll_Montage")
        if plan["depth_serif_track"]:
            tracks.append("V3_Depth_Serif_Back")
        if plan["depth_windows"] and initial_depth_mode == "behind_head_matte":
            tracks.append("V4_Person_Matte_FG")
        if plan["front_typo_track"]:
            tracks.append("V5_Kinetic_Typo_Front")
        if plan["plates_track"]:
            tracks.append("V6_Plates_And_Transitions")
        tracks.append("A1_Master_Audio")
        return {
            "style": "cinema_podcast_coral",
            "mode": mode,
            "dry_run": True,
            "headroom": plan["headroom"],
            "depth_mode": initial_depth_mode,
            "rvm_matte_status": rvm_status,
            "rvm_fallback_triggered": initial_depth_mode != "behind_head_matte",
            "hyperframes_status": hf_status,
            "hyperframes_fallback_triggered": prefer_hf and (hf_bin is None),
            "tracks": tracks,
            "broll_montage_count": len(plan["broll_montage"]),
            "plates_count": len(plan["plates_track"]),
            "rack_focus_times": plan["rack_focus_times"],
            "semantic_audit": plan["semantic_audit"],
        }

    depth_matte_mov: Path | None = None
    matte_report: dict[str, Any] = {"depth_mode": initial_depth_mode, "rvm_fallback_triggered": initial_depth_mode != "behind_head_matte", "reason": rvm_status}
    if initial_depth_mode == "behind_head_matte" and plan.get("depth_windows"):
        depth_matte_mov, matte_report = prepare_depth_person_matte(
            input_mp4, plan["depth_windows"][0], work_dir / "depth_person_matte.mov", preset=preset, force_no_matte=force_no_matte,
        )
        if matte_report["depth_mode"] != "behind_head_matte":
            plan = plan_cinema_podcast_timeline(
                beats, probe=probe, preset=preset, preview_sample=preview_sample, depth_mode="upper_clear_dual_font", broll_clips=broll_clips,
            )

    render_report = render_cinema_podcast_overlays(
        plan, overlay_dir=ov_dir, preset=preset, prefer_hyperframes=prefer_hf, force_hf_fallback=force_hf_fallback, fps=30,
    )
    (work_dir / "cinema_podcast_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    (work_dir / "cinema_podcast_render_report.json").write_text(
        json.dumps({"render": render_report, "matte": matte_report}, ensure_ascii=False, indent=2), encoding="utf-8",
    )

    if mode == "fast-mp4":
        cmd = build_cinema_podcast_ffmpeg_command(
            input_mp4, out_mp4, plan, preset=preset, audio_mix_wav=audio_mix_wav,
            depth_matte_mov=depth_matte_mov, target_fps=fps, preview_sample=preview_sample,
        )
        pr = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, check=False)
        if pr.returncode != 0:
            raise RuntimeError(f"Cinema Podcast FFmpeg failed: {pr.stderr.strip()[-500:]}")
        return {
            "ok": True, "style": "cinema_podcast_coral", "mode": mode, "out_mp4": str(out_mp4),
            "depth_mode": plan["depth_mode"], "render_report": render_report, "matte_report": matte_report,
        }

    fc_p = fcproj_out or out_mp4.with_suffix(".fcproj")
    spec = build_cinema_podcast_craft_spec(
        name=fc_p.stem, input_video=input_mp4, plan=plan, audio_mix_wav=audio_mix_wav,
        depth_matte_mov=depth_matte_mov, fps=float(fps),
    )
    res = build_fcproj(spec=spec, spec_out=fc_p.with_suffix(".craft.json"), fcproj_out=fc_p, export_mp4=out_mp4 if fc_export_mp4 else None)
    res.update({
        "style": "cinema_podcast_coral", "mode": mode,
        "depth_mode": plan["depth_mode"], "render_report": render_report, "matte_report": matte_report,
    })
    return res
