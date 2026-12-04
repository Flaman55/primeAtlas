"""
app_settings.py -- AppSettings, persisting the user-configurable storage path.

The settings file (primeatlas/locales/app_settings.json) lives outside the portal
folder it points at, on purpose -- a "chicken-and-egg" constraint: a setting that
TELLS you where the portal folder is can't itself live inside that same folder (you'd
need to already know the path to find the file that tells you the path). This is
distinct from per-portal generation-form state, which is expected to live inside the
portal folder itself since it's tied to that specific portal, not to locating it.

storage_path lives in primeatlas/locales/, alongside language_settings.json, so every
small per-install runtime setting lives in ONE place instead of split between the app's
own root and a subfolder. An earlier on-disk location next to the app itself
(.portal_app_settings.json) is still read once, for migration, by
_migrate_legacy_root_file() below, but is never written to again.

Pure Python, zero tkinter/UI dependency -- exercised directly by unit tests, wired into the
GUI by settings_tab.py.
"""
import os
import json

from .i18n import DEFAULT_LANGUAGE, LOCALES_DIR, load_saved_language, save_language
from .number_format import CHOICES as NUMBER_FORMAT_CHOICES, FOLLOW_LANGUAGE
from .theme import DEFAULT_THEME, clamp_brightness, clamp_font_scale

SETTINGS_FILENAME = "app_settings.json"
LEGACY_SETTINGS_FILENAME = ".portal_app_settings.json"  # earlier location, next to the
                                                          # script -- read once for
                                                          # migration, never written again

# Width in px of the ScrollPad strip next to every page scrollbar (core/widgets.py).
SCROLL_PAD_WIDTH_DEFAULT = 40
SCROLL_PAD_WIDTH_MIN = 16
SCROLL_PAD_WIDTH_MAX = 160


def clamp_scroll_pad_width(value):
    """int(value) clamped to [SCROLL_PAD_WIDTH_MIN, SCROLL_PAD_WIDTH_MAX];
    SCROLL_PAD_WIDTH_DEFAULT if value is not an integer."""
    try:
        width = int(value)
    except (TypeError, ValueError):
        return SCROLL_PAD_WIDTH_DEFAULT
    return max(SCROLL_PAD_WIDTH_MIN, min(SCROLL_PAD_WIDTH_MAX, width))


