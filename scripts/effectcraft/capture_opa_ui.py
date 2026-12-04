#!/usr/bin/env python3
"""capture_opa_ui.py — Capture 2x Retina screenshots of OPA Web Apps via Chrome CDP.

Safely clones an existing local Chrome profile (matching --email or --profile) into a temporary
directory so the user's active desktop Chrome session is never locked or interrupted.

Examples:
    python3 capture_opa_ui.py --email vovietthanh200516@gmail.com --url https://crm.overpowers.agency/vi/today --out ./crm_today.png
    python3 capture_opa_ui.py --email vovietthanh200516@gmail.com --url https://crm.overpowers.agency/vi/modules --dark --out ./crm_modules_dark.png
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

SKIP_DIRS = {
    "Cache", "Code Cache", "GPUCache", "ShaderCache", "Service Worker",
    "CacheStorage", "DawnCache", "GrShaderCache", "Crashpad",
    "optimization_guide_model_store", "File System", "IndexedDB", "blob_storage",
}


def find_profile_by_email(chrome_root: Path, email_substr: str) -> str:
    local_state = chrome_root / "Local State"
    if not local_state.is_file():
        return "Default"
    data = json.loads(local_state.read_text(encoding="utf-8"))
    cache = data.get("profile", {}).get("info_cache", {})
    needle = email_substr.lower().strip()
    for prof_dir, meta in cache.items():
        uname = str(meta.get("user_name", "")).lower()
        name = str(meta.get("name", "")).lower()
        if needle in uname or needle in name:
            return prof_dir
    return "Default"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def main() -> int:
    ap = argparse.ArgumentParser(description="Capture 2x Retina screenshots of OPA web apps.")
    ap.add_argument("--url", required=True, help="Target URL to capture")
    ap.add_argument("--out", required=True, help="Output PNG path")
    ap.add_argument("--email", default="", help="Google Chrome signed-in email to match profile (e.g. vovietthanh200516)")
    ap.add_argument("--profile", default="", help='Explicit Chrome profile directory (e.g. "Profile 5")')
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--dpr", type=float, default=1.35)
    ap.add_argument("--wait", type=float, default=4.5, help="Wait seconds after navigation")
    ap.add_argument("--dark", action="store_true", help="Click moon toggle if present to switch to Dark Mode")
    ap.add_argument("--ctrl-k", action="store_true", help="Open Command Palette (Tìm hoặc gõ lệnh / Ctrl+K) before capture")
    args = ap.parse_args()

    import websockets  # type: ignore

    chrome_bin = "/opt/google/chrome/chrome"
    if not os.path.exists(chrome_bin):
        chrome_bin = shutil.which("google-chrome") or shutil.which("chromium") or "google-chrome"

    chrome_root = Path.home() / ".config" / "google-chrome"
    tmp_dir = Path(tempfile.mkdtemp(prefix="opa_ui_cap_"))
    port = free_port()

    cmd = [
        chrome_bin,
        "--headless=new",
        f"--remote-debugging-port={port}",
        f"--window-size={args.width},{args.height}",
        "--no-first-run",
        "--no-default-browser-check",
    ]

    if (args.email or args.profile) and chrome_root.is_dir():
        prof = args.profile or find_profile_by_email(chrome_root, args.email)
        shutil.copy2(chrome_root / "Local State", tmp_dir / "Local State")
        shutil.copytree(
            chrome_root / prof,
            tmp_dir / prof,
            ignore=lambda _d, names: [n for n in names if n in SKIP_DIRS or n.startswith("Singleton")],
            symlinks=False,
            ignore_dangling_symlinks=True,
        )
        cmd += [f"--user-data-dir={tmp_dir}", f"--profile-directory={prof}"]
    else:
        cmd += [f"--user-data-dir={tmp_dir}"]

    cmd.append("about:blank")
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    try:
        ws_url = None
        for _ in range(35):
            try:
                tabs = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1).read())
                pages = [t for t in tabs if t.get("type") == "page"]
                if pages:
                    ws_url = pages[0]["webSocketDebuggerUrl"]
                    break
            except Exception:
                time.sleep(0.3)
        if not ws_url:
            raise RuntimeError("Chrome CDP failed to start")

        async def run_cap() -> None:
            async with websockets.connect(ws_url, max_size=60_000_000) as ws:
                mid = 0

                async def send(method: str, params: dict | None = None) -> dict:
                    nonlocal mid
                    mid += 1
                    cur = mid
                    await ws.send(json.dumps({"id": cur, "method": method, "params": params or {}}))
                    while True:
                        msg = json.loads(await ws.recv())
                        if msg.get("id") == cur:
                            return msg.get("result", {})

                await send("Page.enable")
                await send("Emulation.setDeviceMetricsOverride", {
                    "width": args.width,
                    "height": args.height,
                    "deviceScaleFactor": args.dpr,
                    "mobile": False,
                })
                await send("Page.navigate", {"url": args.url})
                await asyncio.sleep(args.wait)

                if args.dark:
                    await send("Runtime.evaluate", {
                        "expression": """(function(){
                            var moon = Array.from(document.querySelectorAll('button')).find(b => b.innerHTML.includes('lucide-moon'));
                            if (moon && !document.documentElement.classList.contains('dark')) moon.click();
                        })()"""
                    })
                    await asyncio.sleep(1.2)

                if args.ctrl_k:
                    await send("Runtime.evaluate", {
                        "expression": """(function(){
                            var btn = Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Tìm hoặc gõ lệnh'));
                            if (btn) btn.click();
                        })()"""
                    })
                    await asyncio.sleep(1.2)

                shot = await send("Page.captureScreenshot", {"format": "png"})
                out_p = Path(args.out).resolve()
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_bytes(base64.b64decode(shot["data"]))
                print(json.dumps({"ok": True, "out": str(out_p), "url": args.url}))

        asyncio.run(run_cap())
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(tmp_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
