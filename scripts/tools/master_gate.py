#!/usr/bin/env python3
"""master_gate.py: the final gate of a Look S master (SPEC 1.1, M4, M8). The only route to a deliverable master.

  master_gate.py --master OUT.mp4 --work WORK [--track A|B] [--publish DIR] [--waivers WORK/waivers.json] [--aroll A.mp4]
  master_gate.py --verify-published DIR/OUT.mp4   (re-gates the master named in OUT.mp4.verdict.json; never trusts the JSON)

Track (breach 1, 3): derived from provenance only (`derive_track`), in the order render manifest (`track`, absent = B) > WORK/
compile_summary.json `track` / WORK/gate/render_summary.json (B) > WORK/compile_report_v95.json `track`; every source that exists must
agree, a conflict (e.g. a stray Track A report next to a Look S master) is exit 2. `--track` is an assertion: a value other than the
derived one is exit 2, never a way to pick a lighter rule set.
Track A (breach 2, 4, 5, 6): the compiler (render_manifest.write_track_a) writes a manifest sidecar with track A, compile_summary.json
(master sha256, spec sha256, A-roll sha256, mix) and a compile report; `verify_track_a` re-hashes every link (master, spec, mix.wav,
A-roll) -> exit 2 on any mismatch or a report that is not ok / names another master; R3c recomputes the audio profile from the hashed
spec and R9a binds the A-roll by content (delivery_checks).
Binding (G0.binding, exit 2): the master's sha256 equals `<master>.render.json` (render_manifest.read_and_verify), it is a master-gear
composite (1080x1920, 60/1 fps, frame count round(dur * 60) +- 1, h264 yuv420p color_range tv, AAC 48 kHz stereo) and the gate
inputs look_s_render wrote into WORK/gate/ (overlays_final.json, scenes_final.json, render_summary.json, every segment + its
occupancy sidecar) hash to what the manifest / summary record.
Checks: render_checks.CHECKS (G1), plate_checks.CHECKS (G2), delivery_checks.CHECKS (G3); each is wrapped fail-closed (M8: an
exception, timeout or NaN is the error M8.internal_error; a gate_api.InputError raised by a check, e.g. a missing fonts_report, is
exit 2); the whole run must finish inside BUDGET_S (G0.budget). waivers_used = the render manifest's + compile_summary.waivers_used
+ delivery_checks.implicit_waivers (R9c offline).
Verdict: rules_ledger.verdict(). Exit 0 VERIFIED / DONE_WITH_CONCERNS, 1 REJECTED, 2 input / binding, 3 WAIVED.
Writes WORK/master_gate.json. --publish DIR (only on exit 0): strips metadata (stream copy), re-hashes, re-checks the binding of
the copy and writes DIR/<name>.verdict.json; nothing is written to DIR otherwise. There is no switch that skips a check.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import re
import math
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Iterator, Sequence

import numpy as np

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

import occupancy as occ  # noqa: E402
import render_checks  # noqa: E402
import render_manifest  # noqa: E402
import rules_ledger  # noqa: E402
from gate_api import (  # noqa: E402
    EXIT_INPUT, EXIT_OK, EXIT_REJECTED, EXIT_WAIVED, Check, Finding, InputError,
)

VERSION = "11.0.0"
SKILL_ROOT = _TOOLS.parent.parent
MASTER_FPS = 60
MASTER_SIZE = (1080, 1920)
FRAME_COUNT_TOL = 1
AUDIO_RATE_HZ = 48000
AUDIO_CHANNELS = 2
BUDGET_S = 60                    # the hard cap too: a caller's budget_s above it is ignored (breach 8)
PROBE_TIMEOUT_S = 120
PUBLISH_TIMEOUT_S = 600
GATE_DIR = "gate"
OVERLAYS_FINAL, SCENES_FINAL, RENDER_SUMMARY = "overlays_final.json", "scenes_final.json", "render_summary.json"
CANONICAL_CHECK_MODULES = ("render_checks", "plate_checks", "delivery_checks")
CHECK_MODULES = CANONICAL_CHECK_MODULES
TRACK_A_REPORT = "compile_report_v95.json"      # scene_graph_compiler's own report: the provenance of a Track A master
TRACK_A_SUMMARY = "compile_summary.json"
# ledger rules that name master_gate.py in `gate` but are not a Check: the gate itself (binding / budget) and the static meta rules
META_RULES_RUN = ("G0.binding", "G0.budget", "M8.gate_fail_closed")
PASS_VERDICTS = ("VERIFIED", "DONE_WITH_CONCERNS")
SCRIPTS_HASHED = ("scripts/tools/master_gate.py", "scripts/tools/render_checks.py", "scripts/tools/occupancy.py",
                  "scripts/tools/plate_checks.py", "scripts/tools/delivery_checks.py", "scripts/tools/rules_ledger.py",
                  "scripts/tools/gate_api.py", "scripts/tools/render_manifest.py", "scripts/tools/fast_studio_compositor.py",
                  "scripts/tools/look_s_render.py", "scripts/tools/motion_gate.py", "presets/rules_ledger.json")


def _log(msg: str) -> None:
    print(f"[master_gate] {msg}", file=sys.stderr, flush=True)


def sha256_file(path: Path) -> str:
    return render_manifest.sha256_file(Path(path))


# ============================================================================================ probe / binding
def ffprobe(path: Path) -> dict:
    """ffprobe streams + format of `path`, with the video packet count (nb_read_packets)."""
    cmd = ["ffprobe", "-v", "error", "-count_packets", "-show_entries",
           "stream=index,codec_type,codec_name,width,height,pix_fmt,color_range,r_frame_rate,avg_frame_rate,nb_read_packets,duration,"
           "sample_rate,channels:format=duration,format_name", "-of", "json", str(path)]
    try:
        pr = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=PROBE_TIMEOUT_S)
    except subprocess.TimeoutExpired as exc:
        raise InputError(f"ffprobe timed out on {path}") from exc
    if pr.returncode != 0:
        raise InputError(f"ffprobe failed on {path}: {pr.stderr.strip()[-300:]}")
    try:
        return json.loads(pr.stdout)
    except json.JSONDecodeError as exc:
        raise InputError(f"ffprobe output unreadable for {path}: {exc}") from exc


def binding_problems(probe: dict, manifest: dict | None = None) -> list[str]:
    """G0.binding: master-gear composite probe. Empty list = bound."""
    vs = [s for s in probe.get("streams", []) if s.get("codec_type") == "video"]
    aus = [s for s in probe.get("streams", []) if s.get("codec_type") == "audio"]
    bad: list[str] = []
    if manifest is not None:
        if manifest.get("gear") != "master":
            bad.append(f"manifest gear {manifest.get('gear')!r} is not 'master' (draft / preview encodes are never gated)")
        if manifest.get("kind") != "composite":
            bad.append(f"manifest kind {manifest.get('kind')!r} is not 'composite' (base.mp4 is not the master)")
        if manifest.get("fps") != f"{MASTER_FPS}/1":
            bad.append(f"manifest fps {manifest.get('fps')!r} != {MASTER_FPS}/1")
    if len(vs) != 1:
        return bad + [f"{len(vs)} video streams (expected 1)"]
    v = vs[0]
    size = (int(v.get("width") or 0), int(v.get("height") or 0))
    want = [MASTER_SIZE] + ([MASTER_SIZE[::-1]] if manifest and (manifest.get("width"), manifest.get("height")) == MASTER_SIZE[::-1] else [])
    if size not in want:
        bad.append(f"video is {size[0]}x{size[1]}, expected {MASTER_SIZE[0]}x{MASTER_SIZE[1]}")
    if manifest and (manifest.get("width"), manifest.get("height")) != size:
        bad.append(f"manifest size {manifest.get('width')}x{manifest.get('height')} != video {size[0]}x{size[1]}")
    for k in ("r_frame_rate", "avg_frame_rate"):
        if v.get(k) != f"{MASTER_FPS}/1":
            bad.append(f"{k} {v.get(k)!r} != {MASTER_FPS}/1")
    if v.get("codec_name") != "h264" or v.get("pix_fmt") != "yuv420p":
        bad.append(f"video is {v.get('codec_name')} {v.get('pix_fmt')}, expected h264 yuv420p")
    if v.get("color_range") != "tv":
        bad.append(f"color_range {v.get('color_range')!r} != 'tv'")
    try:
        dur = float(probe.get("format", {}).get("duration"))
        frames = int(v.get("nb_read_packets"))
    except (TypeError, ValueError):
        return bad + ["duration / frame count not probed"]
    if abs(frames - round(dur * MASTER_FPS)) > FRAME_COUNT_TOL:
        bad.append(f"{frames} frames for {dur:.3f} s (expected {round(dur * MASTER_FPS)} +- {FRAME_COUNT_TOL})")
    if len(aus) != 1:
        bad.append(f"{len(aus)} audio streams (expected 1 AAC)")
    else:
        a = aus[0]
        if a.get("codec_name") != "aac" or int(a.get("sample_rate") or 0) != AUDIO_RATE_HZ or int(a.get("channels") or 0) != AUDIO_CHANNELS:
            bad.append(f"audio is {a.get('codec_name')} {a.get('sample_rate')} Hz {a.get('channels')} ch, expected aac "
                       f"{AUDIO_RATE_HZ} Hz {AUDIO_CHANNELS} ch")
    return bad


def _read_json(path: Path, what: str) -> Any:
    if not path.is_file():
        raise InputError(f"{what} missing: {path} (look_s_render --master writes it)")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputError(f"{what} unreadable: {path}: {exc}") from exc


# ============================================================================================ track / coverage
def _provenance_tracks(master: Path, work: Path) -> list[tuple[str, str]]:
    """[(source, track)] of every provenance record that exists, strongest first: the render manifest (`track`, absent = B), then
    compile_summary.json / render_summary.json, then the Track A compile report."""
    master, work = Path(master), Path(work)
    out: list[tuple[str, str]] = []
    side = render_manifest.sidecar_path(master)
    if side.is_file():
        doc = _read_json(side, "render manifest")
        out.append(("render manifest", str(doc.get("track", "B")) if isinstance(doc, dict) else "?"))
    cs_p = work / TRACK_A_SUMMARY
    if cs_p.is_file():
        doc = _read_json(cs_p, "compile summary")
        # compile_and_verify's summary (Look S, track B) has no `track`; the Track A writer always sets it
        out.append(("compile_summary.json", str(doc.get("track", "B")) if isinstance(doc, dict) else "?"))
    if (work / GATE_DIR / RENDER_SUMMARY).is_file():
        out.append((f"{GATE_DIR}/{RENDER_SUMMARY}", "B"))
    rp = work / TRACK_A_REPORT
    if rp.is_file():
        doc = _read_json(rp, "Track A compile report")
        out.append((TRACK_A_REPORT, str(doc.get("track", "A")) if isinstance(doc, dict) else "?"))
    return out


def derive_track(master: Path, work: Path) -> str:
    """The track of a master from its provenance (breach 1, 3). The strongest source wins (manifest > summary > report) but every
    source that exists must name the same track: a Look S master next to a stray Track A report (or the reverse) is InputError, so
    neither a leftover file nor the order of the checks can downgrade a master to the lighter Track A rule set."""
    src = _provenance_tracks(master, work)
    if not src:
        raise InputError(f"cannot derive the track of {Path(master).name}: no render manifest, no {TRACK_A_SUMMARY} / {GATE_DIR}/"
                         f"{RENDER_SUMMARY} and no {TRACK_A_REPORT} in {work}")
    bad = [f"{n}={t}" for n, t in src if t not in render_manifest.TRACKS]
    if bad:
        raise InputError(f"G0.binding: invalid track in {bad}")
    if len({t for _, t in src}) != 1:
        raise InputError("G0.binding: provenance records disagree on the track: " + ", ".join(f"{n}={t}" for n, t in src))
    if src[0][0] != "render manifest":
        raise InputError(f"G0.binding: {Path(master).name} has no render manifest (only {', '.join(n for n, _ in src)}): every master "
                         "carries one (look_s_render / render_manifest.write_track_a)")
    return src[0][1]


def verify_track_a(master: Path, work: Path, manifest: dict, aroll: Path | None) -> tuple[dict, Path | None]:
    """Track A provenance (breach 2, 4, 6): every link is re-hashed. -> (compile summary, the A-roll to bind). InputError on a
    summary / report that belongs to another master, a report that is not ok, a spec / mix.wav changed since the compile, or an
    A-roll argument that is neither the compile's A-roll nor its input."""
    master, work = Path(master), Path(work)
    sha = manifest["video_sha256"]
    cs = _read_json(work / TRACK_A_SUMMARY, "Track A compile summary")
    rep = _read_json(work / TRACK_A_REPORT, "Track A compile report")
    if not isinstance(cs, dict) or cs.get("track") != "A" or cs.get("master_sha256") != sha:
        raise InputError(f"{work / TRACK_A_SUMMARY}: not the Track A compile summary of {master.name} (track / master_sha256)")
    if not isinstance(rep, dict) or rep.get("ok") is not True:
        raise InputError(f"{work / TRACK_A_REPORT}: the compile report is not ok")
    if Path(str(rep.get("master_mp4", ""))).name != master.name or rep.get("master_sha256") != sha:
        raise InputError(f"{work / TRACK_A_REPORT}: master_mp4 {rep.get('master_mp4')!r} / master_sha256 is not {master.name}")
    spec = Path(str((cs.get("inputs") or {}).get("spec", "")))
    if not spec.is_file() or sha256_file(spec) != cs.get("spec_sha256") or cs.get("spec_sha256") != manifest.get("scenes_sha256"):
        raise InputError(f"Track A spec {spec} is missing or differs from the spec the compile hashed (spec_sha256)")
    mix = Path(str((cs.get("outputs") or {}).get("mix_wav", "")))
    if not mix.is_file() or sha256_file(mix) != manifest.get("audio_input_sha256"):
        raise InputError(f"Track A mix.wav {mix} is missing or differs from the mix the master was rendered with")
    rec = cs.get("aroll") or {}
    bound = Path(str(rec.get("path", "")))
    if not bound.is_file() or sha256_file(bound) != rec.get("sha256") or rec.get("sha256") != manifest.get("aroll_sha256"):
        raise InputError(f"Track A A-roll {bound} is missing or differs from the A-roll the compile used (aroll sha256)")
    if aroll is not None:
        given = sha256_file(Path(aroll)) if Path(aroll).is_file() else None
        if given not in (rec.get("sha256"), rec.get("input_sha256")):
            raise InputError(f"--aroll {aroll} is neither the A-roll nor the input the compile used: it cannot be what this master was made from")
    return cs, bound


