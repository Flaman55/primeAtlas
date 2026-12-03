"""
delete_manager.py -- PortalWiper, deletes an ENTIRE portal storage location: every
10p{N} floor folder (source windows + constellations), and truncates benchmark_log.csv
back to just its header. Deliberately does NOT touch _backups/ -- backups are the whole
point of offering this button safely at all.

Also FloorWiper, for two narrower, per-floor variants of the same idea, since sometimes
only ONE floor needs clearing (to force a clean re-generation) or only that floor's
constellation hits need clearing (to re-run constellation_finder_v2_3.py against an
unchanged pattern catalog, or a changed one, without touching the -- expensive to
regenerate -- prime data underneath it):
  - execute_delete_floor(): removes the WHOLE 10p{N} folder (source_primes AND constellations
    together, since they live under the same directory) plus that floor's own rows
    from benchmark_log.csv.
  - execute_delete_constellations(): removes ONLY 10p{N}/constellations/, leaving
    10p{N}/source_primes/ (and that floor's benchmark_log.csv rows, which are about
    prime generation, not constellation-finding) untouched.

count_benchmark_rows() and clear_benchmark_log() serve the "Delete benchmarks" action,
which empties benchmark_log.csv alone; PortalWiper clears the log through the same
function.

The warning/confirmation dialogs themselves live in delete_section.py (needs tkinter);
this module is the pure logic behind them -- plan() for what a dialog should show,
execute() for what OK actually does. A destructive wipe action is only offered behind
an explicit warning and a recommendation to back up first.
"""
import os
import shutil
import re
import csv

import storage_kinds
import window_sharding

from ..core.storage import remove_floor_total, load_totals_cache, save_totals_cache, TOTALS_CACHE_FILENAME

_FLOOR_DIR_RE = re.compile(r"^10p(\d+)$")
_SOURCE_WINDOW_RE = re.compile(r"^PRIME_WINDOW_10p\d+_off_(\d+)(M)?\.bin$")
_CONSTELLATION_K_RE = re.compile(r"^k(\d+)$")
_CONSTELLATION_VARIANT_RE = re.compile(r"^variant(\d+)$")
# Matches both the original single cumulative hit file AND a paged one's page files --
# see primeatlas/settings/manifest.py's own _HITS_FILE_RE (kept in sync with it) and
# prime_sieve/hit_paging.py for why. Cosmetic here (only feeds the delete-confirmation
# count below -- the actual delete is a whole-folder shutil.rmtree(), unaffected by
# this regex either way), but a stale narrower regex would undercount a paged pattern.
_HITS_FILE_RE = re.compile(r"^HITS_10p\d+_k\d+_v\d+(_page\d+)?\.bin$")


BENCHMARK_LOG_FILENAME = "benchmark_log.csv"


def _benchmark_log_path(storage_path):
    return os.path.join(storage_path, BENCHMARK_LOG_FILENAME)


def count_benchmark_rows(storage_path):
    """Data rows of the storage's benchmark_log.csv (a quoted line break stays one row);
    0 when the file is missing or unreadable."""
    path = _benchmark_log_path(storage_path)
    if not os.path.exists(path):
        return 0
    try:
        with open(path, newline="", encoding="utf-8") as f:
            return sum(1 for _ in csv.DictReader(f))
    except OSError:
        return 0


def clear_benchmark_log(storage_path):
    """Leaves benchmark_log.csv with its header line alone, kept as written (line ending
    included), through a temp file and one os.replace(). A missing file stays missing.
    Returns None, or the error text when the log could not be rewritten (it is then
    unchanged)."""
    path = _benchmark_log_path(storage_path)
    if not os.path.exists(path):
        return None
    tmp_path = f"{path}.tmp{os.getpid()}"
    try:
        with open(path, newline="", encoding="utf-8") as f:
            header = f.readline()
        with open(tmp_path, "w", newline="", encoding="utf-8") as f:
            f.write(header)
        os.replace(tmp_path, path)
    except OSError as e:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        return f"{BENCHMARK_LOG_FILENAME}: {e}"
    return None


