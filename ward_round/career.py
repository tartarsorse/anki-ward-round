"""Grades, streaks, shift swaps and leave.

Everything here is worked out from the saved days, apart from the grade itself.
That is settled once a week and saved, so it can't shift under you midweek.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta

GRADES = ("Med Student", "Intern", "Resident", "Registrar", "Consultant")
NEEDED = (0, 5, 8, 11, 13)  # days cleared out of the last WINDOW
TOP = len(GRADES) - 1
WINDOW = 14
SWAP_EVERY = 7
MOST_SWAPS = 2
ONE = timedelta(1)

CLEARED, SWAP, LEAVE, MISSED, TODAY = "cleared", "swap", "leave", "missed", "today"
BEFORE, AHEAD = "before", "ahead"  # before the add-on, and still to come


def a_grade(level: int) -> str:
    return f"{'an' if GRADES[level] == 'Intern' else 'a'} {GRADES[level]}"


def monday_of(day: date) -> date:
    return day - timedelta(day.weekday())


def level_for(cleared: int) -> int:
    return max(i for i, need in enumerate(NEEDED) if cleared >= need)


@dataclass(frozen=True)
class Story:
    """Every day since the add-on was installed."""

    days: dict[date, str]
    streak: int
    best: int
    swaps: int

    @property
    def percent(self) -> int | None:
        """Share of days cleared. Leave and an unfinished today don't count."""
        counted = [d for d in self.days.values() if d not in (LEAVE, TODAY)]
        return 100 * counted.count(CLEARED) // len(counted) if counted else None


def tell(start: date, cleared: set[date], leave: list[tuple[date, date]], now: date) -> Story:
    days: dict[date, str] = {}
    streak = best = swaps = towards_swap = 0
    day = start
    while day <= now:
        if day in cleared:
            days[day] = CLEARED
            streak += 1
            best = max(best, streak)
            towards_swap += 1
            if towards_swap == SWAP_EVERY:
                towards_swap = 0
                swaps = min(MOST_SWAPS, swaps + 1)
        elif on_leave(leave, day):
            days[day] = LEAVE  # nothing gained or lost
        elif day == now:
            days[day] = TODAY
        elif swaps:
            days[day] = SWAP  # keeps the streak, but isn't a cleared day
            swaps -= 1
        else:
            days[day] = MISSED
            streak = towards_swap = 0
        day += ONE
    return Story(days, streak, best, swaps)


def on_leave(leave: list[tuple[date, date]], day: date) -> bool:
    return any(first <= day <= last for first, last in leave)


def window(days: dict[date, str], end: date) -> Iterator[date]:
    """The last 14 days up to end, stepping over leave."""
    found = 0
    while end in days and found < WINDOW:
        if days[end] != LEAVE:
            found += 1
            yield end
        end -= ONE


def count(days: dict[date, str], end: date) -> int:
    return sum(days[day] == CLEARED for day in window(days, end))


@dataclass(frozen=True)
class Forecast:
    """How the coming Mondays look."""

    to_next: int | None  # days still to clear for the next grade, None at the top
    next_monday: bool  # whether that can happen this coming Monday
    monday: date  # the next time the grade is checked
    to_stay: int  # days still to clear this week to keep this grade
    spare: int  # days left this week beyond those
    likely: int  # the best grade still possible this coming Monday


def next_check(leave: list[tuple[date, date]], now: date) -> date:
    """The next Monday that isn't on leave, as the grade isn't checked on those."""
    monday = monday_of(now) + timedelta(7)
    while on_leave(leave, monday):
        monday += timedelta(7)
    return monday


def look_ahead(
    story: Story, leave: list[tuple[date, date]], now: date
) -> tuple[dict[date, str], set[date]]:
    """The coming weeks as if every day gets cleared, and which days those are."""
    ahead = dict(story.days)
    first = next_check(leave, now)
    todo = set()
    day = now
    while day < first + timedelta(7 * 10):
        if ahead.get(day) != CLEARED and not on_leave(leave, day):
            ahead[day] = CLEARED
            todo.add(day)
        else:
            ahead.setdefault(day, LEAVE)
        day += ONE
    return ahead, todo


@dataclass(frozen=True)
class Race:
    """The 14 days that the coming Monday counts, oldest first.

    Cleared days race towards the next grade, and missed ones towards the last.
    """

    days: list[tuple[date, str]]
    monday: date
    tried: int = 0  # how many of the missed days had some cards done
    safe: bool = False  # the grade can't go down this time, see Record.safe_on

    def stay(self, level: int) -> int:
        """How many cleared days keep the grade, or 0 if it can't be lost."""
        return 0 if self.safe else NEEDED[level]

    def total(self, *states: str) -> int:
        return sum(state in states for _, state in self.days)

    @property
    def cleared(self) -> int:
        return self.total(CLEARED)

    @property
    def missed(self) -> int:
        # a shift swap saves the streak, but for the grade it's a missed day
        return self.total(MISSED, SWAP)

    @property
    def to_play(self) -> int:
        return self.total(TODAY, AHEAD)

    @property
    def before(self) -> int:
        return self.total(BEFORE)

    def near_next(self, level: int) -> float:
        """How close the next grade is, from 0 to 1."""
        return min(1.0, self.cleared / NEEDED[level + 1]) if level < TOP else 0.0

    def near_drop(self, level: int) -> float:
        """How close the grade below is, from 0 to 1. At 1 it can't be avoided."""
        if not self.stay(level):
            return 0.0
        return min(1.0, (self.missed + self.before) / (WINDOW + 1 - NEEDED[level]))


def race(
    story: Story,
    leave: list[tuple[date, date]],
    now: date,
    counts: dict[date, int] | None = None,
) -> Race:
    """counts is how many cards were done each day, to tell which missed days were tried."""
    ahead, todo = look_ahead(story, leave, now)
    sunday = next_check(leave, now) - ONE
    days = [
        (day, ahead[day] if day not in todo else TODAY if day == now else AHEAD)
        for day in window(ahead, sunday)
    ]
    while len(days) < WINDOW:
        days.append((days[-1][0] - ONE if days else sunday, BEFORE))
    tried = sum(state in (MISSED, SWAP) and bool((counts or {}).get(day)) for day, state in days)
    return Race(days[::-1], sunday + ONE, tried)


def forecast(story: Story, leave: list[tuple[date, date]], level: int, now: date) -> Forecast:
    ahead, todo = look_ahead(story, leave, now)
    first = next_check(leave, now)

    def look(monday: date) -> tuple[int, int]:
        """(already cleared, still to come) in the days that Monday counts"""
        chosen = list(window(ahead, monday - ONE))
        coming = sum(d in todo for d in chosen)
        return sum(ahead[d] == CLEARED for d in chosen) - coming, coming

    have, coming = look(first)
    to_stay = max(0, NEEDED[level] - have)
    to_next, soon = None, False
    if level < TOP:
        for week in range(10):
            monday = first + timedelta(7 * week)
            if on_leave(leave, monday):
                continue
            got, more = look(monday)
            short = max(0, NEEDED[level + 1] - got)
            if short <= more:
                to_next, soon = short, monday == monday_of(now) + timedelta(7)
                break
    return Forecast(to_next, soon, first, to_stay, coming - to_stay, level_for(have + coming))
