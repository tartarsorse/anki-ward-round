"""Runs one scenario inside a real Anki, then closes it. Started by tests/run.py."""

import faulthandler
import os
import traceback

import aqt.webview
from aqt import gui_hooks, mw
from aqt.qt import QTimer

from . import (
    announcements,
    beds,
    deck_screen,
    fair,
    finish,
    phone_widgets,
    pictures,
    settings_window,
    ward,
)
from .helpers import LOG, OUTPUT, note

# Anki shows this by itself if its finished page goes away while still loading,
# with or without the add-on
ANKIS_OWN_ALERT = "Failed to fetch"
SCENARIO = os.environ["WARD_ROUND_SCENARIO"]
PREFIX = "scenario_"
SCENARIOS = {
    name[len(PREFIX) :]: run
    for module in (
        announcements,
        ward,
        beds,
        deck_screen,
        fair,
        finish,
        settings_window,
        phone_widgets,
        pictures,
    )
    for name, run in vars(module).items()
    if name.startswith(PREFIX)
}


def on_alert(_page, _origin, message):
    ankis_own = ANKIS_OWN_ALERT in message
    note("Anki's own alert" if ankis_own else "FAIL alert", mw.state, message)


def go():
    mw.setGeometry(0, 0, 1280, 800)
    try:
        SCENARIOS[SCENARIO]()
    except Exception:
        note("FAIL crash", traceback.format_exc())
    note("DONE")
    LOG.close()
    os._exit(0)


# if Anki hangs, leave a note of where
faulthandler.dump_traceback_later(
    int(os.environ["WARD_ROUND_TIMEOUT"]) - 10, file=open(f"{OUTPUT}/hang.txt", "w")
)
aqt.webview.AnkiWebPage.javaScriptAlert = on_alert
if SCENARIO == "open_slow":
    deck_screen.open_slowly()
gui_hooks.main_window_did_init.append(lambda: QTimer.singleShot(1500, go))
