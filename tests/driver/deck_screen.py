"""The chart, ID card, grades and monitor under the deck list."""

import json
import random
import re
import time
from datetime import date, datetime, timedelta

from aqt import gui_hooks, mw
from aqt.qt import QTimer, QWebEngineSettings
from aqt.theme import Theme
from PyQt6.QtTest import QTest

import ward_round.chart as chart_module
import ward_round.days as day_records
import ward_round.monitor as monitor_module
import ward_round.recall as recall_module
from ward_round import career, career_window, chosen, rounds, ward, windows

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
    play,
    screenshot,
    until,
)


def scenario_chart():
    chart = ward.chart
    col = mw.col
    record = chart.record
    now = day_records.today(col)
    check(record.start == now and not record.cleared, "starts empty, today is install day")
    mw.deckBrowser.refresh()
    QTest.qWait(900)
    screenshot("0_empty")
    check(not record.cleared, "an unused profile is not marked")
    did, ids = deck(3, 6, 2)
    for _i, n in enumerate(("Anatomy", "Old deck", "Pharmacology")):
        col.decks.id(n)
    old = col.decks.id("Old deck")
    m = col.models.by_name("Basic")
    n = col.new_note(m)
    n["Front"] = "x"
    col.add_note(n, old)
    col.sched.set_due_date([n.cards()[0].id], "0")
    rng = random.Random(4)
    # 25 weeks of history
    rows = []
    for back in range(1, 176):
        if back > 45 and rng.random() < 0.12 or back in (9, 30):
            continue
        t = datetime(now.year, now.month, now.day, 13) - timedelta(back)
        for k in range(rng.randint(60, 260)):
            rows.append(
                (int(t.timestamp() * 1000) + k, ids[0] + k * 7919, -1, 3, 5, 5, 2500, 4000, 1)
            )
    col.db.executemany("insert into revlog values (?,?,?,?,?,?,?,?,?)", rows)
    # day boundary
    y = now - timedelta(400)
    for h, mi, k in ((3, 59, 1), (4, 1, 2)):
        col.db.execute(
            "insert into revlog values (?,?,-1,3,5,5,2500,4000,1)",
            int(datetime(y.year, y.month, y.day, h, mi).timestamp() * 1000),
            k,
        )
    pd = day_records.cards_per_day(col, y - timedelta(3))
    check(pd.get(y) == 1 and pd.get(y - timedelta(1)) == 1, "3:59am belongs to the day before")
    marks = {now - timedelta(b) for b in range(1, 46)} - {now - timedelta(9), now - timedelta(30)}
    # a sync brings marks in, then a later one loses them
    col.set_config(
        day_records.KEY,
        {
            "start": (now - timedelta(45)).isoformat(),
            "cleared": day_records.to_runs(marks),
            "left_out": [],
        },
    )
    gui_hooks.sync_did_finish()
    check(
        record.cleared == marks and record.story().streak == len(marks),
        "marks arrive by sync, swaps cover both misses",
    )
    check(day_records.from_runs(day_records.to_runs(marks)) == marks, "runs round trip")
    note("config bytes", len(json.dumps(col.get_config(day_records.KEY))))
    col.remove_config(day_records.KEY)
    gui_hooks.sync_did_finish()
    check(
        day_records.from_runs(col.get_config(day_records.KEY)["cleared"]) == marks,
        "lost marks are put back",
    )
    reloaded = day_records.Record(col, record.backup)
    check(reloaded.cleared == marks and reloaded.start == now - timedelta(45), "survives a restart")
    check(day_records.due_left(col, []) == 7, "7 due across all decks")
    conf = col.decks.config_dict_for_deck_id(did)
    conf["rev"]["perDay"] = 2
    col.decks.update_config(conf)
    check(day_records.due(col, []) == (3, 4), "a daily limit is followed, in its own deck only")
    conf["rev"]["perDay"] = 9999
    col.decks.update_config(conf)
    t = time.perf_counter()
    chart.record.check_today()
    day_records.cards_per_day(col, now - timedelta(182))
    note("chart data ms", (time.perf_counter() - t) * 1000, "revlog", len(rows))
    mw.moveToState("deckBrowser")
    QTest.qWait(1000)
    screenshot("1_wide")
    mw.setGeometry(0, 0, 900, 800)
    QTest.qWait(700)
    screenshot("2_narrow")
    mw.setGeometry(0, 0, 1280, 800)

    mw.set_theme(Theme.DARK)
    QTest.qWait(1200)
    screenshot("3_dark")
    mw.set_theme(Theme.LIGHT)
    # filtered deck must not hide due cards
    f = col.sched.get_or_create_filtered_deck(0)
    f.config.search_terms[0].search = "deck:Medicine is:due"
    del f.config.search_terms[1:]
    f.name = "Cram"
    o = col.sched.add_or_update_filtered_deck(f)
    check(day_records.due_left(col, []) == 7, "filtered deck still counts")
    col.sched.empty_filtered_deck(o.id)
    col.decks.remove([o.id])
    chart.toggle_deck(old)
    check(day_records.due_left(col, record.left_out) == 6, "old deck left out")
    col.decks.select(did)
    mw.moveToState("overview")
    mw.moveToState("review")
    QTest.qWait(500)
    k = 0
    while mw.state == "review" and day_records.due_left(col, record.left_out) and k < 40:
        answer(4)
        k += 1
    if mw.state == "review":
        check(now not in record.cleared, "marked on leaving or finishing, not mid-card")
    while mw.state == "review" and k < 60:
        answer(4)
        k += 1
    QTest.qWait(400)
    check(
        now in record.cleared and record.story().streak == len(marks) + 1,
        "cleared, streak one longer",
    )
    n0 = col.db.scalar("select count() from revlog")
    note(col.undo_status(), mw.state)
    mw.undo()
    QTest.qWait(500)
    note(n0, col.db.scalar("select count() from revlog"), col.undo_status(), mw.state, faults())
    check(col.db.scalar("select count() from revlog") == n0 - 1, "undo still works after the mark")
    mw.moveToState("deckBrowser")
    QTest.qWait(1000)
    screenshot("4_cleared")
    ward.fill_menu()
    note([(a.text(), a.isChecked()) for a in ward.menu.actions()])
    ward.change(chart=not chosen.chart)
    QTest.qWait(700)
    screenshot("5_off")
    ward.change(chart=not chosen.chart)
    # fault: chart goes, deck screen and ward stay

    chart_module.draw_board = None
    mw.deckBrowser.refresh()
    QTest.qWait(700)
    check(chart.error and not ward.error, "chart fault contained")
    screenshot("6_fault")
    ward.fill_menu()
    note([a.text() for a in ward.menu.actions()])


