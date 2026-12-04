"""The Video export section in the Rings, Tree and Sphere tabs, and the close guard.

Criteria (video export, criteria 1, 3, 10, 15):
  A. Each of the three tabs holds one VideoExportSection; the sound switch only in Rings.
  B. The export's launch is the argv Start launches with the same fields, in every mode
     (rings, line, tree, assembly, sphere, sphere_fibers), and names the --viz-mode; in
     Rings the section's sound switch decides --audio and the tab's own audio switch does
     not. A field Start refuses refuses the export too, with Start's own message.
  C. Exporting never touches the tab's renderer: the tab's window runs on while an
     export runs, and Start works while an export runs.
  D. Remembered: each tab's section opens with the values its last export saved
     (AppSettings.video_export_params, one entry per tab), and starting an export saves
     them and the tab's own fields, as Start does.
  E. Empty storage: the export offers no generation; Rings refuses with a message, Tree
     and Sphere export without the storage (as Cancel in Start's offer launches).
  F. Close guard: a running export is listed in the close dialog; No keeps it, Yes
     cancels it and closes (after the Generation jobs settle, when there are any); with
     no job and no export the app closes at once. The main window passes all three
     sections.

Usage:
    python unitTests/test_video_export_tabs.py
"""
import json
import os
from pathlib import Path
import sys
import tempfile
import tkinter as tk
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "prime_sieve"), str(ROOT / "constellation"),
                str(ROOT / "unitTests")]

from primeatlas.core.i18n import Translator  # noqa: E402
from primeatlas.generation import close_guard  # noqa: E402
from primeatlas.visualization.rings import rings_tab as rings_module  # noqa: E402
from primeatlas.visualization.sphere import sphere_tab as sphere_module  # noqa: E402
from primeatlas.visualization.tree import tree_tab as tree_module  # noqa: E402
from primeatlas.visualization.shared import video_export_section as ves  # noqa: E402

AUDIO_FLAGS = ("--audio", "--sound-low", "--sound-prime", "--sound-lcm")


class FakeSettings:
    def __init__(self):
        self.ring_viz_params = self.tree_viz_params = self.sphere_viz_params = None
        self.video = {}

    def set_ring_viz_params(self, params):
        self.ring_viz_params = params

    def set_tree_viz_params(self, params):
        self.tree_viz_params = params

    def set_sphere_viz_params(self, params):
        self.sphere_viz_params = params

    def video_export_params(self, tab):
        return self.video.get(tab)

    def set_video_export_params(self, tab, values):
        self.video[tab] = dict(values)


class FakeRunner:
    instances = []

    def __init__(self, cmd, output_queue, pipe_stdin=False):
        self.cmd, self.queue, self.sent = list(cmd), output_queue, []
        self.running = False
        FakeRunner.instances.append(self)

    def start(self):
        self.running = True

    def is_running(self):
        return self.running

    def send_line(self, line):
        self.sent.append(line)

    def stop(self):
        self.running = False


def _without_audio(argv):
    out, skip = [], 0
    for item in argv:
        if skip:
            skip -= 1
            continue
        if item == "--audio":
            continue
        if item in AUDIO_FLAGS:
            skip = 1
            continue
        out.append(item)
    return out


class TabsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()
        cls.T = Translator("en")

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        FakeRunner.instances.clear()
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.portal = self._dir.name
        self.settings = FakeSettings()
        self.errors, self.offers = [], []
        self.floor = 0
        for module in (rings_module, tree_module, sphere_module):
            for name, value in (("LocalLoggedRunner", FakeRunner),
                                ("find_highest_populated_floor", lambda _p: self.floor)):
                original = getattr(module, name)
                setattr(module, name, value)
                self.addCleanup(setattr, module, name, original)
            original = module.messagebox.showerror
            module.messagebox.showerror = lambda *a, **k: self.errors.append(a)
            self.addCleanup(setattr, module.messagebox, "showerror", original)
        original_runner = ves.LocalLoggedRunner
        self.addCleanup(setattr, ves, "LocalLoggedRunner", original_runner)
        self.status = tk.StringVar(master=self.root)

    def _tab(self, cls):
        tab = cls(self.root, get_portal_folder=lambda: self.portal, status_var=self.status,
                  translator=self.T, totals_progress=None, app_settings=self.settings,
                  offer_generate_storage=lambda *a: self.offers.append(a) or True)
        self.addCleanup(tab.destroy)
        section = tab.video_section
        section._runner_cls = FakeRunner
        section._ask_path = lambda initialdir, initialfile, fmt: os.path.join(
            self.portal, initialfile)
        section._show_error = lambda title, message: self.errors.append(message)
        section._poll_ms = None
        return tab

    def _start_argv(self, tab):
        before = len(FakeRunner.instances)
        tab._on_open()
        self.assertEqual(len(FakeRunner.instances), before + 1, "Start launched")
        runner = FakeRunner.instances[-1]
        tab._on_reset()
        return runner.cmd

    def _set(self, entry, text):
        entry.configure(state="normal")
        entry.delete(0, "end")
        entry.insert(0, text)


