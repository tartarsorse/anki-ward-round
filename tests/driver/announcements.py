"""Changes of rank behind a question mark, and pictures to share."""

from datetime import timedelta

from aqt import mw
from aqt.qt import QImage, QPointF, Qt, QTimer
from PyQt6.QtTest import QTest

import ward_round.career as career
import ward_round.days as day_records
import ward_round.share as share
import ward_round.whats_new as whats_new
from ward_round import ward
from ward_round.career_window import career_so_far
from ward_round.handover import BADGE_MESSAGE, SHARE_MESSAGE

from .helpers import (
    OUTPUT,
    answer,
    begin,
    check,
    dark,
    deck,
    faults,
    note,
    page,
    past,
    screenshot,
    until,
)


def history(level, before=None, cleared=14):
    """Someone who was at one rank and, if before is given, has news since."""
    chart = ward.chart
    record = chart.record
    now = day_records.today(mw.col)
    monday = career.monday_of(now)
    old = monday - timedelta(28)
    record.start = now - timedelta(80)
    record.leave = []
    record.cleared = {monday - timedelta(i) for i in range(1, cleared + 1)}
    first = level if before is None else before
    record.moves = [(old, first, old)] if first else []
    mw.col.set_config("wardRoundNews", {"seen": [old.isoformat(), first]})
    if before is not None:
        record.moves.append((monday, level, now))
    record.settled = monday
    record.save()
    return record


def watch(name, do=None, seconds=12):
    """When a picture window opens, let it play, then share, copy and save it."""
    seen = {}

    def inside():
        until(lambda: isinstance(mw.app.activeModalWidget(), share.PictureWindow))
        window = mw.app.activeModalWidget()
        if not isinstance(window, share.PictureWindow):
            seen["missing"] = True
            return
        seen["name"] = window.name
        until(lambda: window.state in ("played", "ready", "fault"), seconds)
        QTest.qWait(200)
        window.grab().save(f"{OUTPUT}/{name}_played.png")
        if window.state == "played":
            window.web.eval("document.querySelector('#buttons button').click()")
            until(lambda: window.state == "ready")
            QTest.qWait(200)
            window.grab().save(f"{OUTPUT}/{name}_share.png")
        path = f"{OUTPUT}/{name}.png"
        share.getSaveFile = lambda *_args, **_more: path
        window.web.eval("document.querySelectorAll('#buttons button')[0].click()")
        until(lambda: window.state == "save")
        window.web.eval("document.querySelectorAll('#buttons button')[1].click()")
        until(lambda: window.state == "copy")
        saved, copied = QImage(path), mw.app.clipboard().image()
        seen["saved"] = (saved.width(), saved.height())
        seen["copied"] = (copied.width(), copied.height())
        window.web.eval("document.querySelectorAll('#buttons button')[2].click()")
        until(lambda: mw.app.activeModalWidget() is not window)

    real = share.getSaveFile
    QTimer.singleShot(100, inside)
    if do:
        do()
        until(lambda: "copied" in seen or "missing" in seen, seconds + 10)
        QTest.qWait(400)
        share.getSaveFile = real
        note(name, seen)
        full = (1080, 1350)
        check(
            seen.get("saved") == full and seen.get("copied") == full,
            f"{name}: played, saved and copied",
        )
    return seen


def click(widget, at, scale, left=0.0):
    spot = QPointF(left + at.x() * scale, at.y() * scale).toPoint()
    QTest.mouseClick(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, spot)


def click_sheet(name):
    mw.web.eval(f"document.querySelector('#ward-round-sheet [data-name=\"{name}\"]').click()")


def refresh():
    mw.moveToState("deckBrowser")
    mw.deckBrowser.refresh()
    QTest.qWait(900)


def scenario_news():
    """a promotion and a demotion wait on the ID card until it's clicked"""
    deck(0, 3, 2)
    past(mw.col, [(b, 60, 57, 1, 10) for b in range(1, 40)])
    news = lambda: ward.chart.news  # noqa: E731
    ward.change(doctor="female")
    for name, level, before, cleared in (("promoted", 3, 2, 12), ("demoted", 2, 3, 9)):
        record = history(level, before, cleared)
        refresh()
        seen = page()
        note(seen)
        check(
            f"card{before}F.png" in seen["imgs"] and "ask.png" in seen["imgs"],
            f"{name}: the old card, with a question mark",
        )
        text = seen["text"].upper()
        check(
            "NEWS ON YOUR ID CARD" in text and career.GRADES[level].upper() not in text,
            f"{name}: doesn't say what it is",
        )
        check(ward.chart.level == before and record.level == level, "the uniform waits too")
        check(news().waiting().cleared == cleared, f"{name}: {news().waiting()}")
        screenshot(f"{name}_waiting")
        got = watch(
            name, lambda: mw.web.eval("document.querySelector('#ward-round .ask').onclick()")
        )
        check(name in got.get("name", ""), "the file's name says what it is")
        QTest.qWait(700)
        seen = page()
        check(
            f"card{level}F.png" in seen["imgs"] and "ask.png" not in seen["imgs"],
            f"{name}: the new card once it's opened",
        )
        check(ward.chart.level == level, "and the new uniform")
        # the same news doesn't come back
        ward.chart.record = day_records.Record(mw.col, record.backup)
        check(not news().waiting(), "it stays opened")
    check(ward.chart.reached == 3 and news().next_name() == "Registrar", "a rank held before shows")
    record = history(3, 2)
    record.moves[-1] = (*record.moves[-1][:2], day_records.today(mw.col) - timedelta(7))
    check(not news().waiting() and ward.chart.level == 3, "after a week it stops waiting")
    history(2, 2)
    check(not news().waiting(), "up and down again is no news")
    record = history(3, 2)
    news().open_waiting()
    record.moves.pop()
    check(ward.chart.level == 2 and not news().waiting(), "news can be taken back")
    # from before this version
    history(3, 2)
    mw.col.remove_config("wardRoundNews")
    news().begin()
    check(not news().waiting() and ward.chart.level == 3, "nothing is news after an update")
    check(not faults(), "no fault")


