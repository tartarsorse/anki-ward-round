"""The ward under the cards: beds, the doctor, coffee breaks and confetti."""

import time

from aqt import gui_hooks, mw
from aqt.qt import Qt
from aqt.theme import Theme
from PyQt6.QtTest import QTest

import ward_round
import ward_round.strip as strip_module
from ward_round import chosen, ward

from .helpers import (
    answer,
    begin,
    check,
    dark,
    deck,
    faults,
    kinds,
    note,
    options,
    play,
    screenshot,
    sheet_on_page,
    snapshot,
    until,
)


def pose():
    """how the strip really draws the doctor"""
    real = strip_module.sprite
    seen = []
    strip_module.sprite = lambda n: (seen.append(n), real(n))[1]
    try:
        ward.strip.render_image(1.0)
    finally:
        strip_module.sprite = real
    return next(n for n in seen if n.startswith(("doc", "wave", "rest"))), "b_break" in seen


def scenario_main():
    deck(8, 17, 2)
    mw.moveToState("overview")
    QTest.qWait(300)
    check(not snapshot()["visible"], "hidden on overview")
    began = time.time()
    mw.moveToState("review")
    QTest.qWait(1200)
    until(lambda: ward.strip.background)
    note("colour after", time.time() - began)
    note(snapshot())
    screenshot("1_start")
    check(ward.strip.background.name() == "#ffffff", "matches card colour")
    check(
        snapshot()["round"].total == 33 and snapshot()["round"].ed_beds == 3,
        "8 new cards of two steps and 17 due: 33 points, 3 ED beds",
    )
    check(mw.app.focusWidget() is not ward.strip, "no focus")
    i = 0
    while mw.state == "review" and i < 80:
        e = 1 if i in (3, 12) else 3
        before = snapshot()
        if before["round"].passed >= before["round"].total - 2:
            e = 4
        answer(e)
        a = snapshot()
        note(i, e, a)
        i += 1
        if a["round"].passed < before["round"].passed:
            check(False, "never goes backwards")
        if e == 1:
            check(
                a["bubble"] == "b_again" and a["round"][:3] == before["round"][:3],
                "again waits, total same",
            )
        if i == 7:
            QTest.qWait(1100)
            screenshot("2_mid")
            mw.undo()
            QTest.qWait(500)
            u = snapshot()
            note("undo", u)
            check(u["round"] == before["round"] and u["bubble"] is None, "undo steps back")
            QTest.qWait(900)
            check(
                snapshot()["doctor"] == ward.strip._doctor_home(),
                "doctor home after undo",
            )
        if i == 14:
            ward.change(size="large", hidden=False)
            QTest.qWait(1100)
            screenshot("3_large")
            ward.change(size="small", hidden=False)
            QTest.keyClick(mw, Qt.Key.Key_W)
            QTest.qWait(300)
            check(not ward.strip.isVisible(), "W hides")
            screenshot("4_hidden")
            QTest.keyClick(mw, Qt.Key.Key_W)
            QTest.qWait(300)
            check(ward.strip.isVisible(), "W shows")

            mw.set_theme(Theme.DARK)
            QTest.qWait(800)
            mw.reviewer._redraw_current_card()
            QTest.qWait(800)
            screenshot("5_night")
            mw.set_theme(Theme.LIGHT)
            QTest.qWait(500)
            t = time.perf_counter()
            [ward.strip.render_image(2.0) for _ in range(10)]
            note("render ms @2x", (time.perf_counter() - t) * 100)
        if i == 16:
            mw.moveToState("deckBrowser")
            QTest.qWait(300)
            check(not ward.strip.isVisible(), "hidden on decks")
            mw.moveToState("overview")
            mw.moveToState("review")
            QTest.qWait(400)
            check(snapshot()["round"] == a["round"], "same place after leaving")
            note(snapshot())
    QTest.qWait(1500)
    note("end", i, snapshot())
    screenshot("6_end")
    sheet = ward.handover
    check(
        sheet and sheet.showing and not snapshot()["visible"] and snapshot()["state"] == "overview",
        "handover sheet replaces the ward",
    )
    note(sheet.board.summary)
    mw.moveToState("deckBrowser")
    QTest.qWait(300)
    check(not ward.strip.isVisible() and not sheet.showing, "gone on decks")
    check(
        not (ward.error or ward.handover.error or ward.chart.error or ward.monitor.error),
        "no fault",
    )


