"""
test_irreducibility_speed.py -- the time budget of Research -> Irreducibility at the field
maxima and the results of its residue arithmetic.

At the layout maxima of irreducibility_numbers.py (MAX_START, MAX_SIZE, MAX_COUNT for D and
for K) every computation of Comparison, Ranges and Arithmetic aims at BUDGET seconds and passes
up to LIMIT (twice the budget, for the machine's noise); the info line of a layout aims at
INFO_BUDGET for each of the views refreshed by a keystroke, and one isPrimeRes step at
STEP_BUDGET. The worst layout has D and K disjoint, every modulus near MAX_START. Results equal
plain integer arithmetic and the Lean-mirroring definitions (digit_step folded, math.lcm one
by one) on random layouts: minimal, each maximum alone, all maxima, D = K and D, K disjoint.
Fit to number never builds a layout the fields refuse. The block description stays short at
any layout: a block of more than BLOCK_MEMBERS_SHOWN moduli as a range, a list of more than
BLOCKS_SHOWN blocks as its first and last blocks with the count.

Usage:
    python unitTests/test_irreducibility_speed.py
"""
import math
import os
import random
import sys
import time

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_SCRIPT_DIR)
sys.path.insert(0, _REPO_ROOT)
sys.path.insert(0, os.path.join(_REPO_ROOT, "prime_sieve"))

from primeatlas.research import irreducibility_layout as layout
from primeatlas.research import irreducibility_numbers as numbers
from primeatlas.research import irreducibility_ops as ops
from primeatlas.research import irreducibility_residues as res

sys.stdout.reconfigure(errors="backslashreplace")

BUDGET = 1.5
LIMIT = 2 * BUDGET
INFO_BUDGET = 0.15
STEP_BUDGET = 0.5

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
        print(f"FAIL: {message}")
    else:
        print(f"ok:   {message}")


def _timed(action):
    t = time.perf_counter()
    out = action()
    return out, time.perf_counter() - t


def _max_params():
    """All maxima, D and K disjoint: D ends where K starts at MAX_START."""
    size, count = numbers.MAX_SIZE, numbers.MAX_COUNT
    return dict(ds=numbers.MAX_START - size * count, dz=size, dc=count,
                ks=numbers.MAX_START, kz=size, kc=count)


def _fold_digit_step(moduli, residues):
    """toMixedRadix as Lean defines it: digitStep folded over the moduli."""
    acc = []
    for m, s in zip(moduli, residues):
        dr = res.digit_step(acc, m, s)
        if dr is None:
            return None
        acc.append(dr)
    return acc


def test_maxima():
    """D2: the approved maxima, and parse_params refuses one past each."""
    check(numbers.MAX_COUNT == 150, f"block count maximum 150 (got {numbers.MAX_COUNT})")
    check(layout.MAX_FIT_QUOT_BLOCKS <= numbers.MAX_COUNT
          and layout.MAX_FIT_BLOCKS <= numbers.MAX_COUNT,
          f"Fit adds at most {layout.MAX_FIT_BLOCKS} / {layout.MAX_FIT_QUOT_BLOCKS} blocks, "
          f"within the count maximum {numbers.MAX_COUNT}")
    top = _max_params()
    check(numbers.parse_params({k: str(v) for k, v in top.items()}) == top,
          "the layout at all maxima is accepted")
    for key, hi in numbers.LAYOUT_MAXIMA.items():
        over = dict(top, **{key: hi + 1})
        try:
            numbers.parse_params({k: str(v) for k, v in over.items()})
            refused = False
        except ValueError:
            refused = True
        check(refused, f"{key} = {hi + 1} (one past its maximum) is refused")


