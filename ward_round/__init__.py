"""Ward Round: a small pixel-art ward under your cards, and a chart of your days.

It never changes cards or scheduling. All it saves in the collection is which
days were cleared, leave and the grade (see days.py). If a part fails, it hides
itself for the rest of the session and Anki carries on as normal.
"""

from __future__ import annotations

from aqt import gui_hooks, mw
from aqt.qt import QAction, QApplication, QColor, QMenu, Qt, QTimer
from aqt.utils import tooltip

from .career_window import career_so_far
from .chart import Chart
from .copies import another_copy_runs
from .days import today
from .guard import Guarded, careful
from .handover import Handover
from .monitor import Monitor
from .motion import allowed
from .options import chosen
from .phone import Phone
from .place import put_under_page
from .rounds import current_round
from .settings import SettingsWindow
from .strip import COFFEE, WardStrip, reaction
from .whats_new import WhatsNew
from .windows import LeaveWindow, how_it_works

# "wait" means the first card hasn't been drawn yet
CARD_COLOUR_JS = """(() => {
    if (!document.body.classList.contains("card")) return "wait";
    const c = getComputedStyle(document.body).backgroundColor.match(/[\\d.]+/g);
    return c && (c.length < 4 || +c[3] === 1) ? c.slice(0, 3).map(Number) : null;
})()"""


