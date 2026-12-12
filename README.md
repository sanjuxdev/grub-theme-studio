# GRUB Theme Studio (`grub-theme-studio`)

A customizable GRUB 2 theme studio and automated asset-building toolkit for multi-OS systems (starting with **Ubuntu** and **Windows** dual-boot), supporting static wallpapers, GIFs, video frame sampling, and selection-switching full-screen themes:

- **`Matrix-Morpheus-DualBoot`** *(default)*: Full-screen 1920x1080 selection-switching theme where both hands stay at the **exact same vertical level** across all states:
  - **Ubuntu (`--class ubuntu`)**: Red Pill (left hand) + Ubuntu logo glow brightly; Blue Pill + Windows logo dim.
  - **Windows (`--class windows`)**: Blue Pill (right hand) + Windows logo glow brightly; Red Pill + Ubuntu logo dim.
  - **Extra entries** (e.g., *Advanced options for Ubuntu*, *UEFI Firmware Settings*): Displays the neutral Morpheus fallback (`fallback.png`, both pills dimmed) with readable entry title text so they remain accessible when arrowing through the menu.
- **`Matrix-Morpheus-Static`**: Standard text-menu GRUB theme with a static 1920×1080 background and optional small class icons.

Both themes only style existing GRUB menu entries—they do not discover operating systems or create boot entries.

## Keyboard Navigation & Extra Entries

Native GRUB 2 key bindings remain active in both themes:
- **`Up` / `Down`**: Move between boot entries (including Ubuntu, Windows, *Advanced options for Ubuntu*, and *UEFI Firmware Settings*).
- **`Enter`**: Boot the highlighted entry or open a submenu.
- **`e`**: Open GRUB's built-in entry editor.
- **`c`**: Open the GRUB command-line console.
- **`Esc`**: Exit a submenu or editor back to the main menu.

For Ubuntu and Windows entries, `Matrix-Morpheus-DualBoot` displays only the full-screen Morpheus artwork (`icons/ubuntu.png` and `icons/windows.png`). Any entry without a matching full-screen icon falls back to `fallback.png` with readable text.

## Compatibility

The theme styles entries that your installed GRUB already has. Boot support depends on firmware mode, GRUB modules, filesystem support, Secure Boot policy, and valid menu entries.

For an Ubuntu + Windows dual-boot setup, Ubuntu's GRUB must already have a working Windows Boot Manager entry (often via `os-prober` depending on Ubuntu/GRUB configuration). This theme does not modify OS detection settings.

For best visual results with `Matrix-Morpheus-DualBoot`, set `GRUB_GFXMODE=1920x1080` in `/etc/default/grub` (matching the 1920x1080 full-screen artwork). On lower-resolution displays where 1920x1080 is unavailable, GRUB falls back to a lower video mode and you can switch to `Matrix-Morpheus-Static` (`--theme Matrix-Morpheus-Static`) for a scalable text menu.

## Build Assets & Automated `preview.gif` Pipeline

Python 3 and Pillow are required for asset generation.

### Build default assets for both themes

```sh
python3 tools/build_assets.py
```

This builds `theme/Matrix-Morpheus-Static/background.png` and generates the level-aligned 1920×1080 RGB PNG states for `theme/Matrix-Morpheus-DualBoot/` (`fallback.png`, `icons/ubuntu.png`, `icons/windows.png`) from `assets/user_reference.jpg`.

### Automatically align & rebrand a local `preview.gif` or custom image

If you have a local `preview.gif` (such as from [Priyank-Adhav/Matrix-Morpheus-GRUB-Theme](https://github.com/Priyank-Adhav/Matrix-Morpheus-GRUB-Theme)) or another Morpheus image where the hands shift vertically or show Arch branding, pass it directly with `--dualboot-source` (or `--preview-gif`):

```sh
python3 tools/build_assets.py --preview-gif /path/to/preview.gif
```

Or pass separate custom Ubuntu and Windows images:

```sh
python3 tools/build_assets.py --ubuntu-image /path/to/ubuntu.png --windows-image /path/to/windows.png
python3 tools/build_assets.py --ubuntu-image /path/to/ubuntu.png --windows-image /path/to/windows.png --neutral-image /path/to/neutral.png
```

No manual coordinate flags are needed: the pipeline automatically selects the clearest frame, detects both hands, aligns them to the exact same vertical level, strips Arch/side logos, and composites the Ubuntu (Red Pill) and Windows (Blue Pill) states at 1920×1080.

### Customize `Matrix-Morpheus-Static`

```sh
python3 tools/build_assets.py --theme Matrix-Morpheus-Static --background /path/to/wallpaper.jpg
python3 tools/build_assets.py --theme Matrix-Morpheus-Static --background /path/to/scene.gif --frame 24
python3 tools/build_assets.py --theme Matrix-Morpheus-Static --video /path/to/clip.mp4 --at 3.5
python3 tools/build_assets.py --theme Matrix-Morpheus-Static --class-image ubuntu=/path/to/ubuntu.png --class-image windows=/path/to/windows.png
```

Video sampling requires `ffmpeg`. GRUB renders still PNGs only and does not play GIFs or videos at boot.

## Build and Check

On Linux with Bash, Make, Python 3, and Pillow:

```sh
make assets
make check
```

`tests/check-theme.sh` validates both `Matrix-Morpheus-Static` and `Matrix-Morpheus-DualBoot` (required assets, `theme.txt` directives, 1920×1080 RGB PNG format, level-hand vertical alignment across all states, and shell script syntax).

## Install & Uninstall on Linux

Review your existing GRUB configuration first. Installation is privileged and modifies `/etc/default/grub` (with an automatic backup).

Install the default **`Matrix-Morpheus-DualBoot`** theme:

```sh
sudo ./install.sh
```

Or select a specific theme with `--theme`:

```sh
sudo ./install.sh --theme Matrix-Morpheus-DualBoot
sudo ./install.sh --theme Matrix-Morpheus-Static
```

For custom GRUB paths or manual config regeneration:

```sh
sudo ./install.sh --theme Matrix-Morpheus-DualBoot --theme-dir /boot/grub2/themes --grub-default /etc/default/grub --skip-regenerate
```

To restore the original `/etc/default/grub` backup and remove the installed theme:

```sh
sudo ./uninstall.sh --theme Matrix-Morpheus-DualBoot --theme-dir /boot/grub/themes --restore-backup /etc/default/grub.bak.matrix-morpheus-TIMESTAMP
```

Then regenerate GRUB configuration using your distribution's documented command (e.g., `sudo update-grub` or `sudo grub-mkconfig -o /boot/grub/grub.cfg`).

## Contributing

Contributions are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) for setup instructions, asset guidelines, and testing requirements.

## License

Licensed under the **Apache License, Version 2.0**. See [LICENSE](LICENSE) for full details.

## Reference

- Visual direction inspired by [Priyank-Adhav/Matrix-Morpheus-GRUB-Theme](https://github.com/Priyank-Adhav/Matrix-Morpheus-GRUB-Theme) ([preview.gif](https://github.com/Priyank-Adhav/Matrix-Morpheus-GRUB-Theme/blob/master/preview.gif)).
- GNU GRUB [Theme file format](https://www.gnu.org/software/grub/manual/grub/html_node/Theme-file-format.html).
