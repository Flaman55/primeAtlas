"""visualization/shared/scene.py: one visualization's GPU state and frame loop step, drawn
without a window.

Criteria:
  2. A scene draws without a window: on a context with no window and a WxH framebuffer
     the frame shows the rings, not only the background; the same state drawn twice
     gives the same pixels; the same state drawn in a (hidden) window gives the same
     pixels as without one.
  3. step(now) ticks playback once at least tempo_ms after the last tick, never more
     than one tick per step; the buffer is extended before the tick; a stop at the
     ceiling prints its message and the HUD.
  4. A change of N rebuilds once per step and releases the old ring buffers: 200 changes
     leave as many live GPU buffers and vertex arrays as one.
  5. A mode's view change (view_dirty) uploads the mode's draw data only: no ring
     rebuild, no HUD.
  6. The HUD is printed on a rebuild and on a ceiling stop.
  7. A frame draws at any size (1x1, wide, tall) and when the size changes between frames.
  8. scene.py imports no GLFW.
  9. build_session returning None opens no window.
 10. A video scene (frame_interval set) ticks on the exact tempo grid: tick j lands in the
     frame nearest to j * tempo_ms, several ticks in one frame when tempo_ms is shorter
     than a frame, each with its own rebuild; a live scene keeps one tick per step.
 11. A video scene waits for a background seek started by a tick and shows its result in
     the same frame, never the "Searching..." state.
 12. A video scene's HUD has no Running/Stopped status; a live scene's has.
Without OpenGL 3.3 every check here is skipped (SKIPPED (no OpenGL 3.3)).
Windows, real display:
    python unitTests/test_scene.py
"""
from pathlib import Path
import subprocess
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "prime_sieve"), str(ROOT / "constellation")]

import moderngl  # noqa: E402

from primeatlas.visualization.shared import gl_setup, renderer  # noqa: E402
from primeatlas.visualization.shared.renderer_cli import build_parser  # noqa: E402
from primeatlas.visualization.shared.renderer_launch import build_session  # noqa: E402

try:
    _CTX = moderngl.create_standalone_context(require=330)
except Exception:  # noqa: BLE001 -- no GPU / driver: every check skips
    _CTX = None

BACKGROUND = (13, 13, 18)   # draw_frame's clear colour (0.05, 0.05, 0.07) as bytes


def _args(*extra):
    return build_parser().parse_args(["--source", "synthetic", "--count", "2000", *extra])


def _scene(ctx, session=None, args=None, out=None):
    from primeatlas.visualization.shared.scene import Scene
    args = args or _args()
    gl = gl_setup.setup_gl_resources(ctx, args)
    return Scene(gl, session or build_session(args), args, now=0.0,
                 out=out if out is not None else (lambda *_a: None))


def _pixels(ctx, scene, size):
    fbo = ctx.simple_framebuffer(size)
    fbo.use()
    scene.draw(size)
    data = fbo.read(components=3)
    fbo.release()
    return data


@unittest.skipIf(_CTX is None, "no OpenGL 3.3")
class Draws(unittest.TestCase):

    def test_rings_not_background(self):
        scene = _scene(_CTX)
        data = _pixels(_CTX, scene, (320, 200))
        lit = sum(1 for i in range(0, len(data), 3) if tuple(data[i:i + 3]) != BACKGROUND)
        self.assertGreater(lit, 50, "the rings are drawn")
        scene.release()

    def test_same_state_same_pixels(self):
        scene = _scene(_CTX)
        self.assertEqual(_pixels(_CTX, scene, (320, 200)), _pixels(_CTX, scene, (320, 200)))
        scene.release()

    def test_any_size(self):
        scene = _scene(_CTX)
        for size in ((1, 1), (400, 90), (90, 400), (320, 200), (1, 1)):
            data = _pixels(_CTX, scene, size)
            self.assertEqual(len(data), size[0] * size[1] * 3, size)
        scene.release()

    def test_window_gives_the_same_pixels(self):
        import glfw
        if not glfw.init():
            self.skipTest("no GLFW display")
        try:
            args = _args("--width", "320", "--height", "200")
            window = gl_setup.create_window(args, "test", visible=False)
            ctx = moderngl.create_context()
            scene = _scene(ctx, args=args)
            ctx.screen.use()
            scene.draw((320, 200))
            on_screen = ctx.screen.read(components=3)
            scene.release()
            glfw.destroy_window(window)
        finally:
            glfw.terminate()
            _CTX.__enter__()   # the window's context was current; make ours current again
        offscreen_scene = _scene(_CTX, args=args)
        self.assertEqual(_pixels(_CTX, offscreen_scene, (320, 200)), on_screen)
        offscreen_scene.release()


