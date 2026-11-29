"""
research_ceiling.py -- CeilingError, the refusal of a Research range tool whose run would
pass one of its ceilings, and ceiling_message, its text in the app's language.

kind names the ceiling: "primes" (the primes the run needs reach past the sieve or storage
ceiling), "rows" (values of n), "interval_total" (numbers in all intervals together) and
"checkpoints" (pi checkpoints). needed is the amount the run asks for, or the amount counted
when the check stopped, which is then a lower bound.
"""
from ..core import number_format


class CeilingError(ValueError):
    def __init__(self, kind, needed, ceiling):
        super().__init__(
            f"{kind}: the run needs at least {number_format.whole(needed)}, above this "
            f"tool's ceiling of {number_format.whole(ceiling)}")
        self.kind = kind
        self.needed = needed
        self.ceiling = ceiling


def ceiling_message(T, error):
    """The refusal text of a CeilingError (locale key research.ceiling_<kind>)."""
    return T(f"research.ceiling_{error.kind}", needed=number_format.whole(error.needed),
             ceiling=number_format.whole(error.ceiling))
