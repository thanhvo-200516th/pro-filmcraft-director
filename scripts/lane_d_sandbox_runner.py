#!/usr/bin/env python3
"""
Pro-FilmCraft Director v9.0 — Tier-4 Lane D Dynamic Code-Gen Sandbox & Promotion Gate
=====================================================================================
Deterministic, zero-network sandbox runner for bespoke on-the-fly HTML/SVG/Canvas
motion micro-components (`Lane D`).

Pipeline Contract:
  1. `lint_lane_d_html(html_text)` (<0.1s static AST/regex guard):
     - BLOCKS external network/CDN calls (`http://`, `https://`, `//cdn`, `fetch(`,
       `XMLHttpRequest`, `WebSocket`), non-deterministic clocks (`requestAnimationFrame`,
       `setInterval`, `setTimeout`, `Date.now(`, `performance.now(`), unseeded
       `Math.random()`, and free-running CSS `@keyframes` / `transition:`.
     - REQUIRES `window.__setFrame`, transparent canvas (unless `opaque_canvas=True`),
       and valid UTF-8 NFC Vietnamese text.
  2. `probe_3frame_sandbox_qa(html_path, ...)`:
     - Renders `f = 0`, `f = total_frames // 2`, `f = total_frames - 1` via
       `web_cinema_plate_engine.mjs` (`--mode still`).
     - Verifies Non-Blank Alpha (`0.5% <= non_transparent_ratio <= 85.0%`),
       Motion Delta (`mean_abs_diff > 1.2`), and Cranial Safe-Zone Collision
       (`<= 2.5%` when `z_plane == "front"`).
  3. `render_lane_d_component(html_path, out_mov, ...)`:
     - Runs lint -> 3-frame QA -> full 60fps `qtrle` / `prores4444` RGBA `.mov` render
       via `web_cinema_plate_engine.mjs` -> appends JSONL telemetry to
       `~/.cache/pro-filmcraft-director/lane_d_registry.jsonl`.
  4. `check_promotion_eligibility(pattern_signature, registry_path=None)`:
     - Evaluates the 4 Promotion Gate criteria for graduating a proven Lane D pattern
       into Tier-3 5-axis composable primitives:
         * `distinct_projects_reused >= 3`
         * `mean_qa_score >= 88.0`
         * `zero_sandbox_errors`
         * `single_axis_decomposable`
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

try:
    from PIL import Image as _PILImage
except Exception:  # pragma: no cover - optional fallback to cv2
    _PILImage = None

try:
    import cv2 as _cv2
except Exception:  # pragma: no cover - optional fallback to PIL
    _cv2 = None


VERSION = "11.0.0"
SCRIPTS_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPTS_DIR.parent
WEB_ENGINE_MJS = SCRIPTS_DIR / "web_cinema_plate_engine.mjs"

VALID_SINGLE_AXES = frozenset(
    {
        "layout_frame",
        "typography_motion",
        "color_material",
        "visual_prop_slot",
        "transition_accent",
    }
)


def default_registry_path() -> Path:
    """Return portable user-cache path for Lane D telemetry JSONL."""
    return Path.home() / ".cache" / "pro-filmcraft-director" / "lane_d_registry.jsonl"


# ---------------------------------------------------------------------------
# 1. Static AST / Regex Sandbox Linter (<0.1s)
# ---------------------------------------------------------------------------

# Allowed static XML namespace URIs (never fetched over network by browsers)
_SAFE_XMLNS_RE = re.compile(
    r"""xmlns(?::[a-zA-Z0-9_-]+)?\s*=\s*["']https?://www\.w3\.org/(?:2000/svg|1999/xlink|1999/xhtml)["']""",
    re.IGNORECASE,
)

_FORBIDDEN_RULES: list[tuple[str, re.Pattern[str], str]] = [
    # External network & CDN calls
    (
        "external_http_url",
        re.compile(r"https?://", re.IGNORECASE),
        "External http(s):// URL detected — Lane D components must be 100% offline/self-contained.",
    ),
    (
        "external_protocol_relative_cdn",
        re.compile(r"(?:['\"(\s=])//(?:cdn|fonts|unpkg|cdnjs|jsdelivr|ajax|googleapis)", re.IGNORECASE),
        "Protocol-relative external CDN reference (`//cdn...`) is blocked in sandbox.",
    ),
    (
        "network_fetch_api",
        re.compile(r"(?<![a-zA-Z0-9_$.])fetch\s*\("),
        "`fetch(` network call is forbidden in deterministic Lane D sandbox.",
    ),
    (
        "network_xhr_api",
        re.compile(r"\bXMLHttpRequest\b"),
        "`XMLHttpRequest` is forbidden in deterministic Lane D sandbox.",
    ),
    (
        "network_websocket_api",
        re.compile(r"\bWebSocket\b"),
        "`WebSocket` is forbidden in deterministic Lane D sandbox.",
    ),
    (
        "network_eventsource_beacon",
        re.compile(r"\b(?:EventSource|importScripts)\b|navigator\.sendBeacon\s*\("),
        "External EventSource/sendBeacon/importScripts is forbidden in sandbox.",
    ),
    # Non-deterministic clocks
    (
        "nondet_raf",
        re.compile(r"\brequestAnimationFrame\s*\("),
        "`requestAnimationFrame` is forbidden — drive all motion strictly from `window.__setFrame(frameIdx, totalFrames, fps)`.",
    ),
    (
        "nondet_set_interval",
        re.compile(r"\bsetInterval\s*\("),
        "`setInterval` is forbidden — use deterministic frame index `f` in `window.__setFrame`.",
    ),
    (
        "nondet_set_timeout",
        re.compile(r"\bsetTimeout\s*\("),
        "`setTimeout` is forbidden — all state transitions must be pure functions of `frameIdx`.",
    ),
    (
        "nondet_date_now",
        re.compile(r"\bDate\.now\s*\("),
        "`Date.now(` is forbidden — wall-clock timestamps break deterministic rendering.",
    ),
    (
        "nondet_performance_now",
        re.compile(r"\bperformance\.now\s*\("),
        "`performance.now(` is forbidden — compute time as `t = frameIdx / fps`.",
    ),
    # Unseeded randomness
    (
        "unseeded_math_random",
        re.compile(r"\bMath\.random\s*\("),
        "Unseeded `Math.random()` is forbidden — use a deterministic seeded PRNG (e.g. mulberry32/sin-hash).",
    ),
    # Free-running CSS animations / transitions
    (
        "free_running_css_keyframes",
        re.compile(r"@(?:-webkit-|-moz-)?keyframes\b", re.IGNORECASE),
        "Free-running CSS `@keyframes` is forbidden — animate transforms/opacity inside `window.__setFrame`.",
    ),
    (
        "free_running_css_transition",
        re.compile(
            r"(?<![a-zA-Z0-9_-])transition(?:-property|-duration|-timing-function|-delay)?\s*:\s*(?!none\b|initial\b|unset\b|inherit\b)",
            re.IGNORECASE,
        ),
        "CSS `transition:` is forbidden — transitions cause frame-order drift during headless stepping.",
    ),
]

