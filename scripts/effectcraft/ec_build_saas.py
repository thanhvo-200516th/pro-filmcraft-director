#!/usr/bin/env python3
"""ec_build_saas.py — Build native EffectCraft (.ecproj) SaaS motion projects from JSX scripts.

Drives EffectCraft 0.17.0 via its localhost TCP control port on an isolated Xephyr/Xvfb
display (default DISPLAY=:93, isolated XDG_CONFIG_HOME) so the user's open EffectCraft GUI
window on :0 is never disturbed.

Usage:
    python3 ec_build_saas.py scene.jsx --out /abs/path/out.ecproj
    python3 ec_build_saas.py scene.jsx --out /abs/path/out.ecproj \\
        --qa-frames "1.2,4.5,5.6,8.2,11.0" --comp "MAIN"
    python3 ec_build_saas.py scene.jsx --out /abs/path/out.ecproj \\
        --render /abs/path/out.mp4 --open

Stdlib only (Python 3.9+). Uses craftctl.py from opa-video-studio if available,
with a built-in standalone fallback.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Import Craft / CraftError from opa-video-studio if present, else fallback
# ---------------------------------------------------------------------------

_CRAFTCTL_DIR = Path(
    os.environ.get(
        "CRAFTCTL_DIR",
        str(Path(__file__).resolve().parent.parent / "vendor" / "ovs_core" / "scripts" / "apps" / "craft-handoff" / "tools"),
    )
).expanduser()
_USING_FALLBACK = False

if (_CRAFTCTL_DIR / "craftctl.py").is_file():
    sys.path.insert(0, str(_CRAFTCTL_DIR))
    try:
        from craftctl import BIN_DIR, DEFAULT_DISPLAY, Craft, CraftError  # type: ignore
    except Exception:
        _USING_FALLBACK = True
else:
    _USING_FALLBACK = True

if _USING_FALLBACK:
    BIN_DIR = Path(os.environ.get("CRAFT_BIN_DIR", str(Path.home() / ".local/bin")))
    DEFAULT_DISPLAY = os.environ.get("CRAFT_DISPLAY", ":93")
    _START_TIMEOUT_S = 60

    class CraftError(RuntimeError):
        """The app answered ok=false, or could not be started."""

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
            cmd = ["setsid", server, display, "-screen", "1280x800", "-ac", "-title", "ec-saas"]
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

    class Craft:  # type: ignore[no-redef]
        """Minimal standalone EffectCraft TCP control client."""

        def __init__(
            self,
            app: str,
            workdir: str | Path,
            display: str | None = None,
            args: tuple[str, ...] = (),
            isolate_config: bool = True,
        ):
            if app not in ("filmcraft", "effectcraft"):
                raise CraftError(f"unknown app {app!r}")
            self.app = app
            self.workdir = Path(workdir)
            self.workdir.mkdir(parents=True, exist_ok=True)
            self.display = _ensure_display(display or DEFAULT_DISPLAY)
            self.port = _free_port()
            self.token = secrets.token_hex(32)
            env = {
                **os.environ,
                "DISPLAY": self.display,
                f"{app.upper()}_CONTROL_TOKEN": self.token,
            }
            bin_path = BIN_DIR / app
            if not bin_path.is_file():
                found = shutil.which(app)
                if found:
                    bin_path = Path(found)
                else:
                    raise CraftError(f"{app} binary not found at {bin_path} or in PATH")
            cmd = [str(bin_path), "--control", str(self.port)]
            if app == "effectcraft" and isolate_config:
                env["XDG_CONFIG_HOME"] = str(self.workdir / "ecconfig")
            cmd += list(args)
            self.log = self.workdir / f"{app}.log"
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
                    raise CraftError(f"{self.app} exited at start — see {self.log}")
                try:
                    return socket.create_connection(("127.0.0.1", self.port), timeout=900)
                except OSError:
                    time.sleep(0.3)
            self.proc.kill()
            raise CraftError(f"{self.app} control port {self.port} did not open — see {self.log}")

        def rpc(self, method: str, params: dict | None = None) -> Any:
            self._id += 1
            msg: dict[str, Any] = {"id": self._id, "token": self.token, "method": method}
            if params is not None:
                msg["params"] = params
            self.sock.sendall((json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))
            line = self.reader.readline()
            if not line:
                raise CraftError(
                    f"{self.app} closed the control connection during {method} — see {self.log}"
                )
            reply = json.loads(line)
            if not reply.get("ok"):
                raise CraftError(f"{self.app} {method}: {reply.get('error')}")
            return reply.get("result")

        def cmd(self, command: str, params: dict | None = None) -> Any:
            return self.rpc("engine.execute", {"command": command, "params": params or {}})

        def close(self) -> None:
            try:
                self.cmd("app.quit")
            except Exception:
                sys.stderr.write("[ec_build_saas] ignored exception at line 179\n")
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            try:
                self.sock.close()
            except Exception:
                sys.stderr.write("[ec_build_saas] ignored exception at line 191\n")
            try:
                self._log_fp.close()
            except Exception:
                sys.stderr.write("[ec_build_saas] ignored exception at line 195\n")

        def __enter__(self) -> "Craft":
            return self

        def __exit__(self, *exc: Any) -> None:
            self.close()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_LIB = SCRIPT_DIR / "ec_saas_lib.jsx"


def parse_qa_frames(raw: str | None) -> list[float]:
    if not raw or not raw.strip():
        return []
    times: list[float] = []
    for token in raw.split(","):
        token = token.strip()
        if not token:
            continue
        val = float(token)
        if val < 0:
            raise ValueError(f"QA frame timestamp must be >= 0, got {val}")
        times.append(val)
    return times


def build_contact_sheet(frames: list[Path], out_png: Path) -> tuple[bool, str | None]:
    """Composite QA frame PNGs into a single contact sheet using ffmpeg."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False, "ffmpeg not found in PATH; skipped contact sheet generation"
    existing = [p for p in frames if p.is_file()]
    if not existing:
        return False, "no QA frame PNGs found to composite"

    n = len(existing)
    if n <= 3:
        cols, rows = n, 1
    elif n <= 6:
        cols, rows = 3, 2
    elif n <= 9:
        cols, rows = 3, 3
    else:
        cols = 4
        rows = math.ceil(n / cols)

    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
    for p in existing:
        cmd += ["-i", str(p)]

    scale_inputs = "".join(f"[{i}:v]scale=640:-2[v{i}];" for i in range(n))
    concat_inputs = "".join(f"[v{i}]" for i in range(n))
    filter_complex = (
        f"{scale_inputs}"
        f"{concat_inputs}concat=n={n}:v=1:a=0,"
        f"tile={cols}x{rows}:padding=8:margin=8:color=0x18181B[out]"
    )
    cmd += ["-filter_complex", filter_complex, "-map", "[out]", "-frames:v", "1", str(out_png)]

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    if proc.returncode != 0 or not out_png.is_file():
        return False, f"ffmpeg contact sheet failed: {proc.stderr.strip() or proc.returncode}"
    return True, None


