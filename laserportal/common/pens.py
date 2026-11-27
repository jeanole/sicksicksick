"""Pen settings that may be adjusted for one run at the station, and the hard limits for them.

The admin sets a range per template and pen (Templates screen); the operator picks a value in it
for the job loaded on the laser. The agent writes it into the loaded copy only (lmc1_SetPenParam,
not saved), so the next load of the file has the template's own values again. These limits apply
on top of every admin range: no range and no request can go beyond them.
"""

from __future__ import annotations

from typing import Dict, Optional

# Settings an operator may change for a run, with the SDK's units: power %, speed mm/s,
# frequency Hz, loops (how often the layout is marked).
ADJUSTABLE = ("power", "speed", "freq", "loops")
HARD_LIMITS = {"power": (0.0, 100.0), "speed": (1.0, 20000.0), "freq": (1000, 4000000), "loops": (1, 100)}
INTEGER = {"freq", "loops"}


def clean(field: str, value) -> float:
    """VALUE for FIELD as the DLL takes it, or ValueError saying why not."""
    if field not in ADJUSTABLE:
        raise ValueError("%s cannot be adjusted (only %s)" % (field, ", ".join(ADJUSTABLE)))
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError("%s must be a number" % field)
    if v != v or v in (float("inf"), float("-inf")):  # NaN passes every "v < lo" test
        raise ValueError("%s must be a number" % field)
    lo, hi = HARD_LIMITS[field]
    if field in INTEGER:
        if v != int(v):
            raise ValueError("%s must be a whole number" % field)
        v = int(v)
    if not lo <= v <= hi:
        raise ValueError("%s must be %g..%g" % (field, lo, hi))
    return v


def clean_request(pens) -> Dict[int, Dict[str, float]]:
    """{"1": {"power": 85}} -> {1: {"power": 85.0}}, or ValueError."""
    if not isinstance(pens, dict):
        raise ValueError("pens must be an object: pen number -> settings")
    out: Dict[int, Dict[str, float]] = {}
    for k, settings in pens.items():
        try:
            no = int(k)
        except (TypeError, ValueError):
            raise ValueError("pen %r is not a number" % (k,))
        if not 0 <= no <= 255:
            raise ValueError("pen must be 0..255")
        if not isinstance(settings, dict):
            raise ValueError("pen %d: settings must be an object" % no)
        vals = {f: clean(f, v) for f, v in settings.items() if v is not None}
        if vals:
            out[no] = vals
    return out


def in_range(value: float, rng: Optional[list]) -> bool:
    return bool(rng) and rng[0] <= value <= rng[1]
