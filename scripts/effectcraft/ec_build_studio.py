#!/usr/bin/env python3
"""ec_build_studio.py — Build 60fps 3D/Glow EffectCraft (.ecproj) projects for OPA EffectCraft Studio.

Automatically bundles:
  1. Injected `__STUDIO_SKILL_DIR__` constant (for 100% portable `SAAS.skillAsset(...)` paths)
  2. `ec_saas_lib.jsx` (v2.0 core foundation)
  3. `ec_studio_ext.jsx` (v3.0 3D Perspective, Halo Ring, Spotlight Grid, Orbit, Selection Kinetic)
  4. User scene JSX script

Runs headlessly on isolated display `:93` so the desktop GUI `:0` is never interrupted.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
DEFAULT_BASE_LIB = SCRIPT_DIR / "ec_saas_lib.jsx"
DEFAULT_EXT_LIB = SCRIPT_DIR / "ec_studio_ext.jsx"

BIN_DIR = Path(os.environ.get("CRAFT_BIN_DIR", str(Path.home() / ".local/bin")))
DEFAULT_DISPLAY = os.environ.get("CRAFT_DISPLAY", ":93")
_START_TIMEOUT_S = 60


class CraftError(RuntimeError):
    """EffectCraft control error."""


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _ensure_display(display: str = DEFAULT_DISPLAY) -> str:
    disp_num = display.lstrip(":")
    sock_path = Path(f"/tmp/.X11-unix/X{disp_num}")
    if sock_path.exists():
        return display
    server = os.environ.get("CRAFT_X_SERVER") or (
        "Xephyr" if shutil.which("Xephyr") else "Xvfb"
    )
    if not shutil.which(server):
        raise CraftError(f"no X server on {display} and {server} is not installed")
    if server == "Xephyr":
        cmd = ["setsid", server, display, "-screen", "1280x800", "-ac", "-title", "ec-studio"]
    else:
        cmd = ["setsid", server, display, "-screen", "0", "1280x800x24", "-ac"]
    subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    for _ in range(50):
        if sock_path.exists():
            return display
        time.sleep(0.1)
    raise CraftError(f"{server} did not start on {display}")


class Craft:
    """Standalone EffectCraft TCP control client."""

    def __init__(self, workdir: Path, display: str | None = None):
        self.workdir = workdir
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.display = _ensure_display(display or DEFAULT_DISPLAY)
        self.port = _free_port()
        self.token = secrets.token_hex(32)
        env = {
            **os.environ,
            "DISPLAY": self.display,
            "EFFECTCRAFT_CONTROL_TOKEN": self.token,
            "XDG_CONFIG_HOME": str(self.workdir / "ecconfig"),
        }
        bin_path = BIN_DIR / "effectcraft"
        if not bin_path.is_file():
            found = shutil.which("effectcraft")
            if not found:
                raise CraftError(f"effectcraft binary not found at {bin_path} or in PATH")
            bin_path = Path(found)
        cmd = [str(bin_path), "--control", str(self.port)]
        self.log = self.workdir / "effectcraft.log"
        self._log_fp = open(self.log, "w", encoding="utf-8")
        self.proc = subprocess.Popen(
            cmd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=self._log_fp,
            stderr=subprocess.STDOUT,
        )
        self.sock = self._connect()
        self.reader = self.sock.makefile("r", encoding="utf-8")
        self._id = 0

    def _connect(self) -> socket.socket:
        deadline = time.monotonic() + _START_TIMEOUT_S
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise CraftError(f"effectcraft exited at start — see {self.log}")
            try:
                return socket.create_connection(("127.0.0.1", self.port), timeout=900)
            except OSError:
                time.sleep(0.3)
        self.proc.kill()
        raise CraftError(f"effectcraft control port {self.port} did not open — see {self.log}")

    def rpc(self, method: str, params: dict | None = None) -> Any:
        self._id += 1
        msg: dict[str, Any] = {"id": self._id, "token": self.token, "method": method}
        if params is not None:
            msg["params"] = params
        self.sock.sendall((json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))
        line = self.reader.readline()
        if not line:
            raise CraftError(f"effectcraft closed control connection during {method} — see {self.log}")
        reply = json.loads(line)
        if not reply.get("ok"):
            raise CraftError(f"effectcraft {method}: {reply.get('error')}")
        return reply.get("result")

    def cmd(self, command: str, params: dict | None = None) -> Any:
        return self.rpc("engine.execute", {"command": command, "params": params or {}})

    def close(self) -> None:
        for fn in (
            lambda: self.cmd("app.quit"),
            lambda: self.proc.wait(timeout=8),
        ):
            try:
                fn()
            except Exception:
                sys.stderr.write("[ec_build_studio] ignored exception at line 148\n")
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        for closer in (self.sock.close, self._log_fp.close):
            try:
                closer()
            except Exception:
                sys.stderr.write("[ec_build_studio] ignored exception at line 159\n")

    def __enter__(self) -> "Craft":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


def parse_qa_frames(raw: str | None) -> list[float]:
    if not raw or not raw.strip():
        return []
    return [float(t.strip()) for t in raw.split(",") if t.strip()]


def build_contact_sheet(frames: list[Path], out_png: Path) -> tuple[bool, str | None]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False, "ffmpeg not found in PATH"
    existing = [p for p in frames if p.is_file()]
    if not existing:
        return False, "no QA frames found"
    n = len(existing)
    cols = n if n <= 3 else (3 if n <= 9 else 4)
    rows = math.ceil(n / cols)
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
    for p in existing:
        cmd += ["-i", str(p)]
    scale_inputs = "".join(f"[{i}:v]scale=640:-2[v{i}];" for i in range(n))
    concat_inputs = "".join(f"[v{i}]" for i in range(n))
    fc = f"{scale_inputs}{concat_inputs}concat=n={n}:v=1:a=0,tile={cols}x{rows}:padding=8:margin=8:color=0x0F172A[out]"
    cmd += ["-filter_complex", fc, "-map", "[out]", "-frames:v", "1", str(out_png)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    if proc.returncode != 0 or not out_png.is_file():
        return False, proc.stderr.strip() or str(proc.returncode)
    return True, None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build 60fps 3D EffectCraft (.ecproj) scenes for OPA EffectCraft Studio.")
    ap.add_argument("scene_jsx", help="Path to scene JSX script")
    ap.add_argument("--out", required=True, help="Output .ecproj path")
    ap.add_argument("--qa-frames", default="", help='Comma-separated timestamps in seconds (e.g. "0.8,2.5,5.0,8.5,12.0,16.5")')
    ap.add_argument("--qa-scale", type=float, default=0.5, help="QA frame scale factor (default: 0.5)")
    ap.add_argument("--comp", default="MAIN", help='Main composition name (default: "MAIN")')
    ap.add_argument("--render", default=None, help="Optional output .mp4 path")
    ap.add_argument("--open", dest="open_gui", action="store_true", help="Open .ecproj on DISPLAY=:0 after build")
    ap.add_argument("--display", default=None, help=f"Headless X display (default: {DEFAULT_DISPLAY})")
    args = ap.parse_args(argv)

    scene_path = Path(args.scene_jsx).resolve()
    out_path = Path(args.out).resolve()
    qa_times = parse_qa_frames(args.qa_frames)
    render_path = Path(args.render).resolve() if args.render else None
    workdir = Path(tempfile.mkdtemp(prefix="ec_studio_"))

    skill_dir_js = json.dumps(str(SKILL_DIR.as_posix()))
    bundle_parts = [
        f"var __STUDIO_SKILL_DIR__ = {skill_dir_js};\n",
        f"// === BASE LIB ===\n{DEFAULT_BASE_LIB.read_text(encoding='utf-8')}\n",
        f"// === STUDIO EXT v3.0 ===\n{DEFAULT_EXT_LIB.read_text(encoding='utf-8')}\n",
        f"// === SCENE: {scene_path.name} ===\n{scene_path.read_text(encoding='utf-8')}\n",
    ]
    bundle_code = "\n".join(bundle_parts)
    (workdir / "_bundle.jsx").write_text(bundle_code, encoding="utf-8")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    report: dict[str, Any] = {"ok": False, "project": str(out_path), "qa_frames": [], "warnings": []}
    try:
        with Craft(workdir / "ec", display=args.display) as app:
            app.cmd("file.newProject", {})
            res = app.cmd("script.run", {"code": bundle_code, "name": scene_path.name})
            report["script_result"] = (res or {}).get("result")
            if not res or not res.get("ok"):
                err = (res or {}).get("error") or {}
                raise CraftError(f"script.run failed: {err.get('message')} (line {err.get('line')})")

            app.cmd("file.saveAs", {"path": str(out_path)})

            if qa_times or render_path:
                app.cmd("comp.open", {"comp": args.comp})

            if qa_times:
                qa_dir = out_path.parent / "qa_frames"
                qa_dir.mkdir(parents=True, exist_ok=True)
                fps: list[Path] = []
                for idx, t in enumerate(qa_times, 1):
                    fp = qa_dir / f"qa_{idx:02d}_{t:06.2f}s.png"
                    app.cmd("comp.saveFrameAs", {"path": str(fp), "time": t, "scale": args.qa_scale})
                    fps.append(fp)
                report["qa_frames"] = [str(p) for p in fps]
                sheet_path = out_path.parent / "qa_contact_sheet.png"
                ok_s, warn_s = build_contact_sheet(fps, sheet_path)
                if ok_s:
                    report["qa_contact_sheet"] = str(sheet_path)
                elif warn_s:
                    report["warnings"].append(warn_s)

            if render_path:
                render_path.parent.mkdir(parents=True, exist_ok=True)
                app.cmd("renderQueue.add", {"comp": args.comp, "format": "h264", "output": str(render_path)})
                app.cmd("renderQueue.render", {"wait": True})
                report["rendered_mp4"] = str(render_path)

        report["ok"] = True
        shutil.rmtree(workdir, ignore_errors=True)
    except Exception as e:
        report["error"] = str(e)
        report["workdir"] = str(workdir)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1

    if args.open_gui:
        bin_path = BIN_DIR / "effectcraft"
        env = {**os.environ, "DISPLAY": ":0"}
        env.pop("EFFECTCRAFT_CONTROL_TOKEN", None)
        subprocess.Popen([str(bin_path), str(out_path)], env=env, start_new_session=True)
        report["opened_gui"] = True

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
