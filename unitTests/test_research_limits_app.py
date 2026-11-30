"""
test_research_limits_app.py -- the Research ceilings in the real app: Settings > Limits, the
Research field maxima that follow them, the formula fields and primecount batches.

Drives the real app (temp storage, in-memory ui_state, AppSettings.save recorded):
  - Settings > Limits (primeatlas/settings/limits_section.py) shows one field per ceiling (research_limits.NAMES) holding the current
    value; Apply refuses 0, -1, an empty field and LIMIT_FACTOR x default + 1 with a dialog,
    saving and changing nothing; it takes 1 and LIMIT_FACTOR x default, saves them and sets
    research_dynamic at once (no restart); Restore defaults puts every default back;
  - every Research field with a maximum takes its maximum and turns red at maximum + 1, and
    Run/Check/Decompose then refuse with a dialog and start no job;
  - a preset, mode or source change moves the maximum at once, without editing the field;
  - a ceiling changed in Settings moves the maxima (fields re-checked at once);
  - formula fields: 9**9**9 is refused quickly with the formula message and no job; n^2 is a
    power; a non-whole n/2 is refused naming n; the result of a custom run matches the preset;
  - a double Run starts one job;
  - primecount: 2501 checkpoints go to WSL as batches of 1000, 1000 and 501, the result is
    complete.

Usage (Windows, real display):
    python unitTests\\test_research_limits_app.py
"""
import os
import sys
import time
import tkinter.messagebox

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_SCRIPT_DIR)
sys.path.insert(0, _REPO_ROOT)
sys.path.insert(0, os.path.join(_REPO_ROOT, "prime_sieve"))
sys.path.insert(0, _SCRIPT_DIR)

sys.stdout.reconfigure(errors="backslashreplace")

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
        print(f"FAIL: {message}")
    else:
        print(f"ok:   {message}")


def _patch_messageboxes():
    shown = []
    tkinter.messagebox.showinfo = lambda *a, **k: shown.append(("info", a, k))
    tkinter.messagebox.showerror = lambda *a, **k: shown.append(("error", a, k))
    tkinter.messagebox.showwarning = lambda *a, **k: shown.append(("warning", a, k))
    return shown


def _pump(app, seconds, until=None):
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.update()
        if until is not None and until():
            return True
        time.sleep(0.02)
    return until() if until is not None else True


def _set(entry, text):
    entry.delete(0, "end")
    entry.insert(0, str(text))


def _red(entry):
    entry.number_field.refresh(at_once=True)
    return entry.number_field.problem is not None


def _count_submits(worker, log):
    real = worker.submit

    def counting(job):
        log.append(job)
        return real(job)
    worker.submit = counting


class Probe:
    def __init__(self, app, shown):
        self.app = app
        self.shown = shown
        self.jobs = []

    def max_case(self, name, entry, maximum, action, others=()):
        """`entry` takes `maximum` and is red at maximum + 1, where `action` refuses with a
        dialog and starts no job. `others` (entry, text) are set first."""
        for other, text in others:
            _set(other, text)
        _set(entry, maximum)
        self.app.update()
        check(not _red(entry), f"{name}: the maximum {maximum} is accepted")
        _set(entry, maximum + 1)
        self.app.update()
        check(_red(entry), f"{name}: maximum + 1 turns the field red")
        self.shown.clear()
        before = len(self.jobs)
        action()
        self.app.update()
        check(len(self.jobs) == before and self.shown and self.shown[0][0] == "error",
              f"{name}: maximum + 1 is refused with a dialog, no job ({self.shown[:1]})")


