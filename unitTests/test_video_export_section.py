"""visualization/shared/video_export_section.py: the Video export section shared by the
Rings, Tree and Sphere tabs.

Criteria (video export, criteria 1-5, 11-14):
  A. Fields hold the defaults (30 s, 1920x1080, 30 fps, MP4, quality 18); the sound
     switch exists only where the tab has sound; choosing WebM puts 31 into quality,
     MP4 puts 18 back.
  B. A field without a usable value (blank, text, out of range) is refused with the
     field named: no launch built, no save dialog, nothing started. An end N not past
     the start N, or an end N in the assembly, is refused after the tab built its launch.
     A tab that refuses its own launch (get_launch -> None) starts nothing.
  C. Export asks for the file in the storage folder (the dialog's own default when that
     folder is missing) with the suggested name and the format's extension; Cancel in
     that dialog starts nothing.
  D. The export process is the tab's launch argv (the sound switch passed to the tab)
     plus --pipe-stdin-commands once and the export flags; it runs apart from the tab's
     own renderer.
  E. While it runs: the status reads "Exporting video: 37% (frame 333/900)" (no total
     with an end N); Export reads Cancel and the fields are locked; Cancel sends CANCEL
     once, a second click does nothing.
  F. When it ends: Done shows the saved dialog with the path, the status names the file
     ("ended early at N=..." when it stopped early); an error shows its message; a
     cancel shows "cancelled"; a process that exits with no result line shows the exit
     code and its last lines. Every end unlocks the fields and puts Export back.
  H. Remembered: the section opens with the values saved by the last export (unknown or
     missing keys keep their defaults); starting an export saves the fields as typed;
     a refused export or a cancelled save dialog saves nothing.
  G. Every video.* key the section uses exists in strings_en.json and strings_pl.json.

Usage:
    python unitTests/test_video_export_section.py
"""
import json
import os
from pathlib import Path
import queue
import sys
import tempfile
import tkinter as tk
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "prime_sieve")]

from primeatlas.core.i18n import Translator  # noqa: E402
from primeatlas.visualization.shared import video_export_section as ves  # noqa: E402

LAUNCH_ARGV = ["PY", "renderer.py", "--upto", "2", "--viz-mode", "rings"]


class FakeRunner:
    instances = []

    def __init__(self, cmd, output_queue, pipe_stdin=False):
        self.cmd, self.queue, self.pipe_stdin = cmd, output_queue, pipe_stdin
        self.sent, self.started, self.stopped = [], False, False
        FakeRunner.instances.append(self)

    def start(self):
        self.started = True
        self.queue.put(f"$ {' '.join(self.cmd)}\n")

    def send_line(self, line):
        self.sent.append(line)

    def is_running(self):
        return self.started and not self.stopped

    def stop(self):
        self.stopped = True

    def emit(self, *lines):
        for line in lines:
            self.queue.put(line + "\n")

    def exit(self, code=0):
        self.stopped = True
        self.queue.put(("__exit__", code))


class SectionTest(unittest.TestCase):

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
        self.launches, self.asked, self.saved, self.errors = [], [], [], []
        self.remembered = []
        self.launch_result = (list(LAUNCH_ARGV), 2, "rings")
        self.save_path = "D:/store/clip.mp4"
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.folder = self._dir.name
        self.status = tk.StringVar(master=self.root)
        self.section = self._section(has_sound=True)

    def tearDown(self):
        self.section.destroy()

    def _section(self, has_sound, saved_values=None):
        def get_launch(sound):
            self.launches.append(sound)
            return self.launch_result

        def ask_path(initialdir, initialfile, fmt):
            self.asked.append((initialdir, initialfile, fmt))
            return self.save_path

        return ves.VideoExportSection(
            self.root, self.T, get_launch=get_launch, get_folder=lambda: self.folder,
            status_var=self.status, has_sound=has_sound, runner_cls=FakeRunner,
            ask_path=ask_path,
            show_saved=lambda parent, title, paths, T: self.saved.append(paths),
            show_error=lambda title, message: self.errors.append(message),
            saved_values=saved_values, save_values=self.remembered.append, poll_ms=None)

    def _set(self, entry, text):
        entry.delete(0, "end")
        entry.insert(0, text)

    def _start(self):
        self.section.export_button.invoke()
        self.assertEqual(len(FakeRunner.instances), 1, "one export process")
        return FakeRunner.instances[0]

    def _drain(self):
        self.section.drain()


