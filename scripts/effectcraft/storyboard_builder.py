#!/usr/bin/env python3
"""storyboard_builder.py — Offline Interactive HTML Storyboard & QA Gate Builder.

Generates a single-file, zero-dependency, Linear-inspired dark/light offline
HTML storyboard with Act-grouped Scene Cards, QA frame previews (base64 or relative),
Text-on-Screen, Voiceover (VO), Peak-Aligned SFX cues, Transition connectors,
interactive 4-Round Feedback Loop (@lopphovlog), and 10 Hard Quality Gates (G01-G10)
with live browser JSON feedback export.

CLI Usage:
    python3 storyboard_builder.py --plan plan.json --out storyboard.html \\
        [--qa-dir qa_frames/] [--vo-timeline vo/timeline.json] [--sfx-timeline sfx/sfx_timeline.json]

    python3 storyboard_builder.py --build-report report.json --out storyboard.html
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import mimetypes
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
_TIME_RE = re.compile(r"(?:^|[_\-\st])(\d+(?:\.\d+)?)s(?:[_\-\s.]|$)", re.IGNORECASE)
_NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")

QUALITY_GATES: list[dict[str, str]] = [
    {
        "id": "G01",
        "title": "Real UI First",
        "desc": "Ưu tiên ảnh/video giao diện thật (realUiFrame / realUiHtmlAsset / Macro UI sắc nét), không vẽ fake screen sơ sài.",
    },
    {
        "id": "G02",
        "title": "Typography & Tiếng Việt NFC",
        "desc": "Font Việt hóa chuẩn (BeVietnamPro / Inter), Unicode NFC, leading >= 1.32x, đọc rõ cả khi tắt tiếng.",
    },
    {
        "id": "G03",
        "title": "Zero Emoji-Box Guard",
        "desc": "Không có ô vuông thiếu glyph trên Linux fontdb; mọi biểu tượng dùng SAAS.icon() / PNG RGBA hoặc SVG.",
    },
    {
        "id": "G04",
        "title": "Motion Curves & No-Linear Law",
        "desc": "100% keyframe dùng đường cong mượt (BRAND / SNAP / SOFT / ease-in-out), cấm chuyển động linear cứng.",
    },
    {
        "id": "G05",
        "title": "Safe-Zone & Zero Overlap",
        "desc": "Không đè chữ, không lệch parent, tôn trọng biên an toàn (9:16 & 16:9) và giữ vùng tiêu điểm sạch.",
    },
    {
        "id": "G06",
        "title": "Pacing, Hook 5s & CTA Hold",
        "desc": "Hook mở đầu hút mắt trong 3–5s đầu, có biến đổi thị giác mỗi 2.5–4.0s, màn CTA cuối giữ đủ >= 2.5s.",
    },
    {
        "id": "G07",
        "title": "VO ↔ Scene Duration Sync",
        "desc": "Thời lượng cảnh khớp chặt file Voiceover (pad_before + audio_duration + pad_after), không cắt cụt lời.",
    },
    {
        "id": "G08",
        "title": "SFX Peak-Apex Alignment",
        "desc": "Đỉnh sóng whoosh/impact/click rơi khớp 100% frame cắt hoặc điểm chạm cursor, gain cân bằng không clip.",
    },
    {
        "id": "G09",
        "title": "PII & Brand Privacy Guard",
        "desc": "Đã blur/redact sạch email, SĐT, tên khách thật trên screenshot Real UI; màu sắc & logo đúng nhận diện.",
    },
    {
        "id": "G10",
        "title": "QA Frames Verified & 100% Portable",
        "desc": "Đã soi trực quan toàn bộ QA frames / contact sheet; dự án & script không hardcode đường dẫn cá nhân.",
    },
]

FEEDBACK_ROUNDS: list[dict[str, str]] = [
    {
        "id": "R1",
        "round": "Round 1",
        "title": "Baseline Zero-Guidance Audit",
        "focus": "Kiểm tra bản dựng đầu tiên: cấu trúc Act, nhịp cắt tổng thể, phân bổ thời lượng cảnh và nội dung truyền đạt.",
    },
    {
        "id": "R2",
        "round": "Round 2",
        "title": "Motion Speed & Easing Discipline",
        "focus": "Loại bỏ mọi keyframe linear; chuẩn hóa tốc độ chữ (đọc kịp khi tắt tiếng) và đường cong BRAND / SNAP / ease-in-out.",
    },
    {
        "id": "R3",
        "round": "Round 3",
        "title": "Visual Screenshot QA & Safe-Zone",
        "focus": "Soi từng QA frame: lỗi đè chữ, dấu tiếng Việt NFC, ô vuông emoji, độ sắc nét Real UI và che PII sạch sẽ.",
    },
    {
        "id": "R4",
        "round": "Round 4",
        "title": "Hook 5–10s Polish, Peak Audio & Portability",
        "focus": "Tối ưu 5–10s mở đầu (camera/motion hook), kiểm tra đỉnh SFX khớp cắt cảnh và xác nhận dự án 100% portable.",
    },
]


def _fmt_tc(sec: float) -> str:
    sec = max(0.0, float(sec))
    mins = int(sec // 60)
    rem = sec - mins * 60
    return f"{mins:02d}:{rem:04.1f}"


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _encode_image_src(img_path: Path, out_html: Path, image_mode: str) -> str:
    if not img_path.is_file():
        return ""
    if image_mode == "relative":
        try:
            return os.path.relpath(img_path.resolve(), out_html.resolve().parent).replace("\\", "/")
        except Exception:
            return img_path.resolve().as_uri()

    mime, _ = mimetypes.guess_type(str(img_path))
    if not mime:
        ext = img_path.suffix.lower()
        mime = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
            ".gif": "image/gif",
        }.get(ext, "image/png")
    raw = img_path.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _extract_time_from_filename(name: str) -> float | None:
    m = _TIME_RE.search(name)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            sys.stderr.write("[storyboard_builder] ignored exception at line 156\n")
    stem = Path(name).stem
    # Match patterns like "qa_04.50" or "frame_12.5"
    if any(tok in stem.lower() for tok in ("qa", "frame", "sec", "shot", "t_")):
        nums = _NUM_RE.findall(stem)
        if nums:
            try:
                return float(nums[-1])
            except ValueError:
                sys.stderr.write("[storyboard_builder] ignored exception at line 165\n")
    return None


def _scan_qa_dir(qa_dir: Path | None) -> list[dict[str, Any]]:
    if not qa_dir or not qa_dir.is_dir():
        return []
    frames: list[dict[str, Any]] = []
    for p in sorted(qa_dir.iterdir()):
        if not p.is_file() or p.suffix.lower() not in IMAGE_EXTS:
            continue
        if "contact_sheet" in p.stem.lower():
            continue
        t = _extract_time_from_filename(p.name)
        frames.append({"path": str(p.resolve()), "name": p.name, "time": t})
    return frames


def _extract_text_on_screen(raw: dict[str, Any]) -> list[str]:
    texts: list[str] = []
    for key in ("text_on_screen", "on_screen_text", "screen_text", "headline", "headlines", "copy", "captions"):
        val = raw.get(key)
        if isinstance(val, str) and val.strip():
            texts.append(val.strip())
        elif isinstance(val, list):
            for item in val:
                if isinstance(item, str) and item.strip():
                    texts.append(item.strip())
                elif isinstance(item, dict):
                    t = item.get("text") or item.get("label") or item.get("title")
                    if t:
                        texts.append(str(t).strip())

    # Extract text/labels from components list (saas-launch-16x9.json template format)
    comps = raw.get("components")
    if isinstance(comps, list):
        for c in comps:
            if not isinstance(c, dict):
                continue
            fn = str(c.get("fn") or "")
            if fn.endswith("addSfx"):
                continue
            parts: list[str] = []
            if c.get("text"):
                parts.append(str(c["text"]).strip())
            if c.get("label"):
                parts.append(str(c["label"]).strip())
            if c.get("value") is not None:
                val_str = f"{c['value']}{c.get('suffix', '')}"
                parts.append(val_str)
            if parts:
                joined = " — ".join(parts)
                if joined not in texts:
                    texts.append(joined)
            elif fn:
                short_fn = fn.replace("SAAS.", "")
                hint = c.get("source") or c.get("target_label") or c.get("asset") or ""
                desc = f"[{short_fn}] {hint}".strip()
                if desc not in texts:
                    texts.append(desc)

    if not texts and raw.get("visual"):
        texts.append(str(raw["visual"]).strip())
    return texts


def _extract_inline_sfx(raw: dict[str, Any]) -> list[dict[str, Any]]:
    cues: list[dict[str, Any]] = []
    raw_sfx = raw.get("sfx") or raw.get("sfx_cues")
    if isinstance(raw_sfx, list):
        for idx, item in enumerate(raw_sfx, start=1):
            if isinstance(item, str):
                cues.append({"id": f"sfx_{idx}", "sfx": item, "target_time": raw.get("start", 0.0), "align": "start"})
            elif isinstance(item, dict):
                cues.append(
                    {
                        "id": str(item.get("id") or item.get("sfx") or item.get("asset") or f"sfx_{idx}"),
                        "sfx": str(item.get("sfx") or item.get("asset") or item.get("name") or ""),
                        "target_time": float(
                            item.get("target_time")
                            if item.get("target_time") is not None
                            else item.get("time", item.get("t", raw.get("start", 0.0)))
                        ),
                        "start_time": item.get("start_time"),
                        "peak_sec": item.get("peak_sec"),
                        "align": str(item.get("align") or "start"),
                        "gain_db": item.get("gain_db"),
                    }
                )
    comps = raw.get("components")
    if isinstance(comps, list):
        for idx, c in enumerate(comps, start=1):
            if isinstance(c, dict) and str(c.get("fn") or "").endswith("addSfx"):
                asset = str(c.get("asset") or c.get("sfx") or f"sfx_{idx}")
                cues.append(
                    {
                        "id": asset.replace("sfx:", ""),
                        "sfx": asset,
                        "target_time": float(c.get("t", raw.get("start", 0.0))),
                        "align": str(c.get("align") or "peak"),
                        "gain_db": c.get("gain_db", -12),
                    }
                )
    return cues


def _normalize_plan_scenes(
    plan: dict[str, Any] | list[Any] | None,
    vo_data: dict[str, Any] | None,
    report_data: dict[str, Any] | None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Normalize diverse plan/report/VO JSON schemas into a uniform metadata + scenes list."""
    meta: dict[str, Any] = {
        "title": "EffectCraft SaaS Motion Storyboard",
        "resolution": "1920x1080",
        "fps": 30,
        "theme": "dark_saas",
        "aspect_ratio": "16:9",
        "project": "",
        "comp": "",
        "rendered_mp4": "",
        "warnings": [],
        "emoji_findings": [],
        "contact_sheet": "",
    }

    scenes: list[dict[str, Any]] = []

    if isinstance(plan, dict):
        meta["title"] = str(plan.get("title") or plan.get("name") or plan.get("template_id") or meta["title"])
        comp = plan.get("comp") or {}
        if isinstance(comp, dict):
            w = comp.get("width")
            h = comp.get("height")
            if w and h:
                meta["resolution"] = f"{w}x{h}"
            if comp.get("fps"):
                meta["fps"] = comp["fps"]
            if comp.get("theme"):
                meta["theme"] = str(comp["theme"])
        if plan.get("aspect_ratio"):
            meta["aspect_ratio"] = str(plan["aspect_ratio"])

        cursor = 0.0

        # Case 1: top-level "scenes" list
        if isinstance(plan.get("scenes"), list) and plan["scenes"]:
            for idx, sc in enumerate(plan["scenes"], start=1):
                if not isinstance(sc, dict):
                    continue
                start = float(sc["start"]) if sc.get("start") is not None else cursor
                if sc.get("end") is not None:
                    end = float(sc["end"])
                    dur = max(0.0, end - start)
                elif sc.get("duration") is not None:
                    dur = float(sc["duration"])
                    end = start + dur
                else:
                    dur = 4.0
                    end = start + dur
                cursor = max(cursor, end)

                act_label = str(sc.get("act") or sc.get("act_name") or sc.get("group") or "Act 1")
                scenes.append(
                    {
                        "id": str(sc.get("id") or f"SC{idx:02d}"),
                        "act": act_label,
                        "title": str(sc.get("title") or sc.get("name") or sc.get("id") or f"Scene {idx}"),
                        "start": round(start, 3),
                        "end": round(end, 3),
                        "duration": round(dur, 3),
                        "text_on_screen": _extract_text_on_screen(sc),
                        "vo_text": str(sc.get("vo") or sc.get("voiceover") or sc.get("narration") or ""),
                        "vo_meta": None,
                        "transition": str(sc.get("transition") or sc.get("transition_out") or ""),
                        "notes": str(sc.get("notes") or sc.get("direction") or ""),
                        "sfx": _extract_inline_sfx(sc),
                        "explicit_frame": str(sc.get("qa_frame") or sc.get("frame") or sc.get("image") or ""),
                        "frames": [],
                    }
                )

        # Case 2: "acts" list (either each act has nested "scenes", or each act is itself a scene card)
        elif isinstance(plan.get("acts"), list) and plan["acts"]:
            for a_idx, act in enumerate(plan["acts"], start=1):
                if not isinstance(act, dict):
                    continue
                act_id = str(act.get("id") or f"act{a_idx}")
                act_name = str(act.get("name") or act.get("title") or f"Act {a_idx}")
                if isinstance(act.get("scenes"), list) and act["scenes"]:
                    for s_idx, sc in enumerate(act["scenes"], start=1):
                        if not isinstance(sc, dict):
                            continue
                        start = float(sc["start"]) if sc.get("start") is not None else cursor
                        if sc.get("end") is not None:
                            end = float(sc["end"])
                            dur = max(0.0, end - start)
                        elif sc.get("duration") is not None:
                            dur = float(sc["duration"])
                            end = start + dur
                        else:
                            dur = 4.0
                            end = start + dur
                        cursor = max(cursor, end)
                        scenes.append(
                            {
                                "id": str(sc.get("id") or f"A{a_idx}_SC{s_idx:02d}"),
                                "act": act_name,
                                "title": str(sc.get("title") or sc.get("name") or sc.get("id") or f"Scene {s_idx}"),
                                "start": round(start, 3),
                                "end": round(end, 3),
                                "duration": round(dur, 3),
                                "text_on_screen": _extract_text_on_screen(sc),
                                "vo_text": str(sc.get("vo") or sc.get("voiceover") or sc.get("narration") or ""),
                                "vo_meta": None,
                                "transition": str(sc.get("transition") or sc.get("transition_out") or ""),
                                "notes": str(sc.get("notes") or sc.get("direction") or ""),
                                "sfx": _extract_inline_sfx(sc),
                                "explicit_frame": str(sc.get("qa_frame") or sc.get("frame") or sc.get("image") or ""),
                                "frames": [],
                            }
                        )
                else:
                    start = float(act["start"]) if act.get("start") is not None else cursor
                    if act.get("end") is not None:
                        end = float(act["end"])
                        dur = max(0.0, end - start)
                    elif act.get("duration") is not None:
                        dur = float(act["duration"])
                        end = start + dur
                    else:
                        dur = 5.0
                        end = start + dur
                    cursor = max(cursor, end)
                    scenes.append(
                        {
                            "id": act_id,
                            "act": f"Act {a_idx}",
                            "title": act_name,
                            "start": round(start, 3),
                            "end": round(end, 3),
                            "duration": round(dur, 3),
                            "text_on_screen": _extract_text_on_screen(act),
                            "vo_text": str(act.get("vo") or act.get("voiceover") or act.get("narration") or ""),
                            "vo_meta": None,
                            "transition": str(act.get("transition") or act.get("transition_out") or ""),
                            "notes": str(act.get("notes") or act.get("direction") or ""),
                            "sfx": _extract_inline_sfx(act),
                            "explicit_frame": str(act.get("qa_frame") or act.get("frame") or act.get("image") or ""),
                            "frames": [],
                        }
                    )

    elif isinstance(plan, list):
        cursor = 0.0
        for idx, sc in enumerate(plan, start=1):
            if not isinstance(sc, dict):
                continue
            start = float(sc["start"]) if sc.get("start") is not None else cursor
            dur = float(sc.get("duration") or (float(sc["end"]) - start if sc.get("end") is not None else 4.0))
            end = start + dur
            cursor = max(cursor, end)
            scenes.append(
                {
                    "id": str(sc.get("id") or f"SC{idx:02d}"),
                    "act": str(sc.get("act") or "Act 1"),
                    "title": str(sc.get("title") or sc.get("name") or f"Scene {idx}"),
                    "start": round(start, 3),
                    "end": round(end, 3),
                    "duration": round(dur, 3),
                    "text_on_screen": _extract_text_on_screen(sc),
                    "vo_text": str(sc.get("vo") or sc.get("voiceover") or ""),
                    "vo_meta": None,
                    "transition": str(sc.get("transition") or ""),
                    "notes": str(sc.get("notes") or ""),
                    "sfx": _extract_inline_sfx(sc),
                    "explicit_frame": str(sc.get("qa_frame") or sc.get("frame") or sc.get("image") or ""),
                    "frames": [],
                }
            )

    # Enrich metadata from build report
    if isinstance(report_data, dict):
        if report_data.get("project"):
            meta["project"] = str(report_data["project"])
            if plan is None:
                meta["title"] = f"{Path(meta['project']).stem} — Build QA Storyboard"
        if report_data.get("comp"):
            meta["comp"] = str(report_data["comp"])
        if report_data.get("rendered_mp4"):
            meta["rendered_mp4"] = str(report_data["rendered_mp4"])
        if isinstance(report_data.get("warnings"), list):
            meta["warnings"] = [str(w) for w in report_data["warnings"]]
        if isinstance(report_data.get("emoji_findings"), list):
            meta["emoji_findings"] = report_data["emoji_findings"]
        if report_data.get("qa_contact_sheet"):
            meta["contact_sheet"] = str(report_data["qa_contact_sheet"])

    # If no scenes came from plan, derive from VO timeline or build report QA frames
    if not scenes and isinstance(vo_data, dict) and isinstance(vo_data.get("scenes"), list):
        for idx, vs in enumerate(vo_data["scenes"], start=1):
            if not isinstance(vs, dict):
                continue
            start = float(vs.get("start") or 0.0)
            dur = float(vs.get("duration") or 4.0)
            end = float(vs.get("end") if vs.get("end") is not None else start + dur)
            scenes.append(
                {
                    "id": str(vs.get("id") or f"SC{idx:02d}"),
                    "act": f"Act {((idx - 1) // 2) + 1}",
                    "title": str(vs.get("title") or vs.get("id") or f"Scene {idx}"),
                    "start": round(start, 3),
                    "end": round(end, 3),
                    "duration": round(dur, 3),
                    "text_on_screen": [],
                    "vo_text": str(vs.get("text") or ""),
                    "vo_meta": vs,
                    "transition": "Cut",
                    "notes": "",
                    "sfx": [],
                    "explicit_frame": "",
                    "frames": [],
                }
            )

    if not scenes and isinstance(report_data, dict) and isinstance(report_data.get("qa_frames"), list):
        raw_frames = report_data["qa_frames"]
        parsed_rf: list[tuple[float, str]] = []
        for idx, item in enumerate(raw_frames, start=1):
            if isinstance(item, dict):
                t = float(item.get("time") if item.get("time") is not None else idx * 3.0)
                p = str(item.get("path") or item.get("file") or "")
            else:
                p = str(item)
                t_ext = _extract_time_from_filename(Path(p).name)
                t = t_ext if t_ext is not None else float(idx * 3.0)
            parsed_rf.append((t, p))
        parsed_rf.sort(key=lambda x: x[0])

        for idx, (t, p) in enumerate(parsed_rf, start=1):
            next_t = parsed_rf[idx][0] if idx < len(parsed_rf) else (t + 3.0)
            dur = max(0.5, round(next_t - t, 3))
            scenes.append(
                {
                    "id": f"QA{idx:02d}",
                    "act": "QA Captures",
                    "title": f"Captured Frame @ {_fmt_tc(t)}",
                    "start": round(t, 3),
                    "end": round(t + dur, 3),
                    "duration": dur,
                    "text_on_screen": [Path(p).name] if p else [],
                    "vo_text": "",
                    "vo_meta": None,
                    "transition": "Cut" if idx < len(parsed_rf) else "",
                    "notes": f"Auto-generated from build report QA frame ({t:.2f}s).",
                    "sfx": [],
                    "explicit_frame": p,
                    "frames": [],
                }
            )

    return meta, scenes


