"""
renderer.py -- GPU renderer host shared by every viz-mode (see
primeatlas/visualization/mode_registry.py): the GLFW window, the main loop, camera,
playback/navigation keys and the HUD texture. Everything mode-specific -- geometry,
HUD lines, overlay draws, mode-specific navigation, its own CLI arguments -- lives in
the active mode (RenderSession.mode, see shared/mode.py). Standalone runnable module
(see this package's own __init__.py docstring for why it stays a separate process
rather than being imported into the main Tkinter app): launched as a subprocess by a
visualization sub-tab (primeatlas/visualization/rings/rings_tab.py).

The rings mode renders the Structural Sieve "drum" (rings + hit teeth, see
primeatlas/visualization/rings/ring/ring_geometry.py). Structural Sieve's browser/Canvas 2D visualization (js/render/DrumRenderer.js in the
RelationalMathematics repo) has a practical ring-count ceiling bounded by what one JS
thread can redraw at interactive frame rates and what a browser tab can hold in memory
(see StructuralSieveApp.js's hardware-calibrated auto-track-range). PrimeAtlas has (a) an
archive of pre-generated primes far beyond an in-browser sieve and (b) a GPU. Measured:
20,000,000 rings load in 0.27s, N-change rebuild ~1.3s, pan/zoom 50+ fps at the full
20M-ring view. load_archive derives the repo root from this file's own location.

Deliberately decoupled from two things this module is NOT responsible for:

  1. Prime GENERATION throughput -- already solved/benchmarked elsewhere in
     this project (04_C_skaner, primesieve integration, etc.). `--source`
     picks where the ring array comes from:
       - synthetic: directly specify a ring COUNT with an arbitrary strictly
         increasing int64 array (no real primality needed at all) -- the
         purest form of the rendering stress test, decoupled entirely from
         how expensive real primes would be to produce at that count.
       - sieve: a real (small-to-moderate scale) sieve of Eratosthenes up to
         --upto, for a real-looking demo.
       - archive: reads real floors from an existing PrimeAtlas portal folder
         via primeatlas/core/storage.py + prime_sieve_v1.read_prime_window, up to
         --upto: real floor enumeration via storage.list_floors(), reads
         batched (not one unbounded pass), with an optional progress_callback
         -- the real per-load wall-clock ceiling at extreme N is still
         unmeasured against a real archive, see load_archive's own docstring
         for what to expect. The loaded buffer also TRAVELS with N during
         playback/scrubbing (extend_buffer_if_needed, called once per frame by
         Scene.step): once N closes to within one launch-time margin's worth
         of the loaded ceiling, another chunk is fetched automatically, so
         the sequential-mode "ceiling wall" only actually stops anything
         once the archive itself has no more data past that point -- not
         merely because the ORIGINAL --upto load happened to stop somewhere
         short of it.

  2. Whether the resulting picture is mathematically interesting at huge N --
     outside the rendering-feasibility question this module answers.

Architecture:

  - `primes` (ascending int64 numpy array) is loaded/generated ONCE at
    startup.
  - The active mode's rebuild (for rings: ring_geometry.ring_positions())
    recomputes x/y/phase/is_hit ONLY when N
    changes (Up/Down/PageUp/PageDown -- see #advance_n), never every frame:
    test_ring_geometry.py's own benchmark measured roughly 20M rings/second
    on plain CPU numpy for this recompute -- fine for "user pressed a key",
    far too slow to redo unconditionally at 60fps at tens of millions of
    rings.
  - Panning and zooming the CAMERA never touch that array: they only change a
    2D affine transform (offset + scale) applied inside the vertex shader via
    a uniform, so camera movement stays GPU-cheap regardless of ring count.
    This split -- CPU recomputes geometry on N-change, GPU alone handles
    camera every frame -- is what keeps pan/zoom frame rate independent of
    ring count.
  - One `GL_POINTS` draw call per frame (point size set in the vertex shader,
    a soft circular alpha mask in the fragment shader) -- avoids the
    triangle-fan vertex multiplication a "real" circle mesh per ring would
    cost.
  - FPS and ring count are both written to the window title every frame.

--export-video FILE writes the visualization to a video file instead of opening the
window (video_export.py).

Module layout: renderer_cli.py parses and validates the command line,
renderer_launch.py loads the primes and builds the RenderSession, scene.py holds its GPU
state and steps and draws one frame with no window (renderer_frame.py issues the draw
calls), renderer_input.py maps the keys to session actions; this file keeps the sys.path
bootstrap, the GLFW window, its mouse callbacks, the pause protocol and the main loop.

Usage -- run as a PLAIN SCRIPT PATH, not `python -m primeatlas.visualization.shared.renderer`:
    pip install moderngl glfw numpy
    pip install Pillow   # optional -- enables the on-canvas HUD text overlay;
                          # everything else in this module works fine without
                          # it, see _PIL_AVAILABLE.
    python primeatlas/visualization/shared/renderer.py --source synthetic --count 20000000
    python primeatlas/visualization/shared/renderer.py --source sieve --upto 5000000
    python primeatlas/visualization/shared/renderer.py --source archive \
        --portal-folder "D:\\...\\PORTAL" --upto 50000000000

    Why plain-script-path and not `-m`: `python -m primeatlas.visualization.shared.renderer`
    makes Python import the `primeatlas` package FIRST (running
    `primeatlas/__init__.py`, which transitively imports `.manifest`, which
    does a bare `import window_sharding`) before this file's own body -- and
    therefore before the sys.path fix a few lines below ever runs. Run as a
    plain script path instead and that fix executes top-to-bottom before the
    `from primeatlas.visualization.shared.bigint import ...` line below is reached, exactly
    like prime_atlas_v2.py's own top-level `sys.path.insert(0, ".../prime_sieve")`
    (see that file) already has to do for the very same reason. If a
    subprocess launcher (rings_tab.py) wants `-m` invocation instead, it must
    set `PYTHONPATH` to include the repo root's `prime_sieve` directory itself
    before spawning the subprocess.

Controls:
    drag              pan (a mode may use the drag itself, see VizMode.drag --
                      the sphere rotates)
    scroll            zoom to cursor
    middle-click      recenter/fit -- resets pan to dead center and zoom to
                      fit_zoom_for_viewport() (fills the window's full
                      height, or width if the window is narrower than tall),
                      undoing any amount of prior scroll/drag in one action
    F11               toggle fullscreen -- ALSO re-fits zoom/pan the same
                      way as middle-click above whenever the toggle actually
                      changes the viewport size (both fullscreen->windowed
                      and windowed->fullscreen), since the old zoom was only
                      ever correct for the window size it was set at
    Up / Down         change N by +/- --n-step (recomputes ring buffer)
    PageUp / PageDown change N by +/- 100 * --n-step (coarse jump)
    Left / Right      scrub N by -/+1 (-/+10 with Ctrl held) -- if playback
                      is RUNNING, pressing either arrow pauses it for the
                      duration of the key press and resumes it automatically
                      the moment every held scrub key is released; if
                      playback is already STOPPED, scrubbing just moves N
                      and leaves it stopped
    Space             start/stop playback -- auto-advances N by exactly 1 per
                      tick (independent of --n-step), same as the HTML's own
                      Start/Stop button
    ] / [             faster / slower playback (+ / - also work as
                      aliases, in case ]/[ don't reach this window on a
                      given keyboard layout) -- multiplies the tempo
                      (ms/tick) by 0.8 / 1.25 each press (not a fixed ms
                      step: a flat +/-10ms is imperceptible at low tempos
                      and negligible at high ones), clamped to [30, 2000],
                      printed to the console each press so the change is
                      confirmable even when it's visually subtle
    R                 reset -- stops playback, N=1, returns to the rings mode,
                      clears Track P, re-enables auto-orbit, and drops back to
                      sequential mode even if --load-range was active (mirrors
                      the HTML's own Reset button, which always calls
                      resetSequential())
    Esc               quit

HUD: current N, item count, playback status, and the active mode's own lines are
drawn directly in this window's top-left corner (ports DrumRenderer's #drawHud text
overlay; the same lines also go to the console pane). Rings: factors of N, the
tracked/LCM block and any active window's range (Bertrand/Legendre/General Law), see
ring_hud.hud_lines_for_n; line: the pattern status line, see line_hud.pattern_hud_line.
Needs Pillow; without it there is no on-canvas text (everything else unaffected),
see _PIL_AVAILABLE. Size it with --hud-font-size (pixels, default 35) -- see
rasterize_hud_text's own docstring.

--hit-point-size: independent point size for rings ON the vertical
reference line (real divisors of N), separate from --point-size for every
other ring -- defaults to 40.0, or falls back to --point-size's own value
if you pass an explicit empty override some other way.
"""

