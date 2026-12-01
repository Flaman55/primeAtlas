"""
irreducibility_numbers.py -- the numbers A and B of Research -> Irreducibility and their block
layouts, shared by the Comparison, Ranges, Arithmetic and Primality sub-tabs (Primality uses
A): one StringVar per field (remembered), parsing and validation, Fit to number (or to a
larger target), and the text describing a layout's ranges.
"""
import tkinter as tk

from ..core.number_text import plain_number
from ..core.ui_state import remember
from . import irreducibility_layout as layout

SIDES = ("A", "B")

DEFAULTS = {
    "A": ("12345678", dict(ds=2, dz=3, dc=3, ks=11, kz=3, kc=3)),
    "B": ("12345679", dict(ds=2, dz=4, dc=2, ks=13, kz=3, kc=3)),
}

LAYOUT_MINIMA = dict(ds=2, dz=1, dc=1, ks=2, kz=1, kc=1)
"""Lowest accepted value of each layout parameter: blocks start at modulus 2, a block holds
at least one modulus and a layout at least one block."""

MAX_START = 10 ** 6
"""Largest accepted first modulus of D or K; arbitrary."""

MAX_SIZE = 50
"""Largest accepted block size; arbitrary."""

MAX_COUNT = 150
"""Largest accepted block count: with MAX_START and MAX_SIZE it keeps every computation of
the Comparison, Ranges and Arithmetic sub-tabs within about 1.5 s (D and K disjoint, the
slowest case); Fit to number stays within it."""

LAYOUT_MAXIMA = dict(ds=MAX_START, dz=MAX_SIZE, dc=MAX_COUNT, ks=MAX_START, kz=MAX_SIZE,
                     kc=MAX_COUNT)
"""Highest accepted value of each layout parameter."""

BLOCK_MEMBERS_SHOWN = 5
"""A block of more moduli is written as the range {first…last}; arbitrary."""

BLOCKS_SHOWN = 8
"""A list of more blocks is written as its first FIRST_BLOCKS and last LAST_BLOCKS blocks
and the count, which keeps a wrapped label short (Tk lays out a long one for seconds);
arbitrary."""

FIRST_BLOCKS = 3
LAST_BLOCKS = 2


def parse_params(values):
    """Layout parameters from a dict of strings: ints from LAYOUT_MINIMA to LAYOUT_MAXIMA.
    Raises ValueError."""
    out = {}
    for key in layout.PARAMS:
        v = int(plain_number(str(values[key])))
        if not LAYOUT_MINIMA[key] <= v <= LAYOUT_MAXIMA[key]:
            raise ValueError(key)
        out[key] = v
    return out


def parse_number(text):
    """A whole number >= 0 from text. Raises ValueError."""
    t = plain_number(text)
    if not t.isdigit():
        raise ValueError("number")
    return int(t)


class IrreducibilityNumbers:
    def __init__(self, master):
        self._numbers = {}
        self._layouts = {}
        for side in SIDES:
            number, params = DEFAULTS[side]
            var = tk.StringVar(master=master, value=number)
            remember(f"research.irreducibility.number_{side.lower()}", var)
            self._numbers[side] = var
            self._layouts[side] = {}
            for key in layout.PARAMS:
                lv = tk.StringVar(master=master, value=str(params[key]))
                remember(f"research.irreducibility.layout_{side.lower()}_{key}", lv)
                self._layouts[side][key] = lv

    def number_var(self, side):
        return self._numbers[side]

    def layout_var(self, side, key):
        return self._layouts[side][key]

    def on_change(self, callback):
        """Calls callback(side) whenever a field of that side changes."""
        for side in SIDES:
            for var in [self._numbers[side], *self._layouts[side].values()]:
                var.trace_add("write", lambda *_a, s=side: callback(s))

    def number(self, side):
        return parse_number(self._numbers[side].get())

    def params(self, side):
        return parse_params({k: v.get() for k, v in self._layouts[side].items()})

    def layout(self, side):
        """(D, K) of the side's layout. Raises ValueError."""
        return layout.layout_of(self.params(side))

    def set_params(self, side, params):
        for key in layout.PARAMS:
            self._layouts[side][key].set(str(params[key]))

    def fit(self, side, target=None):
        """Sets the side's layout to fit_for(target, by default its number), keeping its block
        sizes when they are valid (else 3). Raises ValueError for an invalid number."""
        n = self.number(side) if target is None else target

        def size(key):
            try:
                v = int(plain_number(self._layouts[side][key].get()))
            except ValueError:
                return 3
            return v if 1 <= v <= MAX_SIZE else 3
        self.set_params(side, layout.fit_for(n, size("dz"), size("kz")))


def layout_info(T, D, K, n=None):
    """The lines describing a layout: W(D), W(K), W with its digits, the redundancy of K, and
    a warning when n does not fit."""
    r = layout.ranges(D, K)
    f = layout.fmt_big
    lines = [T("research_irreducibility.ranges_line", w_blocks=f(r["w_blocks"]),
               w_quot=f(r["w_quot"])),
             T("research_irreducibility.capacity_line", w=f(r["w"]),
               digits=layout.digit_count(r["w"]))]
    if r["nominal"] > r["w"]:
        lines.append(T("research_irreducibility.redundant_line",
                       ratio=f(r["nominal"] // r["w"])))
    if n is not None and n >= r["w"]:
        lines.append(T("research_irreducibility.does_not_fit"))
    return "\n".join(lines)


def blocks_text(D, K, T):
    """'D: {2,3,4} {5,6,7} · K: {11,12,13}' for a layout, shortened past BLOCK_MEMBERS_SHOWN
    and BLOCKS_SHOWN: 'D: {2…7} {8…13} {14…19} … {50…55} {56…61} (10 blocks)'."""
    def block(b):
        if len(b) > BLOCK_MEMBERS_SHOWN:
            return "{" + f"{b[0]}…{b[-1]}" + "}"
        return "{" + ",".join(map(str, b)) + "}"

    def blocks_of(bs):
        if len(bs) <= BLOCKS_SHOWN:
            return " ".join(map(block, bs))
        return " ".join([*map(block, bs[:FIRST_BLOCKS]), "…", *map(block, bs[-LAST_BLOCKS:]),
                         "(" + T("research_irreducibility.blocks_count", count=len(bs)) + ")"])
    return T("research_irreducibility.blocks_line", blocks=blocks_of(D), quot=blocks_of(K))
