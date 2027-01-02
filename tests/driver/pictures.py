"""Not tests. These make the pictures in the readme."""

import os
import random
import time
from datetime import timedelta

from aqt import mw
from aqt.qt import QColor, QPainter, QPixmap, QPoint, Qt, QTimer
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
    """the pictures in the What's new window; run with --scale 2 and --screen 1440x1600"""
    wide, high = 720, 800
    col = mw.col
    now = day_records.today(col)
    record = ward.chart.record
    past(col, [(b, 170 + b * 37 % 60, 160 + b * 37 % 60, 1, 10) for b in range(1, 140)])

    def new_start():
        """a long record that's still on the first rank, as the others are a secret"""
        record.start = now - timedelta(140)
        record.cleared = {now - timedelta(b) for b in range(1, 140) if b % 9}
        record.moves = []
        record.settled = now - timedelta(now.weekday())
        col.set_config("wardRoundNews", {"seen": [record.start.isoformat(), 0]})
        record.save()

    def part(x, y, width, height, size):
        """part of what's on the screen, at the size it has in a picture"""
        picture = mw.screen().grabWindow(0, 0, 0, wide, high)
        scale = picture.devicePixelRatio()
        picture = picture.copy(*(round(n * scale) for n in (x, y, width, height)))
        picture.setDevicePixelRatio(1)
        smooth = Qt.TransformationMode.SmoothTransformation
        return picture.scaled(*size, Qt.AspectRatioMode.IgnoreAspectRatio, smooth)

    def finish(did, place, left):
        """half a picture, of a finish screen from left"""
        ward.change(ward_clear=place, day_clear=place)
        if mw.state != "review":
            begin(did)
        play()
        QTest.qWait(5000)
        foot = mw.web.mapTo(mw, QPoint()).y() + sheet_on_page()["bottom"] - 15
        return part(left, foot - 318, 220, 323, (264, 388))

    mw.menuBar().hide()
    mw.setGeometry(0, 0, wide, high)
    ward.change(coffee=2)
    for night, line in (("", "#46425a"), ("N", "#15141f")):
        dark(bool(night))
        new_start()
        medicine, _ = deck(0, 5, 2, "Medicine")
        anatomy, _ = deck(0, 60, 2, "Anatomy")

        begin(anatomy)
        play(10)
        QTest.qWait(7000)
        top = ward.strip.mapTo(mw, QPoint()).y()
        part(118, top - 22, 120, 88, (528, 388)).save(f"{OUTPUT}/new_break{night}.png")

        both = QPixmap(528, 388)
        p = QPainter(both)
        way_out = finish(anatomy, "exit", 404)
        p.drawPixmap(0, 0, way_out)
        # without the corner of the stamp, or the badge for Monday
        p.fillRect(0, 0, 111, 191, way_out.toImage().pixelColor(170, 60))
        p.drawPixmap(264, 0, finish(medicine, "outside", 490))
        p.fillRect(261, 0, 6, 388, QColor(line))
        p.end()
        both.save(f"{OUTPUT}/new_finish{night}.png")

        new_start()
        today = (col.sched.day_cutoff - 86400) * 1000
        col.db.execute("delete from revlog where id > ?", today)
        past(col, [(0, 96, 90, 1, 10)], 8 * 10**7)
        for name in ("Anatomy", "Medicine"):
            col.sched.set_due_date(col.find_cards(f"deck:{name}"), "0")
        later, ids = deck(0, 1500, 2, "Later")
        rng = random.Random(3)
        ahead = range(1, 77)
        weights = [1 / (1 + d / 9) * (0.6 + 0.8 * rng.random()) for d in ahead]
        due = rng.choices(ahead, weights, k=len(ids))
        col.db.executemany(
            "update cards set due=? where id=?",
            [(col.sched.today + d, i) for d, i in zip(due, ids)],
        )
        col.db.execute("update cards set did=? where did=?", anatomy, later)
        col.decks.remove([later])
        ward.change(width=100)
        mw.moveToState("deckBrowser")
        mw.deckBrowser.refresh()
        QTest.qWait(1500)
        mw.web.eval("document.querySelector('tr.current')?.classList.remove('current')")
        QTest.qWait(300)
        part(5, 50, 705, 518, (528, 388)).save(f"{OUTPUT}/new_width{night}.png")
        ward.change(width=0)
        col.decks.remove([anatomy, medicine])
        col.db.execute("delete from revlog where id > ?", today)
