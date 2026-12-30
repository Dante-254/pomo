#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_FILE="$SCRIPT_DIR/pomo.py"
FISH_SOURCE="$SCRIPT_DIR/pomo.fish"
SOUND_FILE="${POMO_SOUND_FILE:-/usr/share/sounds/freedesktop/stereo/complete.oga}"
OS_RELEASE_FILE="${POMO_OS_RELEASE_FILE:-/etc/os-release}"
PATH_MARKER="# Added by pomo install.sh"

if [ -z "${HOME:-}" ]; then
    echo "Error: HOME is not set." >&2
    exit 1
fi

BIN_DIR="$HOME/.local/bin"
TARGET="$BIN_DIR/pomo"
FISH_FUNCTION_DIR="$HOME/.config/fish/functions"
FISH_FUNCTION="$FISH_FUNCTION_DIR/pomo.fish"

if [ ! -f "$SOURCE_FILE" ]; then
    echo "Error: pomo.py was not found next to install.sh ($SOURCE_FILE)." >&2
    exit 1
fi

have_cmd() {
    command -v "$1" >/dev/null 2>&1
}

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

detect_family() {
    local os_id="" os_like=""
    if [ -r "$OS_RELEASE_FILE" ]; then
        IFS='|' read -r os_id os_like < <(
            . "$OS_RELEASE_FILE"
            printf '%s|%s\n' "${ID:-}" "${ID_LIKE:-}"
        )
    fi
    case " $os_id $os_like " in
        *" arch "*) printf 'arch' ;;
        *" debian "*|*" ubuntu "*) printf 'debian' ;;
        *)
            if have_cmd pacman; then
                printf 'arch'
            elif have_cmd apt-get; then
                printf 'debian'
            else
                printf 'unknown'
            fi
            ;;
    esac
}

install_packages() {
    local family="$1"
    shift
    local -a pkgs=("$@")
    local -a root_cmd=()

    if [ "${EUID:-$(id -u)}" -ne 0 ]; then
        if have_cmd sudo; then
            root_cmd=(sudo)
        else
            echo "Cannot install packages without root privileges (sudo was not found)." >&2
            return 1
        fi
    fi

    if [ "$family" = "arch" ]; then
        echo "Running: ${root_cmd[*]} pacman -S --needed --noconfirm ${pkgs[*]}"
        "${root_cmd[@]}" pacman -S --needed --noconfirm "${pkgs[@]}" || return 1
    else
        echo "Running: ${root_cmd[*]} apt-get update"
        "${root_cmd[@]}" apt-get update || return 1
        echo "Running: ${root_cmd[*]} apt-get install -y ${pkgs[*]}"
        "${root_cmd[@]}" apt-get install -y "${pkgs[@]}" || return 1
    fi
    return 0
}

file_has_local_bin() {
    local file="$1" line trimmed
    [ -f "$file" ] || return 1
    while IFS= read -r line || [ -n "$line" ]; do
        case "$line" in
            *'.local/bin'*)
                trimmed="${line#"${line%%[![:space:]]*}"}"
                case "$trimmed" in
                    \#*) ;;
                    *) return 0 ;;
                esac
                ;;
        esac
    done < "$file"
    return 1
}

path_already_configured() {
    local file
    case ":$PATH:" in
        *":$BIN_DIR:"*|*":$BIN_DIR/:"*) return 0 ;;
    esac
    for file in \
        "$HOME/.bashrc" "$HOME/.bash_profile" "$HOME/.profile" \
        "$HOME/.zshrc" "$HOME/.zprofile" "$HOME/.config/fish/config.fish"; do
        if file_has_local_bin "$file"; then
            return 0
        fi
    done
    return 1
}

add_path_block() {
    local file="$1" kind="$2"
    mkdir -p "$(dirname "$file")"
    if [ -f "$file" ] && grep -qF "$PATH_MARKER" "$file"; then
        return 0
    fi
    {
        printf '\n%s\n' "$PATH_MARKER"
        if [ "$kind" = "fish" ]; then
            printf 'contains "$HOME/.local/bin" $PATH; or set -gx PATH "$HOME/.local/bin" $PATH\n'
        else
            printf 'export PATH="$HOME/.local/bin:$PATH"\n'
        fi
    } >> "$file"
    echo "Added ~/.local/bin to PATH in $file"
}

