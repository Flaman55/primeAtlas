"""
primality_runner.py -- runs one Check primality or Factorize job of the Primality tests tab in
a child Python process (primality_child.py) and kills it at the time limit or on Stop.

A Miller-Rabin round on a 2000-digit number takes about 0.4 s and neither Pollard's rho nor
sympy.factorint can be interrupted from inside, so killing the child is what bounds a run.
The child reports each finished Check method and each factor as it is found; a killed run
returns what was reported before. Numbers above DIGIT_CEILING digits are refused: a full
Check (3 tests x 40 rounds) of a 2000-digit number fits the default limit.
"""
import json
import os
import queue
import subprocess
import sys
import threading
import time

from . import primality

DIGIT_CEILING = 2000
MAX_NUMBER = 10 ** DIGIT_CEILING - 1
# Seconds; the default is arbitrary, the tab's time limit field changes it.
DEFAULT_TIME_LIMIT = 60
MAX_TIME_LIMIT = 3600
CHILD_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "primality_child.py")
_POLL_S = 0.05


def launch(job, env=None):
    """Starts the child on job {"op", "n", "use_sympy"} and returns its Popen; the child's
    stdin stays open, and closing it ends the child."""
    kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    proc = subprocess.Popen([sys.executable, "-u", CHILD_SCRIPT], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", env=env, **kwargs)
    proc.stdin.write(json.dumps({"op": job["op"], "n": str(job["n"]),
                                 "use_sympy": bool(job.get("use_sympy"))}) + "\n")
    proc.stdin.flush()
    return proc


def _read_lines(stream, events):
    """Puts each event of the child's stdout on events, then None at its end (or at a line
    that is not an event)."""
    try:
        for line in stream:
            events.put(json.loads(line))
    except (ValueError, OSError):
        pass
    events.put(None)


def run(job, time_limit, stop_event, env=None):
    """Runs job {"op": "check"|"factorize", "n": int, "use_sympy": bool} for at most
    time_limit seconds, or until stop_event is set. "ended" is "done", "time" or "stopped".

    check returns {"op", "rows", "pending", "ended", "seconds"}: rows of the finished
    methods, pending the names of the others. factorize returns {"op", "pairs", "method",
    "complete", "ended", "seconds"}: pure Python's factors found so far with the unfactored
    remainder last, or sympy's factorization, or (n, 1) when sympy did not finish.
    Raises ValueError for n outside 2..MAX_NUMBER and RuntimeError when the child exits
    without finishing."""
    n = job["n"]
    if not 2 <= n <= MAX_NUMBER:
        raise ValueError(f"n must be between 2 and 10^{DIGIT_CEILING} - 1")
    t0 = time.perf_counter()
    deadline = t0 + time_limit
    proc = launch(job, env=env)
    events = queue.Queue()
    threading.Thread(target=_read_lines, args=(proc.stdout, events), daemon=True).start()
    rows, factors, pairs, method = [], [], None, "pure_python"
    ended = None
    try:
        while ended is None:
            if stop_event.is_set():
                ended = "stopped"
                break
            if time.perf_counter() >= deadline:
                ended = "time"
                break
            try:
                event = events.get(timeout=_POLL_S)
            except queue.Empty:
                continue
            if event is None:
                proc.wait()
                raise RuntimeError(f"the primality child exited with code {proc.returncode}: "
                                   f"{proc.stderr.read()[-500:].strip()}")
            if "row" in event:
                rows.append(event["row"])
            elif "method" in event:
                method = event["method"]
            elif "factor" in event:
                factors.append(int(event["factor"]))
            elif "pairs" in event:
                pairs = [(int(p), e) for p, e in event["pairs"]]
            elif event.get("done"):
                ended = "done"
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        for stream in (proc.stdin, proc.stderr):
            try:
                stream.close()
            except OSError:
                pass
    seconds = time.perf_counter() - t0
    if job["op"] == "check":
        done = {r["method"] for r in rows}
        return {"op": "check", "rows": rows, "ended": ended, "seconds": seconds,
                "pending": [name for name, _fn in primality.TESTS if name not in done]}
    if pairs is None:
        if method == "sympy":
            pairs = [(n, 1)]
        else:
            rest = n
            for f in factors:
                rest //= f
            pairs = primality._to_factor_pairs(factors + ([rest] if rest > 1 else []))
    return {"op": "factorize", "pairs": pairs, "method": method,
            "complete": ended == "done", "ended": ended, "seconds": seconds}
