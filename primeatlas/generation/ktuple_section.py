"""
ktuple_section.py -- KtupleSection, Section C of the Generation tab: the
ktuple_sieve_v2_2.py form (pattern, strategy, Advanced fields), its console, and the
Run/Auto/Stop/finish handlers.

A GenerationTab mixin: it uses the widgets, Variables and runner state that GenerationTab
and its other mixins set up, so it is never instantiated on its own.
"""
import queue

import tkinter as tk
from tkinter import ttk, messagebox

from ..core.number_text import plain_number
from ..core import number_field, number_format
from .generation_console import GenerationConsole
from .engine_argv import build_ktuple_sieve_argv
from primeatlas.core import ui_state_dynamic
from .generation_settings import (
    _KTUPLE_STRATEGY_KEYS, generation_key, remember_generation_field, save_generation_settings)
from .window_planning import QUICK_FLOOR_MAX, recommended_digit_sweep_n_locations
from . import generation_const as _const
from .wsl_command import generation_log_paths, build_wsl_logged_command
from ..core.widgets import FlowRow
from ..constellations.pattern_picker import PatternPicker


# The form's number fields, in the order a run reads them.
_KTUPLE_NUMBER_KEYS = ("base_exponent", "n_locations", "window_m", "step", "fragment_width",
                       "fragment_start", "deep_prime_limit", "mr_rounds", "pass_counter")
# 0 here hangs the sieve (window, step) or confirms every candidate (MR rounds).
_KTUPLE_MIN_ONE_KEYS = ("window_m", "step", "mr_rounds")
# Fields whose maximum follows the floor's width (and the window, for the start).
_KTUPLE_FLOOR_TIED_KEYS = ("window_m", "step", "fragment_width", "fragment_start")