def finish(did):
    begin(did)
    while mw.state == "review":
        answer(4)
    QTest.qWait(1300)


def scenario_monday():
    """the finish screen: its own Share button, and a rank that starts on Monday"""
    did, _ = deck(0, 6, 2)
    now = day_records.today(mw.col)
    past(mw.col, [(b, 60, 57, 1, 10) for b in range(1, 40)])
    record = history(1)
    record.cleared |= {now - timedelta(i) for i in range(1, 14)}
    record.save()
    finish(did)
    sheet = ward.handover
    note(sheet.board.summary, sheet.board.coming)
    check(sheet.showing and sheet.board.coming and not sheet.board.coming_from, "a mystery badge")
    check(dict(sheet.board.summary.rows)["Next rank"] == "?", "the sheet doesn't say either")
    screenshot("monday_waiting")
    got = watch("clear", lambda: click_sheet(SHARE_MESSAGE))
    check("ward-clear" in got.get("name", ""), "Share is the ward, not the news")
    check(sheet.board.coming and not sheet.board.coming_from, "and leaves the news waiting")
    got = watch("coming", lambda: click_sheet(BADGE_MESSAGE))
    check("new-rank" in got.get("name", ""), "the badge is the news")
    check(sheet.board.coming_from == "MONDAY", "and stays stamped")
    check("Monday" in dict(sheet.board.summary.rows)["Next rank"], "now the sheet says")
    screenshot("monday_opened")
    got = watch("clear_again", lambda: click_sheet(SHARE_MESSAGE))
    check("ward-clear" in got.get("name", ""), "Share is still the ward")
    # on leave from tomorrow until that Monday
    coming = career.monday_of(now) + timedelta(7)
    record.leave = [(now + timedelta(1), coming)]
    later = coming + timedelta(7)
    ward.handover.show(ward.chart.news)
    ward.handover.put()
    QTest.qWait(300)
    check(
        sheet.board.coming.day == later and not sheet.board.coming_from, "a new date is news again"
    )
    watch("later", lambda: click_sheet(BADGE_MESSAGE))
    check(sheet.board.coming_from == f"{later.day} {later:%b}".upper(), "stamped with the date")
    screenshot("later_opened")
    record.leave = []
    dark(True)
    ward.handover.show(ward.chart.news)
    ward.handover.put()
    QTest.qWait(300)
    QTest.qWait(1200)
    screenshot("dark")
    ward.change(motion="off")
    watch("still", lambda: click_sheet(BADGE_MESSAGE), 3)
    ward.change(motion="auto")
    dark(False)
    check(not faults(), "no fault")


