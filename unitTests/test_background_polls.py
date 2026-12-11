"""One-shot background jobs of Generation and Settings: the Hybrid preview and preflight, the
start-up recovery of an unfinished run, the free-RAM read, the full backup and restore, and
the external storage integration hand their results to the Tk main thread.

Criteria:
  1. The work runs off the main thread; results and progress reach the UI on the main thread.
  2. It works while the app is driven by update() alone (no mainloop); no exception is left
     on a worker thread.
  3. Closing the app while a job runs raises nothing and calls no handler.
  4. A normal result shows what each handler shows.
  5. Hybrid: an error shows the exception's message; only the last of several quick
     preview requests is shown.
  6. Recovery: each status writes its console line; on_done runs only after "recovered".
  7. Free RAM: the value reaches the engine proposal, and the simulation window only while
     the same window is still open; a read that raises hands None and leaves no thread error.
  8. Full backup, full restore, storage integration: floor and file progress, a per-floor
     error in the log while the job goes on, Stop after the current floor ("cancelled"),
     buttons locked while running and unlocked after; an unexpected error of the whole job
     shows one log line and ends the job; a second Start while running starts nothing.

Usage:
    python unitTests/test_background_polls.py
"""
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "prime_sieve"), str(ROOT / "unitTests")]

APP = None
THREAD_ERRORS = []


def setUpModule():
    global APP
    from app_sandbox import isolate_app
    prime_atlas_v2, _portal = isolate_app()
    from primeatlas.app import app_dynamic
    app_dynamic.APP_SETTINGS.save = lambda: None
    from primeatlas.settings.settings_tab import SettingsTab
    SettingsTab._check_for_app_update = lambda self, *a, **k: None
    APP = prime_atlas_v2._build_gui()()
    APP.update()
    threading.excepthook = lambda args: THREAD_ERRORS.append(repr(args.exc_value))


def tearDownModule():
    try:
        APP.destroy()
    except Exception:  # noqa: BLE001 -- already destroyed by the close test
        pass


class Gate:
    """A fake blocking call: records its thread and arguments, calls before(*args), waits for
    release, then returns `result` (or result(*args) when callable) or raises `error`."""

    def __init__(self, result=None, error=None, wait=True, before=None):
        self.result, self.error, self.before = result, error, before
        self.release = threading.Event()
        if not wait:
            self.release.set()
        self.entered = threading.Event()
        self.threads, self.calls = [], []

    def __call__(self, *a, **k):
        self.threads.append(threading.current_thread())
        self.calls.append((a, k))
        if self.before is not None:
            self.before(*a, **k)
        self.entered.set()
        self.release.wait(10)
        if self.error is not None:
            raise self.error
        return self.result(*a, **k) if callable(self.result) else self.result