def test_budget():
    """Criteria 1, 2, 4: every computation at the field maxima within the budget."""
    params = _max_params()
    D, K = layout.layout_of(params)
    r, dt = _timed(lambda: layout.ranges(D, K))
    w = r["w"]
    print(f"      W at the maxima has {layout.digit_count(w)} digits")
    rng = random.Random(3)
    a, b = rng.randrange(w), rng.randrange(w)
    T = lambda key, **kw: key  # noqa: E731
    _, dt = _timed(lambda: numbers.layout_info(T, D, K, a))
    check(dt < 2 * INFO_BUDGET,
          f"info line at the maxima in {dt:.3f} s (target {INFO_BUDGET} s per view)")
    (A, B), dt = _timed(lambda: (layout.block_rep_of(a, D, K), layout.block_rep_of(b, D, K)))
    check(dt < LIMIT, f"A and B into block representation in {dt:.2f} s (target {BUDGET} s)")
    actions = [
        ("Compare", lambda: res.compare_blocks(A, B)),
        ("A ⊕ B", lambda: ops.op_add(A, B, 1)),
        ("A ⊖ B", lambda: ops.op_add(A, B, -1)),
        ("A ⊗ B", lambda: ops.op_mul(A, B)),
        ("A^3", lambda: ops.op_pow(A, 3)),
        ("A ⊘ 7", lambda: ops.op_div(A, 7)),
        ("address T = 6", lambda: ops.op_address(A, 6)),
        ("powers of 2, n = 5", lambda: ops.chapters(A, 2, 5)),
        ("Ranges: Show (sweep)", lambda: layout.sweep(params)),
        ("Random pair (capacity)", lambda: layout.capacity(D, K)),
    ]
    for name, action in actions:
        _, dt = _timed(action)
        check(dt < LIMIT, f"{name} at the maxima in {dt:.2f} s (target {BUDGET} s)")
    cmp = res.compare_blocks(A, B)
    check(cmp["verdict"] == (a > b) - (a < b), "and the comparison is right")
    big = rng.randrange(10 ** 99999, 10 ** 100000)
    _, dt = _timed(lambda: [layout.fit_for(big, z, z) for z in range(1, 6)])
    check(dt < LIMIT, f"Ranges: Find for a 100000-digit n (sizes 1..5) in {dt:.2f} s "
                      f"(target {BUDGET} s)")
    nums_fit = lambda: layout.fit_for(w - 1, numbers.MAX_SIZE, numbers.MAX_SIZE)  # noqa: E731
    _, dt = _timed(nums_fit)
    check(dt < LIMIT, f"Fit to a number just below W in {dt:.2f} s (target {BUDGET} s)")

    odd = a | 1
    moduli, xs = res.flatten(layout.block_rep_of(odd, D, K))
    steps = res.is_prime_res_steps(moduli, xs)
    _, dt = _timed(lambda: next(steps))
    check(dt < 2 * STEP_BUDGET, f"one isPrimeRes step at the maxima in {dt:.2f} s "
                                f"(target {STEP_BUDGET} s)")


def _layouts(rng):
    """Criterion 8: minimal, each maximum alone, all maxima, D = K, D and K disjoint."""
    lo = dict(numbers.LAYOUT_MINIMA)
    out = [("minimal", lo)]
    for key, hi in numbers.LAYOUT_MAXIMA.items():
        q = dict(lo, **{key: hi})
        if key in ("dz", "dc", "kz", "kc"):
            q = dict(q, ds=rng.randrange(2, 5000), ks=rng.randrange(2, 5000))
        out.append((f"{key} at its maximum", q))
    out.append(("all maxima", _max_params()))
    same = dict(ds=1000, dz=7, dc=30, ks=1000, kz=7, kc=30)
    out.append(("D = K", same))
    out.append(("D and K disjoint", dict(ds=2, dz=5, dc=20, ks=500, kz=3, kc=25)))
    for _ in range(6):
        out.append(("random", dict(ds=rng.randrange(2, 3000), dz=rng.randrange(1, 9),
                                   dc=rng.randrange(1, 25), ks=rng.randrange(2, 3000),
                                   kz=rng.randrange(1, 9), kc=rng.randrange(1, 25))))
    return out