@unittest.skipIf(_CTX is None, "no OpenGL 3.3")
class Steps(unittest.TestCase):

    def setUp(self):
        # A sieve source opens below its loaded ceiling, so playback can start.
        args = build_parser().parse_args(["--source", "sieve", "--upto", "5000"])
        self.out = []
        self.session = build_session(args)
        self.scene = _scene(_CTX, self.session, args, out=self.out.append)

    def tearDown(self):
        self.scene.release()

    def test_tick_clock(self):
        s = self.session
        s.toggle_space()
        self.assertTrue(s.playback_running)
        tempo = s.tempo_ms / 1000.0
        self.scene.step(0.0)            # the clock starts at the scene's now=0.0
        n0 = s.n
        self.scene.step(tempo * 0.5)
        self.assertEqual(s.n, n0, "no tick before tempo_ms")
        self.scene.step(tempo * 1.01)
        self.assertEqual(s.n, n0 + 1, "one tick after tempo_ms")
        self.scene.step(tempo * 100)
        self.assertEqual(s.n, n0 + 2, "never more than one tick per step")
        self.scene.step(tempo * 100)
        self.assertEqual(s.n, n0 + 2, "the next tick waits tempo_ms again")

    def test_extend_before_tick_and_ceiling_stop(self):
        s = self.session
        s.toggle_space()
        calls = []
        with mock.patch.object(s, "extend_buffer_if_needed",
                               side_effect=lambda: calls.append("extend")), \
                mock.patch.object(s, "tick", side_effect=lambda: calls.append("tick") or True):
            self.out.clear()
            self.scene.step(10.0)
        self.assertEqual(calls, ["extend", "tick"])
        self.assertIn("Playback stopped: N reached the loaded ceiling", self.out)
        self.assertTrue(any(str(line).startswith("HUD_STATE:") for line in self.out),
                        "the HUD is printed on the stop")

    def test_rebuild_once_per_change(self):
        s = self.session
        with mock.patch.object(s, "rebuild", wraps=s.rebuild) as rebuild:
            self.scene.step(0.0)
            self.assertEqual(rebuild.call_count, 0, "nothing changed")
            s.bump_n(5)
            self.out.clear()
            self.scene.step(0.0)
            self.scene.step(0.0)
        self.assertEqual(rebuild.call_count, 1)
        self.assertTrue(any(str(line).startswith("HUD_STATE:") for line in self.out))

    def test_old_buffers_released(self):
        live = {"buffer": 0, "vao": 0}
        made_buffer, made_vao = moderngl.Context.buffer, moderngl.Context.vertex_array
        release_buffer, release_vao = moderngl.Buffer.release, moderngl.VertexArray.release

        def buffer(ctx, *a, **k):
            live["buffer"] += 1
            return made_buffer(ctx, *a, **k)

        def vertex_array(ctx, *a, **k):
            live["vao"] += 1
            return made_vao(ctx, *a, **k)

        def buffer_release(obj):
            live["buffer"] -= 1
            return release_buffer(obj)

        def vao_release(obj):
            live["vao"] -= 1
            return release_vao(obj)

        with mock.patch.object(moderngl.Context, "buffer", buffer), \
                mock.patch.object(moderngl.Context, "vertex_array", vertex_array), \
                mock.patch.object(moderngl.Buffer, "release", buffer_release), \
                mock.patch.object(moderngl.VertexArray, "release", vao_release):
            self.session.bump_n(1)
            self.scene.step(0.0)
            after_one = dict(live)
            for _ in range(200):
                self.session.bump_n(1)
                self.scene.step(0.0)
            self.assertEqual(live, after_one, "200 changes leave no more live objects than one")

    def test_view_change_uploads_mode_data_only(self):
        s = self.session
        s.view_dirty = True
        self.out.clear()
        with mock.patch.object(s, "rebuild") as rebuild, \
                mock.patch.object(s.mode, "reproject") as reproject:
            self.scene.step(0.0)
        rebuild.assert_not_called()
        reproject.assert_called_once()
        self.assertFalse(s.view_dirty)
        self.assertEqual(self.out, [], "no HUD")


