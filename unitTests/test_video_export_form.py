"""visualization/shared/video_export_form.py: the Video export section's fields read into
an export, the suggested file name, the renderer flags and the export process's lines.

Criteria (video export, criteria 2, 4, 5, 11, 12):
  A. Fields: length in seconds or an end N; size 1920x1080 or 1080x1080; fps; format mp4
     or webm; quality; sound. Defaults: 30 s, 1920x1080, 30 fps, mp4, quality 18 (31 for
     webm), sound off.
  B. Refused, with the field named: a blank or non-number field, seconds outside 1..600,
     fps outside 1..60, quality outside 0..51, an end N not past the start N, an end N
     in the assembly. The unused length field is not read.
  C. The suggested name: rings_n2_30s_1080p_30fps.mp4 / rings_n2-1300_1080p_30fps.mp4,
     the mode's name first, the extension following the format.
  D. The flags: --export-video FILE and one flag per field, as renderer.py reads them.
  E. Lines: VIDEO_PROGRESS / VIDEO_DONE / VIDEO_ERROR / VIDEO_CANCELLED parsed, anything
     else is not an export line.

Usage:
    python unitTests/test_video_export_form.py
"""
import argparse
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "prime_sieve")]

from primeatlas.visualization.shared import video_export_form as form  # noqa: E402
from primeatlas.visualization.shared import video_export  # noqa: E402


def _values(**changes):
    values = dict(form.DEFAULT_VALUES)
    values.update(changes)
    return values


class Defaults(unittest.TestCase):

    def test_defaults(self):
        self.assertEqual(form.DEFAULT_VALUES, {
            "length": "seconds", "seconds": "30", "end_n": "", "size": "1920x1080",
            "fps": "30", "format": "mp4", "quality": "18", "sound": False})
        self.assertEqual(form.SIZES, ("1920x1080", "1080x1080"))
        self.assertEqual(form.default_quality("webm"), "31")
        self.assertEqual(form.default_quality("mp4"), "18")

    def test_defaults_read(self):
        export, field = form.read_values(form.DEFAULT_VALUES)
        self.assertIsNone(field)
        self.assertEqual(export, form.Export(seconds="30", end_n=None, size="1920x1080",
                                             fps=30, format="mp4", quality=18, sound=False))


class Refuses(unittest.TestCase):

    def _refused(self, values, field):
        export, problem = form.read_values(values)
        self.assertIsNone(export, values)
        self.assertEqual(problem, field, values)

    def test_blank_and_text(self):
        for name in ("seconds", "fps", "quality"):
            for raw in ("", "  ", "abc", "1,5,7"):
                self._refused(_values(**{name: raw}), name)
        for raw in ("", "x", "-5"):
            self._refused(_values(length="end_n", end_n=raw), "end_n")

    def test_ranges(self):
        for raw in ("0", "0.5", "600.01", "601", "-1"):
            self._refused(_values(seconds=raw), "seconds")
        for raw in ("0", "61", "29.97"):
            self._refused(_values(fps=raw), "fps")
        for raw in ("-1", "52"):
            self._refused(_values(quality=raw), "quality")

    def test_bounds_taken(self):
        for raw, text in (("1", "1"), ("600", "600"), ("12.5", "12.5"), ("2,5", "2.5")):
            export, _ = form.read_values(_values(seconds=raw))
            self.assertEqual(export.seconds, text, raw)
        for raw in ("1", "60"):
            self.assertIsNotNone(form.read_values(_values(fps=raw))[0], raw)
        for raw in ("0", "51"):
            self.assertIsNotNone(form.read_values(_values(quality=raw))[0], raw)

    def test_unused_length_field_not_read(self):
        export, _ = form.read_values(_values(end_n="garbage"))
        self.assertEqual((export.seconds, export.end_n), ("30", None))
        export, _ = form.read_values(_values(length="end_n", seconds="", end_n="10**6"))
        self.assertEqual((export.seconds, export.end_n), (None, 10 ** 6))

    def test_end_n_past_start(self):
        export, _ = form.read_values(_values(length="end_n", end_n="1300"))
        self.assertEqual(form.check_launch(export, start_n=2, mode="rings"), None)
        for start in (1300, 1301, 10 ** 30):
            self.assertEqual(form.check_launch(export, start_n=start, mode="rings"),
                             "end_n_not_past_start")
        self.assertEqual(form.check_launch(export, start_n=2, mode="assembly"),
                         "end_n_assembly")
        seconds, _ = form.read_values(form.DEFAULT_VALUES)
        self.assertIsNone(form.check_launch(seconds, start_n=10 ** 30, mode="assembly"))

    def test_unknown_choice(self):
        self._refused(_values(size="640x480"), "size")
        self._refused(_values(format="avi"), "format")


class Names(unittest.TestCase):

    def test_examples(self):
        export, _ = form.read_values(form.DEFAULT_VALUES)
        self.assertEqual(form.suggested_name("rings", 2, export), "rings_n2_30s_1080p_30fps.mp4")
        export, _ = form.read_values(_values(length="end_n", end_n="1300"))
        self.assertEqual(form.suggested_name("rings", 2, export), "rings_n2-1300_1080p_30fps.mp4")

    def test_every_field_in_the_name(self):
        export, _ = form.read_values(_values(seconds="12.5", size="1080x1080", fps="24",
                                             format="webm", quality="40"))
        self.assertEqual(form.suggested_name("sphere", 10 ** 12, export),
                         "sphere_n1000000000000_12.5s_1080x1080_24fps.webm")


class Flags(unittest.TestCase):

    def _parsed(self, flags):
        parser = argparse.ArgumentParser()
        parser.add_argument("--viz-mode", default="rings")
        video_export.add_arguments(parser)
        args = parser.parse_args(flags)
        video_export.validate_arguments(parser, args)
        return args

    def test_seconds(self):
        export, _ = form.read_values(_values(seconds="12.5", fps="24", format="webm",
                                             quality="40", size="1080x1080"))
        args = self._parsed(form.export_flags(export, "C:/out/a b.webm"))
        self.assertEqual((args.export_video, args.video_seconds, args.video_end_n,
                          args.video_fps, args.video_format, args.video_quality,
                          args.video_size),
                         ("C:/out/a b.webm", 12.5, None, 24, "webm", 40, "1080x1080"))

    def test_end_n(self):
        export, _ = form.read_values(_values(length="end_n", end_n="10**40"))
        args = self._parsed(form.export_flags(export, "x.mp4"))
        self.assertEqual((args.video_seconds, args.video_end_n), (None, 10 ** 40))


class Lines(unittest.TestCase):

    def test_parse(self):
        self.assertEqual(form.parse_line('VIDEO_PROGRESS:{"frame": 333, "total": 900, '
                                         '"percent": 37}\n'),
                         ("progress", {"frame": 333, "total": 900, "percent": 37}))
        self.assertEqual(form.parse_line('VIDEO_DONE:{"path": "x.mp4", "frames": 9, '
                                         '"n": 40, "early": true}'),
                         ("done", {"path": "x.mp4", "frames": 9, "n": 40, "early": True}))
        self.assertEqual(form.parse_line('VIDEO_ERROR:{"message": "no ffmpeg"}'),
                         ("error", "no ffmpeg"))
        self.assertEqual(form.parse_line("VIDEO_CANCELLED\n"), ("cancelled", None))
        for other in ("loading primes...\n", "VIDEO_PROGRESS:{broken", "", "HUD_STATE:{}"):
            self.assertIsNone(form.parse_line(other), other)


if __name__ == "__main__":
    unittest.main()
