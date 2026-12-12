# GRUB Theme Studio (`grub-theme-studio`)

A customizable **GRUB 2** theme studio and automated asset pipeline for multi-OS systems (built for **Ubuntu + Windows** dual-boot and adaptable to any OS, static wallpaper, GIF, or video frame).

## Included Themes

| Theme | Style | Best For | Files |
| :--- | :--- | :--- | :--- |
| **`Matrix-Morpheus-DualBoot`** *(default)* | Full-screen 1920x1080 selection-switching artwork (level-aligned hands: Red Pill = Ubuntu, Blue Pill = Windows) | Ubuntu + Windows dual-boot at 1920x1080 | `theme.txt`, `fallback.png`, `icons/ubuntu.png`, `icons/windows.png` |
| **`Matrix-Morpheus-Static`** | Classic readable text menu over a custom static 1920x1080 background with optional 32x32 class icons | Any OS, custom wallpapers, video frames, or lower-resolution displays | `theme.txt`, `background.png`, optional `icons/` |

> **Note:** Both themes only style existing GRUB menu entries—they do not discover operating systems or create boot entries.

---

## Quick Install (One-Line Command on Ubuntu)

Run this on **Ubuntu** to clone and install **`Matrix-Morpheus-DualBoot`** (keeps `~/grub-theme-studio` so `uninstall.sh` is ready if you ever want to roll back):

```sh
git clone --depth 1 https://github.com/sanjuxdev/grub-theme-studio.git ~/grub-theme-studio && cd ~/grub-theme-studio && sudo ./install.sh --theme Matrix-Morpheus-DualBoot
```

Or install from `/tmp` and clean up automatically:

```sh
git clone --depth 1 https://github.com/sanjuxdev/grub-theme-studio.git /tmp/grub-theme-studio && sudo /tmp/grub-theme-studio/install.sh --theme Matrix-Morpheus-DualBoot && rm -rf /tmp/grub-theme-studio
```

To install **`Matrix-Morpheus-Static`** instead, replace `Matrix-Morpheus-DualBoot` with `Matrix-Morpheus-Static`.

---

## Keyboard Controls & Bootloader Settings

`Matrix-Morpheus-DualBoot` keeps the boot screen completely clean (no countdown or key-hint text at the bottom for Ubuntu and Windows entries).

- **Select OS / Pill**:
  - **Default GRUB keys**: **`Up` / `Down`** arrows to switch entries and **`Enter`** to boot.
  - **Optional `A` / `D` hotkeys**: Press **`A`** for the **Red Pill (Left Hand — Ubuntu)** or **`D`** for the **Blue Pill (Right Hand — Windows)** by adding `--hotkey=a` (Ubuntu entry) and `--hotkey=d` (Windows entry) in `/etc/grub.d/` and running `sudo update-grub`.
- **View All Bootloader Settings & Extra Entries**:
  - **`Down`** (past Ubuntu and Windows): Opens extra entries (_Advanced options for Ubuntu_, _UEFI Firmware Settings_) over `fallback.png` with a readable text menu.
  - **`e`**: Inspect or edit the selected entry's boot parameters.
  - **`c`**: Open the full GRUB command-line console.
  - **`Esc`**: Exit a submenu or editor back to the main menu.

---

## Compatibility & Display Setup

- For an Ubuntu + Windows dual-boot machine, Ubuntu's GRUB must already list a working **Windows Boot Manager** entry (e.g., via `os-prober` if required by your Ubuntu version).
- For best visual results with `Matrix-Morpheus-DualBoot`, set `GRUB_GFXMODE=1920x1080` in `/etc/default/grub`. On lower-resolution displays where 1920x1080 is unavailable, GRUB falls back to a lower video mode and you can use `--theme Matrix-Morpheus-Static`.

---

## Customize Artwork (`tools/build_assets.py`)

Requires Python 3 and `Pillow` (`ffmpeg` is optional for `--video` frame sampling).

### 1. Build Default Assets

```sh
python3 tools/build_assets.py
```

Generates 1920x1080 non-interlaced RGB PNGs for `theme/Matrix-Morpheus-DualBoot/` from `assets/user_reference.jpg` with both hands aligned to the exact same vertical level.

### 2. Align & Rebrand a Local `preview.gif` or Custom Images

Automatically extract frames, detect hands, align both hands to the same vertical level, and apply Ubuntu (Red Pill) / Windows (Blue Pill) branding—with **no manual coordinate flags**:

```sh
python3 tools/build_assets.py --preview-gif /path/to/preview.gif
```

Or supply separate custom images:

```sh
python3 tools/build_assets.py --ubuntu-image /path/to/ubuntu.png --windows-image /path/to/windows.png
python3 tools/build_assets.py --ubuntu-image /path/to/ubuntu.png --windows-image /path/to/windows.png --neutral-image /path/to/neutral.png
```

### 3. Customize `Matrix-Morpheus-Static`

```sh
python3 tools/build_assets.py --theme Matrix-Morpheus-Static --background /path/to/wallpaper.jpg
python3 tools/build_assets.py --theme Matrix-Morpheus-Static --background /path/to/scene.gif --frame 24
python3 tools/build_assets.py --theme Matrix-Morpheus-Static --video /path/to/clip.mp4 --at 3.5
python3 tools/build_assets.py --theme Matrix-Morpheus-Static --class-image ubuntu=/path/to/ubuntu.png --class-image windows=/path/to/windows.png
```

> GRUB renders still PNGs only and does not play GIFs or videos at boot.

---

## Manual Install, Verification & Rollback

### Verify Before Installing

On Linux (`bash`, `make`, `python3`, `Pillow`):

```sh
make assets
make check
```

Or run the cross-platform E2E suite:

```sh
python3 -B -m tests.e2e.run_e2e --tier all
```

### Install with Custom Paths

```sh
sudo ./install.sh --theme Matrix-Morpheus-DualBoot
sudo ./install.sh --theme Matrix-Morpheus-Static --theme-dir /boot/grub2/themes --grub-default /etc/default/grub --skip-regenerate
```

`install.sh` automatically backs up `/etc/default/grub` to `/etc/default/grub.bak.matrix-morpheus-TIMESTAMP`, copies the selected theme, sets `GRUB_THEME`, and runs `update-grub` (unless `--skip-regenerate` is passed).

### Rollback / Uninstall

Restore your exact pre-install `/etc/default/grub` backup and remove the theme:

```sh
sudo ./uninstall.sh --theme Matrix-Morpheus-DualBoot --theme-dir /boot/grub/themes --restore-backup /etc/default/grub.bak.matrix-morpheus-TIMESTAMP
sudo update-grub
```

---

## Contributing & License

- Contributions are welcome—see [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines and PR checks.
- Licensed under the **Apache License, Version 2.0**—see [LICENSE](LICENSE).

## Reference

- Visual direction inspired by [Priyank-Adhav/Matrix-Morpheus-GRUB-Theme](https://github.com/Priyank-Adhav/Matrix-Morpheus-GRUB-Theme) ([preview.gif](https://github.com/Priyank-Adhav/Matrix-Morpheus-GRUB-Theme/blob/master/preview.gif)).
- GNU GRUB [Theme file format](https://www.gnu.org/software/grub/manual/grub/html_node/Theme-file-format.html).
