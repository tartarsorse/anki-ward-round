"""The stamped handover sheet that comes up when a round is finished."""

from __future__ import annotations

import base64
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from aqt import colors, gui_hooks, mw
from aqt.qt import (
    QBuffer,
    QByteArray,
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QIODevice,
    QPainter,
    QPen,
    QRectF,
    Qt,
    QTimer,
    QWidget,
)
from aqt.theme import theme_manager

from . import career
from .chart import ACCENTS
from .confetti import DRAG, SECONDS, Confetti, thrown
from .days import DAY, today
from .guard import Guarded, careful
from .motion import allowed
from .news import Change, News
from .options import chosen
from .rounds import LEARNING
from .share import PictureWindow, rank_change, ward_clear
from .strip import pixel_font, silhouette, sprite

# To add a background, draw a 280 x 144 picture with see-through surroundings,
# save it as art/end_<name>.png with a dark one as art/end_<name>N.png, and
# add a line here, in options.py and in settings.py. The last two numbers are where the doctor stands.
BACKGROUNDS = {
    "outside": ("end_hosp", 158, 83),
    "ward": ("end_ward", 154, 83),
    "exit": ("end_exit", 158, 83),
}
TURNS = ("exit", "outside", "ward")
TURN_KEY = "wardRoundTurn"  # whose turn is next, kept in Anki's profile
OFF = "off"  # just Anki's own page

# All measurements below are in pixels of the original artwork.
WIDTH, HEIGHT = 280, 144
WIDEST = 760  # on the page, where web/sheet.js sets the size
PAPER = "#fffdf7"
STAMP = "WARD CLEAR"
STAMP_STEPS = 7
STAMP_MS = 350
STAMP_WAIT_MS = 500
SHARE = QRectF(94, 125, 47, 13)
BADGE = QRectF(154, 30, 30, 47)  # a new rank, over the doctor's head
BOB_MS = 180
BOBS = (0, -1, -2, -2, -1, 0, 1, 1)
SHARE_MESSAGE, BADGE_MESSAGE = "ward-round:share", "ward-round:badge"
STAMPED_MESSAGE = "ward-round:stamped"
REMOVE_JS = "window.wardRoundSheet = null; document.getElementById('ward-round-sheet')?.remove()"


@dataclass(frozen=True)
class Summary:
    rows: list[tuple[str, str]]
    cleared: bool  # the whole day, not only this deck
    # for the picture to share
    cards: int = 0
    right: str = ""  # first time, as a percentage
    streak: int = 0


