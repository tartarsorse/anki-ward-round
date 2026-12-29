"""Notices when Ward Round is installed twice.

Installed from a file it's in one folder, and from AnkiWeb in another, so Anki
takes them for two add-ons and runs both. Only the one from AnkiWeb gets
updates, so that's the one to keep.
"""

from __future__ import annotations

from aqt import gui_hooks, mw
from aqt.qt import QMessageBox, QTimer
from aqt.utils import tooltip

FROM_FILE, FROM_ANKIWEB = "ward_round", "202740243"
ASKED = "ward_round_asked_about_copies"  # on mw, so that only one copy asks


def another_copy_runs() -> bool:
    """True if this copy should stay out of the way."""
    addons = mw.addonManager
    this = addons.addonFromModule(__name__)
    installed = addons.allAddons()
    both = all(name in installed and addons.isEnabled(name) for name in (FROM_FILE, FROM_ANKIWEB))
    if this not in (FROM_FILE, FROM_ANKIWEB) or not both:
        return False
    if not hasattr(mw, ASKED):
        setattr(mw, ASKED, True)
        gui_hooks.main_window_did_init.append(ask_soon)
    return this == FROM_FILE


def ask_soon() -> None:
    # once Anki has opened, so that nothing else waits for an answer
    QTimer.singleShot(1000, ask)


def ask() -> None:
    box = QMessageBox(mw)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle("Ward Round")
    box.setText("Ward Round is installed twice.")
    box.setInformativeText(
        "One copy came from a file and the other from AnkiWeb. Keep the AnkiWeb one, as it's "
        "the one that gets updates. Your cleared days, grade and leave are safe either way.\n\n"
        "Turn off the copy from a file? You can delete it later in Tools > Add-ons."
    )
    off = box.addButton("Turn it off", QMessageBox.ButtonRole.AcceptRole)
    box.addButton("Not now", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(off)
    box.exec()
    if box.clickedButton() is off:
        turn_off_file_copy()
        tooltip("Done. Restart Anki to finish.")


def turn_off_file_copy() -> None:
    addons = mw.addonManager
    theirs = addons.getConfig(FROM_FILE)
    # bring the settings along, unless some were already chosen in the one that stays
    if theirs and addons.getConfig(FROM_ANKIWEB) == addons.addonConfigDefaults(FROM_ANKIWEB):
        addons.writeConfig(FROM_ANKIWEB, theirs)
    addons.toggleEnabled(FROM_FILE, enable=False)
