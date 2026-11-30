"""
widgets.py -- small, generic tkinter widget helpers with no application-specific state,
shared by more than one tab (e.g. FlowRow, used by the Prime numbers and Constellations
tabs and imported by primeatlas/app/ as `from primeatlas.core.widgets import FlowRow
as _FlowRow`).

This module imports tkinter, unlike the package's pure-logic modules; FlowRow is UI-only
by nature (it lays out already-built widgets), so there is no non-tkinter half to split it into.
"""
import time
import tkinter as tk
import weakref
from tkinter import ttk

from . import layout_const, layout_memory, number_field, responsive
from .height_grip import HeightGrip  # noqa: F401 -- the app's one height control
from .app_settings import SCROLL_PAD_WIDTH_DEFAULT, clamp_scroll_pad_width


class FlowRow:
    """A row that wraps its items onto more lines instead of running them off the edge of
    the window (e.g. the Prime numbers floor nav, the Constellations page navs, the
    Quick-gen mode radios). Items are added with .add(widget, padx_left=...) instead of
    being packed; the row places them itself with place(). padx_left separates an item from
    the one before it on the same line; an item that starts a line sits at the row's left
    edge. The row's height is that of its lines. .frame is what the caller packs or grids.

    The row is an element of the layout coordinator (core/responsive.py): it is laid out
    for its frame's width -- or for `width()`, when given, for a row whose container gets
    its width from rules of its own (the Prime numbers tree pane) -- whenever that width or
    an item's size changes, never from its own height. relayout() asks for a layout after
    an item's text changed. An item with a fit_width(width) method (e.g.
    elided_choice.ElidedRadiobutton, a label that wraps) is handed the row's width before it
    is measured, so it can shorten or wrap itself to fit; an item with content_size() is
    measured by it instead of its requested size (a frame's requested size follows its
    children only at the next idle turn)."""

    ROW_GAP = 4

    def __init__(self, parent, width=None):
        self.frame = ttk.Frame(parent)
        self._items = []  # [(widget, padx_left)], in add() order
        self.layout_item = responsive.coordinator(self.frame).add(
            self.frame, self._place, width=width, key=self._sizes)

    def add(self, widget, padx_left=0):
        self._items.append((widget, padx_left))
        self.relayout()
        return widget

    def relayout(self):
        self.layout_item.request()

    @staticmethod
    def _size(widget):
        content_size = getattr(widget, "content_size", None)
        if content_size is not None:
            return content_size()
        return widget.winfo_reqwidth(), widget.winfo_reqheight()

    def _sizes(self):
        return tuple(self._size(w) for w, _gap in self._items)

    def _place(self, width):
        x = 0
        y = 0
        row_height = 0
        for widget, padx_left in self._items:
            fit_width = getattr(widget, "fit_width", None)
            if fit_width is not None:
                fit_width(width)
            w, h = self._size(widget)
            if x > 0 and x + padx_left + w > width:
                x = 0
                y += row_height + self.ROW_GAP
                row_height = 0
            gap = padx_left if x > 0 else 0
            widget.place(x=x + gap, y=y, width=w, height=h)
            x += gap + w
            row_height = max(row_height, h)
        self.frame.configure(height=max(1, y + row_height))


class FitLabel(ttk.Label):
    """A FlowRow item label that wraps its text to the row's width instead of running past
    it (fit_width(), see FlowRow)."""

    def fit_width(self, width):
        if str(self.cget("wraplength")) != str(width):
            self.configure(wraplength=width)


def flow_group(row, padx_left=0):
    """A frame added to FlowRow `row` as one item; the caller packs into it, side="left",
    widgets that wrap together (a label with its field and its Auto button)."""
    group = ttk.Frame(row.frame)
    row.add(group, padx_left=padx_left)
    return group


def status_flow_row(parent, status_var):
    """A FlowRow starting with a label of `status_var` that wraps to the row (FitLabel),
    laid out again whenever that text changes; the caller packs .frame and adds the
    buttons after it."""
    row = FlowRow(parent)
    row.add(FitLabel(row.frame, textvariable=status_var))
    status_var.trace_add("write", lambda *_a: row.relayout())
    return row


