"""A small status file for home screen widgets on a phone. Off unless turned on.

After each sync or change of leave, and as Anki closes, today's numbers go to a secret GitHub gist
that a widget can read with no key. They are numbers, dates and labels, never
anything from a card. The token stays in Anki's own profile on this computer,
beside the key Anki syncs with. It isn't in the file, the address, the add-on's
folder or anything that syncs.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

import requests
from aqt import gui_hooks, mw
from aqt.qt import QTimer
from aqt.theme import theme_manager

from . import career
from .career import GRADES, NEEDED, TOP
from .chart import Chart, low_recall_before
from .days import Record, today
from .guard import Guarded, careful
from .options import chosen
from .rounds import Round, current_round

VERSION = 1  # goes up if a field is ever renamed or removed
API = "https://api.github.com/gists"
READ = "https://gist.githubusercontent.com"
FILE = "ward-round.json"
PROFILE_KEY = "wardRoundPhone"
TIMEOUT = 8  # seconds, as Anki can't finish quitting until a send is over


# What's in the file
######################################################################


def status(
    col, record: Record, begun: dict[str, tuple[bool, ...]], shared: set[int] | None
) -> dict:
    now = today(col)
    level = record.level
    story = record.story()
    race = career.race(story, record.leave, now)
    # as race.missed counts them
    days = [career.MISSED if state == career.SWAP else state for _, state in race.days]
    ends = datetime.fromtimestamp(col.sched.day_cutoff).astimezone()
    return {
        "version": VERSION,
        "synced_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "day": now.isoformat(),
        "day_ends_at": ends.isoformat(timespec="seconds"),
        "shift": "night" if theme_manager.night_mode else "day",
        "doctor": chosen.doctor,
        "round": round_status(todays_rounds(col, record.left_out, begun, shared)),
        "day_cleared": now in record.cleared,
        "grade": level,
        "grade_name": GRADES[level],
        "grade_below": GRADES[level - 1] if level else None,
        "grade_above": GRADES[level + 1] if level < TOP else None,
        "race": {
            "days": days,
            "weekdays": "".join("MTWTFSS"[day.weekday()] for day, _ in race.days),
            "cleared": race.cleared,
            "missed": race.missed,
            "to_play": race.to_play,
            "before": race.before,
            "up_needs": NEEDED[level + 1] if level < TOP else None,
            "stay_needs": NEEDED[level],
            "settles_on": race.monday.isoformat(),
            "held_by_recall": low_recall_before(now + timedelta(1)),
            "on_leave": career.on_leave(record.leave, now),
        },
        # Booked ahead too, so that a widget knows without another sync. Both days count.
        "leave": [
            {"first": first.isoformat(), "last": last.isoformat()}
            for first, last in sorted(record.leave)
            if last >= now
        ],
        "streak": story.streak,
        "best_streak": story.best,
    }


def todays_rounds(
    col,
    left_out: list[int],
    begun: dict[str, tuple[bool, ...]],
    shared: set[int] | None,
) -> list[Round]:
    """Today's ward in every deck that counts, with the deck open now first."""
    open_now = col.decks.get_current_id()
    decks = [
        (deck.deck_id, deck.new_count, deck.review_count)
        for deck in col.sched.deck_due_tree().children
        if deck.deck_id not in left_out
    ]
    decks.sort(key=lambda deck: open_now not in col.decks.deck_and_child_ids(deck[0]))
    if shared is not None and decks:
        # one ward for them all, which counts the other decks' reviews itself
        did, _, due = decks[0]
        decks = [(did, sum(new for _, new, _ in decks), due)]
    rounds = []
    for did, new, due in decks:
        counts = (new, 0, due) if new or due else None
        if r := current_round(col, counts, set(), begun, shared, did):
            rounds.append(r)
    return rounds


def round_status(rounds: list[Round]) -> dict:
    """The wards added together, as the widget has room for one."""
    # patients seen come first on each ward, then whoever the doctor is with
    seen = [bed for r in rounds for bed in (r.ed if r.over else r.ed[: r.bed])]
    ed, ed_seen = sum(r.ed_beds for r in rounds), sum(seen)
    ward, ward_seen = sum(r.beds for r in rounds) - ed, len(seen) - sum(seen)
    left = ed + ward - len(seen)
    unfinished = [r for r in rounds if not r.over]
    at = None
    if unfinished:
        r = next((r for r in unfinished if r.passed), unfinished[0])
        in_ed = r.ed[r.bed]
        at = {
            "area": "ed" if in_ed else "ward",
            "number": (ed_seen if in_ed else ward_seen) + 1,
            "of": ed if in_ed else ward,
        }
    started = any(r.passed for r in rounds)
    return {
        "state": "done" if not left else "in_progress" if started else "not_started",
        "patients_total": ed + ward,
        "patients_left": left,
        "ed_total": ed,
        "ed_seen": ed_seen,
        "ward_total": ward,
        "ward_seen": ward_seen,
        "at": at,
    }