class AppSettings:
    """One JSON file (primeatlas/locales/app_settings.json), holding storage_path
    alongside the language choice. Kept as a class (not a bare dict/function pair) so
    it's a natural single object to pass around the Settings tab and to the
    subprocess-launching code that needs to know the CURRENT storage path to set
    CONSTELLATION_PORTAL_DIR for orchestrator_loop_v2.py/constellation_finder_v2_3.py."""

    def __init__(self, script_dir):
        self.script_dir = script_dir
        self._legacy_path = os.path.join(script_dir, LEGACY_SETTINGS_FILENAME)
        self._path = os.path.join(LOCALES_DIR, SETTINGS_FILENAME)
        self._data = {}
        self.load()

    @property
    def default_storage_path(self):
        """Default storage location: a CONSTELLATION_PORTAL folder directly alongside
        this application's own files. Self-contained regardless of where the
        application directory is placed on disk -- no assumption about an enclosing
        directory structure."""
        return os.path.abspath(
            os.path.join(self.script_dir, "CONSTELLATION_PORTAL"))

    @property
    def storage_path(self):
        custom = self._data.get("storage_path")
        return custom if custom else self.default_storage_path

    @property
    def is_custom(self):
        return bool(self._data.get("storage_path"))

    def set_storage_path(self, path):
        """path=None or "" resets to the default (a CONSTELLATION_PORTAL folder next to
        this script)."""
        self._data["storage_path"] = path or None
        self.save()

    @property
    def full_backup_destination(self):
        """Last-used destination folder for the full-data (compressed) backup feature
        (primeatlas/settings/full_backup.py) -- remembered purely as a UI convenience (so the
        Settings tab's folder picker doesn't reset to nothing every restart), NOT
        trusted as-is: full_backup_section.py still re-runs validate_destination_path() against
        the CURRENT storage_path before every backup/restore/list action, since the
        storage path itself may have changed since this was last saved. Returns None if
        never set."""
        return self._data.get("full_backup_destination") or None

    def set_full_backup_destination(self, path):
        self._data["full_backup_destination"] = path or None
        self.save()

    @property
    def ring_viz_params(self):
        """Last-used Ring visualization launch parameters (primeatlas/visualization/rings/rings_tab.py's
        RingsTab) -- N, point sizes, window/audio choices, everything that tab's own
        _launch_param_entries/_launch_param_checkbuttons/_launch_param_dropdowns groups
        cover, as the raw strings/bools the widgets themselves held. None on a fresh
        install (no run has ever launched) -- RingsTab falls back to its own hardcoded
        first-run defaults in that case; every launch after the first one instead
        restores exactly where the previous session left off. Same "remembered
        purely as a UI convenience" reasoning as full_backup_destination above."""
        return self._data.get("ring_viz_params") or None

    def set_ring_viz_params(self, params):
        """Called by RingsTab._on_open() with every launch-time field's current raw
        value, each time a run actually starts -- not on every keystroke, since the
        point is "what was last actually used", not a live draft."""
        self._data["ring_viz_params"] = params
        self.save()

    @property
    def tree_viz_params(self):
        """Last-used Tree visualization launch parameters (primeatlas/visualization/tree/
        tree_tab.py's TreeTab, both its modes plus the selected "viz_mode"), as the raw
        strings/bools its widgets held; None before
        the first launch. Same convention as ring_viz_params."""
        return self._data.get("tree_viz_params") or None

    def set_tree_viz_params(self, params):
        """Called by TreeTab._on_open() with every launch-time field's raw value, each
        time a run actually starts."""
        self._data["tree_viz_params"] = params
        self.save()

    @property
    def sphere_viz_params(self):
        """Last-used Sphere visualization launch parameters (primeatlas/visualization/
        sphere/sphere_tab.py's SphereTab, plus the selected "viz_mode"), as the raw strings
        its widgets held; None before the first launch. Same convention as
        ring_viz_params."""
        return self._data.get("sphere_viz_params") or None

    def set_sphere_viz_params(self, params):
        """Called by SphereTab._on_open() with every launch-time field's raw value, each
        time a run actually starts."""
        self._data["sphere_viz_params"] = params
        self.save()

    def video_export_params(self, tab):
        """Last-used Video export fields of one visualization tab ("rings", "tree",
        "sphere"; video_export_section.py), as the raw values the section held; None
        before that tab's first export."""
        return (self._data.get("video_export_params") or {}).get(tab) or None

    def set_video_export_params(self, tab, values):
        """Called by the tab's Video export section each time an export starts."""
        params = dict(self._data.get("video_export_params") or {})
        params[tab] = dict(values)
        self._data["video_export_params"] = params
        self.save()

    @property
    def language(self):
        """Read once at startup (see primeatlas/app/app_dynamic.py's TRANSLATOR) to
        build the Translator that every T(...) call in this app's GUI uses. Falls back
        to DEFAULT_LANGUAGE ("en") if unset.

        Persisted in primeatlas/locales/language_settings.json, next to the locale
        JSON files it actually governs (see i18n.py's load_saved_language()/
        save_language()), separate from storage_path. This property/setter pair is
        kept so callers (settings_tab.py) don't need to know where the value is
        actually stored."""
        return load_saved_language() or DEFAULT_LANGUAGE

    def set_language(self, language):
        save_language(language)

    @property
    def theme(self):
        """Visual theme ("light" or "dark") -- see primeatlas/core/theme.py for the two
        color palettes. Read once at startup (PortalBrowserApp._apply_theme(), same
        restart-required pattern as `language` above -- Settings > General's theme
        picker only writes the choice here, it does not attempt to re-theme the
        already-built app). Stored directly in THIS file's own JSON
        (_data["theme"]), unlike `language` above -- theme has nothing to do with
        i18n.py's translation machinery, so it doesn't need that indirection.
        Defaults to DEFAULT_THEME ("dark") if unset or unrecognized."""
        return self._data.get("theme") or DEFAULT_THEME

    def set_theme(self, theme_name):
        self._data["theme"] = theme_name or DEFAULT_THEME
        self.save()

    def theme_brightness(self, theme_name):
        """(background, text) brightness shifts in percent for `theme_name` (see
        theme.adjusted_palette()); each theme keeps its own pair. Read once at startup
        by PortalBrowserApp._apply_theme(), same restart-required pattern as `theme`."""
        stored = self._data.get("theme_brightness")
        values = stored.get(theme_name) if isinstance(stored, dict) else None
        if not isinstance(values, dict):
            values = {}
        return (clamp_brightness(values.get("background", 0)),
                clamp_brightness(values.get("text", 0)))

    def set_theme_brightness(self, theme_name, background, text):
        stored = self._data.get("theme_brightness")
        if not isinstance(stored, dict):
            stored = {}
        stored[theme_name] = {"background": clamp_brightness(background),
                              "text": clamp_brightness(text)}
        self._data["theme_brightness"] = stored
        self.save()

    @property
    def font_scale(self):
        """Text size in percent of the system default, applied at startup through
        `tk scaling` (PortalBrowserApp._apply_font_scale()). Clamped, see
        theme.clamp_font_scale()."""
        return clamp_font_scale(self._data.get("font_scale", 100))

    def set_font_scale(self, percent):
        self._data["font_scale"] = clamp_font_scale(percent)
        self.save()

    @property
    def number_format(self):
        """The number notation picked in Settings > General (a number_format.CHOICES
        code); FOLLOW_LANGUAGE when unset or unknown. Applied once at startup
        (number_format.apply_saved()), same restart-required pattern as `theme`."""
        choice = self._data.get("number_format")
        return choice if choice in NUMBER_FORMAT_CHOICES else FOLLOW_LANGUAGE

    def set_number_format(self, choice):
        self._data["number_format"] = (choice if choice in NUMBER_FORMAT_CHOICES
                                       else FOLLOW_LANGUAGE)
        self.save()

    @property
    def scroll_pad_width(self):
        """Width in px of the ScrollPad strip (Settings > General > User interface),
        applied live via widgets.set_scroll_pad_width(). Clamped, see
        clamp_scroll_pad_width()."""
        return clamp_scroll_pad_width(
            self._data.get("scroll_pad_width", SCROLL_PAD_WIDTH_DEFAULT))

    def set_scroll_pad_width(self, width):
        self._data["scroll_pad_width"] = clamp_scroll_pad_width(width)
        self.save()

    @property
    def research_limits(self):
        """The Research ceilings saved by Settings > Limits, {name: int}, as stored: the
        research package checks and falls back (research_limits.apply_saved())."""
        stored = self._data.get("research_limits")
        return dict(stored) if isinstance(stored, dict) else {}

    def set_research_limits(self, values):
        self._data["research_limits"] = dict(values)
        self.save()

    @property
    def cudasieve_status(self):
        """Last known result of the Settings > Updates CUDASieve status probe
        (see updates_section.py's _on_check_cudasieve_status()) -- {"ok": bool,
        "payload": dict-or-error-string}, or None if never checked on this install.

        Not re-probed automatically at app startup: a WSL status check from the
        Settings tab's __init__ would pay a WSL round-trip on every launch for a
        GPU-only, opt-in engine most sessions never touch, and can race mainloop()
        startup (RuntimeError: main thread is not in main loop). This cached value is
        shown on startup; a fresh WSL probe only happens when the user explicitly clicks
        Check status / Download from GitHub / Install."""
        return self._data.get("cudasieve_status") or None

    def set_cudasieve_status(self, ok, payload):
        """Persists the (ok, payload) pair updates_section.py's cudasieve probe callers
        already produce, so it survives an app restart -- see cudasieve_status's own
        docstring for why this replaces querying WSL on every launch. Called after every
        real probe (manual status check, post-download, post-build), never
        speculatively."""
        self._data["cudasieve_status"] = {"ok": bool(ok), "payload": payload}
        self.save()

    @property
    def setup_completed(self):
        """Whether the first-run environment wizard (env_setup_wizard.py) has
        already confirmed WSL + Ubuntu + required packages are present on THIS install.
        Checked once at startup (prime_atlas_v2.py's main(), before PortalBrowserApp is
        even constructed -- see that module's own comment) to decide whether to show the
        wizard at all; False (the default for any install that predates this flag, or a
        genuinely fresh one) means the wizard runs. Deliberately NOT re-verified against
        a live WSL probe on every launch, same "cache the last real result, don't pay a
        round-trip every startup" reasoning as cudasieve_status above -- Settings >
        Updates's 'Verify environment' button (updates_section.py) re-runs the real
        check on demand if something changes later (e.g. Ubuntu gets uninstalled)."""
        return bool(self._data.get("setup_completed", False))

    def set_setup_completed(self, value):
        self._data["setup_completed"] = bool(value)
        self.save()

    @property
    def env_status(self):
        """Last check_environment() report the wizard (env_setup_wizard.py) produced --
        the full dict ({"all_ok", "distro", "checks": [...]}), not just the collapsed
        True/False setup_completed above. None if never checked on this install.

        Exists because setup_completed alone can't answer "what, specifically, is
        missing" -- Settings > Updates's on-demand 'Verify environment' button
        (settings_tab.py) needs to keep showing a real status line (not just revert to
        a blank/neutral one) after its wizard Toplevel closes, same "persist the last
        real result instead of re-probing on every render" reasoning as cudasieve_status
        above -- the on-demand wizard window closes/flashes too fast to read when
        everything is already fine, so the result needs to live on somewhere the user
        can actually read it."""
        return self._data.get("env_status") or None

    def set_env_status(self, report):
        """Called by env_setup_wizard.py after every check_environment() run (both the
        automatic startup check and the on-demand Settings one), regardless of outcome --
        always persists the LATEST report, mirroring set_cudasieve_status's own
        after-every-real-probe timing."""
        self._data["env_status"] = report
        self.save()

    @property
    def auto_update_check(self):
        """Whether prime_atlas_v2.py should silently check GitHub for a newer version a
        few seconds after startup (primeatlas/settings/app_update.py's check_for_update()), without
        the user having to click Settings > Updates's manual 'Check now' button.
        Defaults to True -- an unattended install that never re-checks would silently miss
        every future bugfix, which is worse than a brief, non-blocking background check
        every launch (see PortalBrowserApp's own startup hook for why this is dispatched
        on a background thread rather than blocking mainloop() startup)."""
        return bool(self._data.get("auto_update_check", True))

    def set_auto_update_check(self, value):
        self._data["auto_update_check"] = bool(value)
        self.save()

    @property
    def auto_update_download(self):
        """Whether a detected update should be pulled (app_update.py's download_update())
        immediately and automatically, instead of asking the user first via a Yes/No
        dialog. Defaults to False -- unlike auto_update_check (a read-only network probe),
        this actually changes files on disk (`git pull --ff-only`), so it stays opt-in
        until the user explicitly turns it on in Settings > Updates."""
        return bool(self._data.get("auto_update_download", False))

    def set_auto_update_download(self, value):
        self._data["auto_update_download"] = bool(value)
        self.save()

    def load(self):
        if not os.path.exists(self._path):
            self._data = {}
        else:
            try:
                with open(self._path, encoding="utf-8") as f:
                    data = json.load(f)
                self._data = data if isinstance(data, dict) else {}
            except (OSError, ValueError):
                self._data = {}
        self._migrate_legacy_root_file()

    def _migrate_legacy_root_file(self):
        """One-time migration for installations where storage_path (and, at one point,
        language too) lived in .portal_app_settings.json next to the script, before both
        settings moved into primeatlas/locales/. Carries forward whichever of those two
        values the new locations don't already have, so moving the file doesn't silently
        reset a previously-configured custom storage path or language choice back to
        defaults. The legacy file itself is left in place untouched (best-effort,
        non-destructive -- same policy as every other migration in this app) -- just
        never read again after this, and never written to."""
        if not os.path.exists(self._legacy_path):
            return
        try:
            with open(self._legacy_path, encoding="utf-8") as f:
                legacy_data = json.load(f)
        except (OSError, ValueError):
            return
        if not isinstance(legacy_data, dict):
            return

        changed = False
        if not self._data.get("storage_path"):
            legacy_storage_path = legacy_data.get("storage_path")
            if legacy_storage_path:
                self._data["storage_path"] = legacy_storage_path
                changed = True

        legacy_language = legacy_data.get("language")
        if legacy_language and load_saved_language() is None:
            save_language(legacy_language)

        if changed:
            self.save()

    def save(self):
        """Atomic write (temp file + os.replace()). Best-effort: a failed save just
        means the next launch falls back to the default path, not a crash."""
        tmp_path = f"{self._path}.tmp{os.getpid()}"
        try:
            os.makedirs(LOCALES_DIR, exist_ok=True)
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(self._data, f, indent=2, ensure_ascii=False)
            os.replace(tmp_path, self._path)
        except OSError:
            pass
