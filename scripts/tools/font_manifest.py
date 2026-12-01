#!/usr/bin/env python3
"""font_manifest.py (v10.0.2): the plate font manifest, rules R8a (fonts resolve) and R8b (rendered fonts are declared).

presets/fonts_manifest.json lists every family a plate or template can request: licence, required, files (weight / style),
brand_critical (+ brand_critical_profiles) and an ordered fallback_chain of Vietnamese-complete OFL families.

  load(path)                    validated manifest (FontError on a schema problem)
  fc_list_files()               basename -> path of every fontconfig font; a timeout or failure raises FontError (cached);
                                {} only when fontconfig is not installed at all
  find_file(name, extra_dirs)   $PFD_FONT_DIR, the manifest search_dirs, extra_dirs, then fontconfig; None when not installed
  resolve_all(strict=True)      one item per family {family, file, files, license, required, brand_critical, brand_critical_profiles,
                                fallback_used, platform_names, error}. A missing required family, a proprietary family without an
                                installed fallback, or any file failing font_vietnamese_guard 134/134 -> FontError (strict) or
                                item["error"] (strict=False, for reporting)
  css_faces(resolved)           (css family, file, weight, style) rows for @font-face; a missing proprietary family is registered
                                under its own name with the files of its fallback
  audit_fonts_used(fonts_used, resolved, profile)   R8b: platform fonts the plate engine reported per text node -> {ok,
                                substitutions, violations}; check_fonts_used() raises FontError on any violation

CLI: font_manifest.py [--json]   (exit 0 every family resolves, 1 a required family / fallback is missing, 2 bad manifest / fc-list)
"""

from __future__ import annotations

import argparse
import copy
import functools
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Sequence