class Ward(Guarded):
    def __init__(self) -> None:
        self.strip: WardStrip | None = None
        self.active = False  # is there a round to show right now?
        self.finished = False  # did the last round get to its end?
        self.last_ease: int | None = None
        self.session: dict[str, set[int]] = {}
        self.begun: dict[str, tuple[bool, ...]] = {}  # see Round.begun

        chosen.read(mw.addonManager.getConfig(__name__) or {})
        self.monitor = Monitor()
        self.whats_new = WhatsNew()  # before the chart, see its on_open
        self.chart = Chart(self.monitor)
        self.chart.opened = self.on_news_opened
        self.handover = Handover()
        self.phone = Phone(self.chart, self.begun, self.shared_decks)

        self.menu = QMenu("Ward Round", mw)
        self.menu.aboutToShow.connect(self.fill_menu)
        mw.form.menuTools.addMenu(self.menu)
        mw.addonManager.setConfigAction(__name__, self.open_settings)

        gui_hooks.reviewer_did_answer_card.append(self.on_answer)
        gui_hooks.reviewer_did_show_question.append(self.on_question)
        gui_hooks.state_did_change.append(self.on_state)
        gui_hooks.overview_did_refresh.append(self.on_overview)
        gui_hooks.state_shortcuts_will_change.append(self.on_shortcuts)
        gui_hooks.theme_did_change.append(self.on_theme)
        gui_hooks.profile_will_close.append(self.on_close)

    # Following the review
    ######################################################################

    @careful
    def on_answer(self, _reviewer, card, ease: int) -> None:
        self.last_ease = ease
        self.answered_here().add(card.id)

    @careful
    def on_question(self, _card) -> None:
        _idx, counts = mw.reviewer._v3.counts()
        self.refresh(tuple(counts))
        self.match_card_soon()

    @careful
    def on_state(self, new: str, old: str) -> None:
        self.handover.hide()
        if new == "review":
            return
        if new == "overview" and old == "review" and self.last_ease is not None:
            if not mw.col.sched.get_queued_cards().cards:
                # nothing left for now, so leave the finished ward on show
                self.refresh(None)
                self.set_background(None)
                if self.finished and self.handover.show(self.chart.news):
                    self.active = False  # the sheet takes the ward's place
                    self.update_visibility()
                elif self.finished and chosen.confetti and allowed():
                    self.strip.celebrate()  # otherwise the sheet does it
                return
        self.last_ease = None
        self.active = False
        self.update_visibility()

    @careful
    def on_overview(self, _overview) -> None:
        # there may be more to do since, for example after unsuspending cards
        if mw.col.sched.get_queued_cards().cards:
            self.handover.hide()
        else:
            self.handover.put()  # Anki has just drawn its page again

    @careful
    def on_theme(self) -> None:
        self.handover.put()
        if self.strip:
            self.set_background(None)
            self.match_card_soon()

    @careful
    def on_close(self) -> None:
        self.session.clear()
        self.begun.clear()
        self.last_ease = None
        self.active = False
        self.handover.hide()
        if self.strip:
            self.strip.round = None
        self.update_visibility()

    def answered_here(self) -> set[int]:
        key = f"{mw.col.sched.day_cutoff}-{mw.col.decks.get_current_id()}"
        return self.session.setdefault(key, set())

    def refresh(self, counts: tuple[int, int, int] | None) -> None:
        ease, self.last_ease = self.last_ease, None
        if ease and self.strip and (before := self.strip.round):
            # an answer never changes the ward under the doctor's feet
            self.begun[before.seed] = before.ed[: before.bed + 1]
        new = current_round(mw.col, counts, self.answered_here(), self.begun, self.shared_decks())
        self.active = new is not None
        self.finished = bool(new and new.over)
        if new:
            self.begun[new.seed] = new.begun
            strip = self.get_strip()
            old = strip.round if strip.round and strip.round.seed == new.seed else None
            bubble, healed = reaction(old, new, ease)
            if not chosen.bubbles:
                bubble = None
            if chosen.coffee and ease and healed is not None and not new.over:
                if new.bed // chosen.coffee > old.bed // chosen.coffee:
                    bubble = COFFEE  # stop for a coffee until the next answer, see keep_break
            strip.coffee = chosen.coffee
            strip.level, strip.sex = self.chart.level, chosen.sex
            self.mark_news()
            if not (old and not ease and strip.keep_break(new)):
                strip.show_round(new, bubble, healed, allowed())
        self.update_visibility()

    def mark_news(self) -> None:
        """A change of rank waits on the ID card, or here if the chart is switched off."""
        news = self.chart.news
        self.strip.news = bool(not chosen.chart and news and news.waiting())

    @careful
    def on_news_opened(self) -> None:
        if self.strip:
            self.strip.level = self.chart.level
            self.mark_news()
            self.strip.update()

    def shared_decks(self) -> set[int] | None:
        """The decks on the shared ward: those that count towards a cleared day."""
        if not chosen.one_ward:
            return None
        decks = {deck.id for deck in mw.col.decks.all_names_and_ids()}
        for did in self.chart.record.left_out if self.chart.record else ():
            if mw.col.decks.name_if_exists(did):
                decks -= set(mw.col.decks.deck_and_child_ids(did))
        return decks

    # Sitting on the same colour as the card, whatever its style
    ######################################################################

    def match_card_soon(self, tries: int = 40) -> None:
        # Anki swaps the card in a moment after the question hook runs
        QTimer.singleShot(150, lambda: self.match_card(tries))

    @careful
    def match_card(self, tries: int) -> None:
        if self.active and mw.state == "review":
            mw.web.evalWithCallback(CARD_COLOUR_JS, lambda rgb: self.on_card_colour(rgb, tries))

    @careful
    def on_card_colour(self, rgb: list | str | None, tries: int) -> None:
        if mw.state != "review":
            return
        if rgb == "wait":
            if tries:
                self.match_card_soon(tries - 1)
            return
        self.set_background(QColor(*map(int, rgb)) if rgb else None)

    def set_background(self, colour: QColor | None) -> None:
        if self.strip:
            self.strip.background = colour
            self.strip.update()

    # Showing and hiding
    ######################################################################

    def get_strip(self) -> WardStrip:
        if not self.strip:
            strip = WardStrip(mw.form.centralwidget, self.stop)
            strip.open_news = self.chart.open_news
            strip.set_size(chosen.size)
            strip.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            strip.customContextMenuRequested.connect(
                lambda pos: self.menu.popup(strip.mapToGlobal(pos))
            )
            self.strip = strip
        return self.strip

    def update_visibility(self) -> None:
        if self.strip:
            put_under_page(self.strip)
            self.strip.setVisible(self.active and not chosen.hidden)

    def stop(self) -> None:
        """Something broke. Keep the details, and get out of the way."""
        super().stop()
        if self.strip:
            self.strip.hide()

    @careful
    def on_shortcuts(self, state: str, shortcuts: list) -> None:
        if state != "review" or not chosen.shortcut:
            return
        taken = {key.lower() for key, _ in shortcuts if isinstance(key, str)}
        if chosen.shortcut.lower() not in taken:
            shortcuts.append((chosen.shortcut, self.toggle_hidden))

    @careful
    def toggle_hidden(self) -> None:
        self.change(hidden=not chosen.hidden)
        if chosen.hidden and chosen.shortcut:
            tooltip(f"Ward hidden. Press {chosen.shortcut.upper()} to bring it back.")

    # Settings
    ######################################################################

    def change(self, **options) -> None:
        """Save new choices and show them everywhere straight away."""
        for name, value in options.items():
            setattr(chosen, name, value)
        config = mw.addonManager.getConfig(__name__) or {}
        mw.addonManager.writeConfig(__name__, chosen.saved(config))
        self.follow_options(set(options))
        self.handover.follow_options()
        if options.keys() & {"chart", "ahead", "width", "stats", "monitor", "doctor", "pace"}:
            self.chart.redraw()

    @careful
    def follow_options(self, changed: set[str]) -> None:
        if "pace" in changed:
            self.begun.clear()  # the beds visited were for another number of cards
        if "shortcut" in changed and mw.state == "review":
            mw.clearStateShortcuts()
            mw.setStateShortcuts(mw.reviewer._shortcutKeys())
        if self.strip:
            self.strip.set_size(chosen.size)
            if self.active and mw.state == "review" and changed & {"pace", "one_ward"}:
                _idx, counts = mw.reviewer._v3.counts()
                self.refresh(tuple(counts))
            elif self.strip.round:
                strip = self.strip
                moved = strip.coffee != chosen.coffee
                strip.coffee, strip.sex = chosen.coffee, chosen.sex
                if moved:  # the machines take up room, so the doctor has to shift
                    strip.show_round(strip.round, None, None, False)
                strip.update()
        self.update_visibility()

    def open_settings(self) -> None:
        SettingsWindow(self).exec()

    def ask_leave(self, parent=None) -> None:
        record = self.chart.record
        before = set(record.leave)
        LeaveWindow(record, parent).exec()
        if any(first < today(mw.col) for first, _ in before ^ set(record.leave)):
            record.settle_again()  # it changes days already counted
        self.chart.redraw()
        self.phone.send_quietly()

    # The menu under Tools
    ######################################################################

    def fill_menu(self) -> None:
        self.menu.clear()
        settings = self.menu.addAction("Settings...")
        # or a Mac takes it for Anki's own and moves it to the Anki menu
        settings.setMenuRole(QAction.MenuRole.NoRole)
        settings.triggered.connect(lambda: self.open_settings())
        for part, name in (
            (self, "ward"),
            (self.chart, "chart"),
            (self.monitor, "monitor"),
            (self.handover, "handover sheet"),
            (self.phone, "phone status file"),
            (self.whats_new, "what's new window"),
        ):
            if part.error:
                title = f"The {name} stopped after a fault. Copy the details"
                self.menu.addAction(title).triggered.connect(
                    lambda _checked, details=part.error: QApplication.clipboard().setText(details)
                )
        self.menu.addSeparator()
        if self.chart.record and not self.chart.error:
            self.menu.addAction("Leave...").triggered.connect(lambda: self.ask_leave())
            self.menu.addAction("Your career so far").triggered.connect(
                lambda: career_so_far(self.chart)
            )
        if not self.whats_new.error:
            self.menu.addAction("What's new").triggered.connect(lambda: self.whats_new.show())
        self.menu.addAction("How it works").triggered.connect(
            lambda: how_it_works(self.chart.reached)
        )


# None if Ward Round is installed twice and this is the copy to delete
ward = None if another_copy_runs() else Ward()
