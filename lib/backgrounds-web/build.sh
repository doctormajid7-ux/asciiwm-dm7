#!/bin/bash
# Compile the click-through helper used by the WebGL background host.
# Usage: build.sh [output-dir]   (default: this directory)
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=${1:-$here}
mkdir -p "$out"
if ! command -v cc >/dev/null || ! command -v pkg-config >/dev/null ||
   ! pkg-config --exists gtk+-3.0 wayland-client; then
  printf '%s\n' 'WebGL background: click-through helper not built (install cc, pkg-config, gtk3 and wayland-client headers)' >&2
  exit 0
fi
read -ra cflags <<< "$(pkg-config --cflags gtk+-3.0 wayland-client)"
read -ra libs <<< "$(pkg-config --libs gtk+-3.0 wayland-client)"
tmp="$out/.clickthrough.$$.so"
trap 'rm -f -- "$tmp"' EXIT
cc -O2 -Wall -shared -fPIC "${cflags[@]}" "$here/clickthrough.c" "${libs[@]}" -o "$tmp"
mv -f -- "$tmp" "$out/clickthrough.so"
trap - EXIT
