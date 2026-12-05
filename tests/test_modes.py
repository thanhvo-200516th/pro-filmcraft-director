#!/usr/bin/env python3
"""Unit & integration tests for v13.0 4-mode framework (fast-mp4, filmcraft-only, filmcraft+playwright, filmcraft+hyperframes) and fallback safety."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "engine"))
sys.path.insert(0, str(SKILL_ROOT / "scripts" / "vendor" / "ovs_core" / "scripts" / "apps" / "craft-handoff" / "tools"))

import composer  # noqa: E402
import fc_build  # noqa: E402
from adapters import filmcraft_adapter, hyperframes_adapter  # noqa: E402


def _make_tiny_media(tmp: Path) -> tuple[Path, Path, Path, Path]:
    """Generate tiny synthetic 2s video, audio wav, transparent alpha .mov, and beats.json for deterministic tests."""
    aroll = tmp / "aroll.mp4"
    wav = tmp / "audio_mix.wav"
    ov_dir = tmp / "overlays"
    ov_dir.mkdir(parents=True, exist_ok=True)
    ov_b01 = ov_dir / "B01.mov"
    ov_b02 = ov_dir / "B02.mov"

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
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=2.2",
            "-c:a", "pcm_s16le", str(wav),
        ],
        check=True,
    )
    for dst in (ov_b01, ov_b02):
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-f", "lavfi", "-i", "color=c=black@0.0:s=360x640:r=30:d=1.0,format=rgba",
                "-c:v", "qtrle", "-pix_fmt", "argb", str(dst),
            ],
            check=True,
        )

    beats_doc = {
        "beats": [
            {
                "beat_id": "B01",
                "start_s": 0.0,
                "end_s": 1.0,
                "duration_s": 1.0,
                "headline_text": "Ảnh Sản Phẩm AI",
                "subtitle_text": "Khóa kết cấu vật liệu chuẩn studio",
                "text_anim_style": "hook_3d_tilt_impact",
            },
            {
                "beat_id": "B02",
                "start_s": 1.0,
                "end_s": 2.0,
                "duration_s": 1.0,
                "headline_text": "01 Khóa Kết Cấu",
                "subtitle_text": "Bước 1 giữ nguyên chất liệu thật",
                "text_anim_style": "brush_highlight_3font",
            },
        ]
    }
    beats_p = tmp / "beats.json"
    beats_p.write_text(json.dumps(beats_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return aroll, wav, ov_dir, beats_p


def test_mode_choices_and_adapter_help() -> None:
    assert composer.VALID_MODES == ("fast-mp4", "filmcraft-only", "filmcraft+playwright", "filmcraft+hyperframes")
    for rel in ("engine/composer.py", "engine/adapters/filmcraft_adapter.py", "engine/adapters/hyperframes_adapter.py"):
        pr = subprocess.run([sys.executable, str(SKILL_ROOT / rel), "--help"], capture_output=True, text=True, timeout=30)
        assert pr.returncode == 0, f"{rel} --help failed: {pr.stderr}"
    print("[PASS] 4-mode CLI choices & adapter --help checks")


def test_filmcraft_adapter_specs_validate() -> None:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        aroll, wav, ov_dir, beats_p = _make_tiny_media(tmp)
        beats = json.loads(beats_p.read_text(encoding="utf-8"))["beats"]

        # 1) filmcraft-only (native_text)
        spec_native = filmcraft_adapter.build_craft_spec(
            name="Test_FilmCraft_Only",
            input_video=aroll,
            beats=beats,
            audio_mix_wav=wav,
            paper_bg_mp4=None,
            overlay_mode="native_text",
            fps=60.0,
        )
        unsup_native = fc_build.validate(spec_native)
        assert unsup_native == [], f"Unexpected unsupported keys in native_text spec: {unsup_native}"
        track_names_native = [t["name"] for t in spec_native["tracks"]]
        assert "V1_Aroll" in track_names_native
        assert "T1_Headlines_Native" in track_names_native
        assert "T2_Subtitles_Native" in track_names_native
        assert "A1_Master_Audio" in track_names_native
        assert len(spec_native["markers"]) == 2

        # 2) filmcraft+playwright / filmcraft+hyperframes (alpha_mov)
        spec_alpha = filmcraft_adapter.build_craft_spec(
            name="Test_FilmCraft_Alpha",
            input_video=aroll,
            beats=beats,
            overlay_dir=ov_dir,
            audio_mix_wav=wav,
            paper_bg_mp4=None,
            overlay_mode="alpha_mov",
            fps=60.0,
        )
        unsup_alpha = fc_build.validate(spec_alpha)
        assert unsup_alpha == [], f"Unexpected unsupported keys in alpha_mov spec: {unsup_alpha}"
        track_names_alpha = [t["name"] for t in spec_alpha["tracks"]]
        assert "V1_Aroll" in track_names_alpha
        assert "V3_Alpha_Overlays" in track_names_alpha
        assert "A1_Master_Audio" in track_names_alpha
        v3 = next(t for t in spec_alpha["tracks"] if t["name"] == "V3_Alpha_Overlays")
        assert len(v3["clips"]) == 2
        print("[PASS] filmcraft_adapter generates fc_build-validated specs for native_text & alpha_mov")


def test_hyperframes_adapter_fallback_and_logging() -> None:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        _, _, ov_dir, beats_p = _make_tiny_media(tmp)
        rep_p = tmp / "hf_report.json"

        # Case A: Forced fallback via CLI -> verify stderr log + JSON report
        pr = subprocess.run(
            [
                sys.executable, str(SKILL_ROOT / "engine" / "adapters" / "hyperframes_adapter.py"),
                "--beats", str(beats_p),
                "--overlay-dir", str(ov_dir),
                "--report-out", str(rep_p),
                "--skip-if-existing",
                "--force-fallback",
            ],
            capture_output=True, text=True, timeout=30,
        )
        assert pr.returncode == 0, f"hyperframes_adapter CLI failed: {pr.stderr}"
        assert "[hyperframes_adapter] FALLBACK -> playwright_v12.5" in pr.stderr, pr.stderr
        rep = json.loads(rep_p.read_text(encoding="utf-8"))
        assert rep["fallback_triggered"] is True
        assert rep["actual_backend"] == "playwright_v12.5"
        assert rep["reused_existing_overlays"] == 2
        assert "B02" in rep["fallback_beats"] and rep["per_beat_backend"]["B01"] == "playwright_v12.5 (standard)"

        # Case B: Broken HYPERFRAMES_BIN -> detect_hyperframes_cli flags unhealthy & triggers fallback
        env = dict(os.environ)
        env["HYPERFRAMES_BIN"] = "/bin/false"
        pr2 = subprocess.run(
            [
                sys.executable, str(SKILL_ROOT / "engine" / "adapters" / "hyperframes_adapter.py"),
                "--beats", str(beats_p),
                "--overlay-dir", str(ov_dir),
                "--report-out", str(tmp / "hf_report_broken.json"),
                "--skip-if-existing",
            ],
            capture_output=True, text=True, env=env, timeout=30,
        )
        assert pr2.returncode == 0, pr2.stderr
        assert "FALLBACK -> playwright_v12.5" in pr2.stderr
        rep2 = json.loads((tmp / "hf_report_broken.json").read_text(encoding="utf-8"))
        assert rep2["fallback_triggered"] is True
        assert "unhealthy" in rep2["fallback_reason"]

        # Case C: Composition wrapper & ~30% hero motion allocation check
        beats = json.loads(beats_p.read_text(encoding="utf-8"))["beats"]
        hf_t, pw_t = hyperframes_adapter.select_hyperframes_beats(beats)
        assert [b["beat_id"] for b in hf_t] == ["B02"], hf_t
        assert [b["beat_id"] for b in pw_t] == ["B01"], pw_t
        import overlay_renderer as ov  # noqa: E402
        html_b02 = ov.build_beat_html(beats[1], style_name="editorial_pinterest")
        comp_meta = hyperframes_adapter.build_hyperframes_composition(beats[1], html_b02, tmp / "comp_B02", fps=30)
        idx_html = Path(comp_meta["index_html"]).read_text(encoding="utf-8")
        assert 'data-composition-id="B02"' in idx_html
        assert 'data-duration="1.000"' in idx_html
        assert 'data-fps="30"' in idx_html
        assert 'window.__timelines["B02"]' in idx_html
        assert "file:///" not in idx_html, "All local font/media file:// URIs must be rewritten to assets/local/"
        assert comp_meta["rewritten_assets"] >= 5
        print("[PASS] hyperframes_adapter composition wrapper, ~30% beat routing & fallback logging")


def test_composer_dry_run_all_four_modes() -> None:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        aroll, wav, ov_dir, beats_p = _make_tiny_media(tmp)

        # 1) fast-mp4 (v12.5.0 default)
        pr_fast = subprocess.run(
            [
                sys.executable, str(SKILL_ROOT / "engine" / "composer.py"),
                "--input", str(aroll), "--beats", str(beats_p), "--out", str(tmp / "out.mp4"),
                "--preview-sample", "--dry-run",
            ],
            capture_output=True, text=True, timeout=30,
        )
        assert pr_fast.returncode == 0, pr_fast.stderr
        assert "-color_range tv" in pr_fast.stdout and "lutyuv=y='clip(val,22,233)'" in pr_fast.stdout and "-t 15.0" in pr_fast.stdout

        # 2) filmcraft-only
        pr_fc = subprocess.run(
            [
                sys.executable, str(SKILL_ROOT / "engine" / "composer.py"),
                "--mode", "filmcraft-only", "--input", str(aroll), "--beats", str(beats_p),
                "--audio-mix", str(wav), "--out", str(tmp / "fc_only.mp4"), "--dry-run",
            ],
            capture_output=True, text=True, timeout=30,
        )
        assert pr_fc.returncode == 0, pr_fc.stderr
        j_fc = json.loads(pr_fc.stdout)
        assert j_fc["mode"] == "filmcraft-only" and j_fc["overlay_mode"] == "native_text"
        assert "T1_Headlines_Native" in j_fc["tracks"]

        # 3) filmcraft+playwright
        pr_pw = subprocess.run(
            [
                sys.executable, str(SKILL_ROOT / "engine" / "composer.py"),
                "--mode", "filmcraft+playwright", "--input", str(aroll), "--beats", str(beats_p),
                "--overlay-dir", str(ov_dir), "--audio-mix", str(wav), "--out", str(tmp / "fc_pw.mp4"), "--dry-run",
            ],
            capture_output=True, text=True, timeout=30,
        )
        assert pr_pw.returncode == 0, pr_pw.stderr
        j_pw = json.loads(pr_pw.stdout)
        assert j_pw["mode"] == "filmcraft+playwright" and j_pw["overlay_mode"] == "alpha_mov"
        assert "V3_Alpha_Overlays" in j_pw["tracks"]

        # 4) filmcraft+hyperframes
        pr_hf = subprocess.run(
            [
                sys.executable, str(SKILL_ROOT / "engine" / "composer.py"),
                "--mode", "filmcraft+hyperframes", "--input", str(aroll), "--beats", str(beats_p),
                "--overlay-dir", str(ov_dir), "--audio-mix", str(wav), "--out", str(tmp / "fc_hf.mp4"), "--dry-run",
            ],
            capture_output=True, text=True, timeout=30,
        )
        assert pr_hf.returncode == 0, pr_hf.stderr
        j_hf = json.loads(pr_hf.stdout)
        assert j_hf["mode"] == "filmcraft+hyperframes" and j_hf["overlay_mode"] == "alpha_mov"
        assert isinstance(j_hf["hyperframes_report"], dict)
        print("[PASS] composer.py --dry-run across all 4 modes (fast-mp4, filmcraft-only, filmcraft+playwright, filmcraft+hyperframes)")


if __name__ == "__main__":
    test_mode_choices_and_adapter_help()
    test_filmcraft_adapter_specs_validate()
    test_hyperframes_adapter_fallback_and_logging()
    test_composer_dry_run_all_four_modes()
    print("ALL MODE TESTS PASSED")
