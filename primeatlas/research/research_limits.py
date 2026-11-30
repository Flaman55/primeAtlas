"""
research_limits.py -- the adjustable Research ceilings: NAMES (the Settings > Limits order),
each one's default (research_const) and maximum (LIMIT_FACTOR x default), current() and
apply() on research_dynamic, and apply_saved() from AppSettings.research_limits.
"""
from . import research_const, research_dynamic

NAMES = ("SIEVE_BOUND", "MAX_ROWS", "INTERVAL_TOTAL", "CHECKPOINTS", "WINDOW_N_TOUCH_ONCE",
         "WINDOW_N_ALL_COMBINATIONS", "DECOMPOSE_N")


def default(name):
    return getattr(research_const, name)


def maximum(name):
    return research_const.LIMIT_FACTOR * default(name)


def defaults():
    return {name: default(name) for name in NAMES}


def current():
    return {name: getattr(research_dynamic, name) for name in NAMES}


def valid(name, value):
    """True when `value` is a whole number from 1 to maximum(name)."""
    return (name in NAMES and type(value) is int and 1 <= value <= maximum(name))


def apply(values):
    """Sets the ceilings in `values` ({name: int}) on research_dynamic. Raises ValueError,
    changing nothing, when a name is unknown or a value is not valid()."""
    for name, value in values.items():
        if not valid(name, value):
            raise ValueError(f"{name}: {value!r} is not a whole number from 1 to "
                             f"{maximum(name) if name in NAMES else '?'}")
    for name, value in values.items():
        setattr(research_dynamic, name, value)


def apply_saved(app_settings):
    """Sets every ceiling from AppSettings.research_limits, its default where the saved value
    is missing or not valid(); returns current()."""
    saved = app_settings.research_limits
    if not isinstance(saved, dict):
        saved = {}
    apply({name: saved[name] if valid(name, saved.get(name)) else default(name)
           for name in NAMES})
    return current()
