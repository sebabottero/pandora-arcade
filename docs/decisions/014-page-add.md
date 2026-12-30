# 014 · The page adds and removes games with the functions of `pandora.py`

Date: 2026-12-30 · Status: accepted

## Context
Adding a game needed a command in the terminal. The page could already write the card, so it was the missing step.

## Decision
`pandora.py` has `add_game` and `remove_game`, used by its commands and by the page. `POST add` sends the raw file, with the
name, title, category and emulator in URL-encoded headers; `POST remove` sends `{"id": n}`.

## Rules
- The refusals of a star apply to both. A foreign `add` is refused without reading the file. One of the page is read to the
  end before it is answered, or the reason would be lost with the connection.
- The file is streamed to a temp folder under its base name, up to 512 MiB; a name with a path in it is refused.
- Neither runs while `card.py` works. The card job's lock is held during the change, so a button cannot start in between.
- An empty field sends no header: adding the same `.zip` for another emulator keeps its title and category.
- Only added games can be removed.

## Why
- One set of rules: what the command refuses, the page refuses with the same words, plus what to do in the page.
- A raw body needs no multipart parser and no new dependency.

## Alternatives considered
- A multipart form: the standard library no longer parses it (`cgi` was removed).
- A path typed in the page: the browser does not give one, and the server would open any file asked for.

## Notes
- The star counter still counts stars only: it does not say that added or removed games are not on the console yet.
