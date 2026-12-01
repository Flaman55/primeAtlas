"""visualization/shared/renderer_input.py: the renderer's keys, by name, with no GLFW.

Criterion 1 (keys): Up/Down change N by n_step, PageUp/PageDown by 100 x n_step, on press and
repeat; Left/Right scrub (Ctrl: by 10), a release resumes and refreshes the HUD when it
resumed; Backspace/Home go to the mode on press only; Space, R, faster ( ] = ) and slower
( [ - ) act on press only (never on repeat) and refresh the HUD, the tempo and Space's message
printed; Esc asks to close, F11 to toggle fullscreen; any other key does nothing.
    python unitTests/test_renderer_input.py
"""
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "prime_sieve")]

from primeatlas.visualization.shared import renderer_input  # noqa: E402


class Keys(unittest.TestCase):

    def setUp(self):
        self.session = mock.MagicMock()
        self.session.toggle_space.return_value = "started"
        self.session.tempo_faster.return_value = "tempo 80"
        self.session.tempo_slower.return_value = "tempo 125"
        self.session.scrub_release.return_value = (None, False)
        self.out = []
        self.refreshed = 0

    def refresh(self):
        self.refreshed += 1

    def key(self, name, action="press", ctrl=False):
        return renderer_input.handle_key(self.session, name, action, ctrl=ctrl, n_step=1000,
                                         out=self.out.append, refresh_hud=self.refresh)

    def test_n_steps(self):
        for name, delta in (("up", 1000), ("down", -1000), ("page_up", 100000),
                            ("page_down", -100000)):
            for action in ("press", "repeat"):
                self.session.reset_mock()
                self.assertIsNone(self.key(name, action))
                self.session.bump_n.assert_called_once_with(delta)
            self.session.reset_mock()
            self.key(name, "release")
            self.session.bump_n.assert_not_called()
        self.assertEqual(self.refreshed, 0)

    def test_scrub(self):
        self.key("right", "press")
        self.session.scrub_advance.assert_called_with(True, False, is_first_press=True)
        self.key("left", "repeat", ctrl=True)
        self.session.scrub_advance.assert_called_with(False, True, is_first_press=False)
        self.key("left", "release")
        self.assertEqual(self.refreshed, 0, "no resume, no refresh")
        self.session.scrub_release.return_value = ("Playback resumed", True)
        self.key("right", "release")
        self.assertEqual((self.out, self.refreshed), (["Playback resumed"], 1))

    def test_mode_keys_on_press_only(self):
        self.key("backspace", "press")
        self.key("home", "press")
        self.key("home", "repeat")
        self.assertEqual(self.session.key.call_args_list, [mock.call("backspace"), mock.call("home")])
        self.assertEqual(self.refreshed, 0)

    def test_playback_keys_on_press_only(self):
        for name in ("space", "r", "faster", "slower"):
            self.key(name, "repeat")
            self.key(name, "release")
        self.session.toggle_space.assert_not_called()
        self.session.reset.assert_not_called()
        self.assertEqual(self.refreshed, 0)
        self.key("space")
        self.key("r")
        self.key("faster")
        self.key("slower")
        self.session.reset.assert_called_once()
        self.assertEqual(self.out, ["started", "tempo 80", "tempo 125"])
        self.assertEqual(self.refreshed, 4)

    def test_space_without_message(self):
        self.session.toggle_space.return_value = None
        self.key("space")
        self.assertEqual((self.out, self.refreshed), ([], 1))

    def test_window_commands(self):
        self.assertEqual(self.key("escape"), "close")
        self.assertEqual(self.key("escape", "repeat"), "close")
        self.assertIsNone(self.key("escape", "release"))
        self.assertEqual(self.key("f11"), "fullscreen")
        self.assertIsNone(self.key("f11", "release"))

    def test_other_key_does_nothing(self):
        self.assertIsNone(self.key("x"))
        self.assertIsNone(self.key(None))
        self.assertEqual(self.session.method_calls, [])
        self.assertEqual(self.refreshed, 0)


if __name__ == "__main__":
    unittest.main()
