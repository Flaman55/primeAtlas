"""
test_research_limits.py -- the adjustable Research ceilings (primeatlas/research/
research_limits.py, research_dynamic.py, research_const.py) and the field maxima computed
from them, without the GUI:
  - every ceiling starts at its default in research_dynamic; research_limits.apply() sets the
    ones it is given, refuses a value outside 1..LIMIT_FACTOR x default and leaves the rest;
  - AppSettings keeps the saved values across a reload; apply_saved() falls back to the
    default for a missing, non-integer or out-of-range saved value;
  - the range tools read the current ceilings at call time (sieve bound, rows, interval total,
    checkpoints), so a changed ceiling moves their refusals;
  - the field maxima: Gaps 10,551,290, Landau 14,142, Euler 14,141, Legendre and Oppermann
    14,141, Brocard 1,662 at the default sieve bound, custom none; at every ceiling the
    maximum runs and maximum + 1 is refused by the tool itself;
  - the Gaps refusal is a CeilingError with a translated text in both languages;
  - primecount checkpoints go in batches of at most PRIMECOUNT_BATCH (1000), in order, each
    within the Windows command-line limit even at x = 2^63 - 1.

Usage:
    python unitTests/test_research_limits.py
"""
import os
import sys
import tempfile
import shutil

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_SCRIPT_DIR)
sys.path.insert(0, _REPO_ROOT)
sys.path.insert(0, os.path.join(_REPO_ROOT, "prime_sieve"))

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
        print(f"FAIL: {message}")
    else:
        print(f"ok:   {message}")


def _ceiling_kind(action):
    """The CeilingError kind `action` raises, or None."""
    from primeatlas.research.research_ceiling import CeilingError
    try:
        action()
    except CeilingError as e:
        return e.kind
    return None


DEFAULTS = {
    "SIEVE_BOUND": 200_000_000,
    "MAX_ROWS": 10 ** 6,
    "INTERVAL_TOTAL": 10 ** 9,
    "CHECKPOINTS": 10 ** 5,
    "WINDOW_N_TOUCH_ONCE": 10 ** 6,
    "WINDOW_N_ALL_COMBINATIONS": 10 ** 4,
    "DECOMPOSE_N": 10 ** 8,
}


def test_defaults_and_apply():
    from primeatlas.research import research_const, research_dynamic, research_limits
    check(tuple(research_limits.NAMES) == tuple(DEFAULTS),
          f"the seven adjustable ceilings, in Settings order ({research_limits.NAMES})")
    for name, value in DEFAULTS.items():
        check(getattr(research_const, name) == value and getattr(research_dynamic, name) == value,
              f"{name}: default {value} in research_const and research_dynamic")
        check(research_limits.maximum(name) == research_const.LIMIT_FACTOR * value,
              f"{name}: maximum is LIMIT_FACTOR x default")
    check(research_const.LIMIT_FACTOR == 100, "LIMIT_FACTOR is 100")

    research_limits.apply({"SIEVE_BOUND": 10 ** 6, "MAX_ROWS": 1})
    check(research_dynamic.SIEVE_BOUND == 10 ** 6 and research_dynamic.MAX_ROWS == 1,
          "apply() sets the given ceilings, 1 included")
    check(research_dynamic.CHECKPOINTS == DEFAULTS["CHECKPOINTS"], "apply() leaves the rest")
    check(research_limits.current()["SIEVE_BOUND"] == 10 ** 6, "current() reads them back")
    for bad in (0, -1, 100 * DEFAULTS["SIEVE_BOUND"] + 1, "abc", 1.5, None, True):
        try:
            research_limits.apply({"SIEVE_BOUND": bad})
            check(False, f"apply() refuses {bad!r}")
        except ValueError:
            check(research_dynamic.SIEVE_BOUND == 10 ** 6, f"apply() refuses {bad!r}, no change")
    research_limits.apply({"SIEVE_BOUND": 100 * DEFAULTS["SIEVE_BOUND"]})
    check(research_dynamic.SIEVE_BOUND == 100 * DEFAULTS["SIEVE_BOUND"],
          "apply() takes exactly 100 x default")
    research_limits.apply(dict(DEFAULTS))
    check(research_limits.current() == DEFAULTS, "apply(defaults) restores every ceiling")


