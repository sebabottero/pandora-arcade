# 009 · The theme follows the console's language: Spanish or English

Date: 2026-12-28 · Status: accepted

## Context
The theme had Spanish texts and replaced only `dx.en.1280x720`, the English folder. The console has a folder per language
(`en`, `sp`, `cn`, `ko`, `tw`) and its settings choose which one it uses, so the other four showed the factory theme.

## Decision
- `theme.py` writes the five folders: Spanish texts in `sp`, English ones in the other four. `build.py` needs all five.
- Each keeps the picture sizes, channels, keyboard letters and `info.json` of its factory folder. The factory pictograms always
  come from `en`.
- In `cn`, `ko` and `tw` the game names keep the factory font and size, as OpenSans has no Chinese or Korean. The Korean
  keyboard is drawn with the card's `wqy-microhei.ttc`.

## Why
- The console's setting already says which language the player wants.
- One run of `theme.py` writes all of them: a theme cannot be forgotten.

## Alternatives considered
- A theme per language, chosen on the command line: a package could carry one and leave the others factory.
- Chinese and Korean translations: nobody here can check them.

## Notes
- Accepted limit: with a game selected, some long factory names (28 in Korean, 2 in each Chinese) pass the end of the yellow
  row, and their tail is hard to read. Game names are not part of the theme.
- In the Chinese folders the tip images are narrower, so "Search / Menu" is drawn in a smaller size.
- Checked with `preview.py` and contact sheets, not yet on the console.
