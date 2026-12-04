#!/usr/bin/env python3
"""html_to_alpha.py — Deterministic HTML/CSS/SVG/WebGL to Transparent Alpha Video bridge.

Drives local Google Chrome directly over Chrome DevTools Protocol (CDP) using a
zero-dependency pure Python 3 stdlib RFC-6455 WebSocket client, steps animations
frame-by-frame deterministically, and pipes transparent PNG frames directly into
ffmpeg (ProRes 4444 .mov or VP9 Alpha .webm).

CLI Usage:
    python3 html_to_alpha.py --input widget.html --out /abs/path/out.mov \\
        --width 1280 --height 720 --fps 30 --duration 3.0

    python3 html_to_alpha.py --input http://localhost:3000/demo \\
        --out /abs/path/out.webm --width 1920 --height 1080 --fps 60 --duration 4.0

    python3 html_to_alpha.py --input ./my_widget_dir --out /abs/path/card.mov \\
        --wait-ms 800 --format prores4444

Page Seek Hook (optional):
    If the target HTML/JS page defines `window.__EC_SEEK__(t, frameIndex, fps)`,
    it is awaited for every frame (where `t` is seconds from start). All active
    CSS/WAAPI animations (`document.getAnimations()`) and SVG SMIL animations
    are also paused and synchronized to `t` automatically.
"""

from __future__ import annotations

import argparse
import base64
import functools
import hashlib
import http.server
import json
import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_CHROME_CANDIDATES = (
    "/opt/google/chrome/chrome",
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
)

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


# ---------------------------------------------------------------------------
# Pure Python stdlib RFC-6455 WebSocket client (~70 lines)
# ---------------------------------------------------------------------------


class SimpleWebSocket:
    """Minimal RFC-6455 WebSocket client over TCP using Python stdlib only."""

    def __init__(self, url: str, timeout: float = 30.0) -> None:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != "ws":
            raise ValueError(f"Only ws:// URLs are supported, got: {url}")
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query

        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.settimeout(timeout)
        self._buf = bytearray()

        key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self._sock.sendall(req.encode("ascii"))

        while b"\r\n\r\n" not in self._buf:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise ConnectionError("WebSocket handshake closed prematurely")
            self._buf.extend(chunk)

        header_end = self._buf.index(b"\r\n\r\n")
        header_text = bytes(self._buf[:header_end]).decode("iso-8859-1")
        del self._buf[: header_end + 4]

        lines = header_text.split("\r\n")
        if not lines or " 101 " not in lines[0]:
            raise ConnectionError(f"WebSocket handshake failed: {lines[0] if lines else ''}")
        expected_accept = base64.b64encode(
            hashlib.sha1((key + WS_GUID).encode("ascii")).digest()
        ).decode("ascii")
        headers = {
            k.strip().lower(): v.strip()
            for line in lines[1:]
            if ":" in line
            for k, v in [line.split(":", 1)]
        }
        if headers.get("sec-websocket-accept") != expected_accept:
            raise ConnectionError("Invalid Sec-WebSocket-Accept from server")

    def _recv_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self._sock.recv(max(65536, n - len(self._buf)))
            if not chunk:
                raise ConnectionError("WebSocket connection closed unexpectedly")
            self._buf.extend(chunk)
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        mask = os.urandom(4)
        length = len(payload)
        header = bytearray([0x80 | (opcode & 0x0F)])
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask)
        masked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
        self._sock.sendall(bytes(header) + masked)

    def send_text(self, text: str) -> None:
        self._send_frame(0x1, text.encode("utf-8"))

    def recv_text(self) -> str:
        fragments: list[bytes] = []
        while True:
            b1, b2 = self._recv_exact(2)
            fin = (b1 & 0x80) != 0
            opcode = b1 & 0x0F
            masked = (b2 & 0x80) != 0
            length = b2 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            mask = self._recv_exact(4) if masked else b""
            payload = self._recv_exact(length) if length else b""
            if masked:
                payload = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))

            if opcode == 0x8:  # Close
                raise ConnectionError("WebSocket closed by remote peer")
            if opcode == 0x9:  # Ping -> Pong
                self._send_frame(0xA, payload)
                continue
            if opcode == 0xA:  # Pong
                continue
            fragments.append(payload)
            if fin:
                return b"".join(fragments).decode("utf-8")

    def close(self) -> None:
        try:
            self._send_frame(0x8, b"")
        except OSError:
            sys.stderr.write("[html_to_alpha] ignored exception at line 179\n")
        try:
            self._sock.close()
        except OSError:
            sys.stderr.write("[html_to_alpha] ignored exception at line 183\n")