@unittest.skipIf(_CTX is None, "no OpenGL 3.3")
class VideoSteps(unittest.TestCase):

    def _video_scene(self, tempo_ms, fps, upto="5000"):
        from primeatlas.visualization.shared.scene import Scene
        args = build_parser().parse_args(["--source", "sieve", "--upto", upto,
                                          "--tempo-ms", str(tempo_ms)])
        session = build_session(args)
        out = []
        scene = Scene(gl_setup.setup_gl_resources(_CTX, args), session, args, now=0.0,
                      out=out.append, frame_interval=1.0 / fps)
        self.addCleanup(scene.release)
        session.toggle_space()
        return scene, session, out

    def test_ticks_on_the_tempo_grid(self):
        scene, session, _ = self._video_scene(120, 30)
        n0 = session.n
        seen = []
        for k in range(31):
            scene.step(k / 30)
            seen.append(session.n - n0)
        # tick j at j * 120 ms = frame j * 3.6, rounded to the nearest frame
        expected = [sum(1 for j in range(1, 20) if round(j * 3.6) <= k) for k in range(31)]
        self.assertEqual(seen, expected)

    def test_several_ticks_per_frame_each_rebuilt(self):
        scene, session, out = self._video_scene(30, 10)
        n0 = session.n
        with mock.patch.object(session, "rebuild", wraps=session.rebuild) as rebuild:
            for k in range(11):
                scene.step(k / 10)
        # ticks at 30 ms steps up to 1000 ms (nearest frame: up to 1050 ms) -> 35 ticks
        self.assertEqual(session.n - n0, 35)
        self.assertEqual(rebuild.call_count, 35, "every tick gets its own rebuild")
        self.assertTrue(all(call.kwargs.get("advancing") for call in rebuild.call_args_list))

    def test_live_scene_keeps_one_tick_per_step(self):
        scene, session, _ = self._video_scene(30, 10)
        scene.frame_interval = None
        n0 = session.n
        scene.step(5.0)
        self.assertEqual(session.n, n0 + 1)

    def test_waits_for_background_seek(self):
        import threading
        import time
        scene, session, _ = self._video_scene(120, 30)
        session.chunk_size = 500   # the seek's search stride reads it
        n0 = session.n
        started = threading.Event()

        def slow_search():
            started.set()
            time.sleep(0.3)
            return n0 + 7, True

        def tick():
            session.start_background_seek(slow_search, True, "none")
            return False

        searching = []
        rebuild = session.rebuild

        def watch(n_value, **kwargs):
            searching.append(session._seek_thread is not None)
            return rebuild(n_value, **kwargs)

        with mock.patch.object(session.mode, "tick", side_effect=tick),                 mock.patch.object(session, "rebuild", side_effect=watch):
            scene.step(4 / 30)
        self.assertTrue(started.is_set())
        self.assertEqual(scene.last_n, n0 + 7, "the seek's result is shown in this frame")
        self.assertEqual(searching, [False], "no rebuild while the seek is in flight")

    def test_video_hud_has_no_status(self):
        from primeatlas.visualization.shared.hud_text import compose_hud_canvas_lines
        live = compose_hud_canvas_lines(5, 3, ["x"], True, 120)
        video = compose_hud_canvas_lines(5, 3, ["x"], True, 120, status=False)
        self.assertIn("Running (120ms/tick)", live[0])
        self.assertNotIn("Running", video[0])
        self.assertNotIn("[", video[0])
        self.assertEqual(video[1:], ["x"])
        scene, session, _ = self._video_scene(120, 30)
        with mock.patch.object(session, "refresh_hud", wraps=session.refresh_hud) as refresh:
            scene.refresh_hud()
        self.assertEqual(refresh.call_args.kwargs.get("status"), False)


class Imports(unittest.TestCase):

    def test_scene_imports_no_glfw(self):
        code = ("import sys; sys.path[:0] = [r'%s', r'%s']; "
                "import primeatlas.visualization.shared.scene; "
                "print('glfw' in sys.modules)") % (ROOT, ROOT / "prime_sieve")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), "False", out.stderr)


class Launch(unittest.TestCase):

    def test_no_session_opens_no_window(self):
        with mock.patch.object(renderer, "build_session", return_value=None), \
                mock.patch.object(renderer, "create_window") as create_window:
            renderer._run_visualization(_args())
        create_window.assert_not_called()


if __name__ == "__main__":
    if _CTX is None:
        print("SKIPPED (no OpenGL 3.3)")
    unittest.main()
