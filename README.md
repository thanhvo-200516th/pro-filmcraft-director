# Pro FilmCraft Director (`pro-filmcraft-director` · v11.0.0)

Skill dựng video dọc `9:16` (`1080×1920 @ 60 fps`) từ một video talking-head thô, một thư mục clip hoặc một `.fcproj` có sẵn. Skill cho ra **MP4 master** và **`.fcproj` chỉnh sửa được** trong FilmCraft, với chữ động tiếng Việt đúng nguyên văn, B-roll, SFX và âm thanh chuẩn `-14 LUFS`.

Điểm khác biệt của bản này là **hệ luật "không mắc lại lần nào"**: mọi lỗi từng gặp đều là một luật trong sổ luật, được đo trên **video master đã dựng** (không đo kế hoạch hay bản nền) và có ca thử cố tình vi phạm trong bộ test.

![Năm khung mẫu của master demo Look S: hook B-roll kèm PiP, thẻ trên giấy sáng, neon trên nền đen, số lớn trên đầu, B-roll PiP](docs/assets/demo_v11_look_s_frames.jpg)

*Năm khung lấy từ master demo đã qua `master_gate` (1,5 s · 7,5 s · 12 s · 28,2 s · 38,2 s). Các mốc 7,5 s, 28,2 s và 38,2 s là những chỗ từng bị lỗi tương phản, số đè chữ và chữ đè viền thẻ.*

---

## Mục lục

