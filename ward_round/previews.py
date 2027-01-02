"""The pictures at the top of each page of the settings window.

They're drawn by the same code as the real thing, so what you see is what you get.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from aqt import colors, mw
from aqt.qt import (
    QColor,
    QFont,
    QLabel,
    QPainter,
    QRectF,
    Qt,
    QTimer,
    QVBoxLayout,
    QWebEngineSettings,
    QWidget,
)
from aqt.theme import theme_manager
from aqt.webview import AnkiWebView

from .career import GRADES, NEEDED, WINDOW, count
from .chart import ACCENTS, Chart
from .days import Record, today
from .handover import OFF, TURNS, Board, Sheet, Summary
from .motion import allowed
from .options import chosen
from .rounds import Round
from .strip import COFFEE, WardStrip, pixel_font, reaction, silhouette, sprite

STEP_MS = 1300
BREAK_MS = 4500  # long enough to walk over, wave and sit down
SCENE_MS = 4000
CARDS = (
    "Pericarditis ECG changes",
    "Classic murmur of aortic stenosis",
    "Bitemporal hemianopia: lesion site",
    "Beck's triad",
)
CONGRATULATIONS = "Congratulations! You have finished this deck for now."


def pixels(size: int) -> QFont:
    font = QFont(pixel_font())
    font.setPixelSize(size)
    return font


def page_colour() -> QColor:
    return theme_manager.qcolor(colors.CANVAS)


class Preview(QWidget):
    """Plays something over and over while its page is open."""

    tall = 220

    def __init__(self, caption: Callable[[str], None]) -> None:
        super().__init__()
        self.caption = caption
        self.scene = ""  # the setting being looked at
        self.setFixedHeight(self.tall)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.next)

    def show_scene(self, scene: str) -> None:
        """A setting was pointed at or changed, so start again with that."""
        self.scene = scene
        if self.isVisible():
            self.play()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.play()

    def hideEvent(self, event) -> None:
        self.timer.stop()
        super().hideEvent(event)

    def play(self) -> None:
        self.update()

    def next(self) -> None:
        pass

    def stop(self) -> None:
        self.timer.stop()
        self.caption("This preview has stopped after a fault. The settings still work.")

    def paintEvent(self, _event) -> None:
        # An exception that escapes from here would close Anki.
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), page_colour())
            self.draw(painter)
        except Exception:
            self.stop()
        finally:
            painter.end()

    def draw(self, p: QPainter) -> None:
        pass


# The ward
######################################################################


@dataclass(frozen=True)
class Frame:
    """One moment on the ward, after an answer."""

    done: int
    ease: int | None = 3
    deck: str = "Medicine"
    ward: str = "Medicine"
    ms: int = STEP_MS


class WardPreview(Preview):
    """A card with the real ward under it, being worked through."""

    def __init__(self, caption: Callable[[str], None], level: int) -> None:
        super().__init__(caption)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.card = QLabel()
        self.card.setAlignment(Qt.AlignmentFlag.AlignCenter)
        font = QFont("Arial")
        font.setPixelSize(28)
        self.card.setFont(font)
        layout.addWidget(self.card, 1)
        self.strip = WardStrip(self, self.stop)
        self.strip.level = level
        layout.addWidget(self.strip)
        self.frames: Iterator[Frame] = iter(())
        self.shown = 0  # cards so far

    def play(self) -> None:
        self.strip.set_size(chosen.size)
        self.strip.setVisible(not chosen.hidden)
        self.strip.sex, self.strip.coffee = chosen.sex, chosen.coffee
        self.strip.round = None
        self.frames = self.story()
        self.next()

    def next(self) -> None:
        frame = next(self.frames, None)
        if not frame:
            self.play()
            return
        old = self.strip.round
        new = self.round_at(frame)
        if old and old.seed != new.seed:
            old = None
        bubble, healed = reaction(old, new, frame.ease if old else None)
        if not chosen.bubbles:
            bubble = None
        if frame.ms == BREAK_MS and chosen.coffee:
            bubble = COFFEE
        self.strip.show_round(new, bubble, healed, bool(old) and allowed())
        self.strip.setToolTip("")
        self.shown += 1
        self.card.setText(CARDS[self.shown % len(CARDS)])
        self.caption(self.words(frame, bubble))
        self.timer.start(frame.ms)

    def round_at(self, frame: Frame) -> Round:
        beds = max(14, chosen.coffee + 4)
        ed = tuple(bed < 2 for bed in range(beds))
        total = beds * chosen.pace
        return Round(
            f"preview-{frame.ward}", frame.done, total, frame.done, ed, False, pace=chosen.pace
        )

    def words(self, frame: Frame, bubble: str | None) -> str:
        if chosen.hidden:
            key = chosen.shortcut.upper()
            return f"Hidden. {key} brings it back while you review." if key else "Hidden."
        if self.scene == "one_ward":
            return f"Studying {frame.deck}"
        if bubble == COFFEE:
            return "Time for a coffee"
        if self.scene == "coffee":
            return f"Patient {frame.done // chosen.pace + 1}"
        if self.scene == "pace":
            return f"Card {frame.done % chosen.pace + 1} of {chosen.pace} for this patient"
        return "The size it is in Anki"

    def story(self) -> Iterator[Frame]:
        pace = chosen.pace
        third = 2 * pace  # where the third patient starts
        if self.scene == "coffee":
            stop = (chosen.coffee or 10) * pace
            yield from (Frame(stop - 2), Frame(stop - 1))
            yield Frame(stop, ms=BREAK_MS if chosen.coffee else STEP_MS)
            yield from (Frame(stop + 1), Frame(stop + 2))
        elif self.scene == "one_ward":
            other = "Medicine" if chosen.one_ward else "Anatomy"
            for i in range(3):
                yield Frame(third + pace - 2 + i)
            for i in range(3):
                done = third + pace + 1 + i if chosen.one_ward else i
                yield Frame(done, deck="Anatomy", ward=other)
        elif self.scene == "motion":
            for bed in range(2, 7):
                yield Frame(bed * pace, ms=1700)
        elif self.scene == "bubbles":
            yield from (Frame(third), Frame(third + 1), Frame(third + 1, ease=1))
            for i in range(2, pace + 1):
                yield Frame(third + i)
        else:
            for i in range(2 * pace + 1):
                yield Frame(third + i)


# Your doctor
######################################################################


class DoctorPreview(Preview):
    """You in every uniform you've had, with the ID card you have now."""

    def __init__(self, caption: Callable[[str], None], level: int, reached: int) -> None:
        super().__init__(caption)
        self.level, self.reached = level, reached

    def play(self) -> None:
        following = self.level + 1
        if following < len(GRADES):
            name = GRADES[following] if following <= self.reached else "The next rank"
            words = f"{name} takes {NEEDED[following]} cleared days out of {WINDOW}"
        else:
            words = "You've reached the top"
        self.caption(words)
        self.update()

    def draw(self, p: QPainter) -> None:
        scale, floor = 3, 176
        text = QColor("#b9b4c6" if theme_manager.night_mode else "#6f687c")
        strong = QColor("#f3f1fa" if theme_manager.night_mode else "#2b2640")
        across = self.width() / 6.2
        left = (self.width() - across * 6) / 2
        p.fillRect(
            QRectF(0, floor, self.width(), 2),
            QColor("#6a6458" if theme_manager.night_mode else "#dcdce6"),
        )

        def stand(name: str, place: int, title: str, faint: bool, secret: bool = False) -> None:
            picture = silhouette(name, "#8d87a3") if secret else sprite(name)
            w, h = picture.width() * scale, picture.height() * scale
            middle = left + across * (place + 0.5)
            p.setOpacity(0.35 if faint else 1.0)
            p.drawImage(QRectF(round(middle - w / 2), floor - h, w, h), picture)
            p.setOpacity(1.0)
            p.setPen(text if faint else strong)
            p.setFont(pixels(18))
            spot = QRectF(middle - across / 2, floor + 6, across, 22)
            p.drawText(spot, Qt.AlignmentFlag.AlignCenter, title)

        stand(f"card{self.level}{chosen.sex}", 0, "Your ID card", False)
        for level, grade in enumerate(GRADES):
            secret = level > self.reached
            title = "?" if secret else grade
            stand(f"doc{level}{chosen.sex}", level + 1, title, level > self.level, secret)
            if level == self.level:
                middle = left + across * (level + 1.5)
                p.fillRect(QRectF(middle - 26, floor + 30, 52, 4), QColor(ACCENTS[level]))


