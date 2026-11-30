"""The maxima of the Generation forms' number fields in the real app (temp storage, launches
stubbed):
  1. a value above a field's maximum turns it red and its action (pipeline Run, k-tuple Run,
     constellation Run) refuses it with one error, launches nothing and keeps the text; the
     maximum itself passes, so do 10^30 and a 4301-digit number not (both red);
  2. the engine knobs: segment and region 1 048 576 KiB, windows at floor 25 and v7's widest
     Auto run 100 000, pieces per thread 1024, pt1 chunk 1 048 576 KiB, the v7 jump gear
     10 000 % (threshold, landing cost, block length) and 10^6 (block cost);
  3. the pipeline form: window width 10^10, batches per worker 1024, iterations no maximum;
     windows per iteration the engine's per-run cap (v4.1 1000, the others 100 000), checked
     again at once when the engine changes, both ways; parallel instances at most the windows
     per iteration, checked again at once when that field changes, both ways;
  4. the k-tuple form: floor 35, locations 10^6, trial-division depth 10^8, MR rounds 64, pass
     number no maximum; window, step and fragment width at most the floor's width 9 * 10^N,
     fragment start at most the floor's width minus the window; each checked again at once
     when the floor or the window changes, both ways; with no valid floor no floor-tied
     maximum applies;
  5. the constellation finder's floor 35, blank still allowed (every floor with data).
Windows, real display:
    python unitTests/test_generation_limits_app.py
"""
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "prime_sieve"))
sys.path.insert(0, os.path.join(ROOT, "constellation"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_time_simulation import FAKE_FREE_RAM, check  # noqa: E402
from test_field_refusal_app import Harness, _fields_of  # noqa: E402

HUGE = "1" + "0" * 30
LONG = "1" + "0" * 4300


def _state(var):
    """{problem} of the fields bound to `var` ("no field" when none is)."""
    fields = _fields_of([var])
    return {f.problem for f in fields} if fields else {"no field"}


def _bounds(var, high, label):
    """`high` passes, high + 1, 10^30 and a 4301-digit number are red; the old text back."""
    old = var.get()
    got = []
    for text in (str(high), str(high + 1), HUGE, LONG):
        var.set(text)
        got.append(_state(var))
    var.set(old)
    want = [{None}, {"range"}, {"range"}, {"range"}]
    return check(got == want, f"{label}: {high:,} passes, one more, 10^30 and 4301 digits are "
                              f"red ({got})")


def _unbounded(var, label):
    old = var.get()
    var.set(HUGE)
    got = _state(var)
    var.set(old)
    return check(got == {None}, f"{label}: no maximum, 10^30 passes ({got})")


def _refused(h, label, action, var, text):
    """`action` with `var` holding `text`: one error, nothing launched, the text kept."""
    refusal = h.app.generation_tab_widget.T("number_field.fix_field", reason="").split("\n")[0]
    old = var.get()
    var.set(text)
    h.app.update()
    h.errors.clear()
    h.dialogs.clear()
    launched = h._guarded(action)
    h.app.update()
    passed = check(len(h.errors) == 1 and refusal in h.errors[0] and not h.dialogs
                   and not launched and var.get() == text,
                   f"{label}: refused with one error, nothing launched, the text kept "
                   f"({h.errors[:2]} {h.dialogs[:1]} launched {launched} {var.get()!r})")
    var.set(old)
    h.app.update()
    return passed


def knob_checks(h, gen):
    passed = True
    knobs = gen._engine_fields
    highs = {"v7_segment_kb": 1_048_576, "v7_region_kb": 1_048_576,
             "v7_windows_at_25": 100_000, "v7_pieces_per_thread": 1024,
             "v7_auto_max_windows": 100_000, "v7_jump_model_pct": 10_000,
             "v7_jump_block_cost": 10 ** 6, "v7_jump_landing_cost_pct": 10_000,
             "v7_block_model_pct": 10_000, "v5_segment_kb": 1_048_576,
             "v6_pieces_per_thread": 1024, "pt1_chunk_kb": 1_048_576}
    for key, high in highs.items():
        passed &= _bounds(knobs.knob_vars[key], high, f"knob {key}")
    knobs.engine_var.set("v7")
    h.app.update()
    passed &= _refused(h, "pipeline Run with v7 segment 1 048 577", gen._on_run_loop,
                       knobs.knob_vars["v7_segment_kb"], "1048577")
    knobs.engine_var.set("pt1")
    h.app.update()
    passed &= _refused(h, "pipeline Run with pt1 chunk 1 048 577", gen._on_run_loop,
                       knobs.knob_vars["pt1_chunk_kb"], "1048577")
    knobs.engine_var.set("v7")
    h.app.update()
    return passed


def loop_checks(h, gen):
    passed = True
    loop = gen._loop_vars
    knobs = gen._engine_fields
    passed &= _bounds(loop["window_m"], 10 ** 10, "pipeline window width")
    passed &= _bounds(loop["batches_per_worker"], 1024, "pipeline batches per worker")
    passed &= _unbounded(loop["run_count"], "pipeline iterations")
    passed &= _refused(h, "pipeline Run with window width 10^10 + 1", gen._on_run_loop,
                       loop["window_m"], str(10 ** 10 + 1))

    old_count, old_instances = loop["window_count_per_run"].get(), loop["n_instances"].get()
    loop["n_instances"].set("1")
    for engine, high in (("v4.1", 1000), ("v5", 100_000), ("v7", 100_000), ("pt1", 100_000)):
        knobs.engine_var.set(engine)
        h.app.update()
        passed &= _bounds(loop["window_count_per_run"], high, f"windows per iteration ({engine})")
    loop["window_count_per_run"].set("5000")
    knobs.engine_var.set("v7")
    h.app.update()
    passed &= check(_state(loop["window_count_per_run"]) == {None}, "5000 windows pass on v7")
    knobs.engine_var.set("v4.1")
    h.app.update()
    passed &= check(_state(loop["window_count_per_run"]) == {"range"},
                    f"switching to v4.1 turns 5000 windows red at once "
                    f"({_state(loop['window_count_per_run'])})")
    passed &= _refused(h, "pipeline Run on v4.1 with 5000 windows", gen._on_run_loop,
                       loop["window_count_per_run"], "5000")
    knobs.engine_var.set("v7")
    h.app.update()
    passed &= check(_state(loop["window_count_per_run"]) == {None},
                    "back to v7: 5000 windows pass again at once")

    loop["window_count_per_run"].set("10")
    h.app.update()
    passed &= _bounds(loop["n_instances"], 10, "parallel instances with 10 windows")
    loop["n_instances"].set("11")
    h.app.update()
    passed &= check(_state(loop["n_instances"]) == {"range"}, "11 instances on 10 windows: red")
    loop["window_count_per_run"].set("20")
    h.app.update()
    passed &= check(_state(loop["n_instances"]) == {None},
                    f"windows raised to 20: 11 instances pass at once "
                    f"({_state(loop['n_instances'])})")
    loop["window_count_per_run"].set("5")
    h.app.update()
    passed &= check(_state(loop["n_instances"]) == {"range"},
                    "windows lowered to 5: 11 instances red at once")
    passed &= _refused(h, "pipeline Run with 11 instances on 5 windows", gen._on_run_loop,
                       loop["n_instances"], "11")
    loop["window_count_per_run"].set("abc")
    h.app.update()
    passed &= check(_state(loop["n_instances"]) == {None},
                    "no valid window count: instances have no maximum")
    loop["window_count_per_run"].set(old_count)
    loop["n_instances"].set(old_instances)
    h.app.update()
    return passed


def ktuple_checks(h, gen):
    passed = True
    kt = gen._ktuple_vars
    old = {key: var.get() for key, var in kt.items()}
    passed &= _bounds(kt["base_exponent"], 35, "k-tuple floor")
    passed &= _bounds(kt["n_locations"], 10 ** 6, "k-tuple locations")
    passed &= _bounds(kt["deep_prime_limit"], 10 ** 8, "k-tuple trial-division depth")
    passed &= _bounds(kt["mr_rounds"], 64, "k-tuple MR rounds")
    passed &= _unbounded(kt["pass_counter"], "k-tuple pass number")
    passed &= _refused(h, "k-tuple Run with MR rounds 65", lambda: gen._launch_ktuple(auto=False),
                       kt["mr_rounds"], "65")
    passed &= _refused(h, "k-tuple Auto with floor 36", lambda: gen._launch_ktuple(auto=True),
                       kt["base_exponent"], "36")

    kt["base_exponent"].set("7")
    kt["window_m"].set("1000")
    h.app.update()
    width7 = 9 * 10 ** 7
    for key in ("window_m", "step", "fragment_width"):
        passed &= _bounds(kt[key], width7, f"k-tuple {key} on floor 7")
    passed &= _bounds(kt["fragment_start"], width7 - 1000,
                      "k-tuple fragment start on floor 7, window 1000")
    kt["window_m"].set("5000")
    h.app.update()
    passed &= _bounds(kt["fragment_start"], width7 - 5000,
                      "k-tuple fragment start after the window becomes 5000")
    kt["fragment_start"].set(str(width7 - 1000))
    h.app.update()
    passed &= check(_state(kt["fragment_start"]) == {"range"},
                    "a start that fit window 1000 is red with window 5000")
    kt["window_m"].set("1000")
    h.app.update()
    passed &= check(_state(kt["fragment_start"]) == {None},
                    "window back to 1000: the start passes again at once")

    kt["step"].set(str(width7 + 1))
    h.app.update()
    passed &= check(_state(kt["step"]) == {"range"}, "step 9*10^7 + 1 on floor 7: red")
    passed &= _refused(h, "k-tuple Run with step past floor 7", lambda: gen._launch_ktuple(auto=False),
                       kt["step"], str(width7 + 1))
    kt["base_exponent"].set("8")
    h.app.update()
    passed &= check(_state(kt["step"]) == {None}, "floor 8: the same step passes at once")
    kt["base_exponent"].set("7")
    h.app.update()
    passed &= check(_state(kt["step"]) == {"range"}, "back to floor 7: red again at once")
    for floor_text in ("", "abc"):
        kt["base_exponent"].set(floor_text)
        h.app.update()
        passed &= check(_state(kt["step"]) == {None},
                        f"floor {floor_text!r}: no floor-tied maximum ({_state(kt['step'])})")
    kt["base_exponent"].set("0")
    h.app.update()
    passed &= _bounds(kt["window_m"], 9, "k-tuple window on floor 0")
    for key, value in old.items():
        kt[key].set(value)
    h.app.update()
    return passed


def constellation_checks(h, gen):
    var = gen._const_base_exponent_var
    passed = _bounds(var, 35, "constellation floor")
    old = var.get()
    var.set("")
    passed &= check(_state(var) == {None}, "constellation floor blank: every floor, no problem")
    var.set(old)
    passed &= _refused(h, "constellation Run with floor 36", gen._on_run_constellation, var, "36")
    return passed


def main():
    import prime_atlas_v2
    from tkinter import messagebox
    errors, dialogs = [], []
    messagebox.showinfo = lambda title, text="", **k: dialogs.append(text)
    messagebox.showwarning = lambda title, text="", **k: dialogs.append(text)
    messagebox.showerror = lambda title, text="", **k: errors.append(text)
    messagebox.askyesno = lambda *a, **k: dialogs.append("askyesno") or False
    messagebox.askokcancel = lambda *a, **k: dialogs.append("askokcancel") or False
    portal = tempfile.mkdtemp(prefix="primeatlas_generation_limits_")
    app = None
    passed = False
    try:
        sys.argv = ["prime_atlas_v2.py"]
        from app_sandbox import isolate_app
        isolate_app(portal)
        from primeatlas.generation import time_simulation_controls
        time_simulation_controls.estimate_free_ram_bytes = lambda **_k: FAKE_FREE_RAM
        app = prime_atlas_v2._build_gui()()
        app.update()
        gen = app.generation_tab_widget
        h = Harness(app, errors, dialogs)
        passed = knob_checks(h, gen)
        passed &= loop_checks(h, gen)
        passed &= ktuple_checks(h, gen)
        passed &= constellation_checks(h, gen)
    finally:
        if app is not None:
            try:
                app.destroy()
            except Exception:  # noqa: BLE001
                pass
        shutil.rmtree(portal, ignore_errors=True)
    print("ALL CHECKS PASSED" if passed else "SOME CHECKS FAILED")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
