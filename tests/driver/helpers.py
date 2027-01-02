"""What the scenarios share: decks to review, answering cards, and checking."""

import os
import time
import traceback
from collections import namedtuple
from datetime import datetime, timedelta
from pathlib import Path

from aqt import mw
from aqt.operations.scheduling import unsuspend_cards
from aqt.qt import QTimer
from aqt.theme import Theme
from PyQt6.QtTest import QTest

import ward_round.days as day_records
import ward_round.settings as settings_module
from ward_round import ward

OUTPUT = os.environ["WARD_ROUND_OUTPUT"]
LOG = open(Path(OUTPUT) / "log.txt", "w", encoding="utf-8")

Progress = namedtuple("Progress", "passed total done bed beds ed_beds over")


def note(*words):
    print(*words, file=LOG, flush=True)


def screenshot(name):
    mw.screen().grabWindow(0).save(f"{OUTPUT}/{name}.png")


def snapshot():
    """what the ward is showing right now"""
    strip = ward.strip
    now = strip and strip.round
    return {
        "visible": bool(strip and strip.isVisible()),
        "round": now and Progress(*(getattr(now, name) for name in Progress._fields)),
        "bubble": strip and strip.bubble,
        "healed": strip and strip.healed,
        "doctor": strip and strip._doctor,
        "state": mw.state,
        "error": ward.error,
    }


def check(passed, what):
    note("ok  " if passed else "FAIL", what)


def deck(new, due, mix, name="Medicine"):
    """add new and due cards to a deck; mix is Anki's number for the new/review order"""
    col = mw.col
    did = col.decks.id(name)
    col.decks.select(did)
    conf = col.decks.config_dict_for_deck_id(did)
    conf["newMix"] = mix
    conf["new"]["perDay"] = 9999
    conf["rev"]["perDay"] = 9999
    col.decks.update_config(conf)
    notetype = col.models.by_name("Basic")
    notetype["css"] = (
        ".card{font:28px arial;text-align:center;color:black;background:white}.nightMode.card{color:#eee;background:#2c2c2c}"
    )
    col.models.update_dict(notetype)
    questions = [
        "Pericarditis ECG changes",
        "Classic murmur of aortic stenosis",
        "Bitemporal hemianopia: lesion site",
        "Beck’s triad",
    ]
    ids = []
    for i in range(new + due):
        new_note = col.new_note(notetype)
        new_note["Front"] = questions[i % 4]
        new_note["Back"] = "Saddle-shaped ST elevation with PR depression"
        col.add_note(new_note, did)
        ids.append(new_note.cards()[0].id)
    if due:
        col.sched.set_due_date(ids[:due], "0")
    return did, ids


def until(done, seconds=6):
    """wait for something to come true, but not for ever"""
    began = time.time()
    while not done() and time.time() - began < seconds:
        QTest.qWait(50)


def answer(ease):
    reviewer = mw.reviewer
    if reviewer.state == "question":
        reviewer._showAnswer()
    began = time.time()
    answered = len(reviewer._answeredIds)
    reviewer._answerCard(ease)
    while len(reviewer._answeredIds) == answered and time.time() - began < 5:
        QTest.qWait(5)
    QTest.qWait(30)


def begin(did):
    """open a deck and start reviewing it"""
    QTest.qWait(700)
    mw.col.decks.select(did)
    mw.moveToState("overview")
    QTest.qWait(200)
    mw.moveToState("review")
    QTest.qWait(500)


def faults():
    """the parts of the add-on that have stopped"""
    return [part.error for part in (ward, ward.chart, ward.monitor, ward.handover) if part.error]


def dark(on):
    mw.set_theme(Theme.DARK if on else Theme.LIGHT)
    QTest.qWait(700)


def page():
    """the deck screen's text and layout, read back from the page"""
    out = []
    mw.web.evalWithCallback(
        """(()=>{const p=document.querySelector('#ward-round');if(!p)return null;const t=[...document.querySelectorAll('table')].pop().getBoundingClientRect(),b=p.getBoundingClientRect(),m=p.querySelector('.monitor'),s=p.querySelector('svg').getBoundingClientRect();
    return {text:p.innerText+' '+[...p.querySelectorAll('text')].map(x=>x.textContent).join('|'),below:b.top>=t.bottom,mid:Math.abs(b.left+b.right-document.documentElement.clientWidth)<3,w:b.width,edges:[...p.querySelectorAll('svg')].map(v=>{const q=v.getBoundingClientRect();return Math.abs(q.left-t.left)+Math.abs(q.right-t.right)}),wide:document.documentElement.scrollWidth-document.documentElement.clientWidth,under:m?m.getBoundingClientRect().top>=s.bottom:null,font:document.fonts.check("22px 'Ward Round'"),imgs:[...p.querySelectorAll('image')].map(x=>x.getAttribute('href').split('/').pop())}})()""",
        out.append,
    )
    until(lambda: out)
    return out[0]


