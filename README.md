# pandora-arcade

Clean catalog, menu theme and game manager for a Pandora Games 21S (AUSTAR-L01) arcade console.

| File | What it does |
|---|---|
| `identify.py` | Matches every game in the console database to its real title |
| `catalog.py` | Removes duplicates and repeats (`repeats.py`), shows Western names, sorts by genre (`classics.py` sets the buttons) and hides NES games only in Japanese or Chinese that need reading |
| `repeats.py` | The rows of repeated games that `catalog.py` hides, applied by `catalog.py` |
| `classics.py` | The lists of classics behind the category buttons and the popularity order, applied by `build.py` |
| `theme.py` | Builds the menu theme from the factory art |
| `build.py` | Writes the database, favourites and theme to a new or empty output folder |
| `preview.py` | Draws simulated console screens |
| `card.py` | Copies the output of `build.py` to the console's microSD, and takes it back (macOS) |
| `prototipo/plantilla.html` | Game manager prototype |
| `prototipo/batocera.html` | Simulation of the Batocera alternative, with the same games |
| `prototipo/armar.py` | Fills both prototypes with the catalog |

## Status

Version 1.0.0 (`CHANGELOG.md`). On 2026-12-28 the package before it passed the checklist on a real console, from the test card
(menu, buttons, search, favourites, recents, one game of each kind), except for the added GBA game. 1.0.0 fixes that game and
changes the favourites, and both were checked there too. The full-size star has not been checked there yet. The game manager is still a
prototype.

Tests: `python3 -m unittest discover -s tests` (standard library only).

## Data folder

The scripts read and write their data (`meta/`, `key.bin`, `catalog.json`, `fonts/`, `icons/`) next to themselves.
`catalog.py`, `theme.py`, `build.py`, `preview.py` and `prototipo/armar.py` use `PANDORA_DATA` instead when it is set.
`identify.py` always uses its own folder. `card.py` needs `PANDORA_DATA` and stops without it.
That data is not in this repo: no ROMs, factory art, image key or card copies.

### Long names

`build.py` cuts a name that does not fit its row. When several games would read the same, each shows a shorter start, "..."
and the words that tell it apart (English and Spanish menus). A game keeps the cut name when nothing follows the start it
shares with the others, or when those names do not all start with the same word.

### Favourites and added games

`build.py GAME_DIR OUT_DIR THEME_DIR [FAVOURITES_DIR]`: the last folder has the `games4000.db` and `config.bin` read from the
card, and its marks replace the favourites of the catalog. An added game gets a file name without spaces, and a GBA one its
`.cfg`. See `docs/decisions/007-card-favourites.md`.

### Category buttons

`build.py` puts each game under one button with `classics.py`: Arcade, Naves, Peleas, Beat 'em up and Deportes are lists
of catalog ids, and Otros holds the rest (and Deportes too). `theme.py` draws the buttons with the PNG files in `icons/`
(Fluent Emoji, MIT): `joystick`, `rocket`, `martial_arts_uniform`, `boxing_glove`, `trophy` and `package`.
See `docs/decisions/004-repeats-and-categories.md`.

Each button, Otros and the main list start with the most popular games, by the one ranking in `classics.py` (most played
in Argentina and Spain in the 80s and 90s); the rest of Otros follows A-Z. See `docs/decisions/005-popularity-order.md`.

### Repeated games

`repeats.py` names each row by catalog id and factory set name. `catalog.py` hides the repeats (`HIDE`), shows rows its
other steps hid by mistake (`SHOW`) and moves or removes favourite marks (`STAR`, `UNSTAR`). The kept row is also found
by the names of the rows it hides, as far as the search key has room. `catalog.py` stops, writing nothing, if a row does not
match, if a kept row is also hidden by the list, or if a kept row is not visible.

### Western names

`catalog.py` needs `meta/western_names.tsv` in the data folder, one row per renamed game, tab separated: DB id, current name,
Western name and source (`mame` or `hand`). Lines starting with `#` are comments. It stops if the file is missing, an id is
unknown or a name does not match its game.
A listed game shows only the Western name, and its search key has both names within 72 characters. When both do not fit,
the Japanese one is cut at a whole word.
`mame` rows come from the clone links of MAME's [`hash/nes.xml`](https://github.com/mamedev/mame/blob/master/hash/nes.xml)
(CC0-1.0). `hand` rows were approved one by one. See `docs/decisions/002-western-names.md`.

## Usage

```sh
export PANDORA_DATA=<data folder>
python3 catalog.py <GAME folder> <review.md>                     # review marks: [x] visible, [?] visible and doubtful
python3 theme.py <factory GAME folder> <theme folder>            # needs Pillow
python3 build.py <GAME folder> <output folder> <theme folder>       # needs Pillow
python3 preview.py <GAME folder> <output prefix> MARIO <theme folder>   # needs Pillow and ffmpeg
python3 prototipo/armar.py [<GAME folder> <es-theme-carbon folder>]     # the Batocera page needs ffmpeg
```

`build.py` writes only what changes (database, config files, theme and a few copied files), to be copied over the card's `GAME` folder.
It stops before writing anything if a listed or ranked game in `classics.py` is missing or hidden in the catalog, if its lists and ranking do not fit each other, if a visible game has another id in the database of `<GAME folder>`, if the theme folder has no `info.json`, if the catalog asks to copy a file to an absolute path or one with `..`, or if the output folder is not empty or is inside `~/Documents/Pandora` (the original) or `<GAME folder>`.
`theme.py` checks its output folder in the same way.

## Writing the card

macOS only. `PACKAGE` is an output folder of `build.py`. Put `PANDORA_DATA` after `sudo`, or `sudo` drops it.

```sh
# 64 GB test card: --from is the package it holds now
sudo PANDORA_DATA=<data folder> python3 card.py write --card test <PACKAGE> --from <package on the card>
# original card: it must still be equal to pandora-sd.img, and the whole card is read first
sudo PANDORA_DATA=<data folder> python3 card.py write --card original <PACKAGE>
# put back what was there before the last write: the line of the card that was written
sudo PANDORA_DATA=<data folder> python3 card.py undo --card test
sudo PANDORA_DATA=<data folder> python3 card.py undo --card original
```

- What the package replaces is saved first, in `<data folder>/copias-tarjeta/`. Do not delete it while you may want to undo.
- After a cut (card pulled, Ctrl-C, power), run the same command again to finish, or `undo` to go back.
- The messages are in Spanish. `PARADO` says what was not done and `LISTO` that the card can go to the console.
- To rehearse, attach a disk image of the card's size and add `--image diskN`, without `sudo`.

The original card can be written only while it equals its image, so once. See `docs/decisions/006-card-script.md`.
