#!/usr/bin/env bash
# Pro FilmCraft Director (v13.0.0) — One-Command Portable Machine Setup
# Usage: bash scripts/setup_new_machine.sh [/path/to/TNEDIT]
# Mirrors docs/ENV_SNAPSHOT_v13.md: verifies python3.12/ffmpeg/google-chrome,
# builds ~/.venvs/video-skills & ~/.venvs/footage, configures TNEDIT_ROOT in ~/.bashrc,
# fixes ~/.cache permissions for HyperFrames if present, and runs verification tests.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: bash scripts/setup_new_machine.sh [TNEDIT_ROOT]

Arguments:
  TNEDIT_ROOT   Path to extracted TNEDIT media directory (containing 02_SFX, 07_Assets, 08_Nhac_Nen, 06_B-Roll).
                Defaults to $TNEDIT_ROOT or $HOME/TNEDIT.

Options:
  -h, --help    Show this help message and exit.
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RAW_TNEDIT="${1:-${TNEDIT_ROOT:-$HOME/TNEDIT}}"
if [[ -d "$RAW_TNEDIT" ]]; then
  TNEDIT_DIR="$(cd "$RAW_TNEDIT" && pwd)"
else
  TNEDIT_DIR="$RAW_TNEDIT"
fi

VENV_MAIN="$HOME/.venvs/video-skills"
VENV_CLIP="$HOME/.venvs/footage"

log()  { printf '\033[1;34m[setup]\033[0m %s\n' "$*"; }
ok()   { printf '\033[1;32m[OK]\033[0m    %s\n' "$*"; }
warn() { printf '\033[1;33m[WARN]\033[0m  %s\n' "$*"; }
err()  { printf '\033[1;31m[ERR]\033[0m   %s\n' "$*" >&2; }

log "Pro FilmCraft Director v13.0.0 setup (repo: $REPO_ROOT)"

# ---------------------------------------------------------------------------
# 1. System prerequisites check
# ---------------------------------------------------------------------------
MISSING_REQ=0

if command -v python3.12 >/dev/null 2>&1; then
  PY_BIN="$(command -v python3.12)"
  ok "python3.12: $($PY_BIN --version)"
else
  err "python3.12 not found. Install via: sudo apt-get update && sudo apt-get install -y python3.12 python3.12-venv"
  MISSING_REQ=1
fi

if command -v ffmpeg >/dev/null 2>&1 && command -v ffprobe >/dev/null 2>&1; then
  ok "ffmpeg: $(ffmpeg -version | head -n 1)"
else
  err "ffmpeg / ffprobe not found. Install via: sudo apt-get update && sudo apt-get install -y ffmpeg"
  MISSING_REQ=1
fi

if command -v google-chrome >/dev/null 2>&1; then
  ok "google-chrome: $(google-chrome --version)"
else
  warn "google-chrome not found on PATH (Playwright Chromium will be installed; HyperFrames needs system Chrome or chrome-headless-shell)."
fi

if command -v Xvfb >/dev/null 2>&1; then
  ok "Xvfb: $(command -v Xvfb)"
else
  warn "Xvfb not found (optional: needed only for headless FilmCraft .fcproj builds -> sudo apt-get install -y xvfb)."
fi

if [[ "$MISSING_REQ" -ne 0 ]]; then
  err "Please install missing required tools above and re-run this script."
  exit 1
fi

# ---------------------------------------------------------------------------
# 2. Create & populate ~/.venvs/video-skills and ~/.venvs/footage
# ---------------------------------------------------------------------------
mkdir -p "$HOME/.venvs"

install_pkgs() {
  local venv_dir="$1"
  shift
  if command -v uv >/dev/null 2>&1; then
    uv pip install --python "$venv_dir/bin/python" "$@"
  else
    "$venv_dir/bin/pip" install "$@"
  fi
}

ensure_venv() {
  local venv_dir="$1"
  if [[ ! -x "$venv_dir/bin/python" ]]; then
    log "Creating virtualenv at $venv_dir ..."
    if command -v uv >/dev/null 2>&1; then
      uv venv --python "$PY_BIN" "$venv_dir"
    else
      "$PY_BIN" -m venv "$venv_dir"
      "$venv_dir/bin/pip" install --upgrade pip
    fi
  else
    ok "Virtualenv already exists: $venv_dir"
  fi
}

ensure_venv "$VENV_MAIN"
log "Installing core packages into $VENV_MAIN (pinned to ENV_SNAPSHOT_v13.md)..."
install_pkgs "$VENV_MAIN" \
  playwright==1.65.2 \
  faster-whisper==1.2.1 \
  ctranslate2==4.8.4 \
  opencv-python-headless==4.14.0.94 \
  pillow==13.0.0 \
  numpy==2.5.4 \
  scipy==1.18.1 \
  soundfile==0.14.0 \
  PyYAML==6.0.3 \
  requests==2.34.2 \
  tqdm==4.70.1 \
  rapidocr-onnxruntime==1.4.4 \
  shapely==2.2.0

