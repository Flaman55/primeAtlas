"""
test_irreducibility_rhythm.py -- tests for irreducibility_rhythm.py, the preperiod and period
of x0, x0 * s, x0 * s^2, ... modulo W from the factorization of the block members, as used by
A ⊗ B and A^e in Research -> Irreducibility -> Arithmetic. Every rhythm is compared with the
cycle walked step by step: per prime power (every valuation of x0 and s), for special numbers
(0, 1), on random layouts with different moduli for A and B; the field maxima finish in
seconds, the self-test's periods kind still agrees.

Usage:
    python unitTests/test_irreducibility_rhythm.py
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
from primeatlas.research import irreducibility_rhythm as rhythm
from primeatlas.research import irreducibility_selftest as selftest

# The messages hold ⊗ and ≠, which a cp1250 console cannot print.
sys.stdout.reconfigure(errors="backslashreplace")

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
        print(f"FAIL: {message}")
    else:
        print(f"ok:   {message}")


def _walk(x0, s, w):
    """(preperiod, period) of x0, x0 * s, ... modulo w, step by step."""
    seen, v, j = {}, x0 % w, 0
    while v not in seen:
        seen[v] = j
        v, j = v * s % w, j + 1
    return seen[v], j - seen[v]


def _reps(x, y, DA, KA, DB, KB):
    return layout.block_rep_of(x, DA, KA), layout.block_rep_of(y, DB, KB)


def test_factor():
    ok = True
    for n in list(range(2, 3000)) + [numbers.MAX_START + numbers.MAX_SIZE * numbers.MAX_COUNT,
                                     999_983, 2 ** 19, 3 ** 12, 1_000_003, 997 * 1009]:
        f = rhythm.factor(n)
        ok &= math.prod(p ** k for p, k in f.items()) == n
        ok &= all(k >= 1 and all(p % d for d in range(2, math.isqrt(p) + 1)) for p, k in f.items())
    check(ok, "factor: prime powers multiply back to n, every base prime (2..3000, members "
              "up to the field maxima)")


def test_prime_power():
    """Criterion 3: one prime power p^k, every valuation a of x0 and b of s."""
    ok, cases = True, 0
    rng = random.Random(3)
    for p in (2, 3, 5, 7, 11):
        for k in range(1, 8 if p == 2 else 5):
            q = p ** k
            if q <= 128:
                pairs = [(x0, s) for x0 in range(q) for s in range(q)]
            else:
                pairs = [(rng.randrange(q), rng.randrange(q)) for _ in range(2000)]
                pairs += [(p ** a * rng.randrange(1, p), p ** b * rng.randrange(1, p) % q)
                          for a in range(k) for b in range(k + 1)]
            for x0, s in pairs:
                cases += 1
                ok &= rhythm.prime_power_rhythm(x0, s, p, k) == _walk(x0, s, q)
    check(ok, f"prime_power_rhythm equals the walked cycle modulo p^k, p up to 11, every "
              f"x0 and step up to 128, every valuation pair above ({cases} cases)")
    ok = all(rhythm.prime_power_rhythm(0, s, 2, 5) == (0, 1) for s in range(32))
    check(ok, "x0 = 0 modulo p^k gives (0, 1) for every step")
    ok = True
    for p, k in ((2, 6), (3, 4), (5, 3)):
        q = p ** k
        for a in range(k):
            for b in range(1, k + 1):
                x0, s = p ** a * (1 if p > 2 else 1), p ** b % q
                want = (-(-(k - a) // b), 1)
                ok &= rhythm.prime_power_rhythm(x0, s, p, k) == want == _walk(x0, s, q)
    check(ok, "p divides the step: preperiod ceil((k - a) / b), period 1 (step 0 included)")
    ok = True
    for p, k in ((2, 12), (3, 7), (7, 4)):
        q = p ** k
        for a in (0, k - 1):
            for s in (3 if p == 2 else 2, q - 1, 5 if p != 5 else 3, 1):
                if s % p == 0:
                    continue
                want = (0, _walk(1, s, p ** (k - a))[1])
                ok &= rhythm.prime_power_rhythm(p ** a, s, p, k) == want == _walk(p ** a, s, q)
    check(ok, "step coprime to p: preperiod 0, period the order modulo p^(k - a), "
              "a = 0 and a = k - 1, 2^12 (not cyclic)")
    ok = True
    for p, m in ((2, 1), (2, 2), (2, 3), (2, 10), (3, 6), (13, 3), (999_983, 1)):
        q = p ** m
        for s in (1, q - 1, 3, 5, 7, 10):
            if s % p:
                ok &= rhythm.order_mod(s % q, p, m) == _walk(1, s, q)[1]
    check(ok, "order_mod equals the walked order, 2^1..2^10, a prime near 10^6")


def test_special_numbers():
    """Criterion 4: A = 0, B = 0, B = 1, A = 1."""
    D, K = layout.blocks(2, 3, 2), layout.blocks(8, 3, 2)
    w = layout.capacity(D, K)
    rng = random.Random(4)
    ok = True
    for x, y, want in ((0, rng.randrange(1, w), (0, 1)), (0, 0, (0, 1)),
                       (rng.randrange(1, w), 1, (0, 1))):
        A, B = _reps(x, y, D, K, D, K)
        out = ops.op_mul(A, B)
        ok &= (out["preperiod"], out["period"]) == want
    check(ok, "A = 0 gives (0, 1); B = 1 gives (0, 1)")
    A, B = _reps(12345, 0, D, K, D, K)
    out = ops.op_mul(A, B)
    check((out["preperiod"], out["period"]) == (1, 1), "B = 0 with A ≠ 0 gives (1, 1)")
    out = ops.op_pow(layout.block_rep_of(1, D, K), 7)
    check((out["preperiod"], out["period"]) == (0, 1), "A^e with A = 1 gives (0, 1)")
    out = ops.op_pow(layout.block_rep_of(0, D, K), 7)
    check((out["preperiod"], out["period"]) == (0, 1), "A^e with A = 0 gives (0, 1)")


def test_random_layouts():
    """Criteria 1, 2, 6: A ⊗ B and A^e on random layouts, A and B on different layouts."""
    rng = random.Random(26)
    ok_mul = ok_pow = True
    n = 0
    for _ in range(400):
        def lay():
            st, sz = rng.randint(2, 80), rng.randint(1, 3)
            return (layout.blocks(st, sz, rng.randint(1, 2)),
                    layout.blocks(st + sz * 2 + rng.randint(0, 9), sz, rng.randint(1, 2)))
        (DA, KA), (DB, KB) = lay(), lay()
        x = rng.randrange(layout.capacity(DA, KA))
        y = rng.randrange(layout.capacity(DB, KB))
        if rng.random() < 0.2:
            y = math.prod(p for p in (2, 3, 5, 7) if rng.random() < 0.6) % layout.capacity(DB, KB)
        A, B = _reps(x, y, DA, KA, DB, KB)
        out = ops.op_mul(A, B)
        w = layout.lcm_all(out["moduli"])
        ok_mul &= (out["preperiod"], out["period"]) == _walk(x, y, w)
        out = ops.op_pow(A, 3)
        w = layout.lcm_all(out["moduli"])
        ok_pow &= (out["preperiod"], out["period"]) == _walk(x, x, w)
        n += 1
    check(ok_mul, f"A ⊗ B: rhythm equals the walked cycle of A·B^j modulo W of the union, "
                  f"A and B on different layouts ({n} cases)")
    check(ok_pow, f"A^e: rhythm equals the walked cycle of A, A^2, ... ({n} cases)")


def test_speed():
    """Criterion 5: the field maxima finish in seconds; a block modulus near 10^12 at once."""
    D, K = layout.blocks(10 ** 4, 3, 1), layout.blocks(10 ** 4 + 3, 3, 1)
    w = layout.capacity(D, K)
    x, y = 12345678901 % w, 987654321 % w
    A, B = _reps(x, y, D, K, D, K)
    t = time.perf_counter()
    out = ops.op_mul(A, B)
    dt = time.perf_counter() - t
    check(dt < 0.1, f"A ⊗ B with block moduli near 10^12 in {dt:.3f} s (< 0.1 s)")
    check((out["preperiod"], out["period"]) == (1, 82467000),
          "and the same rhythm as the walked cycle (1, 82 467 000)")

    start = numbers.MAX_START - numbers.MAX_SIZE * numbers.MAX_COUNT
    D = layout.blocks(start, numbers.MAX_SIZE, numbers.MAX_COUNT)
    K = layout.blocks(numbers.MAX_START, numbers.MAX_SIZE, numbers.MAX_COUNT)
    w = layout.capacity(D, K)
    rng = random.Random(5)
    A, B = _reps(rng.randrange(w), rng.randrange(w), D, K, D, K)
    moduli, xs, ys = ops.common_of(A, B)
    members = ops.members_of(A) + ops.members_of(B)
    for label, steps in (("A ⊗ B", ys), ("A^e", xs)):
        t = time.perf_counter()
        mu, lam = rhythm.rhythm(members, moduli, xs, steps)
        dt = time.perf_counter() - t
        check(dt < 3 and lam >= 1 and mu >= 0,
              f"{label} rhythm at the field maxima (2 x {numbers.MAX_COUNT} blocks of "
              f"{numbers.MAX_SIZE} members up to "
              f"{numbers.MAX_START + numbers.MAX_SIZE * numbers.MAX_COUNT}) in {dt:.2f} s (< 3 s)")


def test_selftest_periods():
    """Criterion 7: the self-test's periods kind agrees with its own walked cycle."""
    out = selftest.ops_test(20 * len(selftest.OP_KINDS), random.Random(9))
    kind = next(k for k in out["kinds"] if k["name"] == "periods")
    check(kind["wrong"] == 0 and kind["tries"] > 0,
          f"self-test periods: {kind['tries']} runs, {kind['wrong']} wrong")


def test_no_walk_left():
    check(not hasattr(ops, "cycle_on"), "irreducibility_ops no longer walks cycles (cycle_on)")


def main():
    test_factor()
    test_prime_power()
    test_special_numbers()
    test_random_layouts()
    test_speed()
    test_selftest_periods()
    test_no_walk_left()
    if failures:
        print(f"\n{len(failures)} FAILED")
        sys.exit(1)
    print("\nALL CHECKS PASSED")


if __name__ == "__main__":
    main()