def stamp():
    return (sheet_on_page() or {}).get("stamp")


def confetti():
    return (sheet_on_page() or {}).get("confetti")


def scenario_mixed():
    did, ids = deck(10, 190, 0)
    mw.moveToState("review")
    QTest.qWait(800)
    check(
        snapshot()["round"].ed_beds == 0 and snapshot()["round"].beds == 42,
        "one ward: 190 due and 10 new of two steps are 42 beds",
    )
    screenshot("1_mixed")
    for _i in range(45):
        a = time.perf_counter()
        answer(3)
    note(snapshot())
    QTest.qWait(1100)
    screenshot("2_mixed")

    col = mw.col
    tt = time.perf_counter()
    [ward_round.current_round(col, (1, 1, 1), set()) for _ in range(20)]
    note("calc ms", (time.perf_counter() - tt) * 50)
    a = snapshot()
    mw.reviewer.bury_current_card()
    QTest.qWait(500)
    b = snapshot()
    note("bury", b)
    n = a["round"].total - b["round"].total
    check(n in (1, 2), "bury drops one")
    mw.reviewer.suspend_current_card()
    QTest.qWait(500)
    check(b["round"].total - snapshot()["round"].total in (1, 2), "suspend drops one")
    # filtered deck
    f = col.sched.get_or_create_filtered_deck(0)
    f.config.search_terms[0].search = "deck:Medicine is:due"
    f.config.search_terms[0].limit = 12
    f.name = "Cram"
    del f.config.search_terms[1:]
    o = col.sched.add_or_update_filtered_deck(f)
    col.decks.select(o.id)
    mw.moveToState("overview")
    mw.moveToState("review")
    QTest.qWait(500)
    note(snapshot())
    check(snapshot()["round"].total == 12 and snapshot()["round"].passed < 2, "filtered deck 12")
    for _i in range(6):
        answer(3)
    note(snapshot())
    check(
        snapshot()["round"].passed >= 6 and snapshot()["round"].total == 12,
        "filtered deck keeps count",
    )
    while mw.state == "review":
        answer(3)
    note(snapshot())
    check(snapshot()["round"].over, "filtered finished")
    QTest.qWait(1000)
    col.decks.select(col.decks.id("Empty"))
    mw.moveToState("overview")
    QTest.qWait(1000)
    check(not ward.strip.isVisible(), "empty deck")
    # fault injection
    col.decks.select(did)
    mw.moveToState("review")
    QTest.qWait(300)
    check(ward.strip.isVisible(), "visible before fault")
    check(ward.error is None, "no fault")

    old = strip_module.Layout
    strip_module.Layout = None
    note("visible region", ward.strip.visibleRegion().isEmpty(), mw.isVisible(), mw.isMinimized())
    ward.strip.repaint()
    until(lambda: ward.error)
    strip_module.Layout = old
    QTest.qWait(200)
    check(ward.error and not ward.strip.isVisible(), "paint fault hides ward")
    n = len(mw.reviewer._answeredIds)
    answer(3)
    check(len(mw.reviewer._answeredIds) == n + 1, "reviews carry on")
    ward.fill_menu()
    note([a.text() for a in ward.menu.actions()])


