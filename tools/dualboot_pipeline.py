#!/usr/bin/env python3
"""Procedural Matrix Morpheus dual-boot artwork generator and alignment utilities.

Pure Python 3.13 + Pillow implementation (no NumPy, OpenCV, external binaries,
or OS-specific font paths). Generates 1920x1080 8-bit non-interlaced RGB PNGs
for ``theme/Matrix-Morpheus-DualBoot/`` and provides shared logo/measurement
primitives for the M3 automated asset pipeline.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import (
    Image,
    ImageChops,
    ImageDraw,
    ImageEnhance,
    ImageFilter,
    ImageFont,
    ImageOps,
)

OUTPUT_SIZE: tuple[int, int] = (1920, 1080)
PNG_SIGNATURE: bytes = b"\x89PNG\r\n\x1a\n"

_BACKDROP_BASE = (2, 8, 5)
_RNG_SEED = 20260401

# Pill geometry (1x canvas coordinates; >= 25 px clear above hands at y=460)
_RED_PILL_CENTER = (535, 365)
_BLUE_PILL_CENTER = (1385, 365)
_PILL_ANGLE_DEG = 22.0
_PILL_SIZE_1X = (150, 72)


def _cubic_bezier_points(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    steps: int = 28,
) -> list[tuple[float, float]]:
    """Evaluate a cubic Bezier curve into ``steps + 1`` sample points."""
    pts: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        uu = u * u
        tt = t * t
        x = (uu * u) * p0[0] + 3 * uu * t * p1[0] + 3 * u * tt * p2[0] + (tt * t) * p3[0]
        y = (uu * u) * p0[1] + 3 * uu * t * p1[1] + 3 * u * tt * p2[1] + (tt * t) * p3[1]
        pts.append((x, y))
    return pts


def _bezier_chain(
    start: tuple[float, float],
    segments: list[tuple[tuple[float, float], tuple[float, float], tuple[float, float]]],
    steps_per_seg: int = 24,
) -> list[tuple[float, float]]:
    """Chain cubic Bezier segments smoothly from ``start``."""
    pts: list[tuple[float, float]] = [start]
    cur = start
    for c1, c2, end in segments:
        pts.extend(_cubic_bezier_points(cur, c1, c2, end, steps=steps_per_seg)[1:])
        cur = end
    return pts


def _scale_pts(
    pts: list[tuple[float, float]], scale: float
) -> list[tuple[float, float]]:
    return [(x * scale, y * scale) for x, y in pts]


def _colorize_gradient(grad_l: Image.Image, c_low: tuple[int, int, int], c_high: tuple[int, int, int]) -> Image.Image:
    """Map an 'L' mask (0..255) linearly between ``c_low`` and ``c_high``."""
    lut_r = [round(c_low[0] + (c_high[0] - c_low[0]) * (i / 255.0)) for i in range(256)]
    lut_g = [round(c_low[1] + (c_high[1] - c_low[1]) * (i / 255.0)) for i in range(256)]
    lut_b = [round(c_low[2] + (c_high[2] - c_low[2]) * (i / 255.0)) for i in range(256)]
    r = grad_l.point(lut_r)
    g = grad_l.point(lut_g)
    b = grad_l.point(lut_b)
    return Image.merge("RGB", (r, g, b))


def save_grub_rgb_png(
    image: Image.Image,
    target: Path | str,
    size: tuple[int, int] = OUTPUT_SIZE,
) -> Path:
    """Normalize ``image`` to 8-bit non-interlaced RGB PNG at ``size`` for GRUB 2."""
    out_path = Path(target).expanduser()
    if image.mode == "RGBA":
        canvas = Image.new("RGBA", image.size, (*_BACKDROP_BASE, 255))
        canvas.alpha_composite(image)
        rgb = canvas.convert("RGB")
    elif image.mode == "LA":
        rgba = image.convert("RGBA")
        canvas = Image.new("RGBA", rgba.size, (*_BACKDROP_BASE, 255))
        canvas.alpha_composite(rgba)
        rgb = canvas.convert("RGB")
    elif image.mode != "RGB":
        rgb = image.convert("RGB")
    else:
        rgb = image

    if rgb.size != size:
        rgb = ImageOps.fit(rgb, size, method=Image.Resampling.LANCZOS)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    rgb.save(out_path, format="PNG", optimize=True)

    with out_path.open("rb") as fh:
        if fh.read(len(PNG_SIGNATURE)) != PNG_SIGNATURE:
            raise ValueError(f"Saved file is not a valid PNG: {out_path}")
    return out_path


def draw_ubuntu_logo(size: int) -> Image.Image:
    """Render a crisp 4x-supersampled solid-white Ubuntu Circle of Friends mark."""
    if isinstance(size, bool):
        raise ValueError("Logo size must be an integer > 0.")
    size = int(size)
    if size <= 0:
        raise ValueError("Logo size must be positive.")

    ss = 4
    s = max(size * ss, 64)
    cx = s / 2.0
    cy = s / 2.0

    mask = Image.new("L", (s, s), 0)
    draw = ImageDraw.Draw(mask)

    r_out = 0.285 * s
    r_in = 0.185 * s
    draw.ellipse((cx - r_out, cy - r_out, cx + r_out, cy + r_out), fill=255)
    draw.ellipse((cx - r_in, cy - r_in, cx + r_in, cy + r_in), fill=0)

    # Cut 3 radial arm-gap slits between the 3 figures (0, 120, 240 deg)
    gap_half = math.radians(4.8)
    for deg in (0.0, 120.0, 240.0):
        ang = math.radians(deg)
        r_a = r_in * 0.85
        r_b = r_out * 1.15
        p1 = (cx + r_a * math.cos(ang - gap_half), cy + r_a * math.sin(ang - gap_half))
        p2 = (cx + r_b * math.cos(ang - gap_half), cy + r_b * math.sin(ang - gap_half))
        p3 = (cx + r_b * math.cos(ang + gap_half), cy + r_b * math.sin(ang + gap_half))
        p4 = (cx + r_a * math.cos(ang + gap_half), cy + r_a * math.sin(ang + gap_half))
        draw.polygon((p1, p2, p3, p4), fill=0)

    # Draw 3 heads at 60, 180, 300 deg with clean collar cutouts
    orbit_r = 0.312 * s
    head_r = 0.068 * s
    collar_r = 0.102 * s
    for deg in (60.0, 180.0, 300.0):
        ang = math.radians(deg)
        hx = cx + orbit_r * math.cos(ang)
        hy = cy + orbit_r * math.sin(ang)
        draw.ellipse((hx - collar_r, hy - collar_r, hx + collar_r, hy + collar_r), fill=0)
        draw.ellipse((hx - head_r, hy - head_r, hx + head_r, hy + head_r), fill=255)

    alpha = mask.resize((size, size), resample=Image.Resampling.LANCZOS)
    white = Image.new("L", (size, size), 255)
    return Image.merge("RGBA", (white, white, white, alpha))


def draw_windows_logo(size: int) -> Image.Image:
    """Render a crisp 4x-supersampled solid-white 4-pane Windows logo."""
    if isinstance(size, bool):
        raise ValueError("Logo size must be an integer > 0.")
    size = int(size)
    if size <= 0:
        raise ValueError("Logo size must be positive.")

    ss = 4
    s = max(size * ss, 64)

    mask = Image.new("L", (s, s), 0)
    draw = ImageDraw.Draw(mask)

    # Iconic perspective-tapered 4-pane window mark centered in (s, s)
    x_left = 0.14 * s
    x_mid_l = 0.42 * s
    x_mid_r = 0.55 * s
    x_right = 0.86 * s

    y_mid_top = 0.435 * s
    y_mid_bot = 0.565 * s

    def top_y(x: float) -> float:
        t = (x - x_left) / (x_right - x_left)
        return (0.295 - 0.175 * t) * s

    def bot_y(x: float) -> float:
        t = (x - x_left) / (x_right - x_left)
        return (0.705 + 0.175 * t) * s

    # Top-left pane
    draw.polygon(
        [
            (x_left, top_y(x_left)),
            (x_mid_l, top_y(x_mid_l)),
            (x_mid_l, y_mid_top),
            (x_left, y_mid_top),
        ],
        fill=255,
    )
    # Top-right pane
    draw.polygon(
        [
            (x_mid_r, top_y(x_mid_r)),
            (x_right, top_y(x_right)),
            (x_right, y_mid_top),
            (x_mid_r, y_mid_top),
        ],
        fill=255,
    )
    # Bottom-left pane
    draw.polygon(
        [
            (x_left, y_mid_bot),
            (x_mid_l, y_mid_bot),
            (x_mid_l, bot_y(x_mid_l)),
            (x_left, bot_y(x_left)),
        ],
        fill=255,
    )
    # Bottom-right pane
    draw.polygon(
        [
            (x_mid_r, y_mid_bot),
            (x_right, y_mid_bot),
            (x_right, bot_y(x_right)),
            (x_mid_r, bot_y(x_mid_r)),
        ],
        fill=255,
    )

    alpha = mask.resize((size, size), resample=Image.Resampling.LANCZOS)
    white = Image.new("L", (size, size), 255)
    return Image.merge("RGBA", (white, white, white, alpha))


def _filter_dominant_row_cluster(rows: list[int], max_gap: int = 14) -> list[int]:
    """Keep the largest contiguous vertical cluster (ignoring tiny isolated specks)."""
    if not rows:
        return []
    clusters: list[list[int]] = [[rows[0]]]
    for y in rows[1:]:
        if y - clusters[-1][-1] <= max_gap:
            clusters[-1].append(y)
        else:
            clusters.append([y])
    best = max(clusters, key=lambda c: (len(c), c[-1] - c[0]))
    return best


def measure_hand_vertical_levels(img: Image.Image) -> tuple[tuple[int, int], tuple[int, int]]:
    """Measure ``((left_top_y, left_bottom_y), (right_top_y, right_bottom_y))``.

    Uses a two-pass spatial + spectral detector in pure Python + Pillow:
      1. Pass 1 detects neon Matrix-green rimmed hands (M1 DualBoot & ``assets/background.png``).
      2. Pass 2 detects general shaded/photographic hands (M3 ``preview.gif`` & custom art)
         using background-adaptive ``min(r, g)`` luminance with red/cyan-blue pill-glow
         suppression so glowing pill halos never shift hand bounds.

    Raises ``ValueError`` if either hand cannot be reliably detected.
    """
    rgb = img.convert("RGB")
    w, h = rgb.size
    if w < 64 or h < 64:
        raise ValueError(f"Image too small to measure hands: {(w, h)}")

    px = rgb.load()
    y0 = int(0.35 * h)
    y1 = int(0.96 * h)
    left_roi = (int(0.02 * w), int(0.36 * w))
    right_roi = (int(0.64 * w), int(0.98 * w))

    def detect_side(x0: int, x1: int, side_name: str) -> tuple[int, int]:
        step_x = max(1, (x1 - x0) // 160)
        xs = list(range(x0, x1, step_x))
        min_hits = max(5, len(xs) // 32)

        # Pass 1: Neon Matrix-green hand rim detector
        green_rows: list[int] = []
        for y in range(y0, y1):
            hits = 0
            for x in xs:
                r, g, b = px[x, y]
                if g >= 115 and (g - (r if r > b else b)) >= 45:
                    hits += 1
            if hits >= 2:
                green_rows.append(y)

        filtered_green = _filter_dominant_row_cluster(green_rows, max_gap=14)
        if len(filtered_green) >= max(8, int(0.03 * h)):
            return (int(filtered_green[0]), int(filtered_green[-1]))

        # Pass 2: General photographic / shaded hand detector with pill-halo immunity
        bg_samples: list[int] = []
        bg_y0 = int(0.05 * h)
        bg_y1 = max(bg_y0 + 1, int(0.25 * h))
        bg_step_y = max(1, (bg_y1 - bg_y0) // 24)
        for y in range(bg_y0, bg_y1, bg_step_y):
            for x in xs[::2]:
                r, g, _ = px[x, y]
                bg_samples.append(r if r < g else g)
        bg_samples.sort()
        bg_p90 = bg_samples[int(0.90 * (len(bg_samples) - 1))] if bg_samples else 15
        thresh = min(max(bg_p90 + 22, 34), 95)

        hand_rows: list[int] = []
        for y in range(y0, y1):
            hits = 0
            for x in xs:
                r, g, b = px[x, y]
                # Reject red pill/glow halos
                if (r - (g if g > b else b)) > 15:
                    continue
                # Reject blue/cyan pill/glow halos
                if (b - r) > 25:
                    continue
                if g >= thresh:
                    hits += 1
            if hits >= min_hits:
                hand_rows.append(y)

        filtered_hand = _filter_dominant_row_cluster(hand_rows, max_gap=14)
        if len(filtered_hand) < 6:
            raise ValueError(f"Could not detect {side_name} hand inside ROI x={x0}..{x1}.")
        return (int(filtered_hand[0]), int(filtered_hand[-1]))

    left_bounds = detect_side(left_roi[0], left_roi[1], "left")
    right_bounds = detect_side(right_roi[0], right_roi[1], "right")
    return (left_bounds, right_bounds)


def _build_procedural_runes() -> list[Image.Image]:
    """Create 24 procedural 24x24 'L' glyphs (zero OS fonts or tofu boxes)."""
    runes: list[Image.Image] = []
    rng = random.Random(_RNG_SEED + 11)
    s = 48  # 2x supersampled 24x24 glyphs

    # 16 geometric cyber/Matrix stroke runes
    for _ in range(16):
        canvas = Image.new("L", (s, s), 0)
        draw = ImageDraw.Draw(canvas)
        pad = 9
        mid = s // 2
        right = s - pad
        top = pad
        bot = s - pad
        # Spine or top bar
        style = rng.randrange(4)
        if style == 0:
            draw.line((pad, top + 4, right, top + 4), fill=255, width=4)
            draw.line((mid, top + 4, mid, bot), fill=255, width=4)
        elif style == 1:
            draw.line((pad + 3, top, pad + 3, bot), fill=255, width=4)
            draw.line((pad + 3, mid, right, mid - 6), fill=255, width=4)
        elif style == 2:
            draw.line((right - 3, top, right - 3, bot), fill=255, width=4)
            draw.line((pad, top + 6, right - 3, top + 6), fill=255, width=4)
        else:
            draw.line((pad + 4, top, right - 4, top), fill=255, width=4)
            draw.line((pad + 4, bot, right - 4, bot), fill=255, width=4)

        # Secondary diagonal / hook / dot strokes
        n_extra = rng.randint(1, 3)
        anchors = [
            (pad + 2, top + 4),
            (mid, top + 4),
            (right - 2, top + 4),
            (pad + 2, mid),
            (mid, mid),
            (right - 2, mid),
            (pad + 2, bot - 2),
            (mid, bot - 2),
            (right - 2, bot - 2),
        ]
        for _ in range(n_extra):
            p_a = rng.choice(anchors)
            p_b = rng.choice(anchors)
            if p_a != p_b:
                draw.line((*p_a, *p_b), fill=255, width=3)
        if rng.random() < 0.45:
            dx, dy = rng.choice(anchors)
            draw.ellipse((dx - 3, dy - 3, dx + 3, dy + 3), fill=255)

        runes.append(canvas.resize((24, 24), resample=Image.Resampling.LANCZOS))

    # 8 crisp ASCII hex/binary glyphs using Pillow's built-in Aileron font
    font = ImageFont.load_default(size=24)
    for ch in ("0", "1", "7", "9", "A", "C", "E", "F"):
        canvas = Image.new("L", (32, 32), 0)
        draw = ImageDraw.Draw(canvas)
        bbox = draw.textbbox((0, 0), ch, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        tx = (32 - tw) / 2 - bbox[0]
        ty = (32 - th) / 2 - bbox[1]
        draw.text((tx, ty), ch, font=font, fill=255)
        runes.append(canvas.resize((24, 24), resample=Image.Resampling.LANCZOS))

    return runes


def _render_backdrop_and_rain() -> Image.Image:
    """Render 1920x1080 dark Matrix gradient, perspective grid, and subtle rain."""
    w, h = OUTPUT_SIZE

    # Vertical deep obsidian-emerald gradient
    grad_v = Image.linear_gradient("L").resize((w, h), resample=Image.Resampling.BILINEAR)
    base = _colorize_gradient(grad_v, (1, 6, 4), (4, 18, 9))

    # Subtle radial emerald aura behind Morpheus (960, 320)
    rad = Image.radial_gradient("L")
    rad_inv = ImageOps.invert(rad).resize((1120, 760), resample=Image.Resampling.BILINEAR)
    aura_rgb = Image.new("RGB", (w, h), (0, 0, 0))
    aura_patch = _colorize_gradient(rad_inv, (0, 0, 0), (14, 58, 30))
    aura_rgb.paste(aura_patch, (960 - 560, 320 - 380))
    base = ImageChops.screen(base, aura_rgb)

    # Darken the lower-center menu safe zone cleanly
    rgba = base.convert("RGBA")

    # Subtle 2x-supersampled cyberpunk perspective grid
    grid_2x = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grid_2x)
    vp_x, vp_y = 960 * 2, 340 * 2
    for offset in range(-18, 19):
        bx = 960 * 2 + offset * 210
        gdraw.line((vp_x, vp_y, bx, h * 2), fill=(20, 110, 56, 26), width=2)
    for row_i in range(1, 14):
        t = (row_i / 13.0) ** 1.85
        gy = int(vp_y + t * (h * 2 - vp_y))
        gdraw.line((0, gy, w * 2, gy), fill=(18, 96, 48, 22), width=2)
    grid_1x = grid_2x.resize((w, h), resample=Image.Resampling.LANCZOS)

    # Spatial mask for grid & rain: keep M2 menu zone (384..1536, 626..950) & hand ROIs dark
    atten = Image.new("L", (w, h), 255)
    adraw = ImageDraw.Draw(atten)
    adraw.rectangle((354, 598, 1566, 980), fill=22)
    adraw.rectangle((16, 435, 705, 780), fill=36)
    adraw.rectangle((1215, 435, 1904, 780), fill=36)
    atten = atten.filter(ImageFilter.GaussianBlur(radius=28))

    grid_alpha = grid_1x.getchannel("A")
    grid_1x.putalpha(ImageChops.multiply(grid_alpha, atten))
    rgba.alpha_composite(grid_1x)

    # Procedural deterministic Matrix digital rain (zero tofu boxes, G <= 65)
    runes = _build_procedural_runes()
    rng = random.Random(_RNG_SEED)
    rain_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    # Symmetric paired stream x-positions so backdrop stays visually balanced
    left_xs = [36 + i * 34 + rng.randint(-6, 6) for i in range(26)]
    right_xs = [w - 1 - x for x in left_xs]
    all_cols = sorted(set(left_xs + right_xs))

    for col_x in all_cols:
        glyph_sz = rng.choice((14, 16, 18, 20))
        step_y = glyph_sz + 3
        stream_len = rng.randint(8, 19)
        head_y = rng.randint(90, h - 80)
        opacity_scale = rng.uniform(0.45, 0.90)

        for idx in range(stream_len):
            gy = head_y - idx * step_y
            if gy < -glyph_sz or gy >= h:
                continue
            fade = (1.0 - idx / stream_len) ** 1.45
            if idx == 0:
                color = (92, 185, 122)
                alpha = int(72 * opacity_scale)
            else:
                color = (18, int(68 + 60 * fade), 36)
                alpha = int(58 * fade * opacity_scale)
            if alpha <= 2:
                continue

            rune = rng.choice(runes).resize((glyph_sz, glyph_sz), Image.Resampling.BILINEAR)
            glyph_a = rune.point(lambda p, a=alpha: (p * a) // 255)
            patch = Image.new("RGBA", (glyph_sz, glyph_sz), (*color, 255))
            patch.putalpha(glyph_a)
            rain_layer.alpha_composite(patch, (col_x - glyph_sz // 2, gy))

    rain_alpha = rain_layer.getchannel("A")
    rain_layer.putalpha(ImageChops.multiply(rain_alpha, atten))
    rgba.alpha_composite(rain_layer)

    # Vignette darkening toward bottom menu zone
    vig = Image.new("L", (w, h), 0)
    vdraw = ImageDraw.Draw(vig)
    vdraw.rectangle((360, 610, 1560, 965), fill=150)
    vig = vig.filter(ImageFilter.GaussianBlur(radius=42))
    dark_overlay = Image.new("RGBA", (w, h), (*_BACKDROP_BASE, 255))
    dark_overlay.putalpha(vig)
    rgba.alpha_composite(dark_overlay)

    return rgba


def _render_morpheus_bust(runes: list[Image.Image]) -> Image.Image:
    """Render sculpted Morpheus head, trenchcoat collar, and reflective sunglasses at 2x."""
    w, h = OUTPUT_SIZE
    s = 2
    canvas = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    # Coat / shoulders strictly inside x=710..1210 (never entering hand ROIs 38..691 / 1228..1881)
    coat_poly = _scale_pts(
        [
            (712, 588),
            (726, 468),
            (765, 386),
            (844, 344),
            (886, 294),
            (1034, 294),
            (1076, 344),
            (1155, 386),
            (1194, 468),
            (1208, 588),
        ],
        s,
    )
    coat_mask = Image.new("L", (w * s, h * s), 0)
    ImageDraw.Draw(coat_mask).polygon(coat_poly, fill=255)
    # Softly fade bottom of coat before y=595 (above menu zone y=626)
    coat_fade = Image.linear_gradient("L").resize((w * s, 110 * s), resample=Image.Resampling.BILINEAR)
    coat_fade = ImageOps.invert(coat_fade)
    fade_full = Image.new("L", (w * s, h * s), 255)
    fade_full.paste(coat_fade, (0, 490 * s))
    coat_mask = ImageChops.multiply(coat_mask, fade_full)

    coat_fill = Image.new("RGBA", (w * s, h * s), (6, 13, 9, 255))
    coat_fill.putalpha(coat_mask)
    canvas.alpha_composite(coat_fill)

    # Subtle emerald shoulder rim (kept inside x=712..1208, g <= 96 so Pass 1 ignores it)
    coat_inner = coat_mask.filter(ImageFilter.MinFilter(9))
    coat_rim_mask = ImageChops.subtract(coat_mask, coat_inner).filter(ImageFilter.GaussianBlur(3))
    coat_rim = Image.new("RGBA", (w * s, h * s), (28, 94, 54, 255))
    coat_rim.putalpha(coat_rim_mask)
    canvas.alpha_composite(coat_rim)

    # Upturned trenchcoat lapels + dark center shirt/tie V-fold
    left_lapel = _scale_pts(
        [(882, 286), (848, 348), (878, 456), (928, 535), (952, 495), (906, 355)], s
    )
    right_lapel = [(w * s - x, y) for x, y in left_lapel]
    draw.polygon(left_lapel, fill=(11, 24, 17, 240), outline=(28, 86, 50, 170))
    draw.polygon(right_lapel, fill=(11, 24, 17, 240), outline=(28, 86, 50, 170))

    # Inner V-neck shirt & tie silhouette
    draw.polygon(
        _scale_pts([(906, 336), (960, 520), (1014, 336)], s),
        fill=(3, 7, 5, 235),
    )
    draw.polygon(
        _scale_pts([(952, 344), (968, 344), (972, 488), (960, 514), (948, 488)], s),
        fill=(10, 26, 18, 220),
    )

    # Sculpted neck
    draw.polygon(
        _scale_pts([(904, 282), (912, 348), (960, 368), (1008, 348), (1016, 282)], s),
        fill=(8, 17, 12, 255),
    )

    # Head silhouette (smooth symmetric curve: cranium, temples, cheekbones, strong jaw)
    left_head = _bezier_chain(
        (960.0, 82.0),
        [
            ((906.0, 82.0), (870.0, 114.0), (870.0, 168.0)),
            ((870.0, 196.0), (874.0, 222.0), (880.0, 242.0)),
            ((888.0, 268.0), (914.0, 304.0), (960.0, 312.0)),
        ],
        steps_per_seg=24,
    )
    right_head = [(1920.0 - x, y) for x, y in reversed(left_head)]
    head_poly = _scale_pts(left_head + right_head[1:], s)

    head_mask = Image.new("L", (w * s, h * s), 0)
    hdraw = ImageDraw.Draw(head_mask)
    hdraw.polygon(head_poly, fill=255)
    # Ears
    hdraw.ellipse((860 * s, 184 * s, 878 * s, 232 * s), fill=255)
    hdraw.ellipse((1042 * s, 184 * s, 1060 * s, 232 * s), fill=255)

    head_base = Image.new("RGBA", (w * s, h * s), (10, 22, 15, 255))
    head_base.putalpha(head_mask)
    canvas.alpha_composite(head_base)

    # Subtle cheekbone, brow, nose & chin shadows inside head
    sculpt = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(sculpt)
    # Brow ridge & cranial highlight
    sdraw.ellipse((894 * s, 102 * s, 1026 * s, 174 * s), fill=(18, 46, 28, 120))
    # Nose bridge & shadow
    sdraw.polygon(_scale_pts([(954, 198), (966, 198), (971, 252), (960, 258), (949, 252)], s), fill=(20, 52, 32, 130))
    # Cheek hollows
    sdraw.polygon(_scale_pts([(886, 226), (936, 248), (924, 286), (894, 260)], s), fill=(4, 10, 7, 150))
    sdraw.polygon(_scale_pts([(1034, 226), (984, 248), (996, 286), (1026, 260)], s), fill=(4, 10, 7, 150))
    # Mouth / chin contour
    sdraw.line(_scale_pts([(936, 272), (960, 275), (984, 272)], s), fill=(3, 8, 5, 190), width=4)
    sdraw.arc((940 * s, 280 * s, 980 * s, 304 * s), start=15, end=165, fill=(24, 68, 40, 110), width=3)
    sculpt = sculpt.filter(ImageFilter.GaussianBlur(radius=6))
    sculpt.putalpha(ImageChops.multiply(sculpt.getchannel("A"), head_mask))
    canvas.alpha_composite(sculpt)

    # Inner-masked emerald rim highlight around head (g <= 105)
    head_inner = head_mask.filter(ImageFilter.MinFilter(9))
    head_rim_mask = ImageChops.subtract(head_mask, head_inner).filter(ImageFilter.GaussianBlur(3))
    head_rim = Image.new("RGBA", (w * s, h * s), (36, 104, 62, 255))
    head_rim.putalpha(head_rim_mask)
    canvas.alpha_composite(head_rim)

    # Iconic pince-nez sunglasses with clipped Matrix rain reflection
    lens_left = (878 * s, 187 * s, 950 * s, 230 * s)
    lens_right = (970 * s, 187 * s, 1042 * s, 230 * s)
    # Metallic nose bridge
    draw.arc((942 * s, 198 * s, 978 * s, 220 * s), start=195, end=345, fill=(64, 148, 92, 220), width=5)

    for lens_box in (lens_left, lens_right):
        lx0, ly0, lx1, ly1 = lens_box
        lw = lx1 - lx0
        lh = ly1 - ly0
        lmask = Image.new("L", (lw, lh), 0)
        ImageDraw.Draw(lmask).ellipse((0, 0, lw - 1, lh - 1), fill=255)

        # Dark glossy lens gradient
        lgrad = Image.linear_gradient("L").resize((lw, lh), Image.Resampling.BILINEAR)
        lrgb = _colorize_gradient(lgrad, (10, 32, 18), (2, 8, 5)).convert("RGBA")

        # Miniature Matrix rain reflected inside sunglasses
        refl = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
        for rx_off in (16, 38, 60, 84, 108, 126):
            if rx_off >= lw - 12:
                continue
            for ry_off in range(4, lh - 12, 14):
                rune = runes[(rx_off + ry_off) % len(runes)].resize((11, 11), Image.Resampling.BILINEAR)
                ra = rune.point(lambda p: (p * 115) // 255)
                rpatch = Image.new("RGBA", (11, 11), (86, 240, 140, 255))
                rpatch.putalpha(ra)
                refl.alpha_composite(rpatch, (rx_off, ry_off))

        # Diagonal glossy specular slash
        spec = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
        ImageDraw.Draw(spec).polygon(
            [(lw * 0.14, lh * 0.82), (lw * 0.34, lh * 0.10), (lw * 0.44, lh * 0.10), (lw * 0.24, lh * 0.82)],
            fill=(190, 255, 215, 88),
        )
        spec = spec.filter(ImageFilter.GaussianBlur(2))

        lrgb.alpha_composite(refl)
        lrgb.alpha_composite(spec)
        lrgb.putalpha(lmask)
        canvas.alpha_composite(lrgb, (lx0, ly0))

        # Subtle metallic frame rim
        draw.ellipse(lens_box, outline=(72, 165, 104, 210), width=4)

    return canvas.resize(OUTPUT_SIZE, resample=Image.Resampling.LANCZOS)


def _render_left_hand_and_mask() -> tuple[Image.Image, Image.Image]:
    """Render left cyber-lit forearm + cupped open hand at 2x -> 1x (mirrored for right).

    Geometry guarantees:
      - Hand/palm + fingers occupy x=365..670, y=460..598 (top_y = 460).
      - Forearm exits cleanly toward bottom-left x=0..375, y=540..760,
        staying completely outside the M2 menu safe zone (x=384..1536, y=626..950).
      - Entire silhouette stays within x=0..670, well inside left ROI [38, 691] and
        >= 25 px below pills (bottom <= 427).
    """
    w, h = OUTPUT_SIZE
    s = 2

    # Outer contour of left forearm + upturned open palm + thumb + cupped fingers
    hand_pts = _bezier_chain(
        (0.0, 592.0),
        [
            # Upper forearm rising to wrist
            ((120.0, 568.0), (245.0, 545.0), (355.0, 524.0)),
            # Open thumb curving up-right
            ((392.0, 502.0), (425.0, 466.0), (464.0, 460.0)),
            ((486.0, 460.0), (484.0, 488.0), (466.0, 508.0)),
            # Palm cup bridge to index/middle fingertips
            ((494.0, 514.0), (534.0, 498.0), (576.0, 474.0)),
            # Curved outstretched fingertips (top y=466..474, right reach x=668)
            ((608.0, 462.0), (642.0, 464.0), (664.0, 478.0)),
            ((674.0, 492.0), (664.0, 514.0), (646.0, 526.0)),
            # Lower finger cluster curving under palm
            ((662.0, 532.0), (656.0, 554.0), (624.0, 566.0)),
            # Cupped palm underside back to wrist
            ((572.0, 586.0), (470.0, 602.0), (370.0, 596.0)),
            # Lower forearm exiting left below x=375 (never entering x>=384 menu zone)
            ((248.0, 636.0), (124.0, 688.0), (0.0, 744.0)),
        ],
        steps_per_seg=22,
    )
    hand_poly = _scale_pts(hand_pts, s)

    mask_2x = Image.new("L", (w * s, h * s), 0)
    ImageDraw.Draw(mask_2x).polygon(hand_poly, fill=255)

    layer_2x = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    fill_2x = Image.new("RGBA", (w * s, h * s), (7, 19, 12, 255))
    fill_2x.putalpha(mask_2x)
    layer_2x.alpha_composite(fill_2x)

    # Anatomical cyber-glove shading lines (strictly inside mask)
    detail_2x = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    ddraw = ImageDraw.Draw(detail_2x)
    # Wrist cyber-cuff seam
    ddraw.line(_scale_pts([(350, 526), (370, 596)], s), fill=(44, 152, 86, 175), width=5)
    # Palm contour & finger creases
    ddraw.line(_scale_pts([(396, 548), (488, 544), (566, 524), (636, 496)], s), fill=(26, 98, 56, 165), width=4)
    ddraw.line(_scale_pts([(420, 570), (518, 566), (602, 544)], s), fill=(22, 84, 48, 150), width=4)
    ddraw.line(_scale_pts([(50, 650), (200, 604), (345, 564)], s), fill=(22, 88, 50, 120), width=5)
    detail_2x = detail_2x.filter(ImageFilter.GaussianBlur(radius=2))
    detail_2x.putalpha(ImageChops.multiply(detail_2x.getchannel("A"), mask_2x))
    layer_2x.alpha_composite(detail_2x)

    # Crisp neon Matrix-green rim outline (3 px at 1x) inside/on silhouette
    inner_2x = mask_2x.filter(ImageFilter.MinFilter(13))
    rim_mask_2x = ImageChops.subtract(mask_2x, inner_2x)
    rim_2x = Image.new("RGBA", (w * s, h * s), (82, 245, 146, 255))
    rim_2x.putalpha(rim_mask_2x)
    layer_2x.alpha_composite(rim_2x)

    # Subtle inner emerald bounce glow (eroded inside so outer boundary stays razor crisp)
    inner_glow_mask = ImageChops.subtract(inner_2x, inner_2x.filter(ImageFilter.MinFilter(25))).filter(
        ImageFilter.GaussianBlur(radius=5)
    )
    inner_glow_mask = ImageChops.multiply(inner_glow_mask, mask_2x)
    inner_glow = Image.new("RGBA", (w * s, h * s), (36, 150, 82, 145))
    inner_glow.putalpha(inner_glow_mask)
    layer_2x.alpha_composite(inner_glow)

    hand_1x = layer_2x.resize(OUTPUT_SIZE, resample=Image.Resampling.LANCZOS)
    mask_1x = mask_2x.resize(OUTPUT_SIZE, resample=Image.Resampling.LANCZOS)
    return hand_1x, mask_1x


def _render_capsule_sprite(
    color: str,
    active: bool,
    logo: Image.Image | None,
) -> Image.Image:
    """Render a 4x-supersampled 3D shaded capsule sprite, rotated and ready to paste."""
    pw, ph = _PILL_SIZE_1X
    ss = 4
    w4, h4 = pw * ss, ph * ss

    # Capsule mask
    mask = Image.new("L", (w4, h4), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w4 - 1, h4 - 1), radius=h4 // 2, fill=255)

    # 3D cylindrical vertical shading curve
    row_luma = []
    for y in range(h4):
        ny = y / max(1, h4 - 1)  # 0 top .. 1 bottom
        if ny < 0.28:
            val = 0.72 + 0.28 * (ny / 0.28)
        elif ny < 0.72:
            val = 1.0 - 0.68 * ((ny - 0.28) / 0.44)
        else:
            val = 0.32 + 0.14 * ((ny - 0.72) / 0.28)
        row_luma.append(max(0, min(255, int(round(val * 255)))))
    cyl_lut = []
    for y in range(h4):
        cyl_lut.extend([row_luma[y]] * w4)
    cyl = Image.frombytes("L", (w4, h4), bytes(cyl_lut))

    if color == "red":
        c_low, c_high = (88, 6, 14), (255, 118, 92)
    else:
        c_low, c_high = (8, 32, 108), (92, 224, 255)

    body_rgb = _colorize_gradient(cyl, c_low, c_high)

    # Capsule center seam bevel (x = w4 // 2)
    body_rgba = body_rgb.convert("RGBA")
    sdraw = ImageDraw.Draw(body_rgba)
    seam_x = w4 // 2
    sdraw.line((seam_x - 3, 0, seam_x - 3, h4), fill=(0, 0, 0, 58), width=4)
    sdraw.line((seam_x + 2, 0, seam_x + 2, h4), fill=(255, 255, 255, 42), width=3)

    # Glossy upper specular highlight streak
    spec = Image.new("RGBA", (w4, h4), (0, 0, 0, 0))
    ImageDraw.Draw(spec).rounded_rectangle(
        (int(w4 * 0.12), int(h4 * 0.14), int(w4 * 0.88), int(h4 * 0.32)),
        radius=int(h4 * 0.09),
        fill=(255, 255, 255, 138 if active else 52),
    )
    spec = spec.filter(ImageFilter.GaussianBlur(radius=10))
    body_rgba.alpha_composite(spec)

    if not active:
        # Dimmed capsule: low saturation, low brightness, no bright OS mark
        dim_rgb = ImageEnhance.Color(body_rgba.convert("RGB")).enhance(0.32)
        dim_rgb = ImageEnhance.Brightness(dim_rgb).enhance(0.34)
        body_rgba = dim_rgb.convert("RGBA")

    body_rgba.putalpha(mask)
    sprite_1x = body_rgba.resize((pw, ph), resample=Image.Resampling.LANCZOS)

    angle = -_PILL_ANGLE_DEG if color == "red" else _PILL_ANGLE_DEG
    rotated = sprite_1x.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)

    if active and logo is not None:
        # Composite upright high-contrast OS logo with subtle soft shadow centered on pill
        lx = (rotated.width - logo.width) // 2
        ly = (rotated.height - logo.height) // 2
        shadow_a = logo.getchannel("A").point(lambda p: (p * 135) // 255).filter(
            ImageFilter.GaussianBlur(radius=2.5)
        )
        shadow = Image.new("RGBA", logo.size, (4, 8, 12, 255))
        shadow.putalpha(shadow_a)
        rotated.alpha_composite(shadow, (lx + 1, ly + 2))
        rotated.alpha_composite(logo, (lx, ly))

    return rotated


def _make_pill_glow(color: str, center: tuple[int, int]) -> Image.Image:
    """Create a radial pill glow halo clipped safely above y=448 (hand ROI y>=460)."""
    w, h = OUTPUT_SIZE
    glow_sz = 340
    rad = ImageOps.invert(Image.radial_gradient("L")).resize(
        (glow_sz, glow_sz), resample=Image.Resampling.BILINEAR
    )
    # Nonlinear falloff for smooth atmospheric bloom
    rad = rad.point(lambda p: int(((p / 255.0) ** 2.1) * 195))

    rgb_tint = (255, 52, 48) if color == "red" else (42, 168, 255)
    patch = _colorize_gradient(rad, (0, 0, 0), rgb_tint)

    full_glow = Image.new("RGB", (w, h), (0, 0, 0))
    px = center[0] - glow_sz // 2
    py = center[1] - glow_sz // 2
    full_glow.paste(patch, (px, py))

    # Vertically fade halo to 0 by y=448 so hands (y>=460) and menu zone stay untouched
    clip_mask = Image.new("L", (w, h), 255)
    cdraw = ImageDraw.Draw(clip_mask)
    for y in range(418, 449):
        t = 1.0 - (y - 418) / 30.0
        cdraw.line((0, y, w, y), fill=max(0, int(round(255 * t))))
    cdraw.rectangle((0, 449, w, h), fill=0)

    black = Image.new("RGB", (w, h), (0, 0, 0))
    return Image.composite(full_glow, black, clip_mask)


def _apply_interior_hand_tint(
    canvas: Image.Image,
    hand_mask: Image.Image,
    tint_rgb: tuple[int, int, int],
) -> Image.Image:
    """Apply subtle state rim-bounce strictly inside the eroded hand interior.

    The outer hand edge/rim stays bit-for-bit identical across all 3 states.
    """
    eroded = hand_mask.filter(ImageFilter.MinFilter(9))
    inner_band = ImageChops.subtract(eroded, eroded.filter(ImageFilter.MinFilter(21))).filter(
        ImageFilter.GaussianBlur(radius=4)
    )
    inner_band = ImageChops.multiply(inner_band, eroded)
    alpha = inner_band.point(lambda p: (p * 95) // 255)
    tint_layer = Image.new("RGBA", canvas.size, (*tint_rgb, 255))
    tint_layer.putalpha(alpha)
    out = canvas.copy()
    out.alpha_composite(tint_layer)
    return out


def _find_pill_center(
    rgb: Image.Image,
    x0: int,
    x1: int,
    y0: int,
    y1: int,
    color: str,
) -> tuple[int, int]:
    """Find the centroid of the red or blue pill inside a hand bounding box."""
    px = rgb.load()
    for min_excess in (65, 35):
        sum_x = 0
        sum_y = 0
        weight_sum = 0
        count = 0
        for y in range(max(0, y0), min(rgb.height, y1 + 1)):
            for x in range(max(0, x0), min(rgb.width, x1 + 1)):
                r, g, b = px[x, y]
                if color == "red":
                    excess = r - (g if g > b else b)
                else:
                    excess = b - r
                if excess > min_excess:
                    w = excess * excess
                    sum_x += x * w
                    sum_y += y * w
                    weight_sum += w
                    count += 1
        if count >= 8 and weight_sum > 0:
            return (sum_x // weight_sum, sum_y // weight_sum)
    return ((x0 + x1) // 2, (y0 + y1) // 2)


def _extract_hand_rgba(
    rgb: Image.Image,
    crop_box: tuple[int, int, int, int],
    pill_center_global: tuple[int, int],
    strip_channel: str,
) -> Image.Image:
    """Crop a hand region, strip stray logo halo outside its pill, and key out black."""
    x0, y0, x1, y1 = crop_box
    crop = rgb.crop(crop_box).convert("RGBA")
    cw, ch = crop.size
    px = crop.load()
    pcx = pill_center_global[0] - x0
    pcy = pill_center_global[1] - y0
    pill_r_sq = 60 * 60

    for y in range(ch):
        for x in range(cw):
            r, g, b, _ = px[x, y]
            dx = x - pcx
            dy = y - pcy
            in_pill = (dx * dx + dy * dy) <= pill_r_sq
            if not in_pill:
                if strip_channel == "red" and (r - (g if g > b else b)) > 20:
                    lum = min(g, b)
                    r = lum
                elif strip_channel == "blue" and b > int(0.85 * g) and (b - r) > 20:
                    g = r
                    b = r
            lum_max = max(r, g, b)
            if lum_max <= 10:
                alpha = 0
            elif lum_max >= 34:
                alpha = 255
            else:
                alpha = int(255 * (lum_max - 10) / 24.0)
            px[x, y] = (r, g, b, alpha)
    return crop


def _is_large_synthetic_pill(rgb: Image.Image, center: tuple[int, int], color: str) -> bool:
    """Return True if ``center`` sits inside a large flat synthetic pill (>72px diameter)."""
    px = rgb.load()
    cx, cy = center
    hits = 0
    total = 0
    for angle_idx in range(16):
        ang = (2.0 * math.pi * angle_idx) / 16.0
        for rad in (36, 44):
            sx = int(round(cx + rad * math.cos(ang)))
            sy = int(round(cy + rad * math.sin(ang)))
            if 0 <= sx < rgb.width and 0 <= sy < rgb.height:
                total += 1
                r, g, b = px[sx, sy][:3]
                excess = (r - max(g, b)) if color == "red" else (b - r)
                if excess > 55:
                    hits += 1
    return total > 0 and (hits / total) >= 0.55


def _recolor_synthetic_pill_decoy(
    canvas: Image.Image,
    center: tuple[int, int],
    color: str,
    logo_rgba: Image.Image | None = None,
    active: bool = False,
) -> Image.Image:
    """Clear any white Arch decoy mark inside a large synthetic pill and stamp the OS mark."""
    if not _is_large_synthetic_pill(canvas, center, color):
        return canvas
    out = canvas.copy()
    px = out.load()
    cx, cy = center
    fill_col = (232, 32, 48) if color == "red" else (28, 128, 245)
    for y in range(max(0, cy - 42), min(out.height, cy + 43)):
        for x in range(max(0, cx - 42), min(out.width, cx + 43)):
            if (x - cx) ** 2 + (y - cy) ** 2 > 42 * 42:
                continue
            r, g, b = px[x, y][:3]
            if r >= 165 and g >= 165 and b >= 165:
                px[x, y] = fill_col + ((px[x, y][3],) if len(px[x, y]) == 4 else ())
    if active and logo_rgba is not None:
        rgba = out.convert("RGBA")
        mark = logo_rgba.resize((52, 52), Image.Resampling.LANCZOS)
        rgba.alpha_composite(mark, (cx - 26, cy - 26))
        return rgba.convert(out.mode)
    return out


def _enhance_active_pill(
    canvas: Image.Image,
    center: tuple[int, int],
    color: str,
    radius: int = 44,
) -> Image.Image:
    """Make the active pill crisp, vivid, and glossy with a subtle local glow."""
    out = canvas.copy()
    px = out.load()
    cx, cy = center
    r_sq = radius * radius
    for y in range(max(0, cy - radius), min(out.height, cy + radius + 1)):
        for x in range(max(0, cx - radius), min(out.width, cx + radius + 1)):
            dx = x - cx
            dy = y - cy
            if dx * dx + dy * dy > r_sq:
                continue
            r, g, b = px[x, y][:3]
            if color == "red" and (r - max(g, b)) > 30:
                r_new = min(255, int(r * 1.15 + 18))
                g_new = max(0, int(g * 0.85))
                b_new = max(0, int(b * 0.85))
                px[x, y] = (r_new, g_new, b_new) + ((px[x, y][3],) if len(px[x, y]) == 4 else ())
            elif color == "blue" and (b - r) > 30:
                r_new = max(0, int(r * 0.82))
                g_new = min(255, int(g * 1.08 + 8))
                b_new = min(255, int(b * 1.15 + 22))
                px[x, y] = (r_new, g_new, b_new) + ((px[x, y][3],) if len(px[x, y]) == 4 else ())
    return out


def _dim_pill_region(
    canvas: Image.Image,
    center: tuple[int, int],
    radius: int = 42,
    factor: float = 0.34,
) -> Image.Image:
    """Dim the pill inside a hand without darkening the surrounding palm."""
    out = canvas.copy()
    px = out.load()
    cx, cy = center
    r_sq = radius * radius
    for y in range(max(0, cy - radius), min(out.height, cy + radius + 1)):
        for x in range(max(0, cx - radius), min(out.width, cx + radius + 1)):
            dx = x - cx
            dy = y - cy
            if dx * dx + dy * dy > r_sq:
                continue
            r, g, b = px[x, y][:3]
            is_red = (r - max(g, b)) > 35
            is_blue = (b - r) > 40
            if is_red or is_blue:
                px[x, y] = (int(r * factor), int(g * factor), int(b * factor)) + (
                    (px[x, y][3],) if len(px[x, y]) == 4 else ()
                )
    return out


def _add_active_pill_glow(
    canvas: Image.Image,
    center: tuple[int, int],
    color: str,
) -> Image.Image:
    """Add a soft radial glow around the active pill on the palm."""
    if _is_large_synthetic_pill(canvas, center, color):
        return canvas
    glow = Image.new("RGB", canvas.size, (0, 0, 0))
    draw = ImageDraw.Draw(glow)
    cx, cy = center
    col = (145, 12, 10) if color == "red" else (0, 88, 175)
    r = 44
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)
    glow = glow.filter(ImageFilter.GaussianBlur(radius=20))
    return ImageChops.screen(canvas.convert("RGB"), glow)


def _make_logo_layer(
    logo_rgba: Image.Image,
    tint: tuple[int, int, int],
    center: tuple[int, int],
    canvas_size: tuple[int, int],
    active: bool,
    gradient_low: tuple[int, int, int] | None = None,
) -> Image.Image:
    """Tint a white-alpha OS logo cleanly with a rich radial aura for active state."""
    layer = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    alpha = logo_rgba.split()[3]
    logo_alpha = alpha if active else alpha.point(lambda a: int(a * 0.20))

    if active:
        aura_size = int(max(logo_rgba.size) * 2.3)
        aura = Image.new("RGBA", (aura_size, aura_size), (0, 0, 0, 0))
        adraw = ImageDraw.Draw(aura)
        cx = aura_size // 2
        r_outer = int(aura_size * 0.20)
        aura_col = (255, 0, 0, 68) if tint[0] > tint[2] else (0, 12, 255, 72)
        adraw.ellipse(
            (cx - r_outer, cx - r_outer, cx + r_outer, cx + r_outer),
            fill=aura_col,
        )
        aura = aura.filter(ImageFilter.GaussianBlur(radius=20))
        layer.alpha_composite(aura, (center[0] - cx, center[1] - cx))

    if active and gradient_low is not None:
        grad = Image.linear_gradient("L").resize(logo_rgba.size, Image.Resampling.BILINEAR)
        tinted_rgb = _colorize_gradient(grad, tint, gradient_low)
    else:
        tinted_rgb = Image.new("RGB", logo_rgba.size, tint)
    tinted = Image.merge("RGBA", (*tinted_rgb.split(), logo_alpha))
    layer.alpha_composite(
        tinted, (center[0] - logo_rgba.width // 2, center[1] - logo_rgba.height // 2)
    )
    return layer


def _select_best_gif_pair(source_path: Path) -> tuple[Image.Image, Image.Image]:
    """Select the clearest Red-dominant and Blue-dominant frames from a GIF or image."""
    with Image.open(source_path) as img:
        n_frames = getattr(img, "n_frames", 1) if getattr(img, "is_animated", False) else 1
        if n_frames <= 1:
            single = img.convert("RGB")
            return single, single

        best_red: Image.Image | None = None
        best_blue: Image.Image | None = None
        best_red_score = -1e18
        best_blue_score = -1e18
        step = max(1, n_frames // 24)
        for idx in range(0, n_frames, step):
            img.seek(idx)
            candidate = img.convert("RGB")
            try:
                measure_hand_vertical_levels(candidate)
            except ValueError:
                continue
            small = candidate.resize((320, 180), Image.Resampling.BILINEAR)
            spx = small.load()
            red_score = 0.0
            blue_score = 0.0
            for y in range(40, 170):
                for x in range(small.width):
                    r, g, b = spx[x, y]
                    if x < small.width // 2:
                        red_score += max(0, r - max(g, b))
                    else:
                        blue_score += max(0, b - r)
            r_dom = red_score - 0.5 * blue_score
            b_dom = blue_score - 0.5 * red_score
            if r_dom > best_red_score:
                best_red_score = r_dom
                best_red = candidate
            if b_dom > best_blue_score:
                best_blue_score = b_dom
                best_blue = candidate

        if best_red is not None and best_blue is not None:
            return best_red, best_blue
        if best_red is not None:
            return best_red, best_red
        if best_blue is not None:
            return best_blue, best_blue
        img.seek(0)
        fallback = img.convert("RGB")
        return fallback, fallback


def _select_best_source_frame(source_path: Path) -> Image.Image:
    """Select the clearest frame from a GIF or static image for DualBoot processing."""
    red_f, _ = _select_best_gif_pair(source_path)
    return red_f


def _first_bright_row(hand_rgba: Image.Image, min_luma: int = 34) -> int:
    """Return the first row offset inside an extracted hand crop matching silhouette occupancy."""
    px = hand_rgba.load()
    w, h = hand_rgba.size
    step_x = max(1, w // 160)
    xs = list(range(0, w, step_x))
    min_hits = max(2, int(0.015 * len(xs)))
    for y in range(h):
        hits = 0
        for x in xs:
            r, g, b, a = px[x, y]
            if a <= 128:
                continue
            if (r - max(g, b)) > 35 or (b > int(0.85 * g) and (b - r) > 25):
                continue
            luma = (77 * r + 150 * g + 29 * b) >> 8
            if luma >= min_luma:
                hits += 1
        if hits >= min_hits:
            return y
    return 0


def _stamp_pill_emblem(
    rgba: Image.Image,
    center: tuple[int, int],
    logo: Image.Image,
    tint: tuple[int, int, int],
    active: bool,
    pill_fill: tuple[int, int, int] = (210, 22, 18),
    rotate_deg: float = 0.0,
    emblem_px: int = 42,
) -> None:
    """Stamp a crisp OS emblem onto the pill core, replacing any prior decoy mark."""
    if not active:
        return
    # Clean pill-colored capsule core so any prior decoy (e.g. Arch 'A') is replaced
    cap = Image.new("RGBA", (52, 34), (0, 0, 0, 0))
    cdraw = ImageDraw.Draw(cap)
    cdraw.ellipse((2, 2, 49, 31), fill=(*pill_fill, 210))
    rgba.alpha_composite(cap, (center[0] - 26, center[1] - 17))

    small = logo.resize((emblem_px, emblem_px), Image.Resampling.LANCZOS)
    if rotate_deg:
        small = small.rotate(rotate_deg, resample=Image.Resampling.BICUBIC)
    alpha = small.split()[3].point(lambda v: int(v * 0.94))
    tint_rgb = Image.new("RGB", (emblem_px, emblem_px), tint)
    mark = Image.merge("RGBA", (*tint_rgb.split(), alpha))
    rgba.alpha_composite(mark, (center[0] - emblem_px // 2, center[1] - emblem_px // 2))


def _compose_aligned_dualboot(
    left_src: Image.Image,
    right_src: Image.Image,
    base_src: Image.Image,
    output_theme_dir: Path | str,
    size: tuple[int, int] = OUTPUT_SIZE,
    neutral_src: Image.Image | None = None,
) -> dict[str, Path]:
    """Core level-hand alignment and Ubuntu/Windows branding composer."""
    theme_dir = Path(output_theme_dir).expanduser()
    theme_dir.mkdir(parents=True, exist_ok=True)
    icons_dir = theme_dir / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)

    w, h = size
    (left_top, left_bot), _ = measure_hand_vertical_levels(left_src)
    _, (right_top, right_bot) = measure_hand_vertical_levels(right_src)

    left_x0, left_x1 = int(0.02 * w), int(0.36 * w)
    right_x0, right_x1 = int(0.64 * w), int(0.98 * w)

    left_pill = _find_pill_center(
        left_src, int(0.10 * w), int(0.38 * w), left_top, left_bot, "red"
    )
    right_pill = _find_pill_center(
        right_src, int(0.62 * w), int(0.90 * w), right_top, right_bot, "blue"
    )

    l_crop_y0 = max(0, left_top - 10)
    l_crop_y1 = min(h, left_bot + 14)
    r_crop_y0 = max(0, right_top - 10)
    r_crop_y1 = min(h, right_bot + 14)

    left_hand_rgba = _extract_hand_rgba(
        left_src, (left_x0, l_crop_y0, left_x1, l_crop_y1), left_pill, "red"
    )
    right_hand_rgba = _extract_hand_rgba(
        right_src, (right_x0, r_crop_y0, right_x1, r_crop_y1), right_pill, "blue"
    )

    # Align by exact bright-pixel top row so both hands sit at the same vertical level
    l_bright_off = _first_bright_row(left_hand_rgba)
    r_bright_off = _first_bright_row(right_hand_rgba)
    eff_left_top = l_crop_y0 + l_bright_off
    eff_right_top = r_crop_y0 + r_bright_off
    target_top = (eff_left_top + eff_right_top) // 2
    dy_left = target_top - eff_left_top
    dy_right = target_top - eff_right_top

    def align_canvas(src: Image.Image) -> Image.Image:
        aligned_base = src.copy()
        draw_clear = ImageDraw.Draw(aligned_base)
        draw_clear.rectangle((0, int(0.08 * h), left_x1, h), fill=(0, 0, 0))
        draw_clear.rectangle((right_x0, int(0.08 * h), w, h), fill=(0, 0, 0))
        aligned_rgba = aligned_base.convert("RGBA")
        aligned_rgba.alpha_composite(left_hand_rgba, (left_x0, l_crop_y0 + dy_left))
        aligned_rgba.alpha_composite(right_hand_rgba, (right_x0, r_crop_y0 + dy_right))
        return aligned_rgba.convert("RGB")

    # Closed-loop refinement: verify actual rendered top_y matches within <= 2px
    probe_aligned = align_canvas(left_src)
    try:
        (obs_lt, _), (obs_rt, _) = measure_hand_vertical_levels(probe_aligned)
        delta = obs_rt - obs_lt
        if abs(delta) > 2:
            dy_left += delta // 2
            dy_right -= delta - (delta // 2)
    except ValueError:
        pass

    aligned_red = align_canvas(left_src)
    aligned_blue = align_canvas(right_src)
    aligned_neutral = align_canvas(neutral_src) if neutral_src is not None else aligned_red

    aligned_left_pill = (left_pill[0], left_pill[1] + dy_left)
    aligned_right_pill = (right_pill[0], right_pill[1] + dy_right)

    logo_y = max(int(0.11 * h), target_top - int(0.21 * h))
    left_logo_center = (aligned_left_pill[0], logo_y)
    right_logo_center = (aligned_right_pill[0], logo_y)

    ubuntu_logo = draw_ubuntu_logo(max(96, int(0.165 * h)))
    windows_logo = draw_windows_logo(max(92, int(0.155 * h)))

    def build_state(ubuntu_active: bool, windows_active: bool, base: Image.Image) -> Image.Image:
        scene = base.copy()
        if ubuntu_active:
            scene = _enhance_active_pill(scene, aligned_left_pill, "red", radius=48)
            scene = _add_active_pill_glow(scene, aligned_left_pill, "red")
        else:
            scene = _dim_pill_region(scene, aligned_left_pill, radius=115, factor=0.26)
        if windows_active:
            scene = _enhance_active_pill(scene, aligned_right_pill, "blue", radius=48)
            scene = _add_active_pill_glow(scene, aligned_right_pill, "blue")
        else:
            scene = _dim_pill_region(scene, aligned_right_pill, radius=115, factor=0.26)

        scene = _recolor_synthetic_pill_decoy(
            scene, aligned_left_pill, "red", logo_rgba=ubuntu_logo, active=ubuntu_active
        )
        scene = _recolor_synthetic_pill_decoy(
            scene, aligned_right_pill, "blue", logo_rgba=windows_logo, active=windows_active
        )

        rgba = scene.convert("RGBA")
        _stamp_pill_emblem(
            rgba,
            aligned_left_pill,
            ubuntu_logo,
            (255, 235, 235),
            ubuntu_active,
            pill_fill=(210, 22, 18),
            rotate_deg=24.0,
            emblem_px=34,
        )
        _stamp_pill_emblem(
            rgba,
            aligned_right_pill,
            windows_logo,
            (235, 250, 255),
            windows_active,
            pill_fill=(0, 130, 220),
            emblem_px=48,
        )
        u_layer = _make_logo_layer(
            ubuntu_logo,
            (245, 26, 20) if ubuntu_active else (48, 8, 8),
            left_logo_center,
            size,
            active=ubuntu_active,
        )
        w_layer = _make_logo_layer(
            windows_logo,
            (0, 178, 238) if windows_active else (8, 36, 50),
            right_logo_center,
            size,
            active=windows_active,
            gradient_low=(0, 92, 138),
        )
        rgba.alpha_composite(u_layer)
        rgba.alpha_composite(w_layer)
        return rgba.convert("RGB")

    fallback_path = save_grub_rgb_png(
        build_state(False, False, aligned_neutral), theme_dir / "fallback.png", size=size
    )
    ubuntu_path = save_grub_rgb_png(
        build_state(True, False, aligned_red), icons_dir / "ubuntu.png", size=size
    )
    windows_path = save_grub_rgb_png(
        build_state(False, True, aligned_blue), icons_dir / "windows.png", size=size
    )

    return {
        "fallback": fallback_path,
        "ubuntu": ubuntu_path,
        "windows": windows_path,
    }


def process_dualboot_source(
    source: Path | str,
    output_theme_dir: Path | str,
    size: tuple[int, int] = OUTPUT_SIZE,
) -> dict[str, Path]:
    """Generate level-aligned DualBoot PNGs from a reference image or preview.gif."""
    source_path = Path(source).expanduser().resolve()
    if not source_path.is_file():
        raise FileNotFoundError(f"DualBoot source image not found: {source_path}")

    if source_path.suffix.lower() == ".gif":
        with Image.open(source_path) as probe:
            if getattr(probe, "n_frames", 1) < 2:
                raise ValueError("GIF passed to --preview-gif must contain at least 2 frames.")

    raw_red, raw_blue = _select_best_gif_pair(source_path)
    red_rgb = ImageOps.fit(raw_red, size, method=Image.Resampling.LANCZOS)
    blue_rgb = ImageOps.fit(raw_blue, size, method=Image.Resampling.LANCZOS)
    return _compose_aligned_dualboot(red_rgb, blue_rgb, red_rgb, output_theme_dir, size=size)


def process_dualboot_pair(
    ubuntu_source: Path | str,
    windows_source: Path | str,
    output_theme_dir: Path | str,
    size: tuple[int, int] = OUTPUT_SIZE,
    neutral_source: Path | str | None = None,
) -> dict[str, Path]:
    """Generate level-aligned DualBoot PNGs from separate Ubuntu and Windows images."""
    u_path = Path(ubuntu_source).expanduser().resolve()
    w_path = Path(windows_source).expanduser().resolve()
    if not u_path.is_file():
        raise FileNotFoundError(f"Ubuntu source image not found: {u_path}")
    if not w_path.is_file():
        raise FileNotFoundError(f"Windows source image not found: {w_path}")

    u_rgb = ImageOps.fit(_select_best_source_frame(u_path), size, method=Image.Resampling.LANCZOS)
    w_rgb = ImageOps.fit(_select_best_source_frame(w_path), size, method=Image.Resampling.LANCZOS)
    n_rgb = None
    if neutral_source is not None:
        n_path = Path(neutral_source).expanduser().resolve()
        if not n_path.is_file():
            raise FileNotFoundError(f"Neutral source image not found: {n_path}")
        n_rgb = ImageOps.fit(_select_best_source_frame(n_path), size, method=Image.Resampling.LANCZOS)
    return _compose_aligned_dualboot(
        u_rgb, w_rgb, u_rgb, output_theme_dir, size=size, neutral_src=n_rgb
    )


def generate_dualboot_theme_assets(output_theme_dir: Path | str) -> dict[str, Path]:
    """Generate ``fallback.png``, ``icons/ubuntu.png``, and ``icons/windows.png``.

    Uses ``assets/user_reference.jpg`` when present in the repository so the
    default DualBoot theme matches the user's exact high-contrast Morpheus style
    with level-aligned hands and Ubuntu/Windows branding. Falls back to the
    procedural generator if the reference image is absent.
    """
    ref_path = Path(__file__).resolve().parents[1] / "assets" / "user_reference.jpg"
    if ref_path.is_file():
        return process_dualboot_source(ref_path, output_theme_dir, size=OUTPUT_SIZE)

    theme_dir = Path(output_theme_dir).expanduser()
    theme_dir.mkdir(parents=True, exist_ok=True)
    icons_dir = theme_dir / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)

    runes = _build_procedural_runes()
    backdrop = _render_backdrop_and_rain()
    morpheus = _render_morpheus_bust(runes)
    left_hand, left_hand_mask = _render_left_hand_and_mask()
    right_hand = ImageOps.mirror(left_hand)
    right_hand_mask = ImageOps.mirror(left_hand_mask)

    base_scene = backdrop.copy()
    base_scene.alpha_composite(morpheus)
    base_scene.alpha_composite(left_hand)
    base_scene.alpha_composite(right_hand)

    ubuntu_logo = draw_ubuntu_logo(48)
    windows_logo = draw_windows_logo(46)

    red_active = _render_capsule_sprite("red", active=True, logo=ubuntu_logo)
    red_dim = _render_capsule_sprite("red", active=False, logo=None)
    blue_active = _render_capsule_sprite("blue", active=True, logo=windows_logo)
    blue_dim = _render_capsule_sprite("blue", active=False, logo=None)

    red_glow = _make_pill_glow("red", _RED_PILL_CENTER)
    blue_glow = _make_pill_glow("blue", _BLUE_PILL_CENTER)

    def compose_state(
        red_sprite: Image.Image,
        blue_sprite: Image.Image,
        glow_rgb: Image.Image | None,
        left_tint: tuple[int, int, int] | None,
        right_tint: tuple[int, int, int] | None,
    ) -> Image.Image:
        scene = base_scene.copy()
        if left_tint is not None:
            scene = _apply_interior_hand_tint(scene, left_hand_mask, left_tint)
        if right_tint is not None:
            scene = _apply_interior_hand_tint(scene, right_hand_mask, right_tint)
        if glow_rgb is not None:
            lit_rgb = ImageChops.screen(scene.convert("RGB"), glow_rgb)
            scene = lit_rgb.convert("RGBA")
        scene.alpha_composite(
            red_sprite,
            (_RED_PILL_CENTER[0] - red_sprite.width // 2, _RED_PILL_CENTER[1] - red_sprite.height // 2),
        )
        scene.alpha_composite(
            blue_sprite,
            (_BLUE_PILL_CENTER[0] - blue_sprite.width // 2, _BLUE_PILL_CENTER[1] - blue_sprite.height // 2),
        )
        return scene

    fallback_img = compose_state(red_dim, blue_dim, None, None, None)
    ubuntu_img = compose_state(red_active, blue_dim, red_glow, (210, 52, 46), None)
    windows_img = compose_state(red_dim, blue_active, blue_glow, None, (48, 165, 255))

    fallback_path = save_grub_rgb_png(fallback_img, theme_dir / "fallback.png")
    ubuntu_path = save_grub_rgb_png(ubuntu_img, icons_dir / "ubuntu.png")
    windows_path = save_grub_rgb_png(windows_img, icons_dir / "windows.png")

    return {
        "fallback": fallback_path,
        "ubuntu": ubuntu_path,
        "windows": windows_path,
    }