# Sending it
######################################################################


class Refused(Exception):
    """GitHub answered, but not with a yes."""

    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


def send(token: str, gist: str | None, text: str) -> dict:
    """Update the gist, or make one if there's no gist yet. Returns GitHub's answer."""
    body: dict = {"files": {FILE: {"content": text}}}
    if not gist:
        body |= {"public": False, "description": "Ward Round status for phone widgets"}
    answer = requests.request(
        "PATCH" if gist else "POST",
        f"{API}/{gist}" if gist else API,
        json=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
        },
        timeout=TIMEOUT,
    )
    if not answer.ok:
        raise Refused(answer.status_code)
    return answer.json()


def explain(fault: Exception) -> str:
    if not isinstance(fault, Refused):
        return "Couldn't reach GitHub"
    if fault.code == 401:
        return "GitHub didn't accept the token"
    if fault.code in (403, 404):
        return "The token isn't allowed to change gists"
    return f"GitHub had a problem ({fault.code})"


class Phone(Guarded):
    def __init__(self, chart: Chart, begun: dict, shared: Callable[[], set[int] | None]) -> None:
        self.chart = chart
        self.begun = begun
        self.shared = shared
        self.changed: Callable[[], None] = lambda: None  # tells an open window
        self.sending = False  # by hand, from that window
        self.lock = threading.Lock()  # one send at a time
        self.latest = 0
        gui_hooks.sync_did_finish.append(self.on_sync)
        chart.closing = self.send_quietly

    @property
    def saved(self) -> dict:
        """token, gist, address, sent and problem, kept for each Anki profile."""
        return mw.pm.profile.setdefault(PROFILE_KEY, {})

    @property
    def ready(self) -> bool:
        return bool(chosen.phone and self.saved.get("token") and self.saved.get("gist"))

    @careful
    def on_sync(self) -> None:
        # Once Anki has carried on, so that a sync never waits for this
        QTimer.singleShot(0, self.send_quietly)

    @careful
    def send_quietly(self) -> None:
        """If it doesn't get through, the next one will do."""
        if self.chart.record and mw.col and self.ready:
            self.start(self.write(), self.saved["gist"])

    def write(self) -> str:
        """Save the file on this computer too, where it's easy to look at."""
        found = status(mw.col, self.chart.record, self.begun, self.shared())
        text = json.dumps(found, indent=1)
        name = mw.pm.name.encode("utf-8").hex()
        path: Path = self.chart.files / f"phone-{name}.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, "utf-8")
        return text

    def turn_on(self, token: str) -> None:
        """From the window, and the only time a gist is made."""
        saved = self.saved
        if token:
            saved["token"] = token
            mw.pm.save()
        text = self.write()
        self.sending = True
        self.start(text, saved.get("gist"), by_hand=True)

    def forget(self) -> None:
        """Stop, and drop the token. The address stays, in case it's turned on again."""
        self.latest += 1  # and anything still waiting to go
        self.saved.pop("token", None)
        self.saved.pop("problem", None)
        mw.pm.save()

    def start(self, text: str, gist: str | None, by_hand: bool = False) -> None:
        self.latest += 1
        turn, saved = self.latest, self.saved
        token = saved["token"]

        def work() -> None:
            answer, problem = None, ""
            with self.lock:
                if turn != self.latest:
                    return  # there's a newer one behind it
                try:
                    try:
                        answer = send(token, gist, text)
                    except Refused as fault:
                        if not (by_hand and gist and fault.code == 404):
                            raise
                        answer = send(token, None, text)  # it was deleted on GitHub
                except Exception as fault:
                    problem = explain(fault)
            mw.taskman.run_on_main(lambda: self.finish(turn, saved, answer, problem, by_hand))

        # Not a daemon, so one sent while Anki closes gets to finish
        threading.Thread(target=work, name="ward-round-phone").start()

    @careful
    def finish(
        self, turn: int, saved: dict, answer: dict | None, problem: str, by_hand: bool
    ) -> None:
        if turn != self.latest:
            return
        saved["problem"] = problem
        if answer:
            saved["sent"] = datetime.now().timestamp()
            saved["gist"] = answer["id"]
            saved["address"] = f"{READ}/{answer['owner']['login']}/{answer['id']}/raw/{FILE}"
        if by_hand:
            self.sending = False
            mw.pm.save()
        self.changed()
