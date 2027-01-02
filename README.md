<img src="images/banner.png" alt="Ward Round">

# Ward Round

An [Anki](https://apps.ankiweb.net/) add-on that turns your reviews into a hospital shift. Your cards are patients, you're the doctor, and a small pixel-art ward sits under the card while you study.

![A card being reviewed, with the ward along the bottom of the window](images/review.png)

[Download the trailer](images/ward-round-trailer.mp4?raw=true) (10 MB). It takes three minutes and shows how everything works.

Every five cards you get right is one patient seen. Ward Round never changes your cards or their scheduling, so it works with any deck.

## Features

**While you review**

- New cards arrive in ED and due cards are on the ward. Patients you see in ED today are on your ward tomorrow.
- If you press Again, the patient waits until you get the card right. You don't lose anything.
- After every ten patients there's a coffee machine, to remind you to take a break. The doctor stays there until you answer the next card.
- The ward grows if you unsuspend more cards during the day.
- Dark mode is the night shift.
- Press <kbd>W</kbd> to hide the ward or bring it back.

**On the deck screen**

- A chart of the last four months or so, and the reviews due in the next two. Days you cleared are green, days you studied but didn't clear are yellow, and darker means more cards. Red is a day with no cards done.
- An ID card with your rank. You start as a Med Student, and how far you get depends on how many of the last 14 days you cleared. A bar shows the race: days you clear fill it green towards the next grade, and days you miss fill it red towards the last one, or yellow if you did some of the cards. A green arrow marks where you move up, yellow dashes where you keep your grade and a red arrow where you drop.
- A monitor showing your recall against your target, and a note with the patients you've seen this week.

It all matches the width of your deck list, or you can pick a share of the window.

<img src="images/deck-screen.png" width="450" alt="The deck screen with the chart, ID card and recall monitor under the deck list">

**When you finish**

- A stamped handover sheet under Anki's own message, and some confetti.
- One screen for a clear ward and another for a clear day. You can change either.
- A **Share** button that makes a picture of your cleared ward to save or copy. It has your numbers and the date, and nothing from your cards.

**When your rank changes**

- A question mark on your ID card. Click it to see whether you've been promoted or demoted, and share that too if you like. You'll also hear early once you've cleared enough days for Monday.
- Ranks you haven't reached yet stay a secret.

<img src="images/share.png" width="600" alt="Three pictures to share: a cleared ward, a new rank from Monday, and a promotion to Registrar">

<img src="images/handover.png" width="500" alt="The handover sheet stamped Ward Clear, with a Share button and a mystery badge over the doctor, outside the hospital">

The pictures use practice decks.

## Installation

You need Anki 24.11 or later on a computer. Add-ons don't run in Anki's phone apps, but reviews you do on your phone count once you sync, as long as it's within two weeks.

1. In Anki, go to **Tools > Add-ons > Get Add-ons**.
2. Paste the code `202740243` and press **OK**. It's from [Ward Round's page on AnkiWeb](https://ankiweb.net/shared/info/202740243).
3. Restart Anki.

Anki keeps that copy up to date. You can also [build it](#development) from this repository and open the file, but only have one of the two installed.

## Settings

Go to **Tools > Ward Round > Settings**. You can change the ward's size, cards to a patient, coffee breaks, your doctor, what's on the deck screen and how wide it is, the finish screens and which decks count. Nearly every choice has a live preview.

**Tools > Ward Round > Your career so far** shows how close you are to the next rank, and to dropping one, with a timeline of every change.

<img src="images/career.png" width="450" alt="The career window, with a Registrar's ID card between a faded Resident card and a blank one with a question mark, above the race bar">

**Tools > Ward Round > How it works** explains grades, shift swaps and leave, and **What's new** shows the latest features. The same options are described in [config.md](ward_round/config.md) if you'd rather edit them by hand.

<img src="images/settings.png" width="600" alt="The settings window">

## Your data

Ward Round saves its own record in your collection: the days you cleared, the decks that count, your leave and your grade. A second copy stays in the add-on's `user_files` folder.

Nothing goes online unless you turn on **Phone widgets** in the settings. That sends today's round, your grade, your streak and any leave you've booked to a secret GitHub gist on your own account, for a home screen widget to read. It never sends card content or deck names. The fields are listed in [phone.py](ward_round/phone.py).

## Problems and ideas

Please [open an issue](https://github.com/tartarsorse/anki-ward-round/issues) with your Anki version and computer. If part of the add-on stops after a fault, the **Tools > Ward Round** menu lets you copy the details to paste in.

## Development

Build the install file, in `dist/`:

```sh
python build.py
```

The tests install the add-on in a real copy of Anki, with an empty profile of its own, and review practice decks with it:

```sh
pip install "aqt[qt6]"
python tests/run.py          # everything
python tests/run.py coffee   # one scenario
```

Anki versions before 25.07 come with Python 3.9, so test with that as well as a newer Python: `--python` takes the path of any Python with Anki installed.

On Linux, install `xvfb` to run them without windows opening. Code is checked and formatted with [Ruff](https://docs.astral.sh/ruff/).

| Where | What |
| --- | --- |
| `ward_round/` | The add-on |
| `ward_round/options.py` | Every setting. A new one starts here |
| `ward_round/web/pictures.js` | Draws the pictures to share and their animations |
| `ward_round/handover.py` | The handover sheet. The note at the top says how to add a background |
| `tests/` | The scenarios, and the script that runs them |

Changes in each version are in the [changelog](CHANGELOG.md).

## License

Ward Round is © 2026 tartarsorse and free software under the [GNU Affero General Public License, version 3](LICENSE) or later, the same license as Anki. The lettering is [Jersey 10](https://fonts.google.com/specimen/Jersey+10), under the [SIL Open Font License](ward_round/art/OFL.txt).

## Credits

I designed Ward Round and built it with help from Claude, Anthropic's AI assistant.
