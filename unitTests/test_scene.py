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
