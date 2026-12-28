# 011 · The games are browsed in a page served by the computer, only to itself

Date: 2026-12-28 · Status: accepted

## Context
Finding a game among about 3,000 rows is slow in a terminal. The page has to show the saved changes, and later save new ones
and write the card with a button, which a static HTML file cannot do. Any web page open in the browser can send requests to
a server on the same computer.

## Decision
- `page.py` serves `page.html` with the standard library on 127.0.0.1, on a free port, until Ctrl-C.
- Every request needs a secret of that run, in the path, and its own `Host` (against DNS rebinding) and `Origin`. The rest
  gets 403. Requests are not logged, as they hold the secret.
- Games, order and names come from the code of `pandora.py find`. Each tab holds the rows that its console button reads.
- The stars are those of the last read of the card given with `--favs`, kept in `last-read/`, else those of the catalog.
- Search runs in the page, over the keys that `pandora.matches` uses.

## Why
- A button that runs a command needs a server, and the standard library one adds no dependency.
- A second way to order or match the games would drift from the package that `build.py` writes.

## Alternatives considered
- A static HTML file with the data inside: it shows an old menu and cannot run anything.
- A secret in a cookie: the browser sends it also in requests that another page starts.

## Notes
- A program of the same user can read the data folder and the browser: the secret protects from web pages, not from it.
- `Todos` lists each game once. The console also repeats the favourites on top of its own list.
