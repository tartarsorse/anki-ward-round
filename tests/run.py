"""Installs the add-on into a real Anki and reviews practice decks with it.

    python tests/run.py                       every scenario
    python tests/run.py ward coffee           just these
    python tests/run.py --python ~/anki-24.11/bin/python --python ~/anki-25.9/bin/python

Each Python needs Anki installed, with `pip install "aqt[qt6]"`. Every scenario
starts a fresh copy of Anki with its own empty profile, so your own collection
is never touched. On Linux it uses xvfb-run, if that's installed, so that no
windows open. Logs and screenshots are kept in the folder named at the end.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TESTS = Path(__file__).parent
sys.path.insert(0, str(TESTS.parent))

from build import build  # noqa: E402

START_ANKI = "import aqt; aqt.run()"
MAKE_PROFILE = """
import os
import sys
from pathlib import Path
from aqt.profiles import ProfileManager
profiles = ProfileManager(Path(sys.argv[1]))
profiles.setupMeta()
profiles.meta.update(firstRun=False, defaultLang="en_US", updates=False, check_for_updates=False)
profiles.meta["uiScale"] = float(os.environ["WARD_ROUND_SCALE"])
profiles.create("User 1")
profiles.load("User 1")
profiles.save()
"""


def scenarios(pictures: bool) -> list[str]:
    files = [f for f in (TESTS / "driver").glob("*.py") if (f.stem == "pictures") == pictures]
    text = "\n".join(file.read_text(encoding="utf-8") for file in files)
    return sorted(set(re.findall(r"^(?:def )?scenario_(\w+)", text, re.MULTILINE)))


def run(python: str, scenario: str, package: Path, folder: Path, options) -> tuple[bool, str]:
    base, output = folder / "base", folder / "output"
    addons = base / "addons21"
    output.mkdir(parents=True)
    shutil.copytree(TESTS / "installer", addons / "installer")
    user = f"{folder.parent.name}-{folder.name}"  # Anki opens once for each user
    env = {
        **os.environ,
        "LANG": "C.UTF-8",
        "TZ": "Etc/GMT-8",
        "USER": user,
        "LOGNAME": user,
        "ANKI_NOHIGHDPI": "",
        "QTWEBENGINE_CHROMIUM_FLAGS": "--disable-gpu",
        "QTWEBENGINE_DISABLE_SANDBOX": "1",
        "WARD_ROUND_OUTPUT": str(output),
        "WARD_ROUND_PACKAGE": str(package),
        "WARD_ROUND_SCENARIO": scenario,
        "WARD_ROUND_TIMEOUT": str(options.timeout),
        "WARD_ROUND_SCALE": str(options.scale),
    }
    display = []
    if shutil.which("xvfb-run"):
        display = ["xvfb-run", "-a", "-s", f"-screen 0 {options.screen}x24"]

    def start(command: list[str], log: str, **extra: str) -> None:
        with open(output / log, "w", encoding="utf-8") as file:
            subprocess.run(
                command,
                env={**env, **extra},
                stdout=file,
                stderr=subprocess.STDOUT,
                timeout=options.timeout,
            )

    anki = [*display, python, "-c", START_ANKI, "-b", str(base), "-p", "User 1"]
    try:
        start([python, "-c", MAKE_PROFILE, str(base)], "profile.txt", QT_QPA_PLATFORM="offscreen")
        start(anki, "installing.txt")
        shutil.rmtree(addons / "installer")
        shutil.copytree(TESTS / "driver", addons / "zz_driver")  # so that it loads last
        start(anki, "anki.txt")
    except subprocess.TimeoutExpired:
        pass
    log = output / "log.txt"
    lines = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    passed = sum(line.startswith("ok") for line in lines)
    problems = [line for line in lines if line.startswith("FAIL")]
    if "DONE" not in lines:
        problems.append("never finished")
    return not problems, "\n    ".join([f"{passed} checks passed", *problems])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("scenarios", nargs="*", help="which to run (default: all but the pictures)")
    parser.add_argument("--python", action="append", help="a Python with Anki installed")
    parser.add_argument("--jobs", type=int, default=3, help="how many at a time")
    parser.add_argument("--timeout", type=int, default=150, help="seconds for each start of Anki")
    parser.add_argument("--screen", default="1280x800", help="size of the hidden screen")
    parser.add_argument(
        "--scale", type=float, default=1, help="Anki's interface size, for pictures"
    )
    options = parser.parse_args()

    known = scenarios(pictures=False)
    if unknown := set(options.scenarios) - set(known) - set(scenarios(pictures=True)):
        parser.error(f"no such scenario: {', '.join(sorted(unknown))}")
    folder = Path(tempfile.mkdtemp(prefix="ward-round-"))
    package = build(folder / "ward_round.ankiaddon")
    failed = 0
    with ThreadPoolExecutor(options.jobs) as pool:
        jobs = [
            (python, name, pool.submit(run, python, name, package, folder / f"{i}-{name}", options))
            for i, python in enumerate(options.python or [sys.executable])
            for name in options.scenarios or known
        ]
        for python, name, job in jobs:
            good, words = job.result()
            failed += not good
            print(f"{'ok  ' if good else 'FAIL'} {name} ({python}): {words}", flush=True)
    print(f"{len(jobs) - failed} of {len(jobs)} passed. Logs and screenshots: {folder}")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
