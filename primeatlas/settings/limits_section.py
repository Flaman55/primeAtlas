"""
limits_section.py -- LimitsSection, the Limits sub-tab of Settings: one field per adjustable
Research ceiling (research_limits.NAMES), Apply and Restore defaults. Apply refuses a red or
empty field; otherwise it sets the ceilings in research_dynamic at once (the next run uses
them, no restart), saves them in AppSettings and re-checks every number field, so a Research
field past its new maximum turns red without an edit.

A SettingsTab mixin: it uses the widgets, Variables and state that SettingsTab sets up, so it
is never instantiated on its own.
"""
from tkinter import ttk, messagebox

from ..core import number_field
from ..core.number_text import plain_number
from ..core.wrap_label import WrapLabel
from ..research import research_limits


class LimitsSection:
    def _build_limits_tab(self, parent):
        T = self.T
        outer = ttk.Frame(parent)
        outer.pack(fill="both", expand=True, padx=6, pady=6)
        frame = ttk.Labelframe(outer, text=T("settings.research_limits_frame"))
        frame.pack(fill="x", pady=(0, 8))
        WrapLabel(frame, text=T("settings.research_limits_hint"), style="Hint.TLabel").pack(
            fill="x", padx=6, pady=(6, 4))
        grid = ttk.Frame(frame)
        grid.pack(fill="x", padx=6, pady=(0, 4))
        self.research_limit_entries = {}
        for row, name in enumerate(research_limits.NAMES):
            key = name.lower()
            ttk.Label(grid, text=T(f"settings.research_limit_{key}")).grid(
                row=row, column=0, sticky="w", pady=2)
            entry = ttk.Entry(grid, width=16)
            number_field.attach(entry, T, f"field_tip.research_limit_{key}", minimum=1,
                                maximum=research_limits.maximum(name))
            entry.grid(row=row, column=1, sticky="w", padx=(8, 0), pady=2)
            self.research_limit_entries[name] = entry
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", padx=6, pady=(4, 6))
        self.research_limits_apply_button = ttk.Button(
            buttons, text=T("settings.research_limits_apply"),
            command=self._on_research_limits_apply)
        self.research_limits_apply_button.pack(side="left")
        self.research_limits_restore_button = ttk.Button(
            buttons, text=T("settings.research_limits_restore"),
            command=self._on_research_limits_restore)
        self.research_limits_restore_button.pack(side="left", padx=(6, 0))
        self._show_research_limits(research_limits.current())

    def _show_research_limits(self, values):
        for name, entry in self.research_limit_entries.items():
            entry.delete(0, "end")
            entry.insert(0, str(values[name]))

    def _on_research_limits_apply(self):
        """Applies and saves the fields' values; a red or empty field is refused and nothing
        changes."""
        T = self.T
        entries = list(self.research_limit_entries.values())
        if number_field.refuse_problem(entries, T, T("common.error_dialog_title")):
            return
        values = {}
        for name, entry in self.research_limit_entries.items():
            text = plain_number(entry.get())
            if not text:
                messagebox.showerror(T("common.error_dialog_title"),
                                     T("settings.research_limit_empty"))
                entry.focus_set()
                return
            values[name] = int(text)
        self._apply_research_limits(values)

    def _on_research_limits_restore(self):
        self._show_research_limits(research_limits.defaults())
        self._apply_research_limits(research_limits.defaults())

    def _apply_research_limits(self, values):
        research_limits.apply(values)
        self.app_settings.set_research_limits(values)
        number_field.refresh_all()
