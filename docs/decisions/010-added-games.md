# 010 · Games added by the owner are kept apart, and join the catalog in each build

Date: 2026-12-28 · Status: accepted

## Context
`catalog.py` writes `catalog.json` again on every run, from the database of the console. A game of the owner is in neither.
A row also needs what only the factory has: the other fields of the database, two values of `config.bin` and a ROM folder.

## Decision
- `pandora.py add` copies the file into `added/`, in the data folder, and records the game in `added.json`. `build.py` reads
  both and puts the game in the package. Without `added.json` the package does not change.
- Each added game takes a factory game of the same emulator as its model, and goes to the folder where that emulator's
  files mostly are. Its id starts at 100000 and is not used again.
- A `.zip` without a certain emulator is not refused. It takes the one of the factory set with the most similar name (4 letters
  or more), else the most used one, and `add --emu` changes it.
- **Every arcade add is marked "to try":** nothing certifies an emulator before the console.
- A game already in the catalog is refused: same file name on any row, or same title as a visible or added game of the
  same system.
- `build.py` stops before writing if `added.json` is damaged, a copy is missing, the file or its `.cfg` is already in the
  `GAME` folder, or the game no longer fits the catalog.

## Why
- The factory database stays the base of each build, so an added game is undone by not building it.
- Card folders hold files with no row, such as the BIOS: writing over one would break other games.

## Alternatives considered
- Writing the added rows into `catalog.json`: the next `catalog.py` run drops them.
- Refusing a doubtful `.zip`: the owner prefers to try it on the console.

## Notes
- **The console has not been tried** with an added game: emulator, folder and model come from the data.
- `remove` takes the game out of the next package. A file already copied to the card stays there, unused. To solve with the card
  write of the `pandora` CLI (PR 3).
- The mark an added or removed game left on the card does not stop a build: `gone` in `added.json` lists what was removed.
