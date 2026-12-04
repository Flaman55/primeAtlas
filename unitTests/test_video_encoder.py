"""visualization/shared/video_encoder.py: frames and sound into an MP4 or WebM file.

Criteria (video export, criteria 13, 14, 16 and D1, D3, D4):
  A. ffmpeg is the one on PATH, else imageio-ffmpeg's, else none: a writer then refuses
     to start with a message naming Settings > Updates.
  B. MP4 = H.264, yuv420p, faststart, AAC 48 kHz; WebM = VP9, yuv420p, Opus 48 kHz; the
     quality is the codec's CRF (defaults 18 and 31); no sound = no audio track.
  C. The file is written under a temporary name and moved onto the target only when
     finished; abort and every failure delete the temporary files and leave an
     existing target as it was.
  D. A failure carries ffmpeg's last error lines.
  E. A frame of the wrong size is refused.
B-D run a real ffmpeg; without one they are skipped.

Usage:
    python unitTests/test_video_encoder.py
"""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "prime_sieve")]

from primeatlas.visualization.shared import video_encoder as ve  # noqa: E402
from primeatlas.visualization.shared.audio import Instruments  # noqa: E402
from primeatlas.visualization.shared.video_audio import RecordedAudio  # noqa: E402

FFMPEG = ve.find_ffmpeg()
SIZE, FPS, FRAMES = (64, 48), 10, 12


def _frames():
    for k in range(FRAMES):
        yield bytes([k * 20 % 256, 80, 160]) * (SIZE[0] * SIZE[1])


def _wav():
    rec = RecordedAudio(Instruments())
    rec.frame = 1
    rec.on_frame([(0, 2), (3, 7)], advancing=True, tracked_resonance=True)
    return rec.wav_bytes(FRAMES, FPS)


def _probe(path):
    """ffmpeg's stream description of `path` (its stderr for `-i path`)."""
    return subprocess.run([FFMPEG, "-hide_banner", "-i", path], capture_output=True,
                          text=True, errors="replace").stderr


