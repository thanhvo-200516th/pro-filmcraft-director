#!/usr/bin/env python3
"""
spec_from_plan.py (v10.0.0) — turn a `plan_dviet_kinetic_beat_schedule` plan into a compile-ready `.craft.json`.

    spec_from_plan.py --plan plan.json --words words_tl.json --media-dir DIR --out X.craft.json
                      [--aroll FILE] [--fps 30] [--width 1080] [--height 1920] [--name NAME]
                      [--auto-sfx KEYWORD] (--voice work/voice_prep.wav [--voice-report work/voice_prep.json] | --no-voice-track)

The A-roll is `--aroll FILE` when given; otherwise the first video found under --media-dir that is not a render by-product
(`plates/` and `segs/` folders, `*_master*`, `base.mp4`, alpha `.mov` plates are skipped), preferring an `a-roll` name.

R3a.voice_prep (v10.0.2): the VOICE clip is `--voice FILE`, the WAV that `voice_prep.py` prepared and verified (its report,
default `<FILE dir>/voice_prep.json`, must be ok and hash the same file); there is no filename discovery and no raw A-roll
extraction any more. Without `--voice` the tool exits 2 unless `--no-voice-track` is given: that is a ledger waiver flag
(R3a, R3b) and is written to `meta.waivers` so compile / master_gate see it (WAIVED unless the user approved it).

Applies the conventions that are otherwise undocumented (see `references/21_craft_json_minimal_spec.md`):
  * the V1 clip with embedded audio gets `"audio": false` whenever a VOICE track exists
    (otherwise `fc_build.py` dies with `KeyError` on the linked-audio clip id);
  * the voice track is named `A1 · Giọng (VOICE)` and the BGM track `A3 · Nhạc nền (BGM)`, so the
    `audio_levels.py` role heuristic ('giọng' / 'voice' / 'vo' / 'a1', 'nhạc' / 'music' / 'bgm') classifies them;
  * `--auto-sfx KEYWORD` adds one `AUTO:<keyword>` SFX clip per beat (resolve with `compile_and_verify.py --auto-sfx-dir`);
  * plate clips whose `.mov` does not exist on disk fall back to native text clips (`main_text`);
  * optional plan key `opener` (additive): `"flicker"` or {"preset": "flicker", "plate": PNG/MP4, "silhouette": MOV,
    "subject": null, "states": [[state, frames], ...], "start_frame": 0} adds a top track `Vn · Opener (flicker)` with the
    frame-exact silhouette-flicker rows of `flicker_schedule.py` (EXPERIMENTAL, behaviour_unverified_in_app).
    Missing files, unknown presets and C-class asks raise `PlanError` (exit 2); nothing is faked.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import unicodedata
from fractions import Fraction
from pathlib import Path
from typing import Any

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

import rules_ledger  # noqa: E402
from gate_api import InputError  # noqa: E402

VERSION = "11.0.0"
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm"}
AUDIO_EXT = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"}
AROLL_RE = re.compile(r"a[-_ ]?roll", re.I)
BROLL_RE = re.compile(r"b[-_ ]?roll", re.I)
MUSIC_RE = re.compile(r"bgm|music|nhac|nhạc|beat", re.I)
VOICE_TRACK = unicodedata.normalize("NFC", "A1 · Giọng (VOICE)")
BGM_TRACK = unicodedata.normalize("NFC", "A3 · Nhạc nền (BGM)")
SFX_TRACK = "A2 · SFX"
PLATE_KEYS = ("name", "src", "in", "at", "dur", "motion", "opacity", "blend", "effects", "preset")
DERIVED_DIRS = {"plates", "segs"}  # render by-products of the work dir: never the A-roll / voice / BGM
DERIVED_NAMES = {"base.mp4"}       # the Look S base render
ALPHA_PIX_PREFIXES = ("yuva", "gbrap", "argb", "rgba", "bgra", "abgr", "ya")
PROBE_TIMEOUT_S = 120


class PlanError(ValueError):
    pass


def _run_tool(cmd: list[str], timeout: int, what: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise PlanError(f"{cmd[0]} timed out after {timeout} s on {what}") from exc
    except OSError as exc:
        raise PlanError(f"{cmd[0]} not found or not runnable ({exc}): install ffmpeg / ffprobe on PATH") from exc


def _probe(path: Path) -> dict[str, Any]:
    r = _run_tool(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type", "-of", "json", str(path)],
                  PROBE_TIMEOUT_S, str(path))
    if r.returncode != 0:
        raise PlanError(f"ffprobe failed on {path}: {r.stderr.strip()[-200:]}")
    try:
        doc = json.loads(r.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise PlanError(f"ffprobe returned unreadable JSON for {path}: {exc}") from exc
    types = {s.get("codec_type") for s in doc.get("streams", [])}
    return {"dur": float(doc.get("format", {}).get("duration") or 0.0), "has_audio": "audio" in types, "has_video": "video" in types}


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PlanError(f"cannot read {path}: {exc}") from exc


def last_word_end(words_doc: Any) -> float:
    words = words_doc.get("words_tl") if isinstance(words_doc, dict) else words_doc
    if isinstance(words, dict):
        words = words.get("words_tl") or words.get("words")
    ends = [float(w[2]) for w in (words or []) if isinstance(w, (list, tuple)) and len(w) >= 3]
    return max(ends, default=0.0)


def _is_alpha_mov(path: Path) -> bool:
    """True for a .mov whose first video stream carries alpha (a rendered kinetic / widget plate, never an A-roll)."""
    if path.suffix.lower() != ".mov":
        return False
    r = _run_tool(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=pix_fmt", "-of", "csv=p=0", str(path)],
                  PROBE_TIMEOUT_S, str(path))
    return r.returncode == 0 and r.stdout.strip().lower().startswith(ALPHA_PIX_PREFIXES)


def _is_derived(path: Path, media_dir: Path) -> bool:
    rel = path.relative_to(media_dir)
    return (any(part.lower() in DERIVED_DIRS for part in rel.parts[:-1]) or path.name.lower() in DERIVED_NAMES
            or "_master" in path.stem.lower())


def discover_media(media_dir: Path) -> dict[str, list[Path]]:
    files = sorted(p for p in media_dir.rglob("*")
                   if p.is_file() and not p.name.startswith(".") and not _is_derived(p, media_dir))
    return {
        "video": [p for p in files if p.suffix.lower() in VIDEO_EXT and not _is_alpha_mov(p)],
        "audio": [p for p in files if p.suffix.lower() in AUDIO_EXT],
    }


def pick_aroll(videos: list[Path]) -> Path:
    cands = [p for p in videos if AROLL_RE.search(p.stem)] or [p for p in videos if not BROLL_RE.search(p.stem)] or videos
    if not cands:
        raise PlanError("no A-roll video found in --media-dir (render by-products plates/, segs/, base.mp4, *_master*, alpha .mov are "
                        "skipped): pass --aroll FILE")
    return cands[0]


def _resolve_plate(src: str, plan_dir: Path, media_dir: Path) -> Path | None:
    p = Path(src)
    # relative plate paths may be relative to the planner's cwd (out_dir="work/plates"), the plan folder or the media folder;
    # missing the cwd case silently swapped every kt plate for a native text proxy (v7.9.4 e2e run)
    for cand in ([p] if p.is_absolute() else [p, plan_dir / p, media_dir / p, plan_dir / p.name, media_dir / p.name]):
        if cand.is_file():
            return cand.resolve()
    return None


def _trim_overlaps(clips: list[dict[str, Any]], warnings: list[str], label: str) -> list[dict[str, Any]]:
    out = sorted(clips, key=lambda c: c["at"])
    for a, b in zip(out, out[1:]):
        if a["at"] + a["dur"] > b["at"] + 1e-6:
            new_dur = round(max(0.05, b["at"] - a["at"]), 6)
            # M2: diagnostic: build note (overlap trimmed); plate placement is measured on the master by R9b
            warnings.append(f"{label}: '{a['name']}' trimmed {a['dur']:.2f}s -> {new_dur:.2f}s to avoid overlapping '{b['name']}'")
            a["dur"] = new_dur
    return out


def _fps_fraction(fps: float) -> tuple[int, int]:
    """30 -> (30, 1); 29.97 -> (30000, 1001): the same NTSC snap as fc_build.fps_fraction."""
    for base in (24, 30, 48, 60, 120):
        if abs(fps - base * 1000 / 1001) < 0.005:
            return base * 1000, 1001
    fr = Fraction(fps).limit_denominator(1000)
    return fr.numerator, fr.denominator


def _opener_clips(
    opener: Any, plan_dir: Path, media_dir: Path, fps: float, vdur: float,
) -> list[dict[str, Any]]:
    """Clip rows for the optional plan key `opener` (preset `flicker`); raises PlanError on anything unsupported."""
    import flicker_schedule as fs  # noqa: PLC0415  (sibling module; only needed when the plan asks for an opener)

    cfg = {"preset": opener} if isinstance(opener, str) else opener
    if not isinstance(cfg, dict) or not isinstance(cfg.get("preset"), str):
        raise PlanError('plan `opener` must be "flicker" or an object with a `preset` key')
    try:
        fs.refuse_c_class(cfg["preset"])
    except fs.UnsupportedEffectError as exc:
        raise PlanError(str(exc)) from exc
    if cfg["preset"] != "flicker":
        raise PlanError(f"unknown opener preset {cfg['preset']!r} (supported: 'flicker')")
    sources: dict[str, Any] = {"subject": None}  # the real subject is the A-roll on V1 showing through
    for state, key in (("plate", "plate"), ("silhouette", "silhouette")):
        if not cfg.get(key):
            raise PlanError(f"opener flicker needs `{key}` (a file: the clean plate / the #FFFBF0 silhouette .mov)")
        found = _resolve_plate(str(cfg[key]), plan_dir, media_dir)
        if found is None:
            raise PlanError(f"opener flicker: `{key}` file not found: {cfg[key]}")
        sources[state] = str(found)
    if cfg.get("subject"):
        found = _resolve_plate(str(cfg["subject"]), plan_dir, media_dir)
        if found is None:
            raise PlanError(f"opener flicker: `subject` file not found: {cfg['subject']}")
        sources["subject"] = str(found)
    num, den = _fps_fraction(fps)
    try:
        rows = fs.flicker_schedule(num, den, cfg.get("states"), int(cfg.get("start_frame", 0)))
        clips = fs.schedule_to_clips(rows, sources)
    except fs.FlickerError as exc:
        raise PlanError(f"opener flicker: {exc}") from exc
    end = rows[-1]["at"] + rows[-1]["dur"]
    if end > vdur + 1e-6:
        raise PlanError(f"opener flicker lasts {end:.3f}s but the A-roll is {vdur:.3f}s long")
    return clips


def build_spec(
    plan: Any, words_doc: Any, media_dir: Path, out_path: Path, *, plan_dir: Path, fps: float = 30.0,
    width: int = 1080, height: int = 1920, name: str | None = None, auto_sfx: str | None = None,
    voice_track: bool = True, aroll: Path | None = None, voice: Path | None = None,
    waivers: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    warnings: list[str] = []
    craft_clips = plan.get("craft_clips") if isinstance(plan, dict) else plan
    if not isinstance(craft_clips, list):
        raise PlanError("plan has no `craft_clips` list (expected plan_dviet_kinetic_beat_schedule output)")
    if aroll is not None and not aroll.is_file():
        raise PlanError(f"--aroll file not found: {aroll}")
    media = discover_media(media_dir)
    aroll = (aroll or pick_aroll(media["video"])).resolve()
    ainfo = _probe(aroll)
    vdur = round(ainfo["dur"], 3)
    if vdur <= 0:
        raise PlanError(f"{aroll} has zero duration")

    voice_src: Path | None = None
    if voice_track:
        if voice is None:
            raise PlanError("R3a.voice_prep: pass --voice work/voice_prep.wav (prepared by voice_prep.py); "
                            "--no-voice-track is a waiver (R3a / R3b) that needs the user's approval")
        if not voice.is_file():
            raise PlanError(f"--voice file not found: {voice}")
        voice_src = voice.resolve()

    v1_clip: dict[str, Any] = {"name": f"A-roll · {aroll.stem}", "src": str(aroll), "in": 0.0, "at": 0.0, "dur": vdur}
    if voice_src is not None:
        v1_clip["audio"] = False  # else fc_build.py KeyErrors on the linked audio clip when a VOICE track exists
    tracks: list[dict[str, Any]] = [{"type": "video", "name": "V1 · A-roll", "clips": [v1_clip]}]

    plates: list[dict[str, Any]] = []
    texts: list[dict[str, Any]] = []
    for i, cc in enumerate(craft_clips, 1):
        if not isinstance(cc, dict) or "at" not in cc:
            raise PlanError(f"craft_clips[{i - 1}] needs at least `at` (got {cc!r})")
        at = round(float(cc["at"]), 6)
        if at >= vdur:
            # M2: diagnostic: build note; a dropped plan beat is a missing plate caught on the master by R9b.ink_reconciliation
            warnings.append(f"craft_clips[{i - 1}] starts at {at:.2f}s >= video length {vdur:.2f}s: dropped")
            continue
        dur = round(min(float(cc.get("dur") or 1.0), vdur - at), 6)
        plate = _resolve_plate(str(cc.get("src") or ""), plan_dir, media_dir) if cc.get("src") else None
        if plate is not None:
            clip = {k: cc[k] for k in PLATE_KEYS if k in cc}
            clip.update({"src": str(plate), "at": at, "dur": dur, "name": str(cc.get("name") or f"Kinetic {i}")})
            plates.append(clip)
        else:
            meta = cc.get("typo_kinetic_meta") or {}
            txt = unicodedata.normalize("NFC", " ".join(str(meta.get(k) or "").strip() for k in ("main_text", "accent_text")).strip())
            if not txt:
                # M2: diagnostic: build note; a dropped plan beat is a missing plate caught on the master by R9b.ink_reconciliation
                warnings.append(f"craft_clips[{i - 1}]: plate missing and no main_text; dropped")
                continue
            pos = (cc.get("motion") or {}).get("position") or [meta.get("pos_x", width / 2), meta.get("pos_y", height * 0.2)]
            texts.append({
                "name": str(cc.get("name") or f"Text {i}"), "text": txt, "font": "Be Vietnam Pro", "size": 78,
                "color": str(meta.get("base_hex") or "#FAFAFA"), "position": [float(pos[0]), float(pos[1])],
                "at": at, "dur": dur,
            })
            # M2: diagnostic: build note (native text fallback); its ink is measured on the master by R1a / R9b
            warnings.append(f"craft_clips[{i - 1}]: plate {cc.get('src')!r} not found, native text clip used")
    if plates:
        tracks.append({"type": "video", "name": "V2 · Kinetic", "clips": _trim_overlaps(plates, warnings, "V2")})
    if texts:
        tracks.append({"type": "text", "name": "V3 · Text", "clips": _trim_overlaps(texts, warnings, "V3")})

    if plan.get("opener") if isinstance(plan, dict) else None:
        opener_clips = _opener_clips(plan["opener"], plan_dir, media_dir, fps, vdur)
        if opener_clips:
            tracks.append({"type": "video", "name": f"V{len(tracks) + 1} · Opener (flicker)", "clips": opener_clips})

    if voice_src is not None:
        tracks.append({"type": "audio", "name": VOICE_TRACK,
                       "clips": [{"name": "VO · giọng", "src": str(voice_src), "at": 0.0, "in": 0.0, "dur": vdur}]})
    sfx_clips = [
        {"name": f"SFX · {auto_sfx} {i}", "src": f"AUTO:{auto_sfx}", "at": c["at"], "dur": 0.6}
        for i, c in enumerate(plates + texts, 1)
    ] if auto_sfx else []
    if sfx_clips:
        tracks.append({"type": "audio", "name": SFX_TRACK, "clips": sorted(sfx_clips, key=lambda c: c["at"])})
    music = [p for p in media["audio"] if MUSIC_RE.search(p.stem) and p.resolve() != voice_src]
    if music:
        m = music[0].resolve()
        mdur = _probe(m)["dur"]
        tracks.append({"type": "audio", "name": BGM_TRACK,
                       "clips": [{"name": "BGM · nhạc nền", "src": str(m), "at": 0.0, "in": 0.0, "dur": round(min(mdur, vdur), 3)}]})

    spec = {
        "name": name or out_path.name.replace(".craft.json", ""),
        "width": width, "height": height, "fps": fps, "duration": vdur,
        "tracks": tracks,
        "meta": {"generator": f"spec_from_plan {VERSION}", "last_word_end_s": round(last_word_end(words_doc), 3)},
    }
    if isinstance(plan, dict) and plan.get("opener"):
        spec["meta"]["opener"] = "flicker"
    if waivers:
        spec["meta"]["waivers"] = list(waivers)
    return spec, warnings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--plan", required=True, help="plan_dviet_kinetic_beat_schedule output (JSON with `craft_clips`)")
    ap.add_argument("--words", required=True, help="words_tl.json (array or probe_and_align document)")
    ap.add_argument("--media-dir", required=True, help="folder with the A-roll video and optional voice/BGM/plates")
    ap.add_argument("--out", required=True, help="output .craft.json")
    ap.add_argument("--aroll", help="the A-roll video (default: discovered in --media-dir, render by-products skipped)")
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--name")
    ap.add_argument("--auto-sfx", metavar="KEYWORD", help="add one `AUTO:<KEYWORD>` SFX clip per beat")
    ap.add_argument("--voice", type=Path, help="R3a: the prepared voice WAV (voice_prep.py --out), the VOICE clip")
    ap.add_argument("--voice-report", type=Path,
                    help="voice_prep.py --report of --voice (default: voice_prep.json next to --voice)")
    ap.add_argument("--no-voice-track", action="store_true",
                    help="WAIVER (R3a / R3b): keep the A-roll's embedded audio on V1 (no VOICE track); needs a user-approved "
                         "work/waivers.json entry or master_gate returns WAIVED (exit 3)")
    args = ap.parse_args(argv)

    plan_path, out = Path(args.plan), Path(args.out)
    try:
        if args.voice is not None and args.no_voice_track:
            raise PlanError("--voice and --no-voice-track are mutually exclusive")
        voice_meta = None
        if args.voice is not None:
            import voice_prep  # noqa: PLC0415  (only with --voice)

            report = args.voice_report or args.voice.with_name("voice_prep.json")
            try:
                doc = voice_prep.verify_prepared(args.voice, report)
            except InputError as exc:
                raise PlanError(str(exc)) from exc
            voice_meta = {"src": str(args.voice.resolve()), "report": str(Path(report).resolve()),
                          "audio_profile": doc.get("audio_profile"), "sha256": doc.get("out_sha256")}
        waivers = rules_ledger.collect_waivers("spec_from_plan.py", args)
        spec, warns = build_spec(
            _load_json(plan_path), _load_json(Path(args.words)), Path(args.media_dir).resolve(), out.resolve(),
            plan_dir=plan_path.resolve().parent, fps=args.fps, width=args.width, height=args.height,
            name=args.name, auto_sfx=args.auto_sfx, voice_track=not args.no_voice_track,
            aroll=Path(args.aroll) if args.aroll else None, voice=args.voice, waivers=waivers,
        )
        if voice_meta:
            spec["meta"]["voice_prep"] = voice_meta
    except PlanError as exc:
        print(f"spec_from_plan: {exc}", file=sys.stderr)
        return 2
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for w in warns:
        print(f"[warn] {w}", file=sys.stderr)
    print(f"[SPEC FROM PLAN v{VERSION} OK] tracks={len(spec['tracks'])} duration={spec['duration']}s -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
