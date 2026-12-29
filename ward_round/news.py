"""Changes of rank, and whether you've opened them yet.

A change waits behind a question mark until it's clicked, and until then your ID
card, uniform and rank stay as they were. If nobody clicks for a week it stops
waiting.

What has been opened has a place of its own in the collection's config. Versions
before 1.12 drop anything they don't know from the main record (see days.py),
and one of those may still be on another computer. If a sync ever brings back an
older copy, the worst that happens is that a question mark comes back too.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from . import career
from .career import GRADES, ONE, level_for, window
from .days import Record, cards_per_day, today

KEY = "wardRoundNews"
WAITS = timedelta(7)

UP, DOWN, COMING, START = "up", "down", "coming", "start"


@dataclass(frozen=True)
class Change:
    """One change of rank, in the past or on its way."""

    kind: str
    level: int
    before: int
    day: date  # when it starts
    cleared: int = 0  # out of the 14 days that decided it


class News:
    def __init__(self, record: Record) -> None:
        self.record = record

    @property
    def saved(self) -> dict:
        return self.record.col.get_config(KEY) or {}

    def save(self, **changes) -> None:
        self.record.col.set_config(KEY, {**self.saved, **changes})

    def begin(self) -> None:
        """Changes from before this version was installed aren't news."""
        if "seen" not in self.saved:
            moves = self.record.moves
            monday, level = moves[-1][:2] if moves else (self.record.start, 0)
            self.save(seen=[monday.isoformat(), level])

    # Changes that have happened
    ######################################################################

    def waiting(self) -> Change | None:
        """A change of rank that hasn't been opened."""
        moves = self.record.moves
        if not moves or "seen" not in self.saved:
            return None
        monday, level, shown = moves[-1]
        if today(self.record.col) - shown >= WAITS:
            return None
        seen, before = date.fromisoformat(self.saved["seen"][0]), self.saved["seen"][1]
        if monday < seen:
            return None  # a later one was opened, and then taken back
        if monday > seen:
            # this may not be the only one since
            before = next((was for day, was, _ in reversed(moves) if day <= seen), 0)
        return self.change(monday, level, before) if level != before else None

    def open_waiting(self) -> None:
        monday, level, _ = self.record.moves[-1]
        self.save(seen=[monday.isoformat(), level])

    @property
    def level(self) -> int:
        """The rank to show, which is the old one until its news is opened."""
        waiting = self.waiting()
        return waiting.before if waiting else self.record.level

    @property
    def reached(self) -> int:
        """The highest rank so far. The ones above it are kept a secret."""
        waiting = self.waiting()
        moves = self.record.moves[:-1] if waiting else self.record.moves
        return max((level for _, level, _ in moves), default=0)

    def change(self, monday: date, level: int, before: int) -> Change:
        days = self.record.story().days
        return Change(
            UP if level > before else DOWN,
            level,
            before,
            monday,
            career.count(days, monday - ONE),
        )

    def history(self) -> list[Change]:
        """Every change that has been opened, latest first."""
        moves = self.record.moves[:-1] if self.waiting() else self.record.moves
        found = [Change(START, 0, 0, self.record.start)]
        for monday, level, _ in moves:
            found.append(self.change(monday, level, found[-1].level))
        return found[::-1]

    # And one that's certain to
    ######################################################################

    def coming(self) -> Change | None:
        """The rank you'll have from the next check, once you've cleared enough."""
        now = today(self.record.col)
        if now not in self.record.cleared or self.waiting():
            return None
        race = self.record.race(now)
        level = level_for(race.cleared)
        if level <= self.record.level:
            return None
        return Change(COMING, level, self.record.level, race.monday, race.cleared)

    def is_open(self, coming: Change) -> bool:
        """You may earn a higher rank still in the same week, which is news again."""
        return self.saved.get("coming") == [coming.day.isoformat(), coming.level]

    def open_coming(self, coming: Change) -> None:
        self.save(coming=[coming.day.isoformat(), coming.level])

    # In words
    ######################################################################

    def next_name(self) -> str | None:
        """The next rank, if you've had it before or opened the news that it's yours."""
        level, promised = self.level + 1, self.saved.get("coming")
        if promised and date.fromisoformat(promised[0]) > today(self.record.col):
            level = max(level, promised[1])
            return GRADES[level]
        return GRADES[level] if level <= self.reached else None

    def starts(self, coming: Change) -> str:
        """Monday, or the date if the next Monday is on leave."""
        nearest = career.monday_of(today(self.record.col)) + timedelta(7)
        return "Monday" if coming.day == nearest else f"{coming.day.day} {coming.day:%b}"

    def cards_for(self, change: Change) -> int:
        """Cards done over the 14 days that decided it."""
        now = today(self.record.col)
        if change.day > now:
            days = [day for day, _ in self.record.race(now).days if day <= now]
        else:
            days = list(window(self.record.story().days, change.day - ONE))
        if not days:
            return 0
        counts = cards_per_day(self.record.col, min(days))
        return sum(counts.get(day, 0) for day in days)
