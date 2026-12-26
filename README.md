# pandora-arcade

Clean catalog, menu theme and game manager for a Pandora Games 21S (AUSTAR-L01) arcade console.

| File | What it does |
|---|---|
| `identify.py` | Matches every game in the console database to its real title |
| `catalog.py` | Removes duplicates and assigns categories |
| `theme.py` | Builds the menu theme from the factory art |
| `build.py` | Writes the database, favourites and theme to an output folder |
| `preview.py` | Draws simulated console screens |
| `prototipo/plantilla.html` | Game manager prototype |

## Status

Prototype. Nothing here has run on a real console yet, and there are no tests yet.

The scripts look for their data (`meta/`, `key.bin`, `catalog.json`) next to themselves.
That data is not in this repo: no ROMs, factory art, image key or card copies.
