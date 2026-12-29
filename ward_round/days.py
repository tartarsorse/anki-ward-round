"""What the add-on remembers: cleared days, leave and the grade.

Anki's log has every answer but not whether everything due got done, so a mark
is saved the first time nothing is left. It all lives in the collection's config,
which syncs. A sync can replace that config with an older copy from another
device, so a second copy is kept on this computer and the two are joined.
"""

from __future__ import annotations

import json
import time
from collections import Counter
from collections.abc import Iterable
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

from .career import LEAVE, WINDOW, Race, Story, count, level_for, monday_of, race, tell

KEY = "wardRound"
# When each choice was last changed. Kept apart, as versions up to 1.11.1 drop
# anything in KEY that they don't know. New things to save belong in here too.
CHANGED_KEY = "wardRoundChanged"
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
        self.changed: dict[str, float] = {}  # when the leave, decks and grade were
        self.as_saved: dict[str, list] = {}
        self.load()

    def load(self) -> None:
        """Join the synced copy with this computer's, and fix whichever is behind."""
        synced = self.col.get_config(KEY) or {}
        try:
            local = json.loads(self.backup.read_text("utf-8"))
        except (OSError, ValueError):
            local = {}
        synced_changed = self.col.get_config(CHANGED_KEY) or {}
        local_changed = local.get("changed", {})
        self.changed = {
            name: max(synced_changed.get(name, 0), local_changed.get(name, 0))
            for name in {*synced_changed, *local_changed}
        }

        def newest(name: str) -> list:
            """The synced copy's, unless this computer's was changed later."""
            ours = local_changed.get(name, 0) > synced_changed.get(name, 0)
            first, second = (local, synced) if ours else (synced, local)
            return (first if name in first else second).get(name, [])

        for copy in (synced, local):
            self.cleared |= from_runs(copy.get("cleared", []))
            if "start" in copy:
                self.start = min(self.start, date.fromisoformat(copy["start"]))
        self.left_out = newest("left_out")
        self.leave = [
            (date.fromisoformat(first), date.fromisoformat(last)) for first, last in newest("leave")
        ]
        # The copy that has settled more Mondays knows the grade best. For the same
        # one, it's whichever checked it again later.
        latest, _ = max(
            ((synced, synced_changed), (local, local_changed)),
            key=lambda copy: (copy[0].get("settled") or "", copy[1].get("grade", 0)),
        )
        if latest.get("settled"):
            self.settled = date.fromisoformat(latest["settled"])
            self.moves = [
                (date.fromisoformat(monday), level, date.fromisoformat(shown))
                for monday, level, shown in latest.get("moves", [])
            ]
        self.as_saved = self.choices()
        self.save()

    def choices(self) -> dict[str, list]:
        return {"left_out": list(self.left_out), "leave": list(self.leave)}

    def save(self) -> None:
        choices = self.choices()
        for name, value in choices.items():
            if value != self.as_saved[name]:
                self.changed[name] = time.time()
        self.as_saved = choices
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
        if self.changed and self.col.get_config(CHANGED_KEY) != self.changed:
            self.col.set_config(CHANGED_KEY, self.changed)
        text = json.dumps({**data, "changed": self.changed})
        if not self.backup.exists() or self.backup.read_text("utf-8") != text:
            self.backup.parent.mkdir(exist_ok=True)
            partial = self.backup.with_suffix(".tmp")
            partial.write_text(text, "utf-8")
            partial.replace(self.backup)

    def check_today(self) -> int:
        """Mark today if it's done. Returns how many cards are due.

        A mark is never taken back, even if more cards turn up later.
        """
        left, held_back = due(self.col, self.left_out)
        day = today(self.col)
        if not left and day not in self.cleared and has_studied(self.col):
            # with more behind a daily limit, some of it has to be done
            if not held_back or self.done_today():
                self.cleared.add(day)
                self.save()
        return left

    def check_past(self, days: Iterable[date]) -> set[date]:
        """Mark days that turn out to have been finished on another device."""
        found = {
            day
            for day in days
            if self.start <= day < today(self.col)
            and day not in self.cleared
            and was_cleared(self.col, day, self.left_out)
        }
        if found:
            self.cleared |= found
            self.save()
        return found

    def done_today(self) -> int:
        now = today(self.col)
        return cards_per_day(self.col, now, self.left_out).get(now, 0)

    @property
    def level(self) -> int:
        return self.moves[-1][1] if self.moves else 0

    def safe_on(self, monday: date) -> bool:
        """After a drop, the grade can't go down again until all the days that
        count for it are new ones."""
        if not self.moves:
            return False
        before = self.moves[-2][1] if len(self.moves) > 1 else 0
        _, level, shown = self.moves[-1]
        return level < before and monday < shown + timedelta(WINDOW)

    def race(self, now: date, counts: dict[date, int] | None = None) -> Race:
        """See career.race. It's never towards a drop that can't happen."""
        found = race(self.story(), self.leave, now, counts)
        return replace(found, safe=self.safe_on(found.monday))

    def story(self) -> Story:
        return tell(self.start, self.cleared, self.leave, today(self.col))

    def settle(self) -> None:
        """Check the grade, once each Monday or on the first day back after it."""
        now = today(self.col)
        monday = monday_of(now)
        if monday <= self.start or (self.settled and self.settled >= monday):
            return
        days = self.story().days
        if days[monday] != LEAVE:
            level = level_for(count(days, monday - timedelta(1)))
            if level < self.level:
                # one step at a time, and not again for the same bad stretch
                level = self.level if self.safe_on(monday) else self.level - 1
            if level != self.level:
                self.moves.append((monday, level, now))
        self.settled = monday
        self.save()

    def settle_again(self) -> None:
        """Check this week's grade over again, as the days behind it have changed."""
        monday = monday_of(today(self.col))
        if self.settled != monday:
            return  # it's still to come
        before = self.moves
        self.moves = [move for move in before if move[0] != monday]
        self.settled = None
        self.changed["grade"] = time.time()
        self.settle()
        if [move[:2] for move in self.moves] == [move[:2] for move in before]:
            self.moves = before  # no different, so it isn't news again
        self.save()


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
    return due(col, left_out)[0]


