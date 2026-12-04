"""
sphere_tab.py -- SphereTab(VizTabBase), the Visualization > Sphere sub-tab. It launches
the shared GPU renderer (primeatlas/visualization/shared/renderer.py) in its own window
and process with --source none --viz-mode sphere: the first K primes as rings on a sphere
through one common node (see sphere_mode.py). The storage folder goes along as
--portal-folder; the renderer reads it as a list of primes around N (primality of N, the
jumps to the previous/next prime).

The visualization-mode selector lists the sphere's modes: rings (--viz-mode sphere) and
fibers (--viz-mode sphere_fibers, see fibers_mode.py; its fibers selector picks resonance
or lineage, and only this mode sends the fibers arguments). With an empty storage,
Start offers to generate a range first (as the Rings sub-tab does); Cancel starts the
sphere without a storage (primality unknown, Left/Right plain steps). Launching, the
console, the HUD panel and live pause/resume come from VizTabBase; this tab builds its
form and the argv.
"""
import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox

from ...generation.logged_runners import LocalLoggedRunner
from ...generation.quick_number import _eval_quick_number
from ...generation.window_planning import find_highest_populated_floor
from ...generation.generation_console import GenerationConsole
from ..shared import viz_const as _const
from ..shared.playback import TEMPO_MS_MAX, TEMPO_MS_MIN
from ..shared.viz_tab_base import VizTabBase
from .fibers_mode import MIN_SAMPLES
from .sphere_mode import MIN_SEGMENTS, SPHERE_MAX_RINGS
from ...core import number_field
from ...core.number_text import fraction_value
from ...core.wrap_label import WrapLabel

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
RENDERER_SCRIPT = os.path.join(os.path.dirname(_THIS_DIR), "shared", "renderer.py")

MODE_RINGS = "rings"
MODE_FIBERS = "fibers"
MODES = (MODE_RINGS, MODE_FIBERS)
# --viz-mode of every tab mode.
VIZ_MODES = {MODE_RINGS: "sphere", MODE_FIBERS: "sphere_fibers"}
# Fibers of the fibers mode (fibers_mode.FIBER_KINDS).
FIBER_KINDS = ("resonance", "lineage")
# Playback step: N by 1, or stored prime to stored prime (sphere_mode.STEP_KINDS).
STEPS = ("n", "p")


def build_sphere_argv(n, python_executable=None, portal_folder=None, rings=None, frames=None, tempo_ms=None,
                      spin=None, n_step=None, chunk=None, segments=None, max_curves=None, point_size=None,
                      node_size=None, hud_font_size=None, label_font_size=None, step=None,
                      pipe_stdin_commands=False, viz_mode="sphere", fibers=None, visible_fibers=None,
                      pair_cap=None, fiber_samples=None, hide_rings=False):
    """Argv launching renderer.py (as a plain script path) in `viz_mode` at N = `n`.
    Every None optional value is omitted, so renderer.py's own defaults apply; values are
    forwarded as given (renderer.py validates them)."""
    exe = python_executable or sys.executable
    argv = [exe, RENDERER_SCRIPT, "--source", "none", "--upto", str(n), "--viz-mode", viz_mode]
    if portal_folder:
        argv += ["--portal-folder", str(portal_folder)]
    for flag, value in (("--sphere-rings", rings), ("--sphere-frames", frames), ("--tempo-ms", tempo_ms),
                        ("--sphere-spin", spin), ("--n-step", n_step), ("--sphere-chunk", chunk),
                        ("--sphere-segments", segments), ("--sphere-max-curves", max_curves),
                        ("--sphere-point-size", point_size), ("--sphere-node-size", node_size),
                        ("--hud-font-size", hud_font_size), ("--sphere-label-font-size", label_font_size),
                        ("--sphere-step", step), ("--sphere-fibers", fibers),
                        ("--sphere-visible-fibers", visible_fibers), ("--sphere-pair-cap", pair_cap),
                        ("--sphere-fiber-samples", fiber_samples)):
        if value is not None:
            argv += [flag, str(value)]
    if hide_rings:
        argv += ["--sphere-hide-rings"]
    if pipe_stdin_commands:
        argv += ["--pipe-stdin-commands"]
    return argv


