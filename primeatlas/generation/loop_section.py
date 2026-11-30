"""
loop_section.py -- LoopSection, Section A of the Generation tab: the
orchestrator_loop_v2.py pipeline form (collapsed behind Advanced, with the sieve engine
fields), its console, and the Run/finish/poll handlers that update the floor totals and
the other tabs once a run ends.

A GenerationTab mixin: it uses the widgets, Variables and runner state that GenerationTab
and its other mixins set up, so it is never instantiated on its own.
"""
import queue

import tkinter as tk
from tkinter import ttk, messagebox

from ..core.progress_bar_owner import release_progress_bar
from ..core import number_field
from ..core.threads_field import ThreadsField
from ..core.number_text import plain_number
from ..core.wrapped_check import wrapped_checkbutton
from ..core.storage import bump_floor_total, load_totals_cache, save_totals_cache
from ..benchmark.benchmark import read_benchmark_log
from .generation_console import GenerationConsole
from . import engine_options, time_model, wsl_resources
from . import generation_const as _const
from .engine_fields import EngineFields
from .engine_argv import build_loop_argv
from primeatlas.core import ui_state_dynamic
from .generation_settings import remember_generation_field, save_generation_settings
from .window_planning import (QUICK_FLOOR_MAX, compute_totals_bumps_from_new_rows,
                              find_continuation_target_idx)
from .wsl_command import generation_log_paths, build_wsl_logged_command


