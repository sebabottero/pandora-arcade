# 006 · The card is written by `card.py`, with a full undo

Date: 2026-12-28 · Status: accepted

## Context
The package was copied with a shell script kept outside the repo. It only took the 64 GB test card, saved 3 of the files it
replaced, could not finish a copy cut in the middle of a file, and compared before unmounting. The original card is next.

## Decision
`card.py` (Python, macOS `diskutil`) writes a package to the test card or the original, and takes it back with `undo`.
It accepts one disk, chosen by size and by its partition table, and saves everything it replaces before the first write.

## Rules
- Disk: exactly one external, removable USB disk of 63,864,569,856 bytes (test) or 31,299,993,600 bytes (original). Its first
  sector is the one of `pandora-sd.img`; only the type byte of partition 3 (offset 482) may differ.
- Original card: the whole disk must have the SHA-256 of `pandora-sd.img` before anything changes, the type byte included.
- Test card: `--from` names the package it holds now. Its game list and favourites must match.
- Every write is a temp file, synced, compared and renamed, the game list last. Then unmount, mount and hash again.
- The type byte is 0x0C only while working.
- A journal in `copias-tarjeta/` lets `write` finish after a cut. `undo` uses it to put back what was there.

## Why
- The original card has one image as its only backup, so nothing may be guessed and every step must be reversible.
- The two hashes are constants in the script: it needs no path to the image.

## Alternatives considered
- Extending the shell script: the repo takes no `.sh` files, and its disk steps could not be tested.
- Writing a whole image: it would replace the ROMs and 31 GB for a package of about 6 MB.

## Notes
- The original card can be written only while it equals the image. After a finished write, or an undo (mounting changes the
  file system), it does not, and `write` stops. A second package for it needs a new decision.
- `PANDORA_DATA` is required: a save next to the script would be lost with a worktree.
- A rehearsal (`--image`) keeps its own saves: an image of the card has the same volume serial number.
- Not tried on a real disk or a disk image when this was written: the tests use a fake disk.
