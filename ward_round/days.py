"""What the add-on remembers: cleared days, leave and the grade.

Anki's log has every answer but not whether everything due got done, so a mark
is saved the first time nothing is left. It all lives in the collection's config,
which syncs. A sync can replace that config with an older copy from another
device, so a second copy is kept on this computer and the two are joined.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta
from pathlib import Path

from .career import LEAVE, Story, count, level_for, monday_of, tell

KEY = "wardRound"
DAY = 86400


def today(col) -> date:
    """Anki's own day, which starts at 4am unless that has been changed."""
    middle = col.sched.day_cutoff - DAY // 2
    return datetime.fromtimestamp(middle - rollover(col) * 3600).date()


def rollover(col) -> int:
    return col.get_config("rollover", 4)


def to_runs(days: set[date]) -> list[list]:
    """{1st, 2nd, 3rd, 7th} becomes [["..01", 3], ["..07", 1]], to stay small."""
    runs: list[list] = []
    previous = None
    for day in sorted(days):
        if previous and day - previous == timedelta(1):
            runs[-1][1] += 1
        else:
            runs.append([day.isoformat(), 1])
        previous = day
    return runs


def from_runs(runs: list[list]) -> set[date]:
    return {
        date.fromisoformat(first) + timedelta(i) for first, length in runs for i in range(length)
    }


class Record:
    """What is saved for one profile."""

    def __init__(self, col, backup: Path) -> None:
        self.col = col
        self.backup = backup
        self.cleared: set[date] = set()
        self.start = today(col)
        self.left_out: list[int] = []  # decks that don't count
        self.leave: list[tuple[date, date]] = []  # first and last day of each
        self.settled: date | None = None  # the last Monday the grade was checked
        # (Monday, new grade, the day it was first shown) for each change
        self.moves: list[tuple[date, int, date]] = []
        self.load()

    def load(self) -> None:
        """Join the synced copy with this computer's, and fix whichever is behind."""
        synced = self.col.get_config(KEY) or {}
        try:
            local = json.loads(self.backup.read_text("utf-8"))
        except (OSError, ValueError):
            local = {}
        for copy in (synced, local):
            self.cleared |= from_runs(copy.get("cleared", []))
            if "start" in copy:
                self.start = min(self.start, date.fromisoformat(copy["start"]))
        self.left_out = newest("left_out", synced, local)
        self.leave = [
            (date.fromisoformat(first), date.fromisoformat(last))
            for first, last in newest("leave", synced, local)
        ]
        # the copy that has settled more Mondays knows the grade best
        latest = max((synced, local), key=lambda copy: copy.get("settled") or "")
        if latest.get("settled"):
            self.settled = date.fromisoformat(latest["settled"])
            self.moves = [
                (date.fromisoformat(monday), level, date.fromisoformat(shown))
                for monday, level, shown in latest.get("moves", [])
            ]
        self.save()

    def save(self) -> None:
        data = {
            "start": self.start.isoformat(),
            "cleared": to_runs(self.cleared),
            "left_out": self.left_out,
            "leave": [[first.isoformat(), last.isoformat()] for first, last in self.leave],
            "settled": self.settled.isoformat() if self.settled else None,
            "moves": [[m.isoformat(), level, shown.isoformat()] for m, level, shown in self.moves],
        }
        if self.col.get_config(KEY) != data:
            self.col.set_config(KEY, data)
        text = json.dumps(data)
        if not self.backup.exists() or self.backup.read_text("utf-8") != text:
            self.backup.parent.mkdir(exist_ok=True)
            partial = self.backup.with_suffix(".tmp")
            partial.write_text(text, "utf-8")
            partial.replace(self.backup)

    def check_today(self) -> int:
        """Mark today if it's done. Returns how many cards are due.

        A mark is never taken back, even if more cards turn up later.
        """
        left = due_left(self.col, self.left_out)
        day = today(self.col)
        if not left and day not in self.cleared and has_studied(self.col):
            self.cleared.add(day)
            self.save()
        return left

    def done_today(self) -> int:
        now = today(self.col)
        return cards_per_day(self.col, now, self.left_out).get(now, 0)

    @property
    def level(self) -> int:
        return self.moves[-1][1] if self.moves else 0

    def story(self) -> Story:
        return tell(self.start, self.cleared, self.leave, today(self.col))

    def settle(self, held: Callable[[date], bool]) -> None:
        """Check the grade, once each Monday or on the first day back after it.

        held says whether recall was too low, up to a given day, to move up.
        """
        now = today(self.col)
        monday = monday_of(now)
        if monday <= self.start or (self.settled and self.settled >= monday):
            return
        days = self.story().days
        if days[monday] != LEAVE:
            level = level_for(count(days, monday - timedelta(1)))
            if level < self.level or (level > self.level and not held(monday)):
                self.moves.append((monday, level, now))
        self.settled = monday
        self.save()


def newest(name: str, synced: dict, local: dict) -> list:
    return (synced if name in synced else local).get(name, [])


def has_studied(col) -> bool:
    return bool(col.db.scalar("select 1 from revlog where ease > 0 limit 1"))


def ignored(col, left_out: Iterable[int]) -> str:
    """The decks left out and all their subdecks, for use in SQL."""
    skip = {0}
    for did in left_out:
        if col.decks.name_if_exists(did):
            skip.update(col.decks.deck_and_child_ids(did))
    return ",".join(map(str, skip))


def due_left(col, left_out: list[int]) -> int:
    """Reviews due today plus cards still in learning, before any daily limit.

    New cards aren't counted: how many you see is a setting, not work owed.
    """
    # odid and odue are a card's own deck and date while it's in a filtered deck
    return col.db.scalar(
        f"""
select count() from cards
where ((queue = 1 and due < ?)
    or (queue in (2, 3) and (case when odue then odue else due end) <= ?))
and (case when odid then odid else did end) not in ({ignored(col, left_out)})""",
        col.sched.day_cutoff,
        col.sched.today,
    )


def cards_per_day(col, first: date, left_out: Iterable[int] = ()) -> dict[date, int]:
    """How many cards you got right on each day since first.

    A learning card counts each time, as it does on the ward and in Anki's own
    count of cards studied.
    """
    counted = ""
    if left_out:
        counted = f"""and cid not in (select id from cards where
(case when odid then odid else did end) in ({ignored(col, left_out)}))"""
    shift = rollover(col) * 3600
    since = datetime(first.year, first.month, first.day).timestamp()
    return {
        date.fromisoformat(day): count
        for day, count in col.db.execute(
            f"""
select date(id / 1000 - ?, 'unixepoch', 'localtime') as day, count()
from revlog where id >= ? and ease > 1 {counted} group by day""",
            shift,
            int(since * 1000),
        )
    }


def cards_coming(col, last: date) -> dict[date, int]:
    """Reviews already scheduled for each day after today, up to last.

    Suspended and new cards aren't scheduled, so they aren't in here.
    """
    now = today(col)
    return {
        now + timedelta(ahead): count
        for ahead, count in col.db.execute(
            """
select (case when odue then odue else due end) - ? as ahead, count() from cards
where queue in (2, 3) group by ahead having ahead between 1 and ?""",
            col.sched.today,
            (last - now).days,
        )
    }


def cards_ever(col) -> int:
    """Every card you got right, on every day in Anki's log."""
    return sum(cards_per_day(col, date(2000, 1, 1)).values())
