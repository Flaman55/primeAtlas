"""
video_export_section.py -- VideoExportSection, the "Video export" section of the Rings,
Tree and Sphere tabs: the export fields, the Export / Cancel button and the export
process (renderer.py with --export-video, see video_export.py).

Export reads the fields (video_export_form.py), asks the tab for its launch
(`get_launch(sound)` -> (argv, start N, viz mode), or None when the tab refused it and
said why), asks where to save (in the storage folder, under the suggested name) and
starts the tab's argv plus the export flags as a process of its own, apart from the
tab's renderer. While it runs the status shows its progress, Export reads Cancel and
the fields are locked; Cancel sends CANCEL once. The end shows the saved dialog, the
error, or "cancelled"; a process that exits without a result line is an error with its
exit code and last lines.

The fields are remembered: the section opens with `saved_values` (the tab's saved
params; a missing key keeps its default) and hands its values to `save_values` each
time an export starts.
"""
import collections
import os
import queue
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ...core import number_field, number_format
from ...core.open_path import show_saved as _show_saved
from ...generation.logged_runners import LocalLoggedRunner
from . import video_export_form as form
from . import viz_const as _const
from .video_encoder import FORMATS, QUALITY_RANGE

_FIELDS = ("length", "seconds", "end_n", "size", "fps", "format", "quality")
_LAUNCH_ERRORS = ("end_n_not_past_start", "end_n_assembly")
STRING_KEYS = (
    ("video.section_title", "video.length_seconds", "video.length_end_n",
     "video.size_label", "video.fps_label", "video.format_label", "video.quality_label",
     "video.quality_hint", "video.sound_label", "video.export_button",
     "video.cancel_button", "video.error_title", "video.error_field",
     "video.status_progress", "video.status_progress_open", "video.status_cancelling",
     "video.status_cancelled", "video.status_saved", "video.status_saved_early",
     "video.saved_title", "video.save_title", "video.error_exited",
     "field_tip.video_seconds", "field_tip.video_end_n", "field_tip.video_fps",
     "field_tip.video_quality")
    + tuple(f"video.field_{name}" for name in _FIELDS)
    + tuple(f"video.error_{key}" for key in _LAUNCH_ERRORS)
    + tuple(f"video.filetype_{fmt}" for fmt in FORMATS)
)
_TAIL_LINES = 12
POLL_MS = 150