class LoopSection:
    def _loop_windows_cap(self):
        """The selected engine's per-run window cap (none before the engine fields exist)."""
        fields = getattr(self, "_engine_fields", None)
        return engine_options.max_windows_per_run(fields.engine()) if fields else None

    def _refresh_loop_caps(self):
        for key in ("window_count_per_run", "n_instances"):
            self._loop_fields[key].refresh(at_once=True)

    def _loop_instances_cap(self):
        """The windows per iteration, none while that field holds no usable value."""
        field = getattr(self, "_loop_fields", {}).get("window_count_per_run")
        if field is None or field.problem is not None:
            return None
        value = field.reading.value
        return value if isinstance(value, int) else None

    def _build_loop_section(self, sections):
        """Section A: the pipeline form, its Run/Stop row and its console."""
        # --- Section A: orchestrator_loop_v2.py (generation pipeline) ------------
        loop_outer = ttk.Labelframe(
            sections, text=self.T("gen.section_loop"))
        loop_outer.pack(fill="x")

        # These are advanced settings, so base_exponent/run_count/
        # n_instances/window_count_per_run/workers/batches_per_worker/window_m (plus
        # the two checkboxes) collapse behind a toggle button, collapsed by default.
        #
        # loop_btn_row (Run/Stop/status) is hidden along with them: the raw
        # Run button only makes sense once you can actually SEE what it'll run
        # with, so loop_btn_row now lives INSIDE the same collapsible block as the
        # fields, not next to it -- one toggle hides/shows both together. The normal
        # way to run is now the Quick-gen "Generate" button above
        # (_on_quick_generate_or_stop_clicked), which doubles as Stop while a run is
        # in flight (see _on_run_loop/_on_loop_finished).
        loop_advanced_row = ttk.Frame(loop_outer)
        loop_advanced_row.pack(fill="x", padx=8, pady=(6, 0))
        self._loop_advanced_visible = False
        self.loop_advanced_toggle_btn = ttk.Button(
            loop_advanced_row, text=self.T("gen.advanced_show"),
            command=self._on_toggle_loop_advanced)
        self.loop_advanced_toggle_btn.pack(side="left")

        loop_advanced_content = ttk.Frame(loop_outer)
        self._loop_advanced_content = loop_advanced_content
        # NOT packed here -- starts collapsed, see _on_toggle_loop_advanced(). Packed
        # (when shown) with before=self.loop_console.toggle_row so it always lands
        # right below the toggle button, above the console's own toggle row.

        # The form is four framed groups stacked top to bottom, each with its own grid of at
        # most two label/field pairs per row, so a long label in one group never widens the
        # columns of another and the form fits a Full HD screen at 150 % scaling.
        loop_form = ttk.Frame(loop_advanced_content)
        loop_form.pack(fill="x")
        self._loop_groups = {}
        for name in ("range", "parallel", "pi_count", "engine"):
            group = ttk.Labelframe(loop_form, text=self.T(f"gen.group_{name}"),
                                  padding=(6, 2))
            group.pack(fill="x", pady=(0, 4))
            self._loop_groups[name] = group

        self._loop_vars = {}
        self._loop_fields = {}
        loop_settings = self._generation_settings["loop"]
        # The lowest values _collect_loop_settings_from_form accepts and the highest each
        # field allows: the floor stops at the highest floor every other floor field allows,
        # the windows per iteration at the engine's per-run cap, the instances at the windows
        # per iteration (an instance without a window does nothing).
        maxima = {"base_exponent": QUICK_FLOOR_MAX, "window_m": _const.LOOP_WINDOW_M_MAX,
                  "batches_per_worker": _const.LOOP_BATCHES_PER_WORKER_MAX,
                  "window_count_per_run": self._loop_windows_cap,
                  "n_instances": self._loop_instances_cap}

        def add_loop_field(group, row, col, key, label, width=10):
            """Label and entry in field slot `col` (0 or 1) of `row`; returns the entry's
            cell, where a button may follow the entry."""
            form = self._loop_groups[group]
            ttk.Label(form, text=label).grid(
                row=row, column=col * 2, sticky="w", padx=(0, 4), pady=2)
            cell = ttk.Frame(form)
            cell.grid(row=row, column=col * 2 + 1, sticky="w", padx=(0, 20), pady=2)
            var = tk.StringVar(value=str(loop_settings.get(key, "")))
            if key == "workers":
                entry = ThreadsField(cell, self.T, var, words=(wsl_resources.WORKERS_MAX,),
                                     over=wsl_resources.WORKERS_MAX, width=width,
                                     purpose=f"field_tip.loop_{key}")
            else:
                entry = ttk.Entry(cell, textvariable=var, width=width)
                self._loop_fields[key] = number_field.attach(
                    entry, self.T, f"field_tip.loop_{key}",
                    minimum=0 if key == "base_exponent" else 1, maximum=maxima.get(key))
            entry.pack(side="left")
            self._loop_vars[key] = var
            remember_generation_field("loop", key, var)
            return cell

        # window_m is threaded down to the scanner (build_loop_argv()); changing it is safe
        # only for a floor with no existing data.
        add_loop_field("range", 0, 0, "base_exponent", self.T("gen.field_base_exponent"))
        add_loop_field("range", 0, 1, "window_m", self.T("gen.field_window_m"), width=14)
        add_loop_field("range", 1, 0, "window_count_per_run", self.T("gen.field_window_count"))
        add_loop_field("range", 1, 1, "run_count", self.T("gen.field_run_count"))
        add_loop_field("parallel", 0, 0, "n_instances", self.T("gen.field_n_instances"))
        add_loop_field("parallel", 0, 1, "workers", self.T("gen.field_workers"))
        add_loop_field("parallel", 1, 0, "batches_per_worker", self.T("gen.field_batches"))

        # These two checkboxes are mutually exclusive ALTERNATIVES for computing
        # pi(L_final), not an independent base+modifier pair (picking
        # one must uncheck the other; both off means "don't compute pi(L_final) at all").
        # Effective compute_sieving_primes_count sent to the scripts is the OR of the two
        # (see _collect_loop_settings_from_form()/_on_run_orchestrator_direct()) --
        # "count sieving primes" means "full recount, no seed", "use Wikipedia seed" means
        # "count, but seeded" -- see count_sieving_primes_cached()'s own docstring
        # (prime_sieve_v4_1.py) and build_wsl_logged_command()'s docstring (wsl_command.py)
        # for the full mechanism.
        use_pi_seed_initial = bool(loop_settings.get("use_known_pi_seed", False))
        self._loop_count_sieving_var = tk.BooleanVar(
            value=bool(loop_settings.get("compute_sieving_primes_count", False))
            and not use_pi_seed_initial)
        pi_group = self._loop_groups["pi_count"]
        wrapped_checkbutton(
            pi_group, "PiCountScratch", text=self.T("gen.check_count_sieving"),
            variable=self._loop_count_sieving_var).pack(anchor="w")
        self._loop_use_pi_seed_var = tk.BooleanVar(value=use_pi_seed_initial)
        wrapped_checkbutton(
            pi_group, "PiCountSeed", text=self.T("gen.check_use_pi_seed"),
            variable=self._loop_use_pi_seed_var).pack(anchor="w")

        def _on_count_sieving_toggle(*_args):
            if self._loop_count_sieving_var.get() and self._loop_use_pi_seed_var.get():
                self._loop_use_pi_seed_var.set(False)

        def _on_use_pi_seed_toggle(*_args):
            if self._loop_use_pi_seed_var.get() and self._loop_count_sieving_var.get():
                self._loop_count_sieving_var.set(False)

        # trace_add fires on every write, but each handler only ever acts when BOTH vars
        # are True at once (impossible to sustain past this callback), so there's no
        # infinite ping-pong -- setting the other var to False triggers its own trace,
        # which sees its own condition (get() and other.get()) already false and no-ops.
        self._loop_count_sieving_var.trace_add("write", _on_count_sieving_toggle)
        self._loop_use_pi_seed_var.trace_add("write", _on_use_pi_seed_toggle)
        remember_generation_field("loop", "write_files", self._loop_write_files_var)
        remember_generation_field(
            "loop", "compute_sieving_primes_count", self._loop_count_sieving_var)
        remember_generation_field("loop", "use_known_pi_seed", self._loop_use_pi_seed_var)

        # Sieve engine and its knobs; the Quick-gen Width cap follows the engine.
        self._engine_fields = EngineFields(self._loop_groups["engine"], self.T, loop_settings,
                                           row=0)
        self._engine_fields.on_engine_change(self._sync_quick_width_caps)
        self._sync_quick_width_caps()
        # The windows field is read first: the instances' cap comes from its value.
        self._engine_fields.on_engine_change(self._refresh_loop_caps)
        # After idle: the entry takes a variable's new text after this trace runs.
        self._loop_vars["window_count_per_run"].trace_add(
            "write", lambda *_: self.after_idle(self._refresh_loop_caps))
        self._refresh_loop_caps()
        # Auto profile fields show the set of the run width edited last: Windows / iteration,
        # or the Quick-gen Floor / Exploration Width it is copied from at launch.
        for width_var in (self._loop_vars["window_count_per_run"],
                          self.quick_floor_width_var, self.quick_explore_width_var):
            width_var.trace_add(
                "write", lambda *_, var=width_var: self._engine_fields.set_windows(var.get()))
        self._engine_fields.set_windows(self._loop_vars["window_count_per_run"].get())
        # Below every engine's knob rows (EngineFields grids up to six of them from row 1).
        self._build_advisor_offset_field(self._loop_groups["engine"], row=20)

        loop_btn_row = ttk.Frame(loop_advanced_content)
        loop_btn_row.pack(fill="x", pady=(6, 0))
        self.loop_run_btn = ttk.Button(loop_btn_row, text=self.T("common.run"), command=self._on_run_loop)
        self.loop_run_btn.pack(side="left")
        self.loop_stop_btn = ttk.Button(
            loop_btn_row, text=self.T("common.stop"), command=self._on_stop_loop, state="disabled")
        self.loop_stop_btn.pack(side="left", padx=(6, 0))
        self.loop_status_label = tk.StringVar(value=self.T("common.ready"))
        ttk.Label(loop_btn_row, textvariable=self.loop_status_label).pack(
            side="left", padx=(12, 0))

        # Each terminal pane (loop and constellation) has its own collapse toggle,
        # collapsed whenever its script isn't running: own toggle, collapsed on every
        # app start (no persisted state), auto-expanded by _show_loop_terminal() the
        # moment a run actually starts (_on_run_loop), and deliberately left alone
        # (never auto-collapsed) once it finishes -- see _on_loop_finished. Toggle/
        # clear/open-in-new-window live together in GenerationConsole (primeatlas/
        # generation_console.py), reused identically by this section and the
        # constellation-finder section below. The detached window additionally gets
        # its own copy of the Quick-gen panel (see _build_detached_quick_panel), bound
        # to the SAME shared StringVars as the embedded one, so both always show the
        # same values and a run started from either place behaves identically.
        self.loop_console = GenerationConsole(
            loop_outer, self.T, place="generation.loop",
            extra_controls_builder=self._build_detached_quick_panel)
        self.loop_output = self.loop_console.text
        # See _build_scrollable_container's own docstring: scrolling this console's
        # own ScrolledText must not ALSO scroll the whole generation_body underneath it.
        self._register_scroll_exclude(self.loop_console.text.frame)

        self._loop_runner = None
        self._init_run_guard(self._new_wsl_runner)
        self._loop_output_queue = queue.Queue()
        self._benchmark_rows_before_run = None  # row count of benchmark_log.csv as of
        # the moment the currently-running (or just-launched) self._loop_runner started
        # -- set by _on_run_loop()/_on_run_primesieve()/_on_run_orchestrator_direct()
        # right before starting the subprocess, consumed by _on_loop_finished()'s
        # _bump_totals_from_finished_run() to know which rows in the CSV are new since
        # then. See storage.py's module docstring: benchmark_log.csv already logs each
        # run's total_primes/windows_written/bytes_written/write_files, so the persisted
        # totals cache is updated from those rows instead of a full per-floor rescan.

    def _on_toggle_loop_advanced(self):
        """Shows/hides loop_advanced_content -- the fields AND the raw Run/
        Stop/status row together (see _build_loop_section()'s comment on
        Section A) -- packed with before=self.loop_console.toggle_row so it always
        lands back in the same slot (between the toggle button and the console's own
        toggle row) regardless of how many times it's been forgotten/re-shown."""
        if self._loop_advanced_visible:
            self._loop_advanced_content.pack_forget()
            self._loop_advanced_visible = False
            self.loop_advanced_toggle_btn.configure(text=self.T("gen.advanced_show"))
        else:
            self._loop_advanced_content.pack(
                fill="x", padx=8, pady=(0, 4), before=self.loop_console.toggle_row)
            self._loop_advanced_visible = True
            self.loop_advanced_toggle_btn.configure(text=self.T("gen.advanced_hide"))

    def _show_loop_terminal(self):
        """Force-expands the pipeline console if it's currently collapsed -- called
        from _on_run_loop() the moment a run actually starts. No-op if already visible
        (e.g. the user had opened it manually)."""
        self.loop_console.show()

    def _collect_loop_settings_from_form(self):
        """Reads + validates every orchestrator_loop_v2 form field. Returns a dict of
        parsed values on success, or None (after a messagebox explaining which field
        is wrong) if anything fails validation -- mirrors the existing "Search"
        fields' isdigit()-based validation pattern elsewhere in this file."""
        # base_exponent (the floor) is the ONE field here allowed to be 0 -- floor 0
        # is [10^0, 10^1) = [1, 10), a legitimate floor (holds 2, 3, 5, 7 among
        # others), not a placeholder/unset value. Every other field genuinely needs
        # to be strictly positive (0 windows/workers/batches/runs/instances doesn't
        # mean anything).
        zero_allowed_fields = {"base_exponent"}
        int_fields = ("base_exponent", "run_count", "n_instances", "window_count_per_run",
                      "batches_per_worker", "window_m")
        parsed = {}
        workers_text = self._loop_vars["workers"].get().strip()
        cpu_count = (wsl_resources.read_wsl_cpus()
                     if wsl_resources.wants_cpu_count(workers_text) else None)
        parsed["workers"] = wsl_resources.resolve_workers(workers_text, cpu_count)
        if parsed["workers"] is None:
            messagebox.showerror(self.T("gen.dialog_title"), self.T(
                "gen.error_cpu_probe_failed" if wsl_resources.wants_cpu_count(workers_text)
                else "gen.error_field_int", field="workers"))
            return None
        parsed["workers_text"] = workers_text
        for key in int_fields:
            raw = plain_number(self._loop_vars[key].get())
            minimum = 0 if key in zero_allowed_fields else 1
            if not raw.isdigit() or int(raw) < minimum:
                messagebox.showerror(
                    self.T("gen.dialog_title"), self.T("gen.error_field_int", field=key))
                return None
            parsed[key] = int(raw)
        parsed["write_files"] = self._loop_write_files_var.get()
        parsed["use_known_pi_seed"] = self._loop_use_pi_seed_var.get()
        # Effective flag sent to the scripts: either checkbox being on means "compute
        # pi(L_final)" -- see the mutual-exclusion comment above the two Checkbuttons in
        # _build_loop_section for why these are alternatives, not independent toggles.
        parsed["compute_sieving_primes_count"] = (
            self._loop_count_sieving_var.get() or parsed["use_known_pi_seed"])
        choice, bad_key = self._engine_fields.choice(parsed["window_count_per_run"])
        if choice is None:
            messagebox.showerror(
                self.T("gen.dialog_title"), self.T("gen.error_field_int", field=bad_key))
            return None
        parsed["engine_choice"] = choice
        return parsed

    def _on_run_loop(self):
        if (self._loop_runner is not None and self._loop_runner.is_running()
                or self._other_engine_is_running("loop")):
            messagebox.showerror(self.T("quick.dialog_title"), self.T("quick.error_already_running"))
            return
        if number_field.refuse_problem(list(self._loop_vars.values())
                                       + self._engine_fields.number_vars(),
                                       self.T, self.T("quick.dialog_title")):
            return
        # The old batched engine (orchestrator_v3.py via orchestrator_loop_v2.py)
        # DOES print granular "[+] Progress: ..." lines -- re-enable and reset the
        # shared bar in case a previous run left it off (primesieve/cudasieve mode,
        # see _set_gen_progress_bar()'s own docstring) or left it full (a previous
        # run's own 100%-done state).
        self._reset_gen_progress_bar_for_new_run()
        self._pi_count_notice_for_loop_form()
        parsed = self._collect_loop_settings_from_form()
        if parsed is None:
            return
        if not self.confirm_ram_budget(parsed["engine_choice"], parsed["window_count_per_run"],
                                       parsed["window_m"], parsed["n_instances"]):
            return

        try:
            self._generation_settings["loop"] = {
                "base_exponent": str(parsed["base_exponent"]),
                "run_count": str(parsed["run_count"]),
                "n_instances": str(parsed["n_instances"]),
                "write_files": parsed["write_files"],
                "compute_sieving_primes_count": parsed["compute_sieving_primes_count"],
                "use_known_pi_seed": parsed["use_known_pi_seed"],
                "window_count_per_run": str(parsed["window_count_per_run"]),
                "workers": parsed["workers_text"],
                "batches_per_worker": str(parsed["batches_per_worker"]),
                "window_m": str(parsed["window_m"]),
                **self._engine_fields.settings(),
            }
            save_generation_settings(ui_state_dynamic.STORE, self._generation_settings)

            argv = build_loop_argv(
                parsed["base_exponent"], parsed["run_count"], parsed["n_instances"],
                parsed["write_files"], parsed["compute_sieving_primes_count"],
                parsed["window_count_per_run"], parsed["workers"], parsed["batches_per_worker"],
                parsed["window_m"])
            log_path, exit_path, _run_id = generation_log_paths(self._get_portal_folder(), "loop")
            cmd = build_wsl_logged_command(
                argv, log_path, exit_path, self._get_portal_folder(),
                use_known_pi_seed=parsed["use_known_pi_seed"],
                extra_env=engine_options.launch_env(parsed["engine_choice"],
                                                    verify=self._pt1_verify_choice()))

            self.loop_console.append(self._new_run_separator())
            self._loop_output_queue = queue.Queue()
            self._start_loop_runner(cmd, log_path, exit_path, "orchestrator_loop_v2.py",
                                    parsed["base_exponent"],
                                    engine=parsed["engine_choice"].engine, window_m=parsed["window_m"])
        except Exception as e:  # noqa: BLE001 -- without this, a launch failure is
            # swallowed by Tk's default callback exception handling (printed to a
            # console the user usually can't see; the GUI looks unchanged). Surface it.
            self._loop_runner = None
            messagebox.showerror(self.T("gen.dialog_title"), self.T(
                "gen.error_launch_failed", error=str(e)))
            return
        self._start_run_eta(self._loop_run_time_iterations(parsed))
        self.loop_run_btn.configure(state="disabled")
        self.loop_stop_btn.configure(state="normal")
        self._lock_other_run_buttons("loop")
        self.loop_status_label.set(self.T("common.running"))
        # Generate doubles as Stop while this runs (see
        # _on_quick_generate_or_stop_clicked), and the terminal auto-expands the
        # moment a run actually starts -- reset back to normal in
        # _on_loop_finished() once it exits. Looped over every currently-open
        # Quick-gen panel instance (embedded + detached copy, if any).
        for panel in self._quick_panels:
            panel["generate_btn"].configure(text=self.T("common.stop"))
        self._show_loop_terminal()

    def _loop_run_time_iterations(self, parsed):
        """The loop's modelled iterations for its ETA: one run of window_count_per_run
        windows of window_m numbers per iteration (its instances run in parallel), the
        first where the orchestrator continues the floor, each next one instances x windows
        further."""
        floor, window_m = parsed["base_exponent"], parsed["window_m"]
        engine = parsed["engine_choice"].engine
        windows = parsed["window_count_per_run"]
        idx = find_continuation_target_idx(self._get_portal_folder(), floor, window_m,
                                           engine=engine)
        step = parsed["n_instances"] * windows * window_m
        starts = [10 ** floor + idx * window_m + k * step for k in range(parsed["run_count"])]
        model_windows = max(1, windows * window_m // time_model.WINDOW_WIDTH)
        return self.run_time_iterations(engine, floor, model_windows, parsed["write_files"],
                                        starts)

    def _bump_totals_from_finished_run(self):
        """Reads benchmark_log.csv fresh and folds every NEW row written since
        self._benchmark_rows_before_run's snapshot (see that attribute's own comment in
        __init__) directly into the persisted totals cache via storage.bump_floor_total(),
        instead of relying on the next full per-floor rescan to notice the new windows --
        see storage.py's own module docstring for the feature this is one of three write-
        path hooks for (generation here; storage_integrate.py's merge and
        delete_manager.py's floor delete are the other two). The actual row-filtering/
        parsing decision is generation.compute_totals_bumps_from_new_rows() -- see that
        function's own docstring for why it's split out.

        Called BEFORE reload_primes_tree() in _on_loop_finished() -- reload's own
        PrimesTreeCoordinator._scan() reads the totals cache fresh from disk every time
        (see that module's own docstring), so by the time the tree repopulates it already
        reflects whatever this method just bumped, with no extra rescan needed for that to
        be true."""
        portal_folder = self._get_portal_folder()
        before = self._benchmark_rows_before_run
        self._benchmark_rows_before_run = None
        if before is None:
            return
        _fieldnames, rows = read_benchmark_log(portal_folder)
        bumps = compute_totals_bumps_from_new_rows(rows, before)
        if not bumps:
            return
        cache = load_totals_cache(portal_folder)
        for base_exponent, delta_count, delta_files, delta_bytes in bumps:
            bump_floor_total(cache, base_exponent, delta_count, delta_files, delta_bytes)
        save_totals_cache(portal_folder, cache)

    def _on_loop_finished(self, _returncode=None):
        """_drain_output_queue's on_exit callback for the loop queue -- resets every
        open Quick-gen panel's 'Generate' button back from its temporary 'Stop'
        label now that nothing is running. Deliberately does NOT touch the console's
        collapse state -- it stays expanded so the final log is still visible after
        the run finishes.

        Also re-runs reload_primes_tree() -- the SAME rebuild the manual Refresh
        button on the Prime numbers tab triggers -- so newly written/regenerated
        windows show up there without the person having to notice the run finished
        and click Refresh (low-floor completions/regenerations included -- see
        LOW_FLOOR_CUTOFF), the same way _set_portal_folder does after a storage-path
        change."""
        for panel in self._quick_panels:
            panel["generate_btn"].configure(text=self.T("quick.generate_button"))
        self._end_run_eta()
        self._settle_finished_loop_run()
        # Loop/hybrid/orchestrator's own subprocess encompasses its whole
        # multi-iteration run internally -- unlike constellation's batch chaining,
        # _on_loop_finished ALWAYS means this session is genuinely over, so it's
        # always safe to re-enable the other two engines here -- see
        # _lock_other_run_buttons()'s own docstring.
        self._unlock_other_run_buttons()
        self._verify_after_pt1_run(self.loop_run_info)
        self._bump_totals_from_finished_run()
        # Releases this run's claim on the shared totals_progress bar (see
        # progress_bar_owner.py) BEFORE reload_primes_tree() below -- that call
        # chains into TotalsSearchCoordinator.show_cached_grand_total(), whose own
        # reset-to-empty write needs the bar free to actually take effect instead of
        # silently no-op'ing against a run that (as far as ownership is concerned)
        # hasn't relinquished it yet.
        release_progress_bar(self.totals_progress, self)
        self.reload_primes_tree()
        self._reload_time_simulation_log()
        self._reload_engine_advice_log()
        self.reload_benchmark_log()

        # A search-triggered "generate the missing window" run (see
        # _offer_generate_missing_prime_window()) just finished -- re-run the SAME
        # search now that the fragment should be on disk. Runs regardless of the
        # exit code: a failed/stopped run just means the re-search comes back empty
        # again, same as any other genuinely-not-found case, rather than needing a
        # separate error path here.
        if self._pending_search_after_prime_gen is not None:
            pending = self._pending_search_after_prime_gen
            self._pending_search_after_prime_gen = None
            self._start_search_job(pending["kind"], pending["base_exponent"], pending["number"])

        # Mirrors the block above, for a Visualize/decompose "generate the
        # missing range" offer instead of a prime/constellation search miss
        # (see _goldbach_offer_generate_missing_range) -- re-queues whichever
        # of the two ops actually reported the gap, now that generation should
        # have filled it. "viz" re-reads n/row-page/od-do fresh from the still-
        # open Toplevel's own entries (_goldbach_queue_viz); "decompose" reuses
        # self._goldbach_decompose_current_n/current_pmax/page, already set by
        # the original _on_goldbach_viz_decompose click and left untouched by
        # the failed attempt (see _goldbach_queue_decompose_page's docstring).
        # Runs regardless of exit code, same reasoning as the prime-window
        # block: a failed/stopped run just means the retry reports the same
        # gap again.
        if self._pending_goldbach_retry_op is not None:
            retry_op = self._pending_goldbach_retry_op
            self._pending_goldbach_retry_op = None
            if retry_op == "viz":
                self.research_goldbach_tab_widget.retry_viz()
            elif retry_op == "decompose":
                self.research_goldbach_tab_widget.retry_decompose()

        self._on_storage_fill_run_finished(_returncode)

    def _poll_loop_output(self):
        self._drain_output_queue(self._loop_output_queue, self.loop_console,
                                  self.loop_run_btn, self.loop_stop_btn, self.loop_status_label,
                                  on_exit=self._on_loop_finished)
        self._tick_run_status()
        self.after(150, self._poll_loop_output)
