"""
constellations_hits_tab.py -- ConstellationsHitsTab, the tkinter widgets for the
Constellations tab's "Storage" (storage) sub-tab: a floor tree grouped by k-tuple
pattern (constellations/k{k}/variant{id}/HITS_*.bin), a paginated hit-value preview
pane, and the "const" search box that jumps straight to every pattern a searched
number participates in.

Extracted from primeatlas/app/, the third tab split out after Benchmark and Prime
numbers -- see primeatlas/primes/primes_tab.py's own module docstring for the general
dependency-injection shape this follows (avoids importing primeatlas/app/ directly,
which would be circular).

Like the Prime numbers tab, the SEARCH machinery itself (the shared PersistentWorker,
one status/progress bar used by both this tab and the Prime numbers tab's own search
box, and the "generate the missing fragment, then retry" dialog that can launch a run
via the Generation tab) is a genuinely shared, app-level subsystem and stays in
primeatlas/app/ -- this tab receives start_search_job/is_search_busy/
offer_generate_missing_prime_window as injected callables, same shape as
primeatlas/primes/primes_tab.py's own constructor.

ONE further wrinkle this tab has that Primes didn't: a "const" search's completion
handler needs to coordinate with the SIBLING Constellation calculator tab (does this
result belong to a search the calculator itself kicked off, and if so, auto-jump to
that exact pattern once the result comes back) -- see on_const_search_result()'s own
docstring for exactly how that coupling is kept to a thin, app-level orchestration
method (_on_const_search_result, still in primeatlas/app/) instead of leaking one
tab's internals into the other.

This is one of a few files in primeatlas/ that import tkinter -- see
primes_tab.py's own docstring for the general "pure logic elsewhere" convention this
package otherwise follows.
"""
import bisect

import tkinter as tk
from tkinter import ttk, messagebox

import hit_paging

from ..core import number_format
from ..core import number_field
from ..core.number_text import plain_number
from ..core.base_tab import BaseTab
from ..core.storage import digit_count_floor, list_floors
from .constellations import (
    group_constellation_hits_by_k, list_constellation_hits, read_hit_pattern_page,
    hit_pattern_is_paged, hit_pattern_page_count,
)
from ..core.widgets import (HeightGrip, RevealFrame, StripedTreeview, add_page_nav_row,
                            clamp_pane_min_width, keep_sash_share)
from ..core.wrap_label import WrapLabel
from ..generation.window_planning import QUICK_NUMBER_MAX


