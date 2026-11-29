"""
research_const.py -- fixed values shared by the Research range tools (prime-generating
polynomials, square intervals).
"""

MAX_ROWS = 10 ** 6
"""A range n_from..n_to holds at most this many values of n; a larger one is refused before
any f(n) or bound is computed, so a formula with values that stay small cannot run without
end. Arbitrary: a custom formula costs about 13 microseconds per n, so about 13 s at the cap."""