def scenario_newonly():
    col = mw.col
    did, ids = deck(7, 0, 0)
    note(col.db.all("select ease,type from revlog"))
    mw.moveToState("review")
    QTest.qWait(500)
    note(snapshot())
    check(snapshot()["round"][4:6] == (3, 3), "all ED")
    while mw.state == "review":
        answer(4)
    note(snapshot())
    check(snapshot()["round"].over, "done")
    # interday learning + again and learning later than learn-ahead
    did, ids = deck(1, 3, 2, "B")
    col.db.execute("update cards set queue=3,type=1,due=? where id=?", col.sched.today, ids[0])
    col.decks.select(did)
    mw.moveToState("overview")
    mw.moveToState("review")
    QTest.qWait(400)
    note(snapshot(), mw.reviewer._v3.counts())
    check(
        snapshot()["round"].total == 5,
        "interday learning counted once, with one step left, and two due",
    )
    conf = col.decks.config_dict_for_deck_id(did)
    conf["new"]["delays"] = [60]
    conf["lapse"]["delays"] = [60]
    col.decks.update_config(conf)
    mw.reset()
    answer(1)
    while mw.state == "review":
        answer(3)
    QTest.qWait(400)
    note(snapshot())
    check(
        not snapshot()["round"].over and snapshot()["visible"], "cards still to come: not finished"
    )
    screenshot("1_wait")
    check(ward.error is None, "no fault")


def scenario_admit():
    col = mw.col
    did, ids = deck(12, 20, 2)
    ward.chart.record.moves = [(ward.chart.record.start, 4, ward.chart.record.start)]
    begin(did)
    # answer new cards, then move the log and the cards on by a day
    n = 0
    while mw.state == "review" and n < 60:
        answer(3)
        n += 1
    QTest.qWait(300)
    mw.moveToState("deckBrowser")
    col.db.execute("update revlog set id=id-86400000")
    seen = ids[20:]
    col.sched.set_due_date(seen, "0")
    col.db.execute("delete from revlog where type=4")
    deck(6, 8, 2)
    begin(did)
    r = ward.strip.round
    note(r)
    check(
        r.admitted == 3 and r.ed_beds == 2, "12 cards from ED yesterday are 3 patients on the ward"
    )

    faces = [strip_module.patient(r.yesterday, i, True)[0] for i in range(3)]
    now = [strip_module.who(r, r.ed_beds + i)[0] for i in range(3)]
    note(faces, now)
    check(now == [strip_module.RECOVERED.get(f, f) for f in faces], "same faces, sitting up")
    a = r.admitted
    k = 0
    while ward.strip.round and ward.strip.round.bed < r.ed_beds + 1 and k < 30:
        answer(3)
        k += 1
    QTest.qWait(1200)
    screenshot("1_from_ed")
    check(ward.strip.round.admitted == a, "count holds through the round")
    ward.change(size="large", hidden=False)
    QTest.qWait(900)
    screenshot("2_large")
    ward.change(size="small", hidden=False)
    check(not faults(), "no fault")