def scenario_edges():
    col = mw.col
    did, ids = deck(0, 2, 2)
    y = date.today() - timedelta(200)
    for hour, (h, mi) in ((0, (0, 1)), (23, (23, 1)), (4, (4, 1))):
        col.db.execute("delete from revlog")
        col.set_config("rollover", hour)
        for d in (y,):
            t = datetime(d.year, d.month, d.day, h, mi)
            col.db.execute(
                "insert into revlog values (?,5,-1,3,5,5,2500,4000,1)", int(t.timestamp() * 1000)
            )
            col.db.execute(
                "insert into revlog values (?,6,-1,3,5,5,2500,4000,1)",
                int((t - timedelta(minutes=2)).timestamp() * 1000),
            )
        pd = day_records.cards_per_day(col, y - timedelta(5))
        note(hour, y, pd)
        check(
            len(pd) == 2 and max(pd) - min(pd) == timedelta(1) and set(pd.values()) == {1},
            f"rollover {hour} splits the days there",
        )
        check(
            day_records.today(col)
            in (date.today(), date.today() - timedelta(1), date.today() + timedelta(1)),
            "today sane",
        )
    col.set_config("rollover", 4)
    for i in range(40):
        col.decks.id(f"Block {i // 8 + 1}::Topic {i}")
    mw.moveToState("deckBrowser")
    mw.deckBrowser.refresh()
    QTest.qWait(1000)
    screenshot("long")
    mw.setGeometry(0, 0, 1000, 800)
    QTest.qWait(600)
    screenshot("long_narrow")
    check(ward.chart.error is None, "no fault")


