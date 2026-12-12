"""Shared opaque-box test helpers, oracles, GRUB 2 simulator, and runner types.

STRICT OPAQUE-BOX RULE:
This module MUST NEVER import `tools.dualboot_artwork`, `tools.build_assets`,
or any symbol from `tools/`. All tool invocations go through subprocess CLI.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import math
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
from typing import Callable

from PIL import Image


# Authoritative baseline for theme/Matrix-Morpheus-Static/theme.txt (DISPATCH R1)
STATIC_THEME_SHA256 = "d8b450cdf94ddf5a8cc96656ac8e5823e5dfbb5eb8f23fcdeed915d8d1cd5357"
STATIC_THEME_BYTES = 991
STATIC_THEME_CRLF_COUNT = 47

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

FORBIDDEN_COORD_FLAGS: tuple[str, ...] = (
    "--left-hand-y",
    "--right-hand-y",
    "--hand-y",
    "--hands-y",
    "--left-hand-offset",
    "--right-hand-offset",
    "--hand-offset",
    "--y-offset",
    "--align-y",
    "--red-pill-x",
    "--red-pill-y",
    "--red-pill-coords",
    "--red-pill-radius",
    "--blue-pill-x",
    "--blue-pill-y",
    "--blue-pill-coords",
    "--blue-pill-radius",
    "--pill-coords",
    "--pill-x",
    "--pill-y",
    "--coords",
    "--manual-coords",
    "--ubuntu-coords",
    "--windows-coords",
    "--logo-coords",
    "--left-pill",
    "--right-pill",
    "--ubuntu-frame",
    "--windows-frame",
    "--neutral-frame",
    "--crop-box",
    "--bbox",
)

FORBIDDEN_HELP_REGEX = re.compile(
    r"--[a-z-]*(hand-y|hands-y|hand-offset|y-offset|align-y|"
    r"pill-[xy]|pill-coords|pill-radius|manual-coords|ubuntu-coords|"
    r"windows-coords|logo-coords|ubuntu-frame|windows-frame|"
    r"neutral-frame|crop-box|bbox)\b"
)

SVG_COLORS: dict[str, tuple[int, int, int]] = {
    "black": (0, 0, 0),
    "silver": (192, 192, 192),
    "gray": (128, 128, 128),
    "grey": (128, 128, 128),
    "white": (255, 255, 255),
    "maroon": (128, 0, 0),
    "red": (255, 0, 0),
    "purple": (128, 0, 128),
    "fuchsia": (255, 0, 255),
    "magenta": (255, 0, 255),
    "green": (0, 128, 0),
    "lime": (0, 255, 0),
    "olive": (128, 128, 0),
    "yellow": (255, 255, 0),
    "navy": (0, 0, 128),
    "blue": (0, 0, 255),
    "teal": (0, 128, 128),
    "aqua": (0, 255, 255),
    "cyan": (0, 255, 255),
}


class TestFailure(AssertionError):
    """Raised when an opaque-box E2E assertion fails."""


def assert_true(cond: bool, msg: str) -> None:
    if not cond:
        raise TestFailure(msg)


@dataclass(frozen=True)
class CapabilityResult:
    available: bool
    detail: str
    path: str | None = None


@dataclass(frozen=True)
class TestCase:
    id: str
    tier: int
    feature: str
    title: str
    fn: Callable[["TestContext"], str | None]


@dataclass
class TestResult:
    id: str
    tier: int
    feature: str
    title: str
    status: str  # PASS, FAIL, ERROR
    duration_ms: float
    message: str
    live_shell_ran: bool = False


@dataclass
class TestContext:
    repo_root: Path
    tmp_dir: Path
    capabilities: dict[str, CapabilityResult]
    live_shell_ran: bool = False

    def mark_live_shell(self) -> None:
        self.live_shell_ran = True


REGISTRY: list[TestCase] = []


def register_test(test_id: str, tier: int, feature: str, title: str):
    """Decorator registering an E2E test function in deterministic order."""

    def decorator(fn: Callable[[TestContext], str | None]):
        REGISTRY.append(
            TestCase(id=test_id, tier=tier, feature=feature, title=title, fn=fn)
        )
        return fn

    return decorator


_BASH_CAP_CACHE: CapabilityResult | None = None
_MAKE_CAP_CACHE: CapabilityResult | None = None


def probe_bash() -> CapabilityResult:
    global _BASH_CAP_CACHE
    if _BASH_CAP_CACHE is not None:
        return _BASH_CAP_CACHE
    bash_path = shutil.which("bash")
    if not bash_path:
        _BASH_CAP_CACHE = CapabilityResult(False, "bash not found on PATH", None)
        return _BASH_CAP_CACHE
    try:
        proc = subprocess.run(
            [bash_path, "-c", "exit 0"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        _BASH_CAP_CACHE = CapabilityResult(False, f"bash probe error: {exc}", bash_path)
        return _BASH_CAP_CACHE
    if proc.returncode != 0 or "0xC0000022" in proc.stderr:
        detail = proc.stderr.strip() or f"rc={proc.returncode}"
        _BASH_CAP_CACHE = CapabilityResult(
            False, f"bash unusable (rc={proc.returncode}): {detail}", bash_path
        )
        return _BASH_CAP_CACHE
    _BASH_CAP_CACHE = CapabilityResult(True, bash_path, bash_path)
    return _BASH_CAP_CACHE


def probe_make() -> CapabilityResult:
    global _MAKE_CAP_CACHE
    if _MAKE_CAP_CACHE is not None:
        return _MAKE_CAP_CACHE
    make_path = shutil.which("make")
    if not make_path:
        _MAKE_CAP_CACHE = CapabilityResult(False, "make not found on PATH", None)
        return _MAKE_CAP_CACHE
    try:
        proc = subprocess.run(
            [make_path, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        _MAKE_CAP_CACHE = CapabilityResult(False, f"make probe error: {exc}", make_path)
        return _MAKE_CAP_CACHE
    if proc.returncode != 0:
        _MAKE_CAP_CACHE = CapabilityResult(
            False, f"make unusable (rc={proc.returncode})", make_path
        )
        return _MAKE_CAP_CACHE
    _MAKE_CAP_CACHE = CapabilityResult(True, make_path, make_path)
    return _MAKE_CAP_CACHE


def probe_capabilities() -> dict[str, CapabilityResult]:
    ffmpeg_path = shutil.which("ffmpeg")
    magick_path = shutil.which("magick") or shutil.which("convert")
    return {
        "bash": probe_bash(),
        "make": probe_make(),
        "ffmpeg": CapabilityResult(bool(ffmpeg_path), ffmpeg_path or "not found", ffmpeg_path),
        "magick": CapabilityResult(bool(magick_path), magick_path or "not found", magick_path),
    }


def run_python(
    args: list[str], cwd: Path, timeout: int = 90
) -> subprocess.CompletedProcess[str]:
    """Always invoke Python via sys.executable (never 'python3')."""
    return subprocess.run(
        [sys.executable, *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def run_bash(
    args: list[str], cwd: Path, timeout: int = 60
) -> subprocess.CompletedProcess[str]:
    cap = probe_bash()
    if not cap.available or not cap.path:
        raise RuntimeError(f"bash is unavailable: {cap.detail}")
    return subprocess.run(
        [cap.path, *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def snapshot_repo_hashes(repo_root: Path) -> dict[str, str]:
    """Hash all non-e2e repo files to enforce strict read-only guarantees."""
    targets = [
        "theme",
        "tools",
        "install.sh",
        "uninstall.sh",
        "Makefile",
        "tests/check-theme.sh",
        "README.md",
        "assets",
    ]
    hashes: dict[str, str] = {}
    for rel in targets:
        p = repo_root / rel
        if not p.exists():
            continue
        if p.is_file():
            hashes[rel] = sha256_file(p)
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file() and "__pycache__" not in child.parts:
                    rel_child = child.relative_to(repo_root).as_posix()
                    hashes[rel_child] = sha256_file(child)
    return hashes


def verify_repo_unchanged(before: dict[str, str], repo_root: Path) -> list[str]:
    after = snapshot_repo_hashes(repo_root)
    diffs: list[str] = []
    all_keys = sorted(set(before.keys()) | set(after.keys()))
    for k in all_keys:
        if k not in before:
            diffs.append(f"added: {k}")
        elif k not in after:
            diffs.append(f"deleted: {k}")
        elif before[k] != after[k]:
            diffs.append(f"modified: {k}")
    return diffs


def assert_static_theme_intact(repo_or_copy: Path) -> None:
    static_txt = repo_or_copy / "theme" / "Matrix-Morpheus-Static" / "theme.txt"
    assert_true(static_txt.is_file(), f"Missing {static_txt}")
    raw = static_txt.read_bytes()
    actual_sha = hashlib.sha256(raw).hexdigest()
    assert_true(
        len(raw) == STATIC_THEME_BYTES,
        f"Static theme.txt size changed: {len(raw)} != {STATIC_THEME_BYTES}",
    )
    assert_true(
        actual_sha == STATIC_THEME_SHA256,
        f"Static theme.txt SHA-256 changed: {actual_sha} != {STATIC_THEME_SHA256}",
    )
    assert_true(
        raw.count(b"\r\n") == STATIC_THEME_CRLF_COUNT,
        f"Static theme.txt CRLF count changed: {raw.count(b'\r\n')} != {STATIC_THEME_CRLF_COUNT}",
    )


# ---------------------------------------------------------------------------
# PNG & IHDR Validator
# ---------------------------------------------------------------------------


def verify_grub_png(
    path: Path,
    expected_size: tuple[int, int] = (1920, 1080),
    min_bytes: int = 1,
) -> dict[str, int | str]:
    assert_true(path.is_file(), f"PNG file does not exist: {path}")
    data = path.read_bytes()
    assert_true(
        len(data) >= min_bytes,
        f"PNG {path.name} too small ({len(data)} bytes < {min_bytes})",
    )
    assert_true(
        len(data) >= 33 and data[:8] == PNG_SIGNATURE,
        f"{path.name} does not start with valid PNG signature",
    )
    ihdr_len = struct.unpack(">I", data[8:12])[0]
    ihdr_type = data[12:16]
    assert_true(
        ihdr_len == 13 and ihdr_type == b"IHDR",
        f"{path.name} invalid IHDR chunk (len={ihdr_len}, type={ihdr_type!r})",
    )
    w, h, bit_depth, color_type, comp, filt, interlace = struct.unpack(
        ">IIBBBBB", data[16:29]
    )
    assert_true(
        (w, h) == expected_size,
        f"{path.name} dimensions {(w, h)} != expected {expected_size}",
    )
    assert_true(bit_depth == 8, f"{path.name} bit_depth={bit_depth} != 8")
    assert_true(
        color_type == 2,
        f"{path.name} color_type={color_type} != 2 (must be non-alpha RGB)",
    )
    assert_true(interlace == 0, f"{path.name} interlace={interlace} != 0")
    assert_true(b"IEND" in data[-16:], f"{path.name} missing trailing IEND chunk")

    with Image.open(path) as img:
        img.load()
        assert_true(img.mode == "RGB", f"{path.name} Pillow mode={img.mode} != RGB")
        assert_true(
            img.size == expected_size,
            f"{path.name} Pillow size={img.size} != {expected_size}",
        )
    return {
        "width": w,
        "height": h,
        "bit_depth": bit_depth,
        "color_type": color_type,
        "interlace": interlace,
        "bytes": len(data),
    }


# ---------------------------------------------------------------------------
# Opaque-Box Hand Vertical Alignment Oracle (Pill-Glow-Immune)
# ---------------------------------------------------------------------------


def _median(vals: list[float]) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    n = len(s)
    mid = n // 2
    return s[mid] if n % 2 else 0.5 * (s[mid - 1] + s[mid])


def _load_rgb(img_or_path: Path | Image.Image) -> Image.Image:
    if isinstance(img_or_path, Image.Image):
        return img_or_path.convert("RGB")
    with Image.open(img_or_path) as im:
        im.load()
        return im.convert("RGB")


def measure_hand_silhouette_levels(img_or_path: Path | Image.Image) -> dict[str, object]:
    """Measure left and right outer-band hand vertical positions (in 1080p px).

    Uses outer bands x in [0.03W..0.34W] and [0.66W..0.97W] and suppresses
    strong red/blue/cyan pill-and-logo glow pixels so central torso artwork and
    glowing OS logos/pills never bias hand vertical alignment metrics.
    """
    rgb = _load_rgb(img_or_path)
    orig_w, orig_h = rgb.size
    sw, sh = 960, 540
    scale_y = orig_h / sh
    small = rgb.resize((sw, sh), Image.Resampling.BILINEAR)
    raw = small.tobytes()

    left_x0, left_x1 = int(0.03 * sw), int(0.34 * sw)
    right_x0, right_x1 = int(0.66 * sw), int(0.97 * sw)
    y0, y1 = int(0.15 * sh), int(0.93 * sh)

    # First pass luma for top-strip background floor estimation
    raw_luma = bytearray(sw * sh)
    for idx in range(sw * sh):
        p = idx * 3
        raw_luma[idx] = (77 * raw[p] + 150 * raw[p + 1] + 29 * raw[p + 2]) >> 8

    # Background floor from top strip across outer bands
    bg_samples: list[float] = []
    top_y0, top_y1 = int(0.02 * sh), int(0.12 * sh)
    for y in range(top_y0, top_y1, 2):
        row_off = y * sw
        for x in range(left_x0, left_x1, 4):
            bg_samples.append(float(raw_luma[row_off + x]))
        for x in range(right_x0, right_x1, 4):
            bg_samples.append(float(raw_luma[row_off + x]))
    bg_med = _median(bg_samples)
    bg_int = max(0, min(255, int(round(bg_med))))
    mad = _median([abs(v - bg_med) for v in bg_samples]) * 1.4826
    luma_thresh = max(26.0, 4.0 * mad)
    edge_thresh = max(22.0, 3.5 * mad)

    # Second pass: suppress Red/Orange or Blue/Cyan logo/pill pixels (>38)
    luma = bytearray(raw_luma)
    for idx in range(sw * sh):
        p = idx * 3
        r, g, b = raw[p], raw[p + 1], raw[p + 2]
        if (r - max(g, b) > 38) or (b - r > 38):
            luma[idx] = bg_int

    def scan_band(x_start: int, x_end: int) -> dict[str, object]:
        band_w = max(1, x_end - x_start)
        occ: list[float] = []
        prof: list[float] = []
        for y in range(y0, y1):
            row_off = y * sw
            prev_off = (y - 1) * sw
            next_off = (y + 1) * sw
            active = 0
            energy_sum = 0.0
            for x in range(x_start, x_end):
                c = luma[row_off + x]
                excess = c - bg_med
                gx = abs(luma[row_off + x + 1] - luma[row_off + x - 1])
                gy = abs(luma[next_off + x] - luma[prev_off + x])
                edge = gx + gy
                # Require either sharp edge OR bright structured interior (rejects smooth glow/vignette)
                if (excess > luma_thresh and edge > 6) or (excess > max(48.0, luma_thresh * 1.8)) or (edge > edge_thresh):
                    active += 1
                if edge > 12:
                    energy_sum += edge
                elif excess > max(48.0, luma_thresh * 1.8):
                    energy_sum += 0.25 * excess
            occ.append(active / band_w)
            prof.append(energy_sum / band_w)

        top_row = None
        for i in range(len(occ) - 2):
            if occ[i] >= 0.05 and occ[i + 1] >= 0.05 and occ[i + 2] >= 0.05:
                top_row = i
                break
        bottom_row = None
        for i in range(len(occ) - 1, 1, -1):
            if occ[i] >= 0.05 and occ[i - 1] >= 0.05 and occ[i - 2] >= 0.05:
                bottom_row = i
                break
        if top_row is None:
            # Fallback to max occupancy row if hand is thin
            peak_i = max(range(len(prof)), key=lambda idx: prof[idx])
            top_row = peak_i
            bottom_row = peak_i

        weight_sum = sum(occ)
        if weight_sum > 1e-6:
            centroid_row = sum(i * occ[i] for i in range(len(occ))) / weight_sum
        else:
            p_sum = sum(prof)
            centroid_row = (
                sum(i * prof[i] for i in range(len(prof))) / p_sum
                if p_sum > 1e-6
                else len(prof) / 2.0
            )

        return {
            "top_y": (y0 + top_row) * scale_y,
            "bottom_y": (y0 + (bottom_row if bottom_row is not None else top_row)) * scale_y,
            "centroid_y": (y0 + centroid_row) * scale_y,
            "max_occ": max(occ) if occ else 0.0,
            "profile": prof,
        }

    return {
        "left": scan_band(left_x0, left_x1),
        "right": scan_band(right_x0, right_x1),
        "scale_y": scale_y,
    }


def estimate_vertical_shift(
    prof_a: list[float],
    prof_b: list[float],
    max_shift_540: int = 120,
    scale_y: float = 2.0,
) -> tuple[float, float]:
    """Return (best_shift_1080p_px, ncc_at_best_shift).

    Positive shift means prof_b is shifted DOWN relative to prof_a (prof_b[y + dy] ~ prof_a[y]).
    """
    n = min(len(prof_a), len(prof_b))
    best_lag = 0
    best_ncc = -2.0
    for dy in range(-max_shift_540, max_shift_540 + 1):
        a_start = max(0, -dy)
        a_end = min(n, n - dy)
        if a_end - a_start < 40:
            continue
        cnt = a_end - a_start
        sa = 0.0
        sb = 0.0
        for i in range(a_start, a_end):
            sa += prof_a[i]
            sb += prof_b[i + dy]
        ma = sa / cnt
        mb = sb / cnt
        num = 0.0
        da2 = 0.0
        db2 = 0.0
        for i in range(a_start, a_end):
            xa = prof_a[i] - ma
            xb = prof_b[i + dy] - mb
            num += xa * xb
            da2 += xa * xa
            db2 += xb * xb
        denom = math.sqrt(da2 * db2)
        ncc = num / denom if denom > 1e-9 else 0.0
        if ncc > best_ncc + 1e-9 or (
            abs(ncc - best_ncc) <= 1e-9 and abs(dy) < abs(best_lag)
        ):
            best_ncc = ncc
            best_lag = dy
    return best_lag * scale_y, best_ncc


def profile_ncc_at_zero(prof_a: list[float], prof_b: list[float]) -> float:
    n = min(len(prof_a), len(prof_b))
    if n == 0:
        return 0.0
    ma = sum(prof_a[:n]) / n
    mb = sum(prof_b[:n]) / n
    num = sum((prof_a[i] - ma) * (prof_b[i] - mb) for i in range(n))
    da2 = sum((prof_a[i] - ma) ** 2 for i in range(n))
    db2 = sum((prof_b[i] - mb) ** 2 for i in range(n))
    denom = math.sqrt(da2 * db2)
    return num / denom if denom > 1e-9 else 0.0


def compare_hand_alignment(
    paths_or_imgs: list[Path | Image.Image],
    max_shift_px: int = 2,
    max_lr_diff_px: int | None = None,
) -> dict[str, object]:
    """Compare cross-state and left-vs-right hand vertical levels."""
    assert_true(len(paths_or_imgs) >= 2, "Need at least 2 images to compare alignment")
    measures = [measure_hand_silhouette_levels(p) for p in paths_or_imgs]
    lr_tol = max_lr_diff_px if max_lr_diff_px is not None else (8 if max_shift_px <= 2 else 12)

    for idx, m in enumerate(measures):
        assert_true(
            m["left"]["max_occ"] >= 0.05 and m["right"]["max_occ"] >= 0.05,
            f"Image #{idx} failed to detect left/right hand silhouettes in outer bands "
            f"(left_occ={m['left']['max_occ']:.3f}, right_occ={m['right']['max_occ']:.3f})",
        )

    left_tops = [float(m["left"]["top_y"]) for m in measures]
    right_tops = [float(m["right"]["top_y"]) for m in measures]
    left_centroids = [float(m["left"]["centroid_y"]) for m in measures]
    right_centroids = [float(m["right"]["centroid_y"]) for m in measures]

    left_top_span = max(left_tops) - min(left_tops)
    right_top_span = max(right_tops) - min(right_tops)
    left_cent_span = max(left_centroids) - min(left_centroids)
    right_cent_span = max(right_centroids) - min(right_centroids)

    top_span_tol = max_shift_px + 2 if max_shift_px > 2 else max_shift_px
    cent_span_tol = max_shift_px + 2

    max_abs_lag_left = 0.0
    max_abs_lag_right = 0.0
    min_zero_ncc = 1.0
    for i in range(len(measures)):
        for j in range(i + 1, len(measures)):
            sy = float(measures[i]["scale_y"])
            lag_l, _ = estimate_vertical_shift(
                measures[i]["left"]["profile"],
                measures[j]["left"]["profile"],
                scale_y=sy,
            )
            lag_r, _ = estimate_vertical_shift(
                measures[i]["right"]["profile"],
                measures[j]["right"]["profile"],
                scale_y=sy,
            )
            max_abs_lag_left = max(max_abs_lag_left, abs(lag_l))
            max_abs_lag_right = max(max_abs_lag_right, abs(lag_r))
            min_zero_ncc = min(
                min_zero_ncc,
                profile_ncc_at_zero(
                    measures[i]["left"]["profile"], measures[j]["left"]["profile"]
                ),
                profile_ncc_at_zero(
                    measures[i]["right"]["profile"], measures[j]["right"]["profile"]
                ),
            )

    max_lr_top_diff = max(
        abs(left_tops[i] - right_tops[i]) for i in range(len(measures))
    )

    assert_true(
        max_abs_lag_left <= max_shift_px,
        f"Left hand vertical shift across states too large: |lag|={max_abs_lag_left:.1f}px > {max_shift_px}px",
    )
    assert_true(
        max_abs_lag_right <= max_shift_px,
        f"Right hand vertical shift across states too large: |lag|={max_abs_lag_right:.1f}px > {max_shift_px}px",
    )
    assert_true(
        left_top_span <= top_span_tol,
        f"Left hand top_y spread {left_top_span:.1f}px > {top_span_tol}px ({left_tops})",
    )
    assert_true(
        right_top_span <= top_span_tol,
        f"Right hand top_y spread {right_top_span:.1f}px > {top_span_tol}px ({right_tops})",
    )
    assert_true(
        left_cent_span <= cent_span_tol and right_cent_span <= cent_span_tol,
        f"Hand centroid spread too large: left={left_cent_span:.1f}px, right={right_cent_span:.1f}px > {cent_span_tol}px",
    )
    assert_true(
        max_lr_top_diff <= lr_tol,
        f"Left vs right hand vertical level mismatch {max_lr_top_diff:.1f}px > {lr_tol}px",
    )

    return {
        "left_top_span": left_top_span,
        "right_top_span": right_top_span,
        "left_cent_span": left_cent_span,
        "right_cent_span": right_cent_span,
        "max_abs_lag_left": max_abs_lag_left,
        "max_abs_lag_right": max_abs_lag_right,
        "max_lr_top_diff": max_lr_top_diff,
        "min_zero_ncc": min_zero_ncc,
        "measures": measures,
    }


# ---------------------------------------------------------------------------
# Pill Dominance & Ubuntu / Windows Branding Oracle
# ---------------------------------------------------------------------------


def _extract_pill_core_patch(
    rgb_full: Image.Image, side: str
) -> dict[str, object]:
    """Locate the glowing pill/logo core in broad search zones and extract a 32x32 shape patch."""
    orig_w, orig_h = rgb_full.size
    sw, sh = 480, 270
    small = rgb_full.resize((sw, sh), Image.Resampling.BILINEAR)
    raw = small.tobytes()

    if side == "left":
        x0, x1 = int(0.15 * sw), int(0.50 * sw)
    else:
        x0, x1 = int(0.50 * sw), int(0.85 * sw)
    y0, y1 = int(0.18 * sh), int(0.90 * sh)

    red_excess = 0.0
    blue_excess = 0.0
    total_luma = 0.0
    bright_count = 0
    scores: list[tuple[int, int, int]] = []
    max_score = 0

    for y in range(y0, y1):
        row_off = y * sw
        for x in range(x0, x1):
            p = (row_off + x) * 3
            r, g, b = raw[p], raw[p + 1], raw[p + 2]
            re_val = max(0, r - b) if r > g + 10 else 0
            be_val = max(0, b - r) if b > int(g * 0.70) and (b - r) >= 15 else 0
            red_excess += re_val
            blue_excess += be_val
            lum = (77 * r + 150 * g + 29 * b) >> 8
            total_luma += lum
            if lum >= 180:
                bright_count += 1
            sc = re_val if side == "left" else be_val
            if sc >= 35 and (r >= 90 or b >= 90):
                scores.append((x, y, sc))
                if sc > max_score:
                    max_score = sc

    # Filter to strong pill/logo core (>= 58% of peak) to exclude faint outer halo
    core_thresh = max(40, int(0.58 * max_score))
    core_pts = [(x, y) for (x, y, sc) in scores if sc >= core_thresh]
    if len(core_pts) < 8:
        core_pts = [(x, y) for (x, y, sc) in scores if sc >= max(30, int(0.40 * max_score))]
    if len(core_pts) < 8:
        core_pts = [(x, y) for (x, y, _) in scores]

    if core_pts:
        xs = sorted(p[0] for p in core_pts)
        ys = sorted(p[1] for p in core_pts)
        lo_i = max(0, int(0.03 * (len(xs) - 1)))
        hi_i = min(len(xs) - 1, int(0.97 * (len(xs) - 1)))
        bx0 = max(x0, xs[lo_i])
        bx1 = min(x1, xs[hi_i] + 1)
        by0 = max(y0, ys[lo_i])
        by1 = min(y1, ys[hi_i] + 1)
    else:
        bx0, bx1 = (int(0.24 * sw), int(0.46 * sw)) if side == "left" else (int(0.54 * sw), int(0.76 * sw))
        by0, by1 = int(0.35 * sh), int(0.70 * sh)

    fx0 = max(0, int(bx0 * orig_w / sw))
    fx1 = min(orig_w, max(fx0 + 8, int(bx1 * orig_w / sw)))
    fy0 = max(0, int(by0 * orig_h / sh))
    fy1 = min(orig_h, max(fy0 + 8, int(by1 * orig_h / sh)))

    crop_rgb = rgb_full.crop((fx0, fy0, fx1, fy1))
    crop_luma = crop_rgb.convert("L")
    luma_bytes = crop_luma.tobytes()
    rgb_bytes = crop_rgb.tobytes()
    cw, ch = crop_rgb.size

    # Build HSV-Value image for colored-glow-on-black logos (e.g. Red Ubuntu, Cyan Windows)
    val_bytes = bytearray(cw * ch)
    white_xs: list[int] = []
    white_ys: list[int] = []
    core_bright = 0
    for py in range(ch):
        row_off = py * cw
        for px in range(cw):
            idx = row_off + px
            p3 = idx * 3
            r_v, g_v, b_v = rgb_bytes[p3], rgb_bytes[p3 + 1], rgb_bytes[p3 + 2]
            v_max = max(r_v, g_v, b_v)
            val_bytes[idx] = v_max
            is_white = r_v >= 190 and g_v >= 190 and b_v >= 190
            if is_white:
                white_xs.append(px)
                white_ys.append(py)
            if luma_bytes[idx] >= 180 or (
                v_max >= 150 and ((r_v - b_v >= 80 and r_v > g_v + 15) or (b_v - r_v >= 70))
            ):
                core_bright += 1

    # Choose white-on-pill luminance mode vs colored-logo-on-dark Value mode
    if len(white_xs) >= 16:
        lx0 = max(0, min(white_xs) - 3)
        lx1 = min(cw, max(white_xs) + 4)
        ly0 = max(0, min(white_ys) - 3)
        ly1 = min(ch, max(white_ys) + 4)
        side_len = max(16, lx1 - lx0, ly1 - ly0)
        lcx = (lx0 + lx1) // 2
        lcy = (ly0 + ly1) // 2
        sx0 = max(0, lcx - side_len // 2)
        sy0 = max(0, lcy - side_len // 2)
        sx1 = min(cw, sx0 + side_len)
        sy1 = min(ch, sy0 + side_len)
        logo_crop = crop_luma.crop((sx0, sy0, sx1, sy1)).resize((32, 32), Image.Resampling.BILINEAR)
        sig_32 = list(crop_luma.resize((32, 32), Image.Resampling.BILINEAR).tobytes())
    else:
        val_img = Image.frombytes("L", (cw, ch), bytes(val_bytes))
        logo_crop = val_img.resize((32, 32), Image.Resampling.BILINEAR)
        sig_32 = list(logo_crop.tobytes())

    patch_bytes = list(logo_crop.tobytes())
    med_sig = _median([float(v) for v in patch_bytes])
    max_sig = float(max(patch_bytes)) if patch_bytes else 255.0
    denom = max(32.0, max_sig - med_sig)
    norm_patch = [max(0.0, min(1.0, (v - med_sig) / denom)) for v in patch_bytes]

    core_med = _median([float(v) for v in sig_32])
    contrast_pixels = sum(1 for v in sig_32 if abs(v - core_med) >= 24 or v >= 150)
    contrast_frac = contrast_pixels / len(sig_32)

    return {
        "red_excess": red_excess,
        "blue_excess": blue_excess,
        "total_luma": total_luma,
        "bright_count": bright_count,
        "core_bright_pixels": core_bright,
        "contrast_frac": contrast_frac,
        "patch": norm_patch,
        "bbox": (fx0, fy0, fx1, fy1),
    }


def analyze_pill_regions(img_or_path: Path | Image.Image) -> dict[str, object]:
    rgb = _load_rgb(img_or_path)
    return {
        "left": _extract_pill_core_patch(rgb, "left"),
        "right": _extract_pill_core_patch(rgb, "right"),
    }


def _patch_mae(pa: list[float], pb: list[float]) -> float:
    return sum(abs(a - b) for a, b in zip(pa, pb)) / max(1, len(pa))


def _flip_lr_patch(p: list[float], size: int = 32) -> list[float]:
    out: list[float] = []
    for y in range(size):
        row = p[y * size : (y + 1) * size]
        out.extend(reversed(row))
    return out


def assert_pill_dominance_and_branding(
    fallback_img: Path | Image.Image,
    ubuntu_img: Path | Image.Image,
    windows_img: Path | Image.Image,
    source_red_frame: Path | Image.Image | None = None,
    source_blue_frame: Path | Image.Image | None = None,
) -> dict[str, object]:
    fb = analyze_pill_regions(fallback_img)
    ub = analyze_pill_regions(ubuntu_img)
    wn = analyze_pill_regions(windows_img)

    e_red_ub = float(ub["left"]["red_excess"])
    e_red_wn = float(wn["left"]["red_excess"])
    e_red_fb = float(fb["left"]["red_excess"])
    e_blue_wn = float(wn["right"]["blue_excess"])
    e_blue_ub = float(ub["right"]["blue_excess"])
    e_blue_fb = float(fb["right"]["blue_excess"])

    assert_true(
        e_red_ub > e_red_wn * 1.3 and e_red_ub > e_red_fb * 1.3,
        f"Ubuntu Red pill not dominant over Windows/Fallback: ub={e_red_ub:.0f}, wn={e_red_wn:.0f}, fb={e_red_fb:.0f}",
    )
    assert_true(
        e_blue_wn > e_blue_ub * 1.3 and e_blue_wn > e_blue_fb * 1.3,
        f"Windows Blue pill not dominant over Ubuntu/Fallback: wn={e_blue_wn:.0f}, ub={e_blue_ub:.0f}, fb={e_blue_fb:.0f}",
    )
    assert_true(
        e_red_ub > float(ub["right"]["blue_excess"]),
        f"Ubuntu state left Red ({e_red_ub:.0f}) <= right Blue ({ub['right']['blue_excess']:.0f})",
    )
    assert_true(
        e_blue_wn > float(wn["left"]["red_excess"]),
        f"Windows state right Blue ({e_blue_wn:.0f}) <= left Red ({wn['left']['red_excess']:.0f})",
    )
    assert_true(
        e_red_fb < e_red_ub and e_blue_fb < e_blue_wn,
        f"Fallback pills not dimmed vs active states: fb_red={e_red_fb:.0f}/{e_red_ub:.0f}, fb_blue={e_blue_fb:.0f}/{e_blue_wn:.0f}",
    )

    ub_frac = float(ub["left"]["contrast_frac"])
    wn_frac = float(wn["right"]["contrast_frac"])
    assert_true(
        0.03 <= ub_frac <= 0.65,
        f"Ubuntu pill core logo detail fraction out of range [0.03..0.65]: {ub_frac:.3f}",
    )
    assert_true(
        0.03 <= wn_frac <= 0.65,
        f"Windows pill core logo detail fraction out of range [0.03..0.65]: {wn_frac:.3f}",
    )

    p_ub = list(ub["left"]["patch"])
    p_wn = list(wn["right"]["patch"])
    mae_direct = _patch_mae(p_ub, p_wn)
    mae_flipped = _patch_mae(p_ub, _flip_lr_patch(p_wn))
    assert_true(
        mae_direct >= 0.08 and mae_flipped >= 0.08,
        f"Ubuntu & Windows pill logos are not structurally distinct (mae={mae_direct:.3f}, flip_mae={mae_flipped:.3f})",
    )

    if source_red_frame is not None:
        src_r = analyze_pill_regions(source_red_frame)
        src_mae_r = _patch_mae(p_ub, list(src_r["left"]["patch"]))
        assert_true(
            src_mae_r >= 0.05,
            f"Ubuntu pill logo was not swapped relative to source red frame (mae={src_mae_r:.3f})",
        )
    if source_blue_frame is not None:
        src_b = analyze_pill_regions(source_blue_frame)
        src_mae_b = _patch_mae(p_wn, list(src_b["right"]["patch"]))
        assert_true(
            src_mae_b >= 0.05,
            f"Windows pill logo was not swapped relative to source blue frame (mae={src_mae_b:.3f})",
        )

    return {
        "e_red_ub": e_red_ub,
        "e_red_wn": e_red_wn,
        "e_red_fb": e_red_fb,
        "e_blue_wn": e_blue_wn,
        "e_blue_ub": e_blue_ub,
        "e_blue_fb": e_blue_fb,
        "mae_direct": mae_direct,
        "mae_flipped": mae_flipped,
        "ubuntu": ub,
        "windows": wn,
        "fallback": fb,
    }


# ---------------------------------------------------------------------------
# GRUB 2 theme.txt Parser, Structural Oracle & Render Simulator
# ---------------------------------------------------------------------------


@dataclass
class GrubComponent:
    kind: str
    props: dict[str, str]
    order_index: int


@dataclass
class GrubThemeAST:
    globals: dict[str, str]
    components: list[GrubComponent]
    raw_lines: list[str]

    def by_kind(self, kind: str) -> list[GrubComponent]:
        return [c for c in self.components if c.kind == kind]


def parse_grub_color(val: str) -> tuple[int, int, int, int]:
    s = val.strip().lower()
    if s in SVG_COLORS:
        r, g, b = SVG_COLORS[s]
        return (r, g, b, 255)
    if s.startswith("#"):
        hx = s[1:]
        if len(hx) == 3 and all(c in "0123456789abcdef" for c in hx):
            return (int(hx[0] * 2, 16), int(hx[1] * 2, 16), int(hx[2] * 2, 16), 255)
        if len(hx) == 4 and all(c in "0123456789abcdef" for c in hx):
            return (
                int(hx[0] * 2, 16),
                int(hx[1] * 2, 16),
                int(hx[2] * 2, 16),
                int(hx[3] * 2, 16),
            )
        if len(hx) == 6 and all(c in "0123456789abcdef" for c in hx):
            return (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16), 255)
        if len(hx) == 8 and all(c in "0123456789abcdef" for c in hx):
            return (
                int(hx[0:2], 16),
                int(hx[2:4], 16),
                int(hx[4:6], 16),
                int(hx[6:8], 16),
            )
        raise ValueError(f"Invalid hex color: {val!r}")
    parts = [p.strip() for p in s.split(",")]
    if len(parts) in (3, 4) and all(re.fullmatch(r"\d+", p) for p in parts):
        nums = [int(p) for p in parts]
        if all(0 <= n <= 255 for n in nums):
            if len(nums) == 3:
                return (nums[0], nums[1], nums[2], 255)
            return (nums[0], nums[1], nums[2], nums[3])
    raise ValueError(f"Invalid GRUB color: {val!r}")


def parse_grub_dim(val: str, screen_dim: int) -> int:
    s = val.strip()
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)%(?:([+-])(\d+))?", s)
    if m:
        pct = float(m.group(1))
        px = int(round(screen_dim * pct / 100.0))
        if m.group(2) and m.group(3):
            delta = int(m.group(3))
            px += delta if m.group(2) == "+" else -delta
        return px
    if re.fullmatch(r"-?\d+", s):
        return int(s, 10)
    raise ValueError(f"Invalid GRUB dimension: {val!r}")


def parse_grub_int(val: str) -> int:
    s = val.strip()
    if not re.fullmatch(r"-?\d+", s):
        raise ValueError(f"Expected plain integer (gui_list.c grub_strtol), got {val!r}")
    return int(s, 10)


def _strip_comment_outside_quotes(line: str) -> str:
    in_quotes = False
    escaped = False
    out: list[str] = []
    for ch in line:
        if escaped:
            out.append(ch)
            escaped = False
            continue
        if ch == "\\" and in_quotes:
            out.append(ch)
            escaped = True
            continue
        if ch == '"':
            in_quotes = not in_quotes
            out.append(ch)
            continue
        if ch == "#" and not in_quotes:
            break
        out.append(ch)
    if in_quotes:
        raise ValueError(f"Unclosed double quote in line: {line!r}")
    return "".join(out).strip()


def _unquote(val: str) -> str:
    v = val.strip()
    if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        return v[1:-1]
    return v


def parse_grub_theme(theme_txt: Path) -> GrubThemeAST:
    assert_true(theme_txt.is_file(), f"Missing theme.txt: {theme_txt}")
    raw_bytes = theme_txt.read_bytes()
    assert_true(not raw_bytes.startswith(b"\xef\xbb\xbf"), "theme.txt must not have UTF-8 BOM")
    text = raw_bytes.decode("utf-8")
    raw_lines = text.splitlines()

    globals_map: dict[str, str] = {}
    components: list[GrubComponent] = []
    current: GrubComponent | None = None
    order_idx = 0

    for lineno, raw_line in enumerate(raw_lines, start=1):
        clean = _strip_comment_outside_quotes(raw_line)
        if not clean:
            continue
        if current is None:
            m_comp = re.fullmatch(r"\+\s*([A-Za-z0-9_]+)\s*\{", clean)
            if m_comp:
                current = GrubComponent(
                    kind=m_comp.group(1), props={}, order_index=order_idx
                )
                order_idx += 1
                continue
            if ":" in clean:
                key, val = clean.split(":", 1)
                globals_map[key.strip()] = _unquote(val)
                continue
            raise ValueError(f"Unexpected global syntax at line {lineno}: {clean!r}")
        else:
            if clean == "}":
                components.append(current)
                current = None
                continue
            if "=" in clean:
                key, val = clean.split("=", 1)
                current.props[key.strip()] = _unquote(val)
                continue
            raise ValueError(f"Unexpected component syntax at line {lineno}: {clean!r}")

    if current is not None:
        raise ValueError(f"Unclosed component block '+ {current.kind} {{'")

    return GrubThemeAST(globals=globals_map, components=components, raw_lines=raw_lines)


def verify_dualboot_theme_structure(theme_dir: Path) -> dict[str, object]:
    """Verify DualBoot theme.txt and directory layout against GRUB 2 C-source invariants."""
    theme_txt = theme_dir / "theme.txt"
    ast = parse_grub_theme(theme_txt)

    # 1. 00_header.in insmod png trigger & desktop-image
    assert_true(
        ast.globals.get("desktop-image") == "fallback.png",
        f"desktop-image must be 'fallback.png', got {ast.globals.get('desktop-image')!r}",
    )
    fallback_path = theme_dir / "fallback.png"
    assert_true(
        fallback_path.is_file() and fallback_path.stat().st_size > 0,
        f"Root fallback.png missing or empty at {fallback_path}",
    )
    root_pngs = [p.name for p in theme_dir.glob("*.png")]
    assert_true("fallback.png" in root_pngs, "No root *.png found for 00_header.in insmod png")

    # 2. icons/ strict allowlist
    icons_dir = theme_dir / "icons"
    assert_true(icons_dir.is_dir(), f"Missing icons directory: {icons_dir}")
    icon_names = {p.name for p in icons_dir.iterdir()}
    assert_true(
        icon_names == {"ubuntu.png", "windows.png"},
        f"icons/ must contain ONLY {{ubuntu.png, windows.png}}, got {sorted(icon_names)}",
    )

    # 3. Negative *_pixmap_style = "" and terminal-box checks across ALL components
    tbox = ast.globals.get("terminal-box")
    if tbox is not None:
        assert_true(
            tbox != "" and "*" in tbox,
            f"terminal-box invalid (must be omitted or contain '*'): {tbox!r}",
        )
    for comp in ast.components:
        for k, v in comp.props.items():
            if k.endswith("_pixmap_style") or k in ("scrollbar_thumb", "scrollbar_frame"):
                assert_true(
                    v != "" and "*" in v,
                    f"Component {comp.kind}#{comp.order_index} invalid {k}={v!r} (GRUB_ERR_BAD_ARGUMENT)",
                )
        for int_key in (
            "icon_width",
            "icon_height",
            "item_height",
            "item_padding",
            "item_icon_space",
            "item_spacing",
        ):
            if int_key in comp.props:
                parse_grub_int(comp.props[int_key])

    # 4. Two + boot_menu z-order contract
    menus = ast.by_kind("boot_menu")
    assert_true(
        len(menus) == 2,
        f"DualBoot theme.txt must declare exactly 2 '+ boot_menu' blocks, found {len(menus)}",
    )
    top_menu, bot_menu = menus[0], menus[1]

    # Top overlay menu (declared 1st -> painted LAST / on top)
    t_left = parse_grub_dim(top_menu.props.get("left", "0"), 1920)
    t_top = parse_grub_dim(top_menu.props.get("top", "0"), 1080)
    t_width = parse_grub_dim(top_menu.props.get("width", "0"), 1920)
    t_height = parse_grub_dim(top_menu.props.get("height", "0"), 1080)
    assert_true(t_left == 0 and t_top == 0, f"Top boot_menu must start at (0,0), got ({t_left},{t_top})")
    assert_true(
        t_width >= 1920 and t_height >= 1080,
        f"Top boot_menu must cover 1920x1080 (clamped by canvas_paint), got ({t_width},{t_height})",
    )
    assert_true(
        parse_grub_int(top_menu.props.get("icon_width", "0")) == 1920
        and parse_grub_int(top_menu.props.get("icon_height", "0")) == 1080
        and parse_grub_int(top_menu.props.get("item_height", "0")) == 1080,
        "Top boot_menu must have icon_width=1920, icon_height=1080, item_height=1080",
    )
    for zkey in ("item_padding", "item_icon_space", "item_spacing"):
        assert_true(
            parse_grub_int(top_menu.props.get(zkey, "-1")) == 0,
            f"Top boot_menu {zkey} must be 0, got {top_menu.props.get(zkey)!r}",
        )
    ic_top = parse_grub_color(top_menu.props.get("item_color", "#ffffffff"))
    sic_top = parse_grub_color(top_menu.props.get("selected_item_color", "#ffffffff"))
    assert_true(
        ic_top[3] == 0 and sic_top[3] == 0,
        f"Top boot_menu item_color & selected_item_color must have alpha==0, got {ic_top}, {sic_top}",
    )
    sb_top = top_menu.props.get("scrollbar", "true").lower()
    assert_true(sb_top == "false", f"Top boot_menu scrollbar must be false, got {sb_top!r}")

    # Bottom fallback menu (declared 2nd -> painted FIRST / underneath)
    b_iw = parse_grub_int(bot_menu.props.get("icon_width", "0"))
    b_ih = parse_grub_int(bot_menu.props.get("icon_height", "0"))
    b_item_h = parse_grub_int(bot_menu.props.get("item_height", "0"))
    assert_true(
        b_iw >= 1 and b_ih >= 1,
        f"Bottom boot_menu icon_width/icon_height must be >= 1 (avoid GRUB_ERR_BUG), got ({b_iw},{b_ih})",
    )
    assert_true(
        1 <= b_item_h <= 120,
        f"Bottom boot_menu item_height={b_item_h} must be in [1..120]",
    )
    b_left = parse_grub_dim(bot_menu.props.get("left", "0"), 1920)
    b_top = parse_grub_dim(bot_menu.props.get("top", "0"), 1080)
    b_width = parse_grub_dim(bot_menu.props.get("width", "0"), 1920)
    b_height = parse_grub_dim(bot_menu.props.get("height", "0"), 1080)
    assert_true(
        0 <= b_left < 1920 and 0 <= b_top < 1080 and b_width >= 300 and b_height >= 80,
        f"Bottom boot_menu geometry invalid: ({b_left},{b_top},{b_width},{b_height})",
    )
    ic_bot = parse_grub_color(bot_menu.props.get("item_color", "#00000000"))
    sic_bot = parse_grub_color(bot_menu.props.get("selected_item_color", "#00000000"))
    assert_true(
        ic_bot[3] >= 180 and sic_bot[3] >= 180,
        f"Bottom boot_menu item colors must be readable (alpha>=180), got {ic_bot}, {sic_bot}",
    )
    assert_true(
        bool(bot_menu.props.get("item_font")) and bool(bot_menu.props.get("selected_item_font")),
        "Bottom boot_menu must define item_font and selected_item_font",
    )

    # 5. Terminal geometry for e / c / Esc
    t_font = ast.globals.get("terminal-font", "")
    assert_true(bool(t_font), "terminal-font must be set for 'e' and 'c' GRUB modes")
    if "terminal-width" in ast.globals:
        tw = parse_grub_dim(ast.globals["terminal-width"], 1920)
        assert_true(tw >= 640, f"terminal-width too narrow ({tw}px < 640px for 80 cols)")
    if "terminal-height" in ast.globals:
        th = parse_grub_dim(ast.globals["terminal-height"], 1080)
        assert_true(th >= 384, f"terminal-height too short ({th}px < 384px for 24 rows)")

    # 6. __timeout__ label (declared either before or after top boot_menu)
    timeout_labels = [
        lbl for lbl in ast.by_kind("label") if lbl.props.get("id") == "__timeout__"
    ]
    assert_true(len(timeout_labels) >= 1, "Missing '+ label { id = \"__timeout__\" }'")
    t_lbl = timeout_labels[0]
    assert_true(bool(t_lbl.props.get("font")), "__timeout__ label missing font")
    t_col = parse_grub_color(t_lbl.props.get("color", "#00000000"))
    assert_true(t_col[3] > 0, "__timeout__ label color alpha must be > 0")
    assert_true("%d" in t_lbl.props.get("text", ""), "__timeout__ label text must contain '%d'")

    return {"ast": ast, "top_menu": top_menu, "bot_menu": bot_menu, "timeout_label": t_lbl}


DEFAULT_SIM_ENTRIES: list[dict[str, object]] = [
    {"title": "Ubuntu", "classes": ["ubuntu", "gnu-linux", "gnu", "os"]},
    {
        "title": "Windows Boot Manager (on /dev/nvme0n1p1)",
        "classes": ["windows", "os"],
    },
    {"title": "Advanced options for Ubuntu", "classes": []},
    {"title": "UEFI Firmware Settings", "classes": []},
]


def simulate_grub_render(
    theme_dir: Path,
    entries: list[dict[str, object]] | None = None,
    screen_size: tuple[int, int] = (1920, 1080),
) -> list[dict[str, object]]:
    """Opaque-box GRUB 2 render simulator modeling gui_canvas.c, gui_list.c, icon_manager.c."""
    if entries is None:
        entries = DEFAULT_SIM_ENTRIES
    info = verify_dualboot_theme_structure(theme_dir)
    ast: GrubThemeAST = info["ast"]  # type: ignore[assignment]
    sw, sh = screen_size
    icons_dir = theme_dir / "icons"

    def resolve_icon(classes: list[str]) -> str | None:
        for cls in classes:
            cand = icons_dir / f"{cls}.png"
            if cand.is_file():
                return cand.name
        return None

    outcomes: list[dict[str, object]] = []
    for sel_idx, entry in enumerate(entries):
        occluded_full = False
        top_icon: str | None = None
        visible_texts: list[str] = []
        drawn_layers: list[str] = []

        # gui_canvas.c canvas_add prepends -> canvas_paint paints in REVERSE declaration order
        for comp in reversed(ast.components):
            if comp.kind != "boot_menu":
                continue
            left = max(0, parse_grub_dim(comp.props.get("left", "0"), sw))
            top = max(0, parse_grub_dim(comp.props.get("top", "0"), sh))
            width = min(sw - left, parse_grub_dim(comp.props.get("width", str(sw)), sw))
            height = min(sh - top, parse_grub_dim(comp.props.get("height", str(sh)), sh))
            pad = parse_grub_int(comp.props.get("item_padding", "0"))
            iw = parse_grub_int(comp.props.get("icon_width", "0"))
            ih = parse_grub_int(comp.props.get("icon_height", "0"))
            item_h = parse_grub_int(comp.props.get("item_height", "24"))
            spacing = parse_grub_int(comp.props.get("item_spacing", "0"))
            icon_space = parse_grub_int(comp.props.get("item_icon_space", "0"))
            ic = parse_grub_color(comp.props.get("item_color", "#ffffffff"))
            sic = parse_grub_color(comp.props.get("selected_item_color", "#ffffffff"))

            usable_h = max(0, height - 2 * pad)
            denom = item_h + spacing
            num_shown = usable_h // denom if denom > 0 else 0
            if num_shown <= 0:
                continue

            drawn_layers.append(f"boot_menu#{comp.order_index}(shown={num_shown})")
            matched_icon = resolve_icon(list(entry["classes"]))  # type: ignore[arg-type]
            if matched_icon is not None and (iw <= 0 or ih <= 0):
                raise TestFailure(
                    f"GRUB_ERR_BUG: icon {matched_icon} matched with icon_width={iw}, icon_height={ih}"
                )

            if comp.order_index == info["top_menu"].order_index:  # type: ignore[attr-defined]
                top_icon = matched_icon
                if matched_icon is not None and iw >= sw and ih >= sh and left == 0 and top == 0:
                    # Top opaque 1920x1080 icon covers entire screen and occludes everything underneath!
                    occluded_full = True
                    visible_texts.clear()
                elif not occluded_full:
                    # Top menu only draws text if sviewport_w > 0 and color alpha > 0
                    sviewport_w = width - (2 * pad + iw + icon_space)
                    if sviewport_w > 0 and (ic[3] > 0 or sic[3] > 0):
                        visible_texts.append(str(entry["title"]))
            else:
                # Bottom fallback menu
                sviewport_w = width - (2 * pad + iw + icon_space)
                if sviewport_w > 0 and (ic[3] > 0 or sic[3] > 0):
                    visible_texts.append(str(entry["title"]))

        outcomes.append(
            {
                "index": sel_idx,
                "title": entry["title"],
                "classes": entry["classes"],
                "screen": screen_size,
                "top_icon": top_icon,
                "occluded_full": occluded_full,
                "visible_texts": visible_texts,
                "drawn_layers": drawn_layers,
            }
        )
    return outcomes


# ---------------------------------------------------------------------------
# Shell Script & Makefile Analyzers + awk Simulator
# ---------------------------------------------------------------------------


def analyze_shell_script(path: Path) -> dict[str, object]:
    assert_true(path.is_file(), f"Missing shell script: {path}")
    raw = path.read_bytes()
    assert_true(b"\r\n" not in raw, f"{path.name} contains CRLF line endings (must be LF)")
    text = raw.decode("utf-8")
    lines = text.splitlines()
    assert_true(
        bool(lines) and lines[0].strip() == "#!/usr/bin/env bash",
        f"{path.name} must begin with '#!/usr/bin/env bash'",
    )
    assert_true(
        any("set -euo pipefail" in ln for ln in lines[:10]),
        f"{path.name} must enable 'set -euo pipefail'",
    )

    # Check balanced if/fi and case/esac outside heredocs
    in_heredoc: str | None = None
    if_depth = 0
    case_depth = 0
    for ln in lines:
        s = ln.strip()
        if in_heredoc is not None:
            if s == in_heredoc:
                in_heredoc = None
            continue
        m_hd = re.search(r"<<-?\s*'?([A-Za-z_][A-Za-z0-9_]*)'?", s)
        if m_hd and not s.startswith("#"):
            in_heredoc = m_hd.group(1)
            continue
        if s.startswith("#"):
            continue
        if re.match(r"^if\b", s):
            if_depth += 1
        if re.search(r"(?:^|[;\s])fi\b", s):
            if_depth -= 1
        if re.match(r"^case\b", s):
            case_depth += 1
        if re.match(r"^esac\b", s):
            case_depth -= 1
    assert_true(in_heredoc is None, f"{path.name} has unclosed heredoc {in_heredoc!r}")
    assert_true(if_depth == 0, f"{path.name} has unbalanced if/fi (depth={if_depth})")
    assert_true(case_depth == 0, f"{path.name} has unbalanced case/esac (depth={case_depth})")

    return {"text": text, "lines": lines}


def simulate_awk_grub_theme(grub_default_text: str, new_theme_txt: str) -> str:
    """Replicate install.sh awk GRUB_THEME= rewriting semantics."""
    out_lines: list[str] = []
    written = False
    for line in grub_default_text.splitlines():
        if re.match(r"^\s*GRUB_THEME=", line):
            if not written:
                out_lines.append(f'GRUB_THEME="{new_theme_txt}"')
                written = True
            continue
        out_lines.append(line)
    if not written:
        out_lines.append(f'GRUB_THEME="{new_theme_txt}"')
    return "\n".join(out_lines) + "\n"


def analyze_makefile(path: Path) -> dict[str, object]:
    assert_true(path.is_file(), f"Missing Makefile: {path}")
    raw = path.read_bytes()
    assert_true(b"\r\n" not in raw, "Makefile contains CRLF line endings (must be LF)")
    text = raw.decode("utf-8")
    lines = text.splitlines()

    targets: dict[str, list[str]] = {}
    phony_targets: set[str] = set()
    current_target: str | None = None

    for lineno, line in enumerate(lines, start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.startswith(" ") and current_target is not None:
            raise TestFailure(
                f"Makefile line {lineno} uses spaces instead of TAB for recipe under {current_target!r}"
            )
        if line.startswith("\t"):
            assert_true(
                current_target is not None,
                f"Makefile line {lineno} has TAB outside a target recipe",
            )
            targets[current_target].append(line.lstrip("\t"))
            continue
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*\s*[:?+]*=", line):
            current_target = None
            continue
        m_tgt = re.match(r"^([^:\s]+)\s*:(.*)$", line)
        if m_tgt:
            tname = m_tgt.group(1)
            deps = m_tgt.group(2).strip().split()
            if tname == ".PHONY":
                phony_targets.update(deps)
                current_target = None
            else:
                current_target = tname
                targets.setdefault(tname, [])

    return {"text": text, "targets": targets, "phony": phony_targets}
