#!/usr/bin/env python3
"""R2a (kt templates) in --fast: the Chrome legibility suite (test_text_legibility_v79.py) is release-only, so a newly registered kt
template used to reach master without any legibility check in --fast or the pre-push hook. This file derives the list of kt templates
from the registry (web_plate_builder.KINETIC_TYPO_TEMPLATES and every `kt*` TEMPLATE_DEFAULTS key) and, for each one, requires a
legibility sample AND runs the Chrome-free CSS legibility audit (`audit_plate_text_px`, floor 64 px canvas) on the HTML it builds.
"""

from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "tests"))
import _harness  # noqa: E402

import web_plate_builder as wpb  # noqa: E402
from test_text_legibility_v79 import V80_PLUS_SAMPLES  # noqa: E402


def registered_kt() -> list[str]:
    """Every registered kinetic template: the registry, not a hand-kept list."""
    return sorted(set(wpb.KINETIC_TYPO_TEMPLATES) | {t for t in wpb.TEMPLATE_DEFAULTS if t.startswith("kt")})


def samples_by_template(extra: list[dict] | None = None) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for s in list(wpb.TEXT_ACCEPTANCE_SAMPLES) + list(V80_PLUS_SAMPLES) + list(extra or []):
        out.setdefault(s["template"], []).append(s)
    return out


def legibility_problems(templates: list[str], by_tpl: dict[str, list[dict]]) -> list[str]:
    """Per kt template: it has a legibility sample, and every sample's plate HTML has no CSS font-size under the 64 px floor."""
    probs: list[str] = []
    for tpl in templates:
        samples = by_tpl.get(tpl, [])
        if not samples:
            probs.append(f"{tpl}: registered but has no legibility sample (add one to test_text_legibility_v79.V80_PLUS_SAMPLES)")
        for smp in samples:
            props = wpb.normalize_props_nfc(smp.get("props") or {})
            w, h = wpb._resolve_template_dimensions(tpl, props, width=smp.get("width"), height=smp.get("height"))
            small = wpb.audit_plate_text_px(wpb.build_template_html(tpl, props, width=w, height=h), float(smp.get("plate_scale", 1.0)))
            if small:
                probs.append(f"{tpl} ({smp.get('name')}): CSS text under {wpb.MIN_OVERLAY_FONT_PX} px: {small[:3]}")
    return probs


def test_kt_ctrl_unsampled_and_undersized_caught() -> None:
    """Negative control: a registered kt template with no sample, and one whose sample CSS is under the floor, are both reported."""
    by = samples_by_template()
    ghost = "kt99_ghost"
    probs = legibility_problems(registered_kt() + [ghost], by)
    assert any(ghost in p and "no legibility sample" in p for p in probs), probs
    tiny = "<style>\n.a { font-size: 30px; }\n</style>"
    assert wpb.audit_plate_text_px(tiny, 1.0) == [(".a", 30.0)]
    orig = wpb.build_template_html
    try:
        wpb.build_template_html = lambda *a, **k: tiny
        probs = legibility_problems(["kt01_kiss_editorial_2line"], by)
    finally:
        wpb.build_template_html = orig
    assert probs and "under 64 px" in probs[0], probs
    print("[PASS] R2a fast: an unsampled kt template and an undersized-CSS kt sample are reported")


def test_kt_ctrl_registry_is_the_source() -> None:
    """Registering a template (here a copy of kt01 under a new id) puts it into the list without touching this file."""
    spec = wpb.KINETIC_TYPO_TEMPLATES["kt01_kiss_editorial_2line"]
    wpb.KINETIC_TYPO_TEMPLATES["kt35_registry_probe"] = spec
    try:
        assert "kt35_registry_probe" in registered_kt()
        probs = legibility_problems(registered_kt(), samples_by_template())
    finally:
        del wpb.KINETIC_TYPO_TEMPLATES["kt35_registry_probe"]
    assert any("kt35_registry_probe" in p and "no legibility sample" in p for p in probs), probs
    print("[PASS] R2a fast: a newly registered kt template is picked up from the registry and fails without a sample")


def test_kt_repo_every_registered_template_legible() -> None:
    kts = registered_kt()
    assert len(kts) >= 34, kts
    probs = legibility_problems(kts, samples_by_template())
    assert probs == [], "\n".join(probs)
    print(f"[PASS] R2a fast: all {len(kts)} registered kt templates have a legibility sample and no CSS text under {wpb.MIN_OVERLAY_FONT_PX} px")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
