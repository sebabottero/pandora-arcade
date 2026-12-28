# 008 · Changes of favourites and categories are saved apart, and applied last

Date: 2026-12-28 · Status: accepted

## Context
`catalog.py` writes `catalog.json` again on every run, `classics.py` sets the category of every game in each build, and the
marks read from the card replace the favourites. A change edited in the catalog is lost in one of those three steps.

## Decision
- `pandora.py` saves each change in `changes.json`, in the data folder: catalog id, name of the game in the catalog, and the
  favourite, the category or both. `build.py` applies them after `classics.py` and after the marks of the card.
- When the console and a saved change disagree about a game, the saved change wins.
- A name that matches several games changes nothing. An id is exact, also when it reads like a name (1942).
- `build.py` stops before writing if a saved change is for a game that is missing, hidden or another one.

## Why
- A saved change is an explicit request, and the last step is the only one that nothing overwrites.
- The id alone could point to another game in another database: the name saved with it shows that.

## Alternatives considered
- Editing `classics.py` or `repeats.py`: personal choices change often and are not code (decision 007).
- Skipping a change that no longer fits: the owner would find out on the console.

## Notes
- The file keeps the name of the button and not its numbers, as Deportes and Otros share one `game_type` (decision 004).
- A new category does not change the place of the game in the popularity order (decision 005).
- A saved favourite keeps winning over later edits on the console until `card.py` writes it to the original card with
  `--build`, which removes it from the file (decision 006). A saved category stays: every build starts from the catalog.
