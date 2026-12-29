# 012 · A star tapped in the page is saved as a value, and counted until the console has it

Date: 2026-12-29 · Status: accepted

## Context
The page showed the stars but could not change them, and `fav` and `unfav` need a terminal. A star saved on the computer is
not on the console until the card is written, so the page has to say how many are waiting.

## Decision
- The page sends the game id and the wanted value, not a toggle, and `page.py` saves it in `changes.json` (decision 008).
- A value equal to the last known mark (the kept read of the card, else the catalog) drops the saved favourite, and the entry
  when no category is left. `fav` and `unfav` keep saving what they are told.
- The counter has stars only: those that differ from the kept read, or every saved one when there is no read.
- Saving needs the secret, the `Host` and an `Origin` that is there and is that of the page, and a small JSON body.

## Why
- A value sent twice gives the same result, and a toggle does not.
- Tapping a star and tapping it back should leave nothing to take to the console.

## Alternatives considered
- Keeping the entry when it matches the known mark: the counter would count a change that changes nothing.
- Counting in the page: a second rule in JavaScript could differ from the saved file.

## Notes
- The kept read does not follow a later write to the card: `page.py --favs` with the written folder brings it up to date.
- Without a read, dropping an entry leaves the mark that the console has, which may differ from that of the catalog.