def _attach_vo_timeline(scenes: list[dict[str, Any]], vo_data: dict[str, Any] | None) -> None:
    if not isinstance(vo_data, dict):
        return
    by_id = vo_data.get("by_id") if isinstance(vo_data.get("by_id"), dict) else {}
    vo_list = vo_data.get("scenes") if isinstance(vo_data.get("scenes"), list) else []

    for sc in scenes:
        matched = by_id.get(sc["id"])
        if not matched:
            # Overlap fallback
            s0, s1 = sc["start"], sc["end"]
            best_ov = 0.0
            for vs in vo_list:
                if not isinstance(vs, dict):
                    continue
                v0 = float(vs.get("start") or 0.0)
                v1 = float(vs.get("end") or v0)
                ov = min(s1, v1) - max(s0, v0)
                if ov > best_ov:
                    best_ov = ov
                    matched = vs
        if isinstance(matched, dict):
            sc["vo_meta"] = matched
            if not sc["vo_text"] and matched.get("text"):
                sc["vo_text"] = str(matched["text"])


def _attach_sfx_timeline(scenes: list[dict[str, Any]], sfx_data: dict[str, Any] | None) -> None:
    if not isinstance(sfx_data, dict):
        return
    cues = sfx_data.get("cues")
    if not isinstance(cues, list):
        return

    for cue in cues:
        if not isinstance(cue, dict):
            continue
        c_scene = str(cue.get("scene") or "").strip()
        t = float(
            cue.get("target_time")
            if cue.get("target_time") is not None
            else cue.get("time", cue.get("start_time", 0.0))
        )
        target_sc = None
        if c_scene:
            for sc in scenes:
                if sc["id"] == c_scene:
                    target_sc = sc
                    break
        if target_sc is None:
            for idx, sc in enumerate(scenes):
                is_last = idx == len(scenes) - 1
                if (sc["start"] - 0.15) <= t < sc["end"] or (is_last and t >= sc["start"] - 0.15):
                    target_sc = sc
                    break
        if target_sc is None and scenes:
            target_sc = min(scenes, key=lambda s: abs(((s["start"] + s["end"]) * 0.5) - t))
        if target_sc is not None:
            existing_ids = {str(x.get("id")) for x in target_sc["sfx"]}
            cid = str(cue.get("id") or cue.get("sfx") or "sfx")
            if cid in existing_ids:
                # Replace inline placeholder with exact measured cue
                target_sc["sfx"] = [x for x in target_sc["sfx"] if str(x.get("id")) != cid]
            target_sc["sfx"].append(cue)

    for sc in scenes:
        sc["sfx"].sort(key=lambda c: float(c.get("target_time", c.get("time", c.get("start_time", 0.0)))))