def patients(cards: int) -> int:
    return -(-cards // chosen.pace)


def summarise(col, news: News) -> Summary:
    """Today's numbers, over every deck."""
    since = (col.sched.day_cutoff - DAY) * 1000
    # Counted as on the ward, where a learning card counts each time it's right.
    # (Anki drops its undo history for any SQL that doesn't begin with "select".)
    ed, ward = col.db.first(
        f"""
select sum(new), sum(not new) from (
  select cid in (select cid from revlog
    where id >= ? and ease > 0 and type = {LEARNING} and lastIvl = 0) as new
  from revlog where id >= ? and ease > 1)""",
        since,
        since,
    )
    # With min(), SQLite takes the other columns from that same row: here, the
    # first answer each card got today.
    seen, right, tomorrow = col.db.first(
        f"""
select count(), sum(ease > 1), sum(new and queue in (2, 3) and due = ?) from (
  select min(r.id), r.ease as ease, r.type = {LEARNING} and r.lastIvl = 0 as new,
    c.queue as queue, c.due as due
  from revlog r left join cards c on c.id = r.cid
  where r.id >= ? and r.ease > 0 group by r.cid)""",
        col.sched.today + 1,
        since,
    )
    record = news.record
    left = record.check_today()
    now = today(col)
    story = record.story()
    rows = []
    if ed:
        rows.append(("Patients in ED", f"{patients(ed):,}"))
    if ward:
        rows.append(("Patients on the ward", f"{patients(ward):,}"))
    rows.append(("Right first time", f"{right or 0:,} of {seen:,}"))
    rows.append(("Days in a row", f"{story.streak:,}"))
    if tomorrow:
        rows.append(("ED to ward tomorrow", f"{patients(tomorrow):,}"))
    # Finishing one deck doesn't clear the day, so say which it is.
    cleared = now in record.cleared
    if cleared:
        rows.append(("Today", "Day cleared"))
        rows.append(next_rank(news, story, now))
    else:
        rows.append(("Still due elsewhere", f"{left:,} card{'' if left == 1 else 's'}"))
    percent = f"{100 * (right or 0) // seen}%" if seen else ""
    return Summary(rows, cleared, (ed or 0) + (ward or 0), percent, story.streak)


def next_rank(news: News, story: career.Story, now: date) -> tuple[str, str]:
    record = news.record
    if coming := news.coming():
        name = career.GRADES[coming.level]
        return "Next rank", f"{name}, {news.starts(coming)}" if news.is_open(coming) else "?"
    ahead = career.forecast(story, record.leave, record.level, now)
    if ahead.to_next is None or news.waiting():
        return "Rank", career.GRADES[news.level]
    if name := news.next_name():
        return "Next rank", f"{name}, {ahead.to_next} to go"
    return "Next rank", f"{ahead.to_next} day{'' if ahead.to_next == 1 else 's'} to go"


def font(size: float) -> QFont:
    pixel = QFont(pixel_font())
    pixel.setPixelSize(round(size))
    return pixel


def stamp_width() -> float:
    return QFontMetricsF(font(13)).horizontalAdvance(STAMP) + 9


def stamp_middle() -> tuple[float, float]:
    return 101 + stamp_width() / 2, 22


@dataclass
class Board:
    """The sheet's pictures, in pixels of the original artwork."""

    summary: Summary
    place: str  # one of BACKGROUNDS
    level: int
    sex: str = ""  # "F" for the female doctor
    coming: Change | None = None  # a new rank that's certain
    coming_from: str = ""  # MONDAY, or its date. It's a mystery until it has been opened.

    def words(self) -> str:
        lines = [f"{name}: {value}" for name, value in self.summary.rows]
        return "\n".join([STAMP.capitalize(), *lines])

    def draw(self, p: QPainter) -> None:
        """All but the badge and the stamp, which move."""
        night = "N" if theme_manager.night_mode else ""
        art, x, y = BACKGROUNDS[self.place]
        p.drawImage(0, 0, sprite(art + night))
        p.drawImage(x, y, sprite(f"doc{self.level}{self.sex}"))

        ink, paper = QColor("#2b2640"), QColor(PAPER)

        def box(rect: QRectF, colour: str) -> None:
            p.fillRect(rect.adjusted(-1, -1, 1, 1), ink)
            p.fillRect(rect, QColor(colour))

        box(QRectF(15, 9, 126, 124), "#c99a64")
        p.fillRect(QRectF(20.5, 17, 115, 111), paper)
        box(QRectF(59, 5, 38, 9), "#a8b0bf")
        p.setPen(ink)
        p.setFont(font(12))
        p.drawText(QRectF(26, 19, 80, 14), Qt.AlignmentFlag.AlignVCenter, "Handover")

        rows = self.summary.rows
        height = min(18.0, 92 / len(rows))
        p.setFont(font(8))
        for i, (name, value) in enumerate(rows):
            line = QRectF(26, 34 + i * height, 104, height)
            p.setPen(QColor("#6b6578"))
            p.drawText(line, Qt.AlignmentFlag.AlignVCenter, name)
            p.setPen(ink)
            p.drawText(line, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, value)
            if i < len(rows) - 1:
                p.fillRect(QRectF(26, line.bottom() - 0.4, 104, 0.7), QColor("#efe6d4"))

        if self.summary.cards:
            box(SHARE.adjusted(1, 1, -1, -1), "#f4c65a")
            p.fillRect(
                QRectF(SHARE.x() + 1, SHARE.y() + 1, SHARE.width() - 2, 1), QColor("#ffe39a")
            )
            p.setPen(ink)
            p.setFont(font(11))
            p.drawText(SHARE, Qt.AlignmentFlag.AlignCenter, "Share")

    def draw_badge(self, p: QPainter) -> None:
        name = f"card{self.coming.level}{self.sex}"
        if not self.coming_from:
            colour = "#7c7694" if theme_manager.night_mode else "#8d87a3"
            p.drawImage(BADGE.topLeft(), silhouette(name, colour))
            p.drawImage(QRectF(BADGE.right() - 11, BADGE.y() - 3, 15, 15), sprite("ask"))
            return
        p.drawImage(BADGE.topLeft(), sprite(name))
        colour = QColor(ACCENTS[self.coming.level])
        width = QFontMetricsF(font(9)).horizontalAdvance(self.coming_from) + 6
        rect = QRectF(-width / 2, -10, width, 20)
        p.save()
        p.translate(BADGE.center().x(), BADGE.y() + 29)
        p.rotate(6)
        p.fillRect(rect, QColor(PAPER))
        p.setPen(QPen(colour, 1.2))
        p.drawRect(rect)
        p.setFont(font(9))
        half = QRectF(rect.x(), rect.y() + 1, width, 9)
        p.drawText(half, Qt.AlignmentFlag.AlignCenter, "FROM")
        p.drawText(half.translated(0, 8.5), Qt.AlignmentFlag.AlignCenter, self.coming_from)
        p.restore()

    def draw_stamp(self, p: QPainter, landed: float = 1.0) -> None:
        red = QColor("#c8403c")
        width = stamp_width()
        size = 2.2 - 1.2 * landed
        p.save()
        p.translate(*stamp_middle())
        p.rotate(7)
        p.scale(size, size)
        p.setOpacity(min(1.0, landed + 0.15))
        rect = QRectF(-width / 2, -8.5, width, 17)
        p.fillRect(rect, QColor(PAPER))
        p.setPen(QPen(red, 1.4))
        p.drawRect(rect)
        p.setFont(font(13))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, STAMP)
        p.restore()