def add_page_nav_group(flow_row, T, page_label_var, on_prev, on_next, on_goto=None,
                        label_width=16, group_gap=14,
                        prev_key="common.prev_page", next_key="common.next_page",
                        page_count=None):
    """Adds a standard page-navigation cluster (Prev / page label / Next, optionally
    followed by a Page: [entry][Go] jump group) to `flow_row` as ATOMIC sub-frames --
    each inner ttk.Frame packs its own children with plain pack(side="left") and is
    handed to FlowRow.add() as a single item, so FlowRow's own wrap-on-resize (see its
    docstring) only ever breaks BETWEEN whole clusters, never in the middle of one.

    Added item by item (Prev/label/Next/"Page:"/entry/Go as six FlowRow items), FlowRow
    could wrap mid-cluster on a narrow pane (Prev/label/Next on one line,
    "Page:"/entry/Go stranded on the next), which reads as an accidental layout. Used by
    the Prime numbers tab's preview-nav row (btn_row), constellations_hits_tab.py and
    constellations_records_tab.py.

    prev_key/next_key default to the generic "common.prev_page"/"common.next_page"
    strings, but callers navigating real hit-FILE pages (as opposed to the small
    in-memory sub-page within one loaded file page) pass
    "const_records.file_page_prev"/"file_page_next" instead, so the two different
    kinds of pagination a pattern can have stay visually distinguishable ("Previous"
    vs. "Prev file page") rather than reading as duplicate controls.

    page_count (a callable, None while nothing is shown) is the page field's maximum; see
    _build_goto_group.

    Returns (prev_btn, next_btn, goto_entry) -- goto_entry is None when on_goto is not
    given (a file-page nav cluster with no jump-to-page entry, just Prev/Next/label).
    Callers still own page_label_var, prev_btn.configure(state=...), etc. -- this only
    replaces how the widgets are BUILT and GROUPED, not who tracks them.

    Layout order is Prev, Next, THEN the label (not Prev/label/Next) -- the two
    buttons read as one pair, with the "page X / Y" count following them rather than
    splitting them apart."""
    nav_frame = ttk.Frame(flow_row.frame)
    prev_btn = ttk.Button(nav_frame, text=T(prev_key), command=on_prev, state="disabled")
    prev_btn.pack(side="left")
    next_btn = ttk.Button(nav_frame, text=T(next_key), command=on_next, state="disabled")
    next_btn.pack(side="left")
    ttk.Label(nav_frame, textvariable=page_label_var, width=label_width,
              anchor="center").pack(side="left")
    flow_row.add(nav_frame, padx_left=group_gap if flow_row._items else 0)

    goto_entry = None
    if on_goto is not None:
        _goto_frame, goto_entry = _build_goto_group(flow_row.frame, T, on_goto,
                                                    page_label_var, page_count)
        flow_row.add(_goto_frame, padx_left=group_gap)

    return prev_btn, next_btn, goto_entry


def attach_goto_field(entry, T, page_label_var=None, page_count=None):
    """Makes `entry` a page field: 1..page_count() (no maximum while page_count is None or
    returns None), checked again whenever page_label_var, the "Page X / Y" label every new
    page count rewrites, changes. Shared by the pagers that build their own jump group."""
    number_field.attach(entry, T, "field_tip.goto_page", minimum=1, maximum=page_count)
    if page_label_var is not None:
        number_field.follow(page_label_var, entry)