# The deck screen
######################################################################

# Shrinks the panel until all of it can be seen at once. To pick its width, it's
# shown in a small window with an empty deck list.
FIT = """<style>html,body{overflow:hidden!important;margin:0!important}
#show{width:560px;margin:0 auto;padding-top:1px;transform-origin:top center}
#show:not(.window) #ward-round{width:518px!important}
#show.window{width:1000px;height:640px;margin-left:calc(50% - 500px);overflow:hidden;
background:var(--canvas);outline:3px solid var(--border)}
#show .decks{display:none}
#show.window .decks{display:block;box-sizing:border-box;width:518px;height:90px;margin:24px auto 0;
border:1px solid var(--border);border-radius:12px;background:var(--canvas-elevated)}</style>
<div id="show"></div>
<script>
const show = document.getElementById("show");
function fit() {
    const tall = show.offsetHeight + 14;
    show.style.transform = `scale(${Math.min(1, innerHeight / tall, innerWidth / (show.offsetWidth + 6))})`;
}
function fill(panel, inWindow) {
    show.className = inWindow ? "window" : "";
    show.innerHTML = '<div class="decks"></div>' + panel;
    fit();
}
addEventListener("resize", fit);
document.fonts.addEventListener("loadingdone", fit);
</script>"""


class DeckScreenPreview(Preview):
    """The real panel, with your own days on it."""

    tall = 330

    def __init__(self, caption: Callable[[str], None], chart: Chart) -> None:
        super().__init__(caption)
        self.chart = chart
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.web = AnkiWebView(self, title="ward round settings")
        # see Chart.keep_colours
        settings = self.web.page().settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.ForceDarkMode, False)
        layout.addWidget(self.web)
        self.web.stdHtml(FIT, context=self)

    def play(self) -> None:
        record = self.chart.record
        panel = self.chart.panel(record.check_today())
        self.caption("Your own days, as they are now" if panel else "Just Anki's own deck list")
        self.web.eval(f"fill({json.dumps(panel)}, {json.dumps(self.scene == 'width')})")

    def cleanup(self) -> None:
        self.web.cleanup()


