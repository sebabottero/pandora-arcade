# pandora-arcade

Clean catalog, menu theme and game manager for a Pandora Games 21S (AUSTAR-L01) arcade console.

| File | What it does |
|---|---|
| `identify.py` | Matches every game in the console database to its real title |
| `catalog.py` | Removes duplicates, assigns categories and hides NES games only in Japanese or Chinese that need reading |
| `theme.py` | Builds the menu theme from the factory art |
| `build.py` | Writes the database, favourites and theme to a new or empty output folder |
| `preview.py` | Draws simulated console screens |
| `prototipo/plantilla.html` | Game manager prototype |
| `prototipo/batocera.html` | Simulation of the Batocera alternative, with the same games |
| `prototipo/armar.py` | Fills both prototypes with the catalog |

## Status

Prototype. On 2026-12-27 a test card booted on a real console: games ran and the menu colours were right. The full-size
favourite star and the search have not been checked there yet.

Tests: `python3 -m unittest discover -s tests` (standard library only).

## Data folder

The scripts read and write their data (`meta/`, `key.bin`, `catalog.json`, `fonts/`) next to themselves.
`catalog.py`, `theme.py`, `build.py`, `preview.py` and `prototipo/armar.py` use `PANDORA_DATA` instead when it is set.
`identify.py` always uses its own folder.
That data is not in this repo: no ROMs, factory art, image key or card copies.

## Usage

```sh
export PANDORA_DATA=<data folder>
python3 catalog.py <GAME folder> [review.md]                     # review marks: [x] visible, [?] visible and doubtful
python3 theme.py <factory GAME folder> <theme folder>            # needs Pillow
python3 build.py <GAME folder> <output folder> <theme folder>       # needs Pillow
python3 preview.py <GAME folder> <output prefix> MARIO <theme folder>   # needs Pillow and ffmpeg
python3 prototipo/armar.py [<GAME folder> <es-theme-carbon folder>]     # the Batocera page needs ffmpeg
```

`build.py` writes only what changes (database, config files, theme and a few copied files), to be copied over the card's `GAME` folder.
It stops before writing anything if the theme folder has no `info.json`, if the catalog asks to copy a file to an absolute path or one with `..`, or if the output folder is not empty or is inside `~/Documents/Pandora` (the original) or `<GAME folder>`.
