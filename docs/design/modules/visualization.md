# Module: visualization (Visualization tab and GPU renderer)

The Visualization tab's sub-tabs (Rings, Tree, Sphere) each launch the shared renderer
(`shared/renderer.py`, moderngl/GLFW) as a native Windows subprocess in its own `--viz-mode`, and
exchange state with it over stdout (HUD JSON) and stdin (RESUME).

## Files

| Part | Files |
|---|---|
| Registry | `primeatlas/visualization/mode_registry.py` (`MODES`: rings, line, tree, assembly, sphere, sphere_fibers) |
| Shared renderer | `shared/renderer.py` (window, mouse, pause protocol, main loop), `scene.py` (`Scene`: GPU state and frame step with no window, `step(now)`, `draw(size)`), `renderer_input.py` (keys by name, no GLFW), `renderer_cli.py`, `renderer_launch.py`, `renderer_frame.py`, `session.py`, `sources.py`, `range_data.py`, `playback.py`, `hud_text.py`, `draw_primitives.py`, `audio.py`, `stdin_commands.py`, `gl_setup.py`, `viz_tab_base.py`, `viz_const.py` (the fields' ceilings) |
| Video export | `shared/video_export.py` (`--export-video`, the export loop), `video_encoder.py` (ffmpeg), `video_audio.py` (recorded sound), `video_export_form.py` (fields, name, flags, no Tk), `video_export_section.py` (the tabs' section); [flow](../flows/video-export.md) |
| Rings | `rings/rings_tab.py`, `rings/rings_argv.py` (renderer argv), `rings/pattern_source.py` (line mode's pattern switch), `rings/ring/` (geometry, windows, anchors, colors, resonance, tracked, draw, HUD), `rings/line/` (line mode, k-tuple pattern seek) |
| Tree and assembly | `tree/`, `assembly/` |
| Sphere | `sphere/` (rings and fibers modes) |

## Contract

| In | Out |
|---|---|
| sub-tab form values, storage path | renderer subprocess; HUD state back into the tab; resume point |
| sub-tab form values plus the Video export fields | an export subprocess (`--export-video`); progress and result lines back into the section; an MP4 or WebM file |

`shared/` never names a concrete mode; adding a mode is one `MODES` entry. No GL import outside
`run()`, so every pure-logic part is testable without a GPU.

Line mode's pattern has three sources (`PatternSource`, a radio switch that shows only the chosen
mode's controls). From the list, the default, is the catalog's `PatternPicker` (k, then variant)
and launches `--pattern-offsets 0,2,6,8`; the renderer rejects offsets that are not 0-first,
strictly ascending and admissible (`line_geometry.is_admissible`: no prime p <= k has every
residue hit) and anchors the pattern at the first wheel candidate in the loaded window. Manual
takes k and p0 and launches `--pattern-seed-k/--pattern-seed-start`; a preview under the fields
shows the offsets on every keystroke and names the catalog pattern they match, up to p0 = 10^9 and
k = 100 (`PREVIEW_P0_MAX`, `PREVIEW_K_MAX`: trial division; arbitrary bounds), past them the
window computes them at launch. None launches no pattern; ring mode never sends one. The three
radios, both dropdowns and the k/p0 fields lock while the renderer is paused.

## Refused fields

Start of every sub-tab first refuses a red number field it reads (`VizTabBase._refuses`, i.e.
`number_field.refuse_problem` with the tab's `error_dialog_title`), before resuming a paused
renderer, the portal check and the empty-storage offer, with exactly the fields it reads (a red
field of another mode never blocks; an empty optional field still means the renderer's
default):

| Start | Fields |
|---|---|
| Rings | N, tempo, point sizes, HUD font size; theta unless the law mode is bertrand/legendre; From, To and max load in range mode; Manual's k and p0 in line mode |
| Sphere | N and every field; the fiber fields in the fibers mode only |
| Tree / Assembly | N, the common fields and the mode's own (the cell spacing too: a number or auto) |
| Video export | the export's own fields, each blank or non-number value refused with its name; then the same fields as Start; then an end N not past the start N, or an end N in the assembly |

The empty-storage generate dialog's Generate and Enter refuse a red From or To and stay open
with what was typed.

Every field has the range the renderer accepts; the renderer checks the same ranges
(`shared/mode.require_range`, parser.error, exit 2), so the command line refuses what the form
refuses. The arbitrary ceilings live in `shared/viz_const.py`, each far above any value a
picture gains from; the renderer's own limits stay in their modules (`SPHERE_MAX_RINGS`,
`MIN_SEGMENTS`, `MIN_SAMPLES`, `TREE_MAX_DEPTH`, `MAX_STRIPES`, `playback.TEMPO_MS_MIN/MAX`):

| Field | Range |
|---|---|
| Rings N; Sphere N; Tree N | 2..; 1..; 0.. |
| Rings From, To | 0..To, From.. (each re-checked at once when the other changes) |
| Rings max load count | 1..10^8 (8 bytes per prime) |
| tempo (every tab) | 30..2000 ms; the window's ] and [ keys still clamp into it |
| Rings theta | 0..1 |
| point, hit point, node, cell size; cell spacing (or auto) | 1..256 px |
| HUD and label fonts | 1..500 px (Pillow refuses 0 and past 65535) |
| Rings pattern k, p0 | 2..100, 3..10^14 (trial division, about 1 s there) |
| Sphere rings, frames, spin, N step | 1..1 000 000, 1..1000, -360..360, 1.. |
| Sphere chunk, segments, curves | 1..10^7, 8..1024, 0..10^5 |
| Sphere visible fibers, pair cap, fiber samples | 0..10^4, 0..10^8, 2..1000 |
| Tree depth, branches, N step, max nodes, multiples | 1..30, 1.., 1.., 1..10^7, 2..10^6 |
| Tree max points, height, stripes, labels | 1..10^7, 1..100, 1..6, 0..10^6 |
| Assembly depth, frames, lane dots, detail cells, max lanes | 1..30, 1..1000, 0..10^6, 0..10^6, 1..10^8 |
| video seconds, end N, fps, quality | 1..600 (fractions too), 0.. and past the start N, 1..60, 0..51 (`viz_const.VIDEO_*`, `video_encoder.QUALITY_RANGE`) |
| generate dialog From, To | 0..To, max(2, From)..10^36 - 1 (`window_planning.QUICK_NUMBER_MAX`, the top of floor `QUICK_FLOOR_MAX`) |

A saved value outside its range loads as typed and red.

## Parameters and texts

[visualization-renderer](../parameters/visualization-renderer.md); texts `rings.*`, `tree.*`, `sphere.*`, `video.*`.

## Kept data

Each sub-tab's last values in `app_settings.json`, and its Video export fields
(`video_export_params`, one entry per tab, saved when an export starts); nothing in the
storage folder. Rings saves
the pattern mode (`pattern_source`), the list's `pattern_list_k`/`pattern_list_id` and Manual's
`pattern_k`/`pattern_p0` separately; a save without a mode opens Manual when it holds a k or p0,
else From the list.

## Specs and tests

`test_rings_tab`, `test_rings_tab_argv`, `test_rings_tab_split`, `test_rings_pattern_source`, `test_ring_geometry`, `test_ring_window_colors`,
`test_ring_resonance`, `test_ring_viz_sources`, `test_ring_viz_draw`, `test_ring_viz_renderer`,
`test_ring_viz_session`, `test_ring_viz_pattern_mode`, `test_ring_viz_pattern_offsets`, `test_ring_viz_pattern_seek`,
`test_ring_viz_pattern_seek_async`, `test_ring_audio`, `test_ring_fullscreen`, `test_tree_*`,
`test_assembly_*`, `test_sphere_*`, `test_fiber_geometry`, `test_fibers_mode`, `test_world_labels`,
`test_scene`, `test_video_audio`, `test_video_encoder`, `test_video_export`,
`test_video_export_form`, `test_video_export_section`, `test_video_export_tabs`,
`test_video_ffmpeg_install`, `test_field_refusal_viz_app` (refused fields and minima), `test_viz_limits` (the renderer's
ranges), `test_viz_limits_app` (the forms' ranges).

## Known gaps

None.