def scenario_people():
    """the doctor you choose, everyone else half and half, and confetti for a cleared ward"""

    def conf():
        return mw.addonManager.getConfig("ward_round")

    beds = [strip_module.patient(f"day{d}", i, i < 3)[0] for d in range(100) for i in range(10)]
    n = sum(b.endswith("F") for b in beds)
    note(n)
    check(440 < n < 560, "patients half and half")
    n = sum(strip_module.woman(f"day{d}-nurse-0") == "F" for d in range(400))
    note(n)
    check(160 < n < 240, "nurses too")
    check(
        all(
            (strip_module.ART / f"{b}.png").exists()
            for b in set(beds)
            | {
                f"{a}{i}{x}"
                for a in ("doc", "card", "p_sit", "p_sleep")
                for i in range(5)
                for x in ("", "F")
            }
            | {"nurse", "nurseF", "exit"}
        ),
        "every picture is there",
    )
    did, ids = deck(4, 14, 2)
    check(conf()["doctor"] == "male", "male to begin with")
    begin(did)
    screenshot("1_male")
    ward.change(doctor="female")
    QTest.qWait(300)
    check(ward.strip.sex == "F" and conf()["doctor"] == "female", "changed and saved")
    screenshot("2_female")
    mw.moveToState("deckBrowser")
    QTest.qWait(900)
    o = []
    mw.web.evalWithCallback(
        "document.querySelector('#ward-round image').getAttribute('href')", o.append
    )
    until(lambda: o)
    check(o[0].endswith("card0F.png"), "ID card too")
    screenshot("3_card")
    begin(did)
    flying = []
    while mw.state == "review":
        answer(4)
        flying.append(ward.strip.confetti.flying)
    check(not any(flying), "no confetti before the end")
    sheet = ward.handover
    until(lambda: confetti() == "flying")
    check(confetti() == "flying" and sheet.showing, "confetti on the sheet")
    QTest.qWait(700)
    screenshot("4_confetti")
    until(lambda: confetti() == "done")
    check(confetti() == "done", "and it ends")
    QTest.qWait(100)
    screenshot("5_after")
    ward.change(ward_clear="off", day_clear="off")
    did, ids = deck(0, 3, 2, "More")
    begin(did)
    while mw.state == "review":
        answer(4)
    check(
        ward.strip.confetti.flying and ward.strip.isVisible(),
        "confetti on the ward with Anki's own page",
    )
    QTest.qWait(1100)
    screenshot("6_ward_confetti")
    until(lambda: not ward.strip.confetti.flying)
    QTest.qWait(100)
    screenshot("7_after")
    mw.pm.set_reduce_motion(False)
    ward.change(ward_clear="exit", day_clear="exit")
    did, ids = deck(0, 2, 2, "Moving")
    begin(did)
    while mw.state == "review":
        answer(4)
    until(lambda: stamp())
    check(stamp() == "waiting" and not confetti(), "waits for the stamp")
    until(confetti, 3)
    check(confetti() == "flying" and stamp() == "landed", "then flies")
    mw.moveToState("deckBrowser")
    ward.change(confetti=not chosen.confetti)
    check(conf()["confetti"] is False, "confetti off, saved")
    did, ids = deck(0, 2, 2, "Off")
    begin(did)
    while mw.state == "review":
        answer(4)
    until(lambda: stamp() == "landed", 3)
    QTest.qWait(100)
    check(stamp() == "landed" and not confetti(), "none when off")
    ward.change(confetti=not chosen.confetti)
    mw.pm.set_reduce_motion(True)
    did, ids = deck(0, 2, 2, "Still")
    begin(did)
    while mw.state == "review":
        answer(4)
    until(stamp)
    check(
        stamp() == "landed" and not confetti() and not ward.strip.confetti.flying,
        "none with less motion",
    )
    check(not faults(), "no fault")


def scenario_motion():
    """the walk and the stamp play unless motion was turned off by hand"""
    check(
        "reduce_motion" not in mw.pm.meta and mw.pm.reduce_motion(),
        "Anki's own default is less motion",
    )

    def go(name):
        did, ids = deck(0, 10, 2, name)
        begin(did)
        walked = stamped = False
        at = ward.strip._doctor
        for k in range(10):
            answer(3)
            if k == 4:
                a = ward.strip._doctor
                home = ward.strip._doctor_home()
                walked = a != home
                QTest.qWait(400)
                half = ward.strip._doctor
                QTest.qWait(900)
                check(
                    ward.strip._doctor == home and not ward.strip._timer.isActive(),
                    "gets to the next bed",
                )
        sheet = ward.handover
        until(stamp)
        stamped = stamp() == "waiting"
        until(lambda: stamp() == "landed", 3)
        check(stamp() == "landed" and sheet.showing, "stamp lands")
        return walked and at < half < home, stamped

    r = go("Untouched")
    note(r)
    check(r == (True, True), "untouched setting: walks, stamps")
    mw.pm.set_reduce_motion(True)
    r = go("Less")
    note(r)
    check(r == (False, False), "turned on by hand: neither moves")
    mw.pm.set_reduce_motion(False)
    r = go("More")
    note(r)
    check(r == (True, True), "turned off: both")
    check(not faults(), "no fault")


