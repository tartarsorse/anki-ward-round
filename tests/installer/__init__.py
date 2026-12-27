"""Installs the built add-on the way Anki does, then closes it. Started by tests/run.py."""

import os

from aqt import gui_hooks, mw
from aqt.qt import QTimer


def install():
    result = mw.addonManager.install(os.environ["WARD_ROUND_PACKAGE"])
    with open(os.path.join(os.environ["WARD_ROUND_OUTPUT"], "install.txt"), "w") as file:
        file.write(type(result).__name__)
    os._exit(0)


gui_hooks.main_window_did_init.append(lambda: QTimer.singleShot(500, install))