import os
import queue
import sys
import time

# Allow `python primeatlas/visualization/shared/renderer.py` (not just `python -m
# primeatlas.visualization.shared.renderer`) to work by ensuring the repo root is on
# sys.path before the primeatlas.* imports below -- the subprocess launcher
# in rings_tab.py is free to pick either invocation style.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

# primeatlas/__init__.py transitively imports .manifest, which does a bare
# `import window_sharding` (see storage.py's own module docstring for why
# prime_sieve_v1.py/window_sharding.py live outside this package as separate
# top-level modules) -- so `prime_sieve` must be on sys.path before ANY
# `primeatlas.*` import below, not just inside load_archive() where the
# actual prime_sieve_v1 usage lives: a bare `from primeatlas.visualization.shared.bigint
# import ...` fails without this, even though bigint.py itself has
# no such dependency.
_PRIME_SIEVE_DIR = os.path.join(_REPO_ROOT, "prime_sieve")
if _PRIME_SIEVE_DIR not in sys.path:
    sys.path.insert(0, _PRIME_SIEVE_DIR)

from primeatlas.visualization.shared.stdin_commands import start_stdin_command_reader
from primeatlas.visualization.shared.gl_setup import create_window, setup_gl_resources
from primeatlas.visualization.shared.renderer_input import handle_key
from primeatlas.visualization.shared.renderer_cli import parse_args
from primeatlas.visualization.shared.renderer_launch import build_session
from primeatlas.visualization.mode_registry import MODES
from primeatlas.core import number_format
from primeatlas.core.app_settings import AppSettings

