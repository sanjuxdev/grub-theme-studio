#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
STATIC_THEME="$ROOT/theme/Matrix-Morpheus-Static"
DUALBOOT_THEME="$ROOT/theme/Matrix-Morpheus-DualBoot"

# 1. Validate Matrix-Morpheus-Static
for file in "$STATIC_THEME/theme.txt" "$STATIC_THEME/background.png"; do
    [[ -s "$file" ]] || { echo "Missing or empty static theme asset: $file" >&2; exit 1; }
done
grep -Fq 'desktop-image: "background.png"' "$STATIC_THEME/theme.txt"
grep -Fq '+ boot_menu {' "$STATIC_THEME/theme.txt"
grep -Fq 'id = "__timeout__"' "$STATIC_THEME/theme.txt"

# 2. Validate Matrix-Morpheus-DualBoot
for file in \
    "$DUALBOOT_THEME/theme.txt" \
    "$DUALBOOT_THEME/fallback.png" \
    "$DUALBOOT_THEME/icons/ubuntu.png" \
    "$DUALBOOT_THEME/icons/windows.png"; do
    [[ -s "$file" ]] || { echo "Missing or empty DualBoot theme asset: $file" >&2; exit 1; }
done
grep -Fq 'desktop-image: "fallback.png"' "$DUALBOOT_THEME/theme.txt"
grep -Fq '+ boot_menu {' "$DUALBOOT_THEME/theme.txt"
grep -Fq 'icon_width = 1920' "$DUALBOOT_THEME/theme.txt"
grep -Fq 'icon_height = 1080' "$DUALBOOT_THEME/theme.txt"
grep -Fq 'item_height = 1080' "$DUALBOOT_THEME/theme.txt"
grep -Fq 'id = "__timeout__"' "$DUALBOOT_THEME/theme.txt"

# 3. Validate DualBoot PNG dimensions, mode, and level-hand alignment
PYTHON_BIN="$(command -v python3 || command -v python)"
"$PYTHON_BIN" - "$ROOT" <<'PY'
import sys
from pathlib import Path
from PIL import Image

root = Path(sys.argv[1])
sys.path.insert(0, str(root / "tools"))
from dualboot_pipeline import measure_hand_vertical_levels

dualboot = root / "theme" / "Matrix-Morpheus-DualBoot"
targets = [
    dualboot / "fallback.png",
    dualboot / "icons" / "ubuntu.png",
    dualboot / "icons" / "windows.png",
]

ref_left_top = None
for path in targets:
    with Image.open(path) as im:
        assert im.size == (1920, 1080), f"{path}: expected 1920x1080, got {im.size}"
        assert im.mode == "RGB", f"{path}: expected RGB, got {im.mode}"
        (lt, lb), (rt, rb) = measure_hand_vertical_levels(im)
        assert abs(lt - rt) <= 2, f"{path}: hands not level (left={lt}, right={rt})"
        if ref_left_top is None:
            ref_left_top = lt
        else:
            assert abs(lt - ref_left_top) <= 2, f"{path}: hand shifted across states ({lt} vs {ref_left_top})"
PY

# 4. Validate shell script syntax (non-mutating; fixture installs use mktemp + --theme-dir)
bash -n "$ROOT/install.sh" "$ROOT/uninstall.sh" "$ROOT/tools/build-assets.sh" "$ROOT/tests/check-theme.sh"
echo "All theme files, DualBoot hand-alignment checks, and shell syntax checks passed."
