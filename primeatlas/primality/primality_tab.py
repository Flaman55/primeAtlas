"""
primality_tab.py -- probabilistic primality testing + factorization sub-tab (Prime
numbers -> Primality tests), extracted from primeatlas/app/ during the refactor
branch's tab-by-tab split, the same pass that extracted the primesieve calculator
sub-tab alongside it (primeatlas/primality/primesieve_calc_tab.py) -- these two were the last
remaining un-extracted sub-tabs left inline in the app shell after every OTHER tab was
already split out.

Backend logic (primeatlas.primality.primality: run_all_tests/factorize_pure_python) lives in
its own module; this file only holds the UI + worker-thread glue. Every job runs in a child
Python process through primality_runner, which this tab's PersistentWorker thread waits on:
the child is killed at the time limit field's value, on Stop, or when the tab is destroyed.

Constructor-injected (status_var/translator/totals_progress) exactly like
PrimesieveCalcTab right next to it -- see that module's own docstring for why these
three, and not more, are injected (the shared status bar/progress bar and the app's
Translator instance).
"""
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from ..core import number_format
from ..core import number_field
from ..core.background import PersistentWorker
from ..core.base_tab import BaseTab
from ..core.ui_state import remember
from ..core.widgets import HeightGrip, StripedTreeview
from ..generation.quick_number import _eval_quick_number
from . import primality_runner
from ..core.wrap_label import WrapLabel