def test_same_results():
    """Criterion 3 and D3: the results equal integers and the Lean-mirroring definitions."""
    rng = random.Random(11)
    for name, params in _layouts(rng):
        D, K = layout.layout_of(params)
        flat = [m for bl in D + K for m in bl]
        w = layout.capacity(D, K)
        seq = 1
        for m in flat:
            seq = math.lcm(seq, m)
        ok = w == seq == layout.lcm_all(flat)
        x, y = rng.randrange(w), rng.randrange(w)
        A, B = layout.block_rep_of(x, D, K), layout.block_rep_of(y, D, K)
        w_d = math.lcm(*[m for bl in D for m in bl])
        ok &= A["residues"] == [[x % w_d % m for m in bl] for bl in D]
        ok &= A["quot_residues"] == [[x // w_d % m for m in bl] for bl in K]
        moduli, xs = res.flatten(A)
        ok &= xs == [x % m for m in moduli]
        if len(moduli) <= 120:
            ok &= res.to_mixed_radix(moduli, xs) == _fold_digit_step(moduli, xs)
        ds = res.to_mixed_radix(moduli, xs)
        ok &= res.eval_digits(ds) == x
        target = moduli[::-1] + [7, 11, 1000003]
        ok &= res.base_extend(moduli, xs, target) == [x % c for c in target]
        c = res.compare_blocks(A, B)
        ok &= c["verdict"] == (x > y) - (x < y)
        s = ops.op_add(A, B, 1)
        ok &= ops.residues_match(s["moduli"], s["residues"], (x + y) % w)
        ok &= s["wrap"] == (x + y >= w)
        d = ops.op_add(A, B, -1)
        ok &= ops.residues_match(d["moduli"], d["residues"], (x - y) % w)
        ok &= d["wrap"] == (x < y)
        p = ops.op_mul(A, B)
        ok &= ops.residues_match(p["moduli"], p["residues"], x * y % w)
        e = ops.op_pow(A, 5)
        ok &= ops.residues_match(e["moduli"], e["residues"], pow(x, 5, w))
        q = ops.op_div(A, 6)
        ok &= q["remainder"] == x % 6
        rows = ops.chapters(A, 3, 3)["rows"]
        ok &= rows[0]["w"] == w and all(r["w"] == w * 3 ** (r["j"] - 1) for r in rows)
        r = layout.ranges(D, K)
        ok &= r["max_block"] == max(math.lcm(*bl) for bl in D + K)
        check(ok, f"{name}: W, block representation, mixed radix, base extension, "
                  f"comparison, ⊕ ⊖ ⊗ ^ ⊘ and powers equal integers")
    for _ in range(200):
        moduli = [rng.randrange(1, 60) for _ in range(rng.randrange(1, 12))]
        xs = [rng.randrange(m) for m in moduli]
        check_one = res.to_mixed_radix(moduli, xs) == _fold_digit_step(moduli, xs)
        if not check_one:
            check(False, f"to_mixed_radix = digit_step folded on {moduli}, {xs}")
            return
    check(True, "to_mixed_radix = digit_step folded on 200 random residue lists, "
                "incompatible ones (None) included")


def test_fit_within_maxima():
    """Criterion 6: Fit to number builds only layouts the fields accept."""
    rng = random.Random(7)
    targets = [1, 2, 10 ** 6, 10 ** 40] + [rng.randrange(10 ** (d - 1), 10 ** d)
                                           for d in (100, 1000, 10000, 100000)]
    ok = True
    for n in targets:
        for z in range(1, numbers.MAX_SIZE + 1, 7):
            fit = layout.fit_for(n, z, z)
            try:
                numbers.parse_params({k: str(fit[k]) for k in layout.PARAMS})
            except ValueError:
                ok = False
                print(f"      refused: n with {len(str(n))} digits, size {z}: "
                      f"{ {k: fit[k] for k in layout.PARAMS} }")
    check(ok, "every layout from Fit to number (numbers up to 100000 digits, sizes 1..50) "
              "is accepted by the fields")


def test_blocks_text():
    """D6: the block description: short layouts in full, long blocks as ranges, long lists
    cut with the count."""
    from primeatlas.core.i18n import Translator
    for lang in ("en", "pl"):
        T = Translator(lang)
        D, K = layout.layout_of(numbers.DEFAULTS["A"][1])
        check(numbers.blocks_text(D, K, T) == "D: {2,3,4} {5,6,7} {8,9,10} · K: {11,12,13} "
              "{14,15,16} {17,18,19}", f"{lang}: the default layout is written in full")
        D, K = layout.blocks(2, 5, 8), layout.blocks(100, 6, 1)
        check(numbers.blocks_text(D, K, T) == "D: " + " ".join(
                  "{" + ",".join(map(str, b)) + "}" for b in D) + " · K: {100…105}",
              f"{lang}: 8 blocks of 5 in full, a block of 6 as {{100…105}}")
        D, K = layout.blocks(2, 3, 9), layout.blocks(990000, 50, 150)
        count = T("research_irreducibility.blocks_count", count=150)
        text = numbers.blocks_text(D, K, T)
        check(text == "D: {2,3,4} {5,6,7} {8,9,10} … {23,24,25} {26,27,28} ("
              + T("research_irreducibility.blocks_count", count=9) + ") · K: {990000…990049} "
              "{990050…990099} {990100…990149} … {997400…997449} {997450…997499} ("
              + count + ")", f"{lang}: 9 and 150 blocks cut to the first 3 and last 2 ({text[:160]})")
        check("150" in count and count != "research_irreducibility.blocks_count",
              f"{lang}: the count text ({count})")
        top = _max_params()
        check(len(numbers.blocks_text(*layout.layout_of(top), T)) < 250,
              f"{lang}: the description at the maxima stays under 250 characters")


def test_no_block_warning():
    """D5: no block-size limit and no block-size warning text."""
    check(not hasattr(layout, "LIMIT_BLOCK"), "irreducibility_layout has no LIMIT_BLOCK")
    import json
    for lang in ("en", "pl"):
        path = os.path.join(_REPO_ROOT, "primeatlas", "core", "locales", f"strings_{lang}.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        check("research_irreducibility.block_too_large" not in data,
              f"{lang}: no block_too_large text")


def main():
    test_maxima()
    test_same_results()
    test_fit_within_maxima()
    test_no_block_warning()
    test_blocks_text()
    test_budget()
    if failures:
        print(f"\n{len(failures)} FAILED")
        sys.exit(1)
    print("\nALL CHECKS PASSED")


if __name__ == "__main__":
    main()
