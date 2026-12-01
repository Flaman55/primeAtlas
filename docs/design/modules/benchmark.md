# Module: benchmark (Benchmark tab)

Charts of generation speed per floor and engine from `benchmark_log.csv`, a full table of the log, and
a PDF report.

## Files

| Part | Files |
|---|---|
| Tab | `primeatlas/benchmark/benchmark_tab.py` and its mixins `benchmark_filter.py` (Filter window), `benchmark_points.py` (x axis, point choices, selected run), `benchmark_ram_chart.py` (RAM chart), `chart_canvas.py` (a chart drawn on its canvas: axes, ticks, lines, points, legend, the right-click bindings), `chart_zoom_controls.py` (zoom and pan), `chart_hover.py` (hover tooltip), `benchmark_chart_windows.py` (a chart in its own window), `benchmark_line_colors.py` (a legend entry's color menu), `benchmark_view_state.py` (the view kept across restarts, `view_store.py`; the axis toggles), `benchmark_table_copy.py` (Ctrl+C on the run table), `benchmark_table_layout.py` (the table's heading row and column widths), `computer_cell.py` (the computer cell as a link) and `computer_window.py` (the Computer window) |
| Exports | `benchmark_export.py` (tab mixin: Save PDF, Export menu; every export ends in `core/open_path.show_saved`, Open on the main file, the `.csv` of the CSV pair; the Folder button after Filter... opens the storage folder, `open_path.open_folder`), `report_export.py` (CSV, SVG, HTML page, HTML snippet), `report_html.py` + `report_js/` (the interactive HTML's script, in parts), `chart_svg.py` (SVG backend of `chart_pdf.chart_ops()`) |
| Backend | `benchmark.py` (reading and normalizing rows, D/P kind, PDF report, `report_chart_pages()`, `benchmark_line_records()`), `line_names.py` (a row's line and charts), `chart_filter.py` (which runs the charts compare), `chart_points.py` (which runs become a chart's points and where they sit on x), `proof_rows.py` (a verified pt1 run as two lines), `sieve_measure.py` (which time the sieve chart measures), `table_cells.py` (the dash of a missing value), `table_columns.py` (the run table's columns), `table_copy.py` (the table's selection as clipboard text), `computer_names.py` (a run's computer: entry, cell, filter value), `computer_table.py` (a computer's entries as a table and as CSV), `computer_pdf.py` (the PDF's Computers section), `chart_view.py` (the zoomed part of a chart), `chart_series.py`, `line_colors.py` (each engine's line color), `chart_pdf.py`, `reference_points.py` |

## Contract

| In | Out |
|---|---|
| `benchmark_log.csv` | charts (linear/log, pinned axes, per-line toggles, zoom, own windows), table, PDF, CSV, SVG, interactive HTML page and snippet |

Reads only; the log's header belongs to `prime_sieve/benchmark_log_schema.py`.

A pt1 row with `proof_seconds` (the verification P -> D that followed the run; in older rows
the proof inside the scan) is drawn twice
(`proof_rows.py`): "pt1.1 P" without the verification (total and loop times less
`proof_seconds`) and "pt1.1 D proof" with it (`proof_seconds` added to the sieve time too); either line can be
hidden. The table keeps the one logged row, kind D/P, and selecting it selects both points.
Rows of the store verification (engines `pt1_verify` and `v73_verify`, also the ones
logged after a pt1 run) are on the whole-run chart only, a line of their own
(`line_names.CHART_METRICS`): `numbers_processed / total_seconds`, the table's run n/s, never
paired with the run that wrote the windows; drawn in the color of other engines (no palette
entry: the light palette has no free hue far enough from the others).

Three charts one under another, full width, one line per engine build and thread setup, last row per
floor and line: on top the sieve (sieve n/s, s/window, reference points; the measure below), then the
whole run (`loop_numbers_per_second`, write MB/s), then RAM (`max_child_rss_mb`, the largest process's
peak, and that divided by `windows_written`, so runs of different widths compare). RAM has its own
chart so its megabytes do not share an axis with a speed. Each chart has its hint above it; the page
is taller than the default 1050x680 window and scrolls (ScrollablePage), the table below the charts
10 rows high. Each chart keeps its own hidden lines and pinned axes and names the floors where it
sets points of different widths; the PDF draws the RAM pair on its own page when any row measured it.

A chart line is one engine build on one thread setup (`line_names.line_name()`): the version when
it names the engine (`v6.0`), else the engine label and version, the store kind of P runs, then the
sieve threads (`24 thr`, `2x24 thr` for two instances side by side, `GPU`) and the write threads
(`write 8`). Names are ASCII, the PDF font has no other characters, and short enough for one legend
slot: a version ending in its build commit (`1.2 (fccb96e)`) is named without it, so builds of one
version share a line (the table keeps the commit). Rows from before those columns
keep the bare engine name. The color and draw order follow the engine: `line_colors.py` keeps two palettes, dark and light,
with one color per engine key in each (same hue, at least 3:1 contrast on its own background: the
dark theme's canvas, or white for the light theme and every export, `EXPORT_THEME`), and the user's
own color per theme and engine key in the remembered-fields store (`benchmark.line_colors.<theme>`),
chosen from a legend entry's right-click menu; every line of that engine, every chart and the
width-axis shades follow it. The tab draws in the app's theme (`core/theme_dynamic.THEME`). Last row per floor and line
wins. primesieve rows say how they were measured: `primesieve Atlas` (wrapper, conversion
into Atlas windows in its time), `primesieve count` and `primesieve print` (the program); the
Pseudosquares Prime Sieve program's are `PSS count` and `PSS print`. A native count sieves the range and counts the bits, the work of an engine's sieve phase:
it is on the sieve charts, its seconds per window over 10^7-number windows. A native print
sieves and outputs every prime with no split between the two, a whole run: it is on the whole-run
chart. Both log the program's peak RAM and write no Atlas windows: they are on RAM per run, not per
window. No static primesieve reference is kept (a figure from another range length misleads:
primesieve's ~0.7 s setup at floor 19 dominates a short range); PARI/GP stays on the sieve chart.
The run table (`table_columns.py`) is one column set for the tab's tree, the CSV export and the
HTML and PDF tables, the most used for analysis on the left: engine (the legend's name with the
build commit), sieve n/s (the sieve chart's phase value), run n/s (`loop_numbers_per_second`, the
whole-run chart's value; numbers / `total_seconds` for a row without it), run n/s without the
verification after a pt1 run (the P line's value) and the speed it costs (that speed less run
n/s; blank for other rows), time (session, else the
run's), s/window (session, else the run's), numbers (`10^10`), windows (`1000 (0-999)`); purpose,
status (blank = completed), threads (`2x24 thr, write 4`), computer (below), CPU before and
CPU during (`cpu_busy_before_pct`, `cpu_busy_during_pct`, shown with `%`); the phases (sieve, sieve with startup,
write, write MB/s, verify: `proof_seconds` when the row has one, else `verify_seconds`, peak
RAM); the results (primes, pi(L), L). Write MB/s is `bytes_written` / `write_seconds`; a run that
wrote no bytes (a count-only run still logs its write phase's time) has none, in the table, the CSV
and on the write chart; from 0.1 MB/s up it has one decimal, below it two significant digits. A log column that
repeats a shown one under another name or is a quotient of two (`write_files`, `run_purpose`,
`kind`, `engine_version`, `instance_of_n`, `write_threads`, `target_idx_*`,
`avg_primes_per_window`, `primes_per_second`, `bytes_written`, `sieve_count_basis`,
`proof_seconds`) and
`base_gen_seconds` (hundredths of a second) stay in the log only. The tree groups runs by floor and
names each by its timestamp, with a summary row of the s/window column; a selected row scrolls to
the top, under the headings, the last rows too (`StripedTreeview.scroll_to_top()` adds blank pad
rows after the last row); the reports add floor and
run in front and split the columns into four tables (engine and speed; run; phases; results), each
led by floor, run and engine. Headers are translated in the tree and the reports; the CSV header
is the column keys and its values are raw (no thousands separators). A value the run lacks shows a
dash (`table_cells.MISSING`, "-" in the PDF) and is empty in the CSV. The tree's headings are a WrappedHeading
(`benchmark_table_layout.py`): a heading wraps onto two lines, and after every table build each
column is as wide as its widest value among the kept runs (floor summaries included) or its
heading on two lines, whichever is wider; #0 fits the floor and run labels at their indent. The
tree's first column is a
copy box per floor and run (`benchmark_table_copy.py`): a run's box ticks that run, a floor's box
every run the filter keeps on it, open or not (PARTIAL when some are ticked); a click or Space on
it neither selects nor scrolls the row, so runs of several floors can be collected; the column's
heading is the same box for every run the filter keeps. The ticks
are a set of row ids of one table build, cleared by a rebuild (reload, filter change). Ctrl+C
copies the ticked runs as a Markdown table, Ctrl+Shift+C as tab-separated values
(`table_copy.py`), then clears the ticks; with none ticked it copies the selection (a selected
floor or its summary row = every run the filter keeps on it). Both use the export columns, each
run once in table order: shown values padded to one width per column in Markdown (readable where
a chat does not render it), raw values in TSV; a column no copied run has a value in is left
out. The row above the tree (page navigation, then this hint, a `FlowRow` that wraps its groups
in a narrow window, like the controls above the charts) names both keys; its InfoTip says how the
copy is made and formatted. A writing row from before
`write_threads` reads `write ?`. Each point names the range it was measured on (`@ 10^11`,
`line_names.width_label()`); on the floor axis a chart can set points of different widths side by
side, and `mixed_width_floors()` lists those floors: the tab shows them under the chart, the PDF
next to the page heading.

Points (`chart_points.py`, `benchmark_points.py`): the runs on the same line and x form a group and
the chart's point choice picks its point -- the last run in log order (default), the lowest or the
highest value of that chart (ties to the later run), the run selected in the tab's table
(`SELECTED`: the selected run's group shows it, the others their last run), or every run (`ALL`:
each its own point in log order, repeated runs one above the other, a point's note joining the
widths of its x). The choice is per chart (whole run, sieve, RAM); the selected run is one for all
three charts: clicking a run in the table switches every chart to `SELECTED` (one on `ALL` keeps
it) and rings the points from that run (`selected_marks()`), since the table sits below the
charts, and remembers each chart's choice from before; a right-click in the table clears the
selection and puts every chart still on `SELECTED` back on that choice. A chart's right-click menu
starts with its five point choices (the current one ticked, `SELECTED` only with a selected run),
then "Hide/Show left-axis lines (circles)" and "... right-axis lines (squares)", a point's
pins and the resets; the Filter window sets the choices too. A chart's hidden set holds three
independent layers, each click flipping one key (`chart_series.toggle_keys()`): the chart's
axes (`(axis, "*")`, `axis_key()`, from the menu; it covers a line that appears later, from a
new run or a wider filter), a run whole (`("run", name)`, `run_key()`, the legend name) and a
run's line on one axis (`(axis, name)`, `line_key()`, the legend marker). A line is drawn when
no layer hides it (`is_hidden()`), so each layer comes back as it was left. A marker is
filled while its run keeps that line and dim while the line is not drawn. The filter, the sieve measure, the x axis, the point choices and the hidden lines are
kept across restarts as one value in the remembered-fields store (`view_store.py`; a chart on
`SELECTED` is kept as its choice from before, the selected run is not kept; a filter value the log
no longer holds is dropped at reload); the pins and the zoom are kept for the session. The x axis is one for all
charts: the floor (a line per engine build and threads), or log10 of the run's width
(`numbers_processed`; a line per engine build, threads and floor, "v7.1, 24 thr @ f28", the floors
of one engine in shades of its hue, `chart_points.shade()`, dashes staying for the references). On
the width axis a run without a known width has no point and the note under the chart counts those
runs; the mixed-width note is a floor-axis note. Changing the axis shows the whole charts (the zoom
of one axis means nothing on the other); y pins stay. In the table up/down move between runs and
left/right turn the floor's page, selecting its first run, and make that floor the one the page
nav turns. The floors are a `core/pager.FloorPages` (one page of runs under the floor's stats
row; closing a floor drops its rows). The Filter window sets the axis and the
choices; its summary and the PDF subtitle name them when not the defaults; every export follows
them.

The charts zoom like a picture (`chart_view.py`, `chart_zoom_controls.py`): unzoomed, a chart
shows all of itself, the furthest zoom out; the wheel zooms the part under the pointer on both
axes, a left drag moves the visible part, a double or middle click shows the whole charts. Zoom
goes in notches (`chart_view.zoom_step()`): a level counts them from the whole chart (0) to 18,
and the width is the whole chart's times 0.8 per level, so a notch out undoes a notch in exactly
and as many notches out as in are the whole chart again. The floor axis is shared: one floor
range for the three charts, zoomed from the floors of the chart zoomed first; the floors of all
their points (references included while on) bound its panning. Each chart has its own y view
and level, fractions of its full y scale (pins included), on both of its axes
(`YScale.zoomed()`). Lines run on to the plot edges and are cut there (`clip_polyline()` with x
bounds), so a part between two logged floors shows the line passing through; points outside it
are not drawn, a zoomed floor axis ticks the whole floors in view, and the mixed-width notes
count only the floors in it. A drag can move the view past the data until its far edge reaches
the opposite edge (the last floor at the left edge, the first at the right; the highest value at
the bottom edge, the lowest at the top, `chart_view.data_fracs()` -- a linear scale starts at
zero, and the part below the data is empty), so any part can be centred and the data never leaves
the view on either axis. The canvas bindings return "break", so the wheel over a chart does not
scroll the page. A point's tooltip (`chart_hover.py`) lists every point drawn on the same spot,
so a right-axis square lying on another line's circle can still be read: one line each in its
color, ● left axis, ■ right axis, with the exact value; a linear axis' ticks from a million up
are short (`number_format.compact()`: `1,18 G`), in the tab and its chart windows alike, and its
pads are measured from those texts. "Open in new window" above each chart
(`benchmark_chart_windows.py`) opens a resizable window with a second canvas of that chart, raised
instead of doubled on another click; `_draw_chart()` draws both canvases with one state, so zoom,
legend toggles, pins, filter and toggles act on both, and zooming in the window zooms the tab.

The Filter window picks the runs the charts compare (`chart_filter.py`): each dimension -- run
purpose (benchmark or storage, `benchmark_log_schema.row_purpose()`, shown translated), engine
build, sieve threads, write threads, range width -- lists an All checkbox and its values from the
log, all clickable at once. A dimension is at All until a value is clicked: that value alone is
kept, further clicks add or remove values, removing the last one or clicking All goes back to All
(`toggle_value()`, `select_all()`): All or single values, never All minus some. A run stays when
its value is selected in every filtered dimension; the kept runs are then reduced to one point
per line and x (see Points), so one width compares every engine on that width. The floor dimension
lists the floors of the log ("28"), so floors 27-29 alone compare on the width axis.
The computer dimension's values are `computer_names.filter_label()`: the CPU, the RAM and the
machine_id's start (`Ryzen 9 5900X · 64.0 GiB DDR4-3600 (3f9a0c)`), so a RAM change on one
computer is a value of its own; the id alone for an id without an entry.
The choices scroll (a `ScrollablePage`) once they do not fit the window's height; Clear and
Close stay under them at any height, and the window opens within the screen.
Changes apply at once;
the summary next to the Filter button and the PDF subtitle name the selection; the PDF tables
and the tab's table list the kept runs (a floor with none is left out; nothing kept shows one
explanatory row), rebuilt on every change. Session only, like the other chart toggles.

Its "Sieve measure" radio (`sieve_measure.py`, with an info tip) sets what the sieve chart and the
PDF's sieve page measure: the engine's sieve phase (`sieve_seconds`, default), the sieve with
startup overhead (`sieve_wall_seconds`), or the overhead alone (the sieve speed the startup
takes: phase n/s minus wall n/s, and on the second axis that as % of the phase n/s). A row
without the time a measure needs has no point on it. A native count (primesieve, Pseudosquares;
`line_names.NATIVE_COUNT_ENGINES`) is timed as one whole process, primesieve's ~0.7 s setup at
floor 19 included: the same time is its point under the
engine phase and the sieve with startup, and it has no point under the overhead (no split
between setup and sieve to measure from outside). PARI/GP references go with those two
measures too. A change clears the chart's y pins; the summary and the PDF subtitle name a measure other than the default, the PDF
sieve page heading always names it.

Reports: `report_chart_pages()` lists the report's charts (one metric each: the whole run, the
sieve in the chosen measure when there is sieve data or the references are on, RAM when a row
measured it), and every format draws them with the tab's view: the runs the Filter window keeps
(charts and tables), the sieve measure, toggles, hidden lines, pins and the zoom. `chart_pdf.chart_ops()` lays a chart out once and
draws through a backend, PDF content ops or SVG elements (`chart_svg.py`, y flipped, Unicode text),
so the PDF and SVG/HTML charts match. A report holds what the tab shows: a chart that shows no
line is left out (`report_drawn_pages()`: no points of the kept runs, or every line hidden in the
tab -- its axis, its runs or each line; the references count when they are on), with no "no data"
box, and so is a page left without a chart, heading included. In the PDF the other chart of its
page takes the whole page; with no chart left the title and subtitle lead the first table's page,
the HTML has no chart section and no chart link, and an SVG export raises `NothingToExport`
(the tab checks `report_export.has_charts()` first and says there is nothing to save). Value
labels and linear
ticks from a million up are short (`number_format.compact()`: `1,18 G`); an SVG/HTML point's
`<title>` holds the exact value, the tables always do. The HTML page and the snippet hold, under
the subtitle, a navigation bar (charts, each table, Computers; only the sections the page holds),
the charts inline and the run table's four tables (`table_columns.report_tables()` of the kept
runs: no column no run has a value in, never the floor, the run or the engine; no table left with
those alone), each table and the Computers section a `<details>` closed by default with its title
in the `<summary>`, every cell escaped and a missing one marked `pa-none`; every id starts with
`pa-`. The PDF leaves out the same columns and tables; the CSV keeps every column. The snippet is one
`<div class="primeatlas-benchmark">` whose style rules are all scoped to that class; like the PDF,
the HTML names the filter under the title, the sieve measure over the sieve charts and the floors of
mixed widths over a page's charts (`report_mixed_note()`). CSV writes the kept runs in the run
table's columns (`table_columns.EXPORT_COLUMNS`) and, beside them, `<name>_computers.csv`: one
line per entry of each computer of those runs (`computer_table.computers_csv()`).

Computer: on reload the tab reads the storage's `benchmark_machines.json` (`core/machines_file.py`;
a missing or broken file reads as no entries) and `computer_names.annotate()` gives every row the
entry valid at its run time (`_computer_entry`, not a log column). The run table's computer cell is
the short CPU name and the id's first 6 characters (`Ryzen 9 5900X (3f9a0c)`), the id alone
without an entry or a CPU name, blank without `machine_id`; the CSV writes the same text. The hand
cursor marks the cell of a run with a `machine_id`; a click opens the Computer window
(`computer_cell.py`, `computer_window.py`, read-only, the file read at the click): a column per
entry of the history headed by its `since`, a row per field, or a line saying the file has no data
of that id. One window at a time; another computer's cell shows that one instead. The HTML page and
snippet make the cell a link to a "Computers" section after the tables, a table per computer of
the kept runs under its anchor (`pa-` + `computer_table.anchor()`; no section when no kept run has a
computer); the PDF does the same with link
annotations to named destinations (`pdf_writer.Link`, `pdf_writer.Anchor`, `computer_pdf.py`), a
computer that does not fit the rest of a page starting the next one. The time model still matches
runs by `machine_id` (`generation/time_model.py`).

The HTML page and snippet are interactive (`report_html.py`, `report_js/`, ADR 0007, 0008). They
carry the runs the tab's filter keeps (All everywhere exports the whole log): per run its floor and
filter values (with the tab's labels), and per chart the records of `benchmark_line_records()`
(run, line, floor, value, width, log10 of the width); the tables list those runs. The script
repeats the reduction in the browser -- the runs its filter keeps, then one point per line and x
by the chart's point choice -- and redraws with a port of `chart_ops()`; it starts from the tab's
view (log scale, references, pins, zoom, x axis, point choices, the selected run) with its own
filter at All. A line hidden in the tab is not in its data at all (on the width axis only the
hidden floor), nor are the references when the tab has them off; the legend toggles the lines it
got. A chart shows while its filter leaves it a point (`shownCharts()`; lines clicked off in its
legend still count, so the legend stays) and hides, heading too, while it leaves none; a page with
no chart builds only its filter (`controlsHtml()`). It has its own x axis and point choice
selectors (`width_lines` names and shades the width-axis lines as the tab does).
Its filter also hides the rows of the runs it drops and then a table column none of the shown
runs has a value in (`emptyColumns()`), a table left with its key columns alone and that table's
link in the navigation bar; they come back with the runs. A link to an anchor inside a closed
section opens it.
The page has the Filter window's dimensions, clicked like the tab's
(All or single values, `toggleValue()`/`selectAll()`), log scale and reference toggles, "All runs" and
"All floors", a chart text size (100-200 %, the chart drawn on a canvas 1/k as large and shown at
its usual width), legend toggles per chart and the tab's zoom gestures over all charts at once,
taken only over a chart's picture (the wheel beside it scrolls the page); the
headings and the subtitle follow, and the tables hide the rows of dropped runs. The sieve measure,
pins and the set of pages stay as exported. Without scripts the page shows the tab's view as
exported (the Python SVG, the kept rows).

The script lives in parts by function in `report_js/`: `report_format.js` (number notation and
labels), `report_scale.js` (`YScale`, line clipping), `report_svg.js` (the `chart_ops()` port),
`report_runs.js` (page filter, reduction), `report_view.js` (zoom, pan), `report_controls.js`
(the controls' HTML), `report_page.js` (`Report`: redraw, tables, gestures) and
`report_main.js` (exports for node, page
start). `report_html.chart_source()` joins them in `SCRIPT_PARTS` order inside one function
wrapper with `"use strict"`, so they share one scope and add no globals; `report_main.js` comes
last so every value it reaches is set. A part missing on disk fails the export.

## Parameters and texts

Texts `bench.*`, `pdf.*`.

## Kept data

None of its own.

## Specs and tests

`test_benchmark_tab`, `test_benchmark_table_columns`, `test_tree_scroll_to_top`, `test_benchmark_point_menu`, `test_benchmark_view_state`, `test_benchmark_table_copy`, `test_benchmark_table_layout`, `test_benchmark_chart_series`, `test_benchmark_report_export`,
`test_benchmark_report_html` (the script through node), `test_benchmark_chart_zoom`, `test_benchmark_tab_ticks`,
`test_benchmark_chart_windows`, `test_benchmark_chart_canvas`,
`test_benchmark_actual_range`,
`test_benchmark_run_status`, `test_benchmark_main_compatibility`, `test_benchmark_log_schema`,
`test_benchmark_line_names`, `test_benchmark_auto_reload`, `test_benchmark_filter`,
`test_benchmark_computers`, `test_field_refusal_tools_app` (Go refuses a red page),
`test_benchmark_sieve_measure`, `test_benchmark_proof_rows`, `test_open_path` (Folder, saved dialog), `test_orchestrator_verify_after_run`; `test_orchestrator_sieve_wall`
(prime-sieve).

## Known gaps

- A fourth chart needs the three redraw methods of `benchmark_tab.py` folded into one chart
  table first.
- The chart layout exists twice, `chart_pdf.chart_ops()` and its port in `report_js/report_svg.js`; the
  parity test in `test_benchmark_report_html` holds them together (ADR 0007).
- Primesieve and cudasieve rows log no RAM, so they have no RAM points.