class FindsFfmpeg(unittest.TestCase):

    def test_path_first(self):
        with mock.patch.object(ve.shutil, "which", return_value="C:/bin/ffmpeg.exe"):
            self.assertEqual(ve.find_ffmpeg(), "C:/bin/ffmpeg.exe")

    def test_package_next(self):
        fake = mock.Mock(get_ffmpeg_exe=lambda: "C:/pkg/ffmpeg.exe")
        with mock.patch.object(ve.shutil, "which", return_value=None), \
                mock.patch.dict(sys.modules, {"imageio_ffmpeg": fake}):
            self.assertEqual(ve.find_ffmpeg(), "C:/pkg/ffmpeg.exe")

    def test_none(self):
        with mock.patch.object(ve.shutil, "which", return_value=None), \
                mock.patch.dict(sys.modules, {"imageio_ffmpeg": None}):
            self.assertIsNone(ve.find_ffmpeg())

    def test_writer_refuses_without_ffmpeg(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(ve, "find_ffmpeg", return_value=None):
            target = os.path.join(folder, "x.mp4")
            with self.assertRaises(ve.VideoExportError) as caught:
                ve.VideoWriter(target, SIZE, FPS, "mp4", 18)
            self.assertIn("Settings > Updates", str(caught.exception))
            self.assertEqual(os.listdir(folder), [])

    def test_argv(self):
        mp4 = ve.encode_argv("ff", (1920, 1080), 30, "mp4", 18, "o.mp4")
        for part in (["-s", "1920x1080"], ["-r", "30"], ["-c:v", "libx264"], ["-crf", "18"],
                     ["-pix_fmt", "yuv420p"], ["-movflags", "+faststart"]):
            self.assertTrue(any(mp4[i:i + 2] == part for i in range(len(mp4))), part)
        webm = ve.encode_argv("ff", (1080, 1080), 24, "webm", 31, "o.webm")
        for part in (["-c:v", "libvpx-vp9"], ["-crf", "31"], ["-b:v", "0"]):
            self.assertTrue(any(webm[i:i + 2] == part for i in range(len(webm))), part)
        self.assertEqual(ve.DEFAULT_QUALITY, {"mp4": 18, "webm": 31})
        self.assertIn("aac", ve.mux_argv("ff", "v", "a", "mp4", "o"))
        self.assertIn("libopus", ve.mux_argv("ff", "v", "a", "webm", "o"))


@unittest.skipIf(FFMPEG is None, "no ffmpeg")
class Encodes(unittest.TestCase):

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.folder = self._dir.name
        self.addCleanup(self._dir.cleanup)

    def _write(self, fmt, wav, name=None):
        target = os.path.join(self.folder, name or f"clip.{fmt}")
        before = open(target, "rb").read() if os.path.exists(target) else None
        writer = ve.VideoWriter(target, SIZE, FPS, fmt, ve.DEFAULT_QUALITY[fmt])
        for frame in _frames():
            writer.write(frame)
            now = open(target, "rb").read() if os.path.exists(target) else None
            self.assertEqual(now, before, "the target is untouched while writing")
        writer.finish(wav)
        return target

    def test_mp4_with_sound(self):
        target = self._write("mp4", _wav())
        info = _probe(target)
        self.assertRegex(info, r"Video: h264.*yuv420p")
        self.assertRegex(info, r"Audio: aac.*48000 Hz")
        with open(target, "rb") as handle:
            data = handle.read()
        self.assertLess(data.index(b"moov"), data.index(b"mdat"), "faststart")
        self.assertEqual(os.listdir(self.folder), ["clip.mp4"], "no temporary files left")

    def test_webm_with_sound(self):
        target = self._write("webm", _wav())
        info = _probe(target)
        self.assertRegex(info, r"Video: vp9.*yuv420p")
        self.assertRegex(info, r"Audio: opus.*48000 Hz")
        self.assertEqual(os.listdir(self.folder), ["clip.webm"])

    def test_no_sound_no_audio_track(self):
        for fmt in ve.FORMATS:
            info = _probe(self._write(fmt, None))
            self.assertNotIn("Audio:", info, fmt)
            frames = re.search(r"Duration: 00:00:(\d+\.\d+)", info)
            self.assertAlmostEqual(float(frames.group(1)), FRAMES / FPS, delta=0.11)

    def test_abort_keeps_existing_target(self):
        target = os.path.join(self.folder, "clip.mp4")
        with open(target, "wb") as handle:
            handle.write(b"old")
        writer = ve.VideoWriter(target, SIZE, FPS, "mp4", 18)
        writer.write(next(_frames()))
        writer.abort()
        self.assertEqual(os.listdir(self.folder), ["clip.mp4"])
        with open(target, "rb") as handle:
            self.assertEqual(handle.read(), b"old")

    def test_finish_replaces_existing_target(self):
        target = os.path.join(self.folder, "clip.mp4")
        with open(target, "wb") as handle:
            handle.write(b"old")
        self._write("mp4", None)
        self.assertIn("Video: h264", _probe(target))

    def test_failure_carries_ffmpeg_error_and_cleans_up(self):
        target = os.path.join(self.folder, "clip.mp4")
        with open(target, "wb") as handle:
            handle.write(b"old")
        writer = ve.VideoWriter(target, SIZE, FPS, "mp4", "not-a-number")
        with self.assertRaises(ve.VideoExportError) as caught:
            for frame in _frames():
                writer.write(frame)
            writer.finish(None)
        self.assertIn("crf", str(caught.exception).lower())
        self.assertEqual(os.listdir(self.folder), ["clip.mp4"])
        with open(target, "rb") as handle:
            self.assertEqual(handle.read(), b"old")

    def test_wrong_frame_size_refused(self):
        writer = ve.VideoWriter(os.path.join(self.folder, "x.mp4"), SIZE, FPS, "mp4", 18)
        with self.assertRaises(ValueError):
            writer.write(b"\0" * 10)
        writer.abort()
        self.assertEqual(os.listdir(self.folder), [])


if __name__ == "__main__":
    if FFMPEG is None:
        print("ffmpeg not found: the encoding checks are skipped")
    unittest.main()
