# Style-Isolated Rules: `cinema_podcast_coral`

> Luật riêng của `cinema_podcast_coral` (tách biệt hoàn toàn với `editorial_pinterest`, `neon_hud_tutorial` và `brain/` toàn cục).

- `[VISUAL @ 00:02]` Cấm để khung đen chết `#000000` kéo dài > `0.30s`; mọi khoảng thở kịch tính phải dùng `cp_tension_breath_card` (nền than ấm `#0E0B0B` có film grain mềm + từ khóa giữ nhịp).
- `[TYPO @ 00:01]` Cấm dùng hộp nền đen/viền neon quanh micro-caption; chỉ dùng `1–3` từ trắng sạch `#FAFAFA` (`Be Vietnam Pro` SemiBold) có drop-shadow mềm, tránh tuyệt đối mắt/miệng người nói.
- `[VISUAL @ 00:08]` Tấm chuyển cảnh đỏ san hô (`#F85A41 → #DA4939`) luôn đi kèm `cp_coral_whip_wipe` (`200ms`, 0% bóng ma trên mặt) và câu tuyên ngôn kéo nét `blur → sharp`.
- `[PACING @ 00:10]` Chuỗi B-roll chứng minh cắt nhịp nhanh `0.75–1.05s`/clip (`0.80s` chuẩn), cấm lặp cùng 1 clip trong cùng video, và luôn quay lại A-roll bằng Optical Rack-Focus (`12px → 0px`, `300ms`).
- `[VISUAL @ 00:16]` Chữ `Playfair Display Bold Italic` đỏ san hô sau đầu (`cp_depth_serif_stack`) bắt buộc render bằng inline `<svg>` (cấm `-webkit-background-clip: text`), đồng bộ grade với `rvm-matte`, khóa zoom `1.000×`; nếu máy thiếu `rvm-matte` tự fallback mượt sang `cp_upper_clear_dual_font`.