class ConstellationsHitsTab(BaseTab):
    def __init__(self, parent, get_portal_folder, status_var, translator,
                 update_nav_controls, render_page, page_size,
                 reload_constellations_tree, start_search_job, is_search_busy,
                 offer_generate_missing_prime_window):
        """
        get_portal_folder/status_var/translator/update_nav_controls/render_page/
        page_size: same dependency-injection pattern as PrimesTab's own constructor
        (see that class's docstring) -- page_size in particular is PortalBrowserApp's
        shared PAGE_SIZE constant, also used by the Prime numbers tab's own preview.

        reload_constellations_tree: PortalBrowserApp's own reload_constellations_tree()
        -- the Refresh button's actual handler, staying at the app level for the same
        "shared with the startup loading screen's own bookkeeping" reason
        PrimesTab's reload_primes_tree parameter does.

        start_search_job(kind, base_exponent, number)/is_search_busy(): the shared
        search PersistentWorker's dispatch function and busy-flag getter -- see
        primeatlas/primes/primes_tab.py's own docstring for the full rationale (shared with
        the Prime numbers tab's own search box, one status/progress bar for both).

        offer_generate_missing_prime_window(base_exponent, number): PortalBrowserApp's
        own _offer_generate_missing_prime_window(), pre-bound to kind="const" by the
        caller -- stays at the app level for the same reason as PrimesTab's own
        parameter of the same name (can launch a Generation-tab run).
        """
        super().__init__(parent, translator)
        self._get_portal_folder = get_portal_folder
        self.status = status_var
        self._update_nav_controls = update_nav_controls
        self._render_page = render_page
        self._page_size = page_size
        self._reload_constellations_tree = reload_constellations_tree
        self._start_search_job = start_search_job
        self._is_search_busy = is_search_busy
        self._offer_generate_missing_prime_window = offer_generate_missing_prime_window

        # (base_exponent, k, id) -> set(decoded starting values), reused across
        # searches within this session so each hit file is only decoded once. Public
        # (no leading underscore) -- PortalBrowserApp's own _search_job runs on the
        # shared search worker's background thread and mutates this dict in place via
        # find_constellation_participation() (see that function's own docstring for
        # why the cache lives here rather than as module state); _is_search_busy()
        # blocking a second concurrent search from the GUI side means only one job is
        # ever in flight, so this never races against itself.
        self.hit_set_cache = {}

        self._build_widgets()

    def _build_widgets(self):
        T = self.T

        top = ttk.Frame(self)
        top.pack(fill="x", padx=6, pady=4)
        ttk.Button(top, text=T("common.refresh"),
                   command=self._reload_constellations_tree).pack(side="left")

        ttk.Label(top, text=T("common.search_label")).pack(side="left")
        self.hits_search_entry = ttk.Entry(top, width=26)
        number_field.attach(self.hits_search_entry, self.T,
                            "field_tip.constellation_search", minimum=0,
                            maximum=QUICK_NUMBER_MAX)
        self.hits_search_entry.pack(side="left", padx=(4, 4))
        self.hits_search_entry.bind("<Return>", lambda _e: self.search_constellation())
        self.hits_search_button = ttk.Button(
            top, text=T("common.search_button"), command=self.search_constellation)
        self.hits_search_button.pack(side="left")

        # Its height is the panes' (the grip under it sets the tree and the preview list),
        # never stretched to the page.
        paned = ttk.Panedwindow(self, orient="horizontal")
        paned.pack(fill="x", padx=6, pady=4)
        self.hits_paned = paned

        tree_frame = ttk.Frame(paned)
        paned.add(tree_frame, weight=1)

        self.hits_tree = StripedTreeview(tree_frame, columns=("count", "generated"), show="tree headings")
        self.hits_tree.heading("#0", text=T("const.col_floor"))
        self.hits_tree.heading("count", text=T("const.col_count"))
        self.hits_tree.heading("generated", text=T("const.col_generated"))
        self.hits_tree.column("#0", width=280)
        self.hits_tree.column("count", width=90, anchor="e")
        self.hits_tree.column("generated", width=170)
        hvsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.hits_tree.yview)
        self.hits_tree.configure(yscrollcommand=hvsb.set)
        self.hits_tree.pack(side="left", fill="both", expand=True)
        hvsb.pack(side="right", fill="y")

        self.hits_tree.bind("<<TreeviewOpen>>", self._on_tree_open)
        self.hits_tree.bind("<<TreeviewSelect>>", self._on_tree_select)

        detail_frame = ttk.Frame(paned)
        paned.add(detail_frame, weight=2)

        self.hits_detail_text = tk.StringVar(value=T("const.detail_hint"))
        WrapLabel(detail_frame, textvariable=self.hits_detail_text, anchor="nw").pack(
            fill="x", padx=6, pady=6)

        # Populated only after a search (empty during normal tree browsing): one row
        # per pattern the searched number participates in. Double-click (or Enter)
        # jumps straight to that exact hit's row in the preview below, mirroring how
        # the Prime numbers tab's search lands directly on the found number.
        # Hidden until a search lists at least one pattern; the hit preview below stays
        # hidden until a pattern is selected (see _on_tree_select()).
        self._search_results_area = RevealFrame(detail_frame, fill="x")
        self._hits_preview_area = RevealFrame(detail_frame, fill="both", expand=True)
        self.search_results_list = tk.Listbox(self._search_results_area, height=5, font=("Consolas", 9))
        self.search_results_list.pack(fill="x", padx=6, pady=(0, 0))
        self.search_results_grip = HeightGrip(self._search_results_area, self.search_results_list,
                                              after=self.search_results_list, padx=6,
                                              place="constellations.search_results")
        self.search_results_list.bind("<Double-Button-1>", self._on_search_result_activate)
        self.search_results_list.bind("<Return>", self._on_search_result_activate)
        self._search_results_data = []  # parallel to search_results_list rows

        # Selecting a pattern node in the floor tree loads its preview directly (see
        # _on_tree_select()); the tree selection identifies exactly one hit file.
        #
        # Two stacked page-nav rows (add_page_nav_row -- Prev/Next/label on the left,
        # a "Page:"/entry/Go jump group flush against the RIGHT edge, see that
        # helper's own docstring) side by side with "Export", stretched (fill="y")
        # to span both rows' combined height instead of sitting only next to the
        # second one. Both rows' jump groups land at the SAME right edge regardless of
        # how much shorter btn_row's left cluster is than file_page_row's -- a plain
        # FlowRow flows left-to-right and could strand the second row's jump group on
        # its own stray third line instead.
        preview_nav_frame = ttk.Frame(self._hits_preview_area)
        preview_nav_frame.pack(anchor="w", padx=6, fill="x", pady=(0, 4))
        # nav_rows_frame is deliberately NOT packed yet -- packed last, below, after
        # hits_export_btn (side="right", claiming its own fixed-width chunk out of the
        # cavity first) so the flexible frame's own fill="both"/expand=True gets a
        # deterministic remainder regardless of either widget's own natural size.
        nav_rows_frame = ttk.Frame(preview_nav_frame)

        self.hits_page_label = tk.StringVar(value="")
        btn_row_frame, self.hits_prev_page_btn, self.hits_next_page_btn, self.hits_goto_entry = (
            add_page_nav_row(
                nav_rows_frame, T, self.hits_page_label,
                self._prev_hits_page, self._next_hits_page, self._goto_hits_page,
                page_count=self._hits_page_count))
        btn_row_frame.pack(side="top", fill="x")

        # Hit-file page navigation (up to hit_paging.PAGE_SIZE hits per page) --
        # separate from btn_row_frame above, which paginates WITHIN the hit-file page
        # currently loaded into self._hit_values/_hit_rows (~500 rows at a time). This
        # lets a pattern too large to load in full (k=2 on floor 25: ~2,000 pages) be
        # browsed page by page. Its own "Page:"/entry/Go jump group is separate from
        # btn_row_frame's, since the two are different kinds of "page" (hit-file page
        # vs. the on-screen sub-page within it).
        self.hits_file_page_label = tk.StringVar(value="")
        (file_page_row_frame, self.hits_file_prev_btn, self.hits_file_next_btn,
         self.hits_file_goto_entry) = add_page_nav_row(
            nav_rows_frame, T, self.hits_file_page_label,
            self._prev_hit_file_page, self._next_hit_file_page, self._goto_hit_file_page,
            label_width=20,
            prev_key="const_records.file_page_prev", next_key="const_records.file_page_next",
            page_count=self._hit_file_pages)
        file_page_row_frame.pack(side="top", fill="x", pady=(4, 0))

        # "Export" jumps to the Records table tab instead of exporting locally --
        # see this tab's own _export_current_page() docstring for why Storage
        # deliberately doesn't duplicate a whole export mechanism of its own.
        self.hits_export_btn = ttk.Button(
            preview_nav_frame, text=T("const.export_to_records_button"),
            command=self._export_current_page, state="disabled")
        self.hits_export_btn.pack(side="right", fill="y", padx=(10, 0))
        nav_rows_frame.pack(side="left", fill="both", expand=True)

        # The detail pane is never narrower than the rows' widest group (a row's jump
        # group goes under its buttons below the full row's width) beside the Export
        # button, so nothing in it is cut. Measured from the actual built widgets so
        # this tracks the real font/theme/DPI. See clamp_pane_min_width()'s own
        # docstring for how the minimum is actually enforced (ttk::panedwindow has no
        # minsize option).
        self.update_idletasks()
        preview_nav_min_width = (
            max(btn_row_frame.min_width(), file_page_row_frame.min_width())
            + 10 + self.hits_export_btn.winfo_reqwidth() + 12)
        clamp_pane_min_width(paned, detail_frame, preview_nav_min_width)
        # The tree keeps its share of the width (default a third, the panes' 1:2 weights)
        # across resizes, so a window made narrow and wide again shows the same split; a
        # sash drag sets it and is remembered.
        keep_sash_share(paned, None, preview_nav_min_width, place="constellations.storage")

        hits_preview_frame = ttk.Frame(self._hits_preview_area)
        hits_preview_frame.pack(fill="both", expand=True, padx=6, pady=6)
        self.hits_preview_list = tk.Listbox(hits_preview_frame, font=("Consolas", 9))
        hits_preview_vsb = ttk.Scrollbar(hits_preview_frame, orient="vertical",
                                          command=self.hits_preview_list.yview)
        self.hits_preview_list.configure(yscrollcommand=hits_preview_vsb.set)
        self.hits_preview_list.pack(side="left", fill="both", expand=True)
        hits_preview_vsb.pack(side="right", fill="y")
        self.storage_grip = HeightGrip(self, [self.hits_tree, self.hits_preview_list],
                                       place="constellations.storage", after=paned, padx=6)

        # Each row here is ONE number (the pattern's position/offset context is shown
        # alongside it, not merged into a single copy-unfriendly comma-joined tuple
        # string) -- same Ctrl+C / right-click "Copy" convenience as the primes tab.
        self.hits_preview_list.bind("<Control-c>", lambda _e: self._copy_selected_hits_value())
        self.hits_preview_list.bind("<Button-3>", self._show_hits_context_menu)
        self._hits_context_menu = tk.Menu(self, tearoff=0)
        self._hits_context_menu.add_command(label=T("common.copy"), command=self._copy_selected_hits_value)

        self._hit_path_by_item = {}
        self._selected_hit_path = None
        self._selected_hit_base_exponent = None  # needed (alongside pattern's k/id) to
                                                  # read via the paging-transparent
                                                  # constellations.read_hit_pattern_*()
                                                  # helpers instead of a bare path
        self._selected_hit_total_count = 0  # this pattern's TOTAL hit count (from its
                                             # header) -- may exceed what load_preview()
                                             # actually loads (bounded to one page, see
                                             # its own docstring), so the UI can say so
        self._selected_hit_pattern = None  # dict from pattern_catalog_v1, needed to
                                            # know each position's offset within a tuple
        self._hit_values = None    # raw decoded starting values for the selected
                                    # pattern's hit file, sorted ascending
        self._hit_rows = None      # flattened (value, hit_base, position, offset) --
                                    # one entry PER TUPLE POSITION, not per hit, so each
                                    # preview row is a single number like the primes tab
        self._hit_page = 0
        self._hit_total_pages = 1
        self._hit_file_page_index = 0  # which hit-file page (0-based) is currently
                                        # loaded into self._hit_values/_hit_rows
        self._hit_file_page_count = 1  # how many hit-file pages this pattern has
        self._jump_to_records_export = None  # set via bind_export_to_records()

    # --- Called by PortalBrowserApp's own reload_constellations_tree() machinery,
    # which stays at the app level (see this class's own docstring) -----------------------

    def populate_floors(self, floors):
        """Rebuilds the floor tree from scratch -- called by
        ConstellationsTreeCoordinator._on_scan_done
        (primeatlas/constellations/constellations_tree_coordinator.py) once
        reload_constellations_tree()'s background disk scan
        (ConstellationsTreeCoordinator._scan) returns. Also drops the hit-set cache --
        data on disk may have changed since the last refresh."""
        T = self.T
        self.hits_tree.delete(*self.hits_tree.get_children())
        for base_exponent in floors:
            node = self.hits_tree.insert("", "end", text=f"10p{base_exponent}",
                                          values=("", ""), open=False, tags=("floor",))
            self.hits_tree.insert(node, "end", text=T("common.loading"))
        self.hit_set_cache = {}

    def search_constellation(self):
        """The Search button's handler -- ALSO called directly by the Constellation
        calculator tab (via its own injected trigger_hits_search callable) once it has
        filled in hits_search_entry itself (see set_search_query()) -- so this always
        reads the query from the entry rather than taking a parameter, matching exactly
        what a real button click does regardless of which caller triggered it."""
        T = self.T
        if number_field.refuse_problem([self.hits_search_entry], T,
                                       T("common.dialog_search_title")):
            return
        raw = plain_number(self.hits_search_entry.get())
        if not raw.isdigit():
            messagebox.showerror(T("common.dialog_search_title"), T("common.error_invalid_number"))
            return
        number = int(raw)
        base_exponent = digit_count_floor(number)
        if self._is_search_busy():
            messagebox.showinfo(T("common.dialog_search_title"), T("common.search_already_running"))
            return
        if base_exponent not in list_floors(self._get_portal_folder()):
            # No floor 10p{base_exponent} at all yet -- see the Prime numbers tab's
            # own search_prime()'s identical branch for the full reasoning; offering
            # "const" here (not "prime") means the prime window gets generated first,
            # and the re-search that follows runs the FULL const search, which can
            # itself go on to offer generating constellation hits too if that's also
            # still missing.
            outcome = self._offer_generate_missing_prime_window(base_exponent, number)
            if outcome != "launched":
                self.show_missing_result(base_exponent, number, outcome)
            return

        self.search_results_list.delete(0, "end")
        self._search_results_area.reveal(False)
        self._search_results_data = []
        self._start_search_job("const", base_exponent, number)

    def set_search_query(self, number):
        """Fills the search entry with `number` without triggering a search -- used by
        the Constellation calculator tab right before it calls search_constellation()
        itself, so the resulting search reads exactly the number the calculator
        computed."""
        self.hits_search_entry.delete(0, "end")
        self.hits_search_entry.insert(0, str(number))

    def show_missing_result(self, base_exponent, number, outcome):
        """Shared by search_constellation()'s no-floor branch and PortalBrowserApp's
        own _on_const_search_result() (when its prime_result-is-None branch doesn't
        launch a generation run) -- both reach here only when a "generate missing
        fragment" offer was declined or resolved as composite, so there's a result to
        show right now rather than waiting on a re-search."""
        T = self.T
        if outcome == "composite":
            self.hits_detail_text.set(
                T("const.confirmed_composite_detail", number=number, base_exponent=base_exponent))
        else:
            self.hits_detail_text.set(
                T("const.not_found_detail", number=number, base_exponent=base_exponent))
        self._reset_preview_state()

    def show_search_participation(self, base_exponent, number, prime_result, participation):
        """Called by PortalBrowserApp's _on_const_search_result() once a "const" search
        job has returned a found prime_result -- builds the detail text + one
        search_results_list row per pattern `number` participates in."""
        T = self.T
        lines = [T("const.number_line", number=number),
                 T("const.found_in", name=prime_result['name'], base_exponent=base_exponent), ""]
        if not participation:
            lines.append(T("const.no_participation"))
        else:
            lines.append(T("const.participation_intro", count=len(participation)))
            for rec in sorted(participation, key=lambda r: (r["pattern"]["k"], r["pattern"]["id"])):
                pattern = rec["pattern"]
                pos_1based = rec["position"] + 1
                total_positions = len(pattern["offsets"])
                if rec["offset"] == 0:
                    lines.append(T("const.participation_base_detail",
                                    k=pattern['k'], variant=pattern['id'],
                                    pos=pos_1based, total=total_positions))
                    row_text = T("const.row_base", k=pattern['k'], variant=pattern['id'],
                                 pos=pos_1based, total=total_positions)
                else:
                    lines.append(T("const.participation_offset_detail",
                                    k=pattern['k'], variant=pattern['id'],
                                    pos=pos_1based, total=total_positions,
                                    offset=rec['offset'], base=rec['base']))
                    row_text = T("const.row_offset", k=pattern['k'], variant=pattern['id'],
                                 pos=pos_1based, total=total_positions,
                                 offset=rec['offset'], base=rec['base'])
                self.search_results_list.insert("end", row_text)
                self._search_results_data.append({
                    "base_exponent": base_exponent, "pattern": pattern, "position": rec["position"],
                    "hit_base": rec["base"],
                })
        self.hits_detail_text.set("\n".join(lines))
        self._search_results_area.reveal(bool(participation), before=self._hits_preview_area)
        self._reset_preview_state()
        self._selected_hit_path = None
        self._selected_hit_base_exponent = None
        self._selected_hit_total_count = 0
        self._selected_hit_pattern = None
        self.status.set(T("const.status_search", number=number, count=len(participation)))

    def jump_to_search_match(self, base_exponent, pattern, match):
        """Called by PortalBrowserApp's own _on_const_search_result() when a "const"
        search that the calculator tab itself kicked off comes back with a hit for the
        EXACT pattern it was asking about -- `match` is one of `participation`'s own
        dicts (has "position"/"base" keys), same shape _on_search_result_activate()
        below already navigates from."""
        self._jump_to(base_exponent, pattern, match["base"], match["position"])

    # --- Floor tree ------------------------------------------------------------------------

    def _on_tree_open(self, _event):
        node = self.hits_tree.focus()
        self._populate_floor_node(node)

    def _populate_floor_node(self, node):
        children = self.hits_tree.get_children(node)
        if len(children) != 1:
            return
        T = self.T
        if self.hits_tree.item(children[0], "text") != T("common.loading"):
            return
        self.hits_tree.delete(children[0])

        base_exponent = int(self.hits_tree.item(node, "text")[3:])  # "10p{N}"
        entries = list_constellation_hits(self._get_portal_folder(), base_exponent)
        if not entries:
            self.hits_tree.insert(node, "end", text=T("const.no_hits"))
            return

        # Nested by k, each with its own subtotal, so the total number of k-tuples for a
        # given k is visible without adding variant counts by hand.
        # group_constellation_hits_by_k() re-groups what list_constellation_hits()
        # already fetched -- no extra I/O. The floor row itself shows the grand total
        # across every k.
        grand_total = 0
        for k, k_total, variants in group_constellation_hits_by_k(entries):
            grand_total += k_total
            k_node = self.hits_tree.insert(
                node, "end", text=T("const.k_total", k=k, total=number_format.whole(k_total)),
                values=("", ""), tags=("k_group",), open=True)
            for pattern, path, header in variants:
                label_text = f"v={pattern['id']}"
                if header is None:
                    count_str, gen_str = "?", T("primes.unreadable_header")
                else:
                    count_str = number_format.whole(header['count'])
                    gen_str = header["generated_at_iso"]
                child = self.hits_tree.insert(
                    k_node, "end", text=label_text,
                    values=(count_str, gen_str), tags=("pattern",))
                self._hit_path_by_item[child] = (pattern, path, header, base_exponent)
        self.hits_tree.item(node, values=(number_format.whole(grand_total), ""))

    def _on_tree_select(self, _event):
        """Selecting a leaf pattern node loads its preview immediately -- no separate
        "Load preview" click, since the tree selection already identifies exactly one
        loadable hit file."""
        selection = self.hits_tree.selection()
        if not selection:
            return
        item = selection[0]
        T = self.T
        self._reset_preview_state()
        if item not in self._hit_path_by_item:
            return
        pattern, path, header, base_exponent = self._hit_path_by_item[item]
        self._selected_hit_path = path
        self._selected_hit_base_exponent = base_exponent
        self._selected_hit_total_count = header["count"] if header is not None else 0
        self._selected_hit_pattern = pattern
        if header is None:
            self.hits_detail_text.set(T("primes.header_error", path=path))
            return
        self._hits_preview_area.reveal(True)
        offsets_str = ", ".join(f"+{d}" for d in pattern["offsets"])
        if pattern["record_digits"] is not None:
            record_line = T("const.record_known", digits=pattern['record_digits'],
                             discoverer=pattern['discoverer'], date=pattern['date'])
        else:
            record_line = T("const.record_untracked")
        self.hits_detail_text.set(
            f"{path}\n\n" +
            T("const.header_detail", k=pattern['k'], variant=pattern['id'],
              offsets=offsets_str, count=number_format.whole(header['count']),
              generated=header['generated_at_iso']) +
            f"\n{record_line}"
        )
        if header["count"] > 0:
            self.load_preview()

    def _reset_preview_state(self):
        self._hits_preview_area.reveal(False)
        self.hits_preview_list.delete(0, "end")
        self._hit_values = None
        self._hit_rows = None
        self._hit_page = 0
        self._hit_total_pages = 1
        self._hit_file_page_index = 0
        self._hit_file_page_count = 1
        self.hits_page_label.set("")
        self.hits_prev_page_btn.configure(state="disabled")
        self.hits_next_page_btn.configure(state="disabled")
        self.hits_file_page_label.set("")
        self.hits_file_prev_btn.configure(state="disabled")
        self.hits_file_next_btn.configure(state="disabled")
        self.hits_export_btn.configure(state="disabled")

    def _hit_row_formatter(self, row):
        """Each row is (value, hit_base, position, offset) -- ONE tuple element per row,
        so selecting/copying a row grabs a single number. `value` is what a copy action
        grabs; the rest is context."""
        T = self.T
        value, hit_base, position, offset = row
        total = len(self._selected_hit_pattern["offsets"])
        if offset == 0:
            return T("const.hit_row_base", value=value, position=position + 1, total=total)
        return T("const.hit_row_offset", value=value, position=position + 1, total=total,
                 offset=offset, hit_base=hit_base)

    def load_preview(self):
        """Loads this pattern's hit values into the preview list via
        _load_hit_file_page() (paging-transparent, bounded to one hit_paging page)
        rather than prime_sieve_v1.read_prime_window() on the raw path: for a dense
        pattern that path either does not exist (migrated to pages, see hit_paging.py)
        or would decode hundreds of millions of entries on the GUI thread.

        A pattern this large that has NOT been migrated to pages still has its whole
        hit count in ONE file, so reading "page 0" would be an unbounded decode on the
        GUI thread; that is refused -- see hit_pattern_is_paged()."""
        if not self._selected_hit_path:
            return
        T = self.T
        if self._hit_values is None:
            portal_folder = self._get_portal_folder()
            k = self._selected_hit_pattern["k"]
            vid = self._selected_hit_pattern["id"]
            if (self._selected_hit_total_count > hit_paging.PAGE_SIZE
                    and not hit_pattern_is_paged(portal_folder, self._selected_hit_base_exponent, k, vid)):
                messagebox.showerror(
                    T("const.preview_too_large_title"),
                    T("const.preview_too_large",
                      count=number_format.whole(self._selected_hit_total_count)))
                return
            self._hit_file_page_count = hit_pattern_page_count(
                portal_folder, self._selected_hit_base_exponent, k, vid)
            self._load_hit_file_page(0)

    def _load_hit_file_page(self, page_index):
        """Loads hit-file page `page_index` (bounded to hit_paging.PAGE_SIZE entries)
        into self._hit_values/_hit_rows, resets the small in-memory UI pager
        (self._page_size-row chunks) back to its own page 0, and refreshes the
        file-page nav label/buttons. Shared by load_preview() (initial load, always
        page 0) and _prev_hit_file_page()/_next_hit_file_page() (paging through the
        real file) so both go through the exact same bounded read + label logic."""
        T = self.T
        portal_folder = self._get_portal_folder()
        k = self._selected_hit_pattern["k"]
        vid = self._selected_hit_pattern["id"]
        try:
            values = read_hit_pattern_page(
                portal_folder, self._selected_hit_base_exponent, k, vid, page_index)
        except Exception as exc:
            messagebox.showerror(T("primes.load_preview_failed_title"), str(exc))
            return
        self._hit_values = values
        self._hit_file_page_index = page_index
        offsets = self._selected_hit_pattern["offsets"]
        self._hit_rows = [(hit_base + offset, hit_base, position, offset)
                           for hit_base in self._hit_values
                           for position, offset in enumerate(offsets)]
        if len(values) < self._selected_hit_total_count:
            self.status.set(T(
                "const.preview_partial", shown=number_format.whole(len(values)),
                total=number_format.whole(self._selected_hit_total_count)))
        self.hits_file_page_label.set(T(
            "const_records.file_page_label", page=page_index + 1, total=self._hit_file_page_count))
        self.hits_file_prev_btn.configure(state="normal" if page_index > 0 else "disabled")
        self.hits_file_next_btn.configure(
            state="normal" if page_index < self._hit_file_page_count - 1 else "disabled")
        self.hits_export_btn.configure(state="normal")
        self._show_hits_page(0)

    def _prev_hit_file_page(self):
        if self._hit_file_page_index <= 0:
            return
        self._load_hit_file_page(self._hit_file_page_index - 1)

    def _hit_file_pages(self):
        """The open pattern's hit-file page count, None while no pattern is loaded."""
        return self._hit_file_page_count if self._hit_rows is not None else None

    def _goto_hit_file_page(self):
        raw = plain_number(self.hits_file_goto_entry.get())
        if self._hit_file_pages() is None or not raw.isdigit():
            return
        page_index = max(0, min(int(raw) - 1, self._hit_file_page_count - 1))
        self._load_hit_file_page(page_index)

    def _next_hit_file_page(self):
        if self._hit_file_page_index >= self._hit_file_page_count - 1:
            return
        self._load_hit_file_page(self._hit_file_page_index + 1)

    def bind_export_to_records(self, jump_to_records_export):
        """Registers the callable "Export" invokes -- injected via a setter rather
        than the constructor because PortalBrowserApp's own _build_constellations_
        section() constructs this tab BEFORE ConstellationsRecordsTab exists yet (same
        deferred-wiring need bind_jump_to_hits() covers in the other direction, on
        ConstellationsRecordsTab itself)."""
        self._jump_to_records_export = jump_to_records_export

    def _export_current_page(self):
        """"Export" button -- jumps to the Records table tab with the CURRENTLY
        LOADED hit-file page pre-filled as its export range, rather than exporting
        locally. Storage deliberately doesn't duplicate a whole export mechanism of
        its own: the previous local page-range CSV export here duplicated Records
        table's own, which already had a real progress bar, PDF support, and CSV
        export in one place."""
        if not self._selected_hit_path:
            return
        jump = getattr(self, "_jump_to_records_export", None)
        if jump is None:
            return
        jump(self._selected_hit_base_exponent, self._selected_hit_pattern,
             self._hit_file_page_index)

    def _show_hits_page(self, page):
        if not self._hit_rows:
            return
        self._hit_page, self._hit_total_pages = self._render_page(
            self.hits_preview_list, self._hit_rows, page, self._page_size, self._hit_row_formatter)
        self._update_nav_controls(self.hits_page_label, self._hit_page,
                                   self._hit_total_pages, self.hits_prev_page_btn, self.hits_next_page_btn)

    def _prev_hits_page(self):
        self._show_hits_page(self._hit_page - 1)

    def _next_hits_page(self):
        self._show_hits_page(self._hit_page + 1)

    def _hits_page_count(self):
        """The hit list's page count, None while no hits are shown."""
        return self._hit_total_pages if self._hit_rows else None

    def _goto_hits_page(self):
        raw = plain_number(self.hits_goto_entry.get())
        if not raw.isdigit():
            return
        self._show_hits_page(int(raw) - 1)

    def _show_hits_context_menu(self, event):
        index = self.hits_preview_list.nearest(event.y)
        if index >= 0:
            self.hits_preview_list.selection_clear(0, "end")
            self.hits_preview_list.selection_set(index)
        self._hits_context_menu.tk_popup(event.x_root, event.y_root)

    def _copy_selected_hits_value(self):
        sel = self.hits_preview_list.curselection()
        if not sel or not self._hit_rows:
            return
        global_index = self._hit_page * self._page_size + sel[0]
        if global_index >= len(self._hit_rows):
            return
        self._copy_to_clipboard(str(self._hit_rows[global_index][0]))

    def select_pattern_in_tree(self, base_exponent, pattern):
        """Same approach as the Prime numbers tab's own select_primes_file_in_tree():
        expand the floor node, select the matching k/variant node, and flush the
        queued <<TreeviewSelect>> event with update() so _on_tree_select runs to
        completion (resetting/populating self._selected_hit_* etc.) before the caller
        proceeds to load+jump the preview."""
        floor_item = None
        for item in self.hits_tree.get_children(""):
            if self.hits_tree.item(item, "text") == f"10p{base_exponent}":
                floor_item = item
                break
        if floor_item is None:
            return
        self.hits_tree.item(floor_item, open=True)
        self._populate_floor_node(floor_item)
        # Patterns are nested one level deeper, under a "k={k} (total: N)" group node
        # (per-k subtotals -- see _populate_floor_node) -- find that k-group first,
        # then the v=id leaf underneath it.
        k_prefix = f"k={pattern['k']}  "
        k_node = None
        for child in self.hits_tree.get_children(floor_item):
            if self.hits_tree.item(child, "text").startswith(k_prefix):
                k_node = child
                break
        if k_node is None:
            return
        self.hits_tree.item(k_node, open=True)
        target_item = None
        label = f"v={pattern['id']}"
        for child in self.hits_tree.get_children(k_node):
            if self.hits_tree.item(child, "text") == label:
                target_item = child
                break
        if target_item is None:
            return
        self.hits_tree.see(target_item)
        self.hits_tree.selection_set(target_item)
        self.hits_tree.focus(target_item)
        self.update()

    def jump_preview_to_row(self, hit_base, position):
        """Locates the flattened row for (hit_base, position) via bisect over the
        sorted starting values (same technique as find_prime_in_floor), then jumps
        the preview to the page/row containing it and selects just that one row --
        i.e. just that one number, not the whole tuple it belongs to."""
        if not self._hit_values or not self._hit_rows or self._selected_hit_pattern is None:
            return
        hit_index = bisect.bisect_left(self._hit_values, hit_base)
        if hit_index >= len(self._hit_values) or self._hit_values[hit_index] != hit_base:
            return
        total_positions = len(self._selected_hit_pattern["offsets"])
        target_index = hit_index * total_positions + position
        if target_index >= len(self._hit_rows):
            return
        page = target_index // self._page_size
        self._show_hits_page(page)
        local = target_index - self._hit_page * self._page_size
        self.hits_preview_list.selection_clear(0, "end")
        self.hits_preview_list.selection_set(local)
        self.hits_preview_list.see(local)

    def _jump_to(self, base_exponent, pattern, hit_base, position):
        self.select_pattern_in_tree(base_exponent, pattern)
        self.load_preview()
        self.jump_preview_to_row(hit_base, position)

    def _on_search_result_activate(self, _event):
        sel = self.search_results_list.curselection()
        if not sel or sel[0] >= len(self._search_results_data):
            return
        data = self._search_results_data[sel[0]]
        self._jump_to(data["base_exponent"], data["pattern"], data["hit_base"], data["position"])