# Shaders (shaders.py), pure geometry (draw_primitives.py, the modes' own *_draw.py),
# HUD text (hud_text.py and the modes' *_hud.py) and playback rules (playback.py) make no
# GL calls; gl_setup.py, scene.py and renderer_frame.py do. This file wires a Scene into
# the GLFW window, its callbacks and the main loop.


def run(args):
    from primeatlas.visualization.shared.audio import Instruments, LiveAudio
    audio = None
    try:
        if getattr(args, 'audio', False):
            audio = LiveAudio(Instruments(args.sound_low, args.sound_prime, args.sound_lcm))
            if not audio.start():
                print(f'AUDIO: unavailable: {audio.error}. Install sounddevice in this Python '
                      'or check the output device; visualization continues without sound.', flush=True)
                audio.close()
                audio = None
            else:
                print('AUDIO: enabled (8 voices maximum; sound on advancing ticks)', flush=True)
        return _run_visualization(args, audio)
    finally:
        if audio is not None:
            audio.close()


def _key_names(glfw):
    """GLFW key -> renderer_input key name."""
    return {
        glfw.KEY_UP: "up", glfw.KEY_DOWN: "down", glfw.KEY_PAGE_UP: "page_up",
        glfw.KEY_PAGE_DOWN: "page_down", glfw.KEY_LEFT: "left", glfw.KEY_RIGHT: "right",
        glfw.KEY_BACKSPACE: "backspace", glfw.KEY_HOME: "home", glfw.KEY_SPACE: "space",
        glfw.KEY_R: "r", glfw.KEY_ESCAPE: "escape", glfw.KEY_F11: "f11",
        # '+' / '-' are aliases for ']' / '[' where a keyboard layout does not deliver
        # the brackets.
        glfw.KEY_RIGHT_BRACKET: "faster", glfw.KEY_EQUAL: "faster",
        glfw.KEY_LEFT_BRACKET: "slower", glfw.KEY_MINUS: "slower",
    }