_SET_FRAME_RE = re.compile(
    r"(?:window|globalThis)\s*\.\s*__setFrame\s*=|"
    r"Object\.defineProperty\s*\(\s*(?:window|globalThis)\s*,\s*['\"]__setFrame['\"]",
    re.MULTILINE,
)

_TRANSPARENT_BG_RE = re.compile(
    r"background(?:-color)?\s*:\s*(?:transparent|rgba\(\s*0\s*,\s*0\s*,\s*0\s*,\s*0(?:\.0+)?\s*\)|#00000000\b|#0000\b)",
    re.IGNORECASE,
)

_CSS_ANIMATION_PROP_RE = re.compile(
    r"(?<![a-zA-Z0-9_-])animation(?:-name|-duration)?\s*:\s*(?!none\b|initial\b|unset\b|inherit\b)",
    re.IGNORECASE,
)


def _strip_js_comments_preserve_strings(code: str) -> str:
    """Lightweight scanner that strips `/* ... */` and `// ...` outside quoted strings."""
    out: list[str] = []
    i = 0
    n = len(code)
    in_quote: str | None = None
    while i < n:
        ch = code[i]
        if in_quote:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(code[i + 1])
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
            continue
        if ch in ("'", '"', "`"):
            in_quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and code[i + 1] == "/":
            while i < n and code[i] != "\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and code[i + 1] == "*":
            i += 2
            while i + 1 < n and not (code[i] == "*" and code[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def lint_lane_d_html(
    html_text: str,
    *,
    opaque_canvas: bool = False,
) -> dict[str, Any]:
    """
    Static AST/Regex sandbox guard (<0.1s) for Lane D bespoke HTML micro-components.

    Returns:
      {
        "ok": bool,
        "errors": list[str],
        "warnings": list[str],
        "elapsed_ms": float,
        "checks": dict[str, bool],
      }
    """
    t0 = time.perf_counter()
    errors: list[str] = []
    warnings: list[str] = []
    checks: dict[str, bool] = {}

    if not isinstance(html_text, str) or not html_text.strip():
        return {
            "ok": False,
            "errors": ["empty_html: HTML content is empty or non-string."],
            "warnings": [],
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 3),
            "checks": {"non_empty": False},
        }
    checks["non_empty"] = True

    # 1. UTF-8 & Vietnamese NFC validation
    utf8_ok = True
    try:
        html_text.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        utf8_ok = False
        errors.append(f"invalid_utf8: HTML contains invalid UTF-8 sequence ({exc}).")
    if "\ufffd" in html_text:
        utf8_ok = False
        errors.append("unicode_replacement_char: HTML contains U+FFFD replacement character (corrupted Vietnamese encoding).")
    checks["valid_utf8"] = utf8_ok

    nfc_text = unicodedata.normalize("NFC", html_text)
    nfc_ok = nfc_text == html_text
    if not nfc_ok:
        errors.append(
            "vietnamese_non_nfc: HTML contains decomposed NFD Unicode characters — normalize Vietnamese text to UTF-8 NFC."
        )
    checks["vietnamese_nfc"] = nfc_ok

    # Remove safe static XML namespace URIs (`xmlns="http://www.w3.org/2000/svg"`)
    # before scanning for external URLs so inline SVGs never false-positive.
    url_scan_text = _SAFE_XMLNS_RE.sub("", html_text)

    # Also strip HTML comments `<!-- ... -->` and CSS/JS comments when checking JS/CSS APIs,
    # while STILL scanning `url_scan_text` directly for `http://` / `https://` / `//cdn`.
    html_no_html_comments = re.sub(r"<!--.*?-->", "", url_scan_text, flags=re.DOTALL)
    # Extract script bodies with JS comments stripped so mentions in comments don't cause false triggers
    script_bodies = [
        _strip_js_comments_preserve_strings(m.group(1))
        for m in re.finditer(r"<script\b[^>]*>(.*?)</script>", html_no_html_comments, flags=re.DOTALL | re.IGNORECASE)
    ]
    style_bodies = [
        re.sub(r"/\*.*?\*/", "", m.group(1), flags=re.DOTALL)
        for m in re.finditer(r"<style\b[^>]*>(.*?)</style>", html_no_html_comments, flags=re.DOTALL | re.IGNORECASE)
    ]
    inline_styles = [
        m.group(1)
        for m in re.finditer(r"""\bstyle\s*=\s*["']([^"']*)["']""", html_no_html_comments, flags=re.IGNORECASE)
    ]
    js_surface = "\n".join(script_bodies)
    css_surface = "\n".join(style_bodies + inline_styles)

    # 2. Forbidden pattern checks
    for code, pat, msg in _FORBIDDEN_RULES:
        if code.startswith("external_"):
            target = url_scan_text
        elif code.startswith("free_running_css_"):
            target = css_surface
        else:
            target = js_surface if js_surface else html_no_html_comments
        matched = pat.search(target)
        passed = matched is None
        checks[f"no_{code}"] = passed
        if not passed:
            snippet = target[max(0, matched.start() - 12) : min(len(target), matched.end() + 24)].replace("\n", " ")
            errors.append(f"{code}: {msg} (found near: `{snippet.strip()}`)")

    # Extra warning/block for CSS `animation:` property
    if _CSS_ANIMATION_PROP_RE.search(css_surface):
        checks["no_free_running_css_animation"] = False
        errors.append(
            "free_running_css_animation: CSS `animation:` property is forbidden — drive motion inside `window.__setFrame`."
        )
    else:
        checks["no_free_running_css_animation"] = True

    if re.search(r"\bnew\s+Date\s*\(", js_surface):
        warnings.append("nondet_new_date_warn: `new Date()` detected; ensure it is not used to drive animation timing.")

    # 3. Required `window.__setFrame` definition
    has_set_frame = bool(_SET_FRAME_RE.search(js_surface))
    checks["has_window_setFrame"] = has_set_frame
    if not has_set_frame:
        errors.append(
            "missing_window_setFrame: Must define `window.__setFrame = function(frameIdx, totalFrames, fps) { ... }`."
        )

    # 4. Required transparent canvas (unless opaque_canvas=True)
    if opaque_canvas:
        checks["transparent_canvas"] = True
    else:
        has_transparent = bool(_TRANSPARENT_BG_RE.search(css_surface))
        checks["transparent_canvas"] = has_transparent
        if not has_transparent:
            errors.append(
                "missing_transparent_canvas: Must set `background: transparent` or `background-color: transparent` on html/body (or pass opaque_canvas=True)."
            )

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "elapsed_ms": elapsed_ms,
        "checks": checks,
    }