def picture(draw: Callable[[QPainter], None], scale: float) -> str:
    """Something the size of the sheet, for an image's src."""
    image = QImage(
        round(WIDTH * scale), round(HEIGHT * scale), QImage.Format.Format_ARGB32_Premultiplied
    )
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    try:
        painter.scale(scale, scale)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw(painter)
    finally:
        painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return "data:image/png;base64," + base64.b64encode(data.data()).decode()


class Sheet(QWidget):
    """The sheet in the settings window, where there's no page to put it in."""

    def __init__(self, parent: QWidget, on_error) -> None:
        super().__init__(parent)
        self._on_error = on_error
        self.board: Board | None = None
        self.confetti = Confetti(self, self.update)
        self._step = STAMP_STEPS
        self._confetti_next = False
        self._timer = QTimer(self)
        self._timer.setInterval(STAMP_MS // STAMP_STEPS)
        self._timer.timeout.connect(self._press)

    def show_board(self, board: Board, animate: bool, confetti: bool) -> None:
        self.board = board
        self._timer.stop()
        self._step = STAMP_STEPS
        self.confetti.stop()
        if animate:
            self._step = -1  # not stamped yet
            QTimer.singleShot(STAMP_WAIT_MS, self._timer.start)
        elif confetti:
            self.confetti.throw(0, WIDTH, HEIGHT)
        self._confetti_next = animate and confetti  # as the stamp lands
        self.update()

    def _press(self) -> None:
        self._step += 1
        if self._step >= STAMP_STEPS:
            self._timer.stop()
            if self._confetti_next:
                self.confetti.throw(0, WIDTH, HEIGHT)
        self.update()

    def paintEvent(self, _event) -> None:
        # An exception that escapes from here would close Anki.
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), theme_manager.qcolor(colors.CANVAS))
            if self.board:
                self._draw(painter)
        except Exception:
            self._on_error()
        finally:
            painter.end()

    def _draw(self, p: QPainter) -> None:
        scale = self.height() / HEIGHT
        p.translate((self.width() - WIDTH * scale) / 2, 0)
        p.scale(scale, scale)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.board.draw(p)
        if self._step >= 0:
            self.board.draw_stamp(p, self._step / STAMP_STEPS)
        self.confetti.draw(p)


