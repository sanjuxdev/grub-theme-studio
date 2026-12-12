"""Pure-Python + Pillow 12.2.0 opaque-box synthetic fixture builders.

All fixtures are generated strictly inside a caller-supplied tmp_dir.
Never imports or inspects `tools/` internals.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
import shutil

from PIL import Image, ImageDraw


@dataclass(frozen=True)
class PreviewGifFixture:
    path: Path
    variant: str
    size: tuple[int, int]
    frame_count: int
    red_frame_index: int | None = None
    blue_frame_index: int | None = None
    neutral_frame_index: int | None = None
    red_preview_path: Path | None = None
    blue_preview_path: Path | None = None


@dataclass(frozen=True)
class CustomImagesFixture:
    ubuntu_path: Path
    windows_path: Path
    neutral_path: Path | None
    variant: str


@dataclass(frozen=True)
class GrubFixture:
    theme_dir: Path
    grub_default: Path
    original_grub_bytes: bytes


@dataclass(frozen=True)
class StaticFixtures:
    still_photo_jpg: Path
    rgba_icon_png: Path
    multi_frame_gif: Path
    tiny_32x32_png: Path
    corrupt_png: Path


def _draw_matrix_backdrop(w: int, h: int, seed: int = 1) -> Image.Image:
    """Draw dark Matrix canvas with subtle 72px grid and vertical rain streaks."""
    img = Image.new("RGB", (w, h), (2, 8, 5))
    draw = ImageDraw.Draw(img)
    grid_step = max(24, int(round(72 * w / 1920)))
    for x in range(0, w, grid_step):
        draw.line([(x, 0), (x, h)], fill=(6, 28, 15), width=1)
    for y in range(0, h, grid_step):
        draw.line([(0, y), (w, y)], fill=(6, 28, 15), width=1)
    # Sparse vertical rain streaks
    for k in range(18):
        rx = int(((k * 137 + seed * 43) % 97) / 100.0 * w)
        ry0 = int(((k * 71 + seed * 19) % 55) / 100.0 * h)
        ry1 = min(h - 1, ry0 + int(0.18 * h))
        draw.line([(rx, ry0), (rx, ry1)], fill=(12, 52, 26), width=2)
    return img


def _draw_hand_silhouette(
    draw: ImageDraw.ImageDraw,
    w: int,
    h: int,
    side: str,
    y_offset_1080: int,
) -> tuple[int, int]:
    """Draw multi-fingered open-palm + wrist silhouette in outer band, returning pill anchor (cx, cy)."""
    sx = w / 1920.0
    sy = h / 1080.0
    base_y = int((620 + y_offset_1080) * sy)

    fill_col = (18, 44, 30)
    edge_col = (72, 232, 136)

    if side == "left":
        # Wrist entering from left edge (x: 0..0.18W) + palm (0.18W..0.33W) + fingers
        wrist = [
            (0, base_y - int(48 * sy)),
            (int(360 * sx), base_y - int(64 * sy)),
            (int(620 * sx), base_y - int(44 * sy)),
            (int(650 * sx), base_y + int(76 * sy)),
            (int(340 * sx), base_y + int(98 * sy)),
            (0, base_y + int(84 * sy)),
        ]
        draw.polygon(wrist, fill=fill_col, outline=edge_col, width=max(2, int(3 * sx)))
        # Thumb + 4 curved fingers extending slightly inward
        fingers = [
            (int(480 * sx), base_y - int(112 * sy), int(620 * sx), base_y - int(66 * sy)),
            (int(580 * sx), base_y - int(74 * sy), int(710 * sx), base_y - int(36 * sy)),
            (int(610 * sx), base_y - int(22 * sy), int(725 * sx), base_y + int(12 * sy)),
            (int(590 * sx), base_y + int(24 * sy), int(700 * sx), base_y + int(56 * sy)),
        ]
        for fx0, fy0, fx1, fy1 in fingers:
            draw.rounded_rectangle(
                [fx0, fy0, fx1, fy1],
                radius=max(4, int(12 * sy)),
                fill=fill_col,
                outline=edge_col,
                width=max(2, int(2 * sx)),
            )
        return int(0.435 * w), base_y - int(130 * sy)
    else:
        wrist = [
            (w - 1, base_y - int(48 * sy)),
            (w - int(360 * sx), base_y - int(64 * sy)),
            (w - int(620 * sx), base_y - int(44 * sy)),
            (w - int(650 * sx), base_y + int(76 * sy)),
            (w - int(340 * sx), base_y + int(98 * sy)),
            (w - 1, base_y + int(84 * sy)),
        ]
        draw.polygon(wrist, fill=fill_col, outline=edge_col, width=max(2, int(3 * sx)))
        fingers = [
            (w - int(620 * sx), base_y - int(112 * sy), w - int(480 * sx), base_y - int(66 * sy)),
            (w - int(710 * sx), base_y - int(74 * sy), w - int(580 * sx), base_y - int(36 * sy)),
            (w - int(725 * sx), base_y - int(22 * sy), w - int(610 * sx), base_y + int(12 * sy)),
            (w - int(700 * sx), base_y + int(24 * sy), w - int(590 * sx), base_y + int(56 * sy)),
        ]
        for fx0, fy0, fx1, fy1 in fingers:
            draw.rounded_rectangle(
                [fx0, fy0, fx1, fy1],
                radius=max(4, int(12 * sy)),
                fill=fill_col,
                outline=edge_col,
                width=max(2, int(2 * sx)),
            )
        return int(0.565 * w), base_y - int(130 * sy)


def _draw_pill(
    img: Image.Image,
    cx: int,
    cy: int,
    color_kind: str,
    active: bool,
    logo_kind: str,
) -> None:
    """Draw tilted/vertical pill capsule with optional glow and logo ('arch'|'ubuntu'|'windows'|'none')."""
    w, h = img.size
    sx = w / 1920.0
    sy = h / 1080.0
    rx = max(14, int(44 * sx))
    ry = max(24, int(74 * sy))
    draw = ImageDraw.Draw(img)

    if active:
        glow_steps = 5
        for step in range(glow_steps, 0, -1):
            pad_x = int(step * 18 * sx)
            pad_y = int(step * 18 * sy)
            intensity = int(35 + (glow_steps - step) * 26)
            col = (intensity + 40, 12, 18) if color_kind == "red" else (16, 36, intensity + 55)
            draw.ellipse(
                [cx - rx - pad_x, cy - ry - pad_y, cx + rx + pad_x, cy + ry + pad_y],
                fill=col,
            )

    if color_kind == "red":
        body_col = (238, 34, 52) if active else (56, 16, 22)
        edge_col = (255, 130, 145) if active else (90, 28, 36)
    else:
        body_col = (34, 118, 250) if active else (16, 32, 58)
        edge_col = (140, 195, 255) if active else (30, 56, 95)

    draw.rounded_rectangle(
        [cx - rx, cy - ry, cx + rx, cy + ry],
        radius=rx,
        fill=body_col,
        outline=edge_col,
        width=max(2, int(3 * sx)),
    )

    if logo_kind == "arch":
        # White Arch triangle decoy
        tri = [
            (cx, cy - int(26 * sy)),
            (cx - int(22 * sx), cy + int(22 * sy)),
            (cx + int(22 * sx), cy + int(22 * sy)),
        ]
        draw.polygon(tri, fill=(245, 248, 250))
        inner = [
            (cx, cy + int(2 * sy)),
            (cx - int(8 * sx), cy + int(22 * sy)),
            (cx + int(8 * sx), cy + int(22 * sy)),
        ]
        draw.polygon(inner, fill=body_col)
    elif logo_kind == "ubuntu":
        # White Ubuntu Circle-of-Friends ring + 3 satellite dots
        r_out = max(8, int(24 * sx))
        r_in = max(4, int(13 * sx))
        draw.ellipse([cx - r_out, cy - r_out, cx + r_out, cy + r_out], fill=(248, 248, 250))
        draw.ellipse([cx - r_in, cy - r_in, cx + r_in, cy + r_in], fill=body_col)
        dot_r = max(2, int(6 * sx))
        for deg in (0, 120, 240):
            ang = math.radians(deg)
            dx = int(cx + r_out * math.cos(ang))
            dy = int(cy + r_out * math.sin(ang))
            draw.ellipse([dx - dot_r, dy - dot_r, dx + dot_r, dy + dot_r], fill=(255, 255, 255))
    elif logo_kind == "windows":
        # White Windows 4-pane grid
        ps = max(6, int(15 * sx))
        gap = max(2, int(5 * sx))
        for gx in (-1, 1):
            for gy in (-1, 1):
                px0 = cx + (gap // 2 if gx > 0 else -gap // 2 - ps)
                py0 = cy + (gap // 2 if gy > 0 else -gap // 2 - ps)
                draw.rectangle([px0, py0, px0 + ps, py0 + ps], fill=(248, 252, 255))


def render_synthetic_state_frame(
    size: tuple[int, int],
    left_dy: int,
    right_dy: int,
    state: str,  # "red" | "blue" | "neutral" | "dark"
    decoy_logo: bool = True,
    branded: bool = False,
    seed: int = 1,
) -> Image.Image:
    w, h = size
    img = _draw_matrix_backdrop(w, h, seed=seed)
    if state == "dark":
        return img
    draw = ImageDraw.Draw(img)
    l_cx, l_cy = _draw_hand_silhouette(draw, w, h, "left", left_dy)
    r_cx, r_cy = _draw_hand_silhouette(draw, w, h, "right", right_dy)

    red_active = state == "red"
    blue_active = state == "blue"

    if branded:
        l_logo = "ubuntu" if red_active else "none"
        r_logo = "windows" if blue_active else "none"
    elif decoy_logo:
        l_logo = "arch" if red_active else "none"
        r_logo = "arch" if blue_active else "none"
    else:
        l_logo = "none"
        r_logo = "none"

    _draw_pill(img, l_cx, l_cy, "red", red_active, l_logo)
    _draw_pill(img, r_cx, r_cy, "blue", blue_active, r_logo)
    return img


def build_synthetic_preview_gif(
    tmp_dir: Path,
    variant: str = "2frame_shifted",
    decoy_logo: bool = True,
    filename: str = "preview.gif",
) -> PreviewGifFixture:
    out_path = tmp_dir / filename
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if variant == "corrupt":
        out_path.write_bytes(b"GIF89a\x01\x00\xff\x00CORRUPT_PAYLOAD")
        return PreviewGifFixture(out_path, variant, (0, 0), 0)

    if variant == "single_frame":
        img = render_synthetic_state_frame((1920, 1080), 0, 0, "red", decoy_logo=decoy_logo)
        img.convert("P", palette=Image.Palette.ADAPTIVE).save(out_path, format="GIF")
        return PreviewGifFixture(out_path, variant, (1920, 1080), 1, red_frame_index=0)

    size = (1280, 1024) if variant == "non_16_9" else (1920, 1080)
    frames_spec: list[tuple[str, int, int]]
    if variant in ("2frame_shifted", "non_16_9", "unbranded_2frame"):
        frames_spec = [("red", -28, +20), ("blue", +12, -20)]
        if variant == "unbranded_2frame":
            decoy_logo = False
    elif variant == "2frame_shifted_60":
        frames_spec = [("red", -30, +30), ("blue", +30, -30)]
    elif variant == "2frame_aligned":
        frames_spec = [("red", 0, 0), ("blue", 0, 0)]
    elif variant == "3frame_reordered":
        frames_spec = [("neutral", 0, 0), ("blue", +24, -28), ("red", -24, +20)]
    elif variant == "4frame_with_intro":
        frames_spec = [("dark", 0, 0), ("red", -30, +10), ("neutral", 0, 0), ("blue", +10, -30)]
    else:
        raise ValueError(f"Unknown preview.gif variant: {variant}")

    rgb_frames: list[Image.Image] = []
    red_idx = blue_idx = neutral_idx = None
    red_prev = blue_prev = None

    for idx, (st, ldy, rdy) in enumerate(frames_spec):
        fr = render_synthetic_state_frame(
            size, ldy, rdy, st, decoy_logo=decoy_logo, branded=False, seed=idx + 1
        )
        rgb_frames.append(fr)
        if st == "red":
            red_idx = idx
            red_prev = tmp_dir / f"{out_path.stem}_src_red.png"
            fr.save(red_prev, format="PNG")
        elif st == "blue":
            blue_idx = idx
            blue_prev = tmp_dir / f"{out_path.stem}_src_blue.png"
            fr.save(blue_prev, format="PNG")
        elif st == "neutral":
            neutral_idx = idx

    pal_frames = [
        fr.convert("P", palette=Image.Palette.ADAPTIVE, colors=256) for fr in rgb_frames
    ]
    pal_frames[0].save(
        out_path,
        format="GIF",
        save_all=True,
        append_images=pal_frames[1:],
        duration=1000,
        loop=0,
        disposal=2,
    )
    return PreviewGifFixture(
        path=out_path,
        variant=variant,
        size=size,
        frame_count=len(pal_frames),
        red_frame_index=red_idx,
        blue_frame_index=blue_idx,
        neutral_frame_index=neutral_idx,
        red_preview_path=red_prev,
        blue_preview_path=blue_prev,
    )


def build_synthetic_custom_images(
    tmp_dir: Path, variant: str = "default"
) -> CustomImagesFixture:
    sub = tmp_dir / f"custom_{variant}"
    sub.mkdir(parents=True, exist_ok=True)

    if variant == "corrupt_ubuntu":
        u_path = sub / "ubuntu.png"
        w_path = sub / "windows.png"
        u_path.write_bytes(b"not a valid png image")
        render_synthetic_state_frame((1920, 1080), 0, 0, "blue", decoy_logo=True).save(w_path)
        return CustomImagesFixture(u_path, w_path, None, variant)

    if variant == "mixed_format":
        u_path = sub / "ubuntu.jpg"
        w_path = sub / "windows.png"
        render_synthetic_state_frame((2560, 1440), -25, +20, "red", decoy_logo=True).save(
            u_path, format="JPEG", quality=92
        )
        render_synthetic_state_frame((1200, 1200), +25, -20, "blue", decoy_logo=True).convert(
            "RGBA"
        ).save(w_path, format="PNG")
        return CustomImagesFixture(u_path, w_path, None, variant)

    if variant == "three_image_non16_9":
        u_path = sub / "ubuntu.png"
        w_path = sub / "windows.png"
        n_path = sub / "neutral.png"
        render_synthetic_state_frame((1600, 1200), -30, +20, "red", decoy_logo=True).save(u_path)
        render_synthetic_state_frame((1600, 1200), +30, -20, "blue", decoy_logo=True).save(w_path)
        render_synthetic_state_frame((1600, 1200), +5, -5, "neutral", decoy_logo=False).save(n_path)
        return CustomImagesFixture(u_path, w_path, n_path, variant)

    if variant == "grayscale":
        u_path = sub / "ubuntu.png"
        w_path = sub / "windows.png"
        render_synthetic_state_frame((1920, 1080), -15, +15, "red").convert("L").save(u_path)
        render_synthetic_state_frame((1920, 1080), +15, -15, "blue").convert("L").save(w_path)
        return CustomImagesFixture(u_path, w_path, None, variant)

    if variant == "rgba":
        u_path = sub / "ubuntu.png"
        w_path = sub / "windows.png"
        u_img = render_synthetic_state_frame((1920, 1080), -20, +16, "red").convert("RGBA")
        w_img = render_synthetic_state_frame((1920, 1080), +20, -16, "blue").convert("RGBA")
        u_img.save(u_path)
        w_img.save(w_path)
        return CustomImagesFixture(u_path, w_path, None, variant)

    # default or 2-image shifted (44px / 40px)
    size = (1600, 900) if variant == "1600x900" else (1920, 1080)
    u_path = sub / "ubuntu.png"
    w_path = sub / "windows.png"
    n_path = sub / "neutral.png" if variant == "3image" else None
    render_synthetic_state_frame(size, -22, +20, "red", decoy_logo=True).save(u_path)
    render_synthetic_state_frame(size, +22, -20, "blue", decoy_logo=True).save(w_path)
    if n_path is not None:
        render_synthetic_state_frame(size, +6, +10, "neutral", decoy_logo=False).save(n_path)
    return CustomImagesFixture(u_path, w_path, n_path, variant)


def build_valid_dualboot_theme_fixture(
    theme_dir: Path, hand_shift_ubuntu_px: int = 0
) -> Path:
    """Build a synthetic valid Matrix-Morpheus-DualBoot theme directory for oracle calibration."""
    theme_dir.mkdir(parents=True, exist_ok=True)
    icons_dir = theme_dir / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)

    render_synthetic_state_frame(
        (1920, 1080), 0, 0, "neutral", decoy_logo=False, branded=True
    ).save(theme_dir / "fallback.png", format="PNG")
    render_synthetic_state_frame(
        (1920, 1080),
        hand_shift_ubuntu_px,
        hand_shift_ubuntu_px,
        "red",
        decoy_logo=False,
        branded=True,
    ).save(icons_dir / "ubuntu.png", format="PNG")
    render_synthetic_state_frame(
        (1920, 1080), 0, 0, "blue", decoy_logo=False, branded=True
    ).save(icons_dir / "windows.png", format="PNG")

    theme_txt = """desktop-image: "fallback.png"
