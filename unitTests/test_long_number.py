"""
test_long_number.py -- a number past long_number.SHORT_DIGITS digits shows as its first and
last digits plus its digit count (primeatlas/core/long_number.py), and the Constellation
calculator hands such a number to the Storage search as a short expression
(constellations_calc_tab.search_query) that reads back to exactly that number.

  A. shown(): up to 1000 digits the number is written in full, as str(n) or by the given
     writer (number_format.whole for grouped digits); past that the
     first 12 and the last 6 digits with "…" between and the digit count, in both
     languages; the boundary 999 / 1000 / 1001 digits.
  B. search_query(): up to 1000 digits the digits themselves; past that 10^e, the offset
     in parentheses as typed (left out when it is 0), +d (left out when 0); every query
     reads back (number_text.read_number) to 10^e + offset + d; a number past the search
     field's top reads as too large, not as some other number.

Usage:
    python unitTests\\test_long_number.py
"""
import os
import sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_SCRIPT_DIR)
sys.path.insert(0, _REPO_ROOT)
sys.path.insert(0, os.path.join(_REPO_ROOT, "prime_sieve"))
sys.path.insert(0, os.path.join(_REPO_ROOT, "constellation"))

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
        print(f"FAIL: {message}")
    else:
        print(f"ok:   {message}")


def section_a_shown():
    print("\n--- A: shown() ---")
    from primeatlas.core import long_number, number_format
    from primeatlas.core.i18n import Translator

    check(long_number.SHORT_DIGITS == 1000, "the full-digits limit is 1000 digits")
    en, pl = Translator("en"), Translator("pl")
    for n in (0, 7, 1009, 10 ** 998, 10 ** 999 + 12345):
        check(long_number.shown(n, en) == str(n),
              f"a {len(str(n))}-digit number is written in full")
        check(not long_number.is_long(n), f"a {len(str(n))}-digit number is not long")
        check(long_number.shown(n, en, full=number_format.whole) == number_format.whole(n),
              f"a {len(str(n))}-digit number is written in full by the given writer")
    for n in (10 ** 1000, 10 ** 100000 - 1, 123456789012 * 10 ** 2000 + 654321):
        digits = str(n)
        count = number_format.whole(len(digits))
        check(long_number.is_long(n), f"a {len(digits)}-digit number is long")
        check(long_number.shown(n, en) == f"{digits[:12]}…{digits[-6:]} ({count} digits)",
              f"a {len(digits)}-digit number shows as head…tail (count digits) "
              f"(got {long_number.shown(n, en)!r})")
        check(long_number.shown(n, pl) == f"{digits[:12]}…{digits[-6:]} ({count} cyfr)",
              f"a {len(digits)}-digit number shows its count in Polish "
              f"(got {long_number.shown(n, pl)!r})")
        check(long_number.shown(n, en, full=number_format.whole) == long_number.shown(n, en),
              f"a {len(digits)}-digit number is shortened whatever the full writer")


def section_b_search_query():
    print("\n--- B: search_query() ---")
    from primeatlas.constellations.constellations_calc_tab import search_query
    from primeatlas.core.number_text import read_number, INVALID, OK, TOO_LARGE

    check(search_query(3, "9", 9, 0) == "1009", "a short number is its digits")
    check(search_query(3, "", 0, 2) == "1002", "a short number with no offset is its digits")
    check(search_query(998, "0", 0, 6) == str(10 ** 998 + 6),
          "a 999-digit number is its digits")
    check(search_query(999, "", 0, 0) == str(10 ** 999), "a 1000-digit number is its digits")
    cases = [
        (1000, "", 0, 0, "10^1000"),
        (1000, "0", 0, 2, "10^1000+2"),
        (99999, "", 0, 6, "10^99999+6"),
        (99999, "12 345", 12345, 0, "10^99999+(12 345)"),
        (99999, "9*10^99998", 9 * 10 ** 99998, 8, "10^99999+(9*10^99998)+8"),
        (5000, "2^20-1", 2 ** 20 - 1, 4, "10^5000+(2^20-1)+4"),
    ]
    for exp, offset_text, offset, d, expected in cases:
        query = search_query(exp, offset_text, offset, d)
        check(query == expected, f"10^{exp} + ({offset_text!r}) + {d} -> {expected!r} (got {query!r})")
        reading = read_number(query)
        check(reading.state == OK and reading.value == 10 ** exp + offset + d,
              f"{query!r} reads back to the number itself ({reading.state})")
    over = search_query(99999, "9*10^99999-1", 9 * 10 ** 99999 - 1, 2)
    check(over == "10^99999+(9*10^99999-1)+2", f"a number past the top keeps its form (got {over!r})")
    reading = read_number(over)
    check(reading.state == INVALID and reading.reason == TOO_LARGE,
          f"a number past the search field's top reads as too large ({reading.state}, {reading.reason})")


if __name__ == "__main__":
    for section in (section_a_shown, section_b_search_query):
        try:
            section()
        except Exception as error:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            check(False, f"{section.__name__} raised {error!r}")
    if failures:
        print(f"\n{len(failures)} FAILURE(S)")
        sys.exit(1)
    print("\nALL CHECKS PASSED")
