"""Days and grades that have to come out fair: daily limits, phones, leave and copies."""

import json
from datetime import datetime, timedelta

from aqt import gui_hooks, mw
from aqt.qt import QMessageBox, QPushButton, QTimer
from PyQt6.QtTest import QTest

import ward_round.career as career
import ward_round.copies as copies
import ward_round.days as day_records
import ward_round.handover as handover
import ward_round.windows as windows
from ward_round import ward
from ward_round.news import News

from .helpers import answer, begin, check, deck, faults, note, options, page, play, screenshot


def limit(did, reviews):
    conf = mw.col.decks.config_dict_for_deck_id(did)
    conf["rev"]["perDay"] = reviews
    mw.col.decks.update_config(conf)


def scenario_limits():
    """a deck done to its own daily limit clears the day, and nothing less does"""
    col = mw.col
    record = ward.chart.record
    now = day_records.today(col)
    did, _ = deck(0, 30, 2)
    limit(did, 0)
    record.check_today()
    check(day_records.due(col, []) == (0, 30), "everything held back")
    col.db.execute("insert into revlog values (5000,5,-1,3,5,5,2500,4000,1)")
    record.check_today()
    check(now not in record.cleared, "a backlog behind the limit isn't cleared by doing nothing")
    limit(did, 10)
    check(day_records.due(col, []) == (10, 20), "ten to do")
    begin(did)
    for _ in range(9):
        answer(3)
    record.check_today()
    check(now not in record.cleared, "nine isn't enough")
    play()
    QTest.qWait(1000)
    note(ward.handover.sheet.summary)
    check(now in record.cleared, "ten is")
    check(("Today", "Day cleared") in ward.handover.sheet.summary.rows, "and the sheet says so")
    screenshot("limit")

    # a filtered deck inside has no limit, and mustn't use up its parent's
    record.cleared.clear()
    filtered = col.sched.get_or_create_filtered_deck(0)
    filtered.name = "Medicine::Cram"
    filtered.config.search_terms[0].search = "deck:Medicine is:due"
    filtered.config.search_terms[0].limit = 5
    del filtered.config.search_terms[1:]
    col.sched.add_or_update_filtered_deck(filtered)
    check(day_records.due(col, []) == (5, 15), f"only the cram: {day_records.due(col, [])}")

    # with one ward, another deck's backlog mustn't keep it open
    other, _ = deck(0, 3, 2, "Surgery")
    options(other, "Surgery")
    limit(did, 10)  # adding a deck takes the limit off
    col.decks.remove([col.decks.id_for_name("Medicine::Cram")])
    ward.change(one_ward=True)
    begin(other)
    check(ward.strip.round.total == 13, f"ten done and three to go: {ward.strip.round}")
    play()
    QTest.qWait(1000)
    check(ward.strip.round.over and ward.handover.sheet.isVisible(), "the shared ward finishes")
    check(now in record.cleared, "and the day is cleared")
    check(not faults(), "no fault")


