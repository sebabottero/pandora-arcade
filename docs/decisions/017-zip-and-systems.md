# 017 · Every installed console emulator, and a downloaded .zip as it is

Date: 2026-12-30 · Status: accepted

## Context
The console has emulators for SNES, Game Boy, Game Gear, Mega Drive and PS1 that `add` did not reach, and games are
downloaded as `.zip`. A DS `.zip` was taken as an arcade game, which cannot start.

## Decision
- `add` takes those systems, checked by content, and a `.zip` with one console game is unpacked into it. A `.zip` with no
  console file stays an arcade game, byte for byte.
- SNES, GBC, GG and SMS use the factory emulators 15, 12 and 13; Mega Drive uses 17 (picodrive, as 2 of its 3 factory
  games); PS1 uses 16. Their folders are those of the console's launcher: `romssfc`, `romsgbc`, `romsgg`, `romsmd`, `romsp`.
- SNES, GBC, GG and Master System have no factory game, so these systems and Mega Drive and PS1 do not copy one: the folder,
  the two values of `config.bin` (-1, 0) and the fields of the database are written by `build.py`. The fields it does not set
  come from the first factory GBA game, which `added.json` records as the model. No `.cfg` file is written.

## Why
- One emulator per suffix needs no choice from the owner, and the content check stops a file that was renamed.
- A refusal that says why is better than a game that does not start.

## Alternatives considered
- Copying a factory game of the same system as for NES: most of these systems have none.
- Several tracks of PS1 (`.cue` and its files), or converting discs: the owner chose one file per game.
- A choice of emulator for console games: nothing says yet that one is needed.

## Notes
- **Nothing here was tried on the console:** not that the menu starts emulators 12, 13 and 15, nor a `.pbp`, nor any game of
  these systems. They are marked "a probar".
- No screenshot is searched for these systems: they show "sin imagen".
- **PS1 is large.** `card.py` holds the whole package in memory, every write needs free space on the card for the whole
  package, and it keeps two copies of each added game on the Mac, in the folder of the write.
- Two zips that each hold `rom.nes` collide, and `--title` does not help: unzip and rename.
- A Mega Drive dump named `.bin` inside a `.zip` is taken as arcade.
- After a game of a new system is added, an older version of these scripts calls `added.json` damaged.
- An entry whose start cannot be read, with no other console file, leaves the `.zip` as arcade.
