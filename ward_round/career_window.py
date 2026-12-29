"""Your career so far: the race between the next grade and the one below.

The ID card you'd drop to is on the left and the one you're chasing is on the
right. Each fades in as it gets closer.
"""

from __future__ import annotations

import html
from datetime import date

from aqt import mw
from aqt.qt import QDialog, QTimer, QVBoxLayout, QWebEngineSettings
from aqt.webview import AnkiWebView

from . import career
from .career import GRADES, TOP, Race
from .chart import (
    ACCENTS,
    STYLE,
    UP,
    Chart,
    draw_race,
    draw_symbol,
    label,
    plural,
    race_words,
    titled,
)
from .chart import DOWN as DOWN_ARROW
from .days import Record, cards_ever, cards_per_day, today
from .motion import allowed
from .news import COMING, DOWN, START, Change, News
from .options import chosen
from .share import rank_change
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
.career h3{margin:20px 0 4px;font-size:22px;font-weight:normal;color:var(--wr-strong)}
.career .held p{display:flex;justify-content:space-between;font-size:20px}
.career button{all:unset;box-sizing:border-box;cursor:pointer}
.career button:focus-visible{outline:3px solid var(--wr-stay)}
.career .hidden{display:flex;justify-content:center;width:90px;height:141px;padding-top:58px;box-sizing:border-box;
font-size:54px;line-height:1;color:#a09ab2;background:#d3cfdc;-webkit-mask-size:100% 100%;image-rendering:pixelated}
.night-mode .career .hidden,.nightMode .career .hidden{color:#8d87a3;background:#4b4760}
.career .news{position:relative}
.career .news .hidden{background:#8d87a3}
.night-mode .career .news .hidden,.nightMode .career .news .hidden{background:#7c7694}
.career .badges .mark{position:absolute;right:-12px;top:0;width:42px;height:42px}
.career .bob{animation:wr-bob 1.1s steps(6) infinite}
.career .stamp{position:absolute;left:50%;top:86px;padding:2px 8px 4px;text-align:center;text-transform:uppercase;
font-size:26px;line-height:.85;white-space:nowrap;color:var(--rank);background:#fffdf7;border:3px solid;
transform:translate(-50%,-50%) rotate(6deg)}
.career ol{list-style:none;margin:0;padding:0}
.career li{position:relative}
.career li+li::before{content:'';position:absolute;left:18px;top:-9px;height:18px;border-left:4px solid var(--wr-play)}
.career li button{display:grid;grid-template-columns:40px 24px 1fr auto;gap:0 12px;align-items:center;width:100%;
padding:6px 0;font-size:20px;line-height:1.1}
.career li button:disabled{cursor:default}
.career li img,.career li .hidden{display:block;width:40px;height:63px;image-rendering:pixelated}
#ward-round.career li svg{width:21px;height:18px}
.career li b{display:block;font-weight:normal;font-size:25px;color:var(--wr-strong)}
.career time{align-self:start;padding-top:12px}
</style>"""


def career_so_far(chart: Chart) -> None:
    CareerWindow(chart).exec()


class CareerWindow(QDialog):
    def __init__(self, chart: Chart) -> None:
        super().__init__(mw.app.activeWindow() or mw)
        self.chart = chart
        self.setWindowTitle("Your career so far")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.web = AnkiWebView(self, title="ward round career")
        # see Chart.keep_colours
        settings = self.web.page().settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.ForceDarkMode, False)
        self.web.set_bridge_command(self.on_message, self)
        layout.addWidget(self.web)
        self.draw()
        self.resize(600, min(700, mw.screen().availableGeometry().height() - 60))
        self.finished.connect(lambda _result: self.web.cleanup())

    def draw(self) -> None:
        self.changes = entries(self.chart.news)
        self.web.stdHtml(career_page(self.chart.news, self.changes), context=self)

    def on_message(self, message: str) -> None:
        what, _, place = message.partition(":")
        if what == "play":
            change = self.changes[int(place)]
            QTimer.singleShot(0, lambda: self.play(change))

    def play(self, change: Change) -> None:
        news = self.chart.news
        if change == news.waiting():
            self.chart.open_news()
        else:
            rank_change(news, change, today(mw.col)).exec()
            if change.kind == COMING:
                news.open_coming(change)
        self.draw()


def career_page(news: News, changes: list[Change]) -> str:
    record, now = news.record, today(mw.col)
    story = record.story()
    level = news.level
    counts = cards_per_day(mw.col, now - 60 * career.ONE)
    race = record.race(now, counts)
    tried = f'<span class="tried">{race.tried} part done</span>' if race.tried else ""
    cards = cards_ever(mw.col)
    package = mw.addonManager.addonFromModule(__name__)
    art = f"/_addons/{package}/art"
    return f"""{STYLE % {"art": art}}{LOOK}<div id="ward-round" class="career">
<div class="top"><h2>{GRADES[level]}</h2><span>{story.streak:,}-day streak</span></div>
{draw_badges(race, news, changes, art)}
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
<h3>Every change</h3>
<ol>{"".join(draw_change(news, change, i, art) for i, change in enumerate(changes))}</ol>
{draw_held(record, now)}</div>"""


def draw_badges(race: Race, news: News, changes: list[Change], art: str) -> str:
    level = news.level

    def card(grade: int) -> str:
        return f"{art}/card{grade}{chosen.sex}.png"

    def badge(grade: int, scale: int, near: float, note: str) -> str:
        if not 0 <= grade <= TOP:
            return f'<span class="none" title="{note}"></span>'
        shown = FAINTEST + (1 - FAINTEST) * near
        return (
            f'<img src="{card(grade)}" width="{30 * scale}" '
            f'height="{47 * scale}" style="opacity:{shown:.2f}" title="{note}" alt="{note}">'
        )

    def news_on(inside: str, change: Change, note: str, is_open: bool = False) -> str:
        bob = " bob" if allowed() else ""
        ask = "" if is_open else f'<img class="mark{bob}" src="{art}/ask.png" alt="">'
        return (
            f'<button class="news" title="{note}" aria-label="{note}" '
            f"onclick=\"pycmd('play:{changes.index(change)}')\">{inside}{ask}</button>"
        )

    below = f"{GRADES[level - 1]}, the rank below" if level else "No rank below this one"
    parts = [badge(level - 1, 3, race.near_drop(level), below)]
    yours = badge(level, 4, 1, f"{GRADES[level]}, your rank")
    waiting, coming = news.waiting(), news.coming()
    if waiting:
        yours = news_on(yours, waiting, "Your rank has changed. Click to see")
    parts.append(yours)
    if coming:
        is_open, starts = news.is_open(coming), news.starts(coming)
        if is_open:
            name = GRADES[coming.level]
            stamp = f'<span class="stamp" style="--rank:{ACCENTS[coming.level]}">From<br>{starts}</span>'
            inside = badge(coming.level, 3, 1, name) + stamp
            parts.append(news_on(inside, coming, f"{name} from {starts}", True))
        else:
            hidden = draw_hidden(card(coming.level))
            parts.append(news_on(hidden, coming, "Something new. Click to see"))
    elif level < TOP and not news.next_name():
        note = "A rank you haven't reached yet"
        parts.append(f'<span title="{note}">{draw_hidden(card(level + 1), "?")}</span>')
    else:
        above = f"{GRADES[level + 1]}, the next rank" if level < TOP else "This is the top rank"
        parts.append(badge(level + 1, 3, race.near_next(level), above))
    return f'<div class="badges">{"".join(parts)}</div>'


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
    return f"Your grade is checked on Monday {race.monday.day} {race.monday:%B}."


def entries(news: News) -> list[Change]:
    """Everything on the timeline, latest first."""
    ahead = [change for change in (news.coming(), news.waiting()) if change]
    return ahead + news.history()


def draw_change(news: News, change: Change, place: int, art: str) -> str:
    """One line of the timeline. Clicking it plays it again."""
    name = GRADES[change.level]
    secret = False
    title, why, sign = name, f"Cleared {change.cleared} of {career.WINDOW} days", "up"
    if change.kind == START:
        title, why, sign = "Clocked on", f"Started as {career.a_grade(0)}", ""
    elif change.kind == COMING:
        secret = not news.is_open(change)
        starts = news.starts(change)
        title = f"New rank from {starts}" if secret else f"{name} from {starts}"
        if secret:
            why = "You've qualified. Click to see"
    elif change == news.waiting():
        secret = True
        title, why, sign = "Your rank has changed", "Click to see", ""
    elif change.kind == DOWN:
        title, sign = f"Demoted to {name}", "down"
        needed = career.NEEDED[change.before]
        if change.cleared < needed:  # or days have turned up since
            why += f", {GRADES[change.before]} needs {needed}"
    picture = f"{art}/card{change.level}{chosen.sex}.png"
    badge = draw_hidden(picture) if secret else f'<img src="{picture}" alt="">'
    if sign:
        rows, colour = (UP, "up") if sign == "up" else (DOWN_ARROW, "missed-line")
        sign = f'<svg viewBox="0 0 7 6">{draw_symbol(sign, rows, colour, 3.5, 6, 1)}</svg>'
    act = "disabled" if change.kind == START else f"onclick=\"pycmd('play:{place}')\""
    return (
        f"<li><button {act}>{badge}<i>{sign}</i><span><b>{title}</b>{why}</span>"
        f'<time title="{nice(change.day)}">{change.day.day} {change.day:%b}</time></button></li>'
    )


def draw_hidden(picture: str, question: str = "") -> str:
    """The outline of a badge, for a rank that's still a secret."""
    return f'<span class="hidden" style="-webkit-mask-image:url(\'{picture}\')">{question}</span>'


def draw_held(record: Record, now: date) -> str:
    held = "".join(
        f"<p><span>{GRADES[level]}</span><span>{plural(weeks, 'week')}</span></p>"
        for level, weeks in held_for(record, now).items()
        if weeks
    )
    return f'<h3>Time at each rank</h3><div class="held">{held}</div>' if held else ""


def held_for(record: Record, now: date) -> dict[int, int]:
    """Whole weeks spent at each grade, highest first."""
    days = dict.fromkeys(range(TOP, -1, -1), 0)
    since, level = record.start, 0
    for monday, new_level, _ in record.moves:
        days[level] += (monday - since).days
        since, level = monday, new_level
    days[level] += (now - since).days + 1
    return {level: count // 7 for level, count in days.items()}
