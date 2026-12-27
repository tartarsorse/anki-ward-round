"""How often older cards are remembered, against the target set in Anki.

This follows the "True retention" table in Anki's stats: only cards last seen
on an earlier day count, and only the first answer of the day, so going over a
card again until it sticks doesn't change the number.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from .days import DAY, rollover

DEFAULT_TARGET = 90  # Anki's own default, used when there is no target to read
FEWEST = 5  # a day with fewer older cards than this gets no point on the line
ENOUGH = 100  # with fewer than this, one bad day would swing the number
SLACK = 5  # points under target before recall holds a grade back


@dataclass(frozen=True)
class Recall:
    right: int
    asked: int
    target: int
    days: dict[date, float]  # percent right, for days with enough cards

    @property
    def percent(self) -> int | None:
        """None until there are enough cards to go by."""
        # rounded down, so 89.6 never passes for a target of 90
        return self.right * 100 // self.asked if self.asked >= ENOUGH else None

    @property
    def low(self) -> bool:
        return self.percent is not None and self.percent < self.target - SLACK


def recall_between(col, first: date, end: date) -> Recall:
    """From the first day up to, but not including, the end day."""
    since = datetime(first.year, first.month, first.day).timestamp()
    per_day: dict[date, list[int]] = {}
    per_deck: dict[int, int] = {}
    # With min(), SQLite takes the other columns from that same row: here, the
    # first answer a card got that day.
    for day, did, asked, right in col.db.execute(
        """
select day, did, count(), sum(ease > 1) from (
  select date(r.id / 1000 - ?, 'unixepoch', 'localtime') as day, min(r.id),
    r.ease as ease, r.type as type, r.lastIvl as ivl, r.factor as factor,
    case when c.odid then c.odid else c.did end as did
  from revlog r left join cards c on c.id = r.cid
  where r.id >= ? and r.ease > 0 group by day, r.cid)
where (type = 1 or ivl >= 1 or ivl <= ?) and not (type = 3 and factor = 0)
group by day, did""",
        rollover(col) * 3600,
        int(since * 1000),
        -DAY,
    ):
        if not first <= date.fromisoformat(day) < end:
            continue
        totals = per_day.setdefault(date.fromisoformat(day), [0, 0])
        totals[0] += right
        totals[1] += asked
        if did:  # not a card that has been deleted since
            per_deck[did] = per_deck.get(did, 0) + asked

    return Recall(
        right=sum(right for right, _ in per_day.values()),
        asked=sum(asked for _, asked in per_day.values()),
        target=target(col, per_deck or {col.decks.get_current_id(): 1}),
        days={
            day: 100 * right / asked
            for day, (right, asked) in sorted(per_day.items())
            if asked >= FEWEST
        },
    )


def target(col, per_deck: dict[int, int]) -> int:
    """Desired retention, averaged over the decks the cards came from."""
    if not col.get_config("fsrs", False):
        return DEFAULT_TARGET
    total = weight = 0.0
    for did, asked in per_deck.items():
        deck = col.decks.get(did, default=False)
        if not deck or deck["dyn"]:
            continue
        wanted = deck.get("desiredRetention")  # a deck can override its preset
        if not wanted:
            wanted = col.decks.config_dict_for_deck_id(did).get("desiredRetention")
        if wanted:
            total += asked * (wanted if wanted > 1 else wanted * 100)
            weight += asked
    return round(total / weight) if weight else DEFAULT_TARGET