# ---------------------------------------------------------------------------
# Chrome DevTools Protocol (CDP) helper
# ---------------------------------------------------------------------------


class CDPClient:
    """Thin JSON-RPC wrapper over SimpleWebSocket for Chrome DevTools Protocol."""

    def __init__(self, ws_url: str, timeout: float = 30.0) -> None:
        self.ws = SimpleWebSocket(ws_url, timeout=timeout)
        self._next_id = 1
        self._events: list[dict[str, Any]] = []

    def send(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        cmd_id = self._next_id
        self._next_id += 1
        payload: dict[str, Any] = {"id": cmd_id, "method": method}
        if params is not None:
            payload["params"] = params
        self.ws.send_text(json.dumps(payload, separators=(",", ":")))

        while True:
            msg = json.loads(self.ws.recv_text())
            if msg.get("id") == cmd_id:
                if "error" in msg:
                    err = msg["error"]
                    raise RuntimeError(
                        f"CDP error in {method}: {err.get('message', err)}"
                    )
                return msg.get("result", {})
            if "method" in msg:
                self._events.append(msg)

    def wait_for_event(self, event_name: str, timeout: float = 15.0) -> dict[str, Any]:
        for idx, ev in enumerate(self._events):
            if ev.get("method") == event_name:
                return self._events.pop(idx)
        deadline = time.monotonic() + timeout
        old_timeout = self.ws._sock.gettimeout()
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"Timed out waiting for CDP event: {event_name}")
                self.ws._sock.settimeout(remaining)
                msg = json.loads(self.ws.recv_text())
                if msg.get("method") == event_name:
                    return msg
                if "method" in msg:
                    self._events.append(msg)
        finally:
            self.ws._sock.settimeout(old_timeout)

    def close(self) -> None:
        self.ws.close()


# ---------------------------------------------------------------------------
# Local micro HTTP server (avoids file:// CORS errors for local HTML assets)
# ---------------------------------------------------------------------------


class _QuietCORSHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


class LocalAssetServer:
    """Serves a local directory on 127.0.0.1:<free_port> in a daemon thread."""

    def __init__(self, directory: Path) -> None:
        handler = functools.partial(_QuietCORSHandler, directory=str(directory))
        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.port: int = int(self._server.server_address[1])
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            kwargs={"poll_interval": 0.1},
            daemon=True,
        )
        self._thread.start()

    def url_for(self, filename: str) -> str:
        quoted = urllib.parse.quote(filename)
        return f"http://127.0.0.1:{self.port}/{quoted}"

    def close(self) -> None:
        try:
            self._server.shutdown()
        except Exception:
            sys.stderr.write("[html_to_alpha] ignored exception at line 280\n")
        try:
            self._server.server_close()
        except Exception:
            sys.stderr.write("[html_to_alpha] ignored exception at line 284\n")


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def resolve_chrome_binary(explicit: str | None = None) -> str:
    candidates: list[str] = []
    if explicit:
        candidates.append(explicit)
    env_bin = os.environ.get("CHROME_BIN")
    if env_bin:
        candidates.append(env_bin)
    candidates.extend(DEFAULT_CHROME_CANDIDATES)
    for cand in candidates:
        if cand and os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            return found
    raise FileNotFoundError(
        "Chrome executable not found. Checked /opt/google/chrome/chrome and PATH."
    )


def infer_format(out_path: Path, explicit_fmt: str | None) -> str:
    if explicit_fmt:
        fmt = explicit_fmt.strip().lower()
        if fmt not in ("prores4444", "webm"):
            raise ValueError(f"Unsupported --format '{explicit_fmt}'. Use prores4444 or webm.")
        return fmt
    ext = out_path.suffix.lower()
    if ext == ".webm":
        return "webm"
    return "prores4444"


