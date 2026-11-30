"""
research_dynamic.py -- the Research ceilings in use, read as research_dynamic.NAME at call
time by the range tools and their field maxima. They start at research_const's defaults, so
code run without the app uses those; research_limits.apply_saved() sets them from AppSettings
at startup and research_limits.apply() when Settings > Limits applies new values.
"""
from . import research_const

SIEVE_BOUND = research_const.SIEVE_BOUND
MAX_ROWS = research_const.MAX_ROWS
INTERVAL_TOTAL = research_const.INTERVAL_TOTAL
CHECKPOINTS = research_const.CHECKPOINTS
WINDOW_N_TOUCH_ONCE = research_const.WINDOW_N_TOUCH_ONCE
WINDOW_N_ALL_COMBINATIONS = research_const.WINDOW_N_ALL_COMBINATIONS
DECOMPOSE_N = research_const.DECOMPOSE_N