def scenario_monitor():
    col = mw.col
    now = day_records.today(col)
    one = timedelta(1)

    def recall_now():
        return recall_module.recall_between(col, now - timedelta(29), now + one)

    mw.moveToState("deckBrowser")
    mw.deckBrowser.refresh()
    QTest.qWait(900)
    p = page()
    note(p)
    check("--" in p["text"] and "patients seen" in p["text"], "nothing to show yet")
    check(not faults(), "empty is fine")
    past(col, [(3, 50, 50, 0, 0)])
    r = recall_now()
    check(r.asked == 0, "first answers to new cards are not recall")
    past(col, [(2, 60, 30, 0, -600)], 2 * 10**6)
    check(recall_now().asked == 0, "learning steps are not recall")
    past(col, [(4, 99, 90, 1, 10)], 3 * 10**6)
    r = recall_now()
    check((r.right, r.asked, r.percent) == (90, 99, None), "99 older cards: not enough yet")
    rows = past(col, [(5, 101, 81, 1, 10)], 4 * 10**6)
    r = recall_now()
    check(
        (r.right, r.asked, r.percent) == (171, 200, 85),
        "171 of 200, rounded down",
    )
    col.db.executemany(
        "insert into revlog values (?,?,?,?,?,?,?,?,?)",
        [(a[0] + 5000, *a[1:3], 3, 5, -600, 2500, 4000, 2) for a in rows],
    )
    check(recall_now().right == 171, "only the first answer of the day counts")
    col.db.execute("insert into revlog values (?,77,-1,3,5,5,0,4000,3)", rows[0][0] + 9000)
    check(recall_now().asked == 200, "preview left out")
    past(col, [(30, 40, 0, 1, 10)], 5 * 10**6)
    past(col, [(0, 15, 15, 0, 0), (8, 25, 25, 0, 0)], 6 * 10**6)
    check(recall_now().asked == 200, "30 days, no more")
    check(r.target == 90, "90 without FSRS")
    did, ids = deck(0, 5, 2)
    col.set_config("fsrs", True)
    conf = col.decks.config_dict_for_deck_id(did)
    conf["desiredRetention"] = 0.85
    col.decks.update_config(conf)
    col.decks.select(did)
    check(recall_now().target in (85, 90), "preset target")
    note("target", recall_now().target)
    col.db.execute("update revlog set cid=? where cid=?", ids[0], rows[0][1])
    check(recall_now().target == 85, "target comes from the decks answered")
    mw.deckBrowser.refresh()
    QTest.qWait(900)
    screenshot("1_monitor")
    p = page()
    counts = day_records.cards_per_day(col, now - timedelta(29))
    n = sum(v for d, v in counts.items() if d >= now - timedelta(now.weekday()))
    check(n < sum(counts.values()) and "this week" in p["text"], "the note is this week's")
    note(p, n)
    check(f"{n // 5:,}" in p["text"] and f"({n:,} cards)" in p["text"], "note matches the log")
    check(
        p["below"] and p["under"] and p["font"], "under the decks and the chart, in the pixel font"
    )
    ward.change(chart=not chosen.chart)
    QTest.qWait(600)
    p = page()
    check(p and "RECALL" in p["text"] and not p["imgs"], "monitor alone")
    screenshot("2_alone")
    ward.change(monitor=not chosen.monitor)
    QTest.qWait(600)
    check(page() is None, "both off")
    ward.change(chart=not chosen.chart)
    QTest.qWait(600)
    p = page()
    check("RECALL %" not in p["text"] and p["imgs"], "chart alone")
    ward.change(monitor=not chosen.monitor)
    QTest.qWait(400)

    monitor_module.draw = None
    mw.deckBrowser.refresh()
    QTest.qWait(700)
    check(
        ward.monitor.error and not ward.chart.error and page()["imgs"],
        "monitor fault leaves the chart",
    )
    ward.fill_menu()
    note([a.text() for a in ward.menu.actions()])