# ---------------------------------------------------------------------------
# 2. 3-Frame Headless Sandbox QA Probe
# ---------------------------------------------------------------------------


def _load_rgba_png(png_path: Path) -> np.ndarray:
    """Load an RGBA PNG into an `H x W x 4` uint8 numpy array."""
    if _PILImage is not None:
        with _PILImage.open(png_path) as im:
            return np.asarray(im.convert("RGBA"), dtype=np.uint8)
    if _cv2 is not None:
        arr = _cv2.imread(str(png_path), _cv2.IMREAD_UNCHANGED)
        if arr is None:
            raise RuntimeError(f"Failed to decode PNG: {png_path}")
        if arr.ndim == 2:
            rgb = np.stack([arr, arr, arr], axis=-1)
            alpha = np.full(arr.shape[:2] + (1,), 255, dtype=np.uint8)
            return np.concatenate([rgb, alpha], axis=-1)
        if arr.shape[2] == 3:
            rgb = arr[:, :, ::-1]
            alpha = np.full(arr.shape[:2] + (1,), 255, dtype=np.uint8)
            return np.concatenate([rgb, alpha], axis=-1)
        # BGRA -> RGBA
        return arr[:, :, [2, 1, 0, 3]]
    raise RuntimeError("Neither Pillow nor OpenCV is available to inspect probe PNGs.")


def _resolve_cranial_band_px(safe_zones: dict[str, Any] | None, height: int) -> tuple[int, int] | None:
    """Resolve `cranial_exclusion_band: [y1, y2]` supporting both normalized [0..1] and pixel coordinates."""
    if not isinstance(safe_zones, dict):
        return None
    band = safe_zones.get("cranial_exclusion_band")
    if not isinstance(band, (list, tuple)) or len(band) != 2:
        return None
    y1_raw, y2_raw = float(band[0]), float(band[1])
    if 0.0 <= y1_raw <= 1.0 and 0.0 <= y2_raw <= 1.0 and y2_raw > y1_raw:
        y1 = int(round(y1_raw * height))
        y2 = int(round(y2_raw * height))
    else:
        y1 = int(round(y1_raw))
        y2 = int(round(y2_raw))
    y1 = max(0, min(height - 1, y1))
    y2 = max(y1 + 1, min(height, y2))
    return (y1, y2)


def _run_web_engine(cmd_args: list[str], *, timeout_s: int = 120) -> dict[str, Any]:
    """Execute `web_cinema_plate_engine.mjs` and parse its JSON stdout."""
    node_bin = shutil.which("node")
    if not node_bin:
        raise RuntimeError("`node` binary not found in PATH — required for web_cinema_plate_engine.mjs.")
    if not WEB_ENGINE_MJS.is_file():
        raise FileNotFoundError(f"Missing web_cinema_plate_engine.mjs at {WEB_ENGINE_MJS}")

    cmd = [node_bin, str(WEB_ENGINE_MJS), *cmd_args]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"web_cinema_plate_engine.mjs failed (rc={proc.returncode}): "
            f"{proc.stderr.strip() or proc.stdout.strip()}"
        )
    stdout_lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    if not stdout_lines:
        return {"ok": True}
    try:
        return json.loads(stdout_lines[-1])
    except json.JSONDecodeError:
        return {"ok": True, "raw_stdout": stdout_lines[-1]}