def _run_visualization(args, audio=None):
    import glfw
    import moderngl

    from primeatlas.visualization.shared.scene import Scene
    from primeatlas.visualization.shared.window_mode import FullscreenToggle

    # The session first: a mode that refuses to open (LaunchAborted) opens no window.
    session = build_session(args)
    if session is None:
        return
    window = create_window(args, MODES[args.viz_mode].window_title)
    gl = setup_gl_resources(moderngl.create_context(), args)
    scene = Scene(gl, session, args, now=time.perf_counter(), audio=audio)

    def framebuffer_size():
        return glfw.get_framebuffer_size(window)

    def on_scroll(_window, _dx, dy):
        # session.cam_last_mouse is the cursor (kept by on_cursor_pos); the viewport
        # size is the window's, which session.py cannot read.
        session.on_scroll(dy, session.cam_last_mouse, framebuffer_size())

    # A left press/release pair that moved less than this many pixels is a click
    # (forwarded to the mode, see RenderSession.click), not a drag.
    click_slop_px = 4.0
    press_pos = {"xy": None}

    def on_mouse_button(_window, button, action, _mods):
        if button == glfw.MOUSE_BUTTON_LEFT:
            session.set_dragging(action == glfw.PRESS)
            x, y = glfw.get_cursor_pos(window)
            if action == glfw.PRESS:
                press_pos["xy"] = (x, y)
            elif press_pos["xy"] is not None:
                px, py = press_pos["xy"]
                press_pos["xy"] = None
                if abs(x - px) <= click_slop_px and abs(y - py) <= click_slop_px:
                    # Cursor positions are in window coordinates; the camera works in
                    # framebuffer pixels (they differ on a scaled display).
                    fb_w, fb_h = framebuffer_size()
                    win_w, win_h = glfw.get_window_size(window)
                    sx = fb_w / win_w if win_w else 1.0
                    sy = fb_h / win_h if win_h else 1.0
                    session.click(x * sx, y * sy, (fb_w, fb_h))
        elif button == glfw.MOUSE_BUTTON_MIDDLE and action == glfw.PRESS:
            session.recenter(framebuffer_size())

    def on_cursor_pos(_window, x, y):
        session.on_cursor_pos(x, y)

    fullscreen = FullscreenToggle(glfw, window)
    print('F11: toggle fullscreen (auto-fits zoom to the new window size); '
          'middle-click: recenter/fit view; Esc: close visualization', flush=True)

    # Live pause/resume -- opt-in (--pipe-stdin-commands). command_queue is None when
    # the flag is off: a window close is then a real exit.
    command_queue = start_stdin_command_reader() if args.pipe_stdin_commands else None

    key_names = _key_names(glfw)
    actions = {glfw.PRESS: "press", glfw.REPEAT: "repeat", glfw.RELEASE: "release"}

    def on_key(_window, key, _scancode, action, mods):
        command = handle_key(session, key_names.get(key), actions.get(action),
                             ctrl=bool(mods & glfw.MOD_CONTROL), n_step=args.n_step,
                             out=print, refresh_hud=scene.refresh_hud)
        if command == "close":
            glfw.set_window_should_close(window, True)
        elif command == "fullscreen":
            # Either direction changes the viewport, so the view is fitted again
            # (session.recenter, as the middle click) -- unless the toggle failed
            # (no monitor) and the size stayed.
            before = framebuffer_size()
            fullscreen.toggle()
            after = framebuffer_size()
            if after != before:
                session.recenter(after)

    glfw.set_scroll_callback(window, on_scroll)
    glfw.set_mouse_button_callback(window, on_mouse_button)
    glfw.set_cursor_pos_callback(window, on_cursor_pos)
    glfw.set_key_callback(window, on_key)

    frame_count = 0
    fps_t0 = time.perf_counter()
    try:
        while not glfw.window_should_close(window):
            glfw.poll_events()
            if command_queue is not None and glfw.window_should_close(window):
                if _pause(glfw, window, fullscreen, command_queue):
                    break
                continue

            scene.step(time.perf_counter())
            gl.ctx.screen.use()
            scene.draw(framebuffer_size())
            glfw.swap_buffers(window)

            frame_count += 1
            now = time.perf_counter()
            if now - fps_t0 >= 0.5:
                fps = frame_count / (now - fps_t0)
                glfw.set_window_title(
                    window, f"{session.mode.window_title}  N={number_format.whole(scene.last_n)}  "
                            f"{session.mode.count_label}={number_format.whole(session.hud_count)}  "
                            f"fps={number_format.decimal(fps, 1)}")
                frame_count = 0
                fps_t0 = now
    finally:
        scene.release()
        glfw.terminate()


def _pause(glfw, window, fullscreen, command_queue):
    """A close request with --pipe-stdin-commands: the close is cancelled, the window
    hidden, "RING_VIZ_PAUSED" printed (rings_tab.py's _poll_queue reads it), and the
    process idles -- pumping the OS message loop so Windows does not mark it "Not
    Responding", no rendering or audio -- until "RESUME" (the window shown again,
    "RING_VIZ_RESUMED"; session, playback and audio untouched) or stdin's end
    (__STDIN_CLOSED__: the Tkinter side is gone, nobody can resume). Returns True when
    the process should exit."""
    glfw.set_window_should_close(window, False)
    if not fullscreen.hide_for_pause():
        print("Could not leave fullscreen; window remains visible", flush=True)
        return False
    print("RING_VIZ_PAUSED", flush=True)
    paused = True
    while paused:
        glfw.wait_events_timeout(0.2)
        try:
            while True:
                cmd = command_queue.get_nowait()
                if cmd == "RESUME":
                    paused = False
                elif cmd == "__STDIN_CLOSED__":
                    glfw.set_window_should_close(window, True)
                    paused = False
        except queue.Empty:
            pass
    if glfw.window_should_close(window):
        return True
    fullscreen.show_after_pause()
    print("RING_VIZ_RESUMED", flush=True)
    return False


def main():
    number_format.apply_saved(AppSettings(_REPO_ROOT))
    args = parse_args(__doc__)
    if args.export_video is not None:
        from primeatlas.visualization.shared.video_export import export_video
        commands = start_stdin_command_reader() if args.pipe_stdin_commands else None
        sys.exit(export_video(args, commands=commands))
    run(args)


if __name__ == "__main__":
    main()
