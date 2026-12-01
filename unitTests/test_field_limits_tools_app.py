"""The ranges of the page pagers, the Constellations floor and export fields and the number
searches in the real app (temp storage, launches stubbed):
  0. every pager's nav reads Prev, Next, the page count, then "Page:", the field and Go;
  1. every pager's page field (Prime numbers floor and preview, Storage hits and hit file,
     Records detail and detail file, Benchmark, Goldbach old base, rows and decomposition
     list) takes 1..the page count of the list it shows: the count passes, one more is red;
  2. Go refuses a page past the count with one error and shows no other page;
  3. a new page count re-checks the page field at once, without touching it: a page past
     the new count turns red, a count raised past it clears the red;
  4. with nothing shown the page field has no maximum (10^30 passes) and Go does nothing;
  5. a blank page field and Go do nothing;
  6. the page field's tip names its range, 1..the page count;
  7. a Pager's nav (nav_group and nav_row) takes 1..its page count and re-checks its page
     field when the count changes;
  8. Records and Density floor From/To take 0..QUICK_FLOOR_MAX;
  9. a floor From above To turns both red at once, lowering From clears both; Scan refuses it
     with one error and starts nothing;
 10. Records export pages From/To take 1..the page count of the open pattern (no maximum
     without one); From above To turns both red at once; a new page count re-checks both;
     Export refuses a red one with one error;
 11. one export field filled and the other blank still shows the export range error;
 12. Storage Search and Prime numbers Search take 0..10^36 - 1;
 13. window_planning.QUICK_NUMBER_MAX is that top, the only definition of it.
Windows, real display:
    python unitTests/test_field_limits_tools_app.py
"""
import os
import shutil
import sys
import tempfile

