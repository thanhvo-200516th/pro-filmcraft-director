#!/usr/bin/env python3
"""ec_render_smart.py — Smart EffectCraft MP4 render wrapper with VRAM guard & Vulkan OOM auto-fallback.

Features:
  - Accepts EITHER a `.jsx` scene script (delegates build+render to `ec_build_saas.py`)
    OR an existing `.ecproj` project file (opens and renders directly via EffectCraft RPC).
  - `--backend auto` (default): probes free NVIDIA VRAM via `nvidia-smi` before rendering.
    If free VRAM < `--min-vram-mb` (default 3200 MB, or 4800 MB with `--4k`), selects `cpu`
    upfront and logs the exact reason.
  - Automatic OOM recovery: if a `gpu` render fails with Vulkan OOM / device failure / timeout,
    cleanly retries once on `cpu` instead of crashing mid-job.
  - CPU thread tuning (`RAYON_NUM_THREADS` / `OMP_NUM_THREADS`) + `ffprobe` verification.

CLI Usage:
    # From .jsx scene script (auto GPU/CPU selection + OOM retry)
    python3 ec_render_smart.py scene.jsx --out out.ecproj --render out.mp4 --comp MAIN --backend auto

    # From existing .ecproj file directly
    python3 ec_render_smart.py project.ecproj --render out.mp4 --comp MAIN --backend auto

    # Probe GPU VRAM decision without rendering
    python3 ec_render_smart.py --probe-only
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
BUILD_SCRIPT = SCRIPT_DIR / "ec_build_saas.py"
DEFAULT_MIN_VRAM_MB = 3200
DEFAULT_1080P60_MIN_VRAM_MB = 3800
DEFAULT_4K_MIN_VRAM_MB = 4800
DEFAULT_4K60_MIN_VRAM_MB = 5600
OOM_SIGNATURES = (
    "out of memory",
    "gpu declined",
    "device failure",
    "vk_error_out_of_device_memory",
    "vulkan",
    "timeout",
)


def resolve_min_vram_mb(
    is_4k: bool = False,
    fps: int = 30,
    min_vram_override: int | None = None,
) -> int:
    """Compute dynamic VRAM threshold (MB) by resolution and FPS:
    1080p30=3200, 1080p60=3800, 4k30=4800, 4k60=5600.
    """
    if min_vram_override is not None:
        return min_vram_override
    if is_4k:
        return DEFAULT_4K60_MIN_VRAM_MB if fps >= 60 else DEFAULT_4K_MIN_VRAM_MB
    return DEFAULT_1080P60_MIN_VRAM_MB if fps >= 60 else DEFAULT_MIN_VRAM_MB


def probe_gpu_vram() -> dict[str, Any]:
    """Query NVIDIA GPU memory via nvidia-smi. Never raises."""
    smi = shutil.which("nvidia-smi")
    if not smi:
        return {"available": False, "reason": "nvidia-smi_not_found"}
    try:
        proc = subprocess.run(
            [
                smi,
                "--query-gpu=name,memory.total,memory.used,memory.free,utilization.gpu",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=5,
        encoding="utf-8", errors="replace")
        if proc.returncode != 0 or not proc.stdout.strip():
            return {
                "available": False,
                "reason": f"nvidia-smi_error_{proc.returncode}",
                "stderr": proc.stderr.strip(),
            }
        line = proc.stdout.strip().splitlines()[0]
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 5:
            return {"available": False, "reason": "unexpected_nvidia_smi_output", "raw": line}
        return {
            "available": True,
            "name": parts[0],
            "total_mb": int(float(parts[1])),
            "used_mb": int(float(parts[2])),
            "free_mb": int(float(parts[3])),
            "util_pct": int(float(parts[4])),
        }
    except Exception as exc:
        return {"available": False, "reason": f"probe_exception: {exc}"}


WASM_PLUGIN_MARKERS = (
    "plugineverything.deepglow",
    "videocopilot.opticalflares",
    "videocopilot.saber",
    "videocopilot.twitch",
)


def probe_ecproj_metadata(ecproj_path: Path, comp_name: str = "MAIN") -> dict[str, Any]:
    """Read comp FPS, resolution, and WASM plugin count directly from a JSON .ecproj."""
    info: dict[str, Any] = {
        "detected": False,
        "fps": None,
        "width": None,
        "height": None,
        "is_4k": False,
        "wasm_instances": 0,
        "wasm_plugins_used": [],
    }
    if not ecproj_path.is_file() or ecproj_path.suffix.lower() != ".ecproj":
        return info
    try:
        raw = ecproj_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return info

    used: list[str] = []
    total_inst = 0
    for marker in WASM_PLUGIN_MARKERS:
        cnt = raw.count(marker)
        if cnt > 0:
            used.append(marker)
            total_inst += cnt
    info["wasm_instances"] = total_inst
    info["wasm_plugins_used"] = used

    try:
        data = json.loads(raw)
    except Exception:
        return info

    items = data.get("items") if isinstance(data, dict) else None
    target_kind: dict[str, Any] | None = None
    if isinstance(items, dict):
        # Match requested comp name first, else fall back to activeComp
        for it in items.values():
            if isinstance(it, dict) and it.get("name") == comp_name:
                k = it.get("kind")
                if isinstance(k, dict) and k.get("type") == "Comp":
                    target_kind = k
                    break
        if target_kind is None and data.get("activeComp") is not None:
            ac = items.get(str(data["activeComp"]))
            if isinstance(ac, dict) and isinstance(ac.get("kind"), dict):
                target_kind = ac["kind"]

    if target_kind is not None:
        w = int(target_kind.get("width") or 0)
        h = int(target_kind.get("height") or 0)
        fr = target_kind.get("frame_rate")
        fps_val: int | None = None
        if isinstance(fr, dict) and fr.get("num"):
            den = float(fr.get("den") or 1)
            fps_val = int(round(float(fr["num"]) / max(1e-6, den)))
        elif isinstance(fr, (int, float)) and fr > 0:
            fps_val = int(round(float(fr)))
        info["detected"] = True
        info["width"] = w or None
        info["height"] = h or None
        info["fps"] = fps_val
        info["is_4k"] = (w >= 3840 or h >= 2160)
    return info


def choose_backend(
    requested: str,
    min_vram_mb: int,
    *,
    fps: int = 30,
    wasm_instances: int = 0,
) -> tuple[str, str, dict[str, Any]]:
    """Return (selected_backend, decision_reason, gpu_info)."""
    gpu = probe_gpu_vram()
    if requested in ("cpu", "gpu"):
        return requested, f"explicit_flag_{requested}", gpu
    if fps >= 60 and wasm_instances >= 2:
        return (
            "cpu",
            f"wasm_heavy_60fps_avoids_gpu_readback_stall (fps={fps}, wasm_instances={wasm_instances})",
            gpu,
        )
    if not gpu.get("available"):
        return "cpu", f"no_nvidia_gpu ({gpu.get('reason')})", gpu
    free_mb = int(gpu["free_mb"])
    if free_mb < min_vram_mb:
        return (
            "cpu",
            f"free_vram_{free_mb}MB_below_threshold_{min_vram_mb}MB (gpu_used={gpu['used_mb']}MB/{gpu['total_mb']}MB)",
            gpu,
        )
    return (
        "gpu",
        f"free_vram_{free_mb}MB_meets_threshold_{min_vram_mb}MB ({gpu['name']})",
        gpu,
    )


def optimal_cpu_threads(override: int | None = None) -> int:
    if override is not None and override > 0:
        return override
    cores = os.cpu_count() or 4
    # Leave 2 threads headroom on multi-core desktops to avoid UI lockup
    return max(2, cores - 2) if cores >= 6 else max(1, cores)


def tuned_env(backend: str, threads: int) -> dict[str, str]:
    env = dict(os.environ)
    if backend == "cpu":
        env["RAYON_NUM_THREADS"] = str(threads)
        env["OMP_NUM_THREADS"] = str(threads)
        env["OPENBLAS_NUM_THREADS"] = str(threads)
    return env


def ffprobe_video(path: Path) -> dict[str, Any] | None:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe or not path.is_file():
        return None
    proc = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration,size",
            "-show_entries",
            "stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=15,
    encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        return None
    try:
        data = json.loads(proc.stdout)
        fmt = data.get("format", {})
        streams = data.get("streams", [])
        v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
        a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
        return {
            "duration_s": round(float(fmt.get("duration", 0)), 3),
            "size_bytes": int(fmt.get("size", 0)),
            "video": v_stream,
            "audio": a_stream,
        }
    except Exception:
        sys.stderr.write("[ec_render_smart] ignored exception at line 266\n")
        return None


def looks_like_oom(text: str) -> bool:
    low = text.lower()
    return any(sig in low for sig in OOM_SIGNATURES)


def _render_from_jsx(
    scene_jsx: Path,
    out_ecproj: Path,
    render_mp4: Path,
    comp: str,
    backend: str,
    threads: int,
    extra_args: list[str],
) -> tuple[bool, dict[str, Any], str]:
    cmd = [
        sys.executable,
        str(BUILD_SCRIPT),
        str(scene_jsx),
        "--out",
        str(out_ecproj),
        "--comp",
        comp,
        "--backend",
        backend,
        "--render",
        str(render_mp4),
        *extra_args,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, env=tuned_env(backend, threads), timeout=600, encoding="utf-8", errors="replace")
    raw = (proc.stdout or "") + "\n" + (proc.stderr or "")
    parsed: dict[str, Any] = {}
    try:
        parsed = json.loads(proc.stdout)
    except Exception:
        parsed = {"ok": False, "error": raw.strip()[-1000:]}
    ok = proc.returncode == 0 and bool(parsed.get("ok")) and render_mp4.is_file()
    return ok, parsed, raw


def _render_from_ecproj(
    ecproj_path: Path,
    render_mp4: Path,
    comp: str,
    backend: str,
    threads: int,
    display: str | None,
    timeout_s: float = 900.0,
) -> tuple[bool, dict[str, Any], str]:
    """Open an existing .ecproj in isolated headless EffectCraft and render via non-blocking queue."""
    if str(SCRIPT_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPT_DIR))
    import ec_build_saas  # noqa: E402

    workdir = Path(tempfile.mkdtemp(prefix="ec_smart_render_"))
    ec_workdir = workdir / "ec"
    log_path = ec_workdir / "effectcraft.log"
    render_mp4.parent.mkdir(parents=True, exist_ok=True)
    if render_mp4.exists():
        render_mp4.unlink()

    warnings: list[str] = []
    # Symlink host WASM Plug-ins into isolated XDG_CONFIG_HOME BEFORE launching EffectCraft
    plugins_dir = ec_build_saas.prepare_isolated_plugins(ec_workdir, warnings=warnings)

    # Apply CPU thread env temporarily in current process for spawned EffectCraft
    prev_env = {k: os.environ.get(k) for k in ("RAYON_NUM_THREADS", "OMP_NUM_THREADS")}
    if backend == "cpu":
        os.environ["RAYON_NUM_THREADS"] = str(threads)
        os.environ["OMP_NUM_THREADS"] = str(threads)

    try:
        with ec_build_saas.Craft("effectcraft", ec_workdir, display=display) as app:
            # Load WASM plugins BEFORE opening the .ecproj so plugin effects resolve cleanly
            wasm_plugins = ec_build_saas.load_wasm_plugins(app, plugins_dir, warnings=warnings)
            app.cmd("file.open", {"path": str(ecproj_path)})
            active_comp = ec_build_saas.resolve_comp_and_open(app, comp, warnings)
            app.cmd("render.backend", {"backend": backend})
            app.cmd(
                "renderQueue.add",
                {"comp": active_comp, "format": "h264", "output": str(render_mp4)},
            )
            app.cmd("renderQueue.render", {"wait": False})
            deadline = time.monotonic() + float(timeout_s)
            while time.monotonic() < deadline:
                time.sleep(2.0)
                rq = app.cmd("renderQueue.list", {})
                items = rq.get("items", rq) if isinstance(rq, dict) else rq
                if isinstance(items, list) and items:
                    last = items[-1]
                    st = str(last.get("status", "")).lower()
                    if st in ("done", "finished", "completed", "complete"):
                        break
                    if st in ("failed", "error", "stopped", "cancelled", "canceled"):
                        raise RuntimeError(f"renderQueue failed: {last}")
                elif isinstance(rq, dict) and not rq.get("rendering", True) and render_mp4.is_file():
                    break
            else:
                raise RuntimeError(f"renderQueue timed out after {int(timeout_s)}s")
        tail = ec_build_saas.tail_file(log_path) or ""
        shutil.rmtree(workdir, ignore_errors=True)
        return (
            render_mp4.is_file(),
            {
                "ok": render_mp4.is_file(),
                "project": str(ecproj_path),
                "comp": active_comp,
                "wasm_plugins": wasm_plugins,
                "warnings": warnings,
            },
            tail,
        )
    except Exception as exc:
        tail = ec_build_saas.tail_file(log_path) or ""
        shutil.rmtree(workdir, ignore_errors=True)
        return False, {"ok": False, "error": str(exc), "log_tail": tail, "warnings": warnings}, f"{exc}\n{tail}"
    finally:
        for k, v in prev_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Smart EffectCraft MP4 render wrapper with VRAM check and Vulkan OOM auto-fallback."
    )
    ap.add_argument("input", nargs="?", help="Path to scene `.jsx` OR existing `.ecproj`")
    ap.add_argument("--out", default=None, help="Output `.ecproj` path (required when input is `.jsx`)")
    ap.add_argument("--render", default=None, help="Output `.mp4` path")
    ap.add_argument("--comp", default="MAIN", help="Target composition name (default: MAIN)")
    ap.add_argument(
        "--backend",
        choices=["auto", "gpu", "cpu"],
        default="auto",
        help="Render backend strategy (default: auto)",
    )
    ap.add_argument(
        "--min-vram-mb",
        type=int,
        default=None,
        help=(
            f"Minimum free GPU VRAM (MB) required for GPU render "
            f"(default: 1080p30={DEFAULT_MIN_VRAM_MB}, 1080p60={DEFAULT_1080P60_MIN_VRAM_MB}, "
            f"4k={DEFAULT_4K_MIN_VRAM_MB}, 4k60={DEFAULT_4K60_MIN_VRAM_MB})"
        ),
    )
    ap.add_argument("--4k", dest="is_4k", action="store_true", help="Use 4K VRAM threshold (4800 MB at 30fps, 5600 MB at 60fps)")
    ap.add_argument(
        "--fps",
        type=int,
        choices=[30, 60],
        default=30,
        help="Target composition FPS for dynamic VRAM threshold (30 or 60, default: 30)",
    )
    ap.add_argument(
        "--quality",
        choices=["draft", "studio"],
        default="studio",
        help="Quality preset forwarded to ec_build_saas.py (default: studio)",
    )
    ap.add_argument("--threads", type=int, default=None, help="CPU thread count override for CPU render")
    ap.add_argument("--qa-frames", default="", help="Optional QA frame timestamps forwarded to ec_build_saas.py")
    ap.add_argument("--qa-per-scene", action="store_true", help="Forwarded to ec_build_saas.py")
    ap.add_argument("--vo-timeline", default=None, help="Optional VO timeline.jsx forwarded to ec_build_saas.py")
    ap.add_argument("--sfx-timeline", default=None, help="Optional SFX sfx_timeline.jsx forwarded to ec_build_saas.py")
    ap.add_argument("--transpile", choices=["auto", "on", "off"], default="auto", help="Forwarded to ec_build_saas.py")
    ap.add_argument("--emoji", choices=["warn", "replace", "strict"], default="warn", help="Forwarded to ec_build_saas.py")
    ap.add_argument(
        "--no-motion-expr",
        choices=["warn", "strict", "off"],
        default=None,
        help="Optional motion expression guard forwarded to ec_build_saas.py",
    )
    ap.add_argument("--display", default=None, help="Optional X display (default: :93)")
    ap.add_argument("--timeout", type=int, default=900, help="Per-attempt renderQueue timeout in seconds (default: 900)")
    ap.add_argument("--probe-only", action="store_true", help="Only probe VRAM and print backend decision JSON")
    args = ap.parse_args(argv)

    ecproj_meta: dict[str, Any] = {}
    eff_fps = args.fps
    eff_4k = args.is_4k
    wasm_inst = 0
    if args.input:
        cand = Path(args.input).expanduser().resolve()
        if cand.is_file() and cand.suffix.lower() == ".ecproj":
            ecproj_meta = probe_ecproj_metadata(cand, comp_name=args.comp)
            if ecproj_meta.get("fps") and args.fps == 30:
                eff_fps = 60 if int(ecproj_meta["fps"]) >= 50 else 30
            if ecproj_meta.get("is_4k"):
                eff_4k = True
            wasm_inst = int(ecproj_meta.get("wasm_instances") or 0)

    min_vram = resolve_min_vram_mb(is_4k=eff_4k, fps=eff_fps, min_vram_override=args.min_vram_mb)
    selected, reason, gpu_info = choose_backend(
        args.backend,
        min_vram,
        fps=eff_fps,
        wasm_instances=wasm_inst,
    )
    threads = optimal_cpu_threads(args.threads)

    if args.probe_only:
        print(
            json.dumps(
                {
                    "ok": True,
                    "requested_backend": args.backend,
                    "selected_backend": selected,
                    "decision_reason": reason,
                    "is_4k": eff_4k,
                    "fps": eff_fps,
                    "quality": args.quality,
                    "min_vram_mb": min_vram,
                    "cpu_threads": threads,
                    "ecproj_probe": ecproj_meta or None,
                    "gpu": gpu_info,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if not args.input or not args.render:
        print(json.dumps({"ok": False, "error": "Both <input> (.jsx or .ecproj) and --render <out.mp4> are required"}, indent=2))
        return 2

    in_path = Path(args.input).resolve()
    render_mp4 = Path(args.render).resolve()
    if not in_path.is_file():
        print(json.dumps({"ok": False, "error": f"input file not found: {in_path}"}, indent=2))
        return 2

    is_ecproj = in_path.suffix.lower() == ".ecproj"
    out_ecproj = in_path if is_ecproj else (
        Path(args.out).resolve() if args.out else render_mp4.with_suffix(".ecproj")
    )

    extra_args: list[str] = ["--quality", args.quality]
    if args.qa_frames:
        extra_args += ["--qa-frames", args.qa_frames]
    if args.qa_per_scene:
        extra_args += ["--qa-per-scene"]
    if args.vo_timeline:
        extra_args += ["--vo-timeline", args.vo_timeline]
    if args.sfx_timeline:
        extra_args += ["--sfx-timeline", args.sfx_timeline]
    if args.transpile:
        extra_args += ["--transpile", args.transpile]
    if args.emoji:
        extra_args += ["--emoji", args.emoji]
    if args.no_motion_expr:
        extra_args += ["--no-motion-expr", args.no_motion_expr]
    if args.display:
        extra_args += ["--display", args.display]

    attempts: list[dict[str, Any]] = []
    final_ok = False
    final_backend = selected
    final_payload: dict[str, Any] = {}

    backends_to_try = [selected]
    if selected == "gpu" and args.backend == "auto":
        backends_to_try.append("cpu")

    t_all = time.monotonic()
    for idx, b in enumerate(backends_to_try):
        t0 = time.monotonic()
        if is_ecproj:
            ok, payload, raw = _render_from_ecproj(
                in_path, render_mp4, args.comp, b, threads, args.display, timeout_s=args.timeout
            )
        else:
            ok, payload, raw = _render_from_jsx(in_path, out_ecproj, render_mp4, args.comp, b, threads, extra_args)
        elapsed = round(time.monotonic() - t0, 2)
        oom_hit = (not ok) and looks_like_oom(raw)
        attempts.append(
            {
                "attempt": idx + 1,
                "backend": b,
                "ok": ok,
                "elapsed_s": elapsed,
                "oom_detected": oom_hit,
                "error": None if ok else payload.get("error"),
            }
        )
        final_ok = ok
        final_backend = b
        final_payload = payload
        if ok:
            break
        if b == "gpu" and idx + 1 < len(backends_to_try):
            # Retry cleanly on CPU when GPU failed (especially Vulkan OOM)
            continue
        break

    result = {
        "ok": final_ok,
        "input": str(in_path),
        "project": str(out_ecproj),
        "rendered_mp4": str(render_mp4) if final_ok else None,
        "requested_backend": args.backend,
        "initial_backend": selected,
        "final_backend": final_backend,
        "decision_reason": reason,
        "is_4k": eff_4k,
        "fps": eff_fps,
        "quality": args.quality,
        "min_vram_mb": min_vram,
        "ecproj_probe": ecproj_meta or None,
        "fallback_triggered": len(attempts) > 1 and final_ok,
        "cpu_threads": threads,
        "total_elapsed_s": round(time.monotonic() - t_all, 2),
        "gpu_probe": gpu_info,
        "attempts": attempts,
        "ffprobe": ffprobe_video(render_mp4) if final_ok else None,
        "build_report": final_payload,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if final_ok else 1


if __name__ == "__main__":
    sys.exit(main())