class VideoExportSection(ttk.LabelFrame):
    """`ask_path(initialdir, initialfile, fmt)`, `show_saved(parent, title, paths, T)` and
    `show_error(title, message)` default to the Tk dialogs; `poll_ms=None` leaves
    reading the process's lines to drain(). `saved_values` / `save_values(values)` are
    the remembered fields (see values())."""

    def __init__(self, parent, T, get_launch, get_folder, status_var, has_sound=False,
                 runner_cls=LocalLoggedRunner, ask_path=None, show_saved=None,
                 show_error=None, saved_values=None, save_values=None, poll_ms=POLL_MS):
        super().__init__(parent, text=T("video.section_title"))
        self.T = T
        self._get_launch, self._get_folder, self.status = get_launch, get_folder, status_var
        self._runner_cls = runner_cls
        self._ask_path = ask_path or self._ask_save_path
        self._show_saved = show_saved or _show_saved
        self._show_error = show_error or (lambda title, message: messagebox.showerror(
            title, message, parent=self))
        self._poll_ms = poll_ms
        self._save_values = save_values
        self._runner = self._queue = None
        self._cancel_sent = False
        self._result = None
        self._tail = collections.deque(maxlen=_TAIL_LINES)
        defaults = dict(form.DEFAULT_VALUES)
        defaults.update({key: value for key, value in (saved_values or {}).items()
                         if key in defaults})
        self._build(has_sound, defaults)

    def _build(self, has_sound, defaults):
        T = self.T
        length_row = ttk.Frame(self)
        length_row.pack(fill="x", padx=8, pady=(6, 2))
        self.length_var = tk.StringVar(master=self, value=defaults["length"])
        self._seconds_radio = ttk.Radiobutton(length_row, text=T("video.length_seconds"),
                                              variable=self.length_var, value="seconds")
        self._seconds_radio.pack(side="left")
        self.seconds_entry = ttk.Entry(length_row, width=8)
        number_field.attach(self.seconds_entry, T, "field_tip.video_seconds", fraction=True,
                            minimum=_const.VIDEO_SECONDS_MIN, maximum=_const.VIDEO_SECONDS_MAX)
        self.seconds_entry.insert(0, defaults["seconds"])
        self.seconds_entry.pack(side="left", padx=(4, 12))
        self._end_n_radio = ttk.Radiobutton(length_row, text=T("video.length_end_n"),
                                            variable=self.length_var, value="end_n")
        self._end_n_radio.pack(side="left")
        self.end_n_entry = ttk.Entry(length_row, width=24)
        number_field.attach(self.end_n_entry, T, "field_tip.video_end_n", minimum=0)
        self.end_n_entry.insert(0, defaults["end_n"])
        self.end_n_entry.pack(side="left", padx=(4, 0))

        picture_row = ttk.Frame(self)
        picture_row.pack(fill="x", padx=8, pady=2)
        ttk.Label(picture_row, text=T("video.size_label")).pack(side="left")
        self.size_combo = ttk.Combobox(picture_row, state="readonly", width=10,
                                       values=list(form.SIZES))
        self.size_combo.set(defaults["size"])
        self.size_combo.pack(side="left", padx=(4, 12))
        ttk.Label(picture_row, text=T("video.fps_label")).pack(side="left")
        self.fps_entry = ttk.Entry(picture_row, width=5)
        number_field.attach(self.fps_entry, T, "field_tip.video_fps",
                            minimum=_const.VIDEO_FPS_MIN, maximum=_const.VIDEO_FPS_MAX)
        self.fps_entry.insert(0, defaults["fps"])
        self.fps_entry.pack(side="left", padx=(4, 12))
        self.sound_var = tk.BooleanVar(master=self, value=bool(defaults["sound"]))
        self.sound_check = None
        if has_sound:
            self.sound_check = ttk.Checkbutton(picture_row, text=T("video.sound_label"),
                                               variable=self.sound_var)
            self.sound_check.pack(side="left")

        file_row = ttk.Frame(self)
        file_row.pack(fill="x", padx=8, pady=2)
        ttk.Label(file_row, text=T("video.format_label")).pack(side="left")
        self.format_combo = ttk.Combobox(file_row, state="readonly", width=6,
                                         values=list(FORMATS))
        self.format_combo.set(defaults["format"])
        self.format_combo.bind("<<ComboboxSelected>>", self._on_format_changed)
        self.format_combo.pack(side="left", padx=(4, 12))
        ttk.Label(file_row, text=T("video.quality_label")).pack(side="left")
        self.quality_entry = ttk.Entry(file_row, width=5)
        number_field.attach(self.quality_entry, T, "field_tip.video_quality",
                            minimum=QUALITY_RANGE[0], maximum=QUALITY_RANGE[1])
        self.quality_entry.insert(0, defaults["quality"])
        self.quality_entry.pack(side="left", padx=(4, 6))
        ttk.Label(file_row, text=T("video.quality_hint"), style="Hint.TLabel").pack(side="left")

        button_row = ttk.Frame(self)
        button_row.pack(fill="x", padx=8, pady=(4, 8))
        self.export_button = ttk.Button(button_row, text=T("video.export_button"),
                                        command=self._on_export)
        self.export_button.pack(side="left")
        self._entries = (self.seconds_entry, self.end_n_entry, self.fps_entry,
                         self.quality_entry)
        self._choices = (self._seconds_radio, self._end_n_radio, self.sound_check)
        self._combos = (self.size_combo, self.format_combo)

    def values(self):
        """The fields as video_export_form.read_values() reads them."""
        return {"length": self.length_var.get(), "seconds": self.seconds_entry.get(),
                "end_n": self.end_n_entry.get(), "size": self.size_combo.get(),
                "fps": self.fps_entry.get(), "format": self.format_combo.get(),
                "quality": self.quality_entry.get(),
                "sound": self.sound_check is not None and self.sound_var.get()}

    def is_running(self):
        return self._runner is not None

    def cancel(self):
        """Asks the running export to stop (once); the close guard calls it too."""
        if self._runner is not None and not self._cancel_sent:
            self._cancel_sent = True
            self._runner.send_line("CANCEL")
            self.status.set(self.T("video.status_cancelling"))

    def _on_format_changed(self, _event=None):
        self.quality_entry.delete(0, "end")
        self.quality_entry.insert(0, form.default_quality(self.format_combo.get()))

    def _error(self, message):
        self._show_error(self.T("video.error_title"), message)

    def _ask_save_path(self, initialdir, initialfile, fmt):
        return filedialog.asksaveasfilename(
            parent=self, title=self.T("video.save_title"), initialdir=initialdir,
            initialfile=initialfile, defaultextension=f".{fmt}",
            filetypes=[(self.T(f"video.filetype_{fmt}"), f"*.{fmt}")])

    def _on_export(self):
        if self._runner is not None:
            self.cancel()
            return
        field = number_field.problem_field(self._entries)
        if field is not None:
            name = {self.seconds_entry: "seconds", self.end_n_entry: "end_n",
                    self.fps_entry: "fps", self.quality_entry: "quality"}[field.entry]
            self._error(self.T("video.error_field", field=self.T(f"video.field_{name}")))
            return
        export, problem = form.read_values(self.values())
        if export is None:
            self._error(self.T("video.error_field", field=self.T(f"video.field_{problem}")))
            return
        launch = self._get_launch(export.sound)
        if launch is None:
            return
        argv, start_n, mode = launch
        refused = form.check_launch(export, start_n, mode)
        if refused is not None:
            self._error(self.T(f"video.error_{refused}", n=number_format.whole(start_n)))
            return
        folder = self._get_folder()
        path = self._ask_path(folder if folder and os.path.isdir(folder) else None,
                              form.suggested_name(mode, start_n, export), export.format)
        if not path:
            return
        cmd = list(argv)
        if self._save_values is not None:
            self._save_values(self.values())
        if "--pipe-stdin-commands" not in cmd:
            cmd.append("--pipe-stdin-commands")
        self._start(cmd + form.export_flags(export, path), export)

    def _start(self, cmd, export):
        self._queue = queue.Queue()
        self._runner = self._runner_cls(cmd, self._queue, pipe_stdin=True)
        self._cancel_sent, self._result = False, None
        self._tail.clear()
        self._lock(True)
        self.export_button.configure(text=self.T("video.cancel_button"))
        total = None if export.seconds is None else round(float(export.seconds) * export.fps)
        self._show_progress({"frame": 0, "percent": 0, "total": total})
        self._runner.start()
        if self._poll_ms is not None:
            self.after(self._poll_ms, self._poll)

    def _lock(self, locked):
        state = "disabled" if locked else "normal"
        for widget in self._entries + self._choices:
            if widget is not None:
                widget.configure(state=state)
        for combo in self._combos:
            combo.configure(state="disabled" if locked else "readonly")

    def _show_progress(self, payload):
        numbers = {"percent": payload.get("percent", 0),
                   "frame": number_format.whole(payload.get("frame", 0))}
        if payload.get("total"):
            self.status.set(self.T("video.status_progress",
                                   total=number_format.whole(payload["total"]), **numbers))
        else:
            self.status.set(self.T("video.status_progress_open", **numbers))

    def _poll(self):
        self.drain()
        if self._runner is not None and self._poll_ms is not None:
            self.after(self._poll_ms, self._poll)

    def drain(self):
        """Reads every line the export process has printed so far."""
        if self._queue is None:
            return
        try:
            while True:
                item = self._queue.get_nowait()
                if isinstance(item, tuple) and item and item[0] == "__exit__":
                    self._finish(item[1])
                    return
                parsed = form.parse_line(item)
                if parsed is None:
                    if item.strip() and not item.startswith("$ "):
                        self._tail.append(item.rstrip())
                elif parsed[0] == "progress":
                    if not self._cancel_sent:
                        self._show_progress(parsed[1])
                else:
                    self._result = parsed
        except queue.Empty:
            pass

    def _finish(self, code):
        self._runner = self._queue = None
        self._lock(False)
        self.export_button.configure(text=self.T("video.export_button"))
        kind, payload = self._result or (None, None)
        if kind == "done":
            path = payload.get("path", "")
            if payload.get("early"):
                self.status.set(self.T("video.status_saved_early", path=path,
                                       n=number_format.whole(payload.get("n", 0))))
            else:
                self.status.set(self.T("video.status_saved", path=path))
            self._show_saved(self, self.T("video.saved_title"), [path], self.T)
        elif kind == "error":
            self.status.set("")
            self._error(payload)
        elif kind == "cancelled":
            self.status.set(self.T("video.status_cancelled"))
        else:
            self.status.set("")
            self._error(self.T("video.error_exited", code=code, lines="\n".join(self._tail)))
