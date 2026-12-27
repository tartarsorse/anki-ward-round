"""The monitor and sticky note under the chart."""

from __future__ import annotations

import html
from datetime import date, timedelta

from aqt import mw

from .career import monday_of
from .days import cards_per_day, today
from .guard import Guarded, careful
from .options import chosen
from .recall import ENOUGH, Recall, recall_between

DAYS = 30
# The case fills the width, so its edges line up with the chart above.
CASE_LEFT, WIDTH, HEIGHT = 44.5, 517, 126

# the part of the screen the line is drawn on
LEFT, RIGHT = 72, 316
TOP, BOTTOM = 36, 98

STYLE = """
<style>
#ward-round .monitor{--wr-case:#6e7689;--wr-screen:#101f1b;--wr-beat:#6fe3a0;--wr-dim:#4fae83;
--wr-note:#f7e38b;--wr-note-ink:#4a4458;margin-top:6px}
.night-mode #ward-round .monitor,.nightMode #ward-round .monitor{--wr-case:#565d6e;--wr-screen:#0b1613;
--wr-note:#d9c369;--wr-note-ink:#2b2633}
#ward-round .monitor .beat{fill:var(--wr-beat)}
#ward-round .monitor .dim{fill:var(--wr-dim)}
#ward-round .monitor .note text{fill:var(--wr-note-ink);text-anchor:middle}
</style>"""


def line(recall: Recall, first: date) -> str:
    """The last month's recall, with the target as a dotted line."""
    shown = [*recall.days.values(), recall.target]
    low = max(0, min(min(shown), recall.target - 10) - 2)

    def y(percent: float) -> float:
        return round(BOTTOM - (percent - low) / (100 - low) * (BOTTOM - TOP), 1)

    parts = [
        f'<path d="M{LEFT} {y(recall.target)}H{RIGHT}" stroke="var(--wr-dim)" '
        'stroke-width="2" stroke-dasharray="3 5"/>'
    ]
    points = [
        (round(LEFT + (day - first).days * (RIGHT - LEFT) / (DAYS - 1), 1), y(percent))
        for day, percent in recall.days.items()
        if day >= first
    ]
    if len(points) > 1:
        path = " ".join(f"{x},{height}" for x, height in points)
        parts.append(
            f'<polyline points="{path}" fill="none" stroke="var(--wr-beat)" '
            'stroke-width="3" stroke-linejoin="round"/>'
        )
    elif points:
        x, height = points[0]
        parts.append(
            f'<rect x="{x - 3}" y="{height - 3}" width="6" height="6" fill="var(--wr-beat)"/>'
        )
    return "".join(parts)


def draw(recall: Recall, cards: int, first: date) -> str:
    """`cards` are this week's. The recall is the last month's, from `first`."""
    patients = cards // chosen.pace
    percent = recall.percent
    if percent is None:
        about = (
            f"Your recall shows here after {ENOUGH} older cards in {DAYS} days, and you've "
            f"done {recall.asked:,}. It isn't a daily target"
        )
    else:
        about = (
            f"You got {recall.right:,} of {recall.asked:,} older cards right "
            f"first time in the last {DAYS} days"
        )
    patients_label = "patient seen" if patients == 1 else "patients seen"
    cards_label = "card" if cards == 1 else "cards"
    seen = f"{cards:,} {cards_label} since Monday, {chosen.pace} to a patient"
    return f"""<svg class="monitor" viewBox="{CASE_LEFT} 0 {WIDTH} {HEIGHT}" role="img"
aria-label="Recall {"not known yet" if percent is None else f"{percent}%"}, target {recall.target}%. \
{patients:,} {patients_label} this week, {cards:,} {cards_label}.">
<g><title>{html.escape(about)}</title>
<rect x="46" y="14" width="514" height="106" fill="var(--wr-case)" stroke="var(--wr-ink)" stroke-width="3"/>
<rect x="56" y="24" width="494" height="86" fill="var(--wr-screen)"/>
{line(recall, first)}
<text class="beat" x="338" y="46" style="font-size:18px">RECALL %</text>
<text class="beat" x="338" y="78" style="font-size:38px">{"--" if percent is None else percent}</text>
<text class="dim" x="338" y="100" style="font-size:18px">TARGET {recall.target}</text></g>
<g class="note" transform="rotate(3 494 56)"><title>{html.escape(seen)}</title>
<rect x="433" y="8" width="122" height="96" fill="var(--wr-note)" stroke="var(--wr-note-ink)" stroke-width="3"/>
<text x="494" y="38" style="font-size:32px">{patients:,}</text>
<text x="494" y="58" style="font-size:19px">{patients_label}</text>
<text x="494" y="76" style="font-size:19px">this week</text>
<text x="494" y="95" style="font-size:16px">({cards:,} {cards_label})</text></g></svg>"""


class Monitor(Guarded):
    @careful
    def render(self) -> str | None:
        """The HTML, or None if it's switched off or has broken."""
        if not chosen.monitor:
            return None
        now = today(mw.col)
        first = now - timedelta(DAYS - 1)
        monday = monday_of(now)
        cards = sum(n for day, n in cards_per_day(mw.col, monday).items() if day >= monday)
        return STYLE + draw(recall_between(mw.col, first, now + timedelta(1)), cards, first)
