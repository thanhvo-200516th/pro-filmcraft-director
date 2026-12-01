#!/usr/bin/env python3
"""R8a.fonts_manifest_resolves (SPEC 1.7): presets/fonts_manifest.json resolves, fallbacks are Vietnamese-complete, fc-list
failures are errors.

Negative controls (each must fail when font_manifest.resolve_all / fc_list_files are disabled):
  test_r8a_missing_required_family_raises   a required entry pointing at NoSuchFont-Regular.ttf -> FontError, CLI exit 1, and
                                            render_web_plates_batch raises before Chrome starts
  test_r8a_ascii_only_fallback_fails        a proprietary family whose only fallback is ASCII-only (synthetic font) -> FontError
  test_r8a_fc_list_timeout_raises           an fc-list stub that times out -> FontError (no silent empty font map)
Positive control:
  test_r8a_manifest_resolves                the shipped manifest resolves on this machine; every family a plate CSS names is in it;
                                            every proprietary family has an installed Vietnamese-complete fallback
"""

from __future__ import annotations

import json
import os
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "tests"))
import _harness  # noqa: E402

import font_manifest as fm  # noqa: E402
import gate_api as ga  # noqa: E402


def _raises(exc: type[BaseException], fn, *a, **k) -> BaseException | None:
    try:
        fn(*a, **k)
    except exc as e:  # noqa: BLE001 - the expected exception is the result
        return e
    return None


def ascii_only_font(path: Path, family: str = "Synth Ascii Mono") -> Path:
    """A minimal sfnt (cmap format 12 for U+0020..U+007E, name IDs 1 / 4 / 16): ASCII only, 0 of 134 Vietnamese glyphs."""
    sub = struct.pack(">HHIII", 12, 0, 28, 0, 1) + struct.pack(">III", 0x20, 0x7E, 1)
    cmap = struct.pack(">HH", 0, 1) + struct.pack(">HHI", 3, 10, 12) + sub
    raw = family.encode("utf-16-be")
    recs = b"".join(struct.pack(">HHHHHH", 3, 1, 0x409, nid, len(raw), k * len(raw)) for k, nid in enumerate((1, 4, 16)))
    name = struct.pack(">HHH", 0, 3, 6 + 12 * 3) + recs + raw * 3
    tables = [(b"cmap", cmap), (b"name", name)]
    off, dirs, body = 12 + 16 * len(tables), b"", b""
    for tag, data in tables:
        dirs += struct.pack(">4sIII", tag, 0, off + len(body), len(data))
        body += data + b"\0" * ((4 - len(data) % 4) % 4)
    path.write_bytes(struct.pack(">IHHHH", 0x00010000, len(tables), 32, 1, 0) + dirs + body)
    return path


def _tmp_manifest(td: Path, families: list[dict]) -> Path:
    p = td / "fonts_manifest.json"
    p.write_text(json.dumps({"manifest_version": 1, "search_dirs": [str(td)], "families": families}), encoding="utf-8")
    return p


def _fam(name: str, files: list[str], license: str = "OFL", required: bool = True, chain: list[str] | None = None) -> dict:
    return {"family": name, "license": license, "required": required, "brand_critical": False, "brand_critical_profiles": [],
            "fallback_chain": chain or [], "files": [{"file": f, "weight": "400", "style": "normal"} for f in files]}


class _Env:
    """PFD_FONT_DIR -> a temp dir for the block (so no real font dir can satisfy a control), restored after."""

    def __init__(self, td: Path) -> None:
        self.td, self.old = str(td), os.environ.get("PFD_FONT_DIR")

    def __enter__(self) -> "_Env":
        os.environ["PFD_FONT_DIR"] = self.td
        fm._resolved_cached.cache_clear()
        return self

    def __exit__(self, *exc) -> None:
        if self.old is None:
            os.environ.pop("PFD_FONT_DIR", None)
        else:
            os.environ["PFD_FONT_DIR"] = self.old
        fm._resolved_cached.cache_clear()


def _real_font(name: str) -> Path:
    p = fm.find_file(name)
    assert p is not None, f"{name} must be installed (presets/fonts_manifest.json required family)"
    return p


