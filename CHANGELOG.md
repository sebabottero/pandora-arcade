# Changelog

Versions follow `MAJOR.MINOR.PATCH`. Each one is a git tag, such as `v1.0.0`, on a commit whose code builds that package.

## Unreleased

- **Added games:** `pandora.py add` takes a `.nes`, `.gba` or arcade `.zip` file and `remove` takes it out; the next build puts
  it in the package. Arcade ones are marked to try. Not tried on the console yet.
- **Favourites and categories:** `pandora.py` searches the games and saves favourites and categories for the next
  build. (#21)
- **Licence:** the code is now MIT.
- **Docs:** a README for visitors, with two screens; the details moved to `docs/usage.md`.
- **Removed:** the simulation of the Batocera screens.

## 1.0.0 · 2026-12-28

First full version. Checked on a real console with the test card.

- **Games:** 3,024 games with Western names and no repeats. Games that would read the same show what tells them apart.
- **Menu:** own theme, five category buttons and Otros, each starting with the best known games.
- **Favourites:** 23, taken from the marks made on the console.
- **Added game:** Super Mario Advance 2 (GBA).
- **Card script:** `card.py` checks the card, saves what it replaces, compares every file and can undo.

To tell whether a card holds this version, the SHA-256 of its `games4000.db` is
`cb9f9b9425064eacb699a8bea13af37ad40bad21bf5236d71207fd726bfa1f61`. A rebuild can give other bytes with another SQLite version.
