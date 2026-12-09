"""Settings: every background job of Updates, Pseudosquares and the environment wizard hands
its result to the Tk main thread; the worker thread never calls Tk.

Criteria:
  1. Each entry point (app update check, app update download, primecount status and
     install, CUDASieve status and license fetch, WSL environment versions, Pseudosquares
     status and install, wizard check and install) shows the same result as its handler:
     status line, log, buttons.
  2. The result reaches the UI on the main thread while the app is driven by update()
     alone (no mainloop): a worker calling Tk itself fails there with "main thread is not
     in main loop".
  3. An exception in the background work ends the busy state and shows the error in the
     section's status line or log.
  4. A second click while the job runs starts nothing.
  5. Closing the wizard or the app while a job runs raises nothing and calls no handler.

Usage:
    python unitTests/test_settings_background_threads.py
"""
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "prime_sieve"), str(ROOT / "unitTests")]

APP = None
CHECK_FOR_APP_UPDATE = None
THREAD_ERRORS = []
BUSY_FLAGS = ("_app_update_check_running", "_app_update_download_running",
              "_primecount_status_running", "_primecount_install_running",
              "_cudasieve_status_running", "_cudasieve_install_running",
              "_env_versions_running", "_pseudosquares_busy")


def setUpModule():
    global APP, CHECK_FOR_APP_UPDATE
    from app_sandbox import isolate_app
    prime_atlas_v2, _portal = isolate_app()
    from primeatlas.app import app_dynamic
    app_dynamic.APP_SETTINGS.save = lambda: None
    from primeatlas.settings.settings_tab import SettingsTab
    # The startup update check stays off; the tests call the real one themselves.
    CHECK_FOR_APP_UPDATE = SettingsTab._check_for_app_update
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
    """A fake blocking call: records its thread, waits for release, then returns `result`
    or raises `error`."""

    def __init__(self, result=None, error=None):
        self.result, self.error = result, error
        self.release = threading.Event()
        self.entered = threading.Event()
        self.threads = []

    def __call__(self, *_a, **_k):
        self.threads.append(threading.current_thread())
        self.entered.set()
        self.release.wait(10)
        if self.error is not None:
            raise self.error
        return self.result


