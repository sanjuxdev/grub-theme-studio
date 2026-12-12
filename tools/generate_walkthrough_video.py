#!/usr/bin/env python3
"""Generate the Matrix-Morpheus-DualBoot instructional walkthrough video.

Renders a restrained, ad-agency / product-walkthrough-styled 1920x1080 video
covering the complete Ubuntu installation, GRUB 2 dual-boot preview (using
real assets from ``theme/Matrix-Morpheus-DualBoot/``), and rollback workflow.

Pure Python 3 + Pillow rendering with optional FFmpeg VP8 (``.webm``) encoding
via system ``ffmpeg`` or Playwright's bundled ``ffmpeg-win64.exe``, plus
pure-Pillow ``apng`` and ``webp`` outputs.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Iterable

from PIL import Image, ImageDraw, ImageFont

ROOT: Path = Path(__file__).resolve().parent.parent
VIDEO_SIZE: tuple[int, int] = (1920, 1080)
DEFAULT_FPS: int = 20
TOTAL_DURATION_SEC: float = 48.6
TRANSITION_SEC: float = 0.30

# Palette (WCAG 2.1 AA/AAA verified on #0B0E11 / #11161C)
BG_CANVAS = (11, 14, 17)          # #0B0E11
CARD_SURFACE = (17, 22, 28)       # #11161C
CARD_HEADER = (22, 29, 38)        # #161D26
CARD_BORDER = (34, 43, 53)        # #222B35
TEXT_PRIMARY = (230, 237, 243)    # #E6EDF3
TEXT_SECONDARY = (155, 167, 180)  # #9BA7B4
TEXT_MUTED = (125, 133, 144)      # #7D8590
TEXT_OUTPUT = (190, 203, 216)     # #BECBD8
ACCENT_MATRIX = (114, 247, 154)   # #72F79A
ACCENT_PROMPT = (88, 166, 255)    # #58A6FF
ACCENT_INFO = (121, 192, 255)     # #79C0FF
ACCENT_UBUNTU = (233, 84, 32)     # #E95420
ACCENT_WINDOWS = (0, 164, 239)    # #00A4EF

# Terminal card layout bounds (enforced for every rendered terminal line)
TERM_CARD_RECT = (140, 148, 1780, 888)
TERM_HEADER_BOTTOM = 200
TERM_PAD_X = 48
TERM_PAD_Y = 36
TERM_TEXT_X0 = TERM_CARD_RECT[0] + TERM_PAD_X      # 188
TERM_TEXT_X1 = TERM_CARD_RECT[2] - TERM_PAD_X      # 1732
TERM_TEXT_Y0 = TERM_HEADER_BOTTOM + TERM_PAD_Y     # 236
TERM_TEXT_Y1 = TERM_CARD_RECT[3] - TERM_PAD_Y      # 852
TERM_USABLE_WIDTH = TERM_TEXT_X1 - TERM_TEXT_X0    # 1544

# Carbon Productive Motion cubic-bezier presets
EASE_ENTRANCE = (0.0, 0.0, 0.38, 0.9)
EASE_STANDARD = (0.2, 0.0, 0.38, 0.9)
EASE_EXIT = (0.2, 0.0, 1.0, 0.9)


@dataclass(frozen=True)
class SceneSpec:
    id: str
    title: str
    start_sec: float
    duration_sec: float
    commands: tuple[str, ...]
    outputs: tuple[str, ...]
    takeaway: str
    asset_paths: tuple[str, ...]
    voiceover: str = ""


SCENE_SPECS: tuple[SceneSpec, ...] = (
    SceneSpec(
        id="0",
        title="Matrix-Morpheus-DualBoot",
        start_sec=0.0,
        duration_sec=2.8,
        commands=(),
        outputs=(),
        takeaway="Ubuntu Installation, Dual-Boot GRUB Preview & Rollback",
        asset_paths=(),
        voiceover="Welcome to GRUB Theme Studio. Let's install Matrix Morpheus DualBoot on Ubuntu.",
    ),
    SceneSpec(
        id="1",
        title="Clone Repository",
        start_sec=2.8,
        duration_sec=4.2,
        commands=(
            "$ git clone https://github.com/sanjuxdev/grub-theme-studio.git",
            "$ cd grub-theme-studio",
        ),
        outputs=(
            "Cloning into 'grub-theme-studio'...",
            "remote: Enumerating objects: 26, done.",
            "Receiving objects: 100% (26/26), done.",
        ),
        takeaway="Clone the Apache 2.0 repository and enter the project directory.",
        asset_paths=(),
        voiceover="Step one: clone the GRUB Theme Studio repository onto your Ubuntu system.",
    ),
    SceneSpec(
        id="2",
        title="Build & Verify Assets",
        start_sec=7.0,
        duration_sec=6.0,
        commands=(
            "$ python3 tools/build_assets.py   # or: make assets",
            "$ make check",
        ),
        outputs=(
            "Built static background: theme/Matrix-Morpheus-Static/background.png",
            "Built DualBoot fallback: theme/Matrix-Morpheus-DualBoot/fallback.png",
            "  (1920x1080 RGB, left_y=604..776, right_y=604..787)",
            "Built DualBoot ubuntu:   theme/Matrix-Morpheus-DualBoot/icons/ubuntu.png",
            "  (1920x1080 RGB, left_y=604..776, right_y=604..787)",
            "Built DualBoot windows:  theme/Matrix-Morpheus-DualBoot/icons/windows.png",
            "  (1920x1080 RGB, left_y=604..776, right_y=604..787)",
            "All theme files, DualBoot hand-alignment checks, and shell syntax checks passed.",
        ),
        takeaway="Generates 1920x1080 RGB PNGs with level-aligned hands across every state.",
        asset_paths=(
            "theme/Matrix-Morpheus-DualBoot/fallback.png",
            "theme/Matrix-Morpheus-DualBoot/icons/ubuntu.png",
            "theme/Matrix-Morpheus-DualBoot/icons/windows.png",
        ),
        voiceover="Step two: build and verify the level-aligned theme assets with make check.",
    ),
    SceneSpec(
        id="3",
        title="Back Up GRUB Configuration",
        start_sec=13.0,
        duration_sec=4.4,
        commands=(
            "$ sudo cp -p /etc/default/grub /etc/default/grub.manual.bak",
            "$ sudo cp -p /boot/grub/grub.cfg /boot/grub/grub.cfg.manual.bak",
            "$ ls -lh /etc/default/grub* /boot/grub/grub.cfg*",
        ),
        outputs=(
            "-rw-r--r-- 1 root root 1.2K /etc/default/grub",
            "-rw-r--r-- 1 root root 1.2K /etc/default/grub.manual.bak",
            "-r--r--r-- 1 root root 8.4K /boot/grub/grub.cfg.manual.bak",
        ),
        takeaway="Preserve both /etc/default/grub and /boot/grub/grub.cfg before making changes.",
        asset_paths=(),
        voiceover="Step three: back up your existing GRUB defaults and config files.",
    ),
    SceneSpec(
        id="4",
        title="Install Matrix-Morpheus-DualBoot",
        start_sec=17.4,
        duration_sec=4.8,
        commands=(
            "$ sudo ./install.sh --theme Matrix-Morpheus-DualBoot",
        ),
        outputs=(
            "Generating grub configuration file ...",
            "Installed theme at: /boot/grub/themes/Matrix-Morpheus-DualBoot",
            "Defaults backup: /etc/default/grub.bak.matrix-morpheus-20261212183000",
            "Review the generated GRUB config before rebooting.",
        ),
        takeaway="install.sh sets GRUB_THEME, backs up /etc/default/grub, and invokes update-grub.",
        asset_paths=(),
        voiceover="Step four: run install dot sh for Matrix Morpheus DualBoot.",
    ),
    SceneSpec(
        id="5",
        title="Regenerate GRUB Configuration",
        start_sec=22.2,
        duration_sec=5.2,
        commands=(
            "$ sudo update-grub",
        ),
        outputs=(
            "Sourcing file '/etc/default/grub'",
            "Generating grub configuration file ...",
            "Found theme: /boot/grub/themes/Matrix-Morpheus-DualBoot/theme.txt",
            "Found linux image: /boot/vmlinuz-6.8.0-generic",
            "Found initrd image: /boot/initrd.img-6.8.0-generic",
            "Found Windows Boot Manager on /dev/nvme0n1p1@/EFI/Microsoft/Boot/bootmgfw.efi",
            "Adding boot menu entry for UEFI Firmware Settings ...",
            "done",
        ),
        takeaway="Confirm both Ubuntu and Windows Boot Manager appear before rebooting.",
        asset_paths=("theme/Matrix-Morpheus-DualBoot/theme.txt",),
        voiceover="Step five: run update-grub and confirm Ubuntu and Windows Boot Manager appear.",
    ),
    SceneSpec(
        id="6A",
        title="Choose Pill — Press A for Ubuntu",
        start_sec=27.4,
        duration_sec=4.8,
        commands=(),
        outputs=("Booting in 8 seconds",),
        takeaway="Keys: A (Ubuntu) · D (Windows)",
        asset_paths=(
            "theme/Matrix-Morpheus-DualBoot/icons/ubuntu.png",
            "theme/Matrix-Morpheus-DualBoot/theme.txt",
        ),
        voiceover="At boot, press A to select the Red Pill for Ubuntu, or press D to switch to Windows.",
    ),
    SceneSpec(
        id="6B",
        title="Choose Pill — Press D for Windows",
        start_sec=32.2,
        duration_sec=4.8,
        commands=(),
        outputs=("Booting in 7 seconds",),
        takeaway="Press Down -> All Bootloader Settings",
        asset_paths=(
            "theme/Matrix-Morpheus-DualBoot/icons/windows.png",
            "theme/Matrix-Morpheus-DualBoot/theme.txt",
        ),
        voiceover="Pressing D lights up the Blue Pill for Windows, while both hands stay level.",
    ),
    SceneSpec(
        id="6C",
        title="All Bootloader Settings — Down / e / c",
        start_sec=37.0,
        duration_sec=4.8,
        commands=(),
        outputs=(
            "Ubuntu",
            "> Advanced options for Ubuntu",
            "Windows Boot Manager (on /dev/nvme0n1p1)",
            "UEFI Firmware Settings",
        ),
        takeaway="Keys: Down (Settings) · e (Edit) · c (Console)",
        asset_paths=(
            "theme/Matrix-Morpheus-DualBoot/fallback.png",
            "theme/Matrix-Morpheus-DualBoot/theme.txt",
        ),
        voiceover="To see all bootloader settings, press Down for extra entries, e to edit, or c for console.",
    ),
    SceneSpec(
        id="7",
        title="Rollback & Restore Backup",
        start_sec=41.8,
        duration_sec=5.6,
        commands=(
            "$ sudo ./uninstall.sh --theme Matrix-Morpheus-DualBoot \\",
            "    --theme-dir /boot/grub/themes \\",
            "    --restore-backup /etc/default/grub.bak.matrix-morpheus-20261212183000",
            "$ sudo update-grub",
        ),
        outputs=(
            "Restored /etc/default/grub and removed /boot/grub/themes/Matrix-Morpheus-DualBoot",
            "Regenerate GRUB configuration with your distribution's documented command.",
            "done",
        ),
        takeaway="Restores the exact pre-install /etc/default/grub backup and removes the theme cleanly.",
        asset_paths=(),
        voiceover="Need to roll back? Run uninstall dot sh with your backup path to restore GRUB safely.",
    ),
    SceneSpec(
        id="8",
        title="Ready to Customize GRUB 2",
        start_sec=47.4,
        duration_sec=3.4,
        commands=(),
        outputs=(),
        takeaway="github.com/sanjuxdev/grub-theme-studio  ·  Apache License 2.0",
        asset_paths=(),
        voiceover="Try GRUB Theme Studio on GitHub, open source under Apache 2.0.",
    ),
)

_STEP_NUMBERS: dict[str, int] = {
    "1": 1,
    "2": 2,
    "3": 3,
    "4": 4,
    "5": 5,
    "6A": 6,
    "6B": 6,
    "6C": 6,
    "7": 7,
}


def find_ffmpeg() -> Path | None:
    """Locate full ``ffmpeg`` (preferring imageio-ffmpeg) or Playwright's bundled ``ffmpeg``."""
    try:
        import imageio_ffmpeg  # type: ignore[import-not-found]

        exe = Path(imageio_ffmpeg.get_ffmpeg_exe())
        if exe.is_file():
            return exe
    except Exception:
        pass

    which_ffmpeg = shutil.which("ffmpeg")
    if which_ffmpeg:
        p = Path(which_ffmpeg)
        if p.is_file():
            return p

    search_roots: list[Path] = []
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        search_roots.append(Path(local_app_data) / "ms-playwright")
    home = Path.home()
    search_roots.extend([
        home / "AppData" / "Local" / "ms-playwright",
        home / ".cache" / "ms-playwright",
        home / "Library" / "Caches" / "ms-playwright",
    ])

    for root in search_roots:
        if not root.is_dir():
            continue
        for pattern in ("ffmpeg-*/ffmpeg-win64.exe", "ffmpeg-*/ffmpeg.exe", "ffmpeg-*/ffmpeg"):
            matches = sorted(root.glob(pattern))
            for m in matches:
                if m.is_file():
                    return m
    return None


