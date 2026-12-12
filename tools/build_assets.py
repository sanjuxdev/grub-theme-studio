#!/usr/bin/env python3
"""Prepare user-selected artwork as GRUB-compatible PNG files."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageOps


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
THEME = ROOT / "theme" / "Matrix-Morpheus-Static"
DUALBOOT_THEME = ROOT / "theme" / "Matrix-Morpheus-DualBoot"
SIZE = (1920, 1080)
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dualboot_pipeline import (  # noqa: E402
    generate_dualboot_theme_assets,
    measure_hand_vertical_levels,
    process_dualboot_pair,
    process_dualboot_source,
)


def raster_source(source: Path, temporary_directory: Path) -> Path:
    if source.suffix.lower() != ".svg":
        return source
    for executable in ("magick", "convert"):
        command = shutil.which(executable)
        if not command:
            continue
        version = subprocess.run(
            [command, "-version"], capture_output=True, text=True, check=False
        )
        if "ImageMagick" not in version.stdout:
            continue
        rendered = temporary_directory / "source.png"
        subprocess.run(
            [command, str(source), "-define", "png:color-type=2", str(rendered)],
            check=True,
            capture_output=True,
        )
        return rendered
    raise RuntimeError("SVG input needs ImageMagick (magick or convert).")


def png_rgb(source: Path, target: Path, frame: int, size: tuple[int, int] = SIZE) -> None:
    with tempfile.TemporaryDirectory(prefix="matrix-grub-assets-") as temporary:
        input_path = raster_source(source, Path(temporary))
        with Image.open(input_path) as image:
            if getattr(image, "is_animated", False):
                if frame >= getattr(image, "n_frames", 1):
                    raise ValueError(
                        f"Frame {frame} is outside the image's {image.n_frames} frames."
                    )
                image.seek(frame)
            rendered = ImageOps.fit(
                image.convert("RGB"), size, method=Image.Resampling.LANCZOS
            )
            target.parent.mkdir(parents=True, exist_ok=True)
            rendered.save(target, format="PNG", optimize=True)


def extract_video_frame(source: Path, target: Path, seconds: float) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError(
            "Video input needs ffmpeg. Install ffmpeg, then rerun the build."
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        str(seconds),
        "-i",
        str(source),
        "-frames:v",
        "1",
        "-y",
        str(target),
    ]
    subprocess.run(command, check=True)
    png_rgb(target, target.with_suffix(".normalized.png"), 0)
    target.with_suffix(".normalized.png").replace(target)


def parse_class_image(value: str) -> tuple[str, Path]:
    if "=" not in value:
        raise argparse.ArgumentTypeError("Use CLASS=IMAGE_PATH for class artwork.")
    class_name, path = value.split("=", 1)
    if not re.fullmatch(r"[A-Za-z0-9_-]+", class_name):
        raise argparse.ArgumentTypeError(
            "Class names may contain only letters, digits, underscores, and hyphens."
        )
    return class_name, Path(path).expanduser().resolve()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert user artwork into PNG assets for the GRUB theme."
    )
    parser.add_argument(
        "--background",
        type=Path,
        help="image or GIF to use as the static desktop background",
    )
    parser.add_argument(
        "--frame",
        type=int,
        default=0,
        help="GIF frame to export (default: 0; GRUB displays only one frame)",
    )
    parser.add_argument(
        "--video",
        type=Path,
        help="video to sample as one static background frame; needs ffmpeg",
    )
    parser.add_argument(
        "--at",
        type=float,
        default=0.0,
        help="video timestamp in seconds for the still frame (default: 0)",
    )
    parser.add_argument(
        "--theme",
        choices=("all", "Matrix-Morpheus-DualBoot", "Matrix-Morpheus-Static"),
        default=None,
        help="which theme's assets to build (default: all)",
    )
    parser.add_argument(
        "--dualboot-source",
        "--preview-gif",
        dest="dualboot_source",
        type=Path,
        help="local preview.gif or custom image to automatically align hands and brand for Ubuntu/Windows",
    )
    parser.add_argument(
        "--ubuntu-image",
        type=Path,
        help="custom image for Ubuntu (Red Pill) state, paired with --windows-image",
    )
    parser.add_argument(
        "--windows-image",
        type=Path,
        help="custom image for Windows (Blue Pill) state, paired with --ubuntu-image",
    )
    parser.add_argument(
        "--neutral-image",
        type=Path,
        help="optional custom image for neutral fallback state, paired with --ubuntu-image and --windows-image",
    )
    parser.add_argument(
        "--output-dir",
        "--dualboot-dir",
        dest="output_dir",
        type=Path,
        default=None,
        help="optional output theme directory override",
    )
    parser.add_argument(
        "--class-image",
        action="append",
        type=parse_class_image,
        default=[],
        metavar="CLASS=PATH",
        help="optional small menu icon for a GRUB entry class; repeatable",
    )
    args = parser.parse_args()

    if args.frame < 0 or args.at < 0:
        parser.error("--frame and --at must be zero or greater")
    if args.background and args.video:
        parser.error("Choose either --background or --video")
    if bool(args.ubuntu_image) != bool(args.windows_image):
        parser.error("Pass both --ubuntu-image and --windows-image together")
    if args.neutral_image and not (args.ubuntu_image and args.windows_image):
        parser.error("--neutral-image requires --ubuntu-image and --windows-image")
    if args.dualboot_source and args.ubuntu_image:
        parser.error("Choose either --preview-gif/--dualboot-source or --ubuntu-image/--windows-image")
    if (args.dualboot_source or args.ubuntu_image or args.windows_image) and (
        args.background or args.video or args.class_image
    ):
        parser.error("Cannot combine DualBoot source flags with --background, --video, or --class-image")

    has_dualboot_inputs = bool(args.dualboot_source or args.ubuntu_image)
    has_static_inputs = bool(args.background or args.video or args.class_image)

    target_theme = args.theme
    if target_theme is None:
        if has_dualboot_inputs and not has_static_inputs:
            target_theme = "Matrix-Morpheus-DualBoot"
        elif has_static_inputs and not has_dualboot_inputs:
            target_theme = "Matrix-Morpheus-Static"
        else:
            target_theme = "all"

    build_static = target_theme in ("all", "Matrix-Morpheus-Static")
    build_dualboot = target_theme in ("all", "Matrix-Morpheus-DualBoot")

    try:
        if build_static:
            static_dir = (
                args.output_dir.expanduser().resolve()
                if (args.output_dir and target_theme == "Matrix-Morpheus-Static")
                else THEME
            )
            background = static_dir / "background.png"
            if args.video:
                extract_video_frame(args.video.expanduser().resolve(), background, args.at)
            elif args.background:
                png_rgb(args.background.expanduser().resolve(), background, args.frame)
            elif (ASSETS / "background.png").is_file():
                png_rgb(ASSETS / "background.png", background, 0)
            elif (static_dir / "background.png").is_file():
                pass
            else:
                raise FileNotFoundError(
                    "No default PNG is available. Pass --background IMAGE_PATH."
                )

            icons = static_dir / "icons"
            icons.mkdir(parents=True, exist_ok=True)
            for class_name, image_path in args.class_image:
                png_rgb(image_path, icons / f"{class_name}.png", 0, (96, 96))

            with background.open("rb") as image_file:
                if image_file.read(8) != PNG_SIGNATURE:
                    raise ValueError(f"Generated background is not a PNG: {background}")
            print(f"Built static background: {background}")
            if args.video:
                print("Video input was sampled to one still frame; GRUB will not play it.")
            elif args.background and args.background.suffix.lower() == ".gif":
                print("GIF input was sampled to one still frame; GRUB will not animate it.")
            if args.class_image:
                print(f"Built {len(args.class_image)} class icon(s) in {icons}")

        if build_dualboot:
            dualboot_dir = (
                args.output_dir.expanduser().resolve()
                if args.output_dir
                else DUALBOOT_THEME
            )
            if args.dualboot_source:
                outputs = process_dualboot_source(
                    args.dualboot_source.expanduser().resolve(),
                    dualboot_dir,
                    size=SIZE,
                )
            elif args.ubuntu_image and args.windows_image:
                outputs = process_dualboot_pair(
                    args.ubuntu_image.expanduser().resolve(),
                    args.windows_image.expanduser().resolve(),
                    dualboot_dir,
                    size=SIZE,
                    neutral_source=args.neutral_image.expanduser().resolve()
                    if args.neutral_image
                    else None,
                )
            else:
                outputs = generate_dualboot_theme_assets(dualboot_dir)

            for state_name, out_path in outputs.items():
                with Image.open(out_path) as rendered:
                    hands = measure_hand_vertical_levels(rendered)
                    print(
                        f"Built DualBoot {state_name}: {out_path} "
                        f"({rendered.size[0]}x{rendered.size[1]} {rendered.mode}, "
                        f"left_y={hands[0][0]}..{hands[0][1]}, right_y={hands[1][0]}..{hands[1][1]})"
                    )
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"Asset build failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