class KtupleSection:
    def _ktuple_value(self, key):
        """The whole number in a k-tuple field, None while it holds no usable one."""
        field = getattr(self, "_ktuple_fields", {}).get(key)
        if field is None or field.problem is not None:
            return None
        value = field.reading.value
        return value if isinstance(value, int) else None

    def _ktuple_floor_width(self):
        """How many numbers the typed floor holds (9 * 10^N), None without a usable floor."""
        floor = self._ktuple_value("base_exponent")
        return 9 * 10 ** floor if floor is not None else None

    def _ktuple_start_cap(self):
        """The last start that leaves room for one window in the floor."""
        width = self._ktuple_floor_width()
        if width is None:
            return None
        return max(0, width - (self._ktuple_value("window_m") or 1))

    def _refresh_ktuple_caps(self):
        """Reads the floor and the window first, then the fields whose maximum follows them."""
        for key in ("base_exponent",) + _KTUPLE_FLOOR_TIED_KEYS:
            field = self._ktuple_fields.get(key)
            if field is not None:
                field.refresh(at_once=True)

    def _build_ktuple_section(self, sections):
        """Section C: the k-tuple sieve form, its Run/Auto/Stop row and its console."""
        # --- Section C: ktuple_sieve_v2_2.py (targeted k-tuple candidate sieve) -----
        # Complementary to Section B: that one pattern-matches against windows
        # already fully sieved by prime_sieve; this one hunts a single, sparse
        # pattern (e.g. k=15) directly, via a residue wheel + trial division +
        # Miller-Rabin, across scattered window locations -- see ktuple_sieve_v2_2.py's
        # own module docstring for why that's a fundamentally different (and, for a
        # sparse-enough pattern, far cheaper) approach than fully sieving a wide
        # enough span for Section B to find the same thing.
        ktuple_outer = ttk.Labelframe(sections, text=self.T("gen.section_ktuple"))
        ktuple_outer.pack(fill="x", pady=(6, 0))

        ktuple_settings = self._generation_settings["ktuple"]

        self.ktuple_picker = PatternPicker(
            ktuple_outer, self.T, "gen.ktuple_field_k", "gen.ktuple_field_variant",
            on_change=self._on_ktuple_pattern_changed)
        self.ktuple_picker.row.pack(fill="x", padx=8, pady=(6, 0))
        self.ktuple_picker.info_label.pack(anchor="w", padx=8, pady=(0, 4))

        # Each label with its field (and its Auto button) wraps whole onto the next line in
        # a narrow window.
        ktuple_form = FlowRow(ktuple_outer)
        ktuple_form.frame.pack(fill="x", padx=8, pady=(0, 4))

        self._ktuple_vars = {}
        self._ktuple_fields = {}
        # The floor stops at the highest floor every other floor field allows; a window, step
        # or fragment past the floor's width finds no location in it.
        maxima = {"base_exponent": QUICK_FLOOR_MAX,
                  "n_locations": _const.KTUPLE_N_LOCATIONS_MAX,
                  "deep_prime_limit": _const.KTUPLE_DEEP_PRIME_LIMIT_MAX,
                  "mr_rounds": _const.KTUPLE_MR_ROUNDS_MAX,
                  "window_m": self._ktuple_floor_width, "step": self._ktuple_floor_width,
                  "fragment_width": self._ktuple_floor_width,
                  "fragment_start": self._ktuple_start_cap}

        def add_field_group(form, key, label, width=10):
            group = ttk.Frame(form.frame)
            ttk.Label(group, text=label).pack(side="left", padx=(0, 4), pady=2)
            var = tk.StringVar(value=str(ktuple_settings.get(key, "")))
            entry = ttk.Entry(group, textvariable=var, width=width)
            self._ktuple_fields[key] = number_field.attach(
                entry, self.T, f"field_tip.ktuple_{key}",
                minimum=1 if key in _KTUPLE_MIN_ONE_KEYS else 0, maximum=maxima.get(key))
            entry.pack(side="left", pady=2)
            form.add(group, padx_left=20)
            self._ktuple_vars[key] = var
            remember_generation_field("ktuple", key, var)
            return group

        add_field_group(ktuple_form, "base_exponent", self.T("gen.ktuple_field_base_exponent"))
        n_locations_group = add_field_group(
            ktuple_form, "n_locations", self.T("gen.ktuple_field_n_locations"))
        # Auto button: recommended_digit_sweep_n_locations()'s own suggestion --
        # see _on_ktuple_n_locations_auto_clicked()'s docstring for why this
        # exists (one static n_locations default leaves digit_sweep's per-branch
        # depth much thinner than intended). Occupies the free grid slot right
        # in n_locations's own group, same "Auto button right next to the field
        # it fills" placement as the loop pipeline's own workers Auto button above.
        ttk.Button(n_locations_group, text=self.T("quick.auto_button"), width=6,
                   command=self._on_ktuple_n_locations_auto_clicked).pack(
            side="left", padx=(4, 0), pady=2)
        add_field_group(ktuple_form, "window_m", self.T("gen.ktuple_field_window_m"), width=14)

        strategy_group = ttk.Frame(ktuple_form.frame)
        ttk.Label(strategy_group, text=self.T("gen.ktuple_field_strategy")).pack(
            side="left", padx=(0, 4), pady=2)
        self.ktuple_strategy_combo = ttk.Combobox(
            strategy_group, state="readonly", width=16,
            values=[self.T("gen.ktuple_strategy_even"), self.T("gen.ktuple_strategy_concentrated"),
                    self.T("gen.ktuple_strategy_manual_list"), self.T("gen.ktuple_strategy_manual_step"),
                    self.T("gen.ktuple_strategy_digit_sweep")])
        self.ktuple_strategy_combo.pack(side="left", pady=2)
        ktuple_form.add(strategy_group, padx_left=20)
        _saved_strategy = ktuple_settings.get("strategy", "concentrated")
        self.ktuple_strategy_combo.current(
            _KTUPLE_STRATEGY_KEYS.index(_saved_strategy)
            if _saved_strategy in _KTUPLE_STRATEGY_KEYS else 1)
        remember_generation_field("ktuple", "strategy", self.ktuple_strategy_combo,
                                  choices=_KTUPLE_STRATEGY_KEYS)

        # "step": optional override for even/concentrated (both auto-compute their
        # own step otherwise -- see ktuple_locations_v2_2.step_for_even()/
        # step_for_concentrated()), REQUIRED for manual_step. Visible in the
        # primary form (not tucked behind Advanced) since it's central to how
        # every non-manual_list strategy behaves -- see the checkpoint/step
        # design, which keeps every Run from re-scanning the same locations with
        # nothing persisted in between.
        add_field_group(ktuple_form, "step", self.T("gen.ktuple_field_step"), width=14)

        ktuple_advanced_row = ttk.Frame(ktuple_outer)
        ktuple_advanced_row.pack(fill="x", padx=8)
        self._ktuple_advanced_visible = False
        self.ktuple_advanced_toggle_btn = ttk.Button(
            ktuple_advanced_row, text=self.T("gen.advanced_show"),
            command=self._on_toggle_ktuple_advanced)
        self.ktuple_advanced_toggle_btn.pack(side="left")

        ktuple_advanced_content = ttk.Frame(ktuple_outer)
        self._ktuple_advanced_content = ktuple_advanced_content
        # NOT packed here -- starts collapsed, see _on_toggle_ktuple_advanced().

        ktuple_advanced_form = FlowRow(ktuple_advanced_content)
        ktuple_advanced_form.frame.pack(fill="x")

        add_field_group(ktuple_advanced_form, "fragment_width",
                        self.T("gen.ktuple_field_fragment_width"), width=18)
        add_field_group(ktuple_advanced_form, "fragment_start",
                        self.T("gen.ktuple_field_fragment_start"), width=18)
        add_field_group(ktuple_advanced_form, "deep_prime_limit",
                        self.T("gen.ktuple_field_deep_prime_limit"))
        add_field_group(ktuple_advanced_form, "mr_rounds", self.T("gen.ktuple_field_mr_rounds"))
        # pass_counter: strategy=digit_sweep only -- the starting pass number (only
        # used the first time, before any checkpoint exists -- default 0). Each pass
        # sweeps the whole floor
        # once more with every drilled position committing to a DIFFERENT digit
        # than the pass before (a different rate per position, so the explored path
        # looks scrambled/varied rather than a single repeated digit -- see
        # ktuple_locations_v2_2.py's digit_sweep_locations() PATH VARIETY note). Kept in
        # Advanced alongside the other rarely-touched fields since the default
        # is already the intended starting value.
        add_field_group(ktuple_advanced_form, "pass_counter",
                        self.T("gen.ktuple_field_pass_counter"))
        offsets_group = ttk.Frame(ktuple_advanced_form.frame)
        ttk.Label(offsets_group, text=self.T("gen.ktuple_field_manual_offsets")).pack(
            side="left", padx=(0, 4), pady=2)
        _manual_offsets_var = tk.StringVar(value=str(ktuple_settings.get("manual_offsets", "")))
        # not a number field: a list of offsets
        ttk.Entry(offsets_group, textvariable=_manual_offsets_var, width=50).pack(
            side="left", pady=2)
        ktuple_advanced_form.add(offsets_group, padx_left=20)
        self._ktuple_vars["manual_offsets"] = _manual_offsets_var
        remember_generation_field("ktuple", "manual_offsets", _manual_offsets_var)
        for key in ("base_exponent", "window_m"):
            # After idle: the entry takes a variable's new text after this trace runs.
            self._ktuple_vars[key].trace_add(
                "write", lambda *_: self.after_idle(self._refresh_ktuple_caps))
        self._refresh_ktuple_caps()

        ktuple_btn_row = ttk.Frame(ktuple_outer)
        ktuple_btn_row.pack(fill="x", padx=8, pady=(4, 4))
        self.ktuple_run_btn = ttk.Button(
            ktuple_btn_row, text=self.T("common.run"),
            command=lambda: self._launch_ktuple(auto=False))
        self.ktuple_run_btn.pack(side="left")
        # "Auto": same launch path as Run, only auto=True differs -- keeps looping
        # batch after batch (checkpointing after each, see ktuple_sieve_v2_2.
        # run_ktuple_job()'s own docstring) inside the SAME WSL process until a
        # confirmed hit, Stop, or the floor is exhausted, rather than requiring a
        # fresh Run click per batch.
        self.ktuple_auto_btn = ttk.Button(
            ktuple_btn_row, text=self.T("gen.ktuple_auto_button"),
            command=lambda: self._launch_ktuple(auto=True))
        self.ktuple_auto_btn.pack(side="left", padx=(6, 0))
        self.ktuple_stop_btn = ttk.Button(
            ktuple_btn_row, text=self.T("common.stop"), command=self._on_stop_ktuple,
            state="disabled")
        self.ktuple_stop_btn.pack(side="left", padx=(6, 0))
        self.ktuple_status_label = tk.StringVar(value=self.T("common.ready"))
        ttk.Label(ktuple_btn_row, textvariable=self.ktuple_status_label).pack(
            side="left", padx=(12, 0))

        # Reset-checkpoint: a plain checkbox rather than its own button/action --
        # checked, it adds --reset-checkpoint to whichever of Run/Auto is clicked
        # next (see _launch_ktuple), so resetting never needs its own separate WSL
        # round trip just to delete one small text file. Left checked afterward
        # (not auto-unchecked), so a SEQUENCE of runs can restart from scratch without
        # re-checking it before every click; unchecked at every app start (never
        # remembered), so a restart never wipes a checkpoint on its own.
        self._ktuple_reset_checkpoint_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            ktuple_outer, text=self.T("gen.ktuple_check_reset_checkpoint"),
            variable=self._ktuple_reset_checkpoint_var).pack(anchor="w", padx=8, pady=(0, 4))

        self.ktuple_console = GenerationConsole(
            ktuple_outer, self.T, place="generation.ktuple")
        self.ktuple_output = self.ktuple_console.text
        self._register_scroll_exclude(self.ktuple_console.text.frame)

        self._ktuple_runner = None
        self._ktuple_output_queue = queue.Queue()

        self.ktuple_picker.select(k=ktuple_settings.get("k"),
                                  variant_id=ktuple_settings.get("variant_id"))

    def _on_ktuple_pattern_changed(self, pattern):
        """Remembers the selected pattern, so the form reopens showing it."""
        ui_state_dynamic.STORE.set(generation_key("ktuple", "k"), str(pattern["k"]))
        ui_state_dynamic.STORE.set(generation_key("ktuple", "variant_id"), str(pattern["id"]))

    def _on_ktuple_n_locations_auto_clicked(self):
        """Auto button for the shared "n_locations" field -- primarily meant for
        strategy=digit_sweep (see recommended_digit_sweep_n_locations()'s own
        docstring for why it exists: the field is shared across all five
        strategies, so a single static default couldn't fit digit_sweep's
        per-branch-depth needs without either being far too small for it or far
        too large for the other four). Reads base_exponent/window_m straight from
        their own fields (both already on screen, no WSL round-trip needed: this is
        pure arithmetic), and
        fills n_locations with the recommendation. Like every other Auto button in
        this app, only ever SUGGESTS a value -- the field stays freely editable
        afterward."""
        if number_field.refuse_problem([self._ktuple_vars["base_exponent"],
                                        self._ktuple_vars["window_m"]],
                                       self.T, self.T("gen.dialog_title")):
            return
        base_exponent_str = plain_number(self._ktuple_vars["base_exponent"].get())
        window_m_str = plain_number(self._ktuple_vars["window_m"].get())
        if not base_exponent_str.isdigit() or not window_m_str.isdigit():
            messagebox.showerror(self.T("gen.dialog_title"), self.T("gen.error_base_exponent_int"))
            return
        base_exponent = int(base_exponent_str)
        window_m = int(window_m_str)
        recommended = recommended_digit_sweep_n_locations(base_exponent, window_m)
        self._ktuple_vars["n_locations"].set(str(recommended))
        numbers_total = recommended * window_m
        messagebox.showinfo(self.T("quick.dialog_title"), self.T(
            "gen.ktuple_auto_n_locations_result",
            recommended=number_format.whole(recommended),
            numbers_total=number_format.whole(numbers_total)))

    def _on_toggle_ktuple_advanced(self):
        """Same show/hide-together idiom as _on_toggle_loop_advanced() -- see that
        method's own docstring."""
        if self._ktuple_advanced_visible:
            self._ktuple_advanced_content.pack_forget()
            self._ktuple_advanced_visible = False
            self.ktuple_advanced_toggle_btn.configure(text=self.T("gen.advanced_show"))
        else:
            self._ktuple_advanced_content.pack(
                fill="x", padx=8, pady=(0, 4), before=self.ktuple_console.toggle_row)
            self._ktuple_advanced_visible = True
            self.ktuple_advanced_toggle_btn.configure(text=self.T("gen.advanced_hide"))

    def _show_ktuple_terminal(self):
        self.ktuple_console.show()

    def _launch_ktuple(self, auto):
        """Shared by both the Run button (auto=False -- one batch, checkpointed,
        per click) and the Auto button (auto=True -- ktuple_sieve_v2_2.py itself
        keeps looping batch after batch inside this one WSL process until a
        confirmed hit, Stop, or the floor is exhausted -- see
        ktuple_sieve_v2_2.run_ktuple_job()'s own docstring). Everything below the
        auto-specific argv flag is identical between the two."""
        if self._ktuple_runner is not None and self._ktuple_runner.is_running():
            return
        # See _other_engine_is_running()'s own docstring -- backstop for a
        # non-button call path, same reasoning as _on_run_constellation()'s own.
        if self._other_engine_is_running("ktuple"):
            return
        if number_field.refuse_problem([self._ktuple_vars[key] for key in _KTUPLE_NUMBER_KEYS],
                                       self.T, self.T("gen.dialog_title")):
            return
        base_exponent = plain_number(self._ktuple_vars["base_exponent"].get())
        if not base_exponent.isdigit():
            messagebox.showerror(self.T("gen.dialog_title"), self.T("gen.error_base_exponent_int"))
            return

        pattern = self.ktuple_picker.pattern()
        if pattern is None:
            messagebox.showerror(self.T("gen.dialog_title"), self.T("gen.ktuple_error_no_pattern"))
            return

        def number(key):
            return plain_number(self._ktuple_vars[key].get())

        n_locations = number("n_locations")
        window_m = number("window_m")
        step = number("step")
        fragment_width = number("fragment_width")
        fragment_start = number("fragment_start") or "0"
        deep_prime_limit = number("deep_prime_limit") or "2000"
        mr_rounds = number("mr_rounds") or "40"
        manual_offsets_str = self._ktuple_vars["manual_offsets"].get().strip()
        pass_counter = number("pass_counter") or "0"

        numeric_ok = (
            n_locations.isdigit() and window_m.isdigit() and fragment_start.isdigit()
            and deep_prime_limit.isdigit() and mr_rounds.isdigit() and pass_counter.isdigit()
            and (not fragment_width or fragment_width.isdigit())
            and (not step or step.isdigit())
            and all(int(value) >= 1 for value in (window_m, mr_rounds, step or "1")))
        if not numeric_ok:
            messagebox.showerror(self.T("gen.dialog_title"), self.T("gen.ktuple_error_numeric_fields"))
            return

        strategy_idx = self.ktuple_strategy_combo.current()
        strategy = (_KTUPLE_STRATEGY_KEYS[strategy_idx]
                    if 0 <= strategy_idx < len(_KTUPLE_STRATEGY_KEYS) else "concentrated")

        manual_offsets = None
        if strategy == "manual_list":
            try:
                manual_offsets = [int(tok) for tok in manual_offsets_str.replace(",", " ").split()]
            except ValueError:
                manual_offsets = []
            if not manual_offsets:
                messagebox.showerror(self.T("gen.dialog_title"), self.T("gen.ktuple_error_manual_offsets"))
                return
        elif strategy == "manual_step" and not step:
            messagebox.showerror(self.T("gen.dialog_title"), self.T("gen.ktuple_error_manual_step_needs_step"))
            return

        reset_checkpoint = self._ktuple_reset_checkpoint_var.get()

        self._generation_settings["ktuple"] = {
            "base_exponent": base_exponent, "k": str(pattern["k"]),
            "variant_id": str(pattern["id"]), "n_locations": n_locations,
            "window_m": window_m, "strategy": strategy, "step": step,
            "fragment_width": fragment_width, "fragment_start": fragment_start,
            "manual_offsets": manual_offsets_str, "deep_prime_limit": deep_prime_limit,
            "mr_rounds": mr_rounds, "reset_checkpoint": reset_checkpoint,
            "pass_counter": pass_counter,
        }
        save_generation_settings(ui_state_dynamic.STORE, self._generation_settings)

        argv = build_ktuple_sieve_argv(
            base_exponent, pattern["k"], pattern["id"],
            n_locations=int(n_locations), window_m=int(window_m), strategy=strategy,
            step=int(step) if step else None,
            fragment_width=int(fragment_width) if fragment_width else None,
            fragment_start=int(fragment_start) if strategy != "manual_list" else None,
            manual_offsets=manual_offsets, deep_prime_limit=int(deep_prime_limit),
            mr_rounds=int(mr_rounds), auto=auto, reset_checkpoint=reset_checkpoint,
            pass_counter=int(pass_counter) if strategy == "digit_sweep" else None)
        log_path, exit_path, _run_id = generation_log_paths(self._get_portal_folder(), "ktuple")
        cmd = build_wsl_logged_command(argv, log_path, exit_path, self._get_portal_folder())

        self.ktuple_console.append(self._new_run_separator())
        self._ktuple_output_queue = queue.Queue()
        self._ktuple_runner = self._new_wsl_runner(
            cmd, log_path, exit_path, self._ktuple_output_queue,
            kill_pattern="ktuple_sieve_v2_2.py")
        self._ktuple_runner.start()
        self.ktuple_run_btn.configure(state="disabled")
        self.ktuple_auto_btn.configure(state="disabled")
        self.ktuple_stop_btn.configure(state="normal")
        self._lock_other_run_buttons("ktuple")
        self.ktuple_status_label.set(self.T("common.running"))
        self._show_ktuple_terminal()

    def _on_stop_ktuple(self):
        if self._ktuple_runner is not None:
            self._ktuple_runner.stop()
            self.ktuple_status_label.set(self.T("common.stopping"))

    def _on_ktuple_finished(self, _returncode=None):
        """Mirrors _on_constellation_finished() -- confirmed hits land in the same
        per-(k,variant) hit files Section B writes to, so the Constellations tab
        needs the same post-run refresh. _drain_output_queue() only knows about
        the plain run_btn/stop_btn pair shared with every other section, not this
        section's own extra Auto button or the other two engines' own Run
        buttons, so _unlock_other_run_buttons() below resets all of those instead
        (auto=True's own internal batch-after-batch looping happens inside this
        ONE WSL process -- see _launch_ktuple()'s own docstring -- so this exit
        always means the whole ktuple session is genuinely over, same reasoning
        as _on_loop_finished's own unconditional unlock)."""
        self.reload_constellations_tree()
        self._unlock_other_run_buttons()

    def _poll_ktuple_output(self):
        self._drain_output_queue(self._ktuple_output_queue, self.ktuple_console,
                                  self.ktuple_run_btn, self.ktuple_stop_btn,
                                  self.ktuple_status_label,
                                  on_exit=self._on_ktuple_finished)
        self.after(150, self._poll_ktuple_output)
