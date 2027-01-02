"""The settings window, laid out like a game's: pages down the side, a live
preview on top and the choices underneath. A choice is saved as you make it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import fields
from typing import TYPE_CHECKING

from aqt import mw
from aqt.deckoptions import display_options_for_deck_id
from aqt.qt import (
    QColor,
    QCursor,
    QDialog,
    QFontMetricsF,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPainter,
    QPointF,
    QPolygonF,
    QRectF,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    Qt,
    QTimer,
    QVBoxLayout,
    QWidget,
)
from aqt.theme import theme_manager
from aqt.utils import askUser

from .career_window import career_so_far
from .days import today
from .handover import BACKGROUNDS, TURNS
from .motion import allowed
from .options import CHOICES, Options, chosen
from .previews import (
    DaysPreview,
    DeckScreenPreview,
    DoctorPreview,
    FinishPreview,
    Preview,
    WardPreview,
    pixels,
)
from .recall import target
from .strip import sprite
from .windows import PhoneWindow, how_it_works

if TYPE_CHECKING:
    from . import Ward

COFFEES = (0, 3, 5, 10, 15, 20, 30)
ROW_HEIGHT = 46
VALUE_WIDTH = 300  # the part of a row with the arrows in it


def colour(name: str) -> QColor:
    light, dark = {
        "window": ("#efe9dc", "#26242e"),
        "side": ("#ddd4c2", "#2f2c38"),
        "paper": ("#fffdf7", "#34323d"),
        "line": ("#ddd4c2", "#4d4959"),
        "ink": ("#4a4458", "#15121b"),
        "text": ("#6f687c", "#b9b4c6"),
        "strong": ("#2b2640", "#f3f1fa"),
        "pick": ("#3b7871", "#5aa398"),
        "glow": ("#d5ebe6", "#3a4b4d"),
    }[name]
    return QColor(dark if theme_manager.night_mode else light)


class Painted(QWidget):
    """A control drawn by hand. Arrow keys, clicks and pointing all work."""

    def __init__(self, title: str) -> None:
        super().__init__()
        self.title = title
        self.looked_at: Callable[[], None] = lambda: None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setAccessibleName(title)

    def enterEvent(self, event) -> None:
        self.setFocus()
        super().enterEvent(event)

    def focusInEvent(self, event) -> None:
        self.looked_at()
        self.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:
        self.update()
        super().focusOutEvent(event)

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.press()
        elif key == Qt.Key.Key_Left:
            self.move_by(-1)
        elif key == Qt.Key.Key_Right:
            self.move_by(1)
        elif key == Qt.Key.Key_Up:
            self.focusPreviousChild()
        elif key == Qt.Key.Key_Down:
            self.focusNextChild()
        else:
            super().keyPressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.pos()):
            self.click(event.position().x())

    def press(self) -> None:
        self.move_by(1)

    def move_by(self, _by: int) -> None:
        pass

    def click(self, _x: float) -> None:
        self.press()

    def paintEvent(self, _event) -> None:
        # An exception that escapes from here would close Anki.
        painter = QPainter(self)
        try:
            self.draw(painter)
        except Exception as fault:
            print(f"Ward Round: couldn't draw {self.title}: {fault!r}")
        finally:
            painter.end()


# The rows
######################################################################


class Row(Painted):
    """A setting's name on the left and what it's set to on the right."""

    def __init__(self, title: str, about: str) -> None:
        super().__init__(title)
        self.about = about
        self.setFixedHeight(ROW_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def value(self) -> str:
        return ""

    def refresh(self) -> None:
        self.setAccessibleName(f"{self.title}: {self.value()}")
        self.update()

    @property
    def value_at(self) -> QRectF:
        return QRectF(self.width() - VALUE_WIDTH - 8, 0, VALUE_WIDTH, self.height())

    def draw(self, p: QPainter) -> None:
        picked = self.hasFocus()
        inside = QRectF(self.rect()).adjusted(0, 2, 0, -2)
        p.fillRect(inside, colour("glow" if picked else "paper"))
        if picked:
            p.fillRect(QRectF(0, 2, 5, inside.height()), colour("pick"))
        p.setFont(pixels(22))
        p.setPen(colour("strong"))
        room = QRectF(18, 0, self.value_at.left() - 24, self.height())
        name = QFontMetricsF(p.font()).elidedText(
            self.title, Qt.TextElideMode.ElideRight, room.width()
        )
        p.drawText(room, Qt.AlignmentFlag.AlignVCenter, name)
        self.draw_value(p, self.value_at)

    def draw_value(self, p: QPainter, at: QRectF) -> None:
        p.setPen(colour("strong"))
        p.drawText(at, Qt.AlignmentFlag.AlignCenter, self.value())


class Choice(Row):
    """Goes through a few options with the arrows, with a dot for each."""

    def __init__(
        self,
        title: str,
        about: str,
        options: list[tuple[object, str]],
        get: Callable[[], object],
        choose: Callable[[object], None],
    ) -> None:
        super().__init__(title, about)
        self.options = options
        self.get = get
        self.choose = choose
        self.refresh()

    @property
    def index(self) -> int:
        now = self.get()
        return next(i for i, (value, _) in enumerate(self.options) if value == now)

    def value(self) -> str:
        return self.options[self.index][1]

    def move_by(self, by: int) -> None:
        self.choose(self.options[(self.index + by) % len(self.options)][0])
        self.refresh()

    def click(self, x: float) -> None:
        arrow = self.value_at.left()
        self.move_by(-1 if arrow <= x < arrow + 50 else 1)

    def draw_value(self, p: QPainter, at: QRectF) -> None:
        p.setPen(colour("strong"))
        p.drawText(at.adjusted(0, 0, 0, -8), Qt.AlignmentFlag.AlignCenter, self.value())
        middle = self.height() / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(colour("pick" if self.hasFocus() else "text"))
        for tip, back in ((at.left() + 14, 9), (at.right() - 14, -9)):
            p.drawPolygon(
                QPolygonF(
                    [
                        QPointF(tip, middle),
                        QPointF(tip + back, middle - 8),
                        QPointF(tip + back, middle + 8),
                    ]
                )
            )
        x = at.center().x() - (len(self.options) * 12 - 6) / 2
        for i in range(len(self.options)):
            shade = colour("pick" if i == self.index else "line")
            p.fillRect(QRectF(x + 12 * i, self.height() - 13, 6, 4), shade)


class Action(Row):
    """Opens something."""

    def __init__(
        self, title: str, about: str, value: Callable[[], str], act: Callable[[], None]
    ) -> None:
        super().__init__(title, about)
        self.value = value
        self.press = act
        self.refresh()

    def draw_value(self, p: QPainter, at: QRectF) -> None:
        box = at.adjusted(8, 8, -8, -8)
        p.fillRect(box, colour("pick" if self.hasFocus() else "line"))
        p.fillRect(box.adjusted(2, 2, -2, -2), colour("paper"))
        p.setPen(colour("strong"))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, self.value())


class KeyRow(Row):
    """Waits for the next key and takes that."""

    def __init__(self, title: str, about: str, choose: Callable[[str], None]) -> None:
        super().__init__(title, about)
        self.choose = choose
        self.waiting = False
        self.problem = ""
        self.refresh()

    def value(self) -> str:
        if self.waiting:
            return self.problem or "Press a key"
        return chosen.shortcut.upper() or "None"

    def press(self) -> None:
        self.waiting, self.problem = True, ""
        self.refresh()

    def focusOutEvent(self, event) -> None:
        self.waiting = False
        super().focusOutEvent(event)

    def keyPressEvent(self, event) -> None:
        if not self.waiting:
            super().keyPressEvent(event)
            return
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.waiting = False
        elif key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            self.waiting = False
            self.choose("")
        elif name := key_name(event):
            if name.lower() in keys_taken():
                self.problem = f"Anki uses {name.upper()}. Try another"
            else:
                self.waiting = False
                self.choose(name.lower())
        self.refresh()

    draw_value = Action.draw_value


def key_name(event) -> str | None:
    """A letter, number or F key on its own."""
    if event.modifiers() & (
        Qt.KeyboardModifier.ControlModifier
        | Qt.KeyboardModifier.AltModifier
        | Qt.KeyboardModifier.MetaModifier
    ):
        return None
    key = event.key()
    if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F12:
        return f"F{key - Qt.Key.Key_F1 + 1}"
    if Qt.Key.Key_0 <= key <= Qt.Key.Key_9 or Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
        return chr(key)
    return None


def keys_taken() -> set[str]:
    return {key.lower() for key, _ in mw.reviewer._shortcutKeys() if isinstance(key, str)}


class Pictures(Painted):
    """A row of pictures to pick from."""

    def __init__(
        self,
        title: str,
        about: str,
        options: list[tuple[str, str]],
        name: str,
        choose: Callable[[str], None],
        draw_one: Callable[[QPainter, QRectF, str], None],
        headed: bool = False,  # show the title, if the page has more than one of these
    ) -> None:
        super().__init__(title)
        self.about = about
        self.options = options
        self.name = name
        self.choose = choose
        self.draw_one = draw_one
        self.top = 28 if headed else 0
        self.setFixedHeight(106 + self.top if headed else 128)
        self.refresh()

    @property
    def index(self) -> int:
        now = getattr(chosen, self.name)
        return next(i for i, (value, _) in enumerate(self.options) if value == now)

    def refresh(self) -> None:
        self.setAccessibleName(f"{self.title}: {self.options[self.index][1]}")
        self.update()

    def cell(self, i: int) -> QRectF:
        width = min(190.0, self.width() / len(self.options))
        left = (self.width() - width * len(self.options)) / 2
        at = QRectF(left + width * i, self.top + 2, width, self.height() - self.top - 4)
        return at.adjusted(4, 0, -4, 0)

    def move_by(self, by: int) -> None:
        self.choose(self.options[(self.index + by) % len(self.options)][0])
        self.refresh()

    def click(self, x: float) -> None:
        for i, (value, _) in enumerate(self.options):
            if self.cell(i).left() <= x <= self.cell(i).right():
                self.choose(value)
                self.refresh()

    def draw(self, p: QPainter) -> None:
        if self.top:
            p.setFont(pixels(22))
            p.setPen(colour("strong"))
            heading = QRectF(4, 0, self.width() - 8, self.top)
            p.drawText(heading, Qt.AlignmentFlag.AlignVCenter, self.title)
        for i, (value, title) in enumerate(self.options):
            cell, picked = self.cell(i), i == self.index
            p.fillRect(cell, colour("pick" if picked else "line"))
            edge = 4 if picked else 2
            inside = cell.adjusted(edge, edge, -edge, -edge)
            p.fillRect(inside, colour("glow" if picked and self.hasFocus() else "paper"))
            p.save()
            p.setClipRect(inside)
            self.draw_one(p, cell.adjusted(8, 8, -8, -32), value)
            p.restore()
            p.setFont(pixels(18))
            p.setPen(colour("strong"))
            below = QRectF(cell.left(), cell.bottom() - 31, cell.width(), 26)
            p.drawText(below, Qt.AlignmentFlag.AlignCenter, title)


def draw_doctor(p: QPainter, at: QRectF, doctor: str, level: int) -> None:
    """Head and shoulders, at three times the size."""
    picture = sprite(f"doc{level}{'F' if doctor == 'female' else ''}")
    w, h = picture.width() * 3, picture.height() * 3
    p.setClipRect(at, Qt.ClipOperation.IntersectClip)
    p.drawImage(QRectF(round(at.center().x() - w / 2), at.top() + 2, w, h), picture)


# the part of each finish picture that the sheet doesn't cover
SCENE = QRectF(142, 24, 138, 116)


def draw_finish(p: QPainter, at: QRectF, place: str) -> None:
    night = "N" if theme_manager.night_mode else ""
    if place == "off":
        p.setFont(pixels(16))
        p.setPen(colour("text"))
        p.drawText(at, Qt.AlignmentFlag.AlignCenter, "Congratulations!")
        return
    scenes = [BACKGROUNDS[name][0] for name in (TURNS if place == "turns" else (place,))]
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    width = at.width() / len(scenes)
    for i, art in enumerate(scenes):
        source = SCENE
        if len(scenes) > 1:  # the middle of each, side by side
            source = QRectF(SCENE.center().x() - 27, SCENE.top(), 54, SCENE.height())
        scale = min((width - 2) / source.width(), at.height() / source.height())
        w, h = source.width() * scale, source.height() * scale
        spot = QRectF(at.left() + width * i + (width - w) / 2, at.center().y() - h / 2, w, h)
        p.drawImage(spot, sprite(art + night), source)


# The window
######################################################################


class Tab(Painted):
    def __init__(self, title: str, picture: str, act: Callable[[], None]) -> None:
        super().__init__(title)
        self.picture = picture
        self.press = act
        self.open = False
        self.setFixedHeight(54)

    def enterEvent(self, event) -> None:
        QWidget.enterEvent(self, event)  # pointing at a page doesn't choose it

    def draw(self, p: QPainter) -> None:
        if self.open:
            p.fillRect(self.rect(), colour("paper"))
            p.fillRect(QRectF(0, 0, 5, self.height()), colour("pick"))
        elif self.hasFocus():
            p.fillRect(self.rect(), colour("glow"))
        picture = sprite(self.picture)
        scale = min(2.0, 42 / picture.height(), 34 / picture.width())
        w, h = picture.width() * scale, picture.height() * scale
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(QRectF(32 - w / 2, self.height() / 2 - h / 2, w, h), picture)
        p.setFont(pixels(22))
        p.setPen(colour("strong" if self.open else "text"))
        room = QRectF(60, 0, self.width() - 62, self.height())
        p.drawText(room, Qt.AlignmentFlag.AlignVCenter, self.title)


class Button(Painted):
    def __init__(self, title: str, act: Callable[[], None], main: bool = False) -> None:
        super().__init__(title)
        self.press = act
        self.main = main
        self.setFixedHeight(38)
        self.setMinimumWidth(round(QFontMetricsF(pixels(20)).horizontalAdvance(title)) + 32)

    def enterEvent(self, event) -> None:
        QWidget.enterEvent(self, event)

    def draw(self, p: QPainter) -> None:
        box = QRectF(self.rect())
        p.fillRect(box, colour("pick" if self.main or self.hasFocus() else "line"))
        if not self.main:
            p.fillRect(box.adjusted(2, 2, -2, -2), colour("paper"))
        elif self.hasFocus():
            p.fillRect(box.adjusted(3, 3, -3, -3), colour("strong"))
            p.fillRect(box.adjusted(5, 5, -5, -5), colour("pick"))
        p.setFont(pixels(20))
        dark_on_light = self.main and theme_manager.night_mode
        main = QColor("#15121b" if dark_on_light else "#fff")
        p.setPen(main if self.main else colour("strong"))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, self.title)


class Page(QWidget):
    """A preview, and the settings it shows."""

    def __init__(self, make_preview: Callable[[Callable[[str], None]], Preview]) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 8)
        layout.setSpacing(6)
        frame = QFrame()
        frame.setObjectName("screen")
        screen = QVBoxLayout(frame)
        screen.setContentsMargins(0, 0, 0, 0)
        self.caption = QLabel()
        self.caption.setFont(pixels(18))
        self.caption.setObjectName("caption")
        self.caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview = make_preview(self.caption.setText)
        screen.addWidget(self.preview)
        layout.addWidget(frame)
        layout.addWidget(self.caption)

        self.rows = QVBoxLayout()
        self.rows.setSpacing(0)
        self.rows.setContentsMargins(0, 0, 0, 0)
        inside = QWidget()
        inside.setObjectName("rows")
        outer = QVBoxLayout(inside)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addLayout(self.rows)
        outer.addStretch(1)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scroll.setWidget(inside)
        layout.addWidget(self.scroll, 1)

        self.about = QLabel()
        self.about.setObjectName("about")
        self.about.setWordWrap(True)
        self.about.setFixedHeight(44)
        self.about.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.about)

    def add(self, row: Row | Pictures, scene: str = "") -> None:
        def looked_at() -> None:
            self.about.setText(row.about)
            self.scroll.ensureWidgetVisible(row, 0, 4)
            if self.preview.scene != scene:
                self.preview.show_scene(scene)

        row.looked_at = looked_at
        self.rows.addWidget(row)
        if self.rows.count() == 1:
            self.about.setText(row.about)
            self.preview.scene = scene

    def refresh(self) -> None:
        for i in range(self.rows.count()):
            self.rows.itemAt(i).widget().refresh()


ON_OFF = [(True, "On"), (False, "Off")]


class SettingsWindow(QDialog):
    def __init__(self, ward: Ward) -> None:
        super().__init__(mw)
        self.ward = ward
        self.record = ward.chart.record
        self.level = ward.chart.level
        self.setWindowTitle("Ward Round settings")
        self.setObjectName("wardRoundSettings")
        self.setStyleSheet(self.style_sheet())

        side = QVBoxLayout()
        side.setContentsMargins(0, 18, 0, 14)
        side.setSpacing(2)
        self.pages = QStackedWidget()
        self.tabs: list[Tab] = []
        for title, picture, make in (
            ("The ward", "p_sit0", self.ward_page),
            ("Your doctor", f"doc{self.level}{chosen.sex}", self.doctor_page),
            ("Deck screen", "monitor", self.deck_screen_page),
            ("Finishing", "exit", self.finish_page),
            ("Days and decks", "chart3", self.days_page),
        ):
            if not self.record and make in (self.deck_screen_page, self.days_page):
                continue  # it broke while opening, so there are no days to show
            index = self.pages.addWidget(make())
            tab = Tab(title, picture, lambda index=index: self.turn_to(index))
            self.tabs.append(tab)
            side.addWidget(tab)
        side.addStretch(1)
        for title, act in (
            ("How it works", lambda: how_it_works(ward.chart.reached)),
            ("Reset", self.reset),
        ):
            line = QHBoxLayout()
            line.setContentsMargins(14, 4, 14, 0)
            line.addWidget(Button(title, act))
            side.addLayout(line)

        done = QHBoxLayout()
        done.setContentsMargins(20, 0, 20, 14)
        note = QLabel("Everything is saved as you choose it.")
        note.setObjectName("about")
        done.addWidget(note, 1)
        done.addWidget(Button("Done", self.accept, main=True))
        right = QVBoxLayout()
        right.setSpacing(0)
        right.addWidget(self.pages, 1)
        right.addLayout(done)

        sidebar = QWidget()
        sidebar.setObjectName("side")
        sidebar.setFixedWidth(196)
        sidebar.setLayout(side)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(sidebar)
        layout.addLayout(right, 1)
        room = mw.screen().availableGeometry()
        self.resize(min(940, room.width() - 40), min(720, room.height() - 60))
        self.turn_to(0)

    @staticmethod
    def style_sheet() -> str:
        def c(name: str) -> str:
            return colour(name).name()

        return f"""
