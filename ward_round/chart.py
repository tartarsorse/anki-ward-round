"""The deck screen: chart and ID card, grade, monitor and sticky note.

It all goes under the deck list, exactly as wide as the list is, unless a share of
the window is picked in the settings.
"""

from __future__ import annotations

import html
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from statistics import median

from aqt import gui_hooks, mw
from aqt.qt import QTimer, QWebEngineSettings
from aqt.theme import theme_manager

from . import career
from .career import GRADES, Forecast, Race, Story
from .days import Record, answers_per_day, cards_coming, cards_per_day, today
from .guard import Guarded, careful
from .monitor import DAYS, Monitor
from .motion import allowed
from .news import News
from .options import chosen
from .share import rank_change

# The ID card covers the oldest three or four. More weeks would make smaller
# squares, as the width is fixed. How many are ahead is in the settings.
WEEKS = 30
STEP = 22  # one square and its gap
SQUARE = 19

# The board, and the ID card that hangs off its top left corner
CARD_SCALE = 3
CARD_W, CARD_H = 30 * CARD_SCALE, 47 * CARD_SCALE
BOARD_X, BOARD_Y = 0, 40
BOARD_W = 56 + WEEKS * STEP - (STEP - SQUARE)
BOARD_H = 226
WIDTH = BOARD_W  # the board's edges line up with the deck list's
CARD_X = -10  # the card hangs a little over the edge, like the clip-on it is
LEFT = BOARD_X + 28
TOP = BOARD_Y + 58
ROW = BOARD_Y + BOARD_H + 34  # the grade, the race to the next one and what's next
RACE_X, RACE_STEP = 134, 23
HEIGHT = ROW + 14

# one per grade, matching the ID cards
ACCENTS = ("#3f5594", "#4e968d", "#4a78c8", "#8a5cc4", "#d9952b")

STYLE = """
<style>
@font-face{font-family:'Ward Round';src:url('%(art)s/Jersey10-Regular.ttf')}
#ward-round{--wr-ink:#4a4458;--wr-text:#6f687c;--wr-strong:#2b2640;--wr-wood:#c99a64;--wr-clip:#a8b0bf;
--wr-paper:#fffdf7;--wr-rule:#efe6d4;--wr-empty:#f3eee2;--wr-empty-line:#ddd4c2;
--wr-few:#8fc7be;--wr-some:#4d968c;--wr-many:#3b7871;
--wr-tried-few:#f8e6ad;--wr-tried-some:#efc552;--wr-tried-many:#d79b1e;--wr-tried-line:#a5780f;
--wr-missed:#f6cfcd;--wr-missed-line:#de5a52;--wr-today:#f4c65a;--wr-swap:#9fb8e6;--wr-leave:#c9c5d2;--wr-coming:#8d86a0;--wr-play:#d9cdb8;--wr-stay:#e5a800;--wr-up:#1fa045;
width:518px;max-width:100%%;flex:none;margin:22px auto 0;font:22px/1.2 'Ward Round',Arial,sans-serif;color:var(--wr-text)}
.night-mode #ward-round,.nightMode #ward-round{color-scheme:dark;--wr-ink:#15121b;--wr-text:#b9b4c6;--wr-strong:#f3f1fa;
--wr-wood:#8a6a48;--wr-clip:#6e7689;--wr-paper:#34323d;--wr-rule:#3f3c49;--wr-empty:#3d3a47;
--wr-empty-line:#4d4959;--wr-few:#a5d6cd;--wr-some:#5aa398;--wr-many:#35776e;--wr-missed:#6e3f45;
--wr-tried-few:#f1dc9a;--wr-tried-some:#d3a93f;--wr-tried-many:#98751f;--wr-tried-line:#15121b;
--wr-missed-line:#e0766f;--wr-swap:#7f9bd1;--wr-leave:#6b6778;--wr-coming:#a59fb5;--wr-play:#5c574e;--wr-stay:#f4c65a;--wr-up:#6fe08c}
#ward-round svg{display:block;overflow:visible;width:100%%;height:auto}
#ward-round text{font:22px 'Ward Round',Arial,sans-serif;fill:var(--wr-text)}
#ward-round image{image-rendering:pixelated}
#ward-round .stats{text-align:center;text-wrap:balance;text-transform:uppercase;
font-size:18px;margin:6px 0 20px}
#ward-round .stats b{display:block;font-weight:normal;color:var(--wr-strong)}
#ward-round .ask{cursor:pointer}
#ward-round .ask:focus-visible{outline:3px solid var(--wr-stay)}
#ward-round .ask .mark{animation:wr-bob 1.1s steps(6) infinite}
@keyframes wr-bob{50%%{transform:translateY(-5px)}}
@media (prefers-reduced-motion:reduce){#ward-round *{animation:none!important}}
</style>"""


