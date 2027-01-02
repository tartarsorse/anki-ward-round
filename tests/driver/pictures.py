"""Not tests. These make the pictures in the readme."""

import os
import random
import time
from datetime import timedelta

from aqt import mw
from aqt.qt import QRect, Qt, QTimer
from PyQt6.QtTest import QTest

import ward_round.days as day_records
from ward_round import ward
from ward_round.career_window import career_so_far

from .helpers import (
    OUTPUT,
    answer,
    begin,
    dark,
    deck,
    note,
    page,
    past,
    play,
    rows,
    screenshot,
    settings,
    sheet_on_page,
    until,
)


def scenario_demo():
    """pictures for showing people; run with WR_SCREEN=1280x1130x24"""
    chart = ward.chart
    col = mw.col
    now = day_records.today(col)
    rng = random.Random(7)
    mw.setGeometry(0, 0, 1280, 1130)
    did, ids = deck(20, 64, 2, "Medicine")
    deck(12, 41, 2, "Anatomy")
    deck(8, 27, 2, "Pharmacology")
    col.decks.select(did)
    gone = {b for b in range(38, 182) if rng.random() < 0.08} | {9, 16}
    spec = []
    for b in range(1, 182):
        if b in gone:
            k = rng.randint(12, 40) if b % 3 else rng.randint(130, 260)
            spec.append((b, k, round(k * 0.85), 1, 10))
            continue
        n = int(rng.gauss(190, 45))
        n = max(60, min(300, n))
        spec.append((b, n, int(n * rng.uniform(0.86, 0.96)), 1, 10))
    past(col, spec)
    s = now - timedelta(181)
    cl = {s + timedelta(i) for i in range(181)} - {now - timedelta(b) for b in gone}
    chart.record.backup.unlink(missing_ok=True)
    col.set_config(
        day_records.KEY,
        {
            "start": s.isoformat(),
            "cleared": day_records.to_runs(cl),
            "left_out": [],
            "leave": [],
            "settled": (now - timedelta(now.weekday())).isoformat(),
            "moves": [
                [
                    (now - timedelta(now.weekday() + 21)).isoformat(),
                    3,
                    (now - timedelta(20)).isoformat(),
                ]
            ],
        },
    )
    chart.record = day_records.Record(col, chart.record.backup)
    past(col, [(0, 96, 90, 1, 10)], 8 * 10**7)
    far, fids = deck(0, 1500, 2, "Zz")
    w = [1 / (1 + d / 9) * (0.6 + 0.8 * rng.random()) for d in range(1, 77)]
    days = rng.choices(range(1, 77), w, k=1500)
    col.db.executemany(
        "update cards set due=? where id=?", [(col.sched.today + d, i) for d, i in zip(days, fids)]
    )
    col.db.execute("update cards set did=? where did=?", did, far)
    col.decks.remove([far])
    mw.moveToState("deckBrowser")
    QTest.qWait(1200)
    screenshot("light")
    note(page())
    dark(True)
    screenshot("dark")


def scenario_career():
    """the career window, for showing people"""
    scenario_demo()
    dark(False)

    def look():
        window = mw.app.activeModalWidget()
        QTest.qWait(1000)
        window.grab().save(f"{OUTPUT}/career.png")
        window.reject()

    QTimer.singleShot(300, look)
    career_so_far(ward.chart)


def scenario_window():
    """pictures of the settings window, for showing people"""
    scenario_demo()
    dark(False)

    def look(w):
        QTest.qWait(700)
        for i, t in enumerate(w.tabs):
            t.press()
            QTest.qWait(1500)
            w.grab().save(f"{OUTPUT}/w{i}.png")
        w.tabs[0].press()
        QTest.qWait(200)
        r = rows(w)["Coffee breaks"]
        r.setFocus()
        QTest.qWait(5200)
        w.grab().save(f"{OUTPUT}/w_coffee.png")

    settings(look)


def scenario_clip():
    """frames of a coffee break, for showing people"""
    ward.change(doctor=os.environ.get("WR_DOCTOR", "male"))
    did, ids = deck(0, 55, 2)
    begin(did)
    play(49)
    QTest.qWait(1200)
    t0 = time.time()
    step = 0
    while (t := time.time() - t0) < 7.5:
        if step == 0 and t > 0.5 or step == 1 and t > 6:
            answer(3)
            step += 1
        im = ward.strip.render_image(4.0)
        im.save(f"{OUTPUT}/f{int((time.time() - t0) * 1000):05d}.png")
        QTest.qWait(40)


def scenario_new():
    """the pictures in the What's new window; run with QT_SCALE_FACTOR=2 and --screen 2560x2260"""
    did, _ = deck(0, 41, 2)
    col = mw.col
    now = day_records.today(col)
    record = ward.chart.record
    past(col, [(b, 170 + b * 37 % 60, 160 + b * 37 % 60, 1, 10) for b in range(1, 60)])
    monday = now - timedelta(now.weekday())

    def crop(widget, name, x, y, width=264):
        """Part of what's on the screen, at twice the size of its place in the window"""
        picture = widget.grab(QRect(x, y, width, round(width * 194 / 264)))
        smooth = Qt.TransformationMode.SmoothTransformation
        picture = picture.scaled(528, 388, Qt.AspectRatioMode.IgnoreAspectRatio, smooth)
        picture.save(f"{OUTPUT}/new_{name}{night}.png")

    for night in ("", "N"):
        mw.setGeometry(0, 0, 1280, 1000)
        dark(bool(night))
        # a promotion that hasn't been opened
        record.start = now - timedelta(60)
        record.cleared = {now - timedelta(b) for b in range(1, 60) if b % 9}
        record.moves = [(monday, 1, now)]
        record.settled = monday
        col.set_config("wardRoundNews", {"seen": [record.start.isoformat(), 0]})
        record.save()
        mw.moveToState("deckBrowser")
        mw.deckBrowser.refresh()
        QTest.qWait(1500)
        at = []
        mw.web.evalWithCallback(
            "(()=>{const b=document.querySelector('.ask').getBoundingClientRect();return [b.left,b.top]})()",
            at.append,
        )
        until(lambda: at)
        crop(mw.web, "card", int(at[0][0]) - 14, int(at[0][1]) - 16)
        # one that starts on Monday
        record.moves = []
        record.save()
        record.cleared.add(now)
        col.sched.set_due_date(col.find_cards("deck:Medicine"), "0")
        ward.handover.hide()
        begin(did)
        while mw.state == "review":
            answer(4)
        QTest.qWait(5500)
        at = sheet_on_page()
        crop(mw.web, "sheet", mw.web.width() // 2 - 150, int(at["top"]) + 4, 400)

        def look():
            window = mw.app.activeModalWidget()
            QTest.qWait(1200)
            crop(window, "share", 0, 0, window.width())
            window.reject()

        QTimer.singleShot(200, look)
        ward.handover.share()

        def career():
            window = mw.app.activeModalWidget()
            QTest.qWait(1200)
            window.resize(600, 1000)
            QTest.qWait(500)
            find = "[...document.querySelectorAll('h3')].find(h=>h.textContent=='Every change')"
            top = []
            window.web.evalWithCallback(f"{find}.getBoundingClientRect().top", top.append)
            until(lambda: top)
            crop(window, "career", 10, int(top[0]) - 14, 350)
            window.reject()

        QTimer.singleShot(200, career)
        career_so_far(ward.chart)
        col.db.execute("delete from revlog where id > ?", (col.sched.day_cutoff - 86400) * 1000)
