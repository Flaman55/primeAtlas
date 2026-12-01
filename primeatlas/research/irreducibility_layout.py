"""
irreducibility_layout.py -- block layouts for Research -> Irreducibility, on the value side:
the input of a number into block representation, the ranges W of a layout, fitting a layout
to a number and the parameter sweep. These form lcm values and the number itself, so they
stay outside irreducibility_residues.py.

A layout has blocks D (consecutive moduli from a start, `count` blocks of `size` moduli) and
quotient blocks K built the same way. W(D) is the lcm of the moduli of D, W(K) that of K and
W the lcm of all of them: every number below W has exactly one block representation.
Every lcm is taken block by block and then pairwise in a tree, so the large values meet only
near the top; a number is reduced modulo each block's lcm before its members.
"""
import math

from ..core import number_format

MAX_FIT_BLOCKS = 80
"""fit_for adds at most this many blocks D; arbitrary."""

MAX_FIT_QUOT_BLOCKS = 150
"""fit_for adds at most this many quotient blocks K; arbitrary, at most the block count
maximum of irreducibility_numbers."""

PARAMS = ("ds", "dz", "dc", "ks", "kz", "kc")
"""Layout parameters: start, block size and block count of D, then of K."""

SWEEP_STEPS = (-3, -2, -1, 0, 1, 2, 3)


def blocks(start, size, count):
    """count blocks of size consecutive moduli from start."""
    return [[start + i * size + j for j in range(size)] for i in range(count)]


def lcm_all(xs):
    """The lcm of xs, pairwise in a tree."""
    xs = list(xs)
    if not xs:
        return 1
    while len(xs) > 1:
        xs = [math.lcm(*xs[i:i + 2]) for i in range(0, len(xs), 2)]
    return xs[0]


def _flat(bs):
    return [m for b in bs for m in b]


def _span(bs):
    """W of a list of blocks: the lcm of the blocks' lcms."""
    return lcm_all([lcm_all(b) for b in bs])


def layout_of(params):
    """(D, K) of a parameter dict with the keys of PARAMS."""
    return (blocks(params["ds"], params["dz"], params["dc"]),
            blocks(params["ks"], params["kz"], params["kc"]))


def block_rep_of(n, D, K):
    """The block representation of n: member residues of n on D, and of n // W(D) on K."""
    k, r = divmod(n, _span(D))
    return {"blocks": D, "residues": _block_residues(r, D),
            "quot_blocks": K, "quot_residues": _block_residues(k, K)}


def _block_residues(n, bs):
    out = []
    for b in bs:
        nb = n % lcm_all(b)
        out.append([nb % m for m in b])
    return out


def capacity(D, K):
    """W: the lcm of all moduli of D and K (never above W(D) * W(K))."""
    return math.lcm(_span(D), _span(K))


def ranges(D, K):
    """W(D), W(K), W, the nominal W(D) * W(K) and the largest block modulus."""
    lcms_d, lcms_k = [lcm_all(b) for b in D], [lcm_all(b) for b in K]
    w_d, w_k = lcm_all(lcms_d), lcm_all(lcms_k)
    return {"w_blocks": w_d, "w_quot": w_k, "w": math.lcm(w_d, w_k), "nominal": w_d * w_k,
            "max_block": max(lcms_d + lcms_k, default=0)}


def fit_for(n, zD, zK, startD=2):
    """A layout for n: blocks D of size zD from startD until W(D) > isqrt(n), then quotient
    blocks K of size zK right after D until W > n."""
    root = math.isqrt(n)
    dc = 1
    w = lcm_all(blocks(startD, zD, 1)[0])
    while dc < MAX_FIT_BLOCKS and w <= root:
        w = math.lcm(w, lcm_all(blocks(startD + zD * dc, zD, 1)[0]))
        dc += 1
    D = blocks(startD, zD, dc)
    ks = startD + zD * dc
    kc = 1
    w = math.lcm(w, lcm_all(blocks(ks, zK, 1)[0]))
    while kc < MAX_FIT_QUOT_BLOCKS and w <= n:
        w = math.lcm(w, lcm_all(blocks(ks + zK * kc, zK, 1)[0]))
        kc += 1
    return {"ds": startD, "dz": zD, "dc": dc, "ks": ks, "kz": zK, "kc": kc,
            "D": D, "K": blocks(ks, zK, kc)}


def digit_count(w):
    """Digits of the largest number below w."""
    return len(str(max(w - 1, 0)))


def fmt_big(n):
    """n with grouped digits up to 15 digits, else as m.mmm·10^e with a truncated mantissa,
    both in the app's number notation."""
    t = str(n)
    if len(t) <= 15:
        return number_format.whole(n)
    return f"{number_format.decimal(int(t[:4]) / 1000, 3)}·10^{len(t) - 1}"


def sweep(params):
    """One row per parameter: W for the parameter changed by each of SWEEP_STEPS. A cell is
    None below the minimum (start 2, size and count 1), else {value, delta, w, digits, up,
    down, ratio}: up / down when W grows / shrinks against the current W, ratio the integer
    quotient of the larger by the smaller. A block's lcm and a list's W are computed once
    and shared by the cells that hold them."""
    block_lcms, spans = {}, {}

    def span(start, size, count):
        if (start, size, count) not in spans:
            for i in range(count):
                b = (start + i * size, size)
                if b not in block_lcms:
                    block_lcms[b] = lcm_all(range(b[0], b[0] + size))
            spans[start, size, count] = lcm_all(
                [block_lcms[start + i * size, size] for i in range(count)])
        return spans[start, size, count]

    def w_of(q):
        return math.lcm(span(q["ds"], q["dz"], q["dc"]), span(q["ks"], q["kz"], q["kc"]))

    base = w_of(params)
    rows = []
    for key in PARAMS:
        lo = 2 if key in ("ds", "ks") else 1
        cells = []
        for d in SWEEP_STEPS:
            q = dict(params, **{key: params[key] + d})
            if q[key] < lo:
                cells.append(None)
                continue
            w = w_of(q)
            cells.append({"value": q[key], "delta": d, "w": w, "digits": digit_count(w),
                          "up": w > base, "down": w < base,
                          "ratio": w // base if w > base else base // w})
        rows.append({"key": key, "cells": cells})
    return rows
