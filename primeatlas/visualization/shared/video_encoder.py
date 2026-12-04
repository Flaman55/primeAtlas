"""
video_encoder.py -- writes a video export's frames and sound into an MP4 or WebM file
through ffmpeg.

ffmpeg is the one on PATH, else the binary of the imageio-ffmpeg package (installed on
demand from Settings > Updates, pinned to IMAGEIO_FFMPEG_REQUIREMENT so every install
encodes with the same ffmpeg build). VideoWriter pipes raw RGB frames (bottom row first, as
OpenGL reads them) into an ffmpeg process that encodes the picture into a temporary
file next to the target; finish() then adds the sound track (a WAV, see video_audio.py)
in a second ffmpeg pass that copies the picture, and only a finished file replaces the
target. abort() and every failure delete the temporary files and leave the target as
it was.

  mp4:  H.264, yuv420p, AAC 192 kb/s, the index at the front (faststart).
  webm: VP9, yuv420p, Opus 160 kb/s.
Quality is the codec's CRF: lower is better and bigger. The defaults (18 for H.264,
31 for VP9) are arbitrary, chosen as visually lossless for the visualizations.
"""
import os
import shutil
import subprocess

FORMATS = ("mp4", "webm")
DEFAULT_QUALITY = {"mp4": 18, "webm": 31}
QUALITY_RANGE = (0, 51)    # libx264's CRF range; VP9's is 0..63, so it fits both
_STDERR_TAIL_LINES = 12
IMAGEIO_FFMPEG_REQUIREMENT = "imageio-ffmpeg==0.8.2"


class VideoExportError(Exception):
    """An export that cannot finish; the message is shown to the user."""


def ffmpeg_source():
    """("path", exe) for the ffmpeg on PATH, ("package", exe) for imageio-ffmpeg's, or
    (None, None)."""
    on_path = shutil.which("ffmpeg")
    if on_path:
        return "path", on_path
    try:
        import imageio_ffmpeg
        return "package", imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001 -- not installed, or its binary is missing
        return None, None


def find_ffmpeg():
    """Path of the ffmpeg executable, or None."""
    return ffmpeg_source()[1]


def _video_codec_args(fmt, quality):
    if fmt == "mp4":
        return ["-c:v", "libx264", "-preset", "medium", "-crf", str(quality),
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-f", "mp4"]
    return ["-c:v", "libvpx-vp9", "-crf", str(quality), "-b:v", "0", "-row-mt", "1",
            "-pix_fmt", "yuv420p", "-f", "webm"]


def _audio_codec_args(fmt):
    if fmt == "mp4":
        return ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
                "-f", "mp4"]
    return ["-c:a", "libopus", "-b:a", "160k", "-ar", "48000", "-f", "webm"]


def encode_argv(ffmpeg, size, fps, fmt, quality, out_path):
    """The picture pass: raw rgb24 frames of `size` on stdin, flipped upright."""
    width, height = size
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
            "-r", str(fps), "-i", "-", "-vf", "vflip", "-an",
            *_video_codec_args(fmt, quality), out_path]


def mux_argv(ffmpeg, video_path, wav_path, fmt, out_path):
    """The sound pass: the encoded picture copied, the WAV encoded beside it."""
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-i", video_path, "-i", wav_path, "-map", "0:v", "-map", "1:a",
            "-c:v", "copy", *_audio_codec_args(fmt), out_path]


def _remove(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def _tail(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            lines = [line.rstrip() for line in handle if line.strip()]
    except OSError:
        return ""
    return "\n".join(lines[-_STDERR_TAIL_LINES:])


class VideoWriter:
    """write() one frame at a time, then finish() or abort(). `fmt` is one of FORMATS,
    `quality` the CRF."""

    def __init__(self, path, size, fps, fmt, quality, ffmpeg=None):
        if fmt not in FORMATS:
            raise ValueError(f"unknown video format {fmt!r}")
        self.ffmpeg = ffmpeg or find_ffmpeg()
        if self.ffmpeg is None:
            raise VideoExportError(
                "ffmpeg not found: install imageio-ffmpeg in Settings > Updates, "
                "or put ffmpeg on PATH")
        self.path, self.size, self.fmt = path, tuple(size), fmt
        self.frame_bytes = self.size[0] * self.size[1] * 3
        self.frames = 0
        stem = f"{path}.part"
        self._video_tmp = f"{stem}-video.{fmt}"
        self._wav_tmp = f"{stem}-sound.wav"
        self._out_tmp = f"{stem}.{fmt}"
        self._log = f"{stem}-ffmpeg.log"
        self._log_handle = open(self._log, "w", encoding="utf-8")
        try:
            self._proc = subprocess.Popen(
                encode_argv(self.ffmpeg, self.size, fps, fmt, quality, self._video_tmp),
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=self._log_handle)
        except OSError as error:
            self._cleanup()
            raise VideoExportError(f"ffmpeg could not start: {error}") from error

    def write(self, frame):
        """One frame: width * height * 3 bytes of RGB, bottom row first."""
        if len(frame) != self.frame_bytes:
            raise ValueError(f"a frame is {self.frame_bytes} bytes, got {len(frame)}")
        try:
            self._proc.stdin.write(frame)
        except OSError as error:
            self._fail("ffmpeg stopped while encoding", error)
        self.frames += 1

    def finish(self, wav=None):
        """Closes the picture pass, adds `wav` (WAV bytes; None = no sound track) and
        moves the finished file onto the target path."""
        try:
            self._proc.stdin.close()
        except OSError:
            pass
        if self._proc.wait() != 0:
            self._fail("ffmpeg could not encode the video")
        if wav is None:
            result = self._video_tmp
        else:
            with open(self._wav_tmp, "wb") as handle:
                handle.write(wav)
            code = subprocess.run(mux_argv(self.ffmpeg, self._video_tmp, self._wav_tmp,
                                           self.fmt, self._out_tmp),
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=self._log_handle).returncode
            if code != 0:
                self._fail("ffmpeg could not add the sound track")
            result = self._out_tmp
        os.replace(result, self.path)
        self._cleanup()

    def abort(self):
        """Stops ffmpeg and deletes the temporary files; the target is untouched."""
        if self._proc.poll() is None:
            self._proc.kill()
        try:
            self._proc.stdin.close()
        except OSError:
            pass
        self._proc.wait()
        self._cleanup()

    def _fail(self, message, error=None):
        if self._proc.poll() is None:
            self._proc.kill()
            self._proc.wait()
        self._log_handle.flush()
        tail = _tail(self._log) or (str(error) if error else "")
        self._cleanup()
        raise VideoExportError(f"{message}:\n{tail}" if tail else message)

    def _cleanup(self):
        if not self._log_handle.closed:
            self._log_handle.close()
        for path in (self._video_tmp, self._wav_tmp, self._out_tmp, self._log):
            _remove(path)
