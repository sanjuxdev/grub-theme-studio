#!/usr/bin/env bash
set -euo pipefail

THEME_NAME="Matrix-Morpheus-DualBoot"
THEME_DIR="/boot/grub/themes"
GRUB_DEFAULT=""
BACKUP=""
SKIP_REGENERATE=0

usage() {
    cat <<'EOF'
Usage: sudo ./uninstall.sh [--theme NAME] [--theme-dir PATH] [--grub-default PATH] [--skip-regenerate] --restore-backup PATH

Restores the exact GRUB defaults file backup created by install.sh and removes
the selected theme directory (default: Matrix-Morpheus-DualBoot).
EOF
}

while (($#)); do
    case "$1" in
        --theme) THEME_NAME="${2:?Missing name for --theme}"; shift 2 ;;
        --theme-dir) THEME_DIR="${2:?Missing path for --theme-dir}"; shift 2 ;;
        --grub-default) GRUB_DEFAULT="${2:?Missing path for --grub-default}"; shift 2 ;;
        --skip-regenerate) SKIP_REGENERATE=1; shift ;;
        --restore-backup) BACKUP="${2:?Missing path for --restore-backup}"; shift 2 ;;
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

if [[ "$EUID" -ne 0 ]]; then
    if [[ "$SKIP_REGENERATE" -eq 1 && -n "$THEME_DIR" && -n "$GRUB_DEFAULT" && "$THEME_DIR" != /boot/* && "$GRUB_DEFAULT" != /etc/* ]]; then
        :
    else
        echo "Run this script as root (for example: sudo ./uninstall.sh)." >&2
        exit 1
    fi
fi
if [[ -z "$BACKUP" || ! -f "$BACKUP" ]]; then
    echo "Pass a valid install backup using --restore-backup." >&2
    exit 2
fi
if [[ -z "$GRUB_DEFAULT" ]]; then
    GRUB_DEFAULT="${BACKUP%.bak.matrix-morpheus-*}"
fi
if [[ "$GRUB_DEFAULT" == "$BACKUP" || ! -f "$GRUB_DEFAULT" ]]; then
    echo "Could not determine the original GRUB defaults file from the backup name." >&2
    exit 2
fi

cp -p "$BACKUP" "$GRUB_DEFAULT"
rm -rf "$THEME_DIR/$THEME_NAME"
echo "Restored $GRUB_DEFAULT and removed $THEME_DIR/$THEME_NAME"
echo "Regenerate GRUB configuration with your distribution's documented command."