# The deck list is as wide as its longest name needs, so measure it. Other add-ons
# can lay the page out in rows with everything in them as wide as the window, which
# is what "flex:none" above is for.
MATCH_DECKS_JS = """<script>(() => {
    const panel = document.getElementById("ward-round");
    const decks = panel.parentElement.querySelector(":scope > table");
    if (!decks) return;
    const match = () => { panel.style.width = decks.getBoundingClientRect().width + "px"; };
    match();
    new ResizeObserver(match).observe(decks);
})()</script>"""


def shade(count: int, usual: float) -> str:
    if count < usual * 0.75:
        return "few"
    return "many" if count > usual * 1.25 else "some"


@dataclass(frozen=True)
class Progress:
    """How today is going, against everything due."""

    done: int
    left: int
    cleared: bool

    @property
    def share(self) -> float:
        whole = self.done + self.left
        return min(1.0, self.done / whole) if whole else 0.0

    @property
    def words(self) -> str:
        if self.cleared:
            return f"done, {plural(self.done, 'card')}"
        return f"{plural(self.done, 'card')} done, {self.left:,} due"


def plural(count: int, noun: str) -> str:
    return f"{count:,} {noun}{'' if count == 1 else 's'}"


def box(x: float, y: float, w: float, h: float, fill: str, line: str = "ink") -> str:
    fill = fill if fill.startswith("#") else f"var(--wr-{fill})"
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" '
        f'fill="{fill}" stroke="var(--wr-{line})" stroke-width="2"/>'
    )


def titled(title: str, inside: str, extra: str = "") -> str:
    return f"<g{extra}><title>{html.escape(title)}</title>{inside}</g>"


def label(day: date) -> str:
    return f"{day:%a} {day.day} {day:%b}"


def draw_board(
    story: Story,
    counts: dict[date, int],
    coming: dict[date, int],
    leave: list[tuple[date, date]],
    now: date,
    progress: Progress,
) -> str:
    # each column is a week, Monday at the top
    first = now - timedelta(now.weekday() + 7 * (WEEKS - chosen.ahead - 1))
    usual = median(counts.values()) if counts else 0
    # the busiest day ahead, unless one or two stand far above the rest
    most = sorted(coming.values())[int(len(coming) * 0.95)] if coming else 0
    right = BOARD_X + BOARD_W
    parts = [
        box(BOARD_X + 1, BOARD_Y + 10, BOARD_W - 2, BOARD_H - 12, "wood"),
        f'<rect x="{BOARD_X + 14}" y="{BOARD_Y + 24}" width="{BOARD_W - 28}" '
        f'height="{BOARD_H - 38}" fill="var(--wr-paper)"/>',
    ]
    for y in range(BOARD_Y + 34, BOARD_Y + BOARD_H - 16, 20):
        parts.append(
            f'<rect x="{BOARD_X + 14}" y="{y}" width="{BOARD_W - 28}" height="2" '
            'fill="var(--wr-rule)"/>'
        )
    parts.append(box(WIDTH / 2 - 32, BOARD_Y + 2, 64, 18, "clip"))

    month_end = float(CARD_X + CARD_W + 6)  # the ID card covers the first weeks
    for week in range(WEEKS):
        x = LEFT + week * STEP
        monday = first + timedelta(7 * week)
        # name a month above the week that holds its first day
        for day in (monday + timedelta(d) for d in range(7)):
            if day.day == 1 and x < right - 58:
                at = max(x, month_end)
                if at - x < 2 * STEP:
                    parts.append(f'<text x="{at}" y="{TOP - 10}">{day:%b}</text>')
                    month_end = at + 44
        for weekday in range(7):
            day = monday + timedelta(weekday)
            y, side = TOP + weekday * STEP, SQUARE - 1
            if day > now:
                away = career.on_leave(leave, day)
                parts.append(draw_coming(x, y, day, coming.get(day, 0), most, away))
                continue
            fill, line, note = square(day, story, counts.get(day, 0), usual, progress)
            when = "Today" if day == now else label(day)
            drawn = box(x, y, side, side, fill, line)
            if fill == "today":
                # fills up as the day's work gets done
                empty = round((side - 2) * (1 - progress.share), 1)
                drawn += (
                    f'<rect x="{x + 1}" y="{y + 1}" width="{side - 2}" height="{empty}" '
                    'fill="var(--wr-paper)" fill-opacity=".72"/>'
                )
            parts.append(titled(f"{when}: {note}", drawn))
    return "".join(parts)


