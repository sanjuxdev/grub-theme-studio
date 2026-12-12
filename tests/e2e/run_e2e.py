#!/usr/bin/env python3
"""Opaque-box E2E test suite runner for Matrix-Morpheus GRUB 2 themes."""

from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
import traceback

# Ensure repo root is importable when invoked as `python tests/e2e/run_e2e.py`
_THIS_DIR = Path(__file__).resolve().parent
_DEFAULT_REPO_ROOT = _THIS_DIR.parents[1]
if str(_DEFAULT_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_DEFAULT_REPO_ROOT))

from PIL import Image

from tests.e2e.common import (
    REGISTRY,
    TestContext,
    TestFailure,
    TestResult,
    analyze_pill_regions,
    assert_pill_dominance_and_branding,
    assert_true,
    compare_hand_alignment,
    measure_hand_silhouette_levels,
    probe_capabilities,
    simulate_grub_render,
    snapshot_repo_hashes,
    verify_dualboot_theme_structure,
    verify_repo_unchanged,
)
from tests.e2e.fixtures import (
    build_grub_fixture,
    build_static_fixtures,
    build_synthetic_custom_images,
    build_synthetic_preview_gif,
    build_valid_dualboot_theme_fixture,
    render_synthetic_state_frame,
)

# Register all 4 tiers via imports
from tests.e2e import test_tier1_core  # noqa: E402,F401
from tests.e2e import test_tier2_boundary  # noqa: E402,F401
from tests.e2e import test_tier3_pairwise  # noqa: E402,F401
from tests.e2e import test_tier4_workflows  # noqa: E402,F401


ALL_FEATURES = [f"F{i}" for i in range(1, 11)]
ID_PATTERN = re.compile(r"^(T[12]-F(?:0[1-9]|10)-\d{2}|T3-PW-\d{2}|T4-WF-\d{2})$")


def _extract_features(feature_str: str) -> list[str]:
    return re.findall(r"F(?:10|[1-9])", feature_str)