1. [Cấu trúc thư mục và vai trò](#1-cấu-trúc-thư-mục-và-vai-trò)
2. [Các module chính](#2-các-module-chính)
3. [Cấu trúc dữ liệu](#3-cấu-trúc-dữ-liệu)
4. [Quy trình end-to-end](#4-quy-trình-end-to-end)
5. [Hệ luật và cổng cuối `master_gate`](#5-hệ-luật-và-cổng-cuối-master_gate)
6. [Cài đặt và chạy nhanh](#6-cài-đặt-và-chạy-nhanh)
7. [Kiểm thử](#7-kiểm-thử)
8. [Môi trường server (container)](#8-môi-trường-server-container)
9. [Giới hạn đã biết](#9-giới-hạn-đã-biết)

---

## 1. Cấu trúc thư mục và vai trò

```text
pro-filmcraft-director/
├── SKILL.md                 # Hợp đồng của skill: quy trình, luật, lệnh chuẩn (nguồn sự thật, version nằm ở đây)
├── README.md                # Tài liệu này
├── install.sh               # Cài đặt + chạy env_status + gắn pre-push hook
├── requirements.txt         # Gói Python của venv video-skills
├── scripts/                 # Mã chạy
│   ├── run_director.sh      # Track A: chạy 1 lệnh cho cả quy trình
│   ├── env_status.py        # Kiểm tra môi trường (Node, Chrome, ffmpeg, RVM, Whisper, font...)
│   ├── *.py                 # Động cơ chữ động, camera, motion, 3D, SFX (xem mục 2)
│   ├── web_cinema_plate_engine.mjs   # Chrome headless dựng plate chữ động RGBA
│   ├── tools/               # Công cụ không trạng thái, mỗi file một việc (xem mục 2)
│   └── vendor/ovs_core/     # Mã kế thừa (cầu nối FilmCraft, kiểm âm thanh), có PROVENANCE.md ghi sha
├── presets/                 # Cấu hình dạng JSON: luật, ngưỡng, profile âm thanh, font, SFX, mẫu cảnh
├── styles/                  # 7 hộp Style-DNA (*.dna.json) cho Track A
├── packs/industries/        # 10 gói ngành phi-SaaS (*.pack.json)
├── data/                    # Tài nguyên nhỏ: text_vi.json, bộ dò mặt YuNet/Haar
├── references/              # 36 tài liệu tham chiếu đánh số 01..36 + ảnh minh họa
├── templates/               # edit_plan_viewer.html (xem trước kế hoạch dựng)
├── docs/                    # Tiến độ skill và ảnh minh họa
│   └── assets/              # Ảnh nhẹ nhúng trong README
└── tests/                   # Bộ kiểm thử có harness riêng (không dùng pytest)
```

| Thư mục | Vai trò |
|---|---|
| `scripts/tools/` | Các bước của dây chuyền: probe, lập cảnh, dựng, gate, giao hàng. Mỗi file là một CLI độc lập. |
| `presets/` | Mọi con số và danh mục chạy được. `rules_ledger.json` là sổ luật, `profile_overrides.json` là profile âm thanh. |
| `tests/` | Mỗi luật có ca đạt và ca vi phạm. `run_all.py` chạy tất cả. `fixtures_render_gate/` giữ vài ảnh cắt nhỏ từ video thật. |
| `references/` | Giải thích "vì sao" cho từng quyết định (typography, loudness, Look S, RVM...). |

> Mô hình nặng, venv, video tạm và `.fcproj` **không** nằm trong repo (xem `.gitignore`). Mô hình RVM được trỏ bằng biến môi trường `PFD_RVM_MODEL`.

---

## 2. Các module chính

### 2.1 Chuẩn bị và lập kế hoạch

| Module | Việc |
|---|---|
| `scripts/env_status.py` | Preflight: Node ≥ 22, Chrome, ffmpeg, FilmCraft, venv, Whisper `small`, font, mô hình RVM. Thoát `1` khi `--strict` mà thiếu mục bắt buộc. |
| `tools/probe_and_align.py` | Phiên âm (Whisper), căn từ, đo xung nhịp, kiểm tra nguồn (R11b) → `words_tl.json`, `media_probe.json`, `workspace_context.json`. |
| `tools/silence_cut.py`, `speed_media.py` | Cắt lặng và đổi tốc độ **trước** probe. Sau khi có spec thì không được chạy lại vì mốc thời gian sẽ lệch. |
| `tools/studio_recipe.py` | Xếp các cảnh Look S (A1, A2, B, P, N, S, H) lên timeline lời nói → `scenes.json`. |
| `tools/beats_from_words.py` | Chia lời thành các nhịp chữ (`beats.json`). |
| `tools/asr_fixes.py` + `presets/asr_fixes_vi.json` | Sửa lỗi nhận dạng giọng nói đã biết trước khi dàn chữ. |
| `tools/typography_composer.py` | Lập lịch chữ động `kt01..kt34`, chống lặp bố cục, chọn phân cực nền. |

### 2.2 Dựng hình

| Module | Việc |
|---|---|
| `tools/web_plate_builder.py` + `web_cinema_plate_engine.mjs` | Dựng plate chữ động `kt*` bằng Chrome headless, xuất `.mov` có alpha (ProRes 4444 hoặc `qtrle`). |
| `tools/matte_rvm.py` | Tách người bằng RVM → `alpha.npy` + `matte_report.json` (có sha256 mô hình). Cảnh B, S, N, pop-out **bắt buộc** RVM. |
| `tools/look_s_render.py` | Bộ dựng Look S: nền, thẻ đầu, PiP, cutout, B-roll, rồi ghép master. Chế độ `--master` gọi cổng cuối. |
| `tools/fast_studio_compositor.py` | Compositor C/AVX2 một luồng; giữ biên sáng hợp lệ khi dựng. |
| `tools/text_layout.py`, `occupancy.py` | Bản đồ chiếm chỗ dùng chung (mặt, vật phẩm, PiP, số, viền thẻ) để đặt chữ không đè. |
| `tools/flash_presets.py` | Mọi hiệu ứng flash bị chặn ở độ sáng trung bình ≤ 215. |
| `tools/motion_gate.py` | Đo chuyển động hook và nháy sáng. |

### 2.3 Âm thanh, spec, biên dịch

| Module | Việc |
|---|---|
| `tools/voice_prep.py` | Lọc, nén, chỉnh gain vòng kín để giọng vào cửa sổ R3a. |
| `tools/spec_from_plan.py`, `look_s_glue.py` | Plan → spec `.craft.json`, rồi gắn overlay, nền, SFX, nhạc nền. |
| `tools/sfx_auto.py`, `duck_keyframes.py`, `qa_sync.py`, `sfx_shift.py` | Lập SFX, hạ nhạc nền, đo lệch SFX so với hình, dời SFX một lần. |
| `tools/compile_and_verify.py` | Biên dịch `.fcproj` và 8 cổng kiểm. Biên dịch đạt **chưa phải** giao hàng. |

### 2.4 Hệ luật và giao hàng

| Module | Việc |
|---|---|
| `tools/rules_ledger.py` + `presets/rules_ledger.json` | Sổ 41 luật: ngưỡng, nơi thực thi, ca thử. Kiểm tra sổ chính nó (M1..M8). |
| `tools/master_gate.py` | Cổng cuối đo trên master; xuất `master_gate.json`; `--publish` là đường giao hàng duy nhất. |
| `tools/render_checks.py` | Các check đo trên khung hình master (R1, R2, R4, R5, R9b, R10, R11a, G0.fidelity). |
| `tools/plate_checks.py`, `delivery_checks.py` | Check plate (font, độ đọc được) và check giao hàng (âm lượng R3c, ràng buộc A-roll R9a, `.fcproj` ↔ spec). |
| `tools/render_manifest.py` | Sidecar `<video>.render.json` buộc master với đầu vào đã tạo ra nó. |
| `tools/meta_checks.py`, `hygiene_scan.py`, `skill_structure.py`, `sync_version.py`, `pfd_recipe.py` | Kiểm tra cờ/biến môi trường, vệ sinh mã, cấu trúc tài liệu, đồng bộ version, khối công thức sinh tự động. |

### 2.5 Track A (1 lệnh)

`scripts/run_director.sh` → `tools/scene_graph_compiler.py` và `tools/auto_dviet_director.py`: bộ dựng tự động theo Style-DNA và gói ngành, cắt lặng thuần `strict_silence_only` (không mất giọng). Track A **kết thúc bằng `master_gate --track A`**.

---

## 3. Cấu trúc dữ liệu

### 3.1 Đầu vào

| Đầu vào | Mô tả |
|---|---|
| A-roll | Video talking-head (`.mp4`), tốt nhất ≥ 1080p và ≥ 59,94 fps. Nguồn thấp hơn bị R11b từ chối, trừ khi người dùng duyệt ngoại lệ. |
| B-roll | Thư mục clip sạch (không nhiễu, không dùng lại cùng giây nguồn). Thiếu thì R5a từ chối ở bản master. |
| SFX, nhạc nền | Thư mục SFX và `bgm.wav` (tùy chọn). |
| `beats.json` | Danh sách nhịp chữ: `{"anchor": ["trên","đây","là"], "text": "trên\|đây là", "role": "lead"}`. |

### 3.2 Dữ liệu trung gian (thư mục `work/`)

| File | Nội dung chính |
|---|---|
| `words_tl.json` | `version, tier, fps, duration_sec, word_count, words, words_tl, pauses, rms_pauses_20ms, face_metrics, cadence_and_jcut_plan`. Mỗi từ là `[chữ, bắt_đầu, kết_thúc]`. |
| `workspace_context.json` | Kết quả probe: chế độ, tier, `industry_skin`, `format_mode`, fps, độ phân giải. |
| `scenes.json` / `scenes_final.json` | Mỗi cảnh: `id, start, end, mode, kind, chapter, act, family, hue, jewel, render, template, text, broll, broll_ss, broll_y_shift, top_scrim, popout`. |
| `plan.json` | `version, format_mode, industry_skin, color_policy, fps, stats, beats, batch_jobs, craft_clips`. |
| `overlays_final.json` | `{"overlays": [{"src", "at", "dur", "cx", "cy", "orig_w", "orig_h", "scale"}]}`: mỗi plate `kt*.mov` đặt lúc nào, ở đâu. |
| `alpha.npy`, `matte_report.json` | Matte người (uint8 N×h×w) và báo cáo: `backend` (phải là `rvm`), `model_sha256`, `frames`, `aroll_sha256`. |
| `voice_prep.wav`, `voice_prep.json` | Giọng đã chuẩn hóa và nhật ký các vòng lặp (LUFS, đỉnh mẫu, clip). |
| `spec.craft.json` | Spec dựng tối thiểu để biên dịch ra `.fcproj` (xem `references/21_craft_json_minimal_spec.md`). |

### 3.3 Đầu ra

| File | Vai trò |
|---|---|
| `<tên>_master.mp4` | MP4 master `1080×1920 @ 60 fps`. |
| `<tên>_master.mp4.render.json` | Manifest dựng: `track, gear, kind, fps, width, height, video_sha256, aroll_sha256, audio_input_sha256, audio_src, scenes_sha256, overlays_sha256, overlays_count, plates, matte, waivers, version`. |
| `<tên>.fcproj` | Dự án FilmCraft chỉnh sửa được (bản phản chiếu của master). |
| `master_gate.json` | Báo cáo cổng cuối (xem 3.4). |
| `<tên>_master.mp4.verdict.json` | Chỉ có sau `--publish`, buộc sha256 của file đã giao với phán quyết. |
| `EDITOR-REPORT.md` | Tóm tắt các cổng và ngoại lệ đã dùng (Track B). |

### 3.4 Báo cáo `master_gate.json`

```json
{
  "verdict": "VERIFIED | DONE_WITH_CONCERNS | REJECTED | WAIVED",
  "exit": 0,
  "track": "A | B",
  "rules_run": ["G0.binding", "R11a.luma_legal", "..."],
  "rules_expected": ["..."],
  "findings": [{"rule": "R4b.flash_master", "severity": "error", "t": 18.38, "detail": "..."}],
  "waivers_used": [], "waivers_approved": [],
  "timings_s": {}, "metrics": {}, "detectors": {},
  "ledger_sha256": "...", "master_sha256": "...", "scripts_sha256": {}
}
```

Mã thoát thống nhất: **0** đạt hoặc đạt kèm lưu ý · **1** bị từ chối · **2** lỗi đầu vào hoặc ràng buộc · **3** có ngoại lệ chưa được duyệt.

### 3.5 Một luật trong sổ luật

```json
{
  "id": "R5a.broll_plan_preflight",
  "statement": "...",
  "severity": "error",
  "measured_on": "plan | rendered_frames | rendered_audio | static_code | docs",
  "applies_to": ["A", "B"],
  "gate": ["look_s_render.py"],
  "thresholds": [],
  "enforced_by": ["scripts/tools/look_s_render.py::_assign_broll"],
  "negative_controls": ["tests/test_render_checks.py::test_r5a_preflight_shortfall_exit2"],
  "positive_controls": ["tests/test_render_checks.py::test_r5a_clean_pool_positive"],
  "waiver_flags": ["look_s_render.py:--allow-broll-reuse"]
}
```

### 3.6 Ngoại lệ `work/waivers.json` (chỉ do người dùng tạo)

```json
[{"rule": "R11b.source_spec", "flag": "...", "approved_by": "user", "date": "YYYY-MM-DD", "quote": "<nguyên văn lời người dùng>"}]
```

Agent **không bao giờ** ghi file này. Có ngoại lệ thì bản giao tối đa là `DONE_WITH_CONCERNS`, không bao giờ `VERIFIED`. Riêng R5a (B-roll) **không có ngoại lệ ở bản master**.

### 3.7 Cấu hình (`presets/`)

| File | Nội dung |
|---|---|
| `rules_ledger.json` | Sổ luật, danh sách cờ đã phân loại, điểm vào được gate. |
| `profile_overrides.json` | Profile âm thanh: `platform` (-16 LUFS), `studio_14` (-14 LUFS, TP ≤ -1,2 dBTP, mặc định Look S), `tiktok_loud`. |
| `studio_scene_recipe.json`, `recipe_look_s.json` | Mẫu 12 cảnh Look S và các bước công thức (khối sinh tự động trong `SKILL.md`). |
| `fonts_manifest.json` | Vai trò font, chuỗi thay thế, font độc quyền dùng bản thay. |
| `platform_safe_zones.json` | Vùng an toàn chữ kiểu chữ L của TikTok. |
| `asr_fixes_vi.json`, `pain_keywords.json`, `sfx_catalog.json` | Từ điển sửa ASR, từ khóa, danh mục SFX. |
| `threshold_changelog.md`, `version_pins.json`, `m3_registry.json` | Nhật ký đổi ngưỡng, ghim version, đăng ký cờ/biến môi trường. |

---

## 4. Quy trình end-to-end

### 4.1 Toàn cảnh

```mermaid
flowchart TD
    IN["Video thô / thư mục clip / .fcproj"] --> ENV["env_status.py<br/>kiểm tra môi trường"]
    ENV --> CHOOSE{"Chọn đường chạy"}
    CHOOSE -->|"1 lệnh, theo Style-DNA"| TA["Track A<br/>run_director.sh"]
    CHOOSE -->|"Look S nhiều bước"| TB["Track B<br/>Look S / Look D"]
    TA --> MA["Master 60 fps + .fcproj"]
    TB --> MB["Master 60 fps + .fcproj<br/>kèm render manifest"]
    MA --> GATE["master_gate.py<br/>đo trên master đã dựng"]
    MB --> GATE
    GATE --> V{"Phán quyết"}
    V -->|"0 đạt"| PUB["--publish<br/>giao hàng + verdict.json"]
    V -->|"1 từ chối"| FIX["Sửa nguyên nhân gốc<br/>không nới ngưỡng"]
    V -->|"2 đầu vào / ràng buộc"| FIX
    V -->|"3 ngoại lệ chưa duyệt"| USER["Chờ người dùng tạo waivers.json"]
    FIX --> TB
    USER --> GATE
```

### 4.2 Track B (Look S) từng bước

```mermaid
flowchart TD
    A["1. probe_and_align<br/>words_tl.json"] --> B["2. studio_recipe<br/>scenes.json"]
    B --> C["3. beats_from_words<br/>beats.json"]
    C --> D["4. plan + render plates kt*<br/>plan.json, plates/*.mov"]
    D --> E["5. look_s_render --dry-run<br/>overlays_final.json, scenes_final.json"]
    E --> F{"Có cảnh B / S / N / pop-out?"}
    F -->|"có"| G["6. matte_rvm<br/>alpha.npy, matte_report.json"]
    F -->|"không"| H
    G --> H["7. look_s_render<br/>base.mp4, chưa gắn plate"]
    H --> I["8. voice_prep<br/>voice_prep.wav"]
    I --> J["9. spec_from_plan<br/>spec.craft.json"]
    J --> K["10. look_s_glue<br/>spec + overlay + SFX + nhạc"]
    K --> L["11. compile_and_verify<br/>.fcproj + mix.wav"]
    L --> M["12. look_s_render --master<br/>ghép master + render manifest"]
    M --> N["13. master_gate<br/>master_gate.json"]
```

Các bước này được sinh từ `presets/recipe_look_s.json` vào `SKILL.md` mục 3.5 bằng `pfd_recipe.py --write`; chỉnh tay khối đó sẽ bị test từ chối.

### 4.3 Track A (1 lệnh)

```mermaid
flowchart LR
    I["--input A-roll"] --> R["run_director.sh"]
    R --> S["scene_graph_compiler.py<br/>hoặc auto_dviet_director.py"]
    D["styles/*.dna.json<br/>packs/industries/*.pack.json"] --> S
    S --> M["Master_60fps.mp4 + .fcproj"]
    M --> F["master_gate.finalize_track_a<br/>ghi provenance, buộc sha256"]
    F --> G["master_gate --track A<br/>G0.binding, R3c, R4b, R11a, R9a"]
    G -->|"exit khác 0"| X["Không được giao"]
    G -->|"exit 0"| P["Giao hàng"]
```

Ba khung từ master Track A đã qua cổng (12,8 s · 18,6 s · 23,0 s): thẻ ảnh trên giấy sáng, cú cắt sang thẻ trắng kép ở 18,4 s (từng là điểm bị từ chối), và hộp kính `kt22` với tiêu đề nằm trọn trong hộp.

![Ba khung mẫu của master Track A podcast_amber_orbit](docs/assets/track_a_podcast_amber_frames.jpg)

### 4.4 Bên trong `master_gate`

```mermaid
flowchart TD
    S["Bắt đầu: master + work"] --> T["Suy ra track từ manifest<br/>--track chỉ là khẳng định"]
    T --> B{"Manifest hợp lệ,<br/>sha khớp?"}
    B -->|"không"| E2["exit 2: G0.binding"]
    B -->|"có"| W{"Bản nháp dùng cờ ngoại lệ<br/>chưa được duyệt?"}
    W -->|"có"| E3["exit 3: WAIVED"]
    W -->|"không"| C["Chạy toàn bộ check của track<br/>trong ngân sách thời gian"]
    C --> M8{"Thiếu check hoặc check lỗi?"}
    M8 -->|"có"| E1["exit 1: M8 fail-closed"]
    M8 -->|"không"| R{"Có lỗi mức error?"}
    R -->|"có"| E1b["exit 1: REJECTED"]
    R -->|"không"| OK["exit 0: VERIFIED / DONE_WITH_CONCERNS"]
```

---

## 5. Hệ luật và cổng cuối `master_gate`

41 luật chia theo nhóm lỗi. Mỗi luật có **ngưỡng khai báo một chỗ**, **nơi thực thi** và **ít nhất một ca thử cố tình vi phạm**.

| Nhóm | Ví dụ lỗi đã chặn |
|---|---|
| **R1** vị trí chữ | Chữ đè mặt, vật phẩm, PiP, số, hoặc viền thẻ. |
| **R2** tương phản | Chữ trắng trên nền giấy sáng; tỉ lệ tương phản thấp. |
| **R3** âm thanh | Giọng chưa nén; không đạt `-14 LUFS` hoặc true peak; giọng không khớp A-roll. |
| **R4** chuyển động và nháy | Hook đứng yên; nháy sáng trên ngưỡng. |
| **R5** B-roll | Dùng lại giây nguồn; vết nhiễu trong clip. |
| **R6** vệ sinh mã | Gọi tiến trình không timeout, mở file không khai báo mã hóa, `except` nuốt lỗi (chỉ được giảm, không được tăng). |
| **R7** tài liệu | Đánh số lệch, version lệch, cờ không có trong tài liệu. |
| **R8** font | Thiếu font; font thay thế không khai báo. |
| **R9** trung thực | Spec và `.fcproj` lệch nhau; plate không có chữ thật. |
| **R10** matte | Dùng `u2netp` thay RVM cho cảnh tách người; đảo nhỏ, nhấp nháy viền. |
| **R11** nguồn | Sáng ngoài dải hợp lệ (Y > 235); nguồn dưới 1080p hoặc 59,94 fps. |
| **M1..M8** meta | Luật không có gate; ngưỡng bị sửa lén; cờ tắt gate; test bị bỏ qua. |

**Cách thêm một luật mới (bắt buộc cho mọi lỗi mới):**

1. Thêm mục vào `presets/rules_ledger.json` với ngưỡng và `enforced_by`.
2. Viết check đo trên **master**, đăng ký trong module `*_checks.py`.
3. Viết ca đạt và ca vi phạm trong `tests/`, kết thúc file bằng `raise SystemExit(_harness.main(globals()))`.
4. Nếu thêm hằng số ngưỡng: cập nhật `tests/threshold_baseline.json` và thêm một dòng vào `presets/threshold_changelog.md`.
5. `python tests/run_all.py --fast` phải xanh.

**Nguyên tắc:** không nới ngưỡng để qua gate; không tự ghi `waivers.json`; không dùng `u2netp` cho cảnh tách người.

---

## 6. Cài đặt và chạy nhanh

```bash
# 1. Cài và kiểm tra môi trường
bash install.sh
export PFD_RVM_MODEL=/duong/dan/toi/rvm_mobilenetv3_fp32.onnx   # RobustVideoMatting, GPL-3.0, không nằm trong repo
PY=~/.venvs/video-skills/bin/python3
$PY scripts/env_status.py --strict

# 2a. Track A: 1 lệnh
bash scripts/run_director.sh --input <a_roll.mp4> --out-dir <out_dir> \
  --industry storytelling_vlog --style-dna ./styles/dviet_signature.dna.json --gear master

# 2b. Track B: Look S, xem 13 bước trong SKILL.md mục 3.5
$PY scripts/tools/probe_and_align.py --input <a_roll.mp4> --work <work> --tier auto

# 3. Cổng cuối và giao hàng (đường duy nhất)
$PY scripts/tools/master_gate.py --master <out>/master.mp4 --work <work> --publish <deliver_dir>
```

Yêu cầu: Python 3 (venv `video-skills`), Node ≥ 22, Chrome/Chromium headless, ffmpeg có `libx264`, `prores_ks`, `qtrle`, FilmCraft ≥ 0.13.0 kèm Xvfb, Whisper `small`, OpenCV 4.x.

---

## 7. Kiểm thử

```bash
$PY tests/run_all.py --fast      # nhanh: toàn bộ luật, ca vi phạm, mẫu thật (khoảng 30 phút)
$PY tests/run_all.py --release   # thêm bộ cần Chrome/FilmCraft/RVM thật
```

- Luôn dùng Python của venv `video-skills` (Python hệ thống thiếu numpy/OpenCV đúng bản và báo đỏ giả).
- Harness riêng (`tests/_harness.py`), không dùng pytest. Mỗi file test phải báo từng nút; file chỉ in `[PASS]` bị từ chối.
- `tests/fixtures_render_gate/` giữ vài ảnh cắt nhỏ từ video thật để bắt hồi quy trên cảnh thật.
- Hook `pre-push` chạy `run_all.py --fast`; hook từ chối interpreter không import được numpy/cv2.

---

## 8. Môi trường server (container)

Container `video-agent` gắn thư mục `skills/` từ máy chủ. Cần có: Node 22, Chromium, OpenCV 4.x, venv `~/.venvs/video-skills`, trọng số Whisper `small`, mô hình RVM tại `PFD_RVM_MODEL`, và `u2netp.onnx` ở `~/.rembg/models/u2netp/` (chỉ dùng cho mặt nạ vật phẩm của R1b/R1c, **không** dùng tách người). Chạy `python3 scripts/env_status.py` trong container: phải báo `READY`.

---

## 9. Giới hạn đã biết

- Hệ luật chặn **hồi quy vô tình**. Nó không chống được người có quyền sửa cả mã lẫn test cùng lúc. Các check hình có thể bị làm yếu từng phần (bỏ mẫu, nới dung sai); bộ test có ca "giết đột biến" cho phần lớn nhưng không có cam kết tuyệt đối.
- Nguồn dưới 1080p/59,94 fps và thiếu B-roll sạch chỉ qua được khi người dùng duyệt ngoại lệ (và R5a không có ngoại lệ ở bản master).
- SF Mono và DFVN là font độc quyền: dùng font thay thế đã khai báo.
- Mô hình RVM giữ giấy phép GPL-3.0; skill chỉ tham chiếu bằng đường dẫn, không sao chép vào repo.
- **Track A trên video mẫu `podcast_amber_orbit`: `master_gate --track A` đạt (VERIFIED, exit 0), 5 luật Track A chạy, 0 lỗi, 0 ngoại lệ.** Ba nguyên nhân từng làm master bị từ chối đã được sửa tại nguồn, không nới ngưỡng: (1) canvas trắng thuần `#FFFFFF` của plate `kt19`/`kt21` làm khung mở đầu đạt độ sáng 255 (nay là mức giấy `WHITE_CARD_BASE_LEVEL` = 212, đỉnh toàn video 211,3 so với trần 220); (2) R9a đo SSIM trên khung nền trắng gần như phẳng (nay thay mẫu khác, hoặc chỉ dùng tương quan giọng và ghi advisory); (3) ngoại lệ ngầm "offline" của R9c bị gắn nhầm cho Track A (R9c chỉ áp dụng Track B). Lỗi chữ tràn `kt22` và 4 lỗi chính tả ASR đã biết cũng đã được sửa; chính tả ASR còn lại ngoài danh sách đó (ví dụ "kết cố") chưa được xử lý.
