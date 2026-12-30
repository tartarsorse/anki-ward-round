"""The stamped handover sheet that comes up when a round is finished."""

from __future__ import annotations

from dataclasses import dataclass

from aqt import colors, mw
from aqt.qt import (
    QColor,
    QEvent,
    QFont,
    QFontMetricsF,
    QPainter,
    QPen,
    QRectF,
    QSizePolicy,
    Qt,
    QTimer,
    QWidget,
)
from aqt.theme import theme_manager

from . import career
from .confetti import Confetti
from .days import DAY, Record, today
from .guard import Guarded, careful
from .motion import allowed
from .options import chosen
from .place import put_under_page
from .rounds import LEARNING
from .strip import pixel_font, sprite

# To add a background, draw a 280 x 144 picture with see-through surroundings,
# save it as art/end_<name>.png with a dark one as art/end_<name>N.png, and
# add a line here. The last two numbers are where the doctor stands.
BACKGROUNDS = {
    "outside": ("Outside the hospital", "end_hosp", 158, 83),
    "ward": ("The finished ward", "end_ward", 154, 83),
    "exit": ("The way out", "end_exit", 158, 83),
}
# The way out after each deck, and outside once the whole day is cleared.
BOTH = "both"
OFF = "off"  # just Anki's own page

# All measurements below are in pixels of the original artwork.
WIDTH, HEIGHT = 280, 144
ANKI_ROOM = 320  # what Anki's own finished message needs, in screen pixels
STAMP = "WARD CLEAR"
STAMP_STEPS = 7
STAMP_MS = 350
STAMP_WAIT_MS = 500


@dataclass(frozen=True)
class Summary:
    rows: list[tuple[str, str]]
    cleared: bool  # the whole day, not only this deck


def patients(cards: int) -> int:
    return -(-cards // chosen.pace)


def summarise(col, record: Record) -> Summary:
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
        rows.append(next_grade(record, story, now))
    else:
        rows.append(("Still due elsewhere", f"{left:,} card{'' if left == 1 else 's'}"))
    return Summary(rows, cleared)


def next_grade(record: Record, story: career.Story, now) -> tuple[str, str]:
    level = record.level
    ahead = career.forecast(story, record.leave, level, now)
    if ahead.to_next is None:
        return "Grade", career.GRADES[level]
    following = career.GRADES[level + 1]
    if not ahead.to_next:
        if not ahead.next_monday:
            return "Next grade", f"{following}, {ahead.monday.day} {ahead.monday:%b}"
        return "Next grade", f"{following}, Monday"
    return "Next grade", f"{following}, {ahead.to_next} to go"


class Sheet(QWidget):
    def __init__(self, parent: QWidget, on_error) -> None:
        super().__init__(parent)
        self._on_error = on_error
        self.summary: Summary | None = None
        self.place = BOTH
        self.level = 0
        self.sex = ""  # "F" for the female doctor
        self.confetti = Confetti(self, self.update)
        self.sheet_height = HEIGHT
        self._step = STAMP_STEPS
        self._confetti_next = False
        self._timer = QTimer(self)
        self._timer.setInterval(STAMP_MS // STAMP_STEPS)
        self._timer.timeout.connect(self._press)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName("Handover sheet")
        mw.installEventFilter(self)
        self.hide()

    def show_summary(
        self, summary: Summary, place: str, level: int, animate: bool, confetti: bool
    ) -> None:
        self.summary, self.place, self.level = summary, place, level
        text = "\n".join(f"{name}: {value}" for name, value in summary.rows)
        self.setAccessibleDescription(f"{STAMP.capitalize()}\n{text}")
        self.fit()
        self.show()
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

    def eventFilter(self, _watched, event) -> bool:
        if event.type() == QEvent.Type.Resize and self.isVisible():
            self.fit()
        return False

    def fit(self) -> None:
        # leave at least half the window for Anki's own finished page
        width = min(760, mw.width(), mw.height() * 0.48 * WIDTH / HEIGHT)
        self.sheet_height = round(width * HEIGHT / WIDTH)
        # In a tall window, take up the slack too, so that the sheet sits just
        # under Anki's message and not down at the bottom.
        bars = mw.toolbarWeb.height() + mw.bottomWeb.height()
        room = mw.form.centralwidget.height() - bars
        self.setFixedHeight(max(self.sheet_height, room - ANKI_ROOM))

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
            if self.summary:
                self._draw(painter)
        except Exception:
            self._on_error()
        finally:
            painter.end()

    def _draw(self, p: QPainter) -> None:
        scale = self.sheet_height / HEIGHT
        p.translate((self.width() - WIDTH * scale) / 2, 0)
        p.scale(scale, scale)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        night = "N" if theme_manager.night_mode else ""
        place = self.place
        if place == BOTH:
            place = "outside" if self.summary.cleared else "exit"
        _, art, x, y = BACKGROUNDS[place]
        p.drawImage(0, 0, sprite(art + night))
        p.drawImage(x, y, sprite(f"doc{self.level}{self.sex}"))

        ink, paper = QColor("#2b2640"), QColor("#fffdf7")

        def box(rect: QRectF, colour: str) -> None:
            p.fillRect(rect.adjusted(-1, -1, 1, 1), ink)
            p.fillRect(rect, QColor(colour))

        def font(size: float) -> QFont:
            chosen = QFont(pixel_font())
            chosen.setPixelSize(round(size))
            return chosen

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

        if self._step >= 0:
            self._draw_stamp(p, font(13), paper)
        self.confetti.draw(p)

    def _draw_stamp(self, p: QPainter, font: QFont, paper: QColor) -> None:
        red = QColor("#c8403c")
        width = QFontMetricsF(font).horizontalAdvance(STAMP) + 9
        landed = self._step / STAMP_STEPS
        size = 2.2 - 1.2 * landed
        p.save()
        p.translate(101 + width / 2, 22)
        p.rotate(7)
        p.scale(size, size)
        p.setOpacity(min(1.0, landed + 0.15))
        rect = QRectF(-width / 2, -8.5, width, 17)
        p.fillRect(rect, paper)
        p.setPen(QPen(red, 1.4))
        p.drawRect(rect)
        p.setFont(font)
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, STAMP)
        p.restore()


class Handover(Guarded):
    def __init__(self) -> None:
        self.sheet: Sheet | None = None

    @careful
    def show(self, record: Record | None) -> bool | None:
        """True if the sheet is up."""
        if chosen.finish == OFF or not record:
            return False
        summary = summarise(mw.col, record)
        if not self.sheet:
            self.sheet = Sheet(mw.form.centralwidget, self.stop)
        put_under_page(self.sheet)
        self.sheet.sex = chosen.sex
        self.sheet.show_summary(
            summary,
            chosen.finish,
            record.level,
            allowed(),
            chosen.confetti and allowed(),
        )
        return True

    @careful
    def hide(self) -> None:
        if self.sheet:
            self.sheet.hide()

    def follow_options(self) -> None:
        """Something was changed in the settings while the sheet may be up."""
        if self.sheet and self.sheet.isVisible():
            if chosen.finish == OFF:
                self.sheet.hide()
            else:
                self.sheet.place, self.sheet.sex = chosen.finish, chosen.sex
                self.sheet.update()

    def stop(self) -> None:
        super().stop()
        if self.sheet:
            self.sheet.hide()
