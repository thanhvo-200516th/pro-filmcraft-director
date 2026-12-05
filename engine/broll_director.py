#!/usr/bin/env python3
"""CLIP B-roll, Demo-Fill & Asset-Slot Director (v12.3): queries the 256-clip TNEDIT CLIP index via ~/.venvs/footage/bin/python subprocess.

Supports 4 display modes:
- `product_video_card`: floating rounded glass video frame in upper half (y=15%-40%) for product/demo slots (B01) — swaps seamlessly with `--assets/<beat_id>.mp4`.
- `polaroid_fan_3`: 3 fanned polaroid photo cards (-6deg/0deg/+6deg, stagger +140ms) for 3-photo slots (B02) — swaps seamlessly with `--assets/<beat_id>_1..3.jpg`.
- `screen_strip`: rounded translucent-bordered floating video strip (y=22%-42%) spanning the full beat.
- `cutaway`: full-frame 1.2-2.4s B-roll cutaway with 4-frame (66ms) J-cut.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
FOOTAGE_VENV_PY = Path(os.environ.get("FOOTAGE_VENV_PY", str(Path.home() / ".venvs/footage/bin/python")))
DEFAULT_BROLL_ROOT = Path(os.environ.get("AUTO_FOOTAGE_ROOT", "/home/vmiz/Thanh/Media/TNEDIT/06_B-Roll"))

# Asset-slot patterns (Hook proof slots): never leave an empty dark wall when --demo-fill or --assets is provided
PRODUCT_VIDEO_SLOT_RE = re.compile(r"(phía\s+trên\s+đây\s+là\s+video|video\s+sản\s+phẩm\s+mà\s+bọn\s+mình)", re.I)
THREE_PHOTOS_SLOT_RE = re.compile(r"(3\s+ảnh\s+sản\s+phẩm|ảnh\s+sản\s+phẩm\s+mà\s+khách\s+hàng)", re.I)
REAL_PRODUCT_ONLY_RE = re.compile(r"(phía\s+trên\s+đây\s+là\s+video|3\s+ảnh\s+sản\s+phẩm\s+mà\s+khách\s+hàng)", re.I)

VI_TO_CLIP_QUERY: tuple[tuple[str, str], ...] = (
    (r"(ai\s+để\s+tạo\s+ảnh|dùng\s+ai|sử\s+dụng\s+ai)", "person working on laptop editing AI design studio"),
    (r"(giả\s+trân|bóng\s+bẩy|nhựa)", "artificial glossy plastic 3d render studio"),
    (r"(overpowers|phòng\s+ban\s+media|xưởng\s+media)", "creative media agency team studio workspace desk"),
    (r"(khóa\s+chặt\s+kết\s+cấu|logo|biến\s+dạng)", "close up product packaging logo detail studio"),
    (r"(ánh\s+sáng\s+studio|đổ\s+bóng)", "studio lighting setup softbox photography dark"),
    (r"(ống\s+kính|camera\s+mượt|điện\s+ảnh)", "cinema camera lens slider smooth motion studio"),
    (r"(prompt|bình\s+luận)", "hands typing on keyboard laptop screen modern workspace"),
)


def _derive_clip_query(text_vi: str) -> str | None:
    low = (text_vi or "").lower()
    if REAL_PRODUCT_ONLY_RE.search(low):
        return None
    for pat, query in VI_TO_CLIP_QUERY:
        if re.search(pat, low, re.I):
            return query
    return None


def _query_clip_subprocess(queries: dict[str, str], broll_root: Path) -> dict[str, list[dict[str, Any]]]:
    """Run CLIP search inside ~/.venvs/footage/bin/python so torch/open_clip stays isolated from video-skills venv."""
    if not queries or not FOOTAGE_VENV_PY.is_file() or not (broll_root / ".footage_index" / "index.json").is_file():
        return {}
    helper_code = r"""
import json, sys
from pathlib import Path
skill_root, broll_root, q_json = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
sys.path.insert(0, str(skill_root / "scripts" / "footage"))
import clip_rank
from library import Library

