"""Where the ward and the handover sheet go in Anki's window."""

from __future__ import annotations

from aqt import mw
from aqt.qt import QWidget


def row_of(widget: QWidget) -> int:
    """The row of Anki's window that a widget is in, or -1.

    Other add-ons can move Anki's page or buttons into a box of their own, to
    put a panel beside them. The box is then what has the row.
    """
    while widget:
        row = mw.mainLayout.indexOf(widget)
        if row >= 0:
            return row
        widget = widget.parentWidget()
    return -1


def put_under_page(widget: QWidget) -> None:
    """Under Anki's page and above its buttons, or else at the very bottom."""
    layout = mw.mainLayout
    page, buttons = row_of(mw.web), row_of(mw.bottomWeb)
    now = layout.indexOf(widget)
    if page < now < buttons:
        return
    if now >= 0:
        layout.removeWidget(widget)
        page, buttons = row_of(mw.web), row_of(mw.bottomWeb)
    layout.insertWidget(buttons if buttons > page else layout.count(), widget)