def test_r8a_manifest_resolves() -> None:
    items = fm.resolve_all(strict=True)
    by = {it["family"]: it for it in items}
    for it in items:
        assert it["files"] and not it["error"], it
        if it["license"] == "proprietary":
            assert it["fallback_chain"] and all(not by[c]["error"] and by[c]["license"] == "OFL" for c in it["fallback_chain"]), it
    assert by["Studio Mono"]["fallback_chain"] == ["JetBrains Mono"] and by["DFVN West West"]["fallback_chain"] == ["Barlow Condensed"]
    src = (SKILL_ROOT / "scripts" / "tools" / "web_plate_builder.py").read_text(encoding="utf-8")
    named = {n for decl in re.findall(r"font-family:\s*([^;\"{}`]+)", src) for n in re.findall(r"'([A-Z][A-Za-z0-9 -]+)'", decl)}
    named |= set(re.findall(r'LAYOUT_FALLBACK_\w+ = "([^"]+)"', src))
    missing = sorted(named - set(by))
    assert named and not missing, f"plate CSS names families missing from presets/fonts_manifest.json: {missing}"
    import web_plate_builder as wpb

    css_fams = set(re.findall(r"font-family: '([^']+)'", wpb.build_font_face_css()))
    assert css_fams == set(by), (css_fams, set(by))
    assert fm.main([]) == ga.EXIT_OK
    print(f"[PASS] R8a: {len(items)} manifest families resolve; plate CSS names {sorted(named)} all declared; proprietary fallbacks ok")


def test_r8a_missing_required_family_raises() -> None:
    import web_plate_builder as wpb

    with tempfile.TemporaryDirectory(prefix="pfd_r8a_") as tdn:
        td = Path(tdn)
        (td / "BeVietnamPro-Bold.ttf").write_bytes(_real_font("BeVietnamPro-Bold.ttf").read_bytes())
        man = _tmp_manifest(td, [_fam("Be Vietnam Pro", ["BeVietnamPro-Bold.ttf"]), _fam("No Such Font", ["NoSuchFont-Regular.ttf"])])
        with _Env(td), _harness.patched((fm, "MANIFEST_PATH"), man):
            err = _raises(fm.FontError, fm.resolve_all, True)
            assert err is not None and "NoSuchFont-Regular.ttf" in str(err), f"a missing required family must raise FontError, got {err!r}"
            assert isinstance(err, ga.InputError)
            assert fm.main([]) == ga.EXIT_REJECTED, "font_manifest CLI (env_status --strict) must exit 1"

            def chrome_started(*_a, **_k):
                raise AssertionError("Chrome started before the font manifest was checked")

            with _harness.patched((wpb, "_run_engine_batch"), chrome_started):
                job = {"template": "card_916", "props": {"demo": True}, "out": str(td / "x.png"), "mode": "still"}
                err = _raises(fm.FontError, wpb.render_web_plates_batch, [job])
            assert err is not None, f"render_web_plates_batch must raise FontError before Chrome, got {err!r}"
    print("[PASS] R8a: a required NoSuchFont-Regular.ttf -> FontError, CLI exit 1, render_web_plates_batch raises before Chrome")


def test_r8a_ascii_only_fallback_fails() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_r8a_") as tdn:
        td = Path(tdn)
        ascii_only_font(td / "SynthAsciiMono.ttf")
        man = _tmp_manifest(td, [_fam("Synth Ascii Mono", ["SynthAsciiMono.ttf"]),
                                 _fam("Studio Mono", ["LigaSFMonoNerdFont-Bold-absent.otf"], "proprietary", False, ["Synth Ascii Mono"])])
        with _Env(td), _harness.patched((fm, "MANIFEST_PATH"), man):
            err = _raises(fm.FontError, fm.resolve_all, True)
            assert err is not None and "0/134" in str(err), f"an ASCII-only fallback must fail the 134/134 guard, got {err!r}"
    print("[PASS] R8a: a proprietary family whose only fallback is ASCII-only -> FontError")


class _SlowProc:
    def __init__(self, *a, **kw) -> None:
        assert kw.get("encoding") == "utf-8" and kw.get("errors") == "replace", kw
        self.returncode = None

    def __enter__(self) -> "_SlowProc":
        return self

    def __exit__(self, *exc) -> bool:
        return False

    def communicate(self, timeout=None):
        assert timeout == fm.FC_LIST_TIMEOUT_S, timeout
        raise subprocess.TimeoutExpired("fc-list", timeout)

    def kill(self) -> None:
        return None


def test_r8a_fc_list_timeout_raises() -> None:
    fm.fc_list_files.cache_clear()
    try:
        with _harness.patched((fm.subprocess, "Popen"), _SlowProc):
            err = _raises(fm.FontError, fm.fc_list_files)
        assert err is not None and "timed out" in str(err), f"an fc-list timeout must raise FontError, got {err!r}"
    finally:
        fm.fc_list_files.cache_clear()
    print("[PASS] R8a: fc-list timeout -> FontError (no silent empty font map)")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
