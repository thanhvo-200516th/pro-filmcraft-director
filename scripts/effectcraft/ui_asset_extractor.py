#!/usr/bin/env python3
"""ui_asset_extractor.py — Crisp Macro Real UI Cropper & PII Guard (Pillow).

Extracts sharp Macro Real UI regions from real web/app screenshots with
optional uniform-border auto-trim, Retina Lanczos upscaling + subtle unsharp
crispness, and PII protection (GaussianBlur radius 18 or clean skeleton
redaction bars for emails, phone numbers, and customer names).

Outputs JSON containing exported paths, final pixel dimensions, aspect ratios,
and ready-to-use SAAS.tiltedHeroCard / SAAS.realUiFrame snippets.

CLI Usage:
    # Single crop
    python3 ui_asset_extractor.py --input screenshot.png --out crop.png \\
        --crop 120,80,1280,720 --auto-trim --blur 180,120,240,28 --scale 2.0

    # Batch spec JSON
    python3 ui_asset_extractor.py --spec extract.json --out-dir ./cropped/
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

try:
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
except ImportError as exc:  # pragma: no cover
    print(
        json.dumps(
            {"ok": False, "error": f"Pillow (PIL) is required: {exc}"},
            ensure_ascii=False,
            indent=2,
        )
    )
    sys.exit(2)

DEFAULT_BLUR_RADIUS = 18.0
DEFAULT_REDACT_COLOR = "auto"
DEFAULT_TRIM_FUZZ = 12
_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")

_RESAMPLE_LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS")


class ExtractorError(RuntimeError):
    """Raised on invalid crop/spec parameters or image I/O errors."""


def parse_box(val: Any) -> tuple[int, int, int, int]:
    """Parse a rectangle from 'x,y,w,h', [x, y, w, h], or {'x','y','w','h'}."""
    if isinstance(val, str):
        parts = [p.strip() for p in val.split(",") if p.strip()]
        if len(parts) != 4:
            raise ExtractorError(f"Expected box 'x,y,w,h', got {val!r}")
        nums = [int(round(float(p))) for p in parts]
        x, y, w, h = nums
    elif isinstance(val, (list, tuple)):
        if len(val) != 4:
            raise ExtractorError(f"Expected 4-element box [x,y,w,h], got {val!r}")
        x, y, w, h = (int(round(float(v))) for v in val)
    elif isinstance(val, dict):
        x = int(round(float(val.get("x", 0))))
        y = int(round(float(val.get("y", 0))))
        w = int(round(float(val.get("w", val.get("width", 0)))))
        h = int(round(float(val.get("h", val.get("height", 0)))))
    else:
        raise ExtractorError(f"Unsupported box specification: {val!r}")

    if w <= 0 or h <= 0:
        raise ExtractorError(f"Box width and height must be positive, got ({x},{y},{w},{h})")
    return x, y, w, h


def _clamp_box(x: int, y: int, w: int, h: int, img_w: int, img_h: int) -> tuple[int, int, int, int] | None:
    x0 = max(0, min(img_w, x))
    y0 = max(0, min(img_h, y))
    x1 = max(0, min(img_w, x + w))
    y1 = max(0, min(img_h, y + h))
    if x1 <= x0 or y1 <= y0:
        return None
    return x0, y0, x1, y1


def _parse_hex_rgba(color_str: str) -> tuple[int, int, int, int]:
    m = _HEX_RE.match(color_str.strip())
    if not m:
        raise ExtractorError(f"Invalid hex color {color_str!r}; expected #RGB, #RRGGBB, or #RRGGBBAA")
    hx = m.group(1)
    if len(hx) == 3:
        r, g, b = (int(c * 2, 16) for c in hx)
        return (r, g, b, 255)
    if len(hx) == 6:
        return (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16), 255)
    return (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16), int(hx[6:8], 16))


def _auto_redact_color(img: Image.Image, box: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """Sample surrounding UI surface and pick a clean subtle skeleton redaction tone."""
    x0, y0, x1, y1 = box
    w, h = img.size
    rgb = img.convert("RGB")
    samples: list[tuple[int, int, int]] = []

    ring_coords: list[tuple[int, int]] = []
    step_x = max(1, (x1 - x0) // 16)
    step_y = max(1, (y1 - y0) // 8)
    for px in range(x0, x1, step_x):
        if y0 - 2 >= 0:
            ring_coords.append((px, y0 - 2))
        if y1 + 1 < h:
            ring_coords.append((px, y1 + 1))
    for py in range(y0, y1, step_y):
        if x0 - 2 >= 0:
            ring_coords.append((x0 - 2, py))
        if x1 + 1 < w:
            ring_coords.append((x1 + 1, py))

    for cx, cy in ring_coords:
        samples.append(rgb.getpixel((cx, cy)))

    if not samples:
        return (30, 41, 59, 255)

    rs = sorted(p[0] for p in samples)
    gs = sorted(p[1] for p in samples)
    bs = sorted(p[2] for p in samples)
    mid = len(samples) // 2
    r, g, b = rs[mid], gs[mid], bs[mid]
    luma = 0.299 * r + 0.587 * g + 0.114 * b

    # Shift slightly darker on light UI, slightly lighter on dark UI for clean skeleton pill
    if luma >= 145:
        return (max(0, r - 28), max(0, g - 26), max(0, b - 22), 255)
    return (min(255, r + 28), min(255, g + 30), min(255, b + 36), 255)


def apply_pii_blur(img: Image.Image, box_xywh: tuple[int, int, int, int], radius: float = DEFAULT_BLUR_RADIUS) -> bool:
    """Apply clean GaussianBlur (default radius=18) inside box without edge bleed artifacts."""
    clamped = _clamp_box(*box_xywh, img.width, img.height)
    if clamped is None:
        return False
    x0, y0, x1, y1 = clamped
    rad = max(1.0, float(radius))
    pad = int(math.ceil(rad * 2.0))

    ex0 = max(0, x0 - pad)
    ey0 = max(0, y0 - pad)
    ex1 = min(img.width, x1 + pad)
    ey1 = min(img.height, y1 + pad)

    patch = img.crop((ex0, ey0, ex1, ey1))
    blurred = patch.filter(ImageFilter.GaussianBlur(radius=rad))
    inner = blurred.crop((x0 - ex0, y0 - ey0, x1 - ex0, y1 - ey0))
    img.paste(inner, (x0, y0))
    return True


def apply_pii_redact(
    img: Image.Image,
    box_xywh: tuple[int, int, int, int],
    color: str = DEFAULT_REDACT_COLOR,
    corner_radius: int = 6,
) -> bool:
    """Cover PII region with a clean solid/skeleton rounded bar."""
    clamped = _clamp_box(*box_xywh, img.width, img.height)
    if clamped is None:
        return False
    x0, y0, x1, y1 = clamped
    rgba = _auto_redact_color(img, clamped) if str(color).strip().lower() == "auto" else _parse_hex_rgba(str(color))

    bw = x1 - x0
    bh = y1 - y0
    cr = max(0, min(int(corner_radius), bw // 2, bh // 2))
    draw = ImageDraw.Draw(img, "RGBA")
    draw.rounded_rectangle([x0, y0, x1 - 1, y1 - 1], radius=cr, fill=rgba)
    return True


def _normalize_pii_entry(raw: Any, kind: str, default_radius: float, default_color: str, default_space: str) -> dict[str, Any]:
    if isinstance(raw, dict):
        box = parse_box(raw.get("box", raw))
        return {
            "kind": kind,
            "box": box,
            "radius": float(raw.get("radius", default_radius)),
            "color": str(raw.get("color", default_color)),
            "corner_radius": int(raw.get("corner_radius", 6)),
            "space": str(raw.get("space", default_space)).strip().lower(),
            "label": str(raw.get("label", "")),
        }
    return {
        "kind": kind,
        "box": parse_box(raw),
        "radius": float(default_radius),
        "color": str(default_color),
        "corner_radius": 6,
        "space": default_space,
        "label": "",
    }


def auto_trim_image(
    img: Image.Image,
    fuzz: int = DEFAULT_TRIM_FUZZ,
    pad: int = 0,
) -> tuple[Image.Image, tuple[int, int, int, int] | None]:
    """Trim transparent or uniform solid borders cleanly around UI content."""
    w, h = img.size
    if w <= 2 or h <= 2:
        return img, None

    # 1. If RGBA has transparent margins, inspect alpha bounding box first
    bbox: tuple[int, int, int, int] | None = None
    if img.mode == "RGBA":
        alpha = img.getchannel("A")
        a_bbox = alpha.getbbox()
        if a_bbox and a_bbox != (0, 0, w, h):
            bbox = a_bbox

    # 2. Check uniform solid background color from the 4 corners
    if bbox is None:
        rgb = img.convert("RGB")
        corners = [
            rgb.getpixel((0, 0)),
            rgb.getpixel((w - 1, 0)),
            rgb.getpixel((0, h - 1)),
            rgb.getpixel((w - 1, h - 1)),
        ]
        # Use median corner color as background reference
        bg_color = (
            sorted(c[0] for c in corners)[1],
            sorted(c[1] for c in corners)[1],
            sorted(c[2] for c in corners)[1],
        )
        bg = Image.new("RGB", (w, h), bg_color)
        diff = ImageChops.difference(rgb, bg).convert("L")
        thr = max(0, int(fuzz))
        mask = diff.point(lambda v: 255 if v > thr else 0)
        c_bbox = mask.getbbox()
        if c_bbox and c_bbox != (0, 0, w, h):
            bbox = c_bbox

    if bbox is None:
        return img, None

    x0, y0, x1, y1 = bbox
    p = max(0, int(pad))
    x0 = max(0, x0 - p)
    y0 = max(0, y0 - p)
    x1 = min(w, x1 + p)
    y1 = min(h, y1 + p)
    if x1 <= x0 or y1 <= y0:
        return img, None

    return img.crop((x0, y0, x1, y1)), (x0, y0, x1 - x0, y1 - y0)


def _aspect_label(w: int, h: int) -> str:
    if w <= 0 or h <= 0:
        return "0:0"
    ratio = w / float(h)
    known = [
        (16 / 9, "16:9"),
        (16 / 10, "16:10"),
        (3 / 2, "3:2"),
        (4 / 3, "4:3"),
        (1.0, "1:1"),
        (4 / 5, "4:5"),
        (9 / 16, "9:16"),
        (21 / 9, "21:9"),
    ]
    for r, lbl in known:
        if abs(ratio - r) / r <= 0.04:
            return lbl
    g = math.gcd(w, h)
    rw, rh = w // g, h // g
    if rw <= 32 and rh <= 32:
        return f"{rw}:{rh}"
    return f"{ratio:.2f}:1"


def _build_snippets(asset_id: str, out_path: Path, width: int, height: int) -> dict[str, str]:
    safe_name = re.sub(r"[^A-Za-z0-9_]+", "_", asset_id).strip("_") or "RealUI"
    path_js = json.dumps(str(out_path.resolve()), ensure_ascii=False)

    # Fit nicely inside a 1920x1080 hero stage (max 1360x780) while preserving exact aspect ratio
    max_w, max_h = 1360, 780
    scale_fit = min(max_w / max(1, width), max_h / max(1, height), 1.0)
    disp_w = int(round(width * scale_fit))
    disp_h = int(round(height * scale_fit))
    # For smaller macro UI cards, allow upscaling on stage up to 1.25x if needed
    if disp_w < 640 and disp_h < 420:
        up = min(960 / max(1, width), 640 / max(1, height), 2.0)
        disp_w = int(round(width * up))
        disp_h = int(round(height * up))

    tilted = (
        f"SAAS.tiltedHeroCard(comp, {path_js}, {{\n"
        f"  name: '{safe_name}_HeroCard',\n"
        f"  w: {disp_w}, h: {disp_h},\n"
        f"  round: 20, rotY: -12, rotX: 5,\n"
        f"  inPoint: 0.4, outPoint: 5.0\n"
        f"}});"
    )
    frame = (
        f"SAAS.realUiFrame(comp, {path_js}, {{\n"
        f"  name: '{safe_name}_Frame',\n"
        f"  w: {disp_w}, h: {disp_h},\n"
        f"  round: 18, fit: 'cover', shadow: true,\n"
        f"  inSec: 0.4, inDur: 0.5\n"
        f"}});"
    )
    return {"tiltedHeroCard": tilted, "realUiFrame": frame}


def extract_one(
    input_path: Path,
    out_path: Path,
    asset_id: str,
    crop_box: tuple[int, int, int, int] | None = None,
    auto_trim: bool = False,
    trim_fuzz: int = DEFAULT_TRIM_FUZZ,
    trim_pad: int = 0,
    scale: float = 1.0,
    sharpen: bool = True,
    pii_entries: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if not input_path.is_file():
        raise ExtractorError(f"Input image not found: {input_path}")

    with Image.open(input_path) as raw_img:
        src_w, src_h = raw_img.size
        has_alpha = raw_img.mode in ("RGBA", "LA") or ("transparency" in raw_img.info)
        work = raw_img.convert("RGBA" if has_alpha else "RGB")

    pii_list = pii_entries or []
    blur_count = 0
    redact_count = 0

    # 1. Apply source-space PII blur/redact BEFORE cropping (cleanest edges, exact inspector coords)
    for entry in pii_list:
        if entry["space"] != "crop":
            if entry["kind"] == "blur":
                if apply_pii_blur(work, entry["box"], radius=entry["radius"]):
                    blur_count += 1
            elif entry["kind"] == "redact":
                if apply_pii_redact(
                    work,
                    entry["box"],
                    color=entry["color"],
                    corner_radius=entry["corner_radius"],
                ):
                    redact_count += 1

    # 2. Crop requested ROI
    actual_crop: list[int]
    if crop_box is not None:
        clamped = _clamp_box(*crop_box, work.width, work.height)
        if clamped is None:
            raise ExtractorError(
                f"Crop box {crop_box} falls completely outside source image ({work.width}x{work.height})"
            )
        x0, y0, x1, y1 = clamped
        work = work.crop((x0, y0, x1, y1))
        actual_crop = [x0, y0, x1 - x0, y1 - y0]
    else:
        actual_crop = [0, 0, work.width, work.height]

    # 3. Apply crop-space PII blur/redact AFTER cropping
    for entry in pii_list:
        if entry["space"] == "crop":
            if entry["kind"] == "blur":
                if apply_pii_blur(work, entry["box"], radius=entry["radius"]):
                    blur_count += 1
            elif entry["kind"] == "redact":
                if apply_pii_redact(
                    work,
                    entry["box"],
                    color=entry["color"],
                    corner_radius=entry["corner_radius"],
                ):
                    redact_count += 1

    # 4. Optional auto-trim uniform margins
    trim_bbox: list[int] | None = None
    did_trim = False
    if auto_trim:
        work, t_box = auto_trim_image(work, fuzz=trim_fuzz, pad=trim_pad)
        if t_box is not None:
            did_trim = True
            trim_bbox = list(t_box)

    # 5. Optional crisp Retina scaling
    sc = float(scale)
    if sc <= 0:
        raise ExtractorError(f"Scale must be > 0, got {sc}")
    if abs(sc - 1.0) > 1e-4:
        new_w = max(1, int(round(work.width * sc)))
        new_h = max(1, int(round(work.height * sc)))
        work = work.resize((new_w, new_h), _RESAMPLE_LANCZOS)
        if sharpen and sc > 1.0:
            # Subtle unsharp mask preserves crisp UI text edges without ringing
            work = work.filter(ImageFilter.UnsharpMask(radius=0.8, percent=45, threshold=3))

    out_path = out_path.expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ext = out_path.suffix.lower()
    if ext in (".jpg", ".jpeg") and work.mode == "RGBA":
        work = work.convert("RGB")
    save_kwargs: dict[str, Any] = {}
    if ext == ".png":
        save_kwargs["optimize"] = True
    elif ext in (".jpg", ".jpeg", ".webp"):
        save_kwargs["quality"] = 95
    work.save(out_path, **save_kwargs)

    out_w, out_h = work.size
    ratio = round(out_w / float(max(1, out_h)), 4)

    return {
        "id": asset_id,
        "path": str(out_path),
        "source": str(input_path.resolve()),
        "source_size": [src_w, src_h],
        "crop_box": actual_crop,
        "auto_trimmed": did_trim,
        "trim_bbox": trim_bbox,
        "scale": round(sc, 3),
        "width": out_w,
        "height": out_h,
        "aspect_ratio": ratio,
        "aspect_label": _aspect_label(out_w, out_h),
        "pii_applied": {
            "blur_count": blur_count,
            "redact_count": redact_count,
        },
        "snippets": _build_snippets(asset_id, out_path, out_w, out_h),
    }


def _resolve_input_path(raw_path: str, spec_dir: Path | None = None) -> Path:
    p = Path(raw_path).expanduser()
    if p.is_file():
        return p.resolve()
    if not p.is_absolute() and spec_dir is not None:
        cand = (spec_dir / p).resolve()
        if cand.is_file():
            return cand
    return p.resolve()


def run_batch(spec_path: Path, out_dir: Path, sharpen: bool = True) -> dict[str, Any]:
    if not spec_path.is_file():
        raise ExtractorError(f"Spec JSON not found: {spec_path}")
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    if not isinstance(spec, dict):
        raise ExtractorError("Batch spec must be a JSON object")

    spec_dir = spec_path.parent
    out_dir = out_dir.expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    global_input = spec.get("input") or spec.get("source")
    default_blur_r = float(spec.get("blur_radius", DEFAULT_BLUR_RADIUS))
    default_redact_c = str(spec.get("redact_color", DEFAULT_REDACT_COLOR))
    default_space = str(spec.get("pii_space", "source")).strip().lower()
    default_scale = float(spec.get("scale", 1.0))
    default_auto_trim = bool(spec.get("auto_trim", False))
    default_trim_fuzz = int(spec.get("trim_fuzz", DEFAULT_TRIM_FUZZ))
    default_trim_pad = int(spec.get("trim_pad", 0))

    global_pii: list[dict[str, Any]] = []
    for b in spec.get("pii_blur") or []:
        global_pii.append(_normalize_pii_entry(b, "blur", default_blur_r, default_redact_c, default_space))
    for r in spec.get("pii_redact") or []:
        global_pii.append(_normalize_pii_entry(r, "redact", default_blur_r, default_redact_c, default_space))

    crops_spec = spec.get("crops") or spec.get("items") or spec.get("regions") or []
    if not isinstance(crops_spec, list) or not crops_spec:
        raise ExtractorError("Spec JSON must include a non-empty 'crops' list")

    exports: list[dict[str, Any]] = []
    for idx, item in enumerate(crops_spec, start=1):
        if not isinstance(item, dict):
            raise ExtractorError(f"Crop item #{idx} must be a JSON object")
        cid = str(item.get("id") or f"crop_{idx:02d}")
        in_raw = item.get("input") or item.get("source") or global_input
        if not in_raw:
            raise ExtractorError(f"Crop '{cid}' has no 'input' image path")
        in_path = _resolve_input_path(str(in_raw), spec_dir)

        out_raw = item.get("out") or item.get("filename") or f"{cid}.png"
        out_p = Path(str(out_raw)).expanduser()
        if not out_p.is_absolute():
            out_p = out_dir / out_p

        crop_box = parse_box(item["crop"]) if item.get("crop") is not None else None
        item_space = str(item.get("pii_space", default_space)).strip().lower()
        item_blur_r = float(item.get("blur_radius", default_blur_r))
        item_redact_c = str(item.get("redact_color", default_redact_c))

        pii_entries = list(global_pii)
        for b in item.get("pii_blur") or item.get("blur") or []:
            pii_entries.append(_normalize_pii_entry(b, "blur", item_blur_r, item_redact_c, item_space))
        for r in item.get("pii_redact") or item.get("redact") or []:
            pii_entries.append(_normalize_pii_entry(r, "redact", item_blur_r, item_redact_c, item_space))

        res = extract_one(
            input_path=in_path,
            out_path=out_p,
            asset_id=cid,
            crop_box=crop_box,
            auto_trim=bool(item.get("auto_trim", default_auto_trim)),
            trim_fuzz=int(item.get("trim_fuzz", default_trim_fuzz)),
            trim_pad=int(item.get("trim_pad", default_trim_pad)),
            scale=float(item.get("scale", default_scale)),
            sharpen=bool(item.get("sharpen", sharpen)),
            pii_entries=pii_entries,
        )
        exports.append(res)

    return {
        "ok": True,
        "mode": "batch",
        "spec": str(spec_path.resolve()),
        "out_dir": str(out_dir),
        "count": len(exports),
        "exports": exports,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Extract crisp Macro Real UI crops from screenshots with Pillow + PII Guard."
    )
    ap.add_argument("--input", default=None, help="Input screenshot path (single crop mode)")
    ap.add_argument("--out", default=None, help="Output image path (single crop mode)")
    ap.add_argument("--crop", default=None, help="Crop box 'x,y,w,h' (single crop mode)")
    ap.add_argument("--auto-trim", action="store_true", help="Auto-trim uniform/transparent outer borders")
    ap.add_argument("--trim-fuzz", type=int, default=DEFAULT_TRIM_FUZZ, help=f"Border trim color tolerance (default: {DEFAULT_TRIM_FUZZ})")
    ap.add_argument("--trim-pad", type=int, default=0, help="Padding pixels preserved around auto-trimmed content")
    ap.add_argument(
        "--blur",
        action="extend",
        nargs="+",
        default=[],
        metavar="x,y,w,h",
        help="One or more PII GaussianBlur boxes 'x,y,w,h' (repeatable or space-separated)",
    )
    ap.add_argument(
        "--redact",
        action="extend",
        nargs="+",
        default=[],
        metavar="x,y,w,h",
        help="One or more PII solid/skeleton redaction boxes 'x,y,w,h' (repeatable or space-separated)",
    )
    ap.add_argument(
        "--blur-radius",
        type=float,
        default=DEFAULT_BLUR_RADIUS,
        help=f"GaussianBlur radius for PII boxes (default: {DEFAULT_BLUR_RADIUS})",
    )
    ap.add_argument(
        "--redact-color",
        default=DEFAULT_REDACT_COLOR,
        help="Hex color (e.g. #1E293B) or 'auto' for PII redaction bars (default: auto)",
    )
    ap.add_argument(
        "--pii-space",
        choices=("source", "crop"),
        default="source",
        help="Coordinate space for --blur/--redact boxes: 'source' (before crop, default) or 'crop' (after crop)",
    )
    ap.add_argument("--scale", type=float, default=1.0, help="Output scale factor (e.g. 2.0 for 2x Retina Macro UI)")
    ap.add_argument("--no-sharpen", action="store_true", help="Disable subtle UnsharpMask crispness when upscaling")

    # Batch mode
    ap.add_argument("--spec", default=None, help="Batch extraction JSON spec path")
    ap.add_argument("--out-dir", default=None, help="Output directory for batch extraction")
    ap.add_argument("--report", default=None, help="Optional JSON report output file path")
    args = ap.parse_args(argv)

    try:
        if args.spec:
            if not args.out_dir:
                raise ExtractorError("--out-dir is required when using --spec")
            result = run_batch(
                spec_path=Path(args.spec).expanduser(),
                out_dir=Path(args.out_dir).expanduser(),
                sharpen=not args.no_sharpen,
            )
        else:
            if not args.input or not args.out:
                raise ExtractorError("Provide --input and --out (single mode) OR --spec and --out-dir (batch mode)")
            in_path = Path(args.input).expanduser().resolve()
            out_path = Path(args.out).expanduser().resolve()
            crop_box = parse_box(args.crop) if args.crop else None

            pii_entries: list[dict[str, Any]] = []
            for raw_b in args.blur:
                pii_entries.append(
                    _normalize_pii_entry(raw_b, "blur", args.blur_radius, args.redact_color, args.pii_space)
                )
            for raw_r in args.redact:
                pii_entries.append(
                    _normalize_pii_entry(raw_r, "redact", args.blur_radius, args.redact_color, args.pii_space)
                )

            item = extract_one(
                input_path=in_path,
                out_path=out_path,
                asset_id=out_path.stem,
                crop_box=crop_box,
                auto_trim=args.auto_trim,
                trim_fuzz=args.trim_fuzz,
                trim_pad=args.trim_pad,
                scale=args.scale,
                sharpen=not args.no_sharpen,
                pii_entries=pii_entries,
            )
            result = {
                "ok": True,
                "mode": "single",
                "count": 1,
                "exports": [item],
            }
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1

    if args.report:
        rp = Path(args.report).expanduser().resolve()
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