def _attach_qa_frames(
    scenes: list[dict[str, Any]],
    qa_frames_pool: list[dict[str, Any]],
    base_dirs: list[Path],
    out_html: Path,
    image_mode: str,
) -> None:
    used_paths: set[str] = set()

    # 1. Explicit frame paths on scenes
    for sc in scenes:
        exp = sc.get("explicit_frame")
        if exp:
            p = Path(exp).expanduser()
            resolved: Path | None = None
            if p.is_file():
                resolved = p.resolve()
            else:
                for bd in base_dirs:
                    cand = (bd / exp).resolve()
                    if cand.is_file():
                        resolved = cand
                        break
            if resolved:
                src = _encode_image_src(resolved, out_html, image_mode)
                if src:
                    t = _extract_time_from_filename(resolved.name)
                    sc["frames"].append(
                        {"name": resolved.name, "path": str(resolved), "time": t, "src": src}
                    )
                    used_paths.add(str(resolved))

    # 2. Match remaining pool frames by scene ID in filename or timestamp range
    for item in qa_frames_pool:
        fpath = Path(item["path"])
        if str(fpath.resolve()) in used_paths or not fpath.is_file():
            continue
        fname_l = fpath.name.lower()
        matched_sc = None

        # 2a. Scene ID match
        for sc in scenes:
            sid = sc["id"].lower()
            if sid and (sid in fname_l):
                matched_sc = sc
                break

        # 2b. Timestamp range match
        if matched_sc is None and item.get("time") is not None:
            ft = float(item["time"])
            for idx, sc in enumerate(scenes):
                is_last = idx == len(scenes) - 1
                if sc["start"] <= ft < sc["end"] or (is_last and ft >= sc["start"]):
                    matched_sc = sc
                    break

        if matched_sc is not None:
            src = _encode_image_src(fpath, out_html, image_mode)
            if src:
                matched_sc["frames"].append(
                    {"name": fpath.name, "path": str(fpath.resolve()), "time": item.get("time"), "src": src}
                )
                used_paths.add(str(fpath.resolve()))

    # 3. Ordered fallback if there are still unmatched frames and empty scenes
    remaining = [it for it in qa_frames_pool if str(Path(it["path"]).resolve()) not in used_paths]
    empty_scenes = [sc for sc in scenes if not sc["frames"]]
    if remaining and empty_scenes:
        for sc, item in zip(empty_scenes, remaining):
            fpath = Path(item["path"])
            if fpath.is_file():
                src = _encode_image_src(fpath, out_html, image_mode)
                if src:
                    sc["frames"].append(
                        {"name": fpath.name, "path": str(fpath.resolve()), "time": item.get("time"), "src": src}
                    )


