"""
test_primality_runner.py -- tests for primality_runner.py, which runs Check primality and
Factorize (pure Python and sympy) in a child Python process killed at the time limit or on
Stop, keeping what the child reported before.

Every result below the limit equals the in-process primality.py result; a run past the limit
or stopped ends within the limit plus 1 s with the rows or factors found so far; sympy missing
or broken falls back to pure Python inside the same limit; a child that dies on its own raises;
a child whose parent closes its stdin exits; numbers above the 2000-digit ceiling are refused.

Usage:
    python unitTests/test_primality_runner.py
"""
import os
import subprocess
import sys
import tempfile
import threading
import time

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_SCRIPT_DIR)
sys.path.insert(0, _REPO_ROOT)
sys.path.insert(0, os.path.join(_REPO_ROOT, "prime_sieve"))

from primeatlas.primality import primality  # noqa: E402
from primeatlas.primality import primality_runner as runner  # noqa: E402

failures = []

# Two 30-digit primes: pure Python's rho needs far longer than any limit below for their product.
P30 = 100000000000000000000000000319
Q30 = 300000000000000000000000000007
# Two 40-digit primes: sympy.factorint needs far longer than any limit below for their product.
P40 = 1000000000000000000000000000000000000003
Q40 = 3000000000000000000000000000000000000037
# 2^3217 - 1 is prime (969 digits): each test runs 40 full rounds, about 2 s each.
M3217 = 2 ** 3217 - 1


def check(condition, message):
    if not condition:
        failures.append(message)
        print(f"FAIL: {message}")
    else:
        print(f"ok:   {message}")


def _run(op, n, time_limit=60, use_sympy=False, stop_after=None, env=None):
    stop = threading.Event()
    if stop_after is not None:
        threading.Timer(stop_after, stop.set).start()
    t = time.perf_counter()
    out = runner.run({"op": op, "n": n, "use_sympy": use_sympy}, time_limit, stop, env=env)
    return out, time.perf_counter() - t


def _fake_sympy(body):
    """A folder holding a sympy package with `body` as its __init__.py, for PYTHONPATH."""
    folder = tempfile.mkdtemp(prefix="fake_sympy_")
    os.makedirs(os.path.join(folder, "sympy"))
    with open(os.path.join(folder, "sympy", "__init__.py"), "w", encoding="utf-8") as f:
        f.write(body)
    env = dict(os.environ)
    env["PYTHONPATH"] = folder + os.pathsep + env.get("PYTHONPATH", "")
    return env


def _product(pairs):
    out = 1
    for p, e in pairs:
        out *= p ** e
    return out


def test_ceiling():
    """Criteria 2, 3 at the runner: the ceiling is 2000 digits, one past it is refused."""
    check(runner.DIGIT_CEILING == 2000 and runner.MAX_NUMBER == 10 ** 2000 - 1,
          "the ceiling is 2000 digits (largest number 10^2000 - 1)")
    check(runner.DEFAULT_TIME_LIMIT == 60 and runner.MAX_TIME_LIMIT == 3600,
          "the time limit defaults to 60 s, at most 3600 s")
    for op in ("check", "factorize"):
        try:
            _run(op, 10 ** 2000)
            refused = False
        except ValueError:
            refused = True
        check(refused, f"{op}: 10^2000 (2001 digits) is refused before any child starts")
    out, dt = _run("factorize", 2 * 10 ** 1999)
    check(out["pairs"] == [(2, 2000), (5, 1999)] and out["complete"] and out["ended"] == "done",
          f"factorize at the ceiling, 2*10^1999 = 2^2000 x 5^1999 ({dt:.1f} s)")


def test_unchanged():
    """Criterion 1: below the limit the verdicts and factors are those of primality.py."""
    numbers = [2, 3, 4, 97, 561, 41041, 825265, 101 ** 2, 7919 ** 2, 10 ** 30 + 1,
               2 ** 61 - 1, 2 ** 89 - 1, (2 ** 31 - 1) * (2 ** 61 - 1)]
    ok = True
    for n in numbers:
        out, _dt = _run("check", n)
        want = primality.run_all_tests(n)
        ok &= out["ended"] == "done" and [
            (r["method"], r["is_prime"], r["certainty"]) for r in out["rows"]] == [
            (r["method"], r["is_prime"], r["certainty"]) for r in want]
    check(ok, f"check: every method's verdict and certainty as in-process ({len(numbers)} "
              f"numbers, Carmichael 561, 41041, 825265, prime squares, 10^30 + 1)")
    for use_sympy in (False, True):
        ok = True
        for n in numbers[2:] + [2 ** 5 * 3 ** 4 * 7919]:
            out, _dt = _run("factorize", n, use_sympy=use_sympy)
            want = primality.factorize(n, use_sympy=use_sympy)
            ok &= (out["ended"] == "done" and out["complete"] and out["pairs"] == want["pairs"]
                   and out["method"] == want["method"])
        check(ok, f"factorize ({'sympy' if use_sympy else 'pure Python'}): factors and method "
                  f"as in-process")


