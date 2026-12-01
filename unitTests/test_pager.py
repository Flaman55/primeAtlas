"""core/pager.py: the one page navigation (Pager, ListPager) and the lazy floor tree
(FloorPages) every paged view of the app is built on.

Criteria:
  1. The nav reads the same everywhere: Prev, Next, the "Page X / Y" label, then
     "Page:", the field and Go -- as a FlowRow group (nav_group) or a row with the jump
     group flush right (nav_row).
  2. Prev is disabled on the first page, Next on the last; a call past either end shows
     the nearest page, raises nothing; two Next clicks move two pages, never past the end.
  3. Go / Enter: 1..Y shows that page; a red field (0, Y+1, more) is refused with an error
     dialog and the page stays; a blank or non-number field does nothing; the current page
     is drawn again unchanged.
  4. Nothing shown: an empty label, both buttons disabled, no maximum in the page field.
  5. New data starts at page 1; the label and the page field's maximum follow the new
     page count.
  6. Opening a floor lists it (once), makes it the active floor and shows page 1; a floor
     with nothing to list shows its text and an empty nav.
  7. Closing a floor drops its state and rows back to the loading placeholder; the nav
     clears if it was active; other open floors keep their pages; reopening lists again
     and starts at page 1.
  8. Activating another open floor shows its own page in the nav; each floor keeps its
     page while the other is active.
  9. Turning the page of a floor that is not the active one leaves the nav alone.
Windows, real display:
    python unitTests/test_pager.py
"""
from pathlib import Path
import sys
import tkinter as tk
from tkinter import messagebox, ttk
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "prime_sieve"), str(ROOT / "constellation")]

from primeatlas.core import pager  # noqa: E402
from primeatlas.core.widgets import FlowRow  # noqa: E402

_TEXTS = {"common.page_label": "Page {page} / {total}",
          "const_records.file_page_label": "File page {page} / {total}",
          "common.page_prefix": "Page:", "common.goto": "Go",
          "common.prev_page": "Prev", "common.next_page": "Next",
          "common.loading": "(loading...)", "none": "(no files)"}


def T(key, **kw):
    return _TEXTS.get(key, key).format(**kw)


class _Base(unittest.TestCase):

    def setUp(self):
        self.root = tk.Tk()
        self.root.geometry("700x400+40+40")
        self.errors = []
        self._showerror = messagebox.showerror
        messagebox.showerror = lambda *a, **k: self.errors.append(a)
        self.drawn = []

    def tearDown(self):
        messagebox.showerror = self._showerror
        self.pump()
        self.root.destroy()

    def pump(self):
        self.root.update_idletasks()
        self.root.update()

    def make(self, **kw):
        row = FlowRow(self.root)
        row.frame.pack(fill="x")
        p = pager.Pager(T, self.drawn.append, **kw)
        p.nav_group(row)
        self.pump()
        return p

    def enabled(self, button):
        return not button.instate(["disabled"])

    def go(self, p, text, enter=False):
        p.goto_entry.delete(0, "end")
        p.goto_entry.insert(0, text)
        if enter:
            p.goto_entry.focus_force()
            self.pump()
            p.goto_entry.event_generate("<Return>")
        else:
            p.goto_button.invoke()
        self.pump()


class Nav(_Base):

    def test_group_order(self):
        p = self.make()
        texts = []
        for group in (p.prev_btn.master, p.goto_entry.master):
            for w in group.pack_slaves():
                texts.append(w.cget("text") if not isinstance(w, ttk.Entry) else "[entry]")
        self.assertEqual(texts[:2], ["Prev", "Next"])
        self.assertEqual(texts[3:], ["Page:", "[entry]", "Go"])
        label = p.prev_btn.master.pack_slaves()[2]
        self.assertEqual(str(label.cget("textvariable")), str(p.label))

    def test_row_order_and_flush_right(self):
        p = pager.Pager(T, self.drawn.append)
        row = p.nav_row(self.root)
        row.pack(fill="x")
        self.pump()
        left = p.prev_btn.master
        self.assertEqual([w.cget("text") for w in left.pack_slaves()[:2]], ["Prev", "Next"])
        self.assertTrue(callable(row.min_width))

    def test_without_goto(self):
        row = FlowRow(self.root)
        p = pager.Pager(T, self.drawn.append)
        p.nav_group(row, goto=False)
        self.assertIsNone(p.goto_entry)


