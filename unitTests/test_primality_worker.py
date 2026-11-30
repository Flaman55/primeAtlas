"""
test_primality_worker.py -- functional test of the Primality tests sub-tab (Prime numbers ->
Primality tests): its PersistentWorker runs every job through primality_runner, a child
Python process killed at the tab's time limit or on Stop.

Drives the real app (in-memory ui_state, temp storage) through its buttons:
  - Check and Factorize of small numbers fill the results as before;
  - N above the 2000-digit ceiling (typed, or restored from the remembered field) is refused
    by both buttons with no child started; 10^2000 - 1 is accepted;
  - the time limit field: 0, -1, 3601 and an empty field are refused, 1 and 3600 accepted,
    the default is 60, a remembered value is restored and a change is remembered;
  - a Check past the limit shows the finished methods and "time limit" for the rest;
  - Stop is disabled while idle (invoking it then changes nothing); during a run it kills the
    child at once and the results say "stopped";
  - a double click, or the other button during a run, starts no second child;
  - closing the app during a run leaves no child running;
  - a runner error is shown in an error dialog and the tab is usable again.

Usage (Windows, real display):
    python unitTests\\test_primality_worker.py
"""
import os
import sys
import time
import tkinter.messagebox

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_SCRIPT_DIR)
sys.path.insert(0, _REPO_ROOT)
sys.path.insert(0, os.path.join(_REPO_ROOT, "prime_sieve"))

# Refusals of long bounds hold · and −, which a cp1250 console cannot print.
sys.stdout.reconfigure(errors="backslashreplace")

failures = []

P30 = 100000000000000000000000000319
Q30 = 300000000000000000000000000007
M3217 = 2 ** 3217 - 1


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
    entry.insert(0, text)