def scenario_grades():
    col = mw.col
    did, ids = deck(0, 3, 2)
    now = day_records.today(col)
    mon = career.monday_of(now)
    one = timedelta(1)
    chart = ward.chart
    past(col, [(b, 60 + b * 7 % 90, 57 + b * 7 % 80, 1, 10) for b in range(1, 60)])

    def fresh(back, missing=(), leave=(), settled=None, moves=(), old=False):
        """a record as if installed that many days ago"""
        record = chart.record
        record.backup.unlink(missing_ok=True)
        s = now - timedelta(back)
        cl = {s + timedelta(i) for i in range(back)} - {now - timedelta(m) for m in missing}
        data = {"start": s.isoformat(), "cleared": day_records.to_runs(cl), "left_out": []}
        if not old:
            data.update(
                leave=[[a.isoformat(), b.isoformat()] for a, b in leave],
                settled=settled and settled.isoformat(),
                moves=[[a.isoformat(), level, b.isoformat()] for a, level, b in moves],
            )
        col.set_config(day_records.KEY, data)
        chart.record = day_records.Record(col, record.backup)
        return chart.record

    back = (now - mon).days
    record = fresh(back + 4, old=True)
    record.settle()
    check(
        record.level == 0 and record.settled == mon, "0.2.0 data loads; 4 days is still Med Student"
    )
    for days, lvl in ((5, 1), (8, 2), (11, 3), (13, 4), (40, 4)):
        record = fresh(back + days)
        record.settle()
        check(record.level == lvl, f"{days} cleared days gives {career.GRADES[lvl]}")
        n = len(record.moves)
        record.settle()
        check(len(record.moves) == n, "once a week")
    answers = col.db.all("select ease, id from revlog")
    col.db.execute("update revlog set ease = 1")
    record = fresh(back + 14)
    record.settle()
    col.db.executemany("update revlog set ease = ? where id = ?", answers)
    check(record.level == 4, "low recall doesn't matter to the grade")
    was = [(mon - timedelta(7), 4, mon - timedelta(7))]
    record = fresh(back + 40, range(back + 1, back + 6), settled=mon - timedelta(7), moves=was)
    record.settle()
    check(record.level < 4 and len(record.moves) == 2, "missing days brings it down, once")
    record = fresh(
        back + 40,
        range(1, back + 15),
        leave=[(now - timedelta(back + 14), now + timedelta(3))],
        settled=mon - timedelta(7),
        moves=was,
    )
    record.settle()
    check(record.level == 4 and record.story().streak == 26, "leave pauses grade and streak")
    record = fresh(back + 40, settled=mon - timedelta(7), moves=was)
    record.settle()
    note(record.story().swaps, record.moves)
    check(day_records.Record(col, record.backup).level == 4, "survives a restart")
    col.set_config(day_records.KEY, {"start": now.isoformat(), "cleared": [], "left_out": []})
    record.load()
    check(
        record.level == 4 and len(record.cleared) == back + 40,
        "an old copy from a sync cannot lose a grade",
    )
    # what each grade looks like
    shows = {
        0: (3, ()),
        1: (back + 5, ()),
        2: (back + 9, ()),
        3: (back + 12, ()),
        4: (back + 60, ()),
    }
    for lvl, (days, miss) in shows.items():
        fresh(days, miss).settle()
        if chart.news.waiting():
            chart.news.open_waiting()
        if mw.state != "deckBrowser":
            mw.moveToState("deckBrowser")
        else:
            mw.deckBrowser.refresh()
        QTest.qWait(1500)
        p = page()
        note(p)
        check(
            chart.record.level == lvl
            and f"card{lvl}.png" in p["imgs"]
            and career.GRADES[lvl].upper() in p["text"],
            f"{career.GRADES[lvl]} card",
        )
        screenshot(f"grade{lvl}")
    record = fresh(back + 60, settled=mon, moves=was)
    mw.deckBrowser.refresh()
    QTest.qWait(900)
    check("news" not in page()["text"].lower(), "no news later")
    screenshot("settled")
    for w, h in ((1280, 800), (900, 800), (600, 800)):
        mw.setGeometry(0, 0, w, h)
        QTest.qWait(700)
        p = page()
        note(w, p["below"], p["under"], p["mid"], p["w"], p["wide"])
        check(
            p["below"]
            and p["under"]
            and p["mid"]
            and p["wide"] <= 0
            and max(p["edges"]) < 1
            and len(p["edges"]) == 2,
            f"under the decks and centred at {w}px",
        )
        mw.web.eval("scrollTo(0,9999)")
        QTest.qWait(200)
        screenshot(f"w{w}")
    mw.setGeometry(0, 0, 1280, 800)
    dark(True)
    screenshot("dark")
    dark(False)
    col.decks.id("Royal Australasian College of Physicians basic training, everything")
    mw.deckBrowser.refresh()
    QTest.qWait(900)
    p = page()
    note(p["w"], p["edges"])
    check(p["w"] > 530 and max(p["edges"]) < 1, "follows a wider deck list")
    screenshot("long_name")
    record = fresh(
        back + 30,
        (3, 9, 10, 11, 20),
        leave=[(now - timedelta(6), now - timedelta(4))],
        settled=mon,
        moves=was,
    )
    mw.deckBrowser.refresh()
    QTest.qWait(900)
    screenshot("mixed")
    note(page()["text"])
    # leave window
    leave_window = windows.LeaveWindow(record)
    leave_window.show()
    QTest.qWait(300)
    leave_window.grab().save(OUTPUT + "/leave.png")
    leave_window.save()
    check(
        record.leave[-1] == (now, now + timedelta(6)) and len(record.leave) == 2,
        "leave saved, old leave kept",
    )
    mw.deckBrowser.refresh()
    QTest.qWait(700)
    p = page()["text"]
    check("ON LEAVE UNTIL" in p, "says on leave")
    leave_window = windows.LeaveWindow(record)
    leave_window.end_leave()
    check(record.leave == [(now - timedelta(6), now - timedelta(4))], "back early")
    record.leave.append((now - timedelta(2), now + timedelta(5)))
    leave_window = windows.LeaveWindow(record)
    check(
        leave_window.first.date().toPyDate() == now - timedelta(2)
        and leave_window.first.minimumDate().toPyDate() == record.start,
        "leave that began shows its first day, which can move back",
    )
    leave_window.end_leave()
    check(record.leave[-1] == (now - timedelta(2), now - one), "days already taken stay leave")
    check(sum(career_window.held_for(record, now).values()) > 0, "time at each grade")
    for f in (lambda: career_window.career_so_far(ward.chart), windows.how_it_works):
        seen = []

        def look():
            d = mw.app.activeModalWidget()
            seen.append(d.windowTitle())
            d.grab().save(OUTPUT + "/" + seen[0].replace(" ", "_") + ".png")
            d.reject()

        QTimer.singleShot(700, look)
        f()
        check(len(seen) == 1, f"window opens: {seen}")
    ward.fill_menu()
    note([a.text() for a in ward.menu.actions()])
    check(not faults(), "no fault")


