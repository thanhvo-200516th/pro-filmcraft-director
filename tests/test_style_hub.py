#!/usr/bin/env python3
"""Comprehensive tests for Multi-Style Hub (`styles/registry.json`, `engine/style_hub.py`,
`composer.py --list-styles`, invalid style handling, 2x4 style×mode dry-run matrix,
and strict style isolation / anti-regression of `editorial_pinterest`).
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "engine"))
sys.path.insert(0, str(SKILL_ROOT / "training"))

import composer  # noqa: E402
import notes_to_rules as ntr  # noqa: E402
import style_hub  # noqa: E402


def _make_tiny_inputs(tmp: Path) -> tuple[Path, Path, Path, Path]:
    aroll = tmp / "aroll.mp4"
    wav = tmp / "mix.wav"
    ov_dir = tmp / "overlays"
    ov_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=c=0x1e293b:s=360x640:r=30:d=2.2",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2.2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(aroll),
        ],
        check=True,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=2.2", "-c:a", "pcm_s16le", str(wav)],
        check=True,
    )
    beats_doc = {
        "beats": [
            {
                "beat_id": "B01", "start_s": 0.0, "end_s": 1.1, "duration_s": 1.1,
                "emotion_role": "HOOK", "headline_text": "Demo Hub", "subtitle_text": "Kiểm thử bộ định tuyến đa style.",
                "text_anim_style": "vertical_kinetic_stack",
            },
            {
                "beat_id": "B02", "start_s": 1.1, "end_s": 2.2, "duration_s": 1.1,
                "emotion_role": "CTA", "headline_text": 'Bình luận "HUB"', "subtitle_text": 'Hãy bình luận "HUB" bên dưới nhé.',
                "text_anim_style": "handwritten_script_glow",
            },
        ]
    }
    beats_p = tmp / "beats.json"
    beats_p.write_text(json.dumps(beats_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return aroll, wav, ov_dir, beats_p


def test_registry_schema_and_style_pack_contracts() -> None:
    reg = style_hub.load_registry()
    assert reg["default_style"] == "editorial_pinterest"
    req_files = reg["contract"]["required_files"]
    assert set(req_files) >= {"manifest.json", "style_dna.md", "preset.json", "rules.md"}

    styles = style_hub.list_registered_styles()
    ids = [s["style_id"] for s in styles]
    assert {"editorial_pinterest", "neon_hud_tutorial", "cinema_podcast_coral"} <= set(ids), ids

    for sp in styles:
        sdir = Path(sp["style_dir"])
        for fname in req_files:
            assert (sdir / fname).is_file(), f"Style {sp['style_id']} missing required contract file: {fname}"
        m = sp["manifest"]
        for key in ("style_id", "display_name", "version", "description", "aliases", "default_mode", "components", "fallback"):
            assert key in m, f"Style {sp['style_id']} manifest missing key: {key}"
        assert isinstance(m["aliases"], list) and len(m["aliases"]) >= 3
        if m.get("has_custom_adapter"):
            assert sp["adapter_path"] and Path(sp["adapter_path"]).is_file()
            mod = style_hub.load_style_adapter(sp)
            assert mod is not None and callable(getattr(mod, "run_style_pipeline", None))
        else:
            assert style_hub.load_style_adapter(sp) is None

    # Natural-language alias matching for Agent EDIT MODE
    assert style_hub.resolve_style_by_query("dựng video kiểu editorial cũ")["style_id"] == "editorial_pinterest"
    assert style_hub.resolve_style_by_query("làm giúp mình kiểu hud xanh chanh")["style_id"] == "neon_hud_tutorial"
    assert style_hub.resolve_style_by_query("tech tutorial")["style_id"] == "neon_hud_tutorial"
    assert style_hub.resolve_style_by_query("dựng kiểu podcast điện ảnh chữ đỏ san hô")["style_id"] == "cinema_podcast_coral"
    print(f"[PASS] styles/registry.json schema, Plug & Play contracts & alias resolution ({len(styles)} styles)")


def test_list_styles_and_invalid_style_error() -> None:
    pr = subprocess.run(
        [sys.executable, str(SKILL_ROOT / "engine" / "composer.py"), "--list-styles"],
        capture_output=True, text=True, timeout=20,
    )
    assert pr.returncode == 0, pr.stderr
    assert "editorial_pinterest [DEFAULT]" in pr.stdout
    assert "neon_hud_tutorial" in pr.stdout
    assert "Aliases" in pr.stdout

    # Invalid style_id MUST fail clearly and list all registered styles
    pr_bad = subprocess.run(
        [
            sys.executable, str(SKILL_ROOT / "engine" / "composer.py"),
            "--style", "nonexistent_style_xyz",
            "--input", "in.mp4", "--out", "out.mp4", "--dry-run",
        ],
        capture_output=True, text=True, timeout=20,
    )
    assert pr_bad.returncode != 0
    assert "Unknown style_id 'nonexistent_style_xyz'" in pr_bad.stderr
    assert "editorial_pinterest" in pr_bad.stderr and "neon_hud_tutorial" in pr_bad.stderr
    print("[PASS] composer.py --list-styles & clear error message on unknown --style")


def test_style_x_mode_matrix_dry_run_and_zero_hardcode() -> None:
    # Ensure composer.py has ZERO hardcoded `args.style == "neon_hud_tutorial"` branching!
    comp_src = (SKILL_ROOT / "engine" / "composer.py").read_text(encoding="utf-8")
    assert 'args.style == "neon_hud_tutorial"' not in comp_src, "composer.py must dispatch dynamically via style_hub!"
    assert "style_hub.load_style_adapter" in comp_src

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        aroll, wav, ov_dir, beats_p = _make_tiny_inputs(tmp)
        for sid in style_hub.get_valid_style_ids():
            for mode in composer.VALID_MODES:
                pr = subprocess.run(
                    [
                        sys.executable, str(SKILL_ROOT / "engine" / "composer.py"),
                        "--style", sid, "--mode", mode,
                        "--input", str(aroll), "--beats", str(beats_p),
                        "--audio-mix", str(wav), "--overlay-dir", str(ov_dir),
                        "--out", str(tmp / f"{sid}_{mode}.mp4"), "--dry-run",
                    ],
                    capture_output=True, text=True, timeout=30,
                )
                assert pr.returncode == 0, f"Failed ({sid} x {mode}): {pr.stderr}"
                if sid == "editorial_pinterest" and mode == "fast-mp4":
                    assert "-color_range tv" in pr.stdout and "lutyuv=y='clip(val,22,233)'" in pr.stdout
                else:
                    payload = json.loads(pr.stdout)
                    assert payload["mode"] == mode
                    if sid == "neon_hud_tutorial":
                        assert payload["style"] == "neon_hud_tutorial"
    print(f"[PASS] Full {len(style_hub.get_valid_style_ids())}x{len(composer.VALID_MODES)} style×mode --dry-run matrix & dynamic adapter dispatch")


def test_style_isolation_rules_and_editorial_untouched() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "brain").mkdir()
        (root / "brain" / "02_rhythm_pacing_flow.md").write_text("# Global Rhythm\n", encoding="utf-8")
        (root / "styles" / "editorial_pinterest").mkdir(parents=True)
        (root / "styles" / "neon_hud_tutorial").mkdir(parents=True)
        (root / "styles" / "editorial_pinterest" / "rules.md").write_text("# Editorial Rules\n", encoding="utf-8")
        (root / "styles" / "neon_hud_tutorial" / "rules.md").write_text("# Neon Rules\n", encoding="utf-8")

        notes = ntr.parse_notes("00:15 [PACING] Chỉ áp riêng cho neon_hud_tutorial.\n00:22 [TYPO] Giữ chữ neon sáng rõ.\n")
        counts = ntr.apply_notes(notes, style="neon_hud_tutorial", style_isolated=True, root=root)
        assert counts == {"styles/neon_hud_tutorial/rules.md": 2}, counts
        assert "neon_hud_tutorial" not in (root / "styles" / "editorial_pinterest" / "rules.md").read_text(encoding="utf-8")
        assert "neon_hud_tutorial" not in (root / "brain" / "02_rhythm_pacing_flow.md").read_text(encoding="utf-8")
    print("[PASS] Strict style isolation: neon_hud_tutorial rules never leak into editorial_pinterest or global brain/")


if __name__ == "__main__":
    test_registry_schema_and_style_pack_contracts()
    test_list_styles_and_invalid_style_error()
    test_style_x_mode_matrix_dry_run_and_zero_hardcode()
    test_style_isolation_rules_and_editorial_untouched()
    print("ALL STYLE HUB TESTS PASSED")
