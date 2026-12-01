#!/usr/bin/env python3
"""plate_checks.py (v10.0.2, G2): master_gate checks on the delivered plates (SPEC 2.1 check modules).

  check_fonts_report(ctx)   R8b.rendered_fonts_declared: every overlay plate of overlays_final.json was rendered by
                            web_plate_builder.render_web_plates_batch, whose <plate dir>/fonts_report.json must exist (else
                            gate_api.InputError, exit 2), be `ok: true`, list the plate, and carry the sha256 of the plate file as
                            it is now (a re-rendered or edited plate makes the report stale). Each problem is an error Finding.

CHECKS is the explicit list master_gate imports.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_TOOLS = Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

import rules_ledger  # noqa: E402
from font_manifest import REPORT_NAME, sha256_file  # noqa: E402
from gate_api import Check, Finding, GateContext, InputError  # noqa: E402

RULE_FONTS = "R8b.rendered_fonts_declared"


def _plate_path(ctx: GateContext, src: str) -> Path:
    p = Path(str(src))
    return p if p.is_absolute() else Path(ctx.work) / p


def _load_report(path: Path) -> dict:
    if not path.is_file():
        raise InputError(f"{RULE_FONTS}: {path} is missing: plates must be rendered by web_plate_builder.render_web_plates_batch, "
                         "which audits the fonts every plate drew")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputError(f"{RULE_FONTS}: {path} is not readable JSON: {exc}") from exc
    if not isinstance(doc, dict) or not isinstance(doc.get("plates"), dict):
        raise InputError(f"{RULE_FONTS}: {path} has no `plates` object")
    return doc


def check_fonts_report(ctx: GateContext) -> list[Finding]:
    """R8b on the master's overlay plates (see the module doc). Returns error Findings; raises InputError for a missing report."""
    reports: dict[Path, dict] = {}
    out: list[Finding | None] = []
    for i, ov in enumerate(ctx.overlays or []):
        if not isinstance(ov, dict) or not ov.get("src"):
            raise InputError(f"{RULE_FONTS}: overlays_final entry #{i} has no src")
        plate = _plate_path(ctx, ov["src"])
        if not plate.is_file():
            raise InputError(f"{RULE_FONTS}: overlay #{i} plate {plate} does not exist")
        rp = plate.parent / REPORT_NAME
        if rp not in reports:
            reports[rp] = _load_report(rp)
            bad = sorted(k for k, v in reports[rp]["plates"].items() if not (isinstance(v, dict) and v.get("ok") is True))
            out.append(rules_ledger.report(RULE_FONTS, reports[rp].get("ok") is True and not bad,
                                           f"{rp}: fonts report is not ok (plates with undeclared fonts: {bad or 'none listed'})"))
        entry = reports[rp]["plates"].get(plate.name)
        at = float(ov["at"]) if isinstance(ov.get("at"), (int, float)) else None
        if not isinstance(entry, dict):
            out.append(rules_ledger.report(RULE_FONTS, False, f"plate {plate.name} is not in {rp}: its fonts were never audited", t=at))
            continue
        sha = sha256_file(plate)
        out.append(rules_ledger.report(RULE_FONTS, entry.get("sha256") == sha, f"plate {plate.name}: sha256 {sha[:12]} differs from "
                                       f"the audited {str(entry.get('sha256'))[:12]} in {rp} (re-rendered or edited after the audit)", t=at))
        out.append(rules_ledger.report(RULE_FONTS, entry.get("ok") is True, f"plate {plate.name} drew undeclared fonts: "
                                       f"{entry.get('violations')}", t=at))
    return [f for f in out if f is not None]


CHECKS: list[Check] = [Check((RULE_FONTS,), check_fonts_report, ("B",))]
