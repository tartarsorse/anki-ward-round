"""The status file for phone widgets, sent to a stand-in for GitHub."""

import json
import os
import threading
import time
import traceback
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from aqt import gui_hooks, mw
from aqt.qt import QTimer
from PyQt6.QtTest import QTest

import ward_round.days as day_records
import ward_round.phone as phone_module
from ward_round import chosen, ward, windows

from .helpers import (
    OUTPUT,
    answer,
    begin,
    check,
    dark,
    deck,
    faults,
    note,
    options,
    play,
    rows,
    settings,
    until,
)


def github(owner="sam"):
    """stands in for GitHub's gists, so nothing leaves this computer"""

    class Handler(BaseHTTPRequestHandler):
        def reply(self):
            server.seen.append(
                (
                    self.command,
                    self.path,
                    self.headers["Authorization"],
                    json.loads(self.rfile.read(int(self.headers["Content-Length"]))),
                )
            )
            time.sleep(server.slow)
            gist = self.path[7:]
            code = server.code or (404 if gist and gist not in server.made else 201)
            if code == 201 and not gist:
                gist = f"g{len(server.made) + 1}"
                server.made.append(gist)
            b = json.dumps({"id": gist, "owner": {"login": owner}} if code == 201 else {}).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        do_POST = do_PATCH = reply

        def log_message(self, *a):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.seen = []
    server.made = []
    server.code = 0
    server.slow = 0
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def scenario_phone():
    """the status file for phone widgets: what's in it, sending it, and the window"""
    os.environ["NO_PROXY"] = "127.0.0.1"

    col = mw.col
    phone = ward.phone
    record = ward.chart.record
    now = day_records.today(col)
    github_stub = github()
    phone_module.API = f"http://127.0.0.1:{github_stub.server_port}/gists"

    def status_now():
        return phone_module.status(col, record, ward.begun, ward.shared_decks())

    def round_now():
        return status_now()["round"]

    x = status_now()
    note(json.dumps(x))
    check(
        x["race"]["before"] + x["race"]["to_play"] == 14
        and x["race"]["to_play"] == 7 - now.weekday()
        and x["race"]["days"].index("today") == 7 + now.weekday(),
        "installed today: only this week to play",
    )
    check(x["race"]["weekdays"] == "MTWTFSS" * 2, "day letters from before it was installed")
    check(x["round"]["at"] is None and x["round"]["patients_total"] == 0, "nothing due")
    a, _ = deck(10, 15, 2, "A")
    options(a, "a", steps=[1, 10])
    b, _ = deck(0, 10, 2, "B::Sub")
    out, _ = deck(0, 50, 2, "Out")
    record.left_out = [out]
    col.decks.select(a)
    r = round_now()
    note(r)
    check(
        r
        == {
            "state": "not_started",
            "patients_total": 9,
            "patients_left": 9,
            "ed_total": 4,
            "ed_seen": 0,
            "ward_total": 5,
            "ward_seen": 0,
            "at": {"area": "ed", "number": 1, "of": 4},
        },
        "before starting: every deck that counts",
    )
    begin(a)

    def same():
        s = ward.strip.round
        r = round_now()
        ed = s.ed[s.bed]
        return (
            r["at"]
            == dict(
                area="ed" if ed else "ward",
                number=s.ed[: s.bed + 1].count(ed),
                of=s.ed.count(ed) + (0 if ed else 2),
            )
            and r["patients_left"] == r["patients_total"] - s.bed
            and r["state"] == ("in_progress" if s.passed else "not_started")
        )

    bad = []
    for i in range(30):
        if not same():
            bad.append((i, ward.strip.round, round_now()))
        if i == 14:
            check(round_now()["ed_seen"] > 0, "some of ED seen")
        answer(3)
    note(bad[:2])
    check(not bad, "matches the ward on screen after every answer")
    play()
    r = round_now()
    note(r)
    check(
        r["at"] == {"area": "ward", "number": 4, "of": 5} and r["patients_left"] == 2,
        "then the next deck",
    )
    check(not status_now()["day_cleared"], "day still to clear")
    ward.change(one_ward=True)
    r = round_now()
    note(r)
    check(r["patients_total"] == 9 and r["patients_left"] == 2, "one ward for all")
    ward.change(one_ward=False)
    begin(col.decks.id("B"))
    play()
    QTest.qWait(500)
    x = status_now()
    check(
        x["round"]["state"] == "done"
        and x["round"]["at"] is None
        and x["round"]["ward_seen"] == 5
        and x["day_cleared"]
        and x["race"]["cleared"] == 1
        and x["streak"] == 1,
        "all done",
    )
    # the fortnight and the grade
    monday = now - timedelta(now.weekday())
    first = monday - timedelta(7)
    record.start = now - timedelta(60)
    record.cleared = {first + timedelta(i) for i in range(7 + now.weekday()) if i != 2} | {now}
    record.moves = [(first, 2, first)]
    x = status_now()
    g = x["race"]
    note(g)
    check(
        len(g["days"]) == 14
        and g["cleared"] + g["missed"] + g["to_play"] + g["before"] == 14
        and g["missed"] == 1
        and g["to_play"] == 6 - now.weekday()
        and g["days"][2] == "missed"
        and g["days"][7 + now.weekday()] == "cleared",
        "14 days, today done",
    )
    check(
        (
            x["grade"],
            x["grade_name"],
            x["grade_below"],
            x["grade_above"],
            g["up_needs"],
            g["stay_needs"],
        )
        == (2, "Resident", "Intern", "Registrar", 11, 8),
        "grade",
    )
    check(
        g["settles_on"] == (monday + timedelta(7)).isoformat() and g["weekdays"] == "MTWTFSS" * 2,
        "settles on Monday, with day letters",
    )
    f = phone_module.career.forecast(record.story(), record.leave, 2, now)
    check(max(0, 8 - g["cleared"]) == f.to_stay, "agrees with the chart")
    record.leave = [(first, first + timedelta(3))]
    record.cleared -= {first + timedelta(i) for i in range(4)}
    g = status_now()["race"]
    note(g)
    check(
        g["cleared"] + g["missed"] + g["to_play"] == 14 and g["weekdays"] == "TFSSFSSMTWTFSS",
        "leave is stepped over",
    )
    record.leave = [
        (now + timedelta(20), now + timedelta(26)),
        (now - timedelta(9), now - timedelta(1)),
        (now - timedelta(2), now),
    ]
    x = status_now()
    check(
        x["leave"]
        == [
            {"first": str(now - timedelta(2)), "last": str(now)},
            {"first": str(now + timedelta(20)), "last": str(now + timedelta(26))},
        ]
        and x["race"]["on_leave"],
        "leave now and booked, but not what's over",
    )
    record.leave = []
    check(status_now()["leave"] == [], "no leave")
    for lv, lo, hi in ((0, None, "Intern"), (4, "Registrar", None)):
        record.moves = [(first, lv, first)]
        x = status_now()
        check((x["grade_below"], x["grade_above"]) == (lo, hi), f"ends of the ladder: {lv}")
    check(
        datetime.fromisoformat(x["synced_at"]).tzinfo
        and datetime.fromisoformat(x["day_ends_at"]).timestamp() == col.sched.day_cutoff,
        "times",
    )
    text = json.dumps(x)
    check(
        not any(w in text for w in ("Pericarditis", "Saddle", "Medicine", "Sub")),
        "no cards or deck names",
    )
    # off until it's set up
    check(not chosen.phone and not phone.ready, "off by default")
    gui_hooks.sync_did_finish()
    QTest.qWait(400)
    check(
        not github_stub.seen and not list(ward.chart.files.glob("phone-*")),
        "sends and saves nothing while off",
    )

    def window(then):
        def inside():
            w = mw.app.activeModalWidget()
            try:
                check(type(w) is windows.PhoneWindow, "window opens")
                then(w)
            except Exception:
                note("FAIL crash", traceback.format_exc())
            w.reject()

        QTimer.singleShot(400, inside)
        windows.PhoneWindow(ward).exec()

    def on(w):
        w.grab().save(OUTPUT + "/1_off.png")
        check(
            not w.send.isEnabled() and not w.stop.isEnabled() and not w.copy.isEnabled(),
            "needs a token",
        )
        github_stub.code = 401
        w.token.setText(" bad ")
        w.send.click()
        check(w.news.text() == "Sending..." and not w.send.isEnabled(), "sending")
        until(lambda: not phone.sending)
        check(
            "didn't accept" in w.news.text() and not chosen.phone and not github_stub.made,
            "a bad token turns nothing on",
        )
        w.grab().save(OUTPUT + "/2_bad.png")
        github_stub.code = 0
        w.token.setText("secret-token")
        w.send.click()
        until(lambda: not phone.sending)
        note(w.news.text(), w.address.text())
        check(
            chosen.phone
            and phone.ready
            and w.address.text() == "https://gist.githubusercontent.com/sam/g1/raw/ward-round.json"
            and "Last sent" in w.news.text(),
            "on, with an address",
        )
        w.copy.click()
        check(mw.app.clipboard().text() == w.address.text(), "copied")
        QTest.qWait(200)
        w.grab().save(OUTPUT + "/3_on.png")

    window(on)
    m, p, auth, body = github_stub.seen[-1]
    check(
        (m, p, auth, body["public"], list(body["files"]))
        == ("POST", "/gists", "Bearer secret-token", False, ["ward-round.json"]),
        "made as a secret gist",
    )
    check(
        "secret-token"
        not in json.dumps(body)
        + json.dumps(mw.addonManager.getConfig("ward_round"))
        + json.dumps(col.get_config(day_records.KEY))
        + "".join(f.read_text() for f in ward.chart.files.glob("*.json")),
        "the token is in no file or config",
    )
    n = len(github_stub.seen)
    gui_hooks.sync_did_finish()
    until(lambda: len(github_stub.seen) > n)
    check(
        github_stub.seen[-1][:2] == ("PATCH", "/gists/g1")
        and json.loads(github_stub.seen[-1][3]["files"]["ward-round.json"]["content"])["version"]
        == 1,
        "sent after a sync",
    )

    # booking leave, from the menu and then the settings, without waiting for a sync
    def last_sent():
        return json.loads(github_stub.seen[-1][3]["files"]["ward-round.json"]["content"])

    def book(act):
        QTimer.singleShot(400, lambda: act(mw.app.activeModalWidget()))

    n = len(github_stub.seen)
    book(lambda w: w.save())
    ward.ask_leave()
    until(lambda: len(github_stub.seen) > n)
    check(
        last_sent()["leave"] == [{"first": str(now), "last": str(now + timedelta(6))}]
        and last_sent()["race"]["on_leave"],
        "booked leave is sent at once",
    )

    def cancel(w):
        w.tabs[4].press()
        book(lambda leave_window: leave_window.end_leave())
        rows(w)["Leave"].press()

    n = len(github_stub.seen)
    settings(cancel)
    until(lambda: len(github_stub.seen) > n)
    check(last_sent()["leave"] == [] and not last_sent()["race"]["on_leave"], "and so is its end")
    # slow, refused or offline: nothing waits and nothing shows
    QTest.qWait(200)
    github_stub.slow = 1
    n = len(github_stub.seen)
    t = time.time()
    [phone.send_quietly() for _ in range(4)]
    took = time.time() - t
    note("four sends took", took)
    check(took < 0.5, "never waits")
    QTest.qWait(2600)
    check(len(github_stub.seen) == n + 2, "only the first and the newest go")
    github_stub.slow = 0
    github_stub.code = 500
    phone.send_quietly()
    until(lambda: phone.saved["problem"])
    check("500" in phone.saved["problem"] and phone.ready, "a fault is noted")
    github_stub.code = 0
    phone.send_quietly()
    until(lambda: not phone.saved["problem"])
    check(not phone.saved["problem"], "and clears")
    real = phone_module.API
    phone_module.API = "http://127.0.0.1:9/gists"
    phone.send_quietly()
    until(lambda: phone.saved["problem"])
    check(phone.saved["problem"] == "Couldn't reach GitHub" and not phone.error, "offline")
    phone_module.API = real
    github_stub.made.clear()
    phone.send_quietly()
    until(lambda: "allowed" in phone.saved["problem"])
    check(not github_stub.made, "never makes a new one by itself")
    window(
        lambda w: (
            w.send.click(),
            until(lambda: not phone.sending),
            check(
                len(github_stub.made) == 1 and not phone.saved["problem"],
                "sending by hand replaces a deleted one",
            ),
        )
    )
    # as Anki closes
    n = len(github_stub.seen)
    ward.chart.on_close()
    until(lambda: len(github_stub.seen) > n)
    check(len(github_stub.seen) == n + 1 and ward.chart.record is None, "sent on closing")
    gui_hooks.sync_did_finish()
    QTest.qWait(300)
    check(len(github_stub.seen) == n + 1, "a sync after that is left alone")
    ward.chart.on_open(col)
    settings(
        lambda w: (
            w.tabs[4].press(),
            QTest.qWait(300),
            check(rows(w)["Phone widgets"].value() == "On", "shown in the settings"),
            w.grab().save(OUTPUT + "/4_settings.png"),
        )
    )
    window(
        lambda w: (
            w.stop.click(),
            check(
                not chosen.phone
                and "token" not in phone.saved
                and phone.saved["address"] == w.address.text(),
                "off: token gone, address kept",
            ),
        )
    )
    n = len(github_stub.seen)
    gui_hooks.sync_did_finish()
    QTest.qWait(300)
    check(len(github_stub.seen) == n, "and nothing is sent")
    dark(True)
    check(status_now()["shift"] == "night", "night shift")
    dark(False)
    check(not faults() and not phone.error, "no fault")
