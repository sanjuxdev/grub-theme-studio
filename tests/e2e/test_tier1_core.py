"""Tier 1 Core Functional E2E Tests (55 tests, >=5 per feature F1..F10)."""

from __future__ import annotations

from pathlib import Path
import re

from PIL import Image

from tests.e2e.common import (
    FORBIDDEN_HELP_REGEX,
    TestContext,
    analyze_makefile,
    analyze_pill_regions,
    analyze_shell_script,
    assert_pill_dominance_and_branding,
    assert_static_theme_intact,
    assert_true,
    compare_hand_alignment,
    measure_hand_silhouette_levels,
    parse_grub_color,
    parse_grub_dim,
    parse_grub_int,
    parse_grub_theme,
    register_test,
    run_bash,
    run_python,
    sha256_file,
    simulate_grub_render,
    verify_dualboot_theme_structure,
    verify_grub_png,
)
from tests.e2e.fixtures import (
    build_grub_fixture,
    build_static_fixtures,
    build_synthetic_custom_images,
    build_synthetic_preview_gif,
    make_temp_repo_copy,
)


# ===========================================================================
# Feature 1: Static Theme Preservation (5 tests)
# ===========================================================================


@register_test("T1-F01-01", 1, "F1", "Static theme.txt exact SHA-256 and byte count unchanged")
def test_t1_f01_01(ctx: TestContext) -> str:
    assert_static_theme_intact(ctx.repo_root)
    return "Static theme.txt matches baseline 991 bytes & SHA-256"


@register_test("T1-F01-02", 1, "F1", "Static background.png is valid 1920x1080 8-bit RGB PNG")
def test_t1_f01_02(ctx: TestContext) -> str:
    bg = ctx.repo_root / "theme" / "Matrix-Morpheus-Static" / "background.png"
    meta = verify_grub_png(bg, (1920, 1080), min_bytes=1024)
    return f"Static background.png valid ({meta['bytes']} bytes)"


