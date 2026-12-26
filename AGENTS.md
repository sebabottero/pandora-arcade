# AGENTS.md

Catalog, menu theme and game manager for a Pandora Games 21S (AUSTAR-L01) arcade console. Python 3.11, plus one HTML prototype.

## Commands
- Done = this is green: `python3 -m unittest discover -s tests`
- `build.py`, `theme.py` and `preview.py` also need Pillow. The tests do not.

## Layout
- `identify.py` → `catalog.py` → `build.py`: match titles, clean the catalog, write the card files. Run in that order.
- `theme.py`, `preview.py`: build the menu theme and draw simulated console screens.
- `prototipo/plantilla.html`: game manager prototype. It saves nothing.
- `tests/`: repo rules and behaviour tests.
- The scripts read their data (`meta/`, `key.bin`, `catalog.json`) next to themselves. That data is not in git.

## Rules
Every rule is either `E:` (a test fails CI when it breaks) or ends with `(until YYYY-MM-DD)`: by that date, test it or delete it.
- E: Only code and docs in git: no ROMs, factory art, `key.bin`, card copies or generated catalogs. Why: they are not ours to publish. Test: `test_no_card_content_in_git`.
- E: Every Python file parses. Why: a broken script could stop halfway through writing a card. Test: `test_sources_parse`.
- Never write to the original card content (`Documents/Pandora`). Why: it is the only backup. `build.py` does not block it yet. (until 2027-01-31)
- Never turn a red test green by loosening the assertion or skipping the test.

## Risk tiers
| Tier | Examples | Review before merge |
|---|---|---|
| Low | Docs, prototype text, a test-only change | Independent reviewer report (a short one is fine) |
| Medium | Hide rules, categories, theme, search keys | Reviewer report checked against the criteria, every criterion has a test |
| High | Anything that writes to a card: `build.py`, backup, import | Reviewer report + the human reads the diff |

Product decisions go in `docs/decisions/NNN-<topic>.md` (copy `000-template.md`).

## Boundaries
- Do not flash or write to a real card unless asked.
- No new dependencies without asking.