def _build_goto_group(parent, T, on_goto, page_label_var=None, page_count=None):
    """Builds the "Page:"/entry/Go jump-to-page cluster shared by add_page_nav_group
    and add_page_nav_row, so
    the ipady height-matching fix below (entry vs. button, see its own comment) lives in
    exactly one place. Go and Enter refuse a red page field (number_field.refuse_problem)
    before on_goto runs. The page field takes 1..page_count() (no maximum while it returns
    None) and is checked again whenever page_label_var changes, as it does with every new
    page count. Returns (goto_frame, goto_entry); the caller packs/adds
    goto_frame itself, since the two callers place it differently (a FlowRow item vs.
    flush against a plain row's right edge)."""
    goto_frame = ttk.Frame(parent)
    ttk.Label(goto_frame, text=T("common.page_prefix")).pack(side="left")
    goto_entry = ttk.Entry(goto_frame, width=6)
    attach_goto_field(goto_entry, T, page_label_var, page_count)

    def go():
        # A red page field is refused here, so no caller's on_goto sees it.
        if not number_field.refuse_problem([goto_entry], T, T("common.error_dialog_title")):
            on_goto()
    goto_entry.bind("<Return>", lambda _e: go())
    goto_btn = ttk.Button(goto_frame, text=T("common.goto"), command=go)
    # The "clam" theme (see PortalBrowserApp's _apply_theme) gives TButton more
    # vertical padding than TEntry, so side by side they sit at visibly
    # different heights. Pad the entry's own height (ipady) up to the button's
    # actual requested height instead of hardcoding a pixel guess, so the two
    # stay level even if the theme/font/DPI scaling changes later.
    goto_frame.update_idletasks()
    extra = max(0, goto_btn.winfo_reqheight() - goto_entry.winfo_reqheight())
    goto_entry.pack(side="left", padx=(4, 4), ipady=extra // 2)
    goto_btn.pack(side="left")
    return goto_frame, goto_entry


def add_page_nav_row(parent, T, page_label_var, on_prev, on_next, on_goto=None,
                      label_width=16, prev_key="common.prev_page",
                      next_key="common.next_page", page_count=None):
    """Builds ONE full page-nav row -- Prev/Next/label on the LEFT, an optional
    "Page:"/entry/Go jump group flush against the RIGHT edge -- instead of FlowRow's
    left-to-right flow.

    Used where two of these rows stack on top of each other next to a shared tall
    button (Storage's hits_export_btn spanning both) and their jump groups need to
    land at the SAME right edge on both rows for a symmetric look, regardless of how
    much shorter one row's left cluster is than the other's -- FlowRow's flow model
    can't express "flush right".

    Laid out by the coordinator (responsive.py): while the row is narrower than both
    groups side by side, the jump group goes under the left one, at the left edge.
    row_frame.min_width() is the wider of the two groups: the narrowest width at which
    nothing is cut, for a pane minimum (clamp_pane_min_width()).

    page_count: as add_page_nav_group.

    Returns (row_frame, prev_btn, next_btn, goto_entry) -- row_frame is what the
    caller packs into its own parent; goto_entry is None when on_goto is not given."""
    row_frame = ttk.Frame(parent)
    left = ttk.Frame(row_frame)
    prev_btn = ttk.Button(left, text=T(prev_key), command=on_prev, state="disabled")
    prev_btn.pack(side="left")
    next_btn = ttk.Button(left, text=T(next_key), command=on_next, state="disabled")
    next_btn.pack(side="left")
    ttk.Label(left, textvariable=page_label_var, width=label_width,
              anchor="center").pack(side="left")
    left.pack(side="left")

    goto_entry = None
    goto_frame = None
    if on_goto is not None:
        goto_frame, goto_entry = _build_goto_group(row_frame, T, on_goto, page_label_var,
                                                   page_count)
        goto_frame.pack(side="right")

    groups = [g for g in (left, goto_frame) if g is not None]
    row_frame.min_width = lambda: max(g.winfo_reqwidth() for g in groups)

    def layout(width):
        if goto_frame is None:
            return
        side_by_side = width >= left.winfo_reqwidth() + goto_frame.winfo_reqwidth()
        left.pack_configure(side="left" if side_by_side else "top", anchor="w")
        goto_frame.pack_configure(side="right" if side_by_side else "top", anchor="w")

    responsive.coordinator(row_frame).add(
        row_frame, layout, key=lambda: tuple(g.winfo_reqwidth() for g in groups))
    return row_frame, prev_btn, next_btn, goto_entry


def sash_gap(paned):
    """The width the sashes of a horizontal panedwindow take: its width less its panes'
    (0 until the panes are laid out)."""
    panes = [paned.nametowidget(p) for p in paned.panes()]
    if not panes or any(p.winfo_width() <= 1 for p in panes):
        return 0
    return max(0, paned.winfo_width() - sum(p.winfo_width() for p in panes))


def clamp_pane_min_width(paned, pane_widget, min_width):
    """Prevents `pane_widget` (one child of the two-pane horizontal `paned`
    ttk::panedwindow, sash index 0) from ever being dragged narrower than
    `min_width` pixels -- ttk::panedwindow's own pane() only supports a "weight"
    option, not minsize (unlike the classic, unthemed tk.PanedWindow), so there is no
    built-in way to say this directly.

    Used for a detail pane holding add_page_nav_row()s, with their min_width(): below
    it a group of the row would be cut. Used by the Prime numbers and Constellations
    Storage previews.

    Whenever `pane_widget`'s own width changes (a sash drag included, since dragging
    resizes both panes), the sash is clamped back if it would make `pane_widget`
    narrower than `min_width`. The corrective sashpos() call is deferred via
    after_idle rather than issued straight from the <Configure> handler -- calling it
    synchronously, mid-geometry-pass, leaves sashpos() reporting the corrected value
    while the pane's actual on-screen width stays desynced at the too-narrow size
    until a LATER, unrelated redraw;
    deferring to a fresh idle turn lets Tk finish the geometry pass in progress first."""
    def _clamp_sash(max_allowed_sash):
        paned.sashpos(0, max_allowed_sash)

    def _enforce(_event=None):
        total = paned.winfo_width()
        if total <= 1:
            return
        max_allowed_sash = max(0, total - min_width - sash_gap(paned))
        if paned.sashpos(0) > max_allowed_sash:
            paned.after_idle(_clamp_sash, max_allowed_sash)

    pane_widget.bind("<Configure>", _enforce, add="+")
    pane_widget.after_idle(_enforce)


def keep_sash_share(paned, share, min_second_width, *, place=None):
    """Keeps the first pane of the two-pane horizontal `paned` at `share` of its width, the
    second pane never narrower than `min_second_width`, so a resize narrow and back gives
    the starting layout back (ttk weights alone spread each change and lose the start
    once the minimum clamps). A sash drag sets the share from where it is released. Laid
    out by the coordinator (responsive.py) on a width change of `paned`; the sashpos()
    calls run at an idle turn, see clamp_pane_min_width().

    `place` names the sash's layout_const.SASH_SHARES entry, the default share (`share` is
    then ignored): the share set by a drag is saved on release and restored when the sash
    is built again (layout_memory.py), and reset_layout() puts the default back."""
    default = layout_const.SASH_SHARES[place] if place is not None else share
    state = {"share": default}
    if place is not None:
        state["share"] = layout_memory.load_share(layout_memory.sash_key(place), default)

    def sash_for(width):
        return max(0, min(round(state["share"] * width), width - min_second_width))

    def set_sash(width):
        try:
            paned.sashpos(0, sash_for(width))
        except tk.TclError:
            pass

    def layout(width):
        paned.after_idle(set_sash, width)

    def released(_event):
        def take():
            width = paned.winfo_width()
            if width > 1:
                position = min(paned.sashpos(0), width - min_second_width)
                state["share"] = max(0, position) / width
                set_sash(width)
                if place is not None:
                    layout_memory.save(layout_memory.sash_key(place), state["share"],
                                       default)
        paned.after_idle(take)

    paned.bind("<ButtonRelease-1>", released, add="+")
    item = responsive.coordinator(paned).add(paned, layout, key=lambda: state["share"])
    if place is not None:
        paned._layout_sash = _SashReset(paned, state, default, set_sash)
        layout_memory.register(paned._layout_sash)
    return item


class _SashReset:
    """reset_layout() target of a remembered sash (keep_sash_share)."""

    def __init__(self, paned, state, default, set_sash):
        self._paned = paned
        self._state = state
        self._default = default
        self._set_sash = set_sash

    def reset_layout(self):
        self._state["share"] = self._default
        try:
            width = self._paned.winfo_width()
        except tk.TclError:
            return
        if width > 1:
            self._paned.after_idle(self._set_sash, width)


# A scrollbar shown again this soon after being hidden, at the same page size, is a
# show/hide loop (ScrollablePage). Arbitrary: several layout debounces.
LOOP_WINDOW_MS = 4 * responsive.DEBOUNCE_MS

SCROLL_PAD_WIDTH = SCROLL_PAD_WIDTH_DEFAULT
_scroll_pads = weakref.WeakSet()


def set_scroll_pad_width(width):
    """Sets the width (clamped) of every live ScrollPad and the default for pads built
    afterwards."""
    global SCROLL_PAD_WIDTH
    SCROLL_PAD_WIDTH = clamp_scroll_pad_width(width)
    for pad in list(_scroll_pads):
        pad.set_width(SCROLL_PAD_WIDTH)


class ScrollPad:
    """A strip along the right edge of a scrollable page, next to its scrollbar: while the
    pointer is over it the mouse wheel always scrolls the page, whatever self-scrolling
    terminals, lists or tables fill the rest of the page. `scroll(units)` scrolls the
    page by that many canvas units (negative = up). `text` is drawn vertically down the
    strip. The caller packs `.frame` (a Canvas, so the label can be rotated and the
    pointer never enters a child widget, which would fire <Leave> on the strip).

    The wheel reaches it through the app-wide router (route_wheel), which finds the pad
    from the widget under the pointer. attach(widget) gives another widget (the page
    scrollbar next to the strip) the same behavior."""

    def __init__(self, parent, scroll, *, text="", width=None):
        if width is None:
            width = SCROLL_PAD_WIDTH
        self._scroll = scroll
        self.text = text
        style = ttk.Style(parent)
        background = style.lookup("TFrame", "background") or None
        self._foreground = style.lookup("TLabel", "foreground") or "#808080"
        self.frame = tk.Canvas(parent, width=width, highlightthickness=0, borderwidth=1,
                               relief="groove", cursor="sb_v_double_arrow")
        if background:
            self.frame.configure(background=background)
        self.frame.bind("<Configure>", lambda _e: self._draw_label())
        self.frame.wheel_target = self
        self.attached = []
        _scroll_pads.add(self)
        install_wheel_router(self.frame)

    def set_width(self, width):
        """No-op (and drops the pad from the live registry) once its widget or its whole
        Tk application is destroyed."""
        try:
            if self.frame.winfo_exists():
                self.frame.configure(width=width)
                self._draw_label()
                return
        except tk.TclError:
            pass
        _scroll_pads.discard(self)

    def attach(self, widget):
        """The widget's own wheel binding ends the event ("break"): Tk 9 scrollbars also
        scroll on the wheel through their class binding, which would move the page twice."""
        for sequence in _WHEEL_EVENTS:
            widget.bind(sequence, self._wheel_and_stop)
        self.attached.append(widget)

    def _wheel_and_stop(self, event):
        self.wheel(event)
        return "break"

    def _draw_label(self):
        self.frame.delete("label")
        if not self.text:
            return
        width = max(self.frame.winfo_width(), int(self.frame.cget("width")))
        height = max(self.frame.winfo_height(), 1)
        self.frame.create_text(width / 2, height / 2, text=self.text, angle=270,
                               fill=self._foreground, tags="label")

    def wheel(self, event):
        units = wheel_units(event)
        if units:
            self._scroll(units)


_WHEEL_EVENTS = ("<MouseWheel>", "<Button-4>", "<Button-5>")


def wheel_units(event):
    """Canvas units one wheel event scrolls by: 3 per notch, negative = up (Windows/macOS
    delta, X11 Button-4/5)."""
    num = getattr(event, "num", 0)
    if num == 4:
        return -3
    if num == 5:
        return 3
    return int(-3 * (getattr(event, "delta", 0) / 120))


def install_wheel_router(widget):
    """Binds route_wheel app-wide (bind_all) once per Tk application of `widget`. The
    binding stays for the life of the application: which page scrolls is decided per event
    from the widget under the pointer, so no <Enter>/<Leave> sequence can leave the wheel
    unbound or bound to the wrong page."""
    root = widget._root()
    if getattr(root, "_wheel_router_installed", False):
        return
    root._wheel_router_installed = True
    for sequence in _WHEEL_EVENTS:
        widget.bind_all(sequence, route_wheel, add="+")


def _wheel_targets(widget):
    """The ScrollPads and ScrollablePages (wheel_target attributes) on the way from
    `widget` up to its toplevel, innermost first. A Toplevel ends the walk: a dialog built
    with a master inside a page is not part of that page."""
    while widget is not None and not isinstance(widget, str):
        target = getattr(widget, "wheel_target", None)
        if target is not None:
            yield target
        if isinstance(widget, (tk.Toplevel, tk.Tk)):
            return
        widget = getattr(widget, "master", None)


def route_wheel(event):
    """App-wide wheel handler: over a ScrollPad its page scrolls; over a self-scrolling widget or a page's registered exclusion nothing scrolls;
    otherwise the innermost page whose content does not fit scrolls (a nested page that
    fits passes the wheel to the page around it)."""
    try:
        if event_over_own_scroller(event):
            return
        for target in _wheel_targets(getattr(event, "widget", None)):
            if isinstance(target, ScrollPad):
                target.wheel(event)
                return
            if target._over_excluded(event):
                return
            if not target._content_fits():
                target.on_mousewheel(event)
                return
    except tk.TclError:
        pass


# Widgets that scroll themselves on the mouse wheel through their own class bindings.
_SELF_SCROLLING_WIDGETS = (tk.Text, tk.Listbox, ttk.Treeview)
# Fields whose Tk class binding (Tk 8.6 and 9) steps their value on the wheel while enabled.
_WHEEL_VALUE_WIDGETS = (ttk.Spinbox, ttk.Combobox)


def event_over_own_scroller(event):
    """True if a mouse-wheel event happened over (or inside) a widget that scrolls itself,
    e.g. a ScrolledText log, or over an enabled spinbox or drop-down list, whose class
    binding steps its value on the wheel. A page-level wheel handler bound with bind_all also
    fires for wheel events over those widgets and must leave them alone, or the page and
    the widget would move together. event.widget can be a plain string for Tk-internal
    windows (e.g. a combobox popdown) -- never raises."""
    widget = getattr(event, "widget", None)
    if isinstance(widget, _WHEEL_VALUE_WIDGETS):
        return not widget.instate(["disabled"])
    while widget is not None and not isinstance(widget, str):
        if isinstance(widget, _SELF_SCROLLING_WIDGETS):
            return True
        widget = getattr(widget, "master", None)
    return False


_NOTEBOOK_WHEEL_EVENTS = ("<MouseWheel>", "<Shift-MouseWheel>", "<Alt-MouseWheel>",
                          "<Shift-Alt-MouseWheel>", "<TouchpadScroll>", "<Button-4>",
                          "<Button-5>")


def disable_notebook_wheel(root):
    """Removes the TNotebook class bindings with which Tk 9 cycles a notebook's tabs on the
    mouse wheel, for the whole Tk application of `root`. The wheel over a tab strip then
    reaches the page handlers (bind_all) and scrolls the page; tabs change only by click or
    keyboard."""
    for sequence in _NOTEBOOK_WHEEL_EVENTS:
        if sequence in root.bind_class("TNotebook"):
            root.unbind_class("TNotebook", sequence)


class ScrollablePage:
    """A vertically scrollable page: content goes into `.body`, an inner frame placed on a
    canvas. `.frame` (packed into `parent` with fill/expand) holds, left to right, the
    canvas, a ScrollPad and the scrollbar.

    The scrollbar and the pad are shown only while the body's requested height exceeds the
    viewport. While the content fits, the body is stretched to the viewport height, so
    expand=True children (trees, logs) fill the page as with a plain pack layout; while it
    does not, the body keeps its requested height and the page scrolls. Wrapped content is
    laid out for the width with the scrollbar shown (steady_width()), but a layout that
    follows a width change a moment late can still leave the content taller just after the
    page widened, and the two states would alternate for ever: a scrollbar shown again
    within LOOP_WINDOW_MS of being hidden, at the page size it was hidden at (the window
    unchanged), keeps showing while the content is back at the height it was hidden with
    (a loop); any other height hides it.

    The canvas window is a holder frame with no fixed height, packed with a zero-width
    strut as tall as the viewport next to the body: the holder is then always
    max(viewport, content) tall and gets a <Configure> whenever that changes, both on a
    window resize and on content growing past or shrinking below the viewport (a fixed
    window-item height would swallow the content's size requests without any event).
    While a loop holds the scrollbar shown, the strut is 1px, so the holder follows the
    content and its next height change is still seen.

    The scrollregion comes from the holder's requested size, not canvas.bbox("all"), which
    can still hold a stale, larger box mid-reflow. Until the person scrolls, every re-check
    pins the view to the top: Tk does not keep it there across a scrollregion change.
    yscrollincrement is a fixed 20px; Tk's default 0 scrolls by a tenth of the viewport.

    The wheel reaches the page through the app-wide router (route_wheel), which finds the
    page from the widget under the pointer; it is left to self-scrolling widgets
    (event_over_own_scroller) and to subtrees passed to register_exclude()."""

    def __init__(self, parent, *, pad_text=""):
        self.frame = ttk.Frame(parent)
        self.frame.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(self.frame, highlightthickness=0, yscrollincrement=20)
        self.scrollbar = ttk.Scrollbar(self.frame, orient="vertical",
                                       command=self._on_scrollbar)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.pad = ScrollPad(self.frame, self._scroll_units, text=pad_text)
        self.pad.attach(self.scrollbar)
        self.canvas.pack(side="left", fill="both", expand=True)
        self._holder = ttk.Frame(self.canvas)
        self._strut = ttk.Frame(self._holder, width=0, height=1)
        self._strut.pack(side="left", fill="y")
        self.body = ttk.Frame(self._holder)
        self.body.pack(side="left", fill="both", expand=True)
        self.window_item = self.canvas.create_window((0, 0), window=self._holder, anchor="nw")
        self._exclude_roots = []
        self._user_scrolled = False
        self._shown = False
        # (viewport height, page width, content height) the scrollbar was last hidden at,
        # and the one that would hide it again in a show/hide loop (see the class
        # docstring).
        self._hidden_at = None
        self._hidden_time = 0.0
        self._loop_at = None
        self._holder.bind("<Configure>", lambda _e: self._sync())
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.wheel_target = self
        install_wheel_router(self.canvas)

    def register_exclude(self, widget):
        """The wheel over `widget` or any descendant does not scroll the page."""
        self._exclude_roots.append(widget)

    def scrolls(self):
        """True while the content does not fit and the scrollbar is shown."""
        return self._shown

    def steady_width(self):
        """The canvas's width while the scrollbar and the pad are shown. Wrapped content is
        laid out for it (core/wrap_label.py), so showing or hiding them never changes the
        wrap: a wrap following them could settle either narrower and scrolling or wider and
        fitting, depending on the way the window got its size."""
        return max(1, self.frame.winfo_width() - self.scrollbar.winfo_reqwidth()
                   - self.pad.frame.winfo_reqwidth())

    def scroll_to(self, widget):
        """Scrolls so `widget` (anywhere inside body) starts at the top of the view, as far
        as the content reaches; nothing while the content fits."""
        self.canvas.update_idletasks()
        if self._content_fits():
            return
        self._user_scrolled = True
        top = widget.winfo_rooty() - self.body.winfo_rooty()
        self.canvas.yview_moveto(top / self.body.winfo_reqheight())

    def _content_fits(self):
        canvas_h = self.canvas.winfo_height()
        return canvas_h > 1 and self.body.winfo_reqheight() <= canvas_h

    def _set_shown(self, shown):
        if shown == self._shown:
            return
        self._shown = shown
        if shown:
            self.scrollbar.pack(side="right", fill="y", before=self.canvas)
            self.pad.frame.pack(side="right", fill="y", before=self.canvas)
        else:
            self.scrollbar.pack_forget()
            self.pad.frame.pack_forget()
            self._user_scrolled = False

    def _sync(self):
        canvas_h = self.canvas.winfo_height()
        if canvas_h <= 1:
            return
        content_h = self.body.winfo_reqheight()
        fits = content_h <= canvas_h
        # The page's own width does not follow the scrollbar: a show at the size the
        # scrollbar was hidden at comes from the content alone.
        size = (canvas_h, self.frame.winfo_width())
        if not fits and not self._shown:
            # Shown again where it was hidden, a layout's delay after: the next fit at that
            # size is the loop's.
            hidden_at = self._hidden_at
            soon = time.monotonic() - self._hidden_time < LOOP_WINDOW_MS / 1000
            self._loop_at = hidden_at if hidden_at and hidden_at[:2] == size and soon else None
        held = fits and self._shown and self._loop_at == size + (content_h,)
        # Held shown, the holder follows the content (no strut), so a later change of the
        # content's height still gives a <Configure> and a re-check.
        strut_h = 1 if held else canvas_h
        if int(self._strut.cget("height")) != strut_h:
            self._strut.configure(height=strut_h)
        self.canvas.configure(scrollregion=(0, 0, self._holder.winfo_reqwidth(),
                                            max(canvas_h, content_h)))
        if held:
            return
        if fits and self._shown:
            self._hidden_at = size + (content_h,)
            self._hidden_time = time.monotonic()
        self._set_shown(not fits)
        if fits or not self._user_scrolled:
            self.canvas.yview_moveto(0.0)

    def _on_canvas_configure(self, event):
        self.canvas.itemconfigure(self.window_item, width=event.width)
        if int(self._strut.cget("height")) != event.height:
            self._strut.configure(height=event.height)
        # A width change reflows wrapped labels and changes the body's height.
        self.canvas.after_idle(self._sync)

    def _scroll_units(self, units):
        if self._content_fits():
            return
        self._user_scrolled = True
        self.canvas.yview_scroll(units, "units")

    def _on_scrollbar(self, *args):
        if self._content_fits():
            return
        self._user_scrolled = True
        self.canvas.yview(*args)

    def _over_excluded(self, event):
        widget = getattr(event, "widget", None)
        while widget is not None and not isinstance(widget, str):
            if widget in self._exclude_roots:
                return True
            widget = getattr(widget, "master", None)
        return False

    def on_mousewheel(self, event):
        if event_over_own_scroller(event) or self._over_excluded(event):
            return
        units = wheel_units(event)
        if units:
            self._scroll_units(units)


STRIPE_TAG = "stripe"
STRIPE_BACKGROUND = "#f5f5f5"
_striped_trees = weakref.WeakSet()
_STRIPE_BINDTAG = "StripedTreeview"
PAD_TAG = "scroll_pad_row"


def set_stripe_background(color):
    """Sets the stripe color of every live StripedTreeview and the default for trees
    built afterwards."""
    global STRIPE_BACKGROUND
    STRIPE_BACKGROUND = color
    for tree in list(_striped_trees):
        try:
            tree.tag_configure(STRIPE_TAG, background=color)
        except tk.TclError:
            pass  # tree (or its Tk root) already destroyed


def _on_striped_tree_select(event):
    tree = event.widget
    if isinstance(tree, StripedTreeview):
        pads = [i for i in tree.selection() if PAD_TAG in tree.item(i, "tags")]
        if pads:
            tree.selection_remove(pads)


def _on_striped_tree_toggle(event):
    tree = event.widget
    if isinstance(tree, StripedTreeview):
        tree.schedule_restripe()


class StripedTreeview(ttk.Treeview):
    """ttk.Treeview whose every second visible row carries STRIPE_TAG (background
    STRIPE_BACKGROUND), so a row can be followed across many columns of similar numbers.
    Restriped once per idle cycle after any insert/delete/move/detach, item tags or open
    state change, and node open/close. The open/close hook lives on its own bindtag, so a
    caller's tree.bind("<<TreeviewOpen>>", ...) does not replace it. Rows whose own tag
    sets a background (group/stat highlights) are never striped, only counted.
    scroll_to_top(item) makes a visible row the first one in view; for a row in the last
    screenful it adds blank pad rows (PAD_TAG) after the last row, as many as the view needs,
    never striped or selectable, dropped on the next scroll_to_top()."""

    def __init__(self, master=None, **kw):
        super().__init__(master, **kw)
        self._restripe_pending = False
        self.tag_configure(STRIPE_TAG, background=STRIPE_BACKGROUND)
        self.bind_class(_STRIPE_BINDTAG, "<<TreeviewOpen>>", _on_striped_tree_toggle)
        self.bind_class(_STRIPE_BINDTAG, "<<TreeviewClose>>", _on_striped_tree_toggle)
        self.bind_class(_STRIPE_BINDTAG, "<<TreeviewSelect>>", _on_striped_tree_select)
        self.bindtags(self.bindtags() + (_STRIPE_BINDTAG,))
        _striped_trees.add(self)

    def insert(self, parent, index, iid=None, **kw):
        item = super().insert(parent, index, iid, **kw)
        self.schedule_restripe()
        return item

    def delete(self, *items):
        super().delete(*items)
        self.schedule_restripe()

    def detach(self, *items):
        super().detach(*items)
        self.schedule_restripe()

    def move(self, item, parent, index):
        super().move(item, parent, index)
        self.schedule_restripe()

    reattach = move

    def item(self, item, option=None, **kw):
        result = super().item(item, option, **kw)
        if "open" in kw or "tags" in kw:
            self.schedule_restripe()
        return result

    def visible_rows(self):
        """Every row not inside a closed node, in display order; pad rows left out."""
        rows, stack = [], list(reversed(self.get_children("")))
        while stack:
            iid = stack.pop()
            if PAD_TAG in super().item(iid, "tags"):
                continue
            rows.append(iid)
            if super().item(iid, "open"):
                stack.extend(reversed(self.get_children(iid)))
        return rows

    def _view_rows(self, rows):
        """How many whole rows the view shows, from a row in view; None when none is."""
        first = min(len(rows) - 1, int(round(float(self.yview()[0]) * len(rows))))
        for row in rows[first:first + 2]:
            box = self.bbox(row)
            if box:
                return max(1, (self.winfo_height() - box[1]) // box[3])
        return None

    def scroll_to_top(self, item):
        """Scrolls `item` to the top of the view, adding the pad rows a row in the last
        screenful needs. Nothing for an item inside a closed node, a pad row or an item not
        in the tree."""
        rows = self.visible_rows()
        if item not in rows:
            return
        pads = [i for i in self.get_children("") if PAD_TAG in super().item(i, "tags")]
        if pads:
            super().delete(*pads)
        self.update_idletasks()
        index = rows.index(item)
        missing = (self._view_rows(rows) or 0) - (len(rows) - index)
        for _ in range(max(0, missing)):
            super().insert("", "end", tags=(PAD_TAG,))
        self.yview_moveto(index / (len(rows) + max(0, missing)))

    def schedule_restripe(self):
        if not self._restripe_pending:
            self._restripe_pending = True
            self.after_idle(self.restripe)

    def restripe(self):
        self._restripe_pending = False
        if not self.winfo_exists():
            return
        own_background = {}

        def has_own_background(tags):
            for tag in tags:
                if tag != STRIPE_TAG:
                    if tag not in own_background:
                        own_background[tag] = bool(str(self.tag_configure(tag, "background")))
                    if own_background[tag]:
                        return True
            return False

        for index, iid in enumerate(self.visible_rows()):  # pad rows come last, unstriped
            tags = tuple(t for t in super().item(iid, "tags") or () if t != STRIPE_TAG)
            if index % 2 == 1 and not has_own_background(tags):
                tags += (STRIPE_TAG,)
            if tags != tuple(super().item(iid, "tags") or ()):
                super().item(iid, tags=tags)


class RevealFrame(ttk.Frame):
    """A frame that stays unpacked until reveal(True), for content that means nothing
    before a selection (an empty preview list and its page nav). The pack options are
    fixed at construction; reveal(True, before=w) packs it above `w` while `w` is packed
    and at the end of the parent otherwise."""

    def __init__(self, parent, **pack_options):
        super().__init__(parent)
        self._pack_options = pack_options

    @property
    def visible(self):
        return self.winfo_manager() == "pack"

    def reveal(self, visible, before=None):
        if not visible:
            self.pack_forget()
            return
        if self.visible:
            return
        options = dict(self._pack_options)
        if before is not None and before.winfo_manager() == "pack":
            options["before"] = before
        self.pack(**options)
