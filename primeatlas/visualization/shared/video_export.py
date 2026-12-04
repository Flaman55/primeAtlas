"""
video_export.py -- a visualization exported to a video file, without a window.

`renderer.py <launch arguments> --export-video FILE` builds the same RenderSession the
window would open, fits the view to the video size (as a middle click), starts playback
and steps a video Scene (scene.py) by the video's frame clock: frame k shows the state
at k / fps, drawn into an offscreen framebuffer of a standalone OpenGL context and piped
to ffmpeg (video_encoder.py). In the rings mode, --audio records the sound of each tick
(video_audio.py) instead of playing it; it becomes the clip's sound track.

The clip ends after --video-seconds, or on the frame where N reaches --video-end-n;
a playback that stops earlier (the loaded ceiling, the end of the assembly) ends it
there. Lines printed for the app (all JSON after the tag):
    VIDEO_PROGRESS:{"frame", "total" (None with an end N), "percent"}
    VIDEO_DONE:{"path", "frames", "n", "early"}
    VIDEO_ERROR:{"message"}      (exit code 1)
    VIDEO_CANCELLED              (CANCEL on stdin, or stdin closed: the app is gone)
"""
import json
import queue

from primeatlas.visualization.shared import viz_const as _const
from primeatlas.visualization.shared.bigint import parse_big_int
from primeatlas.visualization.shared.mode import require_range
from primeatlas.visualization.shared.video_encoder import (
    DEFAULT_QUALITY, FORMATS, QUALITY_RANGE, VideoExportError, VideoWriter,
)

_VIDEO_FLAGS = ("video_format", "video_size", "video_fps", "video_seconds", "video_end_n",
                "video_quality")


def add_arguments(parser):
    parser.add_argument("--export-video", type=str, default=None, metavar="FILE",
                        help="export to a video file instead of opening the window")
    parser.add_argument("--video-format", choices=FORMATS, default=None,
                        help="mp4 (H.264 + AAC, default) or webm (VP9 + Opus)")
    parser.add_argument("--video-size", choices=list(_const.VIDEO_SIZES), default=None,
                        help="frame size, default 1920x1080")
    parser.add_argument("--video-fps", type=int, default=None,
                        help=f"frames per second, {_const.VIDEO_FPS_MIN}.."
                             f"{_const.VIDEO_FPS_MAX}, default {_const.VIDEO_FPS_DEFAULT}")
    parser.add_argument("--video-seconds", type=float, default=None,
                        help=f"clip length, {_const.VIDEO_SECONDS_MIN}.."
                             f"{_const.VIDEO_SECONDS_MAX}, default "
                             f"{_const.VIDEO_SECONDS_DEFAULT} (not with --video-end-n)")
    parser.add_argument("--video-end-n", type=parse_big_int, default=None,
                        help="end the clip where N reaches this value (not for assembly)")
    parser.add_argument("--video-quality", type=int, default=None,
                        help=f"the codec's CRF, {QUALITY_RANGE[0]}..{QUALITY_RANGE[1]}, lower "
                             f"is better; default {DEFAULT_QUALITY['mp4']} for mp4, "
                             f"{DEFAULT_QUALITY['webm']} for webm")


def validate_arguments(parser, args):
    """Refuses what the export form refuses, then fills in the defaults."""
    if args.export_video is None:
        given = [f"--{name.replace('_', '-')}" for name in _VIDEO_FLAGS
                 if getattr(args, name) is not None]
        if given:
            parser.error(f"{', '.join(given)} need --export-video")
        return
    if args.video_seconds is not None and args.video_end_n is not None:
        parser.error("--video-seconds and --video-end-n exclude each other")
    if args.video_end_n is not None and args.viz_mode == "assembly":
        parser.error("--video-end-n: the assembly has no N to end at; give --video-seconds")
    if args.video_seconds is not None:
        require_range(parser, "--video-seconds", args.video_seconds,
                      _const.VIDEO_SECONDS_MIN, _const.VIDEO_SECONDS_MAX)
    if args.video_fps is not None:
        require_range(parser, "--video-fps", args.video_fps,
                      _const.VIDEO_FPS_MIN, _const.VIDEO_FPS_MAX)
    if args.video_quality is not None:
        require_range(parser, "--video-quality", args.video_quality, *QUALITY_RANGE)
    args.video_format = args.video_format or "mp4"
    args.video_size = args.video_size or "1920x1080"
    args.video_fps = args.video_fps or _const.VIDEO_FPS_DEFAULT
    if args.video_end_n is None and args.video_seconds is None:
        args.video_seconds = float(_const.VIDEO_SECONDS_DEFAULT)


