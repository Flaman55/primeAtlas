"""visualization/shared/video_export.py: a visualization exported to a video file, without a
window, from the renderer's command line.

Criteria (video export, approved list):
  3. `renderer.py <launch arguments> --export-video FILE` exports; --video-format,
     --video-size, --video-fps, --video-seconds / --video-end-n, --video-quality.
  4. The command line refuses what the form refuses: seconds 1..600, fps 1..60, quality
     0..51, seconds and end N together, an end N for the assembly, an end N not past
     the start N.
  6. No window opens and no sound device; frame 0 is the start with the view fitted to
     the video size (pixels equal to a live scene recentred to that size); playback
     runs from frame 0.
  7./8. Frame k is the state at k/fps; the same arguments give the same frames and the
     same sound samples.
  10. Sound is recorded with --audio in the rings mode only; otherwise no sound track.
  11. The clip lasts seconds * fps frames, or ends on the frame where N reaches the end
      N; a playback that stops earlier ends the clip there ("ended early").
  12. Progress lines VIDEO_PROGRESS with frame, total and percent; CANCEL on stdin (or
      the app gone) aborts: the writer is aborted, nothing finished.
  14. VIDEO_DONE on success, VIDEO_ERROR with the message on a failure (exit code 1).
  16. End to end through ffmpeg: an MP4 with H.264 1920x1080 and AAC, a WebM with VP9
      1080x1080 and no sound track (skipped without ffmpeg or OpenGL 3.3).

Usage:
    python unitTests/test_video_export.py
"""
import hashlib
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "prime_sieve"), str(ROOT / "constellation")]

import moderngl  # noqa: E402

from primeatlas.visualization.shared import video_export  # noqa: E402
from primeatlas.visualization.shared.renderer_cli import parse_args  # noqa: E402
from primeatlas.visualization.shared.video_encoder import VideoExportError, find_ffmpeg  # noqa: E402

try:
    _CTX = moderngl.create_standalone_context(require=330)
    _CTX.release()
    HAS_GL = True
except Exception:  # noqa: BLE001
    HAS_GL = False

RENDERER = ROOT / "primeatlas" / "visualization" / "shared" / "renderer.py"
RINGS = ["--source", "sieve", "--upto", "300", "--tempo-ms", "100"]


class FakeWriter:
    """Keeps a hash per frame instead of encoding."""
    instances = []

    def __init__(self, path, size, fps, fmt, quality, ffmpeg=None):
        self.path, self.size, self.fps, self.fmt, self.quality = path, size, fps, fmt, quality
        self.hashes, self.first = [], None
        self.wav, self.finished, self.aborted = None, False, False
        FakeWriter.instances.append(self)

    def write(self, frame):
        if self.first is None:
            self.first = bytes(frame)
        self.hashes.append(hashlib.sha1(frame).hexdigest())

    def finish(self, wav=None):
        self.wav, self.finished = wav, True

    def abort(self):
        self.aborted = True


def _args(*extra, out="clip.mp4"):
    return parse_args(None, [*RINGS, "--export-video", out, *extra])


def _export(args, commands=None):
    lines = []
    FakeWriter.instances.clear()
    code = video_export.export_video(args, out=lines.append, writer_factory=FakeWriter,
                                     commands=commands)
    return code, FakeWriter.instances[-1] if FakeWriter.instances else None, lines


def _tagged(lines, tag):
    return [json.loads(line[len(tag) + 1:]) for line in lines if str(line).startswith(tag + ":")]


class CommandLine(unittest.TestCase):

    def test_defaults(self):
        args = _args()
        self.assertEqual((args.video_format, args.video_size, args.video_fps, args.video_seconds,
                          args.video_end_n, args.video_quality),
                         ("mp4", "1920x1080", 30, 30.0, None, None))

    def test_refusals(self):
        bad = [["--video-seconds", "0"], ["--video-seconds", "601"], ["--video-fps", "0"],
               ["--video-fps", "61"], ["--video-quality", "-1"], ["--video-quality", "52"],
               ["--video-seconds", "5", "--video-end-n", "400"], ["--video-size", "640x480"],
               ["--video-format", "avi"], ["--video-seconds", "abc"]]
        for extra in bad:
            with self.subTest(extra=extra), mock.patch("sys.stderr"), \
                    self.assertRaises(SystemExit):
                _args(*extra)
        with mock.patch("sys.stderr"), self.assertRaises(SystemExit):
            parse_args(None, ["--source", "none", "--viz-mode", "assembly",
                              "--export-video", "a.mp4", "--video-end-n", "50"])

    def test_video_flags_need_export(self):
        with mock.patch("sys.stderr"), self.assertRaises(SystemExit):
            parse_args(None, [*RINGS, "--video-fps", "24"])