log "Ensuring Playwright Chromium runtime..."
"$VENV_MAIN/bin/playwright" install chromium
ok "Main venv ready: $VENV_MAIN"

ensure_venv "$VENV_CLIP"
log "Installing CLIP B-roll packages into $VENV_CLIP (CPU PyTorch + open_clip_torch==3.3.0)..."
install_pkgs "$VENV_CLIP" --index-url https://download.pytorch.org/whl/cpu torch torchvision
install_pkgs "$VENV_CLIP" open_clip_torch==3.3.0 pillow==13.0.0 numpy==2.5.4 tqdm==4.70.1
ok "CLIP venv ready: $VENV_CLIP"

# ---------------------------------------------------------------------------
# 3. Validate TNEDIT_ROOT & persist environment variables cleanly in ~/.bashrc
# ---------------------------------------------------------------------------
if [[ -d "$TNEDIT_DIR" ]]; then
  ok "TNEDIT_ROOT directory found: $TNEDIT_DIR"
  for sub in "02_SFX" "07_Assets" "08_Nhac_Nen" "06_B-Roll/.footage_index/index.json"; do
    if [[ -e "$TNEDIT_DIR/$sub" ]]; then
      ok "  Media check: $sub"
    else
      warn "  Missing in TNEDIT_ROOT: $sub (extract TNEDIT_Core_Pack.zip / TNEDIT_BRoll_Pack.zip here)"
    fi
  done
else
  warn "TNEDIT_ROOT directory does not exist yet: $TNEDIT_DIR"
  warn "Extract TNEDIT_Core_Pack.zip (and optionally TNEDIT_BRoll_Pack.zip) into $TNEDIT_DIR."
fi

BASHRC="$HOME/.bashrc"
touch "$BASHRC"
MARKER_START="# >>> pro-filmcraft-director >>>"
MARKER_END="# <<< pro-filmcraft-director <<<"

TMP_RC="$(mktemp)"
awk -v s="$MARKER_START" -v e="$MARKER_END" '
  $0 == s { skip = 1; next }
  $0 == e { skip = 0; next }
  !skip { print }
' "$BASHRC" > "$TMP_RC"

{
  printf '%s\n' "$MARKER_START"
  printf 'export TNEDIT_ROOT="%s"\n' "$TNEDIT_DIR"
  printf 'export AUTO_FOOTAGE_ROOT="%s/06_B-Roll"\n' "$TNEDIT_DIR"
  printf 'export FOOTAGE_VENV_PY="%s/bin/python"\n' "$VENV_CLIP"
  printf '%s\n' "$MARKER_END"
} >> "$TMP_RC"

mv "$TMP_RC" "$BASHRC"
export TNEDIT_ROOT="$TNEDIT_DIR"
export AUTO_FOOTAGE_ROOT="$TNEDIT_DIR/06_B-Roll"
export FOOTAGE_VENV_PY="$VENV_CLIP/bin/python"
ok "Updated $BASHRC cleanly (no duplicates): TNEDIT_ROOT=$TNEDIT_DIR"

# ---------------------------------------------------------------------------
# 4. Optional HyperFrames v0.10.15 & FilmCraft 0.21.0 checks
# ---------------------------------------------------------------------------
HF_BIN="$(command -v hyperframes 2>/dev/null || true)"
if [[ -z "$HF_BIN" && -x "$HOME/.local/bin/hyperframes" ]]; then
  HF_BIN="$HOME/.local/bin/hyperframes"
fi

if [[ -n "$HF_BIN" ]]; then
  ok "HyperFrames CLI detected: $HF_BIN ($("$HF_BIN" --version 2>/dev/null || echo unknown))"
  if [[ -d "$HOME/.cache" ]]; then
    chmod go-w "$HOME/.cache"
    ok "Fixed ~/.cache permissions (chmod go-w ~/.cache) for HyperFrames Chrome sandbox"
  fi
  "$HF_BIN" doctor || warn "hyperframes doctor reported warnings (see output above)"
else
  warn "HyperFrames CLI not installed (optional: npm install -g hyperframes@0.10.15). Mode filmcraft+hyperframes will safely auto-fallback to Playwright v12.5."
fi

if [[ -x "$HOME/.local/bin/filmcraft" ]] || command -v filmcraft >/dev/null 2>&1; then
  ok "FilmCraft NLE binary detected."
else
  warn "FilmCraft NLE not installed (optional for .fcproj modes; --mode fast-mp4 works 100% without FilmCraft)."
fi

# ---------------------------------------------------------------------------
# 5. Smoke-verify environment via tests/test_structure.py & tests/test_modes.py
# ---------------------------------------------------------------------------
log "Running verification tests (test_structure.py & test_modes.py)..."
"$VENV_MAIN/bin/python" "$REPO_ROOT/tests/test_structure.py"
"$VENV_MAIN/bin/python" "$REPO_ROOT/tests/test_modes.py"

ok "Setup complete! Run 'source ~/.bashrc' in your current shell to activate TNEDIT_ROOT."
