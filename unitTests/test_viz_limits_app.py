"""The ranges of the Visualization tabs' number fields in the real app (temp storage,
launches stubbed):
  1. every field has its range: the ends pass, one step past either end is red (a whole
     number field one, a fraction field 0.5); a field without a maximum takes 10^30;
  2. Rings: N 2.., From 0..To, To From.., max load count 1..10^8, tempo 30..2000, theta 0..1,
     point and hit point size 1..256, HUD font 1..500, pattern k 2..100 and p0 3..10^14;
     Sphere: N 1.., rings 1..1 000 000, frames 1..1000, tempo 30..2000, spin -360..360, N step
     1.., chunk 1..10^7, segments 8..1024, curves 0..10^5, point and node size 1..256, HUD and
     label font 1..500, visible fibers 0..10^4, pair cap 0..10^8, fiber samples 2..1000;
     Tree: N 0.., depth 1..30, branches and N step 1.., tempo 30..2000, max nodes 1..10^7,
     multiples 2..10^6, max points 1..10^7, height 1..100, stripes 1..6, point and node size
     1..256, labels 0..10^6, HUD and label font 1..500; Assembly: depth 1..30, frames 1..1000,
     tempo 30..2000, lane dots and detail cells 0..10^6, max lanes 1..10^8, cell size and
     cell spacing 1..256, cell spacing also "auto"; the generate dialog: From 0..To, To
     max(2, From)..10^36 - 1;
  3. Start of each tab refuses a value past its maximum with one error, launches nothing and
     keeps the text;
  4. Rings From/To and the generate dialog's From/To check each other at once, both ways: a
     From above To turns both red, raising To (or lowering From) clears both;
  5. a saved value past its maximum loads as typed and red;
  6. switching Tree -> Assembly -> Tree keeps every text and which fields are red;
  7. a field's tip names its range;
  8. in-range values reach the argv as before: cell spacing "12" as "12", "auto" as "auto",
     a blank one is left out.
Windows, real display:
    python unitTests/test_viz_limits_app.py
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

from test_field_refusal_app import Launched, _set_text  # noqa: E402
from test_field_refusal_viz_app import _run_dialog, _start  # noqa: E402
from test_time_simulation import FAKE_FREE_RAM, check  # noqa: E402

HUGE = 10 ** 30
SAVED_RINGS = "2000000"


def _problem(entry, text):
    _set_text(entry, text)
    entry.number_field.refresh(at_once=True)
    return entry.number_field.problem


def _bounds(label, entry, low, high, whole=True):
    """The ends pass, one step past them is red, 10^30 passes when there is no maximum."""
    old = entry.get()
    step = 1 if whole else 0.5
    got = {"low": _problem(entry, str(low)), "below": _problem(entry, str(low - step))}
    want = {"low": None, "below": "range"}
    if high is None:
        got["10^30"] = _problem(entry, str(HUGE))
        want["10^30"] = None
    else:
        got["high"] = _problem(entry, str(high))
        got["above"] = _problem(entry, str(high + step))
        want.update({"high": None, "above": "range"})
    _problem(entry, old)
    shown = f"{low}.." + (f"{high:,}" if high is not None else "")
    return check(got == want, f"{label} {shown} ({got})")


def rings_fields(tab):
    source = tab.pattern_source
    return [("Rings N", tab.n_entry, 2, None, True),
            ("Rings max load count", tab.max_load_count_entry, 1, 10 ** 8, True),
            ("Rings tempo", tab.tempo_ms_entry, 30, 2000, True),
            ("Rings theta", tab.general_law_theta_entry, 0, 1, False),
            ("Rings point size", tab.point_size_entry, 1, 256, False),
            ("Rings hit point size", tab.hit_point_size_entry, 1, 256, False),
            ("Rings HUD font", tab.hud_font_size_entry, 1, 500, True),
            ("Rings pattern k", source.k_entry, 2, 100, True),
            ("Rings pattern p0", source.p0_entry, 3, 10 ** 14, True)]


def sphere_fields(tab):
    ranges = {"rings": (1, 1_000_000, True), "frames": (1, 1000, True),
              "tempo_ms": (30, 2000, True), "spin": (-360, 360, False), "n_step": (1, None, True),
              "chunk": (1, 10 ** 7, True), "segments": (8, 1024, True),
              "max_curves": (0, 10 ** 5, True), "point_size": (1, 256, False),
              "node_size": (1, 256, False), "hud_font_size": (1, 500, True),
              "label_font_size": (1, 500, True), "visible_fibers": (0, 10 ** 4, True),
              "pair_cap": (0, 10 ** 8, True), "fiber_samples": (2, 1000, True)}
    from primeatlas.visualization.sphere import sphere_tab as st
    rows = [("Sphere N", tab.n_entry, 1, None, True)]
    for attr, _label, key, _default, _kind in st._ALL_FIELDS + st._ALL_FIBER_FIELDS:
        low, high, whole = ranges.pop(key)
        rows.append((f"Sphere {key}", getattr(tab, attr), low, high, whole))
    assert not ranges, ranges
    return rows


def tree_fields(tab):
    ranges = {"max_labels": (0, 10 ** 6, True), "hud_font_size": (1, 500, True),
              "label_font_size": (1, 500, True), "node_size": (1, 256, False),
              "depth": (1, 30, True), "drawn_branches": (1, None, True), "n_step": (1, None, True),
              "tempo_ms": (30, 2000, True), "max_nodes": (1, 10 ** 7, True),
              "multiples": (2, 10 ** 6, True), "max_points": (1, 10 ** 7, True),
              "height": (1, 100, False), "max_stripes": (1, 6, True),
              "point_size": (1, 256, False), "assembly_depth": (1, 30, True),
              "frames": (1, 1000, True), "assembly_tempo_ms": (30, 2000, True),
              "lane_dots": (0, 10 ** 6, True), "detail_cells": (0, 10 ** 6, True),
              "max_lanes": (1, 10 ** 8, True), "cell_size": (1, 256, False),
              "cell_spacing": (1, 256, False)}
    from primeatlas.visualization.tree import tree_tab as tt
    rows = [("Tree N", tab.n_entry, 0, None, True)]
    for attr, _label, key, _default, _kind in (tt._COMMON_FIELDS + tt._TREE_FIELDS
                                               + tt._TREE_APPEARANCE_FIELDS
                                               + tt._ASSEMBLY_FIELDS):
        low, high, whole = ranges.pop(key)
        rows.append((f"Tree {key}", getattr(tab, attr), low, high, whole))
    assert not ranges, ranges
    return rows


def check_ranges(app):
    rings, sphere, tree = app.rings_tab_widget, app.sphere_tab_widget, app.tree_tab_widget
    passed = True
    for row in rings_fields(rings) + sphere_fields(sphere) + tree_fields(tree):
        passed &= _bounds(*row)
    passed &= check(_problem(tree.cell_spacing_entry, "auto") is None,
                    "Tree cell spacing takes auto")
    _problem(tree.cell_spacing_entry, "auto")
    passed &= _pair_bounds("Rings", rings.load_range_from_entry, rings.load_range_to_entry, 0, 0)

    def dialog_script(dialog, from_entry, to_entry, generate):
        ok = _pair_bounds("generate dialog", from_entry, to_entry, 0, 2)
        _set_text(from_entry, "")
        ok &= _bounds("generate dialog To", to_entry, 2, 10 ** 36 - 1)
        return ok
    _result, ok = _run_dialog(rings, "", "1000", dialog_script)
    passed &= ok
    return passed


def _pair_bounds(label, from_entry, to_entry, from_low, to_low):
    """From from_low..To and To from max(to_low, From)..: the ends of each with the other
    holding 1000 / 10."""
    old = from_entry.get(), to_entry.get()
    _set_text(to_entry, "1000")
    ok = _bounds(f"{label} From (To 1000)", from_entry, from_low, 1000)
    _set_text(from_entry, "10")
    ok &= _bounds(f"{label} To (From 10)", to_entry, max(to_low, 10), None)
    _set_text(from_entry, old[0])
    _set_text(to_entry, old[1])
    return ok


def _both(from_entry, to_entry):
    from_entry.update()
    from_entry.update_idletasks()
    return from_entry.number_field.problem, to_entry.number_field.problem


def check_pair_follows(label, from_entry, to_entry):
    """A change in one field re-checks the other at once, both ways."""
    old = _set_text(from_entry, ""), _set_text(to_entry, "")
    got = []
    for target, text in ((from_entry, "100"), (to_entry, "1000"), (from_entry, "500"),
                         (to_entry, "400"), (to_entry, "600"), (from_entry, "700"),
                         (from_entry, "50")):
        target.delete(0, "end")
        target.insert(0, text)
        got.append(_both(from_entry, to_entry))
    want = [(None, None), (None, None), (None, None), ("range", "range"), (None, None),
            ("range", "range"), (None, None)]
    _set_text(from_entry, old[0])
    _set_text(to_entry, old[1])
    from_entry.number_field.refresh(at_once=True)
    to_entry.number_field.refresh(at_once=True)
    return check(got == want, f"{label} From/To follow each other at once, both ways ({got})")


def check_pairs(app):
    rings = app.rings_tab_widget
    mode = rings.mode_var.get()
    rings.mode_var.set("range")  # From/To are enabled in range mode only
    rings._on_mode_changed()
    passed = check_pair_follows("Rings", rings.load_range_from_entry, rings.load_range_to_entry)
    rings.mode_var.set(mode)
    rings._on_mode_changed()

    def dialog_script(dialog, from_entry, to_entry, generate):
        return check_pair_follows("generate dialog", from_entry, to_entry)
    _result, ok = _run_dialog(rings, "", "1000", dialog_script)
    return passed & ok


def check_refusals(h_errors, app):
    T = app.generation_tab_widget.T
    refusal = T("number_field.fix_field", reason="").split("\n")[0]
    rings, sphere, tree = app.rings_tab_widget, app.sphere_tab_widget, app.tree_tab_widget
    from primeatlas.visualization.tree import tree_tab as tt
    passed = True
    cases = [("Rings", rings, None, rings.hud_font_size_entry, "501"),
             ("Sphere", sphere, None, sphere.segments_entry, "1025"),
             ("Tree", tree, tt.MODE_TREE, tree.max_nodes_entry, str(10 ** 7 + 1)),
             ("Assembly", tree, tt.MODE_ASSEMBLY, tree.max_lanes_entry, str(10 ** 8 + 1))]
    for label, tab, mode, entry, text in cases:
        if mode is not None:
            tab.set_mode(mode)
        start = _start(tab)
        old = _set_text(entry, text)
        app.update()
        h_errors.clear()
        launched = False
        try:
            start()
        except Launched:
            launched = True
        app.update()
        kept = entry.get() == text
        passed &= check(len(h_errors) == 1 and refusal in h_errors[0] and not launched and kept,
                        f"{label} Start refuses {text}: one error, nothing launched, text kept "
                        f"({h_errors[:1]} launched {launched} kept {kept})")
        _set_text(entry, old)
    tree.set_mode(tt.MODE_TREE)
    h_errors.clear()
    return passed


def check_saved(app):
    entry = app.sphere_tab_widget.rings_entry
    entry.number_field.refresh(at_once=True)
    return check(entry.get() == SAVED_RINGS and entry.number_field.problem == "range",
                 f"a saved value past its maximum loads as typed and red ({entry.get()!r} "
                 f"{entry.number_field.problem})")


def check_mode_switch(app):
    from primeatlas.visualization.tree import tree_tab as tt
    tab = app.tree_tab_widget
    entries = [tab.n_entry] + [getattr(tab, attr) for attr, *_ in
                               tt._COMMON_FIELDS + tt._TREE_FIELDS + tt._TREE_APPEARANCE_FIELDS
                               + tt._ASSEMBLY_FIELDS]
    old_max_nodes = _set_text(tab.max_nodes_entry, str(10 ** 8))
    old_lanes = _set_text(tab.max_lanes_entry, str(10 ** 9))
    tab.set_mode(tt.MODE_TREE)
    for entry in entries:
        entry.number_field.refresh(at_once=True)

    def state():
        return [(e.get(), e.number_field.problem) for e in entries]
    before = state()
    tab.set_mode(tt.MODE_ASSEMBLY)
    app.update()
    tab.set_mode(tt.MODE_TREE)
    app.update()
    after = state()
    red = sum(1 for _t, p in after if p == "range")
    _set_text(tab.max_nodes_entry, old_max_nodes)
    _set_text(tab.max_lanes_entry, old_lanes)
    return check(before == after and red == 2,
                 f"Tree -> Assembly -> Tree keeps every text and the red fields (red {red})")


def check_tip(app):
    field = app.sphere_tab_widget.segments_entry.number_field
    line = field._range_text("range_both", "range_min", "range_max")
    tip = field._tip_text()
    return check(line and line in tip and "8" in line, f"the tip names the range ({line!r})")


def check_argv(app):
    from primeatlas.visualization.tree import tree_tab as tt
    tab = app.tree_tab_widget
    tab.set_mode(tt.MODE_ASSEMBLY)
    argvs = []
    tab._resume_if_paused = lambda *_a, **_k: False
    tab._launch_renderer = lambda argv, *_a, **_k: argvs.append(list(argv))
    passed = True
    for text, want in (("12", ["--assembly-cell-spacing", "12"]),
                       ("auto", ["--assembly-cell-spacing", "auto"]), ("", None)):
        old = _set_text(tab.cell_spacing_entry, text)
        argvs.clear()
        tab._on_open(skip_storage_check=True)
        argv = argvs[0] if argvs else []
        if want is None:
            ok = bool(argvs) and "--assembly-cell-spacing" not in argv
        else:
            i = argv.index(want[0]) if want[0] in argv else -1
            ok = i >= 0 and argv[i:i + 2] == want
        passed &= check(ok, f"cell spacing {text!r} reaches the argv as before ({argv[-8:]})")
        _set_text(tab.cell_spacing_entry, old)
    del tab._resume_if_paused, tab._launch_renderer
    tab.set_mode(tt.MODE_TREE)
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
    portal = tempfile.mkdtemp(prefix="primeatlas_viz_limits_")
    app = None
    passed = False
    try:
        sys.argv = ["prime_atlas_v2.py"]
        from app_sandbox import isolate_app
        isolate_app(portal)
        from primeatlas.app import app_dynamic
        app_dynamic.APP_SETTINGS.set_sphere_viz_params({"rings": SAVED_RINGS})
        from primeatlas.generation import time_simulation_controls
        time_simulation_controls.estimate_free_ram_bytes = lambda **_k: FAKE_FREE_RAM
        app = prime_atlas_v2._build_gui()()
        app.update()
        passed = check_saved(app)
        passed &= check_ranges(app)
        passed &= check_pairs(app)
        passed &= check_refusals(errors, app)
        passed &= check_mode_switch(app)
        passed &= check_tip(app)
        passed &= check_argv(app)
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