@unittest.skipIf(not HAS_GL, "no OpenGL 3.3")
class Exports(unittest.TestCase):

    def test_frame_count_and_no_window(self):
        import primeatlas.visualization.shared.gl_setup as gl_setup
        with mock.patch.object(gl_setup, "create_window") as window, \
                mock.patch.dict(sys.modules, {"sounddevice": None}):
            code, writer, lines = _export(_args("--video-seconds", "2", "--video-fps", "12",
                                                "--video-size", "1080x1080", "--audio"))
        self.assertEqual(code, 0)
        window.assert_not_called()
        self.assertEqual(len(writer.hashes), 24)
        self.assertEqual((writer.size, writer.fps, writer.fmt, writer.quality),
                         ((1080, 1080), 12, "mp4", 18))
        self.assertTrue(writer.finished)
        done = _tagged(lines, "VIDEO_DONE")
        self.assertEqual(len(done), 1)
        self.assertFalse(done[0]["early"])
        progress = _tagged(lines, "VIDEO_PROGRESS")
        self.assertEqual(progress[-1], {"frame": 24, "total": 24, "percent": 100})

    def test_first_frame_is_the_fitted_start(self):
        from primeatlas.visualization.shared import gl_setup
        from primeatlas.visualization.shared.renderer_launch import build_session
        from primeatlas.visualization.shared.scene import Scene
        args = _args("--video-size", "1080x1080", "--video-seconds", "1", "--video-fps", "1")
        _, writer, _ = _export(args)
        ctx = moderngl.create_standalone_context(require=330)
        session = build_session(args)
        session.recenter((1080, 1080))
        scene = Scene(gl_setup.setup_gl_resources(ctx, args), session, args, now=0.0,
                      out=lambda *_: None, frame_interval=1.0)
        fbo = ctx.simple_framebuffer((1080, 1080))
        fbo.use()
        scene.draw((1080, 1080))
        self.assertEqual(writer.first, fbo.read(components=3))
        scene.release()
        ctx.release()

    def test_playback_runs_and_frames_differ(self):
        _, writer, lines = _export(_args("--video-seconds", "1", "--video-fps", "10"))
        self.assertGreater(len(set(writer.hashes)), 5, "N advances: the picture changes")
        self.assertEqual(_tagged(lines, "VIDEO_DONE")[0]["n"], 300 + 9,
                         "ticks every 100 ms from frame 0: 9 ticks by frame 9")

    def test_same_arguments_same_frames_and_sound(self):
        extra = ("--video-seconds", "1", "--video-fps", "10", "--audio")
        _, first, _ = _export(_args(*extra))
        _, second, _ = _export(_args(*extra))
        self.assertEqual(first.hashes, second.hashes)
        self.assertIsNotNone(first.wav)
        self.assertEqual(first.wav, second.wav)

    def test_sound_only_with_audio_in_rings(self):
        _, writer, _ = _export(_args("--video-seconds", "1", "--video-fps", "5"))
        self.assertIsNone(writer.wav, "no --audio: no sound track")
        _, writer, _ = _export(parse_args(None, [
            "--source", "none", "--viz-mode", "tree", "--audio", "--export-video", "t.mp4",
            "--video-seconds", "1", "--video-fps", "5"]))
        self.assertIsNone(writer.wav, "tree has no sound")

    def test_end_n(self):
        _, writer, lines = _export(parse_args(None, [*RINGS, "--export-video", "c.mp4",
                                                     "--video-end-n", "305",
                                                     "--video-fps", "10"]))
        done = _tagged(lines, "VIDEO_DONE")[0]
        self.assertEqual(done["n"], 305)
        self.assertFalse(done["early"])
        self.assertEqual(len(writer.hashes), 6, "frame 0 at N=300, N=305 at frame 5")
        progress = _tagged(lines, "VIDEO_PROGRESS")
        self.assertIsNone(progress[0]["total"])
        self.assertEqual(progress[-1]["percent"], 100)

    def test_end_n_not_past_start_is_an_error(self):
        code, writer, lines = _export(parse_args(None, [*RINGS, "--export-video", "c.mp4",
                                                        "--video-end-n", "300"]))
        self.assertEqual(code, 1)
        self.assertTrue(any(str(l).startswith("VIDEO_ERROR:") for l in lines))
        self.assertTrue(writer is None or not writer.finished)

    def test_early_stop_at_the_ceiling(self):
        # sieve loads up to 300 + 1000; the sequential ceiling stops playback there
        _, writer, lines = _export(parse_args(None, [
            "--source", "sieve", "--upto", "300", "--tempo-ms", "30", "--export-video",
            "c.mp4", "--video-seconds", "600", "--video-fps", "1"]))
        done = _tagged(lines, "VIDEO_DONE")[0]
        self.assertTrue(done["early"])
        self.assertLess(len(writer.hashes), 600)
        self.assertEqual(len(writer.hashes), done["frames"])

    def test_cancel(self):
        commands = queue.Queue()
        calls = {"n": 0}
        real_write = FakeWriter.write

        def write_then_cancel(self, frame):
            real_write(self, frame)
            calls["n"] += 1
            if calls["n"] == 3:
                commands.put("CANCEL")

        with mock.patch.object(FakeWriter, "write", write_then_cancel):
            code, writer, lines = _export(_args("--video-seconds", "5", "--video-fps", "10"),
                                          commands=commands)
        self.assertEqual(code, 0)
        self.assertTrue(writer.aborted)
        self.assertFalse(writer.finished)
        self.assertLessEqual(len(writer.hashes), 4)
        self.assertIn("VIDEO_CANCELLED", lines)
        commands = queue.Queue()
        commands.put("__STDIN_CLOSED__")
        _, writer, lines = _export(_args("--video-seconds", "5", "--video-fps", "10"),
                                   commands=commands)
        self.assertTrue(writer.aborted, "the app is gone: abort")

    def test_writer_error(self):
        def failing(*_a, **_k):
            raise VideoExportError("ffmpeg not found: install imageio-ffmpeg")
        lines = []
        code = video_export.export_video(_args("--video-seconds", "1"), out=lines.append,
                                         writer_factory=failing)
        self.assertEqual(code, 1)
        self.assertEqual(_tagged(lines, "VIDEO_ERROR"),
                         [{"message": "ffmpeg not found: install imageio-ffmpeg"}])