def main():
    shown = _patch_messageboxes()
    from app_sandbox import isolate_app
    prime_atlas_v2, _portal = isolate_app()
    from primeatlas.research import (gaps_window, polynomials_window, research_const,
                                     research_dynamic, research_limits, squares_window)
    from primeatlas.research import research_pi_approx_tab as rpat
    from primeatlas.research.goldbach_window import BOTH_BASE_PMAX_CEILING

    app_cls = prime_atlas_v2._build_gui()
    app = app_cls()
    app.update()
    probe = Probe(app, shown)
    gaps = app.research_gaps_tab_widget
    goldbach = app.research_goldbach_tab_widget
    pi = app.research_pi_approx_tab_widget
    poly = app.research_polynomials_tab_widget
    squares = app.research_squares_tab_widget
    for worker in (gaps._gaps_worker, goldbach._goldbach_worker, pi._pi_worker,
                   poly._poly_worker, squares._squares_worker):
        _count_submits(worker, probe.jobs)

    # --- Settings > Limits -------------------------------------------------------------
    settings = app.settings_tab
    from primeatlas.settings.limits_section import LimitsSection
    check(isinstance(settings, LimitsSection), "the Settings tab has the Limits section")
    saves = []
    settings.app_settings.save = lambda: saves.append(dict(settings.app_settings.research_limits))
    entries = settings.research_limit_entries
    check(tuple(entries) == tuple(research_limits.NAMES),
          f"Settings > Limits has one field per ceiling ({tuple(entries)})")
    check(all(entries[n].get().replace(",", "").replace(" ", "")
              == str(getattr(research_dynamic, n)) for n in entries),
          "each field holds its current ceiling")
    for name in research_limits.NAMES:
        default = getattr(research_const, name)
        for bad in ("0", "-1", "", str(research_const.LIMIT_FACTOR * default + 1)):
            _set(entries[name], bad)
            shown.clear()
            saves.clear()
            settings.research_limits_apply_button.invoke()
            app.update()
            check(shown and not saves and getattr(research_dynamic, name) == default,
                  f"{name} = {bad!r}: refused, nothing saved or changed")
        _set(entries[name], default)
    for name in ("SIEVE_BOUND", "DECOMPOSE_N"):
        top = research_const.LIMIT_FACTOR * getattr(research_const, name)
        for value in (1, top):
            _set(entries[name], value)
            shown.clear()
            saves.clear()
            settings.research_limits_apply_button.invoke()
            app.update()
            check(not shown and saves and saves[-1].get(name) == value
                  and getattr(research_dynamic, name) == value,
                  f"{name} = {value}: saved and applied at once")
    shown.clear()
    settings.research_limits_restore_button.invoke()
    app.update()
    check(research_limits.current() == {n: getattr(research_const, n)
                                        for n in research_limits.NAMES}
          and saves and all(saves[-1].get(n) in (None, getattr(research_const, n))
                            for n in research_limits.NAMES),
          "Restore defaults puts every default back and saves it")
    check(all(entries[n].get().replace(",", "").replace(" ", "")
              == str(getattr(research_const, n)) for n in entries),
          "Restore defaults shows the defaults")

    bound = research_dynamic.SIEVE_BOUND
    # --- field maxima: Gaps --------------------------------------------------------------
    gaps_top = gaps_window.max_n_to(bound)
    probe.max_case("Gaps n_to", gaps.gaps_n_to_entry, gaps_top, gaps.gaps_run_button.invoke,
                   others=[(gaps.gaps_n_from_entry, 1)])
    probe.max_case("Gaps n_from", gaps.gaps_n_from_entry, gaps_top, gaps.gaps_run_button.invoke,
                   others=[(gaps.gaps_n_to_entry, 1)])
    _set(gaps.gaps_n_from_entry, 1)
    _set(gaps.gaps_n_to_entry, 10)

    # --- Goldbach --------------------------------------------------------------------------
    probe.max_case("Goldbach n", goldbach.goldbach_n_entry, BOTH_BASE_PMAX_CEILING,
                   goldbach.goldbach_run_button.invoke)
    for touch_once, ceiling in ((True, research_dynamic.WINDOW_N_TOUCH_ONCE),
                                (False, research_dynamic.WINDOW_N_ALL_COMBINATIONS)):
        goldbach.goldbach_touch_once_var.set(touch_once)
        _set(goldbach.goldbach_n_entry, ceiling + 2)
        shown.clear()
        before = len(probe.jobs)
        goldbach.goldbach_run_button.invoke()
        app.update()
        check(len(probe.jobs) == before and shown,
              f"Goldbach Check window above its mode ceiling {ceiling}: refused, no job")
    goldbach.goldbach_touch_once_var.set(True)
    _set(goldbach.goldbach_n_entry, 1000)
    goldbach._goldbach_ensure_viz_window()
    app.update()
    probe.max_case("Goldbach viz to", goldbach.goldbach_viz_n_entry, BOTH_BASE_PMAX_CEILING,
                   goldbach.goldbach_viz_check_button.invoke,
                   others=[(goldbach.goldbach_viz_range_from_entry, 4)])
    probe.max_case("Goldbach viz from", goldbach.goldbach_viz_range_from_entry,
                   BOTH_BASE_PMAX_CEILING - 2, goldbach.goldbach_viz_check_button.invoke,
                   others=[(goldbach.goldbach_viz_n_entry, 1000)])
    _set(goldbach.goldbach_viz_range_from_entry, 4)
    probe.max_case("Goldbach decompose n", goldbach.goldbach_viz_decompose_entry,
                   research_dynamic.DECOMPOSE_N, goldbach.goldbach_viz_decompose_button.invoke)
    _set(goldbach.goldbach_viz_decompose_entry, 100)

    # --- pi, with the source moving the maximum ----------------------------------------
    pi.pi_source_var.set("sieve")
    app.update()
    probe.max_case("pi x_to (sieve)", pi.pi_x_to_entry, bound, pi.pi_run_button.invoke,
                   others=[(pi.pi_x_from_entry, 2), (pi.pi_step_entry, 10 ** 7)])
    probe.max_case("pi x_from (sieve)", pi.pi_x_from_entry, bound, pi.pi_run_button.invoke,
                   others=[(pi.pi_x_to_entry, 100)])
    _set(pi.pi_x_from_entry, 2)
    _set(pi.pi_x_to_entry, 10 ** 12)
    app.update()
    check(_red(pi.pi_x_to_entry), "pi: x_to = 10^12 is red with the sieve")
    pi.pi_source_var.set("storage")
    app.update()
    check(_red(pi.pi_x_to_entry), "pi: x_to = 10^12 is red with storage")
    pi.pi_source_var.set("primecount")
    app.update()
    check(not _red(pi.pi_x_to_entry), "pi: switching to primecount clears the red at once")
    probe.max_case("pi x_to (primecount)", pi.pi_x_to_entry, 2 ** 63 - 1, pi.pi_run_button.invoke)
    pi.pi_source_var.set("sieve")
    app.update()
    _set(pi.pi_x_to_entry, 1000)

    # --- Polynomials, preset moving the maximum ---------------------------------------
    def poly_preset(pid):
        poly.poly_preset_combo.current(("landau", "euler", "custom").index(pid))
        poly.poly_preset_combo.event_generate("<<ComboboxSelected>>")
        app.update()

    poly_preset("landau")
    probe.max_case("Landau n_to", poly.poly_n_to_entry, 14_142, poly.poly_run_button.invoke,
                   others=[(poly.poly_n_from_entry, 0)])
    probe.max_case("Landau n_from", poly.poly_n_from_entry, 14_142, poly.poly_run_button.invoke,
                   others=[(poly.poly_n_to_entry, 10)])
    _set(poly.poly_n_from_entry, 0)
    _set(poly.poly_n_to_entry, 14_142)
    app.update()
    check(not _red(poly.poly_n_to_entry), "Landau: 14,142 not red")
    poly_preset("euler")
    check(_red(poly.poly_n_to_entry), "switching to Euler turns 14,142 red at once")
    poly_preset("custom")
    check(not _red(poly.poly_n_to_entry), "custom f(n): no maximum, 14,142 not red")
    _set(poly.poly_n_to_entry, 10 ** 30)
    check(not _red(poly.poly_n_to_entry), "custom f(n): 10^30 not red either")

    # --- Squares ------------------------------------------------------------------------
    def squares_preset(pid):
        squares.squares_preset_combo.current(
            ("legendre", "oppermann", "brocard", "custom").index(pid))
        squares.squares_preset_combo.event_generate("<<ComboboxSelected>>")
        app.update()

    for pid, top in (("legendre", 14_141), ("oppermann", 14_141), ("brocard", 1_662)):
        squares_preset(pid)
        probe.max_case(f"{pid} n_to", squares.squares_n_to_entry, top,
                       squares.squares_run_button.invoke,
                       others=[(squares.squares_n_from_entry, 1)])
        probe.max_case(f"{pid} n_from", squares.squares_n_from_entry, top,
                       squares.squares_run_button.invoke,
                       others=[(squares.squares_n_to_entry, 5)])
        _set(squares.squares_n_from_entry, 1)
    squares_preset("legendre")
    _set(squares.squares_n_to_entry, 1_663)
    app.update()
    check(not _red(squares.squares_n_to_entry), "Legendre: 1,663 not red")
    squares_preset("brocard")
    check(_red(squares.squares_n_to_entry), "switching to Brocard turns 1,663 red at once")
    squares_preset("custom")
    check(not _red(squares.squares_n_to_entry), "custom a(n), b(n): no maximum")
    _set(squares.squares_required_count_entry, 10 ** 30)
    check(not _red(squares.squares_required_count_entry), "required_count has no maximum")
    _set(squares.squares_required_count_entry, 1)

    # --- a ceiling changed in Settings moves the maxima at once -------------------------
    poly_preset("landau")
    _set(poly.poly_n_to_entry, 1000)
    _set(gaps.gaps_n_to_entry, gaps_window.max_n_to(10 ** 6))
    app.update()
    check(not _red(poly.poly_n_to_entry) and not _red(gaps.gaps_n_to_entry),
          "before: Landau 1000 and Gaps max_n_to(10^6) are not red")
    _set(entries["SIEVE_BOUND"], 10 ** 6)
    settings.research_limits_apply_button.invoke()
    app.update()
    check(poly.poly_n_to_entry.number_field.problem is not None,
          "after lowering the sieve bound to 10^6, Landau 1000 is red without an edit")
    check(gaps.gaps_n_to_entry.number_field.problem is None,
          "Gaps at max_n_to(10^6) stays accepted")
    _set(gaps.gaps_n_to_entry, gaps_window.max_n_to(10 ** 6) + 1)
    check(_red(gaps.gaps_n_to_entry), "Gaps above max_n_to(10^6) is red")
    settings.research_limits_restore_button.invoke()
    app.update()
    check(poly.poly_n_to_entry.number_field.problem is None,
          "Restore defaults clears the red at once")
    _set(gaps.gaps_n_to_entry, 10)

    # --- formula fields -------------------------------------------------------------------
    from primeatlas.research.research_formula import FormulaError, formula_message
    poly_preset("custom")
    _set(poly.poly_n_from_entry, 0)
    _set(poly.poly_n_to_entry, 20)
    _set(poly.poly_custom_formula_entry, "9**9**9")
    shown.clear()
    before = len(probe.jobs)
    t = time.time()
    poly.poly_run_button.invoke()
    app.update()
    dt = time.time() - t
    expected = formula_message(poly.T, FormulaError("too_large", 0), "9**9**9")
    check(dt < 1 and len(probe.jobs) == before and shown
          and shown[0][1][1] == expected,
          f"f(n) = 9**9**9: refused in {dt:.2f} s with the formula message, no job "
          f"({shown[:1]})")
    _set(poly.poly_custom_formula_entry, "n/2")
    shown.clear()
    before = len(probe.jobs)
    poly.poly_run_button.invoke()
    _pump(app, 30, lambda: not poly._poly_busy)
    check(len(probe.jobs) == before + 1 and shown
          and shown[0][1][1] == formula_message(poly.T, FormulaError("not_whole", 1), "n/2"),
          f"f(n) = n/2 from n = 0: the job stops at n = 1 with the formula message "
          f"({shown[:1]})")
    _set(poly.poly_n_from_entry, 1)
    shown.clear()
    before = len(probe.jobs)
    poly.poly_run_button.invoke()
    app.update()
    check(len(probe.jobs) == before and shown
          and shown[0][1][1] == formula_message(poly.T, FormulaError("not_whole", 1), "n/2"),
          f"f(n) = n/2 at n_from = 1: refused naming n ({shown[:1]})")

    def run_and_wait(tab_busy, button):
        shown.clear()
        button.invoke()
        _pump(app, 30, lambda: not tab_busy())

    _set(poly.poly_n_from_entry, 0)
    _set(poly.poly_custom_formula_entry, "n^2+1")
    run_and_wait(lambda: poly._poly_busy, poly.poly_run_button)
    custom = poly._poly_last_result
    poly_preset("landau")
    run_and_wait(lambda: poly._poly_busy, poly.poly_run_button)
    landau = poly._poly_last_result
    check(not shown and custom and landau
          and custom["prime_count"] == landau["prime_count"]
          and [r["value"] for r in custom["rows"]] == [r["value"] for r in landau["rows"]],
          "f(n) = n^2+1 gives the Landau result (^ is a power)")

    # a(n), b(n): n^2 and (n+1)^2 give the Legendre result
    squares_preset("custom")
    _set(squares.squares_n_from_entry, 1)
    _set(squares.squares_n_to_entry, 30)
    _set(squares.squares_required_count_entry, 1)
    _set(squares.squares_custom_a_entry, "n^2")
    _set(squares.squares_custom_b_entry, "(n+1)^2")
    run_and_wait(lambda: squares._squares_busy, squares.squares_run_button)
    custom = squares._squares_last_result
    squares_preset("legendre")
    run_and_wait(lambda: squares._squares_busy, squares.squares_run_button)
    legendre = squares._squares_last_result
    check(not shown and custom and legendre and custom["max_bound"] == legendre["max_bound"]
          and custom["counterexamples"] == legendre["counterexamples"],
          "a(n) = n^2, b(n) = (n+1)^2 give the Legendre result")
    squares_preset("custom")
    _set(squares.squares_custom_b_entry, "2**(10**6)")
    shown.clear()
    before = len(probe.jobs)
    squares.squares_run_button.invoke()
    app.update()
    check(len(probe.jobs) == before and shown and "2**(10**6)" in shown[0][1][1],
          f"b(n) = 2**(10**6): refused with the formula message ({shown[:1]})")
    _set(squares.squares_custom_b_entry, "(n+1)**2")
    squares_preset("legendre")

    # --- a double Run starts one job -----------------------------------------------------
    poly_preset("landau")
    _set(poly.poly_n_from_entry, 0)
    _set(poly.poly_n_to_entry, 5000)
    before = len(probe.jobs)
    poly.poly_run_button.invoke()
    poly.poly_run_button.invoke()
    poly._on_poly_run()
    _pump(app, 30, lambda: not poly._poly_busy)
    check(len(probe.jobs) == before + 1, f"a double Run starts one job ({len(probe.jobs) - before})")

    # --- primecount batches ----------------------------------------------------------------
    calls = []

    def fake_query(argv, _portal_folder, timeout=120):
        xs = [int(a) for a in argv[4:]]
        calls.append(len(xs))
        return True, [x // 3 for x in xs]
    real_query = rpat.run_primecount_wsl_blocking
    rpat.run_primecount_wsl_blocking = fake_query
    try:
        pi.pi_source_var.set("primecount")
        _set(pi.pi_x_from_entry, 10)
        _set(pi.pi_x_to_entry, 10 + 2500 * 7)
        _set(pi.pi_step_entry, 7)
        run_and_wait(lambda: pi._pi_busy, pi.pi_run_button)
        result = pi._pi_last_result
        check(calls == [1000, 1000, 501], f"2501 checkpoints: batches of 1000, 1000, 501 ({calls})")
        check(not shown and result is not None and result.get("source") == "primecount",
              f"the primecount run completes ({shown[:1]})")
    finally:
        rpat.run_primecount_wsl_blocking = real_query
        pi.pi_source_var.set("sieve")

    app.destroy()
    if failures:
        print(f"\n{len(failures)} FAILURE(S)")
        return 1
    print("\nALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
