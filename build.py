"""Builds dist/ward_round-<version>.ankiaddon, the file Anki installs."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent
SOURCE = ROOT / "ward_round"
KINDS = {".py", ".json", ".md", ".png", ".ttf", ".txt", ".js"}
# Written by Anki when the add-on runs from this folder
LEFT_OUT = {"meta.json", "user_files", "__pycache__"}


def build(package: Path | None = None) -> Path:
    if not package:
        version = json.loads((SOURCE / "manifest.json").read_text("utf-8"))["human_version"]
        package = ROOT / "dist" / f"ward_round-{version}.ankiaddon"
    package.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(package, "w", zipfile.ZIP_DEFLATED) as file:
        for path in sorted(SOURCE.rglob("*")):
            name = path.relative_to(SOURCE)
            if path.suffix in KINDS and not LEFT_OUT & set(name.parts):
                file.write(path, name.as_posix())
        file.write(ROOT / "LICENSE", "LICENSE")
    return package


if __name__ == "__main__":
    print(build())
