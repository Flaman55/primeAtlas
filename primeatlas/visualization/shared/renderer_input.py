"""
renderer_input.py -- the visualization window's keys, by name, with no GLFW.

renderer.py turns a GLFW key event into a key name and an action ("press", "repeat",
"release") and calls handle_key(); the session (session.py) does the work, the window
gets back what only it can do (close, fullscreen). Names: up, down, page_up, page_down
(N by --n-step, 100 x --n-step), left, right (scrub; Ctrl by 10), backspace, home (the
mode's own), space (start/stop), r (reset), faster ( ] or + ), slower ( [ or - ),
escape, f11.
"""

_N_STEPS = {"up": 1, "down": -1, "page_up": 100, "page_down": -100}


def handle_key(session, name, action, *, ctrl, n_step, out, refresh_hud):
    """Applies key `name` with `action` to `session`; `out` prints a line, refresh_hud()
    re-emits the HUD. Returns "close" (Esc), "fullscreen" (F11 press) or None."""
    if name in ("left", "right"):
        # The one key that also acts on release: scrubbing pauses running playback
        # while held and resumes it when released (session.scrub_advance/_release).
        if action in ("press", "repeat"):
            session.scrub_advance(name == "right", ctrl, is_first_press=(action == "press"))
        elif action == "release":
            msg, needs_refresh = session.scrub_release()
            if msg is not None:
                out(msg)
            if needs_refresh:
                # N does not change on a release, so no rebuild refreshes the
                # HUD's [Stopped]->[Running] text this frame.
                refresh_hud()
        return None
    if name == "f11":
        return "fullscreen" if action == "press" else None
    if action not in ("press", "repeat"):
        return None
    if name == "escape":
        return "close"
    if name in _N_STEPS:
        session.bump_n(_N_STEPS[name] * n_step)
        return None
    if name in ("backspace", "home"):
        if action == "press":
            session.key(name)
        return None

    # Toggles and tempo steps act on press only: holding Space must not rapid-fire
    # start/stop the way holding Up steps N.
    if action != "press" or name not in ("space", "r", "faster", "slower"):
        return None
    if name == "space":
        msg = session.toggle_space()
        if msg is not None:
            out(msg)
    elif name == "r":
        session.reset()
    elif name == "faster":
        out(session.tempo_faster())
    else:
        out(session.tempo_slower())
    # Running/tempo change without a rebuild this frame: the HUD shows it at once.
    refresh_hud()
    return None
