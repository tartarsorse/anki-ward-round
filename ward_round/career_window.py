"""Your career so far: the race between the next grade and the one below.

The ID card you'd drop to is on the left and the one you're chasing is on the
right. Each fades in as it gets closer.
"""

from __future__ import annotations

import html
from datetime import date

from aqt import mw
from aqt.qt import QDialog, QVBoxLayout, QWebEngineSettings
from aqt.webview import AnkiWebView

from . import career
from .career import GRADES, TOP, Race
from .chart import (
    RECALL_HOLDS,
    STYLE,
    draw_race,
    label,
    low_recall_before,
    plural,
    race_words,
    titled,
)
from .days import Record, cards_ever, cards_per_day, today
from .options import chosen
from .windows import nice

FAINTEST = 0.15  # a badge that's still a long way off

LOOK = """
<style>
html,body{margin:0!important}
#ward-round.career{box-sizing:border-box;width:auto;max-width:600px;margin:0 auto;padding:20px 28px 24px}
.career p,.career h2{margin:0;font-weight:normal}
.career .top{display:flex;justify-content:space-between;align-items:baseline;text-transform:uppercase}
.career h2{font-size:36px;line-height:1;color:var(--wr-strong)}
.career .badges{display:flex;justify-content:center;align-items:flex-end;gap:26px;margin:16px 0 8px}
.career .badges img{display:block;image-rendering:pixelated}
.career .none{box-sizing:border-box;width:90px;height:141px;border:3px dashed var(--wr-play);border-radius:6px;opacity:.6}
.career .counts{display:flex;justify-content:space-between;margin:10px 0 18px;text-transform:uppercase}
.career .cleared{color:var(--wr-some)}
.career .missed{color:var(--wr-missed-line)}
.career .tried{color:var(--wr-tried-line)}
.night-mode .career .tried,.nightMode .career .tried{color:var(--wr-tried-some)}
.night-mode .career .cleared,.nightMode .career .cleared{color:var(--wr-few)}
.career .when{margin-top:10px;font-size:20px;text-align:center}
.career .facts{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:20px 0 0}
.career .facts div{border:2px solid var(--wr-play);padding:8px 10px;font-size:18px}
.career .facts b{display:block;font-weight:normal;font-size:28px;line-height:1.1;color:var(--wr-strong)}
.career .past{display:flex;gap:28px;margin-top:20px;font-size:20px}
.career .past section{flex:1}
.career h3{margin:0 0 4px;font-size:22px;font-weight:normal;color:var(--wr-strong)}
.career .past p{display:flex;justify-content:space-between}
</style>"""


def career_so_far(record: Record) -> None:
    CareerWindow(record).exec()


class CareerWindow(QDialog):
    def __init__(self, record: Record) -> None:
        super().__init__(mw.app.activeWindow() or mw)
        self.setWindowTitle("Your career so far")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.web = AnkiWebView(self, title="ward round career")
        # see Chart.keep_colours
        settings = self.web.page().settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.ForceDarkMode, False)
        layout.addWidget(self.web)
        self.web.stdHtml(career_page(record), context=self)
        self.resize(600, min(700, mw.screen().availableGeometry().height() - 60))
        self.finished.connect(lambda _result: self.web.cleanup())


def career_page(record: Record) -> str:
    now = today(mw.col)
    story = record.story()
    level = record.level
    counts = cards_per_day(mw.col, now - 60 * career.ONE)
    race = career.race(story, record.leave, now, counts)
    tried = f'<span class="tried">{race.tried} part done</span>' if race.tried else ""
    cards = cards_ever(mw.col)
    package = mw.addonManager.addonFromModule(__name__)
    art = f"/_addons/{package}/art"
    return f"""{STYLE % {"art": art}}{LOOK}<div id="ward-round" class="career">
<div class="top"><h2>{GRADES[level]}</h2><span>{story.streak:,}-day streak</span></div>
{draw_badges(race, level, art)}
<svg viewBox="0 0 540 48" role="img" aria-label="{race_words(race, level)}">
{draw_race(race, level, -1, 25, 540 / 13.93, 20, 3)}</svg>
<div class="counts"><span class="cleared">{race.cleared} cleared</span>
<span>{race.to_play} to play</span>{tried}<span class="missed">{race.missed - race.tried} missed</span></div>
{draw_days(race, counts)}
<p class="when">{html.escape(when(record, race, now))}</p>
<div class="facts">
<div title="{plural(cards, "card")}, from everything in Anki's review log"><b>{cards // chosen.pace:,}</b>patients seen</div>
<div><b>{len(record.cleared):,}</b>days cleared</div>
<div><b>{story.best:,}</b>best streak</div></div>
<div class="past">{draw_past(record, now)}</div></div>"""