def scenario_timeline():
    """the career window: every change, and ranks not reached yet"""
    deck(0, 3, 2)
    now = day_records.today(mw.col)
    monday = career.monday_of(now)
    past(mw.col, [(b, 60, 57, 1, 10) for b in range(1, 80)])
    record = history(3)
    record.moves = [
        (monday - timedelta(7 * back), level, monday - timedelta(7 * back))
        for back, level in ((9, 1), (8, 2), (6, 3), (3, 2), (1, 3))
    ]
    record.cleared = {now - timedelta(i) for i in range(1, 80) if i % 8}

    script = """({lines:[...document.querySelectorAll('li')].map(l=>l.innerText.replace(/\\s+/g,' ')),
    hidden:document.querySelectorAll('.badges .hidden').length,marks:document.querySelectorAll('.badges .mark').length,
    stamp:document.querySelector('.stamp')?.innerText,over:document.documentElement.scrollWidth>innerWidth})"""

    def look(name, then=None):
        got = []

        def inside():
            window = mw.app.activeModalWidget()
            QTest.qWait(900)
            window.web.evalWithCallback(script, got.append)
            until(lambda: got)
            window.grab().save(f"{OUTPUT}/{name}.png")
            if then:
                then(window)
                window.web.evalWithCallback(script, got.append)
                until(lambda: len(got) > 1)
                window.grab().save(f"{OUTPUT}/{name}_after.png")
            window.web.eval("scrollTo(0,9999)")
            QTest.qWait(300)
            window.grab().save(f"{OUTPUT}/{name}_foot.png")
            window.reject()

        QTimer.singleShot(300, inside)
        career_so_far(ward.chart)
        note(name, got)
        check(got and not got[0]["over"], f"{name}: fits")
        return got

    def press(what):
        def act(window):
            watch("again", lambda: window.web.eval(f"document.querySelector('{what}').click()"))
            QTest.qWait(700)

        return act

    seen = look("career", press("li:nth-child(2) button"))[0]
    check(len(seen["lines"]) == 6 and seen["hidden"] == 1, "all of it, and one badge hidden")
    check("Demoted to Resident" in seen["lines"][1], "a demotion, and why")
    check(not any("Consultant" in line for line in seen["lines"]), "the next rank isn't named")
    # Enough for the next. Only the two weeks before next Monday count, so how high
    # it goes depends on the day of the week: 8 days on a Monday, 14 on a Sunday.
    record = history(1)
    record.cleared |= {now - timedelta(i) for i in range(14)}
    rank = career.GRADES[career.level_for(8 + now.weekday())]
    before, after = look("coming", press(".badges .news"))
    check(before["marks"] == 1 and "New rank from Monday" in before["lines"][0], "a mystery")
    check(
        after["marks"] == 0 and after["stamp"] and f"{rank} from Monday" in after["lines"][0],
        "then stamped",
    )
    dark(True)
    record = history(2, 3)
    before, after = look("waiting", press(".badges .news"))
    check(before["marks"] == 1 and "Your rank has changed" in before["lines"][0], "news here too")
    check("Demoted to Resident" in after["lines"][0] and after["marks"] == 0, "opened here")
    dark(False)
    check(not faults(), "no fault")


def scenario_nochart():
    """with the chart switched off, the news is over the doctor instead"""
    did, _ = deck(0, 30, 2)
    history(3, 2)
    ward.change(chart=False)
    refresh()
    begin(did)
    strip = ward.strip
    check(strip.news and strip.level == 2, "a question mark, in the old uniform")
    screenshot("nochart")
    answer(3)
    check(mw.state == "review" and mw.app.activeModalWidget() is None, "reviews carry on")
    screenshot("nochart_bubble")
    answer(1)
    screenshot("nochart_again")
    spot = strip._news_spot().translated(strip._camera, 0)
    watch("nochart_news", lambda: click(strip, spot.center(), strip.scale))
    check(not strip.news and strip.level == 3, "opened, with the new uniform")
    check(mw.state == "review", "and still reviewing")
    screenshot("nochart_after")
    answer(3)
    history(3, 2)
    ward.change(chart=True)
    answer(3)
    check(not strip.news, "it's on the ID card if there is one")
    check(not faults(), "no fault")


def scenario_whatsnew():
    """what's new: once after an update, never on a first install, and in the menu"""
    part = ward.whats_new
    col = mw.col
    check(col.get_config(whats_new.KEY) == whats_new.VERSION, "a first install counts as seen")
    QTest.qWait(1500)
    check(part.window is None, "nothing shows on a first install")

    def update():
        """As if Anki has just opened on an older version's records."""
        col.remove_config(whats_new.KEY)
        part.on_open(col)

    did, _ = deck(0, 3, 0)
    begin(did)
    update()
    QTest.qWait(2500)
    check(part.window is None, "it waits while cards are being answered")
    mw.moveToState("deckBrowser")
    until(lambda: part.window)
    check(part.window and part.window.isVisible(), "it shows after an update")
    check(col.get_config(whats_new.KEY) == whats_new.VERSION, "and is saved as seen")
    check(not part.window.isModal(), "Anki can be used with it open")
    for night in (False, True):
        dark(night)
        part.show()
        QTest.qWait(1500)
        window = part.window
        found = []
        window.web.evalWithCallback(
            "[[...document.images].filter(i=>i.naturalWidth).length,"
            "document.documentElement.scrollWidth<=innerWidth,document.body.scrollHeight]",
            found.append,
        )
        until(lambda: found)
        check(found[0][0] == len(whats_new.FEATURES), f"every picture loads {found}")
        check(found[0][1], "nothing is cut off at the side")
        window.resize(640, found[0][2] + 10)
        QTest.qWait(500)
        window.grab().save(f"{OUTPUT}/whatsnew{'-dark' if night else ''}.png")
    part.window.web.eval("document.querySelector('.buttons button').click()")
    until(lambda: not window.isVisible())
    check(not window.isVisible(), "the button closes it")

    part.window = None
    part.on_open(col)
    QTest.qWait(1500)
    check(part.window is None, "it only shows once")
    update()
    col.set_config(whats_new.KEY, whats_new.VERSION)  # from another computer, by a sync
    QTest.qWait(1500)
    check(part.window is None, "not again on a second computer")

    ward.fill_menu()
    names = [a.text() for a in ward.menu.actions()]
    check("What's new" in names, f"it's in the menu {names}")
    next(a for a in ward.menu.actions() if a.text() == "What's new").trigger()
    check(part.window and part.window.isVisible(), "and opens from there")
    part.close()
    check(part.window is None and not part.error, f"it closes with the profile {part.error}")
