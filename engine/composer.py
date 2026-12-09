#!/usr/bin/env python3
"""Deterministic FFmpeg composer (v12.4): continuous push-in/pull-out camera motion, dual 150ms impact micro-shake,
warm edge-only amber light-leak (zero purple face wash!), smooth 160ms entrance + 140ms exit on floating cards,
full 3-punch Paper 1.mp4 Polarity window, bottom dark vignette, alpha overlays, and mastered SFX+BGM audio.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from media_probe import probe_media  # noqa: E402
from overlay_renderer import extract_polarity_punches  # noqa: E402

DEFAULT_PAPER_BG = Path("/home/vmiz/Thanh/Media/TNEDIT/07_Assets/Nen_Background/Video_GIF_Chuyen_Dong_KobeMedia/Paper 1.mp4")
DEFAULT_VIGNETTE = Path("/home/vmiz/Thanh/Media/TNEDIT/07_Assets/UI_Card_Glassmorphism/Overlay_Bottom_Dark_Vignette_9x16.png")
VALID_MODES = ("fast-mp4", "filmcraft-only", "filmcraft+playwright", "filmcraft+hyperframes")
VALID_STYLES = ("editorial_pinterest", "neon_hud_tutorial")


def scale_face_box(face_box: dict[str, int] | None, src_w: int, src_h: int, dst_w: int = 1080, dst_h: int = 1920) -> dict[str, int] | None:
    if not isinstance(face_box, dict) or src_w <= 0 or src_h <= 0:
        return None
    sx, sy = dst_w / float(src_w), dst_h / float(src_h)
    return {
        "x": int(round(face_box["x"] * sx)),
        "y": int(round(face_box["y"] * sy)),
        "w": int(round(face_box["w"] * sx)),
        "h": int(round(face_box["h"] * sy)),
        "crown_y": int(round(face_box.get("crown_y", face_box["y"]) * sy)),
    }


def _make_rounded_strip_assets(w: int, h: int, radius: int, cache_dir: Path, *, glass: bool = False) -> tuple[Path, Path]:
    """Generate antialiased rounded-corner alpha mask + frosted glass border + soft drop shadow PNGs."""
    from PIL import Image, ImageDraw, ImageFilter

    cache_dir.mkdir(parents=True, exist_ok=True)
    tag = "glass" if glass else "strip"
    mask_p = cache_dir / f".{tag}_mask_{w}x{h}_r{radius}.png"
    frame_p = cache_dir / f".{tag}_frame_{w}x{h}_r{radius}.png"
    pad = 32 if glass else 28

    m_hi = Image.new("L", (w * 4, h * 4), 0)
    ImageDraw.Draw(m_hi).rounded_rectangle([0, 0, w * 4 - 1, h * 4 - 1], radius=radius * 4, fill=255)
    m = m_hi.resize((w, h), Image.Resampling.LANCZOS)
    m.save(mask_p)

    fw, fh = w + pad * 2, h + pad * 2
    sh = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle(
        [pad, pad + 10, pad + w - 1, pad + h + 9],
        radius=radius,
        fill=(0, 0, 0, 175 if glass else 145),
    )
    sh = sh.filter(ImageFilter.GaussianBlur(radius=18 if glass else 14))

    bd = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
    dr = ImageDraw.Draw(bd)
    if glass:
        dr.rounded_rectangle([pad - 3, pad - 3, pad + w + 2, pad + h + 2], radius=radius + 3, outline=(253, 230, 138, 70), width=3)
        dr.rounded_rectangle([pad, pad, pad + w - 1, pad + h - 1], radius=radius, outline=(255, 255, 255, 165), width=2)
    else:
        dr.rounded_rectangle([pad, pad, pad + w - 1, pad + h - 1], radius=radius, outline=(255, 255, 255, 105), width=2)
    comp = Image.alpha_composite(sh, bd)
    comp.save(frame_p)
    return mask_p, frame_p


def _make_upper_scrim_alpha(width: int, height: int, blur_bottom_y: int, cache_dir: Path) -> Path:
    """Create a smooth vertical gradient alpha mask (opaque in upper card zone, feathered to 0 above face)."""
    from PIL import Image

    cache_dir.mkdir(parents=True, exist_ok=True)
    p = cache_dir / f".upper_blur_mask_{width}x{height}_y{blur_bottom_y}.png"
    fade_start = max(100, blur_bottom_y - 110)
    col = []
    for y in range(height):
        if y <= fade_start:
            col.append(225)
        elif y < blur_bottom_y:
            t = 1.0 - (y - fade_start) / float(blur_bottom_y - fade_start)
            col.append(int(round(225 * (t * t * (3 - 2 * t)))))
        else:
            col.append(0)
    im = Image.new("L", (1, height))
    im.putdata(col)
    im.resize((width, height), Image.Resampling.NEAREST).save(p)
    return p


def _make_warm_amber_edge_leak(width: int, height: int, cache_dir: Path) -> Path:
    """Create a subtle warm amber edge-only light leak PNG (max alpha ~0.30 at edges, 0% over center face — ZERO purple tint!)."""
    from PIL import Image, ImageDraw, ImageFilter

    cache_dir.mkdir(parents=True, exist_ok=True)
    p = cache_dir / f".amber_edge_leak_{width}x{height}.png"
    im = Image.new("RGBA", (width // 4, height // 4), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    sw, sh = im.size
    # Soft warm amber glow ONLY on left/top-right frame edges, keeping center speaker face untouched
    dr.ellipse([-sw * 0.45, sh * 0.05, sw * 0.32, sh * 0.65], fill=(245, 158, 11, 95))
    dr.ellipse([sw * 0.72, -sh * 0.10, sw * 1.45, sh * 0.45], fill=(253, 224, 71, 80))
    im = im.filter(ImageFilter.GaussianBlur(radius=34))
    im = im.resize((width, height), Image.Resampling.LANCZOS)
    im.save(p)
    return p


def _build_continuous_zoom_expr(beats: list[dict[str, Any]], max_zoom: float = 1.08, shake_windows: list[tuple[float, float]] | None = None) -> str:
    """Build smooth continuous per-frame zoom expression: even beats slow push-in (1.00->1.08), odd beats punch-in + pull-out (1.10->1.045)."""
    if not beats:
        return "1.0"
    terms: list[str] = []
    for idx, b in enumerate(beats):
        s = float(b["start_s"])
        e = float(b["end_s"])
        dur = max(0.3, e - s)
        prog = f"clip((t-{s:.3f})/{dur:.3f},0,1)"
        if idx % 2 == 0:
            z_span = max(0.04, min(0.08, max_zoom - 1.0))
            val = f"(1.00+{z_span:.3f}*{prog})"
        else:
            z_hi = min(1.12, max_zoom + 0.03)
            val = f"({z_hi:.3f}-0.055*{prog})"
        terms.append(f"between(t,{s:.3f},{e:.3f})*{val}")
    base = "+".join(terms)
    shake_boost = ""
    if shake_windows:
        scond = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in shake_windows)
        shake_boost = f"+0.04*min(1,{scond})"
    return f"max(1.00,min(1.15,{base}{shake_boost}))"


def _select_act_transition_cuts(beats: list[dict[str, Any]], preview_sample: bool = False) -> list[float]:
    """Pick at most 2 major act-shift cut timestamps for subtle warm amber edge transitions (140ms, never every beat)."""
    active = [b for b in beats if not preview_sample or float(b.get("start_s", 0.0)) < 15.0]
    cuts: list[float] = []
    last_t = -9.0
    for idx, b in enumerate(active):
        if idx == 0:
            continue
        t = float(b["start_s"])
        anim = str(b.get("text_anim_style") or "")
        is_major = anim in ("clip_path_mask_reveal", "polarity_rapid_font_swap", "tactile_paper_card_slide") or idx in (2, 4)
        if is_major and (t - last_t) >= 4.5 and 2.0 <= t <= (14.2 if preview_sample else 999.0):
            cuts.append(round(t, 3))
            last_t = t
            if preview_sample and len(cuts) >= 2:
                break
    return cuts


def build_ffmpeg_command(
    input_mp4: Path,
    out_mp4: Path,
    *,
    src_fps: float,
    target_fps: int = 60,
    width: int = 1080,
    height: int = 1920,
    preview_sample: bool = False,
    start_s: float | None = None,
    duration_s: float | None = None,
    alpha_overlays: list[dict[str, Any]] | None = None,
    beats: list[dict[str, Any]] | None = None,
    broll_placements: list[dict[str, Any]] | None = None,
    audio_mix_wav: Path | None = None,
    paper_bg_mp4: Path | None = None,
    vignette_png: Path | None = None,
    face_box_1080: dict[str, int] | None = None,
    mean_luma: float = 100.0,
    punch_zoom: float = 1.08,
) -> list[str]:
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    if start_s is not None and start_s > 0:
        cmd.extend(["-ss", f"{start_s:.3f}"])
    cmd.extend(["-i", str(input_mp4)])
    next_in = 1

    audio_map = "0:a:0?"
    if audio_mix_wav and audio_mix_wav.is_file():
        cmd.extend(["-i", str(audio_mix_wav)])
        audio_map = f"{next_in}:a:0"
        next_in += 1

    # Anchor Paper 1.mp4 Polarity window to FULL 3-punch sequence + dual 150ms impact micro-shakes (`Giả Trân` & `Nhựa`)
    active_beats = [b for b in (beats or []) if not preview_sample or float(b.get("start_s", 0.0)) < 15.0]
    polarity_windows: list[tuple[float, float]] = []
    shake_windows: list[tuple[float, float]] = []
    for b in active_beats:
        punches = extract_polarity_punches(b)
        if punches:
            pol_s = round(punches[0]["abs_start_ms"] / 1000.0, 3)
            pol_e = round(punches[-1]["abs_end_ms"] / 1000.0, 3)
            polarity_windows.append((pol_s, pol_e))
            for p in punches:
                if p.get("impact") in ("boom", "hit"):
                    ps = round(p["abs_start_ms"] / 1000.0, 3)
                    shake_windows.append((ps, round(ps + 0.150, 3)))

    paper_in_idx: int | None = None
    if paper_bg_mp4 and paper_bg_mp4.is_file() and polarity_windows:
        cmd.extend(["-stream_loop", "-1", "-i", str(paper_bg_mp4)])
        paper_in_idx = next_in
        next_in += 1

    vig_in_idx: int | None = None
    if vignette_png and vignette_png.is_file():
        cmd.extend(["-i", str(vignette_png)])
        vig_in_idx = next_in
        next_in += 1

    all_placements = list(broll_placements or [])
    blur_card_windows = [
        (float(p["start_s"]), float(p["end_s"]))
        for p in all_placements
        if p.get("mode") in ("product_video_card", "polaroid_fan_3", "before_after_cards", "cta_comment_mockup")
    ]
    upper_blur_mask_idx: int | None = None
    if blur_card_windows:
        blur_bottom = min(800, int(face_box_1080["crown_y"]) - 10) if isinstance(face_box_1080, dict) and face_box_1080.get("crown_y") else 780
        ub_mask_p = _make_upper_scrim_alpha(width, height, blur_bottom, out_mp4.parent)
        cmd.extend(["-loop", "1", "-i", str(ub_mask_p)])
        upper_blur_mask_idx = next_in
        next_in += 1

    broll_items = [
        p for p in all_placements
        if p.get("mode") not in ("polaroid_fan_3", "before_after_cards", "cta_comment_mockup")
        and Path(p["clip_path"]).is_file()
        and (not preview_sample or float(p.get("start_s", 0.0)) < 14.95)
    ]

    # Rounded mask/frame assets for screen_strip (y=434..806px) and glass product_video_card (y=336..774px)
    strip_w, strip_h, strip_x, strip_y, strip_pad = 780, 372, 150, 434, 28
    strip_count = sum(1 for p in broll_items if p.get("mode") == "screen_strip")
    mask_in_idx: int | None = None
    frame_in_idx: int | None = None
    if strip_count > 0:
        mask_p, frame_p = _make_rounded_strip_assets(strip_w, strip_h, 20, out_mp4.parent, glass=False)
        cmd.extend(["-loop", "1", "-i", str(mask_p)])
        mask_in_idx = next_in; next_in += 1
        cmd.extend(["-loop", "1", "-i", str(frame_p)])
        frame_in_idx = next_in; next_in += 1

    pcard_item = next((p for p in broll_items if p.get("mode") == "product_video_card"), None)
    pcard_mask_idx: int | None = None
    pcard_frame_idx: int | None = None
    pcard_pad = 32
    if pcard_item:
        box = pcard_item.get("box") or {"x": 160, "y": 336, "w": 760, "h": 438, "radius": 24}
        pm_p, pf_p = _make_rounded_strip_assets(int(box["w"]), int(box["h"]), int(box.get("radius", 24)), out_mp4.parent, glass=True)
        cmd.extend(["-loop", "1", "-i", str(pm_p)])
        pcard_mask_idx = next_in; next_in += 1
        cmd.extend(["-loop", "1", "-i", str(pf_p)])
        pcard_frame_idx = next_in; next_in += 1

    broll_in_indices: list[int] = []
    for p in broll_items:
        cmd.extend(["-stream_loop", "-1", "-itsoffset", f"{float(p['start_s']):.3f}", "-i", str(p["clip_path"])])
        broll_in_indices.append(next_in)
        next_in += 1

    # Subtle Warm Amber Edge-Only Light-Leak (140ms, opacity <= 0.30, ZERO purple face wash!)
    act_cuts = _select_act_transition_cuts(active_beats, preview_sample=preview_sample)
    amber_in_idx: int | None = None
    if act_cuts:
        amber_p = _make_warm_amber_edge_leak(width, height, out_mp4.parent)
        cmd.extend(["-loop", "1", "-i", str(amber_p)])
        amber_in_idx = next_in
        next_in += 1

    overlays = list(alpha_overlays or [])
    ov_in_indices: list[int] = []
    for ov in overlays:
        cmd.extend(["-itsoffset", f"{float(ov.get('start_s', 0.0)):.3f}", "-i", str(ov["path"])])
        ov_in_indices.append(next_in)
        next_in += 1

    if preview_sample:
        cmd.extend(["-t", "15.0"])
    elif duration_s is not None and duration_s > 0:
        cmd.extend(["-t", f"{duration_s:.3f}"])

    aroll_grade = ""
    if mean_luma < 50.0:
        aroll_grade = ",eq=contrast=1.08:brightness=0.03:saturation=1.06,colorbalance=rs=-0.02:gs=-0.03:bs=0.04,noise=alls=3:allf=t"

    base_scale = f"scale={width}:{height}:flags=lanczos:force_original_aspect_ratio=increase,crop={width}:{height},fps={target_fps}{aroll_grade}"
    fc: list[str] = []

    # Continuous smooth camera push-in / pull-out + dual 150ms impact micro-shake + subtle 140ms whip-nudge on act cuts
    if active_beats and punch_zoom > 1.01:
        whip_windows = [(max(0.0, c - 0.070), c + 0.070) for c in act_cuts]
        z_expr = _build_continuous_zoom_expr(active_beats, max_zoom=min(1.10, punch_zoom), shake_windows=shake_windows + whip_windows)
        cx_frac = (face_box_1080["x"] + face_box_1080["w"] * 0.5) / float(width) if isinstance(face_box_1080, dict) else 0.5
        cy_frac = (face_box_1080["y"] + face_box_1080["h"] * 0.45) / float(height) if isinstance(face_box_1080, dict) else 0.48
        sx_parts: list[str] = []
        sy_parts: list[str] = []
        for a, b in shake_windows:
            sx_parts.append(f"between(t,{a:.3f},{b:.3f})*14*sin(t*98)*(1-(t-{a:.3f})/0.150)")
            sy_parts.append(f"between(t,{a:.3f},{b:.3f})*9*cos(t*112)*(1-(t-{a:.3f})/0.150)")
        for a, b in whip_windows:
            # Subtle 140ms horizontal directional whip nudge across act boundary
            sx_parts.append(f"between(t,{a:.3f},{b:.3f})*18*sin(3.14159*(t-{a:.3f})/0.140)")
        shake_x = "+".join(sx_parts) if sx_parts else "0"
        shake_y = "+".join(sy_parts) if sy_parts else "0"
        crop_x = f"clip((iw-{width})*{cx_frac:.3f}+({shake_x}),0,iw-{width})"
        crop_y = f"clip((ih-{height})*{cy_frac:.3f}+({shake_y}),0,ih-{height})"
        fc.append(
            f"[0:v]{base_scale},"
            f"scale=w='trunc({width}*({z_expr})/2)*2':h='trunc({height}*({z_expr})/2)*2':eval=frame:flags=bilinear,"
            f"crop={width}:{height}:'{crop_x}':'{crop_y}',format=rgba[v0]"
        )
    else:
        fc.append(f"[0:v]{base_scale},format=rgba[v0]")

    prev = "v0"
    step = 1

    # Soft depth-blur & subtle dark dim on upper backdrop behind floating product_video_card / polaroid_fan_3
    if upper_blur_mask_idx is not None and blur_card_windows:
        nxt = f"v{step}"; step += 1
        bcond = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in blur_card_windows)
        fc.append(
            f"[{prev}]split=2[v_sharp][v_bg];"
            f"[v_bg]boxblur=7:2,eq=brightness=-0.07:contrast=1.02,format=rgba[v_blur_raw];"
            f"[v_blur_raw][{upper_blur_mask_idx}:v]alphamerge[v_blur_top];"
            f"[v_sharp][v_blur_top]overlay=0:0:shortest=0:enable='{bcond}'[{nxt}]"
        )
        prev = nxt

    if vig_in_idx is not None:
        nxt = f"v{step}"; step += 1
        en_expr = ""
        if polarity_windows:
            pcond = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in polarity_windows)
            en_expr = f":enable='not({pcond})'"
        fc.append(f"[{vig_in_idx}:v]scale={width}:{height}:flags=lanczos,format=rgba,colorchannelmixer=aa=0.55[vig];[{prev}][vig]overlay=0:0{en_expr}[{nxt}]")
        prev = nxt

    if strip_count > 1 and mask_in_idx is not None and frame_in_idx is not None:
        m_outs = "".join(f"[smask{k}]" for k in range(strip_count))
        f_outs = "".join(f"[sframe{k}]" for k in range(strip_count))
        fc.append(f"[{mask_in_idx}:v]split={strip_count}{m_outs}")
        fc.append(f"[{frame_in_idx}:v]split={strip_count}{f_outs}")

    strip_seen = 0
    for b_idx, (p, in_i) in enumerate(zip(broll_items, broll_in_indices)):
        st, en = float(p["start_s"]), float(p["end_s"])
        dur = max(0.35, en - st)
        fade_in_d = min(0.16, dur * 0.25)
        fade_out_d = min(0.14, dur * 0.25)
        fade_out_st = max(st + fade_in_d, en - fade_out_d)
        mode = str(p.get("mode") or "cutaway")

        if mode == "product_video_card" and pcard_mask_idx is not None and pcard_frame_idx is not None:
            box = p.get("box") or {"x": 160, "y": 336, "w": 760, "h": 438}
            bx, by, bw, bh = int(box["x"]), int(box["y"]), int(box["w"]), int(box["h"])
            nxt1 = f"v{step}"; step += 1
            nxt2 = f"v{step}"; step += 1
            # Smooth 160ms entrance glide (+28px->0) + 140ms exit glide (0->-26px) + alpha fade
            dy_expr = f"28*(1-clip((t-{st:.3f})/{fade_in_d:.3f},0,1))-26*clip((t-{fade_out_st:.3f})/{fade_out_d:.3f},0,1)"
            fc.append(
                f"[{in_i}:v]scale={bw}:{bh}:flags=lanczos:force_original_aspect_ratio=increase,"
                f"crop={bw}:{bh},fps={target_fps},eq=contrast=1.06:saturation=1.08,format=rgba[pc_raw{b_idx}];"
                f"[pc_raw{b_idx}][{pcard_mask_idx}:v]alphamerge,"
                f"fade=t=in:st={st:.3f}:d={fade_in_d:.3f}:alpha=1,fade=t=out:st={fade_out_st:.3f}:d={fade_out_d:.3f}:alpha=1[pc_rnd{b_idx}];"
                f"[{pcard_frame_idx}:v]fps={target_fps},format=rgba,"
                f"fade=t=in:st={st:.3f}:d={fade_in_d:.3f}:alpha=1,fade=t=out:st={fade_out_st:.3f}:d={fade_out_d:.3f}:alpha=1[pc_fr{b_idx}];"
                f"[{prev}][pc_fr{b_idx}]overlay={bx - pcard_pad}:'{by - pcard_pad}+({dy_expr})':shortest=0:enable='between(t,{st:.3f},{en:.3f})'[{nxt1}];"
                f"[{nxt1}][pc_rnd{b_idx}]overlay={bx}:'{by}+({dy_expr})':shortest=0:eof_action=pass:enable='between(t,{st:.3f},{en:.3f})'[{nxt2}]"
            )
            prev = nxt2
        elif mode == "screen_strip" and mask_in_idx is not None and frame_in_idx is not None:
            nxt1 = f"v{step}"; step += 1
            nxt2 = f"v{step}"; step += 1
            m_lbl = f"[smask{strip_seen}]" if strip_count > 1 else f"[{mask_in_idx}:v]"
            f_lbl = f"[sframe{strip_seen}]" if strip_count > 1 else f"[{frame_in_idx}:v]"
            strip_seen += 1
            dy_expr = f"24*(1-clip((t-{st:.3f})/{fade_in_d:.3f},0,1))-24*clip((t-{fade_out_st:.3f})/{fade_out_d:.3f},0,1)"
            fc.append(
                f"[{in_i}:v]scale={strip_w}:{strip_h}:flags=lanczos:force_original_aspect_ratio=increase,"
                f"crop={strip_w}:{strip_h},fps={target_fps},format=rgba[br_raw{b_idx}];"
                f"[br_raw{b_idx}]{m_lbl}alphamerge,"
                f"fade=t=in:st={st:.3f}:d={fade_in_d:.3f}:alpha=1,fade=t=out:st={fade_out_st:.3f}:d={fade_out_d:.3f}:alpha=1[br_rnd{b_idx}];"
                f"{f_lbl}fps={target_fps},format=rgba,"
                f"fade=t=in:st={st:.3f}:d={fade_in_d:.3f}:alpha=1,fade=t=out:st={fade_out_st:.3f}:d={fade_out_d:.3f}:alpha=1[br_fr{b_idx}];"
                f"[{prev}][br_fr{b_idx}]overlay={strip_x - strip_pad}:'{strip_y - strip_pad}+({dy_expr})':shortest=0:enable='between(t,{st:.3f},{en:.3f})'[{nxt1}];"
                f"[{nxt1}][br_rnd{b_idx}]overlay={strip_x}:'{strip_y}+({dy_expr})':shortest=0:eof_action=pass:enable='between(t,{st:.3f},{en:.3f})'[{nxt2}]"
            )
            prev = nxt2
        else:
            nxt = f"v{step}"; step += 1
            fc.append(
                f"[{in_i}:v]scale={width}:{height}:flags=lanczos:force_original_aspect_ratio=increase,"
                f"crop={width}:{height},fps={target_fps},format=rgba[br{b_idx}];"
                f"[{prev}][br{b_idx}]overlay=0:0:shortest=0:eof_action=pass:enable='between(t,{st:.3f},{en:.3f})'[{nxt}]"
            )
            prev = nxt

    # Subtle Warm Amber Edge-Only Light-Leak (140ms, opacity <= 0.30, ZERO purple wash on face!)
    if amber_in_idx is not None and act_cuts:
        nxt = f"v{step}"; step += 1
        acond = "+".join(f"between(t,{max(0.0, c - 0.070):.3f},{c + 0.070:.3f})" for c in act_cuts)
        fc.append(
            f"[{amber_in_idx}:v]fps={target_fps},format=rgba,colorchannelmixer=aa=0.82[amber_v];"
            f"[{prev}][amber_v]overlay=0:0:shortest=0:enable='{acond}'[{nxt}]"
        )
        prev = nxt

    # Paper 1.mp4 Polarity Cut across FULL 3-punch sequence with dual 150ms impact micro-shakes (`Giả Trân` & `Nhựa`)
    if paper_in_idx is not None:
        nxt = f"v{step}"; step += 1
        pcond = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in polarity_windows)
        px_s = "+".join(f"between(t,{a:.3f},{b:.3f})*14*sin(t*98)*(1-(t-{a:.3f})/0.150)" for a, b in shake_windows) or "0"
        py_s = "+".join(f"between(t,{a:.3f},{b:.3f})*10*cos(t*112)*(1-(t-{a:.3f})/0.150)" for a, b in shake_windows) or "0"
        fc.append(
            f"[{paper_in_idx}:v]scale={width + 40}:{height + 40}:flags=lanczos:force_original_aspect_ratio=increase,"
            f"crop={width}:{height}:'clip(20+({px_s}),0,40)':'clip(20+({py_s}),0,40)',fps={target_fps},"
            f"eq=brightness=0.14:saturation=0.25,format=rgba[pap];"
            f"[{prev}][pap]overlay=0:0:shortest=0:enable='{pcond}'[{nxt}]"
        )
        prev = nxt

    for o_idx, (ov, in_i) in enumerate(zip(overlays, ov_in_indices)):
        nxt = f"v{step}"; step += 1
        st, en = float(ov.get("start_s", 0.0)), float(ov.get("end_s", 3.0))
        ox_base, oy_base = int(ov.get("x", 0)), int(ov.get("y", 0))
        if shake_windows and any(st <= a <= en for a, _ in shake_windows):
            ox = f"'{ox_base}+" + "+".join(f"between(t,{a:.3f},{b:.3f})*12*sin(t*98)*(1-(t-{a:.3f})/0.150)" for a, b in shake_windows) + "'"
            oy = f"'{oy_base}+" + "+".join(f"between(t,{a:.3f},{b:.3f})*8*cos(t*112)*(1-(t-{a:.3f})/0.150)" for a, b in shake_windows) + "'"
        else:
            ox, oy = str(ox_base), str(oy_base)
        fc.append(f"[{in_i}:v]scale={width}:{height}:flags=lanczos,format=rgba[ov{o_idx}];[{prev}][ov{o_idx}]overlay={ox}:{oy}:eof_action=pass:enable='between(t,{st:.3f},{en:.3f})'[{nxt}]")
        prev = nxt

    fc.append(f"[{prev}]format=yuv420p,lutyuv=y='clip(val,22,233)'[vout]")

    cmd.extend(["-filter_complex", ";".join(fc), "-map", "[vout]", "-map", audio_map, "-r", str(int(target_fps))])
    cmd.extend([
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-x264-params", "psy-rd=0,0",
        "-pix_fmt", "yuv420p",
        "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
    ])
    if not (audio_mix_wav and audio_mix_wav.is_file()):
        cmd.extend(["-af", "loudnorm=I=-14:TP=-1.2:LRA=11"])
    cmd.extend(["-c:a", "aac", "-b:a", "192k", "-shortest", "-map_metadata", "-1", "-movflags", "+faststart", str(out_mp4)])
    return cmd


def discover_alpha_overlays(overlay_dir: Path | None, beats: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if overlay_dir is None or not overlay_dir.is_dir():
        return []
    found: list[dict[str, Any]] = []
    for b in beats:
        bid = str(b.get("beat_id") or "")
        for ext in (".mov", ".webm"):
            cand = overlay_dir / f"{bid}{ext}"
            if cand.is_file():
                found.append({"beat_id": bid, "path": str(cand), "start_s": b["start_s"], "end_s": b["end_s"], "x": 0, "y": 0})
                break
    return found


def _run_filmcraft_mode(
    args: argparse.Namespace,
    *,
    in_p: Path,
    out_p: Path,
    beats: list[dict[str, Any]],
    broll_pl: list[dict[str, Any]],
    audio_p: Path | None,
    paper_p: Path | None,
) -> int:
    """Dispatch `filmcraft-only`, `filmcraft+playwright`, and `filmcraft+hyperframes` modes."""
    from adapters.filmcraft_adapter import build_craft_spec, build_fcproj  # noqa: E402
    from adapters.hyperframes_adapter import detect_hyperframes_cli, render_overlays_with_fallback  # noqa: E402

    mode = str(args.mode)
    fcproj_out = Path(args.fcproj_out) if args.fcproj_out else out_p.with_suffix(".fcproj")
    spec_out = fcproj_out.with_suffix(".craft.json")
    ov_dir = Path(args.overlay_dir) if args.overlay_dir else (fcproj_out.parent / "overlays")
    beats_p = Path(args.beats) if args.beats else None
    probe_p = Path(args.probe) if args.probe else None
    broll_p = Path(args.broll_plan) if args.broll_plan else None

    hf_report: dict[str, Any] | None = None
    overlay_mode = "native_text" if mode == "filmcraft-only" else "alpha_mov"

    if mode == "filmcraft+playwright" and not args.dry_run:
        ov_dir.mkdir(parents=True, exist_ok=True)
        existing_movs = sorted(ov_dir.glob("B*.mov"))
        if not (args.skip_existing_overlays and existing_movs):
            if beats_p is None or not beats_p.is_file():
                raise SystemExit("--beats is required to render overlays in filmcraft+playwright mode")
            ov_cmd = [
                sys.executable, str(ENGINE_DIR / "overlay_renderer.py"),
                "--beats", str(beats_p),
                "--style", args.style,
                "--overlay-dir", str(ov_dir),
                "--use-real-paper-bg",
            ]
            if probe_p and probe_p.is_file():
                ov_cmd.extend(["--probe", str(probe_p)])
            if broll_p and broll_p.is_file():
                ov_cmd.extend(["--broll-plan", str(broll_p)])
            if args.preview_sample:
                ov_cmd.append("--preview-sample")
            pr = subprocess.run(ov_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600, check=False)
            if pr.returncode != 0:
                raise RuntimeError(f"Playwright overlay render failed: {(pr.stderr or pr.stdout).strip()[-500:]}")
    elif mode == "filmcraft+hyperframes":
        if args.dry_run:
            hf_bin, hf_reason = detect_hyperframes_cli()
            hf_report = {
                "requested_backend": "hyperframes",
                "hyperframes_bin": hf_bin,
                "hyperframes_status": hf_reason,
                "actual_backend": "hyperframes" if hf_bin else "playwright_v12.5",
                "fallback_triggered": hf_bin is None,
                "fallback_reason": "" if hf_bin else hf_reason,
                "dry_run": True,
            }
        else:
            if beats_p is None or not beats_p.is_file():
                raise SystemExit("--beats is required in filmcraft+hyperframes mode")
            hf_report = render_overlays_with_fallback(
                beats_path=beats_p,
                overlay_dir=ov_dir,
                probe_path=probe_p,
                broll_plan_path=broll_p,
                events_out=fcproj_out.parent / "visual_events.json",
                report_out=fcproj_out.parent / "hyperframes_adapter_report.json",
                style=args.style,
                preview_sample=args.preview_sample,
                only_beats=args.only_beats,
                use_real_paper_bg=True,
                skip_if_existing=args.skip_existing_overlays,
            )

    spec = build_craft_spec(
        name=fcproj_out.stem,
        input_video=in_p,
        beats=beats,
        broll_placements=broll_pl,
        overlay_dir=ov_dir if overlay_mode == "alpha_mov" else None,
        audio_mix_wav=audio_p,
        paper_bg_mp4=paper_p,
        overlay_mode=overlay_mode,
        fps=float(args.fps),
        preview_sample=args.preview_sample,
    )

    if args.dry_run:
        summary = {
            "mode": mode,
            "overlay_mode": overlay_mode,
            "fcproj_out": str(fcproj_out),
            "spec_out": str(spec_out),
            "tracks": [t.get("name") for t in spec.get("tracks", [])],
            "markers_count": len(spec.get("markers", [])),
            "hyperframes_report": hf_report,
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    res = build_fcproj(
        spec=spec,
        spec_out=spec_out,
        fcproj_out=fcproj_out,
        export_mp4=out_p if args.fc_export_mp4 else None,
    )
    res["mode"] = mode
    res["overlay_mode"] = overlay_mode
    if hf_report is not None:
        res["hyperframes_report"] = hf_report
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Deterministic multi-style video composer (v13.1): routes --style {editorial_pinterest,neon_hud_tutorial} across fast-mp4, filmcraft-only, filmcraft+playwright, and filmcraft+hyperframes modes.")
    ap.add_argument("--input", required=True, help="Input A-roll video")
    ap.add_argument("--out", required=True, help="Output MP4 path (or base path for .fcproj in FilmCraft modes)")
    ap.add_argument("--mode", default="fast-mp4", choices=VALID_MODES, help="Execution mode (default: fast-mp4 for v12.5.0 compatibility)")
    ap.add_argument("--beats", help="Optional beats.json path")
    ap.add_argument("--probe", help="Optional probe.json path")
    ap.add_argument("--style", default="editorial_pinterest", choices=VALID_STYLES, help="Style Pack router (default: editorial_pinterest)")
    ap.add_argument("--assets", help="Optional client assets directory (product video/images for neon_hud_tutorial / editorial slots)")
    ap.add_argument("--no-rvm-matte", action="store_true", help="Force graceful upper_hud_fallback instead of rvm-matte behind-head CTA depth (neon_hud_tutorial)")
    ap.add_argument("--broll-plan", help="Optional broll_plan.json path")
    ap.add_argument("--audio-mix", help="Optional mastered SFX+BGM audio WAV path")
    ap.add_argument("--overlay-dir", help="Optional directory containing transparent .mov/.webm overlays")
    ap.add_argument("--fcproj-out", help="Optional output .fcproj path (used when --mode != fast-mp4)")
    ap.add_argument("--fc-export-mp4", action="store_true", help="In FilmCraft modes, also export MP4 via fc_export.py to --out")
    ap.add_argument("--skip-existing-overlays", action="store_true", help="Reuse existing B*.mov files in --overlay-dir when present")
    ap.add_argument("--paper-bg", default=str(DEFAULT_PAPER_BG), help="Animated paper background video for Polarity Cut")
    ap.add_argument("--vignette", default=str(DEFAULT_VIGNETTE), help="Bottom dark vignette PNG")
    ap.add_argument("--preview-sample", action="store_true", help="Approve-First: render only the first 15 seconds")
    ap.add_argument("--only-beats", help="Second Pass partial re-render: comma-separated beat IDs")
    ap.add_argument("--fps", type=int, default=60, help="Output FPS (default 60)")
    ap.add_argument("--punch-zoom", type=float, default=1.08, help="Continuous camera push-in scale (default 1.08)")
    ap.add_argument("--dry-run", action="store_true", help="Print FFmpeg command / FilmCraft plan without executing")
    args = ap.parse_args()

    in_p, out_p = Path(args.input), Path(args.out)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    beats = json.loads(Path(args.beats).read_text(encoding="utf-8")).get("beats", []) if args.beats else []
    broll_pl = json.loads(Path(args.broll_plan).read_text(encoding="utf-8")).get("placements", []) if args.broll_plan and Path(args.broll_plan).is_file() else []
    audio_p = Path(args.audio_mix) if args.audio_mix else None
    paper_p = Path(args.paper_bg) if args.paper_bg else None

    if args.style == "neon_hud_tutorial":
        from neon_hud_engine import run_neon_hud_pipeline  # noqa: E402

        probe_doc = (
            json.loads(Path(args.probe).read_text(encoding="utf-8"))
            if args.probe and Path(args.probe).is_file()
            else (probe_media(in_p) if in_p.is_file() else None)
        )
        nh_res = run_neon_hud_pipeline(
            mode=str(args.mode),
            input_mp4=in_p,
            out_mp4=out_p,
            beats=beats,
            probe=probe_doc,
            audio_mix_wav=audio_p,
            overlay_dir=Path(args.overlay_dir) if args.overlay_dir else None,
            assets_dir=Path(args.assets) if args.assets else None,
            fcproj_out=Path(args.fcproj_out) if args.fcproj_out else None,
            fc_export_mp4=bool(args.fc_export_mp4),
            fps=int(args.fps),
            preview_sample=bool(args.preview_sample),
            dry_run=bool(args.dry_run),
            force_no_matte=bool(args.no_rvm_matte),
        )
        print(json.dumps(nh_res, ensure_ascii=False, indent=2))
        return 0

    if args.mode != "fast-mp4":
        return _run_filmcraft_mode(
            args,
            in_p=in_p,
            out_p=out_p,
            beats=beats,
            broll_pl=broll_pl,
            audio_p=audio_p,
            paper_p=paper_p,
        )

    probe = probe_media(in_p)
    fb_1080 = scale_face_box(probe.get("face_box"), probe["width"], probe["height"], 1080, 1920)
    overlays = discover_alpha_overlays(Path(args.overlay_dir) if args.overlay_dir else None, beats)
    vig_p = Path(args.vignette) if args.vignette else None

    if args.only_beats:
        wanted = {x.strip().upper() for x in args.only_beats.split(",") if x.strip()}
        selected = [b for b in beats if str(b.get("beat_id", "")).upper() in wanted]
        if not selected:
            raise SystemExit(f"No beats matched --only-beats={args.only_beats!r}")
        for b in selected:
            seg_out = out_p.with_name(f"{out_p.stem}_{b['beat_id']}.mp4")
            b_ovs = [o for o in overlays if o["beat_id"] == b["beat_id"]]
            cmd = build_ffmpeg_command(
                in_p, seg_out, src_fps=probe["src_fps"], target_fps=args.fps,
                start_s=float(b["start_s"]), duration_s=float(b["duration_s"]),
                alpha_overlays=b_ovs, beats=[b], face_box_1080=fb_1080, punch_zoom=args.punch_zoom,
            )
            if args.dry_run:
                print(" ".join(cmd))
            else:
                proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600, check=False)
                if proc.returncode != 0:
                    raise RuntimeError(f"Partial render {b['beat_id']} failed: {proc.stderr.strip()}")
        return 0

    full_dur_s = None if args.preview_sample else (float(probe.get("video_duration_s") or 0.0) or None)
    cmd = build_ffmpeg_command(
        in_p, out_p, src_fps=probe["src_fps"], target_fps=args.fps,
        preview_sample=args.preview_sample, duration_s=full_dur_s, alpha_overlays=overlays, beats=beats,
        broll_placements=broll_pl, audio_mix_wav=audio_p, paper_bg_mp4=paper_p,
        vignette_png=vig_p, face_box_1080=fb_1080,
        mean_luma=float(probe.get("mean_luma", 100.0)), punch_zoom=args.punch_zoom,
    )
    if args.dry_run:
        print(" ".join(cmd))
        return 0
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Composer FFmpeg failed: {proc.stderr.strip()}")
    print(f"Rendered {out_p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
