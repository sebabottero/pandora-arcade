# 013 · The page reads and writes the card with `card.py` under sudo

Date: 2026-12-29 · Status: accepted

## Context
The page saved stars that only reached the console through a command in the terminal, and it showed the card's marks only
after the owner read the two files by hand. The raw disk needs root; a web server must not run as root.

## Decision
The two buttons of the page start `sudo -k -A ... card.py` as a separate process, with fixed arguments. `askpass.py` is a
macOS dialog that hands the password to `sudo`: the page and its server never see it. `card.py read` is new.

## Rules
- `POST card` takes only `{"action": "read"|"write"}`, with the refusals of a star. Nothing in the command comes from the request.
- Without exactly one card of the original's size, nothing starts and no password is asked.
- One operation at a time: the page takes no star meanwhile, and `card.py` holds a lock on `copias-tarjeta/` so that a
  command in the terminal cannot work on the card at the same time.
- The process runs in its own session and is never killed: Ctrl-C or a closed terminal make `page.py` wait for it.
- After a write, the stars are read from the package just written, so the card is not opened twice.
- `card.py read` is **the exception** to the rules of decision 006: no image check and no save. It only takes a card with a
  write journal for its serial (a rehearsal's journal never counts for the real card) and no unfinished write; it mounts the
  partition read only, and the only byte it writes is the type byte, which goes back to 0x83.

## Why
- A card never written must keep every byte of its image: macOS could mount it read-write after the type change, and the
  first write would then refuse it. A written card is accepted by its files, so that risk is not there.
- Reading the whole card to compare it would take minutes for two files that are only read.

## Alternatives considered
- Copying the `sudo` command to the clipboard: the owner asked for a button.
- A helper installed as root, or a `sudoers` rule without password: both leave root access open after the page closes.

## Notes
- macOS only. The buttons were not tried on Windows or Linux, and `askpass.py` cannot work there.
- A write needs `page.py --game FOLDER --theme FOLDER` and a Python with Pillow.
