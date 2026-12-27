"""Beds that have been visited never change, whatever the deck does."""

import time

from aqt import mw
from PyQt6.QtTest import QTest

from ward_round import chosen, ward

from .helpers import (
    answer,
    begin,
    check,
    deck,
    faults,
    kinds,
    note,
    options,
    play,
    screenshot,
    snapshot,
    suspended,
    unsuspend,
)


def steady(label, eases, least=1):
    """answer to the end; beds and the ED split must not move"""
    a = snapshot()["round"]
    k = 0
    bad = []
    note(label, "start", a)
    while mw.state == "review" and k < 150:
        b = snapshot()["round"]
        answer(eases(k))
        r = snapshot()["round"]
        k += 1
        if r is None or r.total != a.total or r[4:6] != a[4:6] or r.done < b.done:
            bad.append((k, b, r))
    QTest.qWait(300)
    note(label, "end", k, snapshot()["round"], bad[:4])
    check(not bad and k >= least, label + ": beds and split stay put")


def beds(mixes):
    col = mw.col
    did, ids = deck(20, 0, 0, "Only")
    begin(did)
    steady("only learn", lambda k: 3)
    col.sched.set_due_date(ids[:12], "0")
    begin(did)
    steady("only rescheduled", lambda k: 1 if k == 2 else 3)
    for mix in mixes:
        # new cards learnt today, then set due again today, with more new ones
        did, ids = deck(20, 0, mix, f"Resched{mix}")
        begin(did)
        steady(f"mix{mix} learn", lambda k: 3)
        col.sched.set_due_date(ids[:12], "0")
        deck(6, 9, mix, f"Resched{mix}")
        begin(did)
        check(snapshot()["round"].total == 73, "20 learnt, 12 of them due again, 6 new and 9 due")
        steady(f"mix{mix} reviews again", lambda k: 1 if k in (2, 9) else 3)
        # again, with nothing left to do today
        did, ids = deck(6, 24, mix, f"Nosteps{mix}")
        conf = col.decks.config_dict_for_deck_id(did)
        d = col.decks.add_config_returning_id(f"x{mix}")
        conf = col.decks.get_config(d)
        conf["newMix"] = mix
        conf["new"]["perDay"] = conf["rev"]["perDay"] = 999
        conf["lapse"]["delays"] = []
        col.decks.update_config(conf)
        g = col.decks.get(did)
        g["conf"] = d
        col.decks.save(g)
        begin(did)
        steady(f"mix{mix} no relearning steps", lambda k: 1 if k % 4 == 1 else 3)
        # limits, long steps and siblings
        did, ids = deck(12, 30, mix, f"Limits{mix}")
        d = col.decks.add_config_returning_id(f"y{mix}")
        conf = col.decks.get_config(d)
        conf["newMix"] = mix
        conf["new"]["perDay"] = 10
        conf["rev"]["perDay"] = 20
        conf["lapse"]["delays"] = [2000]
        conf["new"]["bury"] = conf["rev"]["bury"] = True
        col.decks.update_config(conf)
        g = col.decks.get(did)
        g["conf"] = d
        col.decks.save(g)
        begin(did)
        steady(f"mix{mix} limits", lambda k: 1 if k % 5 == 1 else 3)
        did = col.decks.id(f"Sib{mix}")
        col.decks.select(did)
        g = col.decks.get(did)
        g["conf"] = d
        col.decks.save(g)
        m = col.models.by_name("Basic (and reversed card)")
        cs = []
        for i in range(12):
            n = col.new_note(m)
            n["Front"] = f"a{i}"
            n["Back"] = "b"
            col.add_note(n, did)
            cs.append([x.id for x in n.cards()])
        col.sched.set_due_date([x[0] for x in cs[:5]] + [x[1] for x in cs[3:6]], "0")
        begin(did)
        steady(f"mix{mix} siblings", lambda k: 1 if k == 1 else 3)
    col.set_config("fsrs", True)
    did, ids = deck(10, 15, 2, "Fsrs")
    begin(did)
    steady("fsrs", lambda k: 1 if k in (3, 14) else 3)
    check(ward.error is None, "no fault")


def scenario_beds0():
    beds((0,))


def scenario_beds1():
    beds((1,))


def scenario_beds2():
    beds((2,))


