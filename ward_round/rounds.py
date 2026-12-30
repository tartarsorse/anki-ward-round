"""Works out where the round is up to. Reads the collection, never writes to it.

Everything is worked out again from Anki's review log each time, so undo,
burying, syncing, unsuspending more cards and closing Anki halfway through all
come out right.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cache
from typing import Optional

from .days import below
from .options import chosen

NEW_AFTER_REVIEWS, NEW_BEFORE_REVIEWS = 1, 2  # "New/review order" in deck options
DAY = 86400
HALF_DAY = 720  # minutes
LEARNING, RELEARNING, FILTERED = 0, 2, 3  # kinds of answer in the review log
LEARNING_CARD = 1  # the type of a card that's new and in learning
AGAIN, HARD, GOOD, EASY = 1, 2, 3, 4


@dataclass
class Turn:
    """One card's trip from first answer to finished for the day.

    A new card is worth one point for each learning step that comes round
    today, and any other card is worth one. No answer is ever worth more than one
    point, or patients would take fewer cards than you chose.
    """

    kind: str  # "new", "review", or "learning" if it was in learning already
    worth: int
    step: int = 0
    best: int = 0  # Again sends a card back, but never the ward
    answers: list[tuple[int, int]] = field(default_factory=list)  # (when, best so far)

    def answer(self, when: int, ease: int) -> None:
        if self.worth == 1:
            self.step = max(self.step, int(ease > AGAIN))
        elif ease == AGAIN:
            self.step = 0
        elif ease in (GOOD, EASY):
            self.step += 1
        self.best = min(self.worth, max(self.best, self.step))
        self.answers.append((when, self.best))

    def finish(self) -> None:
        """It won't be back today, perhaps sooner than expected: Easy skips the
        steps that are left. Those come off the end of the ward."""
        self.worth = self.best = max(1, self.best)
        self.answers[-1] = (self.answers[-1][0], self.best)


@dataclass(frozen=True)
class Round:
    seed: str  # keeps the same patients in the same beds all day
    passed: int  # points so far
    total: int
    done: int  # what the ward shows; holds back the last point until all is clear
    ed: tuple[bool, ...]  # for each bed, whether it's in ED
    over: bool
    admitted: int = 0  # ward patients who came in through ED yesterday
    yesterday: str = ""  # yesterday's seed, so they keep their faces
    pace: int = 5  # cards to a patient

    @property
    def beds(self) -> int:
        return len(self.ed)

    @property
    def ed_beds(self) -> int:
        return sum(self.ed)

    @property
    def bed(self) -> int:
        return min(self.beds - 1, self.done // self.pace)

    @property
    def step(self) -> int:
        return self.done % self.pace

    @property
    def begun(self) -> tuple[bool, ...]:
        """The beds the doctor has been to, which mustn't change any more."""
        return self.ed[: -(-self.done // self.pace)]


def current_round(
    col,
    counts: tuple[int, int, int] | None,
    session_cards: set[int],
    begun: dict[str, tuple[bool, ...]] | None = None,
    shared: set[int] | None = None,
    did: int | None = None,
) -> Round | None:
    """counts is Anki's own (new, learning, review), or None if no card is up.

    session_cards are cards answered since Anki opened. Cards leave a filtered
    deck once they are answered, so the deck alone can't tell us about them.
    begun holds the beds already visited in each round.
    shared is every deck on the shared ward, if there is one. A deck that isn't
    in it still gets a ward of its own.
    did is the deck to look at, or None for the one that's open.
    """
    did = did or col.decks.get_current_id()
    here = set(col.decks.deck_and_child_ids(did))
    together = shared is not None and did in shared
    dids = shared | here if together else here
    cutoff = col.sched.day_cutoff
    preset = col.decks.config_dict_for_deck_id(did)

    @cache
    def steps_in(deck: int) -> int:
        """Taken from the top deck when sharing, so that switching decks
        doesn't change what the cards already done are worth."""
        if not together:
            return steps_today(preset)
        top = col.decks.parents(deck)[:1] or [col.decks.get(deck)]
        return steps_today(col.decks.config_dict_for_deck_id(top[0]["id"]))

    steps = steps_in(did)

    # Each card is a list of turns. It has a second turn if it is rescheduled
    # to come up again on the same day, for example with Set Due Date.
    turns: list[Turn] = []
    open_turn: dict[int, Turn] = {}
    for when, cid, ease, kind, last_ivl, card_did, home_did in col.db.execute(
        """
select r.id, r.cid, r.ease, r.type, r.lastIvl, c.did, c.odid
from revlog r join cards c on c.id = r.cid
where r.id >= ? order by r.id""",
        (cutoff - DAY) * 1000,
    ):
        if not (card_did in dids or home_did in dids or cid in session_cards):
            continue
        turn = open_turn.get(cid)
        if ease == 0:  # rescheduled or reset by hand, not an answer
            open_turn.pop(cid, None)
            if turn and turn.best:
                turn.finish()
            elif turn:
                turns.remove(turn)
            continue
        was_new = kind == LEARNING and last_ivl == 0
        if not turn or was_new or (turn.best and kind not in (LEARNING, RELEARNING)):
            if was_new:
                turn = Turn("new", steps_in(home_did or card_did))
            elif kind == LEARNING:
                turn = Turn("learning", steps_in(home_did or card_did))
            else:
                turn = Turn("learning" if kind == RELEARNING else "review", 1)
            open_turn[cid] = turn
            turns.append(turn)
        turn.answer(when, ease)

    # cards still in learning that will come back today
    returning = {
        cid: (
            # Anki keeps the number of steps a card has left in the last three digits
            max(1, min(steps_in(home), left % 1000)) if kind == LEARNING_CARD else 1,
            queue,
            card_did,
        )
        for cid, kind, queue, card_did, home, left in col.db.execute(
            f"""
select id, type, queue, did, case when odid then odid else did end, left from cards
where did in ({",".join(map(str, dids))})
and ((queue = 1 and due < ?) or (queue = 3 and due <= ?) or queue = 4)""",
            cutoff,
            col.sched.today,
        )
    }
    # A card that won't be back today is finished with, even after Again.
    coming_back = {id(open_turn[cid]) for cid in returning if cid in open_turn}
    for turn in turns:
        if id(turn) not in coming_back:
            turn.finish()

    new_left, _, due_left = counts or (0, 0, 0)
    # In learning since another day. Anki shows those on a timer straight away,
    # and the rest along with the reviews.
    waiting = [card for cid, card in returning.items() if cid not in open_turn]
    now = [worth for worth, queue, card_did in waiting if card_did in here and queue != 3]
    later = [worth for worth, queue, card_did in waiting if card_did in here and queue == 3]
    # Reviews in the other decks on a shared ward. Their new cards join once
    # that deck is opened, as they aren't owed.
    elsewhere = due_elsewhere(col, dids, did) if together else 0
    passed = sum(turn.best for turn in turns)
    total = sum(turn.worth for turn in turns) + new_left * steps + due_left + elsewhere
    total += sum(worth for worth, _, _ in waiting)
    if not total:
        return None

    pace = chosen.pace
    over = counts is None and not returning and not elsewhere
    done = passed if over else min(passed, total - 1)
    beds = -(-total // pace)
    order = preset.get("newMix")
    new = [(True, steps)] * new_left
    due = [(False, 1)] * due_left + [(None, worth) for worth in later]
    ahead = [(None, worth) for worth in now] + in_order(new, due, order)
    ahead += [(False, 1)] * elsewhere
    cards = answered(turns) + place(ahead, sum(turn.worth for turn in turns))
    ed = find_ed(cards, beds, order, pace)

    ward = "all" if together else did
    seed = f"{cutoff}-{ward}"
    if begun and seed in begun:
        # work that turns up later can change the beds ahead, never those behind
        visited = begun[seed][: min(beds, done // pace + 1)]
        ed = [*visited, *ed[len(visited) :]]

    admitted = 0
    if any(ed) or order == NEW_BEFORE_REVIEWS:
        back = admitted_yesterday(col, dids, cutoff)
        admitted = min(ed.count(False), -(-back // pace))

    yesterday = f"{cutoff - DAY}-{ward}"
    return Round(seed, passed, total, done, tuple(ed), over, admitted, yesterday, pace)


def due_elsewhere(col, dids: set[int], did: int) -> int:
    """Reviews in the ward's other decks, after their daily limits."""
    total = 0
    for top in col.sched.deck_due_tree().children:
        if top.deck_id in dids:
            total += top.review_count
        for deck in (top, *below(top)):
            if deck.deck_id == did:
                total -= deck.review_count
    return max(0, total)


def steps_today(preset: dict) -> int:
    """How many right answers a new card needs before it's done for the day."""
    delays = preset.get("new", {}).get("delays") or [0]
    steps = 1
    for minutes in delays[1:]:
        if minutes >= HALF_DAY:
            break
        steps += 1
    return steps


# A card on its way round the ward: is it new, the points before it, its worth.
# The first is None for a card that was in learning already. It could turn up
# anywhere, so it counts on whichever ward the doctor is on when it does.
# Optional, as "bool | None" outside an annotation stops Python 3.9 loading this,
# and Anki came with 3.9 until 25.07.
Placed = tuple[Optional[bool], int, int]


def answered(turns: list[Turn]) -> list[Placed]:
    """The cards seen so far, with the points on the board when each came up."""
    gains = []
    for turn in turns:
        before = 0
        for when, best in turn.answers:
            gains.append((when, best - before))
            before = best
    gains.sort()
    cards = []
    points = i = 0
    for turn in turns:  # already in the order they were first answered
        while i < len(gains) and gains[i][0] < turn.answers[0][0]:
            points += gains[i][1]
            i += 1
        is_new = None if turn.kind == "learning" else turn.kind == "new"
        cards.append((is_new, points, turn.worth))
    return cards


def in_order(new: list, due: list, order: int | None) -> list:
    if order == NEW_BEFORE_REVIEWS:
        return new + due
    if order == NEW_AFTER_REVIEWS:
        return due + new
    # spread evenly, as Anki does
    spread = [
        ((i + 0.5) / len(cards), card) for cards in (new, due) for i, card in enumerate(cards)
    ]
    return [card for _, card in sorted(spread, key=lambda item: item[0])]


def place(ahead: list[tuple[bool | None, int]], points: int) -> list[Placed]:
    cards = []
    for is_new, worth in ahead:
        cards.append((is_new, points, worth))
        points += worth
    return cards


def find_ed(cards: list[Placed], beds: int, order: int | None, pace: int) -> list[bool]:
    """Which beds are in ED: those for new cards that come in a block.

    New cards mixed in among reviews stay on the ward, or the doctor would run
    back and forth. A second block, such as cards unsuspended in the afternoon,
    gets a second ED further along.
    """
    new = sum(is_new is True for is_new, _, _ in cards)
    due = sum(is_new is False for is_new, _, _ in cards)
    # Mixed evenly, new cards come in short runs. Only a longer one is a block.
    shortest = 3 if order == NEW_BEFORE_REVIEWS else 2 * -(-new // (due + 1)) + 5
    ed = [False] * beds
    runs: list[list[Placed]] = []
    kind = None
    for card in cards:
        if not runs or None not in (kind, card[0]) and card[0] != kind:
            runs.append([])
        runs[-1].append(card)
        kind = card[0] if card[0] is not None else kind
    for i, run in enumerate(runs):
        count = sum(is_new is True for is_new, _, _ in run)
        if not count or due and count < shortest:
            continue
        # learning cards after the last new one belong to what comes next
        points = found = 0
        for is_new, _, worth in run:
            points += worth
            if is_new:
                found = points
        # the patient being seen when they arrived is finished first
        first = -(-run[0][1] // pace)
        last = first + max(1, (found + pace // 2) // pace)
        if i == len(runs) - 1:
            last = beds  # nothing comes after them
        for bed in range(first, min(last, beds)):
            ed[bed] = True
    return ed


def admitted_yesterday(col, dids: set[int], cutoff: int) -> int:
    """How many of today's cards were first seen yesterday."""
    decks = ",".join(map(str, dids))
    return col.db.scalar(
        f"""
select count() from cards c where (did in ({decks}) or odid in ({decks}))
and id in (select cid from revlog where id >= ? and id < ? and type = {LEARNING} and lastIvl = 0 and ease > 0)
and ((queue = 1 and due < ?) or (queue in (2, 3) and due <= ?)
  or id in (select cid from revlog where id >= ? and ease > 0))""",
        (cutoff - 2 * DAY) * 1000,
        (cutoff - DAY) * 1000,
        cutoff,
        col.sched.today,
        (cutoff - DAY) * 1000,
    )