def test_app_settings_round_trip():
    from primeatlas.core.app_settings import AppSettings
    from primeatlas.research import research_dynamic, research_limits
    tmp = tempfile.mkdtemp(prefix="research_limits_")
    try:
        path = os.path.join(tmp, "app_settings.json")

        def temp_settings():
            """AppSettings reading and writing only `path`, never the user's own file."""
            settings = AppSettings(tmp)
            settings._path = path
            settings._data = {}
            if os.path.exists(path):
                settings.load()
            return settings

        settings = temp_settings()
        check(settings.research_limits == {}, "nothing saved: research_limits is empty")
        settings.set_research_limits({"SIEVE_BOUND": 5 * 10 ** 7, "DECOMPOSE_N": 12345})
        again = temp_settings()
        check(again._path == path and os.path.exists(path), "saved to the temp file only")
        check(again.research_limits == {"SIEVE_BOUND": 5 * 10 ** 7, "DECOMPOSE_N": 12345},
              "saved ceilings survive a reload")
        research_limits.apply_saved(again)
        check(research_dynamic.SIEVE_BOUND == 5 * 10 ** 7 and research_dynamic.DECOMPOSE_N == 12345
              and research_dynamic.MAX_ROWS == DEFAULTS["MAX_ROWS"],
              "apply_saved() sets the saved ones and the defaults for the rest")

        data = {"research_limits": {"SIEVE_BOUND": "x", "MAX_ROWS": 0,
                                    "CHECKPOINTS": 10 ** 9, "INTERVAL_TOTAL": 7,
                                    "UNKNOWN": 5}}
        again._data = data
        research_limits.apply_saved(again)
        check(research_dynamic.SIEVE_BOUND == DEFAULTS["SIEVE_BOUND"]
              and research_dynamic.MAX_ROWS == DEFAULTS["MAX_ROWS"]
              and research_dynamic.CHECKPOINTS == DEFAULTS["CHECKPOINTS"]
              and research_dynamic.INTERVAL_TOTAL == 7,
              "apply_saved(): a broken or out-of-range value falls back to its default, "
              f"a good one is kept ({research_limits.current()})")
        again._data = {"research_limits": "not a dict"}
        research_limits.apply_saved(again)
        check(research_limits.current() == DEFAULTS, "apply_saved(): a broken entry gives defaults")
    finally:
        research_limits.apply(dict(DEFAULTS))
        shutil.rmtree(tmp, ignore_errors=True)


