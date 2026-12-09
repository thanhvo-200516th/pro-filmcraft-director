# FRAME — `neon_hud_tutorial` (9:16 `1080×1920 @ 60fps`)

- **Style ID:** `neon_hud_tutorial`
- **Canvas:** `1080×1920`, `60fps`, `bt709 / tv` (legal luma `22..233`), `48kHz stereo` (`-14.0 LUFS / <= -1.2 dBTP`)
- **Typography:** `Be Vietnam Pro` (NFC offline từ `styles/_fonts/`), chiều đọc LTR, **không phụ đề đáy liên tục**.
- **Safe Zones:**
  - **Upper HUD Zone:** `x = 46..1034 px`, `y = 112..min(770, crown_y - 16) px`.
  - **Speaker Face & Headroom:** đo động bằng `media_probe.py`; mọi thẻ HUD bắt buộc nằm phía trên `crown_y - 16px`.
  - **CTA Behind-Head Depth Layer:** chỉ kích hoạt khi `rvm-matte` tách nền foreground thành công (khóa camera `1.000×`); nếu máy thiếu `rvm-matte` tự động fallback sang Upper-HUD CTA trên `crown_y - 16px`.
  - **Watermark:** tối giản góc trên phải `top: 68px, right: 44px` (tránh tuyệt đối tay cầm mic vùng `y ≈ 82%`).
- **Transitions & Pacing:** xem chi tiết tại [`style_dna.md`](./style_dna.md) và [`presets/neon_hud_tutorial.json`](../../presets/neon_hud_tutorial.json).