#wardRoundSettings, #rows, QScrollArea {{ background: {c("window")}; }}
#side {{ background: {c("side")}; }}
#screen {{ border: 3px solid {c("ink")}; }}
#caption, #about {{ color: {c("text")}; }}
"""

    def turn_to(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        for i, tab in enumerate(self.tabs):
            tab.open = i == index
            tab.update()

    def done(self, result: int) -> None:
        # Also when closed with Escape or the window's own button
        for i in range(self.pages.count()):
            preview = self.pages.widget(i).preview
            preview.timer.stop()
            if isinstance(preview, DeckScreenPreview):
                preview.cleanup()
        super().done(result)
        self.deleteLater()

    # Changing things
    ######################################################################

    def change(self, **options) -> None:
        self.ward.change(**options)
        page = self.pages.currentWidget()
        page.preview.show_scene(page.preview.scene)
        self.tabs[1].picture = f"doc{self.level}{chosen.sex}"
        self.tabs[1].update()

    def pick(self, name: str) -> Callable[[object], None]:
        return lambda value: self.change(**{name: value})

    def switch(self, page: Page, name: str, title: str, about: str, options=None) -> None:
        row = Choice(
            title, about, options or ON_OFF, lambda: getattr(chosen, name), self.pick(name)
        )
        page.add(row, name)

    def reset(self) -> None:
        if not askUser(
            "Put every setting back to how it was when you installed Ward Round?\n\n"
            "Your cleared days, grade, leave and decks stay as they are.",
            parent=self,
            defaultno=True,
        ):
            return
        self.change(**{field.name: field.default for field in fields(Options)})
        for i in range(self.pages.count()):
            self.pages.widget(i).refresh()

    # The pages
    ######################################################################

    def ward_page(self) -> Page:
        page = Page(lambda caption: WardPreview(caption, self.level))
        sizes = [("small", "Small"), ("medium", "Medium"), ("large", "Large"), (None, "Hidden")]

        def choose_size(size: object) -> None:
            self.change(**({"hidden": True} if size is None else {"hidden": False, "size": size}))

        page.add(
            Choice(
                "Size",
                "How big the ward is under your cards.",
                sizes,
                lambda: None if chosen.hidden else chosen.size,
                choose_size,
            ),
            "size",
        )
        page.add(
            KeyRow(
                "Key to hide or show it",
                "Works while you review. Press Enter, then the key you want, or Backspace for none.",
                self.pick("shortcut"),
            ),
            "size",
        )
        self.switch(
            page,
            "one_ward",
            "Wards",
            "A ward for each deck, or one that carries on when you change decks.",
            [(False, "One for each deck"), (True, "One for all decks")],
        )
        self.switch(
            page,
            "pace",
            "Cards to a patient",
            "Fewer cards means the doctor moves on sooner. It also changes how many patients "
            "you've seen, but not your cleared days or grade.",
            [(3, "3 cards"), (5, "5 cards"), (10, "10 cards")],
        )
        every = sorted({*COFFEES, chosen.coffee})  # with any number set by hand
        self.switch(
            page,
            "coffee",
            "Coffee breaks",
            "The doctor stops at a coffee machine after this many patients, as a nudge to take "
            "a break yourself.",
            [(n, f"Every {n} patients" if n else "Off") for n in every],
        )
        self.switch(
            page,
            "bubbles",
            "Speech bubbles",
            "What the doctor is up to after each answer. The coffee break keeps its bubble.",
        )
        page.add(
            Choice(
                "Movement",
                "The doctor walking between beds, the wave, the stamp and the confetti.",
                ON_OFF,
                allowed,
                lambda on: self.change(motion="on" if on else "off"),
            ),
            "motion",
        )
        return page

    def doctor_page(self) -> Page:
        page = Page(lambda caption: DoctorPreview(caption, self.level, self.ward.chart.reached))

        page.add(
            Pictures(
                "Your doctor",
                "This is you on the ward, on your ID card and on the finish screen. "
                "The uniform comes with your grade.",
                [("male", "Male"), ("female", "Female")],
                "doctor",
                self.pick("doctor"),
                lambda p, at, doctor: draw_doctor(p, at, doctor, self.level),
            )
        )
        if self.record:
            page.add(
                Action(
                    "Your career so far",
                    "The race to your next grade, and every change so far.",
                    lambda: "Open",
                    lambda: career_so_far(self.record),
                )
            )
        return page

    def deck_screen_page(self) -> Page:
        page = Page(lambda caption: DeckScreenPreview(caption, self.ward.chart))
        self.switch(
            page, "chart", "Chart and ID card", "Your days, your grade and what's coming up."
        )
        self.switch(
            page,
            "ahead",
            "The chart shows",
            "More of what you've done, or more of the reviews still to come.",
            [
                (5, "6 months back, 1 ahead"),
                (10, "4 months back, 2 ahead"),
                (15, "3 months back, 3 ahead"),
            ],
        )
        self.switch(
            page,
            "width",
            "Width",
            "For the chart, ID card and monitor. Match your deck list, or pick a share of the window.",
            [
                (0, "Match deck list"),
                *((share, f"{share}% of window") for share in CHOICES["width"][1:]),
            ],
        )
        self.switch(
            page,
            "stats",
            "Streak and averages",
            "The line of numbers at the bottom. It goes away with the chart.",
        )
        self.switch(
            page,
            "monitor",
            "Monitor and sticky note",
            "How much you remember against your target, and patients seen this week.",
        )
        return page

    def finish_page(self) -> Page:
        page = Page(lambda caption: FinishPreview(caption, self.level))
        screens = [
            ("exit", "The way out"),
            ("outside", "The hospital"),
            ("ward", "The ward"),
            ("turns", "All in turn"),
            ("off", "Just Anki"),
        ]
        for name, title, about in (
            (
                "ward_clear",
                "Ward clear: one deck done",
                "What you see when you finish a deck and others still have cards due. "
                "All in turn shows a different one each time.",
            ),
            (
                "day_clear",
                "Day clear: every deck done",
                "What you see once every deck is done. To have the same screen every time, "
                "pick the same one here and for Ward clear.",
            ),
        ):
            pictures = Pictures(
                title, about, screens, name, self.pick(name), draw_finish, headed=True
            )
            page.add(pictures, "day" if name == "day_clear" else "")
        self.switch(page, "confetti", "Confetti", "For a cleared ward. It needs Movement to be on.")
        return page

    def days_page(self) -> Page:
        page = Page(lambda caption: DaysPreview(caption, self.record))
        page.add(
            Action(
                "Leave",
                "For exams, placements and holidays. Your grade and streak wait for you.",
                self.leave_words,
                lambda: self.ask_leave(page),
            )
        )
        page.add(
            Action(
                "Desired retention",
                "How likely you want to be to remember a card when it comes up. It's one of "
                "Anki's own settings, kept with each deck, so this opens it there.",
                self.retention_words,
                self.open_retention,
            )
        )
        page.add(
            Action(
                "Phone widgets",
                "Send your round, grade, streak and leave to a private web address, for widgets on "
                "your phone's home screen to read. Never anything from a card.",
                self.phone_words,
                lambda: self.set_up_phone(page),
            )
        )
        for deck in self.top_decks():
            page.add(
                Choice(
                    deck.name,
                    "Leave out decks you've stopped studying, so they don't keep you from "
                    "clearing a day.",
                    [(True, "Counts"), (False, "Left out")],
                    lambda did=deck.id: did not in self.record.left_out,
                    lambda _on, did=deck.id: self.toggle_deck(did),
                )
            )
        return page

    @staticmethod
    def top_decks() -> list:
        decks = mw.col.decks.all_names_and_ids(skip_empty_default=True, include_filtered=False)
        return [deck for deck in decks if "::" not in deck.name]

    def toggle_deck(self, did: int) -> None:
        self.ward.chart.toggle_deck(did)
        self.pages.currentWidget().preview.show_scene("")

    def leave_words(self) -> str:
        now = today(mw.col)
        for first, last in self.record.leave:
            if last >= now:
                return f"{first.day} {first:%b} to {last.day} {last:%b}"
        return "None booked"

    def ask_leave(self, page: Page) -> None:
        self.ward.ask_leave(self)
        page.refresh()
        page.preview.show_scene("")

    def phone_words(self) -> str:
        phone = self.ward.phone
        return "Off" if not phone.ready else phone.saved.get("problem") and "Needs a look" or "On"

    def set_up_phone(self, page: Page) -> None:
        PhoneWindow(self.ward, self).exec()
        page.refresh()

    def retention_words(self) -> str:
        if not mw.col.get_config("fsrs", False):
            return "FSRS is off in Anki"
        wanted = sorted({target(mw.col, {deck.id: 1}) for deck in self.top_decks()})
        if not wanted:
            return "Open"
        return f"{wanted[0]}%" if len(wanted) == 1 else f"{wanted[0]}% to {wanted[-1]}%"

    def open_retention(self) -> None:
        decks = self.top_decks()
        if len(decks) < 2:
            self.open_deck_options(decks[0].id if decks else mw.col.decks.get_current_id())
            return
        menu = QMenu(self)
        for deck in decks:
            action = menu.addAction(deck.name.replace("&", "&&"))
            action.triggered.connect(lambda _checked, did=deck.id: self.open_deck_options(did))
        menu.popup(QCursor.pos())

    def open_deck_options(self, did: int) -> None:
        self.accept()  # Anki's window can't be used while this one is open
        QTimer.singleShot(0, lambda: display_options_for_deck_id(did))
