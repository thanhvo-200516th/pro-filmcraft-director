#!/usr/bin/env python3
"""Central Multi-Style Hub Loader (`styles/registry.json` -> manifest, preset, rules, dynamic adapter).

Eliminates hardcoded `if style == ...` routing across core engine files so every new trained
Style Pack can be dropped into `styles/<style_id>/` and registered in `styles/registry.json`
with zero regression to existing styles.
"""
from __future__ import annotations

import importlib.util
import json
import unicodedata
from pathlib import Path
from types import ModuleType
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
REGISTRY_REL = Path("styles") / "registry.json"


def _norm(s: str) -> str:
    return unicodedata.normalize("NFC", s or "").strip().lower()


def load_registry(skill_root: Path = SKILL_ROOT) -> dict[str, Any]:
    reg_p = skill_root / REGISTRY_REL
    if not reg_p.is_file():
        raise FileNotFoundError(f"Missing central style registry: {reg_p}")
    return json.loads(reg_p.read_text(encoding="utf-8"))


def get_default_style_id(skill_root: Path = SKILL_ROOT) -> str:
    return str(load_registry(skill_root).get("default_style") or "editorial_pinterest")


def list_registered_styles(skill_root: Path = SKILL_ROOT, *, include_disabled: bool = False) -> list[dict[str, Any]]:
    """Return enriched Style Pack metadata loaded from `styles/registry.json` + each `manifest.json`."""
    reg = load_registry(skill_root)
    default_id = str(reg.get("default_style") or "editorial_pinterest")
    out: list[dict[str, Any]] = []
    for entry in reg.get("styles", []):
        if not include_disabled and not entry.get("enabled", True):
            continue
        style_dir = skill_root / str(entry["path"])
        manifest_p = skill_root / str(entry["manifest"])
        if not manifest_p.is_file():
            raise FileNotFoundError(f"Style manifest missing for {entry.get('style_id')}: {manifest_p}")
        manifest = json.loads(manifest_p.read_text(encoding="utf-8"))
        preset_p = style_dir / str(manifest.get("preset_file") or "preset.json")
        dna_p = style_dir / str(manifest.get("dna_file") or "style_dna.md")
        rules_p = style_dir / str(manifest.get("rules_file") or "rules.md")
        adapter_entry = manifest.get("adapter_entry")
        adapter_p = (style_dir / str(adapter_entry)) if adapter_entry else None
        out.append({
            "style_id": str(manifest["style_id"]),
            "is_default": str(manifest["style_id"]) == default_id,
            "status": str(entry.get("status") or manifest.get("status") or "production"),
            "enabled": bool(entry.get("enabled", True)),
            "style_dir": str(style_dir),
            "manifest_path": str(manifest_p),
            "preset_path": str(preset_p),
            "dna_path": str(dna_p),
            "rules_path": str(rules_p),
            "adapter_path": str(adapter_p) if adapter_p else None,
            "manifest": manifest,
            "preset": json.loads(preset_p.read_text(encoding="utf-8")) if preset_p.is_file() else {},
        })
    return out


def get_valid_style_ids(skill_root: Path = SKILL_ROOT) -> tuple[str, ...]:
    return tuple(s["style_id"] for s in list_registered_styles(skill_root))


def resolve_style_pack(style_id: str, skill_root: Path = SKILL_ROOT) -> dict[str, Any]:
    """Resolve an exact registered `style_id` or raise ValueError listing all valid registered styles."""
    styles = list_registered_styles(skill_root)
    target = _norm(style_id)
    for sp in styles:
        if _norm(sp["style_id"]) == target:
            return sp
    valid_lines = "\n".join(
        f"  - {sp['style_id']} ({sp['manifest'].get('display_name', '')}) | aliases: {', '.join(sp['manifest'].get('aliases', [])[:4])}"
        for sp in styles
    )
    raise ValueError(
        f"Unknown style_id '{style_id}'. Valid styles registered in styles/registry.json:\n{valid_lines}"
    )


def resolve_style_by_query(query: str, skill_root: Path = SKILL_ROOT) -> dict[str, Any] | None:
    """Match a natural-language user phrase against `style_id` and `manifest.aliases` (for Agent EDIT MODE)."""
    q = _norm(query)
    if not q:
        return None
    styles = list_registered_styles(skill_root)
    # 1. Exact style_id match
    for sp in styles:
        if _norm(sp["style_id"]) == q or _norm(sp["style_id"]) in q:
            return sp
    # 2. Longest alias substring match
    best_sp: dict[str, Any] | None = None
    best_len = 0
    for sp in styles:
        for alias in sp["manifest"].get("aliases", []):
            a = _norm(str(alias))
            if a and a in q and len(a) > best_len:
                best_sp = sp
                best_len = len(a)
    return best_sp


def load_style_adapter(style_pack: dict[str, Any]) -> ModuleType | None:
    """Dynamically load `styles/<style_id>/adapter.py` when declared in `manifest.json`."""
    adapter_path = style_pack.get("adapter_path")
    if not adapter_path:
        return None
    p = Path(adapter_path)
    if not p.is_file():
        raise FileNotFoundError(f"Declared style adapter not found: {p}")
    mod_name = f"pfd_style_adapter_{style_pack['style_id']}"
    spec = importlib.util.spec_from_file_location(mod_name, str(p))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Failed to load adapter module spec from {p}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, "run_style_pipeline"):
        raise AttributeError(f"Style adapter {p} must define run_style_pipeline(...)")
    return mod


def format_styles_table(skill_root: Path = SKILL_ROOT) -> str:
    """Render a concise CLI table for `python engine/composer.py --list-styles`."""
    styles = list_registered_styles(skill_root)
    lines = [
        "=== Pro FilmCraft Director — Registered Style Packs (styles/registry.json) ===",
        "",
    ]
    for idx, sp in enumerate(styles, 1):
        m = sp["manifest"]
        tag = " [DEFAULT]" if sp["is_default"] else ""
        aliases = ", ".join(m.get("aliases", [])[:5])
        adapter_lbl = "custom adapter.py" if m.get("has_custom_adapter") else "core editorial engine"
        lines.append(
            f"{idx}. {sp['style_id']}{tag} — {m.get('display_name', '')} (v{m.get('version', '1.0.0')}, {sp['status']})"
        )
        lines.append(f"   Default mode : {m.get('default_mode', 'fast-mp4')} | Engine: {adapter_lbl}")
        lines.append(f"   Aliases      : {aliases}")
        lines.append(f"   Description  : {m.get('description', '')}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
