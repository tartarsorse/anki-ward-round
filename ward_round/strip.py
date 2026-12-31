"""Draws the ward. A plain Qt widget, so it never touches the card itself."""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from functools import cache
from pathlib import Path

from aqt import colors
from aqt.qt import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetricsF,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPointF,
    QPolygonF,
    QRectF,
    QSize,
    QSizePolicy,
    Qt,
    QTimer,
    QWidget,
)
from aqt.theme import theme_manager

from .confetti import Confetti
from .rounds import Round

ART = Path(__file__).parent / "art"
SCALES = {"small": 0.75, "medium": 1.1, "large": 1.5}

# All measurements below are in pixels of the original artwork.
HEIGHT = 93
FLOOR = 80
BED_WIDTH = 80
COFFEE_GAP = 70  # room for a coffee machine and the doctor beside it
STEPS = ("b_q", "b_dots", "b_steth", "b_tube", "b_heart")
AGAIN = "b_again"
COFFEE = "b_break"  # the big bubble that has the doctor stop there
BESIDE_MACHINE = 24  # where the doctor stands, to its left
SEAT_DROP = 9  # how much lower the doctor's head is on a chair
AMBULANCE = 176  # room for one, before the first bed in ED
WALK_STEPS = 14
WALK_MS = 900
WAVES = 8  # each is half of a wave
WAVE_MS = 220


@cache
def sprite(name: str) -> QImage:
    return QImage(str(ART / f"{name}.png"))


@cache
def silhouette(name: str, colour: str) -> QImage:
    """Only the outline of a sprite, filled in."""
    image = sprite(name).convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(image)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(image.rect(), QColor(colour))
    painter.end()
    return image


@cache
def pixel_font() -> QFont:
    font_id = QFontDatabase.addApplicationFont(str(ART / "Jersey10-Regular.ttf"))
    families = QFontDatabase.applicationFontFamilies(font_id)
    font = QFont(families[0] if families else "Arial")
    font.setPixelSize(13)
    return font


class Layout:
    """Where everything stands. An ambulance parks before each ED, and there's
    a desk on the way into each ward, so a round without one has neither. A coffee machine follows every so many
    beds, or none if coffee is 0."""

    def __init__(self, ed: tuple[bool, ...], coffee: int = 0) -> None:
        self.vans: list[int] = []
        self.desks: list[int] = []
        self.signs: list[tuple[int, bool]] = []  # over the first bed of each
        self.beds: list[int] = []
        self.machines: list[int] = []
        self.numbers: list[int] = []  # ED and the ward are numbered separately
        x = 0 if ed[:1] == (True,) else 10
        previous = None
        counted = {True: 0, False: 0}
        for i, is_ed in enumerate(ed):
            if coffee and i and i % coffee == 0:
                self.machines.append(x + 34)
                x += COFFEE_GAP
            if is_ed != previous:
                if not is_ed:
                    self.desks.append(x + 10)
                    x += 74
                else:
                    self.vans.append(x)
                    x += AMBULANCE
                self.signs.append((x + 36, is_ed))
            counted[is_ed] += 1
            self.beds.append(x)
            self.numbers.append(counted[is_ed])
            x += BED_WIDTH
            previous = is_ed
        self.exit = x + 10
        self.width = self.exit + 40


def woman(seed: str) -> str:
    """The end of a sprite's name: half of everyone is a woman."""
    return random.Random(seed).choice(("", "F"))


def patient(seed: str, i: int, ed: bool) -> tuple[str, str | None]:
    """(sprite when awake, sprite when asleep or None if they stay awake)."""
    rng = random.Random(f"{seed}-{i}")
    face = rng.randrange(5)
    sex = woman(f"{seed}-{i}-sex")
    if rng.random() < (0.55 if ed else 0.2):
        hurt = rng.choice(("t_hurt1", "p_hurt0", "p_hurt3") if ed else ("p_hurt0", "p_hurt3"))
        return hurt + sex, None
    nods_off = rng.random()
    asleep = theme_manager.night_mode and nods_off < 0.4 or nods_off < 0.1
    return f"p_sit{face}{sex}", f"p_sleep{face}{sex}" if asleep and not ed else None


