"""Everything you can choose. The settings window changes it, and Anki saves it."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields

CHOICES = {
    "size": ("small", "medium", "large"),
    "pace": (3, 5, 10),
    "motion": ("auto", "on", "off"),
    "ahead": (5, 10, 15),
    "width": (0, 50, 60, 70, 80, 90, 100),
    "finish": ("both", "outside", "ward", "exit", "off"),
    "doctor": ("male", "female"),
}


@dataclass
class Options:
    """What each one means is in config.md."""

    size: str = "small"
    hidden: bool = False
    one_ward: bool = False
    pace: int = 5  # cards to a patient
    coffee: int = 10  # patients between coffee machines, or 0 for none
    bubbles: bool = True
    motion: str = "auto"
    chart: bool = True
    ahead: int = 10  # how many of the chart's weeks are still to come
    width: int = 0  # of the deck screen's extras, in % of the window, or 0 to match the decks
    stats: bool = True
    monitor: bool = True
    finish: str = "both"
    confetti: bool = True
    doctor: str = "male"
    shortcut: str = "w"
    phone: bool = False  # see phone.py

    @property
    def sex(self) -> str:
        """The end of the name of every picture of the doctor."""
        return "F" if self.doctor == "female" else ""

    def read(self, saved: dict) -> None:
        """Take what was saved, with the usual choice for anything that isn't valid."""
        for field in fields(self):
            value = saved.get(field.name, field.default)
            setattr(self, field.name, valid(field.name, value, field.default))

    def saved(self) -> dict:
        return asdict(self)


def valid(name: str, value, usual):
    if name == "finish" and value == "hospital":
        # The default up to 1.4.2, and saved along with any other setting.
        # Picking the hospital on its own now saves "outside".
        return "both"
    if name in CHOICES:
        return value if value in CHOICES[name] else usual
    if name == "coffee":
        whole = isinstance(value, int) and not isinstance(value, bool)
        return max(0, value) if whole else usual
    if name == "shortcut":
        return str(value or "")
    return bool(value)


chosen = Options()
