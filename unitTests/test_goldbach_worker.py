"""
test_goldbach_worker.py -- functional regression test for the Goldbach
structural-window worker (Research -> Goldbach sub-tab), which runs on
primeatlas/core/background.py's PersistentWorker and lives in
primeatlas/research/research_goldbach_tab.py's ResearchGoldbachTab -- all
app.goldbach_*/app._goldbach_* references below go through
app.research_goldbach_tab_widget instead (see that module's own
docstring for why the tab is fully self-contained, own worker included).

Drives the REAL UI entrypoints (_on_goldbach_run, _on_goldbach_visualize,
_on_goldbach_viz_decompose) -- exactly what clicking the tab's buttons does --
rather than hand-building job dicts, so this also exercises _goldbach_parse_n(),
the Visualize Toplevel lazy-creation path, and the decompose Toplevel's own
dependency on a prior successful "viz" result, not just the worker plumbing in
isolation.

All three ops are kept inside floor 0's natural range ([1, 10)) so a single tiny
seeded PGS1 window (primes 2,3,5,7 at offset 0 under 10p0/source_primes/) covers
every storage read this test needs -- "window" doesn't touch storage at all
(fresh in-process sieve), "viz" needs up to n+GOLDBACH_BOTH_BASE_PMIN (2), and
"decompose" needs up to n itself.

See test_search_worker.py's own module docstring for why AppSettings.save() must
be neutered before touching storage_path in a test like this.

Usage (Windows, real display):
    python unitTests\\test_goldbach_worker.py

Usage (this sandbox, headless):
    PYTHONPATH="/tmp/tkextract/usr/lib/python3.10:/tmp/tkextract/usr/lib/python3.10/lib-dynload:$PYTHONPATH" \\
    LD_LIBRARY_PATH="/tmp/tkextract/usr/lib:$LD_LIBRARY_PATH" \\
    xvfb-run -a python3 unitTests/test_goldbach_worker.py
"""
import os
import shutil
import sys
import tempfile
import time
import tkinter.messagebox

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


def _patch_messageboxes():
    shown = []
    tkinter.messagebox.showinfo = lambda *a, **k: shown.append(("info", a, k))
    tkinter.messagebox.showerror = lambda *a, **k: shown.append(("error", a, k))
    tkinter.messagebox.showwarning = lambda *a, **k: shown.append(("warning", a, k))
    tkinter.messagebox.askyesno = lambda *a, **k: False
    return shown


def _pump(app, seconds):
    deadline = time.time() + seconds
    while time.time() < deadline:
        app.update()
        time.sleep(0.02)


def _set_entry(entry, value):
    entry.delete(0, "end")
    entry.insert(0, value)


def _wait_idle(app, goldbach, limit):
    """Pumps until the tab is not busy (at most `limit` s); returns the seconds taken."""
    t0 = time.time()
    while goldbach._goldbach_busy and time.time() - t0 < limit:
        app.update()
        time.sleep(0.02)
    app.update()
    return time.time() - t0


def _refusal(entry, ceiling_text, n, field_max):
    """The text expected for n: the field's own range refusal above its maximum, else the
    op's ceiling message."""
    if n > field_max:
        entry.number_field.refresh(at_once=True)
        return entry.number_field.problem_text()
    return ceiling_text


