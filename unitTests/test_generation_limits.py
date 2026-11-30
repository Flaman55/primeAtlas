"""The ceilings of the Generation forms' number fields (generation/generation_const.py,
generation/engine_options.py), without the app:
  - every engine knob has its range: segment and region 1..1 048 576 KiB (region: the engines'
    shift cap, segment: arbitrary, far above any L3), bucket memory 1..1 048 576 MiB, windows
    at floor 25 and v7's widest Auto run 1..MAX_WINDOWS_PER_RUN, pieces per thread 1..1024,
    pt1 chunk 1..1 048 576 KiB, the v7 jump gear 0..10 000 % (threshold, landing cost),
    1..10 000 % (block length) and 1..10^6 (block cost), pt1 B 0..2^32-1, RAM budget 1..100,
    write threads 1 and no fixed maximum (ThreadsField caps them at the CPU count);
  - parse_knobs takes the maximum and refuses one past it, naming the knob;
  - resolve() gives a saved value past its maximum the knob's default, as for any bad value
    (custom profile, so no profile replaces it); the maximum itself is kept;
  - the pipeline form's window width stops at 10^10 and batches per worker at 1024, the
    k-tuple locations at 10^6, trial-division depth at 10^8 and MR rounds at 64.
    python unitTests/test_generation_limits.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_time_simulation import check  # noqa: E402

from primeatlas.generation import engine_options as eo  # noqa: E402
from primeatlas.generation import engine_presets  # noqa: E402
from primeatlas.generation import generation_const as gc  # noqa: E402

GIB_IN_KIB = 1_048_576


def expected_ranges():
    ranges = {}
    for engine in ("v5", "v6", "v7"):
        ranges.update({f"{engine}_segment_kb": (1, GIB_IN_KIB),
                       f"{engine}_region_kb": (1, GIB_IN_KIB),
                       f"{engine}_bucket_mb": (1, 1_048_576),
                       f"{engine}_windows_at_25": (1, 100_000),
                       f"{engine}_pieces_per_thread": (1, 1024),
                       f"{engine}_write_threads": (1, None)})
    ranges.update({"v7_auto_max_windows": (1, 100_000),
                   "v7_jump_model_pct": (0, 10_000),
                   "v7_jump_block_cost": (1, 10 ** 6),
                   "v7_jump_landing_cost_pct": (0, 10_000),
                   "v7_block_model_pct": (1, 10_000),
                   "pt1_b": (0, 2 ** 32 - 1),
                   "pt1_chunk_kb": (1, GIB_IN_KIB),
                   "pt1_verify": (0, 1),
                   "ram_budget_pct": (1, 100)})
    return ranges


def knob_checks():
    passed = True
    ranges = expected_ranges()
    passed &= check(set(ranges) == set(eo.KNOB_KEYS),
                    f"every knob has an expected range ({sorted(set(eo.KNOB_KEYS) ^ set(ranges))})")
    for key, want in sorted(ranges.items()):
        got = eo.knob_range(key)
        passed &= check(got == want, f"{key}: range {want} ({got})")
        low, high = want
        if high is None:
            continue
        knobs, bad = eo.parse_knobs({key: str(high)})
        passed &= check(bad is None and knobs[key] == high, f"{key}: {high} is accepted")
        knobs, bad = eo.parse_knobs({key: str(high + 1)})
        passed &= check(knobs is None and bad == key, f"{key}: {high + 1} is refused ({bad})")
        knobs, bad = eo.parse_knobs({key: "1" + "0" * 30})
        passed &= check(knobs is None and bad == key, f"{key}: 10^30 is refused ({bad})")
        engine = next((e for e in eo.ENGINES if key in eo.engine_knob_keys(e)), "v7")
        custom = {"engine": engine}
        if engine in engine_presets.PRESET_ENGINES:
            custom[engine_presets.preset_key(engine)] = engine_presets.PRESET_CUSTOM
        choice = eo.resolve(dict(custom, **{key: str(high + 1)}))
        passed &= check(choice.knobs[key] == eo.DEFAULT_KNOBS[key],
                        f"{key}: a saved {high + 1} gets the default {eo.DEFAULT_KNOBS[key]} "
                        f"({choice.knobs[key]})")
        choice = eo.resolve(dict(custom, **{key: str(high)}))
        passed &= check(choice.knobs[key] == high,
                        f"{key}: a saved {high} is kept ({choice.knobs[key]})")
    return passed


def form_checks():
    want = {"LOOP_WINDOW_M_MAX": 10 ** 10, "LOOP_BATCHES_PER_WORKER_MAX": 1024,
            "KTUPLE_N_LOCATIONS_MAX": 10 ** 6, "KTUPLE_DEEP_PRIME_LIMIT_MAX": 10 ** 8,
            "KTUPLE_MR_ROUNDS_MAX": 64}
    got = {name: getattr(gc, name, None) for name in want}
    return check(got == want, f"form ceilings {want} ({got})")


def main():
    passed = knob_checks()
    passed &= form_checks()
    print("ALL CHECKS PASSED" if passed else "SOME CHECKS FAILED")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
