"""
video_export_form.py -- the Video export section's fields read into an Export, without
Tk: the checks the section refuses on, the suggested file name, the renderer flags
(video_export.py reads them) and the export process's protocol lines.

A field is its raw text (number fields) or its choice; read_values() names the first
field that holds no usable value. The end N is checked against the start N and the
mode only once the tab has built its launch (check_launch).
"""
import json
from collections import namedtuple

from ...core.number_text import OK, plain_number, read_number
from . import viz_const as _const
from .video_encoder import DEFAULT_QUALITY, FORMATS, QUALITY_RANGE

SIZES = tuple(_const.VIDEO_SIZES)
LENGTHS = ("seconds", "end_n")
_SIZE_LABELS = {"1920x1080": "1080p"}

DEFAULT_VALUES = {
    "length": "seconds", "seconds": str(_const.VIDEO_SECONDS_DEFAULT), "end_n": "",
    "size": SIZES[0], "fps": str(_const.VIDEO_FPS_DEFAULT), "format": FORMATS[0],
    "quality": str(DEFAULT_QUALITY[FORMATS[0]]), "sound": False,
}

# seconds: the plain decimal text (None with an end N); end_n: an int or None.
Export = namedtuple("Export", "seconds end_n size fps format quality sound")

_PREFIXES = (("VIDEO_PROGRESS:", "progress"), ("VIDEO_DONE:", "done"),
             ("VIDEO_ERROR:", "error"))
CANCELLED_LINE = "VIDEO_CANCELLED"


def default_quality(fmt):
    return str(DEFAULT_QUALITY[fmt])


def _number(raw, low=None, high=None, fraction=False):
    reading = read_number(raw, fraction=fraction)
    if reading.state != OK:
        return None
    if (low is not None and reading.value < low) or (high is not None and reading.value > high):
        return None
    return reading.value


def read_values(values):
    """(Export, None), or (None, the name of the first field without a usable value)."""
    if values["length"] not in LENGTHS:
        return None, "length"
    seconds = end_n = None
    if values["length"] == "seconds":
        if _number(values["seconds"], _const.VIDEO_SECONDS_MIN, _const.VIDEO_SECONDS_MAX,
                   fraction=True) is None:
            return None, "seconds"
        seconds = plain_number(values["seconds"], fraction=True)
    else:
        end_n = _number(values["end_n"], 0)
        if end_n is None:
            return None, "end_n"
    if values["size"] not in SIZES:
        return None, "size"
    fps = _number(values["fps"], _const.VIDEO_FPS_MIN, _const.VIDEO_FPS_MAX)
    if fps is None:
        return None, "fps"
    if values["format"] not in FORMATS:
        return None, "format"
    quality = _number(values["quality"], *QUALITY_RANGE)
    if quality is None:
        return None, "quality"
    return Export(seconds, end_n, values["size"], fps, values["format"], quality,
                  bool(values["sound"])), None


def check_launch(export, start_n, mode):
    """None, or why the end N cannot end a clip of `mode` opened at `start_n`."""
    if export.end_n is None:
        return None
    if mode == "assembly":
        return "end_n_assembly"
    if export.end_n <= start_n:
        return "end_n_not_past_start"
    return None


def suggested_name(mode, start_n, export):
    """e.g. rings_n2_30s_1080p_30fps.mp4, or rings_n2-1300_1080p_30fps.mp4 with an end N."""
    length = f"{export.seconds}s" if export.end_n is None else None
    start = f"n{start_n}" if length else f"n{start_n}-{export.end_n}"
    size = _SIZE_LABELS.get(export.size, export.size)
    parts = [mode, start] + ([length] if length else []) + [size, f"{export.fps}fps"]
    return "_".join(parts) + f".{export.format}"


def export_flags(export, path):
    """The flags renderer.py adds to the launch argv to export into `path`."""
    flags = ["--export-video", path, "--video-format", export.format,
             "--video-size", export.size, "--video-fps", str(export.fps),
             "--video-quality", str(export.quality)]
    if export.end_n is None:
        flags += ["--video-seconds", export.seconds]
    else:
        flags += ["--video-end-n", str(export.end_n)]
    return flags


def parse_line(line):
    """("progress" | "done", payload dict), ("error", message), ("cancelled", None), or
    None for any line that is not an export line."""
    text = line.strip()
    if text == CANCELLED_LINE:
        return "cancelled", None
    for prefix, kind in _PREFIXES:
        if text.startswith(prefix):
            try:
                payload = json.loads(text[len(prefix):])
            except ValueError:
                return None
            if kind == "error":
                return kind, payload.get("message", "")
            return kind, payload
    return None
