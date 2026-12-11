# PrimeAtlas

A desktop application for generating, browsing, and searching large-scale prime number
and prime-constellation (k-tuple) data -- plus standalone primality/factorization tools
and a constellation-pattern calculator that work independently of anything already
generated. The GUI runs natively on Windows (tkinter); the generation pipeline it drives
runs under WSL, backed by `libprimesieve` and a set of custom C sieve engines
(interchangeable engine generations v3 to v7 and pt1, v7 by default -- see "Architecture"
below).

Measured throughput, RAM and disk use of engines v4.1 and v5, the cost model and
comparisons with primesieve and PARI/GP are in `BENCHMARK.md`.

## Features

- **Prime numbers** -- an inner notebook of three sub-tabs:
  - **Storage** -- browse generated data floor by floor (a digit-count
    range, floor `N` = `[10^N, 10^(N+1))`) and file by file, with per-floor and
    per-file prime counts, on-disk size, generation time, a paginated preview, and
    direct search for a specific value. A background worker computes floor totals
    (count + disk size) incrementally, so re-checking an already-scanned floor after
    a small change is cheap rather than a full rescan. Only lists floors that
    actually hold prime-window data -- a floor whose only leftover is
    `prime_sieve_v4.py`'s sieving-prime-count cache is hidden here (though the cache
    itself is kept on disk for reuse if the floor is generated later).
  - **primesieve** (calculator) -- four standalone libprimesieve queries (count
    primes in a range, nth prime, next/previous prime) that don't touch anything
    already in storage -- no floor, no generated data involved -- run over WSL via a
    one-shot script (`prime_sieve/primesieve_query.py`).
  - **Primality tests** -- primality testing (Miller-Rabin, Fermat, Solovay-
    Strassen; pure Python, no WSL round trip) and factorization (trial division +
    Pollard's rho by default, or `sympy.factorint()` instead when installed -- see
    Settings below) for a number of up to 2000 digits, with the factor list shown in a
    copyable field. Both run in a child process stopped at a time limit (default 60 s)
    or by Stop, showing what was found by then.
- **Constellations** -- an inner notebook of four sub-tabs:
  - **Storage** -- browse detected k-tuple patterns floor by floor, with hit counts,
    offset/record metadata, a paginated preview that reconstructs each hit's full
    tuple, and a search that reports whether a given number participates in any
    recorded constellation. Only lists floors where the constellation finder has
    actually recorded at least one hit, not every floor that happens to have prime
    data. The finder also checks for patterns straddling a floor boundary (base on
    one floor, tail past `10^(N+1)` into the next) -- not just patterns spanning a
    window boundary within the same floor -- recording any such hit under the
    lower floor. A floor whose neighbor has no data yet at scan time is left
    unresolved (with an informational note, not silent skipping) and self-heals the
    next time it's scanned once that neighbor exists.
  - **Constellation calculator** -- pick a k-tuple pattern from the catalog (k, then
    variant), enter a floor and an offset, and instantly compute every number the
    pattern implies -- pure arithmetic, no file I/O, so it is instant even for a huge
    floor. Its Search button reuses the Storage sub-tab's own search machinery
    against the selected number: it covers both "the prime window isn't generated
    yet" and "the constellation finder never scanned this specific pattern on this
    floor" (proactively, even when the floor already has hits for some *other*
    pattern), offers to generate whichever is missing, and once the number is found,
    jumps the Storage view straight to that exact hit instead of leaving it to be
    located by hand.
  - **Records table** -- a pzktupel.de-style table (exp x pattern-variant) of the
    smallest offset found so far per floor, scanned from *this project's own*
    storage, not pzktupel.de itself; an optional floor-range filter keeps the table
    focused instead of dumping every floor in a large database. Double-clicking a
    cell shows the full list of every individual hit behind it (not just the
    smallest), and double-clicking one of those jumps straight to it in the Storage
    sub-tab. PDF/CSV export covers every individual hit for the currently displayed
    floor range, not just the compact per-cell summary.
  - **Density** -- for a chosen k (and an optional floor range), the hits of each
    variant next to the Hardy-Littlewood prediction `C * integral dt / (ln t)^k`, both
    over exactly the spans the constellation finder has scanned (its done windows;
    hits the targeted k-tuple sieve wrote outside them are left out). A row per floor
    and variant gives the scanned width, hits, prediction, their ratio and the
    deviation in Poisson standard deviations, plus a sum row per floor when k has
    several variants; a chart shows the ratio per floor, with +-1/sqrt(prediction)
    bars, for the row selected in the table. The scan runs in the background with a
    Stop button.
