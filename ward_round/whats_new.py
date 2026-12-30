"""A window that shows what's new, once after an update.

For a version worth showing, change VERSION and FEATURES. Its pictures are
art/new_<name>.png, with a dark one in art/new_<name>N.png, made by the "new"
scenario in tests/driver/pictures.py. They only have the first rank in them, as
the others are a secret until they're reached.
"""

from __future__ import annotations

from aqt import gui_hooks, mw
from aqt.qt import QDialog, QTimer, QVBoxLayout, QWebEngineSettings
from aqt.theme import theme_manager
from aqt.utils import openLink
from aqt.webview import AnkiWebView

from .chart import STYLE
from .days import KEY as RECORD_KEY
from .guard import Guarded, careful

KEY = "wardRoundWhatsNew"  # the last version shown, which syncs so that it's only seen once
VERSION = "1.12"
CHANGES = "https://github.com/tartarsorse/anki-ward-round/blob/main/CHANGELOG.md"
SOON_MS = 1000  # once Anki has opened
TRIES = 60

# (picture, title, words)
FEATURES = (
    (
        "card",
        "Your rank has news",
        "When you're promoted or demoted, a question mark waits on your ID card. Click it to see "
        "what happened.",
    ),
    (
        "sheet",
        "Hear early about Monday",
        "Clear enough days for a new rank and a mystery badge turns up beside the handover sheet.",
    ),
    (
        "share",
        "Pictures to share",
        "Press Share on the handover sheet for a picture of your cleared ward. New ranks get one "
        "too. Nothing from your cards is in them.",
    ),
    (
        "career",
        "Your career so far",
        "Every change is on a timeline that you can play again. Ranks you haven't reached yet are "
        "a secret. It's in Tools, under Ward Round.",
    ),
)
ALSO = (
    "Finishing a deck to its daily limit now clears it.",
    "Days you finish on your phone count, up to two weeks back.",
    "Leave can start in the past, if you forgot to book it.",
    "You drop one rank at a time at most, and recall no longer affects your rank.",
)

LOOK = """
<style>
html,body{margin:0!important}
#ward-round.new{box-sizing:border-box;width:auto;max-width:640px;margin:0 auto;padding:22px 28px 26px}
.new h1{margin:0 0 18px;font-size:38px;line-height:1;font-weight:normal;text-align:center;color:var(--wr-strong)}
.new section{display:grid;grid-template-columns:270px 1fr;gap:20px;align-items:center;margin-bottom:18px}
.new section img{display:block;box-sizing:border-box;width:270px;height:200px;border:3px solid var(--wr-ink)}
.new h2{margin:0 0 4px;font-size:27px;line-height:1.05;font-weight:normal;color:var(--wr-strong)}
.new p{margin:0;font-size:21px}
.new ul{margin:4px 0 20px;padding-left:22px;font-size:20px}
.new .buttons{display:flex;gap:10px;justify-content:center}
.new button{all:unset;box-sizing:border-box;padding:10px 26px;cursor:pointer;font-size:24px;line-height:1;
background:#3a3552;color:#fffdf7}
.new button:first-child{background:#f4c65a;color:#2b2640}
.new button:focus-visible{outline:3px solid var(--wr-up)}
</style>"""


def page(art: str) -> str:
    night = "N" if theme_manager.night_mode else ""
    features = "".join(
        f'<section><img src="{art}/new_{name}{night}.png" alt=""><div><h2>{title}</h2>'
        f"<p>{words}</p></div></section>"
        for name, title, words in FEATURES
    )
    also = "".join(f"<li>{words}</li>" for words in ALSO)
    return f"""{STYLE % {"art": art}}{LOOK}<div id="ward-round" class="new">
<h1>New in Ward Round {VERSION}</h1>{features}<h2>Also new</h2><ul>{also}</ul>
<div class="buttons"><button onclick="pycmd('done')">Back to work</button>
<button onclick="pycmd('changes')">Full list</button></div></div>"""


class WhatsNewWindow(QDialog):
    """It doesn't hold Anki up, so you can carry on with it open."""

    def __init__(self) -> None:
        super().__init__(mw)
        self.setWindowTitle("What's new")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.web = AnkiWebView(self, title="ward round whats new")
        # see Chart.keep_colours
        settings = self.web.page().settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.ForceDarkMode, False)
        self.web.set_bridge_command(self.on_message, self)
        layout.addWidget(self.web)
        package = mw.addonManager.addonFromModule(__name__)
        self.web.stdHtml(page(f"/_addons/{package}/art"), context=self)
        self.resize(640, min(760, mw.screen().availableGeometry().height() - 60))
        self.finished.connect(lambda _result: self.web.cleanup())

    def on_message(self, message: str) -> None:
        if message == "changes":
            openLink(CHANGES)
        elif message == "done":
            # once the page has its answer, as closing takes the page away
            QTimer.singleShot(0, self.accept)


class WhatsNew(Guarded):
    def __init__(self) -> None:
        self.window: WhatsNewWindow | None = None
        gui_hooks.collection_did_load.append(self.on_open)
        gui_hooks.profile_will_close.append(self.close)

    @careful
    def on_open(self, col) -> None:
        """This has to run before the chart's, which saves a first record."""
        if col.get_config(RECORD_KEY) is None:
            col.set_config(KEY, VERSION)  # a first install, so all of it is new
        elif col.get_config(KEY) != VERSION:
            self.show_soon(TRIES)

    def show_soon(self, tries: int) -> None:
        QTimer.singleShot(SOON_MS, lambda: self.show_when_quiet(tries))

    @careful
    def show_when_quiet(self, tries: int) -> None:
        """On the deck screen, after any sync and with nothing else being asked."""
        busy = mw.state != "deckBrowser" or mw.progress.busy() or mw.app.activeModalWidget()
        if busy or not mw.isEnabled():
            if tries:
                self.show_soon(tries - 1)  # or else the next time Anki opens
        elif mw.col.get_config(KEY) != VERSION:  # a sync may say it's been seen
            self.show()

    @careful
    def show(self) -> None:
        self.close()
        self.window = WhatsNewWindow()
        self.window.show()
        mw.col.set_config(KEY, VERSION)

    @careful
    def close(self) -> None:
        if self.window:
            self.window.close()
            self.window = None