def grow(mix):
    """reviews, then cards unsuspended halfway, then more after finishing"""
    col = mw.col
    did, ids = deck(0, 30, mix, "Kush")
    options(did, "k", mix=mix)
    new = suspended(did, 30)
    begin(did)
    note(kinds())
    check(kinds() == "wwwwww", "30 due: six on the ward")
    play(12)
    unsuspend(new[:10])
    QTest.qWait(400)
    r = ward.strip.round
    note("unsuspended at 12", kinds(), r.done, r.total, mw.reviewer._v3.counts())
    screenshot("1_unsuspended")
    check(
        r.total == 50 and r.done == 12 and len(kinds()) == 10,
        "ten new cards, two steps each: four more patients",
    )
    check(kinds()[:3] == "www", "patients already seen stay")
    if mix == 2:
        check(kinds() == "wwwEEEEwww", "a second ED for them, then back to the ward")
    k, stuck, bad = play(7)
    screenshot("2_second_ed")
    k2, s2, b2 = play(again=(3,))
    note(k, k2, stuck + s2, bad + b2)
    check(not bad + b2, "beds hold to the end")
    check(stuck + s2 <= 1, "every right answer moves the round on")
    QTest.qWait(1300)
    sheet = ward.handover.sheet
    check(sheet and sheet.isVisible() and ward.strip.round.over, "finished")
    note(sheet.summary)
    before = kinds()
    check(bool(col.undo_status().undo), "undo history kept")
    # the afternoon
    unsuspend(new[10:])
    QTest.qWait(600)
    check(not sheet.isVisible(), "sheet goes once there is more to do")
    screenshot("3_more")
    begin(did)
    r = ward.strip.round
    note("afternoon", kinds(), r.done, r.total)
    check(
        kinds().startswith(before) and r.total == 90 and r.done == 50,
        "afternoon adds to the same day",
    )
    check(set(kinds()[10:]) == {"E"}, "new cards arrive through ED")
    k, stuck, bad = play(6)
    screenshot("4_afternoon")
    ward.begun.clear()
    mw.moveToState("overview")
    mw.moveToState("review")
    QTest.qWait(400)
    note("after a restart", kinds())
    check(set(kinds()[10:]) == {"E"} and kinds()[:3] == "www", "the same after closing Anki")
    k2, s2, b2 = play()
    note(k, k2, stuck + s2, bad + b2)
    check(not bad + b2 and stuck + s2 == 0, "beds hold and every answer counts")
    QTest.qWait(500)
    note(ward.handover.sheet.summary)
    check(ward.strip.round.over, "done again")
    check(not faults(), "no fault")


def scenario_grow0():
    grow(0)


def scenario_grow1():
    grow(1)


def scenario_grow2():
    grow(2)


def scenario_learn():
    """learning cards count, whatever the steps and buttons, and across decks"""
    col = mw.col
    for name, steps, n in (
        ("none", [], 10),
        ("one", [10], 10),
        ("two", [1, 10], 20),
        ("three", [1, 5, 10], 30),
        ("long", [1, 10, 1440], 20),
    ):
        did, _ = deck(10, 0, 2, "S" + name)
        options(did, name, steps=steps)
        begin(did)
        r = ward.strip.round
        check(r.total == n and set(kinds()) == {"E"}, f"steps {steps}: {n} points")
        k, stuck, bad = play(again=(4,))
        note(name, k, stuck, bad)
        check(not bad and stuck == 0, f"steps {steps}: steady")
        QTest.qWait(200)
    did, _ = deck(10, 10, 2, "Easy")
    options(did, "e")
    begin(did)
    check(kinds() == "EEEEww", "ED holds the learning cards")
    seen, steady, k = 0, True, 0
    while mw.state == "review" and k < 100:
        before, beds = ward.strip.round, kinds()
        answer(4)
        after, k = ward.strip.round, k + 1
        visited = before.done // chosen.pace
        steady &= after.done >= before.done and kinds()[:visited] == beds[:visited]
        steady &= after.over or after.done == before.done + 1
        seen = max(seen, before.total - after.total)
    check(k == 20 and seen, "Easy finishes a card at once, and shortens the ward")
    check(steady, "one point for each Easy, and visited beds hold")
    did, _ = deck(6, 6, 2, "Hard")
    options(did, "h")
    begin(did)
    bad = []
    for _i in range(8):
        bad += play(1, 2)[2]
    bad += play()[2]
    note(bad)
    check(not bad and ward.strip.round.over, "Hard waits, beds hold")
    # left in learning from yesterday
    did, ids = deck(0, 10, 2, "Left")
    options(did, "l")
    n = col.new_note(col.models.by_name("Basic"))
    col.db.execute(
        f"update cards set type=1,queue=1,due=?,left=1001 where id in ({ids[0]},{ids[1]})",
        int(time.time()) - 60,
    )
    begin(did)
    r = ward.strip.round
    note(r)
    k, s, bad = play()
    check(not bad and "E" not in kinds(), "cards already in learning stay on the ward")
    # several decks, then the deck above them
    a, _ = deck(5, 5, 2, "Top::A")
    b, _ = deck(5, 5, 2, "Top::B")
    top = col.decks.id("Top")
    options(top, "t", steps=[10])
    options(a, "t", steps=[10])
    options(b, "t", steps=[10])
    begin(a)
    play()
    QTest.qWait(300)
    begin(top)
    note(kinds(), ward.strip.round.done)
    check(
        kinds() == "EwEw" and ward.strip.round.done == 10,
        "the deck above carries on from its subdeck",
    )
    k, s, bad = play()
    check(not bad, "steady")
    check(not faults(), "no fault")


