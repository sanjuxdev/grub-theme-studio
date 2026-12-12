"""Tier 3 Cross-Feature Pairwise Interaction E2E Tests (12 tests)."""

from __future__ import annotations

import shutil

from tests.e2e.common import (
    FORBIDDEN_HELP_REGEX,
    TestContext,
    analyze_makefile,
    analyze_shell_script,
    assert_pill_dominance_and_branding,
    assert_static_theme_intact,
    assert_true,
    compare_hand_alignment,
    register_test,
    run_bash,
    run_python,
    sha256_file,
    simulate_awk_grub_theme,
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


@register_test("T3-PW-01", 3, "F1+F2+F3", "DualBoot build produces level Red/Blue assets while preserving Static theme")
def test_t3_pw_01(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    bg_before = sha256_file(repo / "theme" / "Matrix-Morpheus-Static" / "background.png")
    out = ctx.tmp_dir / "db_out"
    proc = run_python(
        [
            "tools/build_assets.py",
            "--theme",
            "Matrix-Morpheus-DualBoot",
            "--output-dir",
            str(out),
        ],
        cwd=repo,
    )
    assert_true(proc.returncode == 0, f"DualBoot build failed: {proc.stderr}")
    paths = [out / "fallback.png", out / "icons" / "ubuntu.png", out / "icons" / "windows.png"]
    for p in paths:
        verify_grub_png(p, (1920, 1080), min_bytes=10240)
    compare_hand_alignment(paths, max_shift_px=2)
    assert_pill_dominance_and_branding(*paths)
    assert_static_theme_intact(repo)
    assert_true(
        sha256_file(repo / "theme" / "Matrix-Morpheus-Static" / "background.png") == bg_before,
        "Static background.png changed",
    )
    return "DualBoot default generation + Static preservation verified"


@register_test("T3-PW-02", 3, "F1+F6+F7", "Building DualBoot from preview.gif and Static from background leaves Static/theme.txt intact")
def test_t3_pw_02(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="2frame_shifted")
    sf = build_static_fixtures(ctx.tmp_dir)
    out = ctx.tmp_dir / "db_gif"
    p1 = run_python(
        [
            "tools/build_assets.py",
            "--theme",
            "Matrix-Morpheus-DualBoot",
            "--preview-gif",
            str(gif.path),
            "--output-dir",
            str(out),
        ],
        cwd=repo,
    )
    p2 = run_python(
        [
            "tools/build_assets.py",
            "--theme",
            "Matrix-Morpheus-Static",
            "--background",
            str(sf.still_photo_jpg),
        ],
        cwd=repo,
    )
    assert_true(p1.returncode == 0 and p2.returncode == 0, f"Builds failed: {p1.stderr} | {p2.stderr}")
    paths = [out / "fallback.png", out / "icons" / "ubuntu.png", out / "icons" / "windows.png"]
    for p in paths:
        verify_grub_png(p, (1920, 1080))
    compare_hand_alignment(paths, max_shift_px=6)
    assert_pill_dominance_and_branding(*paths, gif.red_preview_path, gif.blue_preview_path)
    verify_grub_png(repo / "theme" / "Matrix-Morpheus-Static" / "background.png", (1920, 1080))
    assert_static_theme_intact(repo)
    return "DualBoot preview.gif + Static legacy build coexisted safely"


@register_test("T3-PW-03", 3, "F2+F4+F5", "DualBoot artwork + theme.txt render cleanly at 1080p and 720p in GRUB simulator")
def test_t3_pw_03(ctx: TestContext) -> str:
    db = ctx.repo_root / "theme" / "Matrix-Morpheus-DualBoot"
    verify_dualboot_theme_structure(db)
    oc_1080 = simulate_grub_render(db, screen_size=(1920, 1080))
    assert_true(oc_1080[0]["top_icon"] == "ubuntu.png" and oc_1080[0]["visible_texts"] == [], "1080p Ubuntu failed")
    assert_true(oc_1080[1]["top_icon"] == "windows.png" and oc_1080[1]["visible_texts"] == [], "1080p Windows failed")
    assert_true("Advanced options for Ubuntu" in oc_1080[2]["visible_texts"], "1080p Advanced options hidden")
    assert_true("UEFI Firmware Settings" in oc_1080[3]["visible_texts"], "1080p UEFI hidden")
    oc_720 = simulate_grub_render(db, screen_size=(1280, 720))
    assert_true(all(len(o["visible_texts"]) >= 1 and not o["occluded_full"] for o in oc_720), "720p fallback failed")
    return "DualBoot theme.txt + artwork passed 1080p and 720p GRUB simulation"


@register_test("T3-PW-04", 3, "F3+F6+F7", "Inverted-order preview.gif [Neutral, Blue, Red] classifies, aligns, and swaps logos")
def test_t3_pw_04(ctx: TestContext) -> str:
    gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="3frame_reordered")
    out = ctx.tmp_dir / "pw04"
    proc = run_python(
        ["tools/build_assets.py", "--preview-gif", str(gif.path), "--output-dir", str(out)],
        cwd=ctx.repo_root,
    )
    assert_true(proc.returncode == 0, f"build failed: {proc.stderr}")
    paths = [out / "fallback.png", out / "icons" / "ubuntu.png", out / "icons" / "windows.png"]
    for p in paths:
        verify_grub_png(p, (1920, 1080))
    compare_hand_alignment(paths, max_shift_px=6)
    assert_pill_dominance_and_branding(*paths, gif.red_preview_path, gif.blue_preview_path)
    return "Reordered 3-frame preview.gif classified, aligned, and branded accurately"


@register_test("T3-PW-05", 3, "F3+F4+F7", "Unbranded plain pills in preview.gif gain Ubuntu/Windows logos & pass GRUB sim")
def test_t3_pw_05(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    gif = build_synthetic_preview_gif(ctx.tmp_dir, variant="unbranded_2frame")
    db = repo / "theme" / "Matrix-Morpheus-DualBoot"
    assert_true((db / "theme.txt").is_file(), "Repo missing DualBoot theme.txt")
    proc = run_python(
        ["tools/build_assets.py", "--preview-gif", str(gif.path), "--output-dir", str(db)],
        cwd=repo,
    )
    assert_true(proc.returncode == 0, f"Unbranded GIF build failed: {proc.stderr}")
    paths = [db / "fallback.png", db / "icons" / "ubuntu.png", db / "icons" / "windows.png"]
    compare_hand_alignment(paths, max_shift_px=6)
    assert_pill_dominance_and_branding(*paths, gif.red_preview_path, gif.blue_preview_path)
    outcomes = simulate_grub_render(db, screen_size=(1920, 1080))
    assert_true(outcomes[0]["top_icon"] == "ubuntu.png" and outcomes[1]["top_icon"] == "windows.png", "GRUB sim failed")
    return "Unbranded pills received distinct Ubuntu/Windows logos and passed GRUB simulation"


@register_test("T3-PW-06", 3, "F3+F6+F7", "Mixed JPEG+RGBA 2-image custom inputs synthesize neutral & align hands")
def test_t3_pw_06(ctx: TestContext) -> str:
    ci = build_synthetic_custom_images(ctx.tmp_dir, variant="mixed_format")
    out = ctx.tmp_dir / "pw06"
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
    assert_true(proc.returncode == 0, f"Mixed custom build failed: {proc.stderr}")
    paths = [out / "fallback.png", out / "icons" / "ubuntu.png", out / "icons" / "windows.png"]
    for p in paths:
        verify_grub_png(p, (1920, 1080))
    compare_hand_alignment(paths, max_shift_px=6)
    assert_pill_dominance_and_branding(*paths)
    return "Mixed JPEG+RGBA 2-image pipeline aligned and synthesized fallback.png"


@register_test("T3-PW-07", 3, "F6+F7+F4", "3-image non-16:9 custom inputs drop cleanly into DualBoot theme for GRUB sim")
def test_t3_pw_07(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    ci = build_synthetic_custom_images(ctx.tmp_dir, variant="three_image_non16_9")
    db = repo / "theme" / "Matrix-Morpheus-DualBoot"
    assert_true((db / "theme.txt").is_file(), "Missing DualBoot theme.txt")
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
            str(db),
        ],
        cwd=repo,
    )
    assert_true(proc.returncode == 0, f"3-image custom build failed: {proc.stderr}")
    paths = [db / "fallback.png", db / "icons" / "ubuntu.png", db / "icons" / "windows.png"]
    for p in paths:
        verify_grub_png(p, (1920, 1080))
    compare_hand_alignment(paths, max_shift_px=6)
    simulate_grub_render(db, screen_size=(1920, 1080))
    return "Non-16:9 3-image custom pipeline integrates cleanly with DualBoot/theme.txt"


@register_test("T3-PW-08", 3, "F1+F8", "Sequential Static -> DualBoot install swap and uninstall restore preserves Static")
def test_t3_pw_08(ctx: TestContext) -> str:
    repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
    inst = str(analyze_shell_script(repo / "install.sh")["text"])
    uninst = str(analyze_shell_script(repo / "uninstall.sh")["text"])
    assert_true("--theme" in inst and "--theme" in uninst, "install/uninstall missing --theme")
    assert_true("Matrix-Morpheus-Static" in inst and "Matrix-Morpheus-DualBoot" in inst, "Missing theme names")
    assert_static_theme_intact(repo)
    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        gf = build_grub_fixture(ctx.tmp_dir, existing_theme="other")
        p1 = run_bash(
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
        assert_true(p1.returncode == 0, f"Static install failed: {p1.stderr}")
        p2 = run_bash(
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
        assert_true(p2.returncode == 0, f"DualBoot swap install failed: {p2.stderr}")
        baks = sorted(ctx.tmp_dir.glob("grub_default.bak.matrix-morpheus-*"))
        assert_true(len(baks) >= 1, "Missing backup")
        p3 = run_bash(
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
        assert_true(p3.returncode == 0, f"uninstall failed: {p3.stderr}")
        assert_true(gf.grub_default.read_bytes() == gf.original_grub_bytes, "Defaults not restored")
        assert_static_theme_intact(repo)
    return "Static -> DualBoot install swap & restore verified"


@register_test("T3-PW-09", 3, "F4+F8+F9", "install.sh and check-theme.sh both enforce DualBoot completeness before deploy")
def test_t3_pw_09(ctx: TestContext) -> str:
    inst = str(analyze_shell_script(ctx.repo_root / "install.sh")["text"])
    chk = str(analyze_shell_script(ctx.repo_root / "tests" / "check-theme.sh")["text"])
    for asset in ("theme.txt", "fallback.png", "ubuntu.png", "windows.png"):
        assert_true(asset in inst, f"install.sh missing check for {asset}")
        assert_true(asset in chk, f"check-theme.sh missing check for {asset}")
    if ctx.capabilities["bash"].available:
        ctx.mark_live_shell()
        repo = make_temp_repo_copy(ctx.repo_root, ctx.tmp_dir)
        gf = build_grub_fixture(ctx.tmp_dir)
        (repo / "theme" / "Matrix-Morpheus-DualBoot" / "icons" / "ubuntu.png").unlink()
        p_chk = run_bash([str(repo / "tests" / "check-theme.sh")], cwd=repo)
        p_ins = run_bash(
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
        assert_true(p_chk.returncode != 0 and p_ins.returncode != 0, "Corrupt DualBoot not caught")
    return "Both install.sh and check-theme.sh enforce DualBoot asset gate"


@register_test("T3-PW-10", 3, "F5+F8", "install.sh preserves GRUB_TIMEOUT, GRUB_GFXMODE, and comments while updating GRUB_THEME")
def test_t3_pw_10(ctx: TestContext) -> str:
    gf = build_grub_fixture(ctx.tmp_dir, existing_theme="commented")
    new_theme_txt = f"{gf.theme_dir}/Matrix-Morpheus-DualBoot/theme.txt"
    sim_out = simulate_awk_grub_theme(gf.grub_default.read_text(encoding="utf-8"), new_theme_txt)
    assert_true("GRUB_TIMEOUT=10" in sim_out and 'GRUB_GFXMODE="1920x1080"' in sim_out, "Unrelated GRUB settings lost")
    assert_true('#GRUB_THEME="' in sim_out and f'GRUB_THEME="{new_theme_txt}"' in sim_out, "Commented GRUB_THEME mishandled")
    inst = str(analyze_shell_script(ctx.repo_root / "install.sh")["text"])
    assert_true("--theme" in inst and "/^[[:space:]]*GRUB_THEME=/" in inst, "install.sh missing --theme or awk rule")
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
        assert_true(proc.returncode == 0, f"install.sh failed: {proc.stderr}")
        live_txt = gf.grub_default.read_text(encoding="utf-8")
        assert_true("GRUB_TIMEOUT=10" in live_txt and 'GRUB_GFXMODE="1920x1080"' in live_txt, "Live GRUB settings clobbered")
        assert_true(f'GRUB_THEME="{gf.theme_dir}/Matrix-Morpheus-DualBoot/theme.txt"' in live_txt, "Live GRUB_THEME missing")
    return "GRUB_TIMEOUT / GRUB_GFXMODE preservation during GRUB_THEME update verified"


@register_test("T3-PW-11", 3, "F6+F8+F10", "README.md CLI examples match build_assets.py, install.sh, uninstall.sh contracts")
def test_t3_pw_11(ctx: TestContext) -> str:
    readme = (ctx.repo_root / "README.md").read_text(encoding="utf-8")
    help_proc = run_python(["tools/build_assets.py", "--help"], cwd=ctx.repo_root)
    assert_true(help_proc.returncode == 0, "build_assets.py --help failed")
    for flag in ("--theme", "--preview-gif", "--ubuntu-image", "--windows-image", "--neutral-image"):
        assert_true(flag in readme and flag in help_proc.stdout, f"Parity gap for {flag}")
    inst = (ctx.repo_root / "install.sh").read_text(encoding="utf-8")
    uninst = (ctx.repo_root / "uninstall.sh").read_text(encoding="utf-8")
    for flag in ("--theme", "--theme-dir", "--grub-default", "--skip-regenerate"):
        assert_true(flag in inst, f"install.sh missing {flag}")
    for flag in ("--theme", "--theme-dir", "--restore-backup"):
        assert_true(flag in uninst, f"uninstall.sh missing {flag}")
    assert_true(FORBIDDEN_HELP_REGEX.search(readme) is None, "README.md mentions forbidden coordinate flag")
    return "README.md and CLI/script contracts are in full parity"


@register_test("T3-PW-12", 3, "F1+F8+F9", "All shell scripts & Makefile use LF while Static/theme.txt keeps 47 CRLFs")
def test_t3_pw_12(ctx: TestContext) -> str:
    analyze_makefile(ctx.repo_root / "Makefile")
    for rel in ("install.sh", "uninstall.sh", "tools/build-assets.sh", "tests/check-theme.sh"):
        analyze_shell_script(ctx.repo_root / rel)
    assert_static_theme_intact(ctx.repo_root)
    return "LF scripts/Makefile and CRLF Static/theme.txt invariant verified"
