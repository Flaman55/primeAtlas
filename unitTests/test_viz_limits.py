"""The renderer refuses the same values the Visualization forms refuse
(visualization/shared/viz_const.py), without the app or a window:
  - every number flag of the renderer has its range, the ends pass and one step past either
    end exits through parser.error (exit 2, no traceback): point, hit point, node and cell
    sizes and the assembly's cell spacing 1..256 px, HUD and label fonts 1..500 px, tempo
    30..2000 ms, N step from 1, max load count 1..10^8, General Law theta 0..1, pattern k
    2..100 and p0 3..10^14, the sphere's rings 1..1 000 000, frames 1..1000, spin -360..360,
    chunk 1..10^7, segments 8..1024, curves 0..10^5, visible fibers 0..10^4, pair cap 0..10^8,
    fiber samples 2..1000, the tree's branches from 1, max nodes 1..10^7, multiples 2..10^6,
    max points 1..10^7, height 1..100, stripes 1..6, labels 0..10^6, depth 1..30, the
    assembly's depth 1..30, frames 1..1000, lane dots 0..10^6, detail cells 0..10^6, labels
    0..10^6, max lanes 1..10^8;
  - a flag without a maximum takes 10^30; the assembly's cell spacing still takes "auto";
  - the defaults (no flags at all) pass;
  - the window keys still clamp the tempo to 30..2000 (clamp_tempo_ms).
    python unitTests/test_viz_limits.py
"""
import contextlib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_time_simulation import check  # noqa: E402

from primeatlas.visualization.shared import renderer_cli  # noqa: E402

HUGE = 10 ** 30
LINE = ["--viz-mode", "line", "--load-range", "0,100"]

# (flag, lowest, highest or None, whole number, extra argv the flag needs)
RANGES = (
    ("--point-size", 1, 256, False, []),
    ("--hit-point-size", 1, 256, False, []),
    ("--hud-font-size", 1, 500, True, []),
    ("--tempo-ms", 30, 2000, True, []),
    ("--n-step", 1, None, True, []),
    ("--max-load-count", 1, 10 ** 8, True, []),
    ("--general-law-theta", 0, 1, False, []),
    ("--pattern-seed-k", 2, 100, True, LINE + ["--pattern-seed-start", "5"]),
    ("--pattern-seed-start", 3, 10 ** 14, True, LINE + ["--pattern-seed-k", "3"]),
    ("--sphere-rings", 1, 1_000_000, True, []),
    ("--sphere-frames", 1, 1000, True, []),
    ("--sphere-spin", -360, 360, False, []),
    ("--sphere-chunk", 1, 10 ** 7, True, []),
    ("--sphere-segments", 8, 1024, True, []),
    ("--sphere-max-curves", 0, 10 ** 5, True, []),
    ("--sphere-point-size", 1, 256, False, []),
    ("--sphere-node-size", 1, 256, False, []),
    ("--sphere-label-font-size", 1, 500, True, []),
    ("--sphere-visible-fibers", 0, 10 ** 4, True, []),
    ("--sphere-pair-cap", 0, 10 ** 8, True, []),
    ("--sphere-fiber-samples", 2, 1000, True, []),
    ("--tree-depth", 1, 30, True, []),
    ("--tree-branches", 1, None, True, []),
    ("--tree-max-nodes", 1, 10 ** 7, True, []),
    ("--tree-multiples", 2, 10 ** 6, True, []),
    ("--tree-max-points", 1, 10 ** 7, True, []),
    ("--tree-height", 1, 100, False, []),
    ("--tree-max-stripes", 1, 6, True, []),
    ("--tree-max-labels", 0, 10 ** 6, True, []),
    ("--tree-node-size", 1, 256, False, []),
    ("--tree-label-font-size", 1, 500, True, []),
    ("--assembly-depth", 1, 30, True, []),
    ("--assembly-frames", 1, 1000, True, []),
    ("--assembly-lane-dots", 0, 10 ** 6, True, []),
    ("--assembly-detail-cells", 0, 10 ** 6, True, []),
    ("--assembly-max-labels", 0, 10 ** 6, True, []),
    ("--assembly-max-lanes", 1, 10 ** 8, True, []),
    ("--assembly-node-size", 1, 256, False, []),
    ("--assembly-cell-size", 1, 256, False, []),
    ("--assembly-cell-spacing", 1, 256, False, []),
    ("--assembly-label-font-size", 1, 500, True, []),
)


def _accepted(argv):
    """True when the renderer's parser takes `argv`; a refusal must be parser.error (exit 2)
    and nothing else."""
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            renderer_cli.parse_args("test", argv)
    except SystemExit as e:
        if e.code != 2 or "error:" not in err.getvalue():
            raise AssertionError(f"{argv}: exit {e.code} {err.getvalue()!r}") from None
        return False
    return True


def _text(value, whole):
    return str(value) if whole else str(float(value))


def check_ranges():
    passed = True
    for flag, low, high, whole, extra in RANGES:
        step = 1 if whole else 0.5
        got = {"low": _accepted(extra + [flag, _text(low, whole)]),
               "below": _accepted(extra + [flag, _text(low - step, whole)])}
        if high is None:
            got["10^30"] = _accepted(extra + [flag, str(HUGE)])
            want = {"low": True, "below": False, "10^30": True}
            shown = f"{low}.."
        else:
            got["high"] = _accepted(extra + [flag, _text(high, whole)])
            got["above"] = _accepted(extra + [flag, _text(high + step, whole)])
            want = {"low": True, "below": False, "high": True, "above": False}
            shown = f"{low}..{high:,}"
        passed &= check(got == want, f"{flag} {shown} ({got})")
    return passed


def check_words_and_defaults():
    passed = check(_accepted(["--assembly-cell-spacing", "auto"]),
                   "--assembly-cell-spacing auto still passes")
    passed &= check(_accepted([]), "the defaults pass")
    return passed


def check_live_clamp():
    from primeatlas.visualization.shared.playback import clamp_tempo_ms
    got = (clamp_tempo_ms(5), clamp_tempo_ms(30), clamp_tempo_ms(2000), clamp_tempo_ms(9999))
    return check(got == (30, 30, 2000, 2000), f"the window keys still clamp the tempo ({got})")


def main():
    passed = check_ranges()
    passed &= check_words_and_defaults()
    passed &= check_live_clamp()
    print("ALL CHECKS PASSED" if passed else "SOME CHECKS FAILED")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
