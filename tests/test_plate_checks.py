#!/usr/bin/env python3
"""R8b.rendered_fonts_declared (SPEC 1.7): every family a plate draws is the requested one or its declared fallback; master_gate
requires an ok fonts report whose plate shas match overlays_final.

Negative controls (each must fail when the R8b enforcement is disabled):
  test_r8b_undeclared_family_raises          pure: {'family': 'DejaVu Sans', 'glyphCount': 12} on a Be Vietnam Pro plate -> raise
  test_r8b_brand_critical_substitution_raises DFVN West West -> Barlow Condensed under --profile dviet -> raise
  test_r8b_missing_report_exit2              plate_checks.check_fonts_report without fonts_report.json -> InputError (exit 2)
  test_r8b_stale_or_bad_report_rejected      a plate edited after the audit, or a report with ok:false -> error findings, REJECTED
  test_r8b_real_chrome_undeclared_font       real Chrome: font-family 'NoSuchFont123' -> the engine's fontsUsed audit raises
Positive controls:
  test_r8b_declared_substitution_recorded    Studio Mono drawn with JetBrains Mono (its fallback) is a recorded substitution
  test_r8b_report_ok_passes                  a fresh ok report with matching shas -> no finding, VERIFIED
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "tests"))
import _harness  # noqa: E402

import font_manifest as fm  # noqa: E402
import gate_api as ga  # noqa: E402
import plate_checks as pc  # noqa: E402
import rules_ledger as rl  # noqa: E402

RULE = "R8b.rendered_fonts_declared"


def _raises(exc: type[BaseException], fn, *a, **k) -> BaseException | None:
    try:
        fn(*a, **k)
    except exc as e:  # noqa: BLE001 - the expected exception is the result
        return e
    return None


def _resolved() -> list[dict]:
    """A fixed resolution (independent of the machine): Studio Mono and DFVN missing, served by their fallbacks."""
    def item(fam, names, fallback=None, chain=(), critical=False, profiles=()):
        return {"family": fam, "platform_names": list(names), "fallback_used": fallback, "fallback_chain": list(chain),
                "brand_critical": critical, "brand_critical_profiles": list(profiles)}
    return [item("Be Vietnam Pro", ["Be Vietnam Pro", "Be Vietnam Pro ExtraBold"]),
            item("JetBrains Mono", ["JetBrains Mono"]), item("Barlow Condensed", ["Barlow Condensed"]),
            item("Studio Mono", ["JetBrains Mono"], "JetBrains Mono", ["JetBrains Mono"]),
            item("DFVN West West", ["Barlow Condensed"], "Barlow Condensed", ["Barlow Condensed"], profiles=["dviet"])]


def test_r8b_undeclared_family_raises() -> None:
    used = [{"label": "#hero", "text": "giá trị", "requested": "Be Vietnam Pro", "fonts": [{"family": "DejaVu Sans", "glyphCount": 12}]}]
    err = _raises(fm.FontError, fm.check_fonts_used, used, _resolved())
    assert err is not None and "DejaVu Sans" in str(err), f"an undeclared family must raise FontError, got {err!r}"
    err = _raises(fm.FontError, fm.check_fonts_used, [{"requested": "NoSuchFont123", "fonts": [{"familyName": "Liberation Serif",
                                                                                                 "glyphCount": 3}]}], _resolved())
    assert err is not None and "NoSuchFont123" in str(err), err
    err = _raises(fm.FontError, fm.check_fonts_used, None, _resolved())
    assert err is not None, "a plate result without fontsUsed must raise"
    print("[PASS] R8b: DejaVu Sans on a Be Vietnam Pro plate, an undeclared request and a missing report all raise")


def test_r8b_brand_critical_substitution_raises() -> None:
    used = [{"requested": "DFVN West West", "fonts": [{"familyName": "Barlow Condensed", "glyphCount": 9}]}]
    assert fm.check_fonts_used(used, _resolved(), profile="default")[0]["fallback"] == "Barlow Condensed"
    err = _raises(fm.FontError, fm.check_fonts_used, used, _resolved(), "dviet")
    assert err is not None and "brand-critical" in str(err), f"a brand-critical substitution must raise, got {err!r}"
    print("[PASS] R8b: DFVN West West -> Barlow Condensed is fatal under --profile dviet")


def test_r8b_declared_substitution_recorded() -> None:
    used = [{"label": "#mono", "text": "0123", "requested": "Studio Mono", "fonts": [{"familyName": "JetBrains Mono", "glyphCount": 4}]},
            {"label": "#hero", "text": "giá", "requested": "Be Vietnam Pro", "fonts": [{"familyName": "Be Vietnam Pro ExtraBold",
                                                                                       "glyphCount": 3}, {"familyName": "Arimo", "glyphCount": 0}]}]
    subs = fm.check_fonts_used(used, _resolved())
    assert [(s["requested"], s["used"]) for s in subs] == [("Studio Mono", "JetBrains Mono")], subs
    print("[PASS] R8b: a declared fallback is a recorded substitution, the requested family's own faces are not")


class _Ctx:
    def __init__(self, work: Path, overlays: list[dict]) -> None:
        self.work, self.overlays = work, overlays


def _plates(td: Path, audit_ok: bool = True) -> tuple[Path, list[dict]]:
    plates = td / "plates"
    plates.mkdir()
    ovs = []
    for k in range(2):
        p = plates / f"kt{k:02d}.mov"
        p.write_bytes(f"synthetic plate {k}".encode())
        ovs.append({"src": str(p), "at": float(k), "dur": 1.0})
    audit = {"ok": audit_ok, "substitutions": [], "violations": [] if audit_ok else ["#hero: 3 glyph(s) drawn with 'DejaVu Sans'"]}
    fm.write_fonts_report([{"path": o["src"], "audit": audit} for o in ovs], "0" * 64)
    return plates, ovs


def test_r8b_report_ok_passes() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_r8b_") as tdn:
        _plates_dir, ovs = _plates(Path(tdn))
        findings = pc.check_fonts_report(_Ctx(Path(tdn), ovs))
        assert findings == [], findings
        assert rl.verdict(findings, [], []) == ("VERIFIED", ga.EXIT_OK)
    assert any(RULE in c.rules and c.fn is pc.check_fonts_report for c in pc.CHECKS)
    print("[PASS] R8b: an ok fonts report with matching plate shas -> no finding")


def test_r8b_missing_report_exit2() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_r8b_") as tdn:
        plates, ovs = _plates(Path(tdn))
        (plates / fm.REPORT_NAME).unlink()
        err = _raises(ga.InputError, pc.check_fonts_report, _Ctx(Path(tdn), ovs))
        assert err is not None and fm.REPORT_NAME in str(err), f"a missing fonts report must raise InputError (exit 2), got {err!r}"
    print("[PASS] R8b: missing fonts_report.json -> InputError (master_gate exit 2)")


def test_r8b_stale_or_bad_report_rejected() -> None:
    with tempfile.TemporaryDirectory(prefix="pfd_r8b_") as tdn:
        _plates_dir, ovs = _plates(Path(tdn))
        Path(ovs[1]["src"]).write_bytes(b"edited after the audit")
        findings = pc.check_fonts_report(_Ctx(Path(tdn), ovs))
        assert [f.rule for f in findings] == [RULE] and "sha256" in findings[0].detail and findings[0].t == 1.0, findings
        assert rl.verdict(findings, [], []) == ("REJECTED", ga.EXIT_REJECTED)
    with tempfile.TemporaryDirectory(prefix="pfd_r8b_") as tdn:
        _plates_dir, ovs = _plates(Path(tdn), audit_ok=False)
        findings = pc.check_fonts_report(_Ctx(Path(tdn), ovs))
        assert len(findings) == 3 and all(f.rule == RULE and f.severity == "error" for f in findings), findings
        assert rl.verdict(findings, [], []) == ("REJECTED", ga.EXIT_REJECTED)
    print("[PASS] R8b: a stale plate sha or a not-ok report -> error findings, REJECTED")


def test_r8b_real_chrome_undeclared_font() -> None:
    import web_plate_builder as wpb

    html = ("<html><head><style>body{margin:0;background:transparent}</style></head><body>"
            "<div style=\"font-family:'NoSuchFont123';font-size:40px;color:#fff\">abc</div></body></html>")
    with tempfile.TemporaryDirectory(prefix="pfd_r8b_chrome_") as tdn:
        td = Path(tdn)
        (td / "p.html").write_text(html, encoding="utf-8")
        job = {"html": str(td / "p.html"), "out": str(td / "plates" / "p.png"), "mode": "still", "width": 64, "height": 64,
               "scale": 1.0, "fps": 30, "frames": 1}
        (td / "plates").mkdir()
        results = wpb._run_engine_batch([job], td, concurrency=1, alpha_codec="qtrle", quiet=True)
        assert results[0].get("fontsUsed"), f"the engine must report fontsUsed: {results[0]}"
        err = _raises(fm.FontError, wpb._audit_plate_fonts, results, [td / "plates" / "p.png"], fm.resolve_all_cached(), "default")
        assert err is not None and "NoSuchFont123" in str(err), f"an undeclared font in real Chrome must raise, got {err!r}"
        rep = json.loads((td / "plates" / fm.REPORT_NAME).read_text(encoding="utf-8"))
        assert rep["ok"] is False and rep["plates"]["p.png"]["violations"], rep
    print("[PASS] R8b: real Chrome, font-family 'NoSuchFont123' -> CDP fontsUsed audit raises and the report says ok:false")


if __name__ == "__main__":
    raise SystemExit(_harness.main(globals()))
