"""The handover sheet when a round is finished."""

from aqt import gui_hooks, mw
from aqt.qt import QSplitter, Qt
from PyQt6.QtTest import QTest

import ward_round
import ward_round.handover as handover_module
from ward_round import chosen, ward

from .helpers import (
    answer,
    begin,
    check,
    dark,
    deck,
    faults,
    note,
    on_page,
    screenshot,
    sheet_on_page,
    until,
)


def drawn():
    """the background the sheet really draws"""
    real = handover_module.sprite
    seen = []
    handover_module.sprite = lambda n: (seen.append(n), real(n))[1]
    try:
        handover_module.picture(ward.handover.board.draw, 1)
    finally:
        handover_module.sprite = real
    return next(n for n in seen if n.startswith("end_")).removesuffix("N")


def clear(did):
    """finish a deck, and wait for the stamp"""
    begin(did)
    while mw.state == "review":
        answer(4)
    until(lambda: (sheet_on_page() or {}).get("stamp") == "landed")


def scenario_finish():
    other, _ = deck(0, 2, 2, "Other")
    did, ids = deck(7, 11, 2)
    begin(did)
    k = 0
    while mw.state == "review" and k < 60:
        answer(1 if k == 2 else 4)
        k += 1
    QTest.qWait(1300)
    sheet = ward.handover
    check(sheet.showing and not ward.strip.isVisible(), "sheet up, ward away")
    note(sheet.board.summary)
    rows = dict(sheet.board.summary.rows)
    check(
        rows.get("Patients in ED") == "2"
        and rows.get("Patients on the ward") == "3"
        and rows.get("Right first time") == "17 of 18"
        and rows.get("Still due elsewhere") == "2 cards"
        and "Today" not in rows,
        "numbers match, not a full clear",
    )
    screenshot("1_ward_clear")
    check(chosen.ward_clear == "exit" and drawn() == "end_exit", "the way out after one deck")
    at = sheet_on_page()
    note(at)
    check("Congratulations" in at["says"] and at["top"] >= at["message"], "under Anki's message")
    check(at["bottom"] <= mw.web.height() and not at["wide"], "all of it in view")
    check(at["loaded"] and at["sheets"] == 1 and at["stamp"] == "landed", "drawn once")
    check("Still due elsewhere: 2 cards" in at["words"], "read out by a screen reader")
    mw.moveToState("deckBrowser")
    QTest.qWait(300)
    check(not sheet.showing and not sheet_on_page(), "gone on decks")
    begin(other)
    while mw.state == "review":
        answer(4)
    QTest.qWait(250)
    screenshot("2_stamping")
    QTest.qWait(1100)
    note(sheet.board.summary)
    check(
        "Today" in dict(sheet.board.summary.rows) and "Next rank" in dict(sheet.board.summary.rows),
        "whole day cleared",
    )
    screenshot("3_done")
    check(chosen.day_clear == "outside" and drawn() == "end_hosp", "then outside the hospital")
    ward.fill_menu()
    for place, art in (("ward", "end_ward"), ("exit", "end_exit"), ("outside", "end_hosp")):
        ward.change(day_clear=place)
        QTest.qWait(300)
        screenshot("light_" + place)
        check(mw.addonManager.getConfig("ward_round")["day_clear"] == place, "saved")
        at = sheet_on_page()
        check(drawn() == art and at["sheets"] == 1 and at["loaded"], f"{place}: changed at once")
    ward.change(ward_clear="off")
    check(sheet.showing and sheet_on_page(), "the other setting doesn't matter here")
    ward.change(ward_clear="exit")
    dark(True)
    QTest.qWait(300)
    screenshot("dark")
    check(sheet_on_page()["sheets"] == 1, "dark")
    dark(False)
    mw.setGeometry(0, 0, 700, 560)
    QTest.qWait(500)
    screenshot("small")
    at = sheet_on_page()
    check(at["bottom"] <= mw.web.height() and not at["wide"], "fits a small window")
    mw.setGeometry(0, 0, 1600, 1100)
    QTest.qWait(600)
    screenshot("tall")
    mw.setGeometry(0, 0, 1280, 800)
    QTest.qWait(300)
    ward.change(day_clear="off")
    check(not sheet.showing and not sheet_on_page(), "off")
    ward.change(day_clear="outside")
    did, ids = deck(0, 2, 2, "More")
    begin(did)
    check(ward.strip.isVisible() and not sheet.showing, "ward back in the next round")

    old = handover_module.summarise
    handover_module.summarise = None
    while mw.state == "review":
        answer(4)
    QTest.qWait(500)
    check(
        ward.handover.error and ward.strip.isVisible() and not ward.error,
        "sheet fault leaves the ward up",
    )
    handover_module.summarise = old
    ward.fill_menu()
    note([a.text() for a in ward.menu.actions()])


