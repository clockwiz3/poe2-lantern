# Changelog

## 0.4.0

- Lantern reads the screen only while the game is in sight. A video or a stream over the game no longer gets into the
  history, the log or the outlines
- The session shows how many Divine Orbs are in the currency tab, and the value of the whole tab next to it
- Gold alone no longer makes a row in the history of gold and stash, it is added to the next row
- Currency you put in the stash and currency you spent are separate rows of the history, even within one stash visit
- The explosives route planner is gone, together with its F7 key: the route was too approximate to rely on

## 0.3.0

- Expedition shows a tier from S to F next to every island rumour on the world map, and the boss if there is one
- Expedition plans where to place the explosives: open the big map, press F7, choose which remnants to blow up
  first, last or never, and Lantern shows the route and how many explosives it takes
- The overview shows your session instead of the last roll: maps, time in them and in the hideout, deaths and
  maps per hour. It is counted from the game log. Rolls are still in the Log tab
- The session also shows how much gold and currency you gained. Open the inventory and the currency stash tab as
  usual, Lantern reads them and writes down what was added and what was taken, the dearest items first
- The Tab key no longer draws frames around parts of the launcher window

## 0.2.0

- Prices of the uniques that the Nameless Seer offers in Moment of Zen, the dearest one is outlined
- Expedition recognises all 33 runes, including Momentum and Wisdom
- Rune combinations of patch 1.0.0: three Vision Rune rewards added

## 0.1.1

- The overlay draws with PySide6 instead of PyQt6
- Licenses of all libraries are in the `resources/licenses` folder of the app

## 0.1.0

First release, with two modules.

**Ritual**, for the Favours window:

- Outlines items in the Favours window that cost more than your threshold and shows their price
- Notices the window and every reroll by itself, without hotkeys
- Skips items you have already deferred, or shows only their price; keeps outlines off tooltips
- Recognises items that are greyed out because you lack tribute
- Lists of items to highlight always or never

**Expedition**, for the Runeshape Combinations list:

- Shows what every reward in the Runeshape Combinations list costs, for the whole stack
- Outlines the most valuable reward you have seen and points to it when it is scrolled away
- Knows rewards by their runes, so the language of the game does not matter
- Its own page and settings in the launcher
- Keeps the prices in place when a tooltip covers part of the list

**The app:**

- Prices from poe.ninja, refreshed in the background
- Launcher with a page for each module, settings, a searchable log and a tray icon
- English and Russian
- Updates itself: downloads a new version while the game is closed and installs it when you quit