def scenario_race():
    """the bar under the chart, and the badges in the career window"""
    col = mw.col
    deck(0, 3, 2)  # something due, so that today isn't cleared by itself
    now = day_records.today(col)
    monday = career.monday_of(now)
    first = monday - timedelta(7)
    chart = ward.chart
    record = chart.record
    record.settled = monday
    past(col, [(b, 60, 57, 1, 10) for b in range(1, 60) if b % 3])
    mw.moveToState("deckBrowser")

    def ask(web, script):
        out = []
        web.evalWithCallback(script, out.append)
        until(lambda: out)
        return out[0]

    bar = """(()=>{const r=[...document.querySelectorAll('#ward-round rect')];const at=[];let n=0;
    for(const x of r){const c=x.getAttribute('class');if(['cleared','to-play','before','tried','missed'].includes(c))n++;
    if(c=='ring')at.push([n,x.getAttribute('stroke'),x.hasAttribute('stroke-dasharray')])}
    const middle=e=>{const b=e.getBoundingClientRect();return b.left+b.width/2},days=r.filter(x=>['cleared','to-play','before','tried','missed'].includes(x.getAttribute('class')));
    const signs=[...document.querySelectorAll('#ward-round path[class]')].map(s=>[days.findIndex(d=>Math.abs(middle(d)-middle(s))<1)+1,s.getAttribute('class')]);
    const board=document.querySelector('#ward-round rect').getBoundingClientRect().bottom,clear=[...document.querySelectorAll('#ward-round path[class]')].every(s=>s.getBoundingClientRect().top>board);
    return {states:r.map(x=>x.getAttribute('class')).filter(c=>['cleared','to-play','before','tried','missed'].includes(c)),rings:at,signs,clear}})()"""
    badges = """({shown:[...document.querySelectorAll('.badges > *')].map(b=>b.src?[b.src.split('/').pop(),+b.style.opacity,b.naturalWidth>0]:null),
    text:document.body.innerText,over:document.documentElement.scrollWidth>innerWidth,
    up:Math.abs(document.querySelector('.badges').children[1].getBoundingClientRect().height/47%1)<.01})"""

    def show(name, level, cleared, start=60, leave=()):
        """a fortnight, counting from its first Monday"""
        record.start = now - timedelta(start)
        record.leave = list(leave)
        record.cleared = {first + timedelta(i) for i in cleared}
        record.moves = [(first, level, first)] if level else []
        counts = day_records.cards_per_day(col, now - timedelta(60))
        race = career.race(record.story(), record.leave, now, counts)
        mw.deckBrowser.refresh()
        QTest.qWait(900)
        seen = ask(mw.web, bar)
        check(
            seen["states"]
            == ["cleared"] * race.cleared
            + ["to-play"] * race.to_play
            + ["before"] * race.before
            + ["tried"] * race.tried
            + ["missed"] * (race.missed - race.tried)
            and len(seen["states"]) == 14,
            f"{name}: green from the left, red from the right",
        )
        rings = [[career.NEEDED[level], "var(--wr-stay)", True]] if level else []
        if level < career.TOP:
            rings.append([career.NEEDED[level + 1], "var(--wr-up)", False])
        check(seen["rings"] == rings, f"{name}: rings {seen['rings']}")
        signs = [[r[0], "stay" if r[2] else "up"] for r in rings]
        if level:
            signs.insert(0, [career.NEEDED[level] - 1, "down"])
        check(seen["signs"] == signs and seen["clear"], f"{name}: symbols {seen['signs']}")
        screenshot(f"race_{name}")
        got = []

        def look():
            window = mw.app.activeModalWidget()
            QTest.qWait(900)
            got.append(ask(window.web, badges))
            window.grab().save(f"{OUTPUT}/career_{name}.png")
            window.reject()

        QTimer.singleShot(300, look)
        career_window.career_so_far(ward.chart)
        note(name, race.cleared, race.to_play, race.missed, race.before, got)
        check(got and not got[0]["over"], f"{name}: the window fits")
        return race, got[0]

    so_far = 7 + now.weekday()
    race, seen = show("registrar", 3, [i for i in range(so_far) if i != 2])
    check(
        [b and b[0] for b in seen["shown"]] == ["card2.png", "card3.png", None]
        and seen["shown"][1][1] == 1
        and all(b[2] for b in seen["shown"][:2])
        and "REGISTRAR" in seen["text"].upper(),
        "two badges, and one not reached yet",
    )
    race, seen = show("dropping", 2, [])
    check(
        race.near_drop(2) == 1 and seen["shown"][0][1] == 1, "the drop badge is solid at the ring"
    )
    race, seen = show("student", 0, [so_far - 1], start=now.weekday() + 3)
    check(seen["shown"][0] is None and race.before, "no grade below Med Student")
    dark(True)
    race, seen = show("consultant", 4, range(so_far + 1))
    check(seen["shown"][2] is None, "no grade above Consultant")
    race, seen = show("leave", 1, range(4), leave=[(now, now + timedelta(3))])
    check("on leave until" in seen["text"].lower(), "leave is mentioned")
    dark(False)
    # the ring is reached on exactly the day the grade can't be kept
    for level in range(1, 5):
        for gone in range(15):
            days = [(now, career.MISSED if i < gone else career.AHEAD) for i in range(14)]
            near = career.Race(days, monday).near_drop(level)
            if (near == 1) != (14 - gone < career.NEEDED[level]):
                check(False, f"grade {level} with {gone} missed")
    check(not faults(), "no fault")