def expected_rules(ledger: dict, track: str) -> list[str]:
    """Ledger rules whose `gate` names master_gate.py and that apply to `track`: a master_gate Check must run each (breach 2).
    Static meta rules (M2 / M3 / M4) and the gate's own G0.binding / G0.budget are not Checks."""
    return sorted(r["id"] for r in ledger["rules"] if "master_gate.py" in r.get("gate", []) and track in r["applies_to"]
                  and r["measured_on"] != "static_code" and r["id"] not in META_RULES_RUN)


def coverage_gap(ledger: dict, track: str, rules_run: Sequence[str]) -> list[str]:
    """Ledger rendered rules for `track` that did not run (empty = every rule ran)."""
    ran = set(rules_run)
    return [r for r in expected_rules(ledger, track) if r not in ran]


# ============================================================================================ context
class MasterContext:
    """Concrete gate_api.GateContext of one bound master (plus the helpers render_checks uses)."""

    def __init__(self, master: Path, work: Path, track: str, manifest: dict, probe: dict, ledger: dict, aroll: Path | None = None):
        self.master, self.work, self.track = Path(master), Path(work), track
        self.manifest, self.probe = manifest, probe
        self.master_sha256 = manifest["video_sha256"]
        self.sampling = ledger["sampling"]
        self.fps = MASTER_FPS
        v = self.video_stream()
        self.width, self.height = int(v["width"]), int(v["height"])
        self.n_frames = int(v["nb_read_packets"])
        self.duration = float(probe["format"]["duration"])
        self.cache: dict[Any, Any] = {}
        self.metrics: dict[str, Any] = {}
        self.detectors: dict[str, str] = {}
        self.timings: dict[str, float] = {}
        cs = self.work / "compile_summary.json"
        self.compile_summary = _read_json(cs, "compile summary") if cs.is_file() else None
        if track == "A":
            self.summary = {"aroll": {"path": str(aroll)} if aroll else None}   # `aroll` = the A-roll verify_track_a bound
            self.overlays, self.scenes, self.scene_rows, self._sidecars = [], [], [], {}
        else:
            self._load_look_s_inputs()

    def _load_look_s_inputs(self) -> None:
        """Track B: the gate inputs look_s_render wrote into WORK/gate/, each bound to the manifest."""
        manifest = self.manifest
        gate = self.work / GATE_DIR
        self.summary = _read_json(gate / RENDER_SUMMARY, "render summary")
        if self.summary.get("master_sha256") != self.master_sha256:
            raise InputError(f"render summary {gate / RENDER_SUMMARY} belongs to another master (sha "
                             f"{str(self.summary.get('master_sha256'))[:12]}.. != {self.master_sha256[:12]}..)")
        ov_p, sc_p = gate / OVERLAYS_FINAL, gate / SCENES_FINAL
        doc = _read_json(ov_p, "overlays_final")
        self.overlays = doc.get("overlays", []) if isinstance(doc, dict) else doc
        dup = occ.overlay_duplicate_problems(self.overlays)
        plate_dup = [f"plate #{i} {pl.get('id')!r} at {pl.get('at')} repeats plate #{j}"
                     for i, pl in enumerate(manifest.get("plates", [])) for j in range(i)
                     if (pl.get("id"), pl.get("at")) == (manifest["plates"][j].get("id"), manifest["plates"][j].get("at"))]
        if dup or plate_dup:   # breach 18
            raise InputError("duplicate overlays: " + "; ".join(dup + plate_dup))
        if manifest.get("overlays_count") != len(self.overlays):
            raise InputError(f"overlays_final has {len(self.overlays)} overlays, manifest {manifest.get('overlays_count')}")
        if self.overlays and sha256_file(ov_p) != manifest.get("overlays_sha256"):
            raise InputError(f"{ov_p} sha256 != manifest overlays_sha256 (overlays changed after render)")
        for i, (ov, pl) in enumerate(zip(self.overlays, manifest.get("plates", []))):
            if not Path(ov["src"]).is_file() or sha256_file(Path(ov["src"])) != pl["sha256"]:
                raise InputError(f"overlay #{i} plate {ov['src']} is missing or differs from the manifest plate sha256")
        self.scenes = _read_json(sc_p, "scenes_final").get("scenes", [])
        if sha256_file(sc_p) != manifest.get("scenes_sha256"):
            raise InputError(f"{sc_p} sha256 != manifest scenes_sha256")
        self.scene_rows = sorted(self.summary.get("scenes", []), key=lambda r: r["f0"])
        if not self.scene_rows or self.scene_rows[0]["f0"] != 0:
            raise InputError("render summary has no scene rows starting at frame 0")
        for a, b in zip(self.scene_rows, self.scene_rows[1:]):
            if a["f1"] != b["f0"]:
                raise InputError(f"render summary scenes {a['id']} / {b['id']} are not contiguous in frames")
        if abs(self.scene_rows[-1]["f1"] - self.n_frames) > FRAME_COUNT_TOL:
            raise InputError(f"scenes cover {self.scene_rows[-1]['f1']} frames, the master has {self.n_frames}")
        self._sidecars: dict[str, dict] = {}
        for sc in self.scene_rows:
            seg = Path(sc["segment"])
            if not seg.is_file() or sha256_file(seg) != sc.get("segment_sha256"):
                raise InputError(f"segment of scene {sc['id']} is missing or changed since the render: {seg}")
            self._sidecars[sc["id"]] = occ.read_sidecar(occ.sidecar_path(seg), sc.get("segment_hash"))

    # ------------------------------------------------------------------ helpers
    def video_stream(self) -> dict:
        return next(s for s in self.probe["streams"] if s.get("codec_type") == "video")

    def scene_at(self, n: int) -> dict:
        for sc in self.scene_rows:
            if sc["f0"] <= n < sc["f1"]:
                return sc
        return self.scene_rows[-1]

    def sidecar(self, scene_id: str) -> dict:
        return self._sidecars[scene_id]

    def person_mask(self, sc: dict, n: int, frame: np.ndarray) -> np.ndarray:
        """Person (u2netp saliency >= 128) on a card segment frame, used to exclude the person from the speck search."""
        return render_checks.product_alpha(frame) >= occ.PRODUCT_ALPHA_MIN

    # ------------------------------------------------------------------ decodes
    def y_frames(self) -> Iterator[tuple[int, np.ndarray]]:
        """Full-res Y plane of every master frame (bit-exact extractplanes=y)."""
        cmd = ["ffmpeg", "-v", "error", "-i", str(self.master), "-map", "0:v:0", "-vf", "extractplanes=y", "-f", "rawvideo",
               "-pix_fmt", "gray", "-"]
        for n, buf in enumerate(render_checks.stream_raw(cmd, self.width * self.height)):
            yield n, np.frombuffer(buf, np.uint8).reshape(self.height, self.width)

    def y_stats(self) -> dict:
        """One sequential Y decode -> per-frame out-of-range counts, min / max, full-range mean, and the 30 fps 270x480 hook proxy."""
        if "y_stats" in self.cache:
            return self.cache["y_stats"]
        import cv2
        t0 = time.monotonic()
        lo, hi, mn, mx, mean, proxy = [], [], [], [], [], []
        hook_n = int(round(render_checks.HOOK_WINDOW_S * self.fps))
        step = max(1, self.fps // render_checks.HOOK_PROXY_FPS)
        for n, y in self.y_frames():
            ymin = int(y.min())
            ymax = int(y.max())
            lo.append(int(np.count_nonzero(y < render_checks.LUMA_MIN)) if ymin < render_checks.LUMA_MIN else 0)
            hi.append(int(np.count_nonzero(y > render_checks.LUMA_MAX)) if ymax > render_checks.LUMA_MAX else 0)
            mn.append(ymin)
            mx.append(ymax)
            mean.append(float(render_checks.to_full_range(np.float32(y.mean()))))
            if n <= hook_n and n % step == 0:
                small = cv2.resize(y, render_checks.HOOK_PROXY_SIZE, interpolation=cv2.INTER_AREA)
                proxy.append((n, render_checks.to_full_range(small)))
        if abs(len(lo) - self.n_frames) > 0:
            raise RuntimeError(f"Y decode gave {len(lo)} frames, the probe counted {self.n_frames}")
        self.cache["y_stats"] = {"n_low": np.array(lo), "n_high": np.array(hi), "ymin": np.array(mn), "ymax": np.array(mx),
                                 "mean_full": np.array(mean, np.float64), "hook_proxy": proxy}
        self.timings["y_decode"] = round(time.monotonic() - t0, 3)
        return self.cache["y_stats"]

    def _select(self, path: Path, idx: Sequence[int], w: int, h: int) -> dict[int, np.ndarray]:
        """BGR frames `idx` (0-based frame numbers of `path`, 60 fps CFR) via an accurate seek + select (TV range, BT.709)."""
        import threading
        lock = self.cache.setdefault("_sel_lock", threading.Lock())
        cache_key = (str(path), w, h)
        want = sorted(set(int(i) for i in idx))
        with lock:
            fcache: dict[int, np.ndarray] = self.cache.setdefault("_sel_cache", {}).setdefault(cache_key, {})
            missing = [i for i in want if i not in fcache]
        fetched: dict[int, np.ndarray] = {}
        if len(missing) > 64:
            miss_set = set(missing)
            n_stop = max(missing) + 1
            vf = f"scale={w}:{h}:in_color_matrix=bt709:in_range=tv:out_range=pc:flags=area,format=bgr24"
            cmd = ["ffmpeg", "-v", "error", "-threads", "4", "-i", str(path), "-map", "0:v:0", "-vf", vf,
                   "-frames:v", str(n_stop), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
            for idx_f, raw_b in enumerate(render_checks.stream_raw(cmd, w * h * 3)):
                if idx_f in miss_set:
                    fetched[idx_f] = np.frombuffer(raw_b, np.uint8).reshape(h, w, 3)
            if len(fetched) != len(missing):
                raise RuntimeError(f"{path.name}: sequential decoded {len(fetched)} of {len(missing)} frames")
        else:
            for chunk in [missing[i:i + 48] for i in range(0, len(missing), 48)]:
                base = max(0, chunk[0] - 1)
                expr = "+".join(f"eq(n\\,{i - base})" for i in chunk)
                vf = f"select='{expr}',scale={w}:{h}:in_color_matrix=bt709:in_range=tv:out_range=pc:flags=area,format=bgr24"
                cmd = ["ffmpeg", "-v", "error", "-ss", f"{base / self.fps:.6f}", "-i", str(path), "-map", "0:v:0", "-vf", vf,
                       "-frames:v", str(len(chunk)), "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
                got = [np.frombuffer(b, np.uint8).reshape(h, w, 3) for b in render_checks.stream_raw(cmd, w * h * 3)]
                if len(got) != len(chunk):
                    raise RuntimeError(f"{path.name}: selected {len(got)} of {len(chunk)} frames {chunk[:4]}..")
                fetched.update(zip(chunk, got))
        with lock:
            fcache.update(fetched)
            return {i: fcache[i] for i in want}

    def sample_frames(self, idx: Sequence[int], half: bool = True) -> dict[int, np.ndarray]:
        """BGR master frames (540x960 when half, else full res)."""
        w, h = (self.width // 2, self.height // 2) if half else (self.width, self.height)
        return self._select(self.master, idx, w, h)

    def segment_frames(self, scene_id: str, idx: Sequence[int]) -> dict[int, np.ndarray]:
        """BGR full-res frames of a scene's cached segment at master frame numbers `idx` (grain-free, no plates)."""
        sc = next(s for s in self.scene_rows if s["id"] == scene_id)
        bad = [n for n in idx if not sc["f0"] <= n < sc["f1"]]
        if bad:
            raise ValueError(f"frames {bad[:4]} are outside scene {scene_id} ({sc['f0']}..{sc['f1'] - 1})")
        local = self._select(Path(sc["segment"]), [n - sc["f0"] for n in idx], self.width, self.height)
        return {n + sc["f0"]: f for n, f in local.items()}


# ============================================================================================ checks
def load_checks(track: str) -> list[Check]:
    """CHECKS of the three check modules that apply to `track`. A missing module is an internal error (fail closed)."""
    out: list[Check] = []
    for name in CHECK_MODULES:
        mod = importlib.import_module(name)
        out += [c for c in mod.CHECKS if track in c.tracks]
    return out


def _bad_value(f: Finding) -> bool:
    return any(v is not None and isinstance(v, float) and not math.isfinite(v) for v in (f.value, f.limit))


def run_checks(ctx: MasterContext, checks: list[Check], t_start: float, budget_s: float) -> tuple[list[Finding], list[str]]:
    """Every check fail-closed (M8) inside the budget (G0.budget). -> (findings, rules_run)."""
    findings: list[Finding] = []
    rules_run: list[str] = []
    for chk in checks:
        if time.monotonic() - t_start > budget_s:
            findings.append(rules_ledger.report("G0.budget", False, f"budget {budget_s} s exhausted before {chk.rules}",
                                                value=round(time.monotonic() - t_start, 2), limit=float(budget_s)))
            break
        t0 = time.monotonic()
        name = getattr(chk.fn, "__name__", repr(chk.fn))
        try:
            res = chk.fn(ctx)
            if not isinstance(res, list) or any(f is not None and not isinstance(f, Finding) for f in res):
                raise TypeError(f"{name} returned {type(res).__name__}, not list[Finding]")
            res = [f for f in res if f is not None]
            nan = [f for f in res if _bad_value(f)]
            if nan:
                raise ValueError(f"{name}: non-finite measurement in {nan[0].rule}: value {nan[0].value} limit {nan[0].limit}")
            findings += res
            rules_run += [r for r in chk.rules if r not in rules_run]
        except InputError:   # a missing / unbound gate input (e.g. no fonts_report): exit 2, never a pass
            raise
        except Exception as exc:   # M8: any failure inside a check is an error finding, never a pass
            findings.append(rules_ledger.report("M8.internal_error", False, f"{name} {chk.rules}: {type(exc).__name__}: {exc}"))
        ctx.timings[name] = round(time.monotonic() - t0, 3)
    elapsed = time.monotonic() - t_start
    if elapsed > budget_s and not any(f.rule == "G0.budget" for f in findings):
        findings.append(rules_ledger.report("G0.budget", False, f"master_gate took {elapsed:.1f} s > {budget_s} s",
                                            value=round(elapsed, 2), limit=float(budget_s)))
    return findings, rules_run


def gather_waivers(ctx: MasterContext, used: list[dict]) -> list[dict]:
    """waivers_used = the render manifest's + compile_summary.waivers_used + delivery_checks.implicit_waivers(ctx) (R9c offline),
    one row per (rule, flag, tool)."""
    rows = [dict(w) for w in used] + [dict(w) for w in ((ctx.compile_summary or {}).get("waivers_used") or [])]
    if "delivery_checks" in CHECK_MODULES:
        rows += importlib.import_module("delivery_checks").implicit_waivers(ctx)
    out: list[dict] = []
    for w in rows:
        if not isinstance(w, dict) or not w.get("rule") or not w.get("flag"):
            raise InputError(f"waiver row {w!r} needs rule and flag")
        row = {"rule": str(w["rule"]), "flag": str(w["flag"]), "tool": str(w.get("tool", ""))}
        if row not in out:
            out.append(row)
    return out


def _finding_row(f: Finding) -> dict:
    return {k: v for k, v in f.__dict__.items() if v is not None}


def _scripts_sha() -> dict[str, str]:
    return {p: sha256_file(SKILL_ROOT / p) for p in SCRIPTS_HASHED if (SKILL_ROOT / p).is_file()}


def _write_json(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    tmp.replace(path)


# ============================================================================================ run / publish
def run(master: Path, work: Path, track: str | None = None, publish: Path | None = None, waivers: Path | None = None,
        out_json: Path | None = None, budget_s: float | None = None, aroll: Path | None = None) -> tuple[dict, int]:
    """Gate one master -> (master_gate.json document, exit code). Never raises for a gate outcome.
    `track` is only an assertion (None = derive it); a value other than the derived track is exit 2. `budget_s` can lower the time
    budget, never raise it above BUDGET_S."""
    t_start = time.monotonic()
    master, work = Path(master), Path(work)
    out_json = Path(out_json) if out_json else work / "master_gate.json"
    budget = float(BUDGET_S) if budget_s is None else min(float(budget_s), float(BUDGET_S))
    doc: dict[str, Any] = {"verdict": "REJECTED", "exit": EXIT_INPUT, "master": str(master), "work": str(work.resolve()),
                           "track": track, "version": VERSION,
                           "rules_run": [], "rules_expected": [], "findings": [], "waivers_used": [], "waivers_approved": [], "timings_s": {},
                           "detectors": {}, "metrics": {}}
    try:
        derived = derive_track(master, work)
        if track is not None and track != derived:
            raise InputError(f"G0.binding: --track {track} but {master.name} is a Track {derived} master (provenance in {work}); "
                             "the track is derived from the render manifest / compile report, never chosen")
        track = derived
        doc["track"] = track
        ledger = rules_ledger.load()
        doc["ledger_sha256"] = ledger["_sha256"]
        manifest = render_manifest.read_and_verify(master)
        if manifest.get("track", "B") != track:
            raise InputError(f"G0.binding: render manifest track {manifest.get('track')!r} is not {track}")
        if track == "A":
            _, aroll = verify_track_a(master, work, manifest, aroll)
        doc["master_sha256"] = manifest["video_sha256"]
        used = list(manifest.get("waivers", []))
        approved = rules_ledger.load_approved_waivers(Path(waivers) if waivers else work / "waivers.json")
        doc["waivers_used"], doc["waivers_approved"] = used, approved
        if manifest.get("gear") != "master":
            unapproved = [w for w in used if (w["rule"], w["flag"]) not in {(a["rule"], a["flag"]) for a in approved}]
            if unapproved:   # a draft render with an escape flag: not deliverable, report the waiver first (R5a / M3)
                verdict, code = "WAIVED", EXIT_WAIVED
                doc.update(verdict=verdict, exit=code, error=f"draft render with unapproved waiver(s) {unapproved}")
                _write_json(out_json, doc)
                return doc, code
        probe = ffprobe(master)
        bad = binding_problems(probe, manifest)
        if bad:
            raise InputError("G0.binding: " + "; ".join(bad))
        ctx = MasterContext(master, work, track, manifest, probe, ledger, aroll)
    except InputError as exc:
        doc.update(exit=EXIT_INPUT, error=str(exc))
        _write_json(out_json, doc)
        return doc, EXIT_INPUT
    doc["timings_s"]["setup"] = round(time.monotonic() - t_start, 3)
    try:
        checks = load_checks(track)
    except Exception as exc:   # M8: a missing / broken check module fails closed
        checks = []
        pre = [rules_ledger.report("M8.internal_error", False, f"check modules {CHECK_MODULES}: {type(exc).__name__}: {exc}")]
    else:
        pre = []
    try:
        try:
            used = gather_waivers(ctx, used)
        except InputError:
            raise
        except Exception as exc:   # M8: an unreadable waiver source fails closed
            pre.append(rules_ledger.report("M8.internal_error", False, f"waiver collection: {type(exc).__name__}: {exc}"))
        doc["waivers_used"] = used
        findings, rules_run = run_checks(ctx, checks, t_start, budget)
    except InputError as exc:
        doc.update(exit=EXIT_INPUT, error=str(exc), timings_s={**doc["timings_s"], **ctx.timings})
        _write_json(out_json, doc)
        return doc, EXIT_INPUT
    findings = pre + findings
    if CHECK_MODULES == CANONICAL_CHECK_MODULES:   # breach 2: a ledger rule whose Check was dropped is an error, not a smaller gate
        findings += [rules_ledger.report("M8.internal_error", False, f"ledger rule {r} (track {track}) did not run: its Check is "
                                         "missing from the check modules") for r in coverage_gap(ledger, track, rules_run)]
    rules_run = ["G0.binding", "G0.budget", "M8.gate_fail_closed"] + [r for r in rules_run if r not in ("G0.binding", "G0.budget")]
    verdict, code = rules_ledger.verdict(findings, used, approved)
    ctx.timings["total"] = round(time.monotonic() - t_start, 3)
    doc.update(verdict=verdict, exit=code, rules_run=rules_run, rules_expected=expected_rules(ledger, track), findings=[_finding_row(f) for f in findings],
               timings_s={**doc["timings_s"], **ctx.timings}, detectors=_detector_shas(ctx.detectors), metrics=ctx.metrics,
               scripts_sha256=_scripts_sha())
    _write_json(out_json, doc)
    _log(f"{verdict} (exit {code}): {len(findings)} finding(s), {len(rules_run)} rules run, {ctx.timings['total']} s")
    if publish is not None:
        if code != EXIT_OK or verdict not in PASS_VERDICTS:
            _log(f"--publish refused: verdict {verdict}; nothing written to {publish}")
            return doc, code
        try:
            doc["published"] = publish_master(master, Path(publish), doc)
        except InputError as exc:
            doc.update(exit=EXIT_INPUT, error=f"publish: {exc}")
            _write_json(out_json, doc)
            return doc, EXIT_INPUT
        _write_json(out_json, doc)
    return doc, code


_PLACEHOLDER_TEXT_RE = re.compile(r"Điểm\s+nhấn\s*\d+", re.I)


def _check_placeholder_text(spec: Path | None) -> list[str]:
    """Hard-fail if scene_graph.v9.json still contains fabricated placeholder overlays ('Điểm nhấn 1..N')."""
    if spec is None or not Path(spec).is_file():
        return []
    try:
        raw = Path(spec).read_text(encoding="utf-8")
    except OSError:
        return []
    hits = sorted(set(_PLACEHOLDER_TEXT_RE.findall(raw)))
    return hits


def finalize_track_a(master: Path, work: Path, *, tool: str, spec: Path, mix_wav: Path, aroll: Path, input_path: Path | None,
                     gear: str, width: int, height: int, fps: int, waivers: list[dict], fcproj: Path | None = None) -> tuple[dict, int]:
    """What a Track A engine (scene_graph_compiler, auto_dviet_director) calls once its master is final: write the provenance
    (render_manifest.write_track_a) and gate the master as Track A. -> (master_gate.json document, exit code); the master is
    deliverable only when the code is 0."""
    placeholders = _check_placeholder_text(spec)
    render_manifest.write_track_a(master, work, tool=tool, spec=spec, mix_wav=mix_wav, aroll=aroll, input_path=input_path, gear=gear,
                                  width=width, height=height, fps=fps, waivers=waivers, fcproj=fcproj)
    doc, code = run(Path(master), Path(work), "A", aroll=Path(input_path) if input_path else Path(aroll))
    if placeholders:
        doc["verdict"] = "REJECTED"
        doc["exit"] = EXIT_REJECTED
        doc["error"] = f"placeholder_text_forbidden: found {placeholders[:5]} in {Path(spec).name}"
        _write_json(Path(work) / "master_gate.json", doc)
        return doc, EXIT_REJECTED
    return doc, code


def _detector_shas(d: dict[str, str]) -> dict[str, str]:
    return {f"{k}_sha256": sha256_file(Path(v)) for k, v in d.items() if Path(v).is_file()}


def publish_master(master: Path, dest: Path, doc: dict) -> dict:
    """Stream-copy `master` into dest with every metadata tag stripped, re-hash, re-check the binding probe, write
    dest/<name>.verdict.json. -> {path, sha256, verdict_json}."""
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / master.name
    tmp = dest / f".{master.stem}.publish.tmp.mp4"
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(master), "-map", "0", "-c", "copy", "-map_metadata", "-1", "-map_chapters", "-1",
           "-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact", "-movflags", "+faststart", str(tmp)]
    try:
        pr = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=PUBLISH_TIMEOUT_S)
        if pr.returncode != 0:
            raise InputError(f"metadata strip failed: {pr.stderr.strip()[-300:]}")
        bad = binding_problems(ffprobe(tmp))
        if bad:
            raise InputError("the stripped copy no longer binds: " + "; ".join(bad))
        tmp.replace(out)
    except subprocess.TimeoutExpired as exc:
        raise InputError(f"metadata strip timed out after {PUBLISH_TIMEOUT_S} s") from exc
    finally:
        tmp.unlink(missing_ok=True)
    sha = sha256_file(out)
    verdict = {k: doc.get(k) for k in ("verdict", "exit", "master_sha256", "ledger_sha256", "track", "rules_run", "findings",
                                        "waivers_used", "waivers_approved", "scripts_sha256", "version")}
    verdict.update(published_sha256=sha, published=str(out), master=str(Path(master).resolve()), work=doc.get("work"))
    vj = out.with_name(out.name + ".verdict.json")
    _write_json(vj, verdict)
    _log(f"published {out} (sha256 {sha[:12]}..)")
    return {"path": str(out), "sha256": sha, "verdict_json": str(vj)}


def stream_hashes(path: Path) -> str:
    """Packet sha256 of every stream (ffmpeg streamhash over a stream copy): a master and its metadata-stripped published copy agree."""
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-map", "0", "-c", "copy", "-f", "streamhash", "-hash", "sha256", "-"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=PUBLISH_TIMEOUT_S)
    except subprocess.TimeoutExpired as exc:
        raise InputError(f"stream hash of {path.name} timed out after {PUBLISH_TIMEOUT_S} s") from exc
    if r.returncode != 0 or not r.stdout.strip():
        raise InputError(f"cannot hash the streams of {path.name}: {r.stderr.strip()[-300:]}")
    return r.stdout.strip()


def verify_published(path: Path) -> tuple[dict, int]:
    """A published master against its verdict.json (breach 3: the JSON is producer-written, so it is never trusted). Exit 2 on a
    missing verdict, a sha256 mismatch, a verdict that names no gated master / work folder, a published file that is not a stream
    copy of that master, or a verdict.json that disagrees with the recomputed one. The verdict is recomputed by re-running the gate
    (`run`, report to a temp file) on the master and work folder it names; a recomputed exit other than 0 is returned as is."""
    path = Path(path)
    vj = path.with_name(path.name + ".verdict.json")
    try:
        v = _read_json(vj, "verdict.json")
        sha = sha256_file(path)
    except InputError as exc:
        return {"ok": False, "error": str(exc)}, EXIT_INPUT
    if not isinstance(v, dict) or sha != v.get("published_sha256"):
        return {"ok": False, "error": f"{path.name} sha256 {sha[:12]}.. != verdict {str((v or {}).get('published_sha256'))[:12]}.. "
                                      "(changed after publish)"}, EXIT_INPUT
    master, work = Path(str(v.get("master") or "")), Path(str(v.get("work") or ""))
    if not v.get("master") or not v.get("work") or not master.is_file() or not work.is_dir():
        return {"ok": False, "error": f"verdict.json names no gated master / work folder ({v.get('master')!r}, {v.get('work')!r}): "
                                      "the verdict cannot be recomputed, a hand-written verdict proves nothing"}, EXIT_INPUT
    with tempfile.TemporaryDirectory(prefix="pfd_verify_") as td:
        doc, code = run(master, work, v.get("track"), out_json=Path(td) / "master_gate.json")
    if code != EXIT_OK or doc.get("verdict") not in PASS_VERDICTS:
        return {"ok": False, "error": f"recomputed verdict {doc.get('verdict')} (exit {code}; verdict.json claims {v.get('verdict')}): "
                                      f"{doc.get('error') or [f.get('rule') for f in doc.get('findings', [])][:8]}"}, code or EXIT_REJECTED
    claimed = {k: v.get(k) for k in ("verdict", "exit", "master_sha256", "track", "rules_run")}
    got = {k: doc.get(k) for k in claimed}
    if claimed != got:
        return {"ok": False, "error": f"verdict.json {claimed} disagrees with the recomputed verdict {got}"}, EXIT_INPUT
    try:
        same = stream_hashes(path) == stream_hashes(master)
    except InputError as exc:
        return {"ok": False, "error": str(exc)}, EXIT_INPUT
    if not same:
        return {"ok": False, "error": f"{path.name} is not a stream copy of the gated master {master.name}"}, EXIT_INPUT
    return {"ok": True, "verdict": doc["verdict"], "sha256": sha, "master_sha256": doc.get("master_sha256")}, EXIT_OK


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="master_gate.py", description=f"master_gate v{VERSION}: the final gate of a Look S master "
                                 "(exit 0 VERIFIED / DONE_WITH_CONCERNS, 1 REJECTED, 2 input / binding, 3 WAIVED).")
    ap.add_argument("--master", type=Path, help="the master MP4 look_s_render --master wrote (with its .render.json)")
    ap.add_argument("--work", type=Path, help="the look_s_render work folder (gate inputs in WORK/gate/)")
    ap.add_argument("--track", choices=("A", "B"), default=None,
                    help="assert the track (derived from the render manifest / compile report; a mismatch is exit 2)")
    ap.add_argument("--aroll", type=Path, help="Track A: the A-roll the master was compiled from (R9a zero voice loss)")
    ap.add_argument("--publish", type=Path, help="copy the master here (metadata stripped) with <name>.verdict.json, only on exit 0")
    ap.add_argument("--waivers", type=Path, help="user-authored waivers.json (default WORK/waivers.json)")
    ap.add_argument("--json-out", type=Path, help="gate report path (default WORK/master_gate.json)")
    ap.add_argument("--verify-published", type=Path, metavar="FILE", help="check a published master against its verdict.json")
    args = ap.parse_args(argv)
    if args.verify_published:
        doc, code = verify_published(args.verify_published)
    elif args.master and args.work:
        doc, code = run(args.master, args.work, args.track, args.publish, args.waivers, args.json_out, aroll=args.aroll)
    else:
        ap.error("--master and --work are required (or --verify-published FILE)")
    print(json.dumps(doc, ensure_ascii=False, indent=1, default=str))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