desktop-image-scale-method: "crop"
desktop-color: "#020804"
title-text: ""
terminal-font: "unicode"
terminal-left: "10%"
terminal-top: "10%"
terminal-width: "80%"
terminal-height: "80%"
terminal-border: "0"

+ boot_menu {
    left = 0%
    top = 0%
    width = 100%
    height = 100%
    item_font = "unicode"
    selected_item_font = "unicode"
    item_color = "#00000000"
    selected_item_color = "#00000000"
    icon_width = 1920
    icon_height = 1080
    item_height = 1080
    item_padding = 0
    item_icon_space = 0
    item_spacing = 0
    scrollbar = false
}

+ boot_menu {
    left = 20%
    top = 62%
    width = 60%
    height = 24%
    item_font = "unicode"
    selected_item_font = "unicode"
    item_color = "#c2d8c8"
    selected_item_color = "#72f79a"
    icon_width = 1
    icon_height = 1
    item_height = 36
    item_padding = 6
    item_icon_space = 8
    item_spacing = 4
    scrollbar = false
}

+ label {
    id = "__timeout__"
    top = 90%
    left = 0%
    width = 100%
    height = 28
    text = "Booting in %d seconds"
    font = "unicode"
    color = "#72f79a"
    align = "center"
}
"""
    (theme_dir / "theme.txt").write_text(theme_txt, encoding="utf-8", newline="\n")
    return theme_dir


def build_grub_fixture(
    tmp_dir: Path,
    existing_theme: str = "other",
    pre_populate_theme: str | None = None,
) -> GrubFixture:
    theme_dir = tmp_dir / "grub_themes"
    theme_dir.mkdir(parents=True, exist_ok=True)
    if pre_populate_theme:
        existing_dir = theme_dir / pre_populate_theme
        existing_dir.mkdir(parents=True, exist_ok=True)
        (existing_dir / "theme.txt").write_text("# old\n", encoding="utf-8")

    grub_default = tmp_dir / "grub_default"
    base_lines = [
        "GRUB_DEFAULT=0",
        "GRUB_TIMEOUT_STYLE=menu",
        "GRUB_TIMEOUT=10",
        'GRUB_DISTRIBUTOR="Ubuntu"',
        'GRUB_CMDLINE_LINUX_DEFAULT="quiet splash"',
        'GRUB_GFXMODE="1920x1080"',
    ]
    if existing_theme == "other":
        base_lines.append('GRUB_THEME="/boot/grub/themes/old-theme/theme.txt"')
    elif existing_theme == "commented":
        base_lines.append('#GRUB_THEME="/usr/share/grub/themes/starfield/theme.txt"')
    elif existing_theme == "duplicate":
        base_lines.append('GRUB_THEME="/boot/grub/themes/first/theme.txt"')
        base_lines.append('GRUB_THEME="/boot/grub/themes/second/theme.txt"')
    elif existing_theme == "absent":
        pass
    else:
        raise ValueError(f"Unknown existing_theme variant: {existing_theme}")

    content = ("\n".join(base_lines) + "\n").encode("utf-8")
    grub_default.write_bytes(content)
    return GrubFixture(theme_dir=theme_dir, grub_default=grub_default, original_grub_bytes=content)


def build_static_fixtures(tmp_dir: Path) -> StaticFixtures:
    sub = tmp_dir / "static_fixtures"
    sub.mkdir(parents=True, exist_ok=True)

    still_jpg = sub / "still_photo.jpg"
    Image.new("RGB", (2400, 1600), (14, 90, 42)).save(still_jpg, format="JPEG", quality=90)

    rgba_icon = sub / "rgba_icon.png"
    icon_img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    d = ImageDraw.Draw(icon_img)
    d.ellipse([24, 24, 232, 232], fill=(240, 60, 40, 255))
    icon_img.save(rgba_icon, format="PNG")

    multi_gif = sub / "multi_frame.gif"
    colors = [
        (200, 20, 20),
        (20, 200, 20),
        (20, 40, 220),
        (220, 200, 20),
        (180, 30, 200),
    ]
    frames = [Image.new("RGB", (320, 180), c).convert("P") for c in colors]
    frames[0].save(
        multi_gif,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=200,
        loop=0,
    )

    tiny = sub / "tiny_32x32.png"
    Image.new("RGB", (32, 32), (80, 160, 100)).save(tiny, format="PNG")

    corrupt = sub / "corrupt.png"
    corrupt.write_bytes(b"\x89PNG\r\n\x1a\nCORRUPT")

    return StaticFixtures(
        still_photo_jpg=still_jpg,
        rgba_icon_png=rgba_icon,
        multi_frame_gif=multi_gif,
        tiny_32x32_png=tiny,
        corrupt_png=corrupt,
    )


def make_temp_repo_copy(repo_root: Path, tmp_dir: Path) -> Path:
    dest = tmp_dir / "repo_copy"
    dest.mkdir(parents=True, exist_ok=True)

    for rel in ("theme", "tools", "assets"):
        src = repo_root / rel
        if src.is_dir():
            shutil.copytree(
                src,
                dest / rel,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )

    for rel in ("install.sh", "uninstall.sh", "Makefile", "README.md"):
        src = repo_root / rel
        if src.is_file():
            shutil.copy2(src, dest / rel)

    check_src = repo_root / "tests" / "check-theme.sh"
    if check_src.is_file():
        (dest / "tests").mkdir(parents=True, exist_ok=True)
        shutil.copy2(check_src, dest / "tests" / "check-theme.sh")

    return dest