def probe_3frame_sandbox_qa(
    html_path: Path | str,
    *,
    width: int = 1080,
    height: int = 1920,
    total_frames: int = 120,
    fps: int = 60,
    safe_zones: dict[str, Any] | None = None,
    z_plane: str = "front",
    opaque_canvas: bool = False,
    probe_dir: Path | str | None = None,
) -> dict[str, Any]:
    """
    Render 3 deterministic still frames (`f = 0`, `f = total_frames // 2`,
    `f = total_frames - 1`) via `web_cinema_plate_engine.mjs` (`--mode still`)
    and run automated sandbox QA checks:
      1. Non-Blank Alpha Check (when `not opaque_canvas`): `0.5% <= alpha_pct_mid <= 85.0%`
      2. Motion Delta Check: `mean_abs_diff(f0, fmid) > 1.2` OR `mean_abs_diff(fmid, fend) > 1.2`
      3. Cranial Safe-Zone Collision Check: if `safe_zones.cranial_exclusion_band` & `z_plane == "front"`,
         overlap `<= 2.5%`
    """
    html_p = Path(html_path).resolve()
    if not html_p.is_file():
        return {
            "ok": False,
            "alpha_pct_mid": 0.0,
            "motion_delta": 0.0,
            "safe_zone_overlap_pct": 0.0,
            "errors": [f"missing_html_file: {html_p}"],
            "warnings": [],
            "probe_pngs": [],
            "qa_score": 0.0,
        }

    total_frames = max(3, int(total_frames))
    f_indices = [0, total_frames // 2, total_frames - 1]

    if probe_dir is not None:
        out_dir = Path(probe_dir).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
    else:
        out_dir = Path(tempfile.mkdtemp(prefix="lane_d_probe_"))

    png_paths = [
        out_dir / f"probe_f{f_indices[0]:04d}.png",
        out_dir / f"probe_f{f_indices[1]:04d}.png",
        out_dir / f"probe_f{f_indices[2]:04d}.png",
    ]

    # Render all 3 still frames in a single Chrome session via --batch-json
    batch_payload = {
        "concurrency": 3,
        "jobs": [
            {
                "mode": "still",
                "html": str(html_p),
                "out": str(png_p),
                "width": int(width),
                "height": int(height),
                "scale": 1,
                "fps": int(fps),
                "frames": int(total_frames),
                "frameIdx": int(f_idx),
            }
            for f_idx, png_p in zip(f_indices, png_paths)
        ],
    }
    batch_json_path = out_dir / "probe_batch.json"
    batch_json_path.write_text(json.dumps(batch_payload, indent=2), encoding="utf-8")

    errors: list[str] = []
    warnings: list[str] = []
    try:
        _run_web_engine(
            ["--batch-json", str(batch_json_path), "--concurrency", "3", "--quiet"],
            timeout_s=90,
        )
    except Exception as exc:
        return {
            "ok": False,
            "alpha_pct_mid": 0.0,
            "motion_delta": 0.0,
            "safe_zone_overlap_pct": 0.0,
            "errors": [f"probe_render_failed: {exc}"],
            "warnings": [],
            "probe_pngs": [str(p) for p in png_paths if p.is_file()],
            "qa_score": 0.0,
        }

    # Load all 3 RGBA frames
    frames = [_load_rgba_png(p) for p in png_paths]
    f0, fmid, fend = frames[0], frames[1], frames[2]
    h_actual, w_actual = fmid.shape[:2]

    # 1. Non-Blank Alpha Check
    alpha_pct_0 = float(np.mean(f0[:, :, 3] > 10) * 100.0)
    alpha_pct_mid = float(np.mean(fmid[:, :, 3] > 10) * 100.0)
    alpha_pct_end = float(np.mean(fend[:, :, 3] > 10) * 100.0)

    if not opaque_canvas:
        if alpha_pct_mid < 0.5:
            errors.append(
                f"blank_mid_frame: non-transparent alpha coverage on mid frame is {alpha_pct_mid:.2f}% (< 0.5%)."
            )
        elif alpha_pct_mid > 85.0:
            errors.append(
                f"opaque_canvas_leak: non-transparent alpha coverage on mid frame is {alpha_pct_mid:.2f}% (> 85.0%; forgot `background: transparent`?)."
            )
    else:
        rgb_std = float(np.std(fmid[:, :, :3].astype(np.float32)))
        if rgb_std < 1.0:
            errors.append(f"flat_opaque_frame: RGB std={rgb_std:.3f} < 1.0 (solid color render).")

    # 2. Motion Delta Check
    delta_0_mid = float(np.mean(np.abs(fmid.astype(np.float32) - f0.astype(np.float32))))
    delta_mid_end = float(np.mean(np.abs(fend.astype(np.float32) - fmid.astype(np.float32))))
    motion_delta = max(delta_0_mid, delta_mid_end)
    if not (delta_0_mid > 1.2 or delta_mid_end > 1.2):
        errors.append(
            f"frozen_static_component: motion_delta={motion_delta:.3f} <= 1.2 "
            f"(delta_0_mid={delta_0_mid:.3f}, delta_mid_end={delta_mid_end:.3f})."
        )

    # 3. Safe-Zone Collision Check (cranial_exclusion_band when z_plane == "front")
    safe_zone_overlap_pct = 0.0
    cranial_band = _resolve_cranial_band_px(safe_zones, h_actual)
    if cranial_band is not None and str(z_plane).strip().lower() == "front":
        y1, y2 = cranial_band
        band_overlaps = [
            float(np.mean(fr[y1:y2, :, 3] > 16) * 100.0)
            for fr in frames
        ]
        safe_zone_overlap_pct = max(band_overlaps)
        if safe_zone_overlap_pct > 2.5:
            errors.append(
                f"cranial_safe_zone_collision: front overlay covers {safe_zone_overlap_pct:.2f}% "
                f"(> 2.5%) of cranial_exclusion_band [{y1}, {y2}]px."
            )

    # Optional HUD edge warnings
    if isinstance(safe_zones, dict):
        right_bar = int(safe_zones.get("right_action_bar_px", 0) or 0)
        if right_bar > 0 and right_bar < w_actual:
            right_cov = float(np.mean(fmid[:, w_actual - right_bar :, 3] > 16) * 100.0)
            if right_cov > 20.0:
                warnings.append(
                    f"right_hud_overlap_warn: mid frame covers {right_cov:.1f}% of right {right_bar}px action bar."
                )

    # Compute heuristic QA score (0..100) for telemetry & Promotion Gate
    qa_score = 100.0
    if errors:
        qa_score -= 35.0 * len(errors)
    if not opaque_canvas:
        # Ideal visual footprint for micro-components is 4%..55%
        if alpha_pct_mid < 2.0 or alpha_pct_mid > 70.0:
            qa_score -= 4.0
    if motion_delta < 2.5:
        qa_score -= 3.0
    if safe_zone_overlap_pct > 0.5:
        qa_score -= min(10.0, safe_zone_overlap_pct * 3.0)
    qa_score = round(max(0.0, min(100.0, qa_score)), 2)

    return {
        "ok": len(errors) == 0,
        "alpha_pct_0": round(alpha_pct_0, 3),
        "alpha_pct_mid": round(alpha_pct_mid, 3),
        "alpha_pct_end": round(alpha_pct_end, 3),
        "motion_delta": round(motion_delta, 3),
        "delta_0_mid": round(delta_0_mid, 3),
        "delta_mid_end": round(delta_mid_end, 3),
        "safe_zone_overlap_pct": round(safe_zone_overlap_pct, 3),
        "errors": errors,
        "warnings": warnings,
        "probe_pngs": [str(p) for p in png_paths],
        "qa_score": qa_score,
    }


# ---------------------------------------------------------------------------
# 3. Full 60fps Sandbox Render + Telemetry Logging
# ---------------------------------------------------------------------------


def _append_registry_record(record: dict[str, Any], registry_path: Path | None = None) -> Path:
    reg_p = Path(registry_path) if registry_path is not None else default_registry_path()
    reg_p.parent.mkdir(parents=True, exist_ok=True)
    with reg_p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return reg_p


def render_lane_d_component(
    html_path: Path | str,
    out_mov: Path | str,
    *,
    width: int = 1080,
    height: int = 1920,
    duration_sec: float = 2.5,
    fps: int = 60,
    scale: float = 1.5,
    alpha_codec: str = "qtrle",
    pattern_signature: str = "bespoke_custom",
    target_axis: str = "visual_prop_slot",
    industry_pack: str = "general",
    project_hash: str = "local",
    safe_zones: dict[str, Any] | None = None,
    z_plane: str = "front",
    opaque_canvas: bool = False,
    single_axis_decomposable: bool | None = None,
    registry_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Full Tier-4 Lane D execution gate:
      1. `lint_lane_d_html`
      2. `probe_3frame_sandbox_qa`
      3. Full 60fps RGBA `.mov` render via `web_cinema_plate_engine.mjs`
      4. Append telemetry record to `~/.cache/pro-filmcraft-director/lane_d_registry.jsonl`
    """
    t0 = time.perf_counter()
    html_p = Path(html_path).resolve()
    out_p = Path(out_mov).resolve()
    reg_p = Path(registry_path) if registry_path is not None else default_registry_path()

    if single_axis_decomposable is None:
        single_axis_decomposable = str(target_axis) in VALID_SINGLE_AXES

    html_text = html_p.read_text(encoding="utf-8")
    html_sha256 = hashlib.sha256(html_text.encode("utf-8")).hexdigest()[:16]
    total_frames = max(3, int(round(float(duration_sec) * float(fps))))

    # Stage 1: Static sandbox lint
    lint_res = lint_lane_d_html(html_text, opaque_canvas=opaque_canvas)
    if not lint_res["ok"]:
        rec = {
            "ts_utc": datetime.now(timezone.utc).isoformat(),
            "version": VERSION,
            "pattern_signature": str(pattern_signature),
            "target_axis": str(target_axis),
            "industry_pack": str(industry_pack),
            "project_hash": str(project_hash),
            "html_sha256": html_sha256,
            "html_name": html_p.name,
            "out_mov_name": out_p.name,
            "width": int(width),
            "height": int(height),
            "fps": int(fps),
            "duration_sec": float(duration_sec),
            "alpha_codec": str(alpha_codec),
            "z_plane": str(z_plane),
            "ok": False,
            "failed_stage": "lint",
            "sandbox_errors": list(lint_res["errors"]),
            "qa_score": 0.0,
            "alpha_pct_mid": 0.0,
            "motion_delta": 0.0,
            "safe_zone_overlap_pct": 0.0,
            "single_axis_decomposable": bool(single_axis_decomposable),
            "render_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        }
        _append_registry_record(rec, reg_p)
        return {
            "ok": False,
            "stage": "lint",
            "out_mov": str(out_p),
            "lint": lint_res,
            "probe": None,
            "render_info": None,
            "errors": list(lint_res["errors"]),
            "telemetry_record": rec,
            "registry_path": str(reg_p),
        }

    # Stage 2: 3-Frame headless probe QA
    probe_dir = Path(tempfile.mkdtemp(prefix="lane_d_qa_"))
    probe_res = probe_3frame_sandbox_qa(
        html_p,
        width=width,
        height=height,
        total_frames=total_frames,
        fps=fps,
        safe_zones=safe_zones,
        z_plane=z_plane,
        opaque_canvas=opaque_canvas,
        probe_dir=probe_dir,
    )
    if not probe_res["ok"]:
        rec = {
            "ts_utc": datetime.now(timezone.utc).isoformat(),
            "version": VERSION,
            "pattern_signature": str(pattern_signature),
            "target_axis": str(target_axis),
            "industry_pack": str(industry_pack),
            "project_hash": str(project_hash),
            "html_sha256": html_sha256,
            "html_name": html_p.name,
            "out_mov_name": out_p.name,
            "width": int(width),
            "height": int(height),
            "fps": int(fps),
            "duration_sec": float(duration_sec),
            "alpha_codec": str(alpha_codec),
            "z_plane": str(z_plane),
            "ok": False,
            "failed_stage": "probe_qa",
            "sandbox_errors": list(probe_res["errors"]),
            "qa_score": float(probe_res.get("qa_score", 0.0)),
            "alpha_pct_mid": float(probe_res.get("alpha_pct_mid", 0.0)),
            "motion_delta": float(probe_res.get("motion_delta", 0.0)),
            "safe_zone_overlap_pct": float(probe_res.get("safe_zone_overlap_pct", 0.0)),
            "single_axis_decomposable": bool(single_axis_decomposable),
            "render_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        }
        _append_registry_record(rec, reg_p)
        return {
            "ok": False,
            "stage": "probe_qa",
            "out_mov": str(out_p),
            "lint": lint_res,
            "probe": probe_res,
            "render_info": None,
            "errors": list(probe_res["errors"]),
            "telemetry_record": rec,
            "registry_path": str(reg_p),
        }

    # Stage 3: Full 60fps RGBA MOV render via web_cinema_plate_engine.mjs
    out_p.parent.mkdir(parents=True, exist_ok=True)
    render_errors: list[str] = []
    render_info: dict[str, Any] | None = None
    try:
        render_info = _run_web_engine(
            [
                "--html",
                str(html_p),
                "--out",
                str(out_p),
                "--mode",
                "mov",
                "--width",
                str(int(width)),
                "--height",
                str(int(height)),
                "--scale",
                str(float(scale)),
                "--fps",
                str(int(fps)),
                "--frames",
                str(int(total_frames)),
                "--alpha-codec",
                str(alpha_codec),
                "--quiet",
            ],
            timeout_s=max(120, int(total_frames * 2)),
        )
        if not out_p.is_file() or out_p.stat().st_size <= 0:
            render_errors.append(f"empty_output_mov: {out_p} was not written or is empty.")
    except Exception as exc:
        render_errors.append(f"full_render_failed: {exc}")

    ok_all = len(render_errors) == 0
    rec = {
        "ts_utc": datetime.now(timezone.utc).isoformat(),
        "version": VERSION,
        "pattern_signature": str(pattern_signature),
        "target_axis": str(target_axis),
        "industry_pack": str(industry_pack),
        "project_hash": str(project_hash),
        "html_sha256": html_sha256,
        "html_name": html_p.name,
        "out_mov_name": out_p.name,
        "width": int(width),
        "height": int(height),
        "fps": int(fps),
        "duration_sec": float(duration_sec),
        "alpha_codec": str(alpha_codec),
        "z_plane": str(z_plane),
        "ok": ok_all,
        "failed_stage": None if ok_all else "full_render",
        "sandbox_errors": render_errors,
        "qa_score": float(probe_res["qa_score"]) if ok_all else 0.0,
        "alpha_pct_mid": float(probe_res["alpha_pct_mid"]),
        "motion_delta": float(probe_res["motion_delta"]),
        "safe_zone_overlap_pct": float(probe_res["safe_zone_overlap_pct"]),
        "single_axis_decomposable": bool(single_axis_decomposable),
        "render_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }
    _append_registry_record(rec, reg_p)

    # Clean up temporary QA directory when we created it
    shutil.rmtree(probe_dir, ignore_errors=True)

    promo = check_promotion_eligibility(pattern_signature, registry_path=reg_p)
    return {
        "ok": ok_all,
        "stage": "complete" if ok_all else "full_render",
        "out_mov": str(out_p),
        "lint": lint_res,
        "probe": probe_res,
        "render_info": render_info,
        "errors": render_errors,
        "telemetry_record": rec,
        "registry_path": str(reg_p),
        "promotion_status": promo,
    }


# ---------------------------------------------------------------------------
# 4. Promotion Gate Evaluator (Tier-4 Sandbox -> Tier-3 Composable Primitive)
# ---------------------------------------------------------------------------


def check_promotion_eligibility(
    pattern_signature: str,
    registry_path: Path | str | None = None,
) -> dict[str, Any]:
    """
    Evaluate the 4 Promotion Gate criteria for `pattern_signature`:
      1. `distinct_projects_reused >= 3`
      2. `mean_qa_score >= 88.0`
      3. `zero_sandbox_errors`
      4. `single_axis_decomposable`
    """
    reg_p = Path(registry_path) if registry_path is not None else default_registry_path()
    records: list[dict[str, Any]] = []
    if reg_p.is_file():
        for raw_line in reg_p.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if str(obj.get("pattern_signature", "")) == str(pattern_signature):
                records.append(obj)

    total_runs = len(records)
    if total_runs == 0:
        return {
            "pattern_signature": str(pattern_signature),
            "eligible": False,
            "total_runs": 0,
            "distinct_projects_reused": 0,
            "mean_qa_score": 0.0,
            "sandbox_error_count": 0,
            "target_axes_seen": [],
            "criteria": {
                "distinct_projects_reused_ge_3": False,
                "mean_qa_score_ge_88": False,
                "zero_sandbox_errors": False,
                "single_axis_decomposable": False,
            },
            "recommendation": "NO_TELEMETRY_RECORDS",
        }

    ok_projects = {
        str(r.get("project_hash", ""))
        for r in records
        if r.get("ok") and str(r.get("project_hash", "")).strip()
    }
    distinct_projects = len(ok_projects)
    scores = [float(r.get("qa_score", 0.0)) for r in records]
    mean_qa = round(sum(scores) / len(scores), 2)
    sandbox_error_count = sum(
        1
        for r in records
        if (not r.get("ok")) or bool(r.get("sandbox_errors"))
    )
    axes_seen = sorted({str(r.get("target_axis", "")) for r in records if r.get("target_axis")})
    decomposable_flags = [bool(r.get("single_axis_decomposable", False)) for r in records]

    c_reused = distinct_projects >= 3
    c_qa = mean_qa >= 88.0
    c_zero_err = sandbox_error_count == 0
    c_single_axis = (
        len(axes_seen) == 1
        and axes_seen[0] in VALID_SINGLE_AXES
        and all(decomposable_flags)
    )
    eligible = bool(c_reused and c_qa and c_zero_err and c_single_axis)

    return {
        "pattern_signature": str(pattern_signature),
        "eligible": eligible,
        "total_runs": total_runs,
        "distinct_projects_reused": distinct_projects,
        "mean_qa_score": mean_qa,
        "sandbox_error_count": sandbox_error_count,
        "target_axes_seen": axes_seen,
        "criteria": {
            "distinct_projects_reused_ge_3": c_reused,
            "mean_qa_score_ge_88": c_qa,
            "zero_sandbox_errors": c_zero_err,
            "single_axis_decomposable": c_single_axis,
        },
        "recommendation": "PROMOTE_TO_TIER3_PRIMITIVE" if eligible else "KEEP_IN_LANE_D_SANDBOX",
    }


# ---------------------------------------------------------------------------
# Self-Test Reference Micro-Components & Verification Suite
# ---------------------------------------------------------------------------


def build_reference_serum_drop_html() -> str:
    """
    Build a genuine deterministic bespoke Lane D micro-component:
    `3d_serum_drop_ingredient_burst.html` — luminous glass pipette serum drop
    + golden active-ingredient molecule burst + NFC Vietnamese clinical callouts,
    positioned strictly below cranial safe-zone `[0.12, 0.38]`.
    """
    return unicodedata.normalize(
        "NFC",
        """<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 100vw;
    height: 100vh;
    overflow: hidden;
    background: transparent;
    font-family: "Be Vietnam Pro", "Noto Sans", sans-serif;
  }
  #stage {
    position: relative;
    width: 1080px;
    height: 1920px;
    transform-origin: 0 0;
    background-color: transparent;
  }
  #fx-canvas {
    position: absolute;
    left: 0;
    top: 0;
    width: 1080px;
    height: 1920px;
    background: transparent;
  }
  .callout-card {
    position: absolute;
    left: 84px;
    width: 912px;
    top: 1310px;
    padding: 34px 40px;
    border-radius: 34px;
    background: rgba(20, 18, 22, 0.78);
    border: 2px solid rgba(245, 196, 81, 0.72);
    box-shadow: 0 24px 64px rgba(0, 0, 0, 0.42);
    color: #FAFAFA;
    will-change: transform, opacity;
  }
  .eyebrow {
    font-size: 26px;
    font-weight: 600;
    letter-spacing: 0.14em;
    color: #F5C451;
    text-transform: uppercase;
    margin-bottom: 10px;
  }
  .headline {
    font-size: 54px;
    font-weight: 800;
    line-height: 1.16;
    color: #FFFFFF;
    margin-bottom: 16px;
  }
  .chips {
    display: flex;
    gap: 16px;
    flex-wrap: wrap;
  }
  .chip {
    padding: 12px 22px;
    border-radius: 999px;
    background: rgba(245, 196, 81, 0.16);
    border: 1.5px solid rgba(245, 196, 81, 0.65);
    color: #FFF4D2;
    font-size: 28px;
    font-weight: 700;
  }