queries = json.loads(q_json)
lib = Library(broll_root)
ranker = clip_rank.Ranker()
out = {}
for bid, q in queries.items():
    qv = ranker.text([q])
    hits = lib.search(qv, top=6, kind="video")
    out[bid] = [{"path": h["path"], "score": round(float(h["score"]), 4), "duration": float(h.get("duration", 0.0)), "w": int(h.get("w", 0)), "h": int(h.get("h", 0))} for h in hits]
print(json.dumps(out, ensure_ascii=False))
"""
    proc = subprocess.run(
        [str(FOOTAGE_VENV_PY), "-c", helper_code, str(SKILL_ROOT), str(broll_root), json.dumps(queries, ensure_ascii=False)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, check=False,
    )
    if proc.returncode != 0:
        sys.stderr.write(f"[broll_director] CLIP subprocess warning: {proc.stderr.strip()[-300:]}\n")
        return {}
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception as exc:
        sys.stderr.write(f"[broll_director] CLIP parse error: {exc}\n")
        return {}


def _extract_demo_still(video_path: Path, out_jpg: Path, frac: float = 0.35) -> bool:
    """Extract a sharp, center-cropped square-ish product still frame for polaroid_fan_3 demo cards."""
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    pr = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(video_path)],
        capture_output=True, text=True, timeout=15, check=False,
    )
    try:
        dur = max(0.4, float(pr.stdout.strip()))
    except Exception:
        dur = 2.0
    ts = round(min(dur - 0.15, max(0.2, dur * frac)), 3)
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-ss", f"{ts:.3f}", "-i", str(video_path),
        "-frames:v", "1",
        "-vf", "scale=480:520:flags=lanczos:force_original_aspect_ratio=increase,crop=480:520,eq=contrast=1.06:saturation=1.10",
        "-q:v", "2", "-map_metadata", "-1", str(out_jpg),
    ]
    r = subprocess.run(cmd, capture_output=True, timeout=30, check=False)
    return r.returncode == 0 and out_jpg.is_file()


def _find_user_asset_video(assets_dir: Path | None, bid: str) -> Path | None:
    if not assets_dir or not assets_dir.is_dir():
        return None
    for ext in (".mp4", ".mov", ".webm"):
        cand = assets_dir / f"{bid}{ext}"
        if cand.is_file():
            return cand
    return None


def _find_user_asset_photos(assets_dir: Path | None, bid: str) -> list[Path]:
    if not assets_dir or not assets_dir.is_dir():
        return []
    found: list[Path] = []
    for idx in (1, 2, 3):
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            cand = assets_dir / f"{bid}_{idx}{ext}"
            if cand.is_file():
                found.append(cand)
                break
    if len(found) == 3:
        return found
    # Fallback: any 3 image files in assets_dir
    imgs = sorted([p for p in assets_dir.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")])
    return imgs[:3] if len(imgs) >= 3 else []


def build_broll_plan(
    beats: list[dict[str, Any]],
    *,
    broll_root: Path = DEFAULT_BROLL_ROOT,
    assets_dir: Path | None = None,
    cards_cache_dir: Path | None = None,
    min_score: float = 0.24,
    max_share: float = 0.35,
    demo_fill: bool = False,
    preview_sample: bool = False,
) -> dict[str, Any]:
    active_beats = [b for b in beats if not preview_sample or float(b.get("start_s", 0.0)) < 15.0]
    total_dur = 15.0 if preview_sample else max(1.0, float(active_beats[-1]["end_s"]) if active_beats else 1.0)
    effective_share = max(max_share, 0.72) if demo_fill else max_share
    budget_s = total_dur * effective_share

    queries: dict[str, str] = {}
    slot_kinds: dict[str, str] = {}  # bid -> "product_video_card" | "polaroid_fan_3"
    skipped_r200: list[dict[str, str]] = []

    for b in active_beats:
        bid = str(b["beat_id"])
        txt = str(b.get("subtitle_text") or b.get("text") or "")
        anim = str(b.get("text_anim_style") or "")
        # Never put B-roll over Polarity Cut or Vector Bounding-Box (keeps Figma guides & box razor-clean!)
        if anim in ("polarity_rapid_font_swap", "vector_bbox_masked_rise", "brush_highlight_3font", "tactile_paper_card_slide"):
            continue
        if anim == "before_after_odometer":
            if demo_fill or (assets_dir and assets_dir.is_dir()):
                slot_kinds[bid] = "before_after_cards"
                if demo_fill:
                    queries[f"{bid}__before"] = "casual raw smartphone desk photo everyday coffee mug table"
                    queries[f"{bid}__after"] = "editorial commercial studio lighting camera set dark mood"
            continue
        if anim == "handwritten_script_glow" and str(b.get("arc_role") or "") == "CTA":
            slot_kinds[bid] = "cta_comment_mockup"
            continue

        if PRODUCT_VIDEO_SLOT_RE.search(txt):
            user_vid = _find_user_asset_video(assets_dir, bid)
            if user_vid is not None:
                slot_kinds[bid] = "product_video_card"
                continue
            if demo_fill:
                slot_kinds[bid] = "product_video_card"
                queries[bid] = "luxury commercial product showcase studio photography cinematic lighting"
                continue
            skipped_r200.append({"beat_id": bid, "reason": "R200: requires real product video via --assets or --demo-fill"})
            continue

        if THREE_PHOTOS_SLOT_RE.search(txt):
            user_imgs = _find_user_asset_photos(assets_dir, bid)
            if len(user_imgs) == 3:
                slot_kinds[bid] = "polaroid_fan_3"
                continue
            if demo_fill:
                slot_kinds[bid] = "polaroid_fan_3"
                queries[bid] = "product photography coffee bottle smartphone studio desk shot"
                continue
            skipped_r200.append({"beat_id": bid, "reason": "R200: requires 3 product photos via --assets or --demo-fill"})
            continue

        q = _derive_clip_query(txt)
        if q:
            queries[bid] = q

    clip_hits = _query_clip_subprocess(queries, broll_root)
    used_paths: set[str] = set()
    used_dur = 0.0
    placements: list[dict[str, Any]] = []
    regular_count = 0

    for b in active_beats:
        bid = str(b["beat_id"])
        b_start = float(b["start_s"])
        b_end = min(total_dur, float(b["end_s"]))
        b_dur = max(0.2, b_end - b_start)

        # 1. Floating Product Video Card (B01 or L8 video slot)
        if slot_kinds.get(bid) == "product_video_card":
            user_vid = _find_user_asset_video(assets_dir, bid)
            is_demo = user_vid is None
            chosen_path: str | None = str(user_vid) if user_vid else None
            score = 1.0
            if chosen_path is None:
                cand = next((h for h in clip_hits.get(bid, []) if h["path"] not in used_paths and Path(h["path"]).is_file()), None)
                if cand:
                    chosen_path = cand["path"]
                    score = cand["score"]
            if chosen_path:
                st = round(min(b_end - 0.3, b_start + 0.10), 3)
                placements.append({
                    "beat_id": bid,
                    "mode": "product_video_card",
                    "slot_role": "demo_product_video" if is_demo else "user_product_video",
                    "is_demo_fill": is_demo,
                    "label": "Video Mẫu" if is_demo else "Video Sản Phẩm",
                    "clip_path": chosen_path,
                    "clip_name": Path(chosen_path).name,
                    "clip_score": score,
                    "query": queries.get(bid, "user_asset"),
                    "start_s": st,
                    "end_s": round(b_end, 3),
                    "duration_s": round(b_end - st, 3),
                    "box": {"x": 160, "y": 336, "w": 760, "h": 438, "radius": 24},
                    "j_cut_ms": 0.0,
                })
                used_paths.add(chosen_path)
                used_dur += (b_end - st)
            continue

        # 2. 3 Fanned Polaroid Product Photo Cards (B02 or L8 3-photo slot)
        if slot_kinds.get(bid) == "polaroid_fan_3":
            user_imgs = _find_user_asset_photos(assets_dir, bid)
            is_demo = len(user_imgs) < 3
            card_paths: list[str] = [str(p) for p in user_imgs]
            source_clips: list[str] = []
            if is_demo:
                cache_dir = cards_cache_dir or (SKILL_ROOT / "training" / "_demo_cards")
                cands = [h for h in clip_hits.get(bid, []) if Path(h["path"]).is_file() and h["path"] not in used_paths]
                # Ensure 3 distinct clips (fallback to top hits if needed)
                if len(cands) < 3:
                    cands = [h for h in clip_hits.get(bid, []) if Path(h["path"]).is_file()]
                for c_idx, h in enumerate(cands[:3], start=1):
                    out_jpg = cache_dir / f"{bid}_polaroid_{c_idx}.jpg"
                    if _extract_demo_still(Path(h["path"]), out_jpg, frac=0.25 + 0.18 * c_idx):
                        card_paths.append(str(out_jpg))
                        source_clips.append(Path(h["path"]).name)
                        used_paths.add(h["path"])
            if len(card_paths) >= 3:
                placements.append({
                    "beat_id": bid,
                    "mode": "polaroid_fan_3",
                    "slot_role": "demo_product_photos" if is_demo else "user_product_photos",
                    "is_demo_fill": is_demo,
                    "clip_path": card_paths[0],
                    "card_images": card_paths[:3],
                    "card_captions": ["Ảnh gốc 01", "Ảnh gốc 02", "Ảnh gốc 03"],
                    "source_clips": source_clips,
                    "angles_deg": [-6, 0, 6],
                    "stagger_ms": 140,
                    "start_s": round(b_start, 3),
                    "end_s": round(b_end, 3),
                    "duration_s": round(b_dur, 3),
                    "j_cut_ms": 0.0,
                })
                used_dur += b_dur
            continue

        # 2b. Editorial Before/After Layered Dual-Card (strictly ZERO reuse of B01/B02 clips!)
        if slot_kinds.get(bid) == "before_after_cards":
            cache_dir = cards_cache_dir or (SKILL_ROOT / "training" / "_demo_cards")
            b_img: Path | None = None
            a_img: Path | None = None
            src_b, src_a = "", ""
            if assets_dir and assets_dir.is_dir():
                for ext in (".jpg", ".jpeg", ".png", ".webp"):
                    if b_img is None and (assets_dir / f"{bid}_before{ext}").is_file():
                        b_img = assets_dir / f"{bid}_before{ext}"
                    if a_img is None and (assets_dir / f"{bid}_after{ext}").is_file():
                        a_img = assets_dir / f"{bid}_after{ext}"
            if b_img is None:
                cand_b = next((h for h in clip_hits.get(f"{bid}__before", []) if Path(h["path"]).is_file() and h["path"] not in used_paths), None)
                if cand_b:
                    out_b = cache_dir / f"{bid}_before_unique.jpg"
                    if _extract_demo_still(Path(cand_b["path"]), out_b, frac=0.38):
                        b_img = out_b
                        src_b = Path(cand_b["path"]).name
                        used_paths.add(cand_b["path"])
            if a_img is None:
                cand_a = next((h for h in clip_hits.get(f"{bid}__after", []) if Path(h["path"]).is_file() and h["path"] not in used_paths), None)
                if cand_a:
                    out_a = cache_dir / f"{bid}_after_unique.jpg"
                    if _extract_demo_still(Path(cand_a["path"]), out_a, frac=0.45):
                        a_img = out_a
                        src_a = Path(cand_a["path"]).name
                        used_paths.add(cand_a["path"])
            if b_img and a_img and b_img.is_file() and a_img.is_file():
                placements.append({
                    "beat_id": bid,
                    "mode": "before_after_cards",
                    "slot_role": "before_after_editorial",
                    "is_demo_fill": not bool(assets_dir),
                    "clip_path": str(a_img),
                    "before_image": str(b_img),
                    "after_image": str(a_img),
                    "source_clips": [s for s in (src_b, src_a) if s],
                    "start_s": round(b_start, 3),
                    "end_s": round(b_end, 3),
                    "duration_s": round(b_dur, 3),
                    "j_cut_ms": 0.0,
                })
                used_dur += b_dur
            continue

        # 2c. Social Editorial Comment Box Mockup CTA (replaces repetitive laptop typing strip on B14)
        if slot_kinds.get(bid) == "cta_comment_mockup":
            placements.append({
                "beat_id": bid,
                "mode": "cta_comment_mockup",
                "slot_role": "cta_comment_card",
                "comment_text": "Prompt",
                "clip_path": "",
                "start_s": round(b_start, 3),
                "end_s": round(b_end, 3),
                "duration_s": round(b_dur, 3),
                "j_cut_ms": 0.0,
            })
            used_dur += b_dur
            continue

        # 3. Standard CLIP-matched B-roll (screen_strip / cutaway)
        if bid not in clip_hits:
            continue
        chosen = next((h for h in clip_hits[bid] if h["score"] >= min_score and h["path"] not in used_paths and Path(h["path"]).is_file()), None)
        if not chosen:
            continue
        mode = "screen_strip" if regular_count % 2 == 0 else "cutaway"
        dur_use = b_dur if mode == "screen_strip" else round(min(b_dur, 2.4), 3)
        if used_dur + dur_use > budget_s + 0.8:
            continue
        j_cut_ms = 66.0 if mode == "cutaway" else 0.0
        st = round(max(0.0, b_start - (j_cut_ms / 1000.0)), 3)
        en = round(min(total_dur, b_end if mode == "screen_strip" else (st + dur_use)), 3)
        placements.append({
            "beat_id": bid,
            "mode": mode,
            "clip_path": chosen["path"],
            "clip_name": Path(chosen["path"]).name,
            "clip_score": chosen["score"],
            "query": queries[bid],
            "start_s": st,
            "end_s": en,
            "duration_s": round(en - st, 3),
            "j_cut_ms": j_cut_ms,
        })
        used_paths.add(chosen["path"])
        used_dur += (en - st)
        regular_count += 1

    return {
        "broll_root": str(broll_root),
        "demo_fill": demo_fill,
        "total_duration_s": round(total_dur, 3),
        "broll_coverage_s": round(used_dur, 3),
        "broll_coverage_pct": round(100.0 * used_dur / max(total_dur, 0.1), 1),
        "min_score": min_score,
        "placements": placements,
        "missing_real_assets": skipped_r200,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Query local CLIP B-roll index (via ~/.venvs/footage) with --demo-fill / --assets slot support.")
    ap.add_argument("--beats", required=True, help="Path to beats.json")
    ap.add_argument("--out", required=True, help="Output broll_plan.json path")
    ap.add_argument("--broll-root", default=str(DEFAULT_BROLL_ROOT), help="Local B-roll library root")
    ap.add_argument("--assets", help="Optional directory containing real user/product assets (<beat_id>.mp4, <beat_id>_1..3.jpg)")
    ap.add_argument("--demo-fill", action="store_true", help="Fill empty product video/3-photo slots with high-scoring CLIP demo assets")
    ap.add_argument("--min-score", type=float, default=0.24, help="Minimum CLIP similarity threshold (default 0.24)")
    ap.add_argument("--preview-sample", action="store_true", help="Plan only for the first 15 seconds")
    args = ap.parse_args()

    out_path = Path(args.out)
    beats = json.loads(Path(args.beats).read_text(encoding="utf-8")).get("beats", [])
    plan = build_broll_plan(
        beats,
        broll_root=Path(args.broll_root),
        assets_dir=Path(args.assets) if args.assets else None,
        cards_cache_dir=out_path.parent / "_demo_cards",
        min_score=args.min_score,
        demo_fill=args.demo_fill,
        preview_sample=args.preview_sample,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_path}: {len(plan['placements'])} placement(s), coverage={plan['broll_coverage_pct']}% (demo_fill={args.demo_fill})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
