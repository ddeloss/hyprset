#!/usr/bin/env bash
# Installs the app launcher entry, filling in this checkout's actual path
# (hyprset.desktop's Exec= line can't use $HOME or a relative path — .desktop
# files don't get shell expansion — so this substitutes it at install time
# instead of hardcoding any one machine's path in the committed template).
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST_DIR="$HOME/.local/share/applications"
DEST_FILE="$DEST_DIR/hyprset.desktop"

mkdir -p "$DEST_DIR"
sed "s|__HYPRSET_DIR__|$REPO_DIR|" "$REPO_DIR/hyprset.desktop" > "$DEST_FILE"

echo "Installed launcher: $DEST_FILE"