def pump(condition, timeout=8.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        APP.update()
        if condition():
            return True
        time.sleep(0.01)
    return False


def settle(seconds=0.4):
    pump(lambda: False, seconds)


class Base(unittest.TestCase):

    def setUp(self):
        self.handled = []
        THREAD_ERRORS.clear()
        self.addCleanup(lambda: self.assertEqual(THREAD_ERRORS, [], "no worker thread errors"))

    def watch(self, obj, handler):
        """Records (handler, thread, args) for every call of obj.<handler>."""
        original = getattr(obj, handler)

        def wrapped(*a, **k):
            self.handled.append((handler, threading.current_thread(), a))
            return original(*a, **k)
        setattr(obj, handler, wrapped)
        self.addCleanup(delattr, obj, handler)

    def patch(self, target, name, value):
        patcher = mock.patch.object(target, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def assert_main_thread(self, gate):
        self.assertTrue(gate.threads, "the background work ran")
        self.assertTrue(all(t is not threading.main_thread() for t in gate.threads),
                        "the work runs off the main thread")
        self.assertTrue(self.handled, "a handler ran")
        self.assertTrue(all(t is threading.main_thread() for _n, t, _a in self.handled),
                        "handlers run on the main thread")


class Hybrid(Base):

    def setUp(self):
        super().setUp()
        from primeatlas.generation import hybrid_controls
        self.hc = hybrid_controls
        self.gen = APP.generation_tab_widget
        self.gen.quick_hybrid_main_cap_var.set("100")
        self.gen.quick_hybrid_filter_prime_count_var.set("1")
        self.range = self.gen.quick_hybrid_range_var

    def test_preview_result(self):
        gate = Gate({"limit": 1234, "main_max": 97})
        self.patch(self.hc, "parameters", gate)
        self.gen._refresh_hybrid_preview()
        self.assertEqual(self.range.get(), self.gen.T("quick.hybrid_range_calculating"))
        gate.release.set()
        want = self.hc.number_format.whole(1234)
        self.assertTrue(pump(lambda: want in self.range.get()),
                        f"the summary is shown ({self.range.get()!r})")
        self.assertIsNot(gate.threads[0], threading.main_thread())

    def test_preview_error_shows_message(self):
        gate = Gate(error=ValueError("cap too small"))
        self.patch(self.hc, "parameters", gate)
        self.gen._refresh_hybrid_preview()
        gate.release.set()
        self.assertTrue(pump(lambda: self.range.get() == "cap too small"),
                        f"the error message is shown as it is ({self.range.get()!r})")

    def test_only_last_preview_is_shown(self):
        first = Gate({"limit": 111, "main_max": 7})
        self.patch(self.hc, "parameters", first)
        self.gen._schedule_hybrid_preview()
        self.gen._refresh_hybrid_preview()
        self.assertTrue(first.entered.wait(5))
        second = Gate({"limit": 222, "main_max": 7}, wait=False)
        self.hc.parameters = second
        self.gen._schedule_hybrid_preview()
        self.gen._refresh_hybrid_preview()
        self.assertTrue(pump(lambda: "222" in self.range.get()))
        first.release.set()
        settle()
        self.assertIn("222", self.range.get(), "the older result does not replace the newer")
        self.assertNotIn("111", self.range.get())

    def test_preflight_result_on_main_thread(self):
        gate = Gate(error=ValueError("no plan"))
        self.patch(self.hc, "parameters", gate)
        self.patch(self.hc.messagebox, "showerror", lambda *a, **k: None)
        self.patch(self.gen, "_hybrid_input_snapshot", lambda: "same")
        status = self.gen.quick_status_var
        self.gen._prepare_hybrid(110000000, 120000000, 100, 1)
        self.assertEqual(status.get(), self.gen.T("quick.hybrid_status_checking"))
        self.gen._prepare_hybrid(110000000, 120000000, 100, 1)
        gate.release.set()
        self.assertTrue(pump(lambda: not self.gen._hybrid_preparing))
        self.assertEqual(len(gate.threads), 1, "a second preflight while one runs starts nothing")
        self.assertIsNot(gate.threads[0], threading.main_thread())
        self.assertEqual(status.get(), self.gen.T("quick.hybrid_status_prepare_failed"))


class Recovery(Base):

    def setUp(self):
        super().setUp()
        from primeatlas.generation import run_guard_controls
        self.rg = run_guard_controls.run_guard
        self.gen = APP.generation_tab_widget
        self.watch(self.gen, "_report_recovery")

    def recover(self, gate):
        done = []
        self.patch(self.rg, "recover_unfinished_run", gate)
        self.gen.loop_console.clear() if hasattr(self.gen.loop_console, "clear") else None
        before = self.gen.loop_console.get_text()
        self.gen.recover_previous_run(on_done=lambda: done.append(threading.current_thread()))
        self.assertTrue(gate.entered.wait(5))
        gate.release.set()
        self.assertTrue(pump(lambda: self.handled), "the result reached the console")
        self.assert_main_thread(gate)
        return self.gen.loop_console.get_text()[len(before):], done

    def test_alive(self):
        text, done = self.recover(Gate({"status": "alive", "info": {"kill_pattern": "orch.py"}}))
        self.assertIn(self.gen.T("gen.recovery_alive", pattern="orch.py"), text)
        self.assertEqual(done, [], "on_done runs only after a recovery")

    def test_recovered_rows(self):
        text, done = self.recover(Gate({"status": "recovered", "rescanned": False,
                                        "bumped_rows": 3, "info": {}}))
        self.assertIn(self.gen.T("gen.recovery_rows", rows=3), text)
        self.assertEqual(done, [threading.main_thread()], "on_done runs once, on the main thread")

    def test_recovered_rescanned(self):
        text, done = self.recover(Gate({"status": "recovered", "rescanned": True,
                                        "deleted_windows": ["a", "b"],
                                        "info": {"base_exponent": 9}}))
        self.assertIn(self.gen.T("gen.recovery_rescanned", floor=9, deleted=2), text)
        self.assertEqual(len(done), 1)

    def test_none(self):
        text, done = self.recover(Gate({"status": "none", "bumped_rows": 0}))
        self.assertEqual(text, "")
        self.assertEqual(done, [])

    def test_error(self):
        text, done = self.recover(Gate(error=OSError("disk gone")))
        self.assertIn(self.gen.T("gen.recovery_error", error="disk gone"), text)
        self.assertEqual(done, [])


class FakeSimulationWindow:
    def __init__(self):
        self.ram = []

    def winfo_exists(self):
        return True

    def set_available_ram(self, value):
        self.ram.append(value)


class FreeRam(Base):

    def setUp(self):
        super().setUp()
        from primeatlas.generation import time_simulation_controls
        self.tsc = time_simulation_controls
        self.gen = APP.generation_tab_widget
        self.watch(self.gen, "_set_engine_advice_ram")
        self.patch(self.gen, "_time_simulation_window", None)

    def read(self, gate):
        self.patch(self.tsc, "estimate_free_ram_bytes", gate)
        self.gen._read_free_ram()
        self.assertTrue(gate.entered.wait(5))

    def test_value_reaches_proposal_and_open_window(self):
        win = FakeSimulationWindow()
        self.gen._time_simulation_window = win
        gate = Gate(8 * 1024 ** 3)
        self.read(gate)
        gate.release.set()
        self.assertTrue(pump(lambda: self.handled))
        self.assert_main_thread(gate)
        self.assertEqual(self.handled[0][2], (8 * 1024 ** 3,))
        self.assertEqual(win.ram, [8 * 1024 ** 3])

    def test_window_reopened_meanwhile_gets_nothing(self):
        old = FakeSimulationWindow()
        self.gen._time_simulation_window = old
        gate = Gate(5)
        self.read(gate)
        new = FakeSimulationWindow()
        self.gen._time_simulation_window = new
        gate.release.set()
        self.assertTrue(pump(lambda: self.handled))
        self.assertEqual((old.ram, new.ram), ([], []))
        self.assertEqual(self.handled[0][2], (5,), "the proposal still gets the value")

    def test_closed_window_gets_nothing(self):
        win = FakeSimulationWindow()
        self.gen._time_simulation_window = win
        gate = Gate(5)
        self.read(gate)
        self.gen._time_simulation_window = None
        gate.release.set()
        self.assertTrue(pump(lambda: self.handled))
        self.assertEqual(win.ram, [])

    def test_read_error_hands_none(self):
        win = FakeSimulationWindow()
        self.gen._time_simulation_window = win
        gate = Gate(error=OSError("wsl.exe timed out"))
        self.read(gate)
        gate.release.set()
        self.assertTrue(pump(lambda: self.handled))
        self.assertEqual(self.handled[0][2], (None,))
        self.assertEqual(win.ram, [None])


def floor_progress(*_a, **k):
    k["progress_cb"]("copy", "w1.pgs2", 0, 2)


def floor_result(*_a, **k):
    k["progress_cb"]("copy", "w2.pgs2", 1, 2)
    return {"copied_windows": 2, "copied_hits": 1, "restored_windows": 2, "restored_hits": 1}


class FloorJobs(Base):
    """Full backup, full restore and storage integration: the same floor-by-floor job."""

    def setUp(self):
        super().setUp()
        from primeatlas.settings import full_backup_section, storage_integrate_section
        self.fbs, self.sis = full_backup_section, storage_integrate_section
        self.tab = APP.settings_tab
        self.T = self.tab.T
        for module in (self.fbs, self.sis):
            for name in ("showinfo", "showerror", "showwarning"):
                self.patch(module.messagebox, name, lambda *a, **k: None)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = tmp.name
        self.tab.full_backup_dest_var.set(self.dest)
        self.tab.storage_integrate_source_var.set(self.dest)
        self.tab._full_backup_job_running = False
        self.tab._storage_integrate_job_running = False
        self.reloads = []
        saved = self.tab.wsl
        self.tab.wsl = dict(saved, reload_primes_tree=lambda: self.reloads.append("primes"),
                            reload_constellations_tree=lambda: self.reloads.append("const"))
        self.addCleanup(setattr, self.tab, "wsl", saved)

    # --- one job driver per section ---------------------------------------------------
    def start(self, kind, floors):
        if kind == "integrate":
            self.tab._storage_integrate_plan = [{"base_exponent": f} for f in floors]
            self.tab._on_start_storage_integrate()
        else:
            self.tab._start_full_backup_job(mode=kind, floors=floors)

    def running(self, kind):
        return (self.tab._storage_integrate_job_running if kind == "integrate"
                else self.tab._full_backup_job_running)

    def cancel(self, kind):
        (self.tab._on_cancel_storage_integrate if kind == "integrate"
         else self.tab._on_cancel_full_backup)()

    def log(self, kind):
        console = (self.tab.storage_integrate_console if kind == "integrate"
                   else self.tab.full_backup_console)
        return console.get_text()

    def status(self, kind):
        return (self.tab.storage_integrate_status_var if kind == "integrate"
                else self.tab.full_backup_status_var).get()

    def file_status(self, kind):
        return (self.tab.storage_integrate_file_status_var if kind == "integrate"
                else self.tab.full_backup_file_status_var).get()

    def start_button(self, kind):
        return (self.tab.storage_integrate_start_btn if kind == "integrate"
                else self.tab.full_backup_start_btn)

    def engine(self, kind, gate):
        target, name = {"backup": (self.fbs.fb, "copy_floor_increment"),
                        "restore": (self.fbs.fb, "restore_floor_from_full_backup"),
                        "integrate": (self.sis.si, "integrate_floor")}[kind]
        self.patch(target, name, gate)
        if isinstance(gate, Gate):
            self.addCleanup(gate.release.set)
        if kind == "integrate":
            self.patch(self.tab, "_on_preview_storage_integrate", lambda: None)

    def floor_done_text(self, kind, floor):
        key = {"backup": "settings.full_backup_floor_done",
               "restore": "settings.full_backup_restore_floor_done",
               "integrate": "settings.storage_integrate_floor_done"}[kind]
        return self.T(key, base_exponent=floor, windows=2, hits=1)

    def floor_error_text(self, kind, floor, error):
        key = ("settings.storage_integrate_floor_error" if kind == "integrate"
               else "settings.full_backup_floor_error")
        return self.T(key, base_exponent=floor, error=error)

    # --- the checks, run for every kind ----------------------------------------------
    def check_normal_run(self, kind):
        gate = Gate(floor_result, before=floor_progress)
        self.engine(kind, gate)
        watched = "_storage_integrate_log" if kind == "integrate" else "_full_backup_log"
        self.watch(self.tab, watched)
        before = self.log(kind)
        self.start(kind, [5, 6])
        self.assertTrue(gate.entered.wait(5))
        self.assertTrue(pump(lambda: self.file_status(kind) != ""),
                        "file progress shows while the floor runs")
        self.assertEqual(str(self.start_button(kind).cget("state")), "disabled",
                         "Start is locked while the job runs")
        self.start(kind, [5, 6])
        gate.release.set()
        self.assertTrue(pump(lambda: not self.running(kind)), "the job ends")
        self.assert_main_thread(gate)
        self.assertEqual(len(gate.threads), 2, "a second Start while running starts nothing")
        log = self.log(kind)[len(before):]
        self.assertIn(self.floor_done_text(kind, 5), log)
        self.assertIn(self.floor_done_text(kind, 6), log)
        self.assertEqual(self.status(kind), self.T("settings.full_backup_status_done"))
        self.assertEqual(self.file_status(kind), "")
        self.assertNotEqual(str(self.start_button(kind).cget("state")), "disabled",
                            "Start is unlocked after the job")

    def check_floor_error_goes_on(self, kind):
        calls = []

        def engine(*a, **k):
            calls.append(threading.current_thread())
            if len(calls) == 1:
                raise OSError("bad file")
            return floor_result(*a, **k)
        self.engine(kind, engine)
        before = self.log(kind)
        self.start(kind, [5, 6])
        self.assertTrue(pump(lambda: not self.running(kind)))
        log = self.log(kind)[len(before):]
        self.assertIn(self.floor_error_text(kind, 5, "bad file"), log)
        self.assertIn(self.floor_done_text(kind, 6), log, "the job goes on after a floor error")
        self.assertEqual(self.status(kind), self.T("settings.full_backup_status_done"))

    def check_stop_after_current_floor(self, kind):
        gate = Gate(floor_result)
        self.engine(kind, gate)
        before = self.log(kind)
        self.start(kind, [5, 6, 7])
        self.assertTrue(gate.entered.wait(5))
        self.cancel(kind)
        gate.release.set()
        self.assertTrue(pump(lambda: not self.running(kind)))
        self.assertEqual(len(gate.calls), 1, "Stop ends the job after the current floor")
        self.assertIn(self.floor_done_text(kind, 5), self.log(kind)[len(before):])
        self.assertEqual(self.status(kind), self.T("settings.full_backup_status_cancelled"))

    def check_job_error_ends_job(self, kind):
        worker = "_storage_integrate_worker" if kind == "integrate" else "_full_backup_worker"
        self.engine(kind, Gate(floor_result))

        def broken(*_a, **_k):
            raise RuntimeError("worker broke")
        self.patch(self.tab, worker, broken)
        before = self.log(kind)
        self.start(kind, [5])
        self.assertTrue(pump(lambda: not self.running(kind)), "an unexpected error ends the job")
        THREAD_ERRORS.clear()
        log = self.log(kind)[len(before):]
        self.assertIn(self.T("settings.background_job_failed", error="RuntimeError: worker broke"),
                      log, "the error shows as one log line")
        self.assertNotEqual(str(self.start_button(kind).cget("state")), "disabled",
                            "Start is unlocked after the error")


def _kind_tests(kind):
    def make(check):
        return lambda self: getattr(self, check)(kind)
    return {f"test_{kind}_{check[6:]}": make(check)
            for check in ("check_normal_run", "check_floor_error_goes_on",
                          "check_stop_after_current_floor", "check_job_error_ends_job")}


for _kind in ("backup", "restore", "integrate"):
    for _name, _test in _kind_tests(_kind).items():
        setattr(FloorJobs, _name, _test)


class ZAppClose(Base):
    """Runs last: destroys the app while jobs are still running."""

    def test_close_while_running(self):
        from primeatlas.generation import hybrid_controls, time_simulation_controls
        from primeatlas.settings import full_backup_section
        gen, tab = APP.generation_tab_widget, APP.settings_tab
        gen.quick_hybrid_main_cap_var.set("100")
        gen.quick_hybrid_filter_prime_count_var.set("1")
        hybrid = Gate({"limit": 1, "main_max": 1})
        ram = Gate(1)
        backup = Gate(floor_result)
        self.patch(hybrid_controls, "parameters", hybrid)
        self.patch(time_simulation_controls, "estimate_free_ram_bytes", ram)
        self.patch(full_backup_section.fb, "copy_floor_increment", backup)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tab.full_backup_dest_var.set(tmp.name)
        tab._full_backup_job_running = False
        self.watch(gen, "_set_engine_advice_ram")
        self.watch(tab, "_full_backup_log")
        gen._refresh_hybrid_preview()
        gen._read_free_ram()
        tab._start_full_backup_job(mode="backup", floors=[5])
        for gate in (hybrid, ram, backup):
            self.assertTrue(gate.entered.wait(5))
        APP.destroy()
        for gate in (hybrid, ram, backup):
            gate.release.set()
            for thread in gate.threads:
                thread.join(5)
        self.assertEqual(self.handled, [], "no handler runs after the app closed")


if __name__ == "__main__":
    unittest.main()
