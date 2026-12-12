#!/usr/bin/env bash
set -euo pipefail

THEME_NAME="Matrix-Morpheus-DualBoot"
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
THEME_DIR=""
GRUB_DEFAULT=""
SKIP_REGENERATE=0

usage() {
    cat <<'EOF'
Usage: sudo ./install.sh [--theme NAME] [--theme-dir PATH] [--grub-default PATH] [--skip-regenerate]

Installs the selected theme (default: Matrix-Morpheus-DualBoot; also supports
Matrix-Morpheus-Static) and sets GRUB_THEME in the detected defaults file.
Use the path options when your distribution stores GRUB files elsewhere.
EOF
}

while (($#)); do
    case "$1" in
        --theme) THEME_NAME="${2:?Missing name for --theme}"; shift 2 ;;
        --theme-dir) THEME_DIR="${2:?Missing path for --theme-dir}"; shift 2 ;;
        --grub-default) GRUB_DEFAULT="${2:?Missing path for --grub-default}"; shift 2 ;;
        --skip-regenerate) SKIP_REGENERATE=1; shift ;;
        --help|-h) usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done

case "$THEME_NAME" in
    Matrix-Morpheus-DualBoot|Matrix-Morpheus-Static) ;;
    *)
        echo "Unsupported theme: $THEME_NAME (choose Matrix-Morpheus-DualBoot or Matrix-Morpheus-Static)." >&2
        exit 2
        ;;
esac

SOURCE_THEME="$SCRIPT_DIR/theme/$THEME_NAME"

if [[ "$EUID" -ne 0 ]]; then
    if [[ "$SKIP_REGENERATE" -eq 1 && -n "$THEME_DIR" && -n "$GRUB_DEFAULT" && "$THEME_DIR" != /boot/* && "$GRUB_DEFAULT" != /etc/* ]]; then
        :
    else
        echo "Run this script as root (for example: sudo ./install.sh)." >&2
        exit 1
    fi
fi
if [[ ! -f "$SOURCE_THEME/theme.txt" ]]; then
    echo "Theme files are incomplete (missing theme.txt). Run 'make assets' before installation." >&2
    exit 1
fi
if [[ "$THEME_NAME" == "Matrix-Morpheus-Static" && ! -f "$SOURCE_THEME/background.png" ]]; then
    echo "Static theme files are incomplete (missing background.png). Run 'make assets' before installation." >&2
    exit 1
fi
if [[ "$THEME_NAME" == "Matrix-Morpheus-DualBoot" ]] && [[ ! -f "$SOURCE_THEME/fallback.png" || ! -f "$SOURCE_THEME/icons/ubuntu.png" || ! -f "$SOURCE_THEME/icons/windows.png" ]]; then
    echo "DualBoot theme files are incomplete. Run 'make assets' before installation." >&2
    exit 1
fi

if [[ -z "$THEME_DIR" ]]; then
    for candidate in /boot/grub/themes /boot/grub2/themes; do
        if [[ -d "$(dirname "$candidate")" ]]; then THEME_DIR="$candidate"; break; fi
    done
    THEME_DIR="${THEME_DIR:-/boot/grub/themes}"
fi
if [[ -z "$GRUB_DEFAULT" ]]; then
    for candidate in /etc/default/grub /etc/default/grub2; do
        if [[ -f "$candidate" ]]; then GRUB_DEFAULT="$candidate"; break; fi
    done
fi
if [[ -z "$GRUB_DEFAULT" || ! -f "$GRUB_DEFAULT" ]]; then
    echo "Could not find GRUB defaults. Pass --grub-default /path/to/defaults." >&2
    exit 1
fi
if [[ "$THEME_DIR" == *$'\n'* || "$GRUB_DEFAULT" == *$'\n'* ]]; then
    echo "Paths containing newlines are not supported." >&2
    exit 1
fi

mkdir -p "$THEME_DIR"
STAGING_DIR="$(mktemp -d "$THEME_DIR/.${THEME_NAME}.XXXXXX")"
BACKUP="${GRUB_DEFAULT}.bak.matrix-morpheus-$(date +%Y%m%d%H%M%S)"
trap 'rm -rf "$STAGING_DIR"' EXIT
cp -R "$SOURCE_THEME/." "$STAGING_DIR/"

TARGET_THEME="$THEME_DIR/$THEME_NAME"
if [[ -e "$TARGET_THEME" ]]; then
    mv "$TARGET_THEME" "${TARGET_THEME}.bak.$(date +%Y%m%d%H%M%S)"
fi
mv "$STAGING_DIR" "$TARGET_THEME"
trap - EXIT

cp -p "$GRUB_DEFAULT" "$BACKUP"
TEMP_DEFAULT="$(mktemp "${GRUB_DEFAULT}.XXXXXX")"
awk -v theme="$TARGET_THEME/theme.txt" '
    /^[[:space:]]*GRUB_THEME=/ { if (!written) print "GRUB_THEME=\"" theme "\""; written=1; next }
    { print }
    END { if (!written) print "GRUB_THEME=\"" theme "\"" }
' "$GRUB_DEFAULT" > "$TEMP_DEFAULT"
cat "$TEMP_DEFAULT" > "$GRUB_DEFAULT"
rm -f "$TEMP_DEFAULT"

if ((SKIP_REGENERATE == 0)); then
    if command -v update-grub >/dev/null 2>&1; then
        update-grub
    elif command -v grub-mkconfig >/dev/null 2>&1 && [[ -d /boot/grub ]]; then
        grub-mkconfig -o /boot/grub/grub.cfg
    elif command -v grub2-mkconfig >/dev/null 2>&1 && [[ -d /boot/grub2 ]]; then
        grub2-mkconfig -o /boot/grub2/grub.cfg
    else
        echo "Theme installed, but no GRUB config generator was detected." >&2
        echo "Generate your GRUB configuration using your distribution's documented command." >&2
    fi
fi

echo "Installed theme at: $TARGET_THEME"
echo "Defaults backup: $BACKUP"
echo "Review the generated GRUB config before rebooting."