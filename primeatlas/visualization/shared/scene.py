"""
scene.py -- Scene, one visualization's GPU state and frame loop step, with no window.

A Scene owns what a RenderSession (session.py, GL-free) shows on the GPU: the two ring
buffers (normal and hit rings, see split_hit_normal_vertex_data in draw_primitives.py),
the active mode's markers, segments and world labels, and the HUD texture. step(now)
advances one frame -- extends the loaded buffer, ticks playback, rebuilds on a change of
N or re-uploads the mode's draw data on a view change -- and draw(size) draws it into
the bound framebuffer (renderer_frame.draw_frame). The clock is given: renderer.py
passes the wall clock, an offscreen caller its own frame time. A video scene
(`frame_interval` set) steps by the video's frame clock instead: ticks fall on the exact
tempo grid, a background seek is waited for, and the HUD leaves out the playback status.
Every GPU object a Scene makes is released when replaced and by release().

Imports no GLFW: the window, its input and the main loop are renderer.py's.
"""

import moderngl

from primeatlas.visualization.shared.hud_text import hud_quad_vertex_data
from primeatlas.visualization.shared.renderer_frame import draw_frame
from primeatlas.visualization.shared.world_labels import LabelLayout, build_label_atlas


def _release(*objects):
    for obj in objects:
        if obj is not None:
            obj.release()