def _render_html(meta: dict[str, Any], scenes: list[dict[str, Any]], contact_sheet_src: str) -> str:
    total_dur = max((sc["end"] for sc in scenes), default=0.0)
    acts_order: list[str] = []
    for sc in scenes:
        if sc["act"] not in acts_order:
            acts_order.append(sc["act"])

    slug = re.sub(r"[^a-z0-9]+", "-", meta["title"].lower()).strip("-") or "storyboard"
    generated_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    payload = {
        "slug": slug,
        "generated_utc": generated_utc,
        "meta": meta,
        "total_duration": round(total_dur, 3),
        "acts": acts_order,
        "scenes": [
            {
                "id": sc["id"],
                "act": sc["act"],
                "title": sc["title"],
                "start": sc["start"],
                "end": sc["end"],
                "duration": sc["duration"],
                "text_on_screen": sc["text_on_screen"],
                "vo_text": sc["vo_text"],
                "transition": sc["transition"],
                "sfx_count": len(sc["sfx"]),
            }
            for sc in scenes
        ],
        "gates": QUALITY_GATES,
        "rounds": FEEDBACK_ROUNDS,
    }
    safe_json_blob = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")

    # Build Timeline Scrubber HTML
    scrubber_parts: list[str] = []
    act_palette = ["#6366F1", "#8B5CF6", "#0EA5E9", "#10B981", "#F59E0B", "#EC4899"]
    act_color_map = {act: act_palette[i % len(act_palette)] for i, act in enumerate(acts_order)}

    for sc in scenes:
        pct = (sc["duration"] / total_dur * 100.0) if total_dur > 0 else (100.0 / max(1, len(scenes)))
        color = act_color_map.get(sc["act"], "#6366F1")
        scrubber_parts.append(
            f'<button class="scrub-seg" style="flex:{max(pct, 3.0):.3f};--seg-color:{color}" '
            f'data-jump="{html.escape(sc["id"])}" '
            f'title="{html.escape(sc["id"])} · {html.escape(sc["title"])} ({_fmt_tc(sc["start"])} → {_fmt_tc(sc["end"])})">'
            f'<span class="scrub-id">{html.escape(sc["id"])}</span>'
            f'<span class="scrub-dur">{sc["duration"]:.1f}s</span>'
            f"</button>"
        )

    # Build Act Filter Chips
    filter_chips = ['<button class="chip active" data-act="ALL">All Acts</button>']
    for act in acts_order:
        cnt = sum(1 for s in scenes if s["act"] == act)
        filter_chips.append(
            f'<button class="chip" data-act="{html.escape(act)}">{html.escape(act)} <span class="chip-cnt">{cnt}</span></button>'
        )

    # Build Act-grouped Scene Cards
    acts_sections_html: list[str] = []
    global_idx = 0
    for act in acts_order:
        act_scenes = [s for s in scenes if s["act"] == act]
        act_start = min((s["start"] for s in act_scenes), default=0.0)
        act_end = max((s["end"] for s in act_scenes), default=0.0)
        act_color = act_color_map.get(act, "#6366F1")

        cards_html: list[str] = []
        for idx_in_act, sc in enumerate(act_scenes):
            global_idx += 1
            sid = html.escape(sc["id"])
            stitle = html.escape(sc["title"])
            tc_range = f"{_fmt_tc(sc['start'])} → {_fmt_tc(sc['end'])}"
            dur_lbl = f"{sc['duration']:.2f}s"

            # QA Frame preview
            if sc["frames"]:
                primary = sc["frames"][0]
                thumb_btns = ""
                if len(sc["frames"]) > 1:
                    t_items = []
                    for fi, fr in enumerate(sc["frames"]):
                        ft_lbl = f"{fr['time']:.1f}s" if fr.get("time") is not None else f"#{fi+1}"
                        active_cls = " active" if fi == 0 else ""
                        t_items.append(
                            f'<button class="frame-tab{active_cls}" data-frame-src="{html.escape(fr["src"])}" '
                            f'data-frame-cap="{sid} · {html.escape(fr["name"])}">{html.escape(ft_lbl)}</button>'
                        )
                    thumb_btns = f'<div class="frame-tabs">{"".join(t_items)}</div>'
                media_html = (
                    f'<div class="frame-box">'
                    f'<img class="qa-img" src="{html.escape(primary["src"])}" '
                    f'alt="{sid} QA frame" data-zoom-cap="{sid} · {stitle} ({tc_range})" loading="lazy">'
                    f'<span class="frame-badge">{html.escape(primary["name"])}</span>'
                    f"{thumb_btns}"
                    f"</div>"
                )
            else:
                mid_t = (sc["start"] + sc["end"]) * 0.5
                media_html = (
                    f'<div class="frame-box frame-empty">'
                    f'<div class="empty-grid"></div>'
                    f'<div class="empty-label">'
                    f'<span class="empty-title">No QA Frame Attached</span>'
                    f'<span class="empty-sub">Target mid-frame: {_fmt_tc(mid_t)} ({mid_t:.2f}s)</span>'
                    f"</div></div>"
                )

            # Text on screen
            if sc["text_on_screen"]:
                tos_items = "".join(f"<li>{html.escape(t)}</li>" for t in sc["text_on_screen"])
                tos_html = f'<ul class="tos-list">{tos_items}</ul>'
            else:
                tos_html = '<div class="muted-line">— Không có text-on-screen khai báo —</div>'

            # Voiceover
            if sc["vo_text"]:
                vo_sub = ""
                if isinstance(sc.get("vo_meta"), dict):
                    vm = sc["vo_meta"]
                    a0 = vm.get("audio_start")
                    a1 = vm.get("audio_end")
                    voice = vm.get("voice") or ""
                    parts = []
                    if a0 is not None and a1 is not None:
                        parts.append(f"{float(a0):.2f}s → {float(a1):.2f}s")
                    if voice:
                        parts.append(str(voice))
                    if parts:
                        vo_sub = f'<div class="vo-meta">{" · ".join(html.escape(p) for p in parts)}</div>'
                vo_html = f'<blockquote class="vo-quote">{html.escape(sc["vo_text"])}</blockquote>{vo_sub}'
            else:
                vo_html = '<div class="muted-line">— Cảnh không lời thoại (Visual / SFX only) —</div>'

            # SFX cues
            if sc["sfx"]:
                sfx_pills = []
                for c in sc["sfx"]:
                    cid = html.escape(str(c.get("id") or c.get("sfx") or "sfx"))
                    ct = float(c.get("target_time") if c.get("target_time") is not None else c.get("time", 0.0))
                    calign = str(c.get("align") or "start")
                    cgain = c.get("gain_db")
                    cpeak = c.get("peak_sec")
                    extra = [f"@{ct:.2f}s", calign]
                    if cpeak is not None:
                        extra.append(f"peak:{float(cpeak):.2f}s")
                    if cgain is not None:
                        extra.append(f"{float(cgain):+.0f}dB")
                    sfx_pills.append(
                        f'<span class="sfx-pill"><span class="sfx-dot"></span><strong>{cid}</strong> '
                        f'<span class="sfx-meta">{" · ".join(extra)}</span></span>'
                    )
                sfx_html = f'<div class="sfx-wrap">{"".join(sfx_pills)}</div>'
            else:
                sfx_html = '<div class="muted-line">— Chưa gắn SFX cue —</div>'

            notes_block = (
                f'<div class="scene-dir-note">{html.escape(sc["notes"])}</div>' if sc.get("notes") else ""
            )

            # Transition indicator
            trans_lbl = sc.get("transition") or ("Cut" if global_idx < len(scenes) else "End Hold")
            trans_html = (
                f'<div class="trans-bar">'
                f'<span class="trans-arrow">→</span>'
                f'<span class="trans-pill">{html.escape(trans_lbl)}</span>'
                f"</div>"
            )

            cards_html.append(
                f"""
                <article class="scene-card" id="scene-{sid}" data-scene-id="{sid}" data-act="{html.escape(act)}" data-search="{html.escape((sc['id'] + ' ' + sc['title'] + ' ' + ' '.join(sc['text_on_screen']) + ' ' + sc['vo_text']).lower())}">
                  <div class="card-head">
                    <div class="card-title-wrap">
                      <span class="scene-id" style="--act-c:{act_color}">{sid}</span>
                      <h3 class="scene-title">{stitle}</h3>
                    </div>
                    <div class="tc-pill" title="Start → End (Duration)">{tc_range} <span class="tc-dur">{dur_lbl}</span></div>
                  </div>
                  {media_html}
                  <div class="card-body">
                    <div class="field-block">
                      <div class="field-lbl">Text on Screen / Visual Elements</div>
                      {tos_html}
                    </div>
                    <div class="field-block">
                      <div class="field-lbl">Voiceover (VO)</div>
                      {vo_html}
                    </div>
                    <div class="field-block">
                      <div class="field-lbl">SFX Cues</div>
                      {sfx_html}
                    </div>
                    {notes_block}
                  </div>
                  <div class="card-foot">
                    <div class="review-row">
                      <div class="status-group" data-scene-status="{sid}">
                        <button class="st-btn active" data-val="pending">Pending</button>
                        <button class="st-btn" data-val="approved">Approved</button>
                        <button class="st-btn" data-val="fix">Needs Fix</button>
                      </div>
                      {trans_html}
                    </div>
                    <input class="scene-note-input" type="text" data-scene-note="{sid}" placeholder="Ghi chú sửa nhanh cho cảnh {sid}..." />
                  </div>
                </article>
                """
            )

        acts_sections_html.append(
            f"""
            <section class="act-section" data-act-section="{html.escape(act)}">
              <div class="act-header">
                <div class="act-left">
                  <span class="act-dot" style="background:{act_color}"></span>
                  <h2 class="act-name">{html.escape(act)}</h2>
                  <span class="act-count">{len(act_scenes)} scene(s)</span>
                </div>
                <div class="act-tc">{_fmt_tc(act_start)} → {_fmt_tc(act_end)} · {(act_end - act_start):.1f}s</div>
              </div>
              <div class="cards-grid">
                {"".join(cards_html)}
              </div>
            </section>
            """
        )

    # Build 4-Round Feedback HTML
    rounds_html = []
    for r in FEEDBACK_ROUNDS:
        rid = html.escape(r["id"])
        rounds_html.append(
            f"""
            <div class="round-item" data-round-id="{rid}">
              <label class="round-check-row">
                <input type="checkbox" class="round-cb" data-round-cb="{rid}" />
                <span class="round-badge">{html.escape(r["round"])}</span>
                <span class="round-title">{html.escape(r["title"])}</span>
              </label>
              <p class="round-focus">{html.escape(r["focus"])}</p>
              <textarea class="round-note" rows="2" data-round-note="{rid}" placeholder="Ghi chú kết quả & chỉnh sửa ở {html.escape(r['round'])}..."></textarea>
            </div>
            """
        )

    # Build 10 Quality Gates HTML
    gates_html = []
    for g in QUALITY_GATES:
        gid = html.escape(g["id"])
        gates_html.append(
            f"""
            <div class="gate-item" data-gate-id="{gid}">
              <div class="gate-top">
                <div class="gate-info">
                  <span class="gate-code">{gid}</span>
                  <span class="gate-title">{html.escape(g["title"])}</span>
                </div>
                <div class="gate-toggle" data-gate-status="{gid}">
                  <button class="gt-btn active" data-val="pending">–</button>
                  <button class="gt-btn" data-val="pass">PASS</button>
                  <button class="gt-btn" data-val="fail">FAIL</button>
                </div>
              </div>
              <p class="gate-desc">{html.escape(g["desc"])}</p>
              <input class="gate-note" type="text" data-gate-note="{gid}" placeholder="Bằng chứng / ghi chú {gid}..." />
            </div>
            """
        )

    # Optional Build Diagnostics Strip
    diag_html = ""
    if meta.get("project") or meta.get("warnings") or contact_sheet_src:
        warn_items = "".join(f"<li>{html.escape(w)}</li>" for w in meta.get("warnings", []))
        warn_block = f'<ul class="diag-warns">{warn_items}</ul>' if warn_items else '<span class="diag-ok">0 build warnings</span>'
        cs_btn = (
            f'<button class="btn btn-ghost" id="openContactSheet" data-cs-src="{html.escape(contact_sheet_src)}">View Contact Sheet</button>'
            if contact_sheet_src
            else ""
        )
        proj_lbl = html.escape(Path(meta["project"]).name) if meta.get("project") else "Storyboard Plan"
        diag_html = f"""
        <section class="diag-bar">
          <div class="diag-left">
            <span class="diag-tag">BUILD</span>
            <span class="diag-proj">{proj_lbl}</span>
            {warn_block}
          </div>
          <div class="diag-right">{cs_btn}</div>
        </section>
        """

    return f"""<!DOCTYPE html>
<html lang="vi" data-theme="dark">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{html.escape(meta["title"])}</title>
<style>
:root {{
  --bg: #0B0C10;
  --surface: #12141A;
  --surface-2: #181B24;
  --surface-hover: #1E222E;
  --border: rgba(255, 255, 255, 0.08);
  --border-strong: rgba(255, 255, 255, 0.16);
  --text: #F1F5F9;
  --text-muted: #94A3B8;
  --text-dim: #64748B;
  --accent: #6366F1;
  --accent-soft: rgba(99, 102, 241, 0.16);
  --green: #10B981;
  --green-soft: rgba(16, 185, 129, 0.15);
  --red: #EF4444;
  --red-soft: rgba(239, 68, 68, 0.15);
  --amber: #F59E0B;
  --amber-soft: rgba(245, 158, 11, 0.15);
  --shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
  --radius: 12px;
  --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Be Vietnam Pro", "Noto Sans", sans-serif;
  --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "JetBrains Mono", monospace;
}}
html[data-theme="light"] {{
  --bg: #F7F8FA;
  --surface: #FFFFFF;
  --surface-2: #F1F3F7;
  --surface-hover: #E8ECF3;
  --border: rgba(15, 23, 42, 0.09);
  --border-strong: rgba(15, 23, 42, 0.18);
  --text: #0F172A;
  --text-muted: #475569;
  --text-dim: #64748B;
  --accent: #4F46E5;
  --accent-soft: rgba(79, 70, 229, 0.10);
  --shadow: 0 6px 20px rgba(15, 23, 42, 0.06);
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font-family: var(--font-sans);
  font-size: 14px;
  line-height: 1.5;
  -webkit-font-smoothing: antialiased;
}}
.topbar {{
  position: sticky;
  top: 0;
  z-index: 40;
  backdrop-filter: blur(14px);
  background: color-mix(in srgb, var(--bg) 86%, transparent);
  border-bottom: 1px solid var(--border);
}}
.topbar-inner {{
  max-width: 1440px;
  margin: 0 auto;
  padding: 14px 24px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}}
.brand-block {{ display: flex; flex-direction: column; gap: 4px; }}
.brand-title {{
  margin: 0;
  font-size: 18px;
  font-weight: 700;
  letter-spacing: -0.02em;
  display: flex;
  align-items: center;
  gap: 10px;
}}
.brand-dot {{
  width: 10px; height: 10px; border-radius: 50%;
  background: linear-gradient(135deg, #6366F1, #8B5CF6);
  box-shadow: 0 0 12px rgba(99, 102, 241, 0.65);
}}
.meta-pills {{ display: flex; flex-wrap: wrap; gap: 6px; }}
.meta-pill {{
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-muted);
  background: var(--surface);
  border: 1px solid var(--border);
  padding: 2px 8px;
  border-radius: 999px;
}}
.actions {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }}
.btn {{
  appearance: none;
  border: 1px solid var(--border-strong);
  background: var(--surface);
  color: var(--text);
  font-family: var(--font-sans);
  font-size: 12px;
  font-weight: 600;
  padding: 7px 12px;
  border-radius: 8px;
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s, transform 0.1s;
}}
.btn:hover {{ background: var(--surface-hover); }}
.btn:active {{ transform: translateY(1px); }}
.btn-primary {{
  background: var(--accent);
  border-color: transparent;
  color: #FFFFFF;
}}
.btn-primary:hover {{ filter: brightness(1.08); background: var(--accent); }}
.btn-ghost {{ background: transparent; }}

.container {{
  max-width: 1440px;
  margin: 0 auto;
  padding: 20px 24px 64px;
}}
.diag-bar {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 14px;
  margin-bottom: 16px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
}}
.diag-left {{ display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }}
.diag-tag {{
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
  padding: 2px 6px;
  border-radius: 4px;
  background: var(--accent-soft);
  color: var(--accent);
}}
.diag-proj {{ font-family: var(--font-mono); font-size: 12px; font-weight: 600; }}
.diag-ok {{ font-size: 12px; color: var(--green); }}
.diag-warns {{ margin: 0; padding-left: 18px; color: var(--amber); font-size: 12px; }}

.scrubber-wrap {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 12px 14px;
  margin-bottom: 18px;
}}
.scrubber-head {{
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
  font-size: 11px;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.06em;
  font-weight: 600;
}}
.scrubber {{
  display: flex;
  gap: 4px;
  width: 100%;
  overflow-x: auto;
}}
.scrub-seg {{
  appearance: none;
  border: 1px solid color-mix(in srgb, var(--seg-color) 40%, transparent);
  background: color-mix(in srgb, var(--seg-color) 16%, var(--surface-2));
  color: var(--text);
  border-radius: 7px;
  padding: 6px 8px;
  min-width: 58px;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  transition: transform 0.12s, filter 0.12s;
}}
.scrub-seg:hover {{ filter: brightness(1.18); transform: translateY(-1px); }}
.scrub-id {{ font-family: var(--font-mono); font-size: 11px; font-weight: 700; }}
.scrub-dur {{ font-family: var(--font-mono); font-size: 10px; color: var(--text-muted); }}

.controls-bar {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 20px;
}}
.chips {{ display: flex; flex-wrap: wrap; gap: 6px; }}
.chip {{
  appearance: none;
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text-muted);
  font-size: 12px;
  font-weight: 600;
  padding: 6px 11px;
  border-radius: 999px;
  cursor: pointer;
}}
.chip.active {{
  background: var(--accent-soft);
  border-color: var(--accent);
  color: var(--text);
}}
.chip-cnt {{
  font-family: var(--font-mono);
  font-size: 11px;
  opacity: 0.75;
  margin-left: 3px;
}}
.search-input {{
  background: var(--surface);
  border: 1px solid var(--border);
  color: var(--text);
  padding: 7px 12px;
  border-radius: 8px;
  font-size: 13px;
  min-width: 240px;
  outline: none;
}}
.search-input:focus {{ border-color: var(--accent); }}

.act-section {{ margin-bottom: 30px; }}
.act-header {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-bottom: 10px;
  margin-bottom: 14px;
  border-bottom: 1px solid var(--border);
}}
.act-left {{ display: flex; align-items: center; gap: 10px; }}
.act-dot {{ width: 10px; height: 10px; border-radius: 3px; }}
.act-name {{ margin: 0; font-size: 15px; font-weight: 700; letter-spacing: -0.01em; }}
.act-count {{
  font-size: 11px;
  color: var(--text-muted);
  background: var(--surface-2);
  padding: 2px 8px;
  border-radius: 999px;
}}
.act-tc {{ font-family: var(--font-mono); font-size: 12px; color: var(--text-muted); }}

.cards-grid {{
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(380px, 1fr));
  gap: 16px;
}}
.scene-card {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow: hidden;
  display: flex;
  flex-direction: column;
  box-shadow: var(--shadow);
  transition: border-color 0.15s;
}}
.scene-card:hover {{ border-color: var(--border-strong); }}
.scene-card.is-approved {{ border-color: color-mix(in srgb, var(--green) 45%, var(--border)); }}
.scene-card.is-fix {{ border-color: color-mix(in srgb, var(--red) 55%, var(--border)); }}
.card-head {{
  padding: 12px 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  border-bottom: 1px solid var(--border);
}}
.card-title-wrap {{ display: flex; align-items: center; gap: 8px; min-width: 0; }}
.scene-id {{
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 700;
  padding: 3px 7px;
  border-radius: 6px;
  background: color-mix(in srgb, var(--act-c) 18%, transparent);
  color: var(--text);
  border: 1px solid color-mix(in srgb, var(--act-c) 45%, transparent);
  white-space: nowrap;
}}
.scene-title {{
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}}
.tc-pill {{
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-muted);
  white-space: nowrap;
  background: var(--surface-2);
  padding: 3px 8px;
  border-radius: 6px;
}}
.tc-dur {{ color: var(--accent); font-weight: 700; margin-left: 4px; }}

.frame-box {{
  position: relative;
  aspect-ratio: 16 / 9;
  background: #06070A;
  overflow: hidden;
  border-bottom: 1px solid var(--border);
}}
.qa-img {{
  width: 100%;
  height: 100%;
  object-fit: contain;
  display: block;
  cursor: zoom-in;
}}
.frame-badge {{
  position: absolute;
  top: 8px;
  right: 8px;
  font-family: var(--font-mono);
  font-size: 10px;
  background: rgba(0, 0, 0, 0.72);
  color: #E2E8F0;
  padding: 2px 7px;
  border-radius: 5px;
}}
.frame-tabs {{
  position: absolute;
  bottom: 8px;
  left: 8px;
  display: flex;
  gap: 4px;
}}
.frame-tab {{
  appearance: none;
  border: 1px solid rgba(255, 255, 255, 0.2);
  background: rgba(0, 0, 0, 0.7);
  color: #E2E8F0;
  font-family: var(--font-mono);
  font-size: 10px;
  padding: 2px 7px;
  border-radius: 4px;
  cursor: pointer;
}}
.frame-tab.active {{ background: var(--accent); border-color: var(--accent); color: #FFF; }}
.frame-empty {{
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--surface-2);
}}
.empty-grid {{
  position: absolute;
  inset: 0;
  background-image: radial-gradient(var(--border-strong) 1px, transparent 1px);
  background-size: 18px 18px;
  opacity: 0.55;
}}
.empty-label {{
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 10px 14px;
  border-radius: 8px;
  background: var(--surface);
  border: 1px dashed var(--border-strong);
}}
.empty-title {{ font-size: 12px; font-weight: 600; color: var(--text-muted); }}
.empty-sub {{ font-family: var(--font-mono); font-size: 11px; color: var(--text-dim); }}

.card-body {{
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  flex: 1;
}}
.field-lbl {{
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.07em;
  color: var(--text-dim);
  margin-bottom: 5px;
}}
.tos-list {{
  margin: 0;
  padding-left: 16px;
  font-size: 13px;
  display: flex;
  flex-direction: column;
  gap: 3px;
}}
.vo-quote {{
  margin: 0;
  padding: 8px 10px;
  background: var(--surface-2);
  border-left: 3px solid var(--accent);
  border-radius: 0 7px 7px 0;
  font-size: 13px;
}}
.vo-meta {{
  margin-top: 4px;
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-dim);
}}
.muted-line {{ font-size: 12px; color: var(--text-dim); font-style: italic; }}
.sfx-wrap {{ display: flex; flex-wrap: wrap; gap: 6px; }}
.sfx-pill {{
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-family: var(--font-mono);
  font-size: 11px;
  background: var(--surface-2);
  border: 1px solid var(--border);
  padding: 3px 8px;
  border-radius: 6px;
}}
.sfx-dot {{ width: 6px; height: 6px; border-radius: 50%; background: var(--green); }}
.sfx-meta {{ color: var(--text-muted); }}
.scene-dir-note {{
  font-size: 12px;
  color: var(--text-muted);
  background: var(--surface-2);
  padding: 6px 9px;
  border-radius: 6px;
}}

.card-foot {{
  padding: 10px 14px 12px;
  border-top: 1px solid var(--border);
  background: color-mix(in srgb, var(--surface-2) 55%, transparent);
  display: flex;
  flex-direction: column;
  gap: 8px;
}}
.review-row {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}}
.status-group {{
  display: inline-flex;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 7px;
  padding: 2px;
  gap: 2px;
}}
.st-btn {{
  appearance: none;
  border: none;
  background: transparent;
  color: var(--text-muted);
  font-size: 11px;
  font-weight: 600;
  padding: 3px 8px;
  border-radius: 5px;
  cursor: pointer;
}}
.st-btn.active[data-val="pending"] {{ background: var(--surface-hover); color: var(--text); }}
.st-btn.active[data-val="approved"] {{ background: var(--green-soft); color: var(--green); }}
.st-btn.active[data-val="fix"] {{ background: var(--red-soft); color: var(--red); }}

.trans-bar {{ display: inline-flex; align-items: center; gap: 5px; }}
.trans-arrow {{ color: var(--accent); font-weight: 700; }}
.trans-pill {{
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-muted);
  background: var(--surface);
  border: 1px solid var(--border);
  padding: 2px 8px;
  border-radius: 999px;
}}
.scene-note-input, .gate-note, .round-note {{
  width: 100%;
  background: var(--surface);
  border: 1px solid var(--border);
  color: var(--text);
  font-family: var(--font-sans);
  font-size: 12px;
  padding: 6px 9px;
  border-radius: 7px;
  outline: none;
}}
.scene-note-input:focus, .gate-note:focus, .round-note:focus {{ border-color: var(--accent); }}

/* QA Panels: 4-Round Feedback + 10 Hard Quality Gates */
.qa-panels {{
  display: grid;
  grid-template-columns: 1fr 1.35fr;
  gap: 18px;
  margin-top: 32px;
}}
@media (max-width: 980px) {{
  .qa-panels {{ grid-template-columns: 1fr; }}
  .cards-grid {{ grid-template-columns: 1fr; }}
}}
.panel {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 18px;
  box-shadow: var(--shadow);
}}
.panel-head {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 14px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--border);
}}
.panel-title {{ margin: 0; font-size: 15px; font-weight: 700; }}
.score-pill {{
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 700;
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--surface-2);
  border: 1px solid var(--border);
}}
.score-pill.pass {{ background: var(--green-soft); color: var(--green); border-color: var(--green); }}
.score-pill.fail {{ background: var(--red-soft); color: var(--red); border-color: var(--red); }}

.round-list, .gate-list {{ display: flex; flex-direction: column; gap: 10px; }}
.round-item, .gate-item {{
  background: var(--surface-2);
  border: 1px solid var(--border);
  border-radius: 9px;
  padding: 11px 12px;
}}
.round-check-row {{
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  margin-bottom: 4px;
}}
.round-cb {{ width: 15px; height: 15px; accent-color: var(--accent); cursor: pointer; }}
.round-badge {{
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 700;
  color: var(--accent);
  background: var(--accent-soft);
  padding: 1px 6px;
  border-radius: 5px;
}}
.round-title {{ font-size: 13px; font-weight: 600; }}
.round-focus, .gate-desc {{
  margin: 0 0 8px;
  font-size: 12px;
  color: var(--text-muted);
}}
.gate-top {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 4px;
}}
.gate-info {{ display: flex; align-items: center; gap: 8px; }}
.gate-code {{
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 700;
  padding: 2px 6px;
  border-radius: 5px;
  background: var(--surface);
  border: 1px solid var(--border-strong);
}}
.gate-title {{ font-size: 13px; font-weight: 600; }}
.gate-toggle {{
  display: inline-flex;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 2px;
  gap: 2px;
}}
.gt-btn {{
  appearance: none;
  border: none;
  background: transparent;
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
  padding: 3px 7px;
  border-radius: 4px;
  cursor: pointer;
}}
.gt-btn.active[data-val="pending"] {{ background: var(--surface-hover); color: var(--text); }}
.gt-btn.active[data-val="pass"] {{ background: var(--green-soft); color: var(--green); }}
.gt-btn.active[data-val="fail"] {{ background: var(--red-soft); color: var(--red); }}
.gate-item.is-pass {{ border-color: color-mix(in srgb, var(--green) 42%, var(--border)); }}
.gate-item.is-fail {{ border-color: color-mix(in srgb, var(--red) 55%, var(--border)); }}

/* Lightbox Modal */
.lightbox {{
  position: fixed;
  inset: 0;
  z-index: 100;
  background: rgba(5, 6, 10, 0.88);
  backdrop-filter: blur(8px);
  display: none;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 12px;
  padding: 24px;
}}
.lightbox.open {{ display: flex; }}
.lightbox img {{
  max-width: 94vw;
  max-height: 84vh;
  border-radius: 10px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.6);
}}
.lightbox-cap {{ font-family: var(--font-mono); font-size: 12px; color: #E2E8F0; }}
.toast {{
  position: fixed;
  bottom: 20px;
  right: 20px;
  z-index: 120;
  background: var(--surface);
  border: 1px solid var(--accent);
  color: var(--text);
  padding: 10px 14px;
  border-radius: 9px;
  font-size: 12px;
  font-weight: 600;
  box-shadow: var(--shadow);
  opacity: 0;
  pointer-events: none;
  transform: translateY(8px);
  transition: opacity 0.2s, transform 0.2s;
}}
.toast.show {{ opacity: 1; transform: translateY(0); }}
.hidden {{ display: none !important; }}
</style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <div class="brand-block">
        <h1 class="brand-title"><span class="brand-dot"></span>{html.escape(meta["title"])}</h1>
        <div class="meta-pills">
          <span class="meta-pill">{html.escape(str(meta["resolution"]))} · {html.escape(str(meta["fps"]))}fps</span>
          <span class="meta-pill">Total {_fmt_tc(total_dur)} ({total_dur:.1f}s)</span>
          <span class="meta-pill">{len(scenes)} Scenes · {len(acts_order)} Acts</span>
          <span class="meta-pill" id="topGatePill">Gates: 0 / 10 PASS</span>
        </div>
      </div>
      <div class="actions">
        <button class="btn" id="themeToggle" title="Toggle Dark / Light">Light Mode</button>
        <button class="btn" id="copyJsonBtn">Copy Feedback JSON</button>
        <button class="btn btn-primary" id="exportJsonBtn">Export Feedback JSON</button>
        <button class="btn btn-ghost" id="resetBtn">Reset</button>
      </div>
    </div>
  </header>

  <main class="container">
    {diag_html}

    <section class="scrubber-wrap">
      <div class="scrubber-head">
        <span>Timeline Overview</span>
        <span>00:00.0 → {_fmt_tc(total_dur)}</span>
      </div>
      <div class="scrubber">
        {"".join(scrubber_parts)}
      </div>
    </section>

    <section class="controls-bar">
      <div class="chips" id="actFilters">
        {"".join(filter_chips)}
      </div>
      <input class="search-input" id="searchBox" type="search" placeholder="Lọc nhanh theo mã cảnh, VO, text..." />
    </section>

    <div id="storyboardActs">
      {"".join(acts_sections_html)}
    </div>

    <section class="qa-panels" id="qaSection">
      <div class="panel">
        <div class="panel-head">
          <h2 class="panel-title">4-Round Feedback Loop (@lopphovlog)</h2>
          <span class="score-pill" id="roundScore">0 / 4 DONE</span>
        </div>
        <div class="round-list">
          {"".join(rounds_html)}
        </div>
      </div>

      <div class="panel">
        <div class="panel-head">
          <h2 class="panel-title">10 Hard Quality Gates (G01–G10)</h2>
          <span class="score-pill" id="gateScore">0 / 10 PASS · IN REVIEW</span>
        </div>
        <div class="gate-list">
          {"".join(gates_html)}
        </div>
      </div>
    </section>
  </main>

  <div class="lightbox" id="lightbox">
    <img id="lightboxImg" src="" alt="Preview" />
    <div class="lightbox-cap" id="lightboxCap"></div>
  </div>
  <div class="toast" id="toast"></div>

<script id="storyboard-data" type="application/json">{safe_json_blob}</script>
<script>
(function () {{
  const DATA = JSON.parse(document.getElementById("storyboard-data").textContent);
  const STORAGE_KEY = "ec_storyboard_state_" + DATA.slug;
  const THEME_KEY = "ec_storyboard_theme";

  function defaultState() {{
    const scenes = {{}};
    DATA.scenes.forEach(function (s) {{ scenes[s.id] = {{ status: "pending", note: "" }}; }});
    const gates = {{}};
    DATA.gates.forEach(function (g) {{ gates[g.id] = {{ status: "pending", note: "" }}; }});
    const rounds = {{}};
    DATA.rounds.forEach(function (r) {{ rounds[r.id] = {{ done: false, note: "" }}; }});
    return {{ scenes: scenes, gates: gates, rounds: rounds, updated_at: new Date().toISOString() }};
  }}

  function loadState() {{
    try {{
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return defaultState();
      const parsed = JSON.parse(raw);
      const base = defaultState();
      Object.assign(base.scenes, parsed.scenes || {{}});
      Object.assign(base.gates, parsed.gates || {{}});
      Object.assign(base.rounds, parsed.rounds || {{}});
      return base;
    }} catch (e) {{
      return defaultState();
    }}
  }}

  let state = loadState();

  function saveState() {{
    state.updated_at = new Date().toISOString();
    try {{ localStorage.setItem(STORAGE_KEY, JSON.stringify(state)); }} catch (e) {{}}
    updateCounters();
  }}

  function showToast(msg) {{
    const t = document.getElementById("toast");
    t.textContent = msg;
    t.classList.add("show");
    clearTimeout(t._timer);
    t._timer = setTimeout(function () {{ t.classList.remove("show"); }}, 2200);
  }}

  // Theme toggle
  const htmlEl = document.documentElement;
  const themeBtn = document.getElementById("themeToggle");
  function applyTheme(theme) {{
    htmlEl.setAttribute("data-theme", theme);
    themeBtn.textContent = theme === "dark" ? "Light Mode" : "Dark Mode";
    try {{ localStorage.setItem(THEME_KEY, theme); }} catch (e) {{}}
  }}
  applyTheme(localStorage.getItem(THEME_KEY) || "dark");
  themeBtn.addEventListener("click", function () {{
    applyTheme(htmlEl.getAttribute("data-theme") === "dark" ? "light" : "dark");
  }});

  // Timeline jump buttons
  document.querySelectorAll(".scrub-seg").forEach(function (btn) {{
    btn.addEventListener("click", function () {{
      const el = document.getElementById("scene-" + btn.dataset.jump);
      if (el) el.scrollIntoView({{ behavior: "smooth", block: "center" }});
    }});
  }});

  // Act filter & search
  let activeAct = "ALL";
  const searchBox = document.getElementById("searchBox");
  function applyFilters() {{
    const q = (searchBox.value || "").trim().toLowerCase();
    document.querySelectorAll(".act-section").forEach(function (sec) {{
      const actName = sec.dataset.actSection;
      const actMatch = activeAct === "ALL" || actName === activeAct;
      let visibleCards = 0;
      sec.querySelectorAll(".scene-card").forEach(function (card) {{
        const txt = card.dataset.search || "";
        const ok = actMatch && (!q || txt.indexOf(q) !== -1);
        card.classList.toggle("hidden", !ok);
        if (ok) visibleCards++;
      }});
      sec.classList.toggle("hidden", visibleCards === 0);
    }});
  }}
  document.querySelectorAll("#actFilters .chip").forEach(function (chip) {{
    chip.addEventListener("click", function () {{
      document.querySelectorAll("#actFilters .chip").forEach(function (c) {{ c.classList.remove("active"); }});
      chip.classList.add("active");
      activeAct = chip.dataset.act;
      applyFilters();
    }});
  }});
  searchBox.addEventListener("input", applyFilters);

  // Multi-frame switcher inside card
  document.querySelectorAll(".frame-tabs").forEach(function (wrap) {{
    wrap.querySelectorAll(".frame-tab").forEach(function (tab) {{
      tab.addEventListener("click", function (ev) {{
        ev.stopPropagation();
        wrap.querySelectorAll(".frame-tab").forEach(function (t) {{ t.classList.remove("active"); }});
        tab.classList.add("active");
        const box = wrap.closest(".frame-box");
        const img = box.querySelector(".qa-img");
        const badge = box.querySelector(".frame-badge");
        if (img) {{
          img.src = tab.dataset.frameSrc;
          img.dataset.zoomCap = tab.dataset.frameCap;
        }}
        if (badge) badge.textContent = tab.dataset.frameCap.split(" · ").pop();
      }});
    }});
  }});

  // Lightbox
  const lb = document.getElementById("lightbox");
  const lbImg = document.getElementById("lightboxImg");
  const lbCap = document.getElementById("lightboxCap");
  function openLightbox(src, cap) {{
    lbImg.src = src;
    lbCap.textContent = cap || "";
    lb.classList.add("open");
  }}
  document.querySelectorAll(".qa-img").forEach(function (img) {{
    img.addEventListener("click", function () {{
      openLightbox(img.src, img.dataset.zoomCap || img.alt);
    }});
  }});
  const csBtn = document.getElementById("openContactSheet");
  if (csBtn) {{
    csBtn.addEventListener("click", function () {{
      openLightbox(csBtn.dataset.csSrc, "QA Contact Sheet");
    }});
  }}
  lb.addEventListener("click", function () {{ lb.classList.remove("open"); }});
  document.addEventListener("keydown", function (e) {{
    if (e.key === "Escape") lb.classList.remove("open");
  }});

  // Bind Scene status + note
  function syncUI() {{
    document.querySelectorAll(".scene-card").forEach(function (card) {{
      const sid = card.dataset.sceneId;
      const st = (state.scenes[sid] && state.scenes[sid].status) || "pending";
      const note = (state.scenes[sid] && state.scenes[sid].note) || "";
      card.classList.toggle("is-approved", st === "approved");
      card.classList.toggle("is-fix", st === "fix");
      card.querySelectorAll(".st-btn").forEach(function (b) {{
        b.classList.toggle("active", b.dataset.val === st);
      }});
      const inp = card.querySelector(".scene-note-input");
      if (inp && inp.value !== note) inp.value = note;
    }});

    document.querySelectorAll(".round-item").forEach(function (el) {{
      const rid = el.dataset.roundId;
      const r = state.rounds[rid] || {{ done: false, note: "" }};
      const cb = el.querySelector(".round-cb");
      const ta = el.querySelector(".round-note");
      if (cb) cb.checked = !!r.done;
      if (ta && ta.value !== r.note) ta.value = r.note;
    }});

    document.querySelectorAll(".gate-item").forEach(function (el) {{
      const gid = el.dataset.gateId;
      const g = state.gates[gid] || {{ status: "pending", note: "" }};
      el.classList.toggle("is-pass", g.status === "pass");
      el.classList.toggle("is-fail", g.status === "fail");
      el.querySelectorAll(".gt-btn").forEach(function (b) {{
        b.classList.toggle("active", b.dataset.val === g.status);
      }});
      const inp = el.querySelector(".gate-note");
      if (inp && inp.value !== g.note) inp.value = g.note;
    }});

    updateCounters();
  }}

  function updateCounters() {{
    let passCnt = 0, failCnt = 0;
    DATA.gates.forEach(function (g) {{
      const st = (state.gates[g.id] && state.gates[g.id].status) || "pending";
      if (st === "pass") passCnt++;
      else if (st === "fail") failCnt++;
    }});
    let roundDone = 0;
    DATA.rounds.forEach(function (r) {{
      if (state.rounds[r.id] && state.rounds[r.id].done) roundDone++;
    }});

    const totalGates = DATA.gates.length;
    const verdict = failCnt > 0 ? "BLOCKED (" + failCnt + " FAIL)" : (passCnt === totalGates ? "READY TO EXPORT" : "IN REVIEW");
    const gs = document.getElementById("gateScore");
    gs.textContent = passCnt + " / " + totalGates + " PASS · " + verdict;
    gs.classList.toggle("pass", passCnt === totalGates && failCnt === 0);
    gs.classList.toggle("fail", failCnt > 0);

    document.getElementById("topGatePill").textContent = "Gates: " + passCnt + " / " + totalGates + " PASS";
    const rs = document.getElementById("roundScore");
    rs.textContent = roundDone + " / " + DATA.rounds.length + " DONE";
    rs.classList.toggle("pass", roundDone === DATA.rounds.length);
  }}

  document.querySelectorAll(".status-group").forEach(function (grp) {{
    const sid = grp.dataset.sceneStatus;
    grp.querySelectorAll(".st-btn").forEach(function (btn) {{
      btn.addEventListener("click", function () {{
        if (!state.scenes[sid]) state.scenes[sid] = {{ status: "pending", note: "" }};
        state.scenes[sid].status = btn.dataset.val;
        saveState();
        syncUI();
      }});
    }});
  }});
  document.querySelectorAll(".scene-note-input").forEach(function (inp) {{
    const sid = inp.dataset.sceneNote;
    inp.addEventListener("input", function () {{
      if (!state.scenes[sid]) state.scenes[sid] = {{ status: "pending", note: "" }};
      state.scenes[sid].note = inp.value;
      saveState();
    }});
  }});

  document.querySelectorAll(".round-cb").forEach(function (cb) {{
    const rid = cb.dataset.roundCb;
    cb.addEventListener("change", function () {{
      if (!state.rounds[rid]) state.rounds[rid] = {{ done: false, note: "" }};
      state.rounds[rid].done = cb.checked;
      saveState();
    }});
  }});
  document.querySelectorAll(".round-note").forEach(function (ta) {{
    const rid = ta.dataset.roundNote;
    ta.addEventListener("input", function () {{
      if (!state.rounds[rid]) state.rounds[rid] = {{ done: false, note: "" }};
      state.rounds[rid].note = ta.value;
      saveState();
    }});
  }});

  document.querySelectorAll(".gate-toggle").forEach(function (grp) {{
    const gid = grp.dataset.gateStatus;
    grp.querySelectorAll(".gt-btn").forEach(function (btn) {{
      btn.addEventListener("click", function () {{
        if (!state.gates[gid]) state.gates[gid] = {{ status: "pending", note: "" }};
        state.gates[gid].status = btn.dataset.val;
        saveState();
        syncUI();
      }});
    }});
  }});
  document.querySelectorAll(".gate-note").forEach(function (inp) {{
    const gid = inp.dataset.gateNote;
    inp.addEventListener("input", function () {{
      if (!state.gates[gid]) state.gates[gid] = {{ status: "pending", note: "" }};
      state.gates[gid].note = inp.value;
      saveState();
    }});
  }});

  function buildExportPayload() {{
    let passCnt = 0, failCnt = 0;
    const gatesOut = DATA.gates.map(function (g) {{
      const cur = state.gates[g.id] || {{ status: "pending", note: "" }};
      if (cur.status === "pass") passCnt++;
      if (cur.status === "fail") failCnt++;
      return {{ id: g.id, title: g.title, status: cur.status, note: cur.note }};
    }});
    const roundsOut = DATA.rounds.map(function (r) {{
      const cur = state.rounds[r.id] || {{ done: false, note: "" }};
      return {{ id: r.id, round: r.round, title: r.title, done: !!cur.done, note: cur.note }};
    }});
    const scenesOut = DATA.scenes.map(function (s) {{
      const cur = state.scenes[s.id] || {{ status: "pending", note: "" }};
      return {{
        id: s.id,
        act: s.act,
        title: s.title,
        start: s.start,
        end: s.end,
        status: cur.status,
        note: cur.note
      }};
    }});
    return {{
      schema_version: "4.0",
      exported_at: new Date().toISOString(),
      title: DATA.meta.title,
      project: DATA.meta.project || "",
      summary: {{
        gates_pass: passCnt,
        gates_fail: failCnt,
        gates_total: DATA.gates.length,
        verdict: failCnt > 0 ? "FAIL" : (passCnt === DATA.gates.length ? "PASS" : "IN_REVIEW")
      }},
      rounds: roundsOut,
      gates: gatesOut,
      scenes: scenesOut
    }};
  }}

  document.getElementById("exportJsonBtn").addEventListener("click", function () {{
    const jsonText = JSON.stringify(buildExportPayload(), null, 2);
    const blob = new Blob([jsonText], {{ type: "application/json;charset=utf-8" }});
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "storyboard-feedback-" + DATA.slug + ".json";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () {{ URL.revokeObjectURL(url); }}, 500);
    showToast("Đã xuất JSON feedback!");
  }});

  document.getElementById("copyJsonBtn").addEventListener("click", function () {{
    const jsonText = JSON.stringify(buildExportPayload(), null, 2);
    if (navigator.clipboard && navigator.clipboard.writeText) {{
      navigator.clipboard.writeText(jsonText).then(function () {{
        showToast("Đã copy JSON feedback vào clipboard!");
      }});
    }} else {{
      const ta = document.createElement("textarea");
      ta.value = jsonText;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
      showToast("Đã copy JSON feedback!");
    }}
  }});

  document.getElementById("resetBtn").addEventListener("click", function () {{
    if (!confirm("Đặt lại toàn bộ checklist 4-Round, Gates G01–G10 và ghi chú cảnh?")) return;
    state = defaultState();
    saveState();
    syncUI();
    showToast("Đã đặt lại toàn bộ checklist.");
  }});

  syncUI();
}})();
</script>
</body>
</html>
"""


