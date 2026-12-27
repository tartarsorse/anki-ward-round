"""Whether the walk, the stamp and the confetti may play."""

from __future__ import annotations

from aqt import mw

from .options import chosen


def allowed() -> bool:
    if chosen.motion != "auto":
        return chosen.motion == "on"
    # Anki starts with "Reduce motion" on, so only listen if it was set by hand.
    return not mw.pm.meta.get("reduce_motion", False)