def resolve_input_target(
    raw_input: str, use_file_url: bool = False
) -> tuple[str, LocalAssetServer | None]:
    """Convert --input (URL, HTML file, or directory) into a navigable URL."""
    lower = raw_input.strip().lower()
    if lower.startswith(("http://", "https://", "file://", "data:")):
        return raw_input.strip(), None

    path = Path(raw_input).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"Input path does not exist: {path}")

    if path.is_dir():
        index_html = path / "index.html"
        if not index_html.is_file():
            raise FileNotFoundError(f"Directory input missing index.html: {path}")
        if use_file_url:
            return index_html.as_uri(), None
        server = LocalAssetServer(path)
        return server.url_for("index.html"), server

    if use_file_url:
        return path.as_uri(), None

    server = LocalAssetServer(path.parent)
    return server.url_for(path.name), server


def wait_for_cdp_page_ws(debug_port: int, timeout: float = 15.0) -> str:
    """Poll Chrome's /json/list endpoint until a page WebSocket URL is ready."""
    url = f"http://127.0.0.1:{debug_port}/json/list"
    deadline = time.monotonic() + timeout
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                targets = json.loads(resp.read().decode("utf-8"))
            for t in targets:
                if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                    return str(t["webSocketDebuggerUrl"])
        except Exception as exc:
            last_err = exc
        time.sleep(0.1)
    raise TimeoutError(
        f"Chrome DevTools endpoint on port {debug_port} did not become ready"
        + (f" ({last_err})" if last_err else "")
    )


def terminate_process_group(proc: subprocess.Popen[Any] | None) -> None:
    if proc is None:
        return
    if proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        sys.stderr.write("[html_to_alpha] ignored exception at line 387\n")
        return
    except PermissionError:
        try:
            proc.terminate()
        except OSError:
            sys.stderr.write("[html_to_alpha] ignored exception at line 392\n")
    try:
        proc.wait(timeout=2.5)
        return
    except subprocess.TimeoutExpired:
        sys.stderr.write("[html_to_alpha] ignored exception at line 397\n")
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        sys.stderr.write("[html_to_alpha] ignored exception at line 401\n")
        return
    except PermissionError:
        try:
            proc.kill()
        except OSError:
            sys.stderr.write("[html_to_alpha] ignored exception at line 406\n")
    try:
        proc.wait(timeout=2.0)
    except subprocess.TimeoutExpired:
        sys.stderr.write("[html_to_alpha] ignored exception at line 410\n")


def probe_video_stream(
    out_path: Path, ffprobe_bin: str = "ffprobe", video_format: str | None = None
) -> dict[str, Any]:
    """Run ffprobe on the rendered video to confirm actual pix_fmt, dimensions, frames."""
    if not shutil.which(ffprobe_bin):
        return {}
    cmd = [ffprobe_bin, "-v", "error"]
    # FFmpeg's native vp9 decoder hides Matroska/WebM alpha side-data unless libvpx-vp9 is specified.
    if video_format == "webm" or out_path.suffix.lower() == ".webm":
        cmd.extend(["-c:v", "libvpx-vp9"])
    cmd.extend(
        [
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height,pix_fmt,nb_frames,codec_name,r_frame_rate:stream_tags=alpha_mode",
            "-of", "json",
            str(out_path),
        ]
    )
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=15, check=False, encoding="utf-8", errors="replace")
        if res.returncode != 0:
            return {}
        data = json.loads(res.stdout)
        streams = data.get("streams") or []
        return streams[0] if streams else {}
    except Exception:
        return {}


def build_jsx_snippet(out_path: Path, width: int, height: int, fps: float) -> str:
    escaped = str(out_path).replace("\\", "\\\\").replace('"', '\\"')
    name = "".join(c if c.isalnum() else "_" for c in out_path.stem).strip("_") or "HtmlAlpha"
    return (
        f'var uiAlpha = SAAS.realUiHtmlAsset(comp, "{escaped}", {{\n'
        f'  name: "{name}",\n'
        f'  pos: [comp.width / 2, comp.height / 2],\n'
        f'  w: {width},\n'
        f'  h: {height},\n'
        f'  fps: {int(fps) if float(fps).is_integer() else fps},\n'
        f'  inSec: 0\n'
        f'}});\n'
        f'// Fallback (v2.0): SAAS.realUiFrame(comp, "{escaped}", '
        f'{{ name: "{name}", w: {width}, h: {height}, round: 0, shadow: false }});'
    )


# ---------------------------------------------------------------------------
# Core render pipeline
# ---------------------------------------------------------------------------