def build_storyboard(
    out_html: Path,
    plan_path: Path | None = None,
    build_report_path: Path | None = None,
    qa_dir: Path | None = None,
    vo_timeline_path: Path | None = None,
    sfx_timeline_path: Path | None = None,
    image_mode: str = "embed",
    title_override: str | None = None,
) -> dict[str, Any]:
    plan_data = _load_json(plan_path) if plan_path else None
    report_data = _load_json(build_report_path) if build_report_path else None

    # Auto-discover sibling vo timeline.json from build report if not explicitly provided
    if vo_timeline_path is None and isinstance(report_data, dict) and report_data.get("vo_timeline_jsx"):
        cand = Path(str(report_data["vo_timeline_jsx"])).with_suffix(".json")
        if cand.is_file():
            vo_timeline_path = cand

    vo_data = _load_json(vo_timeline_path) if (vo_timeline_path and vo_timeline_path.is_file()) else None
    sfx_data = _load_json(sfx_timeline_path) if (sfx_timeline_path and sfx_timeline_path.is_file()) else None

    meta, scenes = _normalize_plan_scenes(plan_data, vo_data, report_data)
    if title_override:
        meta["title"] = title_override

    _attach_vo_timeline(scenes, vo_data)
    _attach_sfx_timeline(scenes, sfx_data)

    # Collect QA frames from --qa-dir and from build report
    qa_pool = _scan_qa_dir(qa_dir)
    if isinstance(report_data, dict) and isinstance(report_data.get("qa_frames"), list):
        existing_paths = {it["path"] for it in qa_pool}
        for item in report_data["qa_frames"]:
            if isinstance(item, dict):
                p = Path(str(item.get("path") or item.get("file") or "")).expanduser()
                t = float(item["time"]) if item.get("time") is not None else _extract_time_from_filename(p.name)
            else:
                p = Path(str(item)).expanduser()
                t = _extract_time_from_filename(p.name)
            if p.is_file() and str(p.resolve()) not in existing_paths:
                qa_pool.append({"path": str(p.resolve()), "name": p.name, "time": t})
                existing_paths.add(str(p.resolve()))

    base_dirs: list[Path] = []
    for p in (plan_path, build_report_path, qa_dir):
        if p is not None:
            base_dirs.append(p.parent if p.is_file() else p)

    out_html = out_html.expanduser().resolve()
    out_html.parent.mkdir(parents=True, exist_ok=True)
    _attach_qa_frames(scenes, qa_pool, base_dirs, out_html, image_mode)

    contact_sheet_src = ""
    if meta.get("contact_sheet"):
        csp = Path(meta["contact_sheet"]).expanduser()
        if csp.is_file():
            contact_sheet_src = _encode_image_src(csp, out_html, image_mode)

    html_content = _render_html(meta, scenes, contact_sheet_src)
    out_html.write_text(html_content, encoding="utf-8")

    return {
        "ok": True,
        "out_html": str(out_html),
        "title": meta["title"],
        "scene_count": len(scenes),
        "frames_attached": sum(len(s["frames"]) for s in scenes),
        "sfx_cues_attached": sum(len(s["sfx"]) for s in scenes),
        "vo_attached": sum(1 for s in scenes if s["vo_text"]),
        "image_mode": image_mode,
        "bytes": out_html.stat().st_size,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Build an offline, Linear-styled interactive HTML storyboard with 4-Round Feedback & G01-G10 Quality Gates."
    )
    ap.add_argument("--plan", default=None, help="Path to plan/template JSON (scenes or acts)")
    ap.add_argument(
        "--build-report",
        default=None,
        help="Path to ec_build_saas.py JSON report (auto mode)",
    )
    ap.add_argument("--out", required=True, help="Output storyboard.html path")
    ap.add_argument("--qa-dir", default=None, help="Directory containing QA frame PNG/JPG captures")
    ap.add_argument("--vo-timeline", default=None, help="Path to tts_sync.py timeline.json")
    ap.add_argument("--sfx-timeline", default=None, help="Path to sfx_cue_engine.py sfx_timeline.json")
    ap.add_argument(
        "--image-mode",
        choices=("embed", "relative"),
        default="embed",
        help="Embed QA frames as base64 data URI (default: embed) or link via relative paths",
    )
    ap.add_argument("--title", default=None, help="Optional storyboard title override")
    args = ap.parse_args(argv)

    if not args.plan and not args.build_report:
        print(
            json.dumps(
                {"ok": False, "error": "Provide at least --plan PLAN.json or --build-report REPORT.json"},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2

    plan_path = Path(args.plan).expanduser().resolve() if args.plan else None
    report_path = Path(args.build_report).expanduser().resolve() if args.build_report else None
    qa_dir = Path(args.qa_dir).expanduser().resolve() if args.qa_dir else None
    vo_path = Path(args.vo_timeline).expanduser().resolve() if args.vo_timeline else None
    sfx_path = Path(args.sfx_timeline).expanduser().resolve() if args.sfx_timeline else None

    for label, p in (
        ("--plan", plan_path),
        ("--build-report", report_path),
        ("--vo-timeline", vo_path),
        ("--sfx-timeline", sfx_path),
    ):
        if p is not None and not p.is_file():
            print(json.dumps({"ok": False, "error": f"{label} not found: {p}"}, ensure_ascii=False, indent=2))
            return 2

    try:
        res = build_storyboard(
            out_html=Path(args.out),
            plan_path=plan_path,
            build_report_path=report_path,
            qa_dir=qa_dir,
            vo_timeline_path=vo_path,
            sfx_timeline_path=sfx_path,
            image_mode=args.image_mode,
            title_override=args.title,
        )
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1

    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
