#!/usr/bin/env bash
set -euo pipefail

PATH_MARKER="# Added by pomo install.sh"

if [ -z "${HOME:-}" ]; then
    echo "Error: HOME is not set." >&2
    exit 1
fi

BIN_DIR="$HOME/.local/bin"
FISH_FUNCTION="$HOME/.config/fish/functions/pomo.fish"
DATA_DIR="$HOME/.local/state/pomo"

ask_yes_no() {
    local prompt="$1" answer=""
    printf '%s' "$prompt" >&2
    IFS= read -r answer || answer=""
    [ -t 0 ] || printf '\n' >&2
    case "${answer,,}" in
        y|yes) return 0 ;;
        *) return 1 ;;
    esac
}

remove_path_block() {
    local file="$1" tmp
    [ -f "$file" ] || return 0
    grep -qF "$PATH_MARKER" "$file" || return 0
    tmp="$file.pomo-uninstall.tmp"
    awk -v marker="$PATH_MARKER" '
        $0 == marker {
            if ((getline next_line) > 0) {
                if (next_line ~ /\.local\/bin/) {
                    next
                }
                print marker
                print next_line
                next
            }
            next
        }
        { print }
    ' "$file" > "$tmp"
    cat "$tmp" > "$file"
    rm -f "$tmp"
    echo "Removed Pomo's PATH entry from $file"
}

echo "=== Pomo uninstaller ==="

if [ -f "$BIN_DIR/pomo" ]; then
    rm -f "$BIN_DIR/pomo"
    echo "Removed $BIN_DIR/pomo"
fi

if [ -f "$BIN_DIR/pomo.py" ] && grep -q "Pomo 2.0" "$BIN_DIR/pomo.py"; then
    rm -f "$BIN_DIR/pomo.py"
    echo "Removed legacy $BIN_DIR/pomo.py"
fi

if [ -f "$FISH_FUNCTION" ] && grep -Eq "pomo install\.sh|\.local/bin/pomo" "$FISH_FUNCTION"; then
    rm -f "$FISH_FUNCTION"
    echo "Removed fish function $FISH_FUNCTION"
fi

for rc in "$HOME/.bashrc" "$HOME/.zshrc" "$HOME/.config/fish/config.fish"; do
    remove_path_block "$rc"
done

if [ -d "$DATA_DIR" ]; then
    echo
    echo "Your history, task queue, and saved sessions are stored in:"
    echo "  $DATA_DIR"
    if ask_yes_no "Delete this data permanently? [y/N] "; then
        if [ "$DATA_DIR" = "$HOME/.local/state/pomo" ] && [ -n "$HOME" ]; then
            rm -rf -- "$DATA_DIR"
            echo "Deleted $DATA_DIR."
        fi
    else
        echo "Kept your data in $DATA_DIR."
    fi
else
    echo "No Pomo data directory found at $DATA_DIR."
fi

echo "Uninstall complete."