def test_check_time_limit():
    """Criterion 4: finished methods keep their rows, the rest are pending."""
    out, dt = _run("check", M3217, time_limit=3.5)
    names = [r["method"] for r in out["rows"]]
    check(out["ended"] == "time" and dt < 3.5 + 1,
          f"check past the limit ends as 'time' within 4.5 s ({dt:.1f} s)")
    check(names == ["Miller-Rabin"] and all(r["is_prime"] for r in out["rows"])
          and out["pending"] == ["Fermat", "Solovay-Strassen"],
          f"the finished method keeps its row, the others are pending ({names}, "
          f"{out['pending']})")
    out, dt = _run("check", 10 ** 1999 + 7, time_limit=1)
    check(out["ended"] == "time" and dt < 2 and len(out["rows"]) + len(out["pending"]) == 3,
          f"a 2000-digit check with a 1 s limit ends within 2 s ({dt:.1f} s)")


def test_pure_time_limit():
    """Criterion 5: the factors found so far and the unfactored remainder."""
    n = 2 ** 5 * 3 * P30 * Q30
    out, dt = _run("factorize", n, time_limit=2)
    check(out["ended"] == "time" and not out["complete"] and dt < 3,
          f"pure Python past the limit ends within 3 s, incomplete ({dt:.1f} s)")
    check(out["pairs"] == [(2, 5), (3, 1), (P30 * Q30, 1)] and _product(out["pairs"]) == n,
          "the small factors found are kept, the remainder P30*Q30 closes the list")


def test_sympy_time_limit():
    """Criterion 6: sympy past the limit leaves the number unfactored, nothing hangs."""
    n = P40 * Q40
    out, dt = _run("factorize", n, time_limit=2, use_sympy=True)
    check(out["ended"] == "time" and not out["complete"] and out["method"] == "sympy"
          and out["pairs"] == [(n, 1)] and dt < 3,
          f"sympy past the limit: n unfactored, incomplete, within 3 s ({dt:.1f} s)")


def test_sympy_fallback():
    """Criterion 7: sympy missing or broken falls back to pure Python, same limit."""
    n = 2 ** 5 * 3 ** 4 * 7919
    for label, body in (("missing", "raise ImportError('no sympy')\n"),
                        ("broken", "def factorint(n):\n    raise RuntimeError('broken')\n")):
        out, _dt = _run("factorize", n, use_sympy=True, env=_fake_sympy(body))
        check(out["method"] == "pure_python" and out["pairs"] == [(2, 5), (3, 4), (7919, 1)]
              and out["complete"], f"sympy {label}: pure Python factors the number")
        out, dt = _run("factorize", P30 * Q30, time_limit=2, use_sympy=True,
                       env=_fake_sympy(body))
        check(out["method"] == "pure_python" and not out["complete"] and dt < 3,
              f"sympy {label}: the fallback keeps the time limit ({dt:.1f} s)")


def test_stop():
    """Criterion 8: Stop ends every kind of run at once with what was found."""
    for label, op, n, use_sympy in (("check", "check", M3217, False),
                                    ("pure Python", "factorize", 2 ** 5 * P30 * Q30, False),
                                    ("sympy", "factorize", P40 * Q40, True)):
        out, dt = _run(op, n, time_limit=60, use_sympy=use_sympy, stop_after=1.0)
        check(out["ended"] == "stopped" and dt < 2,
              f"Stop during {label} ends the run within 1 s ({dt:.1f} s)")
        if op == "factorize":
            check(not out["complete"] and _product(out["pairs"]) == n,
                  f"Stop during {label}: the found factors and remainder multiply to n")
    out, _dt = _run("check", M3217, stop_after=4.0)
    check(out["ended"] == "stopped" and [r["method"] for r in out["rows"]] == ["Miller-Rabin"],
          "Stop during check keeps the finished method's row")


def test_child_dies():
    """Criterion 12: a child that exits on its own raises instead of hanging."""
    env = _fake_sympy("import os\ndef factorint(n):\n    os._exit(3)\n")
    try:
        _run("factorize", 10 ** 30 + 1, use_sympy=True, env=env)
        raised = None
    except RuntimeError as e:
        raised = str(e)
    check(raised is not None and "3" in raised,
          f"a child dying with exit code 3 raises RuntimeError ({raised!r})")


def test_orphan_exits():
    """Criterion 10: a child whose parent is gone (stdin closed) exits by itself."""
    proc = runner.launch({"op": "factorize", "n": P30 * Q30, "use_sympy": False})
    time.sleep(0.5)
    proc.stdin.close()
    try:
        proc.wait(timeout=2)
        gone = True
    except subprocess.TimeoutExpired:
        proc.kill()
        gone = False
    check(gone, "a child exits within 2 s after its stdin closes")


def test_child_protocol():
    """The child (primality_child.py) reports each event on its own line as it happens."""
    import json
    check(os.path.basename(runner.CHILD_SCRIPT) == "primality_child.py",
          "the child is primality_child.py")
    proc = runner.launch({"op": "factorize", "n": 2 ** 3 * 7, "use_sympy": False},
                         env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
    events = [json.loads(line) for line in proc.stdout]
    proc.wait(timeout=10)
    check(events == [{"method": "pure_python"}, {"factor": "2"}, {"factor": "2"},
                     {"factor": "2"}, {"factor": "7"}, {"done": True}],
          f"primality_child without PYTHONPATH: method, each factor, done ({events})")


def main():
    test_child_protocol()
    test_ceiling()
    test_unchanged()
    test_check_time_limit()
    test_pure_time_limit()
    test_sympy_time_limit()
    test_sympy_fallback()
    test_stop()
    test_child_dies()
    test_orphan_exits()
    if failures:
        print(f"\n{len(failures)} FAILED")
        sys.exit(1)
    print("\nALL CHECKS PASSED")


if __name__ == "__main__":
    main()
