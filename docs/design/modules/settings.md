# Module: settings (Settings and About tabs)

Settings: language, number format, theme and storage path (General; the number format follows the
language unless another notation is picked, applied at the next start like the language), metadata and full-data backups, restore, storage
integration and deletes (Backup), library installers (sympy; imageio-ffmpeg, the video export's ffmpeg; both as `requirements.txt` writes them) and self-update (Updates), the
adjustable Research ceilings (Limits), and the first-run WSL setup. About: version (release + merges since it), links, This computer (Windows and
WSL hardware, the WSL RAM limit and a row that changes it), the CHANGELOG.md entries since the last release in the UI
language, and NOTICE.md.

## Files

| Part | Files |
|---|---|
| Tab | `primeatlas/settings/settings_tab.py` and its mixins `general_section.py`, `restore_section.py`, `delete_section.py`, `full_backup_section.py`, `storage_integrate_section.py`, `updates_section.py`, `pseudosquares_section.py`, `limits_section.py` |
| Backups | `manifest.py`, `backup_store.py`, `restore_job.py`, `full_backup.py`, `floor_meta.py`, `storage_integrate.py`, `delete_manager.py` |
| Updates and restart | `app_update.py`, `app_restart.py` |
| First-run setup | `env_setup.py`, `env_setup_wizard.py` |
| Component versions | `prime_sieve/env_versions.py` (WSL-side probe), `env_versions_view.py` (report text and warnings) |
| About | `primeatlas/about/about_tab.py`, `system_info.py` (hardware probe), `system_info_text.py` (its lines), `wslconfig_edit.py` (changes `.wslconfig` memory= and processors=), `wsl_limit_row.py` (its row), `machine_prompt.py` + `machine_details_window.py` (the values typed for this computer) |

## Contract

| In | Out |
|---|---|
| user choices; `wsl_helpers` from `primeatlas/app/settings_wiring.py` (launch machinery, reload hooks) | settings saved, backups and restores ([backup-restore](../flows/backup-restore.md)), app updated and restarted |

SettingsTab launches WSL jobs only through the injected `wsl_helpers`; it never imports the app.

Component versions: the "Component versions" button in the WSL environment section runs
`prime_sieve/env_versions.py` in WSL (`wsl_blocking.run_env_versions_wsl_blocking`, on a background
thread, only on a click). The probe reports the distro, Python, numpy and gcc, and for libprimesieve
and libprimecount the version from the library's own `*_version()` call, the file the Python process
maps, the file every built `prime_sieve_engine_*.so` resolves (`ldd`) and every distinct file behind
the linker cache's entries (`ldconfig -p`, symlinks collapsed). `env_versions_view.format_report`
turns it into the text and a warning line: a library with more than one copy (an apt package next to
a build under `/usr/local`: the cache order picks one, so installing or removing either changes what
the engines run on), and an engine that resolves another copy than Python. It also names the
Pseudosquares Prime Sieve program (path, version, build commit) and warns when that build is not
the pinned commit.

This computer (About): `system_info.read_system_info()` reads Windows in this process
(`core/windows_hardware.py`: OS, CPU model, physical cores, threads, RAM total and free, and the
computer's id that its benchmark rows carry as `machine_id`), WSL with one
`wsl.exe` call (distro, kernel, `nproc`, MemTotal, MemAvailable of the default distro) and the
`[wsl2]` `memory=` and `processors=` of `%UserProfile%\.wslconfig`. It runs on a background thread the
first time the About page is selected (reading starts WSL, so the app launch never does) and again
on the Refresh glyph; the copy glyph copies the shown lines. The WSL RAM limit is WSL's MemTotal as a
share of Windows RAM, with its source: `memory=` when set, else the WSL default (half the Windows RAM).
A value that cannot be read shows as "unknown"; WSL that does not answer shows as not reachable.
The read also takes the CPU/RAM details (`core.hardware_details`) into `core.hardware_dynamic`
and shows a CPU details line under the CPU line and a RAM details line under the RAM line,
completed by the values typed for this computer in `benchmark_machines.json`: architecture,
release year, base clock, turbo, L2/L3, family; size, modules, type-speed, CL, XMP/EXPO. A value
not typed is left out; typed values without known details still show both lines.

Fill in details (`machine_prompt.MachinePrompt.open_details()`, one window at a time) records
this computer's entry when the file has none and opens `MachineDetailsWindow`: architecture (text),
release year (1970..2100), turbo MHz (100..10000) and RAM CL (1..100) as number fields, XMP/EXPO
as blank/on/off with a hint when the configured speed is above JEDEC; a how-to names the maker's
page, CPU-Z and Task Manager, and BIOS/UEFI only as an option for advanced users. Save stores
the values (blank = None) and marks the entry asked; Cancel stores nothing. After every Benchmark
reload `MachinePrompt.after_rows()` asks once per entry (Yes/No) when a row of this computer is
there and the entry was not asked yet; both answers mark it asked, Yes opens the window. No entry
and no details read yet: a message instead of the window. A broken file is never changed: a copy
of it is kept and an error names it (once per session after a reload).

Changing the WSL limits (About → This computer, `wsl_limit_row.WslLimitRow` over
`wslconfig_edit.py`): a whole-GB RAM field (from WSL's own default, half the Windows RAM, up to
the whole RAM) shows `memory=` when set, else the proposal, Windows RAM minus max(3 GiB, 25 %)
rounded to whole GiB (an arbitrary default: it only fills the field). A processor field (1 up to
the Windows threads) shows `processors=` when set, else every Windows thread, which is what WSL
takes with no `processors=`; a file value above the threads shows as it is, out of range. One
Save serves both. It is disabled until the Windows RAM and threads are known and while a WSL
restart runs. Either field unusable: nothing is read or written. A field equal to the file's
value (RAM in any unit, the last `memory=` of `[wsl2]` when there are several; no
`processors=` counts as every thread) is left out of the change, and with neither changed Save
does nothing at all. A changed RAM limit above the proposal first gets a warning (Yes/No, No by
default): Windows short of RAM can freeze or switch itself off and lose unsaved work; No keeps
everything as it was. A risky limit already in the file is not warned about again. Save then
asks once with the file's path and the changed lines, then writes both in one change: the old
file is copied next to it as `.wslconfig.bak_<date>_<time>`, the new text replaces it in one
rename, only the changed `[wsl2]` keys change (other keys, sections, comments, line ends and a
BOM stay; a missing line is added after the section's last key, a missing section at the end),
and a file edited while the question was open is not overwritten. The WSL swap is shown, not
edited: the size WSL sees (`SwapTotal`) with `swap=` or the WSL default (a quarter of the RAM
limit), "off" for 0. The limit applies when WSL starts again: while a Generation job runs
(`close_guard.running_jobs`) WSL is not restarted and a note says so; otherwise Atlas asks to run
`wsl --shutdown`, which stops every WSL program, then reads the hardware again. No admin rights:
the file belongs to the user.

Deletes (Backup sub-tab, `delete_section.py` over `delete_manager.py`): one floor (or only its
constellations), the benchmarks (`count_benchmark_rows` / `clear_benchmark_log`: benchmark_log.csv
keeps its header line as written, floors and caches stay, the Benchmark tab reloads through
`wsl_helpers["reload_benchmark_log"]`), and the whole database (every floor, the totals cache and
the log rows through the same `clear_benchmark_log`). Each asks first; a backup keeps a copy of the
log.

Pseudosquares Prime Sieve (`pseudosquares_section.py`, in Updates): Check status runs
`pseudosquares_install.py --status`; Install / Rebuild probes, installs missing build tools as root
(`wsl_blocking.run_pseudosquares_tools_install_wsl_blocking`, `wsl.exe -u root`), then runs
`--build` on `WslLoggedRunner` with its log in the section's console, then probes again. One button
for install, rebuild and a move to the pin. No consent step: the BSD 2-Clause License asks for the
notice to be kept (NOTICE.md), not for acceptance. The setup wizard has an optional checkbox (off by
default) that adds the same tools and build to its elevated script (`run_install(pseudosquares=True)`,
build as the distro's default user); checked, it enables Install even when everything required is
present.

Background probes (Updates, Pseudosquares, the setup wizard): every status check, license fetch,
install step and the self-update check/download runs through `core/background.run_in_background`.
The work runs off the Tk main thread and never calls Tk; its result, or its exception as one
`Type: message` line (`background.error_text`), reaches the section's handler on the main thread,
so a failure ends the busy state and shows in the status line or log. A guard flag per job makes a
second click while it runs do nothing. A window closed meanwhile gets nothing.

The full backup, full restore and storage integration jobs (Backup sub-tab) run the same way, one
floor after another: the worker reports each floor's start, its file progress and its result, and
the main thread updates the progress bar, the status lines and the log. One floor's error goes to
the log and the job goes on; Stop ends it after the current floor ("cancelled"). An unexpected
error of the whole job shows as one log line ("Job stopped by an error") and ends the job, which
unlocks the buttons.

## Limits

Settings > Limits holds one field per Research ceiling (`research_limits.NAMES`, each from 1 to
100 × its default), Apply and Restore defaults. Apply refuses a red or empty field and changes
nothing; otherwise it sets `research_dynamic` at once (the next run uses the values, no restart),
saves them (`AppSettings.research_limits`) and re-checks every number field, so a Research field
past its new maximum turns red. Restore defaults puts the defaults in the fields and applies
them. The ceilings themselves are described in [research.md](research.md#run-ceilings).

## Refused fields

Settings > General reads number fields in two places, and neither changes the text typed in
them. Apply refuses a red background brightness, text brightness or font size field
(`number_field.refuse_problem`): nothing is saved and the app does not restart; Reset never
refuses, it writes the defaults over the fields. The ScrollPad width applies on Enter, on the
spin arrows and on leaving the field: Enter and the arrows refuse a red width, while leaving the
field (`<FocusOut>`, which also fires on a tab or window switch) applies a usable width and
leaves a red one as typed and unused, without a dialog. An empty field goes back to the saved
value. The ranges are the ones the setters clamp to: width 16 to 160
(`app_settings.SCROLL_PAD_WIDTH_MIN/MAX`), brightness and font size from `core/theme.py`.

## Parameters and texts

`AppSettings` properties; texts `settings.*`, `wizard.*`, `about.*`.

## Kept data

`_backups/` manifests and restore checkpoints, full-backup copies, `app_settings.json` flags
([data.md](../data.md)).

## Specs and tests

`test_app_update`, `test_app_update_locks`, `test_app_restart`, `test_env_setup`, `test_delete_manager`,
`test_delete_benchmarks`,
`test_full_backup_hit_paging`, `test_storage_integrate`, `test_benchmark_rows_safety`, `test_machines_backup`, `test_machine_details`, `test_dp_settings`,
`test_primecount_settings_integration`, `test_env_versions`, `test_pseudosquares_settings`,
`test_about_tab`, `test_system_info`, `test_wslconfig_edit`, `test_ui_settings`,
`test_field_refusal_settings_app`, `test_research_limits_app` (Limits).

## Known gaps

- Installer code signing is not set up.
- The WSL restart check sees only the Generation tab's jobs; WSL programs started elsewhere (other
  tabs, a terminal) are named in the restart question, not detected.
