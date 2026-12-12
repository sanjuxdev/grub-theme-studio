"""Black-box acceptance and contract verification suite for the
Matrix-Morpheus-DualBoot instructional walkthrough video.

Run via:
    python -B -m unittest tests.test_walkthrough_video -v
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from PIL import Image, ImageChops, ImageFont, ImageStat

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DELIVERABLE_WEBM = REPO_ROOT / "matrix-morpheus-dualboot-walkthrough.webm"
DESIGN_DOC = REPO_ROOT / "docs" / "WALKTHROUGH_DESIGN_AND_REFERENCES.md"
GENERATOR_SCRIPT = REPO_ROOT / "tools" / "generate_walkthrough_video.py"
THEME_DIR = REPO_ROOT / "theme" / "Matrix-Morpheus-DualBoot"
THEME_TXT = THEME_DIR / "theme.txt"
UBUNTU_PNG = THEME_DIR / "icons" / "ubuntu.png"
WINDOWS_PNG = THEME_DIR / "icons" / "windows.png"
FALLBACK_PNG = THEME_DIR / "fallback.png"

EXPECTED_SIZE = (1920, 1080)
EXPECTED_FPS = 20
EXPECTED_DURATION_SEC = 48.6
EXPECTED_TOTAL_FRAMES = 972
EXPECTED_SCENE_IDS = ("0", "1", "2", "3", "4", "5", "6A", "6B", "6C", "7", "8")
TERMINAL_SCENE_IDS = ("1", "2", "3", "4", "5", "7")

# Tight empirical bounding boxes of the Red Pill / Ubuntu logo and
# Blue Pill / Windows logo in the DualBoot 1920x1080 artwork.
LEFT_PILL_BOX = (428, 269, 643, 760)
RIGHT_PILL_BOX = (1270, 274, 1475, 767)

# Artwork comparison window excluding top HUD pills (y < 110) and bottom GRUB labels (y >= 960).
ARTWORK_SAFE_BOX = (0, 110, 1920, 960)

# Terminal text bounding box contract (SPEC.md Sec 4.1):
# Terminal card: x=140..1780, y=148..888; header bar: y=148..200;
# Usable padded text region: x=188..1732 (1544px), y=236..852 (616px).
TERM_TEXT_MAX_WIDTH = 1544
TERM_PADDING_STRIPS = (
    (150, 240, 182, 848),   # Left internal padding (outside x >= 188)
    (1738, 240, 1770, 848),  # Right internal padding (outside x <= 1732)
    (160, 206, 1760, 230),   # Top internal padding below header bar (outside y >= 236)
    (160, 858, 1760, 880),   # Bottom internal padding above card border (outside y <= 852)
)

REQUIRED_REFERENCE_URLS = (
    "https://www.nngroup.com/articles/animation-purpose-ux/",
    "https://www.nngroup.com/articles/animation-duration/",
    "https://carbondesignsystem.com/elements/motion/overview/",
    "https://m3.material.io/styles/motion/overview",
    "https://m3.material.io/styles/motion/easing-and-duration/tokens-specs",
    "https://developer.apple.com/design/human-interface-guidelines/motion",
    "https://www.w3.org/WAI/WCAG21/Understanding/contrast-minimum.html",
    "https://wistia.com/learn/production",
)

REQUIRED_ASSET_PATHS = (
    "theme/Matrix-Morpheus-DualBoot/icons/ubuntu.png",
    "theme/Matrix-Morpheus-DualBoot/icons/windows.png",
    "theme/Matrix-Morpheus-DualBoot/fallback.png",
    "theme/Matrix-Morpheus-DualBoot/theme.txt",
)


def _import_generator():
    import tools.generate_walkthrough_video as gen

    return gen


def _parse_fallback_boot_menu(theme_txt_path: Path) -> tuple[tuple[int, int, int, int], tuple[int, int, int], tuple[int, int, int]]:
    text = theme_txt_path.read_text(encoding="utf-8")
    blocks = re.findall(r"\+\s*boot_menu\s*\{(.*?)\}", text, flags=re.DOTALL)
    if len(blocks) < 2:
        raise AssertionError(f"Expected >= 2 boot_menu blocks in {theme_txt_path}, found {len(blocks)}")
    fallback_block = blocks[1]

    def _pct(name: str, total: int) -> int:
        m = re.search(rf"^\s*{name}\s*=\s*(\d+(?:\.\d+)?)%", fallback_block, flags=re.MULTILINE)
        if not m:
            raise AssertionError(f"Missing percentage field {name} in fallback boot_menu")
        return int(round(float(m.group(1)) / 100.0 * total))

    def _hex_rgb(name: str) -> tuple[int, int, int]:
        m = re.search(rf'^\s*{name}\s*=\s*"#([0-9a-fA-F]{{6}})"', fallback_block, flags=re.MULTILINE)
        if not m:
            raise AssertionError(f"Missing hex color {name} in fallback boot_menu")
        h = m.group(1)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))

    left = _pct("left", EXPECTED_SIZE[0])
    top = _pct("top", EXPECTED_SIZE[1])
    width = _pct("width", EXPECTED_SIZE[0])
    height = _pct("height", EXPECTED_SIZE[1])
    box = (left, top, left + width, top + height)
    return box, _hex_rgb("item_color"), _hex_rgb("selected_item_color")


def _mean_rgb(im: Image.Image, box: tuple[int, int, int, int]) -> tuple[float, float, float]:
    r, g, b = ImageStat.Stat(im.crop(box)).mean[:3]
    return float(r), float(g), float(b)


def _mean_abs_diff(a: Image.Image, b: Image.Image, box: tuple[int, int, int, int]) -> float:
    diff = ImageChops.difference(a.crop(box), b.crop(box))
    means = ImageStat.Stat(diff).mean[:3]
    return sum(means) / 3.0


def _changed_pixel_count(a: Image.Image, b: Image.Image, threshold: int = 15) -> int:
    diff = ImageChops.difference(a, b).convert("L")
    mask = diff.point(lambda v: 1 if v > threshold else 0)
    return int(round(ImageStat.Stat(mask).sum[0]))


def _find_monospace_font(size: int) -> ImageFont.ImageFont:
    candidates = [
        Path(r"C:\Windows\Fonts\CascadiaMono.ttf"),
        Path(r"C:\Windows\Fonts\consola.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"),
    ]
    for path in candidates:
        if path.is_file():
            return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default(size=size)


class TestWalkthroughVideo(unittest.TestCase):
    _decode_tmpdir: tempfile.TemporaryDirectory[str] | None = None
    _decoded_cache: dict | None = None

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._decode_tmpdir is not None:
            cls._decode_tmpdir.cleanup()
            cls._decode_tmpdir = None
        cls._decoded_cache = None

    @classmethod
    def _ensure_decoded_deliverable(cls) -> dict:
        if cls._decoded_cache is not None:
            return cls._decoded_cache

        gen = _import_generator()
        if not DELIVERABLE_WEBM.is_file():
            raise AssertionError(f"Deliverable WebM not found: {DELIVERABLE_WEBM}")

        ffmpeg = gen.find_ffmpeg()
        if ffmpeg is None:
            raise AssertionError(
                "find_ffmpeg() returned None; cannot decode deliverable .webm for verification"
            )
        if not Path(ffmpeg).is_file():
            raise AssertionError(f"find_ffmpeg() path does not exist: {ffmpeg}")

        cls._decode_tmpdir = tempfile.TemporaryDirectory(prefix="walkthrough-verify-")
        tdir = Path(cls._decode_tmpdir.name)

        # 1. Decode every single frame at scaled 32x18 to verify full-stream integrity,
        #    exact total frame count (972), and stream metadata (1920x1080, 20 fps, 48.6s).
        all_dir = tdir / "all_frames"
        all_dir.mkdir(parents=True, exist_ok=True)
        probe_proc = subprocess.run(
            [
                str(ffmpeg),
                "-y",
                "-i",
                str(DELIVERABLE_WEBM),
                "-vf",
                "scale=32:18",
                "-f",
                "image2",
                str(all_dir / "f_%04d.png"),
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if probe_proc.returncode != 0:
            raise AssertionError(
                f"ffmpeg failed decoding {DELIVERABLE_WEBM} (rc={probe_proc.returncode}):\n"
                f"{probe_proc.stderr[-1200:]}"
            )

        decoded_frame_files = sorted(all_dir.glob("f_*.png"))

        # 2. Decode exact full-resolution (1920x1080) midpoint frame for each scene.
        mid_frames: dict[str, Image.Image] = {}
        for spec in gen.SCENE_SPECS:
            midpoint_sec = float(spec.start_sec) + float(spec.duration_sec) / 2.0
            out_png = tdir / f"mid_{spec.id}.png"
            mid_proc = subprocess.run(
                [
                    str(ffmpeg),
                    "-y",
                    "-ss",
                    f"{midpoint_sec:.3f}",
                    "-i",
                    str(DELIVERABLE_WEBM),
                    "-frames:v",
                    "1",
                    str(out_png),
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if mid_proc.returncode != 0 or not out_png.is_file():
                raise AssertionError(
                    f"ffmpeg failed extracting midpoint for scene {spec.id} at {midpoint_sec:.3f}s:\n"
                    f"{mid_proc.stderr[-800:]}"
                )
            with Image.open(out_png) as im:
                mid_frames[spec.id] = im.convert("RGB")

        cls._decoded_cache = {
            "ffmpeg": Path(ffmpeg),
            "stderr": probe_proc.stderr,
            "total_decoded_frames": len(decoded_frame_files),
            "mid_frames": mid_frames,
        }
        return cls._decoded_cache

    def test_01_deliverable_exists_size_and_ebml_header(self) -> None:
        self.assertTrue(
            DELIVERABLE_WEBM.is_file(),
            f"Expected deliverable file at {DELIVERABLE_WEBM}",
        )
        size = DELIVERABLE_WEBM.stat().st_size
        self.assertGreater(
            size,
            100 * 1024,
            f"Deliverable {DELIVERABLE_WEBM.name} is unexpectedly small: {size} bytes",
        )
        header = DELIVERABLE_WEBM.read_bytes()[:64]
        self.assertEqual(
            header[:4],
            b"\x1a\x45\xdf\xa3",
            f"Invalid EBML/WebM header signature: {header[:4]!r}",
        )
        self.assertIn(b"webm", header.lower(), "EBML header missing 'webm' DocType")

    def test_02_find_ffmpeg_explicit_check(self) -> None:
        gen = _import_generator()
        ffmpeg = gen.find_ffmpeg()
        self.assertIsNotNone(
            ffmpeg,
            "find_ffmpeg() returned None; install ffmpeg or Playwright's bundled ffmpeg binary",
        )
        self.assertTrue(
            Path(ffmpeg).is_file(),
            f"find_ffmpeg() returned non-existent path: {ffmpeg}",
        )

    def test_03_ffmpeg_decode_resolution_duration_frame_count_and_distinct_scenes(self) -> None:
        gen = _import_generator()
        info = self._ensure_decoded_deliverable()
        stderr = info["stderr"]

        self.assertRegex(
            stderr,
            r"1920x1080",
            f"Decoded stream metadata did not report 1920x1080:\n{stderr}",
        )
        self.assertRegex(
            stderr,
            r"20\s+fps",
            f"Decoded stream metadata did not report 20 fps:\n{stderr}",
        )

        dur_match = re.search(r"Duration:\s*(\d{2}):(\d{2}):(\d{2}\.\d+)", stderr)
        self.assertIsNotNone(dur_match, f"Duration missing from ffmpeg output:\n{stderr}")
        hours, mins, secs = int(dur_match.group(1)), int(dur_match.group(2)), float(dur_match.group(3))
        duration_sec = hours * 3600 + mins * 60 + secs
        self.assertAlmostEqual(
            duration_sec,
            EXPECTED_DURATION_SEC,
            delta=0.15,
            msg=f"Expected ~{EXPECTED_DURATION_SEC}s duration, got {duration_sec:.2f}s",
        )

        self.assertEqual(
            info["total_decoded_frames"],
            EXPECTED_TOTAL_FRAMES,
            f"Expected {EXPECTED_TOTAL_FRAMES} decoded frames, got {info['total_decoded_frames']}",
        )

        mid_frames: dict[str, Image.Image] = info["mid_frames"]
        self.assertEqual(tuple(mid_frames.keys()), EXPECTED_SCENE_IDS)
        for sid, frame in mid_frames.items():
            self.assertEqual(
                frame.size,
                EXPECTED_SIZE,
                f"Scene {sid} midpoint frame size {frame.size} != {EXPECTED_SIZE}",
            )

        # Verify no two scenes collapsed onto identical frames across the 48.6s timeline.
        scene_ids = [s.id for s in gen.SCENE_SPECS]
        for i in range(len(scene_ids)):
            for j in range(i + 1, len(scene_ids)):
                id_a, id_b = scene_ids[i], scene_ids[j]
                changed = _changed_pixel_count(mid_frames[id_a], mid_frames[id_b], threshold=15)
                self.assertGreaterEqual(
                    changed,
                    2000,
                    f"Scenes {id_a} and {id_b} look collapsed/identical (changed_px={changed})",
                )

    def test_04_boot_preview_oracles_6a_6b_6c(self) -> None:
        info = self._ensure_decoded_deliverable()
        mid_frames: dict[str, Image.Image] = info["mid_frames"]
        frame_6a = mid_frames["6A"]
        frame_6b = mid_frames["6B"]
        frame_6c = mid_frames["6C"]

        with Image.open(UBUNTU_PNG) as im_u, Image.open(WINDOWS_PNG) as im_w, Image.open(FALLBACK_PNG) as im_f:
            ub_ref = im_u.convert("RGB")
            win_ref = im_w.convert("RGB")
            fb_ref = im_f.convert("RGB")

        # 6A (Ubuntu): left pill region has strong red dominance (R - B) and matches ubuntu.png
        # significantly closer than windows.png or fallback.png.
        r_6a_l, _, b_6a_l = _mean_rgb(frame_6a, LEFT_PILL_BOX)
        r_6a_r, _, b_6a_r = _mean_rgb(frame_6a, RIGHT_PILL_BOX)
        rb_diff_6a_left = r_6a_l - b_6a_l
        rb_diff_6a_right = r_6a_r - b_6a_r
        self.assertGreaterEqual(
            rb_diff_6a_left,
            10.0,
            f"6A left pill lacks expected Red Pill dominance (R-B={rb_diff_6a_left:.2f})",
        )
        self.assertGreater(
            rb_diff_6a_left,
            rb_diff_6a_right + 8.0,
            f"6A left R-B ({rb_diff_6a_left:.2f}) should dominate right R-B ({rb_diff_6a_right:.2f})",
        )

        mad_6a_ub = _mean_abs_diff(frame_6a, ub_ref, ARTWORK_SAFE_BOX)
        mad_6a_win = _mean_abs_diff(frame_6a, win_ref, ARTWORK_SAFE_BOX)
        mad_6a_fb = _mean_abs_diff(frame_6a, fb_ref, ARTWORK_SAFE_BOX)
        self.assertLess(mad_6a_ub, 6.0, f"6A artwork diverges too far from ubuntu.png (MAD={mad_6a_ub:.2f})")
        self.assertLess(
            mad_6a_ub,
            mad_6a_win * 0.45,
            f"6A should match ubuntu.png ({mad_6a_ub:.2f}) much closer than windows.png ({mad_6a_win:.2f})",
        )
        self.assertLess(
            mad_6a_ub,
            mad_6a_fb * 0.65,
            f"6A should match ubuntu.png ({mad_6a_ub:.2f}) closer than fallback.png ({mad_6a_fb:.2f})",
        )

        # 6B (Windows): right pill region has strong cyan/blue dominance (B - R) and matches windows.png.
        r_6b_r, _, b_6b_r = _mean_rgb(frame_6b, RIGHT_PILL_BOX)
        r_6b_l, _, b_6b_l = _mean_rgb(frame_6b, LEFT_PILL_BOX)
        br_diff_6b_right = b_6b_r - r_6b_r
        br_diff_6b_left = b_6b_l - r_6b_l
        self.assertGreaterEqual(
            br_diff_6b_right,
            10.0,
            f"6B right pill lacks expected Blue Pill dominance (B-R={br_diff_6b_right:.2f})",
        )
        self.assertGreater(
            br_diff_6b_right,
            br_diff_6b_left + 8.0,
            f"6B right B-R ({br_diff_6b_right:.2f}) should dominate left B-R ({br_diff_6b_left:.2f})",
        )

        mad_6b_win = _mean_abs_diff(frame_6b, win_ref, ARTWORK_SAFE_BOX)
        mad_6b_ub = _mean_abs_diff(frame_6b, ub_ref, ARTWORK_SAFE_BOX)
        mad_6b_fb = _mean_abs_diff(frame_6b, fb_ref, ARTWORK_SAFE_BOX)
        self.assertLess(mad_6b_win, 6.0, f"6B artwork diverges too far from windows.png (MAD={mad_6b_win:.2f})")
        self.assertLess(
            mad_6b_win,
            mad_6b_ub * 0.45,
            f"6B should match windows.png ({mad_6b_win:.2f}) much closer than ubuntu.png ({mad_6b_ub:.2f})",
        )
        self.assertLess(
            mad_6b_win,
            mad_6b_fb * 0.65,
            f"6B should match windows.png ({mad_6b_win:.2f}) closer than fallback.png ({mad_6b_fb:.2f})",
        )

        # 6C (Extra Entries):
        # (a) Pixels outside theme.txt's boot_menu box match fallback.png
        boot_box, item_rgb, sel_rgb = _parse_fallback_boot_menu(THEME_TXT)
        x0, y0, x1, y1 = boot_box
        self.assertEqual((x0, y0, x1), (384, 324, 1536))
        self.assertAlmostEqual(y1, 885, delta=2)

        outside_regions = (
            (0, 110, x0 - 4, 960),     # Left of boot_menu
            (x1 + 4, 110, 1920, 960),  # Right of boot_menu
            (x0, 110, x1, y0 - 4),     # Above boot_menu (below top HUD)
            (x0, y1 + 4, x1, 960),     # Below boot_menu (above bottom timeout label)
        )
        for region in outside_regions:
            mad_out = _mean_abs_diff(frame_6c, fb_ref, region)
            self.assertLess(
                mad_out,
                5.0,
                f"6C outside region {region} does not match fallback.png (MAD={mad_out:.2f})",
            )

        # (b) Inside boot_menu lacks 6A red glow and 6B blue glow
        left_clipped = (LEFT_PILL_BOX[0], max(LEFT_PILL_BOX[1], y0), LEFT_PILL_BOX[2], min(LEFT_PILL_BOX[3], y1))
        right_clipped = (RIGHT_PILL_BOX[0], max(RIGHT_PILL_BOX[1], y0), RIGHT_PILL_BOX[2], min(RIGHT_PILL_BOX[3], y1))
        r_6c_l, _, b_6c_l = _mean_rgb(frame_6c, left_clipped)
        r_6c_r, _, b_6c_r = _mean_rgb(frame_6c, right_clipped)
        self.assertLess(
            abs(r_6c_l - b_6c_l),
            5.0,
            f"6C left region inside boot_menu still shows color bias (R-B={r_6c_l - b_6c_l:.2f})",
        )
        self.assertLess(
            abs(b_6c_r - r_6c_r),
            5.0,
            f"6C right region inside boot_menu still shows color bias (B-R={b_6c_r - r_6c_r:.2f})",
        )
        self.assertLess(
            r_6c_l - b_6c_l,
            rb_diff_6a_left - 8.0,
            "6C left region should lack 6A active Red Pill glow",
        )
        self.assertLess(
            b_6c_r - r_6c_r,
            br_diff_6b_right - 8.0,
            "6C right region should lack 6B active Blue Pill glow",
        )

        # (c) #72F79A selected text & #C2D8C8 menu item text contrast pixels inside boot_menu
        menu_crop = frame_6c.crop(boot_box)
        menu_luma_mean = ImageStat.Stat(menu_crop.convert("L")).mean[0]
        fb_menu_luma_mean = ImageStat.Stat(fb_ref.crop(boot_box).convert("L")).mean[0]
        self.assertLess(
            menu_luma_mean,
            fb_menu_luma_mean,
            "6C boot_menu should apply a darker readability scrim over fallback.png",
        )

        raw = menu_crop.tobytes()
        sr, sg, sb = sel_rgb   # (114, 247, 154)
        ir, ig, ib = item_rgb  # (194, 216, 200)
        selected_px = 0
        item_px = 0
        for idx in range(0, len(raw), 3):
            r, g, b = raw[idx], raw[idx + 1], raw[idx + 2]
            if (
                r <= sr + 55
                and g >= 175
                and b <= sb + 55
                and (g - r) >= 45
                and (g - b) >= 25
            ):
                selected_px += 1
            if (
                abs(r - ir) <= 50
                and abs(g - ig) <= 50
                and abs(b - ib) <= 50
                and g >= 150
                and g >= r
            ):
                item_px += 1

        self.assertGreaterEqual(
            selected_px,
            80,
            f"6C boot_menu missing #72F79A selected entry contrast pixels (found {selected_px})",
        )
        self.assertGreaterEqual(
            item_px,
            150,
            f"6C boot_menu missing #C2D8C8 menu item contrast pixels (found {item_px})",
        )

    def test_05_r1_sequence_order_and_assets_in_scene_specs(self) -> None:
        gen = _import_generator()
        specs = list(gen.SCENE_SPECS)
        self.assertEqual(tuple(s.id for s in specs), EXPECTED_SCENE_IDS)

        # Timeline continuity & exact total duration/frame budget
        cursor = 0.0
        total_frames = 0
        for s in specs:
            self.assertAlmostEqual(
                float(s.start_sec),
                cursor,
                delta=1e-6,
                msg=f"Scene {s.id} start_sec {s.start_sec} != expected {cursor}",
            )
            self.assertGreater(float(s.duration_sec), 0.0)
            frames = int(round(float(s.duration_sec) * gen.DEFAULT_FPS))
            self.assertAlmostEqual(
                frames / gen.DEFAULT_FPS,
                float(s.duration_sec),
                delta=1e-6,
                msg=f"Scene {s.id} duration {s.duration_sec}s is not an integer multiple of 1/{gen.DEFAULT_FPS}s",
            )
            cursor += float(s.duration_sec)
            total_frames += frames
            for ap in s.asset_paths:
                resolved = REPO_ROOT / ap
                self.assertTrue(resolved.is_file(), f"Scene {s.id} references missing asset: {ap}")

        self.assertAlmostEqual(cursor, EXPECTED_DURATION_SEC, delta=1e-6)
        self.assertEqual(total_frames, EXPECTED_TOTAL_FRAMES)

        # Verify R1 workflow steps appear in exact order across SCENE_SPECS
        def _blob(spec) -> str:
            parts = [spec.title, spec.takeaway, *spec.commands, *spec.outputs, *(p.replace("\\", "/") for p in spec.asset_paths)]
            return "\n".join(parts)

        r1_milestones = [
            ("clone", lambda b: "git clone https://github.com/sanjuxdev/grub-theme-studio.git" in b),
            ("build_and_check", lambda b: ("tools/build_assets.py" in b or "make assets" in b) and "make check" in b),
            ("backup", lambda b: "/etc/default/grub" in b and "/boot/grub/grub.cfg" in b),
            ("install", lambda b: "install.sh" in b and "--theme Matrix-Morpheus-DualBoot" in b),
            ("update_grub_dualboot", lambda b: "update-grub" in b and "Ubuntu" in b and "Windows Boot Manager" in b),
            ("preview_ubuntu", lambda b: "theme/Matrix-Morpheus-DualBoot/icons/ubuntu.png" in b),
            ("preview_windows", lambda b: "theme/Matrix-Morpheus-DualBoot/icons/windows.png" in b),
            ("preview_fallback", lambda b: "theme/Matrix-Morpheus-DualBoot/fallback.png" in b),
            ("rollback", lambda b: "uninstall.sh" in b and "--restore-backup" in b),
        ]

        matched_indices: list[tuple[str, int]] = []
        search_from = 0
        for label, predicate in r1_milestones:
            found_idx = None
            for idx in range(search_from, len(specs)):
                if predicate(_blob(specs[idx])):
                    found_idx = idx
                    break
            self.assertIsNotNone(
                found_idx,
                f"R1 milestone '{label}' not found in order at or after scene index {search_from}",
            )
            matched_indices.append((label, found_idx))
            search_from = found_idx + 1

        indices = [idx for _, idx in matched_indices]
        self.assertEqual(
            indices,
            sorted(indices),
            f"R1 milestones out of chronological order: {matched_indices}",
        )

    def test_06_terminal_wrapping_bounds_and_missing_ffmpeg_error(self) -> None:
        gen = _import_generator()

        # 1. Contract check on wrap_lines_to_width
        mono = _find_monospace_font(22)
        long_lines = [
            "$ sudo ./uninstall.sh --theme Matrix-Morpheus-DualBoot --theme-dir /boot/grub/themes --restore-backup /etc/default/grub.bak.matrix-morpheus-20261212183000",
            "Built DualBoot ubuntu: theme/Matrix-Morpheus-DualBoot/icons/ubuntu.png (1920x1080 RGB, left_y=604..776, right_y=604..787) extra_padding_words_to_force_wrapping_cleanly",
            "short line",
        ]
        wrapped = gen.wrap_lines_to_width(long_lines, mono, TERM_TEXT_MAX_WIDTH)
        self.assertGreater(len(wrapped), len(long_lines), "Long lines were not wrapped")
        for line in wrapped:
            bbox = mono.getbbox(line)
            width = (bbox[2] - bbox[0]) if bbox else 0
            self.assertLessEqual(
                width,
                TERM_TEXT_MAX_WIDTH,
                f"Wrapped line exceeded {TERM_TEXT_MAX_WIDTH}px ({width}px): {line!r}",
            )

        # 2. Black-box pixel bounds check on decoded terminal scenes (1..5, 7):
        #    internal padding strips outside x=188..1732, y=236..852 must contain zero text overflow.
        info = self._ensure_decoded_deliverable()
        mid_frames: dict[str, Image.Image] = info["mid_frames"]
        for sid in TERMINAL_SCENE_IDS:
            frame = mid_frames[sid]
            for strip in TERM_PADDING_STRIPS:
                crop = frame.crop(strip).convert("L")
                _, max_luma = crop.getextrema()
                self.assertLess(
                    max_luma,
                    65,
                    f"Terminal scene {sid} has bright pixel overflow (luma={max_luma}) inside padding strip {strip}",
                )

        # 3. Missing ffmpeg must raise explicit RuntimeError (never TypeError) when fmt='webm'
        with tempfile.TemporaryDirectory(prefix="walkthrough-no-ffmpeg-") as tmp:
            out_webm = Path(tmp) / "missing.webm"
            missing_narration = Path(tmp) / "missing.wav"
            with self.assertRaises(FileNotFoundError):
                gen.generate_walkthrough(out_webm, fmt="webm", narration_path=missing_narration)

            narration = Path(tmp) / "narration.wav"
            narration.write_bytes(b"not-a-real-wav")
            with self.assertRaisesRegex(ValueError, "only for WebM"):
                gen.generate_walkthrough(out_webm, fmt="apng", narration_path=narration)

            with mock.patch.object(gen, "find_ffmpeg", return_value=None):
                with self.assertRaises(RuntimeError) as ctx:
                    gen.generate_walkthrough(out_webm, fmt="webm")
            self.assertIn("ffmpeg", str(ctx.exception).lower())
            self.assertFalse(out_webm.exists())

    def test_07_cli_smoke_apng_manifest_and_keyframes(self) -> None:
        self.assertTrue(GENERATOR_SCRIPT.is_file(), f"Missing generator script: {GENERATOR_SCRIPT}")
        with tempfile.TemporaryDirectory(prefix="walkthrough-smoke-") as tmp:
            tdir = Path(tmp)
            out_apng = tdir / "walkthrough.png"
            manifest_path = tdir / "manifest.json"
            keyframes_dir = tdir / "keyframes"

            proc = subprocess.run(
                [
                    sys.executable,
                    str(GENERATOR_SCRIPT),
                    "--output",
                    str(out_apng),
                    "--format",
                    "apng",
                    "--fps",
                    "4",
                    "--manifest-out",
                    str(manifest_path),
                    "--dump-keyframes-dir",
                    str(keyframes_dir),
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                timeout=120,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"Generator CLI smoke failed (rc={proc.returncode}):\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
            )

            self.assertTrue(out_apng.is_file(), "Smoke APNG output was not created")
            self.assertGreater(out_apng.stat().st_size, 50 * 1024)
            with Image.open(out_apng) as apng:
                self.assertEqual(apng.format, "PNG")
                self.assertEqual(apng.size, EXPECTED_SIZE)
                self.assertTrue(getattr(apng, "is_animated", False), "APNG output is not animated")
                n_frames = getattr(apng, "n_frames", 1)
                self.assertGreater(n_frames, 100)

            self.assertTrue(manifest_path.is_file(), "Manifest JSON was not created")
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["format"], "apng")
            self.assertEqual((manifest["width"], manifest["height"]), EXPECTED_SIZE)
            self.assertEqual(manifest["fps"], 4)
            self.assertEqual(manifest["total_frames"], n_frames)
            self.assertAlmostEqual(float(manifest["duration_sec"]), EXPECTED_DURATION_SEC, delta=0.5)

            scenes = manifest["scenes"]
            self.assertEqual([s["id"] for s in scenes], list(EXPECTED_SCENE_IDS))
            for s in scenes:
                for key in ("id", "start_sec", "end_sec", "midpoint_frame", "commands", "outputs", "asset_paths"):
                    self.assertIn(key, s)

            kf_files = sorted(keyframes_dir.glob("*.png"))
            self.assertEqual(
                len(kf_files),
                len(EXPECTED_SCENE_IDS),
                f"Expected {len(EXPECTED_SCENE_IDS)} keyframe PNGs, found {len(kf_files)}",
            )
            for kf in kf_files:
                with Image.open(kf) as im:
                    self.assertEqual(im.size, EXPECTED_SIZE, f"Keyframe {kf.name} wrong size: {im.size}")

    def test_08_reference_doc_audit(self) -> None:
        self.assertTrue(DESIGN_DOC.is_file(), f"Missing design/reference doc: {DESIGN_DOC}")
        text = DESIGN_DOC.read_text(encoding="utf-8")
        self.assertGreater(len(text.strip()), 500, "Design doc is unexpectedly short")

        for url in REQUIRED_REFERENCE_URLS:
            self.assertIn(
                url,
                text,
                f"Design doc missing required reference URL: {url}",
            )

        for asset_path in REQUIRED_ASSET_PATHS:
            self.assertIn(
                asset_path,
                text,
                f"Design doc missing required repository asset path: {asset_path}",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
