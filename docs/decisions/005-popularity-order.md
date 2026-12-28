# 005 · Games ordered by popularity

Date: 2026-12-28 · Status: accepted

## Context
Every list on the console was alphabetical, so the first pages of a button showed little-known games and the classics were
pages away.

## Decision
`classics.py` holds one ranking, `RANK`: every listed game and about 100 known games that stay in Otros (`KNOWN`), most
popular first. `build.py` numbers the rows in that order and every other game follows A-Z. Popular means most played in
Argentina and Spain by people who played in the 80s and 90s, arcade or home console; it replaced "the West in general".
The first 10 games of each of the five buttons are from ten different series.

## Why
- No single reliable ranking exists: the order is a judgement, and the owner approved it.
- The database holds one order (the row id), so each button, Otros and the main list are this one ranking, filtered.

## Alternatives considered
- One order per button: the database has one id.
- A ranking file in the data folder: the order is a decision of the product, like the lists.

## Notes
- The main list is no longer A-Z at the start. The console still puts the favourites first there.
- That the buttons follow the row id is inferred from the alphabetical order seen on the console: the first game of each
  button matched on 2026-12-28.
- `build.py` stops when `RANK`, `KNOWN` and the lists do not fit each other, or a ranked game is missing or hidden.
