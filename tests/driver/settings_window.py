"""The settings window, used by mouse and by keyboard."""

from datetime import timedelta

from aqt import mw
from aqt.qt import QPoint, Qt
from PyQt6.QtTest import QTest

import ward_round.days as day_records
import ward_round.settings as settings_module
from ward_round import chosen, ward

from .helpers import (
    OUTPUT,
    answer,
    begin,
    check,
    dark,
    deck,
    faults,
    note,
    past,
    play,
    rows,
    settings,
    snapshot,
)


def scenario_settings():
    """every page, every choice, by mouse and by keyboard"""
    addons = mw.addonManager

    def conf():
        return addons.getConfig("ward_round")

    Key = Qt.Key
    col = mw.col
    now = day_records.today(col)
    past(col, [(b, 60 + b * 7 % 90, 54 + b * 7 % 80, 1, 10) for b in range(1, 60)])
    deck(0, 9, 2, "Anatomy")
    deck(0, 4, 2, "Old deck")
    did, ids = deck(8, 17, 2)
    record = ward.chart.record
    col.set_config(
        day_records.KEY,
        {
            "start": (now - timedelta(40)).isoformat(),
            "cleared": day_records.to_runs(
                {now - timedelta(b) for b in range(1, 40) if b not in (6, 15)}
            ),
            "left_out": [],
        },
    )
    record.load()
    col.set_config("fsrs", True)
    mw.moveToState("deckBrowser")
    mw.deckBrowser.refresh()
    QTest.qWait(800)
    check(sorted(conf()) == sorted(chosen.saved({})), "every option is in config.json")
    was = conf()

    def first(w):
        def grab(n):
            return w.grab().save(f"{OUTPUT}/{n}.png")

        QTest.qWait(500)
        r = rows(w)
        note(list(r))
        grab("1_ward")
        check(
            w.width() <= mw.screen().availableGeometry().width()
            and w.height() <= mw.screen().availableGeometry().height(),
            "fits the screen",
        )
        for i, tab in enumerate(w.tabs):
            tab.press()
            QTest.qWait(900)
            grab(f"2_page{i}")

            def pic():
                return w.pages.currentWidget().grab().toImage()

            for name, row in rows(w).items():
                row.setFocus()
                QTest.qWait(30)
                check(
                    row.hasFocus() and w.pages.currentWidget().about.text() == row.about,
                    f"{name}: explained",
                )
                if not hasattr(row, "options"):
                    continue
                start = conf()
                left = list(record.left_out)
                n = len(row.options)
                seen = []
                for k in range(n):
                    before = pic()
                    QTest.keyClick(row, Key.Key_Right)
                    QTest.qWait(700 if "Chart" in name or "chart" in name else 250)
                    seen.append(row.index)
                    if name not in ("Movement",):
                        check(
                            pic() != before, f"{name}: {row.options[row.index][1]} looks different"
                        )
                    if k == 0:
                        grab(f"3_{i}_{name.replace(' ', '_')}")
                check(sorted(seen) == list(range(n)), f"{name}: goes all the way round")
                check(
                    ({**conf(), "motion": 0} == {**start, "motion": 0}) and record.left_out == left,
                    f"{name}: back where it began",
                )
        w.tabs[0].press()
        QTest.qWait(200)
        r = rows(w)
        cb = r["Coffee breaks"]
        QTest.mouseClick(cb, Qt.MouseButton.LeftButton, pos=QPoint(cb.width() - 20, 20))
        check(conf()["coffee"] == 15, "right arrow")
        QTest.mouseClick(
            cb, Qt.MouseButton.LeftButton, pos=QPoint(round(cb.value_at.left()) + 14, 20)
        )
        QTest.mouseClick(
            cb, Qt.MouseButton.LeftButton, pos=QPoint(round(cb.value_at.left()) + 14, 20)
        )
        check(conf()["coffee"] == 5, "left arrow")
        QTest.qWait(3600)
        st_ = w.pages.currentWidget().preview.strip
        note(st_.bubble, st_.coffee)
        check(st_.bubble == "b_break", "the preview has a coffee")
        grab("4_coffee")
        k = r["Key to hide or show it"]
        k.setFocus()
        QTest.keyClick(k, Key.Key_Return)
        check(k.value() == "Press a key", "waits for a key")
        QTest.keyClick(k, Key.Key_E)
        check(conf()["shortcut"] == "w" and "uses E" in k.value(), "not one of Anki's")
        QTest.keyClick(k, Key.Key_H)
        check(conf()["shortcut"] == "h" and k.value() == "H", "new key")
        QTest.keyClick(k, Key.Key_Return)
        QTest.keyClick(k, Key.Key_Escape)
        check(w.isVisible() and not k.waiting, "Escape only stops waiting")
        QTest.keyClick(k, Key.Key_Return)
        QTest.keyClick(k, Key.Key_Backspace)
        check(conf()["shortcut"] == "" and k.value() == "None", "no key")
        QTest.keyClick(k, Key.Key_Return)
        QTest.keyClick(k, Key.Key_H)
        w.tabs[4].press()
        QTest.qWait(200)
        r = rows(w)
        check(
            {"Anatomy", "Medicine", "Old deck"} <= set(r)
            and r["Desired retention"].value() == "90%",
            "decks and retention",
        )
        QTest.keyClick(r["Old deck"], Key.Key_Right)
        check(
            len(record.left_out) == 1 and w.pages.currentWidget().preview.due == 26,
            "left out, and fewer due",
        )
        grab("5_decks")

        ask = settings_module.askUser
        settings_module.askUser = lambda *a, **k: False
        w.reset()
        check(conf()["coffee"] == 5, "reset can be cancelled")
        settings_module.askUser = lambda *a, **k: True
        w.reset()
        settings_module.askUser = ask
        check(
            conf() == {**was} and len(record.left_out) == 1, "reset puts back settings, not decks"
        )

    settings(first)
    check(not faults(), "no fault")
    # with a review going on behind it
    begin(did)
    play(12)
    a = snapshot()["round"]
    x = ward.strip.round.seed

    def second(w):
        r = rows(w)
        QTest.keyClick(r["Cards to a patient"], Key.Key_Right)
        QTest.qWait(200)
        b = ward.strip.round
        note(a, b)
        check(
            b.pace == 10 and b.beds == -(-a.total // 10) and b.passed == a.passed,
            "bigger patients at once",
        )
        QTest.keyClick(r["Cards to a patient"], Key.Key_Left)
        check(snapshot()["round"] == a, "and back")
        QTest.keyClick(r["Size"], Key.Key_Right)
        check(ward.strip.scale == 1.1, "medium")
        QTest.keyClick(r["Size"], Key.Key_Right)
        QTest.keyClick(r["Size"], Key.Key_Right)
        check(not ward.strip.isVisible(), "hidden")
        QTest.keyClick(r["Size"], Key.Key_Right)
        check(ward.strip.isVisible() and ward.strip.scale == 0.75, "small again")
        QTest.keyClick(r["Wards"], Key.Key_Right)
        check(ward.strip.round.seed != x, "one ward for all")
        QTest.keyClick(r["Wards"], Key.Key_Right)
        check(ward.strip.round.seed == x, "and back")
        k = r["Key to hide or show it"]
        k.press()
        QTest.keyClick(k, Key.Key_H)

    settings(second)
    note(mw.isActiveWindow(), [x.key().toString() for x in mw.stateShortcuts])
    mw.activateWindow()
    mw.web.setFocus()
    QTest.qWait(300)
    note(mw.isActiveWindow())
    QTest.keyClick(mw, Key.Key_W)
    QTest.qWait(100)
    check(ward.strip.isVisible(), "the old key does nothing")
    QTest.keyClick(mw, Key.Key_H)
    QTest.qWait(200)
    check(not ward.strip.isVisible(), "the new key works straight away")
    QTest.keyClick(mw, Key.Key_H)
    ward.change(pace=3)
    play(4)
    check(ward.strip.round.pace == 3 and not ward.error, "three to a patient")
    ward.change(pace=10)
    play(4)
    check(not ward.error, "ten to a patient")
    ward.change(bubbles=False)
    answer(1)
    check(ward.strip.bubble is None, "no bubbles")
    ward.change(pace=5, bubbles=True, shortcut="w")
    dark(True)
    settings(
        lambda w: [
            (t.press(), QTest.qWait(900), w.grab().save(f"{OUTPUT}/6_dark{i}.png"))
            for i, t in enumerate(w.tabs)
        ]
    )
    dark(False)
    ward.chart.error = "x"
    settings(lambda w: w.tabs[2].press() or QTest.qWait(400))
    ward.chart.error = None
    check(not faults(), "no fault")
    # Anki's deck options, from the window

    opened = []
    real = settings_module.display_options_for_deck_id
    settings_module.display_options_for_deck_id = opened.append
    settings(lambda w: (w.tabs[4].press(), w.open_deck_options(did)))
    QTest.qWait(200)
    check(opened == [did], "opens the deck options after closing")
    settings_module.display_options_for_deck_id = real
    addons.writeConfig(
        "ward_round",
        {"size": "huge", "pace": 4, "coffee": 7, "motion": 3, "doctor": None, "finish": "hospital"},
    )
    chosen.read(addons.getConfig("ward_round"))
    check(
        (chosen.size, chosen.pace, chosen.coffee, chosen.motion, chosen.doctor, chosen.day_clear)
        == ("small", 5, 7, "auto", "male", "outside"),
        "odd values are put right",
    )
    settings(
        lambda w: check(
            rows(w)["Coffee breaks"].value() == "Every 7 patients", "a number set by hand stays"
        )
    )
    check(not faults(), "still no fault")