def open_in_gui(ecproj_path: Path, display: str = ":0") -> tuple[bool, str | None]:
    """Launch EffectCraft GUI on desktop display (:0) with the built .ecproj."""
    bin_path = BIN_DIR / "effectcraft"
    if not bin_path.is_file():
        found = shutil.which("effectcraft")
        if not found:
            return False, f"effectcraft binary not found at {bin_path} or in PATH"
        bin_path = Path(found)
    env = {**os.environ, "DISPLAY": display}
    # Ensure user's normal XDG_CONFIG_HOME is used for the interactive GUI
    env.pop("EFFECTCRAFT_CONTROL_TOKEN", None)
    subprocess.Popen(
        [str(bin_path), str(ecproj_path)],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return True, None


def resolve_comp_and_open(app: Craft, comp_name: str, warnings: list[str]) -> str:
    """Open the requested composition; if not found by name, fall back to active/first comp."""
    try:
        app.cmd("comp.open", {"comp": comp_name})
        return comp_name
    except CraftError as e:
        # Query existing compositions via script.run so we can give a helpful fallback or error
        probe_code = """
        (function() {
            var comps = [];
            for (var i = 1; i <= app.project.numItems; i++) {
                var it = app.project.item(i);
                if (it && typeof CompItem !== "undefined" && it instanceof CompItem) {
                    comps.push(it.name);
                } else if (it && it.typeName === "Composition") {
                    comps.push(it.name);
                }
            }
            var active = (app.project.activeItem && app.project.activeItem.name) ? app.project.activeItem.name : null;
            return JSON.stringify({comps: comps, active: active});
        })();
        """
        try:
            res = app.cmd("script.run", {"code": probe_code, "name": "probe_comps"})
            if res and res.get("ok") and res.get("result"):
                info = json.loads(res["result"])
                fallback = info.get("active") or (info["comps"][0] if info.get("comps") else None)
                if fallback:
                    app.cmd("comp.open", {"comp": fallback})
                    warnings.append(
                        f"comp {comp_name!r} not found (available: {info.get('comps')}); "
                        f"opened {fallback!r} instead"
                    )
                    return str(fallback)
        except Exception:
            sys.stderr.write("[ec_build_saas] ignored exception at line 323\n")
        raise CraftError(f"failed to open composition {comp_name!r}: {e}") from e


def tail_file(path: Path, lines: int = 30) -> str | None:
    if not path.is_file():
        return None
    try:
        text = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(text[-lines:])
    except OSError:
        sys.stderr.write("[ec_build_saas] ignored exception at line 334\n")
        return None


# ---------------------------------------------------------------------------
# WASM Plugin Discovery & Isolated Config Injection
# ---------------------------------------------------------------------------


def resolve_wasm_plugins_dir() -> Path | None:
    """Locate EffectCraft WASM Plug-ins directory via EFFECTCRAFT_PLUGINS_DIR or ~/.config/effectcraft/Plug-ins."""
    env_dir = os.environ.get("EFFECTCRAFT_PLUGINS_DIR", "").strip()
    if env_dir:
        cand = Path(env_dir).expanduser().resolve()
        if cand.is_dir():
            return cand
    default_dir = (Path.home() / ".config" / "effectcraft" / "Plug-ins").resolve()
    if default_dir.is_dir():
        return default_dir
    return None


def prepare_isolated_plugins(
    ec_workdir: Path,
    plugins_dir: Path | None = None,
    warnings: list[str] | None = None,
) -> Path | None:
    """Symlink host Plug-ins into isolated XDG_CONFIG_HOME (ec_workdir/ecconfig/effectcraft/Plug-ins)."""
    resolved = plugins_dir.resolve() if plugins_dir is not None else resolve_wasm_plugins_dir()
    if resolved is None or not resolved.is_dir():
        return None

    target = ec_workdir / "ecconfig" / "effectcraft" / "Plug-ins"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_symlink():
            if target.resolve() != resolved:
                target.unlink()
                target.symlink_to(resolved, target_is_directory=True)
        elif target.exists():
            if target.is_dir() and not any(target.iterdir()):
                target.rmdir()
                target.symlink_to(resolved, target_is_directory=True)
        else:
            target.symlink_to(resolved, target_is_directory=True)
    except OSError as exc:
        if warnings is not None:
            warnings.append(f"failed to symlink WASM Plug-ins ({resolved} -> {target}): {exc}")
    return resolved


def load_wasm_plugins(
    app: Craft,
    plugins_dir: Path | None,
    warnings: list[str] | None = None,
) -> list[Any]:
    """Explicitly load WASM plugins via RPC and return the list from effect.plugins.list."""
    if plugins_dir is not None and plugins_dir.is_dir():
        try:
            app.cmd("effect.plugins.load", {"folder": str(plugins_dir)})
        except Exception as exc:
            if warnings is not None:
                warnings.append(f"effect.plugins.load({plugins_dir}) warning: {exc}")

    try:
        listed = app.cmd("effect.plugins.list", {})
        if isinstance(listed, list):
            return listed
        if isinstance(listed, dict):
            for key in ("plugins", "items", "list"):
                val = listed.get(key)
                if isinstance(val, list):
                    return val
            return [listed] if listed else []
    except Exception as exc:
        if warnings is not None:
            warnings.append(f"effect.plugins.list warning: {exc}")
    return []


# ---------------------------------------------------------------------------
# Auto Per-Scene QA Timestamp Extraction (--qa-per-scene)
# ---------------------------------------------------------------------------


def _parse_scene_span(item: Any) -> tuple[float, float] | None:
    if not isinstance(item, dict):
        return None
    start: float | None = None
    for k in ("start", "t_start", "t0", "in", "begin"):
        if item.get(k) is not None:
            try:
                start = float(item[k])
                break
            except (TypeError, ValueError):
                sys.stderr.write("[ec_build_saas] ignored exception at line 428\n")
    if start is None:
        return None

    end: float | None = None
    for k in ("end", "t_end", "t1", "out"):
        if item.get(k) is not None:
            try:
                end = float(item[k])
                break
            except (TypeError, ValueError):
                sys.stderr.write("[ec_build_saas] ignored exception at line 439\n")
    if end is None:
        for k in ("duration", "dur"):
            if item.get(k) is not None:
                try:
                    end = start + float(item[k])
                    break
                except (TypeError, ValueError):
                    sys.stderr.write("[ec_build_saas] ignored exception at line 447\n")
    if end is None or end <= start:
        return None
    return start, end


def _extract_scenes_from_script_result(script_result: Any) -> list[dict[str, Any]]:
    data = script_result
    if isinstance(data, str):
        raw = data.strip()
        if not raw:
            return []
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            # Handle result string with trailing/leading log lines by locating JSON object
            m = re.search(r"\{[\s\S]*\}", raw)
            if not m:
                return []
            try:
                data = json.loads(m.group(0))
            except json.JSONDecodeError:
                return []
    if isinstance(data, dict) and isinstance(data.get("scenes"), list):
        return [s for s in data["scenes"] if isinstance(s, dict)]
    if isinstance(data, list):
        return [s for s in data if isinstance(s, dict)]
    return []


def _extract_scenes_from_vo_timeline(vo_timeline_jsx: Path | None) -> list[dict[str, Any]]:
    if vo_timeline_jsx is None or not vo_timeline_jsx.is_file():
        return []
    try:
        text = vo_timeline_jsx.read_text(encoding="utf-8")
    except OSError:
        return []
    m = re.search(r"\bVO_TIMELINE\b\s*=\s*", text)
    if not m:
        return []
    start_idx = text.find("{", m.end())
    if start_idx == -1:
        return []
    try:
        obj, _ = json.JSONDecoder().raw_decode(text, start_idx)
    except json.JSONDecodeError:
        return []
    if isinstance(obj, dict) and isinstance(obj.get("scenes"), list):
        return [s for s in obj["scenes"] if isinstance(s, dict)]
    return []


def compute_qa_times_for_scenes(scenes: list[dict[str, Any]]) -> list[float]:
    """Generate mid-action + settle QA timestamps (in seconds) for each scene entry."""
    times: list[float] = []
    for sc in scenes:
        if not isinstance(sc, dict):
            continue
        # Respect explicit per-scene timestamps if provided by SAAS.registerScene
        explicit = sc.get("qa_times") or sc.get("qa_frames")
        if isinstance(explicit, list) and explicit:
            for v in explicit:
                try:
                    fv = round(float(v), 2)
                    if fv >= 0:
                        times.append(fv)
                except (TypeError, ValueError):
                    sys.stderr.write("[ec_build_saas] ignored exception at line 514\n")
            continue

        if sc.get("mid") is not None or sc.get("settle") is not None:
            for k in ("mid", "settle"):
                if sc.get(k) is not None:
                    try:
                        fv = round(float(sc[k]), 2)
                        if fv >= 0:
                            times.append(fv)
                    except (TypeError, ValueError):
                        sys.stderr.write("[ec_build_saas] ignored exception at line 525\n")
            continue

        span = _parse_scene_span(sc)
        if span is None:
            continue
        start, end = span
        dur = end - start
        if dur < 0.5:
            times.append(round(max(0.0, start + dur * 0.5), 2))
        else:
            t_mid = round(max(0.0, start + dur * 0.40), 2)
            t_settle = round(max(0.0, min(end - 0.15, start + dur * 0.82)), 2)
            if t_settle <= t_mid + 0.05:
                t_settle = round(max(0.0, start + dur * 0.75), 2)
            times.append(t_mid)
            if t_settle != t_mid:
                times.append(t_settle)

    # Deduplicate and sort ascending
    deduped = sorted({round(t, 2) for t in times if t >= 0.0})
    return deduped


# ---------------------------------------------------------------------------
# Main build workflow
# ---------------------------------------------------------------------------


def build_saas_project(
    scene_jsx: Path | None,
    out_path: Path,
    lib_jsx: Path | None,
    qa_times: list[float],
    comp_name: str,
    qa_scale: float,
    render_path: Path | None,
    display: str | None,
    workdir: Path,
    open_gui: bool,
    backend: str | None = None,
    vo_timeline_jsx: Path | None = None,
    transpile_mode: str = "auto",
    emoji_mode: str = "warn",
    quality: str = "studio",
    scene_files: list[Path] | None = None,
    sfx_timeline_jsx: Path | None = None,
    qa_per_scene: bool = False,
    no_motion_expr: str = "warn",
) -> dict[str, Any]:
    resolved_scenes: list[Path] = []
    seen_scene_paths: set[Path] = set()
    for cand in ([scene_jsx] if scene_jsx is not None else []) + list(scene_files or []):
        r = cand.resolve()
        if r not in seen_scene_paths:
            seen_scene_paths.add(r)
            resolved_scenes.append(r)

    warnings: list[str] = []
    primary_scene = resolved_scenes[0] if resolved_scenes else scene_jsx
    report: dict[str, Any] = {
        "ok": False,
        "project": str(out_path),
        "scene_jsx": str(primary_scene) if primary_scene else None,
        "scene_files": [str(p) for p in resolved_scenes],
        "lib_jsx": str(lib_jsx) if lib_jsx else None,
        "vo_timeline_jsx": str(vo_timeline_jsx) if vo_timeline_jsx else None,
        "sfx_timeline_jsx": str(sfx_timeline_jsx) if sfx_timeline_jsx else None,
        "quality": quality,
        "comp": comp_name,
        "transpiled": False,
        "emoji_findings": [],
        "motion_expressions": [],
        "wasm_plugins": [],
        "render_backend": None,
        "script_result": None,
        "script_output": None,
        "qa_frames": [],
        "qa_auto_times": [],
        "qa_auto_source": None,
        "qa_contact_sheet": None,
        "rendered_mp4": None,
        "opened_gui": False,
        "warnings": warnings,
        "error": None,
        "log": None,
    }

    if not resolved_scenes:
        report["error"] = "No scene JSX file(s) provided."
        return report

    # 1. Read & optionally transpile ES6+ scene JSX files + guard Unicode emojis & motion expressions
    processed_scenes: list[tuple[Path, str]] = []
    need_guard = (
        transpile_mode in ("auto", "on")
        or emoji_mode in ("warn", "replace", "strict")
        or no_motion_expr in ("warn", "strict")
    )
    jsx_transpile_mod = None
    if need_guard:
        if str(SCRIPT_DIR) not in sys.path:
            sys.path.insert(0, str(SCRIPT_DIR))
        try:
            import jsx_transpile as jsx_transpile_mod  # type: ignore # noqa: E402
        except Exception as e_imp:
            if transpile_mode == "on" or emoji_mode == "strict" or no_motion_expr == "strict":
                report["error"] = f"jsx_transpile import failed: {e_imp}"
                return report
            warnings.append(f"jsx_transpile skipped: {e_imp}")

    for sc_path in resolved_scenes:
        sc_code = sc_path.read_text(encoding="utf-8")
        if jsx_transpile_mod is not None:
            try:
                should_transpile = (transpile_mode == "on") or (
                    transpile_mode == "auto" and jsx_transpile_mod.needs_transpile(sc_code)
                )
                tr = jsx_transpile_mod.transpile_code(
                    sc_code,
                    emoji_mode=emoji_mode,
                    force=should_transpile,
                    verify_node=should_transpile,
                    no_motion_expr=no_motion_expr,
                )
                emojis_list = tr.get("emojis_found") or tr.get("emojis") or []
                if emojis_list:
                    for item in emojis_list:
                        entry = dict(item)
                        entry.setdefault("file", sc_path.name)
                        report["emoji_findings"].append(entry)
                    if emoji_mode == "warn":
                        warnings.append(
                            f"Detected {len(emojis_list)} Unicode emoji(s) in {sc_path.name}; "
                            "pass --emoji replace or use SAAS.icon() to avoid Linux fontdb missing-glyph boxes"
                        )
                motion_list = tr.get("motion_expressions") or []
                if motion_list:
                    for item in motion_list:
                        entry = dict(item)
                        entry.setdefault("file", sc_path.name)
                        report["motion_expressions"].append(entry)
                    if no_motion_expr == "warn":
                        warnings.append(
                            f"Detected {len(motion_list)} motion expression(s) in {sc_path.name}; "
                            "prefer native keyframes/SAAS helpers or annotate with // @allow-expr"
                        )
                if not tr.get("ok"):
                    report["error"] = tr.get("error") or f"jsx_transpile failed on {sc_path.name}"
                    return report
                if tr.get("transpiled") or emoji_mode == "replace":
                    sc_code = tr["code"]
                    if tr.get("transpiled"):
                        report["transpiled"] = True
            except Exception as e_tr:
                if transpile_mode == "on" or emoji_mode == "strict" or no_motion_expr == "strict":
                    report["error"] = f"transpile/guard failed on {sc_path.name}: {e_tr}"
                    return report
                warnings.append(f"jsx_transpile skipped for {sc_path.name}: {e_tr}")
        processed_scenes.append((sc_path, sc_code))

    # 1b. Resolve render backend when 'auto' is requested
    resolved_backend = backend
    if render_path is not None and backend == "auto":
        if str(SCRIPT_DIR) not in sys.path:
            sys.path.insert(0, str(SCRIPT_DIR))
        try:
            import ec_render_smart  # noqa: E402

            resolved_backend, reason, _gpu = ec_render_smart.choose_backend("auto", ec_render_smart.DEFAULT_MIN_VRAM_MB)
            report["render_backend"] = {"selected": resolved_backend, "reason": reason}
        except Exception as e_be:
            resolved_backend = "cpu"
            warnings.append(f"auto backend probe fallback to cpu: {e_be}")
    elif render_path is not None:
        report["render_backend"] = {"selected": resolved_backend or "default", "reason": "explicit_or_default"}

    # 1c. Bundle quality flag + resources dir + ec_saas_lib.jsx + optional VO/SFX timelines + scenes into _bundle.jsx
    resources_dir = str((SCRIPT_DIR.parent / "resources").resolve())
    parts: list[str] = [
        f"var __SAAS_QUALITY__ = {json.dumps(quality, ensure_ascii=False)};\n",
        f"var __SAAS_RESOURCES_DIR__ = {json.dumps(resources_dir, ensure_ascii=False)};\n",
    ]
    if lib_jsx is not None:
        lib_code = lib_jsx.read_text(encoding="utf-8")
        parts.append(f"// === LIB: {lib_jsx.name} ===\n{lib_code}\n")
    if vo_timeline_jsx is not None:
        vo_code = vo_timeline_jsx.read_text(encoding="utf-8")
        parts.append(f"// === VO_TIMELINE: {vo_timeline_jsx.name} ===\n{vo_code}\n")
    if sfx_timeline_jsx is not None:
        sfx_code = sfx_timeline_jsx.read_text(encoding="utf-8")
        parts.append(f"// === SFX_TIMELINE: {sfx_timeline_jsx.name} ===\n{sfx_code}\n")
    for sc_path, sc_code in processed_scenes:
        parts.append(f"// === SCENE: {sc_path.name} ===\n{sc_code}\n")
    bundle_code = "\n".join(parts)

    workdir.mkdir(parents=True, exist_ok=True)
    bundle_path = workdir / "_bundle.jsx"
    bundle_path.write_text(bundle_code, encoding="utf-8")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    ec_workdir = workdir / "ec"
    log_path = ec_workdir / "effectcraft.log"

    # Symlink host WASM Plug-ins into isolated XDG_CONFIG_HOME BEFORE launching EffectCraft
    plugins_dir = prepare_isolated_plugins(ec_workdir, warnings=warnings)

    run_name = (
        resolved_scenes[0].name
        if len(resolved_scenes) == 1
        else f"{resolved_scenes[0].name}+{len(resolved_scenes) - 1}"
    )

    # 2. Run EffectCraft headless on isolated display & config
    try:
        with Craft("effectcraft", ec_workdir, display=display) as app:
            report["wasm_plugins"] = load_wasm_plugins(app, plugins_dir, warnings=warnings)
            app.cmd("file.newProject", {})

            res = app.cmd("script.run", {"code": bundle_code, "name": run_name})
            report["script_output"] = (res or {}).get("output")
            report["script_result"] = (res or {}).get("result")
            if not res or not res.get("ok"):
                err = (res or {}).get("error") or {}
                msg = err.get("message") or "unknown JSX script error"
                line = err.get("line")
                col = err.get("column")
                loc = f" (line {line}" + (f", col {col}" if col is not None else "") + ")" if line is not None else ""
                raise CraftError(f"script.run failed: {msg}{loc}")

            # 3. Save .ecproj
            app.cmd("file.saveAs", {"path": str(out_path)})

            # 3b. Resolve automatic per-scene QA timestamps when --qa-per-scene is enabled without --qa-frames
            effective_qa_times = list(qa_times)
            if qa_per_scene and not effective_qa_times:
                auto_scenes = _extract_scenes_from_script_result(report["script_result"])
                auto_source = "script_result.scenes"
                if not auto_scenes:
                    auto_scenes = _extract_scenes_from_vo_timeline(vo_timeline_jsx)
                    auto_source = "vo_timeline"
                if auto_scenes:
                    effective_qa_times = compute_qa_times_for_scenes(auto_scenes)
                    report["qa_auto_times"] = effective_qa_times
                    report["qa_auto_source"] = auto_source
                if not effective_qa_times:
                    warnings.append(
                        "--qa-per-scene requested, but no scenes with start/end timing were found in "
                        "script_result JSON or VO_TIMELINE"
                    )

            active_comp = comp_name
            need_comp = bool(effective_qa_times) or (render_path is not None)
            if need_comp:
                active_comp = resolve_comp_and_open(app, comp_name, warnings)
                report["comp"] = active_comp

            # 4. Capture QA frames via comp.saveFrameAs
            if effective_qa_times:
                qa_dir = out_path.parent / "qa_frames"
                qa_dir.mkdir(parents=True, exist_ok=True)
                frame_paths: list[Path] = []
                for idx, t in enumerate(effective_qa_times, 1):
                    fp = qa_dir / f"qa_{idx:02d}_{t:06.2f}s.png"
                    params: dict[str, Any] = {"path": str(fp), "time": t}
                    if qa_scale and qa_scale != 1.0:
                        params["scale"] = qa_scale
                    app.cmd("comp.saveFrameAs", params)
                    frame_paths.append(fp)
                report["qa_frames"] = [str(p) for p in frame_paths]

                sheet_path = out_path.parent / "qa_contact_sheet.png"
                sheet_ok, sheet_warn = build_contact_sheet(frame_paths, sheet_path)
                if sheet_ok:
                    report["qa_contact_sheet"] = str(sheet_path)
                elif sheet_warn:
                    warnings.append(sheet_warn)

            # 5. Optional MP4 render
            if render_path is not None:
                render_path.parent.mkdir(parents=True, exist_ok=True)
                if render_path.exists():
                    render_path.unlink()
                if resolved_backend in ("cpu", "gpu"):
                    app.cmd("render.backend", {"backend": resolved_backend})
                app.cmd(
                    "renderQueue.add",
                    {
                        "comp": active_comp,
                        "format": "h264",
                        "output": str(render_path),
                    },
                )
                app.cmd("renderQueue.render", {"wait": False})
                deadline = time.monotonic() + 900.0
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
                            raise CraftError(f"renderQueue failed: {last}")
                    elif isinstance(rq, dict) and not rq.get("rendering", True) and render_path.is_file():
                        break
                else:
                    raise CraftError("renderQueue timed out after 900s")
                report["rendered_mp4"] = str(render_path)

        report["ok"] = True
    except Exception as e:
        report["ok"] = False
        report["error"] = str(e)
        report["log"] = str(log_path)
        tail = tail_file(log_path)
        if tail:
            report["log_tail"] = tail
        return report

    # 6. Optional GUI open on :0
    if open_gui:
        opened, open_warn = open_in_gui(out_path, display=":0")
        report["opened_gui"] = opened
        if open_warn:
            warnings.append(open_warn)

    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Build a native EffectCraft (.ecproj) SaaS motion project from one or more JSX scene scripts."
    )
    ap.add_argument(
        "scene_jsx",
        nargs="?",
        default=None,
        help="Path to scene JSX script (e.g. examples/demo_saas_launch.jsx); optional when --scenes or --scenes-dir is used",
    )
    ap.add_argument(
        "--scenes",
        nargs="+",
        default=None,
        help="Modular multi-scene JSX files bundled in order (e.g. --scenes s1.jsx s2.jsx s3.jsx)",
    )
    ap.add_argument(
        "--scenes-dir",
        default=None,
        help="Directory of modular scene *.jsx files bundled in sorted alphabetical order",
    )
    ap.add_argument("--out", required=True, help="Output .ecproj path (absolute or relative)")
    ap.add_argument(
        "--lib",
        default=None,
        help=f"Path to ec_saas_lib.jsx (default: {DEFAULT_LIB})",
    )
    ap.add_argument(
        "--no-lib",
        action="store_true",
        help="Run scene JSX standalone without prepending ec_saas_lib.jsx",
    )
    ap.add_argument(
        "--quality",
        choices=["draft", "studio"],
        default="studio",
        help="Quality preset injected as var __SAAS_QUALITY__ into _bundle.jsx (default: studio)",
    )
    ap.add_argument(
        "--qa-frames",
        default="",
        help='Comma-separated timestamps in seconds for QA PNG stills (e.g. "1.2,4.5,5.6,8.2,11.0")',
    )
    ap.add_argument(
        "--qa-per-scene",
        action="store_true",
        help="When --qa-frames is omitted, auto-capture mid-action + settle frames per scene from script_result JSON or VO_TIMELINE",
    )
    ap.add_argument(
        "--qa-scale",
        type=float,
        default=0.5,
        help="Scale factor for comp.saveFrameAs QA stills (default: 0.5)",
    )
    ap.add_argument(
        "--comp",
        default="MAIN",
        help='Main composition name to open for QA / render (default: "MAIN")',
    )
    ap.add_argument(
        "--render",
        default=None,
        help="Optional output .mp4 path; if provided, renders via renderQueue (default: disabled)",
    )
    ap.add_argument(
        "--backend",
        choices=["auto", "gpu", "cpu"],
        default=None,
        help="Optional render backend ('auto' checks VRAM & avoids Vulkan OOM, or force 'gpu'/'cpu')",
    )
    ap.add_argument(
        "--vo-timeline",
        default=None,
        help="Optional timeline.jsx generated by tts_sync.py (injects var VO_TIMELINE before scene script)",
    )
    ap.add_argument(
        "--sfx-timeline",
        default=None,
        help="Optional sfx_timeline.jsx generated by sfx_cue_engine.py (injects SFX timeline before scene script)",
    )
    ap.add_argument(
        "--transpile",
        choices=["auto", "on", "off"],
        default="auto",
        help="Transpile ES6+ scene scripts to ExtendScript ES3 via jsx_transpile.py (default: auto)",
    )
    ap.add_argument(
        "--emoji",
        choices=["warn", "replace", "strict"],
        default="warn",
        help="Unicode color emoji handling for Linux fontdb safety (default: warn)",
    )
    ap.add_argument(
        "--no-motion-expr",
        choices=["warn", "strict", "off"],
        default="warn",
        help="Motion expression guard forwarded to jsx_transpile.py (default: warn)",
    )
    ap.add_argument(
        "--open",
        dest="open_gui",
        action="store_true",
        help="Open the resulting .ecproj in EffectCraft GUI on DISPLAY=:0 after build/QA",
    )
    ap.add_argument(
        "--display",
        default=None,
        help=f"X display for isolated headless EffectCraft (default: {DEFAULT_DISPLAY})",
    )
    ap.add_argument(
        "--workdir",
        default=None,
        help="Working directory for _bundle.jsx, isolated config & logs (default: temp dir)",
    )
    args = ap.parse_args(argv)

    scene_list: list[Path] = []
    if args.scene_jsx:
        p = Path(args.scene_jsx).resolve()
        if not p.is_file():
            print(json.dumps({"ok": False, "error": f"scene_jsx not found: {p}"}, ensure_ascii=False, indent=2))
            return 2
        scene_list.append(p)

    if args.scenes_dir:
        sdir = Path(args.scenes_dir).resolve()
        if not sdir.is_dir():
            print(json.dumps({"ok": False, "error": f"--scenes-dir not found: {sdir}"}, ensure_ascii=False, indent=2))
            return 2
        dir_files = sorted(
            p.resolve()
            for p in sdir.glob("*.jsx")
            if p.is_file() and not p.name.startswith(".") and p.name != "_bundle.jsx"
        )
        if not dir_files:
            print(json.dumps({"ok": False, "error": f"No *.jsx files found in --scenes-dir: {sdir}"}, ensure_ascii=False, indent=2))
            return 2
        scene_list.extend(dir_files)

    if args.scenes:
        for raw_s in args.scenes:
            sp = Path(raw_s).resolve()
            if not sp.is_file():
                print(json.dumps({"ok": False, "error": f"--scenes file not found: {sp}"}, ensure_ascii=False, indent=2))
                return 2
            scene_list.append(sp)

    if not scene_list:
        print(
            json.dumps(
                {"ok": False, "error": "Provide a positional scene_jsx path, --scenes, or --scenes-dir"},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2

    out_path = Path(args.out).resolve()
    if out_path.suffix.lower() != ".ecproj":
        print(
            json.dumps(
                {"ok": False, "error": f"--out must end in .ecproj, got: {out_path}"},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2

    lib_path: Path | None = None
    if not args.no_lib:
        lib_path = Path(args.lib).resolve() if args.lib else DEFAULT_LIB
        if not lib_path.is_file():
            print(
                json.dumps(
                    {
                        "ok": False,
                        "error": f"library JSX not found: {lib_path} (pass --lib PATH or --no-lib)",
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 2

    try:
        qa_times = parse_qa_frames(args.qa_frames)
    except ValueError as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False, indent=2))
        return 2

    render_path = Path(args.render).resolve() if args.render else None
    vo_timeline_path: Path | None = None
    if args.vo_timeline:
        vo_timeline_path = Path(args.vo_timeline).resolve()
        if not vo_timeline_path.is_file():
            print(json.dumps({"ok": False, "error": f"--vo-timeline not found: {vo_timeline_path}"}, ensure_ascii=False, indent=2))
            return 2

    sfx_timeline_path: Path | None = None
    if args.sfx_timeline:
        sfx_timeline_path = Path(args.sfx_timeline).resolve()
        if not sfx_timeline_path.is_file():
            print(json.dumps({"ok": False, "error": f"--sfx-timeline not found: {sfx_timeline_path}"}, ensure_ascii=False, indent=2))
            return 2

    temp_workdir = args.workdir is None
    workdir = Path(args.workdir).resolve() if args.workdir else Path(tempfile.mkdtemp(prefix="ec_saas_"))

    report = build_saas_project(
        scene_jsx=scene_list[0],
        out_path=out_path,
        lib_jsx=lib_path,
        qa_times=qa_times,
        comp_name=args.comp,
        qa_scale=args.qa_scale,
        render_path=render_path,
        display=args.display,
        workdir=workdir,
        open_gui=args.open_gui,
        backend=args.backend,
        vo_timeline_jsx=vo_timeline_path,
        transpile_mode=args.transpile,
        emoji_mode=args.emoji,
        quality=args.quality,
        scene_files=scene_list,
        sfx_timeline_jsx=sfx_timeline_path,
        qa_per_scene=args.qa_per_scene,
        no_motion_expr=args.no_motion_expr,
    )

    if temp_workdir and report["ok"]:
        shutil.rmtree(workdir, ignore_errors=True)
    elif not report["ok"]:
        report["workdir"] = str(workdir)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