def draw_coming(x: int, y: int, day: date, due: int, most: int, away: bool) -> str:
    """A day that hasn't come yet: an outline with a dot, bigger for more reviews."""
    side = SQUARE - 1
    drawn = box(x, y, side, side, "leave" if away else "paper", "empty-line")
    if due:
        dot = max(3, round(15 * min(1, due / most) ** 0.5))  # its area shows the count
        at = (side - dot) / 2
        drawn += (
            f'<rect class="coming" x="{x + at}" y="{y + at}" width="{dot}" height="{dot}" '
            'fill="var(--wr-coming)"/>'
        )
    note = f"{plural(due, 'review')} due so far" if due else "no reviews due yet"
    return titled(f"{label(day)}: {note}{', on leave' if away else ''}", drawn)


def square(
    day: date, story: Story, done: int, usual: float, progress: Progress
) -> tuple[str, str, str]:
    """(colour, outline, what it says when pointed at)"""
    studied = f"{plural(done, 'card')} done" if done else "no cards done"
    state = story.days.get(day)
    if state == career.CLEARED:
        return shade(done, usual) if done else "few", "ink", f"{studied}, day cleared"
    if state == career.TODAY:
        return "today", "ink", progress.words
    if state == career.SWAP:
        return "swap", "ink", f"{studied}, covered by a shift swap"
    if state == career.LEAVE:
        return "leave", "ink", f"{studied}, on leave"
    if state == career.MISSED and done:
        # the work still shows, with darker yellow for more of it
        return f"tried-{shade(done, usual)}", "tried-line", f"{studied}, not cleared"
    if state == career.MISSED:
        return "missed", "missed-line", f"{studied}, not cleared"
    if done:
        # before the add-on there are no marks, only the review log
        level = shade(done, usual)
        note = f"{studied}. From before Ward Round, so it can't tell if you cleared it"
        return level, level, note
    return "empty", "empty-line", studied


def draw_card(who: str, art: str) -> str:
    """who is the grade's number, then "F" for the female doctor."""
    return (
        f'<image href="{art}/card{who}.png" x="{CARD_X}" y="0" width="{CARD_W}" height="{CARD_H}"/>'
    )


OPEN_NEWS = "wardRound:news"
CLICK_FOR_NEWS = (
    f""" class="ask" role="button" tabindex="0" onclick="pycmd('{OPEN_NEWS}')" """
    f"""onkeydown="if(event.key==='Enter')pycmd('{OPEN_NEWS}')\""""
)


def draw_ask(art: str) -> str:
    """The question mark over an ID card with news."""
    size, moving = 48, "mark" if allowed() else ""
    x = CARD_X + CARD_W - size + 12
    return f'<image class="{moving}" href="{art}/ask.png" x="{x}" y="0" width="{size}" height="{size}"/>'


# Over the race, as pixels
DOWN = ("..###..", "..###..", "#######", ".#####.", "..###..", "...#...")
STAY = ("#######", "#######", ".......", ".......", "#######", "#######")
UP = DOWN[::-1]


def draw_symbol(name: str, rows: tuple[str, ...], colour: str, x: float, y: float, dot: int) -> str:
    """Centred on x, with its foot at y."""
    left, top = x - len(rows[0]) * dot / 2, y - len(rows) * dot
    path = "".join(
        f"M{left + across * dot} {top + down * dot}h{dot}v{dot}h-{dot}z"
        for down, row in enumerate(rows)
        for across, pixel in enumerate(row)
        if pixel == "#"
    )
    return f'<path class="{name}" d="{path}" fill="var(--wr-{colour})"/>'