- **Generation** -- two ways to launch the sieve/orchestrator pipeline and the
  constellation finder over WSL, both with live streamed output (stackable across
  runs, detachable into its own window) and a stop control:
  - **Quick generation** -- six simple modes (Floor only, Range from/to,
    Exploration, primesieve, cudasieve, Hybrid) that translate a plain request into the
    right low-level parameters, check what is already on disk first, and report "already in
    storage" instead of launching a redundant run. An "Auto" button estimates a safe window
    count from the WSL environment's available RAM (see "Window count, throughput, and RAM"
    below). See "The primesieve mode", "The cudasieve mode", and "The Hybrid mode" below for
    how the fourth, fifth, and sixth modes differ from the first three -- cudasieve is an
    optional, opt-in GPU engine, hidden behind its own installer (Settings > Updates)
    and requiring an Nvidia GPU; Hybrid is a deliberately narrow, single-window
    experimental engine, not a general-purpose replacement for the other five.
    Exploration mode's own Floor field auto-continues from whichever
    floor currently holds the deepest generated data (leave it blank, or use its
    dedicated Auto button) instead of requiring a manually-typed floor every time, and
    rolls forward into floor 7+ once the fixed floors-0-6 batch is complete, rather
    than reporting "already in storage" and getting stuck there. Its shared progress
    bar reflects the WHOLE multi-iteration run (iterations x windows), not just
    whichever single iteration currently happens to be in flight. "Windows in
    storage" figures shown throughout Quick generation are the real, on-disk file
    count, not a continuation-position number -- the two only coincide on a
    gap-free floor, and can diverge once a floor has interior gaps (see below).
    Floor mode also accepts an explicit starting point, dispatched directly
    (ceiling-aware: primesieve mode when the requested range fits under
    libprimesieve's own uint64 limit, the orchestrator otherwise) rather than always
    continuing from the end of what already exists -- Width acts as a hard cap on
    how many windows that single launch can cover, never rounded upward past it. An
    off-by-default "Fill gaps first" checkbox, shared by Floor and
    Exploration mode, fills a floor's first interior gap (if one exists) instead of
    continuing from its highest file -- checked on every floor Exploration mode
    rolls forward past, not just the one it starts on, so a floor nobody has
    personally visited yet (e.g. one a search or the Goldbach tab's "generate
    missing range" offer wrote into directly) doesn't get silently skipped over
    while still holding a real gap.
  - **Low-level form** -- exposes every CLI parameter of the orchestrator and
    constellation finder directly (workers, batch size, window count, window width,
    sieving-prime count diagnostic, off by default: before a run that counts it from
    zero on its floor -- the floor's first count, or a run below its cached L -- a
    notice gives the estimated time and offers to leave it off) for full manual control; the Benchmark checkbox
    next to Generate (measure without writing into the storage) applies to it too.
    "workers", like every thread count of the app (Verify Threads, Pseudosquares
    Threads, the engines' write threads), is a threads field: Max or 1..the CPU count
    INSIDE WSL (`nproc`, not the native Windows host's own count, since WSL2 can be
    configured with fewer visible CPUs than the host), Max shown with that count,
    "Max (8)"; a larger number becomes Max, since more workers than CPUs add
    scheduling overhead without any real parallelism gain.
  - **Targeted k-tuple sieve** -- a third launcher, complementary to the
    constellation finder above rather than a replacement for it: instead of pattern-
    matching against windows `prime_sieve` has already fully sieved (every prime in
    the window, via libprimesieve), this builds a small explicit residue wheel (CRT
    over a handful of small primes) for a chosen pattern's own offsets, strides
    directly to the positions that survive it -- skipping the overwhelming majority
    without ever touching them -- filters further via incremental trial division,
    and only primality-tests the tiny remainder (Miller-Rabin). This makes hunting a
    single sparse pattern (e.g. a 15-tuple, whose singular-series density is on the
    order of `1e-21` per integer at floor 25) across scattered window locations deep
    in a wide floor tractable, where fully sieving a wide enough span for the
    ordinary constellation finder to find the same thing would take centuries even
    at this project's own measured floor-25 sieve throughput -- the bottleneck there
    isn't the per-window sieve cost (genuinely cheap on its own), it's that there
    are simply too many windows to visit at all. The pattern picker reuses the same
    k-then-variant catalog cascade as the Constellation calculator. Five location
    strategies choose the (by default 1000) window locations one batch scans. Three
    of them -- even, concentrated, manual (step) -- share one linear checkpointed
    mechanism (n windows, `step` apart, starting from wherever the LAST batch for
    this exact floor+pattern left off, persisted in its own `KTUPLE_CHECKPOINT_*.txt`
    file next to that pattern's hit file), differing only in how `step` itself is
    picked: even uses the window width (dense, contiguous), concentrated auto-sizes
    it from the pattern's own Hardy-Littlewood density so the batch's expected hit
    count is roughly 1 (editable, or an explicit fragment width/step can be given
    instead), and manual (step) takes a caller-given step directly. Digit sweep is a
    fourth, also checkpointed, strategy but with its own mechanism instead of linear
    striding: it drills through the floor's own digit positions, coarsest (the
    floor's own leading digit) first, so a single batch already samples every
    magnitude neighborhood of the floor at once rather than crawling linearly
    through one -- at each position it nests into ONE committed digit branch
    (pass 0's default: "1") before drilling into the next, finer position, mirroring a manual
    worked example (10000, 20000, ..., 90000, then 11000, 12000, ..., 19000, then
    11100, 11200, ..., within the "1"/"11" branches); any window budget left over
    after one sample per digit value at a position is spent as a contiguous block
    right at that digit's own offset, densifying rather than widening coverage
    there. Its anchor never shifts by a raw offset the way the other three do (a raw
    offset would corrupt the digit alignment -- a leftover nonzero digit at a swept position
    would add on top of that position's own 0..9 sweep and overflow past a single
    digit); instead, between batches (Auto, or repeated Run clicks) a pass counter
    increments by one each time, and every drilled position derives its OWN
    committed digit from it via a distinct small-prime step per position, so
    different positions advance at different rates and the explored path looks
    scrambled/varied (e.g. "53254553452543") rather than a single repeated digit --
    pass 0 still reproduces the manual worked example exactly (every position
    commits to "1"). Each batch still drills a genuinely different, previously only
    shallowly-sampled path all the way down from a permanently clean starting point,
    spanning the floor's full magnitude range every single batch. The starting pass
    (default 0) is only used the first time, before any checkpoint exists -- an
    Advanced field lets it be overridden for a fresh start. Because n_locations is
    shared across all five strategies, the default (1000) leaves each individual digit branch only a
    few windows deep for digit_sweep specifically -- an Auto button next to the
    field computes a floor-and-window_m-aware recommendation (enough windows for
    every branch at every position to get roughly 40 windows of depth) without
    disturbing the field's default for the other four strategies. The fifth
    strategy, manual (list), is a one-off explicit offset list with
    no checkpoint, for precisely-chosen positions a fixed step can't express. A
    plain Run scans exactly one batch and updates the
    checkpoint, so clicking Run again continues rather than re-scanning; the Auto
    button instead keeps the same WSL process scanning batch after batch,
    checkpointing after each, until a confirmed hit, Stop, or the floor is exhausted
    -- a "Reset checkpoint" checkbox restarts from the Fragment-start field instead
    of continuing. Confirmed hits below the constellation finder's exhaustive
    frontier are written into the exact same per-`(k, variant)` hit file the
    constellation finder itself writes to, so the Constellations tab reads them like
    any other hit; hits beyond that frontier go to a
    `PROVISIONAL_HITS_*` log until the exhaustive scan reaches them. This mode never touches the
    constellation finder's own `CHECKPOINT.txt` -- its own checkpoint is a completely
    separate file, since these locations are not tied to any pre-existing prime
    window at all (see `ktuple_sieve_v2_2.py`'s own module docstring).
- **Visualization** -- a seventh top-level tab (between Generation and Benchmark)
  holding one sub-tab per visualization. Its **Rings** sub-tab opens an interactive,
  GPU-rendered view of prime rings around a chosen `n`, fed from whatever is already in
  storage. See "Ring visualization" below for what it shows and how it's launched. Its
  **Tree** sub-tab has two visualization modes, both computed without storage: the prime
  tree (real `n` or multiples axis, see "Prime tree" below) and the assembly animation,
  how each level of the wheel is built from the previous one by copying (see "Assembly
  animation" below). Its **Sphere** sub-tab shows the first K primes as rings on a sphere
  through one common node, where the divisors of N meet, and in its fibers mode as a pencil
  of orbits joined by resonance or lineage fibers (see "Prime sphere" below).
- **Benchmark** -- two charts by floor depth, a full benchmark log table, and one-click
  PDF export covering both charts. The first chart shows the whole run (sieve + write):
  numbers per second, derived from the actual count of integers swept per floor rather
  than a window-count approximation (so a mode like Hybrid, whose swept range is normally
  far smaller than one full window, still plots accurately), with write speed (MB/s) on
  the right axis. The second chart shows the sieve phase alone: sieve numbers per second,
  with sieve seconds per window on the right axis, for engines that report phase timing
  (v4.1, v5; see `prime_sieve_v4_1.py` under "Architecture" below). Each engine gets its
  own line in its own color on both axes (left axis: circles, right axis: squares), and
  every point names its engine. Two toggles add reference points of well-known tools to
  the sieve chart (PARI/GP `forprime` and its sieving patch, primesieve: they sieve or
  iterate in memory and write nothing; published results plus one own measurement, each
  with its source) and a log10 y-axis fitted to the data range. The legend switches each
  line on its own (circle: left-axis line, square: right-axis line, name: both), and the
  axes refit to the lines left. A right-click on a legend entry sets the color of that
  engine's lines (every chart; remembered between sessions, per theme) or brings the
  default back. Each theme has its own default palette, readable on its background; the
  exports have a white background and use the light theme's colors. A right-click on a point pins its value as that axis'
  maximum or minimum (the axis title then says "pinned"), so floors far below another
  floor's peak can be compared without being flattened: lines are cut at the pinned edge
  and points beyond it are not drawn, and each axis of each chart is pinned and reset on
  its own; pins last for the session, through the toggles and Refresh. The PDF export
  follows the toggles, the hidden lines and the pins. In the PDF each metric gets its
  own chart (two per page) and value labels never overlap: each line's last point is
  always labelled, other labels are left out where there is no free room. The log follows
  in four tables, one question each -- runs (range and status), throughput, phases and
  resources, sieve results -- each starting with the run timestamp, floor and engine,
  every cell in full (headers wrap at "_"); a log column none of them names goes to a
  final "other columns" table. The progress bar shown during a generation
  run models the whole pipeline as a sequence of steps (prep, then each sieve batch,
  then done) rather than only moving during the sieve phase and sitting empty through prep.
- **Research** -- an inner notebook of six sub-tabs, grouped by shared
  question shape rather than by conjecture name:
  - **Goldbach** -- checks the strong-Goldbach window property for a chosen `n`:
    whether every even number in `[4, Pmax+2]` (`Pmax` = largest prime `<= n`)
    decomposes into two primes both `<= Pmax` -- exactly the window the project's own
    Lean formalization (`additiveSelfContained_of_hasGoldbachRep`, linked directly
    from this tab) proves unconditionally. "Check window" runs a fresh, from-scratch
    check (touch-once: stop at the first witness per `n`, with a full pair drill-down
    in all-combinations mode); "Visualize" instead opens a persistent diagram
    window that reads primes from the already-generated storage rather than
    re-sieving, with an `od`/`do` range to scan only part of a large window (`do`
    doubles as the window-defining `n`), a live progress bar (both in the main window
    and inside the visualization window itself, for fullscreen use), an offer to
    generate any missing storage range on the spot, and a "Decompose number" exhaustive
    decomposition checker for one specific number against the shown window's base.
  - **Square intervals** -- checks whether `[a(n), b(n)]`
    contains at least a required number of primes, for every `n` in a range: Legendre
    (`[n^2, (n+1)^2]`) and Oppermann (`[n^2, n^2+n]` and `[n^2+n, (n+1)^2]`, each half
    checked independently) both default to "at least 1"; Brocard (`[p_n^2, p_(n+1)^2]`,
    prime-indexed) defaults to "at least 4" -- the conjecture's own real threshold, not
    merely ">= 1". A fourth, custom preset takes any typed `a(n)`/`b(n)` formula pair.
  - **Prime-generating polynomials** -- reports how many of
    `f(n)`'s values are prime over a range, for Landau's `n^2+1` (his still-open 4th
    problem), Euler's famous `n^2+n+41` (prime for `n=0..39`), or a typed custom
    formula. Unlike Square intervals' pass/fail verdict, this is a plain prime-count/
    density measurement -- "infinitely many primes of this form" is a statement about
    an infinite tail no finite range can confirm or refute.
  - **Gaps** -- raw consecutive-prime gaps `g_n = p_(n+1) - p_n`, plus a
    selectable overlay: Andrica (`sqrt(p_(n+1)) - sqrt(p_n) < 1`) and Firoozbakht
    (`p_(n+1)^(1/(n+1)) < p_n^(1/n)`) are still-open per-`n` inequalities with their own
    covered/counterexamples verdict; Cramer (`gap / (ln p_n)^2`) is instead an
    asymptotic (limsup) statement, so that overlay reports the ratio itself (and its
    largest value in range) rather than a pass/fail verdict.
  - **pi(x) approximations** -- compares the real prime-counting
    function against two classical analytic approximations at a set of checkpoints:
    li(x) (the logarithmic integral, via this project's own pure-Python exponential-
    integral power series -- no scipy/mpmath dependency) and Riemann's R(x) (a
    substantially closer approximation, via a convergent Gram series). A purely
    measurement-quality comparison, with no verdict at all.

  Every sub-tab past Goldbach shares the same data-source toggle -- a fresh in-memory
  sieve, or a read from the already-generated storage (can report a specific missing
  floor) -- plus pagination and CSV export of the currently displayed page. pi(x)
  approximations additionally offers a third source, **primecount** (Kim Walisch's
  independent combinatorial prime-counting library, see "The primecount data source"
  below) for EXACT counts at x far beyond what any sieve-based source could reach.
- **Settings** -- laid out as four vertically-scrollable sub-tabs (backup + restore +
  delete together run taller than a non-maximized window, so each sub-tab scrolls
  independently):
  - **General** -- language switch, light/dark theme switch, and storage-location
    configuration. Saving a language or theme change automatically relaunches the app
    (`primeatlas/app_restart.py`, `os.execv()` in-place process replacement -- exactly
    one PrimeAtlas process exists at any instant, never a manual close-and-reopen) --
    unless a background job (a Generation-tab pipeline/constellation-finder/k-tuple run,
    or this tab's own restore/full-backup/storage-merge job) is currently running, in
    which case it warns instead of restarting, so the change is not silently lost the
    next time the app happens to close.
  - **Backup** -- backup create/list/delete, restore (manifest-based drift detection
    against what is actually on disk, then a checkpointed, pausable/resumable/
    cancellable regeneration job -- see "Restore" below for ordering and engine
    choice; manifests also cover the totals/sieving caches, see "Backup manifest
    contents"), an incomplete-restores list with its own resume/delete, per-floor delete
    (clears one chosen floor's primes and constellations together, or only that
    floor's constellations while leaving its primes untouched -- for a clean
    constellation-finder re-run without regenerating prime data), and a
    whole-database delete. "Delete benchmarks" clears every row of
    benchmark_log.csv alone (floors stay), for a fresh benchmark history. Two further sections cover moving real data (not just a
    manifest) between locations -- see "Full-data backup" and "Integrating an
    external storage" below.
  - **Updates** -- a library installer for `sympy` (used by the Primality tests
    sub-tab's factorization when present) and `imageio-ffmpeg` (the video export's
    ffmpeg) that runs natively on Windows via `pip`, not through WSL -- checks whether
    each is already importable and installs it on request, as `requirements.txt` writes
    it, with the install's own live output shown in place. Both are in
    `requirements.txt`, so the installer and the startup check already install them;
    these buttons are the way back after a declined or failed install. Two
    further optional-component sections follow the same on-demand-install idea over
    WSL instead of `pip`: **primecount** (status check + install button + live log,
    see "The primecount data source" above) and **CUDASieve** (see "The cudasieve
    mode" below, its own consent-gated clone-and-build flow) -- research-specific or
    hardware-specific optional dependencies get an on-demand installer here rather
    than being forced on every install regardless of whether a given user ever touches
    the feature that needs them. Since none of sympy, primecount, primesieve, or
    CUDASieve is authored by this project, an "Open on GitHub"-style button sits next
    to each one's own status/install controls, pointing at that library's real upstream
    repository (primesieve's own attribution button lives on the "WSL environment"
    section instead, since it's installed unconditionally as part of the mandatory
    first-run environment check rather than through its own dedicated section here).
    Also hosts PrimeAtlas's own self-update (`primeatlas/settings/app_update.py`): since the app runs
    directly out of its own git checkout rather than a packaged install, "check for
    update" resolves `origin`'s branch HEAD via the GitHub REST API first (no local git
    or network fetch needed for the check itself), falling back to a real `git fetch` +
    local-HEAD-vs-`origin/main` comparison only when the remote isn't a recognizable
    `github.com` remote or the API call fails; "download" fetches and fast-forwards
    (`git merge --ff-only`) -- refused outright (no files touched) if the working tree
    has uncommitted changes or local history has genuinely diverged from `origin`, so an
    in-progress edit is never silently clobbered. A leftover git lock file from an
    interrupted process (or a momentary hold by another concurrent git invocation) is
    told apart from a real divergence by attempting an OS-verified release (a rename
    that only succeeds if nothing still has the lock file open) and retried
    automatically for close to 30 seconds before surfacing an error, rather than
    leaving the user stuck with a raw git error they have no way to resolve themselves.
    Two checkboxes control the feature overall: auto-check on startup (on by default --
    a background, non-blocking probe a few seconds after launch) and auto-download
    without asking (off by default, since unlike the read-only check this one changes
    files on disk). A manual "Check now" button works independently of the
    auto-check toggle. When a downloaded update needs a restart to take effect, the
    same job-running guard used by the theme/language auto-restart above applies.
  - **Limits** -- one field per Research ceiling (each from 1 to 100 times its
    default), Apply and Restore defaults; applied values take effect on the next run,
    without a restart.

## Search

Searching for a specific number -- from either Storage sub-tab (Prime numbers or
Constellations), or from the Constellation calculator -- distinguishes three outcomes
instead of one generic "not found":

- The window the number would fall in genuinely is not on disk yet -- offers to
  generate just that one window (via a direct, ceiling-aware dispatch -- primesieve
  mode's targeted single-window path when the window falls under libprimesieve's own
  uint64 limit, the orchestrator launched directly at that exact window otherwise --
  never a from-scratch backfill from window 0), then automatically re-runs the same
  search once generation finishes.
- The number is a confirmed prime, but its floor has no recorded constellation hits at
  all -- offers to run the constellation finder for that floor, then re-checks
  participation. The Constellation calculator's own Search additionally checks the
  *specific* pattern it just calculated (not merely "does this floor have any hits for
  anything"), so the offer still appears correctly even on a floor that already has
  hits for some other pattern.
- The window is already on disk and the number still is not found in it -- a
  definitive "this number is composite" message, distinct from the ambiguous
  missing-data case above.

Numeric fields throughout the app (offsets, floor numbers, search boxes) also accept
thousands-grouped input -- spaces or commas, e.g. `23 081 664 151` or
`23,081,664,151` -- as well as plain integers or simple expressions like `10**5+3`,
making it easy to paste a number copied from another source.

Both halves of a search are bounded, not linear in how much is stored: the prime lookup
(`storage.py`'s `find_prime_in_floor`) binary-searches window headers rather than reading
every window, and constellation participation (`constellations.py`'s
`find_constellation_participation`) binary-searches a paged pattern's page HEADERS (cheap,
no full decode) to find the one page a value could be on, then decodes only that page --
never every page of every populated pattern into one in-memory set, which at archive
scale (floor 25's k=2 alone: ~2 billion hits across ~2,000 pages) would stall the search.
A dense pattern is paged once it crosses `hit_paging.PAGE_SIZE`
(constellation_finder_v2.py auto-migrates it there during generation), so an unpaged
pattern is small by construction and is decoded+cached whole.

## Floor semantics

A "floor" is a digit-count range: floor `N` covers `[10^N, 10^(N+1))`. Generation works
in fixed-width windows (10,000,000 numbers by default); how a floor relates to that
window width falls into two regimes:

- **Floors 0-6** are each narrower than one window (floor 6 is only 9,000,000 numbers
  wide), and together span exactly `[1, 10,000,000)` -- one window's worth. Requesting
  any floor in this range generates and completes, in a single pass, every one of
  floors 0-6 that is not already on disk, each written to its own `10p{N}/` folder. A
  floor only partially covered by wherever the batch happens to end is left out
  entirely rather than written half-finished.
- **Floors 7 and up** are each an exact multiple of the window width (floor 7 = 9
  windows, floor 8 = 90 windows, and so on), so a window never straddles a floor
  boundary at this depth. Floor-only and Range requests are capped at the requested
  floor's own last window -- anything beyond that boundary is dropped, not silently
  written under the wrong floor's folder. Exploration mode is the one intentional
  exception: it is meant to march forward indefinitely across many windows without
  that cap, since deep, open-ended continuation is its whole purpose.

## The primesieve mode

Every other engine (Floor only, Range, Exploration -- all three ultimately run
`orchestrator_loop_v2.py` / `prime_sieve_v3.py` or `v4.py`) links a small custom C wrapper
around libprimesieve's *internal* segment-sieving functions, wrapped in this project's own
parallel batching/orchestration machinery (workers, batches, a shared mmap buffer -- see
"Window count, throughput, and RAM" below). **primesieve mode** is different: it calls
libprimesieve's own top-level public C API function, `primesieve_generate_primes()`,
directly -- no custom engine, no batching, no orchestrator in between (see
`prime_sieve/prime_sieve_primesieve.py`). It maps the result onto exactly the same on-disk
format and folder layout as every other engine, so a floor generated through this mode is
indistinguishable, from the rest of the application's point of view, from one generated any
other way.

That mapping is Atlas work inside the measured time: the library fills its array on one
thread, and copying it into Python and encoding the windows slow the run down (floor 19, 10^10
numbers: about 298 M numbers/s, against about 835 M/s for the primesieve program's own
`--print` and 3.4 G/s for its multi-threaded `--count`). Its benchmark rows are therefore
called "primesieve Atlas", never plain primesieve. The **Native** checkbox runs the
primesieve program itself instead (`prime_sieve/primesieve_native.py`), timed from its start
to its exit:
- **print** -- `primesieve --print` sieves the range and writes every prime as its own text,
  one per line, into `primesieve/10pN/<start>_<stop>.txt` under the storage root. That folder
  is not Atlas storage (Atlas does not read it; the text is about 20 times larger than Atlas
  windows), and primesieve prints on one thread. Sieve plus output is a whole run, so these
  runs appear on the whole-run chart as "primesieve print".
- **count** -- `primesieve --count` sieves the range and counts the primes on the threads
  primesieve picks, and writes nothing. That is the work of an Atlas engine's sieve phase (a
  bitmap of the range, no primes extracted), so these runs appear on the sieve charts as
  "primesieve count".
Compare at the same width: primesieve first prepares the primes up to the square root of the
range's end (about 0.7 s at floor 19), which dominates a short range. Measured on the same
ranges at floor 19: v6.0's sieve phase 6.69 G numbers/s on 2*10^11 numbers with 24 threads
against primesieve --count 8.99 G/s (24 threads); 0.66 against 1.25 G/s on 10^10 numbers with
1 thread. Every benchmark row records its sieve and write threads, so the charts name each
line's engine build and thread setup (for example "v6.0, 24 thr, write 8",
"primesieve count 12.15, 24 thr").

The trade is libprimesieve's own domain limit: it operates on the `uint64_t` range, so
nothing above `primesieve_get_max_stop()` (currently `2**64 - 1` =
18,446,744,073,709,551,615, which falls in the middle of floor 19, not at a floor boundary)
can be generated this way. A request that would cross that ceiling is truncated to it --
the run still launches for whatever part of the request is reachable, and both the Quick
generation panel (before launching) and the console output (while running) explain the
truncation and point at Floor/Range/Exploration mode for anything past it, since those three
have no such ceiling. A request entirely past the ceiling is
rejected outright before anything launches.

primesieve mode's Quick generation fields differ from the other three: instead of a From/To
range, it takes a Floor + From (starting point) + Width (window-count multiplier) -- the same
floor-relative navigation Floor-only mode uses, rather than Range mode's absolute pair. Its
own Auto button fills From with wherever that floor's storage currently ends (not a
RAM-based suggestion, since this mode has no RAM-driven reason to keep window count small --
see "Window count, throughput, and RAM" below), making it easy to see where a floor's
generated data currently stops and extend it without hand-computing the continuation point.
Because this mode never allocates the combined shared buffer the other three depend on, its
Width field is not capped at their RAM-driven limit of 1,000 -- it can request as many
windows in one run as libprimesieve's own `uint64_t` range allows.

libprimesieve is an independent, third-party, open-source project by Kim Walisch
(https://github.com/kimwalisch/primesieve, BSD 2-Clause License) -- see `NOTICE.md` for the
full attribution. The Quick generation panel shows this attribution directly whenever
primesieve mode is selected, not just in source comments.

## The primecount data source

The Research tab's **pi(x) approximations** sub-tab can compute the real pi(x) three
ways: a fresh in-memory sieve, a read from the already-generated storage, or
**primecount** -- Kim Walisch's OTHER independent, third-party, open-source library
(https://github.com/kimwalisch/primecount, BSD license), a companion to primesieve
above but solving a different problem: counting primes EXACTLY via combinatorial
algorithms (Meissel/Lehmer/Gourdon, depending on x) instead of sieving every integer up
to x. `prime_sieve/prime_count_primecount.py` binds its public C API (`primecount_pi`,
`primecount_nth_prime`, `primecount_phi`) via ctypes, same shape as
`prime_sieve_primesieve.py`'s own binding to libprimesieve; `primecount_query.py` is the
one-shot WSL-side CLI the GUI actually launches (a `pi_batch` op answers for every
checkpoint in one round trip, not one process launch per row).

The payoff is reach: primecount runs in roughly `O(x^(2/3) / (log x)^2)` time and
`O(x^(1/3) * (log x)^3)` memory, holding no sieve state at all, so it comfortably answers
for x in the `10^12`-`10^15+` range (verified live: `pi(10**15)` in about 0.1s on a
24-core machine) -- far past what a fresh sieve or the on-disk storage could ever
reach for this project's other sources, which are capped at a ~200MB in-memory array
(`research_dynamic.SIEVE_BOUND`, adjustable in Settings > Limits). primecount gets the
checkpoints in calls of at most 1000, each one wsl.exe command line.

Unlike primesieve (installed unconditionally as part of the mandatory first-run
environment check, see "Requirements" below) and like CUDASieve below, libprimecount is
an on-demand, opt-in install: Settings > Updates has its own primecount section
(status check + install button + live log, `apt install primecount libprimecount8
libprimecount-dev libprimecount-dev-common` run as root inside WSL) alongside an "Open
on GitHub" attribution button. The pi(x) approximations tab itself has no install button
of its own -- if "primecount" mode is selected before the library is installed, a small
Install/Cancel dialog offers to install it right there (reusing that exact same
Settings-tab install function) and automatically retries the failed query once the
install succeeds, rather than requiring a second manual click back in Settings.

## The cudasieve mode (optional GPU engine)

A fifth engine, `prime_sieve/prime_sieve_cudasieve.py`, shells out to CUDASieve, an
independent, third-party, GPU-accelerated sieve of Eratosthenes by Curtis Seizert
(https://github.com/curtisseizert/CUDASieve, **GNU GPLv3** -- a different, copyleft license,
NOT the same as primesieve's BSD or this project's own). Like primesieve mode, it maps its
output onto this project's own PGS2 window format and the same sharded `source_primes/`
folder layout, so a floor it generates is fully interchangeable with one from any other
engine. UNLIKE primesieve mode, it never links a library into this process at all -- see
that file's own module header, "PROCESS BOUNDARY, NOT LINKING", for why that distinction
specifically matters for a GPLv3 dependency: it is invoked purely as a separate OS
subprocess, never vendored into this repository.

Installing it is entirely optional and opt-in, from Settings > Updates
(`primeatlas/settings/updates_section.py`): the installer clones/builds it fresh from its own GitHub
repository into your WSL home folder and shows you its ACTUAL, just-fetched `License` file
text, requiring explicit acceptance before the build step ever runs -- not a copy of the
license kept in this project. Requires an Nvidia GPU and the CUDA Toolkit (`nvcc`) inside
WSL; `cmd_build()` autodetects `CUDA_DIR` and the GPU's compute-capability architecture
flags (via `nvidia-smi`) instead of trusting CUDASieve's own makefile default (Maxwell-era,
circa 2014), and patches in `-rdc=true`, which modern `nvcc` versions require for
CUDASieve's own template code to link -- confirmed on real hardware (RTX 5070 + WSL2 +
CUDA 13.3).

cudasieve mode's Quick generation fields are identical in shape to primesieve mode's own
(Floor + From + Width, same floor-relative navigation, same uint64-range Width field with
no RAM-driven cap), with two engine-specific differences: the uint64 ceiling check uses
CUDASieve's own limit (`2**64 - 1`, same domain as libprimesieve's), and there is an
additional lower bound -- CUDASieve's own CLI documents that printing individual primes is
ignored below `2**40` (~1.0995e12). A request entirely below that value is rejected with a
clear error rather than silently returning an incomplete result; its own Auto button clamps
a too-low continuation point up to `2**40` instead of handing back a value the engine would
just reject anyway. Use primesieve, Floor, Range, or Exploration mode for anything below
that floor. CUDASieve's own README also documents a roughly 1-in-20,000 chance of an
off-by-one count under concurrent GPU load -- worth keeping in mind for anything where exact
counts matter; `generate_primes_in_range()` does a strictly-increasing sanity check on the
returned primes as a (partial) defense against a badly parsed or truncated stdout stream.

## The Pseudosquares mode

Quick generation's **Pseudosquares** mode runs the Pseudosquares Prime Sieve program itself
-- J. P. Sorenson's Pseudosquares Prime Sieve as implemented by Kim Walisch
(https://github.com/kimwalisch/Pseudosquares-Prime-Sieve, BSD 2-Clause License), which
outputs only proven primes and reaches 1.73·10^33 (into floor 33), past primesieve's 2^64
(`prime_sieve/pseudosquares_native.py`). Like primesieve's Native mode it is timed from the
program's start to its exit, writes nothing into the storage, and logs one benchmark row:
- **count** -- finds the primes of the range and counts them, writing nothing: the work of
  an engine's sieve phase, on the sieve charts as "PSS count". Threads:
  Auto lets the program choose (each thread gets a minimum share of the range), a number
  sets it (capped at the CPU cores); the row logs the threads the program reports.
- **print** -- writes every prime as the program's own text into
  `pseudosquares/10pN/<start>_<stop>.txt` under the storage root (not Atlas storage), on one
  thread: a whole run, on the whole-run chart as "PSS print".

Its fields are Floor + From + Width like primesieve mode; From blank starts at the Floor's
start. A run stays inside its floor and ends at 1.73·10^33 at most, the program's own stop
(floor 33 is the last one, up to there).
The Benchmark checkbox is checked and locked: a native run (here and in primesieve's Native
mode, count and print alike) measures the program in its own format, so its row is a
benchmark run.

The program is built inside WSL on request: Settings > Updates has its own section (status,
Install / Rebuild, GitHub link), and the setup wizard has an optional, unchecked-by-default
box for it. `prime_sieve/pseudosquares_install.py` clones the repository into
`~/.primeatlas/pseudosquares`, checks out the commit pinned in
`prime_sieve/pseudosquares_const.py` (upstream has no releases) and builds it with CMake;
missing build tools (cmake, g++, git) are installed as root first. Every row names the
program's version and build commit (e.g. "1.2 (fccb96e)"), and the component versions list
warns when the installed build is not the pinned one. See `NOTICE.md` for the attribution.

## The Hybrid mode

Hybrid is a sixth Quick generation mode, deliberately narrower in scope than the other
five: a single-window experimental engine built around one MAIN prime cap and a small
filter-prime tuple, rather than sieving a whole range the way libprimesieve or this
project's own orchestrator do. Every candidate up to a limit `N = b*d - 1` (`b` the
prime just above MAIN, `d` the prime just above the filter tuple's own top member) is
guaranteed eliminated either by MAIN's ordinary sieve or by the filter tuple's own
residue check -- the two visible parameters are "MAIN <=" (the prime cap) and "Filter
primes / stage" (how many filter primes to use), and a debounced (350ms) background
reach preview shows the resulting range live as either is edited, without blocking typing.

Rather than an explicit From/To range, Hybrid is driven by a "Cel" (intent) picker: a
concrete number, "continue this floor" (from wherever that floor's storage currently
ends), "fill this floor's first gap", or an explicit floor + window index -- each
resolves to exactly one standard PGS2 window before anything launches, so Hybrid's
output is ordinary window data, indistinguishable from any other engine's, and never
overwrites or disturbs windows already on disk. Before actually launching, the chosen
MAIN and filter-count values are auto-minimized (smallest MAIN, then the smallest
sufficient filter count for the resolved window) via the same policy function the reach
preview itself uses -- if the values typed in weren't already minimal, the console
reports what was adjusted and why.

A single MAIN+filter combination can only reach up to `10**11` (inclusive; also capped
at 1,000,000 filter primes) -- a target past that limit cannot be reached by Hybrid at
all, so rather than failing outright it offers to switch to primesieve mode instead,
with that mode's own Floor/From/Width fields pre-filled from the request. A native C
backend (reusing the same segment-sieving primitive `prime_sieve_v4.py`'s own engine
uses for MAIN) does the actual work when built; a pure-Python reference implementation
is used automatically as a fallback otherwise, at a real cost to speed but not
correctness -- both produce byte-identical output.

## Window count, throughput, and RAM

This section is about Floor only, Range, and Exploration mode -- the three engines that run
through this project's own batching/orchestration pipeline. primesieve mode (see above) has
no such relationship: it makes one direct call into libprimesieve's own bulk-generation
function per run, with no batches, workers, or shared buffer of this project's own involved.
Hybrid (see above) also sits outside this pipeline -- it sieves a single, small,
explicitly-resolved window rather than a batch of windows sharing one buffer.

The Quick generation panel's window-count fields (and the low-level form's own) have a
direct, mechanical relationship to both how fast a run goes and how much RAM it needs.
Both effects trace back to the same design choice: one invocation of the sieve engine
processes a whole batch of adjacent windows as a single *combined range*, sieved into
one shared output buffer, rather than one window at a time.

**Why more windows per run means better throughput.** Splitting the combined range
across parallel workers is not done window-by-window -- it is split into a small,
*fixed* number of equal-cost batches (24 parallel processes x 2 batches each by
default = 48 batches, regardless of how many windows are being generated). Each batch
pays a real, measurable one-time setup cost inside the C engine (positioning
`libprimesieve`'s iterator to that batch's own starting point -- a "bootstrap" call).
That fixed overhead is paid exactly the same number of times whether the run covers 10
windows or 1,000: the more windows batched into one invocation, the more actual sieved
output that same fixed setup cost gets amortized over, so numbers-per-second throughput
improves as window count grows -- up to the point where something else becomes the
bottleneck.

**Why more windows per run means more RAM.** The combined range is sieved into one
single, shared, bit-packed buffer (one bit per candidate number -- prime or not),
allocated once before any worker process starts, so every worker writes directly into
the same physical memory instead of returning its own private copy. That buffer's size
is `window_count * window_width / 8` bytes, growing *linearly* with window count. One
shared buffer keeps peak RAM independent of the worker count (a private buffer per worker
would multiply it by the worker count), but it is
still the hard ceiling: however much window count helps throughput, the whole combined
buffer for one run has to fit in RAM at once. The Quick-gen panel's "Auto" button reads
WSL's currently available memory and suggests a window count against exactly this
formula (using the Generation form's "RAM budget" field, default 50 % of the available
RAM, an arbitrary safety margin, since the buffer is not the only thing using memory
during a run) -- pushing window count past that estimate risks
an out-of-memory failure rather than a graceful slowdown.

In short: within whatever RAM is available, a larger window count is close to strictly
better for throughput; RAM is the only reason not to simply set it as high as possible.

## Backup manifest contents

A backup is a lightweight JSON snapshot ("what SHOULD exist"), not a copy of the actual
prime/constellation data -- a single floor can be hundreds of GB. Per floor it records:
which `PRIME_WINDOW_*.bin` filenames exist, which constellation `k{K}/variant{V}` hit
files exist plus that floor's `CHECKPOINT.txt` text, a copy of `benchmark_log.csv`, and
each floor's `.portal_totals_cache.json` entry and
`sieving_primes_count_cache.json` -- the two on-disk caches that exist purely to speed up
prime-count display, not to hold data. Restoring these two costs nothing to skip (they
just get recomputed the next time that floor is visited), but restoring them from the
backup avoids that recompute -- for a heavily-populated floor, rescanning every window
header from scratch has been measured at roughly 78 seconds for one 15,101-file floor.

### Moving floor data between storages

A floor's `10p{N}/` directory is self-contained enough to be physically copied from one
storage location into another (e.g. building a fresh, empty storage but bringing some
already-generated floors along from an older one) -- no backup/restore cycle is required
for this to work correctly. Each floor also carries its own `floor_meta.json`, a copy
of that floor's storage-run `benchmark_log.csv` rows, updated every time a generation run
logs a new one. Benchmark-mode rows (a run that only measured, every native primesieve or
Pseudosquares run) stay in `benchmark_log.csv` alone, since a measuring run leaves the
storage as it was; a raw floor copy does not take them along, integration and the full-data
backup below do. Since `benchmark_log.csv` itself lives at the storage root (shared across all floors,
not per-floor), a raw directory copy would otherwise leave that floor's generation history
behind in the old location. The app's totals-cache background worker (the same one that
scans a floor's file headers the first time it is visited in the Prime numbers tab) checks
every floor's `floor_meta.json` on each visit and imports any rows not already present in
the local `benchmark_log.csv`, so a moved-in floor's Benchmark tab entry appears exactly as
if it had been generated in that storage -- nothing is lost, and this needs no explicit
action from the user. A floor's own `CHECKPOINT.txt`/`BOUNDARY_CHECKED.txt`
(constellation-scan progress markers) have no merge logic of their own -- if a floor is
merged in from a storage that had independently scanned some of the same windows, or a
checkpoint simply names a window no longer present, some windows may get rescanned. That's
harmless: rescanning a window whose hits are already recorded skips the already-known
values instead of appending them again (the on-disk hit format requires strictly
increasing values).

Physically copying a WHOLE external storage's root (not just one floor's directory) this
way, however, is NOT recommended -- see "Integrating an external storage" below for why,
and for the dedicated feature that does this correctly.

### Full-data backup

The metadata-only backup above never copies actual bytes -- restoring it always means
regenerating (re-sieving) whatever is missing. Settings tab -> Backup also offers a
second, independent backup mode: a real, gzip-compressed, per-file copy of a chosen
floor's data (window and constellation-hit files) at a location OUTSIDE the storage,
picked per floor (Backup lists every floor currently in storage, pre-selecting/marking
whichever ones' MEASURED total generation time -- summed from `benchmark_log.csv`, real
runs only -- exceeds one hour, since regeneration cost depends on how much of a floor
is actually populated, not just its floor number). Restoring from this copies bytes
back directly instead of re-sieving -- far faster for a floor that was genuinely
expensive to generate the first time, at the cost of needing that much extra disk space
somewhere else.

Each floor gets ONE persistent entry at the destination (not a growing pile of
timestamped snapshots): re-running the backup for a floor that has grown since only
copies what's new. Updating a backup only ever ADDS files, never removes any -- even if
something disappeared from the live side (e.g. an accidental floor delete) -- since a
backup that silently followed a live mistake would defeat its own purpose. The one
exception is the constellation-scan progress markers (`CHECKPOINT.txt`/
`BOUNDARY_CHECKED.txt`), which are always re-synced to whatever the live floor
currently says (they're scalar "how far did we get" pointers, not data); restoring them
back never regresses a live floor's own, possibly further-along, progress. The
destination is validated to be neither inside the storage nor wrapping it -- a backup
living inside the very thing it protects isn't a backup.

The floor's benchmark-mode rows, which no `floor_meta.json` holds, are kept at the
destination too (`10p{N}/benchmark_rows.json`, the live log's rows of that floor unioned by
row key on every backup, never dropped): restoring the floor appends the ones the live
`benchmark_log.csv` lacks.

### Integrating an external storage

Growing a local storage by folding in someone else's -- data downloaded from GitHub, or
copied from another machine -- the way GIMPS grows from many contributors' partial
results. Copying a whole external storage's root with a generic file-copy tool forces
resolving conflicts on files that were never meant to be merged that way: blindly
overwriting `benchmark_log.csv` silently discards whichever side's rows aren't picked
(there's no way to file-level "merge" two CSVs), and `.portal_totals_cache.json`
(and a legacy `.portal_generation_settings.json`) are just self-healing/local-install
convenience files with no real merge semantics either way.

Settings tab -> Backup -> "Integrate external storage" does this correctly: point it at
an external storage folder, click Preview to see, PER FLOOR, whether it's a
brand-new floor or one that merely gains some missing files, plus a total size estimate
-- nothing is copied until Integrate is confirmed. Only floor directories are copied;
the three root-level files above are never overwritten. A floor's generation history
(`floor_meta.json`) is imported additively, and then
flows into the local `benchmark_log.csv` automatically the next time that floor is
visited in the app (see "Moving floor data between storages" above); the floor's
benchmark-mode rows are read from the external `benchmark_log.csv` and appended to the
local one by row key -- so the person never has to resolve those conflicts themselves.

## Restore

Restoring from a backup (Settings tab) regenerates whatever a saved manifest says should
exist but currently does not, as a checkpointed job that can be paused, resumed, or
cancelled and resumed again in a later session. The cheap caches described above (totals,
sieving, `floor_meta.json`) are restored first, before any window regeneration begins.
`benchmark_log.csv` goes back to the backup's copy, except for the current benchmark-mode
rows the backup lacks, which are appended after it: a measuring run wrote no data the
restore rolls back, so its row would otherwise be lost.

A restore run is ordered in two strict phases across every floor named in the diff, rather
than finishing one floor end-to-end before starting the next: every floor's missing prime
windows are restored first, in ascending floor order, before any floor's constellation hits
are touched. This ordering matters because the constellation finder reads a floor's own
`source_primes` files -- running it against a floor whose windows are not fully back yet
would either fail outright or silently record an incomplete hit set.

Floors 0-6 restore as a single combined pass, mirroring Quick generation's own low-floor
completion (see "Floor semantics" above): requesting any one of them fills every other
floor in 0-6 that is not already on disk in that same run, instead of launching once per
floor.

For a floor whose range fits entirely under libprimesieve's own ceiling (see "The
primesieve mode" above), restore uses primesieve mode -- the whole missing range in one
run, with no RAM-driven window-count chunking needed. Floors above that ceiling fall back
to the orchestrator pipeline, using a RAM-based automatic window count per run -- the same
formula behind Quick generation's own "Auto" button, re-evaluated fresh for each floor
rather than a fixed default.

## Ring visualization

Opens an interactive, GPU-driven visualization of prime rings around a chosen `n`, fed
primes from whatever is currently in storage. Unlike every other tab, it does not build
its own tkinter widgets for the visualization itself: the Visualization > Rings sub-tab
(`rings_tab.py`) launches `visualization/shared/renderer.py` (moderngl + GLFW) as a
separate native Windows subprocess, since a
GL render loop does not compose with Tkinter's own `mainloop()`. Closing the render
window (Esc, or its own close control) doesn't kill the process outright -- it hides and
idles in the background, preserving playback position, tempo, and audio state, so
clicking Start / Resume again continues exactly where it left off rather than
relaunching from scratch; an explicit Reset is needed to actually start over. An
always-visible HUD panel in the main tkinter window mirrors the renderer's own live
status (current N, ring count, rebuild time, running/paused state) even while the render
window itself is hidden.

Empty storage: when no prime window exists anywhere yet, Start opens a dialog instead of
an empty window, asking for a From/To range to generate first (prefilled with N in
sequential mode, with the Load Range in range mode; an empty From means 2). The range is
planned floor by floor (`plan_storage_fill`: floors 0-6 as the single low-floor window,
then every floor the range touches) and run step by step through the Generation tab's own
dispatch -- primesieve while a step fits under its uint64 ceiling, PrimeAtlas's own
engine above it, a floor straddling the ceiling split there. Once the last step finishes
the visualization starts by itself; an error or Stop ends the plan with a status
message.

Configurable before launch: point size and a separate hit-ring point size (the axis
rings), HUD font size, and three independent audio channels (rings `<= 7`, rings `> 7`,
and the LCM ring) each assignable to one of seven instruments (sine/triangle/square/
sawtooth/bell/choir/mute) -- audio requires the `sounddevice` package (offered at launch
with the other visualization packages, see `startup_dependency_check.py`) and is
otherwise unavailable with a clear console message, never a crash. Window
highlight checkboxes for the Bertrand, Legendre, and General Law windows (the same three
families the standalone Structural Sieve HTML tool defines) can be enabled together,
with the General Law family's own theta and mode fields. The mode field offers two RIGID
choices, "bertrand"/"legendre" (ported from that same HTML tool), alongside the
theta-parameterized "stepped"/"sliding" -- picking one locks the theta field to a fixed display value (1/0.5) and
makes `general_law_window_bounds` reproduce that family's own window EXACTLY (reusing
`is_bertrand_member`/`is_legendre_member`'s own `lo` and, for the tracked-ring anchor,
`bertrand_anchor_at`/`legendre_anchor_at` directly -- see `general_law_anchor_at`'s own
doc-comment for why `bertrand_anchor_at`'s stateful witness-doubling chain can't be
approximated by a plain "largest prime below lo" recompute, concretely diverging at
n=10: floor(10/2)=5 vs. the real chain's 7), rather than only approximating it via
theta the way stepped/sliding do. "sliding" -- the mode whose `n^theta` formula matches
literature prime-gap bounds (Baker-Harman-Pintz theta=0.525, Runbo Li's 2023 refinement
theta=0.52) as a drop-in special case -- is the default, since the rigid "legendre"
choice already gives Legendre's exact window. These fields, like
point size and audio, are launch-time-only -- fixed for the life of one running
subprocess and only editable again after Reset. Every one of these launch-time fields
remembers its last-used value across app restarts (`AppSettings.ring_viz_params`) --
only a fresh install falls back to hardcoded defaults -- and Reset unlocks them for
editing without resetting their contents, so a relaunch always starts from wherever the
previous run left off unless a field is actually retyped. A Track P field (plus an Auto orbit
toggle) follows specific primes' LCM/resonance state live in the HUD; Load Range
auto-tracks every prime in a chosen range at once instead of naming them individually.
Playback controls (Space to start/stop, `[`/`]` and `-`/`=` to adjust speed, R to reset)
drive automatic advancement through N; a resonance log and a surviving-primes list panel
are both collapsible, with their own counts shown in the header. F11 toggles fullscreen,
restoring the window's prior geometry on exit (and releasing the fullscreen monitor
before the process is allowed to pause, so a paused, hidden process never leaves a
monitor stuck in exclusive-fullscreen mode).

When two or more of Bertrand/Legendre/General Law are enabled at once, a ring strictly
inside more than one of their windows gets an AVERAGED color, not an additively-summed,
clamped-to-255 one: Bertrand's `(n//2, n]` window is a near-total superset of
Legendre/General Law's whenever n isn't tiny, so summing already-saturated colors
(pink+green, or all three) clips almost immediately to a washed-out near-white that reads
as "unhighlighted" (e.g. 18 primes strictly inside Legendre's window but outside General
Law's at n=2,520,000, theta=0.4, would render (255,255,224) instead of a recognizable
color). Averaging means each contributing family's color visibly pulls the
result toward itself instead of washing to white (`ring_window_colors._blend_family_colors`,
used by both `compute_highlight_colors` -- per-ring -- and `compute_tracked_colors`).

The HUD's own three window-range lines ("Bertrand window: ...", etc.) are a SEPARATE
concern and do NOT blend at all -- `window_label_colors`
always gives each enabled family its own plain, unconditional color (pink/green/purple),
even though no ring ever shows pure green in practice (Bertrand always swallows
Legendre's window whole): the label's job is identifying "this is Legendre", not
describing what a blended ring looks like. That job belongs to a separate, dynamically-
sized color LEGEND instead -- one extra HUD line per
distinct NESTED SHELL among the enabled families (e.g. "Bertrand + Legendre:", then
"Bertrand + Legendre + General Law:"), each in that shell's own averaged color.
`ring_windows.nested_shell_colors` derives these from a key structural fact: every
window family here shares the exact same right edge n, so any two enabled windows are
never a partial, crossing overlap -- one is always a strict superset of the other (or
they coincide exactly), a total order by `lo`. Sorting enabled families by `lo` and
walking outermost-to-innermost therefore gives exactly `len(distinct lo values) - 1`
shells, not every 2^k-1 subset or every C(k,2) pair: 3 families with 3 distinct `lo`
values give exactly 2 legend lines, not 3. Families whose `lo` ties EXACTLY (e.g.
General Law at theta=0.5, provably identical to Legendre) open the same shell together,
one legend line, not a separate boundary between them.

Legendre's (and General Law's rigid `'legendre'` mode's) own ring highlight also has a
fade-continuity layer on top of plain window membership, `ring_windows.
is_legendre_highlighted`/`is_general_law_highlighted`: plain strict
membership alone extinguishes an ENTIRE Legendre level's worth of highlighted primes in
the single step the level advances, even though the new level hasn't produced a member
of its own yet -- visually jarring next to Bertrand, whose much wider window never
empties out all at once (consecutive Bertrand windows always overlap by construction, so
it needs no such layer). The fade: treat the previous level's own members as a
queue, oldest (smallest) first; for every member the current level has produced so far
(count `m`), retire exactly one -- the smallest still-surviving -- member of that queue.
This also surfaces, for free, whether the new level is richer or sparser than the old
one (a slower-filling new level leaves old members lit longer). Deliberately a PURE
function of n, like everything else in this module -- both "the previous level's own
full membership" and "how many members the current level has produced so far" are
directly recomputable from n alone, no per-tick queue kept anywhere, so rewinding or
stepping backward cannot desync it. The fade is bounded by the previous level's own
actual population, not by an arbitrary per-prime multiple (a per-ring "stay lit until
your own next self-multiple" rule would light green dots nearly as wide as Bertrand's own
window for most primes). `compute_highlight_colors` applies a
two-tier strict/sticky blend precedence (a family's fade-only match on a ring
is excluded from the blend whenever another enabled family strictly matches that ring
too, e.g. Bertrand's much wider window "beats" a fading Legendre remnant rather than
diluting it into a blend) via a `STRICT_MEMBER_FUNCTIONS` registry (the plain
membership tests) alongside `WINDOW_MEMBER_FUNCTIONS` (the fade-aware tests).
`'sliding'`/`'bertrand'` have no fade layer at all -- both already read as
smoothly continuous by construction.

General Law's `'stepped'` mode gets the SAME
fade queue as `'legendre'` (shared via `ring_windows._fade_previous_level`), with one
crucial difference: the retirement pace (`exposure_count`) is NOT `'stepped'`'s own live
count. `'stepped'` scales its window narrower than Legendre's via a tent factor, and
unlike Legendre's raw test -- which, once a prime satisfies `(k*k, n]`, can never fail it
again for the rest of that level -- `'stepped'`'s own `lo` keeps creeping up throughout
the level, so a prime can satisfy it right when it's born and then drop back OUT later in
the SAME level with no level change involved. A naive live-count would therefore be
non-monotonic within a level, which could resurrect an already-retired previous-level
member. Retirement is therefore paced by Legendre's OWN plain membership count instead --
provably exact, not approximate, since every prime in the current level satisfies
`'stepped'`'s own window at least momentarily right when it's born (its own `lo` at that
exact n is always `< n`, for any theta, including the tent's own empty-window guard
edges), making "how many primes has `'stepped'` ever exposed the viewer to this level"
always identical to Legendre's own monotonic count. `'stepped'`'s own live mask (what
survivors get OR'd with) is as narrow/flickery as its window -- that within-level
flicker is a property of a narrow window (same as `'sliding'`
mode's own sparse look), not something this fade layer smooths over.

All of this -- the per-ring blend, `window_label_colors`, and `nested_shell_colors` --
is driven entirely by small registries (`WINDOW_BOUNDS_FUNCTIONS`, `WINDOW_MEMBER_
FUNCTIONS`, `STRICT_MEMBER_FUNCTIONS`, `ANCHOR_FUNCTIONS`/
`WINDOW_FAMILY_COLORS`) -- a future 4th window family (as long as it shares the same
"always ends at n" convention every family here already follows) needs only a new entry
in each registry, and automatically gets however many extra shells its own `lo` creates
relative to the others, with no change to any of these functions themselves.

Load Range From/To, Max load count, and the sliding-window checkbox are all only
meaningful in "range" mode -- `_on_mode_changed` greys out their widgets when
"sequential" mode is selected, but (like every other launch-time field) their
underlying values are left untouched, not cleared, so a value set during an earlier
range-mode session (including one loaded back from `AppSettings.ring_viz_params`
on a fresh app start) is still sitting there the next time the tab opens. `_on_open`
reads all three only when `mode_var` says "range": renderer.py ignores an unrelated
`--max-load-count` outside `--load-range`, but hard-fails its own argparse on
`--slide-load-range` without it ("--slide-load-range requires --load-range"), so a
sequential-mode launch never forwards a stale checked value. The BooleanVar itself is
not cleared, so the checkbox still shows its last range-mode choice next time "range"
mode is picked, same remembers-its-last-used-value convention as every other field
here.

A second, independent drawing mode (`--viz-mode line`, a "Line mode" checkbox next to
Load Range in the tab) replaces the ring-per-modulus display with a literal number-line:
a fixed horizontal row of real primes from the chosen Load Range, plus an optional
sliding k-tuple pattern, chosen with a "Pattern" switch (`pattern_source.py`): From the
list (the default) picks a catalog pattern by k and variant, with its offsets and record
shown (`--pattern-offsets`); Manual takes a pattern size `k` and a starting prime `p0`
(> 2), derives the offsets from `k` real consecutive primes >= `p0`
(`line_geometry.pattern_offsets_from_seed`; admissible when `p0` > `k`, while a smaller
seed can give a pattern that occurs once only, e.g. k=3, p0=3 -> 0, 2, 4) and
previews them as you type, naming the catalog pattern they match; None draws the primes
alone. N becomes the pattern's anchor, moved with the exact same playback/scrub
controls as ring mode; every member (`n + offset`) is drawn as an oversized marker
(reusing the hit-point-size mechanism), green when it lands on a real prime and
red when it doesn't, with a full-screen flash and an on-canvas HUD line when every member
matches at once. Unrelated to the ring/gear math above -- see line_geometry.py and
`RenderSession.rebuild_line` for the separate code path.

Scrubbing/playback in line mode skip straight to the next position that can EVER match --
a "wheel" (`line_geometry.pattern_wheel_residues`, CRT over small primes) rules out every N
a small-prime divisibility check alone already forces composite, so a LEFT/RIGHT press or a
playback tick jumps whole periods ahead instead of testing every integer one at a time; the
HUD line shows the resulting candidate density (e.g. `wheel=30030 (24/30030 candidates/
period)`). A pattern whose wheel comes back empty can never repeat past its own founding
coincidence (e.g. `{0,2,4}` from 3,5,7 -- always blocked mod 3 elsewhere) -- the HUD says so
instead of scrubbing forever with nothing left to find.

A Manual/Auto radio plus a "MATCH!" checkbox pick what one navigation action (LEFT/RIGHT,
Up/Down, Space) lands on: Manual always takes a single wheel step, showing every candidate
in turn whether it's a real match or not; Auto always seeks instead -- for the next real
MATCH! when checked, or specifically for the next NON-match wheel candidate (skipping real
matches on the way) when unchecked -- turning a manual step-by-step browse into either a
one-keypress jump to the next genuine occurrence, or to the next miss.

Line mode's coordinate mapping self-adjusts for real archive-scale windows
(`line_geometry.line_view_bounds`): a loaded span under ~20,000 maps straight to the whole
window, but a real archive-scale span (a
--load-range many orders of magnitude wider than a single k-tuple's own internal spacing)
switches to a small, FIXED-width viewport camera-anchored on the current pattern anchor N
instead -- the same "stay bounded regardless of how huge N itself is" idea ring mode's own
phase (`n % p`) already relies on, just applied to a local neighborhood instead of a
modulus. The whole-window mapping, once cast to the GPU's float32 vertex buffer, loses a
k-tuple's own small internal offsets at archive scale (a k=4 pattern's uneven `[0,2,6,8]`
spacing renders as evenly-spaced-looking dots) -- the local viewport keeps the mapped span
small enough for float32 to resolve correctly, and renders only the (few hundred)
background dots actually inside that viewport rather than the entire loaded array (a
2,000,000-prime archive load rebuilds a frame in under 1 ms instead of ~410 ms).
The HUD's `Pattern:` line shows `[view: local]` whenever this fallback is active.

An optional "Curved axis" checkbox (`--line-axis-curved`) bends line mode's straight dot-row
into a circle instead -- a PURELY visual choice (`line_geometry.value_to_ring_axis_xy`/
`line_positions_windowed_ring`, `geometry_draw.build_line_vertex_data`'s own `curved`
parameter): every value keeps its exact linear position/order, only the on-screen shape
changes, and nothing about matching, navigation, or the wheel/seek logic is affected. Since
the loaded window's own start and end are NOT actually the same value (unlike ring mode's
genuinely periodic `n % p`), bending them onto the same point on the circle would otherwise
look like a real wraparound that isn't there -- a red boundary line (drawn through
`geometry_draw.axis_boundary_marker_vertices`, reusing the tracked-ring outline's own
`OUTLINE_VERTEX_SHADER`/`prog_outline`) marks that seam explicitly.

Once a real pattern (with a genuine wheel, `pattern_wheel_modulus > 1`) is active, the same
"Curved axis" checkbox automatically promotes the single circle into a SPIRAL instead
(`line_geometry.value_to_spiral_xy`/`line_positions_windowed_spiral`/`spiral_outer_radius`,
`build_line_vertex_data`'s own `wheel_modulus` parameter): every full wheel-period-sized chunk
of the loaded window gets its own lap, at a bigger radius than the last, so a window spanning
several wheel periods shows that structure directly (a window narrower than one period still
renders as a single partial arc). Every lap's own phase-zero point
(`value - lo` a multiple of the wheel period) lands at the SAME angle regardless of which lap,
so a single straight radial red line (the same boundary marker, reaching out to
`spiral_outer_radius`) crosses every lap's own
phase-zero point at once, with no separate per-lap marker needed. The radial distance between
successive laps is a purely arbitrary visual choice: for a fixed wheel period, the ratio of a
k-tuple's smallest meaningful value-delta's own world-space arc length to float32's own
precision limit is CONSTANT at every lap, independent of that lap's own radius (both the
circumference and the float32 rounding step scale together with radius) -- about a
3,500x safety margin at a real k=4 pattern's period, at any lap. Because that precision
guarantee doesn't depend on the loaded
window's own span at all, the spiral layout maps the WHOLE loaded window directly, bypassing
`line_view_bounds`' own local-anchor-centered-viewport fallback entirely (that fallback exists
only to protect the plain straight/single-circle layouts, whose own precision DOES degrade
with span) -- a real archive-scale window with millions of loaded primes therefore costs as
much to lay out this way as the whole-window mapping (~410 ms per rebuild for 2,000,000
primes, see above), a deliberate tradeoff for showing the window's true
multi-period structure rather than a small recentering slice.

By default, `--load-range` loads a single FIXED slice from FROM ascending, capped at
`--max-load-count` (2,000,000 by default) -- at real archive-floor scale a huge requested
range (e.g. essentially all of floor 25) can leave that slice covering only a razor-thin
sliver of what was actually asked for (a ~2.22e25-wide range loads only ~1.15e8 worth,
i.e. ~5.2e-18 of it), so most of the range -- and most of a
sparse k-tuple pattern's real occurrences in it -- stays out of reach. An
optional "Slide the loaded window" checkbox (`--slide-load-range`, off by default, so a
machine that doesn't suit the extra disk I/O keeps the fixed-slice behavior unless this
is deliberately turned on) replaces that
fixed slice with a bidirectional TRAVELING window instead: `RenderSession` keeps three
chunks (`chunk_back`/`chunk_current`/`chunk_forward`), only the middle one ever rendered, each
sized to `--max-load-count`'s own value -- `renderer.py` also has an independent
`--slide-chunk-size` CLI flag for a direct/advanced invocation to size them differently, but
the GUI deliberately never exposes it as a separate field: one number, "how much is
loaded," rather than a second one only power users would ever want to diverge from it.
Crossing the visible chunk's own edge swaps it, not reloads it --
the already-preloaded neighbor becomes the new visible chunk instantly, and a fresh one is
loaded right behind it (`sources.load_archive_before`, the backward-walking counterpart to
the forward-only `load_archive`, via the same cheap "list filenames, binary-search
headers, decode only what's needed" pattern `storage.find_prime_in_floor` and the
constellation search above use) -- so scrubbing/seeking/playback can traverse
the WHOLE logical `--load-range` span a chunk at a time instead of getting stuck wherever the
first chunk happened to land. That fresh-neighbor load runs on a background daemon thread
(`RenderSession._ensure_forward_chunk`/`_ensure_back_chunk`), not the GLFW main thread, so
an ordinary swap never blocks the single-threaded render loop (no frame draw, no input)
for a disk read. `_wait_for_forward_chunk`/
`_wait_for_back_chunk` block only when a swap races ahead of its own background
prefetch (construction itself, or a fast multi-chunk seek). `_pattern_primes_set` is
rebuilt as the union of all three currently-loaded
chunks on every swap (a k-tuple's own offsets could otherwise straddle a chunk seam), while
the pattern cursor's own valid bounds (`_pattern_window_bounds`) stay scoped to the visible
chunk alone -- two deliberately different ranges. All of the sliding logic lives in one place
(`RenderSession._pattern_wheel_step`), so `tick`/`bump_n`/`scrub_advance`/`_pattern_seek`
slide through it without logic of their own, including a single seek call crossing several
chunk boundaries before landing on a real match.

Both `range_load_from` and `range_load_to` are HARD boundaries a slide can never cross, in
either direction -- `sources.load_archive_before`'s own `not_below` parameter stops the
backward walk the moment it reaches the floor containing `range_load_from` (without it the
walk would continue into earlier floors as long as the storage has data there, which a
real archive almost always does all the way down to 2,3,5,7), mirroring how the forward
direction's `load_archive(upto=range_load_to)` hard-bounds by `upto`. `_slide_forward`/
`_slide_backward` print an explicit, deduped console message
the first time a move is refused specifically because it would exceed `range_load_to`/
`range_load_from` -- silent again once movement resumes, so it never spams a held key at the
edge, but reports again if the user leaves and later returns to that same edge. The same
message also appears as an on-canvas HUD line (`rebuild_line`'s own `edge_lines`, forcing one
extra rebuild via `n_force_rebuild` since N staying unchanged at a genuine edge would otherwise
never trigger the main loop's own refresh at all), since the viewer watches the GL window,
not the console. Both the console dedup flags
and the HUD line clear on ANY genuine move away from the edge, not only a real chunk-crossing
slide -- a plain step that resolves entirely within the already-loaded `chunk_current` (no
slide needed at all, the common case right after bouncing off an edge) is still real movement
away from wherever the message was about, so `_pattern_wheel_step` itself (the single choke
point every navigation path already funnels through) clears both flags the moment it finds ANY
next candidate, regardless of direction.

With sliding enabled, `_pattern_seek`'s own uncapped crawl (see above) can need to cross MANY
chunks before reaching a sparse pattern's next real MATCH!, and with a small
`--max-load-count`/chunk size (e.g. 500) against a k=5 pattern each crossing beyond the
single-chunk-deep prefetch is a real blocking disk load.
Rather than a mathematical shortcut (a density estimate, or reusing the separately-computed
store of already-found constellation hits -- neither is used: that store's own
per-floor `CHECKPOINT.txt`/done-range bookkeeping only proves a sub-span was actually searched
for constellations, not merely that prime data exists there, so trusting "no stored hit" as
"no real hit" would risk a false negative in whatever sub-range the finder hasn't reached yet),
`RenderSession._start_pattern_seek` moves the WHOLE `_pattern_seek` call onto a
background daemon thread when `sliding_enabled` -- `tick`/`bump_n`/`scrub_advance` kick it off
(or no-op if one is already running) and return immediately; the worker commits `self.n` (found)
or stops playback with a printed message (`tick`, not found) once the search actually resolves,
guarded by a `_seek_epoch` counter `reset()` bumps so a late finisher from BEFORE a reset can
never clobber state reset() already moved past. `rebuild_line` surfaces a "Searching for the
next pattern match..." HUD line for as long as `_seek_thread` is alive, so the window visibly
shows it's working instead of looking frozen. Only ONE seek runs at a time by design (chunk_back/
chunk_current/chunk_forward and their own background-load threads assume a single owner, no
locking of their own) -- there is no true cancellation, so reversing direction mid-search is
simply ignored until the in-flight one resolves; this is scoped to `sliding_enabled` sessions
only, since without sliding `_pattern_wheel_step` can't loop across chunks at all (every
non-sliding call site calls `_pattern_seek` synchronously). The
worker's whole body runs inside try/except/finally: every no-op guard treats a non-None
`_seek_thread` as "already running", so `finally` always frees the slot, and any real
exception prints its traceback instead of freezing the window with no explanation at all.

Even backgrounded, a small `chunk_size` still means many real chunk crossings for a sparse
pattern -- so the crawl ITSELF searches with a bigger internal stride
(`_SEEK_STRIDE_CHUNK_SIZE`, the app's own 2,000,000 `--max-load-count` default, never
smaller than the user's real `chunk_size`) via `RenderSession._effective_chunk_size`, and only
shrinks back down to the user's own configured `chunk_size` once a match is actually found
(`_recenter_render_chunks`, a fresh small `load_archive`/`load_archive_before` pair centered on
the match). This is purely internal -- `_SEEK_STRIDE_CHUNK_SIZE` is never a second GUI/CLI
field a user has to keep in sync -- and skipped entirely when a match resolves within the
already-loaded `chunk_current` (no real crossing needed, the common case), so the recenter
reload is only ever paid when it was actually earned.

## Prime tree

The Visualization > Tree sub-tab (`tree_tab.py`) has a visualization-mode selector: tree
(this section) or assembly (see "Assembly animation" below). The options both modes share
-- n, the value-label cap, HUD and label font, node size, colors -- are one set of fields;
the mode-specific ones are shown for the selected mode only. Levels and tempo stay per
mode (they mean different things and have different defaults). In tree mode it opens the
same shared renderer in its own window and process with `--viz-mode tree --source none`: the tree computes every value
itself, so it needs no storage and loads no primes. Its levels are consecutive primes
starting at the largest prime <= N (a composite N is rounded down). Prime p leaves p-1
residues mod p free, so every copy of p branches into p-1 copies of the next prime, and
every copy of p also feeds p's one column of multiples p, 2p, 3p, ... The drawn slice has
the same shape at any scale; only the values and the counts change.

Empty storage: like the Rings sub-tab, Start with no prime window anywhere first offers
to generate a From/To range (an empty From means 2, To is prefilled with N); the tree
starts once the fill finishes. The tree itself does not read the storage, so Cancel
starts it right away, as the bare diagram (`--tree-bare`): the same nodes, branches and
columns without any number -- no labels, no on-canvas HUD.

- Scale: every copy draws at most K child copies (default 3) and shows the rest of its
  p-1 branches as one dashed stub labelled "+N"; copies on the last drawn level show all
  of them as hidden. The drawn copies per level are prod min(p-1, K), the full tree's
  prod (p-1) (in the HUD); a node cap leaves out deeper levels. The levels field is a
  1..30 spinbox; the default cap (100,000 copies) fits 12 full levels at K = 3.
  A live note under the tree options (`tree_layout.copy_budget`) tells how many copies
  the levels need and, when the cap cuts them, how many levels will be drawn.
- Every copy of p, 2 and 3 included, has a merge line to p's column at 2p, so the lines of
  all copies join in one column. A multiple already caught by a smaller prime is drawn
  hollow; stripes show the distinct level primes dividing it in ascending order, one color
  per level (exponents ignored: 12 is two colors, 4 one); past the stripe limit the last
  stripe turns white. A value on several columns (6 on 2 and 3) is joined across them.
- Vertical axis: the real `n` axis (from the start prime up to start + height x the
  levels' span, at least up to the last level's 2p), or the multiples axis: the values
  p..kp of every level, sorted, at equal steps, with the gap between neighbors labelled
  "+gap". "auto" keeps the real axis while the doubles fit a short window and switches
  for larger starts, where no multiple would fall inside a real window.
- The HUD has one line per level: drawn against full-tree copies, drawn/hidden branches,
  the gap to the next level and, for a tree starting at 2, the density prod(1-1/p).
- Clicking a copy makes its prime the start; Backspace returns to the previous start,
  Home to the launch N, R resets N to 1. Left/Right step one prime (Ctrl: ten), Up/Down
  move N by the configured step, Space plays forward one prime per tick.
- Highlight layers come from a registry (`highlight_layers.LAYERS`); "primes" rings every
  drawn real prime. A new layer is one class plus one registry entry -- the CLI and the
  tab's checkboxes read the registry.
- Configurable: levels, K, axis kind, real-axis height and marker cap, multiples per
  level, the copy and value-label caps, Up/Down step, tempo, stripe limit, marker/label/HUD
  sizes and per-prime colors. Fields are remembered across restarts
  (`AppSettings.tree_viz_params`).

## Assembly animation

The assembly mode of the Visualization > Tree sub-tab opens the shared renderer with
`--viz-mode assembly --source none` and animates the wheel being assembled without any
computation. A level of period M = 2 x 3 x ... x p has L = prod(p-1) lanes, the residues
mod M no level prime divides. The next prime q lays q copies of the period side by side
(values r + jM) and removes the multiples of q. M is invertible mod q, so exactly one of
the q copies of every lane is removed: L becomes L x (q-1), M becomes M x q. The next
prime is the smallest survivor > 1, and every survivor below its square is prime.

Each step plays four phases, `--assembly-frames` ticks each:

- copy: the current floor fans out into q copy tips one floor up;
- strike: copy by copy, the removed lanes turn q's color. Each tip shows its lanes as a
  block of dots while they fit `--assembly-lane-dots`, and its label reads
  "lanes before -> after";
- prime: every survivor in (1, next prime^2) pulses in the grid;
- collapse: the tips draw together into the next floor.

Every finished level is a single branch labelled with its prime, period and lanes, so the
picture grows upward, not sideways. While q x period fits `--assembly-detail-cells`, a
grid on the right shows the step cell by cell: q rows, one copy of the period each, so a
lane is a column. Cells caught by an earlier prime are hollow, in that prime's color.
During the collapse the rows slide into one row of the new period. N only sets the base
the grid values are labelled from: the largest multiple of the new period <= N (the HUD
header shows the current period instead, and N stays in the tab's field). The
picture is the same for every base.

- Space plays one frame per tick and stops at the end. Right/Left jump to the next or
  previous phase (Ctrl: step), Home restarts, R resets.
- Clicking an assembled floor shows the grid of the step that built it, in its final
  state; Backspace returns to the current step's grid.
- Lanes are enumerated (per-copy removals, the next prime read off the survivors) up to
  `--assembly-max-lanes`; past it, the HUD keeps the exact counts.
- Empty storage: the same fill offer as the Tree sub-tab. Cancel starts the animation
  without numbers (`--assembly-bare`).
- Grid spacing: `auto` fits the grid into its panel and shrinks cells that do not fit;
  a number (pixels at the launch view) is used as is, with cells of exactly the set size.
- Configurable: steps, frames per phase, tempo, the dot, grid-cell, label and lane caps,
  node/cell/label/HUD sizes and per-prime colors. Fields are remembered across restarts
  with the tree's (`AppSettings.tree_viz_params`, assembly-only keys prefixed where they
  would collide, plus the selected `viz_mode`).

## Prime sphere

The Visualization > Sphere sub-tab (`sphere_tab.py`) opens the shared renderer with
`--viz-mode sphere --source none` (the fibers mode: `--viz-mode sphere_fibers`) and passes
the storage folder as `--portal-folder`. Its mode selector holds the sphere's two
visualization modes, rings and fibers; both share N's playback, stepping, the storage list,
the rotation and the empty-storage offer described under the rings mode.

Rings mode: the rings are the first K primes (`--sphere-rings`, sieved -- they are the
same at every scale). Every ring is a circle on the unit sphere through the common node
(0, 0, 1): ring p lies in the plane turned by Ry(a) Rx(a), a = 2 pi p / p_K, so the largest
ring closes the full turn and 2 lies next to it. The point of ring p has phase
2 pi (N mod p) / p from the node (exact for any N), so it stands at the node exactly when
p divides N. A ring takes part once p <= N.

- Playback (`--sphere-step`, the tab's "Playback step") walks N by 1 or from stored
  prime to stored prime; each step plays `--sphere-frames` ticks in which the points glide
  (eased) to their next position -- over the whole gap when stepping by primes -- and the
  view turns by `--sphere-spin` degrees per step.
- At a whole N the rings dividing N light up in the factor color and the node label lists
  them; an N the storage lists as prime lights the node green (its own ring too, when
  N <= p_K). The HUD names the node's rings, "no ring divides N" for a composite whose
  smallest factor is > p_K, the stored primes around N, or "primality unknown" outside the
  storage.
- The storage is read as a list of primes around N (`prime_window.py`):
  `--sphere-chunk` primes below N and from N, reloaded when N leaves them; past the
  storage's last prime playback stops. Right/Left step N by 1, Ctrl+Right/Ctrl+Left jump
  to the next/previous stored prime, Up/Down step N, Home returns to the start N, R resets
  to N = 1.
- A left drag rotates the sphere (the camera is not panned; VizMode.drag/reproject
  rebuild only the draw data), the wheel zooms, middle click fits. The far half is dimmed,
  since the sphere is drawn without a depth buffer.
- At most `--sphere-max-curves` ring curves are drawn (smallest primes first;
  highlighted rings always), `--sphere-segments` segments each; every ring always has its
  point.
- `--sphere-hide-rings` (the tab's "Draw the rings" off, both modes) draws no ring curve
  at all, highlighted ones included: only the points, the grid, the fibers and a focused
  orbit stay.
- Empty storage: the same fill offer as the other sub-tabs; Cancel starts the sphere
  without a storage (primality unknown, prime steps play by 1, Ctrl+Left/Right stay).
- Fields are remembered across restarts (`AppSettings.sphere_viz_params`, plus the
  selected `viz_mode` and `fibers`).

Fibers mode (`fibers_mode.py`, a SphereMode subclass): the same first K primes as a pencil
of orbits -- orbit i tilted by 38 + 104 frac(0.618 i) degrees, all touching the x axis at
the node -- with the same phases, plus fibers between orbit points (`--sphere-fibers`):

- Resonance: the `--sphere-visible-fibers` pairs p < q with the highest score 0.72 *
  strength + 0.28/(1 + ln pq), strength = a Gauss of width 0.115 around the multiples of
  pq; N mod pq comes from N mod p and N mod q by the CRT, so it is exact at any N. Every
  pair of the first M orbits is evaluated (M(M-1)/2 <= `--sphere-pair-cap`), plus every
  pair of the focused orbit, which gets +1. Per frame only the pairs near a multiple of pq
  or with a high base get their strength computed; the result is checked against a bound
  for every other pair and falls back to all pairs, so the selection stays exact.
- Lineage: the chain 2 -> 3 -> 5 -> ...: the fiber of p_k runs from its parent p_{k-1},
  present once p_k <= N, brightening near the multiples of p_{k-1} p_k (the same Gauss),
  in three parts proportional to the integers' shares after sieving by every prime up to
  p: the ancestors' multiples 1 - prod_{q<p}(1 - 1/q), p's own new multiples
  prod_{q<p}(1 - 1/q)/p, and what stays free prod_{q<=p}(1 - 1/q) (3: 1/2 | 1/6 | 1/3). At
  most `--sphere-max-curves` fibers (smallest primes first, plus the focused orbit's).
- Strands are great-circle arcs with a sine wobble, `--sphere-fiber-samples` points each.
- Phase: a click on an orbit point focuses its orbit (`VizMode.click`): the orbit, the arc
  from the node to its point, a tick per residue and N mod p with its angle in the HUD (in
  lineage also its three shares); a click outside the sphere clears the focus, as do N
  dropping below the focused prime and R.

## Video export

The Rings, Tree and Sphere sub-tabs each have a Video export section that renders the
visualization the form describes into an MP4 (H.264 + AAC) or WebM (VP9 + Opus) file,
without opening its window. Fields: the length in seconds (1-600) or an end N (the clip
ends on the frame where N reaches it; not in the assembly), the size (1920x1080 or
1080x1080), frames per second (1-60), the format, the quality (the codec's CRF, lower is
better; 18 for MP4 and 31 for WebM are arbitrary defaults) and, in Rings, the sound. A
field without a usable value is refused with its name.

Export asks where to save, in the storage folder under a suggested name such as
`rings_n2_30s_1080p_30fps.mp4`, and runs `renderer.py` with the tab's own launch arguments
plus `--export-video FILE` and the video flags as a process of its own, apart from the
tab's window. The view is fitted to the video size (as a middle click), playback starts at
frame 0, and frame k shows the state at k / fps: playback ticks fall on the tempo grid, a
frame catches up every tick due by then and waits for background loads, so the same
settings give the same frames and the same sound. The HUD keeps its lines without the
Running/Stopped status. With sound on, each tick's tones (the same instruments, 8 voices)
are recorded at their frame and mixed into the track; nothing is played. A playback that
stops earlier (the loaded ceiling, the end of the assembly) ends the clip there ("ended
early at N=...").

While it runs the status reads e.g. "Exporting video: 37% (frame 333/900)" and Export
reads Cancel. The file is written under a temporary name and replaces the target only
when finished; Cancel, an error or closing Atlas (the close guard asks first) leaves an
existing file as it was. The end shows the Saved dialog (OK, Open), or the error with
ffmpeg's last lines. ffmpeg is the one on PATH, else imageio-ffmpeg's (in `requirements.txt`,
so the installer and the startup check install it; also Settings > Updates). The section's fields are remembered per tab.

## Architecture

How the parts work together, what they keep and the parameters by area: `docs/design/overview.md`;
why: `docs/adr/`.

```
prime_atlas_v1.py           compatibility entry point: installed shortcuts and the in-app
                              restart name this file; it only runs prime_atlas_v2.py as
                              __main__
prime_atlas_v2.py           entry point: sys.path setup, the startup dependency check,
                              the first-run wizard, then PortalBrowserApp
                              (primeatlas/app/); holds no application state.
                              _build_gui() returns the window class, imported there so
                              importing this file needs no tkinter
primeatlas/                 backend + GUI-tab package, split into one subdirectory per
                              functional block (each with its own `__init__.py`); the
                              package's own `primeatlas/__init__.py` stays at the top
                              level and re-exports the Settings tab's pure-logic
                              pieces, plus primality testing and
                              the Goldbach structural-window backend -- see that file's
                              own docstring

  primeatlas/app/              PortalBrowserApp, the main window, split by tab: it builds
                              the seven top-level tabs (Prime numbers, Constellations
                              and Research are inner notebooks of sub-tabs; the
                              Visualization sub-tabs each launch a GPU-rendered
                              subprocess), owns the CROSS-tab pieces and otherwise
                              instantiates and wires each tab class below
  app_const.py                  shared fixed values: PAGE_SIZE / FLOOR_PAGE_SIZE (preview
                              paging), APP_UPDATE_STARTUP_CHECK_DELAY_MS
  app_dynamic.py                shared startup values: REPO_DIR, APP_SETTINGS,
                              PORTAL_FOLDER (rebound by _set_portal_folder, read by every
                              tab through a `lambda: _dyn.PORTAL_FOLDER` getter),
                              TRANSLATOR / T; opens locales/ui_state.json into
                              core/ui_state_dynamic.STORE
  app_window.py                 PortalBrowserApp(tk.Tk + the mixins below): loading screen,
                              main notebook, the totals/search and both tree-scan
                              coordinators, the "generate missing data, then retry"
                              coordinator, close guard and update auto-check at startup
  app_theme.py                  ThemeMixin: font scale (core/font_scale.py) and ttk/Tk
                              color palette
  primes_section.py             PrimesSectionMixin: Prime numbers tab + its sub-tabs,
                              primes-tree reload, "generate missing" delegates
  constellations_section.py     ConstellationsSectionMixin: Constellations tab + sub-tabs,
                              jumps between Storage and Records table, the app-level
                              "const" search completion handler
  research_section.py           ResearchSectionMixin: Research tab + its six sub-tabs
  visualization_section.py      VisualizationSectionMixin: Rings / Tree / Sphere sub-tabs
  single_tabs_section.py        SingleTabsSectionMixin: Generation, Benchmark, About tabs
  settings_wiring.py            SettingsWiringMixin: Settings tab and its wsl_helpers
                              bundle, _set_portal_folder

  primeatlas/core/             shared infrastructure used across most other blocks
  base_tab.py                   BaseTab(ttk.Frame) -- common base class for every GUI
                              tab class in this package (shared self.T assignment,
                              totals_progress spinner toggle, clipboard-copy helper)
  heading_wrap.py               a table heading wrapped to its column: greedy lines,
                              the narrowest width that keeps it to two lines, a
                              column's fitted width -- pure, no tkinter
                              (unitTests/test_heading_wrap.py)
  wrapped_heading.py            WrappedHeading -- a Treeview's heading row drawn on a
                              Canvas so a heading can take two lines (ttk headings
                              show one); mirrors the tree's heading texts, commands
                              and widths, scrolls with it, click runs the command,
                              edge drag resizes (unitTests/test_wrapped_heading.py)
  wrapped_check.py              wrapped_checkbutton -- a ttk Checkbutton whose text wraps
                              to the width it has by wrap_label.py's rule (its own
                              style carries the wraplength)
                              (unitTests/test_pipeline_form_layout.py,
                              unitTests/test_wrap_label.py)
  wrap_label.py                 WrapLabel -- the app's one static text that wraps to the
                              width it has (descriptions, hints, status lines in every
                              tab): laid out by responsive.py from the nearest box its
                              parent stretches, less paddings and the widgets beside
                              it, measured as with the page's scrollbar shown
                              (unitTests/test_wrap_label.py)
  info_tip.py                   InfoTip -- the app's one "i" marker next to a field:
                              hovering it shows how the field affects the run (the
                              Generation tab's engine selector and every engine knob);
                              with anchor= it hangs on a greyed-out field and says
                              why it cannot be changed (pt1's verify checkbox under
                              Benchmark); the popup stays inside the app window;
                              below= and delay_ms= for a tip hung on an entry
                              (unitTests/test_info_tip.py)
  elided_choice.py              ElidedRadiobutton -- a FlowRow radio whose name, when
                              wider than the whole row, is shortened with "…" and gets
                              an "i" marker; hovering shows the full name (the
                              Generation tab's Quick-gen mode row)
                              (unitTests/test_elided_choice.py,
                              unitTests/test_quick_mode_row.py)
  font_scale.py                 the font scale as a multiple of `tk scaling`, set
                              again when a display change resets it (checked at a
                              layout pass, a window activation, a key or mouse
                              press; nothing runs while idle)
                              (unitTests/test_font_scale.py)
  height_grip.py                HeightGrip, the app's one height control (re-exported
                              by widgets.py): a drag handle under a terminal, list,
                              table, multi-line field or chart, its height remembered
                              per place (unitTests/test_layout_memory.py)
  layout_const.py               the default layout: every height grip's default, min
                              and max (lines, or pixels for a chart), the remembered
                              sash share, the main window (maximized, 1280x680
                              normal); Settings > General > Default layout returns
                              to it
  layout_memory.py              the remembered layout in ui_state.json ("layout."
                              keys): grip heights, terminals shown/hidden, sash share,
                              window size/position/state, saved on the person's own
                              action (a default never stored), reset_layout()
                              (unitTests/test_layout_memory.py, test_layout_app.py)
  responsive.py                 the layout coordinator: elements whose arrangement
                              depends on their width (FlowRow, the Prime numbers tree
                              pane) are laid out top-down, outer before inner, once
                              per width or content change and never from their own
                              height; a width change waits DEBOUNCE_MS, a pass runs at
                              most MAX_ROUNDS rounds of ever deeper elements and logs
                              a loop instead of hanging; Item.watch() lets the width
                              of another box trigger an element; width_class() names
                              the window's width band; apply_min_width() keeps the app
                              window at least MIN_WINDOW_WIDTH (800 px) wide, the
                              narrowest width of the layout map
                              (unitTests/test_responsive.py;
                              every tab fits 1280x720 in Polish and English at font
                              100 % and 125 %, and 1920/1280/1000/800 px and back:
                              unitTests/test_small_screen_layout.py)
  number_text.py                read_number -- the reader of every number field: a
                              whole number in any common notation (grouping of any
                              country, powers, superscripts, scientific, pasted
                              forms), exact, no eval; ok / ambiguous (its readings)
                              / invalid (its reason) (unitTests/test_number_text.py)
  number_format.py              whole(n), decimal(x, places), compact(x, places) (a
                              chart's short form from a million up: 1,18 G) -- the
                              one formatter of
                              numbers shown to a person, in the notation of the UI
                              language (pl 1 234,5; en 1,234.5) or the one picked in
                              Settings > General; logs, files and command lines keep
                              Python's own (unitTests/test_number_format.py, which
                              also guards every f-string of primeatlas/)
  number_format_dynamic.py      STYLE -- the notation the app runs in (English until
                              app_dynamic or the renderer applies the saved choice)
  long_number.py                shown(n, T) -- a number past SHORT_DIGITS (1000) digits
                              as its first 12 and last 6 digits and the digit count,
                              for a widget: Tk lays out a widget's whole text again on
                              each change of its look (unitTests/test_long_number.py)
  number_field.py               attach(entry, T, purpose) -- the app's one number field (Entry
                              or Spinbox, whole or fraction, words like Auto): red
                              when invalid, a "Could be" popup with the readings
                              when ambiguous, red outside its range, a hover tip
                              of its purpose (field_tip.* key), range and accepted
                              forms; attach_pair makes a From <= To pair
                              (whole_value/follow); refuse_problem stops an action on a
                              red field it reads, given as variables or
                              widgets (unitTests/test_number_field.py; the
                              Generation and Research actions:
                              unitTests/test_field_refusal_app.py; the
                              Visualization ones:
                              unitTests/test_field_refusal_viz_app.py; the
                              Constellations, Primes, Primality, Benchmark and
                              pager ones:
                              unitTests/test_field_refusal_tools_app.py; the
                              Settings ones:
                              unitTests/test_field_refusal_settings_app.py; every Entry
                              and Spinbox is a number field or marked why not:
                              unitTests/test_number_field_coverage.py; the app's
                              195 fields: unitTests/test_number_fields_app.py)
  threads_field.py              ThreadsField -- the app's one thread-count control (a
                              Spinbox over a form variable it does not own): words
                              (Auto, Max) shown with their count, "Max (8)", the list
                              1..WSL's CPU count, a larger number turned into Max or
                              the count (unitTests/test_threads_field.py; the four
                              fields of the app: unitTests/test_threads_fields_app.py)
  threads_choice.py             the text rules of ThreadsField (labels, fit to the CPU
                              count, the list), no tkinter
  cpu_dynamic.py                WSL_CPUS -- the CPU count WSL reports, read once at
                              startup in the background and refreshed by each launch
                              and the About tab's read; tells every ThreadsField
  hardware_details.py           CPU/RAM details by one hidden PowerShell Get-CimInstance
                              call, no admin: CPU model, maker, family, cores,
                              threads, base clock, L2/L3; RAM size, modules, type,
                              configured MT/s; xmp_hint() (speed above JEDEC); no
                              serial numbers (unitTests/test_hardware_details.py)
  hardware_dynamic.py           DETAILS -- those details, read once at startup in the
                              background, refreshed by the About tab's read
  machines_file.py              benchmark_machines.json at the storage root: per
                              machine_id a history of entries (since, auto details,
                              typed values, asked); record(), set_manual(),
                              entry_for(), merge() for backups; atomic writes, a
                              broken file is never overwritten
                              (unitTests/test_machines_file.py, test_machines_backup.py)
  open_path.py                  a file or folder opened in its default program;
                              open_folder() for the Folder buttons (a missing folder
                              is a message, never created); SavedDialog/show_saved(),
                              the "Saved" message after an export with OK and Open
                              (unitTests/test_open_path.py)
  pager.py                      the app's one page navigation: Pager (Prev, Next,
                              "Page X / Y", then Page:/field/Go; the page field takes
                              1..page count), ListPager (a list in a listbox, a page at
                              a time) and FloorPages (the lazy floor tree: a floor lists
                              its rows on opening, keeps its own page, drops them on
                              closing; Prime numbers, Benchmark, Constellations
                              Storage) (unitTests/test_pager.py)
  widgets.py                    small generic tkinter helpers with no
                              application-specific state; FlowRow is the app's one
                              wrapping row: items wrap whole onto the next line where
                              the row runs out of width, laid out by responsive.py
                              (page navs, rows of fields and buttons in every tab);
                              flow_group(), a label with its field moving as one item;
                              status_flow_row(), a status text followed by buttons;
                              FitLabel, a FlowRow label that wraps to the row;
                              ScrollablePage.steady_width(), the page width wrapped
                              content is laid out for; keep_sash_share() keeps a
                              panedwindow's first pane at its share of the width
                              across resizes (Constellations > Storage);
                              disable_notebook_wheel()
                              keeps the mouse wheel from switching notebook tabs
                              app-wide; HeightGrip is the app's one
                              height control -- a drag handle under every terminal,
                              list, table, multi-line field and chart that sets its
                              height in lines (pixels for a chart); the widget is
                              exactly that tall, never stretched to the page, and the
                              height is remembered per place (layout_memory.py; no
                              vertical paned windows anywhere; the Records table keeps
                              a dragged height across rescans); ScrollablePage is the app's one page
                              container (every sub-tab of Prime numbers, Constellations,
                              Research and Settings, plus Generation, the visualization
                              tabs, Benchmark and About): its scrollbar and ScrollPad
                              appear only while the content is taller than the window,
                              re-checked on every resize, content or font change, and a
                              page that fits stretches its content to the window;
                              scroll_to(widget) brings a widget to the top of the view
                              (the pt1 checkbox's hint link to Section D);
                              ScrollPad is the strip next to that scrollbar where the
                              mouse wheel always scrolls the page itself -- as does the
                              wheel over the scrollbar; its width is a user setting
                              (Settings > General > User interface) that
                              set_scroll_pad_width() applies live to every pad; the
                              wheel over an enabled spinbox or drop-down list steps
                              its value and leaves the page still; route_wheel() is the
                              one app-wide wheel binding, routing each turn to the page
                              under the pointer
                              (event_over_own_scroller);
                              StripedTreeview is the app's one table class (every
                              second visible row striped, restriped after inserts and
                              node open/close; scroll_to_top() puts a row first in view,
                              with blank unselectable pad rows after the last row when
                              needed, which the Benchmark run table does on selection); RevealFrame keeps a preview list and
                              its page nav hidden until something is selected (Prime
                              numbers and Constellations Storage panes)
  theme.py                      light/dark palette DATA plus adjusted_palette(), which
                              applies the per-theme background/text brightness shifts
                              (Settings > General > User interface) -- the actual
                              ttk.Style()/option_add() application, the Hint.TLabel
                              (secondary text), bold Status.TLabel, Title.TLabel and
                              Link.TLabel (About tab) styles and the
                              font-size `tk scaling` live in PortalBrowserApp's
                              _apply_theme() and font_scale.py, which need a live Tk
                              root this module deliberately never touches
  i18n.py                       Translator: loads one of two static locale files
  windows_hardware.py           Windows OS, CPU model, physical cores (ctypes
                              GetLogicalProcessorInformationEx), threads and RAM
                              total/free (GlobalMemoryStatusEx); no admin, no WSL;
                              this_machine_id(): 12 hex digits of the SHA-256 of
                              the MachineGuid, the machine_id of benchmark rows
  cpu_load.py                   whole-Windows CPU counters (GetSystemTimes) and the
                              app-wide sampler started with the app: the busy share
                              over the seconds before a launch
  background.py                run_in_background()/PersistentWorker -- shared
                              background-job helpers used by any tab that launches a
                              one-shot call or a queue of same-kind jobs off the Tk
                              main thread; error_text() for an exception as one line
  pdf_table.py                  the paginated data table of both PDF reports: column
                              widths from the longest value, headers wrapped at "_",
                              column bands repeating the key columns when the table is
                              wider than the page; cells of a column may link to a
                              named destination
  pdf_writer.py                 a minimal, dependency-free PDF writer (text, lines,
                              filled rects, basic pagination, links to named
                              destinations; text folded to ASCII, the no-break space
                              of digit groups to a space) shared by the Benchmark
                              tab's export and the Constellations Records table's
                              export
  progress_bar_owner.py         claim_progress_bar()/owns_progress_bar()/
                              release_progress_bar() -- arbitrates writes to the one
                              shared totals_progress bar across every tab/coordinator
                              that drives it, so independent writers (a floor-totals
                              scan, a search box, a Generation run, ...) never silently
                              overwrite each other's display; pump_indeterminate() runs
                              the busy animation and show_fraction() stops it before
                              showing a real fraction
  storage.py                    the core prime-window storage layer (listing floors/
                              files, totals caches, format_duration/format_bytes)
                              shared by several tabs, not specific to any one;
                              lists the D store by default (every consumer reads D
                              only) and both stores on request, keeps a floor's P
                              totals beside its D totals, outside the floor and
                              global totals; disk_footprint() gives the Files /
                              Size columns and the status bar's disk total over both
                              stores
  app_icon.py                   the globe icon for every window (Tk: main window, WSL
                              wizard; GLFW: the visualization renderer) plus the process AppUserModelID
                              without which the taskbar shows pythonw.exe's Python icon
                              (the installer's shortcuts carry the same ID); best-effort,
                              never raises, no Pillow needed
  assets/                       primeatlas.ico (16-256 px), primeatlas_256.png, raw
                              primeatlas_{16,32,48}.rgba for GLFW, and the 1024 px master
                              primeatlas_icon_source.png -- all generated by
                              installer/make_icons.py
  version.py                    the version read from CHANGELOG.md: release (newest
                              "## X.Y.Z" heading) + merges since it ("X.Y.Z+N"), for the
                              main window title and About tab; version_label() adds the
                              checked-out commit, read from .git without running git
                              (a linked worktree's branch refs via its commondir)
  app_settings.py               AppSettings -- configurable storage path, persisted
                              OUTSIDE the portal folder itself (see that module's
                              docstring for why), plus the per-install UI preferences
                              (language, theme, per-theme brightness, font size,
                              scroll-area width, update checks), and the visualization
                              tabs' last fields and Video export fields
  ui_state.py                   UiStateStore + remember(): every remembered form field
                              (Quick-gen, Generation forms, Research, Constellations,
                              Primality, primesieve calculator, Benchmark) in one
                              per-install locales/ui_state.json, restored when a tab is
                              built, saved on change (debounced), flushed on close
  ui_state_dynamic.py           STORE -- the app's UiStateStore (in memory until
                              app_dynamic opens the per-install file)
  theme_dynamic.py              THEME -- the theme the app runs in (the default until
                              app_dynamic sets it), for colors chosen per theme
                              outside primeatlas/app/ (Benchmark line colors)
  ui_state_store.py             UiStateStore -- the flat {key: value} JSON file, debounced
                              atomic writes, remove()/remove_prefix(); no tkinter
                              import (app_dynamic opens it before any window exists)
  totals_search_coordinator.py TotalsSearchCoordinator -- the two PersistentWorkers
                              (floor-totals scanning, prime/constellation search)
                              owned outside PortalBrowserApp;
                              shared by the Prime numbers tab's tree,
                              the Benchmark tab's grand-total line, and the Prime
                              numbers/Constellations search boxes
  locales/                      strings_en.json, strings_pl.json, app_settings.json

  primeatlas/primes/            "Prime numbers" tab's own Storage sub-tab
  primes_tab.py                 PrimesTab -- Prime numbers -> Storage sub-tab; tree
                              columns are sized to their content, the tree pane is
                              pinned to that width (window resizes go to the
                              detail pane, sash drags snap back; a window too
                              narrow for it gets a horizontal scrollbar) and
                              "Generated (UTC)" is the last column, shown only
                              while an open floor lists its files (with the D/P
                              column -- D, P or D/P -- D and P windows listed
                              together by offset);
                              a "P primes" column shows each floor's P total while
                              any floor has one; "Verify P against D" runs
                              dp_verify.verify_floor() over the active floor
                              (unitTests/test_primes_tab_dp.py)
  primes_tree_coordinator.py    PrimesTreeCoordinator -- background floor-list
                              scan/reload logic for this tab's own tree, kept out of
                              PortalBrowserApp

  primeatlas/constellations/    "Constellations" tab
  constellations_hits_tab.py    ConstellationsHitsTab -- Constellations -> Storage
  constellations_calc_tab.py    ConstellationsCalcTab -- Constellations -> Constellation
                              calculator; search_query() -- the Storage search box's
                              text for a row: its digits, or past 1000 digits the short
                              expression 10^e+(offset)+d
  pattern_picker.py             PatternPicker -- the one catalog pattern control (k
                              dropdown -> variant dropdown + offsets/record line),
                              used by the Calculator, Generation's k-tuple section and
                              Rings' line mode
  constellations_records_tab.py ConstellationsRecordsTab -- Constellations -> Records
                              table
  constellations_density_tab.py ConstellationsDensityTab -- Constellations -> Density
  density_scan.py               covered spans of a floor's done windows and the hits
                              inside them, per floor and variant (no tkinter)
  hl_density.py                 Hardy-Littlewood constant and integral of
                              1/(ln t)^k (no tkinter, no I/O)
  density_chart.py              Canvas chart of hits / prediction per floor
  constellations.py             constellation (k-tuple) hit storage: listing, search,
                              PDF/CSV export
  constellations_tree_coordinator.py ConstellationsTreeCoordinator -- background
                              floor-list scan/reload logic for this tab's own hits
                              tree, direct sibling of primes/primes_tree_coordinator.py

  primeatlas/research/          "Research" tab's six sub-tabs (UI/pure-logic pairs)
  research_goldbach_tab.py, research_goldbach.py
                              ResearchGoldbachTab (UI) / storage-bridging layer over
                              goldbach_window.py's pure arithmetic -- Research -> Goldbach
                              ("Check window" field, results table, CSV export, an Open repository button)
  goldbach_viz_section.py       GoldbachVizSection mixin: the Visualize Toplevel (od/do
                              range, OLD BASE chip and sums-grid row pagination, Canvas
                              diagram of the both-base window)
  goldbach_decompose_section.py GoldbachDecomposeSection mixin: "Show all
                              decompositions" detail Toplevel, paged prime pairs of one n
  goldbach_worker_section.py    GoldbachWorkerSection mixin: the tab's PersistentWorker
                              job (window/viz/decompose ops) and its result/progress
                              callbacks
  goldbach_paging.py            page sizes shared by the Goldbach views and the job
                              (rows per Visualize page, pairs per decompose page)
  goldbach_window.py            Goldbach strong-window check/visualization core
                              arithmetic (see "Features" above) -- reads primes from
                              the on-disk archive via the same source_primes format
                              the Prime numbers tab browses
  research_squares_tab.py, research_squares.py, squares_window.py
                              ResearchSquaresTab (UI) / storage-bridging layer /
                              Square intervals check+custom-formula core arithmetic --
                              Research -> Square intervals
  research_polynomials_tab.py, research_polynomials.py, polynomials_window.py
                              ResearchPolynomialsTab (UI) / storage-bridging layer /
                              Prime-generating polynomials prime-count/density core
                              arithmetic -- Research -> Prime-generating polynomials
  research_gaps_tab.py, research_gaps.py, gaps_window.py
                              ResearchGapsTab (UI) / storage-bridging layer / Prime gaps
                              + Andrica/Firoozbakht/Cramer overlay core arithmetic --
                              Research -> Gaps
  research_pi_approx_tab.py, research_pi_approx.py, pi_approx_window.py
                              ResearchPiApproxTab (UI, incl. the primecount install-
                              offer dialog) / storage-bridging layer / li(x)/R(x)-vs-
                              real-pi(x) core arithmetic, incl. this project's own
                              pure-Python exponential-integral (Ei) power series and
                              Gram-series zeta(s) -- no scipy/mpmath dependency (see
                              "The primecount data source" above) -- Research ->
                              pi(x) approximations
                              (research_squares.py/research_polynomials.py/research_
                              gaps.py/research_pi_approx.py are thin storage-bridging
                              re-exports of research_goldbach.py's own read_is_prime_
                              from_storage/MissingStorageRangeError -- that reader's
                              logic isn't Goldbach-specific, so these four reuse it
                              rather than duplicating it, unlike each sub-tab's own
                              deliberately-duplicated sieve_is_prime)
  research_ceiling.py           CeilingError (a run past a ceiling: primes, rows,
                              interval total, checkpoints) and its translated text,
                              shared by Polynomials, Squares and pi(x)
  research_const.py             the defaults of the Research ceilings (sieve bound,
                              rows, interval total, checkpoints, Goldbach window and
                              decompose n) and LIMIT_FACTOR, how far Settings > Limits
                              lets one rise
  research_dynamic.py           the Research ceilings in use, read at call time
  research_limits.py            the ceilings' names, range check, apply() and
                              apply_saved() from AppSettings
  research_formula.py           compile_formula: the f(n), a(n), b(n) fields read as n,
                              whole numbers and arithmetic (^ a power, exact /), every
                              value capped at 100,000 digits; FormulaError and its text
  research_irreducibility_tab.py
                              ResearchIrreducibilityTab -- Research -> Irreducibility:
                              an Open repository button, seven
                              sub-tabs built from the files below
  irreducibility_radices_view.py, irreducibility_compare_view.py,
  irreducibility_comb_view.py, irreducibility_ranges_view.py,
  irreducibility_arith_view.py, irreducibility_primality_view.py,
  irreducibility_multiplicative_view.py
                              the seven sub-tabs: radices of lo..hi and interval atoms /
                              A vs B in block layouts / a mod b read from two sech combs /
                              W of a layout, parameter sweep, fit to a number /
                              operations on the residues of A and B / whether A is
                              prime, read from its residues (run in slices, Stop) /
                              one cycle of g mod q, the step reaching N mod q and
                              whether N is a square mod q
  irreducibility_numbers.py   IrreducibilityNumbers: A, B and their layouts (shared,
                              remembered fields, layout minima and maxima), layout
                              text with long blocks and block lists shortened
  irreducibility_widgets.py, irreducibility_draw.py
                              wrapped label, remembered entry, the refusing command of
                              a button or Enter, read-only output text /
                              Canvas chips, dials, the two combs and the comb of
                              modulus q - 1 with the returns to 1
  irreducibility_cases_window.py
                              CasesWindow: every case of a self-test (result read from
                              residues next to the integer result, 'only errors'
                              filter, the residues of the selected case)
  irreducibility_core.py, irreducibility_residues.py, irreducibility_comb.py,
  irreducibility_multiplicative.py
                              mirrors of Defs.lean / SechComb.lean / Multiplicative.lean:
                              residues, Euclid, radices, multiplicative counting; mixed
                              radix, comparison, blocks, interval atoms, arithmetic and
                              primality (isPrimeRes) on residues; the sech comb; one
                              cycle of g mod q, its order, Auto g, the discrete-log step
                              and its parity. Nothing here forms the product of the
                              moduli, takes a power or uses a list of primes or a
                              primality test
  irreducibility_layout.py, irreducibility_ops.py, irreducibility_rhythm.py,
  irreducibility_primality.py, irreducibility_selftest.py
                              value side: block layouts, W, fit_for, sweep / the
                              Arithmetic operations with periods and appended powers /
                              the preperiod and period of A ⊗ B and A^e from the
                              factorization of the block members / an isPrimeRes run
                              advanced in slices / random self-tests
                              (comparisons, operations, primality, square readings)
                              checked against integers

  primeatlas/generation/        "Generation" tab
  generation_tab.py             GenerationTab -- the Generation tab: builds the Quick-gen
                              panel and Sections A-C, owns the state they share and
                              the WSL runner factory (_new_wsl_runner); the parts
                              below are its mixins, window_planning.py ...
                              run_output.py the pure-logic backend. The three independent engines (loop/quick-gen
                              family, constellation search, k-tuple sieve) share one
                              totals_progress bar and one output-parsing pipeline, so
                              only one may run at a time: starting any engine
                              hard-locks every other engine's Run/Generate buttons
                              (including the Quick-gen panels' own "Generate" buttons,
                              not just the lower-level loop_run_btn) via
                              _lock_other_run_buttons/_unlock_other_run_buttons,
                              rather than isolating their state.
  quick_gen_panel.py            QuickGenPanel mixin: the Quick-gen panel's shared
                              Variables, per-mode frames (Floor only/Range/
                              Exploration/Hybrid/primesieve/cudasieve/Pseudosquares),
                              width caps and validators, RAM/CPU/storage Auto buttons
                              (Exploration's re-splits iterations x width under the
                              widest run: exact total, else fewest runs, else as
                              typed); every
                              Floor field is a spinbox (_floor_spinbox); the
                              Benchmark checkbox next to Generate
                              (unitTests/test_benchmark_mode_controls.py,
                              unitTests/test_quick_auto_split.py)
  quick_gen_runs.py             QuickGenRuns mixin: Generate/Stop and one apply-and-run
                              launcher per engine (loop, primesieve, Hybrid,
                              cudasieve, orchestrator-direct window range), gap
                              filling, multi-step start_storage_fill
  pi_count_notice.py            whether a run counts pi(L) from zero (no
                              sieving-prime cache on its floor, or a run below it)
                              and the time of that count -- pure, no tkinter
  pi_count_notice_controls.py   PiCountNoticeControls mixin: the pi(L) notice
                              ([Enable] / [Leave disabled]) before such a run
                              (unitTests/test_pi_count_notice*.py)
  quick_gen_pseudosquares.py    QuickGenPseudosquares mixin: Quick-gen's Pseudosquares
                              mode (Floor/From/Width, count/print, Threads Auto or a
                              number), launches pseudosquares_native.py on the shared
                              runner; Benchmark shown checked and locked (unitTests/
                              test_pseudosquares_controls.py)
  native_plan.py                a native run's range from its fields (Pseudosquares,
                              primesieve with Native on): From's floor and window,
                              kept in the floor and under the program's stop
                              (~1.73·10^33 / 2^64 - 1); never reads the storage --
                              pure, no tkinter (unitTests/test_native_plan.py)
  quick_gen_plan.py             QuickGenPlan mixin: Quick-gen fields -> one launch;
                              Generate's guards and mode match
                              (_on_quick_generate_clicked), a planner per mode
                              (_plan_quick_<mode>), the shared literal-range launch
                              (_quick_gen_plan_literal_range, _launch_literal_plan)
                              (unitTests/test_quick_gen_plan_split.py)
  loop_section.py               LoopSection mixin: Section A, the orchestrator_loop_v2.py
                              form (Advanced: four framed groups -- range, parallelism,
                              pi(L_final) counting, sieve engine -- sized for a Full HD
                              screen at 150 % scaling), its console, Run/finish/poll
                              handlers and the floor-totals bump after a run
                              (unitTests/test_pipeline_form_layout.py)
  constellation_section.py      ConstellationSection mixin: Section B, the
                              constellation_finder_v2_3.py form and console, batched
                              launches, graceful Stop via STOP_REQUEST.txt,
                              checkpoint-verified auto-retry (its CONSTELLATION_*
                              constants live here)
  ktuple_section.py             KtupleSection mixin: Section C, the ktuple_sieve_v2_2.py
                              form (pattern via PatternPicker, strategy, Advanced),
                              Run/Auto/Stop/finish
  verify_section.py             VerifySection mixin: Section D, pt1_verify_store.py or
                              v73_verify_store.py (method pt1.1 proof / v7.3 sieve,
                              floor, the window width with Auto and the split into
                              windows of the floor's first island (each recounts the
                              other), how many windows to verify now (empty and greyed
                              out without a P file), threads Auto/Max/n, the estimate of both
                              methods; pt1's B and chunk from the pipeline form), Stop
                              via the generation stop request
                              (unitTests/test_verify_windows_field.py)
  verify_plan.py                Section D's method, floor and Threads Auto/Max/n as the
                              scripts' arguments (unitTests/test_verify_plan.py)
  verify_width.py               Section D's island (the first run of adjacent P files,
                              file width = smallest gap, the first file read for a
                              wider one) and its verification
                              windows: the width range, fitting, Auto by method, the
                              v7.3 RAM cap, windows and files
                              (unitTests/test_verify_width.py)
  verify_estimate.py            Section D's rough time of each method from
                              benchmark_log.csv: the proof by the last pt1_verify row,
                              each sieve pass by the floor's v7.2 row nearest in width
                              (unitTests/test_verify_plan.py)
  run_progress.py               GenerationRunProgress mixin: output-queue draining into
                              consoles, the shared progress bar and status text
                              (_update_shared_progress_from_generation_chunk), the
                              cross-engine Run lock, constellation elapsed/ETA, a
                              sieve run's running time and ETA in the status text
                              (unitTests/test_run_eta.py)
  run_eta.py                    remaining time of a running run from the time model:
                              modelled iterations advanced by the progress lines,
                              scaled by the measured pace from 10 % of the model on
                              -- pure, no tkinter (unitTests/test_run_eta.py)
  window_planning.py            window/floor arithmetic: continuation point, first gap,
                              stored windows of a range, window count and edge
                              trimming per engine store, range -> whole
                              windows and per-floor launches (plan_storage_fill),
                              one-window Hybrid targets, totals bumps from new
                              benchmark rows, primesieve/CUDASieve range limits;
                              QUICK_FLOOR_MAX and QUICK_NUMBER_MAX (its top number)
  quick_number.py               _eval_quick_number, the value of a number field
                              (core.number_text; unitTests/test_quick_number.py)
  generation_settings.py        the Generation forms' values in the remembered-fields
                              store (generation.<section>.<field>) over
                              DEFAULT_GENERATION_SETTINGS; one-time copy of a storage
                              folder's legacy .portal_generation_settings.json
  wsl_command.py                Windows -> WSL paths, .generation_logs/ log/exit files,
                              the logged `wsl.exe -e bash -c` wrapper with its env
                              prefix (build_wsl_logged_command), which names the
                              machine id, the CPU load before the launch and the
                              run's .load file (prime_sieve/run_load.py)
  logged_runners.py             WslLoggedRunner (log-file tailing; keeps the run's
                              .load file of CPU counters) and LocalLoggedRunner
                              (piped local subprocess)
  engine_argv.py                script paths and argv builders for every engine and
                              tool launched in WSL, constellation checkpoint read,
                              pip-install argv
  wsl_blocking.py               hang-safe Popen()+poll()-loop WSL calls for CUDASieve's,
                              primecount's and Pseudosquares Prime Sieve's
                              status/install/query, and root shell commands
                              (run_cudasieve_wsl_blocking, run_primecount_wsl_
                              blocking, run_primecount_install_wsl_blocking,
                              run_pseudosquares_status_wsl_blocking,
                              run_pseudosquares_tools_install_wsl_blocking)
  wsl_resources.py              WSL RAM/CPU probes, the free RAM every RAM budget
                              is a share of (the lower of WSL's MemAvailable and
                              Windows' free RAM), the window/worker Auto
                              recommendations and the workers field as a count
                              (a number, or Max = WSL's CPUs probed at launch)
                              (unitTests/test_pipeline_form_layout.py)
  run_output.py                 regexes for the engines' progress lines and the short
                              ETA duration format
  close_guard.py                closing the main window while a Generation-tab job
                              or a video export runs: Yes/No dialog (default No) with
                              each job's stage and each export, on Yes every export
                              cancelled and the save-point stop of every job, a Stopping
                              window with live stages and Close now, each stopped
                              job's console saved to .generation_logs/closed_*.log,
                              then the app closes (docs/design/flows/close-guard.md;
                              unitTests/test_close_guard.py)
  generation_console.py        stacked/detachable live-output console (Clear, Open in
                              new window, a HeightGrip under the output) -- every in-app terminal: the Generation tab's
                              loop/constellation/k-tuple sections, the visualization
                              tabs' HUD consoles and the Settings tab's restore/full-
                              backup/integrate/installer logs
  generation_offer_coordinator.py GenerationOfferCoordinator -- the three "offer to
                              generate this missing fragment, then let the caller
                              re-check" bridge methods, kept out of PortalBrowserApp,
                              plus offer_fill_storage_range
                              (the visualization's empty-storage fill: plan_storage_fill
                              run through GenerationTab.start_storage_fill, one
                              _launch_direct_window_range step per finished run)
  hybrid_controls.py            Hybrid mode's own debounced reach-preview/auto-fit UI
                              logic, kept in its own file since it runs its preview
                              calculation off the Tk main thread
                              (unitTests/test_background_polls.py)
  run_guard.py                  tkinter-free close-guard logic: a job's stage from its
                              output tail, the generation stop request, the
                              active-run marker (.generation_logs/ACTIVE_RUN.json)
                              and the start-up recovery of a run the GUI never saw
                              finish (totals from its benchmark rows, or cut windows
                              deleted + floor recount) (unitTests/test_run_guard.py)
  run_guard_controls.py         GenerationTab mixin: one launch path for Generation
                              runs (marker, stop request cleared), the save-point
                              Stop (stop request + kill of the scanner only; second
                              Stop or a non-orchestrator engine: hard stop), the
                              interface close_guard.py drives, start-up recovery
                              (unitTests/test_close_guard_wiring.py)
  run_budget.py                 window count (and v5 bucket memory) of one sieve run
                              (pt1: the per-run cap, no RAM limit):
                              the smaller of a floor-scaled target (v4.1: 1000; v5:
                              grows with the run's fixed cost, knob = windows at floor
                              25, default 5000) and what fits in the RAM budget
                              (percent of the free RAM, the lower of WSL's and Windows', default 50) (v5 footprint = odd-only buffer + buckets + overhead;
                              buckets shrink first when RAM is short); used through
                              engine_options.recommend() and by
                              recommended_max_windows (v4.1)
                              (unitTests/test_run_budget.py)
  generation_const.py           the ceilings of the Generation forms' number fields
                              (engine knobs, pipeline form, k-tuple form)
  engine_options.py             sieve engine choice (v4.1 / v5 / v6 / v7 / pt1, default v7) and
                              perf knobs (v5 and v6 each: segment KiB, bucket region KiB,
                              bucket memory MiB, windows per run at floor 25, pieces per
                              thread; pt1: sieve limit B, chunk KiB, the verification
                              P -> D checkbox; v4.1, v5, v6: RAM
                              budget %) as persisted in the Generation settings: parsing,
                              the knob profile applied for the run's width, per-run
                              window cap (v4.1 1000, others 100,000), v7's widest run
                              for Auto and the width proposal (default 10,000 windows),
                              run sizing for the Auto button and Restore, and the
                              launch env
                              (PRIMEATLAS_SCANNER_VERSION, PRIMEATLAS_V5_*,
                              PRIMEATLAS_V6_*, PRIMEATLAS_PT1_*) that build_wsl_logged_command puts in
                              front of every orchestrator launch -- the same variables
                              are the CLI for runs started by hand
                              (unitTests/test_engine_options.py)
  engine_presets.py             knob profiles of v5 and v6 (Auto, Old, New, Intermediate,
                              Custom): the measured segment / region / bucket /
                              pieces sets, Auto's per-engine segment and bucket steps
                              by the run's window count
                              (unitTests/test_engine_presets.py)
  engine_fields.py              EngineFields -- the pipeline form's engine Combobox
                              (with the engine's code version, e.g. v5 -> v5.2) and
                              the knob Entries of the selected engine only, each with
                              an InfoTip; v5 and v6 have separate knob sets (their
                              best values differ) and a profile list per engine; the
                              Quick-gen Width cap and the
                              continuation / gap / trim planning follow the selected
                              engine
                              (unitTests/test_engine_gui_wiring.py)
  time_model.py                 time model of one run calibrated from benchmark_log.csv:
                              prep cost F = k(floor) * pi(L) (L = isqrt(top), pt1: B;
                              pi exact at powers of ten, else Riemann R(x)), sieving and
                              added write time per number; per measured floor from its
                              runs (two widths split F and the per-number cost), other
                              floors interpolated; only this computer's rows (other
                              machine_id left out, blank kept); estimate of one run (prep, sieve,
                              write, run, per window, gross and net n/s), of a floor's
                              measured runs and of a whole floor
                              (unitTests/test_time_model.py)
  run_ram.py                    predicted peak RAM of one run (run_budget footprint with
                              the knobs the run launches with; pt1: none), whether a
                              run (times its parallel instances) is over the RAM
                              budget, and the widest run that fits it, which caps the
                              Time simulation's width slider
                              (unitTests/test_run_ram.py,
                              unitTests/test_generation_ram_guard.py)
  time_simulation_window.py     TimeSimulationWindow -- Toplevel with the floor and run
                              width sliders (log scale up to the engine's cap, lowered
                              to the widest run in the RAM budget) bound both ways to
                              the Quick-gen Floor/Width fields, the shared engine
                              selector, the time_model results and the predicted RAM
                              (GB, % of the free RAM, an over-budget flag and an
                              InfoTip on the budget); reads the log on open and again
                              when a run ends (reload_log(), called from
                              _on_loop_finished), never writes it
  time_simulation_controls.py   GenerationTab mixin: the Quick-gen "Time simulation"
                              button, one window at a time, rebinding to the Explore
                              mode's own Floor/Width pair; reads the free RAM on a
                              background thread when the tab is built, when the window
                              opens and when a run ends
                              (unitTests/test_time_simulation.py,
                              unitTests/test_background_polls.py)
  engine_advisor.py             engine proposal for one run: every own engine that fits
                              the floor, width and RAM budget, timed by time_model
                              (seed rows until the log has two); the fastest
                              deterministic one unless pt1 with BPSW is faster by the
                              BPSW offset; guest tools only as a line with their
                              measured speed-up, never the proposal
                              (unitTests/test_engine_advisor.py)
  engine_advisor_seeds.py       measured seed rows (v7, pt1, pt1-pss) that time an engine
                              until the log calibrates it
  engine_advice_text.py         texts of a proposal: engine, time and reason, the BPSW
                              warning, the guest line
  engine_advice_view.py         EngineAdviceView -- the proposal line, its Use button, the
                              warning and the guest line
  engine_advice_controls.py     GenerationTab mixin: the proposal under each Quick-gen
                              panel copy (Floor, Explore) and in the Time simulation
                              window from one source, timed from the run's real start
                              (typed starting point or the store's continuation), the
                              advanced form's BPSW offset field, the log reread when a
                              run ends; confirm_ram_budget(): Generate asks before a
                              run over the RAM budget; the width proposal line
                              (width_advisor.py) under the engine line, its cap from
                              the engine ceiling and the RAM budget, its Use button
                              (unitTests/test_engine_advice_gui.py,
                              unitTests/test_width_advice_gui.py)
  width_advisor.py              width proposal for the Quick-gen fields: a benchmark
                              run at 10^11 numbers (capped), Explore's total range in
                              fewer, wider runs (plan_split: exact total, else fewest
                              runs; shared with Explore's Auto); nothing for a Floor
                              run writing into
                              the storage -- pure, no tkinter
                              (unitTests/test_width_advisor.py)
  width_advice_text.py          text of a width proposal: speeds or total times
  width_advice_view.py          WidthAdviceView -- the width line and its Use button
  target_planner.py             target-set planner: parses the target list (center, radius
                              and engine per line), maps targets to windows (split at floor
                              boundaries, stored windows dropped), groups the blocks into
                              Atlas runs or Pseudosquares runs with the fewest seconds
                              (dynamic programming, Atlas span within the cap), targets
                              naming an engine in a lane of their own -- pure, no tkinter
                              (unitTests/test_target_planner.py)
  target_plan_costs.py          the planner's costs from time_model: one Atlas run of the
                              selected engine (writing) and one Pseudosquares print run
                              (count calibration as fallback)
                              (unitTests/test_target_plan_costs.py)
  target_plan_text.py           texts of the planner: bad lines, table rows, summary
                              (unitTests/test_target_plan_text.py)
  target_planner_example.py     the example target list: its text, and its copy written
                              into the storage folder when missing, never overwritten
                              (unitTests/test_target_planner_example.py)
  target_planner_example.txt    the example target list itself
  target_planner_view.py        TargetPlannerView -- the collapsible section: how-to,
                              targets field, Insert example, Load file, Plan, table,
                              summary, Use
  target_planner_section.py     GenerationTab mixin: Plan with the selected engine (and the
                              engines targets name), its RAM-budget cap and its store; Use
                              fills Quick-gen (Floor mode or Pseudosquares print) and
                              selects a named engine; Load file opens in the storage folder
                              (unitTests/test_target_planner_gui.py)

  primeatlas/visualization/     "Visualization" tab -- a container notebook with one sub-tab
                              per visualization; each sub-tab launches the shared GPU
                              renderer (shared/renderer.py, moderngl/GLFW) as a separate
                              native Windows subprocess in its own --viz-mode, and
                              exchanges state with it over stdin/stdout (HUD JSON,
                              pause/resume commands) rather than building the
                              visualization itself as tkinter widgets; see "Ring
                              visualization" above
  mode_registry.py              MODES -- every --viz-mode the renderer can run, by name
                              (rings, line, tree, assembly, sphere, sphere_fibers). Adding a visualization mode means
                              adding one entry here; shared/ never names a concrete mode
  shared/                       everything common to all visualizations -- the renderer
                              subprocess host, the interactive session, and the Tk-side
                              launcher base class
    renderer.py                  moderngl/GLFW window/main-loop entrypoint, run as a plain
                              script path (see its own docstring) -- the sys.path
                              bootstrap, the GLFW window, its mouse callbacks, the
                              pause protocol and main loop; every mode-specific step
                              (CLI arguments, launch preparation, geometry, overlays,
                              HUD lines) is delegated to the active mode
    scene.py                     Scene: one visualization's GPU state (ring buffers, the
                              mode's draw data, HUD texture) and frame step with no
                              window -- step(now) extends the buffer, ticks playback,
                              rebuilds on a change of N; draw(size) draws into the bound
                              framebuffer; replaced GPU objects are released; no GLFW.
                              With frame_interval (a video) ticks fall on the tempo
                              grid, a frame catches up every tick due by then, waits for
                              background loads, and the HUD drops the Running/Stopped
                              status (unitTests/test_scene.py)
    renderer_input.py            the window's keys by name (no GLFW): handle_key() turns
                              a key and press/repeat/release into session actions
                              (unitTests/test_renderer_input.py)
    renderer_cli.py              renderer.py's command line: build_parser() (generic
                              arguments, each mode's own; also read by
                              tools/gen_design_parameters.py), fail-fast validation
    renderer_launch.py           data loading (--source/--load-range), each mode's launch
                              config, RenderSession construction
    renderer_frame.py            one frame's draw calls (points, segments, markers,
                              outlines, center marker, flashes, labels, HUD quad)
    mode.py                       VizMode -- the mode interface: rebuild (vertex data +
                              HUD snapshot for the current N), outline_draws/
                              axis_boundary_radius/flash_overlays/hud_line_colors (what
                              the main loop draws on top), tick/bump_n/scrub/clamp_n
                              (mode-specific navigation, None/False = the session's plain
                              step), click/key (a click without a drag in world
                              coordinates, Backspace/Home by name), drag/reproject (a mode
                              that uses the left drag itself -- the sphere's rotation --
                              instead of the camera pan, and the draw-data rebuild for
                              the new view without a HUD refresh), marker_data/
                              segment_data/world_labels (a mode's own world-space striped
                              markers, line segments and labels), on_chunks_changed/
                              reset_state, the class attributes reset_mode (the mode R
                              switches to; None = stay), window_title, count_label,
                              draws_center_marker, uses_prime_ceiling,
                              label_font_size, draws_hud and n_label, and the launch-time classmethods
                              add_arguments/validate_arguments/prepare_launch (each mode
                              owns its own CLI arguments); LaunchAborted refuses to open
                              the window
    session.py                     RenderSession -- the mode-independent interactive state
                              (N, camera pan/zoom, playback/tempo, scrub, HUD snapshot,
                              buffer extension) and the pure logic that transitions it,
                              plus the active mode object (`mode`). Owns the optional
                              bidirectional sliding/traveling window over --load-range
                              (see "Ring visualization" above): chunk_back/chunk_current/
                              chunk_forward (range_primes is a property aliasing
                              chunk_current), _ensure_back_chunk/_ensure_forward_chunk
                              (BACKGROUND daemon-thread loads, never blocking the GLFW main
                              loop -- None vs. a confirmed-empty array distinguishing "not
                              attempted" from "true edge of range_load_from/range_load_to
                              reached"), _wait_for_back_chunk/_wait_for_forward_chunk (the
                              only place that can still stall, and only for whatever's left
                              of a load once a swap races ahead of its own prefetch), and
                              _slide_forward/_slide_backward (swap, not reload; the mode's
                              on_chunks_changed runs after every swap). Off by default
                              (sliding_enabled). start_background_seek runs a mode's
                              multi-chunk search on its own daemon thread --
                              _seek_thread/_seek_epoch are its only state, reset() bumping
                              the epoch so a late finisher can't clobber a reset; the
                              worker runs inside try/except/finally so an exception never
                              leaves _seek_thread wedged. _effective_chunk_size/
                              _recenter_render_chunks let that crawl search with a bigger
                              internal stride (_SEEK_STRIDE_CHUNK_SIZE) than the user's own
                              chunk_size, shrinking back down to it once a match is found.
                              reset() switches to the active mode's reset_mode (rings and
                              line return to rings, the tree stays a tree);
                              screen_to_world/click/key forward clicks and keys to the
                              mode and force a rebuild when it handles them. Ring/line
                              config keys have defaults and any other mode's keys pass
                              through to the mode config
    viz_const.py                   the ceilings of the Visualization tabs' number fields,
                              read by the tabs and by the renderer's argument checks
    viz_tab_base.py                VizTabBase(BaseTab) -- the Tk side every visualization
                              sub-tab shares: launching renderer.py via LocalLoggedRunner,
                              the live console, the HUD panel fed by HUD_STATE lines, live
                              pause/resume over stdin, Reset, the Start/Resume "reopen
                              where playback left off" N, the ScrollablePage, and
                              the empty-storage "generate a range first?" dialog
                              (_ask_generate_range/_offer_storage_fill, parse_generate_range)
                              and the Video export section (_build_video_section);
                              a sub-tab supplies its own form, argv (_video_launch for
                              the export) and LOCALE_PREFIX
    gl_setup.py                   create_window() (the GLFW window and its context) and
                              setup_gl_resources(ctx, args) -> GLResources: every
                              shader program and fixed VAO/VBO on any moderngl context,
                              the window's or one with no window. The
                              axis-boundary VAO reuses the outline program over a fixed
                              2-vertex buffer (line mode's curved-axis marker); the
                              segment and striped-marker programs (make_segment_vao/
                              make_marker_vao) draw a mode's own world-space data, and
                              label_tex_holder holds the world-label atlas
    draw_primitives.py             pure, GL-free geometry shared by every mode: the
                              hit/normal vertex-buffer split, the unit circle, the center
                              marker and flash-overlay shapes and their decay, and
                              zoom-to-cursor/fit-to-viewport camera math
    hud_text.py                    on-canvas HUD text: the canvas header/status wrapper
                              (its count named by the mode's count_label), Pillow
                              rasterization (owns the guarded, optional Pillow import;
                              drawable_text() turns the no-break digit separator,
                              which the built-in font lacks, into a space) and the
                              textured-quad geometry
    world_labels.py                text labels anchored to world positions at a fixed pixel
                              size: one Pillow atlas per rebuild (build_label_atlas),
                              per-frame screen quads from the camera (LabelLayout), and a
                              per-label `room` so dense labels appear only once the view
                              is zoomed in far enough
    playback.py                    pure playback-timing logic: tempo clamp, LEFT/RIGHT scrub
                              deltas, sequential-mode ceiling guards, buffer-lookahead
                              extension math and the range-mode dynamic step size
    sources.py                     load_synthetic/load_sieve/load_archive -- the three
                              interchangeable data sources (--source), load_none (no
                              data, for a mode that computes its own), plus
                              load_archive_before -- the backward-walking counterpart used
                              by the sliding window: the `count` largest real primes
                              strictly below a boundary, via the same "list filenames,
                              binary-search headers, decode only what's needed" pattern
                              load_archive/storage.find_prime_in_floor already use
    range_data.py                  launch-time data selection: the Load Range slice of a
                              loaded prime array and the N a view opens at per --source
    bigint.py                      exact integer helpers: to_prime_array (cheapest exact
                              numpy dtype), parse_big_int (plain digits, a*10**b, a*10^b,
                              aEb), format_big. Named to avoid shadowing the stdlib
                              `numbers` module, since renderer.py's own directory is
                              sys.path[0] when it runs as a script
    shaders.py                     the GLSL vertex/fragment shader source strings, including
                              the world-space segment shader and the striped point-marker
                              shader (up to six equal vertical stripes, optional hollow
                              center)
    stdin_commands.py              the --pipe-stdin-commands background stdin-reader thread
                              backing live pause/resume
    audio.py                       standalone tone-synthesis engine (sine/triangle/square/
                              sawtooth/bell/choir/mute) for the three independently
                              assignable audio channels (low/prime/lcm); tick_tones()
                              is one tick's tones, shared by the live and recorded sound
    video_export.py                renderer.py --export-video FILE: the video flags and
                              their checks, and the export loop -- the launch's session
                              fitted to the video size, a video Scene drawn frame by
                              frame into an offscreen framebuffer of a standalone GL
                              context, VIDEO_PROGRESS/DONE/ERROR/CANCELLED lines on
                              stdout, CANCEL (or a closed stdin) stops it
                              (unitTests/test_video_export.py)
    video_encoder.py               VideoWriter: raw RGB frames piped into ffmpeg (PATH,
                              else imageio-ffmpeg, pinned in requirements.txt),
                              MP4 (H.264, AAC) or WebM (VP9, Opus), CRF quality; a
                              temporary file replaces the target only when finished
                              (unitTests/test_video_encoder.py)
    video_audio.py                 RecordedAudio: the live sound's calls recorded per video
                              frame and mixed into a WAV of exactly the clip's length
                              (unitTests/test_video_audio.py)
    video_export_form.py           the Video export fields read into an Export (no Tk):
                              refusals, suggested file name, renderer flags, protocol
                              lines (unitTests/test_video_export_form.py)
    video_export_section.py        VideoExportSection: the Video export section of the
                              Rings, Tree and Sphere tabs -- fields, save dialog, the
                              export process, progress, Cancel, Saved dialog
                              (unitTests/test_video_export_section.py,
                              unitTests/test_video_export_tabs.py)
    window_mode.py                 FullscreenToggle -- GLFW fullscreen toggle that preserves
                              windowed geometry/GL context across F11 and releases
                              exclusive monitor ownership before a paused window is hidden;
                              centered_position/center_glfw_window/center_tk_window open the
                              GL window (frame included) and the empty-storage dialog
                              centered on screen
  rings/                        Visualization > Rings sub-tab (rings and line modes)
    rings_tab.py                 RingsTab(VizTabBase) -- the sub-tab's launch form, built
                              one section per method (Position & mode, Window
                              highlights & tracking, Appearance, Audio); Start with an
                              empty storage offers the storage fill
                              (offer_generate_storage, injected by the app) and
                              relaunches once it is done
    rings_argv.py                build_renderer_argv (--source archive) and
                              RENDERER_SCRIPT, the renderer argv Start launches
    pattern_source.py            PatternSource -- line mode's pattern switch: From the
                              list (PatternPicker -> --pattern-offsets), Manual (k/p0
                              with a how-to line and a live offsets preview ->
                              --pattern-seed-*), None; its saved launch values
    ring/                        "rings" viz-mode
      ring_mode.py                 RingMode -- window/tracking config, auto-orbit,
                              cyclic window anchors, resonance log, tracked-ring
                              outlines, prime-birth/resonance flashes, and its own CLI
                              arguments (--windows, --general-law-*, --track-primes,
                              --auto-orbit; a Load Range of at most 500 primes is tracked
                              in full)
      ring_geometry.py             ring/drum placement math (radius, tooth phase and
                              angle per ring) -- ported, like the five modules below,
                              from the standalone Structural Sieve HTML tool's own
                              SieveModel.js; pure functions, no OpenGL or subprocess code
      ring_windows.py              Bertrand/Legendre/General Law window bounds, per-ring
                              membership, the fade-continuity highlight layer, family
                              registries, HUD label and nested-shell colors
      ring_window_anchors.py       each window family's anchor prime, the cyclic
                              Legendre/General Law anchor, the per-frame anchor list
      ring_window_colors.py        blended per-ring highlight and tracked colors
      ring_resonance.py            resonance events in a range of n, resonance-log and
                              surviving-primes panel text
      ring_tracked.py              tracked primes: active filter, per-ring mask, LCM /
                              resonance state for the HUD
      ring_draw.py                 per-ring vertex color/position data, tracked-ring
                              outline draws, ring-mode flash colors
      ring_hud.py                  hud_lines_for_n, per-line window-family coloring, the
                              live-audio-tick bridge
      ring_playback.py             the resonance log's jump-vs-tick update rule and
                              auto-orbit's cycling
    line/                        "line" viz-mode
      line_mode.py                 LineMode -- the k-tuple pattern (offsets, wheel, match
                              state, the loaded-prime set it is matched against, rebuilt
                              as the union of all three sliding-window chunks),
                              wheel-aware navigation, the pattern seek (synchronous, or on
                              the session's background seek when sliding), the
                              pattern-match flash, and its own CLI arguments
                              (--pattern-offsets, --pattern-seed-*, --pattern-step-mode,
                              --pattern-stop-on-match, --line-axis-curved)
      line_geometry.py             next_prime_at_or_above/pattern_offsets_from_seed derive
                              a k-tuple pattern from real primes; is_admissible checks
                              one given by its offsets; line_positions/
                              value_to_line_x place them on a horizontal line;
                              pattern_positions_and_match/clamp_pattern_anchor drive the
                              match check and its scrub clamp; pattern_wheel_residues/
                              next_wheel_n implement the wheel-skip (CRT over small primes)
                              so scrub/playback jump straight to the next N that can ever
                              match; resolve_pattern_anchor picks the launch anchor (the
                              seed's own occurrence if the loaded window contains it,
                              otherwise -- and always for a catalog pattern -- the first
                              phase-compatible candidate at the window's lower edge); line_view_bounds/
                              line_positions_windowed pick a local, anchor-centered
                              viewport once the window's span would lose a k-tuple's small
                              offsets to float32 vertex precision; value_to_ring_axis_xy/
                              line_positions_windowed_ring bend the axis onto a circle
                              (purely visual), and value_to_spiral_xy/
                              line_positions_windowed_spiral/spiral_outer_radius promote it
                              into a multi-lap spiral once a real pattern wheel is active
      line_draw.py                 build_line_vertex_data (same (count,5) [x,y,r,g,b]
                              layout and hit/normal split as the rings mode, returning the
                              boundary marker's own radius) and
                              axis_boundary_marker_vertices
      line_hud.py                  pattern_hud_line -- the pattern/wheel/axis status line
  tree/                         Visualization > Tree sub-tab and the "tree" viz-mode (see
                              "Prime tree" above)
    tree_tab.py                  TreeTab(VizTabBase) -- the sub-tab's launch form with
                              the tree/assembly mode selector (common options shared,
                              mode-specific ones switched), build_tree_argv (--source none
                              --viz-mode tree); console/status texts follow the launched
                              mode's locale namespace; Start with an empty storage offers
                              the same storage fill as Rings (Cancel starts the bare
                              diagram, --tree-bare / --assembly-bare)
    tree_mode.py                 TreeMode -- the start prime and its history (click/
                              Backspace/Home), prime-by-prime navigation without a prime
                              ceiling, and its own CLI arguments (--tree-*)
    tree_layout.py               the pure arithmetic: prev/next prime (past uint64), the
                              levels and their drawn copies with hidden counts, the node
                              cap, slots, the real and multiples axes, column multiples,
                              hollow and divisor flags
    tree_draw.py                 world-space draw data of one tree: the axis (ticks or
                              values with gap labels), copies, edges, merge lines into
                              the columns, "+N" stubs, hollow/striped column markers,
                              shared-value links, labels and pickable copies
    tree_colors.py               colors by level (Okabe-Ito + Tol muted) and the per-prime
                              "p=#rrggbb" override parser
    tree_hud.py                  the tree's HUD lines (start, axis, one line per level)
    highlight_layers.py          HighlightLayer + the LAYERS registry ("primes")
  assembly/                     the "assembly" viz-mode, the Tree sub-tab's assembly mode
                              (see "Assembly animation" above)
    assembly_argv.py             build_assembly_argv (--source none --viz-mode assembly),
                              launched by tree_tab.py
    assembly_mode.py             AssemblyMode -- the animation position on its Timeline,
                              phase/step stepping, floor clicks (detail grid), its own
                              CLI arguments (--assembly-*)
    assembly_layout.py           the pure arithmetic: lanes built copy by copy, the steps
                              (period, lanes, removals per copy, next prime read off the
                              survivors) and the Timeline of phases
    assembly_draw.py             world-space draw data of one frame: floors and trunk, the
                              fan of copies with lane dots, the detail grid with struck
                              and highlighted cells, labels and pickable floors
    assembly_hud.py              the animation's HUD lines (step, period and lanes before
                              -> after, removals, next prime and its square, density)
  sphere/                       Visualization > Sphere sub-tab and the "sphere" and
                              "sphere_fibers" viz-modes (see "Prime sphere" above)
    sphere_tab.py                SphereTab(VizTabBase) -- the sub-tab's launch form with
                              its mode and fibers selectors, build_sphere_argv (--source
                              none --viz-mode sphere|sphere_fibers --portal-folder; the
                              fibers arguments only for the fibers mode); Start with an
                              empty storage offers the storage fill (Cancel starts
                              without a storage)
    sphere_mode.py               SphereMode -- N's sub-step, the view (drag rotation,
                              spin), prime-to-prime stepping from the storage, and its own
                              CLI arguments (--sphere-*); hooks _orbit_frames/
                              _prepare_frame/_extra_hud_lines for the fibers mode
    fibers_mode.py               FibersMode(SphereMode) -- pencil orbits, resonance or
                              lineage fibers per frame (pair residues cached per whole N),
                              the focused orbit (click), its HUD lines and CLI arguments
                              (--sphere-fibers/-visible-fibers/-pair-cap/-fiber-samples)
    fiber_geometry.py            the fibers' pure math: pencil frames, the pair table and
                              CRT pair residues, strength/score and the exact pruned top
                              selection, wobbled strands, lineage shares and their pieces
    fiber_draw.py                the fibers' draw data: strand segments (depth-dimmed, per
                              piece colors) and the focused orbit's phase overlay
    sphere_geometry.py           the pure math: ring angles and circles through the node,
                              exact phases, easing, the view rotation and projection
    sphere_draw.py               world-space draw data of one frame: grid and ring curves
                              (depth-dimmed segments), ring points and the node
                              (back-to-front markers), the node label
    sphere_hud.py                the sphere's HUD lines (node rings, primality, rings,
                              stored neighbors)
    prime_window.py              PrimeWindow -- the storage primes around N as a list
                              (primality, next/previous prime, chunked reloads, storage
                              ends) over ArchiveStorage (load_archive/
                              load_archive_before)

  primeatlas/about/             "About" tab (last main tab)
  about_tab.py                AboutTab -- version and commit (with a copy icon),
                              description, author with e-mail/GitHub/license links,
                              related projects, "This computer" (read in the
                              background when the tab is first shown, Refresh and copy
                              glyphs, the WSL limits row, Fill in details), and
                              NOTICE.md read-only
  system_info.py              the hardware probe: Windows (core/windows_hardware.py),
                              one wsl.exe call for distro, kernel, nproc, MemTotal,
                              MemAvailable and SwapTotal, and [wsl2]
                              memory=/processors=/swap= of %UserProfile%\.wslconfig;
                              unreadable values are None
  system_info_text.py         "This computer" lines: Windows, WSL, the WSL RAM
                              limit as a share of Windows RAM with its source
                              (.wslconfig memory= or the WSL default), the WSL swap
                              with its source (swap= or the default), the CPU/RAM
                              details completed by the values typed for this computer
  machine_prompt.py           MachinePrompt -- this computer's entry on the GUI side:
                              opens the details window, asks once per entry after the
                              Benchmark rows load, reports a broken file
                              (unitTests/test_machine_details.py)
  machine_details_window.py   MachineDetailsWindow -- the values Windows cannot read
                              (architecture, release year, turbo, RAM CL, XMP/EXPO)
                              with a how-to and a JEDEC hint; Save / Cancel
  wslconfig_edit.py           changes the WSL limits: proposed RAM limit (Windows RAM
                              minus max(3 GiB, 25 %)), RAM range from WSL's default
                              (half the RAM) to the RAM, processors up to the Windows
                              threads, [wsl2] keys set with the rest of .wslconfig
                              kept, backup + one-rename write, refusal when the file
                              changed meanwhile, wsl --shutdown
  wsl_limit_row.py            WslLimitRow -- "This computer" row: RAM field with the
                              proposal, processor field with the thread count, one
                              Save (writes only what changed, warns above the RAM
                              proposal, asks with the changed lines, writes, then
                              offers a WSL restart unless a Generation job runs)

  primeatlas/benchmark/         "Benchmark" tab
  benchmark_tab.py             BenchmarkTab -- the Benchmark tab (three charts: whole run
                              n/s + write MB/s, sieve n/s + s/window, RAM per run +
                              RAM per window, one under another with the sieve on top;
                              right-click y-axis pin menu; PDF and Export menu in
                              benchmark_export.py; zoom in chart_zoom_controls.py,
                              chart windows in benchmark_chart_windows.py;
                              benchmark.py below is the pure-logic backend)
  chart_canvas.py               one Benchmark chart drawn on a tk.Canvas: axes, ticks,
                              lines, points, the legend along the top edge, the
                              right-click pin and color menu bindings; the tab and
                              the chart windows draw through it
                              (unitTests/test_benchmark_chart_canvas.py)
  view_store.py                 the Benchmark view kept across restarts as one value in
                              the remembered-fields store: save, load (each part
                              checked, junk back to its default), prune of filter
                              values the log no longer holds -- pure, no tkinter
  chart_view.py                 the charts' zoom, as of a picture: the visible part of
                              the shared floor axis and of each chart's y axis, zoom
                              around the pointer, pan, zoomed floor ticks -- pure,
                              no tkinter
  chart_hover.py                the tab charts' hover tooltip: the point under the
                              pointer, points drawn on the same spot (a right-axis
                              square on another line's circle) in one tooltip, where
                              it fits on the canvas
  chart_zoom_controls.py        BenchmarkChartZoom mixin of the tab: wheel zooms the
                              part under the pointer (floors of all three charts, y
                              of that chart), a left drag moves it, a double or
                              middle click shows the whole charts
                              (unitTests/test_benchmark_chart_zoom.py)
  benchmark_chart_windows.py    BenchmarkChartWindows mixin of the tab: "Open in new
                              window" above each chart, a resizable window drawing
                              the same chart state (zoom, toggles, pins, filter)
                              (unitTests/test_benchmark_chart_windows.py)
  benchmark_export.py           BenchmarkExport mixin of the tab: "Save PDF" and the
                              "Export" menu (CSV, SVG, HTML page, HTML snippet), each
                              following the tab's view (filtered runs, sieve measure,
                              log scale, references, hidden lines, pinned axes,
                              zoom)
  report_export.py              the report as CSV (the log's rows), SVG (every report
                              chart stacked), a UTF-8 HTML page (a navigation bar,
                              charts inline, the logical tables and the Computers
                              section as closed <details>, no empty column, table or
                              chart, "pa-" anchors) or one
                              <div class="primeatlas-benchmark">
                              snippet with a style scoped to it; every format holds
                              the runs the Filter window keeps and only the lines the
                              tab shows (no chart that shows none; an SVG with no
                              chart is not written); the page and the
                              snippet are interactive (report_html.py) -- pure, no
                              tkinter (unitTests/test_benchmark_report_export.py,
                              test_benchmark_export_visible.py)
  report_html.py                the interactive HTML report's data: the runs it is
                              given (the kept ones) with their filter values and
                              labels, per chart the records of the lines the tab
                              shows, the tab's view as the starting state; joins the parts of
                              report_js/ into one script (one function scope,
                              report_main.js last) and inlines it
  report_js/                    the page's script, in parts by function: filter (All or single values, like
                              the tab's; it also hides the table columns and tables
                              its runs leave empty), log/reference toggles,
                              chart text size, legend toggles, zoom and pan over the
                              chart pictures, links that open closed sections;
                              redraws with a port of
                              chart_pdf.chart_ops() (docs/adr/0007, 0008;
                              unitTests/test_benchmark_report_html.py, via node)
    report_format.js            number notation, width and x labels, point labels
    report_scale.js             YScale and line clipping (chart_series.py)
    report_svg.js               one chart as SVG (chart_pdf.chart_ops() port)
    report_runs.js              page filter and reduction (chart_filter.py,
                              chart_points.py)
    report_view.js              zoom and pan (chart_view.py)
    report_controls.js          the controls as HTML: filter, and the chart controls
                              when the page has charts
    report_page.js              Report: redraw (charts with no point for its filter
                              hidden), tables, gestures
    report_main.js              exports for node, starts the page
                              (unitTests/test_benchmark_report_js_split.py)
  chart_svg.py                  SVG backend of chart_pdf.chart_ops(): the same chart
                              layout as the PDF, y flipped, Unicode text
  benchmark.py                  reading/normalizing benchmark_log.csv rows; each row
                              gets a "kind" (D, P, or D+P on floor 24) from its
                              engine and window range, shown next to "engine";
                              the PDF report (one-metric charts, a RAM page when a row
                              logged max_child_rss_mb, logical tables);
                              report_chart_pages() is the chart list every report
                              format shares
  line_colors.py                each engine's line color: a dark and a light palette
                              (same hue per engine, 3:1 contrast on its own
                              background; the light one for the light theme and
                              every export), the user's own color per theme and
                              engine kept in the remembered-fields store -- pure,
                              no tkinter
                              (unitTests/test_benchmark_line_colors.py)
  benchmark_line_colors.py      BenchmarkLineColors mixin of the tab: a legend entry's
                              right-click menu (the engine's color, its default,
                              every default)
  chart_series.py               chart Series (one color per engine, a P run of pt1
                              on its own "pt1 P" line, a verified one also on
                              "pt1 D proof"), linear/log
                              y-scales with pinned y-axis bounds and line clipping
                              at the plot edge, per-line hide/show keys -- shared by
                              the canvas and the PDF renderer
  chart_pdf.py                  one Benchmark chart's layout (axes, lines,
                              non-overlapping value labels with engine tags, short
                              from a million up, the exact value as a point's hover
                              title, legend, pinned axes) drawn through a backend:
                              PDF content ops by default, SVG via chart_svg.py
  benchmark_filter.py           BenchmarkFilter mixin of the tab: the "Filter..." window
                              (run purpose, floor, engine build, sieve threads, write
                              threads, range width: All or values clicked one by
                              one), the sieve measure radio, the x axis and the
                              point choices, and their summary; charts, the table
                              and every export follow it
                              (unitTests/test_benchmark_filter.py)
  benchmark_points.py           BenchmarkPoints mixin of the tab: the x axis (floor or
                              width), each chart's point choice, the run selected in
                              the table (all three charts switched to it, its points
                              ringed, cleared by a right-click in the table), the
                              point choices in a chart's right-click menu and the
                              left/right page keys
                              (unitTests/test_benchmark_chart_points.py,
                              unitTests/test_benchmark_point_menu.py)
  benchmark_view_state.py       BenchmarkViewState mixin of the tab: the filter, sieve
                              measure, x axis, point choices and hidden lines loaded
                              at start and saved at every change; the "Hide/Show
                              left-axis / right-axis lines" entries of a chart's
                              right-click menu (a hidden axis also hides lines
                              that appear on it later)
                              (unitTests/test_benchmark_view_state.py)
  benchmark_table_layout.py     BenchmarkTableLayout mixin of the tab: the run table's
                              WrappedHeading and its column widths, fitted to the
                              kept runs' values or the heading on two lines
                              (unitTests/test_benchmark_table_layout.py)
  benchmark_table_copy.py       BenchmarkTableCopy mixin of the tab: the run table's
                              box column (a run's box, a floor's box = all its
                              runs, the heading = all runs); Ctrl+C copies the ticked runs (else the
                              selection) as a Markdown table, Ctrl+Shift+C as
                              tab-separated values, then clears the boxes; the
                              keys' hint and its InfoTip above the table
                              (unitTests/test_benchmark_table_copy.py)
  benchmark_ram_chart.py        BenchmarkRamChart mixin of the tab: the RAM chart, the
                              lowest of the three (peak MB per run, MB per window,
                              mixed-width note; unitTests/test_benchmark_chart_series.py)
  chart_filter.py               which runs the charts compare: a run's value per
                              dimension (run purpose, floor, engine build, threads,
                              write threads, width, computer), the values in the log, the
                              selection, its summary -- pure, no tkinter
  chart_points.py               which runs become a chart's points: one per line and
                              x, chosen last / min / max / selected, or every run;
                              x the floor or log10 of the width (a line per floor,
                              shaded), x labels
                              -- pure, no tkinter
                              (unitTests/test_benchmark_chart_points.py)
  table_cells.py                the dash a table shows for a value the run's engine
                              does not log -- pure, no tkinter
  table_copy.py                 runs ticked or selected in the run table as
                              clipboard text: Markdown (shown values, padded
                              columns) or TSV (raw values), empty columns left
                              out; a floor's box state -- pure, no tkinter
                              (unitTests/test_benchmark_table_copy.py)
  table_columns.py              the run table's columns, most used first (engine,
                              sieve n/s, run n/s, run n/s without the verification
                              after a pt1 run and the n/s it costs, time, s/window,
                              numbers, windows;
                              purpose, status, threads, computer, CPU load; phases;
                              results), each a
                              raw value for the CSV export and a shown one for the
                              tab's tree and the HTML and PDF tables; the four
                              report groups without the columns given runs leave
                              empty; no write speed for a run that wrote no bytes;
                              the floor summary -- pure, no tkinter
                              (unitTests/test_benchmark_table_columns.py)
  computer_names.py             a run's computer from benchmark_machines.json: the
                              entry valid at its run time (annotate()), the table cell
                              "Ryzen 9 5900X (3f9a0c)", the filter value with the RAM
                              -- pure, no tkinter
                              (unitTests/test_benchmark_computers.py)
  computer_table.py             a computer's entries as a table (a column per entry, a
                              row per field), its heading and anchor, the computers
                              CSV -- pure, no tkinter
  computer_pdf.py               the "Computers" section of the PDF report, a table per
                              computer under its named destination -- pure, no tkinter
  computer_cell.py              ComputerCell: the hand cursor over a run's computer cell
                              and the click that opens ComputerWindow
  computer_window.py            ComputerWindow: one computer's entries, read-only
  sieve_measure.py              which time the sieve chart measures: engine sieve
                              phase, sieve with startup overhead
                              (sieve_wall_seconds) or the overhead alone; metrics,
                              axis labels, notes -- pure, no tkinter
                              (unitTests/test_benchmark_sieve_measure.py)
  line_names.py                 a log row's chart line: engine build (version without
                              its build commit), store kind and threads ("v6.0, 24
                              thr"), short native labels ("primesieve count", "PSS
                              count"), which charts an engine is on (native
                              count on the sieve charts, native print and a store
                              verification on the whole-run chart), each point's
                              range width ("@ 10^11") and the
                              floors whose points differ in width
                              (unitTests/test_benchmark_line_names.py)
  proof_rows.py                 a pt1 row with proof_seconds (the verification after
                              the run) drawn twice: the run without it (P) and
                              with it (D proof)
                              (unitTests/test_benchmark_proof_rows.py)
  reference_points.py           reference throughput of PARI/GP with sources, for the
                              "Reference points" toggle (primesieve is measured live
                              by primesieve mode, Native)

  primeatlas/primality/         "Prime numbers" tab's primesieve-calculator and
                              primality-test sub-tabs
  primesieve_calc_tab.py      PrimesieveCalcTab -- Prime numbers -> primesieve
                              calculator sub-tab (also holds
                              build_primesieve_query_argv/run_primesieve_query_wsl,
                              its only callers)
  primality_tab.py            PrimalityTab -- Prime numbers -> Primality tests sub-tab
                              (UI only; primality.py below is the pure-logic backend)
  primality.py                 Miller-Rabin/Fermat/Solovay-Strassen primality tests
                              plus factorization (trial division + Pollard's rho, or
                              sympy.factorint() if installed) -- pure Python, no WSL
  primality_runner.py         runs one Check or Factorize job in a child process,
                              killed at the time limit or on Stop; the 2000-digit
                              ceiling and the time limit's default and maximum
  primality_child.py          the child: runs the job, reports each test row and
                              factor on its own stdout line, exits when stdin closes

  primeatlas/settings/          "Settings" tab
  settings_tab.py             SettingsTab -- the Settings tab (General/Backup/
                              Updates/Limits sub-tabs, each independently
                              scrollable): shared state, the Notebook and the Backup
                              sub-tab layout, composed from the mixins below
  general_section.py            GeneralSection mixin: language and theme pickers with
                              the restart-to-apply guard, ScrollPad width,
                              brightness/font size, storage path
  restore_section.py            RestoreSection mixin: metadata backup list, diff
                              against disk, the pausable/resumable restore job
  delete_section.py             DeleteSection mixin: full-database, benchmark-log and
                              per-floor deletes
  full_backup_section.py        FullBackupSection mixin: full-data (compressed) backup
                              and restore, floor by floor in the background
                              (unitTests/test_background_polls.py)
  storage_integrate_section.py  StorageIntegrateSection mixin: integrate an external
                              storage folder (preview, then copy in the background;
                              unitTests/test_background_polls.py)
  limits_section.py             LimitsSection mixin: Settings > Limits, one field per
                              Research ceiling, Apply and Restore defaults
  pseudosquares_section.py      PseudosquaresSection mixin: Settings > Updates block of
                              Pseudosquares Prime Sieve -- status, Install / Rebuild
                              (build tools as root, then the pinned build, live log),
                              GitHub link (unitTests/test_pseudosquares_settings.py)
  updates_section.py            UpdatesSection mixin: the optional-library (sympy,
                              imageio-ffmpeg for the video export),
                              primecount and CUDASieve installers, GitHub attribution
                              buttons for every third-party library this app calls
                              into (sympy, primecount, primesieve, CUDASieve), the
                              WSL environment re-check with its "Component versions"
                              button (prime_sieve/env_versions.py over WSL), and the
                              self-update section
                              (unitTests/test_video_ffmpeg_install.py; its background
                              jobs, with Pseudosquares' and the setup wizard's:
                              unitTests/test_settings_background_threads.py)
  env_versions_view.py          renders env_versions.py's report into the component
                              versions text and its duplicate-copy / engines-load-
                              another-copy warning -- pure, no tkinter
                              (unitTests/test_env_versions.py)
  manifest.py, backup_store.py, restore_job.py, floor_meta.py, full_backup.py,
  storage_integrate.py, delete_manager.py -- see "Backup manifest contents" /
  "Moving floor data between storages" / "Full-data backup" / "Integrating an
  external storage" below for what each backs; benchmark-mode rows through
  integration, restore and full backup: unitTests/test_benchmark_rows_safety.py
  app_restart.py                execv()-based in-place relaunch, used by the
                              theme/language auto-restart and the self-update
                              restart-after-download prompt (Settings > General /
                              Updates)
  app_update.py                 GitHub-API/git-fetch based self-update check + fetch-
                              and-fast-forward download, with OS-verified git-lock
                              recovery (Settings > Updates) -- pure Python, no
                              tkinter
  env_setup.py                 first-run environment check/installer: discovers and
                              repairs a fresh machine's WSL/Ubuntu/apt-package setup
                              (see INSTALL_WSL_PRIMEATLAS.md), gated on user
                              confirmation
  env_setup_wizard.py           first-run environment check/install wizard UI, shown
                              from prime_atlas_v2.py's main() BEFORE PortalBrowserApp
                              is constructed (enabling WSL Windows features can
                              require a reboot, so nothing downstream should try to
                              run first)
prime_sieve/                 sieve and orchestration pipeline (invoked via WSL)
  prime_sieve_v1.py          PGS1 output format, process-pool orchestration
  prime_sieve_v3.py          PGS2 output format, shared-memory mmap orchestration;
                              also implements low-floor completion (floors 0-6) and
                              the per-floor sieving-prime-count cache
  prime_sieve_v4.py          same as v3, plus an inlined fast-path modulo in the C
                              engine for the per-sieving-prime phase computation
  prime_sieve_v4_1.py        same as v4, plus base-gen/sieve/write phase timing and
                              bytes-written tracking, feeding the Benchmark tab's
                              second (sieve-speed/write-speed) chart
  prime_sieve_v6_1.py        engine v6 (code v6.1): prime_sieve_v6.py on
                              prime_sieve_engine_v6_1.so; output identical to
                              v6.0 (unitTests/test_engine_v6_1_identity.py)
  prime_sieve_v7_4.py        engine v7 (code v7.4): prime_sieve_v7_2.py (same work
                              plan, knobs and console lines) on
                              prime_sieve_engine_v7_4.so; output identical to
                              v6.1 (unitTests/test_engine_v7_4_identity.py)
  prime_sieve_v7_2.py        engine v7.2, kept for comparison and for
                              v73_verify: prime_sieve_v7_1.py with the
                              jump gear's block factor from the cost model
                              (work_plan_v7_2.block_factor()), on
                              prime_sieve_engine_v7_2.so; output identical to
                              v6.1 (unitTests/test_engine_v7_2_identity.py)
  prime_sieve_v7_1.py        engine v7.1, kept for comparison: prime_sieve_v7_0.py
                              with the jump threshold from
                              work_plan_v7_1.jump_from()'s cost model and a
                              cost-weighted progress percent, on
                              prime_sieve_engine_v7_0.so; output identical to
                              v6.1 (unitTests/test_engine_v7_1_identity.py)
  prime_sieve_v7_0.py        engine v7.0, kept for comparison: prime_sieve_v6_1.py
                              with the jump gear for the bucketed primes from
                              work_plan_v7.jump_from() up, on
                              prime_sieve_engine_v7_0.so; output identical to
                              v6.1 (unitTests/test_engine_v7_0_identity.py)
  prime_sieve_v6.py          engine v6.0, kept for comparison: v5's pipeline on a
                              wheel-30 buffer (wheel30_layout.py), 8 bits per
                              30 numbers, so a run of the same RAM covers 1.875
                              times v5's numbers and pays the per-run generation
                              of the sieving primes below sqrt(N) less often;
                              reuses v5's planners, low-floor split and metrics
                              handoff; output identical to v5
                              (unitTests/test_engine_v6_identity.py)
  wheel30_layout.py          the v6 buffer layout (byte b = 30 numbers, bit j =
                              residue j coprime to 30) and its window unpacking:
                              popcount for counts, only the unmarked bits turned
                              into prime offsets (unitTests/test_wheel30_layout.py)
  wheel30_writer.py          v6's write phase: each window's PGS2 bytes from the
                              native gap encoder (wheel_window_gaps() in
                              prime_sieve_engine_v6.c; NumPy path below 7), files
                              written through parallel_window_writer.py
                              (PRIMEATLAS_V6_WRITE_THREADS, default 8)
                              (unitTests/test_wheel30_writer.py)
  parallel_window_writer.py  thread-pool write phase shared by v5.2 and v6:
                              write_jobs(jobs, encode, n_threads) encodes and
                              writes every (path, lo, hi) window, each shard folder
                              created once, progress lines while it writes
                              (unitTests/test_parallel_window_writer.py)
  engine_v6_lib.py           ctypes binding of prime_sieve_engine_v6.so (v6.0)
                              and prime_sieve_engine_v6_1.so (v6.1, same
                              functions), each loaded on first use
  engine_v7_lib.py           ctypes binding of prime_sieve_engine_v7_0.so (or any
                              .so with its signatures): v6.1's functions,
                              sieve_wheel_bucketed() with the jump gear's
                              jump_from and block factor
  engine_v7_2_lib.py         loads prime_sieve_engine_v7_2.so through
                              engine_v7_lib.py (same signatures)
  engine_v7_4_lib.py         loads prime_sieve_engine_v7_4.so through
                              engine_v7_lib.py (same signatures)
  work_plan_v7.py            v7's knobs (env PRIMEATLAS_V7_*: v6's five, defaults
                              equal, plus _JUMP_PCT, threshold factor K in %,
                              0 = off, default 100, and _JUMP_BLOCK_PCT, default
                              50), the gear's lowest prime p* = K * span * ln p*
                              and the split of the bucketed primes into classic
                              and jump pieces (unitTests/test_work_plan_v7.py)
  work_plan_v7_1.py          v7.1's threshold: p* = ln p* * (a * sqrt(first /
                              span) + b * span), knobs PRIMEATLAS_V7_JUMP_MODEL_PCT
                              (% of the model, 0 = off, default 100),
                              _JUMP_BLOCK_COST (a, default 300),
                              _JUMP_LANDING_COST_PCT (b in %, default 10); the
                              rest of v7.0's knobs and planners re-exported;
                              stage_weights()/progress(): the run's progress by
                              estimated cost (unitTests/test_work_plan_v7_1.py)
  work_plan_v7_2.py          v7.2's block factor: PRIMEATLAS_V7_BLOCK_MODEL_PCT %
                              (default 100) of the model's optimum f* =
                              (0.5625 a sqrt(first / span) / (b span))^(1/3);
                              p* from the gear's cost at that factor and at least
                              2 span (1 + f^2 / 2); v7.1's knobs and planners
                              re-exported (unitTests/test_work_plan_v7_2.py)
  work_plan_v6.py            v6's knobs (env PRIMEATLAS_V6_SEGMENT_KB, _REGION_KB,
                              _BUCKET_MB, _PIECES_PER_THREAD, _WRITE_THREADS;
                              defaults 2048 / 1024 / 8192 / 16 / 8) and where its segmented primes
                              end (half a segment's numbers); slices and pieces
                              come from work_plan_v5.py
                              (unitTests/test_work_plan_v6.py)
  prime_sieve_v5_2.py        engine v5 (code v5.2): the frozen prime_sieve_v5.py
                              with its write phase on parallel_window_writer.py
                              (PRIMEATLAS_V5_WRITE_THREADS, default 8); output
                              identical to v5.1 for any thread count
                              (unitTests/test_engine_v5_2_identity.py)
  prime_sieve_v5.py          frozen engine v5.1 (imported by v6 and pt1 for its
                              shared helpers): shared buffer holds odd
                              numbers only (half the RAM, p = 2 never sieved),
                              small primes sieve cache-sized segments of
                              buffer slices (work_plan_v5.py), larger primes
                              go through one multi-threaded bucketed pass
                              (hits grouped per buffer region, applied while
                              the region is in cache), windows are
                              written through pgs2_vector.py; a buffer of a
                              few segments starts only as many worker
                              processes as it has slices;
                              output identical to v4.1
                              (unitTests/test_engine_v5_identity.py checks every
                              PGS2 file and the run totals against v4.1)
  engine_v5_lib.py           ctypes binding of prime_sieve_engine_v5.so, loaded
                              on first use
  prime_sieve_pt1.py         engine pt1 (code pt1.1, partial sieve + primality
                              test): each window is sieved only by the primes up to
                              B (default floor(N^(1/4))) and the survivors are
                              tested -- 13 Miller-Rabin bases below MR_DET_BOUND
                              (D window, byte-identical to v5), BPSW from it on
                              (P window, source_primes_P/); constant throughput
                              on every floor, no run-sized buffer; floors 7..37;
                              the verification P -> D follows the run in
                              orchestrator_v3.py (run_verify.py); engine pt1-pss
                              (PRIMEATLAS_SCANNER_VERSION=pt1-pss) decides the
                              survivors from MR_DET_BOUND on by the pseudosquares
                              proof in the same pass and writes every window to D;
                              floors 7..34, B raised where the proof needs it
                              (unitTests/test_engine_pt1.py,
                              unitTests/test_engine_pt1_pss.py)
  pt1_lib.py                 ctypes binding of prime_sieve_engine_pt1.so and the
                              slab call shared by the scan and the verification
  pt1_verify.py              the pt1.1 proof: the sieve bound s of the
                              pseudosquares proof (below about 1.8e34), one slab's
                              proven bitmap, the first difference
  run_verify.py              the verification after a pt1 run: env switch
                              PRIMEATLAS_PT1_VERIFY, method and pass width
                              (PRIMEATLAS_VERIFY_*, Section D's fields), the
                              verifier command with --range = the run's windows
                              (unitTests/test_engine_pt1_verify.py)
  pt1_verify_store.py        proves the P windows already in a floor's store by the
                              pt1.1 proof (Generation Section D, or after a pt1
                              run); one pt1_verify row in benchmark_log.csv
  v73_verify_store.py        proves them by engine v7.2's full sieve instead, in
                              passes of up to 10^11 numbers (CLI position 5), also
                              after a pt1 run; one v73_verify row
                              (unitTests/test_engine_v73_verify.py)
  store_verify.py            shared by both: the floor's P windows (a target_idx
                              range with --range), runs and passes
                              of adjacent ones, settle() (equal -> D store + D/P,
                              different -> stays P + DP_MISMATCH.txt, a window with a
                              D file or of another width skipped), the log row
  pt1_plan.py                B and chunk knobs (env PRIMEATLAS_PT1_B,
                              PRIMEATLAS_PT1_CHUNK_KB), slab grouping of
                              same-kind windows, pt1-pss's B (proof_b(): top /
                              B < L_373)
  overlap_pipeline.py        run_overlapped(): produce in the caller, consume in one
                              helper thread, consume(k) overlapping produce(k+1),
                              at most two products alive; pt1 writes slab k while
                              it sieves slab k+1 (unitTests/test_overlap_pipeline.py)
  prime_sieve_engine_pt1.c   C entry points of engine pt1 (ctypes): the scan
                              (13 Miller-Rabin bases or BPSW) and the verification
                              (pseudosquares proof) over the same sieve
  engine_pt_core.h           pt1's C core: u128 Montgomery arithmetic, Miller-Rabin
                              / strong Lucas, the chunked odd-only sieve to B with
                              a per-engine test of each survivor (threads)
  engine_pt_pss.h            the pseudosquares primality proof (Lukes-Patterson-
                              Williams with Sorenson's bound, table L_p to p = 373;
                              squares and cubes rejected explicitly)
                              (unitTests/test_engine_pt_pss.py)
  storage_kinds.py           the D (proven) and P (probable prime) window stores
                              of a floor: folder and file names (_P suffix), the
                              label rule (a window reaching MR_DET_BOUND is P),
                              which store each engine writes and plans from, the
                              D/P list (10p{N}/DP_PROVEN.txt: D windows that proved
                              their P window, counted in pt1's store)
                              (unitTests/test_storage_kinds.py)
  dp_verify.py               D proves P: a D window compared with the P window of
                              the same offset -- equal removes P and lists the D
                              window as D/P, a difference
                              keeps both, prints an ERROR and lists the window in
                              10p{N}/DP_MISMATCH.txt; a batch compares in a thread
                              pool with progress lines and writes each list once
                              (unitTests/test_dp_verify.py)
  sieving_prime_count_v5.py  pi(L_final) of a v5 run (diagnostic only): libprimesieve
                              count through the v5 engine, per-floor cache, optional
                              seed from known pi(10^n) values
  pgs2_vector.py             NumPy PGS2 writer: encodes a window's whole gap stream
                              in one vectorized pass from int64 prime offsets, byte-
                              identical to the per-prime writer (encode_prime_window_
                              offsets() gives the bytes, v5.2's thread pool writes them); read_window_count()
                              reads only a header's prime count, unbuffered
                              (read_window_count_and_size(): plus the file size)
                              (unitTests/test_pgs2_vector.py)
  generation_stop.py         the generation stop request file the GUI writes and the
                              orchestrators read, and the scanner script of each
                              orchestrator engine (what the save-point stop kills)
  window_integrity.py        PGS2 completeness check (payload = exactly count - 1
                              varints) and repair_recent(): deletes the windows a
                              kill cut mid-write (unitTests/test_window_integrity.py)
  work_plan_v5.py            splits a v5 run into work: word-aligned buffer
                              slices, none shorter than one segment, for the
                              segmented small-prime path and
                              equal-cost pieces of the remaining sieving primes
                              for the bucketed pass; segment size from env
                              PRIMEATLAS_V5_SEGMENT_KB (default 2048), bucket
                              region size from env PRIMEATLAS_V5_REGION_KB
                              (default 1024), bucket memory from env
                              PRIMEATLAS_V5_BUCKET_MB (default 8192, all threads
                              together), pieces per thread from env
                              PRIMEATLAS_V5_PIECES_PER_THREAD (default 16)
                              (unitTests/test_work_plan_v5.py)
  prime_sieve_primesieve.py  "primesieve mode" -- calls libprimesieve's own public C API
                              (primesieve_generate_primes()) directly via ctypes, no custom
                              engine or batching pipeline; see "The primesieve mode" above;
                              its benchmark row ("primesieve Atlas") carries the
                              sieve/write phases, bytes, range, peak RSS and threads,
                              conversion into Atlas windows included
                              (unitTests/test_primesieve_benchmark_row.py)
  primesieve_native.py       primesieve mode with Native: runs the primesieve program
                              itself, print (its text into primesieve/10pN/, one thread)
                              or count (sieve + bit count, threads it picks), times its
                              process and
                              logs primesieve_print / primesieve_count rows
                              (unitTests/test_primesieve_native.py,
                              unitTests/test_primesieve_native_controls.py)
  pseudosquares_native.py    Pseudosquares mode: runs the Pseudosquares Prime Sieve
                              program (Kim Walisch, BSD 2-Clause), count (threads Auto
                              or N) or print (its text into pseudosquares/10pN/, one
                              thread), floors 0-33 up to ~1.73·10^33; logs pseudosquares_count
                              / pseudosquares_print rows with version + build commit
                              (unitTests/test_pseudosquares_native.py)
  pseudosquares_install.py   --status / --build of that program: clone of its GitHub
                              repo at the pinned commit in ~/.primeatlas/pseudosquares,
                              CMake build (unitTests/test_pseudosquares_install.py)
  pseudosquares_const.py     the pinned commit, repo URL, the program's stop
                              (int(1.73 * 1e33)), last floor (33),
                              install paths and build-tool packages
  native_tool_run.py         shared by the native runners: timed child process, text
                              line count, child peak RAM, the one benchmark_log.csv row
  prime_sieve_cudasieve.py   "cudasieve mode" (optional, opt-in) -- shells out to the
                              third-party CUDASieve GPU CLI as a separate OS process
                              (never linked, GPLv3 process boundary); see "The cudasieve
                              mode" above
  hybrid_policy.py           Hybrid mode's parameter minimization (MAIN cap + filter
                              count -> reachable limit), shared by the reach preview and
                              the actual launch-time auto-fit; MAX_TARGET=10**11,
                              MAX_FILTER=1_000_000 are its hard caps
  hybrid_planner.py          pure extension-planning invariants (MAIN<=a, filter tuple
                              over [b,c], N=b*d-1 correctness contract) -- no I/O
  hybrid_reference.py        pure-Python reference tuple-filter sieve, PGS2-output-
                              compatible -- the fallback used when the native backend
                              below isn't built
  hybrid_native.py           ctypes binding to hybrid_filter_engine.c's native tuple-
                              filter backend (reuses v4's own segment-sieving primitive
                              for the MAIN sieve)
  hybrid_filter_engine.c     C tuple-filter sieve core for hybrid_native.py (ctypes)
  hybrid_sieve.py            Hybrid mode's own launch/orchestration entrypoint --
                              resolves the selected intent (a concrete n, "continue this
                              floor", "fill this floor's first gap", or an explicit
                              floor+window index) to exactly one canonical PGS2 window,
                              then runs MAIN+filter over it; see "The Hybrid mode" above
  primesieve_query.py        one-shot standalone libprimesieve queries (count/nth/
                              next/prev primes) behind the Prime numbers tab's
                              primesieve calculator sub-tab -- independent of
                              anything already in storage
  prime_count_primecount.py  ctypes binding to libprimecount (Kim Walisch's OTHER
                              library, a companion to primesieve -- see "The primecount
                              data source" above), no custom engine/batching, same
                              shape as prime_sieve_primesieve.py's own binding
  primecount_query.py        one-shot standalone libprimecount queries (pi/pi_batch/
                              nth/version) behind the Research tab's pi(x) approximations
                              sub-tab's "primecount" data-source mode
  env_versions.py            one-shot probe behind Settings -> WSL environment ->
                              Component versions: distro, Python, numpy, gcc, and for
                              libprimesieve/libprimecount the version, the file Python
                              loads (/proc/self/maps), the file each built engine .so
                              resolves (ldd), and every distinct copy in the linker
                              cache (ldconfig -p); one JSON line on stdout
  prime_sieve_engine_v1.c    C sieve core for prime_sieve_v1.py (ctypes)
  prime_sieve_engine_v3.c    C sieve core for prime_sieve_v3.py (ctypes)
  prime_sieve_engine_v4.c    C sieve core for prime_sieve_v4.py/v4_1.py (ctypes)
  prime_sieve_engine_v6.c    C sieve core for prime_sieve_v6.py (ctypes): v5's
                              segmented + bucketed marking and double-precision
                              phase on the wheel-30 buffer; a prime p marks p*k
                              for k coprime to 30 only, stepping k by the wheel's
                              gaps; presieve pattern for 7..17
  prime_sieve_engine_v6_1.c  C sieve core for prime_sieve_v6_1.py (ctypes): v6.0's,
                              with the segmented primes marking a whole wheel
                              turn (8 fixed byte offsets, p bytes apart) per
                              step and the bucket hits staged in one 64-byte
                              line per region, written with non-temporal stores
  prime_sieve_engine_v7_0.c  C sieve core for prime_sieve_v7_0.py (ctypes): v6.1's,
                              with bucketed pieces from jump_from up walked by
                              the jump gear instead of prime by prime
  prime_sieve_engine_v7_2.c  C sieve core for prime_sieve_v7_2.py (ctypes): v7.0's,
                              with the blocks set up by jump_block_quick()
  prime_sieve_engine_v7_4.c  C sieve core for prime_sieve_v7_4.py (ctypes): v7.2's,
                              with each thread keeping its last three-gap steps
                              for jump_block_reuse()
  engine_jump_gear.h         the jump gear: blocks q = Q + 30 j, first / q as a
                              64.64 line with a bounded error, the j whose one
                              multiple lands in the buffer found by a Euclid-like
                              search and three-gap steps, each checked exactly;
                              composite q land too and change no bit;
                              jump_block_quick() (v7.2): the same landings with
                              the search in 64-bit arithmetic and both three-gap
                              steps from one subtractive Euclid walk;
                              jump_block_reuse() (v7.4): the previous block's
                              steps kept when the gaps certificate
                              (jump_gaps_certified(): 1 <= da < T, dc < T,
                              T <= da + dc, ga dc + gc da = 2^64) holds for the
                              new block, the walk otherwise
                              (unitTests/test_jump_gaps_certificate.py);
                              jump_gear_from() keeps the gear inside its proven
                              range (first <= JUMP_FIRST_MAX = (2^128 - 1) / 30,
                              span <= 2^48), off beyond it
                              (unitTests/test_jump_gear_bounds.py)
  prime_sieve_engine_v5.c    C sieve core for prime_sieve_v5.py (ctypes); the
                              per-prime phase first_odd mod p comes from a
                              double-precision quotient with an exact one-p
                              correction (unitTests/test_engine_v5_phase.py
                              checks it against exact integer arithmetic)
  orchestrator_v3.py         single-run driver (code version 3.1); a single
                              SCANNER_VERSION flag near the top selects the active
                              engine ("v3", "v4", "v4.1", "v5", "v6", "v7" or "pt1" --
                              default v7) instead of separate settings
                              that could drift out of sync with each other; the env
                              var PRIMEATLAS_SCANNER_VERSION overrides the default
                              (the Generation tab always sets it from its engine
                              selector, see engine_options.py); continues a floor
                              from the store the engine writes into and, after each
                              batch, lets every new D window prove its P counterpart
                              (dp_verify.py, time logged as verify_seconds); the
                              benchmark row's prime count comes from the scanner's
                              own closing report (its stdout is copied through and
                              read per process, so parallel instances never mix
                              reports) or, when a batch printed none, from the
                              written windows' headers read by `workers` threads
                              (unitTests/test_orchestrator_engine_totals.py); the
                              sieve timed from the scanner's launch to its sieve-done
                              line, read on its stdout, is logged as
                              sieve_wall_seconds (unitTests/
                              test_orchestrator_sieve_wall.py); per
                              window times print in ms below a second; a batch
                              failing while the GUI's stop request
                              exists is a stop: windows cut by the scanner kill are
                              deleted and the row (run_status=stopped) covers the
                              windows kept (unitTests/test_orchestrator_stop.py);
                              with pt1 and PRIMEATLAS_PT1_VERIFY=1, a finished
                              writing run is then verified P -> D on its own
                              windows (verify_run(), run_verify.py) before its row
                              is logged, the time in proof_seconds
                              (unitTests/test_orchestrator_verify_after_run.py)
  orchestrator_loop_v2.py    continuous-run driver; checks the stop request before
                              every iteration and starts none while it exists; the
                              session time goes on the instances' rows, never on a
                              store verification row of the same range
  orchestrator_loop_helpers.py  benchmark log helpers of the loop; every benchmark
                              writer (orchestrator_v3, these helpers, primesieve,
                              cudasieve, hybrid) shares one header with run_status
                              (unitTests/test_benchmark_run_status.py)
  benchmark_log_schema.py    the one header of benchmark_log.csv (BENCHMARK_FIELDNAMES,
                              run_status values) and its migration: an older subset
                              header gains the missing columns (blank), a foreign
                              column leaves the file untouched; imported by every
                              writer and by floor_meta.py; engine_version holds the
                              writing script's VERSION (v5.1, v6.0, ...);
                              run_purpose()/row_purpose(): a benchmark run or a
                              storage run
                              (unitTests/test_benchmark_log_schema.py)
  run_load.py                the machine_id, cpu_busy_before_pct and
                              cpu_busy_during_pct of a row: read from the
                              environment and the run's .load file the GUI keeps;
                              blank for runs started outside the GUI
                              (unitTests/test_run_load.py)
  floor_meta_store.py        reads and appends a floor's 10p{N}/floor_meta.json (the
                              copy of its benchmark_log.csv rows); every engine's
                              benchmark writer appends the row it logs, idempotent by
                              row key, an unreadable file left untouched, a benchmark
                              row refused (the storage stays as it was); the GUI's
                              floor_meta.py builds its merge/import on it
                              (unitTests/test_floor_meta_store.py)
  hit_paging.py              splits a dense pattern's constellation hit file into
                              ~1M-entry PGS2 page files + PAGES_META.json (O(1) count/
                              first/last); insert_hits_paged() merges hits that fall
                              BELOW or BETWEEN stored ones by rewriting only the
                              affected pages (fresh page ids, meta switched atomically,
                              pages above 2x page_size split) -- pages may then differ
                              in size, so readers use page_start()/page_file()
constellation/
  constellation_finder_v1.py  k-tuple pattern search over generated prime data
  constellation_finder_v2_1.py v2's code unchanged in one file (comments and start
                              banner differ only; guarded by
                              test_constellation_finder_v2_1.py); kept for the frozen
                              ktuple_hit_store_v2_1, which imports it
  constellation_finder_v2_2.py v2's code split into eight modules, unchanged (start
                              banner differs only; guarded by
                              test_constellation_finder_v2_2.py), with the portal in a
                              module global (constellation_dynamic_v2_2.py) and sys.path
                              set by import order; kept as the step before v2_3
  constellation_finder_v2_3.py the k-tuple search the GUI launches: the v2_2 split with the
                              portal folder passed explicitly -- every disk-touching
                              function takes `portal` first, the CLI resolves it once
                              (guarded by test_constellation_finder_v2_3.py: v2's code
                              unchanged once `portal` is read as PORTAL_FOLDER, same
                              output and files as v2). This file keeps the floor
                              boundary check, process_floor(), the command line, and is
                              the only one that puts ../prime_sieve on sys.path
  constellation_const_v2_3.py  its fixed shared values: per-floor state file names,
                              the STOP_REQUEST.txt marker, the diagnostics switch
  constellation_portal_v2_3.py default_portal_folder(): CONSTELLATION_PORTAL_DIR, else
                              ../CONSTELLATION_PORTAL; called once per CLI run
  constellation_diag_v2_3.py   its crash-diagnosis helpers (RSS/open FDs, fsynced print)
  constellation_windows_v2_3.py its source window list, WINDOW_INDEX.tsv cache, floors
                              with data
  constellation_progress_v2_3.py its scan progress: DONE_WINDOWS.txt, CHECKPOINT.txt
                              ranges, BOUNDARY_CHECKED.txt, the stop request
  constellation_hits_v2_3.py   its hit storage: HITS_* layout, LAST_VALUES.tsv cache,
                              appends with auto-migration to pages, deduped merge
  constellation_match_v2_3.py  its vectorized pattern matching (numpy, no file I/O)
  constellation_finder_v2.py  the k-tuple search engine (PGS2 streaming, k=2..21,
                              --max-windows batches). Windows may be generated
                              anywhere on a floor, in any order: DONE_WINDOWS.txt lists
                              every searched window by name (new = not listed; the
                              CHECKPOINT.txt done_range= lines are kept for the GUI,
                              backups and as the seed for floors without the list);
                              hits at or below a pattern's last stored value are
                              merged into the sorted storage once per batch, the batch's
                              windows counting as done only after that merge; each
                              window peeks into its real successor and, at the start of
                              a contiguous run, looks back into its predecessor's tail,
                              so constellations crossing into already-searched
                              neighbours are found
  ktuple_sieve_v1.py          targeted k-tuple candidate sieve (wheel + trial
                              division + Miller-Rabin) over scattered window
                              locations -- see "Targeted k-tuple sieve" above
  ktuple_sieve_v2.py          the targeted sieve with gap-safe hit recording: finds
                              beyond constellation_finder_v2's exhaustive frontier go
                              to a PROVISIONAL_HITS_* log instead of the shared hit
                              file; checkpointed strategies incl. digit_sweep (frozen)
  ktuple_sieve_v2_1.py        v2's code split into four modules, unchanged (start banner
                              differs only; guarded by test_ktuple_sieve_v2_1.py), on
                              constellation_finder_v2_1; with ktuple_wheel_v2_1.py,
                              ktuple_locations_v2_1.py and ktuple_hit_store_v2_1.py
                              kept as the step before v2_2
  ktuple_sieve_v2_2.py        the targeted sieve the GUI launches: the v2_1 split on
                              constellation_*_v2_3 with the portal passed explicitly
                              (guarded by test_ktuple_sieve_v2_2.py: v2's code unchanged
                              once `portal` is read as PORTAL_FOLDER, same output and
                              files as v2). This file keeps the scan drivers
                              (scan_locations, run_ktuple_job), the command line and the
                              sys.path setup
  ktuple_wheel_v2_2.py        its arithmetic: Miller-Rabin, CRT residue wheel,
                              candidate scan, Hardy-Littlewood fragment sizing (its
                              singular series constant is also the Density sub-tab's C)
  ktuple_locations_v2_2.py    its location strategies: striding (even/concentrated/
                              manual_step), manual_list, the nested digit sweep
  ktuple_hit_store_v2_2.py    its on-disk state: KTUPLE_CHECKPOINT_*, the exhaustive
                              frontier read from constellation_progress_v2_3, gap-safe
                              routing of confirmed hits (shared HITS_* vs PROVISIONAL)
  pattern_catalog_v1.py       catalog of supported k-tuple patterns, shared by the
                              constellation finder, the ktuple sieves, and the
                              Constellation calculator / Records table / Density
                              sub-tabs
startup_dependency_check.py  pre-import check of requirements.txt's native-Windows
                              packages, run by prime_atlas_v2.py BEFORE its first `from
                              primeatlas` import (primeatlas/__init__.py itself needs numpy); offers
                              a live-logged `pip install` of whatever is missing, as
                              requirements.txt writes it (pins kept).
                              Only numpy blocks startup; the rest (visualizations, their
                              text, sound, sympy, imageio-ffmpeg) doesn't.
                              Imports nothing from primeatlas -- reads locale strings
                              and the saved language straight from the JSON files
requirements.txt             numpy, moderngl, glfw, Pillow, sounddevice, sympy,
                              imageio-ffmpeg (pinned) -- read by the startup check, the
                              Windows installer and Settings > Updates
Run_PrimeAtlas.bat           launches the GUI, visible console (errors surfaced directly)
Run_PrimeAtlas_Hidden.vbs    launches the GUI with no console window
installer/                   Windows installer (PrimeAtlasSetup.exe, see "Installing on
                              Windows" below)
  PrimeAtlasSetup.iss         Inno Setup script: offline installer bundling pinned CPython
                              3.13 + MinGit (#define pins = single source of truth),
                              clones this repo into {app}\app, pip-installs
                              requirements.txt, optional desktop/Start-menu shortcuts,
                              uninstaller that asks before deleting CONSTELLATION_PORTAL
  build_installer.py          downloads + SHA-256-verifies the pinned ZIPs into
                              installer/vendor/ (gitignored), extracts them, runs ISCC
  make_icons.py               regenerates primeatlas/core/assets/ from the icon master (or
                              from new artwork passed as an argument); needs Pillow
  release_notes.md            GitHub Release description (English, then Polish)
unitTests/                   plain test scripts, `python unitTests/test_x.py` (no pytest)
  app_sandbox.py              isolate_app(portal=None): imports prime_atlas_v2 with storage
                              pointed at the test's own seeded folder (or a new empty temp
                              folder) and AppSettings.save() switched off, so a test that
                              builds the full app never scans, recovers or rewrites the
                              user's real storage or app_settings.json; the
                              remembered-fields store is swapped for an in-memory one,
                              so ui_state.json is neither read nor written
                              (unitTests/test_app_sandbox.py also checks that every test
                              calling _build_gui() calls isolate_app() first)
  ring_viz_fixtures.py        write_floor() (a synthetic floor of real PGS2 window files) and
                              sieve_primes_upto(), shared by the ring visualization tests
  test_line_ceiling.py        every tracked .py file stays under 1000 lines; frozen
                              numbered versions are the listed exceptions
  test_design_parameters.py   docs/design/parameters/ is current with the code's defaults
  test_comment_hygiene.py     no comment or docstring in the reviewed folders refers to a
                              past fix (SCANNED_FOLDERS lists them)
.github/workflows/
  installer.yml               builds the installer on a Windows runner; a pushed vX.Y.Z tag
                              (must match CHANGELOG.md's release) publishes it as that GitHub
                              Release, vX.Y.Z-rcN as a pre-release
CHANGELOG.md                 the version's single source: releases, and one numbered entry
                              per merge since the last one under "## Since X.Y.Z" (English,
                              then Polish; installer /DAppVersion and the tag check read it)
BENCHMARK.md                 measured sieve throughput, RAM and disk use per floor of
                              engines v4.1 and v5, the F(N) + delta * m(N) cost model,
                              primesieve / PARI/GP comparison and sources
docs/
  design/                     overview.md (processes, modules, design rules), data.md (every
                              file the app keeps: where, owner, format, validity), flows/ (one
                              page per main flow), modules/ (one page per module),
                              parameters/ (generated, never edited by hand)
  adr/                        decisions costly to reverse, and why (NNNN-title.md)
tools/
  gen_design_parameters.py    writes docs/design/parameters/ from the Generation form defaults
                              and the visualization renderer's argparse definitions;
                              --check exits 1 when a page is stale
                              (unitTests/test_design_parameters.py)
  engine_advice.py            prints the engine proposal for a floor and width (--offset,
                              --write-files, --pt1-b, --log) with every option's time
                              (unitTests/test_engine_advisor.py)
benchmarks/                  the measurements behind BENCHMARK.md, one folder per run
  2026-10-29/                 engine v4.1 against the primesieve CLI
    bench_atlas.py            times orchestrator_v3 against the primesieve CLI per floor,
                              count and write mode, into a scratch storage (runs in WSL)
    results/                  raw JSON of every series (A-E)
  2026-10-31_v5/              engine v5, with v4.1 rerun alternately on short runs
    bench_atlas.py            the 2026-10-29 script plus engine choice
                              (PRIMEATLAS_SCANNER_VERSION) and orchestrator path
                              (ATLAS_ORCH)
    run_v5b.sh, run_low24.sh  the series as run; commit.txt and log.txt record the
                              measured tree and the run log
  2026-11-16_engines/         engines v7.2 and v7.4 (ABBA) against the Pseudosquares Prime
                              Sieve, pt1 and pt1-pss on the deep floors
    bench_engines.py          the series: plan, order, scratch storage, one CSV row per run
                              (runs in WSL; resumes an interrupted series)
    tables.py                 the README tables computed from results.csv
    results.csv, results_meta.txt  raw rows; tool versions, lscpu, engine library hashes
    commit.txt                the measured tree
    results/                  raw JSON of every series (A-E, ab_*, low24_*, C reruns)
LICENSE.md                   PolyForm Noncommercial 1.0.0 + the Required Notice line
NOTICE.md                    third-party attributions, incl. the runtimes the installer
                              bundles (CPython: PSF License; MinGit: GPLv2 + source link)
INSTALL_WSL_PRIMEATLAS.md    manual WSL 2 / Ubuntu / apt setup, step for step what the
                              first-run wizard (env_setup.py) runs -- for when the
                              wizard cannot finish (e.g. a VM without nested
                              virtualization)
```

Generated data is stored under a folder named `CONSTELLATION_PORTAL` (the name is
independent of the application's own name). By default this folder is created
next to `prime_atlas_v2.py`, so the application is self-contained regardless of where
its directory is placed on disk. The location can be overridden either through the
Settings tab or by setting the `CONSTELLATION_PORTAL_DIR` environment variable, which
the sieve, orchestrator, and constellation-finder scripts also read directly when
launched by the GUI. A small `.portal_totals_cache.json` file lives alongside the
generated data, caching each floor's prime count and on-disk size so the Prime numbers
tab does not have to re-read every file's header on every visit.

## Requirements

GUI:
- Windows
- Python 3 with the standard library (`tkinter` included)
- `numpy` (required to start at all), plus `moderngl` and `glfw` for Ring visualization,
  `Pillow` for its text, `sounddevice` for the Rings sound, `sympy` for faster
  factorization in the Primality tests sub-tab (without it a pure-Python trial-division +
  Pollard's rho runs instead) and `imageio-ffmpeg` (pinned) for the video export's ffmpeg
  -- all listed in `requirements.txt`. On launch the app checks for them and offers to
  `pip install` whatever is missing (see `startup_dependency_check.py`), so a fresh Python
  needs no manual setup beyond an internet connection.
- For Ring visualization: `numpy`, `moderngl`, and `glfw`, installed into the same native
  Windows Python that runs `prime_atlas_v2.py` (the renderer is launched as a plain
  subprocess of that same interpreter, not through WSL). `sounddevice` gives the tab's
  live audio; when it is declined at launch, audio is unavailable with a clear message in
  the console, never a crash.

Generation pipeline (only needed to generate new data; browsing existing data needs
only the GUI requirements above):
- WSL with a Linux distribution
- `gcc`, `libprimesieve` (headers and library) for building the C sieve engines
- Python 3 with `numpy` inside WSL
- For primesieve mode specifically: the libprimesieve *shared library* installed where
  `ctypes.util.find_library("primesieve")` (or a plain `libprimesieve.so` on the linker
  search path) can find it at runtime -- the same library the `-lprimesieve` build step
  below links against, just also needed as a runtime `.so`, not only at build time.
- Optional: `libprimecount` (Kim Walisch's OTHER library, see "The primecount data
  source" above), for the Research tab's pi(x) approximations sub-tab's "primecount"
  data source -- exact pi(x) at x far beyond what a sieve-based source can reach. Not
  required for anything else in the app. Installable from Settings > Updates's own
  primecount section (`apt install primecount libprimecount8 libprimecount-dev
  libprimecount-dev-common` inside WSL, run as root) -- or accept the install prompt
  the pi(x) tab itself offers the moment "primecount" mode is used without it.

## Building the sieve engines

From WSL, inside `prime_sieve/`:

```
gcc -O3 -shared -fPIC prime_sieve_engine_v1.c -o prime_sieve_engine_v1.so -lprimesieve -lstdc++ -lm
gcc -O3 -shared -fPIC prime_sieve_engine_v3.c -o prime_sieve_engine_v3.so -lprimesieve -lstdc++ -lm
gcc -O3 -shared -fPIC prime_sieve_engine_v4.c -o prime_sieve_engine_v4.so -lprimesieve -lstdc++ -lm
gcc -O3 -shared -fPIC prime_sieve_engine_v5.c -o prime_sieve_engine_v5.so -lprimesieve -lstdc++ -lm
gcc -O3 -shared -fPIC prime_sieve_engine_v6.c -o prime_sieve_engine_v6.so -lprimesieve -lstdc++ -lm
gcc -O3 -shared -fPIC prime_sieve_engine_v6_1.c -o prime_sieve_engine_v6_1.so -lprimesieve -lstdc++ -lm
gcc -O3 -shared -fPIC prime_sieve_engine_v7_0.c -o prime_sieve_engine_v7_0.so -lprimesieve -lstdc++ -lm
gcc -O3 -shared -fPIC prime_sieve_engine_v7_2.c -o prime_sieve_engine_v7_2.so -lprimesieve -lstdc++ -lm
gcc -O3 -shared -fPIC prime_sieve_engine_v7_4.c -o prime_sieve_engine_v7_4.so -lprimesieve -lstdc++ -lm
```

Prebuilt `.so` files are included; rebuild if the WSL environment's glibc/architecture
differs from the one they were built on.

## Installing on Windows

For a machine with nothing installed: download `PrimeAtlasSetup.exe` from the repo's GitHub
Releases and run it -- no admin rights, no Python or git needed beforehand. It asks for an
install directory (default `%LOCALAPPDATA%\PrimeAtlas`) and whether to create desktop /
Start-menu shortcuts, then lays out:

- `python\` -- a private CPython 3.13 (python.org's full ZIP package, with tkinter; never
  touches the registry or a Python you already have). Pinned to 3.13, not 3.14: moderngl and
  glcontext ship no 3.14 wheels, so pip would try to compile them.
- `git\` -- a private MinGit, not on PATH; `app_update.py`'s `git_executable()` prefers it,
  so Settings > Updates self-update works on installed machines.
- `app\` -- a `git clone` of this repo (a re-run of the installer fast-forward-pulls instead),
  with `requirements.txt` pip-installed into the private Python. Generated data defaults to
  `app\CONSTELLATION_PORTAL`; the uninstaller asks before deleting it (default: keep).

The installer bundles both runtimes instead of downloading them itself, and launches git/pip
directly rather than through `cmd.exe`: an installer that downloads runtimes and runs them
through `cmd.exe` is the pattern Windows Defender's ML heuristic flags
(`Trojan:Win32/Bearfoos.B!ml`). The exe is unsigned, so SmartScreen
still shows "Windows protected your PC" on first run (More info > Run anyway). WSL setup for
the Generation pipeline is still handled by the app's own first-run wizard.

To build it: `python installer/build_installer.py` (needs Inno Setup 6, e.g. `winget install
JRSoftware.InnoSetup`), or rename `## Since X.Y.Z` in `CHANGELOG.md` to `## A.B.C — date`,
push a matching `vA.B.C` tag and let `.github/workflows/installer.yml` build and publish it
(`vX.Y.Z-rc1` publishes a pre-release for testing the real download first).

## Running

Double-click `Run_PrimeAtlas.bat` (visible console, useful for diagnosing startup
errors) or `Run_PrimeAtlas_Hidden.vbs` (no console window). Equivalently:

```
python prime_atlas_v2.py
```

Language (English/Polish, English by default) and theme (light/dark, dark by default) are both set from
the Settings tab; saving either automatically restarts the app so the change takes
effect immediately (see "Settings" above), unless a background job is running, in which
case a restart is required manually once it finishes.

## License

Distributed under the license at the repository root (`LICENSE.md`, PolyForm Noncommercial
1.0.0). See `NOTICE.md` for attribution requirements.