class Fields(SectionTest):

    def test_defaults(self):
        s = self.section
        self.assertEqual(s.values(), {"length": "seconds", "seconds": "30", "end_n": "",
                                      "size": "1920x1080", "fps": "30", "format": "mp4",
                                      "quality": "18", "sound": False})
        self.assertIsNotNone(s.sound_check)
        silent = self._section(has_sound=False)
        self.assertIsNone(silent.sound_check)
        self.assertFalse(silent.values()["sound"])
        silent.destroy()

    def test_format_sets_quality(self):
        s = self.section
        s.format_combo.set("webm")
        s.format_combo.event_generate("<<ComboboxSelected>>")
        self.assertEqual(s.quality_entry.get(), "31")
        s.format_combo.set("mp4")
        s.format_combo.event_generate("<<ComboboxSelected>>")
        self.assertEqual(s.quality_entry.get(), "18")


class Refusals(SectionTest):

    def _refused(self, needle):
        self.section.export_button.invoke()
        self.assertEqual(FakeRunner.instances, [])
        self.assertEqual(self.asked, [], "no save dialog")
        self.assertEqual(len(self.errors), 1, self.errors)
        self.assertIn(needle, self.errors[0])
        self.errors.clear()

    def test_bad_fields(self):
        s = self.section
        for entry, raw, needle in ((s.seconds_entry, "", "Length"),
                                   (s.seconds_entry, "601", "Length"),
                                   (s.fps_entry, "abc", "Frames per second"),
                                   (s.fps_entry, "0", "Frames per second"),
                                   (s.quality_entry, "52", "Quality")):
            original = entry.get()
            self._set(entry, raw)
            self._refused(needle)
            self.assertEqual(self.launches, [], "no launch built for a bad field")
            self._set(entry, original)

    def test_end_n_checks(self):
        s = self.section
        s.length_var.set("end_n")
        self._set(s.end_n_entry, "")
        self._refused("End N")
        self._set(s.end_n_entry, "2")
        self._refused("past the start N")
        self.launch_result = (list(LAUNCH_ARGV), 2, "assembly")
        self._set(s.end_n_entry, "100")
        self._refused("assembly")

    def test_tab_refuses(self):
        self.launch_result = None
        self.section.export_button.invoke()
        self.assertEqual((FakeRunner.instances, self.asked, self.errors), ([], [], []))


class Launch(SectionTest):

    def test_save_dialog_and_argv(self):
        s = self.section
        s.sound_var.set(True)
        runner = self._start()
        self.assertEqual(self.launches, [True], "the sound switch goes to the tab")
        self.assertEqual(self.asked, [(self.folder, "rings_n2_30s_1080p_30fps.mp4", "mp4")])
        self.assertEqual(runner.cmd[:len(LAUNCH_ARGV)], LAUNCH_ARGV)
        self.assertEqual(runner.cmd.count("--pipe-stdin-commands"), 1)
        self.assertEqual(runner.cmd[runner.cmd.index("--export-video") + 1], self.save_path)
        self.assertTrue(runner.pipe_stdin and runner.started)

    def test_missing_storage_folder(self):
        self.folder = os.path.join(self.folder, "unplugged")
        self._start()
        self.assertIsNone(self.asked[0][0], "the dialog opens at its own default")

    def test_pipe_flag_not_doubled(self):
        self.launch_result = (LAUNCH_ARGV + ["--pipe-stdin-commands"], 2, "rings")
        runner = self._start()
        self.assertEqual(runner.cmd.count("--pipe-stdin-commands"), 1)

    def test_cancelled_save_dialog(self):
        self.save_path = ""
        self.section.export_button.invoke()
        self.assertEqual((FakeRunner.instances, self.errors), ([], []))
        self.assertEqual(self.section.export_button.cget("text"), "Export video")