def draw_race(
    race: Race, level: int, x: float, y: float, step: float, tall: float, dot: int = 2
) -> str:
    """The 14 days that count on Monday, as a race.

    Cleared days fill in from the left. Missed ones fill in from the right, red
    first and then yellow for those with some cards done. Days from before the
    add-on are left blank between the two, as they were neither. The dashed yellow square is how many keep your grade, with a red arrow on the one
    before it. The green arrow is over how many the next grade needs.
    """
    size = step - 4
    squares = (
        [("cleared", "some")] * race.cleared
        + [("to-play", "play")] * race.to_play
        + [("before", "empty")] * race.before
        + [("tried", "tried-some")] * race.tried
        + [("missed", "missed-line")] * (race.missed - race.tried)
    )
    stay = race.stay(level)
    up = career.NEEDED[level + 1] if level < career.TOP else 0
    parts = []
    for place, (state, fill) in enumerate(squares, 1):
        left = x + (place - 1) * step + 2
        parts.append(
            f'<rect class="{state}" x="{left}" y="{y}" width="{size}" height="{tall}" '
            f'fill="var(--wr-{fill})"/>'
        )
        if place in (stay, up):
            # the lengths make a dash turn each corner
            look = (
                'stroke="var(--wr-stay)" pathLength="80" stroke-dasharray="5 3" '
                'stroke-dashoffset="2.5"'
                if place == stay
                else 'stroke="var(--wr-up)"'
            )
            parts.append(
                f'<rect class="ring" x="{left - 1.5}" y="{y - 1.5}" width="{size + 3}" '
                f'height="{tall + 3}" fill="none" {look} stroke-width="3"/>'
            )
        middle, foot = left + size / 2, y - 5
        if stay and place == stay - 1:
            parts.append(draw_symbol("down", DOWN, "missed-line", middle, foot, dot))
        elif place == stay:
            parts.append(draw_symbol("stay", STAY, "stay", middle, foot, dot))
        elif place == up:
            parts.append(draw_symbol("up", UP, "up", middle, foot, dot))
    return titled(race_words(race, level), "".join(parts))


def race_words(race: Race, level: int) -> str:
    tried = f"{race.tried} part done, " if race.tried else ""
    words = (
        f"{race.cleared} cleared, {race.to_play} to play, {tried}{race.missed - race.tried} missed."
    )
    if level < career.TOP:
        words += f" The green arrow is the {career.NEEDED[level + 1]} that take you up a rank."
    if race.safe:
        words += f" You can't drop again this time, so you stay {career.a_grade(level)}."
    elif level:
        words += (
            f" The yellow dashes are the {career.NEEDED[level]} that keep you {career.a_grade(level)}."
            " Stop at the red arrow or before it and you drop."
        )
    return f"{words} Checked on {label(race.monday)}."


def whats_next(record: Record, news: News, ahead: Forecast, now: date) -> tuple[str, str]:
    """(the short line beside the race, the longer one when pointed at)"""
    level = record.level
    grade = GRADES[level]
    if news.waiting():
        return "News on your ID card", "Your rank has changed. Click your ID card to see."
    for first, last in record.leave:
        if first <= now <= last:
            return (
                f"On leave until {last.day} {last:%b}",
                "Your grade and streak are paused. Days you clear anyway still count.",
            )
    safe = record.safe_on(ahead.monday)
    if ahead.spare < 0 and not safe:
        return (
            f"{GRADES[level - 1]} on Monday",
            f"{grade} takes {career.NEEDED[level]} of the 14 days before a Monday.",
        )
    if ahead.to_stay and not ahead.spare and not safe:
        return (
            f"{plural(ahead.to_stay, 'day')} to stay {grade}",
            f"Clear {ahead.to_stay} more by Sunday. {grade} takes "
            f"{career.NEEDED[level]} of the 14 days before a Monday.",
        )
    if ahead.to_next is None:
        since = record.moves[-1][0] if record.moves else record.start
        weeks = (now - since).days // 7 + 1
        return f"Week {weeks} as Consultant", f"Consultant since {label(since)} {since.year}."
    following = news.next_name() or "Next rank"
    detail = f"{following} takes {career.NEEDED[level + 1]} of the 14 days before a Monday."
    if not ahead.to_next:
        if not ahead.next_monday:
            return f"{following} on {ahead.monday.day} {ahead.monday:%b}", detail
        return f"{following} on Monday", detail
    return f"{plural(ahead.to_next, 'day')} to {news.next_name() or 'next rank'}", detail