# Entries: (attribute, label key, saved-params key, first-run default, kind), in form
# order; kind "int" is parsed with _eval_quick_number, "float" with float().
_FIELDS = (
    ("rings_entry", "rings_label", "rings", "200", "int"),
    ("frames_entry", "frames_label", "frames", "8", "int"),
    ("tempo_ms_entry", "tempo_label", "tempo_ms", "60", "int"),
    ("spin_entry", "spin_label", "spin", "0.4", "float"),
    ("n_step_entry", "n_step_label", "n_step", "1", "int"),
)
# Fibers mode only (sent with --viz-mode sphere_fibers).
_FIBER_FIELDS = (
    ("visible_fibers_entry", "visible_fibers_label", "visible_fibers", "32", "int"),
)
_FIBER_PERFORMANCE_FIELDS = (
    ("pair_cap_entry", "pair_cap_label", "pair_cap", "2000000", "int"),
    ("fiber_samples_entry", "fiber_samples_label", "fiber_samples", "30", "int"),
)
_PERFORMANCE_FIELDS = (
    ("chunk_entry", "chunk_label", "chunk", "100000", "int"),
    ("segments_entry", "segments_label", "segments", "96", "int"),
    ("max_curves_entry", "max_curves_label", "max_curves", "1000", "int"),
)
_APPEARANCE_FIELDS = (
    ("point_size_entry", "point_size_label", "point_size", "9", "float"),
    ("node_size_entry", "node_size_label", "node_size", "22", "float"),
    ("hud_font_size_entry", "hud_font_size_label", "hud_font_size", "35", "int"),
    ("label_font_size_entry", "label_font_size_label", "label_font_size", "35", "int"),
)
_ALL_FIELDS = _FIELDS + _PERFORMANCE_FIELDS + _APPEARANCE_FIELDS
_ALL_FIBER_FIELDS = _FIBER_FIELDS + _FIBER_PERFORMANCE_FIELDS
# (lowest, highest) of every entry by its saved-params key, the ranges the renderer checks
# (sphere_mode, fibers_mode); None = no maximum.
_RANGES = {
    "rings": (1, SPHERE_MAX_RINGS),
    "frames": (1, _const.FRAMES_MAX),
    "tempo_ms": (TEMPO_MS_MIN, TEMPO_MS_MAX),
    "spin": (-_const.SPHERE_SPIN_MAX, _const.SPHERE_SPIN_MAX),
    "n_step": (1, None),
    "chunk": (1, _const.SPHERE_CHUNK_MAX),
    "segments": (MIN_SEGMENTS, _const.SPHERE_SEGMENTS_MAX),
    "max_curves": (0, _const.SPHERE_MAX_CURVES_MAX),
    "point_size": (_const.SIZE_MIN, _const.SIZE_MAX),
    "node_size": (_const.SIZE_MIN, _const.SIZE_MAX),
    "hud_font_size": (_const.FONT_SIZE_MIN, _const.FONT_SIZE_MAX),
    "label_font_size": (_const.FONT_SIZE_MIN, _const.FONT_SIZE_MAX),
    "visible_fibers": (0, _const.SPHERE_VISIBLE_FIBERS_MAX),
    "pair_cap": (0, _const.SPHERE_PAIR_CAP_MAX),
    "fiber_samples": (MIN_SAMPLES, _const.SPHERE_FIBER_SAMPLES_MAX),
}


def _parse(text, kind):
    if not text:
        return None
    if kind == "int":
        parsed = _eval_quick_number(text)
        return parsed if isinstance(parsed, int) else None
    return fraction_value(text)