def render_html_to_alpha(
    input_source: str,
    out_path: str | Path,
    *,
    width: int = 1280,
    height: int = 720,
    fps: float = 30.0,
    duration: float = 3.0,
    fmt: str | None = None,
    wait_ms: int = 500,
    start_time: float = 0.0,
    device_scale_factor: float = 1.0,
    chrome_bin: str | None = None,
    ffmpeg_bin: str = "ffmpeg",
    ffprobe_bin: str = "ffprobe",
    timeout: float = 30.0,
    use_file_url: bool = False,
) -> dict[str, Any]:
    if width <= 0 or height <= 0:
        raise ValueError("width and height must be positive integers")
    if fps <= 0:
        raise ValueError("fps must be > 0")
    if duration <= 0:
        raise ValueError("duration must be > 0")

    chrome_exec = resolve_chrome_binary(chrome_bin)
    ffmpeg_exec = shutil.which(ffmpeg_bin) or ffmpeg_bin
    if not shutil.which(ffmpeg_exec) and not os.path.isfile(ffmpeg_exec):
        raise FileNotFoundError(f"ffmpeg executable not found: {ffmpeg_bin}")

    out_file = Path(out_path).expanduser().resolve()
    out_file.parent.mkdir(parents=True, exist_ok=True)
    video_format = infer_format(out_file, fmt)
    expected_pix_fmt = "yuva444p10le" if video_format == "prores4444" else "yuva420p"

    total_frames = max(1, int(round(duration * fps)))
    actual_duration = round(total_frames / fps, 6)

    target_url, asset_server = resolve_input_target(input_source, use_file_url=use_file_url)
    debug_port = find_free_port()
    user_data_dir = tempfile.mkdtemp(prefix="ec_html_alpha_")

    chrome_proc: subprocess.Popen[bytes] | None = None
    ffmpeg_proc: subprocess.Popen[bytes] | None = None
    cdp: CDPClient | None = None
    chrome_stderr_buf: list[bytes] = []
    ffmpeg_stderr_buf: list[bytes] = []

    def _drain_stream(stream: Any, bucket: list[bytes]) -> None:
        try:
            while True:
                chunk = stream.read(4096)
                if not chunk:
                    break
                bucket.append(chunk)
        except Exception:
            sys.stderr.write("[html_to_alpha] ignored exception at line 520\n")

    try:
        chrome_cmd = [
            chrome_exec,
            "--headless=new",
            f"--remote-debugging-port={debug_port}",
            "--remote-debugging-address=127.0.0.1",
            f"--user-data-dir={user_data_dir}",
            "--disable-gpu-sandbox",
            "--enable-webgl",
            "--use-gl=angle",
            f"--window-size={width},{height}",
            "--hide-scrollbars",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-timer-throttling",
            "--disable-backgrounding-occluded-windows",
            "--disable-renderer-backgrounding",
            "--autoplay-policy=no-user-gesture-required",
            "--mute-audio",
            "--allow-file-access-from-files",
            "about:blank",
        ]
        chrome_proc = subprocess.Popen(
            chrome_cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        if chrome_proc.stderr is not None:
            threading.Thread(
                target=_drain_stream,
                args=(chrome_proc.stderr, chrome_stderr_buf),
                daemon=True,
            ).start()

        ws_url = wait_for_cdp_page_ws(debug_port, timeout=min(timeout, 20.0))
        cdp = CDPClient(ws_url, timeout=timeout)

        cdp.send("Page.enable")
        cdp.send("Runtime.enable")
        cdp.send(
            "Emulation.setDeviceMetricsOverride",
            {
                "width": width,
                "height": height,
                "deviceScaleFactor": device_scale_factor,
                "mobile": False,
            },
        )
        cdp.send(
            "Emulation.setDefaultBackgroundColorOverride",
            {"color": {"r": 0, "g": 0, "b": 0, "a": 0}},
        )

        cdp.send("Page.navigate", {"url": target_url})
        try:
            cdp.wait_for_event("Page.loadEventFired", timeout=timeout)
        except TimeoutError:
            sys.stderr.write("[html_to_alpha] ignored exception at line 581\n")

        # Wait for fonts and initial layout
        cdp.send(
            "Runtime.evaluate",
            {
                "expression": (
                    "(async () => {"
                    "  if (document.fonts && document.fonts.ready) {"
                    "    try { await document.fonts.ready; } catch (e) {}"
                    "  }"
                    "  await new Promise(r => requestAnimationFrame(() => r()));"
                    "  return document.readyState;"
                    "})()"
                ),
                "awaitPromise": True,
                "returnByValue": True,
            },
        )

        if wait_ms > 0:
            time.sleep(wait_ms / 1000.0)

        # Build ffmpeg command
        fps_str = str(int(fps)) if float(fps).is_integer() else f"{fps:.6f}".rstrip("0").rstrip(".")
        ffmpeg_cmd = [
            ffmpeg_exec,
            "-y",
            "-loglevel", "error",
            "-f", "image2pipe",
            "-vcodec", "png",
            "-r", fps_str,
            "-i", "-",
        ]
        if video_format == "prores4444":
            ffmpeg_cmd.extend(
                [
                    "-c:v", "prores_ks",
                    "-profile:v", "4444",
                    "-pix_fmt", "yuva444p10le",
                    "-vendor", "apl0",
                    str(out_file),
                ]
            )
        else:
            ffmpeg_cmd.extend(
                [
                    "-c:v", "libvpx-vp9",
                    "-pix_fmt", "yuva420p",
                    "-b:v", "0",
                    "-crf", "22",
                    "-auto-alt-ref", "0",
                    str(out_file),
                ]
            )

        ffmpeg_proc = subprocess.Popen(
            ffmpeg_cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        assert ffmpeg_proc.stdin is not None
        if ffmpeg_proc.stderr is not None:
            threading.Thread(
                target=_drain_stream,
                args=(ffmpeg_proc.stderr, ffmpeg_stderr_buf),
                daemon=True,
            ).start()

        # Frame-by-frame deterministic capture loop
        for i in range(total_frames):
            t = start_time + (i / fps)
            seek_js = (
                "(async () => {"
                f"  const t = {t:.9f};"
                f"  const idx = {i};"
                f"  const fps = {fps:.9f};"
                "  if (typeof window.__EC_SEEK__ === 'function') {"
                "    await window.__EC_SEEK__(t, idx, fps);"
                "  }"
                "  if (typeof document.getAnimations === 'function') {"
                "    document.getAnimations().forEach(a => {"
                "      try { a.pause(); a.currentTime = t * 1000; } catch (e) {}"
                "    });"
                "  }"
                "  document.querySelectorAll('svg').forEach(svg => {"
                "    try {"
                "      if (typeof svg.pauseAnimations === 'function') svg.pauseAnimations();"
                "      if (typeof svg.setCurrentTime === 'function') svg.setCurrentTime(t);"
                "    } catch (e) {}"
                "  });"
                "  await new Promise(resolve => requestAnimationFrame(() => resolve()));"
                "  return true;"
                "})()"
            )
            eval_res = cdp.send(
                "Runtime.evaluate",
                {
                    "expression": seek_js,
                    "awaitPromise": True,
                    "returnByValue": True,
                },
            )
            if "exceptionDetails" in eval_res:
                desc = (
                    eval_res["exceptionDetails"]
                    .get("exception", {})
                    .get("description")
                    or eval_res["exceptionDetails"].get("text")
                    or "JS seek error"
                )
                raise RuntimeError(f"Frame {i} (t={t:.4f}s) JS exception: {desc}")

            shot = cdp.send(
                "Page.captureScreenshot",
                {
                    "format": "png",
                    "omitBackground": True,
                    "fromSurface": True,
                },
            )
            png_bytes = base64.b64decode(shot["data"])
            try:
                ffmpeg_proc.stdin.write(png_bytes)
            except BrokenPipeError as exc:
                stderr_text = b"".join(ffmpeg_stderr_buf).decode("utf-8", errors="replace").strip()
                raise RuntimeError(f"ffmpeg pipe broken at frame {i}: {stderr_text}") from exc

        ffmpeg_proc.stdin.flush()
        ffmpeg_proc.stdin.close()
        rc = ffmpeg_proc.wait(timeout=max(30.0, duration * 10.0))
        if rc != 0:
            stderr_text = b"".join(ffmpeg_stderr_buf).decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"ffmpeg exited with code {rc}: {stderr_text}")

    finally:
        # Cleanly close ffmpeg if still open
        if ffmpeg_proc is not None and ffmpeg_proc.poll() is None:
            try:
                if ffmpeg_proc.stdin and not ffmpeg_proc.stdin.closed:
                    ffmpeg_proc.stdin.close()
            except OSError:
                sys.stderr.write("[html_to_alpha] ignored exception at line 725\n")
            terminate_process_group(ffmpeg_proc)

        # Cleanly shut down Chrome via CDP then terminate process group (no zombies)
        if cdp is not None:
            try:
                cdp.send("Browser.close")
            except Exception:
                sys.stderr.write("[html_to_alpha] ignored exception at line 733\n")
            try:
                cdp.close()
            except Exception:
                sys.stderr.write("[html_to_alpha] ignored exception at line 737\n")

        if chrome_proc is not None:
            try:
                chrome_proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                sys.stderr.write("[html_to_alpha] ignored exception at line 743\n")
            terminate_process_group(chrome_proc)

        if asset_server is not None:
            asset_server.close()

        shutil.rmtree(user_data_dir, ignore_errors=True)

    probe = probe_video_stream(out_file, ffprobe_bin=ffprobe_bin, video_format=video_format)
    pix_fmt = str(probe.get("pix_fmt") or expected_pix_fmt)
    out_width = int(probe.get("width") or width)
    out_height = int(probe.get("height") or height)
    alpha_tag = str((probe.get("tags") or {}).get("alpha_mode", ""))
    has_alpha = alpha_tag == "1" or any(
        tok in pix_fmt.lower() for tok in ("yuva", "rgba", "argb", "bgra", "abgr", "ya", "gbrap")
    )

    return {
        "ok": True,
        "output": str(out_file),
        "format": video_format,
        "width": out_width,
        "height": out_height,
        "fps": int(fps) if float(fps).is_integer() else fps,
        "frames": total_frames,
        "duration": actual_duration,
        "pix_fmt": pix_fmt,
        "has_alpha": has_alpha,
        "jsx_snippet": build_jsx_snippet(out_file, out_width, out_height, fps),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Render HTML/CSS/SVG/WebGL page to transparent Alpha video (ProRes 4444 .mov or VP9 .webm) via pure-stdlib Chrome CDP + ffmpeg."
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Path to local HTML file / directory, or http(s):// URL (e.g. http://localhost:3000).",
    )
    parser.add_argument(
        "--out",
        required=True,
        help="Output video path (.mov -> prores4444, .webm -> webm).",
    )
    parser.add_argument("--width", type=int, default=1280, help="Viewport/video width (default: 1280).")
    parser.add_argument("--height", type=int, default=720, help="Viewport/video height (default: 720).")
    parser.add_argument("--fps", type=float, default=30.0, help="Frames per second (default: 30).")
    parser.add_argument("--duration", type=float, default=3.0, help="Capture duration in seconds (default: 3.0).")
    parser.add_argument(
        "--format",
        choices=("prores4444", "webm"),
        default=None,
        help="Output codec preset (default: inferred from --out extension).",
    )
    parser.add_argument(
        "--wait-ms",
        type=int,
        default=500,
        help="Milliseconds to wait after page/fonts load before capturing frame 0 (default: 500).",
    )
    parser.add_argument(
        "--start-time",
        type=float,
        default=0.0,
        help="Animation start offset in seconds (default: 0.0).",
    )
    parser.add_argument(
        "--chrome",
        default=None,
        help="Optional explicit Chrome binary path (default: /opt/google/chrome/chrome).",
    )
    parser.add_argument(
        "--ffmpeg",
        default="ffmpeg",
        help="Optional ffmpeg binary path (default: ffmpeg).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="CDP operation timeout in seconds (default: 30.0).",
    )
    parser.add_argument(
        "--file-url",
        action="store_true",
        help="Load local HTML via file:// URL instead of local 127.0.0.1 HTTP server.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        result = render_html_to_alpha(
            input_source=args.input,
            out_path=args.out,
            width=args.width,
            height=args.height,
            fps=args.fps,
            duration=args.duration,
            fmt=args.format,
            wait_ms=args.wait_ms,
            start_time=args.start_time,
            chrome_bin=args.chrome,
            ffmpeg_bin=args.ffmpeg,
            timeout=args.timeout,
            use_file_url=args.file_url,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        err_payload = {
            "ok": False,
            "error": str(exc),
            "output": str(Path(args.out).expanduser().resolve()),
        }
        print(json.dumps(err_payload, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
