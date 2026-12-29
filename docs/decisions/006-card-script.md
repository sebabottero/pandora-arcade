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
- Original card with no write that reached the card: the whole disk must have the SHA-256 of `pandora-sd.img` before anything
  changes, the type byte included. The type byte is read as 0x83 in that hash, so a 0x0C left by a cut passes.
- Original card written before (only with `--build`): same serial, size and table, and the files of the last write. The
  journals that reached `writing` are replayed in order: a finished one leaves its package, an undone one what it restored and
  none of what it added, starting at the last one that found the card in factory state. Each of those files must have that hash, except `config.bin` (16 bytes per game of the card's list)
  and `rcp_roms` (positions of that list), which the console rewrites. Else the image check decides, else it stops.
- An added file that the console changed is kept by `undo`, which records its hash. Until a later write replaces it, it may
  have exactly that content or be gone. The next write that has the file replaces it, after saving a copy; `undo` of that write brings it back.
- `--build` builds the package with `build.py`: with `games4000.db`, `config.bin` and `rcp_roms` of a written card, and with
  none of them while the card is on the factory list (equal to the image, or every write undone).
- The package built is saved next to the journal before it says `writing`. A cut is finished with those bytes, checked
  against the journal, never with a new build. A cut `undo` is finished only with `undo`.
- A saved favourite (`changes.json`) stops counting once written to the real original card: after the compare and the 0x83,
  before `done`. Only an entry that still has that value. `undo` puts it back, unless there is a newer value or the game is
  gone. Categories are never consumed.
- Once the card is compared and back to 0x83, the command that then fails never says the card may be half written. If
  `changes.json` cannot be updated, `write` warns and ends `done`: the favourites stay saved for the next write. In `undo`
  the journal stays `undoing`, as only a repeated `undo` can put them back.
- Test card: `--from` names the package it holds now. Its game list and favourites must match.
- Saving happens with the partition mounted read only. It is mounted read-write only after the journal says `writing`,
  and by then the save is complete and the free space checked.
- Every write is a temp file, synced, compared and renamed, the game list last. Then unmount, mount and hash again.
- The type byte is 0x0C only while working.
- A journal in `copias-tarjeta/` lets `write` finish a copy cut in `writing` or `undoing`. One that stopped while saving
  changed no file: the next `write` marks it `cancelled` and starts again with every check.
- `undo` takes the newest journal that reached `writing`, and ignores the others.
- A journal that cannot be read stops both commands, after putting the type byte back, and names its folder.
- Journals and files are synced with `F_FULLFSYNC` where it is accepted: macOS `fsync` stops at the drive's cache.

## Why
- The original card has one image as its only backup, so nothing may be guessed and every step must be reversible.
- The two hashes are constants in the script: it needs no path to the image.

## Alternatives considered
- Extending the shell script: the repo takes no `.sh` files, and its disk steps could not be tested.
- Writing a whole image: it would replace the ROMs and 31 GB for a package of about 6 MB.

## Notes
- A `PACKAGE` given by hand goes to the original card only while it equals the image (or to finish a cut): after a write or
  an undo it does not, as mounting read-write changes the file system. Later writes use `--build`, approved by the owner on
  2026-12-28. Keeping the image check for them would have made the first write the only one.
- A game taken out with `remove` leaves its file on the card, unused: no delete on the only original card.
- If the console changes or writes a file of the package (a `.cfg`, say) other than `config.bin` and `rcp_roms`, the next
  write stops and names it. If the last write added or replaced that file, `undo` frees it: it keeps an added one, and puts
  back a replaced one with a copy of the change. The console may change it again.
- Known limit: a removed game leaves its files on the card. If the console changes one after a later write finished, the
  last journal does not name it as added, so `undo` does not help and writes keep stopping.
- Known limit: after `undo`, if the console changes or deletes a file that `undo` restored, writes stop and another `undo`
  has nothing left to do.
- `PANDORA_DATA` is required: a save next to the script would be lost with a worktree.
- `read` was added later and does not follow the image check or the save: see `013-page-card.md`.
- A rehearsal (`--image`) keeps its own saves: an image of the card has the same volume serial number.
- Do not pull the original card while its files are saved (seconds). Back in the Mac with type 0x0C, macOS mounts it by itself
  and changes some bytes (seen on an image), so `write` stops for good. No file is lost.
- Rehearsed on clones of the card image: original write, undo, test write, and forced cuts in every phase. Run
  twice on the real test card on 2026-12-28 (write). The tests use a fake disk.
