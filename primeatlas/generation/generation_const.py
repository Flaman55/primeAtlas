"""
generation_const.py -- the ceilings of the Generation forms' number fields, read by
engine_options.py (engine knobs), loop_section.py (pipeline form) and ktuple_section.py
(k-tuple form). A field past its ceiling is red and its action refuses it. Each ceiling
guards against a typo, far above any value a run gains from; the values are arbitrary unless
noted.
"""

# Engine knobs, in KiB: a segment is a cache block, 1 GiB lies far above any L3. The region
# stops where the engines' C code caps its shift (2^33 bits = 1 GiB), so a larger value
# changes nothing.
SEGMENT_KB_MAX = 1_048_576
REGION_KB_MAX = 1_048_576
PIECES_PER_THREAD_MAX = 1024
PT1_CHUNK_KB_MAX = 1_048_576          # one pt1 chunk, allocated per thread
# v7's jump gear: percentages of the cost model and the block cost, past which the gear is
# effectively off while the model stays finite.
JUMP_PCT_MAX = 10_000
JUMP_BLOCK_COST_MAX = 10 ** 6

# Pipeline form: one window file of 10^10 numbers takes about 333 MB.
LOOP_WINDOW_M_MAX = 10 ** 10
LOOP_BATCHES_PER_WORKER_MAX = 1024

# k-tuple form: the trial-division table is a bytearray of that many bytes (100 MB);
# 64 Miller-Rabin rounds leave an error chance below 4^-64.
KTUPLE_N_LOCATIONS_MAX = 10 ** 6
KTUPLE_DEEP_PRIME_LIMIT_MAX = 10 ** 8
KTUPLE_MR_ROUNDS_MAX = 64