def _ceiling_checks(app, goldbach, shown, worker_module):
    """Every Goldbach op refuses an n above its ceiling before sieving or reading
    storage: an n past the field's maximum by the field itself, a smaller one with the
    op's ceiling message; n equal to the ceiling still runs (or reaches the storage read)."""
    from primeatlas.core import number_format
    from primeatlas.research import goldbach_window
    T = goldbach.T
    whole = number_format.whole

    from primeatlas.research import research_dynamic
    check(research_dynamic.WINDOW_N_TOUCH_ONCE == 10 ** 6
          and research_dynamic.WINDOW_N_ALL_COMBINATIONS == 10 ** 4,
          "Check window ceilings: touch_once 10^6, all_combinations 10^4")
    check(research_dynamic.DECOMPOSE_N == 10 ** 8, "Decompose ceiling: 10^8")

    sieved = []
    original_sieve = worker_module.goldbach_sieve_is_prime

    def recording_sieve(n):
        sieved.append(n)
        return original_sieve(n)

    worker_module.goldbach_sieve_is_prime = recording_sieve
    try:
        for touch, ceiling, mode in ((True, 10 ** 6, "touch_once"),
                                     (False, 10 ** 4, "all_combinations")):
            goldbach.goldbach_touch_once_var.set(touch)
            _set_entry(goldbach.goldbach_n_entry, "10")
            goldbach._on_goldbach_run()
            _wait_idle(app, goldbach, 10)
            before = goldbach._goldbach_last_result
            for n_text, n in ((str(ceiling + 1), ceiling + 1), ("10^30", 10 ** 30)):
                for attempt in (1, 2):
                    shown.clear()
                    sieved.clear()
                    _set_entry(goldbach.goldbach_n_entry, n_text)
                    goldbach._on_goldbach_run()
                    took = _wait_idle(app, goldbach, 10)
                    expected = _refusal(
                        goldbach.goldbach_n_entry,
                        T("research_goldbach.error_window_n_too_large",
                          n=whole(n), ceiling=whole(ceiling)),
                        n, goldbach_window.BOTH_BASE_PMAX_CEILING)
                    check(any(expected in str(call) for call in shown),
                          f"{mode}: n = {n_text} is refused with the ceiling "
                          f"(attempt {attempt}, got {shown})")
                    check(sieved == [] and took < 1.0,
                          f"{mode}: n = {n_text} refuses in under 1 s without sieving "
                          f"(attempt {attempt}, {took:.2f} s, sieved {sieved})")
                    check(not goldbach._goldbach_busy
                          and str(goldbach.goldbach_run_button.cget("state")) == "normal",
                          f"{mode}: Run is enabled again after the refusal")
                    check(goldbach._goldbach_last_result is before,
                          f"{mode}: the previous result stays after the refusal")
                    check(goldbach.goldbach_n_entry.get() == n_text,
                          f"{mode}: the field text is unchanged")
            shown.clear()
            _set_entry(goldbach.goldbach_n_entry, str(ceiling))
            goldbach._on_goldbach_run()
            _wait_idle(app, goldbach, 120)
            last = goldbach._goldbach_last_result
            check(last is not None and last.get("n") == ceiling and last.get("mode") == mode,
                  f"{mode}: n = {whole(ceiling)} (the ceiling) still runs (errors {shown})")
    finally:
        worker_module.goldbach_sieve_is_prime = original_sieve
        goldbach.goldbach_touch_once_var.set(True)

    reads = []
    original_read = worker_module.read_is_prime_from_storage

    def recording_read(folder, limit):
        reads.append(limit)
        raise worker_module.MissingStorageRangeError(9, limit)

    worker_module.read_is_prime_from_storage = recording_read
    try:
        ceiling = goldbach_window.BOTH_BASE_PMAX_CEILING
        for n_text, n in ((str(ceiling + 1), ceiling + 1), ("10^30", 10 ** 30)):
            shown.clear()
            reads.clear()
            _set_entry(goldbach.goldbach_n_entry, n_text)
            goldbach._on_goldbach_visualize()
            took = _wait_idle(app, goldbach, 10)
            expected = _refusal(
                goldbach.goldbach_n_entry,
                T("research_goldbach.error_viz_n_too_large", n=whole(n),
                  ceiling=whole(ceiling)),
                n, ceiling)
            check(any(expected in str(call) for call in shown),
                  f"Visualize: n = {n_text} is refused with the ceiling (got {shown})")
            check(reads == [] and took < 1.0,
                  f"Visualize: n = {n_text} refuses in under 1 s without reading storage "
                  f"({took:.2f} s, reads {reads})")
        reads.clear()
        _set_entry(goldbach.goldbach_n_entry, str(ceiling))
        goldbach._on_goldbach_visualize()
        _wait_idle(app, goldbach, 10)
        check(reads == [ceiling + goldbach_window.BOTH_BASE_PMIN],
              f"Visualize: n = {whole(ceiling)} (the ceiling) reaches the storage read "
              f"(reads {reads})")

        ceiling = research_dynamic.DECOMPOSE_N
        for n_text, n in ((str(ceiling + 2), ceiling + 2), ("10^30", 10 ** 30)):
            shown.clear()
            reads.clear()
            _set_entry(goldbach.goldbach_viz_decompose_entry, n_text)
            goldbach._on_goldbach_viz_decompose()
            took = _wait_idle(app, goldbach, 10)
            expected = _refusal(
                goldbach.goldbach_viz_decompose_entry,
                T("research_goldbach.error_decompose_n_too_large", n=whole(n),
                  ceiling=whole(ceiling)),
                n, ceiling)
            check(any(expected in str(call) for call in shown),
                  f"Decompose: n = {n_text} is refused with the ceiling (got {shown})")
            check(reads == [] and took < 1.0,
                  f"Decompose: n = {n_text} refuses in under 1 s without reading storage "
                  f"({took:.2f} s, reads {reads})")
        reads.clear()
        _set_entry(goldbach.goldbach_viz_decompose_entry, str(ceiling))
        goldbach._on_goldbach_viz_decompose()
        _wait_idle(app, goldbach, 10)
        check(reads == [ceiling],
              f"Decompose: n = {whole(ceiling)} (the ceiling) reaches the storage read "
              f"(reads {reads})")
    finally:
        worker_module.read_is_prime_from_storage = original_read