def _cubic_bezier_ease(t: float, curve: tuple[float, float, float, float]) -> float:
    """Evaluate a CSS cubic-bezier(p1x, p1y, p2x, p2y) easing curve at ``t`` in [0, 1]."""
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0

    p1x, p1y, p2x, p2y = curve
    # Solve x(u) = t via bisection (monotonic for valid CSS curves with p1x, p2x in [0, 1])
    lo, hi = 0.0, 1.0
    u = t
    for _ in range(22):
        u = 0.5 * (lo + hi)
        one_u = 1.0 - u
        x = (3.0 * one_u * one_u * u * p1x) + (3.0 * one_u * u * u * p2x) + (u * u * u)
        if x < t:
            lo = u
        else:
            hi = u
    one_u = 1.0 - u
    return (3.0 * one_u * one_u * u * p1y) + (3.0 * one_u * u * u * p2y) + (u * u * u)


def _load_font(candidates: Iterable[str], size: int) -> ImageFont.ImageFont:
    """Load the first scalable TrueType font passing the anti-bitmap guard."""
    min_height = int(size * 0.65)
    for raw_path in candidates:
        p = Path(raw_path)
        if not p.is_file():
            continue
        try:
            font = ImageFont.truetype(str(p), size=size)
            bbox = font.getbbox("Ag")
            if bbox and (bbox[3] - bbox[1]) >= min_height:
                return font
        except OSError:
            continue

    try:
        font = ImageFont.load_default(size=size)
        bbox = font.getbbox("Ag")
        if bbox and (bbox[3] - bbox[1]) >= min_height:
            return font
    except TypeError:
        pass
    raise RuntimeError(f"No scalable TrueType font available for size={size}")


@dataclass(frozen=True)
class FontSet:
    sans_display: ImageFont.ImageFont
    sans_end_title: ImageFont.ImageFont
    sans_h1: ImageFont.ImageFont
    sans_sub: ImageFont.ImageFont
    sans_body: ImageFont.ImageFont
    sans_pill: ImageFont.ImageFont
    sans_eyebrow: ImageFont.ImageFont
    sans_menu: ImageFont.ImageFont
    sans_menu_bold: ImageFont.ImageFont
    mono_cmd: ImageFont.ImageFont
    mono_out: ImageFont.ImageFont
    mono_chrome: ImageFont.ImageFont
    mono_footer: ImageFont.ImageFont


