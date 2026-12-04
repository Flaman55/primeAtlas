"""Settings > Updates: ffmpeg for the video export, installed on demand as imageio-ffmpeg.

Criteria (video export, D1):
  A. ffmpeg_source(): the ffmpeg on PATH first, else imageio-ffmpeg's, else none;
     find_ffmpeg() returns its path.
  B. The Optional libraries frame shows ffmpeg's state: found on PATH (with the path),
     installed through imageio-ffmpeg, or missing; Install is enabled only when missing.
     Check status re-reads it.
  C. Install runs `pip install` with requirements.txt's (pinned) imageio-ffmpeg line in
     the app's own Python, logs to the libraries console and is disabled while it runs; a second click does
     nothing; sympy's Install is disabled meanwhile too (one install at a time). A
     finished install re-reads the state; a failed one logs its exit code.
  D. The missing-ffmpeg export error names Settings > Updates; every key exists in both
     locales.

Usage:
    python unitTests/test_video_ffmpeg_install.py
"""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "prime_sieve"), str(ROOT / "unitTests")]

from primeatlas.visualization.shared import video_encoder as ve  # noqa: E402
import startup_dependency_check as sdc  # noqa: E402

FFMPEG_SPEC = sdc.requirement_spec("imageio-ffmpeg")

KEYS = ("settings.libs_ffmpeg_path", "settings.libs_ffmpeg_package",
        "settings.libs_ffmpeg_missing", "settings.libs_install_ffmpeg_button")


class Source(unittest.TestCase):

    def test_order(self):
        fake = mock.Mock(get_ffmpeg_exe=lambda: "C:/pkg/ffmpeg.exe")
        with mock.patch.object(ve.shutil, "which", return_value="C:/bin/ffmpeg.exe"), \
                mock.patch.dict(sys.modules, {"imageio_ffmpeg": fake}):
            self.assertEqual(ve.ffmpeg_source(), ("path", "C:/bin/ffmpeg.exe"))
        with mock.patch.object(ve.shutil, "which", return_value=None), \
                mock.patch.dict(sys.modules, {"imageio_ffmpeg": fake}):
            self.assertEqual(ve.ffmpeg_source(), ("package", "C:/pkg/ffmpeg.exe"))
            self.assertEqual(ve.find_ffmpeg(), "C:/pkg/ffmpeg.exe")
        with mock.patch.object(ve.shutil, "which", return_value=None), \
                mock.patch.dict(sys.modules, {"imageio_ffmpeg": None}):
            self.assertEqual(ve.ffmpeg_source(), (None, None))
            self.assertIsNone(ve.find_ffmpeg())

    def test_pinned(self):
        self.assertRegex(FFMPEG_SPEC, r"^imageio-ffmpeg==\d+\.\d+\.\d+$")


class FakeRunner:
    instances = []

    def __init__(self, cmd, output_queue, pipe_stdin=False):
        self.cmd, self.queue = list(cmd), output_queue
        FakeRunner.instances.append(self)

    def start(self):
        self.queue.put(f"$ {' '.join(self.cmd)}\n")

    def finish(self, code):
        self.queue.put("Successfully installed\n")
        self.queue.put(("__exit__", code))


