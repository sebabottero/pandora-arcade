# 007 · Favourites come from the card, and added games get plain file names

Date: 2026-12-28 · Status: accepted

## Context
The owner edits the favourites on the console, and a new package replaced them with those of the catalog. Also, the one
added GBA game did not start on the console, while a factory GBA game did.

## Decision
- `build.py` takes an optional last argument: a folder with the `games4000.db`, `config.bin` and `rcp_roms` read from the
  card. Its marks replace those of the catalog. A marked game that is not listed stops the build.
- The per-game settings (the other numbers of `config.bin`) and the recent games (`rcp_roms`, when the folder has it) come
  from that folder too. An added game whose emulator changed keeps its mark and its place in the recents, and takes the
  settings of its new model.
- An added game (`copy` in the catalog) gets a file name with letters and digits only, in its row too. A GBA one also gets a
  `.cfg` with the settings of a factory GBA game.

## Why
- The marks are applied after `catalog.py`: there, a mark also decides which copy of a game stays.
- The console starts games with a text command, and that game was the only listed one with spaces in its file name. It also
  was the only GBA one without a `.cfg`. Which of the two broke it is not known: both are fixed.

## Alternatives considered
- `STAR` and `UNSTAR` in `repeats.py`: they fix marks on repeated rows. Personal favourites change often and are not code.

## Notes
- A favourite in Deportes leaves that button while it is a favourite: both use `extra_info` (decision 003). It stays in Otros.
- Checked on the console on 2026-12-28, with the test card: the added GBA game starts and Favoritos shows the 23 games.
