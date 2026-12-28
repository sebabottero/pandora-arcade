# 004 · One row per game, and five new category lists

Date: 2026-12-27 · Status: accepted (supersedes the buttons and lists of 003)

## Context
The card lists many games several times (other machine, 4-player row, copy under another name), and some good rows were
hidden by the title rules. The buttons of 003 left known classics in Otros, mixed one-on-one fighters with beat 'em ups,
and sorted by machine ("Consola").

## Decision
`repeats.py` lists, row by row, what `catalog.py` hides, shows again and re-stars; the kept row is found by the label and
`alt` names of the rows it hides. The buttons are Arcade, Naves, Peleas, Beat 'em up, Deportes and Otros: the first five
are hand-picked lists (`classics.py`) by kind of game, on any machine, and Otros holds every other game (and Deportes too).

## Why
- Different games share a title (Contra and Super Contra, arcade and NES Strider), so a title rule at run time would hide
  good games. Explicit pairs can be reviewed one by one.
- A row is an id and its factory set name, so a changed database stops the build instead of hiding another game.

## Alternatives considered
- A title rule in `catalog.py`: see above; it also misses copies under another name.
- Comparing ROM content at run time: it only covers NES. It was used once, to choose the pairs.
- Hiding every row with similar content: similar is not always the same game, so only the listed pairs are hidden.

## Notes
- A list needs the review file of `catalog.py`: without it some kept rows are hidden and it stops.
- Hiding the "(4P)" rows may lose 3-4 player play. Checked on the console on 2026-12-28 with one game only: a third player joins
  Captain Commando.
- The search key holds 72 characters (`build.py`): a game with many repeats is not found by all their names.
- Each button keeps the `game_type` and `extra_info` of 003: Beat 'em up takes the one of "Consola", Arcade of "Arcade 80s".