class SphereTab(VizTabBase):
    LOCALE_PREFIX = "sphere"

    def __init__(self, parent, get_portal_folder, status_var, translator, totals_progress,
                 app_settings=None, offer_generate_storage=None):
        super().__init__(parent, get_portal_folder, status_var, translator, totals_progress,
                         app_settings)
        self._offer_generate_storage = offer_generate_storage
        self._build_ui()

    def _add_entries(self, parent, fields, saved):
        for attr, label_key, saved_key, default, kind in fields:
            row = ttk.Frame(parent)
            row.pack(fill="x", padx=8, pady=(0, 4))
            ttk.Label(row, text=self._tk(label_key)).pack(side="left")
            entry = ttk.Entry(row, width=12)
            low, high = _RANGES[saved_key]
            number_field.attach(entry, self.T, f"field_tip.sphere_{saved_key}", fraction=kind == "float",
                                minimum=low, maximum=high)
            entry.insert(0, saved.get(saved_key, default))
            entry.pack(side="left", padx=(6, 0))
            setattr(self, attr, entry)

    def _build_ui(self):
        saved = (self._app_settings.sphere_viz_params if self._app_settings else None) or {}
        scroll_body, self._register_scroll_exclude = self._build_scrollable_container(self)
        container = ttk.Frame(scroll_body)
        container.pack(fill="both", expand=True, padx=12, pady=12)

        button_row = ttk.Frame(container)
        button_row.pack(fill="x", pady=(0, 10))
        self.open_button = ttk.Button(button_row, text=self._tk("open_button"), command=self._on_open)
        self.open_button.pack(side="left")
        self.stop_button = ttk.Button(button_row, text=self._tk("stop_button"), command=self._on_reset,
                                      state="disabled")
        self.stop_button.pack(side="left", padx=(6, 0))

        mode_row = ttk.Frame(container)
        mode_row.pack(fill="x", pady=(0, 8))
        ttk.Label(mode_row, text=self._tk("mode_label")).pack(side="left")
        self._mode_choices = [(mode, self._tk(f"mode_{mode}")) for mode in MODES]
        saved_mode = saved.get("viz_mode", MODE_RINGS)
        self.mode_combo = ttk.Combobox(mode_row, state="readonly", width=28,
                                       values=[label for _mode, label in self._mode_choices])
        self.mode_combo.current(MODES.index(saved_mode if saved_mode in MODES else MODE_RINGS))
        self.mode_combo.pack(side="left", padx=(6, 0))

        WrapLabel(container, text=self._tk("intro")).pack(anchor="w", pady=(0, 10))

        common_frame = ttk.LabelFrame(container, text=self._tk("section_common"))
        common_frame.pack(fill="x", pady=(0, 8))
        n_row = ttk.Frame(common_frame)
        n_row.pack(fill="x", padx=8, pady=(6, 4))
        ttk.Label(n_row, text=self._tk("field_n")).pack(side="left")
        self.n_entry = ttk.Entry(n_row, width=28)
        number_field.attach(self.n_entry, self.T, "field_tip.sphere_n", minimum=1)
        self.n_entry.insert(0, saved.get("n", "1"))
        self.n_entry.pack(side="left", padx=(6, 0))
        step_row = ttk.Frame(common_frame)
        step_row.pack(fill="x", padx=8, pady=(0, 4))
        ttk.Label(step_row, text=self._tk("step_label")).pack(side="left")
        saved_step = saved.get("step", STEPS[0])
        self.step_combo = ttk.Combobox(step_row, state="readonly", width=36,
                                       values=[self._tk(f"step_{step}") for step in STEPS])
        self.step_combo.current(STEPS.index(saved_step if saved_step in STEPS else STEPS[0]))
        self.step_combo.pack(side="left", padx=(6, 0))
        self._add_entries(common_frame, _FIELDS, saved)

        fibers_frame = ttk.LabelFrame(container, text=self._tk("section_fibers"))
        fibers_frame.pack(fill="x", pady=(0, 8))
        WrapLabel(fibers_frame, text=self._tk("fibers_intro")).pack(
            anchor="w", padx=8, pady=(6, 0))
        fibers_row = ttk.Frame(fibers_frame)
        fibers_row.pack(fill="x", padx=8, pady=(6, 4))
        ttk.Label(fibers_row, text=self._tk("fibers_label")).pack(side="left")
        saved_fibers = saved.get("fibers", FIBER_KINDS[0])
        self.fibers_combo = ttk.Combobox(fibers_row, state="readonly", width=36,
                                         values=[self._tk(f"fibers_{kind}") for kind in FIBER_KINDS])
        self.fibers_combo.current(FIBER_KINDS.index(saved_fibers if saved_fibers in FIBER_KINDS else FIBER_KINDS[0]))
        self.fibers_combo.pack(side="left", padx=(6, 0))
        self._add_entries(fibers_frame, _FIBER_FIELDS, saved)
        self._add_entries(fibers_frame, _FIBER_PERFORMANCE_FIELDS, saved)

        performance_frame = ttk.LabelFrame(container, text=self._tk("section_performance"))
        performance_frame.pack(fill="x", pady=(0, 8))
        self._add_entries(performance_frame, _PERFORMANCE_FIELDS, saved)

        appearance_frame = ttk.LabelFrame(container, text=self._tk("section_appearance"))
        appearance_frame.pack(fill="x", pady=(0, 8))
        self._add_entries(appearance_frame, _APPEARANCE_FIELDS, saved)
        self.show_rings_var = tk.BooleanVar(value=bool(saved.get("show_rings", True)))
        self.show_rings_check = ttk.Checkbutton(appearance_frame, text=self._tk("show_rings_label"),
                                                variable=self.show_rings_var)
        self.show_rings_check.pack(anchor="w", padx=8, pady=(0, 6))

        WrapLabel(container, text=self._tk("controls_hint"), style="Hint.TLabel").pack(
            anchor="w", pady=(0, 8))
        self._build_video_section(container, "sphere")

        hud_frame = ttk.LabelFrame(container, text=self._tk("hud_panel_title"))
        hud_frame.pack(fill="x", pady=(0, 10))
        self.hud_var = tk.StringVar(value=self._tk("hud_panel_placeholder"))
        ttk.Label(hud_frame, textvariable=self.hud_var, justify="left", anchor="w",
                  font=("TkFixedFont",)).pack(fill="x", padx=8, pady=6)

        self.console = GenerationConsole(container, self.T, place="visualization.sphere",
                                          window_title=self._tk("console_title"))
        self._register_scroll_exclude(self.console.text.frame)

        self._launch_param_entries = [self.n_entry] + [getattr(self, attr)
                                                       for attr, *_ in _ALL_FIELDS + _ALL_FIBER_FIELDS]

    def current_mode(self):
        return self._mode_choices[max(0, self.mode_combo.current())][0]

    def current_step(self):
        return STEPS[max(0, self.step_combo.current())]

    def current_fibers(self):
        return FIBER_KINDS[max(0, self.fibers_combo.current())]

    # -- VizTabBase hooks -------------------------------------------------------

    def _set_launch_params_readonly(self, readonly):
        state = "disabled" if readonly else "normal"
        for widget in self._launch_param_entries:
            widget.configure(state=state)
        self.mode_combo.configure(state="disabled" if readonly else "readonly")
        self.step_combo.configure(state="disabled" if readonly else "readonly")
        self.fibers_combo.configure(state="disabled" if readonly else "readonly")
        self.show_rings_check.configure(state="disabled" if readonly else "normal")

    def _restore_last_n(self, n):
        self.n_entry.delete(0, "end")
        self.n_entry.insert(0, str(n))

    def _read_fields(self):
        """The number fields Start reads: N and every field, the fiber ones in the fibers
        mode only."""
        fields = _ALL_FIELDS + (_ALL_FIBER_FIELDS if self.current_mode() == MODE_FIBERS else ())
        return [self.n_entry] + [getattr(self, attr) for attr, *_ in fields]

    def _on_open(self, skip_storage_check=False, with_storage=True):
        if self._refuses(self._read_fields()):
            return
        if self._resume_if_paused():
            return
        launch = self._prepare_launch(skip_storage_check, with_storage, offer_storage=True)
        if launch is not None:
            argv, n, _viz_mode = launch
            self._launch_renderer(argv, n, LocalLoggedRunner)

    def _video_launch(self, _sound):
        """VizTabBase hook: Start's argv for the selected mode."""
        if self._refuses(self._read_fields()):
            return None
        return self._prepare_launch(False, True, offer_storage=False)

    def _prepare_launch(self, skip_storage_check, with_storage, offer_storage):
        """(argv, n, viz mode) for the fields, persisted; None after showing why not.
        Empty storage: Start (`offer_storage`) offers to generate a range first, an
        export runs without the storage (as Cancel in that offer)."""
        raw_n = self.n_entry.get().strip()
        n = _eval_quick_number(raw_n) if raw_n else None
        if n is None or n < 1:
            messagebox.showerror(self._tk("error_dialog_title"), self._tk("error_n_invalid"))
            return None
        portal = self._get_portal_folder()
        if not skip_storage_check and not offer_storage:
            with_storage = with_storage and find_highest_populated_floor(portal) is not None
        elif (not skip_storage_check and self._offer_generate_storage is not None
                and find_highest_populated_floor(portal) is None):
            self._offer_storage_fill("", raw_n, self._on_open,
                                     on_cancel=lambda: self._on_open(skip_storage_check=True, with_storage=False))
            return None

        raw = dict((self._app_settings.sphere_viz_params if self._app_settings else None) or {})
        mode = self.current_mode()
        raw.update({"n": raw_n, "viz_mode": mode, "step": self.current_step(), "fibers": self.current_fibers(),
                    "show_rings": bool(self.show_rings_var.get())})
        values = {}
        for attr, _label, saved_key, _default, kind in _ALL_FIELDS + _ALL_FIBER_FIELDS:
            text = getattr(self, attr).get().strip()
            raw[saved_key] = text
            values[saved_key] = _parse(text, kind)
        if mode == MODE_FIBERS:
            values["fibers"] = self.current_fibers()
        else:
            for _attr, _label, saved_key, _default, _kind in _ALL_FIBER_FIELDS:
                values.pop(saved_key)
        argv = build_sphere_argv(n, portal_folder=portal if with_storage else None, step=self.current_step(),
                                 pipe_stdin_commands=True, viz_mode=VIZ_MODES[mode],
                                 hide_rings=not self.show_rings_var.get(), **values)
        if self._app_settings is not None:
            self._app_settings.set_sphere_viz_params(raw)
        return argv, n, VIZ_MODES[mode]
