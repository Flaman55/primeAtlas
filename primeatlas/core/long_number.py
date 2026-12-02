"""
long_number.py -- a number too long to show in full: shown() writes one past SHORT_DIGITS
digits as its first and last digits and its digit count.

Tk lays out an entry's or a wrapping label's whole text again on every change of its look
(style, state, scrolling, the cursor's blink, a resize), at a cost that grows with the
square of the text's length: about 4 s for 100 000 characters, so a widget holding such a
number keeps the event loop from ever emptying. A text the app writes into a widget
therefore stays short; the full value is kept for computation.
"""
from . import number_format

SHORT_DIGITS = 1000
"""The most digits written in full; arbitrary -- well below the length where Tk's layout
cost shows (0.17 s per layout at 20 000 characters)."""

HEAD_DIGITS = 12
TAIL_DIGITS = 6
ELLIPSIS = "…"


def is_long(n):
    """True when `n` has more than SHORT_DIGITS digits."""
    return len(str(abs(n))) > SHORT_DIGITS


def shown(n, T, full=str):
    """`n` for a widget: full(n) up to SHORT_DIGITS digits, else the first HEAD_DIGITS and
    the last TAIL_DIGITS digits around an ellipsis, with the digit count."""
    digits = str(n)
    if not is_long(n):
        return full(n)
    return T("long_number.elided", head=digits[:HEAD_DIGITS], ellipsis=ELLIPSIS,
             tail=digits[-TAIL_DIGITS:], count=number_format.whole(len(digits)))
