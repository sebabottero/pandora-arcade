# Changelog

Versions follow `MAJOR.MINOR.PATCH`. Each one is a git tag, such as `v1.0.0`, on a commit whose code builds that package.

## Unreleased

- **Page:** `page.py` opens a page on the computer to browse the games by category and search them. A tap on a star is saved
  for the next build, and the page counts the stars that are not on the console yet.
- **Card buttons:** the page reads the favourites of the original card ("Traer de la tarjeta") and writes it ("Pasar a
  consola"), asking for the Mac's password in a macOS dialog. `card.py read` is new, and only one `card.py` works on the card
  at a time. Not tried on the real card yet.
- **Games from the page:** "+ Agregar juego" adds a `.nes`, `.gba` or arcade `.zip` file as `pandora.py add` does, and an added
  game has a button to take it out.
- **More systems:** `add` also takes SNES, Game Boy / Color, Game Gear, Master System, Mega Drive and PS1 (one file per
  game) files. They are marked "a probar". Not tried on the console.
- **Zip files:** a downloaded `.zip` with one console game is added as that game. Several games, a system with no emulator
  and a format that is not supported are refused, also a DS game, which was taken as arcade before. The page takes files up to
  1 GB.
- **Own videos:** `movies-propias/<name on the card>.avi` in the data folder goes into the package as the video of that game.
  Not seen on the console yet.
- **Screenshots:** an added game gets an in-game screenshot from libretro as its video, when `ffmpeg` is installed; else it is
  shown as "sin imagen". `shots.py` does the same for any game from a script. Not seen on the console yet.
- **Removed:** the game manager prototype (`prototipo/`), which saved nothing. The page replaces it.
- **Added games:** `pandora.py add` takes a `.nes`, `.gba` or arcade `.zip` file and `remove` takes it out; the next build puts
  it in the package. Arcade ones are marked to try. Not tried on the console yet.
- **Writing the original card again:** `card.py write --card original --build` makes the package with what is on the card
  (favourites, recent games and settings) plus what was saved on the computer. `undo` still takes it back. A saved favourite
  stops counting once it is on the card.
- **Fixes to writing the card:** a file the console changed and `undo` kept no longer blocks the next write. A failure to
  update `changes.json` is no longer reported as a half written card. A game added again with another emulator takes that
  emulator's settings, not the old ones on the card.

## 1.1.0 · 2026-12-28

Not yet checked on a console. The game database is the same as in 1.0.0; only the theme folders change.

- **Command line:** `pandora.py` finds games and saves favourites and categories that the next build keeps.
- **Menu:** the theme is in Spanish when the console is set to Spanish, and in English in every other language. A console
  set to English now shows the English texts.
- **Licence:** the code is now MIT.
- **Docs:** a README for visitors, with two screens; the details moved to `docs/usage.md`.
- **Removed:** the simulation of the Batocera screens.

## 1.0.0 · 2026-12-28

First full version. Checked on a real console with the test card.

- **Games:** 3,024 games with Western names and no repeats. Games that would read the same show what tells them apart.
- **Menu:** own theme, five category buttons and Otros, each starting with the best known games.
- **Favourites:** 23, taken from the marks made on the console.
- **Added game:** Super Mario Advance 2 (GBA).
- **Card script:** `card.py` checks the card, saves what it replaces, compares every file and can undo.

To tell whether a card holds this version, the SHA-256 of its `games4000.db` is
`cb9f9b9425064eacb699a8bea13af37ad40bad21bf5236d71207fd726bfa1f61`. A rebuild can give other bytes with another SQLite version.