def scenario_tried():
    """days studied but not cleared are yellow, darker for more cards"""
    col = mw.col
    record = ward.chart.record
    now = day_records.today(col)
    deck(0, 3, 2)
    past(col, [(b, 100, 100, 1, 10) for b in range(8, 20)])
    past(col, [(2, 20, 20, 1, 10), (3, 100, 100, 1, 10), (4, 300, 300, 1, 10)], 2 * 10**6)
    past(col, [(5, 9, 0, 1, 10)], 3 * 10**6)  # nothing right
    record.start = now - timedelta(10)
    record.cleared = {now - timedelta(1)}
    record.save()
    before = career.race(record.story(), record.leave, now).missed

    def fills(text):
        found = {}
        for day, note_, fill in re.findall(
            r"<title>([^<:]*): ([^<]*)</title>.*?<rect [^>]*?fill=\"var\(--wr-([a-z-]+)\)\"", text
        ):
            found[day] = (fill, note_)
        return found

    chart = fills(ward.chart.panel(0))
    window = fills(career_window.career_page(ward.chart.news, []))
    for back, fill, words in (
        (1, "few", "no cards done, day cleared"),
        (2, "tried-few", "20 cards done, not cleared"),
        (3, "tried-some", "100 cards done, not cleared"),
        (4, "tried-many", "300 cards done, not cleared"),
        (5, "missed", "no cards done, not cleared"),
        (6, "missed", "no cards done, not cleared"),
        (15, "some", "100 cards done. From before"),
    ):
        got = chart.get(chart_module.label(now - timedelta(back)), ("", ""))
        check(got[0] == fill and got[1].startswith(words), f"{back} days ago: {got}")
    race = career.race(
        record.story(), record.leave, now, day_records.cards_per_day(col, record.start)
    )
    counted = range(2, min(10, 7 + now.weekday()) + 1)  # the days back that Monday counts
    missed, studied = len(counted), len({2, 3, 4, 8, 9, 10} & set(counted))
    nothing = missed - studied
    check(race.tried == studied and race.missed == missed, f"missed days that were tried: {race}")
    drawn = re.findall(r'class="(cleared|to-play|before|tried|missed)" x', ward.chart.panel(0))
    check(
        drawn[-missed:] == ["tried"] * studied + ["missed"] * nothing and drawn[0] == "cleared",
        f"red from the right-hand end, then yellow: {drawn}",
    )
    three, five = (window[chart_module.label(now - timedelta(b))] for b in (3, 5))
    check(three == ("tried-some", "missed, but you did 100 cards"), f"career window: {three}")
    check(five == ("missed", "missed"), f"career window, nothing right: {five}")
    check(before == missed and record.level == 0, f"the race still counts them as missed: {before}")
    mw.moveToState("deckBrowser")
    mw.deckBrowser.refresh()
    QTest.qWait(900)
    screenshot("light")
    dark(True)
    screenshot("dark")
    check(not faults(), "no fault")


def scenario_dark():
    """dark mode switched on while the deck screen is up: colours must be the ones we chose"""
    col = mw.col
    deck(0, 3, 2)
    past(col, [(b, 60, 57, 1, 10) for b in range(1, 60)])
    mw.moveToState("deckBrowser")
    QTest.qWait(900)
    dark(True)
    QTest.qWait(500)
    screenshot("live")

    def seen():
        o = []
        mw.web.evalWithCallback(
            "(()=>{const r=document.querySelector('.monitor rect:nth-of-type(2)');r.scrollIntoView({block:'center'});const b=r.getBoundingClientRect(),d=getComputedStyle(r);return [b.left+8,b.bottom-8,d.colorScheme,d.fill,getComputedStyle(document.documentElement).colorScheme,document.documentElement.className]})()",
            o.append,
        )
        until(lambda: o)
        QTest.qWait(300)
        x, y = o[0][:2]
        im = mw.web.grab().toImage()
        im.save(OUTPUT + "/seen.png")
        k = im.devicePixelRatio()
        note(o[0], im.pixelColor(int(x * k), int(y * k)).name())
        return im.pixelColor(int(x * k), int(y * k)).lightness()

    check(seen() < 60, "monitor stays dark when switched live")
    mw.deckBrowser.refresh()
    QTest.qWait(1000)
    check(seen() < 60, "and after a redraw")
    screenshot("redrawn")

    def forced_dark():
        return mw.web.page().settings().testAttribute(QWebEngineSettings.WebAttribute.ForceDarkMode)

    def forced_dark_below():
        return (
            mw.bottomWeb.page()
            .settings()
            .testAttribute(QWebEngineSettings.WebAttribute.ForceDarkMode)
        )

    check(not forced_dark(), "off on the deck screen")
    mw.moveToState("overview")
    check(forced_dark() == forced_dark_below(), f"put back for cards ({forced_dark()})")
    mw.moveToState("deckBrowser")
    QTest.qWait(600)
    check(not forced_dark(), "off again")
    dark(False)
    mw.deckBrowser.refresh()
    QTest.qWait(800)
    check(seen() < 60, "and back in light")
    screenshot("light")
    mw.moveToState("overview")
    check(not forced_dark(), "not left on in light")
    check(not faults(), "no fault")