# Finishing
######################################################################

A_DECK_DONE = Summary(
    [
        ("Patients in ED", "2"),
        ("Patients on the ward", "12"),
        ("Right first time", "63 of 70"),
        ("Days in a row", "6"),
        ("Still due elsewhere", "24 cards"),
    ],
    False,
)
ALL_DONE = Summary(
    [
        ("Patients in ED", "2"),
        ("Patients on the ward", "17"),
        ("Right first time", "85 of 94"),
        ("Days in a row", "7"),
        ("Today", "Day cleared"),
    ],
    True,
)


class FinishPreview(Preview):
    """The screen for a clear ward, or for a clear day if that's the setting being looked at."""

    tall = 200

    def __init__(self, caption: Callable[[str], None], level: int) -> None:
        super().__init__(caption)
        self.level = level
        self.turn = 0
        self.sheet = Sheet(self, self.stop)
        self.sheet.setFixedHeight(self.tall)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.sheet)

    @property
    def picked(self) -> str:
        return chosen.day_clear if self.scene == "day" else chosen.ward_clear

    def play(self) -> None:
        self.turn = 0
        self.next()

    def next(self) -> None:
        self.timer.stop()
        place = self.picked
        when = "When the day is clear" if self.scene == "day" else "When a ward is clear"
        self.sheet.setVisible(place != OFF)
        if place == OFF:
            self.caption(f"{when}: Anki's own page")
            self.update()
            return
        if place == "turns":
            place = TURNS[self.turn % len(TURNS)]
            self.turn += 1
            when += f", {self.turn_words()}"
        self.caption(when)
        moving = allowed()
        summary = ALL_DONE if self.scene == "day" else A_DECK_DONE
        board = Board(summary, place, self.level, chosen.sex)
        self.sheet.show_board(board, moving, moving and chosen.confetti)
        self.timer.start(SCENE_MS)

    def turn_words(self) -> str:
        return ("the first time", "the next time", "the time after")[(self.turn - 1) % len(TURNS)]

    def draw(self, p: QPainter) -> None:
        if self.picked == OFF:
            p.setPen(theme_manager.qcolor(colors.FG))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, CONGRATULATIONS)


# Days and decks
######################################################################


class DaysPreview(Preview):
    """What's due in the decks that count, on a sticky note, and your last two weeks."""

    tall = 170

    def __init__(self, caption: Callable[[str], None], record: Record) -> None:
        super().__init__(caption)
        self.record = record

    def play(self) -> None:
        self.due = self.record.check_today()
        self.cleared = today(mw.col) in self.record.cleared
        self.story = self.record.story()
        if self.cleared:
            words = "Today is cleared"
        elif self.due:
            words = "Clear these and today counts"
        else:
            words = "Nothing is due in the decks that count"
        self.caption(words)
        self.update()

    def draw(self, p: QPainter) -> None:
        night = theme_manager.night_mode
        ink = QColor("#2b2633" if night else "#4a4458")
        text = QColor("#f3f1fa" if night else "#2b2640")
        middle = self.width() / 2
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(middle - 170, 82)
        p.rotate(-3)
        note = QRectF(-62, -52, 124, 104)
        p.fillRect(note.adjusted(-3, -3, 3, 3), ink)
        p.fillRect(note, QColor("#d9c369" if night else "#f7e38b"))
        p.setPen(ink)
        p.setFont(pixels(42))
        p.drawText(QRectF(-62, -40, 124, 50), Qt.AlignmentFlag.AlignCenter, f"{self.due:,}")
        p.setFont(pixels(20))
        p.drawText(QRectF(-62, 10, 124, 26), Qt.AlignmentFlag.AlignCenter, "due today")
        p.restore()

        done = count(self.story.days, today(mw.col))
        p.setPen(text)
        p.setFont(pixels(28))
        p.drawText(
            QRectF(middle - 80, 40, 330, 34),
            Qt.AlignmentFlag.AlignVCenter,
            GRADES[self.record.level],
        )
        p.setFont(pixels(20))
        lines = (
            f"{done} of the last {WINDOW} days cleared",
            f"{self.story.streak} in a row",
        )
        for i, line in enumerate(lines):
            p.drawText(
                QRectF(middle - 80, 76 + 24 * i, 330, 24), Qt.AlignmentFlag.AlignVCenter, line
            )