class PortalWiper:
    def __init__(self, storage_path):
        self.storage_path = storage_path

    def plan(self):
        """Dry-run: what WOULD be deleted, for the confirmation dialog. Returns
        (floor_names, benchmark_row_count) without touching anything on disk."""
        floors = []
        if os.path.isdir(self.storage_path):
            for name in os.listdir(self.storage_path):
                if _FLOOR_DIR_RE.match(name) and os.path.isdir(os.path.join(self.storage_path, name)):
                    floors.append(name)
        floors.sort()
        return floors, count_benchmark_rows(self.storage_path)

    def execute(self):
        """Actually deletes. Returns (deleted_floors, errors) -- best-effort: a single
        locked/undeletable file shouldn't abort the whole wipe, it just gets reported so
        the caller can show the user what didn't go through."""
        floors, _ = self.plan()
        deleted = []
        errors = []
        for name in floors:
            path = os.path.join(self.storage_path, name)
            try:
                shutil.rmtree(path)
                deleted.append(name)
            except OSError as e:
                errors.append(f"{name}: {e}")

        error = clear_benchmark_log(self.storage_path)
        if error:
            errors.append(error)

        # Every floor this wipe just removed is gone from storage.py's persisted
        # totals cache too -- see storage.py's own module docstring for that feature.
        # A full wipe simply deletes the whole cache FILE outright
        # rather than calling remove_floor_total() per floor (see FloorWiper.
        # execute_delete_floor() below for that narrower, single-floor version) --
        # every floor is gone at once here, so there is nothing left for the cache to
        # describe; the next floor generated writes a fresh cache from scratch.
        totals_cache_path = os.path.join(self.storage_path, TOTALS_CACHE_FILENAME)
        if os.path.exists(totals_cache_path):
            try:
                os.remove(totals_cache_path)
            except OSError as e:
                errors.append(f"{TOTALS_CACHE_FILENAME}: {e}")

        return deleted, errors


