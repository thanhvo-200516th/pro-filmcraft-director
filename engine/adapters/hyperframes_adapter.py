#!/usr/bin/env python3
"""HyperFrames Adapter (v13.0): renders ~30% hero motion-graphics alpha `.mov` overlays (ProRes 4444)
via native HyperFrames CLI (`v0.10.15+`), routes remaining standard editorial/subtitle beats to
Playwright (`v12.5.0`), and falls back automatically & transparently per-beat to Playwright whenever
HyperFrames CLI is missing or fails on any beat.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.parse import unquote

SKILL_ROOT = Path(__file__).resolve().parents[2]
ENGINE_DIR = SKILL_ROOT / "engine"
OVERLAY_RENDERER_PY = ENGINE_DIR / "overlay_renderer.py"

# ~30-35% high-craft hero/motion-graphics styles allocated to HyperFrames ProRes 4444 alpha overlays
HYPERFRAMES_MOTION_STYLES: frozenset[str] = frozenset({
    "polarity_rapid_font_swap",
    "vector_bbox_masked_rise",
    "brush_highlight_3font",
    "smoky_halo_ink_sweep",
    "handwritten_script_glow",
})

_FILE_URI_RE = re.compile(r"file:///[^'\"()\s<>]+")


def detect_hyperframes_cli() -> tuple[str | None, str]:
    """Return (cli_path, status_reason). Checks HYPERFRAMES_BIN, PATH (`hyperframes`), and ~/.local/bin/hyperframes."""
    cand = os.environ.get("HYPERFRAMES_BIN") or shutil.which("hyperframes")
    if not cand:
        local_bin = Path.home() / ".local" / "bin" / "hyperframes"
        if local_bin.is_file():
            cand = str(local_bin)
    if not cand:
        return None, "hyperframes CLI not installed on PATH (set HYPERFRAMES_BIN or install via npm: `npm i -g hyperframes`)"
    p = Path(cand)
    if not p.is_file():
        return None, f"HYPERFRAMES_BIN points to missing file: {cand}"
    try:
        pr = subprocess.run([str(p), "--version"], capture_output=True, text=True, timeout=10, check=False)
        if pr.returncode != 0:
            return None, f"hyperframes CLI unhealthy (exit={pr.returncode}): {(pr.stderr or pr.stdout).strip()[:160]}"
        ver = (pr.stdout or pr.stderr).strip().splitlines()[0] if (pr.stdout or pr.stderr).strip() else "unknown"
        return str(p), f"ready ({ver})"
    except Exception as exc:
        return None, f"hyperframes CLI check failed: {exc}"


def build_hyperframes_composition(
    beat: dict[str, Any],
    html_str: str,
    comp_dir: Path,
    *,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
) -> dict[str, Any]:
    """Wrap a deterministic beat HTML document into a native HyperFrames v0.10+ composition directory.

    - Rewrites all `file:///...` font and local image URIs into relative `assets/local/...` symlinks
      so HyperFrames' local HTTP server loads every font and image with zero browser security errors.
    - Declares `#root` with `data-composition-id`, `data-start`, `data-duration`, `data-width`,
      `data-height`, and `data-fps` attributes on a transparent canvas.
    - Registers a zero-CDN deterministic timeline controller on `window.__timelines[comp_id]` that
      drives `window.__setTimeMs(t * 1000)` on every frame seek.
    """
    comp_id = str(beat.get("beat_id") or "beat")
    dur = float(beat.get("duration_s") or 0.0)
    if dur <= 0.0:
        dur = float(beat.get("end_s", 2.0)) - float(beat.get("start_s", 0.0))
    dur = max(0.2, round(dur, 3))

    if comp_dir.exists():
        shutil.rmtree(comp_dir)
    assets_local = comp_dir / "assets" / "local"
    assets_local.mkdir(parents=True, exist_ok=True)

    uri_map: dict[str, str] = {}
    used_names: set[str] = set()

    def _rewrite_uri(match: re.Match[str]) -> str:
        raw_uri = match.group(0)
        if raw_uri in uri_map:
            return uri_map[raw_uri]
        local_path = Path(unquote(raw_uri.removeprefix("file://")))
        if not local_path.is_file():
            return raw_uri
        name = local_path.name
        stem, suffix = local_path.stem, local_path.suffix
        idx = 1
        while name in used_names:
            name = f"{stem}_{idx}{suffix}"
            idx += 1
        used_names.add(name)
        dst = assets_local / name
        dst.symlink_to(local_path.resolve())
        rel = f"assets/local/{name}"
        uri_map[raw_uri] = rel
        return rel

    rewritten_html = _FILE_URI_RE.sub(_rewrite_uri, html_str)

    body_open = "<body>"
    body_close = "</body>"
    if body_open not in rewritten_html or body_close not in rewritten_html:
        raise ValueError(f"Beat {comp_id} HTML missing <body>...</body> tags")

    i0 = rewritten_html.index(body_open) + len(body_open)
    i1 = rewritten_html.rindex(body_close)
    inner = rewritten_html[i0:i1]

    bridge_script = f"""