def scenario_day():
    """one deck cleared isn't the day; the chart shows what's coming"""
    col = mw.col
    chart = ward.chart
    record = chart.record
    now = day_records.today(col)
    did, ids = deck(0, 12, 2, "A")
    other, oids = deck(0, 6, 2, "B")
    # settings left behind by 1.1.0
    col.set_config(
        day_records.KEY,
        {
            "start": (now - timedelta(3)).isoformat(),
            "cleared": day_records.to_runs({now - timedelta(2)}),
            "left_out": [],
            "goal": 500,
            "goal_from": (now - timedelta(3)).isoformat(),
        },
    )
    record.load()
    check(
        record.cleared == {now - timedelta(2)} and "goal" not in col.get_config(day_records.KEY),
        "days ticked under a number goal stay, the number goes",
    )
    begin(did)
    play()
    QTest.qWait(1200)
    sheet = ward.handover
    note(sheet.board.summary)
    check(
        ("Still due elsewhere", "6 cards") in sheet.board.summary.rows
        and now not in record.cleared,
        "one deck cleared: ward clear, day not ticked",
    )
    screenshot("1_one_deck")
    begin(other)
    play()
    QTest.qWait(1200)
    note(sheet.board.summary)
    check(
        ("Today", "Day cleared") in sheet.board.summary.rows and now in record.cleared,
        "every deck cleared: day ticked",
    )
    screenshot("2_all")
    col.sched.set_due_date(oids[:3], "0")
    begin(other)
    play(2)
    check(now in record.cleared, "more turning up later takes nothing back")
    play()
    extra, _ = deck(0, 2, 2, "A::More")
    col.sched.set_due_date(oids[3:5], "0")
    begin(extra)
    play()
    QTest.qWait(1200)
    note(sheet.board.summary)
    check(
        ("Today", "Day cleared") in sheet.board.summary.rows
        and not any("elsewhere" in a for a, _ in sheet.board.summary.rows),
        "still reads as cleared",
    )
    # what is coming
    col.db.execute("update cards set queue=2,type=2,due=? where id=?", col.sched.today + 1, ids[0])
    base = day_records.cards_coming(col, now + timedelta(76))
    far, fids = deck(0, 60, 2, "Far")
    for a, b, d in ((0, 40, 3), (40, 50, 20), (50, 52, 69), (52, 60, 300)):
        col.sched.set_due_date(fids[a:b], str(d))
    col.sched.suspend_cards(fids[38:40])
    f = col.sched.get_or_create_filtered_deck(0)
    f.name = "Cram"
    f.config.search_terms[0].search = "cid:" + ",".join(map(str, fids[:5]))
    del f.config.search_terms[1:]
    o = col.sched.add_or_update_filtered_deck(f)
    m = day_records.cards_coming(col, now + timedelta(76))
    note(base, m)
    check(
        {d: n - base.get(d, 0) for d, n in m.items() if n != base.get(d, 0)}
        == {now + timedelta(3): 38, now + timedelta(20): 10, now + timedelta(69): 2}
        and max(m) <= now + timedelta(76)
        and min(m) > now,
        "counts what is scheduled, not suspended cards, and cards in a filtered deck by their own date",
    )
    check(
        sum(m.values())
        == col.db.scalar(
            "select count() from cards where queue in (2,3) and (case when odue then odue else due end) between ? and ?",
            col.sched.today + 1,
            col.sched.today + 76,
        ),
        "matches the collection",
    )
    record.leave = [(now + timedelta(15), now + timedelta(25))]
    mw.moveToState("deckBrowser")
    QTest.qWait(1000)
    screenshot("3_coming")
    o = []
    mw.web.evalWithCallback(
        "[[...document.querySelectorAll('#ward-round title')].map(t=>t.textContent).filter(t=>/review/.test(t)),document.querySelectorAll('.coming').length]",
        o.append,
    )
    until(lambda: o)
    tips, dots = o[0]
    note(tips[:4], len(tips), dots)
    ahead = 7 * chosen.ahead + 6 - now.weekday()
    shown = [d for d in m if d <= now + timedelta(ahead)]
    check(
        len(tips) == ahead and dots == len(shown),
        "one square for every day ahead, one dot for each with reviews",
    )
    check(
        any(f"{m[now + timedelta(3)]} reviews due so far" in t for t in tips)
        and any("10 reviews due so far, on leave" in t for t in tips),
        "tooltips",
    )
    check(not faults(), "no fault")


opening = []  # what happened as Anki opened, when it opens slowly