def scenario_oldfinish():
    """what earlier versions saved for the finish screen still means the same"""
    addons = mw.addonManager
    before = addons.getConfig("ward_round")
    usual = ("exit", "outside")
    check("finish" not in before, "one setting became two")
    check((chosen.ward_clear, chosen.day_clear) == usual, "new default")

    def start(**saved):
        addons.writeConfig("ward_round", {**before, **saved})
        w = ward_round.Ward()
        w.menu.menuAction().setVisible(False)
        return chosen.ward_clear, chosen.day_clear

    for old, new in (
        ("hospital", usual),
        ("both", usual),
        ("nonsense", usual),
        ("ward", ("ward", "ward")),
        ("exit", ("exit", "exit")),
        ("off", ("off", "off")),
        ("outside", ("outside", "outside")),
    ):
        got = start(finish=old)
        check(got == new, f"{old} is read as {got}")
    start(finish="ward")
    ward.change(day_clear="turns")
    saved = addons.getConfig("ward_round")
    check(
        "finish" not in saved and (saved["ward_clear"], saved["day_clear"]) == ("ward", "turns"),
        "saving leaves the old one behind",
    )
    chosen.read(saved)
    check((chosen.ward_clear, chosen.day_clear) == ("ward", "turns"), "and the new ones are read")
    check(not faults(), "no fault")


def scenario_turns():
    """all three screens in turn, over clear wards and clear days alike"""
    deck(0, 2, 2, "Waiting")
    ward.change(ward_clear="turns", day_clear="turns")
    seen = []
    for i in range(5):
        did, _ = deck(0, 1, 2, f"Deck {i}")
        if i == 3:
            clear(mw.col.decks.id("Waiting"))  # so the last two are clear days
            seen.append(drawn())
        clear(did)
        seen.append(drawn())
        if i == 1:
            ward.change(doctor="female")
            dark(True)
            dark(False)
            check(drawn() == seen[-1], "the same one while it's up")
    note(seen)
    check(seen == ["end_exit", "end_hosp", "end_ward"] * 2, "each in turn")
    ward.change(day_clear="ward")
    did, _ = deck(0, 1, 2, "Last")
    clear(did)
    check(drawn() == "end_ward", "the same every time if that's picked")
    check(not faults(), "no fault")


def scenario_neighbour():
    """another add-on puts something in Anki's finished page too"""
    add = """(()=>{if([...document.querySelectorAll('.neighbour')].some(e=>e.textContent=='%s'))return;
    const n=document.createElement('div');n.className='neighbour';n.textContent='%s';
    n.style='height:%dpx;background:#9c6;max-width:30em;margin:1em auto';%s})()"""
    at_end = "document.body.append(n)"
    in_message = """const go=()=>{const m=document.querySelector('.congrats');
    if(document.querySelector('.neighbour'))return;m?m.append(n):setTimeout(go,20)};go()"""
    where = """[...document.querySelectorAll('.neighbour,#ward-round-sheet')].map(e=>{
    const b=e.getBoundingClientRect();return [e.id||e.textContent,b.top+scrollY,b.bottom+scrollY]})"""
    last = "document.documentElement.scrollHeight"
    todo = []
    gui_hooks.overview_did_refresh.append(lambda _: [mw.web.eval(js) for js in todo])
    gui_hooks.overview_did_refresh._hooks.insert(0, lambda _: [mw.web.eval(js) for js in before])
    before = []
    for name, first, then in (
        ("after", [], [add % ("forest", "forest", 300, at_end)]),
        ("before", [add % ("forest", "forest", 300, at_end)], []),
        ("inside", [], [add % ("forest", "forest", 300, in_message)]),
        ("tall", [add % ("one", "one", 500, at_end)], [add % ("two", "two", 700, at_end)]),
    ):
        before[:], todo[:] = first, then
        did, _ = deck(0, 2, 2, name)
        clear(did)
        QTest.qWait(200)
        boxes = sorted(on_page(where), key=lambda box: box[1])
        note(name, boxes, on_page(last), mw.web.height())
        check(len(boxes) == 1 + len(first) + len(then), f"{name}: all there")
        check(
            all(a[2] <= b[1] + 1 for a, b in zip(boxes, boxes[1:])), f"{name}: nothing is covered"
        )
        check(boxes[-1][2] <= on_page(last) + 1, f"{name}: the page scrolls to all of it")
        check(mw.web.height() > 600, f"{name}: the page has the whole window")
        screenshot(name)
        mw.web.eval("scrollTo(0, 99999)")
        QTest.qWait(200)
        screenshot(name + "_foot")
        # Anki draws its page again after changes elsewhere
        mw.overview.refresh()
        QTest.qWait(900)
        at = sheet_on_page()
        check(at and at["sheets"] == 1 and at["stamp"] == "landed", f"{name}: still there after")
    check(not faults(), "no fault")


