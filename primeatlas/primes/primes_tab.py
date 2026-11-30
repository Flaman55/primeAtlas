"""
primes_tab.py -- PrimesTab, the tkinter widgets for the "Prime numbers" tab: a
lazily-paginated floor tree (one node per 10p{N} folder, expanding to a page of that
floor's PRIME_WINDOW_*.bin files) plus a file-preview pane (paginated decoded prime
list) and a search box that jumps straight to a specific number.

Floor/window listing and the totals-cache logic live in primeatlas/core/storage.py (imported
from here, no circularity since that module has no tkinter dependency), but the SEARCH
machinery is a genuinely shared, app-level subsystem -- ONE PersistentWorker + ONE
status/progress bar used by BOTH this tab's search box and the Constellations tab's own
(still living directly in primeatlas/app/), and the "generate the missing window,
then retry" dialog it can trigger reaches into the Generation tab's own launch methods
and its run-finished callback. None of that belongs to "the Prime numbers tab"
specifically, so it stays in primeatlas/app/ and is handed to this class as plain
callables at construction time -- see __init__'s own docstring for exactly which ones
and why, same reasoning primeatlas/benchmark/benchmark_tab.py's own docstring gives for its
update_nav_controls parameter.

The per-floor "total prime count" background worker (a SECOND PersistentWorker, reading
every source window's header for a floor -- can take ~78s on a heavily-populated one)
also stays in primeatlas/app/, for the same "shares the search worker's status/
progress bar" reason. This tab owns only the DISPLAY side of that worker's results (the
tree rows, the floor nav's page-total label) via populate_floors()/update_floor_row(),
called by PrimesTreeCoordinator._on_scan_done (primeatlas/primes/primes_tree_coordinator.py)
and TotalsSearchCoordinator._on_floor_total_ready instead of those handlers reaching
into this tab's tree/state attributes directly.

This module imports tkinter; the pure logic it shows lives in its own modules (the
package's "pure logic elsewhere" convention).
"""
import os

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, messagebox

import dp_verify
import prime_sieve_v1
import storage_kinds

from ..core import number_format
from ..core import number_field
from ..core.number_text import plain_number
from ..core import background
from ..core.base_tab import BaseTab
from ..core.storage import (
    digit_count_floor, disk_footprint, format_big_int, format_bytes, format_duration,
    list_floors, list_source_filenames, read_source_file_headers,
)
from ..core import responsive
from ..core.widgets import (FitLabel, FlowRow, HeightGrip, RevealFrame, StripedTreeview,
                            add_page_nav_group,
                            add_page_nav_row, clamp_pane_min_width, flow_group,
                            sash_gap)
from ..core.wrap_label import WrapLabel
from ..generation.window_planning import QUICK_NUMBER_MAX

_BASE_DISPLAY_COLUMNS = ("count", "cumulative", "files", "size", "timer")
_CELL_PAD = 16  # px around a cell's text (ttk Treeview cell padding + a margin)


def _cumulative_floor_totals(floors, floor_total_known):
    """Running INCLUSIVE total of primes found through each floor -- this floor's own
    count PLUS every floor below it -- computed purely for DISPLAY next to the
    existing per-floor "Primes" (own-count-only) column, so a floor's row shows both
    "how many primes are ON this floor" and "how many primes have been found in total
    through this floor".

    This is INCLUSIVE rather than matching pi(10**base_exponent) exactly: every floor's
    own stored primes live in the open-left range (10**base_exponent,
    10**(base_exponent+1)] (see migrate_shard_source_primes.py's "offset = base_prime -
    10**base_exponent" convention), so an EXCLUSIVE running total would put a floor's
    own count OFF BY ONE from its own cumulative row, reading as confusing next to the
    "Primes" column right beside it. This INCLUSIVE version instead answers "if I
    generated everything up through this floor, how many primes would I have", which
    lines up with the SAME "10pN" label the "Primes" own-count column already uses.

    Returns {base_exponent: cumulative_int_or_None}. A floor's value is None once
    EITHER its own total isn't known yet (from floor_total_known, see
    storage.load_totals_cache()) OR a LOWER exponent has no floor folder in `floors`
    at all (e.g. floors 0 and 3 exist but 1/2 were never generated) -- an accurate
    running total can't be shown past either kind of gap, and every floor at or above
    it stays None too, even if some of them individually happen to be known.
    Iterates the full contiguous range 0..max(floors) (not just the base_exponents
    actually present) specifically to detect that second kind of gap; only entries
    for base_exponents actually in `floors` are returned."""
    floors_set = set(floors)
    if not floors_set:
        return {}
    result = {}
    running = 0
    for base_exponent in range(0, max(floors_set) + 1):
        if base_exponent not in floors_set:
            running = None
            continue
        if running is not None:
            known = floor_total_known.get(base_exponent)
            if known is None:
                running = None
            else:
                running += known[0]
        result[base_exponent] = running
    return result