@unittest.skipIf(not HAS_GL or find_ffmpeg() is None, "no OpenGL 3.3 or no ffmpeg")
class EndToEnd(unittest.TestCase):

    def _run(self, *extra):
        result = subprocess.run([sys.executable, str(RENDERER), *extra], capture_output=True,
                                text=True, errors="replace", timeout=300)
        self.assertEqual(result.returncode, 0, result.stdout[-2000:] + result.stderr[-2000:])
        return result.stdout

    def _probe(self, path):
        return subprocess.run([find_ffmpeg(), "-hide_banner", "-i", path], capture_output=True,
                              text=True, errors="replace").stderr

    def test_mp4_and_webm(self):
        with tempfile.TemporaryDirectory() as folder:
            mp4 = os.path.join(folder, "rings.mp4")
            out = self._run(*RINGS, "--audio", "--export-video", mp4, "--video-seconds", "1")
            self.assertIn("VIDEO_DONE:", out)
            info = self._probe(mp4)
            self.assertRegex(info, r"Video: h264.*1920x1080")
            self.assertRegex(info, r"Audio: aac.*48000 Hz")
            webm = os.path.join(folder, "rings.webm")
            self._run(*RINGS, "--export-video", webm, "--video-format", "webm",
                      "--video-size", "1080x1080", "--video-seconds", "1", "--video-fps", "10")
            info = self._probe(webm)
            self.assertRegex(info, r"Video: vp9.*1080x1080")
            self.assertNotIn("Audio:", info)
            self.assertEqual(sorted(os.listdir(folder)), ["rings.mp4", "rings.webm"])


if __name__ == "__main__":
    unittest.main()