# Refusals of long bounds hold · and −, which a cp1250 console cannot print.
sys.stdout.reconfigure(errors="backslashreplace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "prime_sieve"))
sys.path.insert(0, os.path.join(ROOT, "constellation"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_field_refusal_app import _set_text  # noqa: E402
from test_field_refusal_tools_app import _go_button  # noqa: E402
from test_time_simulation import FAKE_FREE_RAM, check  # noqa: E402

HUGE = 10 ** 30
TOP_NUMBER = 10 ** 36 - 1


def _problem(entry, text):
    _set_text(entry, text)
    entry.number_field.refresh(at_once=True)
    return entry.number_field.problem


def _state(entry):
    entry.number_field.refresh(at_once=True)
    return entry.number_field.problem


def _settle(app):
    """Lets the after_idle re-checks run."""
    app.update_idletasks()
    app.update()


class Pager:
    """One pager: `show(n)` puts a list of n pages on screen (None: nothing shown) the way
    its tab does, setting its page label; `page()` is the page it shows."""

    def __init__(self, name, entry, show, page, go=None, nav=None):
        self.name, self.entry, self.show, self.page = name, entry, show, page
        self.go = go or _go_button(entry).invoke
        self.nav = nav


def _pagers(app):
    """Every page nav of the app is a core.pager.Pager: a page count marked on it is what
    its tab marks after drawing a page."""
    gold = app.research_goldbach_tab_widget
    gold._goldbach_queue_viz = lambda *_a, **_k: None
    gold._goldbach_queue_decompose_page = lambda *_a, **_k: None
    gold._goldbach_show_window_visualization = lambda *_a, **_k: None
    navs = [
        ("Prime numbers floor", app.primes_tab_widget.floors.pager),
        ("Prime numbers preview", app.primes_tab_widget.preview),
        ("Storage hits", app.constellations_hits_tab_widget.rows_pager),
        ("Storage hit file", app.constellations_hits_tab_widget.file_pager),
        ("Records detail", app.constellations_records_tab_widget.detail_pager),
        ("Records detail file", app.constellations_records_tab_widget.detail_file_pager),
        ("Benchmark", app.benchmark_tab_widget.benchmark_floors.pager),
        ("Goldbach old base", gold.viz_chip_pager),
        ("Goldbach rows", gold.viz_row_pager),
        ("Goldbach decomposition list", gold.decompose_pager),
    ]

    def shower(nav):
        return lambda n: nav.clear() if n is None else nav.mark(0, n)
    return [Pager(name, nav.goto_entry, shower(nav), lambda nav=nav: nav.page, nav=nav)
            for name, nav in navs]


def check_pagers(app, errors, T):
    refusal = T("number_field.fix_field", reason="").split("\n")[0]
    passed = True
    for p in _pagers(app):
        first = p.nav.prev_btn.master.pack_slaves()
        prefix = [w for w in p.entry.master.pack_slaves() if w.winfo_class() == "TLabel"]
        passed &= check(first[:2] == [p.nav.prev_btn, p.nav.next_btn]
                        and first[2].winfo_class() == "TLabel"
                        and [w.cget("text") for w in prefix] == [T("common.page_prefix")],
                        f"{p.name}: Prev, Next, the page count, then 'Page:' and the field")
        p.show(10)
        _settle(app)
        got = {"1": _problem(p.entry, "1"), "10": _problem(p.entry, "10"),
               "11": _problem(p.entry, "11"), "0": _problem(p.entry, "0")}
        passed &= check(got == {"1": None, "10": None, "11": "range", "0": "range"},
                        f"{p.name}: page 1..10 of 10 pages ({got})")

        _problem(p.entry, "11")
        before = p.page()
        errors.clear()
        p.go()
        _settle(app)
        passed &= check(len(errors) == 1 and refusal in errors[0] and p.page() == before,
                        f"{p.name}: Go refuses page 11 of 10 ({errors[:1]}, page {p.page()})")

        _problem(p.entry, "7")
        p.show(5)
        _settle(app)
        red = _state(p.entry)
        p.show(10)
        _settle(app)
        passed &= check((red, _state(p.entry)) == ("range", None),
                        f"{p.name}: page 7 turns red at 5 pages and clears at 10 "
                        f"({red}, {_state(p.entry)})")

        field = p.entry.number_field
        line = field._range_text("range_both", "range_min", "range_max")
        passed &= check(line and "10" in line and line in field._tip_text(),
                        f"{p.name}: the tip names 1..10 ({line!r})")

        p.show(None)
        _settle(app)
        huge = _problem(p.entry, str(HUGE))
        errors.clear()
        p.go()
        _settle(app)
        passed &= check(huge is None and not errors,
                        f"{p.name}: nothing shown, 10^30 passes and Go does nothing "
                        f"({huge}, {errors[:1]})")

        _problem(p.entry, "")
        errors.clear()
        p.go()
        _settle(app)
        passed &= check(not errors, f"{p.name}: blank page, Go does nothing ({errors[:1]})")
    errors.clear()
    return passed


def check_nav_helpers(app, T):
    import tkinter as tk
    from tkinter import ttk
    from primeatlas.core import pager, widgets
    passed = True
    for build in ("group", "row"):
        window = tk.Toplevel(app)
        holder = ttk.Frame(window)
        holder.pack(fill="both", expand=True)
        nav = pager.Pager(T)
        if build == "group":
            flow = widgets.FlowRow(holder)
            flow.frame.pack(fill="x")
            nav.nav_group(flow)
        else:
            nav.nav_row(holder).pack(fill="x")
        nav.mark(0, 4)
        window.update()
        entry = nav.goto_entry
        got = [_problem(entry, "4"), _problem(entry, "5")]
        _problem(entry, "3")
        nav.mark(0, 2)
        _settle(app)
        lowered = _state(entry)
        nav.clear()
        _settle(app)
        got += [lowered, _state(entry), _problem(entry, str(HUGE))]
        passed &= check(got == [None, "range", "range", None, None],
                        f"page nav {build}: 1..count, re-checked on a new count, no maximum "
                        f"while nothing is shown ({got})")
        window.destroy()
    return passed


def check_floors(app, errors, T):
    from primeatlas.generation.window_planning import QUICK_FLOOR_MAX
    refusal = T("number_field.fix_field", reason="").split("\n")[0]
    rec = app.constellations_records_tab_widget
    den = app.constellations_density_tab_widget
    started = []
    rec._start_job = lambda *a, **_k: started.append(a)
    passed = True
    for name, tab in (("Records", rec), ("Density", den)):
        tab.k_combo.set("2")
        lo, hi = tab.floor_from_entry, tab.floor_to_entry
        _problem(hi, "")
        got = [_problem(lo, "0"), _problem(lo, str(QUICK_FLOOR_MAX)),
               _problem(lo, str(QUICK_FLOOR_MAX + 1)), _problem(lo, "-1")]
        _problem(lo, "")
        got += [_problem(hi, "0"), _problem(hi, str(QUICK_FLOOR_MAX)),
                _problem(hi, str(QUICK_FLOOR_MAX + 1))]
        passed &= check(got == [None, None, "range", "range", None, None, "range"],
                        f"{name} floors 0..{QUICK_FLOOR_MAX} ({got})")

        _problem(hi, "3")
        _set_text(lo, "5")
        _settle(app)
        both_red = (_state(lo), _state(hi))
        started.clear()
        errors.clear()
        tab._on_scan_clicked()
        _settle(app)
        refused = len(errors) == 1 and refusal in errors[0] and not started and not tab._busy
        _set_text(lo, "2")
        _settle(app)
        cleared = (_state(lo), _state(hi))
        passed &= check(both_red == ("range", "range") and refused and cleared == (None, None),
                        f"{name}: From 5 > To 3 both red, Scan refuses it, From 2 clears "
                        f"({both_red}, {errors[:1]}, {cleared})")
        _problem(lo, "")
        _problem(hi, "")
    errors.clear()
    return passed


def check_export(app, errors, T):
    refusal = T("number_field.fix_field", reason="").split("\n")[0]
    rec = app.constellations_records_tab_widget
    lo, hi = rec.detail_export_from_entry, rec.detail_export_to_entry
    pattern = {"k": 2, "id": 1, "record_digits": None}

    def pages(n):
        rec._detail_context = None if n is None else {"base_exponent": 5, "pattern": pattern}
        rec.detail_pager.load([] if n is None
                              else [(i, i) for i in range(n * rec._page_size)])
        _settle(app)

    passed = True
    pages(None)
    _problem(hi, "")
    got = [_problem(lo, str(HUGE))]
    _problem(lo, "")
    got.append(_problem(hi, str(HUGE)))
    passed &= check(got == [None, None], f"export pages: no pattern, no maximum ({got})")

    pages(4)
    _problem(hi, "")
    got = [_problem(lo, "1"), _problem(lo, "4"), _problem(lo, "5"), _problem(lo, "0")]
    _problem(lo, "")
    got += [_problem(hi, "1"), _problem(hi, "4"), _problem(hi, "5")]
    passed &= check(got == [None, None, "range", "range", None, None, "range"],
                    f"export pages 1..4 of 4 pages ({got})")

    _problem(hi, "2")
    _set_text(lo, "3")
    _settle(app)
    both_red = (_state(lo), _state(hi))
    _set_text(hi, "3")
    _settle(app)
    cleared = (_state(lo), _state(hi))
    passed &= check(both_red == ("range", "range") and cleared == (None, None),
                    f"export From 3 > To 2 both red, To 3 clears ({both_red}, {cleared})")

    pages(2)
    lowered = (_state(lo), _state(hi))
    pages(4)
    passed &= check(lowered == ("range", "range") and (_state(lo), _state(hi)) == (None, None),
                    f"export 3..3 turns red at 2 pages, clears at 4 ({lowered})")

    _problem(lo, "5")
    _problem(hi, "5")
    errors.clear()
    rec._export("csv")
    _settle(app)
    passed &= check(len(errors) == 1 and refusal in errors[0],
                    f"Export refuses page 5 of 4 ({errors[:1]})")

    _problem(lo, "2")
    _problem(hi, "")
    errors.clear()
    rec._export("csv")
    _settle(app)
    passed &= check(errors == [T("const_records.export_range_invalid")],
                    f"Export with only From filled shows the range error ({errors[:1]})")
    _problem(lo, "")
    pages(None)
    errors.clear()
    return passed


def check_searches(app):
    from primeatlas.generation import target_planner_section, window_planning
    from primeatlas.visualization.shared import viz_tab_base
    passed = check(window_planning.QUICK_NUMBER_MAX == TOP_NUMBER
                   and window_planning.QUICK_NUMBER_MAX
                   == 10 ** (window_planning.QUICK_FLOOR_MAX + 1) - 1
                   and not hasattr(target_planner_section, "MAX_NUMBER")
                   and not hasattr(viz_tab_base, "GENERATE_TO_MAX"),
                   "QUICK_NUMBER_MAX = 10^36 - 1 has one home")
    for name, entry in (("Storage Search", app.constellations_hits_tab_widget.hits_search_entry),
                        ("Prime numbers Search", app.primes_tab_widget.search_entry)):
        got = [_problem(entry, "0"), _problem(entry, str(TOP_NUMBER)),
               _problem(entry, str(TOP_NUMBER + 1)), _problem(entry, "-1")]
        _problem(entry, "")
        passed &= check(got == [None, None, "range", "range"],
                        f"{name} 0..10^36 - 1 ({got})")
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
    portal = tempfile.mkdtemp(prefix="primeatlas_field_limits_tools_")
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
        T = app.generation_tab_widget.T
        gold = app.research_goldbach_tab_widget
        gold._goldbach_ensure_viz_window()
        gold._goldbach_ensure_decompose_window()
        app.update()
        passed = check_pagers(app, errors, T)
        passed &= check_nav_helpers(app, T)
        passed &= check_floors(app, errors, T)
        passed &= check_export(app, errors, T)
        passed &= check_searches(app)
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