def draw_badges(race: Race, level: int, art: str) -> str:
    def badge(grade: int, scale: int, near: float, note: str) -> str:
        if not 0 <= grade <= TOP:
            return f'<span class="none" title="{note}"></span>'
        shown = FAINTEST + (1 - FAINTEST) * near
        return (
            f'<img src="{art}/card{grade}{chosen.sex}.png" width="{30 * scale}" '
            f'height="{47 * scale}" style="opacity:{shown:.2f}" title="{note}" alt="{note}">'
        )

    below = f"{GRADES[level - 1]}, the grade below" if level else "No grade below this one"
    above = f"{GRADES[level + 1]}, the next grade" if level < TOP else "This is the top grade"
    return (
        f'<div class="badges">{badge(level - 1, 3, race.near_drop(level), below)}'
        f"{badge(level, 4, 1, f'{GRADES[level]}, your grade')}"
        f"{badge(level + 1, 3, race.near_next(level), above)}</div>"
    )


def draw_days(race: Race, counts: dict[date, int]) -> str:
    """The same 14 days in order, on a clipboard with ticks and crosses."""
    colours = {
        career.CLEARED: ("some", "ink", "cleared"),
        career.SWAP: ("swap", "ink", "missed, but a shift swap kept your streak"),
        career.MISSED: ("missed", "missed-line", "missed"),
        career.TODAY: ("today", "ink", "still to clear"),
        career.AHEAD: ("paper", "play", "still to come"),
        career.BEFORE: ("empty", "empty-line", "before Ward Round"),
    }
    parts = [
        '<rect x="1" y="1" width="538" height="72" fill="var(--wr-wood)" '
        'stroke="var(--wr-ink)" stroke-width="2"/>'
        '<rect x="9" y="9" width="522" height="56" fill="var(--wr-paper)"/>'
    ]
    for place, (day, state) in enumerate(race.days):
        x = 20 + place * 36.8
        fill, line, note = colours[state]
        if state == career.MISSED and counts.get(day):
            fill, line = "tried-some", "tried-line"
            note = f"missed, but you did {plural(counts[day], 'card')}"
        drawn = (
            f'<text x="{x + 11}" y="28" text-anchor="middle" style="font-size:18px">{f"{day:%a}"[0]}</text>'
            f'<rect x="{x}" y="34" width="22" height="22" fill="var(--wr-{fill})" '
            f'stroke="var(--wr-{line})" stroke-width="2"/>'
        )
        if state == career.CLEARED:
            drawn += mark(x, "M5 11.5l4 4L17 7", "#fffdf7")
        elif state in (career.MISSED, career.SWAP):
            drawn += mark(x, "M6 6l10 10M16 6L6 16", f"var(--wr-{line})")
        parts.append(titled(f"{label(day)}: {note}", drawn))
    return (
        '<svg viewBox="0 0 540 74" role="img" aria-label="The same 14 days in order">'
        f"{''.join(parts)}</svg>"
    )


def mark(x: float, path: str, colour: str) -> str:
    return (
        f'<path transform="translate({x} 34)" d="{path}" fill="none" '
        f'stroke="{colour}" stroke-width="3"/>'
    )


def when(record: Record, race: Race, now: date) -> str:
    for first, last in record.leave:
        if first <= now <= last:
            return f"On leave until {last.day} {last:%B}. Your grade and streak are paused."
    if record.level < TOP and low_recall_before(now + career.ONE):
        return RECALL_HOLDS
    return f"Your grade is checked on Monday {race.monday.day} {race.monday:%B}."


def draw_past(record: Record, now: date) -> str:
    held = "".join(
        f"<p><span>{GRADES[level]}</span><span>{plural(weeks, 'week')}</span></p>"
        for level, weeks in held_for(record, now).items()
        if weeks
    )
    moves = "".join(
        f"<p><span>{GRADES[level]}</span><span>{nice(monday)}</span></p>"
        for monday, level, _ in reversed(record.moves)
    )
    start = f"<p><span>Clocked on</span><span>{nice(record.start)}</span></p>"
    held = f"<section><h3>Time at each grade</h3>{held}</section>" if held else ""
    return f"{held}<section><h3>Every change</h3>{moves}{start}</section>"


def held_for(record: Record, now: date) -> dict[int, int]:
    """Whole weeks spent at each grade, highest first."""
    days = dict.fromkeys(range(TOP, -1, -1), 0)
    since, level = record.start, 0
    for monday, new_level, _ in record.moves:
        days[level] += (monday - since).days
        since, level = monday, new_level
    days[level] += (now - since).days + 1
    return {level: count // 7 for level, count in days.items()}
