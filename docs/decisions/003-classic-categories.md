# 003 · Category buttons: five lists of classics plus "Otros"

Date: 2026-12-27 · Status: accepted

## Context
The console has six category buttons. Their categories hold hundreds of games each, so finding a known 80s or 90s game
through them is slow. The factory database uses five `game_type` values, and `extra_info` for the 3-4 player button.

## Decision
The buttons are Deportes, Peleas, Arcade 80s, Naves, Consola and Otros. The first five are hand-picked lists (`classics.py`);
Otros holds every other game. Deportes takes the 3-4 player button (`extra_info` 3) and `game_type` 5, so its games are
also listed in Otros. A favourite keeps `extra_info` 5 (Favoritos wins) and takes its category's `game_type`.

## Why
- A short list of known games under each button is quicker to browse than a genre with hundreds.
- Only values the factory database already uses, as a sixth `game_type` is untested.

## Alternatives considered
- Genre categories for every game: the lists stay too long to browse.
- A sixth `game_type` for Deportes: not in the factory database.
- The lists in the data folder: they are part of the product and hold no card content.

How the console filters the buttons is inferred from the factory database. On 2026-12-28 the first game of each
button was the expected one on the console; the rest of each list was not compared.