class PrimalityTab(BaseTab):
    def __init__(self, parent, status_var, translator, totals_progress):
        super().__init__(parent, translator)
        self.status = status_var
        self.totals_progress = totals_progress
        self._primality_busy = False
        self._primality_stop = threading.Event()
        self._primality_worker = PersistentWorker(
            self, self._primality_job, on_result=self._on_primality_worker_result)
        self._build_ui()
        self.bind("<Destroy>", self._on_destroy, add="+")

    def _on_destroy(self, event):
        if event.widget is self:
            self._primality_stop.set()

    def _build_ui(self):
        top = ttk.Frame(self)
        top.pack(fill="x", padx=6, pady=(10, 4))
        ttk.Label(top, text=self.T("primality.field_number")).pack(side="left")
        self.primality_number_entry = ttk.Entry(top, width=32)
        number_field.attach(self.primality_number_entry, self.T, "field_tip.primality_number",
                            minimum=2, maximum=primality_runner.MAX_NUMBER)
        self.primality_number_entry.pack(side="left", padx=(6, 16))

        self.primality_use_sympy_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            top, text=self.T("primality.use_sympy_checkbox"),
            variable=self.primality_use_sympy_var).pack(side="left")

        button_row = ttk.Frame(self)
        button_row.pack(fill="x", padx=6, pady=(0, 8))
        self.primality_check_button = ttk.Button(
            button_row, text=self.T("primality.check_button"),
            command=self._on_primality_check_compute)
        self.primality_check_button.pack(side="left")
        self.primality_factorize_button = ttk.Button(
            button_row, text=self.T("primality.factorize_button"),
            command=self._on_primality_factorize_compute)
        self.primality_factorize_button.pack(side="left", padx=(8, 0))
        self.primality_stop_button = ttk.Button(
            button_row, text=self.T("primality.stop_button"),
            command=self._primality_stop.set, state="disabled")
        self.primality_stop_button.pack(side="left", padx=(8, 0))
        ttk.Label(button_row, text=self.T("primality.field_time_limit")).pack(
            side="left", padx=(16, 0))
        self.primality_time_entry = ttk.Entry(button_row, width=6)
        self.primality_time_entry.insert(0, str(primality_runner.DEFAULT_TIME_LIMIT))
        number_field.attach(self.primality_time_entry, self.T, "field_tip.primality_time_limit",
                            minimum=1, maximum=primality_runner.MAX_TIME_LIMIT)
        self.primality_time_entry.pack(side="left", padx=(6, 0))
        remember("primality.number", self.primality_number_entry)
        remember("primality.use_sympy", self.primality_use_sympy_var)
        remember("primality.time_limit", self.primality_time_entry)

        WrapLabel(self, text=self.T("primality.hint"),
                  style="Hint.TLabel").pack(
            anchor="w", padx=6, pady=(0, 8))

        tree_frame = ttk.Frame(self)
        tree_frame.pack(fill="both", expand=False, padx=6, pady=(0, 0))
        columns = ("method", "verdict", "certainty", "seconds")
        self.primality_results_tree = StripedTreeview(
            tree_frame, columns=columns, show="headings", height=3)
        self.primality_results_tree.heading("method", text=self.T("primality.col_method"))
        self.primality_results_tree.heading("verdict", text=self.T("primality.col_verdict"))
        self.primality_results_tree.heading("certainty", text=self.T("primality.col_certainty"))
        self.primality_results_tree.heading("seconds", text=self.T("primality.col_seconds"))
        self.primality_results_tree.column("method", width=140, anchor="w")
        self.primality_results_tree.column("verdict", width=110, anchor="center")
        self.primality_results_tree.column("certainty", width=220, anchor="w")
        self.primality_results_tree.column("seconds", width=100, anchor="e")
        self.primality_results_tree.pack(fill="x")
        self.results_grip = HeightGrip(self, self.primality_results_tree, after=tree_frame,
                                       padx=6, pady=(0, 8), place="primes.primality_results")

        factor_frame = ttk.Frame(self)
        factor_frame.pack(fill="x", padx=6, pady=(0, 4))
        self.primality_factor_result_var = tk.StringVar(value="")
        WrapLabel(factor_frame, textvariable=self.primality_factor_result_var).pack(anchor="w")

        # Separate readonly Entry holding JUST the factor list (no "n = " prefix, no
        # "(method: ..., time: ...)" suffix) -- a plain Label's text can't be selected or
        # copied at all in tkinter (the summary line above can't be copied from). An
        # Entry supports normal mouse selection (drag for a range,
        # double-click for one factor) and Ctrl+C even in readonly state -- readonly only
        # blocks typing/editing, not selection -- plus a one-click Copy button for
        # grabbing the whole list at once.
        factors_row = ttk.Frame(self)
        factors_row.pack(fill="x", padx=6, pady=(0, 8))
        ttk.Label(factors_row, text=self.T("primality.factors_field_label")).pack(side="left")
        self.primality_factors_only_var = tk.StringVar(value="")
        # not a number field: a list of factors
        self.primality_factors_entry = ttk.Entry(
            factors_row, textvariable=self.primality_factors_only_var, state="readonly")
        self.primality_factors_entry.pack(side="left", fill="x", expand=True, padx=(6, 6))
        self.primality_factors_copy_button = ttk.Button(
            factors_row, text=self.T("primality.copy_factors_button"),
            command=self._on_primality_copy_factors, state="disabled")
        self.primality_factors_copy_button.pack(side="left")

    def _primality_parse_number(self):
        """Shared client-side validation for both buttons -- parses the number field
        (via _eval_quick_number, so expressions like 10**5+3 work here too, same as the
        primesieve calculator's fields), requiring an integer >= 2, and the time limit
        field, requiring a number of seconds >= 1 (the fields' own ranges cap both).
        Raises ValueError with a translated message on failure; returns (n, time limit)."""
        n = _eval_quick_number(self.primality_number_entry.get())
        if n is None or n < 2:
            raise ValueError(self.T("primality.error_number_invalid"))
        limit = _eval_quick_number(self.primality_time_entry.get())
        if limit is None or limit < 1:
            raise ValueError(self.T("primality.error_time_limit_invalid"))
        return n, limit

    def _primality_refuses(self):
        """True after refuse_problem showed why a field holds no usable value."""
        return number_field.refuse_problem(
            [self.primality_number_entry, self.primality_time_entry], self.T,
            self.T("primality.error_dialog_title"))

    def _primality_start(self, job):
        if self._primality_busy or self._primality_refuses():
            return
        try:
            job["n"], job["time_limit"] = self._primality_parse_number()
        except ValueError as e:
            messagebox.showerror(self.T("primality.error_dialog_title"), str(e))
            return
        self._primality_stop = threading.Event()
        self._primality_set_busy(True)
        self._primality_worker.submit(job)

    def _on_primality_check_compute(self):
        self._primality_start({"op": "check"})

    def _on_primality_factorize_compute(self):
        self._primality_start({"op": "factorize",
                               "use_sympy": self.primality_use_sympy_var.get()})

    def _primality_set_busy(self, busy):
        self._primality_busy = busy
        state = "disabled" if busy else "normal"
        self.primality_check_button.configure(state=state)
        self.primality_factorize_button.configure(state=state)
        self.primality_stop_button.configure(state="normal" if busy else "disabled",
                                             command=self._primality_stop.set)
        if busy:
            self._start_busy_progress()
            self.status.set(self.T("primality.status_computing"))
        else:
            self._stop_busy_progress()

    def _primality_job(self, job, report_progress):
        """Runs on PersistentWorker's own daemon thread -- single-owner reasoning
        identical to PrimesieveCalcTab._primesieve_calc_job's own docstring
        (self._primality_busy blocks new requests from the GUI side, so only one job is
        ever in flight). primality_runner.run starts the child process and waits on this
        thread until it finishes, the time limit passes or the job's stop event is set
        (Stop, or the tab destroyed). Catches its own
        exceptions (per PersistentWorker's fn contract -- see background.py's docstring)
        so a failure surfaces with the right op/n context via a normal error-dialog
        result, instead of falling through to PersistentWorker's own last-resort net
        which has no way to know which request failed."""
        op = job["op"]
        try:
            result = primality_runner.run(job, job["time_limit"], self._primality_stop)
            return op, job["n"], True, result
        except Exception as e:  # noqa: BLE001 -- surface any unexpected failure to the
                                 # GUI as an error dialog instead of silently killing
                                 # this worker thread
            return op, job["n"], False, str(e)

    def _on_primality_worker_result(self, payload, error):
        """Main-thread callback for _primality_job -- `error` is only non-None for a
        genuine PersistentWorker-framework bug (_primality_job already catches its own
        exceptions -- see its docstring)."""
        self._primality_set_busy(False)
        if error is not None:
            self.status.set(self.T("primality.status_error"))
            messagebox.showerror(self.T("primality.error_dialog_title"), str(error))
            return
        op, n, ok, result_payload = payload
        if not ok:
            self.status.set(self.T("primality.status_error"))
            messagebox.showerror(self.T("primality.error_dialog_title"), result_payload)
            return
        self.status.set(self.T("primality.status_stopped" if result_payload["ended"] == "stopped"
                               else "primality.status_done"))
        if op == "check":
            self._primality_show_check_results(result_payload)
        else:
            self._primality_show_factorize_result(n, result_payload)

    def _primality_show_check_results(self, result):
        self.primality_results_tree.delete(*self.primality_results_tree.get_children())
        for row in result["rows"]:
            verdict = (self.T("primality.verdict_prime") if row["is_prime"]
                       else self.T("primality.verdict_composite"))
            self.primality_results_tree.insert(
                "", "end",
                values=(row["method"], verdict, row["certainty"], number_format.decimal(row['seconds'], 4)))
        unfinished = self.T("primality.verdict_stopped" if result["ended"] == "stopped"
                            else "primality.verdict_time_limit")
        for method in result["pending"]:
            self.primality_results_tree.insert("", "end", values=(method, unfinished, "", ""))

    def _primality_show_factorize_result(self, n, result):
        pairs = result["pairs"]
        factor_str = " x ".join(
            f"{p}^{e}" if e > 1 else str(p) for p, e in pairs) or str(n)
        method = (self.T("primality.method_sympy") if result["method"] == "sympy"
                  else self.T("primality.method_pure_python"))
        text = self.T("primality.factor_result", n=number_format.whole(n), factors=factor_str,
                       method=method, seconds=number_format.decimal(result['seconds'], 4))
        if result.get("ended") == "stopped":
            text += " " + self.T("primality.factor_result_stopped_note")
        elif not result["complete"]:
            text += " " + self.T("primality.factor_result_incomplete_note")
        self.primality_factor_result_var.set(text)
        self.primality_factors_only_var.set(factor_str)
        self.primality_factors_copy_button.configure(state="normal")

    def _on_primality_copy_factors(self):
        text = self.primality_factors_only_var.get()
        if not text:
            return
        self._copy_to_clipboard(text)