class Handover(Guarded):
    def __init__(self) -> None:
        self.board: Board | None = None
        self.showing = False
        self.news: News | None = None
        self.window: PictureWindow | None = None
        self.turn = TURNS[0]  # which of them it is, if they take turns
        # Anki can draw its page more than once, so it's stamped until that has been seen.
        self.stamped = False
        self.puts = 0
        self.script = ""
        self.listening = False
        gui_hooks.webview_did_receive_js_message.append(self.on_message)

    @careful
    def show(self, news: News | None) -> bool | None:
        """True if the sheet will be in Anki's finished page, once that's drawn."""
        if not news:
            return False
        summary = summarise(mw.col, news)
        if self.picked(summary) == OFF:
            return False
        if self.picked(summary) == "turns":
            count = mw.pm.profile.get(TURN_KEY, 0)
            self.turn = TURNS[count % len(TURNS)]
            mw.pm.profile[TURN_KEY] = (count + 1) % len(TURNS)
        if not self.listening:
            mw.web.loadFinished.connect(self.on_loaded)
            self.listening = True
        self.news = news
        self.board = Board(summary, self.place(summary), news.level, chosen.sex)
        self.look_ahead()
        self.showing, self.stamped, self.script = True, False, ""
        return True

    def picked(self, summary: Summary) -> str:
        return chosen.day_clear if summary.cleared else chosen.ward_clear

    def place(self, summary: Summary) -> str:
        picked = self.picked(summary)
        return self.turn if picked == "turns" else picked

    def look_ahead(self) -> None:
        coming = self.news.coming()
        is_open = coming and self.news.is_open(coming)
        self.board.coming = coming
        self.board.coming_from = self.news.starts(coming).upper() if is_open else ""

    @careful
    def put(self) -> None:
        """Put the sheet in the page, or take the place of the one that's there."""
        if not self.showing:
            return
        board = self.board
        scale = WIDEST / WIDTH * mw.devicePixelRatioF()
        moving = allowed()
        fresh = not self.stamped
        buttons = []
        if board.summary.cards:
            buttons.append((SHARE_MESSAGE, "Share", *SHARE.getRect()))
        if board.coming:
            spot = BADGE.adjusted(-3, -3, 3, 3)
            buttons.append((BADGE_MESSAGE, "Your next rank", *spot.getRect()))
        self.puts += 1
        sheet = {
            "id": self.puts,
            "width": WIDTH,
            "height": HEIGHT,
            "words": board.words(),
            "board": picture(board.draw, scale),
            "stamp": picture(board.draw_stamp, scale),
            "stamped": STAMPED_MESSAGE,
            "stampAt": stamp_middle(),
            "stampMs": STAMP_MS if fresh and moving else 0,
            "stampSteps": STAMP_STEPS,
            "stampWaitMs": STAMP_WAIT_MS,
            "badge": picture(board.draw_badge, scale) if board.coming else None,
            "bobs": BOBS if moving and not board.coming_from else None,
            "bobMs": BOB_MS,
            "buttons": buttons,
            "confetti": {"pieces": thrown(0, WIDTH, HEIGHT), "seconds": SECONDS, "drag": DRAG}
            if fresh and moving and chosen.confetti
            else None,
        }
        script = (Path(__file__).parent / "web" / "sheet.js").read_text(encoding="utf-8")
        self.script = f"({script.strip()})({json.dumps(sheet)})"
        mw.web.eval(self.script)

    @careful
    def on_loaded(self, _worked: bool) -> None:
        """Anki often loads its page twice in a row, and the first may have got the sheet.

        If this page has it already, nothing happens.
        """
        if self.showing and self.script:
            mw.web.eval(self.script)

    def on_message(self, handled: tuple, message: str, _context) -> tuple:
        if message == STAMPED_MESSAGE:
            self.stamped = True
            return True, None
        act = {SHARE_MESSAGE: self.share, BADGE_MESSAGE: self.open_badge}.get(message)
        if not act:
            return handled
        # once the page has its answer, as the window waits to be closed
        QTimer.singleShot(0, act)
        return True, None

    def look(self, window: PictureWindow) -> None:
        self.window = window
        window.exec()
        self.window = None

    @careful
    def share(self) -> None:
        """The picture of the ward, whatever else there is to open."""
        if not self.showing:
            return
        done = self.board.summary
        day = today(mw.col)
        self.look(ward_clear(self.news.level, day, done.cards, done.right, done.streak))

    @careful
    def open_badge(self) -> None:
        coming = self.news.coming() if self.showing else None
        if not coming:
            return
        self.look(rank_change(self.news, coming, today(mw.col)))
        self.news.open_coming(coming)
        if self.showing:
            self.board.summary = summarise(mw.col, self.news)
            self.look_ahead()
            self.put()

    @careful
    def hide(self) -> None:
        if self.showing:
            self.showing = False
            mw.web.eval(REMOVE_JS)

    @careful
    def follow_options(self) -> None:
        """Something was changed in the settings while the sheet may be up."""
        if not self.showing:
            return
        place = self.place(self.board.summary)
        if place == OFF:
            self.hide()
        elif (place, chosen.sex) != (self.board.place, self.board.sex):
            self.board.place, self.board.sex = place, chosen.sex
            self.put()

    def stop(self) -> None:
        super().stop()
        self.showing = False
        mw.web.eval(REMOVE_JS)