class Settings(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        from app_sandbox import isolate_app
        prime_atlas_v2, _portal = isolate_app()
        from primeatlas.app import app_dynamic
        app_dynamic.APP_SETTINGS.save = lambda: None
        from primeatlas.settings.settings_tab import SettingsTab
        SettingsTab._check_for_app_update = lambda self, *a, **k: None
        cls.app = prime_atlas_v2._build_gui()()
        cls.app.update()
        cls.tab = cls.app.settings_tab
        cls.T = app_dynamic.TRANSLATOR.t

    @classmethod
    def tearDownClass(cls):
        cls.app.destroy()

    def setUp(self):
        FakeRunner.instances.clear()
        self.source = (None, None)
        patcher = mock.patch.object(ve, "ffmpeg_source", lambda: self.source)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.tab.wsl = dict(self.tab.wsl, LocalLoggedRunner=FakeRunner,
                            try_import_sympy=lambda: None)
        self.infos = []
        info = mock.patch("primeatlas.settings.updates_section.messagebox.showinfo",
                          lambda *a, **k: self.infos.append(a))
        info.start()
        self.addCleanup(info.stop)
        self.tab._libs_install_running = False

    def _state(self):
        return (self.tab.ffmpeg_status_var.get(),
                str(self.tab.install_ffmpeg_btn.cget("state")))

    def _drain(self):
        for _ in range(3):
            try:
                self.tab._poll_libs_queue()
            except Exception:
                raise
        self.app.update()

    def test_states(self):
        for source, key, button in ((("path", "C:/bin/ffmpeg.exe"), "settings.libs_ffmpeg_path",
                                     "disabled"),
                                    (("package", "C:/x/ffmpeg.exe"), "settings.libs_ffmpeg_package",
                                     "disabled"),
                                    ((None, None), "settings.libs_ffmpeg_missing", "normal")):
            self.source = source
            self.tab._on_check_libs_status()
            self.assertEqual(self._state(), (self.T(key, path=source[1] or ""), button))

    def test_install(self):
        self.tab._on_check_libs_status()
        self.tab.install_ffmpeg_btn.invoke()
        self.tab.install_ffmpeg_btn.invoke()
        self.assertEqual(len(FakeRunner.instances), 1, "a second click does nothing")
        cmd = FakeRunner.instances[0].cmd
        self.assertEqual(cmd[:3], [sys.executable, "-m", "pip"])
        self.assertEqual(cmd[-1], FFMPEG_SPEC, "the pin read from requirements.txt")
        self.assertEqual(str(self.tab.install_ffmpeg_btn.cget("state")), "disabled")
        self.assertEqual(str(self.tab.install_sympy_btn.cget("state")), "disabled",
                         "one install at a time")
        self.source = ("package", "C:/x/ffmpeg.exe")
        FakeRunner.instances[0].finish(0)
        self._drain()
        self.assertFalse(self.tab._libs_install_running)
        self.assertEqual(self._state()[0], self.T("settings.libs_ffmpeg_package",
                                                  path="C:/x/ffmpeg.exe"))
        self.assertIn("imageio-ffmpeg", self.tab.libs_console.get_text())

    def test_failed_install(self):
        self.tab._on_check_libs_status()
        self.tab.install_ffmpeg_btn.invoke()
        FakeRunner.instances[0].finish(1)
        self._drain()
        self.assertIn(self.T("settings.libs_install_failed", code=1),
                      self.tab.libs_console.get_text())
        self.assertEqual(self._state()[1], "normal", "still missing: Install again")

    def test_sympy_install(self):
        self.tab._on_check_libs_status()
        self.tab.install_sympy_btn.invoke()
        self.assertEqual(FakeRunner.instances[0].cmd[-1], sdc.requirement_spec("sympy"))
        FakeRunner.instances[0].finish(0)
        self._drain()
        self.assertEqual(len(self.infos), 1, "the restart note follows a sympy install")

    def test_sympy_install_blocks_ffmpeg(self):
        self.tab._on_check_libs_status()
        self.tab.install_sympy_btn.invoke()
        self.assertEqual(str(self.tab.install_ffmpeg_btn.cget("state")), "disabled")
        self.tab.install_ffmpeg_btn.invoke()
        self.assertEqual(len(FakeRunner.instances), 1)
        FakeRunner.instances[0].finish(0)
        self._drain()


class Texts(unittest.TestCase):

    def test_keys_and_message(self):
        for lang in ("en", "pl"):
            path = ROOT / "primeatlas" / "core" / "locales" / f"strings_{lang}.json"
            strings = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual([k for k in KEYS if k not in strings], [], lang)
        with mock.patch.object(ve, "find_ffmpeg", return_value=None):
            with self.assertRaises(ve.VideoExportError) as caught:
                ve.VideoWriter(os.devnull + ".mp4", (2, 2), 1, "mp4", 18)
        self.assertIn("Settings > Updates", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