class Running(SectionTest):

    def test_progress_and_cancel(self):
        s = self.section
        runner = self._start()
        self.assertTrue(s.is_running())
        self.assertEqual(s.export_button.cget("text"), "Cancel")
        self.assertEqual(str(s.seconds_entry.cget("state")), "disabled")
        runner.emit("loading primes...",
                    'VIDEO_PROGRESS:{"frame": 333, "total": 900, "percent": 37}')
        self._drain()
        self.assertEqual(self.status.get(), "Exporting video: 37% (frame 333/900)")
        s.export_button.invoke()
        s.export_button.invoke()
        self.assertEqual(runner.sent, ["CANCEL"], "CANCEL once, the second click does nothing")
        runner.emit("VIDEO_CANCELLED")
        runner.exit(0)
        self._drain()
        self.assertFalse(s.is_running())
        self.assertEqual(self.status.get(), "Video export cancelled")
        self.assertEqual(s.export_button.cget("text"), "Export video")
        self.assertEqual(str(s.seconds_entry.cget("state")), "normal")
        self.assertEqual((self.saved, self.errors), ([], []))

    def test_progress_with_end_n(self):
        s = self.section
        s.length_var.set("end_n")
        self._set(s.end_n_entry, "1300")
        runner = self._start()
        self.assertEqual(self.asked[0][1], "rings_n2-1300_1080p_30fps.mp4")
        runner.emit('VIDEO_PROGRESS:{"frame": 1234, "total": null, "percent": 5}')
        self._drain()
        self.assertEqual(self.status.get(), "Exporting video: 5% (frame 1,234)")


class Ends(SectionTest):

    def test_done(self):
        runner = self._start()
        runner.emit('VIDEO_DONE:{"path": "D:/store/clip.mp4", "frames": 900, "n": 902, '
                    '"early": false}')
        runner.exit(0)
        self._drain()
        self.assertEqual(self.saved, [["D:/store/clip.mp4"]])
        self.assertEqual(self.status.get(), "Video saved: D:/store/clip.mp4")
        self.assertEqual(self.section.export_button.cget("text"), "Export video")

    def test_done_early(self):
        runner = self._start()
        runner.emit('VIDEO_DONE:{"path": "D:/store/clip.mp4", "frames": 40, "n": 1234567, '
                    '"early": true}')
        runner.exit(0)
        self._drain()
        self.assertEqual(self.saved, [["D:/store/clip.mp4"]])
        self.assertIn("ended early at N=1,234,567", self.status.get())

    def test_error(self):
        runner = self._start()
        runner.emit('VIDEO_ERROR:{"message": "ffmpeg could not encode the video:\\nboom"}')
        runner.exit(1)
        self._drain()
        self.assertEqual(self.saved, [])
        self.assertEqual(len(self.errors), 1)
        self.assertIn("boom", self.errors[0])
        self.assertFalse(self.section.is_running())

    def test_exit_without_result(self):
        runner = self._start()
        runner.emit("Traceback (most recent call last):", "RuntimeError: no GL")
        runner.exit(3)
        self._drain()
        self.assertEqual(len(self.errors), 1)
        self.assertIn("3", self.errors[0])
        self.assertIn("RuntimeError: no GL", self.errors[0])
        self.assertEqual(str(self.section.seconds_entry.cget("state")), "normal")

    def test_second_export_after_end(self):
        self._start().exit(0)
        self._drain()
        self.section.export_button.invoke()
        self.assertEqual(len(FakeRunner.instances), 2, "a new export after the first ended")


class Remembers(SectionTest):

    def test_opens_with_saved_values(self):
        saved = {"length": "end_n", "seconds": "12.5", "end_n": "10**6", "size": "1080x1080",
                 "fps": "24", "format": "webm", "quality": "40", "sound": True,
                 "unknown": "x"}
        s = self._section(has_sound=True, saved_values=saved)
        expected = dict(saved)
        del expected["unknown"]
        self.assertEqual(s.values(), expected)
        s.destroy()
        partial = self._section(has_sound=False, saved_values={"fps": "60", "sound": True})
        values = partial.values()
        self.assertEqual((values["fps"], values["seconds"], values["sound"]), ("60", "30", False))
        partial.destroy()

    def test_saved_on_export_start(self):
        s = self.section
        self._set(s.fps_entry, "25")
        self._start()
        self.assertEqual(self.remembered, [s.values()])
        self.assertEqual(self.remembered[0]["fps"], "25")

    def test_not_saved_when_nothing_starts(self):
        s = self.section
        self._set(s.fps_entry, "0")
        s.export_button.invoke()
        self._set(s.fps_entry, "30")
        self.save_path = ""
        s.export_button.invoke()
        self.launch_result = None
        s.export_button.invoke()
        self.assertEqual(self.remembered, [])


class Locales(unittest.TestCase):

    def test_keys(self):
        for lang in ("en", "pl"):
            path = ROOT / "primeatlas" / "core" / "locales" / f"strings_{lang}.json"
            strings = json.loads(path.read_text(encoding="utf-8"))
            missing = [key for key in ves.STRING_KEYS if key not in strings]
            self.assertEqual(missing, [], lang)


if __name__ == "__main__":
    unittest.main()
