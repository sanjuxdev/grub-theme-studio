# Contributing to GRUB Theme Studio

Thank you for your interest in contributing to **grub-theme-studio**!

## Ways to Contribute

- **New OS class icons & dual-boot presets**: Add support or artwork for additional Linux distributions, BSDs, or boot entries.
- **New themes**: Add static, selection-switching, or video-sampled GRUB 2 themes under `theme/`.
- **Asset pipeline improvements**: Enhance [tools/build_assets.py](tools/build_assets.py) or [tools/dualboot_pipeline.py](tools/dualboot_pipeline.py) for additional resolutions, aspect ratios, or media formats.
- **Documentation & testing**: Improve [README.md](README.md), [tests/check-theme.sh](tests/check-theme.sh), or [tests/e2e/run_e2e.py](tests/e2e/run_e2e.py).

## Development Setup

1. Fork and clone the repository:
   ```sh
   git clone https://github.com/sanjuxdev/grub-theme-studio.git
   cd grub-theme-studio
   ```
2. Install prerequisites:
   - Python 3.10+ with `Pillow`
   - `bash` and `make` (for Linux theme/shell checks)
   - `ffmpeg` (optional, for `--video` frame sampling)
   - ImageMagick (optional, for `.svg` inputs)

## Asset & Theme Guidelines

- All GRUB 2 PNG assets must be **non-interlaced 8-bit RGB PNGs** (`1920x1080` by default for full-screen themes).
- Do **not** bundle third-party copyrighted artwork without a compatible open-source license.
- Keep native GRUB 2 keyboard navigation (`Up`/`Down`, `Enter`, `e`, `c`, `Esc`) and extra-entry fallback behavior intact.
- Shell scripts (`install.sh`, `uninstall.sh`, `tests/check-theme.sh`, `tools/build-assets.sh`) must use **LF** line endings and `set -euo pipefail`.

## Running Checks Before Opening a PR

1. Rebuild theme assets:
   ```sh
   python3 tools/build_assets.py
   ```
2. Run the full E2E test suite:
   ```sh
   python3 -B -m tests.e2e.run_e2e --tier all
   ```
3. On Linux, also run the shell and theme smoke checks:
   ```sh
   make check
   ```

## Pull Request Process

1. Create a feature branch from `main`.
2. Keep changes focused and document any new CLI flags or theme options in [README.md](README.md).
3. Ensure all automated tests pass without mutating unrelated theme files.
4. By submitting a pull request, you agree that your contributions will be licensed under the **Apache License 2.0** (see [LICENSE](LICENSE)).
