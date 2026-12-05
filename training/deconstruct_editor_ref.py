#!/usr/bin/env python3
"""Frame- & ms-accurate Editor DNA deconstructor: 100% frame scan, Whisper word-level micro-pauses, audio onset av_sync_offset_ms, 10fps motion strips, and batch Style Pack aggregation."""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "engine"))
from media_probe import probe_media  # noqa: E402


def _quantiles(vals: list[float]) -> dict[str, float]:
    if not vals:
        return {"count": 0, "min": 0.0, "p25": 0.0, "median": 0.0, "p75": 0.0, "max": 0.0}
    arr = np.array(vals, dtype=np.float64)
    return {
        "count": int(len(vals)),
        "min": round(float(np.min(arr)), 1),
        "p25": round(float(np.percentile(arr, 25)), 1),
        "median": round(float(np.percentile(arr, 50)), 1),
        "p75": round(float(np.percentile(arr, 75)), 1),
        "max": round(float(np.max(arr)), 1),
    }


def scan_frames_ms(video_path: Path, *, cut_thresh: float = 26.0, min_shot_ms: float = 350.0) -> dict[str, Any]:
    """Scan 100% of frames to measure exact cut_timestamps_ms, shot_lengths_ms, and motion_burst_ms."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {video_path}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    frame_ms = 1000.0 / max(fps, 1.0)

    diffs: list[float] = []
    hist_diffs: list[float] = []
    prev_gray: np.ndarray | None = None
    prev_hist: np.ndarray | None = None
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok or frame is None:
            break
        small = cv2.resize(frame, (160, 90), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        hist = cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256])
        cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)
        if prev_gray is not None and prev_hist is not None:
            d = float(np.mean(cv2.absdiff(gray, prev_gray)))
            hd = float(1.0 - cv2.compareHist(prev_hist, hist, cv2.HISTCMP_CORREL))
            diffs.append(d)
            hist_diffs.append(max(0.0, hd))
        prev_gray = gray
        prev_hist = hist
        idx += 1
    cap.release()

    total_ms = round(idx * frame_ms, 1)
    if not diffs:
        return {"fps": round(fps, 4), "total_frames": idx, "total_ms": total_ms, "cut_timestamps_ms": [], "shot_lengths_ms": [total_ms], "motion_bursts_ms": [], "peak_motion_ms": []}

    arr_d = np.array(diffs, dtype=np.float64)
    arr_h = np.array(hist_diffs, dtype=np.float64)
    dyn_cut_d = max(cut_thresh, float(np.median(arr_d) + 3.2 * np.std(arr_d)))
    dyn_cut_h = max(0.32, float(np.median(arr_h) + 2.8 * np.std(arr_h)))

    cuts_ms: list[float] = []
    for i in range(len(diffs)):
        t_ms = round((i + 1) * frame_ms, 1)
        if (diffs[i] >= dyn_cut_d or (diffs[i] >= cut_thresh * 0.72 and hist_diffs[i] >= dyn_cut_h)):
            if not cuts_ms or (t_ms - cuts_ms[-1]) >= min_shot_ms:
                cuts_ms.append(t_ms)

    bounds = [0.0, *[c for c in cuts_ms if 200.0 < c < total_ms - 200.0], total_ms]
    shots_ms = [round(bounds[i + 1] - bounds[i], 1) for i in range(len(bounds) - 1)]

    # Measure motion_burst_ms (contiguous spikes of frame-diff above mean + 0.9*std, excluding single-frame hard cut spikes)
    burst_thresh = max(4.0, float(np.median(arr_d) + 0.9 * np.std(arr_d)))
    bursts_ms: list[float] = []
    peak_motion_ms: list[tuple[float, float]] = []
    in_burst = False
    b_start = 0
    b_peak = 0.0
    for i, d in enumerate(diffs):
        if d >= burst_thresh:
            if not in_burst:
                in_burst = True
                b_start = i
                b_peak = d
            else:
                b_peak = max(b_peak, d)
        elif in_burst:
            dur = round((i - b_start) * frame_ms, 1)
            if 100.0 <= dur <= 1800.0:
                bursts_ms.append(dur)
                peak_motion_ms.append((round(b_start * frame_ms, 1), round(b_peak, 2)))
            in_burst = False

    return {
        "fps": round(fps, 4),
        "total_frames": idx,
        "total_ms": total_ms,
        "cut_timestamps_ms": cuts_ms,
        "shot_lengths_ms": shots_ms,
        "motion_bursts_ms": bursts_ms,
        "peak_motion_ms": [p[0] for p in sorted(peak_motion_ms, key=lambda x: x[1], reverse=True)[:8]],
    }


def detect_audio_onsets_ms(video_path: Path, work_dir: Path) -> tuple[Path, list[float]]:
    """Extract 16kHz mono PCM16 WAV and detect sharp audio/SFX transient onsets (ms) via short-time energy flux."""
    work_dir.mkdir(parents=True, exist_ok=True)
    wav_p = work_dir / f"{video_path.stem}_16k.wav"
    proc = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(video_path), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav_p)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, check=False,
    )
    if proc.returncode != 0 or not wav_p.is_file():
        return wav_p, []

    with wave.open(str(wav_p), "rb") as wf:
        pcm = wf.readframes(wf.getnframes())
    sig = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    if len(sig) < 640:
        return wav_p, []

    # High-frequency pre-emphasis emphasizes sharp SFX/consonant transients over bass BGM
    pre = np.diff(sig, prepend=sig[0])
    hop = 320  # 20ms hop @ 16kHz
    n_hops = len(pre) // hop
    env = np.sqrt(np.mean(pre[: n_hops * hop].reshape(n_hops, hop) ** 2, axis=1) + 1e-12)
    flux = np.maximum(0.0, np.diff(env, prepend=env[0]))
    thr = float(np.median(flux) + 2.2 * np.std(flux))
    onsets_ms: list[float] = []
    for i in range(1, len(flux) - 1):
        if flux[i] >= thr and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1]:
            t_ms = round(i * 20.0, 1)
            if not onsets_ms or (t_ms - onsets_ms[-1]) >= 180.0:
                onsets_ms.append(t_ms)
    return wav_p, onsets_ms


def transcribe_words_ms(wav_16k: Path, model: Any) -> list[dict[str, float | str]]:
    """Run Whisper word-level timestamps directly on float32 PCM16 ndarray (bypasses PyAV bug)."""
    if model is None or not wav_16k.is_file():
        return []
    with wave.open(str(wav_16k), "rb") as wf:
        pcm = wf.readframes(wf.getnframes())
    audio_np = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    segs, _ = model.transcribe(audio_np, language="vi", word_timestamps=True, vad_filter=False, condition_on_previous_text=True)
    words: list[dict[str, float | str]] = []
    for seg in segs:
        for w in (getattr(seg, "words", None) or []):
            tok = (getattr(w, "word", "") or "").strip()
            if tok:
                s0 = round(max(0.0, float(getattr(w, "start", 0.0))) * 1000.0, 1)
                s1 = round(max(s0 + 30.0, float(getattr(w, "end", 0.0)) * 1000.0), 1)
                words.append({"word": tok, "start_ms": s0, "end_ms": s1})
    return words


def compute_av_sync_offsets(cuts_ms: list[float], onsets_ms: list[float], window_ms: float = 400.0) -> list[float]:
    """For each visual cut, measure nearest audio onset offset: negative=J-cut/pre-hit SFX, ~0=hard hit, positive=L-cut."""
    if not cuts_ms or not onsets_ms:
        return []
    arr = np.array(onsets_ms, dtype=np.float64)
    offsets: list[float] = []
    for c in cuts_ms:
        idx = int(np.argmin(np.abs(arr - c)))
        diff = float(arr[idx] - c)
        if abs(diff) <= window_ms:
            offsets.append(round(diff, 1))
    return offsets


def export_motion_strip_10fps(video_path: Path, center_ms: float, out_jpg: Path, label: str) -> Path | None:
    """Cut 12 frames @ 10fps (every 100ms across 1.2s window) and compose a labeled horizontal+2-row strip."""
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    start_s = max(0.0, (center_ms - 300.0) / 1000.0)
    frames: list[tuple[int, Image.Image]] = []
    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-ss", f"{start_s:.3f}", "-i", str(video_path),
            "-t", "1.25", "-vf", "fps=10,scale=220:-1",
            str(tdp / "f_%02d.jpg"),
        ]
        subprocess.run(cmd, capture_output=True, timeout=60, check=False)
        imgs = sorted(tdp.glob("f_*.jpg"))[:12]
        for k, fp in enumerate(imgs):
            im = Image.open(fp).convert("RGB")
            frames.append((k * 100, im))
    if not frames:
        return None
    fw, fh = frames[0][1].size
    cols, rows = 6, 2
    pad = 8
    header_h = 34
    canvas = Image.new("RGB", (cols * (fw + pad) + pad, header_h + rows * (fh + 22 + pad) + pad), (14, 15, 20))
    draw = ImageDraw.Draw(canvas)
    try:
        f_title = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 16)
        f_ts = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 13)
    except Exception:
        f_title = f_ts = ImageFont.load_default()
    draw.text((pad, 8), f"{label} | {video_path.name} @ {start_s:.2f}s (10fps / 100ms step)", fill=(248, 250, 252), font=f_title)
    for i, (ms_off, im) in enumerate(frames):
        r, c = divmod(i, cols)
        x = pad + c * (fw + pad)
        y = header_h + r * (fh + 22 + pad)
        canvas.paste(im, (x, y))
        draw.rectangle([x, y + fh, x + fw, y + fh + 20], fill=(24, 26, 34))
        draw.text((x + 6, y + fh + 3), f"+{ms_off}ms ({start_s + ms_off / 1000.0:.2f}s)", fill=(250, 204, 21), font=f_ts)
    canvas.save(out_jpg, quality=88)
    return out_jpg


def export_static_refs(video_paths: list[Path], out_dir: Path, target_count: int = 9) -> list[str]:
    """Extract 8-10 deduplicated static layout keyframes across the cluster into refs/ref_NN.jpg."""
    out_dir.mkdir(parents=True, exist_ok=True)
    candidates: list[tuple[np.ndarray, Image.Image, str]] = []
    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        for v_idx, vp in enumerate(video_paths):
            pr = probe_media(vp)
            dur = max(1.0, float(pr["video_duration_s"]))
            for frac in (0.06, 0.22, 0.42, 0.62, 0.80):
                t = dur * frac
                out_f = tdp / f"c_{v_idx}_{int(frac*100)}.jpg"
                subprocess.run(
                    ["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(vp), "-frames:v", "1", "-vf", "scale=540:-1", str(out_f)],
                    capture_output=True, timeout=30, check=False,
                )
                if out_f.is_file():
                    bgr = cv2.imread(str(out_f))
                    if bgr is None:
                        continue
                    hsv = cv2.cvtColor(cv2.resize(bgr, (128, 128)), cv2.COLOR_BGR2HSV)
                    hist = cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256])
                    cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)
                    # Keep only diverse layouts (histogram correlation < 0.88)
                    if all(cv2.compareHist(hist, prev_h, cv2.HISTCMP_CORREL) < 0.88 for prev_h, _, _ in candidates):
                        candidates.append((hist, Image.open(out_f).convert("RGB"), f"{vp.name}@{t:.1f}s"))
    chosen = candidates[:target_count]
    saved: list[str] = []
    for i, (_, im, _tag) in enumerate(chosen, 1):
        dst = out_dir / f"ref_{i:02d}.jpg"
        im.save(dst, quality=88)
        saved.append(dst.name)
    return saved


def _load_whisper_model(disable_whisper: bool = False) -> Any:
    if disable_whisper:
        return None
    try:
        import faster_whisper
        for m_name in ("large-v3-turbo", "small", "base"):
            for local_only in (True, False):
                try:
                    return faster_whisper.WhisperModel(m_name, device="cpu", compute_type="int8", local_files_only=local_only)
                except Exception as exc:
                    sys.stderr.write(f"[deconstruct] whisper {m_name} local={local_only} skipped: {exc}\n")
    except Exception as exc:
        sys.stderr.write(f"[deconstruct] whisper unavailable: {exc}\n")
    return None


def analyze_single_video(video_path: Path, work_dir: Path, whisper_model: Any) -> dict[str, Any]:
    probe = probe_media(video_path)
    vis = scan_frames_ms(video_path)
    wav_p, onsets_ms = detect_audio_onsets_ms(video_path, work_dir)
    words = transcribe_words_ms(wav_p, whisper_model)

    micro_pauses_ms: list[float] = []
    for i in range(len(words) - 1):
        gap = round(float(words[i + 1]["start_ms"]) - float(words[i]["end_ms"]), 1)
        if 120.0 <= gap <= 950.0:
            micro_pauses_ms.append(gap)

    dur_s = max(0.5, float(probe["video_duration_s"]))
    wps = round(len(words) / dur_s, 2) if words else 0.0
    av_offsets_ms = compute_av_sync_offsets(vis["cut_timestamps_ms"], onsets_ms)

    return {
        "file": video_path.name,
        "format": {"width": probe["width"], "height": probe["height"], "src_fps": probe["src_fps"], "duration_ms": vis["total_ms"]},
        "visual_probe": {"mean_luma": probe["mean_luma"], "fg_bg_contrast": probe["fg_bg_contrast"], "allow_behind_matte": probe["allow_behind_matte"]},
        "cut_timestamps_ms": vis["cut_timestamps_ms"],
        "shot_lengths_ms": vis["shot_lengths_ms"],
        "motion_bursts_ms": vis["motion_bursts_ms"],
        "peak_motion_ms": vis["peak_motion_ms"],
        "audio_onsets_ms": onsets_ms,
        "av_sync_offsets_ms": av_offsets_ms,
        "words_count": len(words),
        "words_per_sec": wps,
        "micro_pauses_ms": micro_pauses_ms,
    }


def run_batch(video_paths: list[Path], style_dir: Path, *, no_whisper: bool = False) -> dict[str, Any]:
    import yaml

    style_dir.mkdir(parents=True, exist_ok=True)
    refs_dir = style_dir / "refs"
    refs_dir.mkdir(parents=True, exist_ok=True)

    model = _load_whisper_model(disable_whisper=no_whisper)
    per_video: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        for vp in video_paths:
            print(f"[deconstruct] analyzing {vp.name} ...", flush=True)
            per_video.append(analyze_single_video(vp, tdp, model))

    all_shots = [x for v in per_video for x in v["shot_lengths_ms"]]
    all_bursts = [x for v in per_video for x in v["motion_bursts_ms"]]
    all_pauses = [x for v in per_video for x in v["micro_pauses_ms"]]
    all_offsets = [x for v in per_video for x in v["av_sync_offsets_ms"]]
    all_wps = [v["words_per_sec"] for v in per_video if v["words_per_sec"] > 0]

    # Export 3 10fps Motion Strips (Hook, Layout Reveal, Signature Motion Burst)
    strips: list[str] = []
    if video_paths:
        v0 = video_paths[0]
        p0 = per_video[0]
        # 1. Hook opening (~500ms)
        s1 = export_motion_strip_10fps(v0, 500.0, refs_dir / "motion_strip_01_hook.jpg", "01 HOOK OPENING")
        if s1:
            strips.append(s1.name)
        # 2. Layout / screen_strip or split-screen reveal (~35% cut of clip 1 or clip 2)
        v_mid = video_paths[min(1, len(video_paths) - 1)]
        p_mid = per_video[min(1, len(per_video) - 1)]
        mid_cuts = [c for c in p_mid["cut_timestamps_ms"] if c >= 4000.0]
        mid_t = mid_cuts[len(mid_cuts) // 3] if mid_cuts else p_mid["format"]["duration_ms"] * 0.35
        s2 = export_motion_strip_10fps(v_mid, mid_t, refs_dir / "motion_strip_02_layout.jpg", "02 LAYOUT REVEAL")
        if s2:
            strips.append(s2.name)
        # 3. Signature transition / text pop-in burst
        v_tr = video_paths[-1]
        p_tr = per_video[-1]
        tr_t = p_tr["peak_motion_ms"][0] if p_tr["peak_motion_ms"] else (p_tr["cut_timestamps_ms"][-2] if len(p_tr["cut_timestamps_ms"]) >= 2 else p_tr["format"]["duration_ms"] * 0.65)
        s3 = export_motion_strip_10fps(v_tr, tr_t, refs_dir / "motion_strip_03_transition.jpg", "03 TRANSITION / TEXT POP")
        if s3:
            strips.append(s3.name)

    static_refs = export_static_refs(video_paths, refs_dir, target_count=9)

    dna = {
        "style_pack": style_dir.name,
        "clips_analyzed": [v["file"] for v in per_video],
        "format_sample": per_video[0]["format"] if per_video else {},
        "shot_len_ms": _quantiles(all_shots),
        "motion_burst_ms": _quantiles(all_bursts),
        "micro_pause_ms": _quantiles(all_pauses),
        "av_sync_offset_ms": _quantiles(all_offsets),
        "speech_rate_wps": round(statistics.mean(all_wps), 2) if all_wps else 0.0,
        "visual_summary": {
            "mean_luma_median": round(statistics.median([v["visual_probe"]["mean_luma"] for v in per_video]), 1) if per_video else 0.0,
            "fg_bg_contrast_median": round(statistics.median([v["visual_probe"]["fg_bg_contrast"] for v in per_video]), 1) if per_video else 0.0,
            "allow_behind_matte_ratio": round(sum(1 for v in per_video if v["visual_probe"]["allow_behind_matte"]) / max(1, len(per_video)), 2),
        },
        "artifacts": {"motion_strips": strips, "static_refs": static_refs, "timeline_ms": "timeline_ms.json"},
    }

    (style_dir / "editor_dna.yaml").write_text(yaml.safe_dump(dna, allow_unicode=True, sort_keys=False), encoding="utf-8")
    (style_dir / "timeline_ms.json").write_text(json.dumps({"style_pack": style_dir.name, "videos": per_video}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return dna


def main() -> int:
    ap = argparse.ArgumentParser(description="Frame- & ms-accurate Editor DNA deconstructor (single or batch Style Pack).")
    ap.add_argument("--input", help="Single reference MP4")
    ap.add_argument("--batch-inputs", nargs="+", help="Multiple reference MP4s for batch Style Pack training")
    ap.add_argument("--out-dir", required=True, help="Output directory (e.g. styles/dviet_dark_tutorial)")
    ap.add_argument("--no-whisper", action="store_true", help="Skip Whisper speech pass (for fast offline tests)")
    args = ap.parse_args()

    inputs: list[Path] = []
    if args.batch_inputs:
        inputs.extend(Path(p) for p in args.batch_inputs)
    if args.input:
        inputs.append(Path(args.input))
    if not inputs:
        raise SystemExit("Provide --input or --batch-inputs")

    dna = run_batch(inputs, Path(args.out_dir), no_whisper=args.no_whisper)
    print(f"Wrote {Path(args.out_dir) / 'editor_dna.yaml'} ({len(inputs)} clips)")
    print(json.dumps({k: dna[k] for k in ("shot_len_ms", "motion_burst_ms", "micro_pause_ms", "av_sync_offset_ms", "speech_rate_wps")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