<script>
(function() {{
  const DUR = {dur:.3f};
  let cur = 0;
  window.__timelines = window.__timelines || {{}};
  const tl = {{
    _paused: true,
    duration() {{ return DUR; }},
    totalDuration() {{ return DUR; }},
    pause() {{ this._paused = true; return this; }},
    paused(v) {{ if (v !== undefined) {{ this._paused = !!v; return this; }} return this._paused; }},
    time(t) {{
      if (t !== undefined) {{
        cur = Math.max(0, Math.min(DUR, Number(t) || 0));
        if (typeof window.__setTimeMs === 'function') window.__setTimeMs(cur * 1000);
        return this;
      }}
      return cur;
    }},
    seek(t) {{ return this.time(t); }},
    progress(p) {{
      if (p !== undefined) return this.time((Number(p) || 0) * DUR);
      return DUR > 0 ? cur / DUR : 0;
    }},
    totalProgress(p) {{ return this.progress(p); }},
  }};
  window.__timelines[{json.dumps(comp_id)}] = tl;
  tl.seek(0);
}})();
</script>
"""
    root_open = (
        f'\n<div id="root" data-composition-id="{comp_id}" data-start="0" '
        f'data-duration="{dur:.3f}" data-width="{int(width)}" data-height="{int(height)}" '
        f'data-fps="{int(fps)}" style="position:relative;width:{int(width)}px;'
        f'height:{int(height)}px;overflow:hidden;background:transparent;">\n'
    )
    wrapped = rewritten_html[:i0] + root_open + inner + "\n</div>\n" + bridge_script + rewritten_html[i1:]
    index_p = comp_dir / "index.html"
    index_p.write_text(wrapped, encoding="utf-8")

    return {
        "comp_id": comp_id,
        "comp_dir": str(comp_dir),
        "index_html": str(index_p),
        "duration_s": dur,
        "fps": int(fps),
        "rewritten_assets": len(uri_map),
    }


def _run_playwright_fallback(
    *,
    beats_path: Path,
    overlay_dir: Path,
    probe_path: Path | None = None,
    broll_plan_path: Path | None = None,
    events_out: Path | None = None,
    style: str = "editorial_pinterest",
    preview_sample: bool = False,
    only_beats: str | None = None,
    use_real_paper_bg: bool = True,
    fps: int = 30,
    alpha_codec: str = "qtrle",
) -> dict[str, Any]:
    cmd = [
        sys.executable, str(OVERLAY_RENDERER_PY),
        "--beats", str(beats_path),
        "--style", style,
        "--overlay-dir", str(overlay_dir),
        "--fps", str(int(fps)),
        "--alpha-codec", alpha_codec,
    ]
    if probe_path and probe_path.is_file():
        cmd.extend(["--probe", str(probe_path)])
    if broll_plan_path and broll_plan_path.is_file():
        cmd.extend(["--broll-plan", str(broll_plan_path)])
    if events_out:
        cmd.extend(["--events-out", str(events_out)])
    if preview_sample:
        cmd.append("--preview-sample")
    if only_beats:
        cmd.extend(["--only-beats", only_beats])
    if use_real_paper_bg:
        cmd.append("--use-real-paper-bg")

    pr = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600, check=False)
    if pr.returncode != 0:
        raise RuntimeError(f"Playwright fallback failed: {(pr.stderr or pr.stdout).strip()[-500:]}")
    try:
        return json.loads(pr.stdout.strip())
    except Exception:
        return {"raw_stdout": pr.stdout.strip()[-300:]}


def select_hyperframes_beats(
    beats: list[dict[str, Any]],
    *,
    hf_styles: frozenset[str] = HYPERFRAMES_MOTION_STYLES,
    hf_all: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Partition beats into (hyperframes_targets, playwright_standard_targets)."""
    if hf_all:
        return list(beats), []
    hf_targets: list[dict[str, Any]] = []
    pw_targets: list[dict[str, Any]] = []
    for b in beats:
        st_name = str(b.get("text_anim_style") or "").strip()
        if st_name in hf_styles:
            hf_targets.append(b)
        else:
            pw_targets.append(b)
    return hf_targets, pw_targets


