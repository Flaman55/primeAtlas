"""
pager.py -- the app's one page navigation and its lazy floor tree.

Pager keeps the page shown and the page count of one paged view and drives its nav:
Prev, Next, the "Page X / Y" label, then "Page:", the page field and Go (nav_group as
FlowRow items, nav_row as a row with the jump group flush right). A turn asks the
owner's render(page) to draw the page; the page is clamped to the count first.
ListPager pages a list of values through a listbox. FloorPages is the lazy floor tree:
a floor lists its items on opening, keeps its own page, drops everything on closing,
and the floor clicked or opened last is the one the nav turns.

The nav builders (nav_group, nav_row, attach_goto_field) are module functions too, for
a pager whose widgets are made before its Pager.
"""
import tkinter as tk
from tkinter import ttk

from . import number_field, responsive
from .number_text import plain_number

GOTO_PURPOSE = "field_tip.goto_page"


class Pager:
    """One page navigation. render(page) draws page `page` (0-based); with deferred=True
    the owner marks the page itself once drawn (a worker round trip), otherwise the page
    is marked right after render. reads() lists other fields a page turn reads (a red one
    refuses the turn with the page field, in one error). total is None while nothing is
    shown."""

    def __init__(self, T, render=None, *, label_key="common.page_label", deferred=False,
                 error_key="common.error_dialog_title", reads=None):
        self.T = T
        self._render = render
        self._label_key = label_key
        self._deferred = deferred
        self._error_key = error_key
        self._reads = reads
        self.label = tk.StringVar(value="")
        self.page = 0
        self.total = None
        self.prev_btn = self.next_btn = self.goto_entry = self.goto_button = None

    # --- building -------------------------------------------------------------------

    def nav_group(self, flow_row, *, label_width=16, group_gap=14, goto=True,
                  prev_key="common.prev_page", next_key="common.next_page"):
        """Adds the nav to `flow_row` as two whole items, [Prev Next label] and the jump
        group, so the row wraps only between them."""
        nav = ttk.Frame(flow_row.frame)
        self._buttons(nav, label_width, prev_key, next_key)
        flow_row.add(nav, padx_left=group_gap if flow_row._items else 0)
        if goto:
            frame = self._goto_group(flow_row.frame)
            flow_row.add(frame, padx_left=group_gap)

    def nav_row(self, parent, *, label_width=16, goto=True,
                prev_key="common.prev_page", next_key="common.next_page"):
        """Builds the nav as one row: Prev/Next/label on the left, the jump group flush
        right, or under them at the left edge while the row is narrower than both.
        row.min_width() is the wider group. Returns the row; the caller packs it."""
        row = ttk.Frame(parent)
        left = ttk.Frame(row)
        self._buttons(left, label_width, prev_key, next_key)
        left.pack(side="left")
        goto_frame = None
        if goto:
            goto_frame = self._goto_group(row)
            goto_frame.pack(side="right")
        groups = [g for g in (left, goto_frame) if g is not None]
        row.min_width = lambda: max(g.winfo_reqwidth() for g in groups)

        def layout(width):
            if goto_frame is None:
                return
            side_by_side = width >= left.winfo_reqwidth() + goto_frame.winfo_reqwidth()
            left.pack_configure(side="left" if side_by_side else "top", anchor="w")
            goto_frame.pack_configure(side="right" if side_by_side else "top", anchor="w")

        responsive.coordinator(row).add(
            row, layout, key=lambda: tuple(g.winfo_reqwidth() for g in groups))
        return row

    def _buttons(self, parent, label_width, prev_key, next_key):
        self.prev_btn = ttk.Button(parent, text=self.T(prev_key), command=self.prev,
                                   state="disabled")
        self.prev_btn.pack(side="left")
        self.next_btn = ttk.Button(parent, text=self.T(next_key), command=self.next,
                                   state="disabled")
        self.next_btn.pack(side="left")
        ttk.Label(parent, textvariable=self.label, width=label_width,
                  anchor="center").pack(side="left")

    def _goto_group(self, parent):
        frame, self.goto_entry, self.goto_button = goto_group(
            parent, self.T, lambda: self.goto(), self.label, self.count, self._error_key,
            self._reads)
        return frame

    # --- state ----------------------------------------------------------------------

    def count(self):
        """The page count, None while nothing is shown (the page field's maximum)."""
        return self.total

    def show(self, page, total=None):
        """Shows page `page` (clamped to the count); `total` sets a new page count first.
        Nothing happens while nothing is shown."""
        if total is not None:
            self.total = max(1, total)
        if self.total is None:
            return
        page = max(0, min(page, self.total - 1))
        if self._render is not None:
            self._render(page)
        if not self._deferred:
            self.mark(page)

    def mark(self, page, total=None):
        """Marks page `page` of `total` (default: the current count) as the one on screen:
        the label, Prev/Next at the bounds and the page field's maximum follow."""
        if total is not None:
            self.total = max(1, total)
        self.page = page
        self.refresh()

    def refresh(self):
        """Applies the marked page to the nav again (after disable())."""
        if self.total is None:
            self.clear()
            return
        self.label.set(self.T(self._label_key, page=self.page + 1, total=self.total))
        self._set_state(self.prev_btn, self.page > 0)
        self._set_state(self.next_btn, self.page < self.total - 1)

    def disable(self):
        """Prev and Next off while the owner is busy; refresh() restores them."""
        self._set_state(self.prev_btn, False)
        self._set_state(self.next_btn, False)

    def clear(self):
        """Nothing shown: an empty label, both buttons off, no page field maximum."""
        self.total = None
        self.page = 0
        self.label.set("")
        self.disable()

    @staticmethod
    def _set_state(button, enabled):
        if button is None:
            return
        try:
            button.configure(state="normal" if enabled else "disabled")
        except tk.TclError:
            pass   # the nav's window is closed; the state stays for the next one

    # --- turns ----------------------------------------------------------------------

    def prev(self):
        self._step(-1)

    def next(self):
        self._step(1)

    def _step(self, step):
        if self.total is None:
            return
        if self._reads is not None and number_field.refuse_problem(
                list(self._reads()), self.T, self.T(self._error_key)):
            return
        self.show(self.page + step)

    def goto(self):
        """Shows the page typed in the field; a blank or non-number field does nothing.
        A red field never gets here (goto_group refuses it)."""
        raw = plain_number(self.goto_entry.get()) if self.goto_entry is not None else ""
        if raw.isdigit():
            self.show(int(raw) - 1)


