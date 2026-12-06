#!/usr/bin/env bash
# Build static/css/app.css with the Tailwind standalone CLI (no Node needed).
# Downloads the pinned CLI into .tools/ and the daisyUI plugin into
# static/tailwind/ on first run.
set -euo pipefail

TAILWIND_VERSION="${TAILWIND_VERSION:-v4.3.5}"
DAISYUI_VERSION="${DAISYUI_VERSION:-v5.8.3}"

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tools="$root/.tools"
mkdir -p "$tools" "$root/static/css"

case "$(uname -s)-$(uname -m)" in
  Darwin-arm64) asset="tailwindcss-macos-arm64" ;;
  Darwin-x86_64) asset="tailwindcss-macos-x64" ;;
  Linux-aarch64 | Linux-arm64) asset="tailwindcss-linux-arm64" ;;
  Linux-x86_64) asset="tailwindcss-linux-x64" ;;
  *) echo "Unsupported platform: $(uname -s)-$(uname -m)" >&2; exit 1 ;;
esac

bin="$tools/tailwindcss-$TAILWIND_VERSION-$asset"
if [ ! -x "$bin" ]; then
  curl -fsSL -o "$bin" \
    "https://github.com/tailwindlabs/tailwindcss/releases/download/$TAILWIND_VERSION/$asset"
  chmod +x "$bin"
fi

plugin="$root/static/tailwind/daisyui.mjs"
if [ ! -f "$plugin" ]; then
  curl -fsSL -o "$plugin" \
    "https://github.com/saadeghi/daisyui/releases/download/$DAISYUI_VERSION/daisyui.mjs"
fi

"$bin" -i "$root/static/tailwind/input.css" -o "$root/static/css/app.css" --minify