def scenario_places():
    """an ambulance only before ED and a desk only before the ward, whatever the round holds"""
    for beds in ("E", "w", "Ew", "wE", "EEwwEw", "wwEEww"):
        ed = tuple(b == "E" for b in beds)
        for coffee in (0, 1, 2):
            layout = strip_module.Layout(ed, coffee)
            starts = [i for i in range(len(ed)) if not i or ed[i] != ed[i - 1]]
            vans = [layout.beds[i] - 176 for i in starts if ed[i]]
            desks = [layout.beds[i] - 64 for i in starts if not ed[i]]
            check(
                (layout.vans, layout.desks) == (vans, desks)
                and min(vans + desks) >= 0
                and layout.beds[-1] + 80 < layout.exit < layout.width
                and layout.beds == sorted(layout.beds),
                f"{beds}, coffee after {coffee}: {vans} {desks}",
            )

    # only new cards: a break still works with no nurses' station
    did, ids = deck(28, 0, 2)
    begin(did)
    layout = ward.strip._layout()
    check(set(kinds()) == {"E"} and layout.vans == [0] and not layout.desks, "ED only")
    check(len(layout.machines) == 1, "one coffee machine")
    screenshot("1_ed_only")
    stops = []
    k = 0
    while mw.state == "review" and k < 70:
        answer(3)
        k += 1
        if snapshot()["bubble"] == "b_break":
            stops.append(ward.strip.round.bed)
            until(lambda: pose() == ("rest0", True))
            check(
                pose() == ("rest0", True)
                and ward.strip._doctor == ward.strip._layout().machines[0] - 24,
                "sits down at the machine",
            )
            screenshot("2_ed_break")
    note(k, mw.state, snapshot())
    check(stops == [10], "one break, after ten patients")
    check(mw.state != "review", "the round finishes")

    did, ids = deck(0, 12, 2, "Surgery")
    begin(did)
    layout = ward.strip._layout()
    check(set(kinds()) == {"w"} and not layout.vans and len(layout.desks) == 1, "ward only")
    screenshot("3_ward_only")
    check(not faults(), "no fault")


def scenario_coffee():
    """a machine after every ten patients, where the doctor waves, then sits down until the next card"""
    did, ids = deck(0, 55, 2)
    begin(did)
    r = ward.strip.round
    layout = ward.strip._layout()
    note(r.beds, layout.machines)
    check(
        r.beds == 11
        and len(layout.machines) == 1
        and layout.beds[9] + 80 <= layout.machines[0] - 24 - 19 + 18
        and layout.machines[0] + 28 <= layout.beds[10],
        "one machine, between beds 10 and 11",
    )
    stops = []
    ward.strip.set_size("small")
    check(
        all(
            (strip_module.ART / f"{a}{i}{x}.png").exists()
            for a in ("wave0_", "wave1_", "rest")
            for i in range(5)
            for x in ("", "F")
        ),
        "every pose is there",
    )
    for k in range(52):
        answer(3)
        a = snapshot()
        if a["bubble"] == "b_break":
            stops.append(k)
            check(pose() == ("doc0", False), "walks there first")
            until(lambda: ward.strip._doctor == layout.machines[0] - 24)
            QTest.qWait(60)
            w = []
            t = time.time()
            while pose()[0] != "rest0" and time.time() - t < 4:
                if not w or w[-1] != pose()[0]:
                    w.append(pose()[0])
                if len(w) == 2 and w[-1][:4] == "wave":
                    screenshot("1_wave")
                QTest.qWait(40)
            note(w, time.time() - t)
            check(
                len(w) >= 6 and set(w) == {"wave0_0", "wave1_0"} and pose() == ("rest0", True),
                "waves, then sits down with the bubble",
            )
            check(
                ward.strip._doctor == layout.machines[0] - 24
                and not ward.strip._wave_timer.isActive()
                and not ward.strip._timer.isActive()
                and mw.state == "review",
                "and rests, with the card still up",
            )
            QTest.qWait(100)
            screenshot("2_rest")
            ward.change(size="large", hidden=False)
            QTest.qWait(300)
            screenshot("2_large")
            ward.change(size="small", hidden=False)
            dark(True)
            screenshot("3_dark")
            dark(False)
        if k == 50:
            QTest.qWait(1000)
            check(
                a["bubble"] != "b_break"
                and pose() == ("doc0", False)
                and ward.strip._doctor == layout.beds[10] + 5,
                "on to the next patient",
            )
    note(stops)
    check(stops == [49], "only after the tenth patient")
    mw.undo()
    QTest.qWait(400)
    mw.undo()
    QTest.qWait(400)
    check(ward.strip.bubble is None and not faults(), "undo is fine")
    ward.change(coffee=0)
    QTest.qWait(200)
    check(
        ward.strip._layout().machines == []
        and mw.addonManager.getConfig("ward_round")["coffee"] == 0,
        "off, saved",
    )
    screenshot("4_off")
    ward.change(coffee=10)
    check(len(ward.strip._layout().machines) == 1, "back on")
    while mw.state == "review":
        answer(4)
    QTest.qWait(500)
    check(ward.strip.round.over and not faults(), "finishes with no fault")
    # answering while the doctor is still waving, and with less motion
    chosen.coffee = 1
    did, ids = deck(0, 20, 2, "Quick")
    begin(did)
    play(5)
    until(lambda: pose()[0].startswith("wave"), 3)
    check(pose()[1], "waving")
    answer(3)
    check(
        pose()[0] == "doc0" and not ward.strip._wave_timer.isActive(),
        "answering ends the break at once",
    )
    mw.pm.set_reduce_motion(True)
    play(4)
    check(
        pose() == ("rest0", True) and not ward.strip._wave_timer.isActive(),
        "with less motion, straight to the chair",
    )
    ward.change(doctor="female")
    check(pose()[0] == "rest0F", "the doctor you chose")
    ward.change(coffee=0)
    check(pose() == ("doc0F", False), "gone if the machine is")
    check(not faults(), "still no fault")


