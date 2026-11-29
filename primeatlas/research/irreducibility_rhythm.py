"""
irreducibility_rhythm.py -- the preperiod and period of x0, x0 * s, x0 * s^2, ... modulo W,
for A ⊗ B (s = B) and A^e (s = A) in Research -> Irreducibility -> Arithmetic, computed from
the factorization of W instead of walking the cycle (whose length can have thousands of
digits).

W is the lcm of the block members (each at most MAX_START + MAX_SIZE * MAX_COUNT, so trial
division factors them at once). For every prime power p^k of W, with a = v_p(x0):
x0 = 0 mod p^k gives (0, 1); p | s with b = v_p(s) gives preperiod ceil((k - a) / b) and
period 1 (the valuation grows by b each step until the term is 0); s coprime to p gives
preperiod 0 and the order of s modulo p^(k - a). The rhythm modulo W is the largest
preperiod and the lcm of the periods (Chinese remainder theorem).
"""
from .irreducibility_layout import lcm_all


def factor(n):
    """{p: k} of n >= 1 by trial division."""
    out, p = {}, 2
    while p * p <= n:
        while n % p == 0:
            out[p] = out.get(p, 0) + 1
            n //= p
        p += 1 if p == 2 else 2
    if n > 1:
        out[n] = out.get(n, 0) + 1
    return out


def valuation(x, p):
    """The exponent of p in x > 0."""
    v = 0
    while x % p == 0:
        x //= p
        v += 1
    return v


def order_mod(s, p, m):
    """The order of s (coprime to p) modulo p^m: phi(p^m) = p^(m-1) (p - 1) divided by each
    prime factor while s to the quotient stays 1."""
    if m == 0:
        return 1
    q = p ** m
    lam = p ** (m - 1) * (p - 1)
    primes = factor(p - 1)
    if m > 1:
        primes[p] = m - 1
    for r in primes:
        while lam % r == 0 and pow(s, lam // r, q) == 1:
            lam //= r
    return lam


def prime_power_rhythm(x0, s, p, k):
    """(preperiod, period) of x0, x0 * s, ... modulo p^k."""
    q = p ** k
    x0, s = x0 % q, s % q
    if x0 == 0:
        return 0, 1
    a = valuation(x0, p)
    b = valuation(s, p) if s else k
    if b:
        return -(-(k - a) // b), 1
    return 0, order_mod(s, p, k - a)


def rhythm(members, moduli, starts, steps):
    """(preperiod, period) of x0, x0 * s, ... modulo W = lcm(moduli), x0 and s given by
    their residues on moduli; members are the block members whose lcm the moduli are."""
    top = {}
    for m in set(members):
        for p, k in factor(m).items():
            if k > top.get(p, 0):
                top[p] = k
    mu, lams = 0, []
    for p, k in top.items():
        q = p ** k
        i = next(i for i, m in enumerate(moduli) if m % q == 0)
        a, lam = prime_power_rhythm(starts[i], steps[i], p, k)
        mu = max(mu, a)
        lams.append(lam)
    return mu, lcm_all(lams)