def _prune_benchmark_csv_rows(storage_path, base_exponent):
    """Removes every benchmark_log.csv row whose own base_exponent column matches the
    just-deleted floor, keeping every other floor's history intact -- the "row_count"
    PortalWiper.plan() reports for a FULL wipe is the whole file's row count because the
    whole file gets truncated to just its header; a single-floor delete needs the
    narrower, filtered version instead, so a floor's stale benchmark history doesn't
    keep showing up in the Benchmark tab after its data is gone. No-op (returns 0) if
    the CSV doesn't exist or doesn't have a "base_exponent" column at all -- an older or
    hand-edited CSV shouldn't raise here, just leave rows exactly as they were."""
    csv_path = os.path.join(storage_path, "benchmark_log.csv")
    if not os.path.exists(csv_path):
        return 0
    try:
        with open(csv_path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames
            if not fieldnames or "base_exponent" not in fieldnames:
                return 0
            kept_rows = []
            removed = 0
            for row in reader:
                if row.get("base_exponent") == str(base_exponent):
                    removed += 1
                else:
                    kept_rows.append(row)
        if removed:
            tmp_path = f"{csv_path}.tmp{os.getpid()}"
            with open(tmp_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(kept_rows)
            os.replace(tmp_path, csv_path)
        return removed
    except OSError:
        return 0


class FloorWiper:
    """Two narrower, per-floor counterparts to PortalWiper -- see this module's own
    docstring for the execute_delete_floor()/execute_delete_constellations() distinction. Both share
    the same plan()-then-execute() shape (dry-run counts for the confirmation dialog,
    then the actual delete), same reasoning as PortalWiper."""

    def __init__(self, storage_path):
        self.storage_path = storage_path

    def list_floors(self):
        """Every base_exponent with a 10p{N} folder present right now, sorted ascending
        -- feeds the floor-picker in the Settings tab's delete section."""
        found = []
        if os.path.isdir(self.storage_path):
            for name in os.listdir(self.storage_path):
                m = _FLOOR_DIR_RE.match(name)
                if m and os.path.isdir(os.path.join(self.storage_path, name)):
                    found.append(int(m.group(1)))
        return sorted(found)

    def plan_floor(self, base_exponent):
        """Dry-run for execute_delete_floor(): (window_count, hit_count) currently under
        10p{base_exponent}, D and P windows together (storage_kinds.py), without touching
        anything on disk.

        source_primes/ is sharded into shard_NNNNN subfolders (see window_sharding.py) --
        window_count is counted via window_sharding.count_sharded_files()
        rather than a bare os.listdir(source_dir), which would only ever see those
        shard subfolder names, never match _SOURCE_WINDOW_RE against an actual
        filename."""
        floor_dir = os.path.join(self.storage_path, f"10p{base_exponent}")
        source_dir = os.path.join(floor_dir, "source_primes")
        window_count = window_sharding.count_sharded_files(
            source_dir, predicate=_SOURCE_WINDOW_RE.match)
        window_count += len(storage_kinds.list_window_files(
            self.storage_path, base_exponent, storage_kinds.KIND_P))
        hit_count = self._count_hits(floor_dir)
        return window_count, hit_count

    def execute_delete_floor(self, base_exponent):
        """Deletes 10p{base_exponent} entirely (source_primes AND constellations
        together -- they share that one directory) plus that floor's own
        benchmark_log.csv rows. Returns (ok, error) -- ok=False with error=None means
        "nothing there to delete" (not itself an error, just a no-op); error is set
        only for an actual OSError during the rmtree.

        Also drops this floor's entry from storage.py's persisted totals cache and
        subtracts its last-known total from the persisted global sum
        (remove_floor_total()) -- see storage.py's own module docstring for that
        feature (one of three write-path hooks: generation, storage merge, and this
        one). Runs AFTER the rmtree succeeds, not before -- a floor whose files failed
        to delete should keep being counted in the totals, since it's still really
        there on disk."""
        floor_dir = os.path.join(self.storage_path, f"10p{base_exponent}")
        if not os.path.isdir(floor_dir):
            return False, None
        try:
            shutil.rmtree(floor_dir)
        except OSError as e:
            return False, str(e)
        _prune_benchmark_csv_rows(self.storage_path, base_exponent)
        cache = load_totals_cache(self.storage_path)
        if remove_floor_total(cache, base_exponent) is not None:
            save_totals_cache(self.storage_path, cache)
        return True, None

    def plan_constellations(self, base_exponent):
        """Dry-run for execute_delete_constellations(): hit_count currently under
        10p{base_exponent}/constellations/, without touching anything on disk."""
        floor_dir = os.path.join(self.storage_path, f"10p{base_exponent}")
        return self._count_hits(floor_dir)

    def execute_delete_constellations(self, base_exponent):
        """Deletes ONLY 10p{base_exponent}/constellations/ -- source_primes/ (and that
        floor's benchmark_log.csv rows, which describe prime generation, not
        constellation-finding) are left untouched. Returns (ok, error), same contract
        as execute_delete_floor()."""
        const_dir = os.path.join(
            self.storage_path, f"10p{base_exponent}", "constellations")
        if not os.path.isdir(const_dir):
            return False, None
        try:
            shutil.rmtree(const_dir)
        except OSError as e:
            return False, str(e)
        return True, None

    @staticmethod
    def _count_hits(floor_dir):
        const_dir = os.path.join(floor_dir, "constellations")
        count = 0
        if not os.path.isdir(const_dir):
            return count
        for k_name in os.listdir(const_dir):
            k_path = os.path.join(const_dir, k_name)
            if not _CONSTELLATION_K_RE.match(k_name) or not os.path.isdir(k_path):
                continue
            for variant_name in os.listdir(k_path):
                variant_path = os.path.join(k_path, variant_name)
                if (not _CONSTELLATION_VARIANT_RE.match(variant_name)
                        or not os.path.isdir(variant_path)):
                    continue
                count += sum(
                    1 for fname in os.listdir(variant_path) if _HITS_FILE_RE.match(fname))
        return count
