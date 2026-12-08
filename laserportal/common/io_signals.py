"""Named inputs of the controller board: which of the 16 input bits (lmc1_ReadPort) is which button,
switch or end switch on the machine, as assigned at the station (Station → Laser testen → Tasten und
Schalter zuordnen).

Stored in the settings as laser.io_signals: {role: {"bit", "level", "kind", "normal_active", "name"}}

- bit: 0..15, or None when the signal was tried and does not reach the board (the machine's own
  controller handles it). Recorded so the station screen can say so.
- level: the bit's value while the signal is active (button pressed, switch on, end switch reached).
- kind: button (goes back by itself), switch (stays), end_switch (reports a position).
- normal_active: for switches, whether "active" is the position for normal work; a switch in the other
  position is shown as a warning (e.g. XL-BOX door mode on manual). None = no expectation.
- name: shown name (custom signals; known roles have their own).
- travel_s: for the door_closed end switch, the door's travel time measured while assigning; the door
  counts as stuck after DOOR_STUCK_FACTOR times that (at least DOOR_STUCK_MIN_SECONDS).

The portal's door state is for information and for refusing to fire; it is never the safety function.
The machine's door and emergency-stop circuits stay hard-wired.

Used by the agent and the portal; plain Python 3.8, no imports beyond the standard library.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional

KINDS = ("button", "switch", "end_switch")

# Known roles: kind, and whether "active" is the expected state in normal work (None: no warning).
ROLES: Dict[str, Dict[str, Any]] = {
    "door_closed": {"kind": "end_switch"},
    "door_open": {"kind": "end_switch"},
    "start": {"kind": "button"},
    "stop": {"kind": "button"},
    "auto_door": {"kind": "switch"},
    "safety": {"kind": "switch"},
    "focus_up": {"kind": "button"},
    "focus_down": {"kind": "button"},
}
CUSTOM = re.compile(r"^custom_[a-z0-9_]{1,24}$")
MAX_SIGNALS = 24

# Door between its end positions for longer than this: "stuck" (low air pressure or something in the
# way leaves a pneumatic door hanging). Common practice: 2-3 times the measured travel time.
DOOR_STUCK_SECONDS = 8.0       # when no travel time was measured
DOOR_STUCK_FACTOR = 3.0
DOOR_STUCK_MIN_SECONDS = 3.0


def door_stuck_seconds(door_closed: Optional[Dict[str, Any]]) -> float:
    travel = (door_closed or {}).get("travel_s")
    if not travel:
        return DOOR_STUCK_SECONDS
    return max(DOOR_STUCK_MIN_SECONDS, DOOR_STUCK_FACTOR * float(travel))


def _level(v: Any, what: str) -> int:
    if isinstance(v, bool) or v not in (0, 1):
        raise ValueError("%s must be 0 or 1" % what)
    return int(v)


def normalize(raw: Any) -> Dict[str, Dict[str, Any]]:
    """Checked copy of an io_signals value. Raises ValueError with what is wrong."""
    if raw in (None, ""):
        return {}
    if not isinstance(raw, dict):
        raise ValueError("io_signals must be an object {role: {bit, level, kind}}")
    if len(raw) > MAX_SIGNALS:
        raise ValueError("at most %d signals" % MAX_SIGNALS)
    out: Dict[str, Dict[str, Any]] = {}
    used: Dict[int, str] = {}
    for role, sig in raw.items():
        if not isinstance(role, str) or not (role in ROLES or CUSTOM.match(role)):
            raise ValueError("unknown signal %r (known: %s, or custom_<name>)" % (role, ", ".join(ROLES)))
        if not isinstance(sig, dict):
            raise ValueError("%s: must be an object" % role)
        bit = sig.get("bit")
        if bit is not None:
            if isinstance(bit, bool) or not isinstance(bit, int) or not 0 <= bit <= 15:
                raise ValueError("%s: bit must be 0..15 or null" % role)
            if bit in used:
                raise ValueError("%s: input %d is already %s" % (role, bit, used[bit]))
            used[bit] = role
        kind = sig.get("kind") or (ROLES[role]["kind"] if role in ROLES else None)
        if kind not in KINDS:
            raise ValueError("%s: kind must be %s" % (role, ", ".join(KINDS)))
        if role in ROLES and kind != ROLES[role]["kind"]:
            raise ValueError("%s: must be a %s" % (role, ROLES[role]["kind"].replace("_", " ")))
        normal = sig.get("normal_active")
        if normal is not None and not isinstance(normal, bool):
            raise ValueError("%s: normal_active must be true, false or null" % role)
        name = sig.get("name")
        if name is not None:
            if not isinstance(name, str) or len(name.strip()) > 40:
                raise ValueError("%s: name must be text, at most 40 characters" % role)
            name = name.strip() or None
        if role not in ROLES and not name:
            raise ValueError("%s: a custom signal needs a name" % role)
        travel = sig.get("travel_s")
        if travel is not None:
            if isinstance(travel, bool) or not isinstance(travel, (int, float)) or not 0 < travel <= 60:
                raise ValueError("%s: travel_s must be 0..60 seconds" % role)
            travel = round(float(travel), 2)
        out[role] = {"bit": bit, "level": _level(sig.get("level", 1), role + ": level"), "kind": kind,
                     "normal_active": normal if kind == "switch" else None, "name": name,
                     "travel_s": travel if kind == "end_switch" else None}
    # A door_open end switch alone is allowed: it shows "open", but the door is never treated as
    # closed from it. "Closed" is confirmed only by a switch actuated when the door is closed.
    return out


def active(sig: Optional[Dict[str, Any]], inputs: Optional[int]) -> Optional[bool]:
    """True/False for an assigned signal, None when unassigned, not on the board, or inputs unknown."""
    if not sig or sig.get("bit") is None or inputs is None:
        return None
    return ((inputs >> sig["bit"]) & 1) == sig["level"]


# The input condition an .ezd can wait for before marking (EzCad2 "Input Port" object, manual §4.11):
# 16 characters, input 15 first and input 0 last as in the agent log; 1 = must be on, 0 = must be off,
# x = not checked (the greyed tick in SIC Laser PC). Spaces and underscores may group the characters.
CONDITION_CHARS = {"1": 1, "0": 0, "x": None, "X": None, "-": None, ".": None}


def parse_condition(pattern: Optional[str]) -> Optional[tuple]:
    """(mask, value) of a condition pattern, or None for no condition. Raises ValueError on a bad one."""
    if pattern is None:
        return None
    chars = [ch for ch in str(pattern) if ch not in " _"]
    if not chars:
        return None
    if len(chars) != 16 or any(ch not in CONDITION_CHARS for ch in chars):
        raise ValueError("laser.mark_input_condition must be 16 characters 1, 0 or x (input 15 first, input 0 "
                         "last), not %r" % pattern)
    mask = value = 0
    for i, ch in enumerate(chars):
        bit = 15 - i
        need = CONDITION_CHARS[ch]
        if need is not None:
            mask |= 1 << bit
            value |= need << bit
    return mask, value


def condition_misses(cond: Optional[tuple], inputs: Optional[int]) -> Dict[str, list]:
    """Inputs that break COND: {"off": [bits that are on but must be off], "on": [...]}; both empty = met.
    Unknown inputs count as not met (every checked bit is listed)."""
    out = {"off": [], "on": []}
    if cond is None:
        return out
    mask, value = cond
    for bit in range(16):
        if not mask >> bit & 1:
            continue
        need = value >> bit & 1
        if inputs is None or (inputs >> bit & 1) != need:
            out["on" if need else "off"].append(bit)
    return out
