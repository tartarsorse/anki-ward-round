"""Keeps faults in this add-on away from Anki."""

from __future__ import annotations

import traceback
from collections.abc import Callable
from functools import wraps


class Guarded:
    """A part of the add-on that switches itself off if it breaks."""

    error: str | None = None

    def stop(self) -> None:
        self.error = traceback.format_exc()
        print(f"Ward Round: {type(self).__name__} has stopped:\n{self.error}")


def careful(func: Callable) -> Callable:
    @wraps(func)
    def wrapper(self: Guarded, *args):
        if self.error:
            return None
        try:
            return func(self, *args)
        except Exception:
            self.stop()
            return None

    return wrapper
