<p align="center"><img src="images/logo.svg" width="112" height="112" alt=""></p>
<h1 align="center">Lantern</h1>
<p align="center">A price overlay for Path of Exile 2.<br><b>English</b> · <a href="README.ru.md">Русский</a></p>

> [!WARNING]
> **Lantern does not follow one of Grinding Gear Games' rules, and using it can cost you your account.**
> The [rules for developers](https://www.pathofexile.com/developer/docs) say: "Reading from the screen or clipboard may only be
> performed once per manual key press." Lantern reads the screen all the time, without a key press.
> Read [Is it allowed?](#is-it-allowed) before you install it.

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

On the world map every island rumour of Uncharted Waters gets a tier from S to F, each in its own colour, and the
name of the boss if there is one. The tiers come from five public tier lists and the author's own experience, so they
are an opinion, not a price. Stardrinker shows **Uhtred** instead of a letter: he is worth it only for the Depleted
Mana Rune, which becomes Runeseeker's Call.

It also plans the explosives. Open the big map, press **F7**, and the Route page shows a picture of the map with
numbered spots for the explosives.

- Click a remnant to blow it up first, last, always or never; the rest are taken if there are enough explosives
- Walls count: the wire goes around them, and the blast does not pass through
- Place the first explosive as far as the game allows and press F7 again, so the range is exact
- You place every explosive yourself, Lantern only draws the plan in its own window
- Walls are easier to read with bright map lines, see *Map Transparency* in the game options

**Nameless Seer** in Moment of Zen: every unique on offer gets its price, and the dearest one is outlined.

**Session**, on the first page of the launcher: maps you ran, how long each one took, time in the hideout, deaths
and maps per hour. It is counted from `Client.txt`, the log that the game writes itself, and can be turned off in Settings.
Gold and the currency stash tab are read from the screen when you open them, and the page shows how much they changed
during the session.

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

No, not by the letter of the rules. Grinding Gear Games allows apps to read the screen
[once per manual key press](https://www.pathofexile.com/developer/docs). Lantern notices the windows and rerolls
by itself, so it reads the screen many times a second while the game runs. Accounts can be closed for breaking
the rules. We don't know how often that happens for reading the screen.

Lantern does not read game memory, press keys, move the mouse or contact the game's servers, but that does
not make it allowed. If you use it, you risk your own account.

## Good to know

- Prices are poe.ninja's estimates. `~` marks the uncertain ones.
- Items that look the same on their icons are not highlighted.
- Tested in game on 2560×1440 and on real 1920×1080 screenshots. Other resolutions may be less
  precise.
- Two of the 33 runes, Momentum and Wisdom, are not known yet. Some combinations with them show `?`.

Found a mistake? [Open an issue](https://github.com/clockwiz3/poe2-lantern/issues/new/choose) with
a screenshot of the window.

## Privacy

Lantern has no accounts, ads or statistics. Screenshots are read in memory and never leave your computer. Only the
last map picture for the explosives route is saved, in `overlay\cache`, and the log is kept there too.
For the session page Lantern reads `Client.txt`, the game's own log: areas, deaths and who joined you. That file also holds your chat,
which Lantern skips. Nothing from it is saved or sent. Gold and currency counts of the session are kept in `overlay\cache`.
Lantern connects to:

- [poe.ninja](https://poe.ninja) for prices, leagues and items, and `web.poecdn.com`, Grinding Gear Games'
  image host, for icons
- GitHub to check for new versions and download them
- your own address, if you set `snapshot_url` in `config.yaml`

These sites see your IP address and the name of the program, as with any download. Nothing else is sent.

To remove Lantern, use *Windows Settings → Apps*. Settings, icons and logs stay in `%APPDATA%\Lantern`,
delete that folder too if you don't need them.

## Code signing policy

Releases are not signed yet, we plan to apply to SignPath Foundation. Once the project is accepted: free code
signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

- Committers and reviewers: [clockwiz3](https://github.com/clockwiz3)
- Approvers: [clockwiz3](https://github.com/clockwiz3)

Installers are built from this repository by [GitHub Actions](https://github.com/clockwiz3/poe2-lantern/actions).
What the program sends and where: [Privacy](#privacy).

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
