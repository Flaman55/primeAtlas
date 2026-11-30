"""
research_const.py -- fixed values shared by the Research range tools: the default of every
adjustable ceiling (research_limits.NAMES; the values in use are research_dynamic's) and
LIMIT_FACTOR, how far Settings > Limits lets a ceiling rise above its default.
"""

SIEVE_BOUND = 200_000_000
"""Largest number whose primality Gaps, pi approximation, Polynomials and Squares look up, from
a fresh sieve or storage. Arbitrary: the is_prime array takes one byte per number (200 MB) and
a fresh sieve about 10 s here."""

MAX_ROWS = 10 ** 6
"""A range n_from..n_to holds at most this many values of n; a larger one is refused before
any f(n) or bound is computed, so a formula with values that stay small cannot run without
end. Arbitrary: a custom formula costs about 13 microseconds per n, so about 13 s at the cap."""

INTERVAL_TOTAL = 10 ** 9
"""Squares: the intervals of a run hold at most this many numbers together. Arbitrary: each
number is one is_prime lookup, about 1 s per 10^8."""

CHECKPOINTS = 10 ** 5
"""pi approximation: a run has at most this many checkpoints. Arbitrary: li(x) and R(x) take
about 20 microseconds per checkpoint, about 2 s at the cap, again on every page."""

WINDOW_N_TOUCH_ONCE = 10 ** 6
"""Goldbach Check window, touch-once mode: largest n. Arbitrary: one row per even number,
linear, about 3 s and 250 MB at 10^6."""

WINDOW_N_ALL_COMBINATIONS = 10 ** 4
"""Goldbach Check window, all-combinations mode: largest n. Arbitrary: quadratic, about 4 s
at 10^4."""

DECOMPOSE_N = 10 ** 8
"""Goldbach Show all decompositions: largest n. Arbitrary: the scan is linear (about 0.35 s
at 10^7), runs again on every page, and is_prime up to n takes n bytes."""

LIMIT_FACTOR = 100
"""Settings > Limits takes a ceiling from 1 to LIMIT_FACTOR x its default."""