class Turns(_Base):

    def test_bounds_and_buttons(self):
        p = self.make()
        p.show(0, total=3)
        self.assertEqual(self.drawn, [0])
        self.assertEqual(p.label.get(), "Page 1 / 3")
        self.assertFalse(self.enabled(p.prev_btn))
        self.assertTrue(self.enabled(p.next_btn))
        p.next_btn.invoke()
        p.next_btn.invoke()
        self.assertEqual(self.drawn, [0, 1, 2])
        self.assertEqual(p.label.get(), "Page 3 / 3")
        self.assertTrue(self.enabled(p.prev_btn))
        self.assertFalse(self.enabled(p.next_btn))

    def test_past_either_end_shows_nearest(self):
        p = self.make()
        p.show(0, total=2)
        p.prev()
        self.assertEqual((p.page, self.drawn[-1]), (0, 0))
        p.show(7)
        self.assertEqual((p.page, self.drawn[-1]), (1, 1))
        p.next()
        p.next()
        self.assertEqual(p.page, 1)
        p.show(-5)
        self.assertEqual(p.page, 0)

    def test_nothing_shown_turns_nothing(self):
        p = self.make()
        p.next()
        p.prev()
        p.show(3)
        self.assertEqual(self.drawn, [])
        self.assertEqual(p.label.get(), "")
        self.assertIsNone(p.count())

    def test_clear(self):
        p = self.make()
        p.show(1, total=4)
        p.clear()
        self.assertEqual(p.label.get(), "")
        self.assertFalse(self.enabled(p.prev_btn))
        self.assertFalse(self.enabled(p.next_btn))
        self.assertIsNone(p.count())
        self.go(p, "9")
        self.assertEqual(self.errors, [], "no maximum while nothing is shown")

    def test_new_data_starts_at_page_one(self):
        p = self.make()
        p.show(2, total=5)
        p.show(0, total=8)
        self.assertEqual(p.label.get(), "Page 1 / 8")
        self.assertEqual(p.count(), 8)
        self.go(p, "8")
        self.assertEqual(self.errors, [])
        self.assertEqual(p.page, 7)

    def test_label_key(self):
        p = self.make(label_key="const_records.file_page_label")
        p.show(0, total=2)
        self.assertEqual(p.label.get(), "File page 1 / 2")

    def test_deferred_marks_when_drawn(self):
        p = self.make(deferred=True)
        p.mark(0, 4)
        p.next()
        self.assertEqual(self.drawn, [1])
        self.assertEqual(p.label.get(), "Page 1 / 4", "the owner marks once drawn")
        p.mark(1, 4)
        self.assertEqual(p.label.get(), "Page 2 / 4")
        p.disable()
        self.assertFalse(self.enabled(p.prev_btn) or self.enabled(p.next_btn))
        p.refresh()
        self.assertTrue(self.enabled(p.prev_btn) and self.enabled(p.next_btn))

    def test_turn_refused_by_a_field_it_reads(self):
        from primeatlas.core import number_field
        field = ttk.Entry(self.root)
        number_field.attach(field, T, "field_tip.goto_page", minimum=4)
        p = self.make(reads=lambda: [field])
        p.show(1, total=3)
        field.insert(0, "2")
        field.number_field.refresh(at_once=True)
        for turn in (p.prev, p.next, lambda: self.go(p, "3")):
            turn()
            self.assertEqual(p.page, 1)
        self.assertEqual(len(self.errors), 3, "one error per refused turn")
        field.delete(0, "end")
        field.insert(0, "5")
        field.number_field.refresh(at_once=True)
        p.next()
        self.go(p, "1")
        self.assertEqual((p.page, len(self.errors)), (0, 3))

    def test_destroyed_nav_raises_nothing(self):
        top = tk.Toplevel(self.root)
        row = FlowRow(top)
        p = pager.Pager(T, self.drawn.append)
        p.nav_group(row)
        p.show(0, total=3)
        top.destroy()
        p.mark(1, 3)
        p.refresh()
        p.disable()
        p.clear()


class Goto(_Base):

    def test_range_refusal_and_noise(self):
        p = self.make()
        p.show(0, total=5)
        self.go(p, "3")
        self.assertEqual(p.page, 2)
        for bad in ("0", "6", "1000"):
            self.go(p, bad)
            self.assertEqual(p.page, 2, bad)
        self.assertEqual(len(self.errors), 3)
        drawn = len(self.drawn)
        for noise in ("", "abc"):
            self.go(p, noise)
        self.assertEqual(len(self.drawn), drawn, "blank / text does nothing")
        self.go(p, "3")
        self.assertEqual((p.page, self.drawn[-1]), (2, 2), "current page drawn again")

    def test_enter_like_go(self):
        p = self.make()
        p.show(0, total=5)
        self.go(p, "4", enter=True)
        self.assertEqual(p.page, 3)
        self.go(p, "6", enter=True)
        self.assertEqual((p.page, len(self.errors)), (3, 1))


class List(_Base):

    def test_load_turn_and_empty(self):
        box = tk.Listbox(self.root)
        p = pager.ListPager(T, box, 2, str)
        p.load([1, 2, 3, 4, 5])
        self.assertEqual(box.get(0, "end"), ("1", "2"))
        self.assertEqual(p.label.get(), "Page 1 / 3")
        p.next()
        self.assertEqual(box.get(0, "end"), ("3", "4"))
        p.load([7])
        self.assertEqual((p.page, box.get(0, "end"), p.label.get()), (0, ("7",), "Page 1 / 1"))
        p.load([])
        self.assertEqual((box.get(0, "end"), p.label.get(), p.count()), ((), "", None))


