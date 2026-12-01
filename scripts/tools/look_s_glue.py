#!/usr/bin/env python3
"""
look_s_glue.py (v10.0.0) — the Look S "brain glue" step (SKILL 3.5.3 step 5) as one stateless CLI.

    look_s_glue.py --spec IN.craft.json --overlays overlays_final.json --base base.mp4 --out OUT.craft.json
                   [--scenes scenes_final.json --sfx-root DIR [--sfx-catalog presets/sfx_catalog.json] [--opening-seed N]]
                   [--bgm FILE [--bgm-gain -21]] [--meta KEY=VALUE ...]

Turns the `spec_from_plan.py` spec into the one that mirrors the Look S master:
  * V1 = the base render (`look_s_render.py --out base.mp4`), video only, its own duration;
  * every plate clip whose file name is in overlays_final.json (`--emit-overlays`) gets the master's timing and placement:
    at / dur, motion.anchor = the plate centre (orig_w / 2, orig_h / 2), motion.position = (cx, cy), motion.scale = scale x 100;
  * `--scenes` + `--sfx-root`: one `transition` cue per scene cut goes through `sfx_auto.plan`; the clips are packed into
    non-overlapping audio lanes `A<n> · SFX <k>` (src = sfx-root / catalog path);
  * `--bgm`: one `A<n> · Nhạc nền (BGM)` track (replaces any BGM track of the input), gain `--bgm-gain`, length capped at the video;
  * meta: look = "S", audio_profile_required = "studio_14" (R3d: compile refuses any other --audio-profile), glue = this tool,
    base_render, the base manifest's waivers (M3), plus every `--meta KEY=VALUE` (VALUE parsed as JSON when it is JSON;
    `look` / `audio_profile_required` cannot be overridden).
R7e.render_manifest_contract: `--base` must carry its `<base>.render.json` (look_s_render writes it) with a matching sha256,
kind "base" and overlays_count 0; otherwise exit 2 (a render with burned-in overlays is never a base).
The input spec is not modified. Prints a JSON summary; exit 0 ok, 2 bad input.
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

import render_manifest  # noqa: E402
import rules_ledger  # noqa: E402
from gate_api import Finding, InputError  # noqa: E402

VERSION = "10.0.0"
SKILL_ROOT = Path(__file__).resolve().parents[2]
LOOK_S_AUDIO_PROFILE = "studio_14"  # R3d: the profile compile must use for a Look S spec
DEFAULT_CATALOG = SKILL_ROOT / "presets" / "sfx_catalog.json"
PROBE_TIMEOUT_S = 120
LANE_GAP_S = 0.01  # two SFX on one lane keep at least this gap
V1_NAME = "V1 · Studio base (video only)"
BGM_TRACK = unicodedata.normalize("NFC", "Nhạc nền (BGM)")
BGM_RE = re.compile(r"bgm|music|nhạc", re.I)
OVERLAY_KEYS = ("src", "at", "dur", "cx", "cy", "orig_w", "orig_h")


class GlueError(ValueError):
    pass


def _load_json(path: Path, what: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GlueError(f"cannot read {what} {path}: {exc}") from exc


def check_base(base: Path) -> tuple[list[Finding], dict[str, Any] | None]:
    """R7e: (findings, manifest). The base render must be bound to its manifest: present, same sha256, kind "base", 0 overlays."""
    try:
        man = render_manifest.read_and_verify(base)
    except InputError as exc:
        f = rules_ledger.report("R7e.render_manifest_contract", False, str(exc))
        return ([f] if f else []), None
    out = [
        rules_ledger.report("R7e.render_manifest_contract", man["kind"] == "base",
                            f"--base {base.name} is a {man['kind']!r} render, not 'base'"),
        rules_ledger.report("R7e.render_manifest_contract", man["overlays_count"] == 0,
                            f"--base {base.name} has {man['overlays_count']} overlay(s) burned in (render the base with no overlay flag)"),
    ]
    return [f for f in out if f is not None], man


def probe_duration(path: Path) -> float:
    if not path.is_file():
        raise GlueError(f"file not found: {path}")
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=PROBE_TIMEOUT_S)
    except subprocess.TimeoutExpired as exc:
        raise GlueError(f"ffprobe timed out after {PROBE_TIMEOUT_S} s on {path}") from exc
    except OSError as exc:
        raise GlueError(f"ffprobe not found or not runnable ({exc})") from exc
    try:
        dur = float(r.stdout.strip())
    except ValueError:
        dur = 0.0
    if r.returncode != 0 or dur <= 0:
        raise GlueError(f"ffprobe cannot read a duration from {path}: {r.stderr.strip()[-200:]}")
    return dur


def load_overlays(doc: Any) -> list[dict[str, Any]]:
    rows = doc.get("overlays") if isinstance(doc, dict) else doc
    if not isinstance(rows, list):
        raise GlueError("overlays file must be a list or {\"overlays\": [...]} (look_s_render.py --emit-overlays)")
    for i, o in enumerate(rows):
        missing = [k for k in OVERLAY_KEYS if not isinstance(o, dict) or k not in o]
        if missing:
            raise GlueError(f"overlays[{i}] misses {missing}: {o!r}")
    return rows


def pack_lanes(clips: list[dict[str, Any]], gap: float = LANE_GAP_S) -> list[list[dict[str, Any]]]:
    """First-fit by start time: a clip joins the first lane whose last clip ends >= `gap` before it starts."""
    lanes: list[list[dict[str, Any]]] = []
    for c in sorted(clips, key=lambda c: c["at"]):
        for lane in lanes:
            if lane[-1]["at"] + lane[-1]["dur"] <= c["at"] - gap + 1e-9:
                lane.append(c)
                break
        else:
            lanes.append([c])
    return lanes


def scene_cues(scenes_doc: Any) -> list[dict[str, Any]]:
    scenes = scenes_doc.get("scenes") if isinstance(scenes_doc, dict) else scenes_doc
    if not isinstance(scenes, list) or not all(isinstance(s, dict) and "start" in s for s in scenes):
        raise GlueError("scenes file must hold `scenes` with a `start` per scene (studio_recipe.py / --emit-scenes)")
    return [{"cue": "transition", "t": round(float(s["start"]), 3)} for s in scenes[1:]]


def plan_sfx(cues: list[dict[str, Any]], catalog_path: Path, sfx_root: Path, *, fps: float, duration: float, name: str,
             opening_seed: int | None) -> tuple[list[dict[str, Any]], list[str]]:
    import sfx_auto  # noqa: PLC0415  (sibling tool; only needed with --sfx-root)

    if not sfx_root.is_dir():
        raise GlueError(f"--sfx-root is not a directory: {sfx_root}")
    catalog = _load_json(catalog_path, "SFX catalog")
    try:
        rules = sfx_auto.load_rules(catalog_path, None)
    except (OSError, json.JSONDecodeError) as exc:
        raise GlueError(f"cannot read the SFX rules next to {catalog_path}: {exc}") from exc
    events = {"duration": duration, "fps": fps, "name": name, "cues": cues}
    res = sfx_auto.plan(events, catalog, rules, sfx_root, opening_seed)
    root = sfx_root.resolve()
    clips = [{"name": c["name"], "src": str(root / c["src"]), "at": round(float(c["at"]), 3), "in": round(float(c["in"]), 3),
              "dur": round(float(c["dur"]), 3), "gain_db": c["gain_db"]} for c in res["clips"]]
    warns = [f"sfx_auto skipped a cue (no usable file under --sfx-root): {s}" for s in res.get("skipped") or []]
    return clips, warns


def _a_number(name: str) -> int:
    m = re.match(r"\s*A(\d+)\b", name or "")
    return int(m.group(1)) if m else 0


def glue(spec_in: dict[str, Any], overlays: list[dict[str, Any]], base: Path, base_dur: float, *,
         sfx_clips: list[dict[str, Any]] | None = None, bgm: Path | None = None, bgm_dur: float = 0.0, bgm_gain: float = -21.0,
         meta: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """(new spec, summary). Pure: `spec_in` is deep-copied, nothing is read from disk."""
    spec = copy.deepcopy(spec_in)
    tracks = spec.get("tracks")
    if not isinstance(tracks, list) or not tracks:
        raise GlueError("spec has no `tracks` (expected spec_from_plan.py output)")
    for t in tracks:
        t.setdefault("type", t.get("kind"))
    v1 = next((t for t in tracks if t.get("type") == "video"), None)
    if v1 is None:
        raise GlueError("spec has no video track for the base render")
    warnings: list[str] = []
    duration = float(spec.get("duration") or base_dur)
    if abs(base_dur - duration) > 0.1:
        # M2: diagnostic: build note; master_gate G0.fidelity / R9a measure the delivered duration on the master
        warnings.append(f"base render is {base_dur:.3f} s but the spec is {duration:.3f} s long")
    v1["name"] = V1_NAME
    v1["clips"] = [{"name": "Look S base", "src": str(base), "in": 0.0, "at": 0.0, "dur": round(base_dur, 3), "audio": False}]

    by_name = {Path(str(o["src"])).name: o for o in overlays}
    placed: set[str] = set()
    for t in tracks:
        if t is v1 or t.get("type") != "video":
            continue
        for c in t.get("clips", []):
            o = by_name.get(Path(str(c.get("src", ""))).name)
            if o is None:
                continue
            c["at"], c["dur"] = round(float(o["at"]), 6), round(float(o["dur"]), 6)
            c.setdefault("motion", {}).update({
                "anchor": [float(o["orig_w"]) / 2.0, float(o["orig_h"]) / 2.0], "position": [float(o["cx"]), float(o["cy"])],
                "scale": round(100.0 * float(o.get("scale", 1.0)), 2)})
            placed.add(Path(str(c["src"])).name)
        ordered = sorted(t.get("clips", []), key=lambda c: float(c.get("at", 0.0)))
        for a, b in zip(ordered, ordered[1:]):
            if float(a["at"]) + float(a["dur"]) > float(b["at"]) + 1e-6:
                # M2: diagnostic: build note; overlapping plates are measured on the master by R1a / R9b
                warnings.append(f"{t.get('name')}: '{a.get('name')}' overlaps '{b.get('name')}' after placement")
    unused = sorted(set(by_name) - placed)
    if unused:
        # M2: diagnostic: build note; a missing plate is caught on the master by G0.fidelity / R9b
        warnings.append(f"{len(unused)} overlay(s) have no plate clip in the spec: {unused[:5]}")

    if bgm is not None:
        old = [t for t in tracks if t.get("type") == "audio" and BGM_RE.search(str(t.get("name", "")))]
        if old:
            # M2: diagnostic: build note (BGM replaced by --bgm); R3b measures the mix
            warnings.append(f"replaced BGM track(s) {[t.get('name') for t in old]} with --bgm")
        tracks[:] = [t for t in tracks if not any(t is o for o in old)]
    next_a = max([_a_number(str(t.get("name", ""))) for t in tracks if t.get("type") == "audio"] or [0]) + 1
    lanes = pack_lanes(sfx_clips or [])
    for k, lane in enumerate(lanes, 1):
        tracks.append({"type": "audio", "name": f"A{next_a} · SFX {k}", "clips": lane})
        next_a += 1
    if bgm is not None:
        tracks.append({"type": "audio", "name": f"A{next_a} · {BGM_TRACK}", "clips": [
            {"name": "BGM", "src": str(bgm), "in": 0.0, "at": 0.0, "dur": round(min(bgm_dur, duration), 3), "gain_db": float(bgm_gain)}]})

    locked = {"look": "S", "audio_profile_required": LOOK_S_AUDIO_PROFILE}
    clash = {k: (meta or {})[k] for k in locked if k in (meta or {}) and (meta or {})[k] != locked[k]}
    if clash:
        raise GlueError(f"--meta cannot override {clash} (R3d: a Look S spec is compiled with --audio-profile {LOOK_S_AUDIO_PROFILE})")
    spec.setdefault("meta", {}).update({"glue": f"look_s_glue {VERSION}", "base_render": str(base), **(meta or {}), **locked})
    summary = {"plates_placed": len(placed), "overlays_unused": unused, "sfx_clips": sum(len(ln) for ln in lanes),
               "sfx_lanes": len(lanes), "bgm": bgm is not None, "tracks": [t.get("name") for t in tracks], "warnings": warnings}
    return spec, summary


def _parse_meta(pairs: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for p in pairs:
        key, sep, val = p.partition("=")
        if not sep or not key.strip():
            raise GlueError(f"--meta needs KEY=VALUE, got {p!r}")
        try:
            out[key.strip()] = json.loads(val)
        except json.JSONDecodeError:
            out[key.strip()] = val
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spec", required=True, help="input .craft.json (spec_from_plan.py output)")
    ap.add_argument("--overlays", required=True, help="overlays_final.json (look_s_render.py --emit-overlays)")
    ap.add_argument("--base", required=True, help="the Look S base render (look_s_render.py --out base.mp4)")
    ap.add_argument("--out", required=True, help="output .craft.json")
    ap.add_argument("--scenes", help="scenes_final.json / scenes.json: one SFX transition cue per scene cut")
    ap.add_argument("--sfx-root", help="SFX library root (every catalog path is relative to it); needs --scenes")
    ap.add_argument("--sfx-catalog", default=str(DEFAULT_CATALOG), help="SFX catalog (default: presets/sfx_catalog.json)")
    ap.add_argument("--opening-seed", type=int, default=None, help="sfx_auto opening pair seed")
    ap.add_argument("--bgm", help="background music file (one BGM track)")
    ap.add_argument("--bgm-gain", type=float, default=-21.0, help="BGM clip gain in dB (default -21)")
    ap.add_argument("--meta", action="append", default=[], metavar="KEY=VALUE", help="extra spec meta (repeatable)")
    args = ap.parse_args(argv)
    try:
        meta = _parse_meta(args.meta)
        if args.sfx_root and not args.scenes:
            raise GlueError("--sfx-root needs --scenes (the SFX cues are the scene cuts)")
        spec_in = _load_json(Path(args.spec), "spec")
        if not isinstance(spec_in, dict):
            raise GlueError(f"spec {args.spec} is not a JSON object")
        overlays = load_overlays(_load_json(Path(args.overlays), "overlays"))
        base = Path(args.base).resolve()
        base_findings, base_man = check_base(base)
        if base_findings:
            raise GlueError("; ".join(f"{f.rule}: {f.detail}" for f in base_findings))
        base_dur = probe_duration(base)
        duration = float(spec_in.get("duration") or base_dur)
        sfx_clips: list[dict[str, Any]] = []
        sfx_warns: list[str] = []
        if args.sfx_root:
            cues = scene_cues(_load_json(Path(args.scenes), "scenes"))
            sfx_clips, sfx_warns = plan_sfx(cues, Path(args.sfx_catalog), Path(args.sfx_root), fps=float(spec_in.get("fps") or 30),
                                            duration=duration, name=str(spec_in.get("name") or ""), opening_seed=args.opening_seed)
        bgm = Path(args.bgm).resolve() if args.bgm else None
        bgm_dur = probe_duration(bgm) if bgm else 0.0
        spec, summary = glue(spec_in, overlays, base, base_dur, sfx_clips=sfx_clips, bgm=bgm, bgm_dur=bgm_dur,
                             bgm_gain=args.bgm_gain, meta=meta)
        waivers = list(spec["meta"].get("waivers") or [])
        for w in (base_man or {}).get("waivers") or []:   # M3: the base render's waiver flags reach compile_summary
            if w not in waivers:
                waivers.append(w)
        if waivers:
            spec["meta"]["waivers"] = waivers
        spec["meta"]["base_render_sha256"] = (base_man or {}).get("video_sha256")
    except GlueError as exc:
        print(f"look_s_glue: {exc}", file=sys.stderr)
        return 2
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(spec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    summary["warnings"] = sfx_warns + summary["warnings"]
    print(json.dumps({"ok": True, "tool": "look_s_glue", "version": VERSION, "out": str(out), **summary}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