_TOOLS = Path(__file__).resolve().parent
for _p in (_TOOLS, _TOOLS.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from gate_api import EXIT_INPUT, EXIT_OK, EXIT_REJECTED, InputError  # noqa: E402

SKILL_ROOT = _TOOLS.parent.parent
MANIFEST_PATH = SKILL_ROOT / "presets" / "fonts_manifest.json"
LICENSES = ("OFL", "proprietary")
FAMILY_KEYS = ("family", "license", "required", "brand_critical", "brand_critical_profiles", "fallback_chain", "files")
FC_LIST_TIMEOUT_S = 30
VN_REQUIRED = 134


class FontError(InputError):
    """A required font family / fallback is missing, not Vietnamese-complete, or a plate rendered an undeclared family."""


# ----------------------------------------------------------------------------- manifest
def _validate(doc: Any) -> list[str]:
    if not isinstance(doc, dict) or not isinstance(doc.get("families"), list) or not isinstance(doc.get("search_dirs"), list):
        return ["manifest needs `families` and `search_dirs` lists"]
    errs: list[str] = []
    names = [f.get("family") for f in doc["families"] if isinstance(f, dict)]
    by_name = {f["family"]: f for f in doc["families"] if isinstance(f, dict) and f.get("family")}
    if len(names) != len(set(names)):
        errs.append("duplicate family names")
    for i, f in enumerate(doc["families"]):
        if not isinstance(f, dict):
            errs.append(f"families[{i}] is not an object")
            continue
        fam = f.get("family", f"#{i}")
        errs += [f"{fam}: missing {k!r}" for k in FAMILY_KEYS if k not in f]
        if f.get("license") not in LICENSES:
            errs.append(f"{fam}: license {f.get('license')!r} not in {LICENSES}")
        if not isinstance(f.get("required"), bool) or not isinstance(f.get("brand_critical"), bool):
            errs.append(f"{fam}: required / brand_critical must be booleans")
        files = f.get("files")
        if not isinstance(files, list) or not files or not all(
                isinstance(x, dict) and x.get("file") and x.get("weight") and x.get("style") in ("normal", "italic") for x in files):
            errs.append(f"{fam}: files must be a non-empty list of {{file, weight, style normal|italic}}")
        chain = f.get("fallback_chain")
        if not isinstance(chain, list) or not isinstance(f.get("brand_critical_profiles"), list):
            errs.append(f"{fam}: fallback_chain / brand_critical_profiles must be lists")
            continue
        for c in chain:
            cf = by_name.get(c)
            if cf is None or c == fam:
                errs.append(f"{fam}: fallback {c!r} is not another manifest family")
            elif cf.get("license") != "OFL" or cf.get("required") is not True or cf.get("fallback_chain"):
                errs.append(f"{fam}: fallback {c!r} must be a required OFL family with no fallback of its own")
        if f.get("license") == "proprietary" and not chain:
            errs.append(f"{fam}: a proprietary family needs a Vietnamese-complete OFL fallback_chain")
        if f.get("license") == "proprietary" and f.get("required") is True:
            errs.append(f"{fam}: a proprietary family cannot be required (it is not installable here)")
    return errs


def load(path: Path | None = None) -> dict:
    """The validated manifest (a private copy) with its sha256 as ["_sha256"]. FontError when unreadable or invalid."""
    p = Path(path) if path is not None else MANIFEST_PATH
    try:
        raw = p.read_bytes()
        doc = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FontError(f"font manifest {p} not readable: {exc}") from exc
    errs = _validate(doc)
    if errs:
        raise FontError(f"font manifest {p} is invalid:\n  " + "\n  ".join(errs))
    doc["_sha256"] = hashlib.sha256(raw).hexdigest()
    doc["_path"] = str(p)
    return doc


# ----------------------------------------------------------------------------- file lookup
@functools.lru_cache(maxsize=1)
def fc_list_files() -> dict[str, str]:
    """Basename -> path of every font fontconfig knows (`fc-list`). Cached per process. {} when fontconfig is not installed;
    a timeout or any other failure raises FontError (R8a: never a silent empty font map)."""
    try:  # Popen, not run(): callers that stub subprocess.run for the plate engine must not see this probe
        with subprocess.Popen(["fc-list", "--format", "%{file}\n"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                              encoding="utf-8", errors="replace") as proc:
            try:
                stdout, stderr = proc.communicate(timeout=FC_LIST_TIMEOUT_S)
            except subprocess.TimeoutExpired as exc:
                proc.kill()
                raise FontError(f"fc-list timed out after {FC_LIST_TIMEOUT_S} s: fontconfig fonts cannot be searched "
                                "(fix fontconfig or put the fonts in PFD_FONT_DIR)") from exc
            if proc.returncode not in (0, None):
                raise FontError(f"fc-list failed (exit {proc.returncode}): {(stderr or '').strip()[:300]}")
    except FileNotFoundError:
        return {}  # no fontconfig installed: only $PFD_FONT_DIR / search_dirs are searched
    except (OSError, subprocess.SubprocessError) as exc:
        raise FontError(f"fc-list failed ({type(exc).__name__}: {exc}): fontconfig fonts cannot be searched") from exc
    out: dict[str, str] = {}
    for line in sorted((stdout or "").splitlines()):
        f = line.strip()
        if f:
            out.setdefault(Path(f).name, f)
    return out


def env_font_dirs() -> list[Path]:
    """$PFD_FONT_DIR (os.pathsep-separated), read at call time; [] when unset."""
    return [Path(d).expanduser() for d in os.environ.get("PFD_FONT_DIR", "").split(os.pathsep) if d.strip()]


def find_file(name: str, extra_dirs: Sequence[Path] = (), manifest: dict | None = None) -> Path | None:
    """First existing `name` in $PFD_FONT_DIR, the manifest search_dirs, `extra_dirs`, then fontconfig; None when not installed."""
    doc = manifest if manifest is not None else load()
    for root in [*env_font_dirs(), *(Path(d).expanduser() for d in doc["search_dirs"]), *extra_dirs]:
        cand = Path(root) / name
        if cand.is_file():
            return cand
    hit = fc_list_files().get(name)
    return Path(hit) if hit and Path(hit).is_file() else None


@functools.lru_cache(maxsize=256)
def _vn_check(path: str, mtime_ns: int) -> tuple[int, bool, str, str | None, tuple[str, ...]]:
    """(vn glyph count, verified_safe, family, error, every family name a renderer may report) of one font file (cached)."""
    import font_vietnamese_guard as fvg  # scripts/ (on sys.path above)

    r = fvg.verify_font_vietnamese_134(path)
    try:
        names = tuple(fvg.font_family_names(path))
    except (OSError, ValueError, KeyError) as exc:
        return int(r["vn_supported_count"]), False, str(r["family"]), f"name table unreadable: {exc}", ()
    return int(r["vn_supported_count"]), bool(r["verified_safe"]), str(r["family"]), r.get("error"), names


def vn_check(path: Path) -> dict:
    """font_vietnamese_guard 134/134 verdict of a font file: {count, ok, family, error, names}."""
    p = Path(path)
    n, ok, fam, err, names = _vn_check(str(p.resolve()), p.stat().st_mtime_ns)
    return {"count": n, "ok": ok and n == VN_REQUIRED and err is None, "family": fam, "error": err, "names": list(names)}


# ----------------------------------------------------------------------------- R8a
def _family_files(fam: dict, doc: dict) -> tuple[list[dict], list[str]]:
    """([{file, path, weight, style}] found, [missing file names])."""
    found, missing = [], []
    for face in fam["files"]:
        p = find_file(face["file"], manifest=doc)
        if p is None:
            missing.append(face["file"])
        else:
            found.append({**face, "path": str(p)})
    return found, missing


def resolve_all(strict: bool = True, manifest: dict | None = None) -> list[dict]:
    """One item per manifest family: {family, file, files, license, required, brand_critical, brand_critical_profiles,
    fallback_used, platform_names, error}. `files` are the faces that render the family (its own, or its fallback's when the
    family is missing); `platform_names` the internal family names of those files (what the plate engine reports).
    strict: FontError listing every problem; otherwise each problem is in its item's `error`."""
    doc = manifest if manifest is not None else load()
    own: dict[str, tuple[list[dict], list[str]]] = {f["family"]: _family_files(f, doc) for f in doc["families"]}
    items, problems = [], []
    for fam in doc["families"]:
        name = fam["family"]
        found, missing = own[name]
        errs: list[str] = []
        fallback, faces = None, found
        if missing:
            if fam["required"]:
                errs.append(f"required family {name!r} is not installed: missing {missing} (install it or set PFD_FONT_DIR)")
            fallback = next((c for c in fam["fallback_chain"] if not own[c][1]), None)
            faces = own[fallback][0] if fallback else []
            if not fam["required"] and fallback is None:
                errs.append(f"{name!r} is not installed and none of its fallbacks {fam['fallback_chain']} is installed")
        for c in fam["fallback_chain"]:      # every declared fallback must be installed and Vietnamese-complete
            if own[c][1]:
                errs.append(f"fallback {c!r} of {name!r} is not installed: missing {own[c][1]}")
        checked = faces + [f for c in fam["fallback_chain"] for f in own[c][0]]
        platform: list[str] = []
        for face in checked:
            vc = vn_check(Path(face["path"]))
            if not vc["ok"]:
                errs.append(f"{face['path']} ({vc['family']}) has {vc['count']}/{VN_REQUIRED} Vietnamese NFC glyphs"
                            + (f" ({vc['error']})" if vc["error"] else "") + ": not usable for " + name)
            if face in faces:
                platform += [nm for nm in [vc["family"], *vc["names"]] if nm not in platform]
        item = {"family": name, "file": faces[0]["path"] if faces else None, "files": faces, "license": fam["license"],
                "required": fam["required"], "brand_critical": fam["brand_critical"],
                "brand_critical_profiles": list(fam["brand_critical_profiles"]), "fallback_chain": list(fam["fallback_chain"]),
                "fallback_used": fallback, "platform_names": platform, "error": "; ".join(errs) or None}
        problems += errs
        items.append(item)
    if strict and problems:
        raise FontError(f"font manifest {doc['_path']}: {len(problems)} problem(s):\n  " + "\n  ".join(problems))
    return items


@functools.lru_cache(maxsize=8)
def _resolved_cached(key: tuple) -> tuple:
    return tuple(key[0](strict=True))


def resolve_all_cached() -> list[dict]:
    """resolve_all(strict=True) cached per (resolver, manifest path + bytes, PFD_FONT_DIR); copies are returned. Errors are
    never cached (every call re-raises until the fonts are fixed)."""
    try:
        raw = MANIFEST_PATH.read_bytes()
    except OSError as exc:
        raise FontError(f"font manifest {MANIFEST_PATH} not readable: {exc}") from exc
    key = (resolve_all, str(MANIFEST_PATH), raw, os.environ.get("PFD_FONT_DIR", ""))
    return copy.deepcopy(list(_resolved_cached(key)))


def css_faces(resolved: list[dict]) -> list[tuple[str, str, str, str]]:
    """(css family, file path, weight, style) for every @font-face rule (fallback files under the requested family name)."""
    return [(it["family"], f["path"], f["weight"], f["style"]) for it in resolved for f in it["files"]]


# ----------------------------------------------------------------------------- R8b
def _strip_family(name: str) -> str:
    return str(name or "").strip().strip("'\"").strip()


def audit_fonts_used(fonts_used: Any, resolved: list[dict], profile: str = "default") -> dict:
    """{ok, substitutions, violations} for the plate engine's per-node font report (`fontsUsed`: [{label, text, requested,
    fonts: [{familyName | family, glyphCount}]}]). A platform font with glyphCount > 0 is fine when it is the requested family's
    own font; a substitution when it is a font of the requested family's fallback_chain (fatal for a brand-critical family);
    a violation otherwise (an undeclared family, a request for a family not in the manifest, or no report at all)."""
    by = {it["family"]: it for it in resolved}
    subs: list[dict] = []
    bad: list[str] = []
    if not isinstance(fonts_used, list):
        return {"ok": False, "substitutions": [], "violations": ["the plate engine returned no font usage report (fontsUsed)"]}
    for node in fonts_used:
        req = _strip_family(node.get("requested")) if isinstance(node, dict) else ""
        label = f"{node.get('label', '?')} {str(node.get('text', ''))[:24]!r}" if isinstance(node, dict) else repr(node)
        item = by.get(req)
        if item is None:
            bad.append(f"{label}: requests {req or '(no family)'!r}, which is not in presets/fonts_manifest.json")
            continue
        own = {req} | (set(item["platform_names"]) if not item["fallback_used"] else set())
        chain = {c: {c} | set(by[c]["platform_names"]) for c in item["fallback_chain"] if c in by}
        critical = item["brand_critical"] or profile in item["brand_critical_profiles"]
        for f in node.get("fonts") or []:
            used, n = _strip_family(f.get("familyName", f.get("family"))), int(f.get("glyphCount") or 0)
            if n <= 0 or used in own:
                continue
            via = next((c for c, names in chain.items() if used in names), None)
            if via is None:
                bad.append(f"{label}: {n} glyph(s) drawn with {used!r}, not {req!r} or its fallback_chain {item['fallback_chain']}")
            elif critical:
                bad.append(f"{label}: brand-critical {req!r} substituted by {used!r} ({n} glyphs)")
            else:
                subs.append({"node": label, "requested": req, "used": used, "fallback": via, "glyphs": n})
    return {"ok": not bad, "substitutions": subs, "violations": bad}


def check_fonts_used(fonts_used: Any, resolved: list[dict] | None = None, profile: str = "default") -> list[dict]:
    """audit_fonts_used(); FontError on any violation, else the substitutions."""
    res = audit_fonts_used(fonts_used, resolve_all_cached() if resolved is None else resolved, profile)
    if not res["ok"]:
        raise FontError("R8b.rendered_fonts_declared: " + "; ".join(res["violations"]))
    return res["substitutions"]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


REPORT_NAME = "fonts_report.json"


def write_fonts_report(entries: list[dict], manifest_sha256: str) -> list[Path]:
    """Merge per-plate audits [{path, audit}] into <plate dir>/fonts_report.json (one report per plate folder, keyed by the plate
    file name): {ok, manifest_sha256, plates: {name: {sha256, ok, substitutions, violations}}}. Returns the reports written."""
    by_dir: dict[Path, list[dict]] = {}
    for e in entries:
        by_dir.setdefault(Path(e["path"]).resolve().parent, []).append(e)
    written = []
    for d, rows in sorted(by_dir.items()):
        rp = d / REPORT_NAME
        doc = {"plates": {}}
        if rp.is_file():
            try:
                doc = json.loads(rp.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise FontError(f"{rp}: existing fonts report is not readable JSON ({exc}); delete it and re-render") from exc
        plates = dict(doc.get("plates") or {})
        for e in rows:
            p = Path(e["path"])
            plates[p.name] = {"sha256": sha256_file(p) if p.is_file() else None, "ok": bool(e["audit"]["ok"]),
                              "substitutions": e["audit"]["substitutions"], "violations": e["audit"]["violations"]}
        out = {"rule": "R8b.rendered_fonts_declared", "ok": all(v.get("ok") is True for v in plates.values()),
               "manifest_sha256": manifest_sha256, "plates": plates}
        rp.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        written.append(rp)
    return written


# ----------------------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Resolve every family of presets/fonts_manifest.json (R8a).")
    ap.add_argument("--json", action="store_true", help="print the resolved items as JSON")
    args = ap.parse_args(argv)
    try:
        items = resolve_all(strict=False)
    except FontError as exc:   # unreadable / invalid manifest or a fontconfig failure
        print(f"[ERROR] {exc}", file=sys.stderr)
        return EXIT_INPUT
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=1))
    for it in items:
        tag = "ERROR" if it["error"] else "OK"
        via = f" -> fallback {it['fallback_used']}" if it["fallback_used"] else ""
        print(f"[{tag}] {it['family']} ({it['license']}{', required' if it['required'] else ''}){via}: {it['error'] or it['file']}",
              file=sys.stderr)
    bad = [it for it in items if it["error"]]
    return EXIT_REJECTED if bad else EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
