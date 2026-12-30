# AGENTS.md

Catalog, menu theme and game manager for a Pandora Games 21S (AUSTAR-L01) arcade console. Python 3.11, plus one HTML page.

## Commands
- Done = this is green: `python3 -m unittest discover -s tests`
- `build.py`, `theme.py` and `preview.py` also need Pillow. The tests do not.
- `shots.py` uses `ffmpeg` when it is installed (optional). The tests need neither it nor the network.

## Layout
- `identify.py` → `catalog.py` → `build.py`: match titles, clean the catalog, write the card files. Run in that order.
- `theme.py`, `preview.py`: build the menu theme and draw simulated console screens.
- `pandora.py`: searches the games, saves favourites and categories in `changes.json`, which `build.py` applies last, and adds or removes games.
- `added.py`: what `add` and `remove` do; the games are in `added.json` and `added/`, which `build.py` puts in the package.
- `shots.py`: the screenshot of a game as its video in `movies-propias/`, from thumbnails.libretro.com or libretro's GitHub. `pandora.py add` and
  the page run it after an add; `remove` deletes what it made.
- `page.py`, `page.html`: a page served to this computer only, to browse, search, add and remove games. A tap on a star is saved in `changes.json`; `--favs` keeps a copy of the card read in `last-read/`. Its two card buttons run `card.py` with sudo; `askpass.py` is the password dialog.
- `card.py`: copies a `build.py` output to the microSD, or builds it from what is on the original card (`--build`), undoes
  it, and reads its favourites (`read`). macOS, with sudo: run by the owner, or by a button of `page.py` with the owner's password.
- `README.md` is for visitors; how to run each script is in `docs/usage.md`.
- `tests/`: repo rules and script tests.
- The scripts read their data (`meta/`, `key.bin`, `catalog.json`) next to themselves; all but `identify.py` use `PANDORA_DATA` instead when it is set, and `card.py`, `pandora.py` and `page.py` require it. That data is not in git.

## Rules
Every rule in this section is either `E:` (a test fails CI when it breaks) or ends with `(until YYYY-MM-DD)`: by that date, test it or delete it.
- E: Only `.py`, `.md`, `.html` and `.yml` files up to 60 KB, in every commit, plus the two README screens in `docs/img/` (no game or factory art in them). Why: ROMs, factory art, `key.bin` and card copies are not ours to publish, and a deleted file stays in the history. Test: `test_no_card_content_in_git`, `test_only_the_two_readme_screens_may_be_images`.
- E: Every Python file compiles. Why: `build.py` and `theme.py` are run by hand against card files, not by a build that would catch it. Test: `test_sources_compile`.
- E: `build.py`, `theme.py` and `preview.py` refuse to write inside the original card content (`Documents/Pandora`). Why: it is the only backup. Test: `Guard` in `tests/test_build.py`, `test_an_output_that_could_touch_the_original_or_mix_with_old_files_stops_before_writing` and `PreviewOutput` in `tests/test_theme.py`.
- E: `card.py` writes only to the card asked for (size and partition table; the original must equal its image, or be the same card with the files of the last write), saves what it replaces before writing, and leaves partition 3 as type 0x83. The one exception is `read`: no image check and no save, only on a card with a write journal, and the type byte is the only byte it writes. Why: the card may hold the only copy of what was on it, and the console does not start from a wrong table. Test: `tests/test_card.py`, `tests/test_card_update.py`, `tests/test_card_games.py`, `tests/test_card_read.py`.
- Never paste key bytes or a generated catalog into an allowed file. Why: the test above only sees type and size. (until 2027-01-31)

## Risk tiers
| Tier | Examples | Review before merge |
|---|---|---|
| Low | Docs, page text, a test-only change | Independent reviewer report (a short one is fine) |
| Medium | Hide rules, categories, theme, search keys | Reviewer report checked against the criteria, every criterion has a test |
| High | Anything that writes to a card: `card.py`, `build.py`, backup, import | Reviewer report + the human reads the diff |

Product decisions go in `docs/decisions/NNN-<topic>.md` (copy `000-template.md`).

## Boundaries
No test can check these: the reviewer does.
- Never turn a red test green by loosening the assertion or skipping the test.
- Do not flash or write to a real card unless asked.
- Never write to the original card content (`Documents/Pandora`), by script or by hand. Why: it is the only backup.
- No new dependencies without asking.