def test_tools_read_current_ceilings():
    from primeatlas.research import (gaps_window, pi_approx_window, polynomials_window,
                                     research_limits, squares_window)
    try:
        research_limits.apply({"SIEVE_BOUND": 1000})
        check(_ceiling_kind(lambda: gaps_window.check_gap_range(1, 200)) == "primes",
              "Gaps: a lowered sieve bound refuses n_to = 200 (needs primes past 1000)")
        check(_ceiling_kind(lambda: gaps_window.check_gap_range(1, 100)) is None,
              "Gaps: n_to = 100 still runs under a sieve bound of 1000")
        check(_ceiling_kind(lambda: pi_approx_window.check_pi_approx_range(2, 1001, 1))
              == "primes", "pi: x_to above a lowered sieve bound is refused")
        check(_ceiling_kind(lambda: polynomials_window.check_polynomial_range("landau", 0, 32))
              == "primes", "Polynomials: Landau n = 32 (1025) is refused under 1000")
        check(_ceiling_kind(lambda: squares_window.check_interval_range("legendre", 1, 31))
              == "primes", "Squares: Legendre n = 31 (1024) is refused under 1000")
        research_limits.apply(dict(DEFAULTS))
        research_limits.apply({"MAX_ROWS": 5})
        check(_ceiling_kind(lambda: polynomials_window.check_polynomial_range("euler", 0, 5))
              == "rows", "Polynomials: 6 rows refused under MAX_ROWS 5")
        check(_ceiling_kind(lambda: squares_window.check_interval_range("legendre", 1, 6))
              == "rows", "Squares: 6 rows refused under MAX_ROWS 5")
        check(_ceiling_kind(lambda: squares_window.check_interval_range("legendre", 1, 5))
              is None, "Squares: 5 rows run under MAX_ROWS 5")
        research_limits.apply(dict(DEFAULTS))
        research_limits.apply({"INTERVAL_TOTAL": 100})
        check(_ceiling_kind(lambda: squares_window.check_interval_range("legendre", 1, 20))
              == "interval_total", "Squares: a lowered interval total is applied")
        research_limits.apply(dict(DEFAULTS))
        research_limits.apply({"CHECKPOINTS": 4})
        check(_ceiling_kind(lambda: pi_approx_window.check_pi_approx_range(10, 40, 10)) is None,
              "pi: 4 checkpoints run under CHECKPOINTS 4")
        check(_ceiling_kind(lambda: pi_approx_window.check_pi_approx_range(10, 50, 10))
              == "checkpoints", "pi: 5 checkpoints refused under CHECKPOINTS 4")
        check(_ceiling_kind(lambda: pi_approx_window.check_pi_approx_range(10, 50, 1))
              == "checkpoints", "pi: 41 checkpoints refused under CHECKPOINTS 4")
    finally:
        research_limits.apply(dict(DEFAULTS))


def test_field_maxima():
    from primeatlas.research import gaps_window, polynomials_window, squares_window
    bound = DEFAULTS["SIEVE_BOUND"]
    check(gaps_window.max_n_to(bound) == 10_551_290, f"Gaps max n_to {gaps_window.max_n_to(bound)}")
    check(polynomials_window.max_n("landau", bound) == 14_142, "Landau max n 14,142")
    check(polynomials_window.max_n("euler", bound) == 14_141, "Euler max n 14,141")
    check(polynomials_window.max_n("custom", bound) is None, "custom f(n): no maximum")
    check(squares_window.max_n("legendre", bound) == 14_141, "Legendre max n 14,141")
    check(squares_window.max_n("oppermann", bound) == 14_141, "Oppermann max n 14,141")
    check(squares_window.max_n("brocard", bound) == 1_662, "Brocard max n 1,662")
    check(squares_window.max_n("custom", bound) is None, "custom a(n), b(n): no maximum")

    # At every ceiling the maximum runs and maximum + 1 is refused by the tool itself.
    from primeatlas.research import research_limits
    try:
        for ceiling in (2, 10, 11, 12, 30, 41, 42, 43, 100, 121, 997, 1000, 4096, 10 ** 5):
            research_limits.apply({"SIEVE_BOUND": ceiling})
            top = gaps_window.max_n_to(ceiling)
            if top >= 1:
                check(_ceiling_kind(lambda: gaps_window.check_gap_range(1, top)) is None
                      and _ceiling_kind(lambda: gaps_window.check_gap_range(1, top + 1))
                      == "primes", f"Gaps at ceiling {ceiling}: {top} runs, {top + 1} refused")
            else:
                check(_ceiling_kind(lambda: gaps_window.check_gap_range(1, 1)) == "primes",
                      f"Gaps at ceiling {ceiling}: max {top}, n_to = 1 is refused")
            for preset in ("landau", "euler"):
                top = polynomials_window.max_n(preset, ceiling)
                run = lambda n: polynomials_window.check_polynomial_range(preset, 0, n)
                ok = top < 0 or _ceiling_kind(lambda: run(top)) is None
                check(ok and _ceiling_kind(lambda: run(top + 1)) == "primes",
                      f"{preset} at ceiling {ceiling}: {top} runs, {top + 1} refused")
            for preset in ("legendre", "oppermann", "brocard"):
                top = squares_window.max_n(preset, ceiling)
                run = lambda n: squares_window.check_interval_range(preset, 1, n)
                ok = top < 1 or _ceiling_kind(lambda: run(top)) is None
                refused = _ceiling_kind(lambda: run(max(top + 1, 1))) == "primes"
                check(ok and refused,
                      f"{preset} at ceiling {ceiling}: {top} runs, {top + 1} refused")
    finally:
        research_limits.apply(dict(DEFAULTS))


