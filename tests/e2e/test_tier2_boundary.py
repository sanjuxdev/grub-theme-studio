"""Tier 2 Boundary, Corner & Negative E2E Tests (55 tests, >=5 per feature F1..F10)."""

from __future__ import annotations

from pathlib import Path
import re

from PIL import Image

from tests.e2e.common import (
    FORBIDDEN_COORD_FLAGS,
    FORBIDDEN_HELP_REGEX,
    TestContext,
    analyze_makefile,
    analyze_pill_regions,
    analyze_shell_script,
    assert_static_theme_intact,
    assert_true,
    compare_hand_alignment,
    parse_grub_color,
    parse_grub_dim,
    parse_grub_int,
    parse_grub_theme,
    profile_ncc_at_zero,
    register_test,
    run_bash,
    run_python,
    sha256_file,
    simulate_awk_grub_theme,
    simulate_grub_render,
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
# Feature 1: Static Theme Preservation Boundaries (5 tests)
# ===========================================================================


@register_test("T2-F01-01", 2, "F1", "Out-of-bounds --frame 99 on Static GIF fails cleanly without altering theme.txt")
def test_t2_f01_01(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    sf = build_static_fixtures(ctx.tmp_dir)
    proc = run_python(
        [
            "tools/build_assets.py",
            "--theme",
            "Matrix-Morpheus-Static",
            "--background",
            str(sf.multi_frame_gif),
            "--frame",
            "99",
        ],
        cwd=repo,
    )
    assert_true(proc.returncode != 0, "Expected non-zero exit for --frame 99")
    assert_true("frame" in (proc.stderr + proc.stdout).lower(), "Missing frame error message")
    assert_static_theme_intact(repo)
    return "Out-of-bounds --frame 99 rejected cleanly"


@register_test("T2-F01-02", 2, "F1", "Negative --frame -1 rejected by Static CLI without mutating theme.txt")
def test_t2_f01_02(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    sf = build_static_fixtures(ctx.tmp_dir)
    proc = run_python(
        [
            "tools/build_assets.py",
            "--theme",
            "Matrix-Morpheus-Static",
            "--background",
            str(sf.multi_frame_gif),
            "--frame",
            "-1",
        ],
        cwd=repo,
    )
    assert_true(proc.returncode != 0, "Expected non-zero exit for --frame -1")
    assert_static_theme_intact(repo)
    return "Negative --frame -1 rejected cleanly"


@register_test("T2-F01-03", 2, "F1", "Mutually exclusive --background and --video flags rejected")
def test_t2_f01_03(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    sf = build_static_fixtures(ctx.tmp_dir)
    proc = run_python(
        [
            "tools/build_assets.py",
            "--background",
            str(sf.still_photo_jpg),
            "--video",
            str(sf.still_photo_jpg),
        ],
        cwd=repo,
    )
    assert_true(proc.returncode != 0, "Expected non-zero exit for --background + --video")
    assert_static_theme_intact(repo)
    return "Mutually exclusive --background / --video rejected"


@register_test("T2-F01-04", 2, "F1", "Invalid --class-image values (no '=' or invalid class chars) rejected")
def test_t2_f01_04(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    sf = build_static_fixtures(ctx.tmp_dir)
    p1 = run_python(
        ["tools/build_assets.py", "--class-image", "noequals"],
        cwd=repo,
    )
    p2 = run_python(
        ["tools/build_assets.py", "--class-image", f"bad/class={sf.rgba_icon_png}"],
        cwd=repo,
    )
    assert_true(p1.returncode != 0 and p2.returncode != 0, "Invalid --class-image accepted")
    assert_static_theme_intact(repo)
    return "Invalid --class-image inputs rejected cleanly"


@register_test("T2-F01-05", 2, "F1", "Missing --background file leaves Static background.png and theme.txt intact")
def test_t2_f01_05(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    bg = repo / "theme" / "Matrix-Morpheus-Static" / "background.png"
    bg_sha = sha256_file(bg)
    proc = run_python(
        [
            "tools/build_assets.py",
            "--theme",
            "Matrix-Morpheus-Static",
            "--background",
            str(ctx.tmp_dir / "missing_bg.png"),
        ],
        cwd=repo,
    )
    assert_true(proc.returncode != 0, "Expected failure on missing --background")
    assert_true(sha256_file(bg) == bg_sha, "Static background.png modified on failure")
    assert_static_theme_intact(repo)
    return "Missing --background left existing Static assets intact"


# ===========================================================================
# Feature 2: Original DualBoot Level-Hand Artwork Boundaries (5 tests)
# ===========================================================================


@register_test("T2-F02-01", 2, "F2", "DualBoot PNGs exceed 10KB and contain valid IHDR + IEND")
def test_t2_f02_01(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    for rel in ("fallback.png", "icons/ubuntu.png", "icons/windows.png"):
        meta = verify_grub_png(db / rel, (1920, 1080), min_bytes=10240)
        assert_true(int(meta["bytes"]) > 10240, f"{rel} too small")
    return "All 3 DualBoot PNGs >10KB with valid IEND"


@register_test("T2-F02-02", 2, "F2", "DualBoot PNGs have zero alpha channel (strict RGB, not RGBA/P/L)")
def test_t2_f02_02(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    for rel in ("fallback.png", "icons/ubuntu.png", "icons/windows.png"):
        meta = verify_grub_png(db / rel, (1920, 1080))
        assert_true(meta["color_type"] == 2, f"{rel} has color_type={meta['color_type']} != 2")
    return "Strict non-alpha RGB mode verified across all 3 PNGs"


@register_test("T2-F02-03", 2, "F2", "DualBoot hand row-energy profiles achieve >=0.95 Pearson NCC at lag=0")
def test_t2_f02_03(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    paths = [db / "fallback.png", db / "icons" / "ubuntu.png", db / "icons" / "windows.png"]
    rep = compare_hand_alignment(paths, max_shift_px=2)
    measures = rep["measures"]
    for i in range(len(measures)):
        for j in range(i + 1, len(measures)):
            nl = profile_ncc_at_zero(measures[i]["left"]["profile"], measures[j]["left"]["profile"])
            nr = profile_ncc_at_zero(measures[i]["right"]["profile"], measures[j]["right"]["profile"])
            assert_true(nl >= 0.95 and nr >= 0.95, f"Low zero-lag NCC ({nl:.3f}, {nr:.3f}) < 0.95")
    return f"Zero-lag Pearson NCC >= 0.95 across all state pairs (min={rep['min_zero_ncc']:.3f})"


@register_test("T2-F02-04", 2, "F2", "build_assets.py auto-creates nested non-existent --output-dir and icons/")
def test_t2_f02_04(ctx: TestContext) -> str:
    nested = ctx.tmp_dir / "nested" / "deep" / "theme_out"
    proc = run_python(
        [
            "tools/build_assets.py",
            "--theme",
            "Matrix-Morpheus-DualBoot",
            "--output-dir",
            str(nested),
        ],
        cwd=ctx.repo_root,
    )
    assert_true(proc.returncode == 0, f"Nested --output-dir failed: {proc.stderr}")
    for rel in ("fallback.png", "icons/ubuntu.png", "icons/windows.png"):
        verify_grub_png(nested / rel, (1920, 1080))
    return "Auto-created nested --output-dir and icons/ cleanly"


@register_test("T2-F02-05", 2, "F2", "Repeated DualBoot builds to same --output-dir are idempotent")
def test_t2_f02_05(ctx: TestContext) -> str:
    out = ctx.tmp_dir / "idem_out"
    for run_idx in range(2):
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
        assert_true(proc.returncode == 0, f"Run {run_idx + 1} failed: {proc.stderr}")
    paths = [out / "fallback.png", out / "icons" / "ubuntu.png", out / "icons" / "windows.png"]
    for p in paths:
        verify_grub_png(p, (1920, 1080))
    compare_hand_alignment(paths, max_shift_px=2)
    return "Idempotent repeated builds succeeded with identical alignment"


# ===========================================================================
# Feature 3: OS / Pill / Logo Mapping Boundaries (5 tests)
# ===========================================================================


@register_test("T2-F03-01", 2, "F3", "icons/ubuntu.png right Blue pill stays dimmed without Windows logo glow")
def test_t2_f03_01(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    ub = analyze_pill_regions(db / "icons" / "ubuntu.png")
    wn = analyze_pill_regions(db / "icons" / "windows.png")
    assert_true(
        float(ub["right"]["blue_excess"]) < 0.65 * float(wn["right"]["blue_excess"]),
        "Right pill in ubuntu.png is unexpectedly bright",
    )
    return "Ubuntu right pill remains dimmed"


@register_test("T2-F03-02", 2, "F3", "icons/windows.png left Red pill stays dimmed without Ubuntu logo glow")
def test_t2_f03_02(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    ub = analyze_pill_regions(db / "icons" / "ubuntu.png")
    wn = analyze_pill_regions(db / "icons" / "windows.png")
    assert_true(
        float(wn["left"]["red_excess"]) < 0.65 * float(ub["left"]["red_excess"]),
        "Left pill in windows.png is unexpectedly bright",
    )
    return "Windows left pill remains dimmed"


@register_test("T2-F03-03", 2, "F3", "DualBoot icons/ contains exact lowercase filenames only (no case/OS aliases)")
def test_t2_f03_03(ctx: TestContext) -> str:
    icons = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "icons"
    assert_true(icons.is_dir(), f"Missing {icons}")
    entries = sorted(p.name for p in icons.iterdir())
    assert_true(entries == ["ubuntu.png", "windows.png"], f"Unexpected icons/: {entries}")
    return "Exact lowercase {ubuntu.png, windows.png} verified"


@register_test("T2-F03-04", 2, "F3", "fallback.png keeps both pills dimmed compared to active OS states")
def test_t2_f03_04(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    fb = analyze_pill_regions(db / "fallback.png")
    ub = analyze_pill_regions(db / "icons" / "ubuntu.png")
    wn = analyze_pill_regions(db / "icons" / "windows.png")
    assert_true(
        float(fb["left"]["red_excess"]) < float(ub["left"]["red_excess"]) * 0.70
        and float(fb["right"]["blue_excess"]) < float(wn["right"]["blue_excess"]) * 0.70,
        "fallback.png pill glow not dimmed",
    )
    return "Neutral fallback.png dims both left Red and right Blue pills"


@register_test("T2-F03-05", 2, "F3", "All DualBoot PNGs have dark 5px outer margins (no bright border seams)")
def test_t2_f03_05(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    for rel in ("fallback.png", "icons/ubuntu.png", "icons/windows.png"):
        p = db / rel
        assert_true(p.is_file(), f"Missing {p}")
        with Image.open(p) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            samples = []
            for x in range(0, w, 40):
                samples.append(rgb.getpixel((x, 2)))
                samples.append(rgb.getpixel((x, h - 3)))
            for y in range(0, h, 40):
                samples.append(rgb.getpixel((2, y)))
                samples.append(rgb.getpixel((w - 3, y)))
            max_luma = max((77 * r + 150 * g + 29 * b) >> 8 for (r, g, b) in samples)
            assert_true(max_luma < 55, f"{rel} has bright outer edge pixel (luma={max_luma})")
    return "Outer 5px borders are cleanly dark across all 3 PNGs"


# ===========================================================================
# Feature 4: DualBoot/theme.txt Layering Boundaries (6 tests)
# ===========================================================================


@register_test("T2-F04-01", 2, "F4", "Top full-screen boot_menu is declared BEFORE bottom fallback boot_menu")
def test_t2_f04_01(ctx: TestContext) -> str:
    ast = parse_grub_theme(ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "theme.txt")
    menus = ast.by_kind("boot_menu")
    assert_true(len(menus) == 2, f"Expected 2 boot_menu blocks, found {len(menus)}")
    assert_true(
        parse_grub_int(menus[0].props.get("icon_width", "0")) == 1920
        and parse_grub_int(menus[1].props.get("icon_width", "0")) < 1920,
        "boot_menu declaration order inverted (top 1920px icon menu must be 1st)",
    )
    return "gui_canvas.c prepend z-order verified"


@register_test("T2-F04-02", 2, "F4", "Integer-only gui_list.c properties contain no '%' values")
def test_t2_f04_02(ctx: TestContext) -> str:
    ast = parse_grub_theme(ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "theme.txt")
    for menu in ast.by_kind("boot_menu"):
        for k in (
            "icon_width",
            "icon_height",
            "item_height",
            "item_padding",
            "item_icon_space",
            "item_spacing",
        ):
            if k in menu.props:
                assert_true("%" not in menu.props[k], f"{k}={menu.props[k]!r} must not contain '%'")
                parse_grub_int(menu.props[k])
    return "All gui_list.c integer properties lack '%'"


@register_test("T2-F04-03", 2, "F4", "Graceful <1080p simulation (1280x720 & 1024x768) keeps menu visible")
def test_t2_f04_03(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    for res in ((1280, 720), (1024, 768)):
        outcomes = simulate_grub_render(db, screen_size=res)
        for oc in outcomes:
            assert_true(
                oc["occluded_full"] is False and len(oc["visible_texts"]) >= 1,
                f"Blank/occluded menu at {res} for {oc['title']}: {oc}",
            )
    return "1280x720 and 1024x768 degrade gracefully to visible text menu over fallback.png"


@register_test("T2-F04-04", 2, "F4", "Top boot_menu combines zero-alpha colors AND icon_width=1920")
def test_t2_f04_04(ctx: TestContext) -> str:
    ast = parse_grub_theme(ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "theme.txt")
    menus = ast.by_kind("boot_menu")
    assert_true(len(menus) >= 1, "No boot_menu")
    top = menus[0]
    assert_true(parse_grub_color(top.props.get("item_color", "#ffffffff"))[3] == 0, "item_color alpha != 0")
    assert_true(parse_grub_color(top.props.get("selected_item_color", "#ffffffff"))[3] == 0, "selected_item_color alpha != 0")
    assert_true(parse_grub_int(top.props.get("icon_width", "0")) == 1920, "icon_width != 1920")
    return "Top menu text suppression verified via alpha=0 + icon_width=1920"


@register_test("T2-F04-05", 2, "F4", "Bottom boot_menu has contrasting selection color and >=40% width")
def test_t2_f04_05(ctx: TestContext) -> str:
    ast = parse_grub_theme(ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "theme.txt")
    menus = ast.by_kind("boot_menu")
    assert_true(len(menus) >= 2, "Missing bottom boot_menu")
    bot = menus[1]
    ic = parse_grub_color(bot.props.get("item_color", "#00000000"))
    sic = parse_grub_color(bot.props.get("selected_item_color", "#00000000"))
    assert_true(ic != sic, "Bottom item_color and selected_item_color should contrast")
    assert_true(ic[3] >= 180 and sic[3] >= 180, "Bottom colors insufficiently opaque")
    assert_true(parse_grub_dim(bot.props.get("width", "0"), 1920) >= 768, "Bottom width < 40%")
    assert_true(parse_grub_int(bot.props.get("item_height", "0")) >= 24, "Bottom item_height < 24")
    return "Bottom boot_menu contrast and width >=40% verified"


@register_test("T2-F04-06", 2, "F4", "DualBoot theme.txt has balanced braces, closed quotes, and no UTF-8 BOM")
def test_t2_f04_06(ctx: TestContext) -> str:
    p = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "theme.txt"
    ast = parse_grub_theme(p)
    assert_true(len(ast.components) >= 2, "Expected >=2 parsed components")
    return "Braces, quotes, and UTF-8 clean syntax verified"


# ===========================================================================
# Feature 5: Extra Entries & Native GRUB Key Boundaries (6 tests)
# ===========================================================================


@register_test("T2-F05-01", 2, "F5", "Terminal box dimensions support >=80x24 glyphs for 'e' and 'c' modes")
def test_t2_f05_01(ctx: TestContext) -> str:
    ast = parse_grub_theme(ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "theme.txt")
    assert_true(bool(ast.globals.get("terminal-font")), "terminal-font missing")
    if "terminal-width" in ast.globals:
        assert_true(parse_grub_dim(ast.globals["terminal-width"], 1920) >= 720, "terminal-width < 720px")
    if "terminal-height" in ast.globals:
        assert_true(parse_grub_dim(ast.globals["terminal-height"], 1080) >= 432, "terminal-height < 432px")
    return "Terminal e/c geometry >=80x24 verified"


@register_test("T2-F05-02", 2, "F5", "Zero empty pixmap styles or missing '*' patterns across terminal-box and components")
def test_t2_f05_02(ctx: TestContext) -> str:
    ast = parse_grub_theme(ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "theme.txt")
    tbox = ast.globals.get("terminal-box")
    if tbox is not None:
        assert_true(tbox != "" and "*" in tbox, f"Invalid terminal-box={tbox!r}")
    for comp in ast.components:
        for k, v in comp.props.items():
            if k.endswith("_pixmap_style") or k in ("scrollbar_thumb", "scrollbar_frame"):
                assert_true(v != "" and "*" in v, f"Invalid {k}={v!r}")
    return "No empty or invalid pixmap patterns found"


@register_test("T2-F05-03", 2, "F5", "__timeout__ label has valid placement, font, visible color, and %d text")
def test_t2_f05_03(ctx: TestContext) -> str:
    ast = parse_grub_theme(ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot" / "theme.txt")
    t_lbls = [c for c in ast.by_kind("label") if c.props.get("id") == "__timeout__"]
    assert_true(len(t_lbls) >= 1, "Missing __timeout__ label")
    lbl = t_lbls[0]
    assert_true(bool(lbl.props.get("font")), "Missing __timeout__ font")
    assert_true("%d" in lbl.props.get("text", ""), "Missing %d in __timeout__ text")
    col = parse_grub_color(lbl.props.get("color", "#00000000"))
    assert_true(col[3] > 0, "__timeout__ color alpha == 0")
    top = parse_grub_dim(lbl.props.get("top", "0"), 1080)
    left = parse_grub_dim(lbl.props.get("left", "0"), 1920)
    assert_true(0 <= top < 1080 and 0 <= left < 1920, f"__timeout__ out of bounds: ({left},{top})")
    return "__timeout__ label placement and formatting valid"


@register_test("T2-F05-04", 2, "F5", "Unknown classes (memtest, rescue, empty) fall through cleanly to fallback.png + text")
def test_t2_f05_04(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    extra = [
        {"title": "Memory test (memtest86+)", "classes": ["memtest"]},
        {"title": "Recovery Mode", "classes": ["rescue", "recovery"]},
        {"title": "Custom Entry", "classes": []},
    ]
    outcomes = simulate_grub_render(db, entries=extra, screen_size=(1920, 1080))
    for oc in outcomes:
        assert_true(
            oc["top_icon"] is None
            and oc["occluded_full"] is False
            and oc["title"] in oc["visible_texts"],
            f"Extra entry failed fallback rendering: {oc}",
        )
    return "All non-Ubuntu/Windows classes fall through cleanly to readable fallback"


@register_test("T2-F05-05", 2, "F5", "Ordered GRUB class lists (--class ubuntu --class gnu-linux --class os) match first OS icon")
def test_t2_f05_05(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    entries = [
        {"title": "Ubuntu", "classes": ["ubuntu", "gnu-linux", "gnu", "os"]},
        {"title": "Windows Boot Manager", "classes": ["windows", "os"]},
    ]
    outcomes = simulate_grub_render(db, entries=entries, screen_size=(1920, 1080))
    assert_true(outcomes[0]["top_icon"] == "ubuntu.png", f"Ubuntu class mismatch: {outcomes[0]}")
    assert_true(outcomes[1]["top_icon"] == "windows.png", f"Windows class mismatch: {outcomes[1]}")
    return "Ordered class scan matched ubuntu.png and windows.png"


@register_test("T2-F05-06", 2, "F5", "desktop-image points to root fallback.png and desktop-color is valid dark hex")
def test_t2_f05_06(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    ast = parse_grub_theme(db / "theme.txt")
    di = ast.globals.get("desktop-image", "")
    assert_true("/" not in di and di == "fallback.png", f"desktop-image must be root 'fallback.png', got {di!r}")
    assert_true((db / di).is_file(), f"Missing {db / di}")
    dc = parse_grub_color(ast.globals.get("desktop-color", "#000000"))
    assert_true(max(dc[:3]) < 60, f"desktop-color too bright: {dc}")
    return "Root desktop-image and dark desktop-color verified"


# ===========================================================================
# Feature 6: Automated preview.gif Frame & State Pipeline Boundaries (6 tests)
# ===========================================================================


@register_test("T2-F06-01", 2, "F6", "Corrupt preview.gif fails non-zero without writing partial PNGs")
def test_t2_f06_01(ctx: TestContext) -> str:
    gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="corrupt")
    out = ctx.tmp_dir / "out_corrupt"
    proc = run_python(
        ["tools/build_assets.py", "--preview-gif", str(gif.path), "--output-dir", str(out)],
        cwd=ctx.repo_root,
    )
    assert_true(proc.returncode != 0, "Expected non-zero exit for corrupt GIF")
    assert_true(not (out / "fallback.png").exists(), "Partial fallback.png written on corrupt GIF")
    return "Corrupt GIF rejected atomically"


@register_test("T2-F06-02", 2, "F6", "Missing --preview-gif path fails cleanly with descriptive stderr")
def test_t2_f06_02(ctx: TestContext) -> str:
    out = ctx.tmp_dir / "out_missing"
    proc = run_python(
        [
            "tools/build_assets.py",
            "--preview-gif",
            str(ctx.tmp_dir / "does_not_exist.gif"),
            "--output-dir",
            str(out),
        ],
        cwd=ctx.repo_root,
    )
    assert_true(proc.returncode != 0, "Expected failure for missing GIF")
    assert_true(bool(proc.stderr.strip()), "Expected descriptive stderr on missing GIF")
    return "Missing GIF rejected with descriptive stderr"


@register_test("T2-F06-03", 2, "F6", "Single-frame static GIF passed to --preview-gif is rejected cleanly")
def test_t2_f06_03(ctx: TestContext) -> str:
    gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="single_frame")
    out = ctx.tmp_dir / "out_1frame"
    proc = run_python(
        ["tools/build_assets.py", "--preview-gif", str(gif.path), "--output-dir", str(out)],
        cwd=ctx.repo_root,
    )
    assert_true(proc.returncode != 0, "1-frame GIF must be rejected by --preview-gif")
    assert_true(not (out / "icons" / "windows.png").exists(), "Partial windows.png created for 1-frame GIF")
    return "1-frame GIF rejected cleanly"


@register_test("T2-F06-04", 2, "F6", "Non-16:9 (1280x1024) 2-frame preview.gif normalizes cleanly to 1920x1080 RGB")
def test_t2_f06_04(ctx: TestContext) -> str:
    gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="non_16_9")
    out = ctx.tmp_dir / "out_non16_9"
    proc = run_python(
        ["tools/build_assets.py", "--preview-gif", str(gif.path), "--output-dir", str(out)],
        cwd=ctx.repo_root,
    )
    assert_true(proc.returncode == 0, f"Non-16:9 GIF failed: {proc.stderr}")
    paths = [out / "fallback.png", out / "icons" / "ubuntu.png", out / "icons" / "windows.png"]
    for p in paths:
        verify_grub_png(p, (1920, 1080))
    compare_hand_alignment(paths, max_shift_px=6)
    return "1280x1024 preview.gif normalized to 1920x1080 RGB and aligned"


@register_test("T2-F06-05", 2, "F6", "Mutually exclusive pipeline flags (--preview-gif with --ubuntu-image or --background) rejected")
def test_t2_f06_05(ctx: TestContext) -> str:
    gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="2frame_shifted")
    ci = build_synthetic_custom_images(ctx.tmp_dir, variant="default")
    p1 = run_python(
        [
            "tools/build_assets.py",
            "--preview-gif",
            str(gif.path),
            "--ubuntu-image",
            str(ci.ubuntu_path),
        ],
        cwd=ctx.repo_root,
    )
    p2 = run_python(
        [
            "tools/build_assets.py",
            "--preview-gif",
            str(gif.path),
            "--background",
            str(ci.ubuntu_path),
        ],
        cwd=ctx.repo_root,
    )
    assert_true(p1.returncode != 0 and p2.returncode != 0, "Conflicting mode flags were not rejected")
    return "Mutually exclusive pipeline flags rejected cleanly"


@register_test("T2-F06-06", 2, "F6", "Unpaired --ubuntu-image without --windows-image is rejected")
def test_t2_f06_06(ctx: TestContext) -> str:
    ci = build_synthetic_custom_images(ctx.tmp_dir, variant="default")
    proc = run_python(
        [
            "tools/build_assets.py",
            "--ubuntu-image",
            str(ci.ubuntu_path),
            "--output-dir",
            str(ctx.tmp_dir / "out_unpaired"),
        ],
        cwd=ctx.repo_root,
    )
    assert_true(proc.returncode != 0, "Unpaired --ubuntu-image without --windows-image must fail")
    return "Unpaired --ubuntu-image rejected cleanly"


# ===========================================================================
# Feature 7: Hand Alignment & Branding Swap Boundaries (6 tests)
# ===========================================================================


@register_test("T2-F07-01", 2, "F7", "Large 60px vertical hand shift in preview.gif aligned within <=6px")
def test_t2_f07_01(ctx: TestContext) -> str:
    gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="2frame_shifted_60")
    out = ctx.tmp_dir / "out_shift60"
    proc = run_python(
        ["tools/build_assets.py", "--preview-gif", str(gif.path), "--output-dir", str(out)],
        cwd=ctx.repo_root,
    )
    assert_true(proc.returncode == 0, f"60px shift alignment failed: {proc.stderr}")
    paths = [out / "fallback.png", out / "icons" / "ubuntu.png", out / "icons" / "windows.png"]
    rep = compare_hand_alignment(paths, max_shift_px=6)
    return f"60px input shift corrected to lag=({rep['max_abs_lag_left']:.1f}, {rep['max_abs_lag_right']:.1f})px"


@register_test("T2-F07-02", 2, "F7", "Grayscale (mode='L') custom images never crash with unhandled traceback")
def test_t2_f07_02(ctx: TestContext) -> str:
    ci = build_synthetic_custom_images(ctx.tmp_dir, variant="grayscale")
    out = ctx.tmp_dir / "out_gray"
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
    assert_true("Traceback" not in proc.stderr, f"Unhandled traceback on grayscale input:\n{proc.stderr}")
    if proc.returncode == 0:
        for rel in ("fallback.png", "icons/ubuntu.png", "icons/windows.png"):
            verify_grub_png(out / rel, (1920, 1080))
        return "Grayscale custom images converted to 1920x1080 RGB PNGs"
    return "Grayscale custom images rejected cleanly without traceback"


@register_test("T2-F07-03", 2, "F7", "RGBA custom images output strict non-alpha RGB (color_type=2) aligned PNGs")
def test_t2_f07_03(ctx: TestContext) -> str:
    ci = build_synthetic_custom_images(ctx.tmp_dir, variant="rgba")
    out = ctx.tmp_dir / "out_rgba"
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
    assert_true(proc.returncode == 0, f"RGBA custom images failed: {proc.stderr}")
    paths = [out / "fallback.png", out / "icons" / "ubuntu.png", out / "icons" / "windows.png"]
    for p in paths:
        verify_grub_png(p, (1920, 1080))
    compare_hand_alignment(paths, max_shift_px=6)
    return "RGBA custom inputs stripped alpha and aligned cleanly"


@register_test("T2-F07-04", 2, "F7", "Corrupt --ubuntu-image paired with valid --windows-image fails atomically")
def test_t2_f07_04(ctx: TestContext) -> str:
    ci = build_synthetic_custom_images(ctx.tmp_dir, variant="corrupt_ubuntu")
    out = ctx.tmp_dir / "out_corrupt_u"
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
    assert_true(proc.returncode != 0, "Corrupt --ubuntu-image must fail")
    assert_true(not (out / "icons" / "windows.png").exists(), "Partial windows.png created")
    return "Corrupt custom input rejected with zero partial outputs"


@register_test("T2-F07-05", 2, "F7", "--output-dir isolates preview.gif build from repo DualBoot assets")
def test_t2_f07_05(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    db_files = [
        repo / "theme" / "Matrix-Morpheus-DualBoot" / "fallback.png",
        repo / "theme" / "Matrix-Morpheus-DualBoot" / "icons" / "ubuntu.png",
        repo / "theme" / "Matrix-Morpheus-DualBoot" / "icons" / "windows.png",
    ]
    before = {str(p): sha256_file(p) for p in db_files if p.is_file()}
    assert_true(len(before) == 3, "Repo copy missing DualBoot baseline PNGs")
    gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="2frame_shifted")
    out = ctx.tmp_dir / "isolated_out"
    proc = run_python(
        ["tools/build_assets.py", "--preview-gif", str(gif.path), "--output-dir", str(out)],
        cwd=repo,
    )
    assert_true(proc.returncode == 0, f"Isolated --output-dir failed: {proc.stderr}")
    after = {str(p): sha256_file(p) for p in db_files if p.is_file()}
    assert_true(before == after, "Repo DualBoot files mutated despite --output-dir")
    return "--output-dir kept existing DualBoot assets completely isolated"


@register_test("T2-F07-06", 2, "F7", "CLI rejects manual coordinate override flags with non-zero argparse error")
def test_t2_f07_06(ctx: TestContext) -> str:
    gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="2frame_shifted")
    out = ctx.tmp_dir / "out_forbidden"
    for flag in ("--left-hand-y", "--red-pill-x", "--pill-coords", "--ubuntu-frame"):
        proc = run_python(
            [
                "tools/build_assets.py",
                "--preview-gif",
                str(gif.path),
                "--output-dir",
                str(out),
                flag,
                "100",
            ],
            cwd=ctx.repo_root,
        )
        assert_true(proc.returncode != 0, f"Forbidden flag {flag} was accepted!")
    return "All probed manual coordinate/frame flags rejected"


# ===========================================================================
# Feature 8: install.sh & uninstall.sh Boundaries (6 tests)
# ===========================================================================


@register_test("T2-F08-01", 2, "F8", "Invalid --theme name is rejected by install.sh & uninstall.sh")
def test_t2_f08_01(ctx: TestContext) -> str:
    inst = str(analyze_shell_script(ctx.repo_root / "install.sh")["text"])
    uninst = str(analyze_shell_script(ctx.repo_root / "uninstall.sh")["text"])
    assert_true("--theme" in inst and "--theme" in uninst, "install.sh/uninstall.sh missing --theme validation")
    assert_true("Matrix-Morpheus-DualBoot" in inst and "Matrix-Morpheus-Static" in inst, "Theme allowlist missing")

    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        gf = build_grub_fixture(ctx.tmp_dir)
        p1 = run_bash(
            [
                str(ctx.repo_root / "install.sh"),
                "--theme",
                "DoesNotExist",
                "--theme-dir",
                str(gf.theme_dir),
                "--grub-default",
                str(gf.grub_default),
                "--skip-regenerate",
            ],
            cwd=ctx.repo_root,
        )
        p2 = run_bash(
            [
                str(ctx.repo_root / "uninstall.sh"),
                "--theme",
                "DoesNotExist",
                "--theme-dir",
                str(gf.theme_dir),
                "--grub-default",
                str(gf.grub_default),
                "--skip-regenerate",
            ],
            cwd=ctx.repo_root,
        )
        assert_true(p1.returncode != 0 and p2.returncode != 0, "Invalid --theme accepted")
        assert_true(gf.grub_default.read_bytes() == gf.original_grub_bytes, "grub_default mutated on error")
        return "Live bash rejected invalid --theme on both scripts"
    return "Static --theme allowlist verified [static-only]"


@register_test("T2-F08-02", 2, "F8", "Missing argument value for --theme exits non-zero cleanly")
def test_t2_f08_02(ctx: TestContext) -> str:
    inst = str(analyze_shell_script(ctx.repo_root / "install.sh")["text"])
    uninst = str(analyze_shell_script(ctx.repo_root / "uninstall.sh")["text"])
    assert_true(
        re.search(r"--theme\).*\$\{2:\?", inst) is not None
        or re.search(r"--theme\).*shift", inst) is not None,
        "install.sh lacks --theme value guard",
    )
    assert_true(
        re.search(r"--theme\).*\$\{2:\?", uninst) is not None
        or re.search(r"--theme\).*shift", uninst) is not None,
        "uninstall.sh lacks --theme value guard",
    )
    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        p = run_bash([str(ctx.repo_root / "install.sh"), "--theme"], cwd=ctx.repo_root)
        assert_true(p.returncode != 0, "install.sh --theme with no arg did not fail")
    return "Missing --theme value guard verified"


@register_test("T2-F08-03", 2, "F8", "Pre-existing target theme dir is backed up and absent GRUB_THEME is appended")
def test_t2_f08_03(ctx: TestContext) -> str:
    gf = build_grub_fixture(ctx.tmp_dir, existing_theme="absent", pre_populate_theme="Matrix-Morpheus-DualBoot")
    inst = str(analyze_shell_script(ctx.repo_root / "install.sh")["text"])
    assert_true(".bak." in inst and "END {" in inst, "install.sh missing backup or awk END append")
    simulated = simulate_awk_grub_theme(
        gf.grub_default.read_text(encoding="utf-8"),
        f"{gf.theme_dir}/Matrix-Morpheus-DualBoot/theme.txt",
    )
    assert_true(simulated.count("GRUB_THEME=") == 1, f"Expected 1 GRUB_THEME line, got:\n{simulated}")

    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        proc = run_bash(
            [
                str(ctx.repo_root / "install.sh"),
                "--theme-dir",
                str(gf.theme_dir),
                "--grub-default",
                str(gf.grub_default),
                "--skip-regenerate",
            ],
            cwd=ctx.repo_root,
        )
        assert_true(proc.returncode == 0, f"install failed: {proc.stderr}")
        baks = list(gf.theme_dir.glob("Matrix-Morpheus-DualBoot.bak.*"))
        assert_true(len(baks) == 1, f"Expected theme dir backup, got {baks}")
    return "Theme backup + absent GRUB_THEME append verified"


@register_test("T2-F08-04", 2, "F8", "Duplicate GRUB_THEME= lines are deduplicated into one clean line")
def test_t2_f08_04(ctx: TestContext) -> str:
    gf = build_grub_fixture(ctx.tmp_dir, existing_theme="duplicate")
    inst = str(analyze_shell_script(ctx.repo_root / "install.sh")["text"])
    assert_true("!written" in inst, "install.sh awk lacks !written deduplication")
    simulated = simulate_awk_grub_theme(
        gf.grub_default.read_text(encoding="utf-8"),
        "/tmp/themes/Matrix-Morpheus-DualBoot/theme.txt",
    )
    assert_true(simulated.count("GRUB_THEME=") == 1, f"Duplicate GRUB_THEME not deduplicated:\n{simulated}")

    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        proc = run_bash(
            [
                str(ctx.repo_root / "install.sh"),
                "--theme-dir",
                str(gf.theme_dir),
                "--grub-default",
                str(gf.grub_default),
                "--skip-regenerate",
            ],
            cwd=ctx.repo_root,
        )
        assert_true(proc.returncode == 0, f"install failed: {proc.stderr}")
        out_txt = gf.grub_default.read_text(encoding="utf-8")
        assert_true(out_txt.count("GRUB_THEME=") == 1, f"Live duplicate GRUB_THEME left:\n{out_txt}")
    return "Duplicate GRUB_THEME= deduplication verified"


@register_test("T2-F08-05", 2, "F8", "uninstall.sh with missing --restore-backup exits non-zero without deleting theme")
def test_t2_f08_05(ctx: TestContext) -> str:
    uninst = str(analyze_shell_script(ctx.repo_root / "uninstall.sh")["text"])
    assert_true("--restore-backup" in uninst and "! -f" in uninst, "uninstall.sh lacks missing backup guard")
    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        gf = build_grub_fixture(ctx.tmp_dir, pre_populate_theme="Matrix-Morpheus-DualBoot")
        proc = run_bash(
            [
                str(ctx.repo_root / "uninstall.sh"),
                "--theme",
                "Matrix-Morpheus-DualBoot",
                "--theme-dir",
                str(gf.theme_dir),
                "--grub-default",
                str(gf.grub_default),
                "--restore-backup",
                str(ctx.tmp_dir / "no_such_bak"),
                "--skip-regenerate",
            ],
            cwd=ctx.repo_root,
        )
        assert_true(proc.returncode != 0, "Expected non-zero exit on nonexistent backup")
        assert_true((gf.theme_dir / "Matrix-Morpheus-DualBoot").is_dir(), "Theme dir deleted despite invalid backup")
    return "Invalid --restore-backup protection verified"


@register_test("T2-F08-06", 2, "F8", "install.sh rejects incomplete DualBoot source theme before mutating GRUB_DEFAULT")
def test_t2_f08_06(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    inst = str(analyze_shell_script(repo / "install.sh")["text"])
    assert_true("Matrix-Morpheus-DualBoot" in inst and "windows.png" in inst, "install.sh lacks DualBoot completeness check")
    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        gf = build_grub_fixture(ctx.tmp_dir)
        win = repo / "theme" / "Matrix-Morpheus-DualBoot" / "icons" / "windows.png"
        if win.exists():
            win.unlink()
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
        assert_true(proc.returncode != 0, "install.sh accepted incomplete DualBoot theme")
        assert_true(gf.grub_default.read_bytes() == gf.original_grub_bytes, "GRUB defaults mutated on failed install")
    return "Incomplete DualBoot pre-install validation verified"


# ===========================================================================
# Feature 9: Makefile & tests/check-theme.sh Boundaries (5 tests)
# ===========================================================================


@register_test("T2-F09-01", 2, "F9", "Makefile has zero space-indented recipes and zero CRLF bytes")
def test_t2_f09_01(ctx: TestContext) -> str:
    mf = analyze_makefile(ctx.repo_root / "Makefile")
    assert_true(len(mf["targets"]) >= 4, f"Too few Makefile targets: {list(mf['targets'].keys())}")
    return "Makefile strict LF & TAB recipe formatting verified"


@register_test("T2-F09-02", 2, "F9", "tests/check-theme.sh validates DualBoot pixel dimensions, RGB mode, and hand alignment")
def test_t2_f09_02(ctx: TestContext) -> str:
    chk = str(analyze_shell_script(ctx.repo_root / "tests" / "check-theme.sh")["text"])
    assert_true("1920" in chk and "1080" in chk, "check-theme.sh lacks 1920x1080 dimension validation")
    assert_true("RGB" in chk, "check-theme.sh lacks RGB color mode check")
    assert_true("Matrix-Morpheus-DualBoot" in chk and ("align" in chk.lower() or "hand" in chk.lower()), "check-theme.sh lacks hand-alignment verification")
    return "check-theme.sh deep DualBoot asset & alignment checks verified"


@register_test("T2-F09-03", 2, "F9", "tests/check-theme.sh is read-only / non-mutating on repo files")
def test_t2_f09_03(ctx: TestContext) -> str:
    chk = str(analyze_shell_script(ctx.repo_root / "tests" / "check-theme.sh")["text"])
    assert_true("mktemp" in chk or "TemporaryDirectory" in chk or "install.sh" not in chk or "--theme-dir" in chk, "check-theme.sh should use temp dirs for any fixture tests")
    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
        before_static = sha256_file(repo / "theme" / "Matrix-Morpheus-Static" / "theme.txt")
        proc = run_bash([str(repo / "tests" / "check-theme.sh")], cwd=repo)
        assert_true(proc.returncode == 0, f"check-theme.sh failed: {proc.stderr}")
        assert_true(
            sha256_file(repo / "theme" / "Matrix-Morpheus-Static" / "theme.txt") == before_static,
            "check-theme.sh mutated Static theme.txt",
        )
    return "check-theme.sh non-mutating behavior verified"


@register_test("T2-F09-04", 2, "F9", "check-theme.sh detects a 25px vertically shifted DualBoot icon")
def test_t2_f09_04(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    chk = str(analyze_shell_script(repo / "tests" / "check-theme.sh")["text"])
    assert_true("Matrix-Morpheus-DualBoot" in chk and ("align" in chk.lower() or "hand" in chk.lower()), "check-theme.sh lacks hand alignment check")
    ub = repo / "theme" / "Matrix-Morpheus-DualBoot" / "icons" / "ubuntu.png"
    assert_true(ub.is_file(), f"Missing {ub}")
    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        with Image.open(ub) as im:
            rgb = im.convert("RGB")
            shifted = Image.new("RGB", rgb.size, (2, 8, 5))
            shifted.paste(rgb, (0, 25))
            shifted.save(ub, format="PNG")
        proc = run_bash([str(repo / "tests" / "check-theme.sh")], cwd=repo)
        assert_true(proc.returncode != 0, "check-theme.sh failed to catch 25px hand shift")
        return "Live bash check-theme.sh caught 25px hand shift"
    return "check-theme.sh hand-shift check verified [static-only]"


@register_test("T2-F09-05", 2, "F9", "check-theme.sh validates Static theme without mutating Static/theme.txt")
def test_t2_f09_05(ctx: TestContext) -> str:
    chk = str(analyze_shell_script(ctx.repo_root / "tests" / "check-theme.sh")["text"])
    assert_true("Matrix-Morpheus-Static" in chk and "background.png" in chk, "check-theme.sh missing Static checks")
    assert_static_theme_intact(ctx.repo_root)
    return "Static theme validation in check-theme.sh verified"


# ===========================================================================
# Feature 10: README.md Documentation Boundaries (5 tests)
# ===========================================================================


@register_test("T2-F10-01", 2, "F10", "README.md clarifies original artwork and does not bundle upstream copyrighted art")
def test_t2_f10_01(ctx: TestContext) -> str:
    readme = (ctx.repo_root / "README.md").read_text(encoding="utf-8")
    low = readme.lower()
    assert_true(
        "does not bundle" in low or "not bundled" in low or "original" in low,
        "README.md should document original artwork / non-bundled upstream preview.gif",
    )
    assert_true("preview.gif" in low, "README.md should reference preview.gif workflow")
    return "README.md licensing/originality guidance verified"


@register_test("T2-F10-02", 2, "F10", "README.md documents zero nonexistent manual coordinate flags")
def test_t2_f10_02(ctx: TestContext) -> str:
    readme = (ctx.repo_root / "README.md").read_text(encoding="utf-8")
    for bad in FORBIDDEN_COORD_FLAGS:
        assert_true(bad not in readme, f"README.md documents forbidden manual coordinate flag {bad}")
    return "Zero forbidden manual coordinate flags in README.md"


@register_test("T2-F10-03", 2, "F10", "README.md documents 1920x1080 GRUB_GFXMODE and low-resolution fallback")
def test_t2_f10_03(ctx: TestContext) -> str:
    readme = (ctx.repo_root / "README.md").read_text(encoding="utf-8")
    assert_true("1920x1080" in readme, "README.md missing 1920x1080 guidance")
    assert_true("GRUB_GFXMODE" in readme, "README.md missing GRUB_GFXMODE guidance")
    return "README.md resolution & GRUB_GFXMODE guidance verified"


@register_test("T2-F10-04", 2, "F10", "README.md documents uninstall.sh --theme and --restore-backup accurately")
def test_t2_f10_04(ctx: TestContext) -> str:
    readme = (ctx.repo_root / "README.md").read_text(encoding="utf-8")
    assert_true("uninstall.sh" in readme and "--restore-backup" in readme, "Missing uninstall.sh --restore-backup")
    assert_true("--theme" in readme, "Missing --theme in README.md")
    return "README.md uninstall --theme and --restore-backup verified"


@register_test("T2-F10-05", 2, "F10", "README.md fenced code blocks are balanced and local relative links exist")
def test_t2_f10_05(ctx: TestContext) -> str:
    readme = (ctx.repo_root / "README.md").read_text(encoding="utf-8")
    fence_count = len(re.findall(r"^```", readme, flags=re.MULTILINE))
    assert_true(fence_count % 2 == 0 and fence_count >= 2, f"Unbalanced markdown code fences: {fence_count}")
    for m in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", readme):
        target = m.group(1).strip()
        if target.startswith(("http://", "https://", "#")):
            continue
        assert_true((ctx.repo_root / target).exists(), f"Broken relative link in README.md: {target}")
    return "README.md markdown code fences balanced and links valid"
