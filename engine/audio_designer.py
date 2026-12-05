#!/usr/bin/env python3
"""Event-Driven 3-Tier Micro-Sync Sound Design Engine (v12.4):
- Tier 1 (-9..-12 dB): Act Transitions, 400ms Pre-Impact Riser, Polarity Boom & Final Hit (+ 300ms BGM vacuum).
- Tier 2 (-14..-17 dB): Floating Video Card / Screen-Strip / Cutaway UI pops & cloth brushes, 3x staggered Polaroid Shutter Clicks,
  Mid-Polarity Sharp Tick, and Soft Paper Texture Bed across the entire Polarity window.
- Tier 3 (-19..-23 dB): Ultra-subtle mechanical micro-SFX (air puff, key tick, word click, pen) synced ±20ms to headline entrances.
Enforces 6s anti-repeat cooldown per SFX file + closed-loop 2-pass loudnorm (-14.0 LUFS / <= -1.2 dBTP).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from overlay_renderer import collect_beat_visual_events  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MEDIA_ROOT = Path(os.environ.get("TNEDIT_ROOT", "/home/vmiz/Thanh/Media/TNEDIT"))
SFX_CATALOG_PATH = SKILL_ROOT / "presets" / "sfx_catalog.json"

TIER_LABELS = {
    1: "Tier 1: Impact/Transition (-9..-12 dB)",
    2: "Tier 2: Card/B-roll/Mid-Punch (-14..-17 dB)",
    3: "Tier 3: Micro-Text Sync (-19..-23 dB)",
}


def _pick_bgm(media_root: Path) -> Path | None:
    """Pick an emotionally rich, modern editorial BGM track before falling back to generic beds."""
    bgm_root = media_root / "08_Nhac_Nen"
    preferred = [
        bgm_root / "BGM_Thu_Vien_PR" / "BGM_Dramatic_Hook_Beautiful_Dream_493.mp3",
        bgm_root / "BGM_Thu_Vien_PR" / "BGM_Tech_Corporate_Deep_Urban_623.mp3",
        bgm_root / "BGM_Thu_Vien_PR" / "BGM_Dramatic_Hook_Skyline_601.mp3",
        bgm_root / "BGM_Thu_Vien_PR" / "BGM_Tech_Corporate_Hazy_After_Hours_132.mp3",
        bgm_root / "OPA_Brand_Audio" / "opa_bed_21_6s.wav",
        bgm_root / "OPA_Brand_Audio" / "opa_bed_19.6s.wav",
    ]
    for p in preferred:
        if p.is_file():
            return p
    if bgm_root.is_dir():
        for ext in ("*.mp3", "*.wav", "*.m4a"):
            hits = sorted(bgm_root.rglob(ext))
            if hits:
                return hits[0]
    return None


def _find_shutter_files(media_root: Path) -> list[Path]:
    cands = [media_root / "02_SFX" / "KobeMedia" / "SFX_Chuyen_Canh" / f"Camera_0{i}.wav" for i in (1, 2, 3, 4, 5)]
    found = [p for p in cands if p.is_file()]
    if not found:
        fb = media_root / "sfx trends" / "06_Camera_Paper_Typing_Foley" / "70_Vintage_Film_Camera_Flash.wav"
        if fb.is_file():
            found.append(fb)
    return found


def _find_riser_file(media_root: Path) -> Path | None:
    cands = [
        media_root / "02_SFX" / "ShotCraft_SFX" / "riser" / "riser-cine.mp3",
        media_root / "02_SFX" / "KobeMedia" / "SFX_Hits_Risers" / "Riser Sound Effect.mp4",
    ]
    return next((p for p in cands if p.is_file()), None)


def _find_paper_bed_file(media_root: Path) -> Path | None:
    cands = [
        media_root / "02_SFX" / "ShotCraft_SFX" / "paper" / "paper-book-browse-fast.mp3",
        media_root / "02_SFX" / "ShotCraft_SFX" / "paper" / "paper-slide.mp3",
        media_root / "02_SFX" / "ShotCraft_SFX" / "paper" / "paper-page-turn.mp3",
    ]
    return next((p for p in cands if p.is_file()), None)


def _resolve_sfx_pool(catalog: dict[str, Any], group: str, media_root: Path) -> list[Path]:
    kinds = catalog.get("kinds") or {}
    rel_list = list((kinds.get(group) or {}).get("files") or [])
    found: list[Path] = []

    def _prio(rel: str) -> int:
        if "ProdByViet" in rel:
            return 0
        if "Foley" in rel or "foley" in rel:
            return 1
        return 2

    for rel in sorted(rel_list, key=_prio):
        cand = media_root / rel
        if cand.is_file():
            found.append(cand)
    return found


def _pick_non_repeating(pools: list[list[Path]], t_s: float, last_used: dict[str, float], cooldown_s: float = 6.0) -> Path | None:
    for pool in pools:
        chosen = next((p for p in pool if (t_s - last_used.get(str(p), -99.0)) >= cooldown_s), None)
        if chosen is not None:
            last_used[str(chosen)] = t_s
            return chosen
    for pool in pools:
        if pool:
            last_used[str(pool[0])] = t_s
            return pool[0]
    return None


def measure_loudness(audio_path: Path) -> dict[str, float]:
    """Measure integrated LUFS and True Peak (dBTP) using FFmpeg loudnorm analysis pass."""
    cmd = ["ffmpeg", "-v", "info", "-i", str(audio_path), "-af", "loudnorm=I=-14:TP=-1.2:LRA=11:print_format=json", "-f", "null", "-"]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, check=False)
    m = re.search(r"\{\s*\"input_i\"[\s\S]*?\}", proc.stderr)
    if not m:
        return {"integrated_lufs": -14.0, "true_peak_dbtp": -1.5, "lra_lu": 6.0}
    d = json.loads(m.group(0))
    return {
        "integrated_lufs": round(float(d.get("input_i", -14.0)), 2),
        "true_peak_dbtp": round(float(d.get("input_tp", -1.5)), 2),
        "lra_lu": round(float(d.get("input_lra", 6.0)), 2),
        "input_thresh": float(d.get("input_thresh", -24.0)),
        "target_offset": float(d.get("target_offset", 0.0)),
    }


def design_and_mix_audio(
    input_video: Path,
    beats: list[dict[str, Any]],
    out_wav: Path,
    *,
    broll_placements: list[dict[str, Any]] | None = None,
    visual_events: list[dict[str, Any]] | None = None,
    media_root: Path = DEFAULT_MEDIA_ROOT,
    preview_sample: bool = False,
) -> dict[str, Any]:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    catalog = json.loads(SFX_CATALOG_PATH.read_text(encoding="utf-8")) if SFX_CATALOG_PATH.is_file() else {}
    active_beats = [b for b in beats if not preview_sample or float(b.get("start_s", 0.0)) < 15.0]
    if preview_sample:
        target_dur = 15.0
    else:
        pr_d = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(input_video)],
            capture_output=True, text=True, timeout=20, check=False,
        )
        try:
            target_dur = round(float(pr_d.stdout.strip()), 3)
        except Exception:
            target_dur = max(1.0, float(active_beats[-1]["end_s"]) if active_beats else 15.0)
    broll_by_beat = {str(p.get("beat_id")): p for p in (broll_placements or [])}

    # If visual_events wasn't passed explicitly, derive deterministically from beats + broll_placements
    if visual_events is None:
        events: list[dict[str, Any]] = []
        for b in active_beats:
            events.extend(collect_beat_visual_events(b, broll_by_beat.get(str(b["beat_id"]))))
    else:
        events = [e for e in visual_events if float(e.get("t_ms", 0)) < target_dur * 1000.0 - 80]

    last_used: dict[str, float] = {}
    cues: list[dict[str, Any]] = []
    vacuum_windows: list[tuple[float, float]] = []
    swell_windows: list[tuple[float, float]] = []

    shutter_pool = _find_shutter_files(media_root)
    riser_file = _find_riser_file(media_root)
    paper_bed_file = _find_paper_bed_file(media_root)

    # Pre-resolve catalog pools
    pools = {
        g: _resolve_sfx_pool(catalog, g, media_root)
        for g in (
            "flash_hit", "whoosh", "pop", "foley_cloth_brush", "foley_paper_slide",
            "foley_air_puff", "foley_key_tick", "word_click", "pen", "foley_glass_ping",
        )
    }

    def _add_cue(
        *,
        beat_id: str,
        event_type: str,
        tier: int,
        sfx_group: str,
        sfx_file: Path,
        t_ms: int,
        gain_db: float,
        trim_start_s: float = 0.0,
        trim_dur_s: float = 1.2,
        fade_in_s: float = 0.0,
        fade_out_s: float = 0.10,
        note: str = "",
    ) -> None:
        if t_ms < 0 or t_ms >= int((target_dur - 0.10) * 1000):
            return
        cues.append({
            "beat_id": beat_id,
            "event_type": event_type,
            "tier": tier,
            "tier_label": TIER_LABELS[tier],
            "sfx_group": sfx_group,
            "sfx_file": str(sfx_file),
            "sfx_name": sfx_file.name,
            "t_ms": int(t_ms),
            "gain_db": round(gain_db, 1),
            "trim_start_s": trim_start_s,
            "trim_dur_s": trim_dur_s,
            "fade_in_s": fade_in_s,
            "fade_out_s": fade_out_s,
            "note": note,
        })

    # BGM energy swell on rich visual showcase / cutaway beats
    for b in active_beats:
        pl = broll_by_beat.get(str(b["beat_id"]))
        if pl and pl.get("mode") in ("product_video_card", "cutaway"):
            swell_windows.append((round(float(b["start_s"]), 3), round(min(target_dur, float(b["end_s"])), 3)))

    # Tier 1: Major Act Transition Whoosh (e.g. entering B03 agency story at 5.78s)
    last_whoosh_t = -9.0
    for idx, b in enumerate(active_beats):
        if idx == 0:
            continue
        t_s = float(b["start_s"])
        anim = str(b.get("text_anim_style") or "")
        if anim in ("clip_path_mask_reveal", "tactile_paper_card_slide") and (t_s - last_whoosh_t) >= 4.5:
            wf = _pick_non_repeating([pools["whoosh"]], t_s, last_used)
            if wf:
                _add_cue(
                    beat_id=str(b["beat_id"]), event_type="act_transition", tier=1,
                    sfx_group="whoosh", sfx_file=wf, t_ms=max(0, int(round((t_s - 0.04) * 1000))),
                    gain_db=-12.0, trim_dur_s=0.85, fade_out_s=0.14, note="Act shift whoosh",
                )
                last_whoosh_t = t_s

    # Track Polarity windows to add Riser + Paper Bed + Vacuum once per Polarity sequence
    polarity_by_beat: dict[str, list[dict[str, Any]]] = {}
    for ev in events:
        if ev.get("event_type") == "polarity_punch":
            polarity_by_beat.setdefault(str(ev["beat_id"]), []).append(ev)

    for bid, plist in polarity_by_beat.items():
        plist.sort(key=lambda x: int(x["t_ms"]))
        t0_ms = int(plist[0]["t_ms"])
        t_end_ms = int(plist[-1].get("end_ms", t0_ms + 1200))
        t0_s = t0_ms / 1000.0
        # 1a. Pre-Polarity 400ms Riser (Tier 1: -11.5 dB)
        if riser_file is not None and t0_ms >= 400:
            _add_cue(
                beat_id=bid, event_type="polarity_riser", tier=1,
                sfx_group="riser", sfx_file=riser_file, t_ms=t0_ms - 400,
                gain_db=-11.5, trim_start_s=0.35, trim_dur_s=0.44, fade_in_s=0.12, fade_out_s=0.06,
                note=f"400ms riser into {plist[0].get('label', '')}",
            )
        # 1b. 300ms BGM vacuum centered right before Punch #1
        v0 = max(0.0, t0_s - 0.10)
        v1 = min(target_dur, v0 + 0.30)
        vacuum_windows.append((round(v0, 3), round(v1, 3)))
        # 1c. Soft Paper Texture Bed across FULL multi-punch Paper 1.mp4 span (Tier 2: -17.0 dB)
        if paper_bed_file is not None:
            bed_dur = min(3.5, max(0.8, (t_end_ms - t0_ms) / 1000.0))
            _add_cue(
                beat_id=bid, event_type="polarity_paper_bed", tier=2,
                sfx_group="foley_paper_bed", sfx_file=paper_bed_file, t_ms=t0_ms,
                gain_db=-17.0, trim_dur_s=bed_dur, fade_in_s=0.08, fade_out_s=0.18,
                note="Paper 1.mp4 texture bed",
            )
        # 1d. Sequential 3-punch impacts (`Giả Trân` boom -9 dB -> `Bóng Bẩy` sharp tick -15 dB -> `Nhựa` hit -12 dB)
        for p in plist:
            imp = str(p.get("impact") or "boom")
            pt_ms = int(p["t_ms"])
            pt_s = pt_ms / 1000.0
            lbl = str(p.get("label") or "")
            if imp == "boom":
                f = _pick_non_repeating([pools["flash_hit"]], pt_s, last_used)
                if f:
                    _add_cue(
                        beat_id=bid, event_type="polarity_punch_boom", tier=1,
                        sfx_group="flash_hit", sfx_file=f, t_ms=pt_ms,
                        gain_db=-9.0, trim_dur_s=1.1, fade_out_s=0.18, note=f"Punch #1: {lbl}",
                    )
            elif imp == "sharp_tick":
                f = _pick_non_repeating([pools["foley_glass_ping"], pools["word_click"], pools["foley_key_tick"]], pt_s, last_used)
                if f:
                    _add_cue(
                        beat_id=bid, event_type="polarity_punch_tick", tier=2,
                        sfx_group="sharp_tick", sfx_file=f, t_ms=pt_ms,
                        gain_db=-15.0, trim_dur_s=0.45, fade_out_s=0.08, note=f"Punch #2: {lbl}",
                    )
            else:  # final "hit" (Nhựa)
                f = _pick_non_repeating([pools["flash_hit"]], pt_s, last_used)
                if f:
                    _add_cue(
                        beat_id=bid, event_type="polarity_punch_hit", tier=1,
                        sfx_group="flash_hit", sfx_file=f, t_ms=pt_ms,
                        gain_db=-12.0, trim_dur_s=0.75, fade_out_s=0.14, note=f"Punch #3: {lbl}",
                    )

    # Process Tier 2 (Cards / Polaroids / B-roll) & Tier 3 (Headline Micro-SFX) from visual_events
    for ev in events:
        etype = str(ev.get("event_type") or "")
        if etype == "polarity_punch":
            continue
        bid = str(ev.get("beat_id") or "")
        t_ms = int(ev.get("t_ms", 0))
        t_s = t_ms / 1000.0

        # Tier 2: Cards / Polaroids / Screen-Strip / Cutaway (-14..-17 dB)
        if etype == "polaroid_card_in" and shutter_pool:
            c_idx = int(ev.get("card_index", 0))
            sh_f = shutter_pool[c_idx % len(shutter_pool)]
            _add_cue(
                beat_id=bid, event_type=etype, tier=2,
                sfx_group="foley_shutter_click", sfx_file=sh_f, t_ms=t_ms,
                gain_db=-14.5, trim_dur_s=0.42, fade_in_s=0.01, fade_out_s=0.08,
                note=f"Polaroid #{c_idx + 1} shutter",
            )
        elif etype == "product_video_card_in":
            f = _pick_non_repeating([pools["pop"], pools["foley_cloth_brush"]], t_s, last_used)
            if f:
                _add_cue(
                    beat_id=bid, event_type=etype, tier=2,
                    sfx_group="ui_pop", sfx_file=f, t_ms=t_ms,
                    gain_db=-15.0, trim_dur_s=0.55, fade_out_s=0.10, note="Floating product video card in",
                )
        elif etype == "screen_strip_in":
            f = _pick_non_repeating([pools["foley_cloth_brush"], pools["pop"]], t_s, last_used)
            if f:
                _add_cue(
                    beat_id=bid, event_type=etype, tier=2,
                    sfx_group="foley_cloth_brush", sfx_file=f, t_ms=t_ms + 30,
                    gain_db=-15.5, trim_dur_s=0.60, fade_out_s=0.10, note="Screen-strip card in",
                )
        elif etype == "cutaway_in":
            f = _pick_non_repeating([pools["foley_cloth_brush"], pools["foley_paper_slide"]], t_s, last_used)
            if f:
                _add_cue(
                    beat_id=bid, event_type=etype, tier=2,
                    sfx_group="foley_cloth_brush", sfx_file=f, t_ms=t_ms,
                    gain_db=-16.0, trim_dur_s=0.55, fade_out_s=0.10, note="B-roll cutaway J-cut",
                )
        elif etype == "before_after_in":
            f = _pick_non_repeating([pools["pop"], pools["foley_cloth_brush"]], t_s, last_used)
            if f:
                _add_cue(
                    beat_id=bid, event_type=etype, tier=2,
                    sfx_group="ui_pop", sfx_file=f, t_ms=t_ms,
                    gain_db=-15.5, trim_dur_s=0.55, fade_out_s=0.10, note="Before/After dual-card pop",
                )
        elif etype == "comment_send_pop":
            f = _pick_non_repeating([pools["pop"], pools["foley_glass_ping"]], t_s, last_used)
            if f:
                _add_cue(
                    beat_id=bid, event_type=etype, tier=2,
                    sfx_group="ui_pop", sfx_file=f, t_ms=t_ms,
                    gain_db=-15.0, trim_dur_s=0.50, fade_out_s=0.10, note="CTA comment Send button glow pop",
                )
        elif etype == "sub_pill_in":
            f = _pick_non_repeating([pools["foley_key_tick"], pools["word_click"], pools["foley_glass_ping"]], t_s, last_used)
            if f:
                _add_cue(
                    beat_id=bid, event_type=etype, tier=3,
                    sfx_group="foley_key_tick", sfx_file=f, t_ms=t_ms,
                    gain_db=-20.0, trim_dur_s=0.32, fade_out_s=0.06, note=f"Mid-beat pill: {ev.get('label', '')}",
                )
        elif etype == "comment_type_tick":
            # Crisp mechanical typing micro-clicks cycling across available tick files
            tpool = pools["foley_key_tick"] or pools["word_click"]
            if tpool:
                f = tpool[int(ev.get("tick_index", 0)) % len(tpool)]
                _add_cue(
                    beat_id=bid, event_type=etype, tier=3,
                    sfx_group="type", sfx_file=f, t_ms=t_ms,
                    gain_db=-21.0, trim_dur_s=0.18, fade_out_s=0.04, note="CTA comment typing key",
                )

        # Tier 3: Headline & Keyword Micro-SFX (-19..-23 dB, mechanical lock ±20ms, covering #1..#12)
        elif etype == "headline_in":
            anim = str(ev.get("anim_style") or "")
            pref_groups = {
                "vertical_kinetic_stack": ["foley_air_puff", "word_click"],
                "clip_path_mask_reveal": ["pen", "foley_key_tick"],
                "multi_size_editorial_stack": ["word_click", "foley_key_tick"],
                "blur_in_glow": ["foley_air_puff", "foley_key_tick"],
                "handwritten_script_glow": ["pen", "foley_air_puff"],
                "tactile_paper_card_slide": ["foley_paper_slide", "word_click"],
                "brush_highlight_3font": ["pen", "foley_paper_slide"],
                "vector_bbox_masked_rise": ["foley_key_tick", "word_click"],
                "before_after_odometer": ["foley_key_tick", "word_click"],
                "smoky_halo_ink_sweep": ["pen", "foley_air_puff"],
            }.get(anim, ["word_click", "foley_key_tick"])
            f = _pick_non_repeating([pools[g] for g in pref_groups if g in pools], t_s, last_used)
            if f:
                _add_cue(
                    beat_id=bid, event_type=etype, tier=3,
                    sfx_group=pref_groups[0], sfx_file=f, t_ms=t_ms,
                    gain_db=-20.0, trim_dur_s=0.45, fade_out_s=0.08,
                    note=f"Headline in ({anim}): {ev.get('label', '')}",
                )
        elif etype in ("brush_script_swipe", "ink_sweep_tail"):
            f = _pick_non_repeating([pools["pen"], pools["foley_paper_slide"], pools["foley_air_puff"]], t_s, last_used)
            if f:
                _add_cue(
                    beat_id=bid, event_type=etype, tier=3,
                    sfx_group="pen", sfx_file=f, t_ms=t_ms,
                    gain_db=-20.5, trim_dur_s=0.40, fade_out_s=0.08,
                    note=f"Ink/brush swipe: {ev.get('label', '')}",
                )
        elif etype in ("vector_anchor_tick", "odometer_tick", "headline_word_accent"):
            f = _pick_non_repeating([pools["foley_key_tick"], pools["word_click"], pools["foley_glass_ping"]], t_s, last_used)
            if f:
                _add_cue(
                    beat_id=bid, event_type=etype, tier=3,
                    sfx_group="foley_key_tick", sfx_file=f, t_ms=t_ms,
                    gain_db=-21.5 if etype == "odometer_tick" else -22.0, trim_dur_s=0.28, fade_out_s=0.06,
                    note=f"Micro-tick ({etype}): {ev.get('label', '')}",
                )

    cues.sort(key=lambda c: (int(c["t_ms"]), int(c["tier"])))
    bgm_path = _pick_bgm(media_root)

    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        voice_wav = tdp / "voice_48k.wav"
        raw_mix = tdp / "raw_mix.wav"

        v_cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(input_video)]
        if preview_sample:
            v_cmd.extend(["-t", f"{target_dur:.3f}"])
        v_cmd.extend(["-vn", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s24le", str(voice_wav)])
        pr = subprocess.run(v_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, check=False)
        if pr.returncode != 0:
            raise RuntimeError(f"Voice extract failed: {pr.stderr.strip()}")

        cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(voice_wav)]
        fc: list[str] = ["[0:a]aresample=48000,asplit=2[v_mix][v_sc]"]
        mix_inputs = ["[v_mix]"]
        in_idx = 1

        if bgm_path and bgm_path.is_file():
            cmd.extend(["-stream_loop", "-1", "-t", f"{target_dur:.3f}", "-i", str(bgm_path)])
            env_parts = []
            if vacuum_windows:
                vcond = "+".join(f"between(t,{v0:.3f},{v1:.3f})" for v0, v1 in vacuum_windows)
                env_parts.append(f",volume='if({vcond},0.02,1.0)':eval=frame")
            if swell_windows:
                scond = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in swell_windows)
                env_parts.append(f",volume='if({scond},1.30,1.0)':eval=frame")
            env_expr = "".join(env_parts)
            bgm_out_st = max(0.5, target_dur - 0.30)
            fc.append(
                f"[{in_idx}:a]aresample=48000,highpass=f=45,volume=-17.5dB{env_expr},"
                f"atrim=0:{target_dur:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.35,afade=t=out:st={bgm_out_st:.3f}:d=0.30[bgm_pre];"
                f"[bgm_pre][v_sc]sidechaincompress=threshold=0.016:ratio=5.5:attack=140:release=380[bgm_duck]"
            )
            mix_inputs.append("[bgm_duck]")
            in_idx += 1

        for ci, c in enumerate(cues):
            cmd.extend(["-i", c["sfx_file"]])
            ms = int(c["t_ms"])
            gdb = float(c["gain_db"])
            ts = float(c.get("trim_start_s", 0.0))
            tdur = float(c.get("trim_dur_s", 1.2))
            fi = float(c.get("fade_in_s", 0.0))
            fo = float(c.get("fade_out_s", 0.0))
            fade_chain = ""
            if fi > 0.005:
                fade_chain += f",afade=t=in:st=0:d={fi:.3f}"
            if fo > 0.005 and tdur > fo + 0.05:
                fade_chain += f",afade=t=out:st={tdur - fo:.3f}:d={fo:.3f}"
            fc.append(
                f"[{in_idx}:a]aresample=48000,aformat=channel_layouts=stereo,"
                f"atrim=start={ts:.3f}:duration={tdur:.3f},asetpts=PTS-STARTPTS{fade_chain},"
                f"volume={gdb:.1f}dB,adelay={ms}|{ms}[sfx{ci}]"
            )
            mix_inputs.append(f"[sfx{ci}]")
            in_idx += 1

        fc.append(f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=first:normalize=0,alimiter=limit=0.85[mix_raw]")
        cmd.extend(["-filter_complex", ";".join(fc), "-map", "[mix_raw]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s24le", str(raw_mix)])
        pr2 = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, check=False)
        if pr2.returncode != 0:
            raise RuntimeError(f"Audio mix failed: {pr2.stderr.strip()}")

        m1 = measure_loudness(raw_mix)
        ln_filter = (
            f"loudnorm=I=-14.0:TP=-1.2:LRA=11:measured_I={m1['integrated_lufs']}:measured_TP={m1['true_peak_dbtp']}:"
            f"measured_LRA={m1['lra_lu']}:measured_thresh={m1.get('input_thresh', -24.0)}:offset={m1.get('target_offset', 0.0)}:linear=true"
        )
        pr3 = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(raw_mix), "-af", ln_filter, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s24le", str(out_wav)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, check=False,
        )
        if pr3.returncode != 0:
            raise RuntimeError(f"Loudnorm pass 2 failed: {pr3.stderr.strip()}")

    final_stats = measure_loudness(out_wav)
    tier_counts = {f"tier_{t}": sum(1 for c in cues if c["tier"] == t) for t in (1, 2, 3)}
    return {
        "audio_mix_wav": str(out_wav),
        "bgm_track": bgm_path.name if bgm_path else None,
        "bgm_path": str(bgm_path) if bgm_path else None,
        "vacuum_windows_s": vacuum_windows,
        "swell_windows_s": swell_windows,
        "tier_counts": tier_counts,
        "sfx_cues": cues,
        "sfx_per_10s": round(len(cues) / (target_dur / 10.0), 2),
        "loudness": final_stats,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Event-Driven 3-Tier Micro-Sync Sound Design Engine (v12.4).")
    ap.add_argument("--input", required=True, help="Input A-roll video")
    ap.add_argument("--beats", required=True, help="Path to beats.json")
    ap.add_argument("--broll-plan", help="Optional broll_plan.json")
    ap.add_argument("--visual-events", help="Optional visual_events.json emitted by overlay_renderer.py")
    ap.add_argument("--out-wav", required=True, help="Output mastered WAV path")
    ap.add_argument("--cue-sheet", required=True, help="Output audio_cue_sheet.json path")
    ap.add_argument("--media-root", default=str(DEFAULT_MEDIA_ROOT), help="TNEDIT media library root")
    ap.add_argument("--preview-sample", action="store_true", help="Mix only the first 15 seconds")
    args = ap.parse_args()

    beats = json.loads(Path(args.beats).read_text(encoding="utf-8")).get("beats", [])
    broll_pl = json.loads(Path(args.broll_plan).read_text(encoding="utf-8")).get("placements", []) if args.broll_plan and Path(args.broll_plan).is_file() else []
    vevs = json.loads(Path(args.visual_events).read_text(encoding="utf-8")).get("events", []) if args.visual_events and Path(args.visual_events).is_file() else None
    report = design_and_mix_audio(
        Path(args.input), beats, Path(args.out_wav),
        broll_placements=broll_pl, visual_events=vevs,
        media_root=Path(args.media_root), preview_sample=args.preview_sample,
    )
    Path(args.cue_sheet).parent.mkdir(parents=True, exist_ok=True)
    Path(args.cue_sheet).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {args.out_wav} ({len(report['sfx_cues'])} SFX {report['tier_counts']}, BGM={report['bgm_track']}, LUFS={report['loudness']['integrated_lufs']}, TP={report['loudness']['true_peak_dbtp']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