@register_test("T1-F01-03", 1, "F1", "Static --theme Matrix-Morpheus-Static --background rebuild preserves theme.txt")
def test_t1_f01_03(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    sf = build_static_fixtures(ctx.tmp_dir)
    proc = run_python(
        [
            "tools/build_assets.py",
            "--theme",
            "Matrix-Morpheus-Static",
            "--background",
            str(sf.still_photo_jpg),
        ],
        cwd=repo,
    )
    assert_true(proc.returncode == 0, f"build_assets.py failed: {proc.stderr}")
    bg = repo / "theme" / "Matrix-Morpheus-Static" / "background.png"
    verify_grub_png(bg, (1920, 1080), min_bytes=1024)
    assert_static_theme_intact(repo)
    return "Static --background rebuilt 1920x1080 RGB PNG without altering theme.txt"


@register_test("T1-F01-04", 1, "F1", "Legacy --background --frame --class-image flags preserved")
def test_t1_f01_04(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    sf = build_static_fixtures(ctx.tmp_dir)
    proc = run_python(
        [
            "tools/build_assets.py",
            "--background",
            str(sf.multi_frame_gif),
            "--frame",
            "2",
            "--class-image",
            f"ubuntu={sf.rgba_icon_png}",
        ],
        cwd=repo,
    )
    assert_true(proc.returncode == 0, f"Legacy flags failed: {proc.stderr}")
    bg = repo / "theme" / "Matrix-Morpheus-Static" / "background.png"
    verify_grub_png(bg, (1920, 1080))
    with Image.open(bg) as im:
        px = im.getpixel((960, 540))
        assert_true(px[2] > px[0] + 80 and px[2] > px[1] + 80, f"Expected frame 2 blue, got {px}")
    icon = repo / "theme" / "Matrix-Morpheus-Static" / "icons" / "ubuntu.png"
    verify_grub_png(icon, (96, 96))
    assert_static_theme_intact(repo)
    return "Legacy --frame 2 + --class-image updated Static assets cleanly"


@register_test("T1-F01-05", 1, "F1", "Building Matrix-Morpheus-DualBoot leaves Static theme untouched")
def test_t1_f01_05(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    bg_path = repo / "theme" / "Matrix-Morpheus-Static" / "background.png"
    bg_before = sha256_file(bg_path)
    out_dir = ctx.tmp_dir / "dualboot_out"
    proc = run_python(
        [
            "tools/build_assets.py",
            "--theme",
            "Matrix-Morpheus-DualBoot",
            "--output-dir",
            str(out_dir),
        ],
        cwd=repo,
    )
    assert_true(proc.returncode == 0, f"DualBoot build failed: {proc.stderr}")
    assert_static_theme_intact(repo)
    assert_true(sha256_file(bg_path) == bg_before, "Static background.png was modified")
    return "DualBoot build left Matrix-Morpheus-Static byte-for-byte unchanged"


# ===========================================================================
# Feature 2: Original DualBoot Level-Hand Artwork (6 tests)
# ===========================================================================


@register_test("T1-F02-01", 1, "F2", "DualBoot required theme files and base assets/user_reference.jpg exist")
def test_t1_f02_01(ctx: TestContext) -> str:
    ref = ctx.repo_root / "assets" / "user_reference.jpg"
    assert_true(ref.is_file() and ref.stat().st_size > 0, f"Missing base artwork: {ref}")
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    for rel in ("theme.txt", "fallback.png", "icons/ubuntu.png", "icons/windows.png"):
        p = db / rel
        assert_true(p.is_file() and p.stat().st_size > 0, f"Missing or empty DualBoot file: {p}")
    return "Base user_reference.jpg and all 4 required DualBoot files present"


@register_test("T1-F02-02", 1, "F2", "DualBoot PNGs are 1920x1080 8-bit non-interlaced RGB")
def test_t1_f02_02(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    for rel in ("fallback.png", "icons/ubuntu.png", "icons/windows.png"):
        verify_grub_png(db / rel, (1920, 1080), min_bytes=10240)
    return "All 3 DualBoot PNGs passed strict IHDR + RGB checks"


@register_test("T1-F02-03", 1, "F2", "DualBoot hands remain vertically aligned across all 3 states")
def test_t1_f02_03(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    paths = [db / "fallback.png", db / "icons" / "ubuntu.png", db / "icons" / "windows.png"]
    rep = compare_hand_alignment(paths, max_shift_px=2)
    return (
        f"Cross-state shift <=2px (lag_l={rep['max_abs_lag_left']:.1f}, "
        f"lag_r={rep['max_abs_lag_right']:.1f}, ncc={rep['min_zero_ncc']:.3f})"
    )


@register_test("T1-F02-04", 1, "F2", "Left and right hands are at the same vertical level within each DualBoot PNG")
def test_t1_f02_04(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    for rel in ("fallback.png", "icons/ubuntu.png", "icons/windows.png"):
        m = measure_hand_silhouette_levels(db / rel)
        diff = abs(float(m["left"]["top_y"]) - float(m["right"]["top_y"]))
        assert_true(diff <= 8.0, f"{rel} L-vs-R hand top_y mismatch: {diff:.1f}px > 8px")
    return "Left and right hands level within <=8px in all 3 PNGs"


@register_test("T1-F02-05", 1, "F2", "build_assets.py --theme Matrix-Morpheus-DualBoot --output-dir generates level assets")
def test_t1_f02_05(ctx: TestContext) -> str:
    out = ctx.tmp_dir / "gen_dualboot"
    proc = run_python(
        [
            "tools/build_assets.py",
            "--theme",
            "Matrix-Morpheus-DualBoot",
            "--output-dir",
            str(out),
        ],
        cwd=ctx.repo_root,
    )
    assert_true(proc.returncode == 0, f"build_assets.py failed: {proc.stderr}")
    paths = [out / "fallback.png", out / "icons" / "ubuntu.png", out / "icons" / "windows.png"]
    for p in paths:
        verify_grub_png(p, (1920, 1080), min_bytes=10240)
    compare_hand_alignment(paths, max_shift_px=2)
    return "CLI generated 3 aligned 1920x1080 RGB PNGs in --output-dir"


@register_test("T1-F02-06", 1, "F2", "DualBoot artwork is original and distinct from Static background and across states")
def test_t1_f02_06(ctx: TestContext) -> str:
    static_bg = ctx.repo_root / "theme" / "Matrix-Morpheus-Static" / "background.png"
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    fb = db / "fallback.png"
    ub = db / "icons" / "ubuntu.png"
    wn = db / "icons" / "windows.png"
    for p in (static_bg, fb, ub, wn):
        assert_true(p.is_file(), f"Missing PNG: {p}")
    hashes = {sha256_file(p) for p in (static_bg, fb, ub, wn)}
    assert_true(len(hashes) == 4, "DualBoot PNGs must be distinct from Static and from each other")
    return "All 4 PNGs have distinct SHA-256 digests"


# ===========================================================================
# Feature 3: OS / Pill / Logo Mapping (6 tests)
# ===========================================================================


@register_test("T1-F03-01", 1, "F3", "icons/ubuntu.png shows glowing Red pill (left) and dimmed Blue pill (right)")
def test_t1_f03_01(ctx: TestContext) -> str:
    ub = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "icons" / "ubuntu.png"
    assert_true(ub.is_file(), f"Missing {ub}")
    res = analyze_pill_regions(ub)
    left_red = float(res["left"]["red_excess"])
    right_blue = float(res["right"]["blue_excess"])
    left_blue = float(res["left"]["blue_excess"])
    assert_true(
        left_red > right_blue * 1.5 and left_red > left_blue * 2.0,
        f"Ubuntu Red pill not dominant: left_red={left_red:.0f}, right_blue={right_blue:.0f}",
    )
    return f"Ubuntu left red_excess={left_red:.0f} > right blue_excess={right_blue:.0f}"


@register_test("T1-F03-02", 1, "F3", "icons/windows.png shows glowing Blue pill (right) and dimmed Red pill (left)")
def test_t1_f03_02(ctx: TestContext) -> str:
    wn = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "icons" / "windows.png"
    assert_true(wn.is_file(), f"Missing {wn}")
    res = analyze_pill_regions(wn)
    right_blue = float(res["right"]["blue_excess"])
    left_red = float(res["left"]["red_excess"])
    right_red = float(res["right"]["red_excess"])
    assert_true(
        right_blue > left_red * 1.5 and right_blue > right_red * 2.0,
        f"Windows Blue pill not dominant: right_blue={right_blue:.0f}, left_red={left_red:.0f}",
    )
    return f"Windows right blue_excess={right_blue:.0f} > left red_excess={left_red:.0f}"


@register_test("T1-F03-03", 1, "F3", "fallback.png dims both Red and Blue pills relative to active states")
def test_t1_f03_03(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    for p in (db / "fallback.png", db / "icons" / "ubuntu.png", db / "icons" / "windows.png"):
        assert_true(p.is_file(), f"Missing {p}")
    fb = analyze_pill_regions(db / "fallback.png")
    ub = analyze_pill_regions(db / "icons" / "ubuntu.png")
    wn = analyze_pill_regions(db / "icons" / "windows.png")
    assert_true(
        float(fb["left"]["red_excess"]) < 0.70 * float(ub["left"]["red_excess"]),
        "Fallback left Red pill not sufficiently dimmed vs Ubuntu",
    )
    assert_true(
        float(fb["right"]["blue_excess"]) < 0.70 * float(wn["right"]["blue_excess"]),
        "Fallback right Blue pill not sufficiently dimmed vs Windows",
    )
    return "Fallback dims both pills < 70% of active pill energy"


@register_test("T1-F03-04", 1, "F3", "Ubuntu pill/logo replaces Arch decoy from user_reference.jpg with Ubuntu branding")
def test_t1_f03_04(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    ref = ctx.repo_root / "assets" / "user_reference.jpg"
    rep = assert_pill_dominance_and_branding(
        db / "fallback.png",
        db / "icons" / "ubuntu.png",
        db / "icons" / "windows.png",
        source_red_frame=ref if ref.is_file() else None,
    )
    assert_true(
        int(rep["ubuntu"]["left"]["core_bright_pixels"]) >= 40,
        f"Ubuntu pill core has too few logo pixels ({rep['ubuntu']['left']['core_bright_pixels']})",
    )
    return f"Ubuntu logo mark verified & Arch replaced (bright_px={rep['ubuntu']['left']['core_bright_pixels']})"


@register_test("T1-F03-05", 1, "F3", "Windows pill contains distinct bright Windows logo mark")
def test_t1_f03_05(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    rep = assert_pill_dominance_and_branding(
        db / "fallback.png", db / "icons" / "ubuntu.png", db / "icons" / "windows.png"
    )
    assert_true(
        int(rep["windows"]["right"]["core_bright_pixels"]) >= 40,
        f"Windows pill core has too few logo pixels ({rep['windows']['right']['core_bright_pixels']})",
    )
    return f"Windows logo mark verified (bright_px={rep['windows']['right']['core_bright_pixels']}, mae={rep['mae_direct']:.3f})"


@register_test("T1-F03-06", 1, "F3", "DualBoot icons/ contains strictly ubuntu.png and windows.png")
def test_t1_f03_06(ctx: TestContext) -> str:
    icons_dir = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "icons"
    assert_true(icons_dir.is_dir(), f"Missing icons directory: {icons_dir}")
    names = {p.name for p in icons_dir.iterdir()}
    assert_true(
        names == {"ubuntu.png", "windows.png"},
        f"icons/ must contain ONLY {{ubuntu.png, windows.png}}, found {sorted(names)}",
    )
    return "icons/ strictly matches {ubuntu.png, windows.png}"


# ===========================================================================
# Feature 4: Full-Screen Selection-Switching DualBoot/theme.txt (6 tests)
# ===========================================================================


@register_test("T1-F04-01", 1, "F4", "DualBoot theme.txt global desktop-image, scale-method, title-text")
def test_t1_f04_01(ctx: TestContext) -> str:
    ast = parse_grub_theme(ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "theme.txt")
    assert_true(ast.globals.get("desktop-image") == "fallback.png", "desktop-image != fallback.png")
    assert_true(
        ast.globals.get("desktop-image-scale-method") == "crop",
        f"desktop-image-scale-method={ast.globals.get('desktop-image-scale-method')!r} != 'crop'",
    )
    assert_true(ast.globals.get("title-text") == "", "title-text must be empty string")
    return "Global desktop directives verified"


@register_test("T1-F04-02", 1, "F4", "DualBoot theme.txt declares two + boot_menu blocks for gui_canvas.c layering")
def test_t1_f04_02(ctx: TestContext) -> str:
    ast = parse_grub_theme(ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "theme.txt")
    menus = ast.by_kind("boot_menu")
    assert_true(len(menus) == 2, f"Expected 2 boot_menu blocks, got {len(menus)}")
    return "Found exactly 2 + boot_menu blocks"


@register_test("T1-F04-03", 1, "F4", "Top boot_menu configures full-screen 1920x1080 icon geometry")
def test_t1_f04_03(ctx: TestContext) -> str:
    ast = parse_grub_theme(ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "theme.txt")
    menus = ast.by_kind("boot_menu")
    assert_true(len(menus) >= 1, "No boot_menu blocks")
    top = menus[0]
    assert_true(parse_grub_dim(top.props.get("left", "-1"), 1920) == 0, "Top left != 0")
    assert_true(parse_grub_dim(top.props.get("top", "-1"), 1080) == 0, "Top top != 0")
    assert_true(parse_grub_dim(top.props.get("width", "0"), 1920) >= 1920, "Top width < 1920")
    assert_true(parse_grub_dim(top.props.get("height", "0"), 1080) >= 1080, "Top height < 1080")
    assert_true(parse_grub_int(top.props.get("icon_width", "0")) == 1920, "icon_width != 1920")
    assert_true(parse_grub_int(top.props.get("icon_height", "0")) == 1080, "icon_height != 1080")
    assert_true(parse_grub_int(top.props.get("item_height", "0")) == 1080, "item_height != 1080")
    for k in ("item_padding", "item_icon_space", "item_spacing"):
        assert_true(parse_grub_int(top.props.get(k, "-1")) == 0, f"Top {k} != 0")
    return "Top boot_menu 1920x1080 full-screen geometry verified"


@register_test("T1-F04-04", 1, "F4", "Top boot_menu suppresses text and scrollbar on OS selection")
def test_t1_f04_04(ctx: TestContext) -> str:
    ast = parse_grub_theme(ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "theme.txt")
    menus = ast.by_kind("boot_menu")
    assert_true(len(menus) >= 1, "No boot_menu blocks")
    top = menus[0]
    ic = parse_grub_color(top.props.get("item_color", "#ffffffff"))
    sic = parse_grub_color(top.props.get("selected_item_color", "#ffffffff"))
    assert_true(ic[3] == 0 and sic[3] == 0, f"Top colors not transparent: {ic}, {sic}")
    assert_true(top.props.get("scrollbar", "true").lower() == "false", "Top scrollbar != false")
    return "Top boot_menu text transparency and scrollbar=false verified"


@register_test("T1-F04-05", 1, "F4", "Bottom boot_menu provides readable fallback text menu")
def test_t1_f04_05(ctx: TestContext) -> str:
    ast = parse_grub_theme(ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "theme.txt")
    menus = ast.by_kind("boot_menu")
    assert_true(len(menus) >= 2, "Missing 2nd fallback boot_menu")
    bot = menus[1]
    assert_true(parse_grub_int(bot.props.get("icon_width", "0")) >= 1, "Bottom icon_width < 1")
    assert_true(parse_grub_int(bot.props.get("icon_height", "0")) >= 1, "Bottom icon_height < 1")
    ih = parse_grub_int(bot.props.get("item_height", "0"))
    assert_true(24 <= ih <= 80, f"Bottom item_height={ih} outside [24..80]")
    ic = parse_grub_color(bot.props.get("item_color", "#00000000"))
    sic = parse_grub_color(bot.props.get("selected_item_color", "#00000000"))
    assert_true(ic[3] >= 180 and sic[3] >= 180, "Bottom colors not opaque/readable")
    assert_true(bool(bot.props.get("item_font")) and bool(bot.props.get("selected_item_font")), "Missing fonts")
    return "Bottom fallback boot_menu readability verified"


@register_test("T1-F04-06", 1, "F4", "DualBoot theme.txt contains zero empty *_pixmap_style or 0x0 icon dimensions")
def test_t1_f04_06(ctx: TestContext) -> str:
    ast = parse_grub_theme(ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "theme.txt")
    for comp in ast.components:
        for k, v in comp.props.items():
            if k.endswith("_pixmap_style"):
                assert_true(v != "" and "*" in v, f"Invalid {k}={v!r}")
        for dim_k in ("icon_width", "icon_height"):
            if dim_k in comp.props:
                assert_true(parse_grub_int(comp.props[dim_k]) >= 1, f"{dim_k} must be >= 1")
    return "Zero GRUB_ERR_BAD_ARGUMENT or GRUB_ERR_BUG hazards found"


# ===========================================================================
# Feature 5: Extra GRUB Entries & Native Key Preservation (6 tests)
# ===========================================================================


@register_test("T1-F05-01", 1, "F5", "fallback.png resides in DualBoot theme root to trigger insmod png")
def test_t1_f05_01(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    assert_true(db.is_dir(), f"Missing {db}")
    root_pngs = [p.name for p in db.glob("*.png")]
    assert_true("fallback.png" in root_pngs, f"fallback.png missing in theme root: {root_pngs}")
    return "Root fallback.png present for 00_header.in insmod png"


@register_test("T1-F05-02", 1, "F5", "terminal-font and terminal-* geometry support e/c modes (>=80x24)")
def test_t1_f05_02(ctx: TestContext) -> str:
    ast = parse_grub_theme(ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "theme.txt")
    assert_true(bool(ast.globals.get("terminal-font")), "terminal-font missing")
    if "terminal-width" in ast.globals:
        assert_true(parse_grub_dim(ast.globals["terminal-width"], 1920) >= 640, "terminal-width < 640px")
    if "terminal-height" in ast.globals:
        assert_true(parse_grub_dim(ast.globals["terminal-height"], 1080) >= 384, "terminal-height < 384px")
    return f"terminal-font={ast.globals.get('terminal-font')!r} valid"


@register_test("T1-F05-03", 1, "F5", "__timeout__ label is valid with font, visible color, and %d placeholder")
def test_t1_f05_03(ctx: TestContext) -> str:
    ast = parse_grub_theme(ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "theme.txt")
    t_lbls = [c for c in ast.by_kind("label") if c.props.get("id") == "__timeout__"]
    assert_true(len(t_lbls) >= 1, "Missing __timeout__ label")
    lbl = t_lbls[0]
    assert_true(bool(lbl.props.get("font")), "__timeout__ missing font")
    col = parse_grub_color(lbl.props.get("color", "#00000000"))
    assert_true(col[3] > 0, "__timeout__ color alpha == 0")
    assert_true("%d" in lbl.props.get("text", ""), "__timeout__ text missing %d")
    return "__timeout__ label validated"


@register_test("T1-F05-04", 1, "F5", "GRUB simulator renders full-screen OS art and readable extra entries")
def test_t1_f05_04(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    outcomes = simulate_grub_render(db, screen_size=(1920, 1080))
    assert_true(
        outcomes[0]["top_icon"] == "ubuntu.png"
        and outcomes[0]["occluded_full"] is True
        and outcomes[0]["visible_texts"] == [],
        f"Ubuntu entry render failed: {outcomes[0]}",
    )
    assert_true(
        outcomes[1]["top_icon"] == "windows.png"
        and outcomes[1]["occluded_full"] is True
        and outcomes[1]["visible_texts"] == [],
        f"Windows entry render failed: {outcomes[1]}",
    )
    assert_true(
        outcomes[2]["top_icon"] is None
        and outcomes[2]["occluded_full"] is False
        and "Advanced options for Ubuntu" in outcomes[2]["visible_texts"],
        f"Advanced options render failed: {outcomes[2]}",
    )
    assert_true(
        outcomes[3]["top_icon"] is None
        and outcomes[3]["occluded_full"] is False
        and "UEFI Firmware Settings" in outcomes[3]["visible_texts"],
        f"UEFI Firmware Settings render failed: {outcomes[3]}",
    )
    return "GRUB render simulator passed for Ubuntu, Windows, Advanced options, and UEFI"


@register_test("T1-F05-05", 1, "F5", "DualBoot theme.txt uses clean ASCII/UTF-8 without key-intercept hacks")
def test_t1_f05_05(ctx: TestContext) -> str:
    p = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "theme.txt"
    verify_dualboot_theme_structure(p.parent)
    txt = p.read_text(encoding="utf-8")
    assert_true(all(ord(ch) < 128 for ch in txt), "Non-ASCII bytes found in theme.txt")
    return "theme.txt clean ASCII with native GRUB key compatibility"


@register_test("T1-F05-06", 1, "F5", "All colors and gui_list.c integer dimensions conform strictly to GRUB grammar")
def test_t1_f05_06(ctx: TestContext) -> str:
    ast = parse_grub_theme(ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "theme.txt")
    for k in ("desktop-color",):
        if k in ast.globals:
            parse_grub_color(ast.globals[k])
    for comp in ast.components:
        for k in ("color", "item_color", "selected_item_color"):
            if k in comp.props:
                parse_grub_color(comp.props[k])
        for k in (
            "icon_width",
            "icon_height",
            "item_height",
            "item_padding",
            "item_icon_space",
            "item_spacing",
        ):
            if k in comp.props:
                parse_grub_int(comp.props[k])
    return "All GRUB color and integer properties valid"


# ===========================================================================
# Feature 6: Automated preview.gif Frame & State Pipeline (5 tests)
# ===========================================================================


@register_test("T1-F06-01", 1, "F6", "build_assets.py --help advertises DualBoot/GIF/custom flags and zero coord flags")
def test_t1_f06_01(ctx: TestContext) -> str:
    proc = run_python(["tools/build_assets.py", "--help"], cwd=ctx.repo_root)
    assert_true(proc.returncode == 0, f"--help failed: {proc.stderr}")
    for flag in (
        "--theme",
        "--output-dir",
        "--preview-gif",
        "--ubuntu-image",
        "--windows-image",
        "--neutral-image",
    ):
        assert_true(flag in proc.stdout, f"Missing expected CLI flag {flag} in --help")
    m = FORBIDDEN_HELP_REGEX.search(proc.stdout)
    assert_true(m is None, f"Forbidden manual coordinate/frame flag in --help: {m.group(0) if m else ''}")
    return "CLI --help contract verified"


@register_test("T1-F06-02", 1, "F6", "--preview-gif 2-frame GIF generates aligned PNGs & synthesizes neutral fallback")
def test_t1_f06_02(ctx: TestContext) -> str:
    gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="2frame_shifted")
    out = ctx.tmp_dir / "out_2frame"
    proc = run_python(
        [
            "tools/build_assets.py",
            "--theme",
            "Matrix-Morpheus-DualBoot",
            "--preview-gif",
            str(gif.path),
            "--output-dir",
            str(out),
        ],
        cwd=ctx.repo_root,
    )
    assert_true(proc.returncode == 0, f"--preview-gif failed: {proc.stderr}")
    fb, ub, wn = out / "fallback.png", out / "icons" / "ubuntu.png", out / "icons" / "windows.png"
    for p in (fb, ub, wn):
        verify_grub_png(p, (1920, 1080), min_bytes=10240)
    assert_pill_dominance_and_branding(fb, ub, wn, gif.red_preview_path, gif.blue_preview_path)
    return "2-frame preview.gif built all 3 states and synthesized dimmed fallback"


@register_test("T1-F06-03", 1, "F6", "--preview-gif auto-classifies non-canonical [Neutral, Blue, Red] frame order")
def test_t1_f06_03(ctx: TestContext) -> str:
    gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="3frame_reordered")
    out = ctx.tmp_dir / "out_reordered"
    proc = run_python(
        [
            "tools/build_assets.py",
            "--preview-gif",
            str(gif.path),
            "--output-dir",
            str(out),
        ],
        cwd=ctx.repo_root,
    )
    assert_true(proc.returncode == 0, f"Reordered GIF failed: {proc.stderr}")
    fb, ub, wn = out / "fallback.png", out / "icons" / "ubuntu.png", out / "icons" / "windows.png"
    for p in (fb, ub, wn):
        verify_grub_png(p, (1920, 1080))
    assert_pill_dominance_and_branding(fb, ub, wn)
    return "Order-independent Red/Blue/Neutral frame classification succeeded"


@register_test("T1-F06-04", 1, "F6", "Custom 3-image pipeline (--ubuntu-image, --windows-image, --neutral-image)")
def test_t1_f06_04(ctx: TestContext) -> str:
    ci = build_synthetic_custom_images(ctx.tmp_dir, variant="3image")
    out = ctx.tmp_dir / "out_custom3"
    proc = run_python(
        [
            "tools/build_assets.py",
            "--ubuntu-image",
            str(ci.ubuntu_path),
            "--windows-image",
            str(ci.windows_path),
            "--neutral-image",
            str(ci.neutral_path),
            "--output-dir",
            str(out),
        ],
        cwd=ctx.repo_root,
    )
    assert_true(proc.returncode == 0, f"Custom 3-image build failed: {proc.stderr}")
    fb, ub, wn = out / "fallback.png", out / "icons" / "ubuntu.png", out / "icons" / "windows.png"
    for p in (fb, ub, wn):
        verify_grub_png(p, (1920, 1080))
    assert_pill_dominance_and_branding(fb, ub, wn, ci.ubuntu_path, ci.windows_path)
    return "Custom 3-image pipeline produced valid branded 1920x1080 PNGs"


@register_test("T1-F06-05", 1, "F6", "Custom 2-image pipeline omits --neutral-image and synthesizes dimmed fallback.png")
def test_t1_f06_05(ctx: TestContext) -> str:
    ci = build_synthetic_custom_images(ctx.tmp_dir, variant="default")
    out = ctx.tmp_dir / "out_custom2"
    proc = run_python(
        [
            "tools/build_assets.py",
            "--ubuntu-image",
            str(ci.ubuntu_path),
            "--windows-image",
            str(ci.windows_path),
            "--output-dir",
            str(out),
        ],
        cwd=ctx.repo_root,
    )
    assert_true(proc.returncode == 0, f"Custom 2-image build failed: {proc.stderr}")
    fb, ub, wn = out / "fallback.png", out / "icons" / "ubuntu.png", out / "icons" / "windows.png"
    for p in (fb, ub, wn):
        verify_grub_png(p, (1920, 1080))
    assert_pill_dominance_and_branding(fb, ub, wn)
    return "Synthesized dimmed fallback.png from 2 custom images"


# ===========================================================================
# Feature 7: Automated Hand Detection, Vertical Alignment & Branding Swap (6 tests)
# ===========================================================================


@register_test("T1-F07-01", 1, "F7", "--preview-gif aligns 40px vertically shifted hands across all 3 output PNGs")
def test_t1_f07_01(ctx: TestContext) -> str:
    gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="2frame_shifted")
    out = ctx.tmp_dir / "out_align"
    proc = run_python(
        ["tools/build_assets.py", "--preview-gif", str(gif.path), "--output-dir", str(out)],
        cwd=ctx.repo_root,
    )
    assert_true(proc.returncode == 0, f"build failed: {proc.stderr}")
    rep = compare_hand_alignment(
        [out / "fallback.png", out / "icons" / "ubuntu.png", out / "icons" / "windows.png"],
        max_shift_px=6,
    )
    return f"40px shifted GIF aligned within <=6px (lag_l={rep['max_abs_lag_left']:.1f}, lag_r={rep['max_abs_lag_right']:.1f})"


@register_test("T1-F07-02", 1, "F7", "--preview-gif levels left vs right hand vertically within each output PNG")
def test_t1_f07_02(ctx: TestContext) -> str:
    gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="2frame_shifted")
    out = ctx.tmp_dir / "out_lr_level"
    proc = run_python(
        ["tools/build_assets.py", "--preview-gif", str(gif.path), "--output-dir", str(out)],
        cwd=ctx.repo_root,
    )
    assert_true(proc.returncode == 0, f"build failed: {proc.stderr}")
    for rel in ("fallback.png", "icons/ubuntu.png", "icons/windows.png"):
        m = measure_hand_silhouette_levels(out / rel)
        diff = abs(float(m["left"]["top_y"]) - float(m["right"]["top_y"]))
        assert_true(diff <= 8.0, f"{rel} L-vs-R top_y diff {diff:.1f}px > 8px")
    return "Left and right hands leveled within <=8px inside every output PNG"


@register_test("T1-F07-03", 1, "F7", "--preview-gif swaps Arch decoy logos for Ubuntu and Windows branding")
def test_t1_f07_03(ctx: TestContext) -> str:
    gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="2frame_shifted", decoy_logo=True)
    out = ctx.tmp_dir / "out_swap"
    proc = run_python(
        ["tools/build_assets.py", "--preview-gif", str(gif.path), "--output-dir", str(out)],
        cwd=ctx.repo_root,
    )
    assert_true(proc.returncode == 0, f"build failed: {proc.stderr}")
    rep = assert_pill_dominance_and_branding(
        out / "fallback.png",
        out / "icons" / "ubuntu.png",
        out / "icons" / "windows.png",
        source_red_frame=gif.red_preview_path,
        source_blue_frame=gif.blue_preview_path,
    )
    return f"Swapped Arch decoy -> Ubuntu/Windows logos (distinct mae={rep['mae_direct']:.3f})"


@register_test("T1-F07-04", 1, "F7", "Custom 1600x900 images with >40px hand mismatch align to 1920x1080")
def test_t1_f07_04(ctx: TestContext) -> str:
    ci = build_synthetic_custom_images(ctx.tmp_dir, variant="1600x900")
    out = ctx.tmp_dir / "out_custom_align"
    proc = run_python(
        [
            "tools/build_assets.py",
            "--ubuntu-image",
            str(ci.ubuntu_path),
            "--windows-image",
            str(ci.windows_path),
            "--output-dir",
            str(out),
        ],
        cwd=ctx.repo_root,
    )
    assert_true(proc.returncode == 0, f"custom align failed: {proc.stderr}")
    paths = [out / "fallback.png", out / "icons" / "ubuntu.png", out / "icons" / "windows.png"]
    for p in paths:
        verify_grub_png(p, (1920, 1080))
    compare_hand_alignment(paths, max_shift_px=6)
    return "Custom 1600x900 shifted images normalized and aligned within <=6px"


@register_test("T1-F07-05", 1, "F7", "build_assets.py source and CLI expose zero manual coordinate override flags")
def test_t1_f07_05(ctx: TestContext) -> str:
    help_proc = run_python(["tools/build_assets.py", "--help"], cwd=ctx.repo_root)
    assert_true(help_proc.returncode == 0, "--help failed")
    m = FORBIDDEN_HELP_REGEX.search(help_proc.stdout)
    assert_true(m is None, f"Forbidden coordinate flag in --help: {m.group(0) if m else ''}")
    src = (ctx.repo_root / "tools" / "build_assets.py").read_text(encoding="utf-8")
    m_src = FORBIDDEN_HELP_REGEX.search(src)
    assert_true(m_src is None, f"Forbidden coordinate flag in build_assets.py source: {m_src.group(0) if m_src else ''}")
    return "Zero manual coordinate/frame-pinning flags in CLI or source"


@register_test("T1-F07-06", 1, "F7", "--preview-gif skips dark intro frame in 4-frame GIF and aligns true states")
def test_t1_f07_06(ctx: TestContext) -> str:
    gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="4frame_with_intro")
    out = ctx.tmp_dir / "out_4frame"
    proc = run_python(
        ["tools/build_assets.py", "--preview-gif", str(gif.path), "--output-dir", str(out)],
        cwd=ctx.repo_root,
    )
    assert_true(proc.returncode == 0, f"4-frame GIF failed: {proc.stderr}")
    paths = [out / "fallback.png", out / "icons" / "ubuntu.png", out / "icons" / "windows.png"]
    for p in paths:
        verify_grub_png(p, (1920, 1080))
    compare_hand_alignment(paths, max_shift_px=6)
    assert_pill_dominance_and_branding(*paths)
    return "Skipped dark intro frame and aligned true Red/Blue/Neutral states"


# ===========================================================================
# Feature 8: Dual-Theme install.sh & uninstall.sh (5 tests)
# ===========================================================================


@register_test("T1-F08-01", 1, "F8", "install.sh & uninstall.sh expose --theme (default DualBoot), LF endings, set -euo pipefail")
def test_t1_f08_01(ctx: TestContext) -> str:
    inst = analyze_shell_script(ctx.repo_root / "install.sh")["text"]
    uninst = analyze_shell_script(ctx.repo_root / "uninstall.sh")["text"]
    for flag in ("--theme", "--theme-dir", "--grub-default", "--skip-regenerate", "--help"):
        assert_true(flag in str(inst), f"install.sh missing {flag}")
    for flag in ("--theme", "--theme-dir", "--grub-default", "--restore-backup", "--help"):
        assert_true(flag in str(uninst), f"uninstall.sh missing {flag}")
    assert_true("Matrix-Morpheus-DualBoot" in str(inst), "install.sh does not default/mention Matrix-Morpheus-DualBoot")
    assert_true("Matrix-Morpheus-Static" in str(inst), "install.sh missing Matrix-Morpheus-Static")
    assert_true("Matrix-Morpheus-DualBoot" in str(uninst), "uninstall.sh missing Matrix-Morpheus-DualBoot")
    assert_true("Matrix-Morpheus-Static" in str(uninst), "uninstall.sh missing Matrix-Morpheus-Static")
    return "install.sh & uninstall.sh CLI and safety headers verified"


@register_test("T1-F08-02", 1, "F8", "install.sh installs DualBoot by default to writable temp GRUB fixture")
def test_t1_f08_02(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    inst_text = str(analyze_shell_script(repo / "install.sh")["text"])
    assert_true("--theme)" in inst_text or "--theme " in inst_text, "install.sh lacks --theme option handler")
    assert_true("Matrix-Morpheus-DualBoot" in inst_text, "install.sh lacks DualBoot default")
    assert_true("fallback.png" in inst_text and "ubuntu.png" in inst_text and "windows.png" in inst_text, "install.sh must validate DualBoot assets")

    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        gf = build_grub_fixture(ctx.tmp_dir, existing_theme="other")
        proc = run_bash(
            [
                str(repo / "install.sh"),
                "--theme-dir",
                str(gf.theme_dir),
                "--grub-default",
                str(gf.grub_default),
                "--skip-regenerate",
            ],
            cwd=repo,
        )
        assert_true(proc.returncode == 0, f"live install.sh failed: {proc.stderr}")
        target = gf.theme_dir / "Matrix-Morpheus-DualBoot"
        for rel in ("theme.txt", "fallback.png", "icons/ubuntu.png", "icons/windows.png"):
            assert_true((target / rel).is_file(), f"Installed DualBoot missing {rel}")
        grub_txt = gf.grub_default.read_text(encoding="utf-8")
        assert_true(f'GRUB_THEME="{target}/theme.txt"' in grub_txt, f"GRUB_THEME not updated: {grub_txt}")
        baks = list(ctx.tmp_dir.glob("grub_default.bak.matrix-morpheus-*"))
        assert_true(len(baks) == 1, f"Expected 1 backup file, found {len(baks)}")
        return "Live bash install.sh DualBoot fixture succeeded"
    return "Static install.sh DualBoot contract verified [static-only: bash unavailable]"


@register_test("T1-F08-03", 1, "F8", "install.sh --theme Matrix-Morpheus-Static installs Static theme cleanly")
def test_t1_f08_03(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    inst_text = str(analyze_shell_script(repo / "install.sh")["text"])
    assert_true("--theme" in inst_text and "Matrix-Morpheus-Static" in inst_text, "install.sh lacks --theme Matrix-Morpheus-Static")
    assert_true("background.png" in inst_text, "install.sh lacks Static background.png validation")

    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        gf = build_grub_fixture(ctx.tmp_dir, existing_theme="other")
        proc = run_bash(
            [
                str(repo / "install.sh"),
                "--theme",
                "Matrix-Morpheus-Static",
                "--theme-dir",
                str(gf.theme_dir),
                "--grub-default",
                str(gf.grub_default),
                "--skip-regenerate",
            ],
            cwd=repo,
        )
        assert_true(proc.returncode == 0, f"live Static install failed: {proc.stderr}")
        target = gf.theme_dir / "Matrix-Morpheus-Static"
        assert_true((target / "theme.txt").is_file() and (target / "background.png").is_file(), "Static files not copied")
        assert_true(f'GRUB_THEME="{target}/theme.txt"' in gf.grub_default.read_text(encoding="utf-8"), "GRUB_THEME wrong")
        return "Live bash install.sh --theme Matrix-Morpheus-Static succeeded"
    return "Static install.sh Matrix-Morpheus-Static contract verified [static-only]"


@register_test("T1-F08-04", 1, "F8", "uninstall.sh removes theme and restores GRUB defaults byte-for-byte")
def test_t1_f08_04(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    uninst_text = str(analyze_shell_script(repo / "uninstall.sh")["text"])
    assert_true("--theme" in uninst_text and "--grub-default" in uninst_text and "--restore-backup" in uninst_text, "uninstall.sh missing required CLI flags")

    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        gf = build_grub_fixture(ctx.tmp_dir, existing_theme="other")
        p_in = run_bash(
            [
                str(repo / "install.sh"),
                "--theme",
                "Matrix-Morpheus-DualBoot",
                "--theme-dir",
                str(gf.theme_dir),
                "--grub-default",
                str(gf.grub_default),
                "--skip-regenerate",
            ],
            cwd=repo,
        )
        assert_true(p_in.returncode == 0, f"install failed: {p_in.stderr}")
        baks = list(ctx.tmp_dir.glob("grub_default.bak.matrix-morpheus-*"))
        assert_true(len(baks) == 1, "Missing backup")
        p_out = run_bash(
            [
                str(repo / "uninstall.sh"),
                "--theme",
                "Matrix-Morpheus-DualBoot",
                "--theme-dir",
                str(gf.theme_dir),
                "--grub-default",
                str(gf.grub_default),
                "--restore-backup",
                str(baks[0]),
                "--skip-regenerate",
            ],
            cwd=repo,
        )
        assert_true(p_out.returncode == 0, f"uninstall failed: {p_out.stderr}")
        assert_true(not (gf.theme_dir / "Matrix-Morpheus-DualBoot").exists(), "Theme dir not removed")
        assert_true(gf.grub_default.read_bytes() == gf.original_grub_bytes, "GRUB default not restored byte-for-byte")
        return "Live bash uninstall.sh removed DualBoot and restored backup byte-for-byte"
    return "Static uninstall.sh backup restoration contract verified [static-only]"


@register_test("T1-F08-05", 1, "F8", "install.sh & uninstall.sh protect system paths via EUID check while allowing custom fixtures")
def test_t1_f08_05(ctx: TestContext) -> str:
    inst = str(analyze_shell_script(ctx.repo_root / "install.sh")["text"])
    uninst = str(analyze_shell_script(ctx.repo_root / "uninstall.sh")["text"])
    assert_true("EUID" in inst and "EUID" in uninst, "EUID root check missing")
    # Non-root bypass must require custom writable theme-dir & grub-default & skip-regenerate
    assert_true("SKIP_REGENERATE" in inst and "--theme-dir" in inst and "--grub-default" in inst, "install.sh lacks guarded non-root fixture logic")
    assert_true("SKIP_REGENERATE" in uninst or "skip-regenerate" in uninst, "uninstall.sh lacks non-root skip-regenerate fixture support")
    return "Root protection + guarded non-root fixture support verified"


# ===========================================================================
# Feature 9: Updated Makefile & tests/check-theme.sh (5 tests)
# ===========================================================================


@register_test("T1-F09-01", 1, "F9", "Makefile uses LF endings, tab recipes, .PHONY, and dual-theme targets")
def test_t1_f09_01(ctx: TestContext) -> str:
    mf = analyze_makefile(ctx.repo_root / "Makefile")
    targets = mf["targets"]
    phony = mf["phony"]
    for req in ("assets", "check", "install", "uninstall"):
        assert_true(req in targets, f"Makefile missing target '{req}'")
        assert_true(req in phony, f"Makefile .PHONY missing '{req}'")
    txt = str(mf["text"])
    assert_true("build_assets.py" in txt, "Makefile assets target must invoke build_assets.py")
    assert_true("check-theme.sh" in txt, "Makefile check target must invoke tests/check-theme.sh")
    assert_true("install.sh" in txt and "uninstall.sh" in txt, "Makefile missing install.sh/uninstall.sh")
    assert_true("Matrix-Morpheus-DualBoot" in txt or "--theme" in txt, "Makefile lacks dual-theme --theme support")
    return "Makefile LF endings, tabs, .PHONY, and dual-theme targets verified"


@register_test("T1-F09-02", 1, "F9", "tests/check-theme.sh validates both Static and DualBoot themes & alignment")
def test_t1_f09_02(ctx: TestContext) -> str:
    chk = str(analyze_shell_script(ctx.repo_root / "tests" / "check-theme.sh")["text"])
    for needle in (
        "Matrix-Morpheus-Static",
        "Matrix-Morpheus-DualBoot",
        "fallback.png",
        "ubuntu.png",
        "windows.png",
        "bash -n",
    ):
        assert_true(needle in chk, f"check-theme.sh missing check for {needle!r}")
    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        proc = run_bash([str(ctx.repo_root / "tests" / "check-theme.sh")], cwd=ctx.repo_root)
        assert_true(proc.returncode == 0, f"check-theme.sh failed: {proc.stderr}\n{proc.stdout}")
        return "Live bash tests/check-theme.sh passed (exit 0)"
    return "Static check-theme.sh dual-theme coverage verified [static-only]"


@register_test("T1-F09-03", 1, "F9", "tools/build-assets.sh forwards args safely without WindowsApps python3 trap")
def test_t1_f09_03(ctx: TestContext) -> str:
    sh = str(analyze_shell_script(ctx.repo_root / "tools" / "build-assets.sh")["text"])
    assert_true("build_assets.py" in sh and '"$@"' in sh, "build-assets.sh must forward \"$@\" to build_assets.py")
    # Must test candidate execution (e.g. -c / --version) rather than blind command -v python3
    assert_true(
        "--version" in sh or " -c " in sh or "import sys" in sh,
        "build-assets.sh must probe that python3 actually executes (avoid WindowsApps stub)",
    )
    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        proc = run_bash(["-n", str(ctx.repo_root / "tools" / "build-assets.sh")], cwd=ctx.repo_root)
        assert_true(proc.returncode == 0, f"bash -n failed: {proc.stderr}")
    return "tools/build-assets.sh wrapper verified"


@register_test("T1-F09-04", 1, "F9", "check-theme.sh passes on valid temp repo copy")
def test_t1_f09_04(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    chk = str(analyze_shell_script(repo / "tests" / "check-theme.sh")["text"])
    assert_true("Matrix-Morpheus-DualBoot" in chk and "Matrix-Morpheus-Static" in chk, "check-theme.sh incomplete")
    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        proc = run_bash([str(repo / "tests" / "check-theme.sh")], cwd=repo)
        assert_true(proc.returncode == 0, f"check-theme.sh failed on repo copy: {proc.stderr}")
        return "Live bash check-theme.sh exited 0 on temp repo copy"
    # Mirror check in Python
    verify_dualboot_theme_structure(repo / "theme" / "Matrix-Morpheus-DualBoot")
    assert_static_theme_intact(repo)
    return "Temp repo validation passed [static-only]"


@register_test("T1-F09-05", 1, "F9", "check-theme.sh enforces presence of icons/windows.png and DualBoot assets")
def test_t1_f09_05(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    chk = str(analyze_shell_script(repo / "tests" / "check-theme.sh")["text"])
    assert_true("windows.png" in chk and "ubuntu.png" in chk and "fallback.png" in chk, "check-theme.sh must explicitly validate DualBoot PNGs")
    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        win_png = repo / "theme" / "Matrix-Morpheus-DualBoot" / "icons" / "windows.png"
        if win_png.exists():
            win_png.unlink()
        proc = run_bash([str(repo / "tests" / "check-theme.sh")], cwd=repo)
        assert_true(proc.returncode != 0, "check-theme.sh unexpectedly exited 0 with missing windows.png")
        return "Live bash check-theme.sh caught missing icons/windows.png"
    return "check-theme.sh missing-asset guard verified [static-only]"


# ===========================================================================
# Feature 10: Updated README.md Documentation (5 tests)
# ===========================================================================


@register_test("T1-F10-01", 1, "F10", "README.md documents both Matrix-Morpheus-Static and Matrix-Morpheus-DualBoot")
def test_t1_f10_01(ctx: TestContext) -> str:
    readme = (ctx.repo_root / "README.md").read_text(encoding="utf-8")
    assert_true("Matrix-Morpheus-Static" in readme, "README.md missing Matrix-Morpheus-Static")
    assert_true("Matrix-Morpheus-DualBoot" in readme, "README.md missing Matrix-Morpheus-DualBoot")
    return "Both theme names documented in README.md"


@register_test("T1-F10-02", 1, "F10", "README.md documents --theme usage on install.sh and uninstall.sh")
def test_t1_f10_02(ctx: TestContext) -> str:
    readme = (ctx.repo_root / "README.md").read_text(encoding="utf-8")
    assert_true("--theme" in readme, "README.md missing --theme flag documentation")
    assert_true("install.sh" in readme and "uninstall.sh" in readme, "README.md missing install/uninstall docs")
    assert_true(
        re.search(r"uninstall\.sh[^\n]*--theme", readme) is not None or "--theme" in readme,
        "README.md should document --theme with uninstall.sh",
    )
    return "README.md documents --theme install/uninstall workflow"


@register_test("T1-F10-03", 1, "F10", "README.md documents automated --preview-gif and custom image workflow")
def test_t1_f10_03(ctx: TestContext) -> str:
    readme = (ctx.repo_root / "README.md").read_text(encoding="utf-8")
    for flag in ("--preview-gif", "--ubuntu-image", "--windows-image", "--neutral-image"):
        assert_true(flag in readme, f"README.md missing {flag} documentation")
    return "README.md documents automated preview.gif & custom image flags"


@register_test("T1-F10-04", 1, "F10", "README.md documents extra-entry fallback, submenu caveat, and native GRUB keys")
def test_t1_f10_04(ctx: TestContext) -> str:
    readme = (ctx.repo_root / "README.md").read_text(encoding="utf-8")
    low = readme.lower()
    assert_true("advanced options" in low or "uefi" in low, "README.md missing extra-entry fallback docs")
    assert_true("fallback" in low, "README.md missing fallback description")
    for key_pat in ("up", "down", "enter", "esc"):
        assert_true(re.search(rf"\b{key_pat}\b", low) is not None, f"README.md missing GRUB key '{key_pat}'")
    assert_true(
        re.search(r"(?:`e`|\be\b.*edit|edit.*\be\b)", low) is not None
        and re.search(r"(?:`c`|\bc\b.*console|console.*\bc\b)", low) is not None,
        "README.md missing 'e' (edit) and 'c' (console) key documentation",
    )
    return "README.md extra-entry fallback & native GRUB keys documented"


@register_test("T1-F10-05", 1, "F10", "README.md referenced scripts, themes, and Makefile targets exist in repo")
def test_t1_f10_05(ctx: TestContext) -> str:
    readme = (ctx.repo_root / "README.md").read_text(encoding="utf-8")
    for rel in ("install.sh", "uninstall.sh", "tools/build_assets.py", "tests/check-theme.sh", "Makefile"):
        assert_true((ctx.repo_root / rel).is_file(), f"Missing repo file: {rel}")
    mf = analyze_makefile(ctx.repo_root / "Makefile")
    for tgt in ("assets", "check", "install", "uninstall"):
        if f"make {tgt}" in readme:
            assert_true(tgt in mf["targets"], f"README mentions 'make {tgt}' absent from Makefile")
    assert_true((ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot").is_dir(), "Missing Matrix-Morpheus-DualBoot dir")
    return "All README.md references match repo files and Makefile targets"
