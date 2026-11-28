#!/usr/bin/env bash
# Pro-FilmCraft Director v9.5 — 1-Command Claude Code + Antigravity Runner
# Portable wrapper (ZERO hardcoded user paths) for `scripts/tools/scene_graph_compiler.py`.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPILER="$SCRIPT_DIR/tools/scene_graph_compiler.py"

if [[ ! -f "$COMPILER" ]]; then
  echo "[run_director.sh] Error: scene_graph_compiler.py not found at: $COMPILER" >&2
  exit 1
fi

# Resolve Python interpreter portably:
#   1) $FILMCRAFT_VENV_PYTHON (if set & executable)
#   2) $HOME/.venvs/video-skills/bin/python3 (if executable)
#   3) system python3 in PATH
PYTHON_BIN=""
if [[ -n "${FILMCRAFT_VENV_PYTHON:-}" && -x "${FILMCRAFT_VENV_PYTHON}" ]]; then
  PYTHON_BIN="${FILMCRAFT_VENV_PYTHON}"
elif [[ -x "${HOME}/.venvs/video-skills/bin/python3" ]]; then
  PYTHON_BIN="${HOME}/.venvs/video-skills/bin/python3"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python3)"
else
  echo "[run_director.sh] Error: No usable python3 interpreter found." >&2
  exit 1
fi

# Pass through direct utility flags cleanly without injecting defaults
for arg in "$@"; do
  case "$arg" in
    -h|--help|--self-test)
      exec "$PYTHON_BIN" "$COMPILER" "$@"
      ;;
  esac
done

# Detect whether user explicitly overrode any v9.5 default flags
has_aspect=0
has_roughcut=0
has_track=0
has_fcproj=0

for arg in "$@"; do
  case "$arg" in
    --aspect-ratio|--aspect-ratio=*)
      has_aspect=1
      ;;
    --roughcut-mode|--roughcut-mode=*)
      has_roughcut=1
      ;;
    --subject-track|--no-subject-track)
      has_track=1
      ;;
    --export-fcproj|--no-export-fcproj)
      has_fcproj=1
      ;;
  esac
done

DEFAULT_ARGS=()
if [[ "$has_aspect" -eq 0 ]]; then
  DEFAULT_ARGS+=(--aspect-ratio 9:16)
fi
if [[ "$has_roughcut" -eq 0 ]]; then
  DEFAULT_ARGS+=(--roughcut-mode strict_silence_only)
fi
if [[ "$has_track" -eq 0 ]]; then
  DEFAULT_ARGS+=(--subject-track)
fi
if [[ "$has_fcproj" -eq 0 ]]; then
  DEFAULT_ARGS+=(--export-fcproj)
fi

exec "$PYTHON_BIN" "$COMPILER" "${DEFAULT_ARGS[@]}" "$@"