def reaction(old: Round | None, new: Round, ease: int | None) -> tuple[str | None, int | None]:
    """The doctor's speech bubble, and the bed that was just finished."""
    if ease is None:
        return None, None
    if ease == 1:
        return AGAIN, None
    if new.over:
        return None, new.beds - 1
    if old and new.done > old.done:
        if new.bed > old.bed:
            return None, old.bed
        return STEPS[(new.done - 1) % new.pace * len(STEPS) // new.pace], None
    # a card coming back for another look
    return STEPS[1], None


# yesterday's ED patients, sitting up on the ward today
RECOVERED = {
    hurt + sex: well + sex
    for hurt, well in (("t_hurt1", "p_sit1"), ("p_hurt0", "p_sit0"), ("p_hurt3", "p_sit3"))
    for sex in ("", "F")
}


def who(r: Round, i: int) -> tuple[str, str | None]:
    """Whoever is in bed i. Yesterday's ED patients have the first ward beds."""
    if not r.ed[i]:
        ward_bed = r.ed[:i].count(False)
        if ward_bed < r.admitted:
            awake, _ = patient(r.yesterday, ward_bed, True)
            return RECOVERED.get(awake, awake), None
    return patient(r.seed, i, r.ed[i])


class WardStrip(QWidget):
    def __init__(self, parent: QWidget, on_error: Callable[[], None]) -> None:
        super().__init__(parent)
        self._on_error = on_error
        self.round: Round | None = None
        self.bubble: str | None = None
        self.healed: int | None = None
        self.level = 0  # which uniform the doctor wears
        self.sex = ""  # "F" for the female doctor
        self.coffee = 0  # patients between coffee machines
        self.news = False  # a question mark over the doctor, for a change of rank
        self.open_news: Callable[[], None] = lambda: None
        self._camera = 0  # how far along the ward it's looking
        self.confetti = Confetti(self, self.update)
        self._picture: QImage | None = None  # kept while the confetti is in the air
        self.background: QColor | None = None  # None means Anki's own page colour
        self._doctor = 0.0
        self._walk_from = 0.0
        self._walk_step = WALK_STEPS
        self._timer = QTimer(self)
        self._timer.setInterval(WALK_MS // WALK_STEPS)
        self._timer.timeout.connect(self._walk)
        self._waves = WAVES  # how far through waving from the coffee machine
        self._wave_timer = QTimer(self)
        self._wave_timer.setInterval(WAVE_MS)
        self._wave_timer.timeout.connect(self._wave)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName("Ward Round")
        self.setMouseTracking(True)
        self.scale = 0.0
        self.set_size("small")
        self.hide()

    def sizeHint(self) -> QSize:
        return QSize(0, self.height())

    def set_size(self, size: str) -> None:
        self.scale = SCALES.get(size, SCALES["small"])
        self.setFixedHeight(round(HEIGHT * self.scale))
        self.update()

    def show_round(self, new: Round, bubble: str | None, healed: int | None, animate: bool) -> None:
        old = self.round
        self.round, self.bubble, self.healed = new, bubble, healed
        self.confetti.stop()
        self._wave_timer.stop()
        self._waves = 0 if animate else WAVES
        # beds added further along don't move the doctor
        same_ward = (
            old is not None
            and old.seed == new.seed
            and old.ed[: old.bed + 1] == new.ed[: old.bed + 1]
        )
        target = self._doctor_home()
        if animate and same_ward and target != self._doctor:
            self._walk_from = self._doctor
            self._walk_step = 0
            self._timer.start()
        else:
            self._timer.stop()
            self._walk_step = WALK_STEPS
            self._doctor = target
            self._start_break()
        self._describe()
        self.update()

    def keep_break(self, new: Round) -> bool:
        """Carry on with a coffee break when the card is shown again without an
        answer, as after a sync. False if there's no break, or it can't go on."""
        old = self.round
        if not (
            self.bubble == COFFEE
            and self.coffee
            and not new.over
            and new.pace == old.pace
            and new.done >= old.done  # less means the last answer was undone
            and new.bed // self.coffee >= old.bed // self.coffee
        ):
            return False
        self.round = new
        if not self._timer.isActive():  # otherwise the doctor is still walking there
            self._doctor = self._doctor_home()
        self._describe()
        self.update()
        return True

    def _describe(self) -> None:
        new = self.round
        summary = f"{new.passed} of {new.total} cards"
        if not new.over:
            ed = new.ed[new.bed]
            number = new.ed[: new.bed + 1].count(ed)
            of = new.ed.count(ed)
            place = f"{'ED' if ed else 'Ward'}, patient {number} of {of}"
            if not ed and number <= new.admitted:
                place += ", in from ED yesterday"
            summary = f"{place}\n{summary}"
        self.setToolTip(summary)
        self.setAccessibleDescription(summary)

    def celebrate(self) -> None:
        width = self.width() / self.scale
        ward = min(width, self._layout().width)
        self.confetti.throw((width - ward) / 2, (width + ward) / 2, FLOOR)

    def _layout(self) -> Layout:
        return Layout(self.round.ed, self.coffee)

    def _doctor_home(self) -> float:
        r = self.round
        layout = self._layout()
        if self.bubble == COFFEE and self.coffee and (passed := r.bed // self.coffee):
            return layout.machines[passed - 1] - BESIDE_MACHINE
        return layout.exit - 20 if r.over else layout.beds[r.bed] + 5

    def _walk(self) -> None:
        try:
            self._walk_step += 1
            target = self._doctor_home()
            done = min(1.0, self._walk_step / WALK_STEPS)
            self._doctor = self._walk_from + (target - self._walk_from) * done
            if done == 1.0:
                self._doctor = target
                self._timer.stop()
                self._start_break()
            self.update()
        except Exception:
            self._timer.stop()
            self._on_error()

    def _start_break(self) -> None:
        if self.bubble == COFFEE and self._waves < WAVES:
            self._wave_timer.start()

    def _wave(self) -> None:
        self._waves += 1
        if self._waves >= WAVES:
            self._wave_timer.stop()  # and sit down until the next answer
        self.update()

    # Opening news
    ######################################################################

    def _on_news(self, event) -> bool:
        if not self.news:
            return False
        at = event.position() / self.scale
        return self._news_spot().translated(self._camera, 0).adjusted(-3, -3, 3, 3).contains(at)

    def _news_spot(self) -> QRectF:
        """Beside the doctor's head, clear of the speech bubbles."""
        return QRectF(round(self._doctor) - 14, 20, 15, 15)

    def mouseMoveEvent(self, event) -> None:
        shape = Qt.CursorShape
        self.setCursor(shape.PointingHandCursor if self._on_news(event) else shape.ArrowCursor)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._on_news(event):
            QTimer.singleShot(0, self.open_news)

    # Drawing
    ######################################################################

    def paintEvent(self, event) -> None:
        # An exception that escapes from here would close Anki.
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), self.background or theme_manager.qcolor(colors.CANVAS))
            if self.round and self.width() > 0:
                painter.drawImage(self.rect(), self._ward_picture())
                painter.scale(self.scale, self.scale)
                self.confetti.draw(painter)
        except Exception:
            self._on_error()
        finally:
            painter.end()

    def _ward_picture(self) -> QImage:
        """Drawing the ward for every frame of confetti would be slow."""
        dpr = self.devicePixelRatioF()
        still = self.confetti.flying and self._walk_step >= WALK_STEPS
        if still and self._picture:
            return self._picture
        picture = self.render_image(dpr)
        self._picture = picture if still else None
        return picture

    def render_image(self, dpr: float) -> QImage:
        # Draw at a whole number of screen pixels per art pixel, then shrink,
        # so the pixel art stays even at any window or display size.
        k = max(3, round(self.scale * dpr))
        width = math.ceil(self.width() / self.scale)
        image = QImage(width * k, HEIGHT * k, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        try:
            painter.scale(k, k)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setFont(pixel_font())
            self._draw(painter, width)
        finally:
            painter.end()
        return image.scaled(
            round(width * self.scale * dpr),
            round(self.height() * dpr),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ).copy(0, 0, round(self.width() * dpr), round(self.height() * dpr))

    def _draw(self, p: QPainter, width: int) -> None:
        r = self.round
        night = theme_manager.night_mode
        layout = self._layout()
        outline = "#15121b" if night else "#4a4458"

        def fill(x: float, y: float, w: float, h: float, colour) -> None:
            p.fillRect(
                QRectF(x, y, w, h), colour if not isinstance(colour, str) else QColor(colour)
            )

        def box(x: float, y: float, w: float, h: float, colour: str) -> None:
            fill(x - 1, y - 1, w + 2, h + 2, outline)
            fill(x, y, w, h, colour)

        def put(name: str, x: float, y: float) -> None:
            p.drawImage(QPointF(x, y), sprite(name))

        def write(x: float, text: str, colour: str) -> None:
            p.setPen(QColor(colour))
            p.drawText(QPointF(x, 12), text)

        def cone(x: float, strength: float) -> None:
            p.setPen(Qt.PenStyle.NoPen)
            # many faint layers, so the edges of the light are soft
            p.setBrush(QColor.fromRgbF(1.0, 217 / 255, 130 / 255, strength * 3 / 12))
            for layer in range(12):
                top, bottom = 18 - layer, 74 - 4 * layer
                p.drawPolygon(
                    QPolygonF(
                        [
                            QPointF(x - top / 2, 20),
                            QPointF(x + top / 2, 20),
                            QPointF(x + bottom / 2, FLOOR),
                            QPointF(x - bottom / 2, FLOOR),
                        ]
                    )
                )

        def lamp(x: float, on: bool = True) -> None:
            fill(x - 12, 16, 24, 5, "#15121b")
            fill(x - 11, 17, 22, 3, "#ffe9a8" if on else "#5d6474")

        def label(x: float, text: str, colour: str) -> None:
            box(x, 2, QFontMetricsF(pixel_font()).horizontalAdvance(text) + 7, 11, colour)
            write(x + 4, text, "#fff")

        fill(0, FLOOR, width, 1, "#6a6458" if night else "#dcdce6")

        # Centre a short ward; otherwise follow the doctor along it.
        if width >= layout.width:
            camera = round((width - layout.width) / 2)
        else:
            camera = round(max(width - layout.width, min(0, width / 2 - self._doctor - 9)))
        self._camera = camera
        p.translate(camera, 0)

        for van in layout.vans:
            put("vanN" if night else "van", van + 8, 17)
            if night:
                p.setPen(Qt.PenStyle.NoPen)
                light = QLinearGradient(van + 157, 0, van + 180, 0)
                light.setColorAt(0, QColor(255, 240, 180, 90))
                light.setColorAt(1, QColor(255, 240, 180, 0))
                p.setBrush(light)
                beam = ((157, 51), (180, 56), (180, 77), (157, 56))
                p.drawPolygon(QPolygonF([QPointF(van + x, y) for x, y in beam]))

        for i, x in enumerate(layout.beds):
            if x + BED_WIDTH + camera < 0:
                continue
            if x + camera > width:
                break
            ed = r.ed[i]
            seen = r.over or i < r.bed
            here = not seen and i == r.bed
            if ed:
                curtain, fold = ("#5a6a8c", "#4c5a78") if night else ("#d8e3f2", "#c5d3e8")
            else:
                curtain, fold = ("#5b8079", "#4d6e68") if night else ("#cfe8e3", "#badbd4")

            if night and seen:  # darker, with the lamp off
                curtain, fold = ("#424e69", "#384359") if ed else ("#42605a", "#37514c")

            if waiting := not (seen or here):
                # Faded as one picture. Fading each part would let the window
                # and lamp show through the patient, like a ghost.
                ward, k = p, round(p.transform().m11())
                bed = QImage(BED_WIDTH * k, HEIGHT * k, QImage.Format.Format_ARGB32_Premultiplied)
                bed.fill(Qt.GlobalColor.transparent)
                p = QPainter(bed)
                p.scale(k, k)
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                p.setFont(pixel_font())
                p.translate(-x, 0)
            if seen:
                box(x + 5, 16, 68, 61, curtain)
                for j in range(10, 68, 6):
                    fill(x + j, 16, 1, 61, fold)
                put("tick", x + 18, 1)
            else:
                if night:
                    cone(x + 40, 0.13)
                if ed:
                    put("monitor", x + 56, 31)
                else:
                    put("windowN" if night else "window", x + 28, 18)
                    put("iv", x + 61, 41)
                    drip = QPainterPath(QPointF(x + 66, 57))
                    drip.quadTo(QPointF(x + 64, 64), QPointF(x + 56, 64))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(QPen(QColor("#8cc7e8"), 1))
                    p.drawPath(drip)
                awake, asleep = who(r, i)
                put(asleep if asleep and not here else awake, x + 21, 47)
                put(f"chart{r.step * 5 // r.pace if here else 0}", x + 35, 66)
                box(x + 4, 16, 5, 61, curtain)
                box(x + 73, 16, 4, 61, curtain)
            fill(x + 3, 15, 74, 1, "#6e7689" if night else "#a8b0bf")
            if night:
                lamp(x + 40, on=not seen)  # lights out once they've been seen
            number = layout.numbers[i]
            name = str(number)
            # there's no room for this beside the WARD sign over the first bed
            if here and not ed and 1 < number <= r.admitted:
                name += " from ED"
            write(x + 7, name, "#e8ddbe" if night else "#7a7486")
            if waiting:
                p.end()
                p = ward
                p.setOpacity(0.55 if night else 0.28)
                p.drawImage(QRectF(x, 0, BED_WIDTH, HEIGHT), bed)
                p.setOpacity(1.0)

        for x, ed in layout.signs:
            label(x, "ED" if ed else "WARD", "#c8403c" if ed else "#3b7871")

        for i, desk in enumerate(layout.desks):
            if night:
                cone(desk + 25, 0.15)
                fill(desk + 24, 8, 2, 9, "#5d6474")
                lamp(desk + 25)
            put(f"nurse{woman(f'{r.seed}-nurse-{i}')}", desk + 16, 35)
            put("desk", desk, 59)
        for x in layout.machines:
            put("coffee", x, 25)
        put("exit", layout.exit, 25)

        doctor = round(self._doctor)
        who_am_i = f"{self.level}{self.sex}"
        if self.bubble != COFFEE:
            put(f"doc{who_am_i}", doctor, 35)
            if self.bubble:
                put(self.bubble, doctor + 9, 19)
        elif self._walk_step < WALK_STEPS:
            put(f"doc{who_am_i}", doctor, 35)
        elif self._waves < WAVES:
            put(f"wave{self._waves % 2}_{who_am_i}", doctor - 8, 35)
            put(COFFEE, doctor - 19, 2)
        else:
            put(f"rest{who_am_i}", doctor - 4, 35)
            put(COFFEE, doctor - 19, 2 + SEAT_DROP)
        if self.healed is not None and self.healed < r.beds:
            put("spark", layout.beds[self.healed] + 56, 36)
        if self.news:
            p.drawImage(self._news_spot(), sprite("ask"))
