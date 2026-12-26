<p align="center"><img src="images/logo.svg" width="112" height="112" alt=""></p>
<h1 align="center">Lantern</h1>
<p align="center">A price overlay for Path of Exile 2.<br><b>English</b> · <a href="README.ru.md">Русский</a></p>

![Items above the threshold are outlined, with their price](images/favours.png)

**Ritual** watches the Favours window. Items that cost more than your threshold
get an outline and a price, and after a reroll everything updates by itself.

- No hotkeys: it notices the window and every reroll on its own
- Current prices from [poe.ninja](https://poe.ninja)
- Never takes clicks or focus, and skips items you have already deferred
- Lists of items to highlight always or never

**Expedition** shows what the rewards in the Runeshape Combinations list of a Verisium Remnant cost.

![Prices next to the Runeshape Combinations list](images/expedition.png)

- The price is for the whole stack, and the most valuable reward you have seen is outlined
- Rewards are recognised by their runes, so the game can be in any language
- Random items, skill gems and uniques "of a type" are marked "no price"

![Launcher](images/home.en.png)

## Install

You need Windows 11, or Windows 10 version 2004 and later, and the game in **windowed** or
**borderless** mode.

1. Download `Lantern-Setup` from [Releases](https://github.com/clockwiz3/poe2-lantern/releases/latest)
   and run it. The installer is not signed, so SmartScreen may warn you: *More info → Run anyway*.
2. Press **Download icons and start**. The overlay recognises items by their icons, about 15 MB.
3. Open the Favours window or the rune combinations in the game.

New versions download by themselves while the game is closed and install when you quit the
launcher from its tray icon.

## Is it allowed?

Lantern only looks at the screen. It does not read game memory, press keys, move the mouse or
contact the game's servers. Grinding Gear Games does not publish a list of approved tools, so
nobody can promise that a third-party tool is allowed. Use it at your own risk.

## Good to know

- Prices are poe.ninja's estimates. `~` marks the uncertain ones.
- Items that look the same on their icons are not highlighted.
- Tested in game on 2560×1440 and on real 1920×1080 screenshots. Other resolutions may be less
  precise.
- Two of the 33 runes, Momentum and Wisdom, are not known yet. Some combinations with them show `?`.

Found a mistake? [Open an issue](https://github.com/clockwiz3/poe2-lantern/issues/new/choose) with
a screenshot of the window.

## Source code

The overlay is written in Python, the launcher in TypeScript with Electron and Vue. How to build and change
them: [CONTRIBUTING.md](CONTRIBUTING.md).

The MIT License does not cover game images, which belong to Grinding
Gear Games: everything in `data/anchors` and `tests/fixtures`, and the screenshots in `images`. They are
here only so that the overlay can recognise the game's windows and be tested. Fonts are under the SIL
Open Font License, its text is next to the font files.

---

Lantern is released under the [MIT License](LICENSE). The libraries inside it keep their own licenses.

This product isn't affiliated with or endorsed by Grinding Gear Games in any way. Game images and
names belong to Grinding Gear Games and are not covered by the MIT License.
