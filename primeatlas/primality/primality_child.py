"""
primality_child.py -- the child process of primality_runner.py: runs one Check primality or
Factorize job and reports each result the moment it exists, so a parent that kills it at the
time limit or on Stop keeps everything reported before.

Run as a script ([sys.executable, this file]); its folder is sys.path[0], so it imports the
sibling primality.py alone, not the primeatlas package. stdin: one JSON line
{"op": "check"|"factorize", "n": "<decimal>", "use_sympy": bool}; stdin stays open
afterwards, and its end (the parent closed it or died) exits this process at once. stdout:
one JSON line per event, numbers as decimal strings:
  {"row": {...}}                      a finished Check method (run_all_tests' row shape)
  {"method": "sympy"|"pure_python"}   the factorization method from here on
  {"factor": "<p>"}                   a factor found by pure Python
  {"pairs": [["<p>", e], ...]}        sympy's complete factorization
  {"done": true}                      the job finished
"""
import json
import os
import sys
import threading

import primality


def _emit(event):
    sys.stdout.write(json.dumps(event) + "\n")
    sys.stdout.flush()


def _exit_when_stdin_ends():
    sys.stdin.read()
    os._exit(0)


def _sympy_pairs(n):
    """sympy's factorization of n, or None when sympy is missing or fails."""
    try:
        sympy = primality.try_import_sympy()
        if sympy is None:
            return None
        _emit({"method": "sympy"})
        return sorted(sympy.factorint(n).items())
    except Exception:  # noqa: BLE001 -- a broken sympy falls back to pure Python
        return None


def _factorize(n, use_sympy):
    pairs = _sympy_pairs(n) if use_sympy else None
    if pairs is not None:
        _emit({"pairs": [[str(p), e] for p, e in pairs]})
        return
    _emit({"method": "pure_python"})
    primality.factorize_pure_python(n, time_budget=float("inf"),
                                    on_factor=lambda f: _emit({"factor": str(f)}))


def main():
    job = json.loads(sys.stdin.readline())
    threading.Thread(target=_exit_when_stdin_ends, daemon=True).start()
    n = int(job["n"])
    if job["op"] == "check":
        primality.run_all_tests(n, on_row=lambda row: _emit({"row": row}))
    else:
        _factorize(n, job["use_sympy"])
    _emit({"done": True})
    # The thread still reading stdin would block the interpreter's shutdown.
    os._exit(0)


if __name__ == "__main__":
    main()