def pump(condition, timeout=8.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        APP.update()
        if condition():
            return True
        time.sleep(0.01)
    return False


BOOM = ValueError("boom")
BOOM_TEXT = "ValueError: boom"


class Base(unittest.TestCase):

    def setUp(self):
        from primeatlas.settings import updates_section
        self.us = updates_section
        self.tab = APP.settings_tab
        self.T = self.tab.T
        self.handled = []
        THREAD_ERRORS.clear()
        for flag in BUSY_FLAGS:
            setattr(self.tab, flag, False)
        for name in ("showinfo", "showerror", "showwarning"):
            patcher = mock.patch.object(updates_section.messagebox, name, lambda *a, **k: None)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(updates_section.messagebox, "askyesno",
                                    lambda *a, **k: False)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(lambda: self.assertEqual(THREAD_ERRORS, [], "no worker thread errors"))

    def watch(self, obj, handler):
        """Records the thread every call of obj.<handler> runs on."""
        original = getattr(obj, handler)

        def wrapped(*a, **k):
            self.handled.append((handler, threading.current_thread()))
            return original(*a, **k)
        setattr(obj, handler, wrapped)
        if isinstance(obj, type):
            self.addCleanup(setattr, obj, handler, original)
        else:
            self.addCleanup(delattr, obj, handler)

    def fake_wsl(self, **fakes):
        saved = self.tab.wsl
        self.tab.wsl = dict(saved, **fakes)
        self.addCleanup(setattr, self.tab, "wsl", saved)

    def run_job(self, start, gate, handler, done, double_click=True, obj=None):
        """Starts the job, clicks again while it runs, releases it, and waits for `done`."""
        self.watch(obj or self.tab, handler)
        start()
        self.assertTrue(gate.entered.wait(5), "the background work started")
        if double_click:
            start()
        gate.release.set()
        self.assertTrue(pump(done), f"{handler}: the result reached the UI")
        self.assertEqual(len(gate.threads), 1, "a second click while running starts nothing")
        self.assertIsNot(gate.threads[0], threading.main_thread(), "the work runs off the main thread")
        self.assertTrue(self.handled, f"{handler} ran")
        self.assertTrue(all(t is threading.main_thread() for _n, t in self.handled),
                        f"{handler} runs on the main thread")


class AppUpdate(Base):

    def test_check(self):
        result = {"ok": True, "update_available": False, "commits_behind": 0,
                  "local_commit": None, "remote_commit": None, "error": None}
        gate = Gate(result)
        with mock.patch.object(self.us.app_update, "check_for_update", gate):
            self.run_job(lambda: CHECK_FOR_APP_UPDATE(self.tab), gate, "_on_app_update_check_result",
                         lambda: not self.tab._app_update_check_running)
        self.assertEqual(self.tab.app_update_status_var.get(),
                         self.T("settings.app_update_status_up_to_date"))
        self.assertEqual(str(self.tab.app_update_check_btn.cget("state")), "normal")

    def test_check_error(self):
        gate = Gate(error=BOOM)
        with mock.patch.object(self.us.app_update, "check_for_update", gate):
            self.run_job(lambda: CHECK_FOR_APP_UPDATE(self.tab), gate, "_on_app_update_check_result",
                         lambda: not self.tab._app_update_check_running)
        self.assertIn(BOOM_TEXT, self.tab.app_update_status_var.get())
        self.assertEqual(str(self.tab.app_update_check_btn.cget("state")), "normal")

    def test_download(self):
        gate = Gate({"ok": False, "error": "network down"})
        with mock.patch.object(self.us.app_update, "download_update", gate):
            self.run_job(self.tab._download_app_update, gate, "_on_app_update_download_result",
                         lambda: not self.tab._app_update_download_running)
        self.assertEqual(self.tab.app_update_status_var.get(), self.T(
            "settings.app_update_status_download_failed", error="network down"))

    def test_download_error(self):
        gate = Gate(error=BOOM)
        with mock.patch.object(self.us.app_update, "download_update", gate):
            self.run_job(self.tab._download_app_update, gate, "_on_app_update_download_result",
                         lambda: not self.tab._app_update_download_running)
        self.assertIn(BOOM_TEXT, self.tab.app_update_status_var.get())
        self.assertEqual(str(self.tab.app_update_check_btn.cget("state")), "normal")


class Primecount(Base):

    def _status(self, gate):
        self.fake_wsl(build_primecount_query_argv=lambda *_a: ["primecount"],
                      run_primecount_wsl_blocking=gate)
        self.run_job(self.tab._on_check_primecount_status, gate, "_on_primecount_status_result",
                     lambda: not self.tab._primecount_status_running)

    def test_status(self):
        self._status(Gate((True, "7.19")))
        self.assertEqual(self.tab.primecount_status_var.get(),
                         self.T("settings.primecount_status_installed", version="7.19"))

    def test_status_error(self):
        self._status(Gate(error=BOOM))
        self.assertIn(BOOM_TEXT, self.tab.primecount_status_var.get())

    def _install(self, gate):
        self.fake_wsl(run_primecount_install_wsl_blocking=gate,
                      build_primecount_query_argv=lambda *_a: ["primecount"],
                      run_primecount_wsl_blocking=lambda *_a: (True, "7.19"))
        self.run_job(self.tab._on_install_primecount_clicked, gate,
                     "_on_primecount_install_result",
                     lambda: not self.tab._primecount_install_running
                     and not self.tab._primecount_status_running)

    def test_install(self):
        self._install(Gate((True, None)))
        self.assertIn(self.T("settings.primecount_install_done"),
                      self.tab.primecount_console.get_text())
        self.assertEqual(self.tab.primecount_status_var.get(),
                         self.T("settings.primecount_status_installed", version="7.19"),
                         "a finished install re-reads the status")

    def test_install_error(self):
        self._install(Gate(error=BOOM))
        self.assertIn(BOOM_TEXT, self.tab.primecount_console.get_text())


class Cudasieve(Base):

    def _status(self, gate):
        self.fake_wsl(build_cudasieve_status_argv=lambda: ["status"],
                      run_cudasieve_wsl_blocking=gate)
        self.run_job(self.tab._on_check_cudasieve_status, gate, "_on_cudasieve_status_result",
                     lambda: not self.tab._cudasieve_status_running)

    def test_status(self):
        self._status(Gate((True, {"binary_exists": True, "binary_path": "/opt/cudasieve"})))
        self.assertIn("/opt/cudasieve", self.tab.cudasieve_status_var.get())

    def test_status_error(self):
        self._status(Gate(error=BOOM))
        self.assertIn(BOOM_TEXT, self.tab.cudasieve_status_var.get())

    def _license(self, gate):
        self.fake_wsl(build_cudasieve_fetch_license_argv=lambda: ["license"],
                      run_cudasieve_wsl_blocking=gate)
        self.run_job(self.tab._on_install_cudasieve_clicked, gate,
                     "_on_cudasieve_license_fetched",
                     lambda: not self.tab._cudasieve_install_running)
        self.assertEqual(str(self.tab.install_cudasieve_btn.cget("state")), "normal")

    def test_license_fetch(self):
        self._license(Gate((False, "git not found")))
        self.assertIn("git not found", self.tab.cudasieve_console.get_text())

    def test_license_fetch_error(self):
        self._license(Gate(error=BOOM))
        self.assertIn(BOOM_TEXT, self.tab.cudasieve_console.get_text())


class EnvVersions(Base):

    def _run(self, gate):
        self.fake_wsl(build_env_versions_argv=lambda: ["versions"],
                      run_env_versions_wsl_blocking=gate)
        self.run_job(self.tab._on_check_env_versions, gate, "_on_env_versions_result",
                     lambda: not self.tab._env_versions_running)

    def test_versions(self):
        self._run(Gate((False, "WSL is off")))
        self.assertEqual(self.tab.env_versions_var.get(),
                         self.T("settings.env_versions_error", error="WSL is off"))

    def test_versions_error(self):
        self._run(Gate(error=BOOM))
        self.assertIn(BOOM_TEXT, self.tab.env_versions_var.get())


class Pseudosquares(Base):

    def _buttons(self):
        return (str(self.tab.pseudosquares_check_btn.cget("state")),
                str(self.tab.pseudosquares_install_btn.cget("state")))

    def _fake(self, gate):
        self.fake_wsl(build_pseudosquares_install_argv=lambda *_a: ["pseudosquares"],
                      run_pseudosquares_status_wsl_blocking=gate)

    def test_status(self):
        gate = Gate((False, "WSL is off"))
        self._fake(gate)
        self.run_job(self.tab._on_check_pseudosquares_status, gate, "_on_pseudosquares_status",
                     lambda: not self.tab._pseudosquares_busy)
        self.assertIn("WSL is off", self.tab.pseudosquares_status_var.get())
        self.assertEqual(self._buttons(), ("normal", "normal"))

    def test_status_error(self):
        gate = Gate(error=BOOM)
        self._fake(gate)
        self.run_job(self.tab._on_check_pseudosquares_status, gate, "_on_pseudosquares_status",
                     lambda: not self.tab._pseudosquares_busy)
        self.assertIn(BOOM_TEXT, self.tab.pseudosquares_status_var.get())

    def test_install_prepare(self):
        gate = Gate((False, "WSL is off"))
        self._fake(gate)
        self.run_job(self.tab._on_install_pseudosquares_clicked, gate,
                     "_after_pseudosquares_prepare", lambda: not self.tab._pseudosquares_busy)
        self.assertIn("WSL is off", self.tab.pseudosquares_console.get_text())
        self.assertEqual(self._buttons(), ("normal", "normal"))

    def test_install_prepare_error(self):
        # A probe reporting success without a report: preparing the install raises.
        gate = Gate((True, None))
        self._fake(gate)
        self.run_job(self.tab._on_install_pseudosquares_clicked, gate,
                     "_after_pseudosquares_prepare", lambda: not self.tab._pseudosquares_busy)
        self.assertIn("AttributeError", self.tab.pseudosquares_console.get_text())
        self.assertEqual(self._buttons(), ("normal", "normal"))


class Wizard(Base):

    class Settings:
        def set_env_status(self, report):
            pass

        def set_setup_completed(self, done):
            pass

    def _open(self, check_gate):
        from primeatlas.settings import env_setup_wizard as wiz
        patcher = mock.patch.object(wiz.env_setup, "check_environment", check_gate)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.watch(wiz._EnvSetupWizardMixin, "_on_check_done")
        wizard = wiz._EnvSetupWizardToplevel(
            APP, self.Settings(), lambda key, **kw: " ".join([key, *map(str, kw.values())]))
        self.addCleanup(lambda: wizard.winfo_exists() and wizard.destroy())
        return wiz, wizard

    def _wait_check(self, gate, wizard):
        self.assertTrue(pump(gate.entered.is_set), "the check starts by itself")
        gate.release.set()
        self.assertTrue(pump(lambda: self.handled), "the check result reached the wizard")
        self.assertTrue(all(t is threading.main_thread() for _n, t in self.handled))
        self.assertNotEqual(gate.threads[0], threading.main_thread())

    def test_check(self):
        gate = Gate({"all_ok": True, "distro": "Ubuntu", "checks": []})
        _wiz, wizard = self._open(gate)
        self._wait_check(gate, wizard)
        self.assertEqual(wizard.status_var.get(), "wizard.status_ready")
        self.assertEqual(str(wizard.recheck_btn.cget("state")), "normal")

    def test_check_error(self):
        gate = Gate(error=BOOM)
        _wiz, wizard = self._open(gate)
        self._wait_check(gate, wizard)
        self.assertEqual(wizard.status_var.get(), "wizard.status_missing")
        self.assertEqual(wizard._last_report["checks"][0]["detail"], "boom")
        self.assertEqual(str(wizard.recheck_btn.cget("state")), "normal")

    def _install(self, install_gate):
        missing = {"all_ok": False, "distro": "Ubuntu",
                   "checks": [{"id": "packages", "ok": False, "detail": ""}]}
        check_gate = Gate(missing)
        check_gate.release.set()
        wiz, wizard = self._open(check_gate)
        self.assertTrue(pump(lambda: self.handled))
        patcher = mock.patch.object(wiz.env_setup, "run_install", install_gate)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.handled.clear()
        self.watch(wiz._EnvSetupWizardMixin, "_on_install_done")
        wizard._on_install_clicked()
        self.assertTrue(install_gate.entered.wait(5))
        install_gate.release.set()
        self.assertTrue(pump(lambda: not wizard._installing), "the install result arrived")
        self.assertTrue(all(t is threading.main_thread() for _n, t in self.handled))
        return wizard

    def test_install(self):
        wizard = self._install(Gate({"ok": False, "restart_required": False, "transcript": "",
                                     "error": "UAC declined"}))
        self.assertEqual(wizard.status_var.get(), "wizard.status_install_failed")
        self.assertEqual(str(wizard.install_btn.cget("state")), "normal")

    def test_install_error(self):
        wizard = self._install(Gate(error=BOOM))
        self.assertEqual(wizard.status_var.get(), "wizard.status_install_failed")
        self.assertIn("boom", wizard.log_widget.get("1.0", "end"))
        self.assertEqual(str(wizard.skip_btn.cget("state")), "normal")

    def test_close_while_checking(self):
        gate = Gate({"all_ok": True, "distro": "Ubuntu", "checks": []})
        _wiz, wizard = self._open(gate)
        self.assertTrue(pump(gate.entered.is_set))
        wizard._on_close()
        gate.release.set()
        pump(lambda: False, timeout=0.5)
        self.assertEqual(self.handled, [], "no handler runs on a closed wizard")


class ZAppClose(Base):
    """Runs last: destroys the app while a job is still running."""

    def test_close_while_running(self):
        gate = Gate((True, "7.19"))
        self.fake_wsl(build_primecount_query_argv=lambda *_a: ["primecount"],
                      run_primecount_wsl_blocking=gate)
        self.watch(self.tab, "_on_primecount_status_result")
        self.tab._on_check_primecount_status()
        self.assertTrue(gate.entered.wait(5))
        APP.destroy()
        gate.release.set()
        for thread in gate.threads:
            thread.join(5)
        self.assertEqual(self.handled, [], "no handler runs after the app closed")


if __name__ == "__main__":
    unittest.main()