def scenario_break_sync():
    """a break lasts until a card is answered, whatever else redraws the card"""

    def sync():
        gui_hooks.sync_will_start()
        gui_hooks.sync_did_finish()
        mw.reset()  # as Anki does after a sync, which shows the card again
        QTest.qWait(300)

    def resting():
        machine = ward.strip._layout().machines[0] - 24
        return pose() == ("rest0", True) and ward.strip._doctor == machine

    did, ids = deck(0, 40, 2)
    begin(did)
    ward.change(coffee=2)
    play(10)
    check(snapshot()["bubble"] == "b_break", "a break after two patients")
    sync()
    check(pose()[0] != "rest0", "a sync doesn't cut the walk or the wave short")
    until(resting)
    check(resting(), "and then the doctor sits down")
    tip = ward.strip.toolTip()
    sync()
    sync()
    check(resting() and ward.strip.toolTip() == tip, "still sitting after a sync")
    screenshot("1_after_sync")
    mw.reviewer._showAnswer()
    QTest.qWait(200)
    check(resting(), "still sitting with the answer showing")
    sync()
    check(resting(), "and after a sync from there")

    # reviews done on a phone, brought in by the sync
    now = int(time.time() * 1000)
    shown = mw.reviewer.card.id
    others = mw.col.db.list("select id from cards where queue = 2 and due <= ?", mw.col.sched.today)
    others.remove(shown)
    for i, cid in enumerate(others[:7]):
        mw.col.db.execute("insert into revlog values (?,?,-1,3,5,1,2500,4000,1)", now + i, cid)
        mw.col.db.execute("update cards set due = due + 5 where id = ?", cid)
    sync()
    r = ward.strip.round
    check(r.passed == 17 and resting(), "phone reviews count, and the break goes on")
    check("17 of 40" in ward.strip.toolTip(), "with the new count")

    mw.moveToState("deckBrowser")
    QTest.qWait(300)
    check(not ward.strip.isVisible(), "away from the cards")
    begin(did)
    check(resting() and ward.strip.isVisible(), "still on the break after coming back")

    answer(3)
    layout = ward.strip._layout()
    until(lambda: ward.strip._doctor == layout.beds[3] + 5)
    check(
        pose() == ("doc0", False) and ward.strip._doctor == layout.beds[3] + 5,
        "an answer ends it",
    )
    sync()
    check(ward.strip.bubble is None, "and a sync doesn't bring it back")

    play(2)
    check(snapshot()["bubble"] == "b_break", "the next break")
    mw.undo()
    QTest.qWait(500)
    check(ward.strip.bubble is None, "undoing the answer before a break ends it")
    check(not faults(), "no fault")