class Floors(_Base):

    def setUp(self):
        super().setUp()
        self.tree = ttk.Treeview(self.root)
        self.tree.pack()
        self.listed = []
        self.forgotten = []
        self.items = {"a": list(range(5)), "b": list(range(3)), "e": []}
        self.nav_states = []
        row = FlowRow(self.root)
        self.floors = pager.FloorPages(
            self.tree, T, 2, self._list, self._render, empty_text=T("none"),
            forget_rows=self.forgotten.extend, on_nav=self.nav_states.append)
        self.floors.pager.nav_group(row)
        self.nodes = {}
        for name in self.items:
            node = self.tree.insert("", "end", text=name)
            self.tree.insert(node, "end", text=T("common.loading"))
            self.nodes[name] = node

    def _list(self, node):
        name = self.tree.item(node, "text")
        self.listed.append(name)
        return self.items[name]

    def _render(self, node, state, items):
        for i in items:
            self.tree.insert(node, "end", text=f"row {i}")

    def rows(self, name):
        return [self.tree.item(c, "text") for c in self.tree.get_children(self.nodes[name])]

    def test_open_lists_once(self):
        a = self.nodes["a"]
        self.floors.open(a)
        self.floors.open(a)
        self.assertEqual(self.listed, ["a"])
        self.assertEqual(self.floors.active, a)
        self.assertEqual(self.rows("a"), ["row 0", "row 1"])
        self.assertEqual(self.floors.pager.label.get(), "Page 1 / 3")
        self.assertEqual(self.nav_states[-1]["page"], 0)

    def test_empty_floor(self):
        self.floors.open(self.nodes["e"])
        self.assertEqual(self.rows("e"), ["(no files)"])
        self.assertEqual(self.floors.pager.label.get(), "")
        self.assertIsNone(self.floors.pager.count())
        self.assertIsNone(self.nav_states[-1])

    def test_close_drops_and_reopen_starts_over(self):
        a, b = self.nodes["a"], self.nodes["b"]
        self.floors.open(b)
        self.floors.pager.next()
        self.floors.open(a)
        self.floors.pager.next()
        shown = list(self.tree.get_children(a))
        self.floors.close(a)
        self.assertNotIn(a, self.floors.state)
        self.assertEqual(self.rows("a"), ["(loading...)"])
        for item in shown:
            self.assertIn(item, self.forgotten)
        self.assertIsNone(self.floors.active)
        self.assertEqual(self.floors.pager.label.get(), "")
        self.assertEqual(self.floors.state[b]["page"], 1, "other floor keeps its page")
        self.floors.open(a)
        self.assertEqual(self.listed.count("a"), 2)
        self.assertEqual(self.floors.state[a]["page"], 0)

    def test_close_inactive_keeps_nav(self):
        a, b = self.nodes["a"], self.nodes["b"]
        self.floors.open(a)
        self.floors.open(b)
        self.floors.close(a)
        self.assertEqual(self.floors.active, b)
        self.assertEqual(self.floors.pager.label.get(), "Page 1 / 2")
        self.floors.close(self.nodes["e"])   # never opened: nothing happens
        self.assertEqual(self.rows("e"), ["(loading...)"])

    def test_switch_keeps_each_page(self):
        a, b = self.nodes["a"], self.nodes["b"]
        self.floors.open(a)
        self.floors.pager.show(2)
        self.floors.open(b)
        self.assertEqual(self.floors.pager.label.get(), "Page 1 / 2")
        self.floors.activate(a)
        self.assertEqual(self.floors.pager.label.get(), "Page 3 / 3")
        self.assertEqual(self.rows("a"), ["row 4"])
        self.floors.activate(b)
        self.assertEqual(self.floors.pager.label.get(), "Page 1 / 2")

    def test_inactive_turn_leaves_nav(self):
        a, b = self.nodes["a"], self.nodes["b"]
        self.floors.open(a)
        self.floors.open(b)
        self.floors.show(a, 1)
        self.assertEqual(self.rows("a"), ["row 2", "row 3"])
        self.assertEqual(self.floors.pager.label.get(), "Page 1 / 2")

    def test_reset(self):
        self.floors.open(self.nodes["a"])
        self.floors.reset()
        self.assertEqual((self.floors.state, self.floors.active), ({}, None))
        self.assertEqual(self.floors.pager.label.get(), "")

    def test_unpaged_floor_shows_all(self):
        floors = pager.FloorPages(self.tree, T, None, self._list, self._render)
        self.assertIsNone(floors.pager)
        floors.open(self.nodes["a"])
        self.assertEqual(len(self.rows("a")), 5)
        floors.close(self.nodes["a"])
        self.assertEqual(self.rows("a"), ["(loading...)"])


if __name__ == "__main__":
    unittest.main()