def scenario_latesync():
    """days finished on a phone count when this computer hears of them later"""
    col = mw.col
    record = ward.chart.record
    now = day_records.today(col)
    did, ids = deck(0, 12, 2)
    monday = career.monday_of(now)
    col.db.execute("delete from revlog")
    col.db.execute("update cards set due = ? where did = ?", col.sched.today + 30, did)
    number = [0]

    def did_card(card, back, interval, kind=1, ease=3, hour=12):
        day = now - timedelta(back)
        number[0] += 1
        when = int(datetime(day.year, day.month, day.day, hour).timestamp() * 1000) + number[0]
        col.db.execute(
            "insert into revlog values (?,?,-1,?,?,5,2500,4000,?)", when, card, ease, interval, kind
        )

    def cleared(back):
        return day_records.was_cleared(col, now - timedelta(back), record.left_out)

    did_card(ids[0], 20, 10)
    check(not cleared(12), "a day with no study")
    did_card(ids[1], 12, 30)
    check(cleared(12), "everything due was done")
    did_card(ids[1], 10, 30)
    check(not cleared(10), "one was due and left")
    did_card(ids[0], 10, 30, hour=20)
    check(cleared(10), "done later that day")
    did_card(ids[2], 9, -600, kind=0)
    check(not cleared(9), "left in learning")
    did_card(ids[2], 9, 5, kind=0, hour=13)
    check(cleared(9), "learnt that day")
    did_card(ids[3], 8, 3, hour=11)
    check(cleared(8), "nothing else due")
    did_card(ids[4], 5, 30)
    check(not cleared(5), "one was due five days ago")
    col.sched.suspend_cards([ids[3]])
    check(cleared(5), "unless it's suspended")
    col.sched.unsuspend_cards([ids[3]])
    first = col.db.scalar("select nid from cards where id = ?", ids[3])
    col.db.execute("update cards set nid = ? where id = ?", first, ids[4])
    check(cleared(5), "or a sibling was seen, which buries it")
    did_card(ids[5], 4, 30)
    limit(did, 1)
    check(cleared(4), "or the daily limit was reached")
    limit(did, 9999)
    check(not cleared(4), "with no limit it wasn't cleared")
    record.left_out = [did]
    check(not cleared(4), "a deck left out isn't study")
    record.left_out = []

    # the real thing: a sync brings in the last three weeks of phone days
    col.db.execute("delete from revlog")
    record.start = now - timedelta(40)
    record.cleared = {now - timedelta(b) for b in range(15, 40)}
    record.moves = [(monday - timedelta(14), 4, monday - timedelta(14))]
    record.settled = monday - timedelta(7)
    record.save()
    record.settle()
    check(record.level < 4, f"demoted for days it hasn't heard of: {record.moves}")
    gui_hooks.sync_will_start()
    for back in range(1, 25):
        did_card(ids[back % 12], back, 40)
    gui_hooks.sync_did_finish()
    check(
        all(now - timedelta(b) in record.cleared for b in range(1, 15)),
        "two weeks of phone days count",
    )
    check(
        now - timedelta(1) in day_records.from_runs(col.get_config("wardRound")["cleared"]), "saved"
    )
    check(record.level == 4 and len(record.moves) == 1, f"and the grade is back: {record.moves}")
    count = len(record.cleared)
    record.cleared.discard(now - timedelta(3))
    record.save()
    gui_hooks.sync_will_start()
    gui_hooks.sync_did_finish()
    check(len(record.cleared) == count - 1, "a sync with nothing new doesn't look again")
    check(not faults(), "no fault")


