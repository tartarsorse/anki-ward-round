"""The small windows under Tools > Ward Round."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING

from aqt import mw
from aqt.qt import (
    QApplication,
    QDate,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
    qconnect,
)
from aqt.utils import openLink, showText, tooltip

from .career import GRADES, NEEDED, ONE, WINDOW
from .days import Record, today
from .options import chosen

if TYPE_CHECKING:
    from . import Ward

HOW_IT_WORKS = f"""<h3>On the ward</h3>
<p>Five cards make one patient, unless you change that in the settings. A learning card counts
each time you get it right, for as many steps as it has today. Press Again and the patient waits until you get that card right. The ward follows Anki's own review log, so undo and closing halfway are safe, and it
never changes your cards.</p>
<p>New cards are ED patients and due cards are on the ward. For ED to come first, set Deck
Options &gt; Display Order &gt; New/review order to show new cards before reviews. If they're
mixed, the round stays on one ward. Cards you were already learning count wherever you are.</p>
<p>The ward grows through the day. Unsuspend cards after you've started and more patients come
in, by ambulance if they're new. Patients you've already seen stay as they were.</p>
<p>Each deck you open has its own ward. Or choose one ward for
all your decks in the settings: the doctor carries on where they were when you switch decks,
and you get the handover sheet once nothing is due in any of them. Decks you've left out keep a ward of their own.
Another deck's new cards join when you open it.</p>
<p>The patients you see in ED today are on your ward tomorrow, once their cards come due.</p>
<p>If the walking, the stamp and the confetti are too much, turn off Movement in the
settings.</p>
<h3>Cleared days</h3>
<p>A day is cleared when no reviews are due and nothing is left in learning, in every deck that
counts. Clearing one deck gets that ward stamped and shows you the way out, but the day waits
for the rest. Once every deck is done, you're outside the hospital. To leave out decks you've
stopped studying, see Days and decks in the settings. New cards you haven't started don't count against
you.</p>
<p>Once a day is cleared it stays cleared, even if more cards turn up later. If you finish on
your phone, sync this computer the same day.</p>
<h3>The chart</h3>
<p>It shows about four months back and two ahead, or as you choose in the settings. Days you
cleared are green. Days you studied but didn't clear are yellow, and still count as missed for your
grade. Both get darker with more cards. Red is a day with no cards done.</p>
<p>On days still to come, a dot shows how many reviews are due so far, and a bigger dot means
more. Point at any day for the numbers.</p>
<h3>Your grade</h3>
<p>It is how many of the last {WINDOW} days you cleared: {
    ", ".join(f"{need} for {grade}" for grade, need in list(zip(GRADES, NEEDED))[1:])
}. It's checked every Monday, so it moves once a week at most.</p>
<p>The bar under the chart is the race for the {WINDOW} days that count on Monday. Days you
clear fill it green from the left, and days you miss fill it red from the right, with
yellow next to the red for those you studied but didn't clear. Green reaching the green arrow moves you up. Reach the yellow dashes and you keep your grade, but stop at the red
arrow or before it and you drop.</p>
<p>If you get fewer older cards right than your target, by more than 5 points over two weeks,
you can't move up until that recovers. It never moves you down.</p>
<h3>Shift swaps and leave</h3>
<p>Seven days in a row earns a shift swap, and you can hold two. Miss a day and a swap keeps
your streak going. The day still isn't a cleared one for your grade.</p>
<p>Leave is for exams and placements. Those days are skipped when your grade and streak are
counted.</p>"""


def nice(day: date) -> str:
    return f"{day.day} {day:%B} {day.year}"


def how_it_works() -> None:
    showText(HOW_IT_WORKS, type="html", title="How Ward Round works", minWidth=560)


class LeaveWindow(QDialog):
    """Dates for exams, placements or a holiday."""

    def __init__(self, record: Record, parent: QWidget | None = None) -> None:
        super().__init__(parent or mw)
        self.record = record
        self.now = today(mw.col)
        self.setWindowTitle("Leave")
        current = [(a, b) for a, b in record.leave if b >= self.now]
        first, last = current[0] if current else (self.now, self.now + timedelta(6))

        layout = QVBoxLayout(self)
        about = QLabel(
            "Your grade and streak are paused while you're on leave. "
            "Any day you clear anyway still counts."
        )
        about.setWordWrap(True)
        layout.addWidget(about)
        form = QFormLayout()
        self.first = self.picker(first)
        self.last = self.picker(last)
        form.addRow("First day", self.first)
        form.addRow("Last day", self.last)
        layout.addLayout(form)
        # Leave that has begun keeps its first day, and none can start in the past
        self.first.setEnabled(first >= self.now)
        self.first.setMinimumDate(min(first, self.now))
        self.last.setMinimumDate(max(first, self.now))
        qconnect(self.first.dateChanged, self.last.setMinimumDate)

        buttons = QDialogButtonBox()
        buttons.addButton("Save", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("Close", QDialogButtonBox.ButtonRole.RejectRole)
        if current:
            started = first < self.now
            end = buttons.addButton(
                "Back at work today" if started else "Cancel leave",
                QDialogButtonBox.ButtonRole.DestructiveRole,
            )
            qconnect(end.clicked, self.end_leave)
        qconnect(buttons.accepted, self.save)
        qconnect(buttons.rejected, self.reject)
        layout.addWidget(buttons)

    @staticmethod
    def picker(day: date) -> QDateEdit:
        edit = QDateEdit(QDate(day.year, day.month, day.day))
        edit.setCalendarPopup(True)
        edit.setDisplayFormat("ddd d MMM yyyy")
        return edit

    def past(self) -> list[tuple[date, date]]:
        """Leave already taken, including the days so far of any current leave."""
        yesterday = self.now - ONE
        return [(a, min(b, yesterday)) for a, b in self.record.leave if a <= yesterday]

    def save(self) -> None:
        first, last = self.first.date().toPyDate(), self.last.date().toPyDate()
        finished = [(a, b) for a, b in self.record.leave if b < self.now]
        self.record.leave = [*finished, (first, last)]
        self.record.save()
        tooltip(f"On leave from {nice(first)} to {nice(last)}")
        self.accept()

    def end_leave(self) -> None:
        self.record.leave = self.past()
        self.record.save()
        self.accept()


# GitHub's own page for this, with the name and the one permission filled in
NEW_TOKEN = "https://github.com/settings/tokens/new?scopes=gist&description=Ward+Round+widgets"


class PhoneWindow(QDialog):
    """Turns the status file for phone widgets on and off. See phone.py."""

    def __init__(self, ward: Ward, parent: QWidget | None = None) -> None:
        super().__init__(parent or mw)
        self.ward = ward
        self.phone = ward.phone
        self.setWindowTitle("Phone widgets")
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        layout.addWidget(
            self.words(
                "Each time Anki syncs or closes, this sends today's round, your grade, your "
                "streak and the dates of any leave to a web address, for widgets on your phone "
                "to read. It's only numbers, dates and labels, never anything from a card."
            )
        )
        layout.addWidget(
            self.words(
                "The address is a secret gist on your GitHub account. It isn't listed anywhere, "
                "but anyone who has the address can read it, along with earlier versions."
            )
        )
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self.token = QLineEdit()
        self.token.setEchoMode(QLineEdit.EchoMode.Password)
        get_token = QPushButton("Get a token")
        get_token.setToolTip(
            "Opens GitHub in your browser. The token only needs the gist permission."
        )
        qconnect(get_token.clicked, lambda: openLink(NEW_TOKEN))
        form.addRow("GitHub token", self.side_by_side(self.token, get_token))
        self.address = QLineEdit()
        self.address.setReadOnly(True)
        self.address.setPlaceholderText("Appears here once it's on")
        self.copy = QPushButton("Copy")
        qconnect(self.copy.clicked, self.copy_address)
        form.addRow("Address", self.side_by_side(self.address, self.copy))
        layout.addLayout(form)
        self.news = self.words("")
        layout.addWidget(self.news)

        buttons = QDialogButtonBox()
        self.send = buttons.addButton("Turn on", QDialogButtonBox.ButtonRole.ActionRole)
        self.stop = buttons.addButton("Turn off", QDialogButtonBox.ButtonRole.DestructiveRole)
        close = buttons.addButton("Close", QDialogButtonBox.ButtonRole.RejectRole)
        for button in (get_token, self.copy, self.stop, close):
            button.setAutoDefault(False)
        self.send.setDefault(True)
        qconnect(self.send.clicked, self.turn_on)
        qconnect(self.stop.clicked, self.turn_off)
        qconnect(buttons.rejected, self.reject)
        qconnect(self.token.textChanged, lambda _text: self.refresh())
        layout.addWidget(buttons)
        self.phone.changed = self.sent
        self.refresh()

    @staticmethod
    def words(text: str) -> QLabel:
        label = QLabel(text)
        label.setWordWrap(True)
        return label

    @staticmethod
    def side_by_side(field: QLineEdit, button: QPushButton) -> QHBoxLayout:
        line = QHBoxLayout()
        line.addWidget(field, 1)
        line.addWidget(button)
        return line

    def refresh(self) -> None:
        saved, on = self.phone.saved, self.phone.ready
        has_token = bool(saved.get("token"))
        self.token.setPlaceholderText(
            "Saved on this computer" if has_token else "Paste it here. It stays on this computer"
        )
        self.address.setText(saved.get("address", ""))
        self.address.setCursorPosition(0)
        self.copy.setEnabled(bool(saved.get("address")))
        self.send.setText("Send now" if on else "Turn on")
        typed = bool(self.token.text().strip())
        self.send.setEnabled((has_token or typed) and not self.phone.sending)
        self.stop.setEnabled((on or has_token) and not self.phone.sending)
        if self.phone.sending:
            news = "Sending..."
        elif saved.get("problem"):
            news = f"{saved['problem']}."
        elif on and saved.get("sent"):
            news = f"Last sent {datetime.fromtimestamp(saved['sent']):%d %b, %H:%M}."
        else:
            news = "Off. Nothing is sent."
        self.news.setText(news)

    def turn_on(self) -> None:
        self.phone.turn_on(self.token.text().strip())
        self.token.clear()
        self.refresh()

    def sent(self) -> None:
        """Called when a send is over, whether or not it got through."""
        if self.phone.saved.get("gist") and not self.phone.saved.get("problem"):
            if not chosen.phone:
                self.ward.change(phone=True)
        self.refresh()

    def turn_off(self) -> None:
        self.phone.forget()
        self.ward.change(phone=False)
        self.refresh()

    def copy_address(self) -> None:
        QApplication.clipboard().setText(self.address.text())
        tooltip("Copied", parent=self)

    def done(self, result: int) -> None:
        self.phone.changed = lambda: None
        super().done(result)