def test_gaps_refusal_translated():
    from primeatlas.core.i18n import Translator
    from primeatlas.research import gaps_window, research_limits
    from primeatlas.research.research_ceiling import CeilingError, ceiling_message
    try:
        research_limits.apply({"SIEVE_BOUND": 1000})
        try:
            gaps_window.check_gap_range(1, 10 ** 4)
            check(False, "Gaps above the ceiling raises CeilingError")
            return
        except CeilingError as e:
            error = e
        check(error.kind == "primes" and error.ceiling == 1000,
              "Gaps above the ceiling raises CeilingError('primes', ..., ceiling)")
        en = ceiling_message(Translator("en").t, error)
        pl = ceiling_message(Translator("pl").t, error)
        check("1,000" in en and "1000" not in en.replace("1,000", ""),
              f"English refusal names the ceiling ({en!r})")
        check(pl != en and "sufit" in pl, f"Polish refusal is Polish ({pl!r})")
    finally:
        research_limits.apply(dict(DEFAULTS))


def test_primecount_batches():
    import subprocess
    from primeatlas.research import pi_approx_window
    from primeatlas.generation.engine_argv import build_primecount_query_argv
    check(pi_approx_window.PRIMECOUNT_BATCH == 1000, "PRIMECOUNT_BATCH is 1000")
    check(pi_approx_window.PRIMECOUNT_MAX_X == 2 ** 63 - 1, "primecount x maximum is 2^63 - 1")
    calls = []

    def query(batch):
        calls.append(list(batch))
        return [x // 2 for x in batch]

    checkpoints = list(range(2, 2 + 10 ** 5))
    values = pi_approx_window.pi_in_batches(checkpoints, query)
    check(len(calls) == 100 and all(len(c) == 1000 for c in calls),
          f"10^5 checkpoints: 100 calls of 1000 ({len(calls)})")
    check(values == [x // 2 for x in checkpoints], "the answers come back complete, in order")
    calls.clear()
    values = pi_approx_window.pi_in_batches(list(range(2, 2503)), query)
    check([len(c) for c in calls] == [1000, 1000, 501] and len(values) == 2501,
          f"2501 checkpoints: 1000 + 1000 + 501 ({[len(c) for c in calls]})")
    calls.clear()
    check(pi_approx_window.pi_in_batches([], query) == [] and calls == [],
          "no checkpoints: no call")

    def short(batch):
        return [0] * (len(batch) - 1)
    try:
        pi_approx_window.pi_in_batches([2, 3, 4], short)
        check(False, "a batch answered with too few values is refused")
    except ValueError:
        check(True, "a batch answered with too few values is refused")

    top = 2 ** 63 - 1
    argv = build_primecount_query_argv("pi_batch", *[top - i for i in range(1000)])
    from primeatlas.generation.wsl_command import build_wsl_logged_command, generation_log_paths
    portal = tempfile.mkdtemp(prefix="primecount_argv_")
    try:
        log_path, exit_path, _run_id = generation_log_paths(portal, "primecount")
        line = subprocess.list2cmdline(build_wsl_logged_command(argv, log_path, exit_path, portal))
    finally:
        shutil.rmtree(portal, ignore_errors=True)
    check(len(line) < 30_000, f"a full batch at x = 2^63 - 1 fits the command line ({len(line)})")


def main():
    test_defaults_and_apply()
    test_app_settings_round_trip()
    test_tools_read_current_ceilings()
    test_field_maxima()
    test_gaps_refusal_translated()
    test_primecount_batches()
    if failures:
        print(f"\n{len(failures)} FAILURE(S)")
        return 1
    print("\nALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