def render_overlays_with_fallback(
    *,
    beats_path: Path,
    overlay_dir: Path,
    probe_path: Path | None = None,
    broll_plan_path: Path | None = None,
    events_out: Path | None = None,
    report_out: Path | None = None,
    style: str = "editorial_pinterest",
    preview_sample: bool = False,
    only_beats: str | None = None,
    use_real_paper_bg: bool = True,
    fps: int = 30,
    alpha_codec: str = "qtrle",
    hf_styles: frozenset[str] = HYPERFRAMES_MOTION_STYLES,
    hf_all: bool = False,
    skip_if_existing: bool = False,
    force_fallback: bool = False,
) -> dict[str, Any]:
    """Render ~30% hero motion-graphics beats via HyperFrames CLI (`--format mov` ProRes 4444 alpha),
    render remaining standard beats via Playwright `v12.5.0`, and automatically fall back per-beat
    to Playwright whenever HyperFrames CLI is unavailable or fails.
    """
    overlay_dir.mkdir(parents=True, exist_ok=True)
    hf_bin, hf_reason = (None, "forced fallback for testing") if force_fallback else detect_hyperframes_cli()

    doc = json.loads(beats_path.read_text(encoding="utf-8"))
    beats = [b for b in (doc.get("beats") or []) if not preview_sample or float(b.get("start_s", 0.0)) < 15.0]
    if only_beats:
        wanted = {x.strip().upper() for x in only_beats.split(",") if x.strip()}
        beats = [b for b in beats if str(b.get("beat_id", "")).upper() in wanted]

    hf_targets, pw_targets = select_hyperframes_beats(beats, hf_styles=hf_styles, hf_all=hf_all)
    hf_target_ids = [str(b["beat_id"]) for b in hf_targets]
    pw_standard_ids = [str(b["beat_id"]) for b in pw_targets]

    broll_by_beat: dict[str, dict[str, Any]] = {}
    if broll_plan_path and broll_plan_path.is_file():
        for p in (json.loads(broll_plan_path.read_text(encoding="utf-8")).get("placements") or []):
            broll_by_beat[str(p.get("beat_id"))] = p

    hf_rendered_ids: list[str] = []
    hf_rendered_files: list[str] = []
    fallback_ids: list[str] = []
    fallback_reasons: dict[str, str] = {}
    per_beat_backend: dict[str, str] = {}

    if hf_bin is None:
        if hf_target_ids:
            sys.stderr.write(f"[hyperframes_adapter] FALLBACK -> playwright_v12.5 | beats={','.join(hf_target_ids)} | reason: {hf_reason}\n")
        else:
            sys.stderr.write(f"[hyperframes_adapter] FALLBACK -> playwright_v12.5 | reason: {hf_reason}\n")
        for bid in hf_target_ids:
            fallback_ids.append(bid)
            fallback_reasons[bid] = hf_reason
            per_beat_backend[bid] = "playwright_v12.5 (fallback)"
    elif hf_targets:
        if str(ENGINE_DIR) not in sys.path:
            sys.path.insert(0, str(ENGINE_DIR))
        import overlay_renderer as ov  # noqa: E402

        face_box_1080 = None
        if probe_path and probe_path.is_file():
            probe_doc = json.loads(probe_path.read_text(encoding="utf-8"))
            fb = probe_doc.get("face_box")
            if isinstance(fb, dict) and probe_doc.get("width") and probe_doc.get("height"):
                sx = 1080.0 / float(probe_doc["width"])
                sy = 1920.0 / float(probe_doc["height"])
                face_box_1080 = {
                    "x": int(round(fb["x"] * sx)),
                    "y": int(round(fb["y"] * sy)),
                    "w": int(round(fb["w"] * sx)),
                    "h": int(round(fb["h"] * sy)),
                    "crown_y": int(round(fb.get("crown_y", fb["y"]) * sy)),
                }

        hf_proj_dir = (report_out.parent if report_out else overlay_dir.parent) / "hyperframes_compositions"
        hf_proj_dir.mkdir(parents=True, exist_ok=True)

        for b in hf_targets:
            bid = str(b["beat_id"])
            out_mov = overlay_dir / f"{bid}.mov"
            b_dir = hf_proj_dir / bid
            try:
                html_str = ov.build_beat_html(
                    b,
                    style_name=style,
                    face_box=face_box_1080,
                    use_real_paper_bg=use_real_paper_bg,
                    broll_placement=broll_by_beat.get(bid),
                )
                build_hyperframes_composition(b, html_str, b_dir, fps=fps)
                tmp_mov = b_dir / f"{bid}.hf.mov"
                pr_hf = subprocess.run(
                    [
                        hf_bin, "render", str(b_dir),
                        "--output", str(tmp_mov),
                        "--format", "mov",
                        "--fps", str(int(fps)),
                        "--quality", "looks",
                    ],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240, check=False,
                )
                if pr_hf.returncode != 0 or not tmp_mov.is_file() or tmp_mov.stat().st_size < 1024:
                    err_msg = (pr_hf.stderr or pr_hf.stdout).strip()[:240]
                    raise RuntimeError(f"hyperframes render failed on {bid}: {err_msg}")
                shutil.move(str(tmp_mov), str(out_mov))
                hf_rendered_ids.append(bid)
                hf_rendered_files.append(str(out_mov))
                per_beat_backend[bid] = "hyperframes"
            except Exception as exc:
                msg = str(exc)
                fallback_ids.append(bid)
                fallback_reasons[bid] = msg
                per_beat_backend[bid] = "playwright_v12.5 (fallback)"
                sys.stderr.write(f"[hyperframes_adapter] FALLBACK -> playwright_v12.5 | beat={bid} | reason: {msg}\n")

    # Render standard editorial beats + any failed HyperFrames fallback beats via Playwright v12.5
    pw_needed_ids: list[str] = []
    reused_pw_ids: list[str] = []
    for bid in pw_standard_ids + fallback_ids:
        if bid not in per_beat_backend:
            per_beat_backend[bid] = "playwright_v12.5 (standard)"
        cand = overlay_dir / f"{bid}.mov"
        if skip_if_existing and cand.is_file() and cand.stat().st_size > 1024:
            reused_pw_ids.append(bid)
        else:
            pw_needed_ids.append(bid)

    pw_result: dict[str, Any] | None = None
    if pw_needed_ids:
        pw_result = _run_playwright_fallback(
            beats_path=beats_path,
            overlay_dir=overlay_dir,
            probe_path=probe_path,
            broll_plan_path=broll_plan_path,
            events_out=events_out,
            style=style,
            preview_sample=preview_sample,
            only_beats=",".join(pw_needed_ids),
            use_real_paper_bg=use_real_paper_bg,
            fps=fps,
            alpha_codec=alpha_codec,
        )

    total_beats = len(beats)
    fallback_triggered = bool(fallback_ids) or (hf_bin is None)
    if hf_rendered_ids and (pw_standard_ids or fallback_ids):
        actual_backend = "hybrid_hyperframes+playwright"
    elif hf_rendered_ids:
        actual_backend = "hyperframes"
    else:
        actual_backend = "playwright_v12.5"

    report: dict[str, Any] = {
        "requested_backend": "hyperframes",
        "hyperframes_bin": hf_bin,
        "hyperframes_status": hf_reason,
        "actual_backend": actual_backend,
        "fallback_triggered": fallback_triggered,
        "fallback_reason": (
            hf_reason if hf_bin is None else "; ".join(f"{k}: {v}" for k, v in fallback_reasons.items())
        ),
        "total_beats": total_beats,
        "hyperframes_target_beats": hf_target_ids,
        "hyperframes_rendered_beats": hf_rendered_ids,
        "hyperframes_ratio_pct": round((100.0 * len(hf_rendered_ids) / total_beats), 1) if total_beats else 0.0,
        "playwright_standard_beats": pw_standard_ids,
        "fallback_beats": fallback_ids,
        "fallback_reasons": fallback_reasons,
        "reused_existing_overlays": len(reused_pw_ids),
        "per_beat_backend": {str(b["beat_id"]): per_beat_backend.get(str(b["beat_id"]), "unknown") for b in beats},
        "rendered_files": hf_rendered_files,
        "overlay_dir": str(overlay_dir),
    }
    if pw_result is not None:
        report["playwright_result"] = pw_result

    rep_p = report_out or (overlay_dir.parent / "hyperframes_adapter_report.json")
    rep_p.parent.mkdir(parents=True, exist_ok=True)
    rep_p.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report["report_path"] = str(rep_p)
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="HyperFrames Adapter (v13.0): ~30%% hero motion beats via HyperFrames ProRes 4444 + automatic Playwright v12.5.0 fallback.")
    ap.add_argument("--beats", required=True, help="Path to beats.json")
    ap.add_argument("--overlay-dir", required=True, help="Output directory for <beat_id>.mov alpha overlays")
    ap.add_argument("--probe", help="Optional probe.json for face_box clearance")
    ap.add_argument("--broll-plan", help="Optional broll_plan.json")
    ap.add_argument("--events-out", help="Optional visual_events.json output path")
    ap.add_argument("--report-out", help="Optional hyperframes_adapter_report.json path")
    ap.add_argument("--style", default="editorial_pinterest", help="Style Pack name")
    ap.add_argument("--preview-sample", action="store_true", help="Render only beats starting before 15.0s")
    ap.add_argument("--only-beats", help="Comma-separated beat IDs")
    ap.add_argument("--hf-styles", help="Optional comma-separated override of text_anim_style names routed to HyperFrames")
    ap.add_argument("--hf-all", action="store_true", help="Route 100%% of beats to HyperFrames (with automatic fallback on error)")
    ap.add_argument("--use-real-paper-bg", action="store_true", help="Keep Polarity Cut transparent for Paper 1.mp4")
    ap.add_argument("--fps", type=int, default=30, help="Overlay FPS (default 30)")
    ap.add_argument("--alpha-codec", default="qtrle", choices=("qtrle", "prores"), help="Playwright fallback alpha codec")
    ap.add_argument("--skip-if-existing", action="store_true", help="Reuse existing standard/fallback B*.mov files if present")
    ap.add_argument("--force-fallback", action="store_true", help="Force Playwright fallback (for deterministic testing)")
    args = ap.parse_args()

    styles_set = (
        frozenset(s.strip() for s in args.hf_styles.split(",") if s.strip())
        if args.hf_styles
        else HYPERFRAMES_MOTION_STYLES
    )
    res = render_overlays_with_fallback(
        beats_path=Path(args.beats),
        overlay_dir=Path(args.overlay_dir),
        probe_path=Path(args.probe) if args.probe else None,
        broll_plan_path=Path(args.broll_plan) if args.broll_plan else None,
        events_out=Path(args.events_out) if args.events_out else None,
        report_out=Path(args.report_out) if args.report_out else None,
        style=args.style,
        preview_sample=args.preview_sample,
        only_beats=args.only_beats,
        use_real_paper_bg=args.use_real_paper_bg,
        fps=args.fps,
        alpha_codec=args.alpha_codec,
        hf_styles=styles_set,
        hf_all=args.hf_all,
        skip_if_existing=args.skip_if_existing,
        force_fallback=args.force_fallback,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