class PrimesTab(BaseTab):
    def __init__(self, parent, get_portal_folder, status_var, translator,
                 update_nav_controls, render_page, page_size, floor_page_size,
                 reload_primes_tree, start_search_job, is_search_busy,
                 offer_generate_missing_prime_window, submit_totals_job,
                 verify_all_totals):
        """
        get_portal_folder/status_var/translator/update_nav_controls: same dependency-
        injection pattern as BenchmarkTab's own constructor (see that class's
        docstring) -- avoids importing primeatlas/app/ directly, which would be
        circular (that file imports PrimesTab from this module).

        reload_primes_tree: PortalBrowserApp's own reload_primes_tree() -- the
        Refresh button's actual handler. Stays at the app level (unlike every OTHER
        tab's own Refresh button) because it dispatches a BACKGROUND disk scan shared
        with the startup loading screen's own bookkeeping (_loading_startup_pending,
        see that method's own docstring) -- this tab only receives the finished
        result, via populate_floors(), once that scan completes.

        render_page: PortalBrowserApp's own _render_page() helper, shared with the
        Constellations tab's own preview pane -- injected rather than duplicated, same
        reasoning as update_nav_controls.

        page_size/floor_page_size: primeatlas/app/app_const.py's PAGE_SIZE/FLOOR_PAGE_SIZE
        constants, passed as plain values instead of imported -- PAGE_SIZE in
        particular is shared with the Constellations tab's own preview pane, so it
        stays an app_const.py constant rather than moving here just for this
        one tab.

        start_search_job(kind, base_exponent, number)/is_search_busy(): the shared
        search PersistentWorker's dispatch function and busy-flag getter (see
        PortalBrowserApp's own _start_search_job()/_search_busy) -- shared with the
        Constellations tab's search box (both tabs' Search buttons disable together
        while EITHER kind of search is in flight, and both share one status/progress
        bar), so the worker itself stays in primeatlas/app/ rather than being
        duplicated or awkwardly split between two tab modules.

        offer_generate_missing_prime_window(base_exponent, number): PortalBrowserApp's
        own _offer_generate_missing_prime_window(), pre-bound to kind="prime" by the
        caller -- stays at the app level because it can launch a generation run via the
        Generation tab's own methods (_apply_primesieve_params_and_run/
        _apply_orchestrator_direct_params_and_run) and queues a post-generation retry
        consumed by THAT tab's own run-finished handler (_on_loop_finished) -- none of
        which this tab has any business owning.

        submit_totals_job(base_exponent): PortalBrowserApp's per-floor totals
        PersistentWorker's submit() method -- expanding a floor re-checks its total
        (cheap no-op if nothing changed, see update_floor_totals_cache()'s own
        docstring), the same worker the "Verify totals" button's "compute all" batch
        (verify_all_totals below) also uses.

        verify_all_totals(): TotalsSearchCoordinator.compute_all_floor_totals(), bound
        to the "Verify totals" button (see this class's own _build_widgets() comment
        and storage.py's own module docstring for the
        "persisted totals, updated incrementally instead of by a full rescan" feature
        this button is the manual safety-net verify for). Refresh does not trigger it
        (Refresh shows the persisted totals), so this is the one place a real per-file
        rescan can be asked for, for the rare case the persisted totals drift (a crash
        mid-write, or files touched outside the app).
        """
        super().__init__(parent, translator)
        self._get_portal_folder = get_portal_folder
        self.status = status_var
        self._update_nav_controls = update_nav_controls
        self._render_page = render_page
        self._page_size = page_size
        self._floor_page_size = floor_page_size
        self._reload_primes_tree = reload_primes_tree
        self._start_search_job = start_search_job
        self._is_search_busy = is_search_busy
        self._offer_generate_missing_prime_window = offer_generate_missing_prime_window
        self._submit_totals_job = submit_totals_job
        self._verify_all_totals = verify_all_totals

        self._floor_p_known = {}       # base_exponent -> P store (total, file_count,
                                         # total_bytes)
        self._floor_total_known = {}   # base_exponent -> (total, file_count,
                                         # total_bytes), seeded by populate_floors(),
                                         # kept current by update_floor_row()
        self._floor_gen_seconds = {}   # base_exponent -> total real generation
                                         # seconds, seeded by populate_floors() (see
                                         # that method's own docstring)

        self._build_widgets()

    def _build_widgets(self):
        T = self.T

        # The buttons and the search group wrap whole onto the next line in a narrow window.
        top = FlowRow(self)
        top.frame.pack(fill="x", padx=6, pady=4)
        top.add(ttk.Button(top.frame, text=T("common.refresh"), command=self._reload_primes_tree))
        top.add(ttk.Button(top.frame, text=T("primes.btn_verify_totals"),
                           command=self._verify_all_totals), padx_left=6)
        self.verify_dp_button = ttk.Button(top.frame, text=T("primes.btn_verify_dp"),
                                           command=self._verify_p_against_d)
        top.add(self.verify_dp_button, padx_left=6)

        search = flow_group(top, 6)
        ttk.Label(search, text=T("common.search_label")).pack(side="left")
        self.search_entry = ttk.Entry(search, width=26)
        number_field.attach(self.search_entry, self.T, "field_tip.primes_search", minimum=0,
                            maximum=QUICK_NUMBER_MAX)
        self.search_entry.pack(side="left", padx=(4, 4))
        self.search_entry.bind("<Return>", lambda _e: self._search_prime())
        self.search_button = ttk.Button(
            search, text=T("common.search_button"), command=self._search_prime)
        self.search_button.pack(side="left")

        # "Verify totals" (verify_all_totals, added above): Refresh shows the grand
        # total straight from the persisted totals cache (see storage.py's module
        # docstring), so THIS button is the only way to trigger a real per-file rescan --
        # a manual safety net for the rare case those persisted totals drift (a crash
        # mid-write, or files touched outside the app).
        # Its height is the panes' (the grip under it sets the tree and the preview list),
        # never stretched to the page.
        paned = ttk.Panedwindow(self, orient="horizontal")
        paned.pack(fill="x", padx=6, pady=4)

        # Weight 0: window resizes go entirely to the detail pane, so the tree pane keeps
        # the width _tree_pane_width() gives it.
        tree_frame = ttk.Frame(paned)
        paned.add(tree_frame, weight=0)

        # Floor pagination -- ABOVE the tree. A floor can hold
        # thousands of source windows -- listing+rendering them all on one expand would
        # freeze the GUI, so expanding a floor only lists filenames
        # (cheap) and loads ONE page's worth of headers; these controls act on whichever
        # floor was most recently opened/clicked (self._active_floor_node) -- multiple
        # floors can stay expanded at once, each remembering its own page independently.
        # A FlowRow of the app-wide page-nav groups, laid out for the tree pane's width
        # (_floor_nav_width()), so the Page:/entry/Go group wraps under Prev/Next/count.
        self._detail_min_width = 0
        self.floor_nav = FlowRow(tree_frame, width=self._floor_nav_width)
        self.floor_nav.frame.pack(fill="x", pady=(0, 4))
        self.floor_page_label = tk.StringVar(value="")
        self.floor_prev_btn, self.floor_next_btn, self.floor_goto_entry = add_page_nav_group(
            self.floor_nav, T, self.floor_page_label, self._prev_floor_page,
            self._next_floor_page, on_goto=self._goto_floor_page,
            page_count=self._floor_page_count)

        # Page subtotal (instant -- sums the headers this page already had to read to
        # display the file list, no extra I/O) alongside the floor's OVERALL total,
        # which is NOT instant for a heavily-populated floor and gets filled in
        # asynchronously once the background totals worker finishes (see
        # update_floor_row()) -- shows "computing..." until then.
        self.floor_subtotal_label = tk.StringVar(value="")
        self.floor_nav.add(FitLabel(self.floor_nav.frame, textvariable=self.floor_subtotal_label,
                                    anchor="w"), padx_left=14)
        self.floor_subtotal_label.trace_add("write", lambda *_a: self.floor_nav.relayout())

        # 4 value columns: count/files/generated/timer. "files" is always a file count,
        # "generated" always a per-file UTC timestamp (blank on floor rows -- no single
        # date is meaningful for a whole floor), "timer" the total REAL generation time
        # for that floor (write_files=True runs only, see
        # aggregate_write_seconds_by_floor()).
        # "cumulative" (see _cumulative_floor_totals's own docstring) is READ-ONLY/
        # derived -- the running total of primes found through this floor (this floor's
        # own "count" PLUS every lower floor's), computed purely for display. It sits
        # right after "count" (the floor's own total on its own) so the two numbers --
        # "how many primes are ON this floor" vs "how many primes in total have been
        # found through this floor" -- read side by side.
        self.tree = StripedTreeview(
            tree_frame, columns=("count", "cumulative", "files", "size", "generated", "timer",
                                 "kind", "p_count"),
            show="tree headings")
        self.tree.heading("#0", text=T("primes.col_floor"))
        self.tree.heading("count", text=T("primes.col_count"))
        self.tree.heading("cumulative", text=T("primes.col_cumulative"))
        self.tree.heading("files", text=T("primes.col_files"))
        self.tree.heading("size", text=T("primes.col_size"))
        self.tree.heading("generated", text=T("primes.col_generated"))
        self.tree.heading("timer", text=T("primes.col_timer"))
        # "kind": D (proven) or P (probable prime) store of a file row, shown with the file
        # rows; "p_count": a floor's P total, shown while some floor has P primes. The
        # floor's own "count" and the running total are D only (storage_kinds.py).
        self.tree.heading("kind", text=T("primes.col_kind"))
        self.tree.heading("p_count", text=T("primes.col_p_count"))
        # Widths are set from the content by _fit_tree_columns(); no column stretches,
        # so the tree pane's width is exactly what its content needs. "generated" is
        # displayed last, and only while an open floor lists file rows (floor rows
        # carry no date).
        self.tree.column("#0", width=120, stretch=False)
        for column, anchor in (("count", "e"), ("cumulative", "e"), ("files", "e"),
                               ("size", "e"), ("generated", "w"), ("timer", "e"),
                               ("kind", "center"), ("p_count", "e")):
            self.tree.column(column, width=60, minwidth=20, anchor=anchor, stretch=False)
        self.tree.configure(displaycolumns=_BASE_DISPLAY_COLUMNS)
        self._tree_vsb = vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        # Its room is always reserved (packed for good), so needing it never changes the
        # tree's height; enabled only while the window is too narrow for the content (the
        # detail pane keeps its minimum width, see clamp_pane_min_width() below).
        self._tree_hsb = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        self._tree_hsb.state(["disabled"])
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=self._on_tree_xscroll)
        self._tree_hsb.pack(side="bottom", fill="x")
        vsb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)

        # The sash is pinned to _tree_pane_room(), set by the layout coordinator whenever
        # the window's or the content's width changes; <ButtonRelease-1> on the
        # panedwindow itself only fires on the sash.
        self._tree_paned = paned
        paned.bind("<ButtonRelease-1>", self._on_sash_released, add="+")
        self._tree_pane_layout = responsive.coordinator(paned).add(
            paned, self._layout_tree_pane, key=self._tree_pane_width)

        self.tree.bind("<<TreeviewOpen>>", self._on_tree_open)
        self.tree.bind("<<TreeviewClose>>", self._on_tree_close)
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)

        self._floor_state = {}         # tree item id -> {base_exponent, filenames,
                                         # page, total_pages}, or None if checked and
                                         # found empty. Populated lazily on
                                         # <<TreeviewOpen>>, dropped entirely (freeing
                                         # the filename list + tree rows) on
                                         # <<TreeviewClose>> -- see _on_tree_close.
        self._active_floor_node = None  # which floor's page the floor nav buttons
                                         # above currently operate on
        self._floor_node_by_exp = {}   # base_exponent -> tree item id, so a totals
                                         # result arriving from the background worker
                                         # (keyed by base_exponent, not tree item id --
                                         # see update_floor_row()) knows which row to
                                         # update, even after a Refresh rebuilt the tree

        detail_frame = ttk.Frame(paned)
        paned.add(detail_frame, weight=2)

        self.detail_text = tk.StringVar(value=T("primes.detail_hint"))
        WrapLabel(detail_frame, textvariable=self.detail_text, anchor="nw").pack(
            fill="x", padx=6, pady=6)

        # No "Load preview" button -- selecting a file node in the tree on the left
        # loads its preview immediately (see _on_tree_select()). add_page_nav_row()
        # (Prev/Next/label on the left, "Page:"/entry/Go flush against the right
        # edge -- see its own docstring) gives a consistent, professional-looking
        # right-aligned jump group instead of one trailing wherever the left cluster's
        # own width happens to end.
        # Page nav + preview list stay hidden until a file is selected (see
        # _on_tree_select()); before that only the hint above is shown.
        self._preview_area = RevealFrame(detail_frame, fill="both", expand=True)
        self.preview_page_label = tk.StringVar(value="")
        preview_nav_row, self.prev_page_btn, self.next_page_btn, self.preview_goto_entry = (
            add_page_nav_row(
                self._preview_area, T, self.preview_page_label,
                self._prev_preview_page, self._next_preview_page, self._goto_preview_page,
                page_count=self._preview_page_count))
        preview_nav_row.pack(anchor="w", padx=6, fill="x")

        # The detail pane is never narrower than the row's wider group (the jump group
        # goes under the buttons below the full row's width), so nothing in it is cut;
        # see clamp_pane_min_width()'s own docstring for why a ttk::panedwindow needs
        # this done by hand.
        self.update_idletasks()
        self._detail_min_width = preview_nav_row.min_width() + 12
        clamp_pane_min_width(paned, detail_frame, self._detail_min_width)

        preview_frame = ttk.Frame(self._preview_area)
        preview_frame.pack(fill="both", expand=True, padx=6, pady=6)
        self.preview_list = tk.Listbox(preview_frame, font=("Consolas", 9))
        preview_vsb = ttk.Scrollbar(preview_frame, orient="vertical", command=self.preview_list.yview)
        self.preview_list.configure(yscrollcommand=preview_vsb.set)
        self.preview_list.pack(side="left", fill="both", expand=True)
        preview_vsb.pack(side="right", fill="y")
        self.storage_grip = HeightGrip(self, [self.tree, self.preview_list],
                                       place="primes.storage", after=paned, padx=6)

        # Each row here IS a single prime (unlike the Constellations tab's rows, which
        # show a whole reconstructed tuple) -- Ctrl+C and right-click "Copy" both
        # copy the selected row's actual value to the clipboard. A plain tk.Listbox
        # has no built-in copy behaviour at all, so without this there was no way to
        # get a value out of the list except retyping it by hand.
        self.preview_list.bind("<Control-c>", lambda _e: self._copy_selected_preview_value())
        self.preview_list.bind("<Button-3>", self._show_preview_context_menu)
        self._preview_context_menu = tk.Menu(self, tearoff=0)
        self._preview_context_menu.add_command(label=T("common.copy"), command=self._copy_selected_preview_value)

        self._selected_path = None
        self._preview_primes = None    # full decoded list for the selected file, cached
                                        # after "Load preview" so page navigation doesn't
                                        # re-decode the file from scratch each click
        self._preview_page = 0
        self._preview_total_pages = 1
        self._path_by_item = {}

    # --- Called by PortalBrowserApp's own reload_primes_tree()/totals-worker machinery,
    # which stays at the app level (see this class's own docstring) -----------------------

    def populate_floors(self, floors, floor_total_known, floor_gen_seconds, floor_p_known=None):
        """Rebuilds the floor tree from scratch -- called by
        PrimesTreeCoordinator._on_scan_done (primeatlas/primes/primes_tree_coordinator.py)
        once reload_primes_tree()'s background disk scan (PrimesTreeCoordinator._scan)
        returns. floor_total_known/floor_gen_seconds are fresh dicts straight from
        that scan (see _scan()'s own docstring) -- stored here (replacing whatever this
        tab held before), not merged, since the scan itself already re-read both
        sources of truth (the on-disk totals cache and benchmark_log.csv) from
        scratch."""
        T = self.T
        self._floor_total_known = floor_total_known
        self._floor_p_known = dict(floor_p_known or {})
        self._floor_gen_seconds = floor_gen_seconds
        self.tree.delete(*self.tree.get_children())
        self._floor_state = {}
        self._active_floor_node = None
        self._path_by_item = {}
        self._floor_node_by_exp = {}
        self._refresh_floor_nav_controls()
        # Running (inclusive) total for every floor, computed once up front from
        # whatever's already known (see _cumulative_floor_totals's own docstring) --
        # floors whose total arrives later via update_floor_row() get their (and every
        # HIGHER floor's) cumulative value recomputed there too.
        cumulative = _cumulative_floor_totals(floors, self._floor_total_known)
        for base_exponent in floors:
            # If a previous scan (this session or a past one, via the on-disk cache)
            # already knows this floor's total, show it immediately -- otherwise leave
            # the count column blank until the background worker fills it in (see
            # update_floor_row()). Either way the row is shown right away; only the
            # count itself may lag, and even then only until the (re-)scan reaches it.
            known = self._floor_total_known.get(base_exponent)
            gen_seconds = self._floor_gen_seconds.get(base_exponent)
            timer_str = format_duration(gen_seconds) if gen_seconds is not None else ""
            cum = cumulative.get(base_exponent)
            cum_str = number_format.whole(cum) if cum is not None else ""
            p_known = self._floor_p_known.get(base_exponent)
            files, size = disk_footprint(known, p_known)
            values = ((number_format.whole(known[0]) if known else "", cum_str,
                       number_format.whole(files) if known or p_known else "",
                       format_bytes(size) if known or p_known else "", "", timer_str))
            values += (("", number_format.whole(p_known[0])) if p_known and p_known[0] else ("", ""))
            node = self.tree.insert("", "end", text=f"10p{base_exponent}",
                                     values=values, open=False, tags=("floor",))
            self.tree.insert(node, "end", text=T("common.loading"))
            self._floor_node_by_exp[base_exponent] = node
        self._fit_tree_columns()

    def get_floor_node_keys(self):
        """Every floor currently listed in the tree -- used by PortalBrowserApp's own
        _compute_all_floor_totals() to know which base_exponents to submit to the
        totals worker for a "recompute everything" batch."""
        return list(self._floor_node_by_exp.keys())

    def get_gen_seconds(self, base_exponent):
        """Read access to this tab's own _floor_gen_seconds, for PortalBrowserApp's
        own _on_floor_total_ready() grand-total duration sum (see that method's own
        docstring) -- this tab is the sole owner of that dict (populated once per
        reload_primes_tree() scan, see populate_floors()), so the app reads it here
        rather than keeping a second copy."""
        return self._floor_gen_seconds.get(base_exponent)

    def update_floor_row(self, base_exponent, total, file_count, total_bytes, p_totals=None):
        """Called by PortalBrowserApp's own _on_floor_total_ready() once the app-level
        totals worker finishes (re-)computing one floor's total -- updates this tab's
        own copy of _floor_total_known plus the corresponding tree row, and refreshes
        the floor-nav page-total label if that floor happens to be the currently active
        one.

        A single floor's total changing shifts the running total for that floor AND
        every HIGHER one (see _cumulative_floor_totals's own docstring), so the cumulative
        column is recomputed for every known floor here, not just this row -- cheap
        (a handful of floors at most) compared to the disk work that got us here."""
        self._floor_total_known[base_exponent] = (total, file_count, total_bytes)
        if p_totals is not None:
            self._floor_p_known[base_exponent] = p_totals
        node = self._floor_node_by_exp.get(base_exponent)
        gen_seconds = self._floor_gen_seconds.get(base_exponent)
        timer_str = format_duration(gen_seconds) if gen_seconds is not None else ""
        if node is not None and self.tree.exists(node):
            p_known = self._floor_p_known.get(base_exponent)
            files, size = disk_footprint((total, file_count, total_bytes), p_known)
            self.tree.item(node, values=(
                number_format.whole(total), "", number_format.whole(files), format_bytes(size), "", timer_str,
                "", number_format.whole(p_known[0]) if p_known and p_known[0] else ""))
        cumulative = _cumulative_floor_totals(
            self._floor_node_by_exp.keys(), self._floor_total_known)
        for exp, other_node in self._floor_node_by_exp.items():
            if not self.tree.exists(other_node):
                continue
            cum = cumulative.get(exp)
            self.tree.set(other_node, "cumulative", number_format.whole(cum) if cum is not None else "")
        self._fit_tree_columns()
        if self._active_floor_node == node:
            self._refresh_floor_nav_controls()

    def on_prime_search_result(self, base_exponent, number, result):
        """Called by PortalBrowserApp's _on_search_worker_result() once a "prime"
        search job (dispatched via the injected start_search_job) comes back --
        updates the UI with the result."""
        T = self.T
        if result is None:
            outcome = self._offer_generate_missing_prime_window(base_exponent, number)
            if outcome == "launched":
                return
            if outcome == "composite":
                messagebox.showinfo(
                    T("common.dialog_search_title"),
                    T("primes.confirmed_composite", number=number, base_exponent=base_exponent))
                return
            messagebox.showinfo(
                T("common.dialog_search_title"),
                T("primes.not_found", number=number, base_exponent=base_exponent))
            return
        self._select_primes_file_in_tree(base_exponent, result["name"])
        self._preview_primes = result["primes"]
        self._jump_preview_to_index(result["index"])
        total = len(result["primes"])
        self.status.set(
            T("common.found_in_file", number=number, name=result['name'],
              base_exponent=base_exponent, position=number_format.whole(result['index'] + 1),
              total=number_format.whole(total)))

    # --- Floor tree ------------------------------------------------------------------------

    def _on_tree_open(self, _event):
        node = self.tree.focus()
        self._populate_floor_node(node)
        self._set_active_floor_node(node)
        base_exponent = int(self.tree.item(node, "text")[3:])  # "10p{N}"
        self._submit_totals_job(base_exponent)  # always re-check -- cheap no-op if
                                                 # nothing changed since last time
                                                 # (see update_floor_totals_cache)

    def _on_tree_close(self, _event):
        """Collapsing a floor drops its whole page/filename-list state and clears its
        rows back to a single "(loading...)" placeholder -- re-expanding later re-lists
        from disk instead of holding onto a floor's data indefinitely just because it
        was opened once. Other, still-open floors are untouched."""
        node = self.tree.focus()
        if node not in self._floor_state:
            return
        del self._floor_state[node]
        self._clear_floor_children(node)
        self.tree.insert(node, "end", text=self.T("common.loading"))
        self._fit_tree_columns()
        if self._active_floor_node == node:
            self._active_floor_node = None
            self._refresh_floor_nav_controls()

    def _clear_floor_children(self, node):
        """Removes every current child row of `node` from the tree AND from
        self._path_by_item -- without this second part, repeated page turns/collapses
        would leak orphaned item-id -> (path, header) entries for rows that no longer
        exist in the tree."""
        for child in self.tree.get_children(node):
            self._path_by_item.pop(child, None)
        self.tree.delete(*self.tree.get_children(node))

    def _fit_tree_columns(self):
        """Shows "p_count" after "count" while some floor has P primes and "kind" plus
        "generated" (last) only while an open floor lists file rows, sizes every displayed
        column to its widest heading/cell text, then refits the tree pane."""
        show_files = any(self._floor_state.values())
        show_p = any(known and known[0] for known in self._floor_p_known.values())
        displayed = (_BASE_DISPLAY_COLUMNS[:1] + (("p_count",) if show_p else ())
                     + _BASE_DISPLAY_COLUMNS[1:] + (("kind", "generated") if show_files else ()))
        self.tree.configure(displaycolumns=displayed)

        style = ttk.Style(self.tree)
        try:
            body = tkfont.nametofont(style.lookup("Treeview", "font") or "TkDefaultFont")
        except tk.TclError:
            body = tkfont.nametofont("TkDefaultFont")
        heading = tkfont.nametofont("TkHeadingFont")
        indent = round(self.tree.winfo_fpixels(str(style.lookup("Treeview", "indent") or 20)))

        widths = {c: heading.measure(self.tree.heading(c, "text")) for c in displayed}
        tree_width = heading.measure(self.tree.heading("#0", "text"))
        stack = [(item, 1) for item in self.tree.get_children("")]
        while stack:
            item, depth = stack.pop()
            tree_width = max(tree_width,
                             indent * depth + body.measure(self.tree.item(item, "text")))
            for column in displayed:
                widths[column] = max(widths[column], body.measure(self.tree.set(item, column)))
            stack.extend((child, depth + 1) for child in self.tree.get_children(item))

        self.tree.column("#0", width=tree_width + _CELL_PAD)
        for column, width in widths.items():
            self.tree.column(column, width=width + _CELL_PAD)
        self._fit_tree_pane()

    def _tree_content_width(self):
        columns = ("#0",) + tuple(self.tree.cget("displaycolumns"))
        return (sum(int(self.tree.column(c, "width")) for c in columns)
                + self._tree_vsb.winfo_reqwidth() + 4)

    def _tree_pane_width(self):
        """The tree pane's width: the wider of the tree's content and the widest floor-nav
        group, so neither is cut; never the nav's wrapped height."""
        groups = [item for item, _gap in self.floor_nav._items[:2]]
        return max([self._tree_content_width()] + [g.winfo_reqwidth() for g in groups])

    def _tree_pane_room(self):
        """The tree pane's width on screen: _tree_pane_width(), or less while the window is
        too narrow for it, so the detail pane keeps its minimum width and both stay in view
        (the tree then scrolls sideways)."""
        width = self._tree_pane_width()
        room = (self._tree_paned.winfo_width() - self._detail_min_width
                - sash_gap(self._tree_paned))
        return min(width, room) if self._tree_paned.winfo_width() > 1 and room > 0 else width

    def _floor_nav_width(self):
        """The width the floor nav wraps to: the tree pane's on screen."""
        return self._tree_pane_room()

    def _fit_tree_pane(self):
        """Asks the layout coordinator to set the tree pane again (after the columns
        changed)."""
        self._tree_pane_layout.request()

    def _layout_tree_pane(self, _width):
        """Coordinator layout of the panedwindow: the sash to _tree_pane_room(), then the
        floor nav (deeper, the next round) for that width."""
        self._tree_paned.after_idle(self._set_tree_sash)
        self.floor_nav.relayout()

    def _on_sash_released(self, _event):
        """A sash drag in either direction snaps back to the pane width. Deferred to an
        idle turn: a sashpos() issued mid-geometry-pass is reported but not applied on
        screen (see clamp_pane_min_width())."""
        self._tree_paned.after_idle(self._set_tree_sash)

    def _set_tree_sash(self):
        try:
            if self._tree_paned.winfo_ismapped():
                self._tree_paned.sashpos(0, self._tree_pane_room())
        except tk.TclError:
            pass

    def _on_tree_xscroll(self, first, last):
        """xscrollcommand: updates the horizontal scrollbar and enables it only while part
        of the content is cut off."""
        self._tree_hsb.set(first, last)
        needed = float(first) > 0.0 or float(last) < 1.0
        self._tree_hsb.state(["!disabled"] if needed else ["disabled"])

    def _populate_floor_node(self, node):
        if node in self._floor_state:
            return  # already listed in this session -- nothing to redo
        T = self.T
        children = self.tree.get_children(node)
        if len(children) == 1 and self.tree.item(children[0], "text") == T("common.loading"):
            self.tree.delete(children[0])

        base_exponent = int(self.tree.item(node, "text")[3:])  # "10p{N}"
        filenames = list_source_filenames(self._get_portal_folder(), base_exponent,  # cheap:
                                          kinds=storage_kinds.KINDS)
                                                                                       # no
                                                                                       # header
                                                                                       # I/O
        if not filenames:
            self.tree.insert(node, "end", text=T("primes.no_source_files"))
            self._floor_state[node] = None
            self._fit_tree_columns()
            return

        total_pages = max(1, (len(filenames) + self._floor_page_size - 1) // self._floor_page_size)
        self._floor_state[node] = {
            "base_exponent": base_exponent,
            "filenames": filenames,
            "page": 0,
            "total_pages": total_pages,
        }
        self._show_floor_page(node, 0)

    def _show_floor_page(self, node, page):
        """Renders page `page` (0-indexed) of a floor's file list: reads headers for
        ONLY that page's files (bounded I/O, unlike the old read-every-header-on-expand
        approach) and rebuilds the node's tree rows from scratch."""
        state = self._floor_state.get(node)
        if not state:
            return
        total_pages = state["total_pages"]
        page = max(0, min(page, total_pages - 1))
        state["page"] = page
        start = page * self._floor_page_size
        end = min(start + self._floor_page_size, len(state["filenames"]))
        page_entries = read_source_file_headers(state["filenames"][start:end])

        self._clear_floor_children(node)
        page_total = 0
        proven_tags = storage_kinds.read_proven_tags(
            self._get_portal_folder(), int(self.tree.item(node, "text")[3:]))
        for name, path, header in page_entries:
            try:
                size_str = format_bytes(os.path.getsize(path))
            except OSError:
                size_str = "?"
            if header is None:
                count_str, gen_str = "?", self.T("primes.unreadable_header")
            else:
                count_str = number_format.whole(header['count'])
                gen_str = header["generated_at_iso"]
                page_total += header["count"]
            # ("count", "cumulative", "files", "size", "generated", "timer") -- a single
            # file row has no cumulative/files/timer value of its own (those are
            # floor-summary-only columns), so those three stay blank.
            child = self.tree.insert(node, "end", text=name,
                                      values=(count_str, "", "", size_str, gen_str, "",
                                              storage_kinds.display_kind(name, proven_tags), ""),
                                      tags=("file",))
            self._path_by_item[child] = (path, header)
        state["page_total"] = page_total
        self._fit_tree_columns()

        if self._active_floor_node == node:
            self._refresh_floor_nav_controls()

    def _verify_p_against_d(self):
        """"Verify P against D" for the active floor (the floor clicked or opened last):
        dp_verify.verify_floor() in the background -- every P window with a D window of
        the same offset is compared, proven ones removed and their D windows shown as
        D/P, mismatches kept and listed in DP_MISMATCH.txt -- then the outcome in a dialog and a tree refresh."""
        node = self._active_floor_node
        if node is None or not self.tree.exists(node):
            messagebox.showinfo(self.T("primes.verify_dp_title"), self.T("primes.verify_dp_pick_floor"))
            return
        base_exponent = int(self.tree.item(node, "text")[3:])
        portal_folder = self._get_portal_folder()
        self.verify_dp_button.configure(state="disabled")
        self.status.set(self.T("primes.verify_dp_running", base_exponent=base_exponent))

        def _done(summary, error):
            self.verify_dp_button.configure(state="normal")
            if error is not None:
                messagebox.showerror(self.T("primes.verify_dp_title"), str(error))
                return
            message = self.T("primes.verify_dp_result", base_exponent=base_exponent,
                             equal=summary.get("equal", 0), mismatch=summary.get("mismatch", 0),
                             no_d=summary.get("no_d", 0), file=dp_verify.MISMATCH_FILENAME)
            self.status.set(message.splitlines()[0])
            if summary.get("mismatch"):
                messagebox.showerror(self.T("primes.verify_dp_title"), message)
            else:
                messagebox.showinfo(self.T("primes.verify_dp_title"), message)
            self._reload_primes_tree()

        background.run_in_background(
            self, lambda _report: dp_verify.verify_floor(portal_folder, base_exponent),
            on_done=_done)

    def _set_active_floor_node(self, node):
        self._active_floor_node = node
        self._refresh_floor_nav_controls()

    def _refresh_floor_nav_controls(self):
        node = self._active_floor_node
        state = self._floor_state.get(node) if node is not None else None
        if not state:
            self.floor_page_label.set("")
            self.floor_subtotal_label.set("")
            self.floor_prev_btn.configure(state="disabled")
            self.floor_next_btn.configure(state="disabled")
            return
        self._update_nav_controls(self.floor_page_label, state["page"], state["total_pages"],
                                   self.floor_prev_btn, self.floor_next_btn)
        page_total = state.get("page_total", 0)
        known = self._floor_total_known.get(state["base_exponent"])
        overall = number_format.whole(known[0]) if known else self.T("common.computing")
        self.floor_subtotal_label.set(
            self.T("primes.page_total", page_total=number_format.whole(page_total), overall=overall))

    def _prev_floor_page(self):
        node = self._active_floor_node
        if node is not None and self._floor_state.get(node):
            self._show_floor_page(node, self._floor_state[node]["page"] - 1)

    def _next_floor_page(self):
        node = self._active_floor_node
        if node is not None and self._floor_state.get(node):
            self._show_floor_page(node, self._floor_state[node]["page"] + 1)

    def _floor_page_count(self):
        """The active floor's page count, None while no floor's pages are shown."""
        state = self._floor_state.get(self._active_floor_node)
        return state["total_pages"] if state else None

    def _goto_floor_page(self):
        raw = plain_number(self.floor_goto_entry.get())
        if not raw.isdigit():
            return
        node = self._active_floor_node
        if node is not None and self._floor_state.get(node):
            self._show_floor_page(node, int(raw) - 1)

    def _on_tree_select(self, _event):
        """Selecting a leaf file node loads its preview immediately (no separate
        "Load preview" click any more -- the tree selection already identifies
        exactly one loadable file)."""
        selection = self.tree.selection()
        if not selection:
            return
        item = selection[0]
        if "floor" in self.tree.item(item, "tags"):
            # Clicking a floor header (whether just opened or already expanded) makes
            # it the target of the floor-pagination controls above the tree, without
            # touching the file-preview state on the right.
            self._set_active_floor_node(item)
            return
        self._reset_preview_state()
        if item not in self._path_by_item:
            return
        path, header = self._path_by_item[item]
        self._selected_path = path
        T = self.T
        if header is None:
            self.detail_text.set(T("primes.header_error", path=path))
            return
        self._preview_area.reveal(True)
        self.detail_text.set(
            f"{path}\n\n" +
            T("primes.header_detail",
              base_prime=format_big_int(header['base_prime']),
              count=number_format.whole(header['count']),
              generated=header['generated_at_iso'])
        )
        if header["count"] > 0:
            self._load_preview()

    # --- Preview pane ------------------------------------------------------------------------

    def _reset_preview_state(self):
        self._preview_area.reveal(False)
        self.preview_list.delete(0, "end")
        self._preview_primes = None
        self._preview_page = 0
        self._preview_total_pages = 1
        self.preview_page_label.set("")
        self.prev_page_btn.configure(state="disabled")
        self.next_page_btn.configure(state="disabled")

    def _load_preview(self):
        """Decodes the selected file ONCE (cached in self._preview_primes) and shows
        page 1."""
        if not self._selected_path:
            return
        if self._preview_primes is None:
            try:
                self._preview_primes = prime_sieve_v1.read_prime_window(self._selected_path)
            except Exception as exc:
                messagebox.showerror(self.T("primes.load_preview_failed_title"), str(exc))
                self._preview_primes = None
                return
        self._show_preview_page(0)

    def _show_preview_page(self, page):
        if not self._preview_primes:
            return
        self._preview_page, self._preview_total_pages = self._render_page(
            self.preview_list, self._preview_primes, page, self._page_size, str)
        self._update_nav_controls(self.preview_page_label, self._preview_page,
                                   self._preview_total_pages, self.prev_page_btn, self.next_page_btn)

    def _prev_preview_page(self):
        self._show_preview_page(self._preview_page - 1)

    def _next_preview_page(self):
        self._show_preview_page(self._preview_page + 1)

    def _preview_page_count(self):
        """The preview's page count, None while no file is previewed."""
        return self._preview_total_pages if self._preview_primes else None

    def _goto_preview_page(self):
        raw = plain_number(self.preview_goto_entry.get())
        if not raw.isdigit():
            return
        self._show_preview_page(int(raw) - 1)

    # --- Search --------------------------------------------------------------------------

    def _search_prime(self):
        T = self.T
        if number_field.refuse_problem([self.search_entry], T, T("common.dialog_search_title")):
            return
        raw = plain_number(self.search_entry.get())
        if not raw.isdigit():
            messagebox.showerror(T("common.dialog_search_title"), T("common.error_invalid_number"))
            return
        number = int(raw)
        base_exponent = digit_count_floor(number)
        if self._is_search_busy():
            messagebox.showinfo(T("common.dialog_search_title"), T("common.search_already_running"))
            return
        if base_exponent not in list_floors(self._get_portal_folder()):
            # No floor 10p{base_exponent} at all yet -- the SAME "this number's storage
            # fragment doesn't exist" situation on_prime_search_result() handles for an
            # existing-but-incomplete floor, just at the whole-floor scale (existing_count
            # is naturally 0 for a floor with zero windows -- see
            # find_continuation_target_idx()'s own docstring, still in primeatlas/app/).
            # Route it through the exact same offer instead of a dead-end "no floor"
            # message: there's nothing this dialog told the user that generating the
            # fragment doesn't already cover.
            outcome = self._offer_generate_missing_prime_window(base_exponent, number)
            if outcome == "launched":
                return
            if outcome == "composite":
                messagebox.showinfo(
                    T("common.dialog_search_title"),
                    T("primes.confirmed_composite", number=number, base_exponent=base_exponent))
                return
            messagebox.showinfo(
                T("common.dialog_search_title"),
                T("primes.not_found", number=number, base_exponent=base_exponent))
            return
        self._start_search_job("prime", base_exponent, number)

    def _select_primes_file_in_tree(self, base_exponent, filename):
        floor_item = None
        for item in self.tree.get_children(""):
            if self.tree.item(item, "text") == f"10p{base_exponent}":
                floor_item = item
                break
        if floor_item is None:
            return
        self.tree.item(floor_item, open=True)
        self._populate_floor_node(floor_item)
        self._set_active_floor_node(floor_item)
        state = self._floor_state.get(floor_item)
        if state:
            # Jump to whichever page actually contains this filename -- search can
            # land anywhere across a floor with thousands of paginated files, not
            # just whatever page happened to be showing (usually page 1).
            for idx, (name, _path) in enumerate(state["filenames"]):
                if name == filename:
                    self._show_floor_page(floor_item, idx // self._floor_page_size)
                    break
        target_item = None
        for child in self.tree.get_children(floor_item):
            if self.tree.item(child, "text") == filename:
                target_item = child
                break
        if target_item is None:
            return
        # selection_set() queues an async <<TreeviewSelect>> virtual event rather than
        # dispatching it immediately -- Tk resolves the bound handler at DISPATCH time,
        # not at generation time, so even unbind()-ing around this call doesn't help
        # (the event still fires, against whatever's bound once event processing
        # resumes). If the caller sets up search-specific preview state (jump to a
        # specific index) right after this returns, that queued event would fire
        # later and silently wipe it out via _on_tree_select's _reset_preview_state().
        # Flushing the event queue with update() here forces it to fire and run its
        # course NOW, before this function returns -- so any later state changes are
        # safe.
        self.tree.see(target_item)
        self.tree.selection_set(target_item)
        self.tree.focus(target_item)
        self.update()

    def _jump_preview_to_index(self, index):
        if not self._preview_primes:
            return
        page = index // self._page_size
        self._show_preview_page(page)
        local = index - self._preview_page * self._page_size
        self.preview_list.selection_clear(0, "end")
        self.preview_list.selection_set(local)
        self.preview_list.see(local)

    def _show_preview_context_menu(self, event):
        # Right-clicking an unselected row should select IT (not whatever was
        # selected before), matching how most list/tree widgets behave elsewhere.
        index = self.preview_list.nearest(event.y)
        if index >= 0:
            self.preview_list.selection_clear(0, "end")
            self.preview_list.selection_set(index)
        self._preview_context_menu.tk_popup(event.x_root, event.y_root)

    def _copy_selected_preview_value(self):
        sel = self.preview_list.curselection()
        if not sel or not self._preview_primes:
            return
        global_index = self._preview_page * self._page_size + sel[0]
        if global_index >= len(self._preview_primes):
            return
        self._copy_to_clipboard(str(self._preview_primes[global_index]))