def scenario_shared():
    """all decks on one ward: switching decks carries on along it"""
    col = mw.col
    a, _ = deck(0, 10, 2, "A")
    b, _ = deck(10, 10, 2, "B")
    options(b, "b", steps=[1, 10])
    d, _ = deck(0, 5, 2, "C::Sub")
    options(d, "c", steps=[10])
    out, _ = deck(3, 5, 2, "Out")
    options(out, "o", steps=[10])
    ward.chart.record.left_out = [out]
    check(not chosen.one_ward, "one ward per deck by default")
    begin(a)
    r = ward.strip.round
    check(r.total == 10, "its own ward")
    play(3)
    ward.change(one_ward=True)
    QTest.qWait(300)
    r = ward.strip.round
    note(kinds(), r)
    check(
        r.total == 25 and r.done == 3 and kinds() == "wwwww",
        "switching mid-round: 25 due in three decks, 3 done",
    )
    check(mw.addonManager.getConfig("ward_round")["one_ward"] is True, "saved")
    screenshot("1_shared")
    k, s, bad = play()
    check(not bad and s == 0, "steady")
    QTest.qWait(1200)
    r = ward.strip.round
    note(r)
    check(
        not r.over and r.done == 10 and ward.strip.isVisible() and not ward.handover.showing,
        "first deck done: the round goes on, no sheet yet",
    )
    screenshot("2_deck_done")
    begin(b)
    r = ward.strip.round
    note(kinds(), r)
    check(
        r.done == 10 and r.total == 45 and kinds() == "wwEEEEwww",
        "second deck: carries on, its new cards come in through ED",
    )
    k, s, bad = play(13, again=(4,))
    check(not bad, "steady")
    screenshot("3_second_deck")
    done = ward.strip.round.done
    begin(d)
    r = ward.strip.round
    note(kinds(), r)
    check(
        r.done == done and kinds()[: done // 5] == "wwEEEEwww"[: done // 5],
        "a subdeck in the middle of it carries on too",
    )
    play(2)
    check(ward.strip.round.done == done + 2, "and counts")
    begin(out)
    r = ward.strip.round
    note(kinds(), r)
    check(r.total == 8 and r.done == 0, "a deck left out has its own ward")
    play()
    QTest.qWait(1200)
    check(
        ward.handover.showing
        and any("elsewhere" in n for n, _ in ward.handover.board.summary.rows),
        "and its own sheet",
    )
    begin(b)
    check(ward.strip.round.done == done + 2, "back to the shared ward")
    ward.begun.clear()
    k, s, bad = play()
    note(bad)
    check(not bad, "steady")
    QTest.qWait(300)
    check(not ward.strip.round.over, "still five less two due")
    begin(d)
    k, s, bad = play()
    check(not bad, "steady")
    QTest.qWait(1300)
    r = ward.strip.round
    note(kinds(), r)
    check(
        r.over
        and ward.handover.showing
        and ("Today", "Day cleared") in ward.handover.board.summary.rows,
        "all clear: sheet, and the day",
    )
    screenshot("4_all_done")
    # new cards in another deck aren't owed
    e, _ = deck(6, 0, 2, "E")
    f, _ = deck(0, 5, 2, "F")
    begin(f)
    r = ward.strip.round
    check(r.total == 50, "another deck's new cards wait until it's opened")
    play()
    QTest.qWait(300)
    check(ward.strip.round.over, "and hold nothing up")
    begin(e)
    note(kinds())
    check(kinds()[-1] == "E", "then they join")
    # a filtered deck borrows cards from the shared decks
    play()
    g, _ = deck(0, 6, 2, "G")
    q = col.sched.get_or_create_filtered_deck(0)
    q.name = "Cram"
    q.config.search_terms[0].search = "deck:G"
    del q.config.search_terms[1:]
    o = col.sched.add_or_update_filtered_deck(q)
    begin(o.id)
    n = ward.strip.round.done
    k, s, bad = play()
    note(k, s, bad, ward.strip.round)
    check(not bad and ward.strip.round.done == n + 6, "filtered deck steady")
    ward.change(one_ward=False)
    check(mw.addonManager.getConfig("ward_round")["one_ward"] is False, "and back")
    begin(deck(0, 4, 2, "H")[0])
    check(ward.strip.round.total == 4, "own ward again")
    check(not faults(), "no fault")
