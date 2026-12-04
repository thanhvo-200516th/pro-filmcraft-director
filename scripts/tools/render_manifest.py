#!/usr/bin/env python3
"""Render manifest sidecar `<video>.render.json` (SPEC 2.1, rule R7e.render_manifest_contract). Frozen interface.

Every look_s_render output writes one (G1 calls `write`); look_s_glue and master_gate bind to it (`read_and_verify`).

    write(video, **fields) -> Path      # <video>.render.json; computes video_sha256 itself; every SCHEMA field except
                                        # video_sha256 is required (version defaults to VERSION); InputError on a bad field
    read_and_verify(video) -> dict      # re-hashes the video; InputError on a missing / unreadable / invalid sidecar or a
                                        # sha256 mismatch
    sidecar_path(video) -> Path         # <video>.render.json (the full file name plus ".render.json")

CLI: `render_manifest.py --verify VIDEO` prints the manifest; exit 0 ok, 2 missing / mismatch / invalid.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

from gate_api import EXIT_INPUT, EXIT_OK, InputError  # noqa: E402

VERSION = "11.0.0"
SUFFIX = ".render.json"
SCHEMA = {"kind": "base|composite", "video_sha256": str, "width": int, "height": int, "fps": "60/1", "gear": "draft|master",
          "overlays_count": int, "overlays_sha256": "str|None", "plates": [{"id", "at", "dur", "sha256"}],
          "audio_src": "aroll|mix|none", "audio_input_sha256": "str|None", "aroll_sha256": str, "scenes_sha256": str,
          "matte": {"backend": str, "model_sha256": "str|None"}, "waivers": [{"rule", "flag", "tool"}], "version": str,
          "track": "A|B (optional in a legacy manifest = B; write() defaults to B)"}
TRACKS = ("A", "B")
OPTIONAL_FIELDS = ("track",)
KINDS = ("base", "composite")
GEARS = ("draft", "master")
AUDIO_SRCS = ("aroll", "mix", "none")
PLATE_KEYS = ("id", "at", "dur", "sha256")
WAIVER_KEYS = ("rule", "flag", "tool")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
FPS_RE = re.compile(r"^[1-9][0-9]*/[1-9][0-9]*$")
_CHUNK = 1 << 20


def sidecar_path(video: Path) -> Path:
    v = Path(video)
    return v.with_name(v.name + SUFFIX)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            for block in iter(lambda: fh.read(_CHUNK), b""):
                h.update(block)
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    return h.hexdigest()


def _is_num(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _sha_ok(v: object, nullable: bool) -> bool:
    return (v is None and nullable) or (isinstance(v, str) and bool(SHA_RE.match(v)))


def validate(doc: dict) -> list[str]:
    """Schema problems of a manifest dict (empty list = valid)."""
    if not isinstance(doc, dict):
        return ["manifest is not a JSON object"]
    errs = [f"missing field {k!r}" for k in SCHEMA if k not in doc and k not in OPTIONAL_FIELDS]
    errs += [f"unknown field {k!r}" for k in doc if k not in SCHEMA]
    if errs:
        return errs
    if doc.get("track", "B") not in TRACKS:
        errs.append(f"track {doc.get('track')!r} not in {TRACKS}")
    if doc["kind"] not in KINDS:
        errs.append(f"kind {doc['kind']!r} not in {KINDS}")
    if doc["gear"] not in GEARS:
        errs.append(f"gear {doc['gear']!r} not in {GEARS}")
    if doc["audio_src"] not in AUDIO_SRCS:
        errs.append(f"audio_src {doc['audio_src']!r} not in {AUDIO_SRCS}")
    for k in ("width", "height"):
        if not isinstance(doc[k], int) or isinstance(doc[k], bool) or doc[k] <= 0:
            errs.append(f"{k} must be a positive int, got {doc[k]!r}")
    if not isinstance(doc["fps"], str) or not FPS_RE.match(doc["fps"]):
        errs.append(f"fps must be a rational string like '60/1', got {doc['fps']!r}")
    for k, nullable in (("video_sha256", False), ("overlays_sha256", True), ("audio_input_sha256", True),
                        ("aroll_sha256", False), ("scenes_sha256", False)):
        if not _sha_ok(doc[k], nullable):
            errs.append(f"{k} must be a 64-hex sha256{' or null' if nullable else ''}, got {doc[k]!r}")
    oc = doc["overlays_count"]
    if not isinstance(oc, int) or isinstance(oc, bool) or oc < 0:
        errs.append(f"overlays_count must be an int >= 0, got {oc!r}")
    plates = doc["plates"]
    if not isinstance(plates, list):
        errs.append("plates must be a list")
    else:
        for i, p in enumerate(plates):
            if not isinstance(p, dict) or set(p) != set(PLATE_KEYS):
                errs.append(f"plates[{i}] must have exactly {PLATE_KEYS}, got {p!r}")
                continue
            if not _is_num(p["at"]) or not _is_num(p["dur"]) or p["at"] < 0 or p["dur"] <= 0:
                errs.append(f"plates[{i}] at must be >= 0 and dur > 0, got at={p['at']!r} dur={p['dur']!r}")
            if not _sha_ok(p["sha256"], False):
                errs.append(f"plates[{i}].sha256 is not a sha256: {p['sha256']!r}")
        if isinstance(oc, int) and oc != len(plates):
            errs.append(f"overlays_count {oc} != len(plates) {len(plates)}")
    if doc["kind"] == "base" and oc != 0:
        errs.append(f"kind 'base' must have overlays_count 0, got {oc}")
    if (oc == 0) != (doc["overlays_sha256"] is None):
        errs.append("overlays_sha256 must be null exactly when overlays_count is 0")
    if (doc["audio_src"] == "none") != (doc["audio_input_sha256"] is None):
        errs.append("audio_input_sha256 must be null exactly when audio_src is 'none'")
    m = doc["matte"]
    if not isinstance(m, dict) or set(m) != {"backend", "model_sha256"} or not isinstance(m.get("backend"), str) \
            or not m.get("backend") or not _sha_ok(m.get("model_sha256"), True):
        errs.append(f"matte must be {{backend: non-empty str, model_sha256: sha256|null}}, got {m!r}")
    w = doc["waivers"]
    if not isinstance(w, list) or any(not isinstance(x, dict) or set(x) != set(WAIVER_KEYS)
                                      or not all(isinstance(x[k], str) and x[k] for k in WAIVER_KEYS) for x in w):
        errs.append(f"waivers must be a list of {{rule, flag, tool}} strings, got {w!r}")
    if not isinstance(doc["version"], str) or not doc["version"]:
        errs.append(f"version must be a non-empty str, got {doc['version']!r}")
    return errs


def write(video: Path, **fields) -> Path:
    """Write <video>.render.json atomically. video_sha256 is computed here (passing it is an error)."""
    video = Path(video)
    if "video_sha256" in fields:
        raise InputError("render_manifest.write computes video_sha256 itself; do not pass it")
    if not video.is_file():
        raise InputError(f"render_manifest.write: video not found: {video}")
    doc = {"version": VERSION, "track": "B", **fields, "video_sha256": sha256_file(video)}
    errs = validate(doc)
    if errs:
        raise InputError(f"render_manifest.write({video.name}): " + "; ".join(errs))
    out = sidecar_path(video)
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, out)
    return out


def read_and_verify(video: Path) -> dict:
    """The manifest of `video` after re-hashing it. InputError on a missing / invalid sidecar or a sha256 mismatch."""
    video = Path(video)
    side = sidecar_path(video)
    if not video.is_file():
        raise InputError(f"video not found: {video}")
    if not side.is_file():
        raise InputError(f"render manifest missing: {side} (every look_s_render output writes one; R7e)")
    try:
        doc = json.loads(side.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputError(f"render manifest unreadable: {side}: {exc}") from exc
    errs = validate(doc)
    if errs:
        raise InputError(f"render manifest invalid: {side}: " + "; ".join(errs))
    actual = sha256_file(video)
    if actual != doc["video_sha256"]:
        raise InputError(f"render manifest sha256 mismatch for {video.name}: file {actual[:12]}.. != manifest "
                         f"{doc['video_sha256'][:12]}.. (the video changed after render; R7e / G0.binding)")
    return doc


def write_track_a(master: Path, work: Path, *, tool: str, spec: Path, mix_wav: Path, aroll: Path, input_path: Path | None,
                  gear: str, width: int, height: int, fps: int, waivers: list[dict], fcproj: Path | None = None,
                  matte_backend: str = "none") -> dict:
    """The provenance of a finished Track A master (SPEC 1.1 G0.binding, breaches 2 / 4 / 5 / 6), written by the compiler that made
    it, after the master is final: WORK/mix.wav (a copy of `mix_wav`), WORK/compile_summary.json (track A, master / spec / A-roll /
    input sha256s, the mix loudness the compile measured, the audio profile the spec derives, waivers in use), the
    `<master>.render.json` sidecar (track A) and the `track` / `master_sha256` of WORK/compile_report_v95.json (created ok when the
    engine writes none). master_gate re-hashes every link; nothing here is a secret, the binding is that the files agree and the
    gate re-measures the content (profile recomputed from the spec, A-roll bound by voice and frames). -> the summary dict."""
    import delivery_checks as dc  # noqa: PLC0415  (lazy: delivery_checks imports rules_ledger)

    master, work = Path(master), Path(work)
    if not master.is_file():
        raise InputError(f"write_track_a: master not found: {master}")
    work.mkdir(parents=True, exist_ok=True)
    mix = work / "mix.wav"
    if Path(mix_wav).resolve() != mix.resolve():
        shutil.copyfile(mix_wav, mix)
    spec_doc = json.loads(Path(spec).read_text(encoding="utf-8"))
    master_sha, mix_sha, spec_sha, aroll_sha = (sha256_file(p) for p in (master, mix, Path(spec), Path(aroll)))
    cs = {"version": VERSION, "track": "A", "tool": tool, "master": master.name, "master_sha256": master_sha, "spec_sha256": spec_sha,
          "inputs": {"spec": str(Path(spec).resolve()), "audio_profile": dc.profile_for_target(dc.spec_audio_target(spec_doc)),
                     "input": str(input_path) if input_path else None},
          "aroll": {"path": str(Path(aroll).resolve()), "sha256": aroll_sha,
                    "input_sha256": sha256_file(Path(input_path)) if input_path and Path(input_path).is_file() else aroll_sha},
          "audio_mastering": {"measured_lufs": dc.measure_loudness(mix)["lufs"]},
          "outputs": {"mix_wav": str(mix.resolve()), "fcproj": str(fcproj) if fcproj else None}, "spec_meta": {},
          "waivers_used": [dict(w) for w in waivers]}
    (work / "compile_summary.json").write_text(json.dumps(cs, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    write(master, kind="composite", width=int(width), height=int(height), fps=f"{int(fps)}/1", gear=gear, overlays_count=0,
          overlays_sha256=None, plates=[], audio_src="mix", audio_input_sha256=mix_sha, aroll_sha256=aroll_sha, scenes_sha256=spec_sha,
          matte={"backend": matte_backend, "model_sha256": None}, waivers=[dict(w) for w in waivers], track="A")
    rp = work / "compile_report_v95.json"
    try:
        rep = json.loads(rp.read_text(encoding="utf-8")) if rp.is_file() else {}
    except (OSError, ValueError):
        rep = {}
    rep = {"ok": True, "canvas": {"width": int(width), "height": int(height), "fps": int(fps)}, **rep, "master_mp4": str(master),
           "track": "A", "master_sha256": master_sha}
    rp.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return cs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=f"render_manifest v{VERSION}: verify a <video>.render.json sidecar (R7e).")
    ap.add_argument("--verify", required=True, type=Path, metavar="VIDEO", help="video whose sidecar is checked")
    args = ap.parse_args(argv)
    try:
        doc = read_and_verify(args.verify)
    except InputError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return EXIT_INPUT
    print(json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True))
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
