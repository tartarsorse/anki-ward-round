"""The pictures to share, in a window that can save or copy them.

web/pictures.js draws them. This gives it what to draw, and gets the finished
picture back. Nothing is sent anywhere.
"""

from __future__ import annotations

import base64
import json
from datetime import date

from aqt import mw
from aqt.qt import QApplication, QDialog, QImage, QVBoxLayout, QWebEngineSettings
from aqt.theme import theme_manager
from aqt.utils import getSaveFile, showWarning, tooltip
from aqt.webview import AnkiWebView

from .career import GRADES, NEEDED
from .motion import allowed
from .news import COMING, Change, News
from .options import chosen

NAMES = {
    "clear": "ward-clear",
    "coming": "new-rank",
    "up": "promoted",
    "down": "demoted",
}

PAGE = """
<style>
@font-face{font-family:'Ward Round';src:url('%(art)s/Jersey10-Regular.ttf')}
html,body{margin:0!important;height:100%%;overflow:hidden;background:#1a1c2e!important}
body{display:flex;flex-direction:column;align-items:center}
#picture{flex:0 1 auto;min-height:0;max-width:100%%;margin:auto}
#buttons{display:flex;gap:10px;box-sizing:border-box;width:100%%;height:72px;padding:12px;flex:none}
#buttons button{flex:1;margin:0;border:0;border-radius:0;box-shadow:none;cursor:pointer;
font:24px/1 'Ward Round',Arial,sans-serif;background:#3a3552;color:#fffdf7}
#buttons button:first-child{background:#f4c65a;color:#2b2640}
#buttons button:focus-visible{outline:3px solid #7dffa8}
</style>
<canvas id="picture" width="1080" height="1144"></canvas><div id="buttons"></div>
<script src="%(web)s/letters.js"></script>
<script src="%(web)s/pictures.js"></script>
<script>show("%(art)s", %(what)s).catch((fault) => pycmd("fault:" + fault));</script>"""


def spoken(day: date) -> str:
    return f"{day.day} {day:%B} {day.year}"


def patients_and_cards(cards: int) -> tuple[str, str]:
    return f"{-(-cards // chosen.pace):,}", f"{cards:,}"


class PictureWindow(QDialog):
    def __init__(self, kind: str, level: int, before: int, day: date, words: dict) -> None:
        super().__init__(mw.app.activeWindow() or mw)
        self.name = f"ward-round-{NAMES[kind]}-{day.isoformat()}.png"
        self.state = ""  # what the page last said, for the tests
        self.setWindowTitle("Ward Round")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.web = AnkiWebView(self, title="ward round picture")
        # see Chart.keep_colours
        settings = self.web.page().settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.ForceDarkMode, False)
        self.web.set_bridge_command(self.on_message, self)
        layout.addWidget(self.web)
        what = {
            "kind": kind,
            "rank": level,
            "before": before,
            "name": GRADES[level],
            "beforeName": GRADES[before],
            "sex": chosen.sex,
            "date": spoken(day),
            "night": theme_manager.night_mode,
            "confetti": chosen.confetti,
            "moving": allowed(),
            **words,
        }
        files = f"/_addons/{mw.addonManager.addonFromModule(__name__)}"
        page = {"art": f"{files}/art", "web": f"{files}/web", "what": json.dumps(what)}
        self.web.stdHtml(PAGE % page, context=self)
        # the picture is 4 wide to 5 tall, with the buttons under it
        height = min(660, mw.screen().availableGeometry().height() - 80)
        self.resize(round((height - 72) * 0.8), height)
        self.finished.connect(lambda _result: self.web.cleanup())

    def on_message(self, message: str) -> None:
        what, _, rest = message.partition(":")
        self.state = what
        if what == "done":
            self.accept()
        elif what == "fault":
            print(f"Ward Round: the picture couldn't be drawn: {rest}")
            showWarning("Ward Round couldn't draw this picture.", parent=self)
            self.reject()
        elif what in ("save", "copy"):
            png = base64.b64decode(rest.partition(",")[2])
            self.save(png) if what == "save" else self.copy(png)

    def save(self, png: bytes) -> None:
        path = getSaveFile(self, "Save picture", "wardRoundPictures", "Picture", ".png", self.name)
        if not path:
            return
        try:
            with open(path, "wb") as file:
                file.write(png)
        except OSError as fault:
            showWarning(f"The picture couldn't be saved there. {fault}", parent=self)
        else:
            tooltip("Picture saved", parent=self)

    def copy(self, png: bytes) -> None:
        QApplication.clipboard().setImage(QImage.fromData(png))
        tooltip("Picture copied", parent=self)


def ward_clear(level: int, day: date, cards: int, right: str, streak: int) -> PictureWindow:
    patients, all_cards = patients_and_cards(cards)
    words = {"patients": patients, "cards": all_cards, "right": right, "streak": f"{streak:,}"}
    return PictureWindow("clear", level, level, day, words)


def rank_change(news: News, change: Change, today: date) -> PictureWindow:
    patients, cards = patients_and_cards(news.cards_for(change))
    words = {
        "cleared": change.cleared,
        "seen": f"{patients} patients ({cards} cards)",
        "needed": NEEDED[change.before],
        "day": news.starts(change).upper(),
    }
    # a promotion still to come is dated the day it was earned
    day = today if change.kind == COMING else change.day
    return PictureWindow(change.kind, change.level, change.before, day, words)