def main():
    import prime_sieve_v1

    tmp_portal = tempfile.mkdtemp(prefix="primeatlas_goldbach_worker_test_")
    try:
        # Filename must match "..._off_{offset}[M|k].bin" -- read_is_prime_from_storage's
        # own file lookup (_offset_from_filename) parses the offset straight from the
        # name (see prime_sieve_v1.main_batch_scanner's own PRIME_WINDOW_10p{N}_off_{...}
        # naming), unlike the simple "PRIME_WINDOW_{start}.bin" name the search-worker
        # test uses (that feature reads window headers directly instead).
        # source_primes/ is sharded into shard_NNNNN subfolders (see window_sharding.py) --
        # offset 0 always lands in shard_00000.
        import window_sharding
        source_dir = os.path.join(tmp_portal, "10p0", "source_primes")
        shard_dir = window_sharding.shard_dir(source_dir, 0)
        os.makedirs(shard_dir, exist_ok=True)
        prime_sieve_v1.write_prime_window(
            os.path.join(shard_dir, "PRIME_WINDOW_10p0_off_0.bin"), [2, 3, 5, 7])

        shown = _patch_messageboxes()

        sys.argv = ["prime_atlas_v2.py"]
        import prime_atlas_v2
        from app_sandbox import isolate_app
        isolate_app(tmp_portal)
        app_cls = prime_atlas_v2._build_gui()
        app = app_cls()
        app.update()

        app.update()

        goldbach = app.research_goldbach_tab_widget

        # --- "window" op: fresh in-process sieve, no storage read at all ------------
        _set_entry(goldbach.goldbach_n_entry, "10")
        goldbach._on_goldbach_run()
        check(goldbach._goldbach_busy, "'window' job marked busy immediately after dispatch")
        _pump(app, 3.0)
        check(not goldbach._goldbach_busy, "'window' job settles after a PersistentWorker result")
        check(goldbach._goldbach_last_result is not None,
              "'window' job populated _goldbach_last_result")
        check(goldbach._goldbach_last_result["n"] == 10,
              f"'window' result carries the requested n (got {goldbach._goldbach_last_result!r})")

        # --- "viz" op: reads storage (floor 0), exercises report_progress ----------
        _set_entry(goldbach.goldbach_n_entry, "6")
        goldbach._on_goldbach_visualize()
        check(goldbach._goldbach_busy, "'viz' job marked busy immediately after dispatch")
        _pump(app, 3.0)
        check(not goldbach._goldbach_busy, "'viz' job settles without hanging or crashing")
        check(goldbach._goldbach_viz_last_result is not None,
              "'viz' job populated _goldbach_viz_last_result")
        check(goldbach._goldbach_viz_win is not None and goldbach._goldbach_viz_win.winfo_exists(),
              "Visualize Toplevel was created and is still open")

        # --- "decompose" op: depends on the "viz" result just above for its pmax ---
        _set_entry(goldbach.goldbach_viz_decompose_entry, "6")
        goldbach._on_goldbach_viz_decompose()
        check(goldbach._goldbach_busy, "'decompose' job marked busy immediately after dispatch")
        _pump(app, 3.0)
        check(not goldbach._goldbach_busy, "'decompose' job settles without hanging or crashing")
        check(goldbach._goldbach_decompose_last_result is not None,
              "'decompose' job populated _goldbach_decompose_last_result")
        check(goldbach._goldbach_decompose_last_result["n"] == 6,
              f"'decompose' result carries the requested n "
              f"(got {goldbach._goldbach_decompose_last_result!r})")

        # --- error path: force _goldbach_job's own try/except to fire --------------
        # Mirrors test_primality_worker.py's forced-exception case: monkeypatching a
        # module-level function so it raises exercises the exact path _goldbach_job's
        # docstring documents (catches its own exception, returns (op, False, str(e))
        # instead of relying on PersistentWorker's last-resort net). Patched on
        # primeatlas.research.goldbach_worker_section, where _goldbach_job lives and
        # imports goldbach_sieve_is_prime from.
        import primeatlas.research.goldbach_worker_section as goldbach_worker_module
        original_sieve_is_prime = goldbach_worker_module.goldbach_sieve_is_prime

        def fake_raise(n):
            raise RuntimeError("fake failure for this test")

        goldbach_worker_module.goldbach_sieve_is_prime = fake_raise
        try:
            shown.clear()
            _set_entry(goldbach.goldbach_n_entry, "10")
            goldbach._on_goldbach_run()
            _pump(app, 3.0)
        finally:
            goldbach_worker_module.goldbach_sieve_is_prime = original_sieve_is_prime
        check(not goldbach._goldbach_busy, "'window' job settles even after an internal exception")
        check(any("fake failure for this test" in str(call) for call in shown),
              f"the fake exception was surfaced via messagebox.showerror (got: {shown})")


        _ceiling_checks(app, goldbach, shown, goldbach_worker_module)

        app.destroy()
    finally:
        shutil.rmtree(tmp_portal, ignore_errors=True)

    if failures:
        print(f"\n{len(failures)} FAILURE(S)")
        return 1
    print("\nALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