def on_page(script):
    """what a script finds in Anki's page"""
    out = []
    mw.web.evalWithCallback(script, out.append)
    until(lambda: out)
    return out[0] if out else None


def sheet_on_page():
    """where the handover sheet is in Anki's finished page, or None"""
    return on_page(
        """(()=>{const s=document.querySelector('#ward-round-sheet'),m=document.querySelector('.congrats');if(!s)return null;
    const b=s.getBoundingClientRect(),c=m?.getBoundingClientRect();return {...s.dataset,top:b.top,bottom:b.bottom,w:b.width,h:b.height,
    message:c?.bottom,says:m?.innerText.trim().slice(0,40),sheets:document.querySelectorAll('#ward-round-sheet').length,
    words:s.querySelector('img').alt,loaded:[...s.querySelectorAll('img')].every(i=>i.naturalWidth>0),
    bobbing:document.getAnimations().some(a=>a.effect.getTiming().iterations===Infinity),
    wide:document.documentElement.scrollWidth-document.documentElement.clientWidth}})()"""
    )


def past(col, spec, start_id=10**6):
    """(days ago, cards, right, type, lastIvl) rows put straight into the review log"""
    now = day_records.today(col)
    rows = []
    k = 0
    for back, cards, right, typ, ivl in spec:
        d = now - timedelta(back)
        t = int(datetime(d.year, d.month, d.day, 12).timestamp() * 1000)
        for i in range(cards):
            k += 1
            rows.append((t + k, start_id + k, -1, 3 if i < right else 1, 5, ivl, 2500, 4000, typ))
    col.db.executemany("insert into revlog values (?,?,?,?,?,?,?,?,?)", rows)
    return rows


def kinds():
    """a letter for each bed: E for ED, w for the ward"""
    return "".join("E" if in_ed else "w" for in_ed in ward.strip.round.ed)


def options(did, name, **kw):
    """give a deck its own options: mix is the new/review order, steps the learning steps"""
    col = mw.col
    d = col.decks.add_config_returning_id(name)
    conf = col.decks.get_config(d)
    conf["new"]["perDay"] = conf["rev"]["perDay"] = 9999
    conf["newMix"] = kw.get("mix", 2)
    conf["new"]["delays"] = kw.get("steps", [1, 10])
    col.decks.update_config(conf)
    g = col.decks.get(did)
    g["conf"] = d
    col.decks.save(g)


def play(n=999, ease=3, again=()):
    """answer n cards; what the doctor has seen must never change or go backwards"""
    bad = []
    k = 0
    stuck = 0
    while mw.state == "review" and k < n and k < 200:
        a = ward.strip.round
        ka = kinds()
        answer(1 if k in again else ease)
        b = ward.strip.round
        kb = kinds()
        k += 1
        if b.done < a.done or b.total != a.total or kb != ka:
            bad.append((k, (a.done, a.total, ka), (b.done, b.total, kb)))
        if not b.over and k - 1 not in again and b.done == a.done:
            stuck += 1
    return k, stuck, bad


def suspended(did, n):
    """add n new cards to a deck, suspended"""
    col = mw.col
    m = col.models.by_name("Basic")
    ids = []
    for i in range(n):
        x = col.new_note(m)
        x["Front"] = f"s{i}"
        x["Back"] = "b"
        col.add_note(x, did)
        ids.append(x.cards()[0].id)
    col.sched.suspend_cards(ids)
    return ids


def unsuspend(ids):
    unsuspend_cards(parent=mw, card_ids=ids).run_in_background()
    QTest.qWait(700)


def settings(then):
    """open the window for real, and use it from inside"""
    got = []

    def inside():
        w = mw.app.activeModalWidget()
        try:
            got.append(type(w) is settings_module.SettingsWindow)
            then(w)
        except Exception:
            note("FAIL crash", traceback.format_exc())
        if mw.app.activeModalWidget():
            mw.app.activeModalWidget().reject()

    QTimer.singleShot(600, inside)
    ward.fill_menu()
    [a for a in ward.menu.actions() if a.text() == "Settings..."][0].trigger()
    QTest.qWait(200)
    check(got == [True], "the window opened and closed")


def rows(w):
    """the choices on the open page of the settings window, by title"""
    p = w.pages.currentWidget()
    return {r.title: r for r in (p.rows.itemAt(i).widget() for i in range(p.rows.count()))}