def due(col, left_out: list[int]) -> tuple[int, int]:
    """(reviews still to do today and cards in learning, reviews behind a daily limit)

    New cards aren't counted: how many you see is a setting, not work owed.
    """
    skip = ignored(col, left_out)
    # odid and odue are a card's own deck and date while it's in a filtered deck,
    # where there are no limits
    free = col.db.scalar(
        f"""
select count() from cards
where ((queue = 1 and due < ?) or (odid and queue in (2, 3) and odue <= ?))
and (case when odid then odid else did end) not in ({skip})""",
        col.sched.day_cutoff,
        col.sched.today,
    )
    waiting = dict(
        col.db.execute(
            f"""
select did, count() from cards
where not odid and queue in (2, 3) and due <= ? and did not in ({skip}) group by did""",
            col.sched.today,
        )
    )
    if not waiting:
        return free, 0
    shown = 0
    for top in col.sched.deck_due_tree().children:
        decks = [top, *below(top)]
        here = sum(waiting.get(deck.deck_id, 0) for deck in decks)
        cram = sum(reviews_shown(deck) for deck in decks if deck.filtered)
        if here and not top.filtered:
            shown += min(here, max(0, reviews_shown(top) - cram))
    return free + shown, sum(waiting.values()) - shown


def below(deck) -> list:
    """Every subdeck of a deck in Anki's own list."""
    return [found for child in deck.children for found in (child, *below(child))]


def reviews_shown(deck) -> int:
    """After the daily limits, along with cards in learning since another day."""
    return deck.review_count + deck.learn_count - deck.intraday_learning


def answers_per_day(col, days: int = WINDOW) -> dict[date, int]:
    """How many times you answered on each of the last few days, before today."""
    now = today(col)
    first = now - timedelta(days)
    shift = rollover(col) * 3600
    return {
        date.fromisoformat(day): count
        for day, count in col.db.execute(
            """
select date(id / 1000 - ?, 'unixepoch', 'localtime') as day, count()
from revlog where id >= ? and ease > 0 group by day""",
            shift,
            starts(col, first) * 1000,
        )
        if first <= date.fromisoformat(day) < now
    }


def starts(col, day: date) -> int:
    """When one of Anki's days began."""
    return int(datetime(day.year, day.month, day.day).timestamp()) + rollover(col) * 3600


def was_cleared(col, day: date, left_out: Iterable[int]) -> bool:
    """Whether everything due on a past day was done, going by the review log.

    The log has when each card would be due next, so it shows which were left.
    It can't show what was suspended or buried back then. So cards suspended now
    are passed over, as are those with a sibling seen that day.
    """
    begin, end = starts(col, day), starts(col, day + timedelta(1))
    skip = ignored(col, left_out)
    # reviews done that day in each deck, along with its subdecks
    done: Counter[int] = Counter()
    seen = set()
    studied = False
    for nid, did, reviews in col.db.execute(
        f"""
select nid, home, count(distinct case when type = 1 then cid end) from (
  select c.nid as nid, r.cid as cid, r.type as type,
    case when c.odid then c.odid else c.did end as home
  from revlog r join cards c on c.id = r.cid
  where r.id >= ? and r.id < ? and r.ease > 0)
where home not in ({skip}) group by nid, home""",
        begin * 1000,
        end * 1000,
    ):
        studied = True
        seen.add(nid)
        for deck in with_parents(col, did):
            done[deck] += reviews
    if not studied:
        return False
    # With max(), SQLite takes the other columns from that same row: here, the
    # last thing that happened to each card by the end of the day. Going over
    # cards early in a filtered deck, without rescheduling, changes nothing.
    # Rescheduling (5) counts from the last answer.
    for nid, did, when, interval in col.db.execute(
        f"""
select nid, home, case when type = 5 then ifnull((select max(id) from revlog
  where cid = last.cid and id < last.id and ease > 0), id) else id end, ivl from (
  select max(r.id) as id, r.cid as cid, r.ivl as ivl, r.type as type, c.nid as nid,
    case when c.odid then c.odid else c.did end as home
  from revlog r join cards c on c.id = r.cid
  where r.id < ? and c.queue != -1 and not (r.type = 3 and r.factor = 0)
  group by r.cid) as last
where home not in ({skip})""",
        end * 1000,
    ):
        if interval < 0:  # seconds, for a card in learning
            if when // 1000 - interval < end:
                return False
        elif 0 < interval <= (end - 1 - when // 1000) // DAY:
            if nid not in seen and not reached_limit(col, did, done):
                return False
    return True


def with_parents(col, did: int) -> list[int]:
    return [did, *(deck["id"] for deck in col.decks.parents(did))]


def reached_limit(col, did: int, done: Counter[int]) -> bool:
    """Whether a day's reviews used up the limit of a deck or one above it."""
    for deck in with_parents(col, did):
        limit = (col.decks.get(deck) or {}).get("reviewLimit")
        if limit is None:
            limit = col.decks.config_dict_for_deck_id(deck)["rev"]["perDay"]
        if done[deck] and done[deck] >= limit:
            return True
    return False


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