def scenario_inlearning():
    """cards already in learning count where the doctor is, and never put a ward or an ED behind or in front of them"""
    col = mw.col

    def left(cs, q=1):  # put cards into learning, as if left over from yesterday
        col.db.execute(
            f"update cards set type=1,queue={q},due=?,left=1001 where id in ({','.join(map(str, cs))})",
            col.sched.today if q == 3 else int(time.time()) - 60,
        )

    def walk(name, **kw):
        """answer to the end: nobody the doctor stands beside changes ward, and there's no way back"""
        bad = []
        k = 0
        while mw.state == "review" and k < 150:
            a = ward.strip.round
            ka = kinds()
            x = ward.strip._doctor_home()
            answer(1 if k in kw.get("again", ()) else 3)
            b = ward.strip.round
            kb = kinds()
            k += 1
            if ward.strip.bubble == "b_break":
                continue
            if (
                kb[: a.bed + 1] != ka[: a.bed + 1]
                or b.done < a.done
                or ward.strip._doctor_home() < x
            ):
                bad.append((k, a.done, ka, b.done, kb))
        note(name, k, kinds(), bad[:4])
        check(not bad and ward.strip.round.over, name + ": the doctor only goes on")
        return kinds()

    def go(name, new, due, learning, mix, q=1, **kw):
        did, ids = deck(new, due + learning, mix, name)
        options(did, name, mix=mix)
        left(ids[:learning], q)
        begin(did)
        start = kinds()
        note(name, start, mw.reviewer._v3.counts())
        end = walk(name, **kw)
        ward.begun.clear()
        return start, end

    s, e = go("Only new", 10, 0, 8, 2)
    check(set(s + e) == {"E"}, "learning and new cards: one ED all the way")
    s, e = go("New first", 10, 15, 6, 2)
    check(
        s.count("E") >= 5 and s.startswith("E") and s.endswith("w") and "wE" not in s + " " + e,
        "learning cards first: ED, then the ward, and no ward before it",
    )
    s, e = go("New last", 10, 15, 6, 1)
    check(
        s.startswith("w") and s.endswith("E") and "Ew" not in s + " " + e,
        "new cards last: the ward, then ED",
    )
    s, e = go("Mixed in", 4, 20, 6, 0)
    check(set(s + e) == {"w"}, "mixed: one ward")
    for mix in (2, 1, 0):
        s, e = go(f"From another day {mix}", 10, 15, 7, mix, q=3, again=(3, 8))
        check(len([1 for a, b in zip(e, e[1:]) if a != b]) <= 1, "at most one change of ward")
    s, e = go("Slips", 10, 15, 0, 1, again=(1, 4, 6, 14))
    check(s == e and "Ew" not in e, "cards that slip come back on the ward they are met in")
    # closing Anki halfway
    did, ids = deck(10, 6, 2, "Halfway")
    options(did, "Halfway")
    left(ids[:6])
    begin(did)
    a = kinds()
    [answer(3) for _ in range(7)]
    b = kinds()
    ward.begun.clear()
    mw.moveToState("overview")
    mw.moveToState("review")
    QTest.qWait(400)
    note(a, b, kinds())
    check(a == b == kinds() and set(a) == {"E"}, "the same after closing Anki")
    screenshot("1_halfway")
    check(not faults(), "no fault")


def scenario_pace():
    """no patient takes fewer cards than you chose, whatever is pressed"""
    col = mw.col

    def through(name, eases):
        """answer everything; how many cards each patient took"""
        taken, count, jumps = [], 0, []
        for k in range(200):
            if mw.state != "review":
                break
            before = ward.strip.round
            answer(eases[k % len(eases)])
            after = ward.strip.round
            count += 1
            if after.passed - before.passed > 1:
                jumps.append((k, before.passed, after.passed))
            if after.bed > before.bed and not after.over:
                taken.append(count)
                count = 0
        note(name, taken, "last", count, jumps, ward.strip.round)
        check(not jumps, f"{name}: a card is never worth more than one: {jumps[:3]}")
        check(taken and min(taken) >= chosen.pace, f"{name}: cards to a patient {taken}")
        check(mw.state != "review" and ward.strip.round.over, f"{name}: finishes")
        check(count, f"{name}: the last patient is seen")

    did, _ids = deck(23, 0, 2, "Easy")
    begin(did)
    through("easy", [4])
    did, _ids = deck(14, 12, 0, "Mixed")
    begin(did)
    through("mixed", [3, 4, 1, 3, 2, 4, 3])

    # a deck inside with one step, when the deck on top has two
    did, _ids = deck(0, 1, 2, "Top")
    options(did, "two steps", steps=[1, 10])
    inside, _ids = deck(24, 0, 2, "Top::Inside")
    options(inside, "one step", steps=[10])
    begin(did)
    through("inside", [3])

    # in learning since yesterday, with one step to go
    did, ids = deck(12, 0, 2, "Yesterday")
    col.db.execute(
        f"update cards set type=1, queue=1, left=1, due=? where id in ({','.join(map(str, ids))})",
        int(time.time()) - 60,
    )
    begin(did)
    check(ward.strip.round.total == 12, f"one card each to begin with: {ward.strip.round.total}")
    through("yesterday", [3])
    check(not faults(), "no fault")