def scenario_under():
    """the sheet is under Anki's message however a round ends"""
    col = mw.col
    deck(3, 4, 2, "Kush")
    deck(0, 3, 2, "Kush::Cardio")
    deck(4, 0, 2, "Kush::Resp")
    deck(0, 3, 2, "Other")
    d = col.decks.get(col.decks.id("Other"))
    d["desc"] = "A description. " * 60
    col.decks.save(d)
    for name in ("Kush::Cardio", "Kush", "Other"):
        clear(col.decks.id(name))
        at = sheet_on_page()
        note(name, at)
        check(
            at["top"] >= at["message"] and "Congratulations" in at["says"],
            f"{name}: under the message",
        )
        screenshot(name.replace(":", "_"))
    check(not faults(), "no fault")


def leaving(place):
    """leave Anki's finished page while it is still loading, over and over"""
    chosen.ward_clear = chosen.day_clear = place
    chosen.hidden = place == "off"
    _, ids = deck(0, 1, 2)
    for i in range(25):
        mw.col.sched.set_due_date(ids, "0")
        mw.moveToState("overview")
        mw.moveToState("review")
        QTest.qWait(150)
        while mw.state == "review":
            answer(4)
        QTest.qWait(i * 15)
        mw.moveToState("deckBrowser")
        QTest.qWait(150)
        if sheet_on_page():
            check(False, f"{i}: the sheet isn't left on the deck screen")
    check(not faults(), "no fault")


def scenario_leaving_sheet():
    leaving("exit")


def scenario_leaving_anki_page():
    leaving("off")


def scenario_sidebar():
    """another add-on has put Anki's page inside a box of its own, as side panels do"""
    layout = mw.mainLayout

    def top_of(w):
        return w.mapTo(mw, w.rect().topLeft()).y()

    def round_in(name, *below):
        did, _ = deck(0, 3, 2, name)
        begin(did)
        check(
            top_of(mw.web) < top_of(ward.strip) and ward.strip.isVisible(),
            f"{name}: ward under the card",
        )
        while mw.state == "review":
            answer(3)
        QTest.qWait(1300)
        until(sheet_on_page)  # the page can be slow to load
        tops = [top_of(w) for w in (mw.toolbarWeb, mw.web, *below)]
        at = sheet_on_page()
        note(name, tops, at)
        check(at and at["top"] >= at["message"], f"{name}: sheet under the message")
        check(mw.web.height() > 250, f"{name}: Anki's page keeps its room")
        screenshot(name)

    boxes = []

    def wrap(at, *widgets):
        box = QSplitter(Qt.Orientation.Vertical)
        layout.insertWidget(at, box, 1)
        boxes.append(box)
        for w in widgets:
            box.addWidget(w)
            w.show()
        for old in boxes[:-1]:
            old.hide()  # empty now

    wrap(1, mw.web)
    check(layout.indexOf(mw.web) < 0, "the page is out of Anki's own layout")
    round_in("page", mw.bottomWeb)
    # and it can happen again once the sheet has been up
    wrap(layout.count(), mw.web)
    layout.addWidget(mw.bottomWeb)
    round_in("moved", mw.bottomWeb)
    wrap(1, mw.web, mw.bottomWeb)
    round_in("both")
    check(not faults(), "no fault")