def main():
    shown = _patch_messageboxes()

    from app_sandbox import isolate_app
    prime_atlas_v2, _portal = isolate_app()
    from primeatlas.core import ui_state_dynamic
    ui_state_dynamic.STORE.set("primality.number", "10^2000")
    ui_state_dynamic.STORE.set("primality.time_limit", "7")
    import primeatlas.primality.primality_tab as pt
    from primeatlas.primality import primality_runner as runner

    launched = []
    real_launch = runner.launch

    def counting_launch(job, env=None):
        proc = real_launch(job, env=env)
        launched.append(proc)
        return proc
    runner.launch = counting_launch

    app_cls = prime_atlas_v2._build_gui()
    app = app_cls()
    app.update()
    tab = app.primality_tab_widget
    T = tab.T
    idle = lambda: not tab._primality_busy  # noqa: E731

    # --- remembered values are restored; the remembered N above the ceiling is refused ----
    check(tab.primality_number_entry.get() == "10^2000"
          and tab.primality_time_entry.get() == "7",
          "the remembered N and time limit are restored")
    for name, button in (("Check", tab.primality_check_button),
                         ("Factorize", tab.primality_factorize_button)):
        shown.clear()
        button.invoke()
        app.update()
        check(not launched and not tab._primality_busy and shown,
              f"{name}: the remembered 10^2000 (2001 digits) is refused, no child starts")
    _set(tab.primality_time_entry, "60")
    _pump(app, 0.3)
    check(ui_state_dynamic.STORE.get("primality.time_limit") == "60",
          "a changed time limit is remembered")

    # --- small numbers: results as before -------------------------------------------------
    _set(tab.primality_number_entry, "97")
    tab.primality_check_button.invoke()
    _pump(app, 10, idle)
    rows = [tab.primality_results_tree.item(i, "values")
            for i in tab.primality_results_tree.get_children()]
    check(len(rows) == 3 and all(r[1] == T("primality.verdict_prime") for r in rows),
          f"Check 97: three rows, every one prime ({rows})")
    _set(tab.primality_number_entry, "60")
    tab.primality_factorize_button.invoke()
    _pump(app, 10, idle)
    check(tab.primality_factors_only_var.get() == "2^2 x 3 x 5",
          f"Factorize 60 = 2^2 x 3 x 5 ({tab.primality_factors_only_var.get()!r})")

    # --- N at and above the ceiling --------------------------------------------------------
    for text in ("10^2000", "10**2000"):
        _set(tab.primality_number_entry, text)
        app.update()
        n = len(launched)
        shown.clear()
        tab.primality_factorize_button.invoke()
        app.update()
        check(len(launched) == n and not tab._primality_busy and shown,
              f"Factorize {text}: refused, no child starts")
    _set(tab.primality_number_entry, "10^2000-1")
    app.update()
    n = len(launched)
    shown.clear()
    tab.primality_check_button.invoke()
    app.update()
    check(len(launched) == n + 1 or tab._primality_busy,
          "Check 10^2000 - 1 (2000 digits) is accepted")
    tab.primality_stop_button.invoke()
    _pump(app, 3, idle)

    # --- the time limit field ------------------------------------------------------------
    _set(tab.primality_number_entry, "97")
    for text in ("0", "-1", "3601", ""):
        _set(tab.primality_time_entry, text)
        app.update()
        n = len(launched)
        shown.clear()
        tab.primality_check_button.invoke()
        app.update()
        check(len(launched) == n and not tab._primality_busy and shown,
              f"time limit {text!r}: refused, no child starts")
    for text in ("1", "3600"):
        _set(tab.primality_time_entry, text)
        app.update()
        n = len(launched)
        tab.primality_check_button.invoke()
        _pump(app, 10, idle)
        check(len(launched) == n + 1, f"time limit {text!r}: accepted")

    # --- Check past the limit -------------------------------------------------------------
    _set(tab.primality_number_entry, str(M3217))
    _set(tab.primality_time_entry, "3")
    t = time.time()
    tab.primality_check_button.invoke()
    _pump(app, 10, idle)
    dt = time.time() - t
    rows = [tab.primality_results_tree.item(i, "values")
            for i in tab.primality_results_tree.get_children()]
    check(idle() and dt < 3 + 1.5, f"Check past a 3 s limit is over within 4.5 s ({dt:.1f} s)")
    check(len(rows) == 3 and rows[-1][1] == T("primality.verdict_time_limit"),
          f"Check past the limit: three rows, the unfinished say 'time limit' ({rows})")

    # --- Stop -------------------------------------------------------------------------------
    _set(tab.primality_time_entry, "60")
    check(str(tab.primality_stop_button.cget("state")) == "disabled",
          "Stop is disabled while idle")
    before = (tab.primality_factor_result_var.get(), app.status.get(), len(launched))
    tab.primality_stop_button.invoke()
    app.update()
    check((tab.primality_factor_result_var.get(), app.status.get(), len(launched)) == before,
          "Stop while idle changes nothing")
    _set(tab.primality_number_entry, str(2 ** 5 * P30 * Q30))
    tab.primality_use_sympy_var.set(False)
    tab.primality_factorize_button.invoke()
    _pump(app, 1.0)
    check(str(tab.primality_stop_button.cget("state")) == "normal",
          "Stop is enabled during a run")
    proc = launched[-1]
    t = time.time()
    tab.primality_stop_button.invoke()
    _pump(app, 3, idle)
    dt = time.time() - t
    check(idle() and proc.poll() is not None and dt < 1.5,
          f"Stop during Factorize ends the child at once ({dt:.1f} s)")
    text = tab.primality_factor_result_var.get()
    check(T("primality.factor_result_stopped_note") in text and "2^5" in text,
          f"Factorize stopped: the factors found and the 'stopped' note ({text[-90:]!r})")
    _set(tab.primality_number_entry, str(M3217))
    tab.primality_check_button.invoke()
    _pump(app, 0.5)
    tab.primality_stop_button.invoke()
    _pump(app, 3, idle)
    rows = [tab.primality_results_tree.item(i, "values")
            for i in tab.primality_results_tree.get_children()]
    check(idle() and rows and rows[-1][1] == T("primality.verdict_stopped"),
          f"Check stopped: the unfinished methods say 'stopped' ({rows})")

    # --- no second child --------------------------------------------------------------------
    _set(tab.primality_number_entry, str(P30 * Q30))
    n = len(launched)
    tab.primality_factorize_button.invoke()
    tab.primality_factorize_button.invoke()
    tab.primality_check_button.invoke()
    _pump(app, 0.5)
    tab.primality_check_button.invoke()
    _pump(app, 0.3)
    check(len(launched) == n + 1, f"double click and the other button start one child only "
                                  f"({len(launched) - n})")
    tab.primality_stop_button.invoke()
    _pump(app, 3, idle)

    # --- a runner error --------------------------------------------------------------------
    real_run = pt.primality_runner.run

    def fake_raise(*_a, **_k):
        raise RuntimeError("fake failure for this test")
    pt.primality_runner.run = fake_raise
    shown.clear()
    _set(tab.primality_number_entry, "7")
    tab.primality_check_button.invoke()
    _pump(app, 3, idle)
    pt.primality_runner.run = real_run
    check(idle() and any("fake failure for this test" in str(c) for c in shown),
          f"a runner error is shown in an error dialog ({shown[:1]})")
    tab.primality_factorize_button.invoke()
    _pump(app, 10, idle)
    check(tab.primality_factors_only_var.get() == "7", "the tab works again after the error")

    # --- closing the app during a run ------------------------------------------------------
    _set(tab.primality_number_entry, str(P30 * Q30))
    tab.primality_factorize_button.invoke()
    _pump(app, 0.5)
    proc = launched[-1]
    app.destroy()
    deadline = time.time() + 2
    while proc.poll() is None and time.time() < deadline:
        time.sleep(0.05)
    check(proc.poll() is not None, "closing the app during a run leaves no child running")

    if failures:
        print(f"\n{len(failures)} FAILURE(S)")
        return 1
    print("\nALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