def open_slowly():
    """as on a Mac, where Anki draws the deck screen before it says the profile is open"""
    show = mw.show
    gui_hooks.deck_browser_will_render_content.append(lambda *_: opening.append("drawn"))
    gui_hooks.profile_did_open.append(lambda: opening.append("open"))
    mw.show = lambda: (show(), QTest.qWait(700))


def scenario_open():
    """everything is on the deck screen as soon as Anki opens, without clicking anything"""
    if opening:
        note(opening)
        check(opening[:2] == ["drawn", "open"], "the deck screen was drawn first")
    p = page()
    note(p)
    QTest.qWait(600)
    screenshot("1_open")
    check(p and "BEST STREAK" in p["text"].upper() and p["under"], "chart and monitor are there")
    check(p and p["w"] > 300, "and have a width")
    record = ward.chart.record
    did, _ = deck(0, 2, 2)
    begin(did)
    while mw.state == "review":
        answer(4)
    n = len(record.cleared)
    mw._unloadCollection()
    mw.loadCollection()
    QTest.qWait(1000)
    p = page()
    check(
        p
        and ward.chart.record is not record
        and ward.chart.record.col is mw.col
        and len(ward.chart.record.cleared) == n == 1,
        "and after the collection is loaded again, as when a backup is imported",
    )
    check(not faults(), "no fault")
    note(faults())


# How another add-on can lay out the deck screen: rows, with everything but the
# decks as wide as the window
ROWS_JS = """(() => {
    const css = document.createElement("style");
    css.textContent = `body > center { display: flex; flex-wrap: wrap; justify-content: center }
        body.rows > center > * { flex: 0 0 100% }
        body.rows > center > table { flex: 0 1 auto }
        body.rows > center > br { display: none }`;
    document.head.append(css);
    document.body.classList.add("rows");
})()"""


def scenario_width():
    """as wide as the deck list, or the share of the window that was picked"""

    def look(name, rows=False):
        mw.deckBrowser.refresh()
        QTest.qWait(900)
        if rows:
            mw.web.eval(ROWS_JS)
            QTest.qWait(300)
        screenshot(name)
        return page()

    deck(3, 6, 2)
    p = look("1_short")
    check(p and p["w"] < 530 and max(p["edges"]) < 1, "as wide as a narrow deck list")
    mw.col.decks.id("Heart failure with a preserved ejection fraction and its management")
    p = look("2_wider")
    usual = p["w"]
    check(usual > 600 and max(p["edges"]) < 1, "and as a wider one")
    p = look("3_rows", rows=True)
    check(
        p["w"] == usual and max(p["edges"]) < 1 and p["below"],
        "also when another add-on lays the page out in rows",
    )

    room = 1280 - 2 * 16  # without the page's margins
    for share in (50, 70, 100):
        ward.change(width=share)
        for rows in (False, True):
            p = look(f"4_{share}{'_rows' * rows}", rows)
            # a scroll bar can take up to 20 pixels of it
            check(
                share * (room - 20) / 100 - 1 <= p["w"] <= share * room / 100 + 1 and p["mid"],
                f"{share}% of the window{', in rows' * rows}",
            )
    ward.change(width=0)
    p = look("5_back")
    check(p["w"] == usual, "and back to the deck list's width")
    chosen.read({"width": 55})
    check(chosen.width == 0, "a width that isn't offered is the usual one")
    check(not faults(), "no fault")


def scenario_perf():
    col = mw.col
    now = day_records.today(col)
    base = int(time.time() * 1000) - 181 * 86400000
    step = 181 * 86400000 // 100000
    col.db.executemany(
        "insert into revlog values (?,?,-1,3,5,5,2500,4000,1)",
        [(base + i * step, i % 30000) for i in range(100000)],
    )
    col.db.executemany(
        "insert into cards values (?,?,1,0,0,-1,2,2,?,5,2500,3,0,0,0,0,0,'')",
        [(i + 1, i + 1, 5000 + i) for i in range(30000)],
    )
    for _ in range(3):
        t = time.perf_counter()
        day_records.cards_per_day(col, now - timedelta(182))
        a = time.perf_counter()
        day_records.due_left(col, [])
        note("100k answers ms", (a - t) * 1000, "30k cards ms", (time.perf_counter() - a) * 1000)

        t = time.perf_counter()
        recall_module.recall_between(col, now - timedelta(29), now + timedelta(1))
        halfway = time.perf_counter()
        chosen.one_ward = True
        rounds.current_round(col, (1, 1, 1), set(), {}, ward.shared_decks())
        note("shared round over 30k cards ms", (time.perf_counter() - halfway) * 1000)
        a = time.perf_counter()
        rounds.admitted_yesterday(col, {1}, col.sched.day_cutoff)
        b = time.perf_counter()
        ward.chart.record.start = now - timedelta(3650)
        ward.chart.record.story()
        note(
            "recall ms",
            (a - t) * 1000,
            "admitted ms",
            (b - a) * 1000,
            "10 years of days ms",
            (time.perf_counter() - b) * 1000,
        )
    col.db.execute("delete from cards")


scenario_open_slow = scenario_open