class ListPager(Pager):
    """A Pager over `values`, drawn into `listbox` `page_size` at a time, each value as
    formatter(value)."""

    def __init__(self, T, listbox, page_size, formatter, **kw):
        super().__init__(T, self._draw, **kw)
        self.listbox = listbox
        self.page_size = page_size
        self.formatter = formatter
        self.values = []

    def load(self, values):
        """New values from page 1; none clears the list and the nav."""
        self.values = values
        if not values:
            self.listbox.delete(0, "end")
            self.clear()
            return
        self.show(0, total=-(-len(values) // self.page_size))

    def _draw(self, page):
        self.listbox.delete(0, "end")
        start = page * self.page_size
        for value in self.values[start:start + self.page_size]:
            self.listbox.insert("end", self.formatter(value))


class FloorPages:
    """The lazy floor tree of `tree`: a floor's rows are made when it opens.

    list_items(node) gives the floor's items (an empty list: empty_text is shown);
    render_rows(node, state, items) inserts the rows of one page (state is the floor's
    dict: items, page, total_pages, plus whatever render_rows keeps there);
    forget_rows(items) is told the rows removed; after_rows(node) runs after the rows of
    a floor changed; on_nav(state or None) after the nav changed. page_size None shows a
    floor's items at once, with no pager."""

    def __init__(self, tree, T, page_size, list_items, render_rows, *, empty_text=None,
                 forget_rows=None, after_rows=None, on_nav=None):
        self.tree = tree
        self.T = T
        self.page_size = page_size
        self._list_items = list_items
        self._render_rows = render_rows
        self._empty_text = empty_text
        self._forget_rows = forget_rows
        self._after_rows = after_rows
        self._on_nav = on_nav
        self.state = {}      # floor item -> its dict, None for a floor with no items
        self.active = None   # the floor the nav turns
        self.pager = (Pager(T, self._turn, deferred=True)
                      if page_size is not None else None)

    def open(self, node):
        self.populate(node)
        self.activate(node)

    def populate(self, node):
        """Lists the floor on its first opening; nothing again while it stays open."""
        if node in self.state:
            return
        self._clear_rows(node)
        items = list(self._list_items(node))
        if not items:
            if self._empty_text is not None:
                self.tree.insert(node, "end", text=self._empty_text)
            self.state[node] = None
            self._rows_changed(node)
            return
        size = self.page_size or len(items)
        self.state[node] = {"items": items, "page": 0,
                            "total_pages": -(-len(items) // size)}
        self.show(node, 0)

    def show(self, node, page):
        """Draws page `page` (clamped) of an open floor; the nav follows when the floor is
        the active one."""
        state = self.state.get(node)
        if not state:
            return
        page = max(0, min(page, state["total_pages"] - 1))
        state["page"] = page
        self._clear_rows(node)
        size = self.page_size or len(state["items"])
        self._render_rows(node, state, state["items"][page * size:(page + 1) * size])
        self._rows_changed(node)
        if node == self.active:
            self._refresh_nav()

    def close(self, node):
        """Drops a floor's state and rows back to the loading placeholder."""
        if node not in self.state:
            return
        del self.state[node]
        self._clear_rows(node)
        self.tree.insert(node, "end", text=self.T("common.loading"))
        self._rows_changed(node)
        if self.active == node:
            self.active = None
            self._refresh_nav()

    def activate(self, node):
        self.active = node
        self._refresh_nav()

    def reset(self):
        """The tree was rebuilt: no floor is open."""
        self.state = {}
        self.active = None
        self._refresh_nav()

    def turn(self, node, step):
        """Makes `node` the active floor and turns its page by `step`."""
        state = self.state.get(node)
        if not state:
            return
        self.activate(node)
        self.show(node, state["page"] + step)

    def _turn(self, page):
        self.show(self.active, page)

    def _refresh_nav(self):
        state = self.state.get(self.active) if self.active is not None else None
        if self.pager is not None:
            if state:
                self.pager.mark(state["page"], state["total_pages"])
            else:
                self.pager.clear()
        if self._on_nav is not None:
            self._on_nav(state or None)

    def _clear_rows(self, node):
        children = self.tree.get_children(node)
        if self._forget_rows is not None:
            self._forget_rows(children)
        self.tree.delete(*children)

    def _rows_changed(self, node):
        if self._after_rows is not None:
            self._after_rows(node)


def attach_goto_field(entry, T, page_label_var=None, page_count=None):
    """Makes `entry` a page field: 1..page_count() (no maximum while page_count is None or
    returns None), checked again whenever page_label_var, the "Page X / Y" label every new
    page count rewrites, changes."""
    number_field.attach(entry, T, GOTO_PURPOSE, minimum=1, maximum=page_count)
    if page_label_var is not None:
        number_field.follow(page_label_var, entry)


def goto_group(parent, T, on_goto, page_label_var=None, page_count=None,
               error_key="common.error_dialog_title", reads=None):
    """The "Page:"/field/Go cluster. Go and Enter refuse a red page field, or a red field
    of reads() (number_field.refuse_problem), before on_goto runs. Returns (frame, entry,
    button); the caller places the frame."""
    frame = ttk.Frame(parent)
    ttk.Label(frame, text=T("common.page_prefix")).pack(side="left")
    entry = ttk.Entry(frame, width=6)
    attach_goto_field(entry, T, page_label_var, page_count)

    def go():
        fields = [entry] + (list(reads()) if reads is not None else [])
        if not number_field.refuse_problem(fields, T, T(error_key)):
            on_goto()
    entry.bind("<Return>", lambda _e: go())
    button = ttk.Button(frame, text=T("common.goto"), command=go)
    # The "clam" theme pads TButton higher than TEntry; the entry's ipady makes up the
    # button's requested height so the two stay level at any theme, font or DPI.
    frame.update_idletasks()
    extra = max(0, button.winfo_reqheight() - entry.winfo_reqheight())
    entry.pack(side="left", padx=(4, 4), ipady=extra // 2)
    button.pack(side="left")
    return frame, entry, button