class Sections(TabsTest):

    def test_one_section_each(self):
        for cls, sound in ((rings_module.RingsTab, True), (tree_module.TreeTab, False),
                           (sphere_module.SphereTab, False)):
            tab = self._tab(cls)
            self.assertIsInstance(tab.video_section, ves.VideoExportSection)
            self.assertEqual(tab.video_section.sound_check is not None, sound, cls.__name__)


class SameArgv(TabsTest):

    def test_rings_and_line(self):
        tab = self._tab(rings_module.RingsTab)
        self._set(tab.n_entry, "1000")
        tab.audio_enabled.set(True)
        start = self._start_argv(tab)
        self.assertIn("--audio", start)
        argv, n, mode = tab._video_launch(True)
        self.assertEqual((argv, n, mode), (start, 1000, "rings"))
        tab.audio_enabled.set(False)
        argv, _n, _mode = tab._video_launch(True)
        self.assertEqual(argv, start, "the section's sound switch decides")
        argv, _n, _mode = tab._video_launch(False)
        self.assertNotIn("--audio", argv)
        self.assertEqual(argv, _without_audio(start))

        tab.mode_var.set("range")
        tab._on_mode_changed()
        self._set(tab.load_range_from_entry, "100")
        self._set(tab.load_range_to_entry, "5000")
        tab.line_mode_var.set(True)
        start = self._start_argv(tab)
        argv, _n, mode = tab._video_launch(False)
        self.assertEqual((argv, mode), (start, "line"))

    def test_tree_and_assembly(self):
        tab = self._tab(tree_module.TreeTab)
        self._set(tab.n_entry, "10**6")
        for mode in tree_module.MODES:
            tab.set_mode(mode)
            start = self._start_argv(tab)
            argv, n, viz = tab._video_launch(False)
            self.assertEqual((argv, n, viz), (start, 10 ** 6, mode))

    def test_sphere_and_fibers(self):
        tab = self._tab(sphere_module.SphereTab)
        self._set(tab.n_entry, "500")
        for index, mode in enumerate(sphere_module.MODES):
            tab.mode_combo.current(index)
            start = self._start_argv(tab)
            argv, n, viz = tab._video_launch(False)
            self.assertEqual((argv, n, viz), (start, 500, sphere_module.VIZ_MODES[mode]))

    def test_refused_like_start(self):
        for cls in (rings_module.RingsTab, tree_module.TreeTab, sphere_module.SphereTab):
            tab = self._tab(cls)
            self._set(tab.n_entry, "garbage")
            self.assertIsNone(tab._video_launch(False), cls.__name__)
            self.assertEqual(len(self.errors), 1, cls.__name__)
            self.errors.clear()
            tab.video_section.export_button.invoke()
            self.assertEqual(FakeRunner.instances, [], "no export process")
            self.errors.clear()


class Independent(TabsTest):

    def test_window_and_export_side_by_side(self):
        tab = self._tab(rings_module.RingsTab)
        tab._on_open()
        window = tab._runner
        self.assertIsNotNone(window)
        tab.video_section.export_button.invoke()
        self.assertTrue(tab.video_section.is_running())
        self.assertIs(tab._runner, window, "the tab's window is untouched")
        self.assertIn("--export-video", FakeRunner.instances[-1].cmd)
        self.assertNotIn("--export-video", window.cmd)
        tab._on_reset()
        self.assertTrue(tab.video_section.is_running(), "Reset leaves the export running")
        tab._on_open()
        self.assertEqual(len(FakeRunner.instances), 3, "Start works while an export runs")
        self.assertNotIn("--export-video", FakeRunner.instances[-1].cmd)


class Remembers(TabsTest):

    def test_per_tab(self):
        self.settings.video = {"tree": {"fps": "24", "format": "webm", "quality": "40"}}
        tree = self._tab(tree_module.TreeTab)
        rings = self._tab(rings_module.RingsTab)
        self.assertEqual((tree.video_section.values()["fps"],
                          tree.video_section.values()["format"]), ("24", "webm"))
        self.assertEqual(rings.video_section.values()["fps"], "30")
        self._set(rings.n_entry, "777")
        self._set(rings.video_section.fps_entry, "12")
        rings.video_section.export_button.invoke()
        self.assertEqual(self.settings.video["rings"]["fps"], "12")
        self.assertEqual(self.settings.video["tree"]["fps"], "24", "other tabs untouched")
        self.assertEqual(self.settings.ring_viz_params["n"], "777", "the tab's fields too")