class Scene:
    """`gl` is a gl_setup.GLResources, `session` a RenderSession, `args` the renderer's
    arguments (point_size, hud_font_size); `now` starts the playback clock (seconds);
    `out` prints a line (the HUD JSON, playback messages). `frame_interval` (seconds per
    video frame) makes this a video scene, see step(); None is the live window's."""

    def __init__(self, gl, session, args, *, now, audio=None, out=print, frame_interval=None):
        self.gl = gl
        self.session = session
        self.args = args
        self.audio = audio
        self.out = out
        self.frame_interval = frame_interval
        self.last_tick = now
        self.last_n = session.n
        self.ring_count = self.ring_count_hit = 0
        self._ring = []          # vbo_normal, vbo_hit, vao_normal, vao_hit
        self._mode_objects = []  # marker/segment buffers and VAOs, label buffer and VAO
        self.mode_draw = {"marker_vao": None, "marker_count": 0, "segment_vao": None,
                          "segment_count": 0, "labels": None, "label_vbo": None,
                          "label_vao": None}
        self._rebuild(session.n)

    # --- GPU uploads ----------------------------------------------------------------

    def refresh_hud(self):
        """Prints the HUD JSON line and uploads the on-canvas HUD texture
        (session.refresh_hud computes both)."""
        gl = self.gl
        json_line, rgba, w, h = self.session.refresh_hud(
            self.args.hud_font_size, status=self.frame_interval is None)
        self.out(json_line)
        if gl.hud_quad_vao is None:
            return
        _release(gl.hud_tex_holder["tex"])
        gl.hud_tex_holder["tex"] = None
        if rgba is None:
            return
        tex = gl.ctx.texture((w, h), 4, rgba.tobytes())
        tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
        gl.hud_tex_holder["tex"] = tex
        gl.hud_quad_vbo.write(hud_quad_vertex_data(w, h).tobytes())

    def _upload_mode_draw_data(self):
        """The active mode's world-space draw data (VizMode.marker_data, segment_data,
        world_labels), replacing the previous upload."""
        gl, session, draw = self.gl, self.session, self.mode_draw
        _release(*self._mode_objects)
        self._mode_objects = []
        _release(gl.label_tex_holder["tex"])
        gl.label_tex_holder["tex"] = None
        draw.update(marker_vao=None, segment_vao=None, labels=None, label_vbo=None,
                    label_vao=None)

        markers = session.mode.marker_data()
        draw["marker_count"] = 0 if markers is None else len(markers)
        if draw["marker_count"]:
            vbo = gl.ctx.buffer(markers.astype("f4").tobytes())
            draw["marker_vao"] = gl.make_marker_vao(vbo)
            self._mode_objects += [draw["marker_vao"], vbo]
        segments = session.mode.segment_data()
        draw["segment_count"] = 0 if segments is None else len(segments)
        if draw["segment_count"]:
            vbo = gl.ctx.buffer(segments.astype("f4").tobytes())
            draw["segment_vao"] = gl.make_segment_vao(vbo)
            self._mode_objects += [draw["segment_vao"], vbo]
        labels = session.mode.world_labels()
        if labels and gl.prog_text is not None:
            rgba, sizes, rects = build_label_atlas(labels, session.mode.label_font_size)
            if rgba is not None:
                tex = gl.ctx.texture((rgba.shape[1], rgba.shape[0]), 4, rgba.tobytes())
                tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
                gl.label_tex_holder["tex"] = tex
                draw["labels"] = LabelLayout(labels, sizes, rects)
                draw["label_vbo"] = gl.ctx.buffer(reserve=max(1, len(labels)) * 6 * 4 * 4)
                draw["label_vao"] = gl.ctx.vertex_array(
                    gl.prog_text, [(draw["label_vbo"], "2f 2f", "in_pos", "in_uv")])
                self._mode_objects += [draw["label_vao"], draw["label_vbo"]]

    def _rebuild(self, n_value, prev_ring_count=None, advancing=False):
        """GL-side half of session.rebuild(): uploads its vertex data into fresh ring
        buffers (the old ones released), the mode's draw data and the HUD."""
        gl = self.gl
        data_normal, data_hit, count, count_hit = self.session.rebuild(
            n_value, prev_ring_count=prev_ring_count, advancing=advancing, audio=self.audio)
        _release(*self._ring)
        normal_bytes, hit_bytes = data_normal.tobytes(), data_hit.tobytes()
        # A 0-ring buffer is a 20-byte placeholder; draw_frame draws `count` vertices.
        vbo_normal = gl.ctx.buffer(normal_bytes) if normal_bytes else gl.ctx.buffer(reserve=20)
        vbo_hit = gl.ctx.buffer(hit_bytes) if hit_bytes else gl.ctx.buffer(reserve=20)
        self._ring = [gl.make_ring_vao(vbo_normal), gl.make_ring_vao(vbo_hit),
                      vbo_normal, vbo_hit]
        self.ring_count, self.ring_count_hit = count, count_hit
        self._upload_mode_draw_data()
        self.refresh_hud()

    # --- frame ----------------------------------------------------------------------

    def step(self, now):
        """One frame's state change at time `now` (seconds, the same clock as the
        constructor's): extend the loaded buffer while N nears its ceiling, then the
        playback ticks that are due, then a rebuild if N changed (or a rebuild was
        forced), else the mode's draw data if its view changed.

        Live (frame_interval None): at most one tick per step, once tempo_ms has passed
        since the last one. Video: tick j falls in the frame nearest to j * tempo_ms
        after the start, so a tempo shorter than a frame gives several ticks in one
        step, each rebuilt on its own (its sound and resonance state as live); a
        background seek a tick starts is waited for before the rebuild."""
        session = self.session
        msg = session.extend_buffer_if_needed()
        if msg is not None:
            self.out(msg)

        if self.frame_interval is None:
            if session.playback_running and (now - self.last_tick) * 1000.0 >= session.tempo_ms:
                self.last_tick = now
                self._tick()
        else:
            # Half a frame early = the nearest frame; the epsilon absorbs float error.
            frame_end = now + self.frame_interval / 2 + 1e-9
            while session.playback_running and                     self.last_tick + session.tempo_ms / 1000.0 <= frame_end:
                self.last_tick += session.tempo_ms / 1000.0
                self._tick()
                session.wait_for_background_seek()
                self._apply_changes()
        self._apply_changes()

    def _tick(self):
        """One playback tick; a stop at the ceiling is reported."""
        if self.session.tick():
            self.out("Playback stopped: N reached the loaded ceiling")
            # N does not change on a stop, so no rebuild refreshes the HUD's
            # "running" field this frame.
            self.refresh_hud()

    def _apply_changes(self):
        """A rebuild if N changed (or one was forced), else the mode's draw data if its
        view changed."""
        session = self.session
        if session.n != self.last_n or session.n_force_rebuild:
            self.last_n = session.n
            self._rebuild(self.last_n, prev_ring_count=self.ring_count,
                          advancing=session.n_advancing)
            session.n_advancing = False
            session.n_force_rebuild = False
            session.view_dirty = False
        elif session.view_dirty:
            # A mode's drag (the sphere's rotation) changes only its draw data.
            session.view_dirty = False
            session.mode.reproject()
            self._upload_mode_draw_data()

    def draw(self, size):
        """Draws the current state into the bound framebuffer of `size` (width,
        height)."""
        vao_normal, vao_hit = self._ring[0], self._ring[1]
        draw_frame(self.gl, self.session, self.mode_draw, self.args.point_size, size,
                   vao_normal, vao_hit, self.ring_count, self.ring_count_hit)

    def release(self):
        """Releases every GPU object this scene made."""
        gl = self.gl
        _release(*self._ring, *self._mode_objects, gl.hud_tex_holder["tex"],
                 gl.label_tex_holder["tex"])
        self._ring, self._mode_objects = [], []
        gl.hud_tex_holder["tex"] = gl.label_tex_holder["tex"] = None
