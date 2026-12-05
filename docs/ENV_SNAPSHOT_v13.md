# Pro FilmCraft Director — Environment Lock Snapshot (`v13.0.0`)

> **Mục đích:** Khóa chính xác phiên bản hệ thống, binary và package Python đang chạy **100% PASS** trên máy chuẩn `vmiz` tại mốc `v13.0.0` (`2026-12-05`) để cài đặt lại chính xác trên máy mới hoặc bàn giao cho thành viên trong team.

---

## 1. Hệ điều hành & Runtime Cốt lõi (Đã kiểm chứng trên `vmiz`)

| Thành phần | Phiên bản chính xác | Đường dẫn thực tế trên `vmiz` |
| :--- | :--- | :--- |
| **OS / Kernel** | `Ubuntu 24.04.1` (`Linux 7.0.0-43-generic x86_64`) | — |
| **Python** | `3.12.3` | `~/.venvs/video-skills/bin/python` & `~/.venvs/footage/bin/python` |
| **Node.js / npm** | `v22.23.4` / `10.9.9` | `~/.local/opt/node/bin/node` |
| **FilmCraft NLE** | `0.21.0` | `/home/vmiz/.local/bin/filmcraft` |
| **HyperFrames CLI** | `0.10.15` | `/home/vmiz/.local/bin/hyperframes` → `~/.local/opt/node/lib/node_modules/hyperframes/bin/hyperframes.mjs` |
| **FFmpeg / FFprobe** | `n8.1.3-25-g611cec792a-20261028` | `/home/vmiz/.local/bin/ffmpeg` · `/home/vmiz/.local/bin/ffprobe` |
| **Google Chrome** | `158.0.8127.36` | `/usr/bin/google-chrome` |
| **Xvfb** | System X11 Virtual Framebuffer | `/usr/bin/Xvfb` |

---

## 2. Khóa Package Python Cốt lõi

### 2.1. Venv chính: `~/.venvs/video-skills` (`Python 3.12.3`)
*(Dùng cho toàn bộ `engine/`, `training/`, `tests/` trừ truy vấn CLIP trong `broll_director.py`)*

| Nhóm chức năng | Package & Phiên bản chính xác |
| :--- | :--- |
| **Overlay Renderer (WAAPI)** | `playwright==1.65.2`, `pillow==13.0.0`, `fonttools==4.68.0`, `resvg_py==0.5.0` |
| **ASR / Word Timestamps** | `faster-whisper==1.2.1`, `ctranslate2==4.8.4`, `av==19.0.2`, `tokenizers==0.23.3`, `huggingface_hub==2.3.0` |
| **Video / Image / QA Gate** | `opencv-python-headless==4.14.0.94`, `numpy==2.5.4`, `scipy==1.18.1`, `scikit-image==0.26.0`, `ImageIO==2.38.1` |
| **OCR & Geometry Check** | `rapidocr-onnxruntime==1.4.4`, `onnxruntime==1.31.1`, `shapely==2.2.0`, `pyclipper==1.4.0` |
| **Audio & Config** | `soundfile==0.14.0`, `PyYAML==6.0.3`, `requests==2.34.2`, `tqdm==4.70.1` |

### 2.2. Venv CLIP B-roll: `~/.venvs/footage` (`Python 3.12.3`)
*(Chạy tách biệt qua subprocess bởi `engine/broll_director.py`, cấu hình qua biến `FOOTAGE_VENV_PY`)*

| Package | Phiên bản chính xác |
| :--- | :--- |
| `torch` | `2.15.0+cpu` |
| `torchvision` | `0.29.2+cpu` |
| `open_clip_torch` | `3.3.0` |
| `timm` | `1.0.30` |
| `safetensors` | `0.8.0` |
| `huggingface_hub` | `2.4.0` |
| `numpy` | `2.5.4` |
| `pillow` | `13.0.0` |
| `tqdm` | `4.70.1` |

---

## 3. Cấu trúc Kho Media cục bộ (`TNEDIT_ROOT`)

Mặc định trỏ tại `/home/vmiz/Thanh/Media/TNEDIT` (có thể đổi bằng biến môi trường `TNEDIT_ROOT`):
- `02_SFX/` — Kho SFX phân nhóm (`whoosh`, `flash_hit`, `pop`, `shutter`, `riser`, `paper`, `foley`) khớp `presets/sfx_catalog.json`.
- `06_B-Roll/.footage_index/index.json` — Chỉ mục 256 clip B-roll cho truy vấn CLIP.
- `07_Assets/Nen_Background/Video_GIF_Chuyen_Dong_KobeMedia/Paper 1.mp4` — Nền giấy động cho Polarity Cut.
- `07_Assets/UI_Card_Glassmorphism/Overlay_Bottom_Dark_Vignette_9x16.png` — Vignette đáy 9:16.
- `08_Nhac_Nen/` — Nhạc nền BGM (mặc định dùng trong `audio_designer.py`).

*(Toàn bộ 10 font tiếng Việt NFC đã đóng gói sẵn trong repo tại `styles/_fonts/`, không cần cài font hệ thống ngoài.)*

---

## 4. Chuỗi Lệnh Cài đặt Lại Từ Đầu Trên Máy Mới (Ubuntu / Linux)

```bash
# 1. Cài phụ thuộc hệ thống (Chrome, Xvfb, FFmpeg, Node.js 22+)
sudo apt-get update && sudo apt-get install -y xvfb ffmpeg git unzip curl
# Cài Google Chrome (nếu chưa có): https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb

# 2. Clone repo ở đúng mốc v13.0.0
git clone https://github.com/thanhvo-200516th/pro-filmcraft-director.git
cd pro-filmcraft-director
git checkout v13.0.0

# 3. Tạo venv chính ~/.venvs/video-skills (dùng uv hoặc python3.12 -m venv)
python3.12 -m venv ~/.venvs/video-skills
~/.venvs/video-skills/bin/pip install --upgrade pip
~/.venvs/video-skills/bin/pip install \
  playwright==1.65.2 faster-whisper==1.2.1 ctranslate2==4.8.4 \
  opencv-python-headless==4.14.0.94 pillow==13.0.0 numpy==2.5.4 \
  scipy==1.18.1 soundfile==0.14.0 PyYAML==6.0.3 requests==2.34.2 \
  tqdm==4.70.1 rapidocr-onnxruntime==1.4.4 shapely==2.2.0
~/.venvs/video-skills/bin/playwright install chromium

# 4. Tạo venv CLIP ~/.venvs/footage (CPU wheel)
python3.12 -m venv ~/.venvs/footage
~/.venvs/footage/bin/pip install --upgrade pip
~/.venvs/footage/bin/pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
~/.venvs/footage/bin/pip install open_clip_torch==3.3.0 pillow==13.0.0 numpy==2.5.4 tqdm==4.70.1

# 5. (Tùy chọn) Cài & mở khóa HyperFrames v0.10.15 (nếu bỏ qua, hệ thống tự fallback Playwright v12.5)
npm install -g hyperframes@0.10.15
chmod go-w ~/.cache
hyperframes doctor

# 6. (Tùy chọn) Cài FilmCraft 0.21.0 tại ~/.local/bin/filmcraft cho các mode xuất .fcproj
# Kiểm tra: ~/.local/bin/filmcraft --version

# 7. Xác nhận 4/4 bộ kiểm thử PASS 100%
PY=~/.venvs/video-skills/bin/python
"$PY" tests/test_structure.py && \
"$PY" tests/test_engine.py && \
"$PY" tests/test_training.py && \
"$PY" tests/test_modes.py
```