def _tagged(tag, payload):
    return f"{tag}:{json.dumps(payload)}"


def _cancelled(commands):
    if commands is None:
        return False
    try:
        while True:
            if commands.get_nowait() in ("CANCEL", "__STDIN_CLOSED__"):
                return True
    except queue.Empty:
        return False


def export_video(args, out=print, writer_factory=VideoWriter, commands=None):
    """Exports per the parsed arguments; `commands` is the stdin command queue
    (stdin_commands.py) or None. Returns the exit code."""
    import moderngl

    from primeatlas.visualization.shared.audio import Instruments
    from primeatlas.visualization.shared.gl_setup import setup_gl_resources
    from primeatlas.visualization.shared.renderer_launch import build_session
    from primeatlas.visualization.shared.scene import Scene
    from primeatlas.visualization.shared.video_audio import RecordedAudio

    def error(message):
        out(_tagged("VIDEO_ERROR", {"message": message}))
        return 1

    session = build_session(args)
    if session is None:
        return error("the visualization refused to open with these settings")
    start_n, end_n = session.n, args.video_end_n
    if end_n is not None and end_n <= start_n:
        return error(f"the end N must be past the start N ({start_n})")

    size, fps = _const.VIDEO_SIZES[args.video_size], args.video_fps
    max_frames = round(_const.VIDEO_SECONDS_MAX * fps)
    total = None if end_n is not None else round(args.video_seconds * fps)
    quality = args.video_quality if args.video_quality is not None \
        else DEFAULT_QUALITY[args.video_format]
    audio = None
    if getattr(args, "audio", False) and args.viz_mode == "rings":
        audio = RecordedAudio(Instruments(args.sound_low, args.sound_prime, args.sound_lcm))

    ctx = moderngl.create_standalone_context(require=330)
    scene = fbo = writer = None
    try:
        session.recenter(size)
        scene = Scene(setup_gl_resources(ctx, args), session, args, now=0.0, audio=audio,
                      out=lambda *_a: None, frame_interval=1.0 / fps)
        session.toggle_space()
        fbo = ctx.simple_framebuffer(size)
        writer = writer_factory(args.export_video, size, fps, args.video_format, quality)
        frame, early = 0, False
        while True:
            if audio is not None:
                audio.frame = frame
            if frame:
                scene.step(frame / fps)
            fbo.use()
            scene.draw(size)
            writer.write(fbo.read(components=3))
            frame += 1
            if total is not None:
                percent = frame * 100 // total
            else:
                percent = min(100, max(0, (session.n - start_n) * 100 // (end_n - start_n)))
            reached = (frame >= total) if total is not None else session.n >= end_n
            if reached:
                percent = 100
            out(_tagged("VIDEO_PROGRESS", {"frame": frame, "total": total, "percent": percent}))
            if reached:
                break
            if not session.playback_running or frame >= max_frames:
                early = True
                break
            if _cancelled(commands):
                writer.abort()
                out("VIDEO_CANCELLED")
                return 0
        writer.finish(audio.wav_bytes(frame, fps) if audio is not None else None)
        out(_tagged("VIDEO_DONE", {"path": args.export_video, "frames": frame,
                                   "n": session.n, "early": early}))
        return 0
    except VideoExportError as failure:
        return error(str(failure))
    except Exception as failure:  # noqa: BLE001 -- the app shows it; the writer is aborted
        if writer is not None:
            writer.abort()
        return error(f"{type(failure).__name__}: {failure}")
    finally:
        if scene is not None:
            scene.release()
        if fbo is not None:
            fbo.release()
        ctx.release()