def draw_stats(story: Story, counts: dict[date, int], now: date, progress: Progress) -> str:
    month = [day for day in counts if day > now - timedelta(DAYS)]
    parts = []
    if month:
        # someone who started last week is averaged over a week, not a month
        span = min(DAYS, (now - min(counts)).days + 1)
        parts.append(f"{round(sum(counts[d] for d in month) / span):,} a day")
    if story.percent is not None:
        parts.append(f"{story.percent}% of days")
    parts += [f"Best streak {story.best}", f"Streak {story.streak}"]
    if story.swaps:
        parts.append(plural(story.swaps, "shift swap"))
    return f'<div class="stats"><b>Today: {progress.words}</b>{" · ".join(parts)}</div>'


class Chart(Guarded):
    def __init__(self, monitor: Monitor) -> None:
        self.monitor = monitor  # drawn underneath
        self.record: Record | None = None
        self.opened: Callable[[], None] = lambda: None  # once news has been looked at
        self.closing: Callable[[], None] = lambda: None  # a last look at the record
        self.before_sync: dict[date, int] | None = None  # answers on each past day
        self.unforced = False
        self.package = mw.addonManager.addonFromModule(__name__)
        self.files = Path(mw.addonManager.addonsFolder(self.package)) / "user_files"
        mw.addonManager.setWebExports(__name__, r"(art/.*\.(ttf|png)|web/.*\.js)")

        # Not profile_did_open: Anki may draw the deck screen before that runs.
        gui_hooks.collection_did_load.append(self.on_open)
        gui_hooks.profile_will_close.append(self.on_close)
        gui_hooks.sync_will_start.append(self.on_sync_start)
        gui_hooks.sync_did_finish.append(self.on_sync)
        gui_hooks.state_did_change.append(self.on_state)
        gui_hooks.state_will_change.append(self.on_leaving)
        gui_hooks.theme_did_change.append(self.on_theme)
        gui_hooks.deck_browser_will_render_content.append(self.on_render)
        gui_hooks.webview_did_receive_js_message.append(self.on_message)

    @property
    def news(self) -> News | None:
        return News(self.record) if self.record else None

    @property
    def level(self) -> int:
        return self.news.level if self.news else 0

    @property
    def reached(self) -> int:
        return self.news.reached if self.news else 0

    @careful
    def on_open(self, col) -> None:
        name = mw.pm.name.encode("utf-8").hex()  # any profile name is a safe file name
        self.record = Record(col, self.files / f"days-{name}.json")
        self.news.begin()

    @careful
    def on_close(self) -> None:
        try:
            if self.record and mw.col:
                self.record.check_today()  # Anki may be closing in the middle of a round
                self.closing()
        finally:
            self.record = None

    @careful
    def on_sync_start(self) -> None:
        self.before_sync = answers_per_day(mw.col) if mw.col else None

    @careful
    def on_sync(self) -> None:
        # reviews done on a phone arrive here
        before, self.before_sync = self.before_sync, None
        if self.record and mw.col:
            self.record.col = mw.col
            self.record.load()
            self.news.begin()
            self.record.check_today()
            if before is not None:
                after = answers_per_day(mw.col)
                more = [day for day, count in after.items() if count > before.get(day, 0)]
                if self.record.check_past(more):
                    self.record.settle_again()

    @careful
    def on_state(self, new: str, old: str) -> None:
        if self.record and old == "review":
            self.record.check_today()

    @careful
    def on_render(self, _browser, content) -> None:
        if not self.record:
            return
        left = self.record.check_today()
        # only here, so a grade never changes in the middle of a session
        self.record.settle()
        if panel := self.panel(left):
            self.keep_colours()
            content.stats += panel if chosen.width else panel + MATCH_DECKS_JS

    def on_message(self, handled: tuple, message: str, _context) -> tuple:
        if message != OPEN_NEWS:
            return handled
        # once the page has its answer, as the window waits to be closed
        QTimer.singleShot(0, self.open_news)
        return True, None

    @careful
    def open_news(self) -> None:
        """Play a change of rank, and only then change the ID card."""
        change = self.news.waiting() if self.news else None
        if not change:
            return
        window = rank_change(self.news, change, today(mw.col))
        self.news.open_waiting()
        window.exec()
        self.opened()
        self.redraw()

    def panel(self, left: int) -> str:
        """Everything under the decks, or nothing if it's all switched off."""
        art = f"/_addons/{self.package}/art"
        parts = [self.draw(art, left)] if chosen.chart else []
        if monitor := self.monitor.render():
            parts.append(monitor)
        if chosen.chart and chosen.stats:
            parts.append(self.stats)
        if not parts:
            return ""
        width = f' style="width:{chosen.width}%"' if chosen.width else ""
        return f'{STYLE % {"art": art}}<div id="ward-round"{width}>{"".join(parts)}</div>'

    # Some versions of Anki ask the browser to darken pages by itself. If the
    # computer is in light mode and Anki in dark, that turns our dark colours
    # light. Anki's deck screen has its own dark colours, so it's switched off
    # there, and put back for cards, which may rely on it.
    def keep_colours(self) -> None:
        settings = mw.web.page().settings()
        if settings.testAttribute(QWebEngineSettings.WebAttribute.ForceDarkMode):
            settings.setAttribute(QWebEngineSettings.WebAttribute.ForceDarkMode, False)
            self.unforced = True

    @careful
    def on_theme(self) -> None:
        if self.unforced or mw.state == "deckBrowser":
            self.keep_colours()

    @careful
    def on_leaving(self, new: str, _old: str) -> None:
        if self.unforced and new != "deckBrowser":
            self.unforced = False
            mw.web.page().settings().setAttribute(
                QWebEngineSettings.WebAttribute.ForceDarkMode, theme_manager.night_mode
            )

    def draw(self, art: str, left: int) -> str:
        record, now = self.record, today(mw.col)
        story = record.story()
        counts = cards_per_day(mw.col, now - timedelta(7 * (WEEKS - chosen.ahead)))
        coming = cards_coming(mw.col, now + timedelta(7 * chosen.ahead + 6))
        progress = Progress(record.done_today(), left, now in record.cleared)
        self.stats = draw_stats(story, counts, now, progress)
        level = self.news.level
        ahead = career.forecast(story, record.leave, level, now)
        short, long = whats_next(record, self.news, ahead, now)
        race = record.race(now, counts)
        card_note = (
            f"{GRADES[level]}. You've cleared {race.cleared} of the {career.WINDOW} days "
            "that count on Monday."
        )
        card = draw_card(f"{level}{chosen.sex}", art)
        if self.news.waiting():
            card = titled(
                "Your rank has changed. Click to see", card + draw_ask(art), CLICK_FOR_NEWS
            )
        else:
            card = titled(card_note, card)
        return f"""<svg viewBox="0 0 {WIDTH} {HEIGHT}" role="img"
aria-label="Study chart for the last {WEEKS - chosen.ahead} weeks, with reviews due in the next {chosen.ahead}. {GRADES[level]}. {race_words(race, level)} {short}. Streak {story.streak}.">
{draw_board(story, counts, coming, record.leave, now, progress)}{card}
<text x="0" y="{ROW}" style="fill:var(--wr-strong);font-size:25px">{GRADES[level].upper()}</text>
{draw_race(race, level, RACE_X, ROW - 13, RACE_STEP, 15)}
{titled(long, f'<text x="{WIDTH}" y="{ROW}" text-anchor="end">{html.escape(short.upper())}</text>')}
</svg>"""

    @careful
    def toggle_deck(self, did: int) -> None:
        kept = [d for d in self.record.left_out if d != did]
        self.record.left_out = kept if did in self.record.left_out else [*kept, did]
        self.record.save()
        self.redraw()

    def redraw(self) -> None:
        if mw.state == "deckBrowser":
            mw.deckBrowser.refresh()