</style>
</head>
<body>
<div id="stage">
  <canvas id="fx-canvas" width="1080" height="1920"></canvas>
  <div id="callout" class="callout-card">
    <div class="eyebrow">CÔNG THỨC TINH CHẤT D65</div>
    <div class="headline">Giọt Serum Niacinamide 10%</div>
    <div class="chips">
      <span id="chip0" class="chip">B5 Phục Hồi</span>
      <span id="chip1" class="chip">HA Đa Phân Tử</span>
      <span id="chip2" class="chip">Sáng Mịn Tự Nhiên</span>
    </div>
  </div>
</div>
<script>
(function () {
  const stage = document.getElementById("stage");
  const canvas = document.getElementById("fx-canvas");
  const ctx = canvas.getContext("2d");
  const callout = document.getElementById("callout");
  const chips = [
    document.getElementById("chip0"),
    document.getElementById("chip1"),
    document.getElementById("chip2"),
  ];
  const _fitStage = () => {
    const sx = (window.innerWidth || 1080) / 1080;
    const sy = (window.innerHeight || 1920) / 1920;
    const s = Math.min(sx, sy);
    stage.style.transform = "scale(" + s.toFixed(6) + ")";
  };
  _fitStage();

  // Deterministic seeded PRNG (Mulberry32)
  function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
      a |= 0;
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  const rng = mulberry32(9001337);
  const particles = [];
  for (let i = 0; i < 42; i++) {
    const angle = (i / 42) * Math.PI * 2 + (rng() - 0.5) * 0.25;
    particles.push({
      angle,
      radiusMax: 120 + rng() * 270,
      size: 6 + rng() * 16,
      hueShift: rng(),
      speed: 0.75 + rng() * 0.55,
      wobble: rng() * Math.PI * 2,
    });
  }

  function easeOutCubic(x) {
    const c = Math.max(0, Math.min(1, x));
    return 1 - Math.pow(1 - c, 3);
  }

  function drawSerumDroplet(cx, cy, r, stretchY, glowAlpha) {
    ctx.save();
    ctx.translate(cx, cy);
    ctx.scale(1.0, stretchY);

    // Outer halo
    const halo = ctx.createRadialGradient(0, 0, r * 0.2, 0, 0, r * 2.1);
    halo.addColorStop(0, "rgba(255, 224, 130, " + (0.55 * glowAlpha).toFixed(3) + ")");
    halo.addColorStop(0.5, "rgba(245, 196, 81, " + (0.22 * glowAlpha).toFixed(3) + ")");
    halo.addColorStop(1, "rgba(245, 196, 81, 0)");
    ctx.fillStyle = halo;
    ctx.beginPath();
    ctx.arc(0, 0, r * 2.1, 0, Math.PI * 2);
    ctx.fill();

    // 3D teardrop silhouette
    ctx.beginPath();
    ctx.moveTo(0, -r * 1.55);
    ctx.bezierCurveTo(r * 0.65, -r * 0.55, r * 1.12, r * 0.2, r * 0.96, r * 0.78);
    ctx.arc(0, r * 0.58, r * 0.96, 0.2, Math.PI - 0.2, false);
    ctx.bezierCurveTo(-r * 1.12, r * 0.2, -r * 0.65, -r * 0.55, 0, -r * 1.55);
    ctx.closePath();

    const bodyGrad = ctx.createRadialGradient(-r * 0.28, -r * 0.12, r * 0.12, 0, r * 0.25, r * 1.5);
    bodyGrad.addColorStop(0, "#FFFDF5");
    bodyGrad.addColorStop(0.32, "#FCE09B");
    bodyGrad.addColorStop(0.75, "#E0A43A");
    bodyGrad.addColorStop(1, "#8D5B14");
    ctx.fillStyle = bodyGrad;
    ctx.fill();

    ctx.lineWidth = 3;
    ctx.strokeStyle = "rgba(255, 248, 220, 0.85)";
    ctx.stroke();

    // Specular highlight
    ctx.beginPath();
    ctx.ellipse(-r * 0.28, r * 0.15, r * 0.18, r * 0.42, -0.35, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(255, 255, 255, 0.82)";
    ctx.fill();

    ctx.restore();
  }

  window.__setFrame = function (frameIdx, totalFrames, fps) {
    const tf = Math.max(1, Number(totalFrames) || 120);
    const p = Math.max(0, Math.min(1, Number(frameIdx) / Math.max(1, tf - 1)));
    ctx.clearRect(0, 0, 1080, 1920);

    // Keep ALL visual geometry strictly below cranial exclusion band (y > 820px)
    const impactY = 1090;
    const dropPhase = Math.min(1, p / 0.34);
    const burstPhase = Math.max(0, (p - 0.30) / 0.70);
    const fadeOut = p > 0.86 ? 1 - (p - 0.86) / 0.14 : 1;

    // 1. Falling serum drop (y: 830 -> 1090, never enters cranial band 0..760)
    if (dropPhase < 1) {
      const y = 830 + (impactY - 830) * (dropPhase * dropPhase);
      const stretch = 1.0 + 0.32 * Math.sin(dropPhase * Math.PI);
      drawSerumDroplet(540, y, 54, stretch, 1.0);
    } else {
      const rebound = Math.exp(-burstPhase * 4.5) * Math.cos(burstPhase * Math.PI * 3.0);
      const r = 60 + 18 * Math.abs(rebound);
      drawSerumDroplet(540, impactY - Math.abs(rebound) * 28, r, 1.0 - 0.16 * rebound, fadeOut);
    }

    // 2. Ripple rings + active ingredient burst
    if (burstPhase > 0) {
      const bp = easeOutCubic(burstPhase);
      for (let ring = 0; ring < 3; ring++) {
        const rp = Math.max(0, bp - ring * 0.12);
        if (rp <= 0) continue;
        const radX = 70 + rp * (310 + ring * 55);
        const radY = radX * 0.34;
        ctx.save();
        ctx.beginPath();
        ctx.ellipse(540, impactY + 46, radX, radY, 0, 0, Math.PI * 2);
        ctx.lineWidth = Math.max(1.5, 8 * (1 - rp));
        ctx.strokeStyle = "rgba(245, 196, 81, " + ((1 - rp) * 0.82 * fadeOut).toFixed(3) + ")";
        ctx.stroke();
        ctx.restore();
      }

      for (let i = 0; i < particles.length; i++) {
        const pt = particles[i];
        const travel = easeOutCubic(Math.min(1, burstPhase * pt.speed));
        const px = 540 + Math.cos(pt.angle + burstPhase * 0.4) * pt.radiusMax * travel;
        const py = Math.max(
          820,
          impactY + Math.sin(pt.angle) * pt.radiusMax * 0.56 * travel - Math.sin(travel * Math.PI) * 55
        );
        const rad = pt.size * (0.45 + 0.65 * Math.sin(travel * Math.PI));
        const alpha = Math.max(0, (1 - burstPhase * 0.55) * fadeOut);

        ctx.save();
        const g = ctx.createRadialGradient(px, py, 1, px, py, rad);
        g.addColorStop(0, "rgba(255, 252, 236, " + alpha.toFixed(3) + ")");
        g.addColorStop(0.55, pt.hueShift > 0.5
          ? "rgba(245, 196, 81, " + (alpha * 0.88).toFixed(3) + ")"
          : "rgba(226, 149, 135, " + (alpha * 0.88).toFixed(3) + ")");
        g.addColorStop(1, "rgba(245, 196, 81, 0)");
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(px, py, rad, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }
    }

    // 3. Callout card & staggered ingredient pills
    const cardIn = easeOutCubic(Math.min(1, Math.max(0, (p - 0.14) / 0.24)));
    const cardAlpha = cardIn * fadeOut;
    const cardY = (1 - cardIn) * 64;
    const cardScale = 0.94 + 0.06 * cardIn;
    callout.style.opacity = cardAlpha.toFixed(3);
    callout.style.transform = "translate3d(0px, " + cardY.toFixed(1) + "px, 0px) scale(" + cardScale.toFixed(4) + ")";

    for (let j = 0; j < chips.length; j++) {
      const cp = easeOutCubic(Math.min(1, Math.max(0, (p - (0.28 + j * 0.08)) / 0.20)));
      chips[j].style.opacity = (cp * fadeOut).toFixed(3);
      chips[j].style.transform = "translate3d(0px, " + ((1 - cp) * 26).toFixed(1) + "px, 0px)";
    }
  };
})();
</script>
</body>
</html>
""",
    )


def run_self_test() -> dict[str, Any]:
    """
    End-to-end Lane D sandbox self-test:
      1. BAD HTML (`https://cdn...` + `requestAnimationFrame` + `Math.random()` + `@keyframes`)
         -> confirmed BLOCKED by `lint_lane_d_html`.
      2. GOOD bespoke `3d_serum_drop_ingredient_burst.html`
         -> `lint_lane_d_html` PASS, `probe_3frame_sandbox_qa` PASS (non-blank alpha +
         real motion delta + zero cranial collision), live 60fps `qtrle` RGBA `.mov` render PASS.
      3. `check_promotion_eligibility` across 3 distinct projects verified.
    """
    work_dir = Path(tempfile.mkdtemp(prefix="lane_d_selftest_"))
    try:
        # 1. Deliberately BAD HTML
        bad_html = """<!DOCTYPE html>
<html><head>
<script src="https://cdn.example.com/gsap.min.js"></script>
<style>
  body { background: #000000; }
  @keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
  .box { transition: transform 0.3s ease; }
</style>
</head><body>
<script>
  function loop() {
    const x = Math.random() + Date.now();
    fetch("http://api.example.com/x");
    requestAnimationFrame(loop);
  }
  loop();
</script></body></html>"""
        bad_res = lint_lane_d_html(bad_html)
        assert not bad_res["ok"], "Expected BAD HTML to be blocked by lint_lane_d_html!"
        joined_err = " ".join(bad_res["errors"])
        for expected_code in (
            "external_http_url",
            "nondet_raf",
            "unseeded_math_random",
            "free_running_css_keyframes",
            "free_running_css_transition",
            "missing_window_setFrame",
            "missing_transparent_canvas",
        ):
            assert expected_code in joined_err, f"Missing expected lint block `{expected_code}` in {bad_res['errors']}"

        # 2. Genuine GOOD bespoke Lane D HTML
        good_html_path = work_dir / "3d_serum_drop_ingredient_burst.html"
        good_html_path.write_text(build_reference_serum_drop_html(), encoding="utf-8")
        out_mov = work_dir / "3d_serum_drop_ingredient_burst_60fps.mov"
        test_reg = work_dir / "test_lane_d_registry.jsonl"
        safe_zones = {"cranial_exclusion_band": [0.12, 0.38], "right_action_bar_px": 140}

        render_res = render_lane_d_component(
            good_html_path,
            out_mov,
            width=1080,
            height=1920,
            duration_sec=1.0,  # 60 frames @ 60fps for fast live self-test
            fps=60,
            scale=1.0,
            alpha_codec="qtrle",
            pattern_signature="serum_drop_ingredient_burst_v1",
            target_axis="visual_prop_slot",
            industry_pack="luxury_skincare",
            project_hash="proj_alpha_001",
            safe_zones=safe_zones,
            z_plane="front",
            opaque_canvas=False,
            registry_path=test_reg,
        )
        assert render_res["ok"], f"GOOD Lane D render failed: {render_res.get('errors')}"
        assert render_res["lint"]["ok"], "Expected GOOD HTML lint PASS"
        assert render_res["probe"]["ok"], f"Expected 3-frame probe PASS: {render_res['probe']}"
        assert 0.5 <= render_res["probe"]["alpha_pct_mid"] <= 85.0
        assert render_res["probe"]["motion_delta"] > 1.2
        assert render_res["probe"]["safe_zone_overlap_pct"] <= 2.5
        assert out_mov.is_file() and out_mov.stat().st_size > 1024

        # 3. Verify Promotion Gate progression (1 project -> ineligible; 3 distinct projects -> eligible)
        promo_1 = check_promotion_eligibility("serum_drop_ingredient_burst_v1", registry_path=test_reg)
        assert not promo_1["eligible"] and promo_1["distinct_projects_reused"] == 1

        for extra_proj in ("proj_beta_002", "proj_gamma_003"):
            rec = dict(render_res["telemetry_record"])
            rec["project_hash"] = extra_proj
            _append_registry_record(rec, test_reg)

        promo_3 = check_promotion_eligibility("serum_drop_ingredient_burst_v1", registry_path=test_reg)
        assert promo_3["eligible"], f"Expected promotion eligibility after 3 clean projects: {promo_3}"
        assert promo_3["distinct_projects_reused"] == 3
        assert promo_3["mean_qa_score"] >= 88.0
        assert promo_3["criteria"]["zero_sandbox_errors"] is True
        assert promo_3["criteria"]["single_axis_decomposable"] is True

        summary = {
            "ok": True,
            "bad_html_blocked_errors": len(bad_res["errors"]),
            "good_html_lint_ms": render_res["lint"]["elapsed_ms"],
            "probe_alpha_pct_mid": render_res["probe"]["alpha_pct_mid"],
            "probe_motion_delta": render_res["probe"]["motion_delta"],
            "probe_safe_zone_overlap_pct": render_res["probe"]["safe_zone_overlap_pct"],
            "probe_qa_score": render_res["probe"]["qa_score"],
            "mov_bytes": out_mov.stat().st_size,
            "promotion_after_1_project": promo_1["eligible"],
            "promotion_after_3_projects": promo_3["eligible"],
            "promotion_recommendation": promo_3["recommendation"],
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return summary
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Pro-FilmCraft Director v11.0.0 — Tier-4 Lane D Sandbox Runner & Promotion Gate"
    )
    parser.add_argument("--lint", type=Path, help="Run static AST/regex sandbox lint on an HTML file.")
    parser.add_argument("--probe", type=Path, help="Run 3-frame headless QA probe on an HTML file.")
    parser.add_argument("--render", type=Path, help="Run full lint + probe + 60fps RGBA MOV render on an HTML file.")
    parser.add_argument("--out", type=Path, help="Output .mov path for --render.")
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=1920)
    parser.add_argument("--duration", type=float, default=2.5)
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--scale", type=float, default=1.5)
    parser.add_argument("--alpha-codec", default="qtrle", choices=["qtrle", "prores4444"])
    parser.add_argument("--pattern-signature", default="bespoke_custom")
    parser.add_argument("--target-axis", default="visual_prop_slot")
    parser.add_argument("--industry-pack", default="general")
    parser.add_argument("--project-hash", default="local")
    parser.add_argument("--z-plane", default="front", choices=["front", "behind_subject"])
    parser.add_argument("--opaque-canvas", action="store_true")
    parser.add_argument("--check-promotion", type=str, help="Check Promotion Gate eligibility for a pattern_signature.")
    parser.add_argument("--registry", type=Path, default=None, help="Optional override path for lane_d_registry.jsonl.")
    parser.add_argument("--self-test", action="store_true", help="Run full Lane D sandbox self-test.")
    args = parser.parse_args(argv)

    if args.self_test:
        res = run_self_test()
        return 0 if res.get("ok") else 1

    if args.lint:
        res = lint_lane_d_html(args.lint.read_text(encoding="utf-8"), opaque_canvas=args.opaque_canvas)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 2

    if args.probe:
        total_frames = max(3, int(round(args.duration * args.fps)))
        res = probe_3frame_sandbox_qa(
            args.probe,
            width=args.width,
            height=args.height,
            total_frames=total_frames,
            fps=args.fps,
            z_plane=args.z_plane,
            opaque_canvas=args.opaque_canvas,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 3

    if args.render:
        if not args.out:
            parser.error("--render requires --out <path.mov>")
        res = render_lane_d_component(
            args.render,
            args.out,
            width=args.width,
            height=args.height,
            duration_sec=args.duration,
            fps=args.fps,
            scale=args.scale,
            alpha_codec=args.alpha_codec,
            pattern_signature=args.pattern_signature,
            target_axis=args.target_axis,
            industry_pack=args.industry_pack,
            project_hash=args.project_hash,
            z_plane=args.z_plane,
            opaque_canvas=args.opaque_canvas,
            registry_path=args.registry,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 4

    if args.check_promotion:
        res = check_promotion_eligibility(args.check_promotion, registry_path=args.registry)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