echo "=== Pomo installer ==="

family="$(detect_family)"
missing_labels=()
packages=()

if [ "$family" = "arch" ]; then
    py_pkg="python"
    notify_pkg="libnotify"
    play_pkg="libpulse"
else
    py_pkg="python3"
    notify_pkg="libnotify-bin"
    play_pkg="pulseaudio-utils"
fi

if ! have_cmd python3; then
    missing_labels+=("python3 (required to run Pomo)")
    packages+=("$py_pkg")
fi
if ! have_cmd notify-send; then
    missing_labels+=("notify-send (desktop notifications)")
    packages+=("$notify_pkg")
fi
if ! have_cmd paplay; then
    missing_labels+=("paplay (completion sound)")
    packages+=("$play_pkg")
fi
if [ ! -f "$SOUND_FILE" ]; then
    missing_labels+=("freedesktop sound theme (completion sound)")
    packages+=("sound-theme-freedesktop")
fi

if [ "${#missing_labels[@]}" -eq 0 ]; then
    echo "All dependencies are already installed (python3, notify-send, paplay, sound theme)."
else
    echo "Missing dependencies:"
    for item in "${missing_labels[@]}"; do
        echo "  - $item"
    done
    if [ "$family" = "arch" ] || [ "$family" = "debian" ]; then
        echo "Packages to install: ${packages[*]}"
        if ask_yes_no "Install these packages now? [y/N] "; then
            if ! install_packages "$family" "${packages[@]}"; then
                echo "Warning: package installation did not complete."
                echo "Pomo will still be installed and falls back to a terminal message/bell without paplay or notify-send."
            fi
        else
            echo "Skipped package installation. Notifications/sound without these tools fall back to a terminal message/bell."
        fi
    else
        echo "Could not detect apt-get or pacman, so packages were not installed automatically."
        echo "Install manually on Arch:        sudo pacman -S python libnotify libpulse sound-theme-freedesktop"
        echo "Install manually on Debian/Kali: sudo apt install python3 libnotify-bin pulseaudio-utils sound-theme-freedesktop"
    fi
fi

mkdir -p "$BIN_DIR"
rm -f "$TARGET"
cp "$SOURCE_FILE" "$TARGET"
chmod 755 "$TARGET"
echo "Installed Pomo to $TARGET"

user_shell="$(basename "${SHELL:-bash}")"
if [ "$user_shell" = "fish" ] || have_cmd fish || [ -d "$HOME/.config/fish" ]; then
    if [ -f "$FISH_SOURCE" ]; then
        mkdir -p "$FISH_FUNCTION_DIR"
        cp "$FISH_SOURCE" "$FISH_FUNCTION"
        chmod 644 "$FISH_FUNCTION"
        echo "Installed fish function to $FISH_FUNCTION"
    fi
fi

in_current_path=0
case ":$PATH:" in
    *":$BIN_DIR:"*|*":$BIN_DIR/:"*) in_current_path=1 ;;
esac

if [ "$in_current_path" -eq 1 ] || path_already_configured; then
    echo "~/.local/bin is already on PATH or configured in shell startup files; PATH left unchanged."
else
    case "$user_shell" in
        zsh) add_path_block "$HOME/.zshrc" posix ;;
        fish) add_path_block "$HOME/.config/fish/config.fish" fish ;;
        *) add_path_block "$HOME/.bashrc" posix ;;
    esac
fi

echo
if ! have_cmd python3; then
    echo "Warning: python3 is still missing. Install Python 3 before running Pomo."
fi
if [ "$in_current_path" -eq 0 ]; then
    echo "~/.local/bin is not in this terminal's current PATH yet. Open a new terminal, or run:"
    if [ "$user_shell" = "fish" ]; then
        echo '  set -gx PATH $HOME/.local/bin $PATH'
    else
        echo '  export PATH="$HOME/.local/bin:$PATH"'
    fi
    echo
fi

echo "Pomo is ready! Start a session with:  pomo"
echo "Other quick starts:                  pomo --quick   |   pomo --deep   |   pomo 2"
echo "All commands and options:            pomo --help"
