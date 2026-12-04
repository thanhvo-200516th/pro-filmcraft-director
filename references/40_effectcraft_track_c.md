# 40. Track C — EffectCraft SaaS Motion & OPA Studio (`scripts/effectcraft/`)

Module hợp nhất từ `effectcraft-saas-motion` và `opa-effectcraft-studio`: dựng video SaaS Animation, Chatbot AI Demo, Motion Graphics & Kinetic Typography 60fps trên EffectCraft (`.ecproj`).

## 1. Khi nào kích hoạt Track C
- Người dùng yêu cầu dựng video giới thiệu phần mềm / SaaS / Chatbot AI / UI demo / motion graphics trên EffectCraft (`.ecproj`).
- Talking-head dựng trên FilmCraft (`.fcproj`) tiếp tục dùng Track A hoặc Track B.

## 2. Các công cụ chính trong `scripts/effectcraft/`
- `ec_build_saas.py` & `ec_build_studio.py`: dựng dự án `.ecproj` hoàn chỉnh qua `craftctl.py` nội bộ (`scripts/vendor/ovs_core/scripts/apps/craft-handoff/tools/`).
- `ec_saas_lib.jsx` & `ec_studio_ext.jsx`: thư viện hiệu ứng 2.5D/3D, camera DOF, LookDev & preset hệ sinh thái OPA.
- `jsx_transpile.py`: biên dịch ES6+ sang ES3 an toàn cho EffectCraft.
- `ec_render_smart.py`: xuất MP4 thông minh chống tràn VRAM / Vulkan OOM.
- `capture_opa_ui.py`, `ui_asset_extractor.py`, `html_to_alpha.py`, `asset_resolver.py`: chụp/trích tài nguyên UI Retina và render plate HTML nền trong suốt.
- `storyboard_builder.py`, `sfx_cue_engine.py`, `sfx_picker.py`, `tts_sync.py`: lập storyboard, đồng bộ voiceover tiếng Việt và gắn SFX theo đỉnh chuyển động.
