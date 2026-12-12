"""Tier 4 Real-World Application Workflow E2E Tests (6 workflows)."""

from __future__ import annotations

import re

from tests.e2e.common import (
    FORBIDDEN_HELP_REGEX,
    TestContext,
    analyze_makefile,
    analyze_shell_script,
    assert_pill_dominance_and_branding,
    assert_static_theme_intact,
    assert_true,
    compare_hand_alignment,
    measure_hand_silhouette_levels,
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


@register_test(
    "T4-WF-01",
    4,
    "F1+F2+F3+F4+F5+F8+F9",
    "Fresh DualBoot default build -> validate -> GRUB simulate -> install -> uninstall & restore",
)
def test_t4_wf_01(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    assert_static_theme_intact(repo)

    # 1. Build default DualBoot assets into staged repo copy
    proc = run_python(
        ["tools/build_assets.py", "--theme", "Matrix-Morpheus-DualBoot"],
        cwd=repo,
    )
    assert_true(proc.returncode == 0, f"Default DualBoot build failed: {proc.stderr}")
    assert_static_theme_intact(repo)

    # 2. Validate PNGs, hand alignment, pill dominance & branding, and theme.txt
    db = repo / "theme" / "Matrix-Morpheus-DualBoot"
    paths = [db / "fallback.png", db / "icons" / "ubuntu.png", db / "icons" / "windows.png"]
    for p in paths:
        verify_grub_png(p, (1920, 1080), min_bytes=10240)
    compare_hand_alignment(paths, max_shift_px=2)
    for p in paths:
        m = measure_hand_silhouette_levels(p)
        assert_true(
            abs(float(m["left"]["top_y"]) - float(m["right"]["top_y"])) <= 8.0,
            f"L-vs-R mismatch in {p.name}",
        )
    ref = repo / "assets" / "user_reference.jpg"
    assert_pill_dominance_and_branding(*paths, source_red_frame=ref if ref.is_file() else None)
    verify_dualboot_theme_structure(db)

    # 3. Simulate GRUB 1080p & 720p rendering across all entry classes
    oc_1080 = simulate_grub_render(db, screen_size=(1920, 1080))
    assert_true(
        oc_1080[0]["top_icon"] == "ubuntu.png" and oc_1080[0]["visible_texts"] == [],
        "Ubuntu 1080p simulation failed",
    )
    assert_true(
        oc_1080[1]["top_icon"] == "windows.png" and oc_1080[1]["visible_texts"] == [],
        "Windows 1080p simulation failed",
    )
    assert_true(
        oc_1080[2]["top_icon"] is None and "Advanced options for Ubuntu" in oc_1080[2]["visible_texts"],
        "Advanced options 1080p simulation failed",
    )
    assert_true(
        oc_1080[3]["top_icon"] is None and "UEFI Firmware Settings" in oc_1080[3]["visible_texts"],
        "UEFI 1080p simulation failed",
    )
    oc_720 = simulate_grub_render(db, screen_size=(1280, 720))
    assert_true(all(len(o["visible_texts"]) >= 1 for o in oc_720), "720p fallback simulation failed")

    # 4. Validate installer/uninstaller & check-theme.sh (static + live if bash available)
    inst_txt = str(analyze_shell_script(repo / "install.sh")["text"])
    uninst_txt = str(analyze_shell_script(repo / "uninstall.sh")["text"])
    assert_true("--theme" in inst_txt and "--theme" in uninst_txt, "install/uninstall missing --theme")
    analyze_shell_script(repo / "tests" / "check-theme.sh")

    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        p_chk = run_bash([str(repo / "tests" / "check-theme.sh")], cwd=repo)
        assert_true(p_chk.returncode == 0, f"check-theme.sh failed: {p_chk.stderr}")
        gf = build_grub_fixture(ctx.tmp_dir, existing_theme="other")
        p_in = run_bash(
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
        assert_true(p_in.returncode == 0, f"install.sh failed: {p_in.stderr}")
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
        assert_true(p_out.returncode == 0, f"uninstall.sh failed: {p_out.stderr}")
        assert_true(gf.grub_default.read_bytes() == gf.original_grub_bytes, "Backup not restored byte-for-byte")
    return "End-to-end DualBoot default build, simulation, and lifecycle verified"


@register_test(
    "T4-WF-02",
    4,
    "F2+F3+F4+F5+F6+F7",
    "Upstream-style shifted preview.gif -> auto-align & Arch->Ubuntu/Windows swap -> GRUB sim",
)
def test_t4_wf_02(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="2frame_shifted_60", decoy_logo=True)
    db = repo / "theme" / "Matrix-Morpheus-DualBoot"
    assert_true((db / "theme.txt").is_file(), "Missing DualBoot theme.txt")

    proc = run_python(
        [
            "tools/build_assets.py",
            "--preview-gif",
            str(gif.path),
            "--output-dir",
            str(db),
        ],
        cwd=repo,
    )
    assert_true(proc.returncode == 0, f"--preview-gif pipeline failed: {proc.stderr}")
    paths = [db / "fallback.png", db / "icons" / "ubuntu.png", db / "icons" / "windows.png"]
    for p in paths:
        verify_grub_png(p, (1920, 1080), min_bytes=10240)
    rep = compare_hand_alignment(paths, max_shift_px=6)
    assert_pill_dominance_and_branding(
        *paths, source_red_frame=gif.red_preview_path, source_blue_frame=gif.blue_preview_path
    )
    outcomes = simulate_grub_render(db, screen_size=(1920, 1080))
    assert_true(outcomes[0]["top_icon"] == "ubuntu.png" and outcomes[1]["top_icon"] == "windows.png", "GRUB sim failed")
    return f"60px-shifted preview.gif aligned (lag_l={rep['max_abs_lag_left']:.1f}px), branded, and simulated"


@register_test(
    "T4-WF-03",
    4,
    "F3+F5+F6+F7",
    "Mixed-format custom images (2560x1440 JPEG + 1200x1200 RGBA, no neutral) -> aligned 1920x1080 GRUB assets",
)
def test_t4_wf_03(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    ci = build_synthetic_custom_images(ctx.tmp_dir, variant="mixed_format")
    db = repo / "theme" / "Matrix-Morpheus-DualBoot"
    assert_true((db / "theme.txt").is_file(), "Missing DualBoot theme.txt")

    proc = run_python(
        [
            "tools/build_assets.py",
            "--ubuntu-image",
            str(ci.ubuntu_path),
            "--windows-image",
            str(ci.windows_path),
            "--output-dir",
            str(db),
        ],
        cwd=repo,
    )
    assert_true(proc.returncode == 0, f"Custom mixed-format pipeline failed: {proc.stderr}")
    paths = [db / "fallback.png", db / "icons" / "ubuntu.png", db / "icons" / "windows.png"]
    for p in paths:
        verify_grub_png(p, (1920, 1080))
    compare_hand_alignment(paths, max_shift_px=6)
    assert_pill_dominance_and_branding(*paths)
    simulate_grub_render(db, screen_size=(1920, 1080))
    return "Mixed-format JPEG+RGBA custom workflow verified end-to-end"


@register_test(
    "T4-WF-04",
    4,
    "F1+F6+F8+F9",
    "Dual-theme coexistence: legacy Static build + DualBoot build + Static/DualBoot switch & uninstall",
)
def test_t4_wf_04(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    sf = build_static_fixtures(ctx.tmp_dir)

    p_st = run_python(
        [
            "tools/build_assets.py",
            "--theme",
            "Matrix-Morpheus-Static",
            "--background",
            str(sf.multi_frame_gif),
            "--frame",
            "1",
            "--class-image",
            f"ubuntu={sf.rgba_icon_png}",
        ],
        cwd=repo,
    )
    assert_true(p_st.returncode == 0, f"Static legacy build failed: {p_st.stderr}")
    verify_grub_png(repo / "theme" / "Matrix-Morpheus-Static" / "background.png", (1920, 1080))
    verify_grub_png(repo / "theme" / "Matrix-Morpheus-Static" / "icons" / "ubuntu.png", (96, 96))
    assert_static_theme_intact(repo)

    p_db = run_python(
        ["tools/build_assets.py", "--theme", "Matrix-Morpheus-DualBoot"],
        cwd=repo,
    )
    assert_true(p_db.returncode == 0, f"DualBoot build failed: {p_db.stderr}")
    db = repo / "theme" / "Matrix-Morpheus-DualBoot"
    verify_dualboot_theme_structure(db)

    inst = str(analyze_shell_script(repo / "install.sh")["text"])
    uninst = str(analyze_shell_script(repo / "uninstall.sh")["text"])
    assert_true("Matrix-Morpheus-Static" in inst and "Matrix-Morpheus-DualBoot" in inst, "Missing dual-theme support")
    assert_true("--theme" in uninst, "Missing --theme in uninstall.sh")

    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        gf = build_grub_fixture(ctx.tmp_dir, existing_theme="other")
        for theme in ("Matrix-Morpheus-Static", "Matrix-Morpheus-DualBoot"):
            pin = run_bash(
                [
                    str(repo / "install.sh"),
                    "--theme",
                    theme,
                    "--theme-dir",
                    str(gf.theme_dir),
                    "--grub-default",
                    str(gf.grub_default),
                    "--skip-regenerate",
                ],
                cwd=repo,
            )
            assert_true(pin.returncode == 0, f"Install {theme} failed: {pin.stderr}")
        baks = sorted(ctx.tmp_dir.glob("grub_default.bak.matrix-morpheus-*"))
        assert_true(len(baks) >= 1, "No backup created")
        pout = run_bash(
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
        assert_true(pout.returncode == 0, f"Uninstall failed: {pout.stderr}")
        assert_true(gf.grub_default.read_bytes() == gf.original_grub_bytes, "Defaults not restored")
    return "Static & DualBoot coexistence and theme switching verified"


@register_test(
    "T4-WF-05",
    4,
    "F5+F6+F7+F8",
    "Atomic error recovery: invalid inputs & incomplete themes leave valid assets/GRUB untouched",
)
def test_t4_wf_05(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    # Build valid staged DualBoot first
    p_ok = run_python(["tools/build_assets.py", "--theme", "Matrix-Morpheus-DualBoot"], cwd=repo)
    assert_true(p_ok.returncode == 0, f"Initial DualBoot build failed: {p_ok.stderr}")
    db = repo / "theme" / "Matrix-Morpheus-DualBoot"
    tracked = [
        db / "theme.txt",
        db / "fallback.png",
        db / "icons" / "ubuntu.png",
        db / "icons" / "windows.png",
        repo / "theme" / "Matrix-Morpheus-Static" / "theme.txt",
    ]
    snap_before = {str(p): sha256_file(p) for p in tracked}

    corrupt_gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="corrupt", filename="bad.gif")
    one_gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="single_frame", filename="one.gif")
    valid_gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="2frame_shifted", filename="ok.gif")

    bad_cmds = [
        ["tools/build_assets.py", "--preview-gif", str(corrupt_gif.path), "--output-dir", str(db)],
        ["tools/build_assets.py", "--preview-gif", str(one_gif.path), "--output-dir", str(db)],
        ["tools/build_assets.py", "--preview-gif", str(valid_gif.path), "--output-dir", str(db), "--left-hand-y", "500"],
    ]
    for cmd in bad_cmds:
        pr = run_python(cmd, cwd=repo)
        assert_true(pr.returncode != 0, f"Expected failure for {cmd}")

    snap_after = {str(p): sha256_file(p) for p in tracked}
    assert_true(snap_before == snap_after, "Valid DualBoot/Static files mutated during failed runs!")

    inst_txt = str(analyze_shell_script(repo / "install.sh")["text"])
    assert_true("--theme" in inst_txt and "windows.png" in inst_txt, "install.sh lacks theme/asset guards")
    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        gf = build_grub_fixture(ctx.tmp_dir)
        p_bad_theme = run_bash(
            [
                str(repo / "install.sh"),
                "--theme",
                "InvalidTheme",
                "--theme-dir",
                str(gf.theme_dir),
                "--grub-default",
                str(gf.grub_default),
                "--skip-regenerate",
            ],
            cwd=repo,
        )
        assert_true(p_bad_theme.returncode != 0, "InvalidTheme accepted")
        (db / "fallback.png").unlink()
        p_inc = run_bash(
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
        assert_true(p_inc.returncode != 0, "Incomplete DualBoot installed")
        assert_true(gf.grub_default.read_bytes() == gf.original_grub_bytes, "GRUB defaults mutated on failed install")
    return "Atomic error recovery preserved valid theme & GRUB defaults across all failures"


@register_test(
    "T4-WF-06",
    4,
    "F1+F2+F3+F4+F5+F6+F7+F8+F9+F10",
    "Documentation-driven onboarding audit across README.md, CLI --help, Makefile, check-theme.sh & DualBoot theme",
)
def test_t4_wf_06(ctx: TestContext) -> str:
    readme = (ctx.repo_root / "README.md").read_text(encoding="utf-8")
    low = readme.lower()

    # Verify themes, flags, keys, resolution, and caveats in README.md
    for token in (
        "Matrix-Morpheus-Static",
        "Matrix-Morpheus-DualBoot",
        "--theme",
        "--preview-gif",
        "--ubuntu-image",
        "--windows-image",
        "--neutral-image",
        "--restore-backup",
        "1920x1080",
        "GRUB_GFXMODE",
    ):
        assert_true(token in readme, f"README.md missing '{token}'")

    for key_kw in ("up", "down", "enter", "esc", "advanced options", "uefi"):
        assert_true(key_kw in low, f"README.md missing '{key_kw}'")

    assert_true(FORBIDDEN_HELP_REGEX.search(readme) is None, "Forbidden coordinate flag found in README.md")

    # Cross-check live CLI --help, Makefile, check-theme.sh, DualBoot theme, Static theme
    hp = run_python(["tools/build_assets.py", "--help"], cwd=ctx.repo_root)
    assert_true(hp.returncode == 0, "build_assets.py --help failed")
    for fl in ("--theme", "--preview-gif", "--ubuntu-image", "--windows-image", "--neutral-image"):
        assert_true(fl in hp.stdout, f"build_assets.py --help missing {fl}")

    mf = analyze_makefile(ctx.repo_root / "Makefile")
    for tgt in ("assets", "check", "install", "uninstall"):
        assert_true(tgt in mf["targets"], f"Makefile missing {tgt}")

    analyze_shell_script(ctx.repo_root / "tests" / "check-theme.sh")
    assert_static_theme_intact(ctx.repo_root)
    verify_dualboot_theme_structure(ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot")
    return "Full documentation, CLI, Makefile, and DualBoot/Static onboarding audit passed"