def _build_fonts() -> FontSet:
    win_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    sans_regular_candidates = [
        str(win_fonts / "segoeui.ttf"),
        str(win_fonts / "arial.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    sans_bold_candidates = [
        str(win_fonts / "segoeuib.ttf"),
        str(win_fonts / "arialbd.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    mono_regular_candidates = [
        str(win_fonts / "CascadiaMono.ttf"),
        str(win_fonts / "consola.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    ]
    mono_bold_candidates = [
        str(win_fonts / "CascadiaMono.ttf"),
        str(win_fonts / "consolab.ttf"),
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
    ]

    return FontSet(
        sans_display=_load_font(sans_bold_candidates, 64),
        sans_end_title=_load_font(sans_bold_candidates, 54),
        sans_h1=_load_font(sans_bold_candidates, 34),
        sans_sub=_load_font(sans_regular_candidates, 28),
        sans_body=_load_font(sans_regular_candidates, 24),
        sans_pill=_load_font(sans_bold_candidates, 18),
        sans_eyebrow=_load_font(sans_bold_candidates, 20),
        sans_menu=_load_font(sans_regular_candidates, 24),
        sans_menu_bold=_load_font(sans_bold_candidates, 24),
        mono_cmd=_load_font(mono_bold_candidates, 28),
        mono_out=_load_font(mono_regular_candidates, 22),
        mono_chrome=_load_font(mono_regular_candidates, 18),
        mono_footer=_load_font(mono_regular_candidates, 20),
    )


def _measure_text_width(text: str, font: ImageFont.ImageFont) -> int:
    if not text:
        return 0
    probe = Image.new("RGB", (8, 8))
    draw = ImageDraw.Draw(probe)
    bbox = draw.textbbox((0, 0), text, font=font)
    return int(bbox[2] - bbox[0])


def wrap_lines_to_width(
    lines: list[str],
    font: ImageFont.ImageFont,
    max_width_px: int,
) -> list[str]:
    """Wrap lines cleanly so every rendered line's textbbox width <= ``max_width_px``."""
    if max_width_px <= 0:
        raise ValueError("max_width_px must be positive")

    wrapped: list[str] = []
    for raw_line in lines:
        if not raw_line or _measure_text_width(raw_line, font) <= max_width_px:
            wrapped.append(raw_line)
            continue

        stripped = raw_line.lstrip(" ")
        indent_len = len(raw_line) - len(stripped)
        indent = " " * indent_len
        cont_indent = indent + "  "
        if _measure_text_width(cont_indent + "x", font) >= max_width_px:
            cont_indent = ""

        tokens = stripped.split(" ")
        current = indent
        first_line = True

        for idx, token in enumerate(tokens):
            prefix = "" if current == (indent if first_line else cont_indent) else " "
            candidate = current + prefix + token
            if _measure_text_width(candidate, font) <= max_width_px:
                current = candidate
                continue

            if current.strip():
                wrapped.append(current)
                first_line = False
                current = cont_indent

            # Handle a single token wider than max_width_px (e.g., long file path)
            if _measure_text_width(current + token, font) <= max_width_px:
                current = current + token
            else:
                chunk_buf = current
                for ch in token:
                    if _measure_text_width(chunk_buf + ch, font) <= max_width_px:
                        chunk_buf += ch
                    else:
                        if chunk_buf.strip():
                            wrapped.append(chunk_buf)
                            first_line = False
                        chunk_buf = cont_indent + ch
                current = chunk_buf

        if current:
            wrapped.append(current)

    return wrapped


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) < 6:
        raise ValueError(f"Invalid hex color: {hex_color}")
    return (
        int(cleaned[0:2], 16),
        int(cleaned[2:4], 16),
        int(cleaned[4:6], 16),
    )


def _parse_dimension(raw: str, total_px: int) -> int:
    val = raw.strip().strip('"').strip("'")
    if val.endswith("%"):
        return int(round(float(val[:-1]) / 100.0 * total_px))
    return int(round(float(val)))


def _parse_dualboot_theme(theme_txt_path: Path) -> dict:
    """Parse fallback + boot_menu geometry, colors, and bottom labels from theme.txt."""
    if not theme_txt_path.is_file():
        raise FileNotFoundError(f"Missing theme.txt: {theme_txt_path}")

    text = theme_txt_path.read_text(encoding="utf-8")
    boot_menus = re.findall(r"\+\s*boot_menu\s*\{([^}]*)\}", text, flags=re.DOTALL)
    labels = re.findall(r"\+\s*label\s*\{([^}]*)\}", text, flags=re.DOTALL)

    def parse_kv(block: str) -> dict[str, str]:
        out: dict[str, str] = {}
        for line in block.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"')
        return out

    fallback_menu = None
    for bm_raw in boot_menus:
        kv = parse_kv(bm_raw)
        if kv.get("left") == "20%" and kv.get("top") == "30%":
            fallback_menu = kv
            break
    if fallback_menu is None:
        raise ValueError(f"Could not find fallback + boot_menu block in {theme_txt_path}")

    w, h = VIDEO_SIZE
    menu_x0 = _parse_dimension(fallback_menu["left"], w)
    menu_y0 = _parse_dimension(fallback_menu["top"], h)
    menu_w = _parse_dimension(fallback_menu["width"], w)
    menu_h = _parse_dimension(fallback_menu["height"], h)

    timeout_label = None
    hint_label = None
    for lb_raw in labels:
        kv = parse_kv(lb_raw)
        if kv.get("id") == "__timeout__":
            timeout_label = kv
        elif "Select" in kv.get("text", ""):
            hint_label = kv

    return {
        "boot_menu_box": (menu_x0, menu_y0, menu_x0 + menu_w, menu_y0 + menu_h),
        "item_color": _hex_to_rgb(fallback_menu["item_color"]),
        "selected_item_color": _hex_to_rgb(fallback_menu["selected_item_color"]),
        "item_height": int(fallback_menu["item_height"]),
        "item_padding": int(fallback_menu["item_padding"]),
        "item_spacing": int(fallback_menu["item_spacing"]),
        "timeout_y": _parse_dimension(timeout_label["top"], h) if timeout_label else int(0.91 * h),
        "timeout_color": _hex_to_rgb(timeout_label["color"]) if timeout_label else (114, 247, 154),
        "timeout_template": timeout_label["text"] if timeout_label else "",
        "hint_y": _parse_dimension(hint_label["top"], h) if hint_label else int(0.95 * h),
        "hint_color": _hex_to_rgb(hint_label["color"]) if hint_label else (75, 143, 92),
        "hint_text": hint_label["text"] if hint_label else "",
    }


def _load_theme_assets(repo_root: Path) -> tuple[dict[str, Image.Image], dict]:
    dualboot_dir = repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    required = {
        "ubuntu": dualboot_dir / "icons" / "ubuntu.png",
        "windows": dualboot_dir / "icons" / "windows.png",
        "fallback": dualboot_dir / "fallback.png",
    }
    loaded: dict[str, Image.Image] = {}
    for key, path in required.items():
        if not path.is_file():
            raise FileNotFoundError(f"Required DualBoot asset not found: {path}")
        with Image.open(path) as im:
            if im.size != VIDEO_SIZE:
                raise ValueError(f"Asset {path} must be {VIDEO_SIZE}, got {im.size}")
            loaded[key] = im.convert("RGB")

    theme_cfg = _parse_dualboot_theme(dualboot_dir / "theme.txt")
    return loaded, theme_cfg


def _blend_color(
    bg: tuple[int, int, int],
    fg: tuple[int, int, int],
    alpha: float,
) -> tuple[int, int, int]:
    a = max(0.0, min(1.0, alpha))
    return (
        int(round(bg[0] + (fg[0] - bg[0]) * a)),
        int(round(bg[1] + (fg[1] - bg[1]) * a)),
        int(round(bg[2] + (fg[2] - bg[2]) * a)),
    )


def _render_intro_scene(fonts: FontSet, y_offset: int = 0) -> Image.Image:
    w, h = VIDEO_SIZE
    img = Image.new("RGB", (w, h), BG_CANVAS)
    draw = ImageDraw.Draw(img)

    # Subtle ambient dark emerald top glow (kept restrained and low-contrast)
    cx = w // 2
    cy = h // 2 - 40 + y_offset

    eyebrow = "G R U B   T H E M E   S T U D I O"
    eb_box = draw.textbbox((0, 0), eyebrow, font=fonts.sans_eyebrow)
    eb_w = eb_box[2] - eb_box[0]
    draw.text((cx - eb_w // 2, cy - 120), eyebrow, font=fonts.sans_eyebrow, fill=ACCENT_MATRIX)

    # Thin Matrix accent rule
    draw.rounded_rectangle((cx - 42, cy - 76, cx + 42, cy - 73), radius=2, fill=ACCENT_MATRIX)

    title = "Matrix-Morpheus-DualBoot"
    t_box = draw.textbbox((0, 0), title, font=fonts.sans_display)
    t_w = t_box[2] - t_box[0]
    draw.text((cx - t_w // 2, cy - 48), title, font=fonts.sans_display, fill=TEXT_PRIMARY)

    subtitle = "Ubuntu Installation, Dual-Boot GRUB Preview & Rollback"
    s_box = draw.textbbox((0, 0), subtitle, font=fonts.sans_sub)
    s_w = s_box[2] - s_box[0]
    draw.text((cx - s_w // 2, cy + 44), subtitle, font=fonts.sans_sub, fill=TEXT_SECONDARY)

    meta = "1920x1080  ·  Level-Aligned Dual-Boot Assets  ·  Apache 2.0"
    m_box = draw.textbbox((0, 0), meta, font=fonts.mono_chrome)
    m_w = m_box[2] - m_box[0]
    draw.text((cx - m_w // 2, cy + 120), meta, font=fonts.mono_chrome, fill=TEXT_MUTED)

    return img


def _render_end_scene(fonts: FontSet, y_offset: int = 0) -> Image.Image:
    w, h = VIDEO_SIZE
    img = Image.new("RGB", (w, h), BG_CANVAS)
    draw = ImageDraw.Draw(img)

    cx = w // 2
    cy = h // 2 - 20 + y_offset

    draw.rounded_rectangle((cx - 42, cy - 132, cx + 42, cy - 129), radius=2, fill=ACCENT_MATRIX)

    title = "Ready to Customize GRUB 2"
    t_box = draw.textbbox((0, 0), title, font=fonts.sans_end_title)
    t_w = t_box[2] - t_box[0]
    draw.text((cx - t_w // 2, cy - 102), title, font=fonts.sans_end_title, fill=TEXT_PRIMARY)

    sub = "Clean dual-boot theming with verified level-aligned assets and safe rollback."
    s_box = draw.textbbox((0, 0), sub, font=fonts.sans_body)
    s_w = s_box[2] - s_box[0]
    draw.text((cx - s_w // 2, cy - 18), sub, font=fonts.sans_body, fill=TEXT_SECONDARY)

    pills = (
        ("Ubuntu + Windows Dual-Boot", ACCENT_UBUNTU),
        ("Level-Aligned 1920x1080 PNGs", ACCENT_MATRIX),
        ("Safe Backup & Rollback", ACCENT_WINDOWS),
    )
    pill_pad_x = 24
    pill_h = 50
    gap = 22
    pill_widths: list[int] = []
    for label, _ in pills:
        lb = draw.textbbox((0, 0), label, font=fonts.sans_pill)
        pill_widths.append((lb[2] - lb[0]) + pill_pad_x * 2 + 20)

    total_w = sum(pill_widths) + gap * (len(pills) - 1)
    px = cx - total_w // 2
    py = cy + 48
    for (label, dot_color), pw in zip(pills, pill_widths):
        draw.rounded_rectangle(
            (px, py, px + pw, py + pill_h),
            radius=pill_h // 2,
            fill=CARD_SURFACE,
            outline=(38, 52, 45),
            width=1,
        )
        draw.ellipse((px + 18, py + pill_h // 2 - 5, px + 28, py + pill_h // 2 + 5), fill=dot_color)
        lb = draw.textbbox((0, 0), label, font=fonts.sans_pill)
        lh = lb[3] - lb[1]
        draw.text(
            (px + 38, py + (pill_h - lh) // 2 - lb[1]),
            label,
            font=fonts.sans_pill,
            fill=TEXT_PRIMARY,
        )
        px += pw + gap

    footer = "github.com/sanjuxdev/grub-theme-studio  ·  Apache License 2.0"
    fb = draw.textbbox((0, 0), footer, font=fonts.mono_footer)
    fw = fb[2] - fb[0]
    draw.text((cx - fw // 2, cy + 162), footer, font=fonts.mono_footer, fill=TEXT_MUTED)

    return img


def _draw_terminal_command_line(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    line: str,
    font: ImageFont.ImageFont,
    alpha: float,
) -> tuple[int, int, int, int]:
    """Render a command line with colored ``$`` prompt and inline ``# comment``."""
    full_bbox = draw.textbbox((x, y), line, font=font)
    cur_x = x

    if line.startswith("$ "):
        prompt = "$ "
        rest = line[2:]
        p_color = _blend_color(CARD_SURFACE, ACCENT_PROMPT, alpha)
        draw.text((cur_x, y), prompt, font=font, fill=p_color)
        cur_x += _measure_text_width(prompt, font)
    else:
        rest = line

    if "  # " in rest:
        cmd_part, comment_part = rest.split("  # ", 1)
        cmd_color = _blend_color(CARD_SURFACE, TEXT_PRIMARY, alpha)
        cmt_color = _blend_color(CARD_SURFACE, TEXT_MUTED, alpha)
        draw.text((cur_x, y), cmd_part, font=font, fill=cmd_color)
        cur_x += _measure_text_width(cmd_part, font)
        draw.text((cur_x, y), "  # " + comment_part, font=font, fill=cmt_color)
    else:
        cmd_color = _blend_color(CARD_SURFACE, TEXT_PRIMARY, alpha)
        draw.text((cur_x, y), rest, font=font, fill=cmd_color)

    return full_bbox


def _output_line_color(line: str) -> tuple[int, int, int]:
    stripped = line.strip()
    if (
        stripped == "done"
        or "passed." in stripped
        or stripped.startswith("Installed theme at:")
        or stripped.startswith("Restored ")
    ):
        return ACCENT_MATRIX
    if "Windows Boot Manager" in stripped or stripped.startswith("Found theme:"):
        return ACCENT_INFO
    if stripped.startswith("(") and "left_y=" in stripped:
        return TEXT_SECONDARY
    return TEXT_OUTPUT


def _render_terminal_scene(
    spec: SceneSpec,
    fonts: FontSet,
    cmd_alpha: float,
    out_alpha: float,
    card_y_offset: int = 0,
    validate_bounds: bool = True,
) -> Image.Image:
    w, h = VIDEO_SIZE
    img = Image.new("RGB", (w, h), BG_CANVAS)
    draw = ImageDraw.Draw(img)

    step_num = _STEP_NUMBERS[spec.id]
    cx0, cy0, cx1, cy1 = TERM_CARD_RECT
    cy0 += card_y_offset
    cy1 += card_y_offset
    header_bottom = TERM_HEADER_BOTTOM + card_y_offset

    # Top Bar (y=48..108)
    pill_text = f"STEP {step_num} / 7"
    pb = draw.textbbox((0, 0), pill_text, font=fonts.sans_pill)
    pill_w = (pb[2] - pb[0]) + 36
    pill_h = 42
    pill_x0 = cx0
    pill_y0 = 57
    draw.rounded_rectangle(
        (pill_x0, pill_y0, pill_x0 + pill_w, pill_y0 + pill_h),
        radius=pill_h // 2,
        fill=(19, 35, 27),
        outline=(39, 87, 59),
        width=1,
    )
    draw.text(
        (pill_x0 + 18, pill_y0 + (pill_h - (pb[3] - pb[1])) // 2 - pb[1]),
        pill_text,
        font=fonts.sans_pill,
        fill=ACCENT_MATRIX,
    )

    tb = draw.textbbox((0, 0), spec.title, font=fonts.sans_h1)
    title_y = 78 - (tb[3] - tb[1]) // 2 - tb[1]
    draw.text((pill_x0 + pill_w + 20, title_y), spec.title, font=fonts.sans_h1, fill=TEXT_PRIMARY)

    # Right 7-segment progress track
    seg_w, seg_h, seg_gap = 30, 6, 6
    track_w = 7 * seg_w + 6 * seg_gap
    tx = cx1 - track_w
    ty = 75
    for idx in range(1, 8):
        fill = ACCENT_MATRIX if idx <= step_num else CARD_BORDER
        draw.rounded_rectangle((tx, ty, tx + seg_w, ty + seg_h), radius=3, fill=fill)
        tx += seg_w + seg_gap

    # Terminal Card
    draw.rounded_rectangle(
        (cx0, cy0, cx1, cy1),
        radius=14,
        fill=CARD_SURFACE,
        outline=CARD_BORDER,
        width=1,
    )
    # Header Bar
    draw.rounded_rectangle(
        (cx0 + 1, cy0 + 1, cx1 - 1, header_bottom),
        radius=13,
        fill=CARD_HEADER,
    )
    draw.rectangle((cx0 + 1, header_bottom - 13, cx1 - 1, header_bottom), fill=CARD_HEADER)
    draw.line((cx0 + 1, header_bottom, cx1 - 1, header_bottom), fill=CARD_BORDER, width=1)

    # Neutral window controls
    dot_y = (cy0 + header_bottom) // 2
    for dot_x in (cx0 + 28, cx0 + 48, cx0 + 68):
        draw.ellipse((dot_x - 5, dot_y - 5, dot_x + 5, dot_y + 5), fill=(58, 70, 84))

    header_title = "ubuntu@dualboot: ~/grub-theme-studio"
    hb = draw.textbbox((0, 0), header_title, font=fonts.mono_chrome)
    draw.text(
        ((cx0 + cx1) // 2 - (hb[2] - hb[0]) // 2, dot_y - (hb[3] - hb[1]) // 2 - hb[1]),
        header_title,
        font=fonts.mono_chrome,
        fill=TEXT_SECONDARY,
    )

    bash_badge = "bash"
    bb = draw.textbbox((0, 0), bash_badge, font=fonts.mono_chrome)
    draw.text(
        (cx1 - 24 - (bb[2] - bb[0]), dot_y - (bb[3] - bb[1]) // 2 - bb[1]),
        bash_badge,
        font=fonts.mono_chrome,
        fill=TEXT_MUTED,
    )

    # Wrapped commands and outputs inside usable bounds [188..1732, 236..852]
    wrapped_cmds = wrap_lines_to_width(list(spec.commands), fonts.mono_cmd, TERM_USABLE_WIDTH)
    wrapped_outs = wrap_lines_to_width(list(spec.outputs), fonts.mono_out, TERM_USABLE_WIDTH)

    cur_y = TERM_TEXT_Y0 + card_y_offset
    cmd_step_y = 42
    out_step_y = 33

    if cmd_alpha > 0.0:
        for line in wrapped_cmds:
            bbox = _draw_terminal_command_line(draw, TERM_TEXT_X0, cur_y, line, fonts.mono_cmd, cmd_alpha)
            if validate_bounds and card_y_offset == 0:
                if bbox[0] < TERM_TEXT_X0 or bbox[2] > TERM_TEXT_X1 or bbox[3] > TERM_TEXT_Y1:
                    raise ValueError(
                        f"Command line exceeded terminal bounds in scene {spec.id}: {bbox} for {line!r}"
                    )
            cur_y += cmd_step_y
    else:
        cur_y += len(wrapped_cmds) * cmd_step_y

    # Subtle divider between command and output blocks
    div_y = cur_y + 12
    if out_alpha > 0.0 and wrapped_outs:
        div_color = _blend_color(CARD_SURFACE, CARD_BORDER, out_alpha)
        draw.line((TERM_TEXT_X0, div_y, TERM_TEXT_X1, div_y), fill=div_color, width=1)

    cur_y += 28
    if out_alpha > 0.0:
        for line in wrapped_outs:
            target_color = _output_line_color(line)
            fill = _blend_color(CARD_SURFACE, target_color, out_alpha)
            bbox = draw.textbbox((TERM_TEXT_X0, cur_y), line, font=fonts.mono_out)
            draw.text((TERM_TEXT_X0, cur_y), line, font=fonts.mono_out, fill=fill)
            if validate_bounds and card_y_offset == 0:
                if bbox[0] < TERM_TEXT_X0 or bbox[2] > TERM_TEXT_X1 or bbox[3] > TERM_TEXT_Y1:
                    raise ValueError(
                        f"Output line exceeded terminal bounds in scene {spec.id}: {bbox} for {line!r}"
                    )
            cur_y += out_step_y

    # Bottom quiet takeaway strip (y=924..1016)
    draw.rounded_rectangle((cx0, 954, cx0 + 4, 980), radius=2, fill=ACCENT_MATRIX)
    tk_b = draw.textbbox((0, 0), spec.takeaway, font=fonts.sans_body)
    draw.text(
        (cx0 + 18, 967 - (tk_b[3] - tk_b[1]) // 2 - tk_b[1]),
        spec.takeaway,
        font=fonts.sans_body,
        fill=TEXT_SECONDARY,
    )

    return img


def _render_grub_preview_scene(
    spec: SceneSpec,
    base_rgb: Image.Image,
    theme_cfg: dict,
    fonts: FontSet,
    pressed_key: str | None = None,
    show_level_guide: bool = False,
) -> Image.Image:
    """Composite real DualBoot asset + theme.txt overlay + A/D pill-selection keycaps."""
    rgba = base_rgb.convert("RGBA")
    w, h = VIDEO_SIZE

    # Scene 6C: render exact theme.txt fallback + boot_menu scrim and entries ONLY inside boot_menu box
    if spec.id == "6C":
        mx0, my0, mx1, my1 = theme_cfg["boot_menu_box"]
        menu_overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        mdraw = ImageDraw.Draw(menu_overlay)
        mdraw.rounded_rectangle(
            (mx0, my0, mx1, my1),
            radius=10,
            fill=(8, 12, 10, 214),  # rgba(8, 12, 10, 0.84)
            outline=(45, 76, 56, 255),  # #2d4c38 hairline
            width=1,
        )

        # Render menu entries matching theme.txt item_color & selected_item_color
        pad_x = 32
        row_h = max(48, theme_cfg["item_height"] + theme_cfg["item_padding"])
        row_gap = max(8, theme_cfg["item_spacing"] + 4)
        cur_y = my0 + 44

        item_rgb = theme_cfg["item_color"]
        sel_rgb = theme_cfg["selected_item_color"]

        for idx, entry in enumerate(spec.outputs):
            is_selected = entry.startswith(">")
            if is_selected:
                mdraw.rounded_rectangle(
                    (mx0 + 20, cur_y, mx1 - 20, cur_y + row_h),
                    radius=6,
                    fill=(14, 38, 24, 230),
                    outline=(*sel_rgb, 130),
                    width=1,
                )
                mdraw.rounded_rectangle(
                    (mx0 + 20, cur_y + 6, mx0 + 25, cur_y + row_h - 6),
                    radius=2,
                    fill=(*sel_rgb, 255),
                )
            text_font = fonts.sans_menu_bold if is_selected else fonts.sans_menu
            text_color = (*sel_rgb, 255) if is_selected else (*item_rgb, 255)
            tb = mdraw.textbbox((0, 0), entry, font=text_font)
            th = tb[3] - tb[1]
            mdraw.text(
                (mx0 + pad_x + 12, cur_y + (row_h - th) // 2 - tb[1]),
                entry,
                font=text_font,
                fill=text_color,
            )
            cur_y += row_h + row_gap

        rgba = Image.alpha_composite(rgba, menu_overlay)

    # Non-overlapping Top HUD Pills (y=36..80) + theme.txt bottom labels
    hud = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    hdraw = ImageDraw.Draw(hud)

    if spec.id == "6A":
        dot_color = ACCENT_UBUNTU
        seconds_left = 8
    elif spec.id == "6B":
        dot_color = ACCENT_WINDOWS
        seconds_left = 7
    else:
        dot_color = ACCENT_MATRIX
        seconds_left = 6

    left_text = f"STEP 6 / 7 · {spec.title}"
    lb = hdraw.textbbox((0, 0), left_text, font=fonts.sans_pill)
    left_pill_w = (lb[2] - lb[0]) + 56
    hdraw.rounded_rectangle(
        (48, 36, 48 + left_pill_w, 80),
        radius=22,
        fill=(11, 14, 17, 226),
        outline=(44, 62, 52, 255),
        width=1,
    )
    hdraw.ellipse((66, 53, 76, 63), fill=(*dot_color, 255))
    hdraw.text(
        (86, 58 - (lb[3] - lb[1]) // 2 - lb[1]),
        left_text,
        font=fonts.sans_pill,
        fill=(*TEXT_PRIMARY, 255),
    )

    right_text = spec.takeaway
    rb = hdraw.textbbox((0, 0), right_text, font=fonts.sans_pill)
    right_pill_w = (rb[2] - rb[0]) + 40
    rx0 = 1872 - right_pill_w
    if rx0 <= 48 + left_pill_w + 24:
        raise ValueError(f"Top HUD pills overlap in scene {spec.id}")
    hdraw.rounded_rectangle(
        (rx0, 36, 1872, 80),
        radius=22,
        fill=(11, 14, 17, 226),
        outline=(44, 62, 52, 255),
        width=1,
    )
    hdraw.text(
        (rx0 + 20, 58 - (rb[3] - rb[1]) // 2 - rb[1]),
        right_text,
        font=fonts.sans_pill,
        fill=(*theme_cfg["item_color"], 255),
    )

    # Bootloader preview stays clean (no "Booting in X seconds" or footer text)

    # Subtle horizontal level-hand alignment guide on 6B
    if show_level_guide:
        for dash_x in range(280, 1640, 28):
            hdraw.line([(dash_x, 604), (min(dash_x + 14, 1640), 604)], fill=(114, 247, 154, 135), width=2)
        badge_txt = "Hands aligned: y = 604 px (0 px shift)"
        bb = hdraw.textbbox((0, 0), badge_txt, font=fonts.mono_footer)
        bw = bb[2] - bb[0]
        hdraw.rounded_rectangle(
            (w // 2 - bw // 2 - 16, 560, w // 2 + bw // 2 + 16, 594),
            radius=17,
            fill=(11, 18, 14, 215),
            outline=(114, 247, 154, 180),
            width=1,
        )
        hdraw.text(
            (w // 2 - bw // 2, 577 - (bb[3] - bb[1]) // 2 - bb[1]),
            badge_txt,
            font=fonts.mono_footer,
            fill=(114, 247, 154, 255),
        )

    # Tactile Pill-Selection & Settings Keycap Bar (bottom-left, clear of theme labels)
    keycaps = (
        ("A", "Ubuntu (Red)", ACCENT_UBUNTU, spec.id == "6A"),
        ("D", "Windows (Blue)", ACCENT_WINDOWS, spec.id == "6B"),
        ("Down", "All Settings", ACCENT_MATRIX, spec.id == "6C"),
        ("e / c", "Edit / Console", TEXT_SECONDARY, False),
    )
    kx = 48
    ky = 842
    for key_lbl, desc_lbl, accent, is_active in keycaps:
        is_pressed = pressed_key == key_lbl
        kb = hdraw.textbbox((0, 0), key_lbl, font=fonts.mono_footer)
        db = hdraw.textbbox((0, 0), desc_lbl, font=fonts.sans_pill)
        kw = max(44, (kb[2] - kb[0]) + 22)
        dw = (db[2] - db[0]) + 18
        total_box_w = kw + dw + 14
        fill_bg = (22, 44, 30, 240) if is_pressed else ((16, 24, 20, 230) if is_active else (11, 14, 17, 215))
        border = (*accent, 255) if (is_pressed or is_active) else (44, 62, 52, 220)
        y_shift = 3 if is_pressed else 0
        hdraw.rounded_rectangle(
            (kx, ky + y_shift, kx + total_box_w, ky + 44 + y_shift),
            radius=10,
            fill=fill_bg,
            outline=border,
            width=2 if is_pressed else 1,
        )
        hdraw.rounded_rectangle(
            (kx + 6, ky + 6 + y_shift, kx + 6 + kw, ky + 38 + y_shift),
            radius=6,
            fill=(*accent, 235) if (is_pressed or is_active) else (28, 36, 32, 240),
        )
        hdraw.text(
            (kx + 6 + (kw - (kb[2] - kb[0])) // 2, ky + 22 + y_shift - (kb[3] - kb[1]) // 2 - kb[1]),
            key_lbl,
            font=fonts.mono_footer,
            fill=(8, 12, 10, 255) if (is_pressed or is_active) else (*TEXT_PRIMARY, 255),
        )
        hdraw.text(
            (kx + kw + 14, ky + 22 + y_shift - (db[3] - db[1]) // 2 - db[1]),
            desc_lbl,
            font=fonts.sans_pill,
            fill=(*TEXT_PRIMARY, 255) if (is_pressed or is_active) else (*TEXT_SECONDARY, 235),
        )
        kx += total_box_w + 14

    rgba = Image.alpha_composite(rgba, hud)
    return rgba.convert("RGB")


def _encode_mjpeg_frame(image: Image.Image) -> bytes:
    buf = io.BytesIO()
    image.save(buf, format="JPEG", quality=98, subsampling=0)
    return buf.getvalue()


def _allocate_scene_frames(fps: int) -> list[tuple[SceneSpec, int, int]]:
    """Return ``(spec, start_frame, frame_count)`` summing to exact total frames."""
    if fps <= 0:
        raise ValueError(f"fps must be positive, got {fps}")
    allocations: list[tuple[SceneSpec, int, int]] = []
    prev_end = 0
    for spec in SCENE_SPECS:
        target_end = round((spec.start_sec + spec.duration_sec) * fps)
        count = max(1, target_end - prev_end)
        allocations.append((spec, prev_end, count))
        prev_end += count
    return allocations


def _synthesize_voiceover_track(
    allocations: list[tuple[SceneSpec, int, int]],
    fps: int,
    ffmpeg_bin: Path,
    tmpdir: Path,
) -> Path | None:
    """Synthesize per-scene voiceover clips and mix them at exact scene start times."""
    clips: list[tuple[Path, int]] = []
    total_ms = int(round(sum(c for _, _, c in allocations) * 1000.0 / fps))

    use_edge = False
    try:
        import asyncio
        import edge_tts  # type: ignore[import-not-found]

        async def _synth_all() -> None:
            for spec, start_idx, _ in allocations:
                if not spec.voiceover.strip():
                    continue
                out_mp3 = tmpdir / f"vo_{spec.id}.mp3"
                comm = edge_tts.Communicate(spec.voiceover, "en-US-AndrewNeural", rate="+6%")
                await comm.save(str(out_mp3))
                if out_mp3.is_file() and out_mp3.stat().st_size > 0:
                    delay_ms = int(round(start_idx * 1000.0 / fps)) + 200
                    clips.append((out_mp3, delay_ms))

        asyncio.run(_synth_all())
        use_edge = len(clips) > 0
    except Exception:
        clips.clear()
        use_edge = False

    if not use_edge and sys.platform == "win32":
        for spec, start_idx, _ in allocations:
            if not spec.voiceover.strip():
                continue
            out_wav = tmpdir / f"vo_{spec.id}.wav"
            safe_txt = spec.voiceover.replace("'", "''")
            ps_cmd = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                "$s.Rate = 1; "
                f"$s.SetOutputToWaveFile('{out_wav}'); "
                f"$s.Speak('{safe_txt}'); "
                "$s.Dispose()"
            )
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode == 0 and out_wav.is_file() and out_wav.stat().st_size > 44:
                delay_ms = int(round(start_idx * 1000.0 / fps)) + 200
                clips.append((out_wav, delay_ms))

    if not clips:
        return None

    mixed_wav = tmpdir / "voiceover_mix.wav"
    cmd: list[str] = [str(ffmpeg_bin), "-y"]
    cmd.extend(["-f", "lavfi", "-i", f"anullsrc=r=44100:cl=mono:d={total_ms / 1000.0:.3f}"])
    filter_parts: list[str] = []
    mix_inputs = ["[0:a]"]
    for idx, (clip_path, delay_ms) in enumerate(clips, start=1):
        cmd.extend(["-i", str(clip_path)])
        filter_parts.append(
            f"[{idx}:a]aresample=44100,aformat=channel_layouts=mono,adelay={delay_ms}|{delay_ms}[a{idx}]"
        )
        mix_inputs.append(f"[a{idx}]")

    filter_parts.append(
        f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=first:normalize=0,volume=1.15[aout]"
    )
    cmd.extend([
        "-filter_complex", ";".join(filter_parts),
        "-map", "[aout]",
        "-c:a", "pcm_s16le",
        str(mixed_wav),
    ])
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode == 0 and mixed_wav.is_file() and mixed_wav.stat().st_size > 44:
        return mixed_wav
    return None


def generate_walkthrough(
    output_path: Path,
    fmt: str = "webm",
    fps: int = DEFAULT_FPS,
    manifest_path: Path | None = None,
    keyframes_dir: Path | None = None,
    narration_path: Path | None = None,
    repo_root: Path = ROOT,
    include_voice: bool = True,
) -> dict:
    """Render and encode the complete walkthrough video and return its JSON manifest."""
    fmt_norm = fmt.lower().strip()
    if fmt_norm not in {"webm", "mp4", "apng", "webp"}:
        raise ValueError(f"Unsupported format: {fmt!r} (expected webm, mp4, apng, or webp)")
    if narration_path is not None:
        narration_path = Path(narration_path)
        if fmt_norm not in {"webm", "mp4"}:
            raise ValueError("Narration audio is supported only for WebM/MP4 output")
        if not narration_path.is_file():
            raise FileNotFoundError(f"Narration file not found: {narration_path}")

    ffmpeg_bin: Path | None = None
    if fmt_norm in {"webm", "mp4"}:
        ffmpeg_bin = find_ffmpeg()
        if ffmpeg_bin is None:
            raise RuntimeError("ffmpeg binary not found; install ffmpeg or use --format apng")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if keyframes_dir is not None:
        keyframes_dir = Path(keyframes_dir)
        keyframes_dir.mkdir(parents=True, exist_ok=True)

    assets, theme_cfg = _load_theme_assets(repo_root)
    fonts = _build_fonts()
    allocations = _allocate_scene_frames(fps)
    total_frames = sum(count for _, _, count in allocations)

    trans_frames = max(1, round(TRANSITION_SEC * fps))
    cmd_fade_frames = max(1, round(0.25 * fps))
    beat_frames = max(1, round(0.25 * fps))
    out_fade_frames = max(1, round(0.25 * fps))

    manifest_scenes: list[dict] = []
    prev_final_frame: Image.Image | None = None
    all_images: list[Image.Image] = []

    def emit_frames(
        fh_mjpeg,
        spec: SceneSpec,
        start_idx: int,
        frame_count: int,
    ) -> Image.Image:
        nonlocal prev_final_frame
        midpoint_local = frame_count // 2
        midpoint_img: Image.Image | None = None
        last_img: Image.Image | None = None

        if spec.id == "0":
            static_img = _render_intro_scene(fonts, y_offset=0)
            black_bg = Image.new("RGB", VIDEO_SIZE, BG_CANVAS)
            static_jpeg = _encode_mjpeg_frame(static_img) if fh_mjpeg is not None else None

            for i in range(frame_count):
                if i < trans_frames:
                    t = (i + 1) / trans_frames
                    eased = _cubic_bezier_ease(t, EASE_ENTRANCE)
                    y_off = int(round(12 * (1.0 - eased)))
                    raw = _render_intro_scene(fonts, y_offset=y_off) if y_off != 0 else static_img
                    frame_img = Image.blend(black_bg, raw, eased)
                    frame_bytes = _encode_mjpeg_frame(frame_img) if fh_mjpeg is not None else None
                else:
                    frame_img = static_img
                    frame_bytes = static_jpeg
                if fh_mjpeg is not None and frame_bytes is not None:
                    fh_mjpeg.write(frame_bytes)
                else:
                    all_images.append(frame_img)
                if i == midpoint_local:
                    midpoint_img = frame_img
                last_img = frame_img

        elif spec.id == "8":
            static_img = _render_end_scene(fonts, y_offset=0)
            static_jpeg = _encode_mjpeg_frame(static_img) if fh_mjpeg is not None else None
            base_prev = prev_final_frame if prev_final_frame is not None else Image.new("RGB", VIDEO_SIZE, BG_CANVAS)

            for i in range(frame_count):
                if i < trans_frames:
                    t = (i + 1) / trans_frames
                    eased = _cubic_bezier_ease(t, EASE_ENTRANCE)
                    y_off = int(round(12 * (1.0 - eased)))
                    raw = _render_end_scene(fonts, y_offset=y_off) if y_off != 0 else static_img
                    frame_img = Image.blend(base_prev, raw, eased)
                    frame_bytes = _encode_mjpeg_frame(frame_img) if fh_mjpeg is not None else None
                else:
                    frame_img = static_img
                    frame_bytes = static_jpeg
                if fh_mjpeg is not None and frame_bytes is not None:
                    fh_mjpeg.write(frame_bytes)
                else:
                    all_images.append(frame_img)
                if i == midpoint_local:
                    midpoint_img = frame_img
                last_img = frame_img

        elif spec.id in {"6A", "6B", "6C"}:
            asset_key = {"6A": "ubuntu", "6B": "windows", "6C": "fallback"}[spec.id]
            show_guide = spec.id == "6B"
            static_img = _render_grub_preview_scene(
                spec, assets[asset_key], theme_cfg, fonts, pressed_key=None, show_level_guide=show_guide
            )
            static_jpeg = _encode_mjpeg_frame(static_img) if fh_mjpeg is not None else None
            press_key = "D" if spec.id == "6A" else ("Down" if spec.id == "6B" else None)
            pressed_img = (
                _render_grub_preview_scene(
                    spec, assets[asset_key], theme_cfg, fonts, pressed_key=press_key, show_level_guide=show_guide
                )
                if press_key is not None
                else static_img
            )
            pressed_jpeg = _encode_mjpeg_frame(pressed_img) if fh_mjpeg is not None else None
            base_prev = prev_final_frame if prev_final_frame is not None else static_img
            press_start = max(trans_frames, frame_count - max(1, int(round(0.85 * fps))))

            for i in range(frame_count):
                if i < trans_frames:
                    t = (i + 1) / trans_frames
                    eased = _cubic_bezier_ease(t, EASE_STANDARD)
                    frame_img = Image.blend(base_prev, static_img, eased)
                    frame_bytes = _encode_mjpeg_frame(frame_img) if fh_mjpeg is not None else None
                elif i >= press_start and press_key is not None:
                    frame_img = pressed_img
                    frame_bytes = pressed_jpeg
                else:
                    frame_img = static_img
                    frame_bytes = static_jpeg
                if fh_mjpeg is not None and frame_bytes is not None:
                    fh_mjpeg.write(frame_bytes)
                else:
                    all_images.append(frame_img)
                if i == midpoint_local:
                    midpoint_img = frame_img
                last_img = frame_img

        else:
            # Terminal scenes 1..5, 7 with phased reveal -> completely static hold
            static_img = _render_terminal_scene(spec, fonts, cmd_alpha=1.0, out_alpha=1.0, card_y_offset=0, validate_bounds=True)
            static_jpeg = _encode_mjpeg_frame(static_img) if fh_mjpeg is not None else None
            chrome_img = _render_terminal_scene(spec, fonts, cmd_alpha=0.0, out_alpha=0.0, card_y_offset=0, validate_bounds=False)
            cmd_only_img = _render_terminal_scene(spec, fonts, cmd_alpha=1.0, out_alpha=0.0, card_y_offset=0, validate_bounds=False)
            cmd_only_jpeg = _encode_mjpeg_frame(cmd_only_img) if fh_mjpeg is not None else None

            base_prev = prev_final_frame if prev_final_frame is not None else chrome_img
            slide_on_entry = spec.id in {"1", "7"}

            t_cmd_end = trans_frames + cmd_fade_frames
            t_beat_end = t_cmd_end + beat_frames
            t_out_end = t_beat_end + out_fade_frames

            for i in range(frame_count):
                if i < trans_frames:
                    t = (i + 1) / trans_frames
                    eased = _cubic_bezier_ease(t, EASE_ENTRANCE if slide_on_entry else EASE_STANDARD)
                    y_off = int(round(16 * (1.0 - eased))) if slide_on_entry else 0
                    target = (
                        _render_terminal_scene(spec, fonts, cmd_alpha=0.0, out_alpha=0.0, card_y_offset=y_off, validate_bounds=False)
                        if y_off != 0
                        else chrome_img
                    )
                    frame_img = Image.blend(base_prev, target, eased)
                    frame_bytes = _encode_mjpeg_frame(frame_img) if fh_mjpeg is not None else None
                elif i < t_cmd_end:
                    t = (i - trans_frames + 1) / cmd_fade_frames
                    eased = _cubic_bezier_ease(t, EASE_ENTRANCE)
                    frame_img = _render_terminal_scene(spec, fonts, cmd_alpha=eased, out_alpha=0.0, card_y_offset=0, validate_bounds=False)
                    frame_bytes = _encode_mjpeg_frame(frame_img) if fh_mjpeg is not None else None
                elif i < t_beat_end:
                    frame_img = cmd_only_img
                    frame_bytes = cmd_only_jpeg
                elif i < t_out_end:
                    t = (i - t_beat_end + 1) / out_fade_frames
                    eased = _cubic_bezier_ease(t, EASE_ENTRANCE)
                    frame_img = _render_terminal_scene(spec, fonts, cmd_alpha=1.0, out_alpha=eased, card_y_offset=0, validate_bounds=False)
                    frame_bytes = _encode_mjpeg_frame(frame_img) if fh_mjpeg is not None else None
                else:
                    frame_img = static_img
                    frame_bytes = static_jpeg

                if fh_mjpeg is not None and frame_bytes is not None:
                    fh_mjpeg.write(frame_bytes)
                else:
                    all_images.append(frame_img)
                if i == midpoint_local:
                    midpoint_img = frame_img
                last_img = frame_img

        assert midpoint_img is not None and last_img is not None
        if keyframes_dir is not None:
            kf_path = keyframes_dir / f"scene_{spec.id}.png"
            midpoint_img.save(kf_path, format="PNG")

        manifest_scenes.append({
            "id": spec.id,
            "title": spec.title,
            "start_sec": round(spec.start_sec, 3),
            "end_sec": round(spec.start_sec + spec.duration_sec, 3),
            "duration_sec": round(spec.duration_sec, 3),
            "start_frame": start_idx,
            "frame_count": frame_count,
            "midpoint_frame": start_idx + midpoint_local,
            "commands": list(spec.commands),
            "outputs": list(spec.outputs),
            "takeaway": spec.takeaway,
            "asset_paths": list(spec.asset_paths),
        })
        prev_final_frame = last_img
        return last_img

    if fmt_norm in {"webm", "mp4"}:
        assert ffmpeg_bin is not None
        with tempfile.TemporaryDirectory(prefix="grub_walkthrough_") as tmpdir:
            tmp_path = Path(tmpdir)
            mjpeg_path = tmp_path / "frames.mjpeg"
            with mjpeg_path.open("wb") as fh_mjpeg:
                for spec, start_idx, count in allocations:
                    emit_frames(fh_mjpeg, spec, start_idx, count)

            audio_path = narration_path
            if audio_path is None and include_voice:
                audio_path = _synthesize_voiceover_track(allocations, fps, ffmpeg_bin, tmp_path)

            cmd = [
                str(ffmpeg_bin),
                "-y",
                "-f", "image2pipe",
                "-vcodec", "mjpeg",
                "-r", str(fps),
                "-i", str(mjpeg_path),
            ]
            if audio_path is not None:
                cmd.extend(["-i", str(audio_path)])

            if fmt_norm == "mp4":
                cmd.extend([
                    "-c:v", "libx264",
                    "-preset", "medium",
                    "-crf", "18",
                    "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart",
                ])
                if audio_path is not None:
                    cmd.extend([
                        "-map", "0:v:0",
                        "-map", "1:a:0",
                        "-af", f"apad,atrim=duration={total_frames / fps:.3f}",
                        "-c:a", "aac",
                        "-b:a", "128k",
                        "-ar", "48000",
                        "-ac", "2",
                    ])
            else:
                cmd.extend([
                    "-c:v", "libvpx",
                    "-threads", "2",
                    "-b:v", "4M",
                    "-crf", "8",
                    "-deadline", "good",
                    "-cpu-used", "2",
                    "-pix_fmt", "yuv420p",
                ])
                if audio_path is not None:
                    cmd.extend([
                        "-map", "0:v:0",
                        "-map", "1:a:0",
                        "-af", f"apad,atrim=duration={total_frames / fps:.3f}",
                        "-c:a", "libopus",
                        "-b:a", "128k",
                        "-ar", "48000",
                        "-ac", "2",
                    ])
            cmd.append(str(output_path))
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if proc.returncode != 0:
                stderr_tail = (proc.stderr or "")[-1200:]
                raise RuntimeError(
                    f"ffmpeg exited with code {proc.returncode}: {stderr_tail}"
                )
    else:
        for spec, start_idx, count in allocations:
            emit_frames(None, spec, start_idx, count)

        frame_duration_ms = max(1, int(round(1000.0 / fps)))
        pillow_fmt = "PNG" if fmt_norm == "apng" else "WEBP"
        save_kwargs: dict = {
            "format": pillow_fmt,
            "save_all": True,
            "append_images": all_images[1:],
            "duration": frame_duration_ms,
            "loop": 0,
        }
        if pillow_fmt == "WEBP":
            save_kwargs["quality"] = 90
            save_kwargs["method"] = 4
        all_images[0].save(output_path, **save_kwargs)

    manifest = {
        "format": fmt_norm,
        "output_path": str(output_path),
        "width": VIDEO_SIZE[0],
        "height": VIDEO_SIZE[1],
        "fps": fps,
        "total_frames": total_frames,
        "duration_sec": round(sum(s.duration_sec for s in SCENE_SPECS), 3),
        "scenes": manifest_scenes,
    }
    if manifest_path is not None:
        mp = Path(manifest_path)
        mp.parent.mkdir(parents=True, exist_ok=True)
        mp.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    return manifest


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate Matrix-Morpheus-DualBoot instructional walkthrough video.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "matrix-morpheus-dualboot-walkthrough.webm",
        help="Output video path (default: matrix-morpheus-dualboot-walkthrough.webm)",
    )
    parser.add_argument(
        "--format",
        choices=("webm", "mp4", "apng", "webp"),
        default="webm",
        help="Output animation/video format (default: webm)",
    )
    parser.add_argument(
        "--no-voice",
        action="store_true",
        help="Disable voiceover narration track",
    )
    parser.add_argument(
        "--fps",
        type=int,
        default=DEFAULT_FPS,
        help=f"Frames per second (default: {DEFAULT_FPS})",
    )
    parser.add_argument(
        "--narration",
        type=Path,
        default=None,
        help="Optional narration WAV to mux into WebM output",
    )
    parser.add_argument(
        "--manifest-out",
        type=Path,
        default=None,
        help="Optional path to write JSON timeline manifest",
    )
    parser.add_argument(
        "--dump-keyframes-dir",
        type=Path,
        default=None,
        help="Optional directory to write midpoint PNG keyframes per scene",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    manifest = generate_walkthrough(
        output_path=args.output,
        fmt=args.format,
        fps=args.fps,
        manifest_path=args.manifest_out,
        keyframes_dir=args.dump_keyframes_dir,
        narration_path=args.narration,
        repo_root=ROOT,
        include_voice=not args.no_voice,
    )
    size_kb = Path(args.output).stat().st_size / 1024.0
    print(
        f"Generated {args.output} ({manifest['format']}, {manifest['width']}x{manifest['height']}, "
        f"{manifest['total_frames']} frames @ {manifest['fps']} fps = {manifest['duration_sec']}s, "
        f"{size_kb:.1f} KB)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
