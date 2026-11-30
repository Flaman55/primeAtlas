"""
test_research_formula.py -- primeatlas/research/research_formula.py, the reader of the f(n),
a(n) and b(n) formula fields (Research -> Polynomials and Squares):
  - the default formulas and ordinary ones give the same values as Python arithmetic;
  - "^" is a power, like "**" (n^2+1 is n**2+1, not n XOR 3);
  - "/" divides exactly: a whole result is kept, a fraction is refused naming n;
  - a power or product past MAX_DIGITS digits (9**9**9, 2**(10**6), n**n at a large n) is
    refused at once ("too_large"), never computed;
  - anything but n, whole numbers, + - * / // % ^ ** and parentheses is refused: other names,
    attributes, calls, floats, comparisons, shifts, empty text ("syntax", "name", "empty");
  - division by zero is refused ("zero_division");
  - every kind has a message in English and Polish naming the formula (empty text aside);
  - evaluation stays fast enough for MAX_ROWS values.

Usage:
    python unitTests/test_research_formula.py
"""
import os
import sys
import time

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_SCRIPT_DIR)
sys.path.insert(0, _REPO_ROOT)
sys.path.insert(0, os.path.join(_REPO_ROOT, "prime_sieve"))

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
        print(f"FAIL: {message}")
    else:
        print(f"ok:   {message}")


def _error(text, n=5):
    """(kind, n) of the FormulaError reading `text` and evaluating it at n raises, or None."""
    from primeatlas.research.research_formula import FormulaError, compile_formula
    try:
        compile_formula(text)(n)
    except FormulaError as e:
        return e.kind, e.n
    return None


def test_values():
    from primeatlas.research.research_formula import compile_formula
    cases = {
        "n**2 - n + 41": lambda n: n ** 2 - n + 41,
        "n**2": lambda n: n ** 2,
        "(n+1)**2": lambda n: (n + 1) ** 2,
        "n*n + n + 41": lambda n: n * n + n + 41,
        "2**n - 1": lambda n: 2 ** n - 1,
        "-n + 100": lambda n: -n + 100,
        "+n": lambda n: n,
        "n // 3 + n % 7": lambda n: n // 3 + n % 7,
        "(n**2 + n) / 2": lambda n: (n ** 2 + n) // 2,
        "4**-1 * 8 * n": lambda n: 2 * n,
        "3 * (n - 2) ** 3": lambda n: 3 * (n - 2) ** 3,
        "  n ^ 2 + 1 ": lambda n: n ** 2 + 1,
        "2^n^2": lambda n: 2 ** n ** 2,
    }
    for text, expected in cases.items():
        f = compile_formula(text)
        values = [f(n) for n in range(0, 40)]
        check(values == [expected(n) for n in range(0, 40)] and all(type(v) is int for v in values),
              f"{text!r}: same values as Python, whole ints")
    f = compile_formula("n**2 - n + 41")
    check(all(f(n) == n * n - n + 41 for n in range(0, 2001)),
          "the default f(n) matches n**2 - n + 41 up to n = 2000")
    check(compile_formula("n^2+1")(10) == 101, "n^2+1 at 10 is 101, not 10 XOR 3")


def test_refusals():
    check(_error("n/2", 3) == ("not_whole", 3), "n/2 at n = 3 is refused, naming n")
    check(_error("n/2", 4) is None, "n/2 at n = 4 is 2")
    check(_error("2**-1", 1) == ("not_whole", 1), "2**-1 is a fraction: refused")
    check(_error("n**(1/2)", 4)[0] == "not_whole", "a fractional exponent is refused")
    for text in ("9**9**9", "2**(10**6)", "10**100001", "(10**60000)*(10**60000)",
                 "-(9**9**9)", "2**(-(10**6))"):
        t = time.perf_counter()
        kind = _error(text)
        dt = time.perf_counter() - t
        check(kind is not None and kind[0] == "too_large" and dt < 0.5,
              f"{text!r}: too_large in {dt:.3f} s ({kind})")
    t = time.perf_counter()
    kind = _error("n**n", 10 ** 6)
    check(kind == ("too_large", 10 ** 6) and time.perf_counter() - t < 0.5,
          f"n**n at n = 10^6: too_large at once ({kind})")
    check(_error("10**99999") is None, "a 100,000-digit value is accepted")
    for text, kind in (("", "empty"), ("   ", "empty"), ("n +", "syntax"), ("n n", "syntax"),
                       ("1.5 * n", "syntax"), ("n < 3", "syntax"), ("n << 3", "syntax"),
                       ("n & 1", "syntax"), ("[n]", "syntax"), ("n if n else 1", "syntax"),
                       ("lambda: 1", "syntax"), ("True + n", "syntax"), ("'a'", "syntax"),
                       ("n.real", "syntax"), ("abs(n)", "syntax"),
                       ("__import__('os')", "syntax"), ("x", "name"), ("n + m", "name"),
                       ("N", "name"), ("_pow(n, 2)", "syntax"), ("n; 1", "syntax"),
                       ("n = 1", "syntax"), ("n == 1", "syntax")):
        got = _error(text)
        check(got is not None and got[0] == kind, f"{text!r} is refused as {kind} ({got})")
    check(_error("n % 0")[0] == "zero_division" and _error("1 / (n - 5)", 5)[0] == "zero_division"
          and _error("n // 0")[0] == "zero_division" and _error("0 ** -1")[0] == "zero_division",
          "division by zero is refused")


def test_messages():
    from primeatlas.core.i18n import Translator
    from primeatlas.research.research_formula import FormulaError, KINDS, formula_message
    check(set(KINDS) == {"empty", "syntax", "name", "not_whole", "too_large", "zero_division"},
          f"the error kinds ({KINDS})")
    for kind in KINDS:
        error = FormulaError(kind, 7 if kind in ("not_whole", "too_large", "zero_division")
                             else None)
        en = formula_message(Translator("en").t, error, "n/2")
        pl = formula_message(Translator("pl").t, error, "n/2")
        named = kind == "empty" or ("n/2" in en and "n/2" in pl)
        check(en and pl and en != pl and named
              and not en.startswith("research.") and not pl.startswith("research."),
              f"{kind}: English and Polish messages name the formula ({en!r} / {pl!r})")
        if error.n is not None:
            check("7" in en and "7" in pl, f"{kind}: the message names n")


def test_speed():
    from primeatlas.research.research_formula import compile_formula
    f = compile_formula("n**2 - n + 41")
    t = time.perf_counter()
    for n in range(10 ** 5):
        f(n)
    dt = time.perf_counter() - t
    check(dt < 1.0, f"10^5 values of the default f(n) in {dt:.2f} s (< 1 s)")


def main():
    test_values()
    test_refusals()
    test_messages()
    test_speed()
    if failures:
        print(f"\n{len(failures)} FAILURE(S)")
        return 1
    print("\nALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
