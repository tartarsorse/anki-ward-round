"""The handover sheet when a round is finished."""

from aqt import mw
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
    screenshot,
    until,
)


def drawn(sheet):
    """the background the sheet really draws"""
    real = handover_module.sprite
    seen = []
    handover_module.sprite = lambda n: (seen.append(n), real(n))[1]
    try:
        sheet.grab()
    finally:
        handover_module.sprite = real
    return next(n for n in seen if n.startswith("end_"))


def scenario_finish():
    other, _ = deck(0, 2, 2, "Other")
    did, ids = deck(7, 11, 2)
    begin(did)
    k = 0
    while mw.state == "review" and k < 60:
        answer(1 if k == 2 else 4)
        k += 1
    QTest.qWait(1300)
    sheet = ward.handover.sheet
    check(sheet and sheet.isVisible() and not ward.strip.isVisible(), "sheet up, ward away")
    note(sheet.summary)
    rows = dict(sheet.summary.rows)
    check(
        rows.get("Patients in ED") == "2"
        and rows.get("Patients on the ward") == "3"
        and rows.get("Right first time") == "17 of 18"
        and rows.get("Still due elsewhere") == "2 cards"
        and "Today" not in rows,
        "numbers match, not a full clear",
    )
    screenshot("1_ward_clear")
    check(chosen.finish == "both" and drawn(sheet) == "end_exit", "the way out after one deck")
    check(mw.web.isVisible() and mw.web.height() > 250, "Anki's page keeps its room")

    def top_of(w):
        return w.mapTo(mw, w.rect().topLeft()).y()

    check(
        top_of(mw.toolbarWeb) < top_of(mw.web) < top_of(sheet) < top_of(mw.bottomWeb),
        "under Anki's message, above the buttons",
    )
    check(mw.app.focusWidget() is not sheet, "takes no focus")
    mw.moveToState("deckBrowser")
    QTest.qWait(300)
    check(not sheet.isVisible(), "gone on decks")
    begin(other)
    while mw.state == "review":
        answer(4)
    QTest.qWait(250)
    screenshot("2_stamping")
    QTest.qWait(1100)
    note(sheet.summary)
    check(
        "Today" in dict(sheet.summary.rows) and "Next grade" in dict(sheet.summary.rows),
        "whole day cleared",
    )
    screenshot("3_done")
    check(sheet.place == "both" and drawn(sheet) == "end_hosp", "then outside the hospital")
    ward.fill_menu()
    for place in ("ward", "exit", "outside", "both"):
        ward.change(finish=place)
        QTest.qWait(200)
        screenshot("light_" + place)
        check(mw.addonManager.getConfig("ward_round")["finish"] == place, "saved")
    dark(True)
    for lvl, place in ((0, "outside"), (1, "ward"), (2, "exit"), (4, "both")):
        sheet.level = lvl
        ward.change(finish=place)
        QTest.qWait(200)
        screenshot(f"dark_{place}{lvl}")
    dark(False)
    mw.setGeometry(0, 0, 700, 560)
    QTest.qWait(500)
    screenshot("small")
    mw.setGeometry(0, 0, 1600, 1100)
    QTest.qWait(600)
    screenshot("tall")
    mw.setGeometry(0, 0, 1280, 800)
    QTest.qWait(300)
    ward.change(finish="off")
    check(not sheet.isVisible(), "off")
    ward.change(finish="both")
    did, ids = deck(0, 2, 2, "More")
    begin(did)
    check(ward.strip.isVisible() and not sheet.isVisible(), "ward back in the next round")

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
    """what 1.4.2 saved for the finish screen still means the right thing"""
    addons = mw.addonManager
    before = addons.getConfig("ward_round")
    check(before["finish"] == "both" and chosen.finish == "both", "new default")

    def start(**saved):
        addons.writeConfig("ward_round", {**before, **saved})
        w = ward_round.Ward()
        w.menu.menuAction().setVisible(False)
        return chosen.finish

    for old, new in (
        ("hospital", "both"),
        ("ward", "ward"),
        ("exit", "exit"),
        ("off", "off"),
        ("outside", "outside"),
        ("both", "both"),
    ):
        got = start(finish=old)
        check(got == new, f"{old} is read as {got}")
    addons.writeConfig("ward_round", before)
    ward.change(finish="outside")
    check(
        addons.getConfig("ward_round")["finish"] == "outside",
        "the hospital every time can still be picked",
    )
    check(not faults(), "no fault")


def scenario_under():
    """the sheet is under Anki's message however a round ends"""
    col = mw.col

    def top_of(w):
        return w.mapTo(mw, w.rect().topLeft()).y()

    deck(3, 4, 2, "Kush")
    deck(0, 3, 2, "Kush::Cardio")
    deck(4, 0, 2, "Kush::Resp")
    deck(0, 3, 2, "Other")
    col.decks.id("Empty")
    d = col.decks.get(col.decks.id("Other"))
    d["desc"] = "A description. " * 60
    col.decks.save(d)
    for name in ("Kush::Cardio", "Kush", "Other"):
        begin(col.decks.id(name))
        while mw.state == "review":
            answer(4)
        QTest.qWait(1300)
        sheet = ward.handover.sheet
        o = []
        mw.web.evalWithCallback(
            "(()=>{const r=document.createRange();r.selectNodeContents(document.body);return [document.body.innerText.slice(0,40),r.getBoundingClientRect().bottom,innerHeight]})()",
            o.append,
        )
        until(lambda: o)
        note(name, o[0], top_of(mw.web), mw.web.height(), top_of(sheet), sheet.height())
        check(
            sheet.isVisible()
            and top_of(mw.web) < top_of(sheet) < top_of(mw.bottomWeb)
            and top_of(mw.web) + mw.web.height() <= top_of(sheet)
            and "Congratulations" in o[0][0],
            f"{name}: under the message",
        )
        screenshot(name.replace(":", "_"))
    check(not faults(), "no fault")


def leaving(place):
    """leave Anki's finished page while it is still loading, over and over"""
    chosen.finish = place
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
    check(not faults(), "no fault")


def scenario_leaving_sheet():
    leaving("both")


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
        sheet = ward.handover.sheet
        tops = [top_of(w) for w in (mw.toolbarWeb, mw.web, sheet, *below)]
        note(name, tops)
        check(sheet.isVisible() and tops == sorted(set(tops)), f"{name}: sheet at the bottom")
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