class EmptyStorage(TabsTest):

    def test_no_offer(self):
        self.floor = None
        rings = self._tab(rings_module.RingsTab)
        self.assertIsNone(rings._video_launch(False))
        self.assertEqual(len(self.errors), 1)
        self.assertIn("storage", str(self.errors[0]).lower())
        tree = self._tab(tree_module.TreeTab)
        argv, _n, _mode = tree._video_launch(False)
        self.assertIn("--tree-bare", argv)
        sphere = self._tab(sphere_module.SphereTab)
        argv, _n, _mode = sphere._video_launch(False)
        self.assertNotIn("--portal-folder", argv)
        self.assertEqual(self.offers, [], "no generation offered")


class FakeGenTab:
    _loop_runner = _const_runner = _ktuple_runner = _verify_runner = None
    loop_run_info = None

    def __init__(self, portal):
        self.portal, self.stopped = portal, []
        self.loop_console = self.const_console = self.ktuple_console =             self.verify_console = self

    def get_text(self):
        return ""

    def _get_portal_folder(self):
        return self.portal

    def stop_job_for_close(self, key):
        self.stopped.append(key)

    def job_settled(self, key):
        return True


class CloseGuard(TabsTest):

    def _running_export(self):
        tab = self._tab(sphere_module.SphereTab)
        tab.video_section.export_button.invoke()
        return tab.video_section, FakeRunner.instances[-1]

    def test_no_export_closes(self):
        closed = []
        section = self._tab(tree_module.TreeTab).video_section
        result = close_guard.request_close(self.root, FakeGenTab(self.portal), self.T,
                                           close_app=lambda: closed.append(1),
                                           ask=lambda *a: self.fail("no dialog"),
                                           video_exports=[("Tree", section)])
        self.assertEqual((result, closed), ("closed", [1]))

    def test_no_keeps_yes_cancels(self):
        section, runner = self._running_export()
        asked, closed = [], []
        result = close_guard.request_close(self.root, FakeGenTab(self.portal), self.T,
                                           close_app=lambda: closed.append(1),
                                           ask=lambda title, msg: asked.append(msg) or False,
                                           video_exports=[("Sphere", section)])
        self.assertEqual((result, closed, runner.sent), ("kept", [], []))
        self.assertIn("Sphere", asked[0])
        self.assertIn(self.T("close.job_video", tab="Sphere"), asked[0])
        result = close_guard.request_close(self.root, FakeGenTab(self.portal), self.T,
                                           close_app=lambda: closed.append(1),
                                           ask=lambda title, msg: True,
                                           video_exports=[("Sphere", section)])
        self.assertEqual((result, closed, runner.sent), ("closed", [1], ["CANCEL"]))

    def test_with_generation_job(self):
        section, runner = self._running_export()
        gen = FakeGenTab(self.portal)

        class Job:
            tail_lines = []

            def is_running(self):
                return True

        gen._loop_runner = Job()
        closed = []
        result = close_guard.request_close(self.root, gen, self.T,
                                           close_app=lambda: closed.append(1),
                                           ask=lambda title, msg: True,
                                           video_exports=[("Sphere", section)], poll_ms=10)
        self.assertEqual((result, runner.sent, gen.stopped), ("stopping", ["CANCEL"],
                                                              ["generation"]))
        for _ in range(50):
            self.root.update()
            if closed:
                break
            self.root.after(20)
        self.assertEqual(closed, [1])

    def test_locale_keys(self):
        for lang in ("en", "pl"):
            path = ROOT / "primeatlas" / "core" / "locales" / f"strings_{lang}.json"
            strings = json.loads(path.read_text(encoding="utf-8"))
            self.assertIn("close.job_video", strings)
            self.assertIn("video.error_empty_storage", strings)


class MainWindow(unittest.TestCase):

    def test_wired(self):
        from app_sandbox import isolate_app
        prime_atlas_v2, _portal = isolate_app()
        from primeatlas.app import app_dynamic
        settings = app_dynamic.APP_SETTINGS
        settings.save = lambda: None
        from primeatlas.settings.settings_tab import SettingsTab
        SettingsTab._check_for_app_update = lambda self, *a, **k: None
        app = prime_atlas_v2._build_gui()()
        try:
            app.update()
            sections = [tab.video_section for tab in (app.rings_tab_widget,
                                                      app.tree_tab_widget,
                                                      app.sphere_tab_widget)]
            self.assertEqual(len({id(s) for s in sections}), 3)
            seen = []
            original = close_guard.request_close
            close_guard.request_close = lambda root, gen, T, **kw: seen.append(kw)
            try:
                app.tk.call(app.protocol("WM_DELETE_WINDOW"))
            finally:
                close_guard.request_close = original
            exports = [section for _name, section in seen[0]["video_exports"]]
            self.assertEqual(exports, sections)
        finally:
            app.destroy()


if __name__ == "__main__":
    unittest.main()
