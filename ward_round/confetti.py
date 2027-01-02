"""A short burst of pixel confetti for a cleared ward."""

from __future__ import annotations

import random

from aqt.qt import QColor, QPainter, QRectF, QTimer, QWidget

COLOURS = ("#c8403c", "#f4c65a", "#5ba97f", "#5b8bda", "#8a5cc4", "#ff9fb2")
FRAME_MS = 33
SECONDS = 2.6
PIECES = 70
DRAG = 1.6  # how fast a piece loses its first push, per second


def thrown(left: float, right: float, height: float) -> list[tuple]:
    """Every piece, as it leaves one side or the other."""
    width = right - left
    pieces = []
    for i in range(PIECES):
        side = 1 if i % 2 else -1
        pieces.append(
            (
                left if side == 1 else right,
                side * width * random.uniform(0.1, 1.0) * DRAG,
                height * random.uniform(0.35, 0.8),  # where it starts from
                -height * random.uniform(0.6, 2.4),
                height * random.uniform(0.45, 0.8),  # how fast it falls
                random.choice(COLOURS),
                random.random(),
            )
        )
    return pieces


class Confetti:
    """Thrown up from both sides of a scene, in pixels of its artwork."""

    def __init__(self, widget: QWidget, draw_again) -> None:
        self._draw_again = draw_again
        self._time = SECONDS
        self._pieces: list[tuple] = []
        self._timer = QTimer(widget)
        self._timer.setInterval(FRAME_MS)
        self._timer.timeout.connect(self._tick)

    @property
    def flying(self) -> bool:
        return self._time < SECONDS

    def throw(self, left: float, right: float, height: float) -> None:
        self._pieces = thrown(left, right, height)
        self._time = 0.0
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()
        self._time = SECONDS

    def _tick(self) -> None:
        self._time += FRAME_MS / 1000
        if not self.flying:
            self._timer.stop()
        self._draw_again()

    def draw(self, p: QPainter) -> None:
        # web/sheet.js does the same in the page
        if not self.flying:
            return
        t = self._time
        pushed = (1 - 2.718 ** (-DRAG * t)) / DRAG
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setOpacity(min(1.0, (SECONDS - t) / 0.6))
        for x, across, y, up, fall, colour, spin in self._pieces:
            # turning over as it falls: flat, then edge on
            flat = int(t * 6 + spin * 4) % 2
            size = (3, 2) if flat else (2, 3) if spin > 0.5 else (3, 1)
            p.fillRect(
                QRectF(round(x + across * pushed), round(y + up * pushed + fall * t * t), *size),
                QColor(colour),
            )
        p.restore()