def _check_zero_tools_imports(e2e_dir: Path) -> None:
    for py_file in sorted(e2e_dir.glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "tools" or alias.name.startswith("tools."):
                        raise TestFailure(
                            f"Opaque-box violation: {py_file.name} imports {alias.name}"
                        )
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod == "tools" or mod.startswith("tools."):
                    raise TestFailure(
                        f"Opaque-box violation: {py_file.name} imports from {mod}"
                    )


def _expect_fails(fn, label: str) -> None:
    try:
        fn()
    except (TestFailure, ValueError, AssertionError):
        return
    raise TestFailure(f"Calibration failure: negative case unexpectedly passed ({label})")


def run_self_check(repo_root: Path, verbose: bool = False) -> bool:
    print("[self-check] Running E2E suite structural, fixture, and oracle calibration...")
    before_hashes = snapshot_repo_hashes(repo_root)

    try:
        # 1. Registry uniqueness, ID format, tier counts & per-feature coverage
        seen_ids: set[str] = set()
        by_tier: dict[int, list] = {1: [], 2: [], 3: [], 4: []}
        for tc in REGISTRY:
            assert_true(tc.id not in seen_ids, f"Duplicate test ID: {tc.id}")
            seen_ids.add(tc.id)
            assert_true(ID_PATTERN.match(tc.id) is not None, f"Invalid test ID format: {tc.id}")
            assert_true(tc.tier in by_tier, f"Invalid tier {tc.tier} on {tc.id}")
            by_tier[tc.tier].append(tc)

        assert_true(len(by_tier[1]) >= 50, f"Tier 1 count {len(by_tier[1])} < 50")
        assert_true(len(by_tier[2]) >= 50, f"Tier 2 count {len(by_tier[2])} < 50")
        assert_true(len(by_tier[3]) >= 10, f"Tier 3 count {len(by_tier[3])} < 10")
        assert_true(len(by_tier[4]) >= 5, f"Tier 4 count {len(by_tier[4])} < 5")
        assert_true(len(REGISTRY) >= 115, f"Total test count {len(REGISTRY)} < 115")

        for tier_num in (1, 2):
            cov = {f: 0 for f in ALL_FEATURES}
            for tc in by_tier[tier_num]:
                for f in _extract_features(tc.feature):
                    if f in cov:
                        cov[f] += 1
            for f, cnt in cov.items():
                assert_true(cnt >= 5, f"Tier {tier_num} feature {f} count {cnt} < 5")

        for tier_num in (3, 4):
            covered = set()
            for tc in by_tier[tier_num]:
                covered.update(_extract_features(tc.feature))
            missing = set(ALL_FEATURES) - covered
            assert_true(not missing, f"Tier {tier_num} missing feature coverage: {sorted(missing)}")

        if verbose:
            print(
                f"  [OK] Registry: T1={len(by_tier[1])}, T2={len(by_tier[2])}, "
                f"T3={len(by_tier[3])}, T4={len(by_tier[4])}, Total={len(REGISTRY)}"
            )

        # 2. Zero tools/ imports
        _check_zero_tools_imports(_THIS_DIR)
        if verbose:
            print("  [OK] Zero imports from tools/ verified via AST")

        # 3. Synthetic fixture builders & positive/negative oracle calibrations
        with tempfile.TemporaryDirectory(prefix="e2e-selfcheck-") as tmp:
            tdir = Path(tmp)

            # 3a. Preview GIF variants
            g2 = build_synthetic_preview_gif(tdir, variant="2frame_shifted")
            g3 = build_synthetic_preview_gif(tdir, variant="3frame_reordered", filename="p3.gif")
            gn16 = build_synthetic_preview_gif(tdir, variant="non_16_9", filename="pn16.gif")
            g1 = build_synthetic_preview_gif(tdir, variant="single_frame", filename="p1.gif")
            gc = build_synthetic_preview_gif(tdir, variant="corrupt", filename="pc.gif")
            assert_true(g2.path.read_bytes()[:6] == b"GIF89a", "2-frame GIF missing GIF89a header")
            with Image.open(g2.path) as im2:
                assert_true(getattr(im2, "n_frames", 1) == 2, "Expected 2 frames")
            with Image.open(g3.path) as im3:
                assert_true(getattr(im3, "n_frames", 1) == 3, "Expected 3 frames")
            assert_true(gn16.size == (1280, 1024), "Non-16:9 GIF wrong size")
            assert_true(g1.frame_count == 1 and gc.path.is_file(), "1-frame / corrupt fixture error")

            # 3b. Custom images + shifted hand verification (>= 20px)
            ci = build_synthetic_custom_images(tdir, variant="default")
            m_u = measure_hand_silhouette_levels(ci.ubuntu_path)
            m_w = measure_hand_silhouette_levels(ci.windows_path)
            shift_u_w = abs(float(m_u["left"]["top_y"]) - float(m_w["left"]["top_y"]))
            assert_true(shift_u_w >= 20.0, f"Synthetic custom shift too small: {shift_u_w:.1f}px")

            # 3c. GRUB fixture + static fixtures
            gf = build_grub_fixture(tdir, existing_theme="other")
            assert_true(gf.theme_dir.is_dir() and "GRUB_THEME=" in gf.grub_default.read_text(encoding="utf-8"), "GRUB fixture invalid")
            sf = build_static_fixtures(tdir)
            assert_true(sf.still_photo_jpg.is_file() and sf.multi_frame_gif.is_file(), "Static fixtures missing")

            if verbose:
                print(f"  [OK] Synthetic fixtures calibrated (custom shift={shift_u_w:.1f}px)")

            # 3d. Hand alignment oracle positive (0px) vs negative (30px) calibration
            aligned_a = render_synthetic_state_frame((1920, 1080), 0, 0, "red", branded=True)
            aligned_b = render_synthetic_state_frame((1920, 1080), 0, 0, "blue", branded=True)
            aligned_c = render_synthetic_state_frame((1920, 1080), 0, 0, "neutral", branded=True)
            rep_ok = compare_hand_alignment([aligned_a, aligned_b, aligned_c], max_shift_px=2)
            assert_true(rep_ok["max_abs_lag_left"] <= 2.0, "Aligned lag too high")

            shifted_b = render_synthetic_state_frame((1920, 1080), 30, 30, "blue", branded=True)
            _expect_fails(
                lambda: compare_hand_alignment([aligned_a, shifted_b], max_shift_px=2),
                "30px shifted hand pair",
            )
            if verbose:
                print("  [OK] Hand-alignment oracle calibrated (0px passes, 30px fails)")

            # 3e. Pill/branding oracle positive vs negative calibration
            assert_pill_dominance_and_branding(aligned_c, aligned_a, aligned_b)
            # Negative: unswapped Arch decoy fails source-comparison swap check
            arch_red = render_synthetic_state_frame((1920, 1080), 0, 0, "red", decoy_logo=True, branded=False)
            arch_blue = render_synthetic_state_frame((1920, 1080), 0, 0, "blue", decoy_logo=True, branded=False)
            _expect_fails(
                lambda: assert_pill_dominance_and_branding(
                    aligned_c, arch_red, arch_blue, source_red_frame=arch_red, source_blue_frame=arch_blue
                ),
                "unswapped Arch decoy",
            )
            # Negative: swapped Ubuntu/Windows state fails dominance
            _expect_fails(
                lambda: assert_pill_dominance_and_branding(aligned_c, aligned_b, aligned_a),
                "swapped Red/Blue states",
            )
            if verbose:
                print("  [OK] Pill dominance & branding oracle calibrated (positive passes, decoys fail)")

            # 3e-bis. Real user_reference.jpg calibration (verifies halftone hand & red/cyan logo detection)
            user_ref = repo_root / "assets" / "user_reference.jpg"
            if user_ref.is_file():
                m_ref = measure_hand_silhouette_levels(user_ref)
                ref_lr_diff = abs(float(m_ref["left"]["top_y"]) - float(m_ref["right"]["top_y"]))
                assert_true(
                    ref_lr_diff >= 20.0,
                    f"Expected >=20px L-vs-R offset on unaligned user_reference.jpg, got {ref_lr_diff:.1f}px",
                )
                p_ref = analyze_pill_regions(user_ref)
                assert_true(
                    float(p_ref["left"]["red_excess"]) > 50000 and float(p_ref["right"]["blue_excess"]) > 50000,
                    "Failed to detect red & cyan pill/logo signals on user_reference.jpg",
                )
                if verbose:
                    print(f"  [OK] user_reference.jpg oracle calibrated (L-vs-R shift={ref_lr_diff:.1f}px)")

            # 3f. GRUB DualBoot theme.txt oracle positive vs 5 negative mutations
            valid_db = build_valid_dualboot_theme_fixture(tdir / "db_valid")
            verify_dualboot_theme_structure(valid_db)
            sim = simulate_grub_render(valid_db, screen_size=(1920, 1080))
            assert_true(sim[0]["top_icon"] == "ubuntu.png" and sim[2]["visible_texts"], "Sim calibration failed")

            # Negative 1: empty *_pixmap_style = ""
            bad1 = tdir / "db_bad_pixmap"
            shutil.copytree(valid_db, bad1)
            (bad1 / "theme.txt").write_text(
                (bad1 / "theme.txt").read_text(encoding="utf-8").replace(
                    "scrollbar = false\n}", 'selected_item_pixmap_style = ""\n    scrollbar = false\n}', 1
                ),
                encoding="utf-8",
            )
            _expect_fails(lambda: verify_dualboot_theme_structure(bad1), "*_pixmap_style = ''")

            # Negative 2: icon_width = 0 on bottom menu
            bad2 = tdir / "db_bad_iw0"
            shutil.copytree(valid_db, bad2)
            (bad2 / "theme.txt").write_text(
                (bad2 / "theme.txt").read_text(encoding="utf-8").replace("icon_width = 1", "icon_width = 0"),
                encoding="utf-8",
            )
            _expect_fails(lambda: verify_dualboot_theme_structure(bad2), "icon_width = 0")

            # Negative 3: inverted boot_menu z-order
            bad3 = tdir / "db_bad_zorder"
            shutil.copytree(valid_db, bad3)
            txt3 = (bad3 / "theme.txt").read_text(encoding="utf-8")
            m_blocks = re.findall(r"\+ boot_menu \{.*?\}", txt3, flags=re.DOTALL)
            assert_true(len(m_blocks) == 2, "Calibration split failed")
            txt3_inv = txt3.replace(m_blocks[0], "__M1__", 1).replace(m_blocks[1], m_blocks[0], 1).replace("__M1__", m_blocks[1], 1)
            (bad3 / "theme.txt").write_text(txt3_inv, encoding="utf-8")
            _expect_fails(lambda: verify_dualboot_theme_structure(bad3), "inverted z-order")

            # Negative 4: extra icons/os.png
            bad4 = tdir / "db_bad_icon"
            shutil.copytree(valid_db, bad4)
            shutil.copy2(bad4 / "icons" / "ubuntu.png", bad4 / "icons" / "os.png")
            _expect_fails(lambda: verify_dualboot_theme_structure(bad4), "extra icons/os.png")

            # Negative 5: missing root fallback.png
            bad5 = tdir / "db_no_fallback"
            shutil.copytree(valid_db, bad5)
            (bad5 / "fallback.png").unlink()
            _expect_fails(lambda: verify_dualboot_theme_structure(bad5), "missing root fallback.png")

            if verbose:
                print("  [OK] GRUB theme.txt oracle calibrated (valid passes; 5 negative defects fail)")

        # 4. Repo read-only check
        diffs = verify_repo_unchanged(before_hashes, repo_root)
        assert_true(not diffs, f"Self-check mutated repo files: {diffs}")
        print("[self-check] PASS (all structural, fixture, and oracle calibrations succeeded)")
        return True
    except Exception as exc:
        print(f"[self-check] FAIL: {exc}", file=sys.stderr)
        if verbose:
            traceback.print_exc()
        return False


def run_tests(
    tier_arg: str,
    repo_root: Path,
    verbose: bool,
    json_report: Path | None,
) -> int:
    caps = probe_capabilities()
    before_hashes = snapshot_repo_hashes(repo_root)

    if tier_arg == "all":
        selected = list(REGISTRY)
    else:
        tnum = int(tier_arg)
        selected = [tc for tc in REGISTRY if tc.tier == tnum]

    results: list[TestResult] = []
    for tc in selected:
        t0 = time.perf_counter()
        live_ran = False
        try:
            with tempfile.TemporaryDirectory(prefix="e2e-mm-") as tmp:
                ctx = TestContext(
                    repo_root=repo_root,
                    tmp_dir=Path(tmp),
                    capabilities=caps,
                )
                msg = tc.fn(ctx) or "ok"
                live_ran = ctx.live_shell_ran
                status = "PASS"
        except TestFailure as exc:
            msg = str(exc)
            status = "FAIL"
        except Exception as exc:
            msg = f"Unhandled {type(exc).__name__}: {exc}"
            status = "ERROR"
        dur = round((time.perf_counter() - t0) * 1000.0, 2)
        results.append(
            TestResult(
                id=tc.id,
                tier=tc.tier,
                feature=tc.feature,
                title=tc.title,
                status=status,
                duration_ms=dur,
                message=msg,
                live_shell_ran=live_ran,
            )
        )
        if verbose:
            shell_tag = " [live-shell]" if live_ran else ""
            print(f"[{status}] {tc.id} ({tc.feature}, {dur:.1f}ms){shell_tag}: {tc.title} -> {msg}")

    diffs = verify_repo_unchanged(before_hashes, repo_root)
    if diffs:
        print(f"[ERROR] Repository files mutated during E2E run: {diffs}", file=sys.stderr)

    # Summarize
    tier_summary: dict[str, dict[str, int]] = {}
    feature_summary: dict[str, dict[str, int]] = {
        f: {"total": 0, "passed": 0, "failed": 0} for f in ALL_FEATURES
    }
    for r in results:
        tk = str(r.tier)
        if tk not in tier_summary:
            tier_summary[tk] = {"total": 0, "passed": 0, "failed": 0}
        tier_summary[tk]["total"] += 1
        if r.status == "PASS":
            tier_summary[tk]["passed"] += 1
        else:
            tier_summary[tk]["failed"] += 1

        for f in _extract_features(r.feature):
            if f in feature_summary:
                feature_summary[f]["total"] += 1
                if r.status == "PASS":
                    feature_summary[f]["passed"] += 1
                else:
                    feature_summary[f]["failed"] += 1

    total = len(results)
    passed = sum(1 for r in results if r.status == "PASS")
    failed = total - passed

    print(
        f"\nSummary: {passed}/{total} passed, {failed} failed "
        f"(bash={'yes' if caps['bash'].available else 'no'}, "
        f"make={'yes' if caps['make'].available else 'no'})"
    )
    for tk in sorted(tier_summary):
        ts = tier_summary[tk]
        print(f"  Tier {tk}: {ts['passed']}/{ts['total']} passed ({ts['failed']} failed)")

    if json_report is not None:
        json_report.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": 1,
            "repo_root": str(repo_root),
            "python_executable": sys.executable,
            "pillow_version": getattr(sys.modules.get("PIL"), "__version__", "unknown"),
            "capabilities": {
                "bash_available": caps["bash"].available,
                "bash_reason": caps["bash"].detail,
                "make_available": caps["make"].available,
                "ffmpeg_available": caps["ffmpeg"].available,
                "magick_available": caps["magick"].available,
            },
            "repo_mutations": diffs,
            "tier_summary": tier_summary,
            "feature_summary": feature_summary,
            "results": [
                {
                    "id": r.id,
                    "tier": r.tier,
                    "feature": r.feature,
                    "title": r.title,
                    "status": r.status,
                    "duration_ms": r.duration_ms,
                    "message": r.message,
                    "live_shell_ran": r.live_shell_ran,
                }
                for r in results
            ],
        }
        json_report.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    return 0 if (failed == 0 and not diffs) else 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run Matrix-Morpheus opaque-box E2E test suite."
    )
    parser.add_argument(
        "--tier",
        choices=["1", "2", "3", "4", "all"],
        default=None,
        help="Test tier to execute (default: all unless --self-check alone is passed)",
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=_DEFAULT_REPO_ROOT,
        help="Repository root directory to test (read-only)",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Print per-test results and diagnostics",
    )
    parser.add_argument(
        "--json-report",
        type=Path,
        default=None,
        help="Optional path to write JSON test report",
    )
    parser.add_argument(
        "--self-check",
        action="store_true",
        help="Run structural, fixture, and oracle calibration self-checks",
    )
    args = parser.parse_args()
    repo_root = args.repo_root.resolve()

    if args.self_check:
        ok = run_self_check(repo_root, verbose=args.verbose)
        if not ok:
            return 1
        if args.tier is None:
            return 0

    tier = args.tier if args.tier is not None else "all"
    return run_tests(tier, repo_root, args.verbose, args.json_report)


if __name__ == "__main__":
    raise SystemExit(main())
