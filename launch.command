#!/bin/zsh
# Double-click on macOS, or run ./launch.command from a terminal.
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "Install uv first: brew install uv ffmpeg"
  read -r "?Press Enter to close."
  exit 1
fi
echo "Kiroku is opening at http://127.0.0.1:8765"
exec uv run --locked --no-dev python -m kiroku