def scenario_away():
    """leave booked afterwards, and what an older synced copy can't undo"""
    col = mw.col
    record = ward.chart.record
    now = day_records.today(col)
    monday = career.monday_of(now)
    deck(0, 3, 2)
    away = (monday - timedelta(21), monday - timedelta(1))
    record.start = now - timedelta(90)
    record.cleared = {
        record.start + timedelta(i) for i in range(90) if record.start + timedelta(i) < away[0]
    }
    record.moves = [(monday - timedelta(35), 4, monday - timedelta(35))]
    record.settled = monday - timedelta(21)
    record.save()
    record.settle()
    check(record.level == 3, "three weeks off without leave costs a Consultant one grade")
    moves, today_is = list(record.moves), day_records.today
    levels = []
    for week in (1, 2, 3):  # and still nothing done
        monday_then = monday + timedelta(7 * week)
        day_records.today = lambda _col, day=monday_then: day
        record.settle()
        levels.append(record.level)
    day_records.today = today_is
    expected = [3, 2, 2] if now == monday else [3, 3, 2]
    check(levels == expected, f"then not again for two weeks: {levels}")
    record.moves, record.settled = moves, monday
    record.save()
    race = record.race(now)
    check(race.safe and not race.near_drop(3), "the race isn't towards a drop")
    ward.chart.redraw()
    mw.deckBrowser.refresh()
    QTest.qWait(700)
    text = page()["text"].lower()
    check("on monday" not in text and "to stay" not in text, "the deck screen doesn't threaten one")
    screenshot("safe")

    def use(act):
        def inside():
            window = mw.app.activeModalWidget()
            screenshot("leave")
            act(window)

        QTimer.singleShot(500, inside)
        ward.ask_leave()

    def book(window):
        window.first.setDate(away[0])
        window.last.setDate(away[1])
        window.save()

    use(book)
    check(record.leave == [away], f"leave in the past is saved: {record.leave}")
    check(record.level == 4 and len(record.moves) == 1, f"and the grade is back: {record.moves}")
    check(windows.joined([(3, 3)]) == [(3, 3)], "one is left alone")

    # a phone's copy, from before the leave was booked, replaces the synced one
    older = {**col.get_config("wardRound"), "leave": [], "left_out": []}
    older["moves"] = [*older["moves"], [monday.isoformat(), 0, now.isoformat()]]
    col.set_config("wardRound", older)
    col.remove_config("wardRoundChanged")
    record.load()
    check(record.leave == [away] and record.level == 4, "an older synced copy doesn't undo it")
    # another computer changes it later
    changed = col.get_config("wardRoundChanged")
    col.set_config("wardRound", {**col.get_config("wardRound"), "left_out": [7]})
    col.set_config("wardRoundChanged", {**changed, "left_out": changed["leave"] + 60})
    record.load()
    check(record.left_out == [7] and record.leave == [away], "a newer one does win")
    # 1.11.1 only knows of the first, and saves it without a time
    synced = {**col.get_config("wardRound"), "left_out": [8]}
    col.set_config("wardRound", synced)
    record.load()
    check(record.left_out == [8], "a change made in 1.11.1 on another computer is kept")
    record.left_out = []
    record.save()

    def remove(window):
        [b for b in window.findChildren(QPushButton) if b.text() == "Remove"][0].click()

    use(remove)
    check(record.leave == [] and record.level == 3, "taking it back is counted too")

    # away on the Monday that would have moved you up
    coming = monday + timedelta(7)
    record.moves, record.settled = [], monday
    record.cleared = {now - timedelta(i) for i in range(14)}
    record.leave = [(coming, coming + timedelta(2))]
    record.save()
    ahead = career.forecast(record.story(), record.leave, 0, now)
    check(
        ahead.monday == coming + timedelta(7) and not ahead.next_monday,
        f"checked on the Monday after: {ahead}",
    )
    words = handover.next_rank(News(record), record.story(), now)
    check(words == ("Next rank", "?"), f"the sheet keeps it a secret: {words}")
    news = News(record)
    news.open_coming(news.coming())
    words = handover.next_rank(news, record.story(), now)
    check("Monday" not in words[1] and str(ahead.monday.day) in words[1], f"then: {words}")
    check(not faults(), "no fault")


def scenario_copies():
    """both the file's copy and AnkiWeb's: only one runs, and it says so"""
    seen = getattr(mw, copies.ASKED, False)
    check(not seen and ward is not None, "one copy on its own says nothing")
    addons = mw.addonManager
    enabled = addons.isEnabled
    everything = addons.allAddons
    toggled = []
    written = []
    addons.allAddons = lambda: [*everything(), copies.FROM_ANKIWEB]
    addons.isEnabled = lambda name: name == copies.FROM_ANKIWEB or enabled(name)
    asked = gui_hooks.main_window_did_init.count()
    check(copies.another_copy_runs(), "this one came from a file, so it stays off")
    check(copies.another_copy_runs(), "and again")
    check(gui_hooks.main_window_did_init.count() == asked + 1, "but it's only asked once")
    gui_hooks.main_window_did_init.remove(copies.ask_soon)
    addons.toggleEnabled = lambda name, enable: toggled.append((name, enable))
    addons.writeConfig = lambda name, config: written.append((name, config))
    config = addons.getConfig
    addons.getConfig = lambda name: {"size": "large"} if name == copies.FROM_FILE else {"a": 1}
    addons.addonConfigDefaults = lambda name: {"a": 1}

    def press(words):
        box = mw.app.activeModalWidget()
        check(type(box) is QMessageBox, "a message")
        screenshot("copies")
        [b for b in box.buttons() if b.text().replace("&", "") == words][0].click()

    QTimer.singleShot(500, lambda: press("Not now"))
    copies.ask()
    check(not toggled, "not now leaves both")
    QTimer.singleShot(500, lambda: press("Turn it off"))
    copies.ask()
    check(toggled == [(copies.FROM_FILE, False)], "the file's copy is turned off")
    check(written == [(copies.FROM_ANKIWEB, {"size": "large"})], "its settings come along")
    addons.getConfig = config
    note(json.dumps(written))
