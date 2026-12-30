# Usage

How to run each script, and the rules they follow. Start with the [README](../README.md).

`<GAME folder>` is a copy, on the computer, of the files at the root of partition 3 of the console's microSD: `games4000.db`,
`config.bin`, the theme, the videos and the ROM folders.

macOS does not open that partition: it is FAT32, but the card's table marks it as Linux (type 0x83). `card.py` changes the type while
it works and puts it back, only on the cards it accepts. Do not leave it changed: the console does not start from a wrong table.

## Run the scripts

```sh
export PANDORA_DATA=<data folder>
python3 identify.py <GAME folder>                                # reads meta/ and writes identified.json next to the script
mv identified.json "$PANDORA_DATA"/                              # catalog.py reads it from the data folder
python3 catalog.py <GAME folder> <review.md>                     # review marks: [x] visible, [?] visible and doubtful
python3 theme.py <factory GAME folder> <theme folder>            # needs Pillow
python3 build.py <GAME folder> <output folder> <theme folder>       # needs Pillow
python3 pandora.py find MARIO                                    # search, change and add games for build.py: see below
python3 page.py                                                  # browse, search and star them in the browser: see below
python3 preview.py <GAME folder> <output prefix> MARIO <theme folder> [language]   # needs Pillow and ffmpeg
```

`build.py` writes only what changes (database, config files, theme and a few copied files), to be copied over the files at the root of the card's partition 3.
It stops before writing anything if a listed or ranked game in `classics.py` is missing or hidden in the catalog, if its lists and ranking do not fit each other, if a visible game has another id in the database of `<GAME folder>`, if the theme folder lacks the `info.json` of a language, if the catalog asks to copy a file to an absolute path or one with `..`, if `changes.json` is damaged or names a game that is missing, hidden or another one, if an added game has a problem (see below), or if the output folder is not empty or is inside `~/Documents/Pandora` (the original) or `<GAME folder>`.
`theme.py` checks its output folder in the same way.

### Theme languages

The console has one `dx.<language>.1280x720` folder per language: `en`, `sp`, `cn`, `ko` and `tw`. `theme.py` writes the
five of them and `build.py` copies each to its own. The theme's texts are Spanish in `sp` and English in the other four.
`preview.py` takes the language as its last argument (default `en`); an empty theme folder (`""`) shows the card's own theme.
See `decisions/009-theme-languages.md`.

## Data folder

The scripts read and write their data (`meta/`, `key.bin`, `catalog.json`, `fonts/`, `icons/`) next to themselves.
`catalog.py`, `theme.py`, `build.py` and `preview.py` use `PANDORA_DATA` instead when it is set.
`identify.py` always uses its own folder. `card.py`, `pandora.py` and `page.py` need `PANDORA_DATA` and stop without it.
That data is not in this repo: no ROMs, factory art, image key or card copies.

| What | Used by |
|---|---|
| `meta/`: `nes_nointro.dat`, `nes_genre.dat`, `fbneo.dat`, `fbneo_ng.dat`, `mame2010.xml`, `mame2003plus.xml`, `catver.ini` | `identify.py`, from the folder of the script |
| `meta/western_names.tsv` and `meta/nes_nointro.dat` | `catalog.py`, from the data folder |
| `key.bin`, the image key | `theme.py`, `preview.py` |
| `changes.json`, written by `pandora.py` and by the stars of `page.py` | `build.py`, `pandora.py`, `page.py` |
| `added.json` and `added/` (copies of the added files), written by `pandora.py` and `page.py` | `build.py`, `pandora.py`, `page.py` |
| `movies-propias/`, your own videos, put there by hand, and the screenshots of added games (`shots.py`) | `build.py`, `card.py`, `shots.py`, `page.py` |
| `last-read/` (`games4000.db` and `config.bin` read from the card), written by `page.py --favs` and its two card buttons | `page.py` |
| `copias-tarjeta/`, what each write replaced, written by `card.py` | `card.py`, `page.py` |
| `fonts/Bungee.ttf`, `fonts/Rubik.ttf` and `icons/` | `theme.py` |

The review file of `catalog.py` marks NES games to keep although they are in Japanese or Chinese: ``- [x] name `id` ``. The lists in
`repeats.py` and `classics.py` fit the author's review file. With an empty one, `catalog.py` stops because some listed games are hidden.

### Long names

`build.py` cuts a name that does not fit its row. When several games would read the same, each shows a shorter start, "..."
and the words that tell it apart (English and Spanish menus). A game keeps the cut name when nothing follows the start it
shares with the others, or when those names do not all start with the same word.

### Favourites and added games

`build.py GAME_DIR OUT_DIR THEME_DIR [FAVOURITES_DIR]`: the last folder has the `games4000.db` and `config.bin` read from the
card, and its marks replace the favourites of the catalog. With those files, the per-game settings of `config.bin` and the
recent games (`rcp_roms`, when the folder has it) are kept too, except the settings of an added game whose emulator changed. A favourite saved with `pandora.py` wins over both. An added game gets a file name without spaces, and a GBA one its
`.cfg`. See `decisions/007-card-favourites.md`.

### Change favourites and categories

```sh
python3 pandora.py find contra                 # id, system, category, favourite (★ or -) and name of each visible match
python3 pandora.py find contra --favs <folder> # the same, with the marks read from the card (the folder that build.py takes)
python3 pandora.py fav 557                     # by id
python3 pandora.py unfav "super contra"        # or by a part of the name
python3 pandora.py cat 557 Naves               # Arcade, Naves, Peleas, "Beat 'em up", Deportes or Otros
```

- **Nothing reaches the card yet:** each change is saved in `changes.json`, in the data folder, and the next `build.py` uses it.
  Running `catalog.py` again does not lose it.
- **More than one match:** `fav`, `unfav` and `cat` change nothing and list the candidates, to choose one by id.
- **A number is always an id:** `fav 1942` marks the game with id 1942, not the game called 1942. The command shows which game it
  changed and lists the ones with that number in their name.
- **A saved category stays** until another one replaces it. **A saved favourite** wins over the mark made on the console until
  `card.py write --card original --build` puts it on the card: then it stops counting, so later edits on the console are kept.
  After that, `find` shows the mark of the catalog; with `--favs <copy folder>/package` it shows the written one.
- To drop a change, delete its entry from `changes.json`. `build.py` asks for that when the game is no longer visible.
- **Deportes:** the console does not show a favourite in that button, only in Favoritos and Otros.

The messages are in Spanish. The exit code is 1 when nothing was found or changed. See `decisions/008-saved-changes.md`.

### Add and remove games

```sh
python3 pandora.py add game.nes --cat Peleas         # a console game (see below); --title T, else the file name
python3 pandora.py add download.zip                  # a .zip with one console game inside adds that game
python3 pandora.py add set.zip --emu 51              # arcade only; the same .zip again changes the emulator
python3 pandora.py remove 100000                     # an added game, by id or name
```

- **The next `build.py` puts it in the package.** `find` shows it, and `fav` and `cat` work on it.
- **What is taken:** a console game, checked by its content, or a `.zip` (see "Zip files" below).

| System | Suffixes | What is checked | Folder on the card |
|---|---|---|---|
| NES | `.nes` | its header | where the factory games of its model are |
| GBA | `.gba` | its header | where the factory games of its model are |
| SNES | `.sfc`, `.smc` | at least 32 KiB, whole KiB (512 bytes more are accepted) | `romssfc` |
| Game Boy / Color | `.gb`, `.gbc` | the start of the Nintendo logo | `romsgbc` |
| Game Gear, Master System | `.gg`, `.sms` | at least 8 KiB, in blocks of 8 KiB (512 bytes more are accepted) | `romsgg` |
| Mega Drive | `.md`, `.gen`, `.smd` | `SEGA` in the header (`.smd`: or its copier mark) | `romsmd` |
| PS1 | `.bin`, `.img`, `.pbp` | a raw disc image with `PLAYSTATION`, or the PBP mark | `romsp` |

- **PS1 is one file per game.** A `.cue` with several tracks is refused, and nothing is converted.
- **SNES, Game Boy, Game Gear, Master System, Mega Drive and PS1 are "a probar" (to try):** none has been started on the
  console. They show "sin imagen", as no screenshot is searched for them.
- **The names `neogeo` and `pgm`** are refused.
- **Already there:** the file name of any row of the catalog, or the title of a visible game of the same system, is refused
  and the game is named. So is one that was already added.
- **Name on the card:** only letters and numbers; an arcade one in lower case, keeping `_`. A game from a `.zip` takes the
  name it has inside. A warning says when that changed the
  name of a `.zip`, as the console may not load it.
- **Arcade games are "a probar" (to try):** nobody has tried the emulator on the console. Without `--emu` it is the one of the
  factory set with the most similar name, else the most used one.
- **`build.py` stops** before writing if `added.json` is damaged, a copy is missing, the file or its `.cfg` is already in
  `<GAME folder>`, or the game no longer fits the catalog. The message names the game and, when it helps, the `remove` command.
- **It looks for a screenshot** of the new game, which contacts `thumbnails.libretro.com` (see "Screenshots" below).
- **`remove` does not delete from a card:** a file already copied there stays, unused, also after the next write.

See `decisions/010-added-games.md`.

#### Zip files

- **Which kind it is:** a `.zip` with no console file inside is an arcade game, copied as it is. One `.bin` or `.img` counts as
  a console file only when it is a raw disc image, and a `.md` only with `SEGA` in its header. Folders, `__MACOSX/` and names
  that start with `._` or `readme` are ignored.
- **One console game** is unpacked and added as that game; the `.zip` itself is not kept. A `.cue` of one track next to its
  disc image is ignored. Up to 64 MB, or 1 GB for PS1.
- **Refused, saying why and writing nothing:** several console games; a system the console has no emulator for (`.nds`,
  `.n64`, `.z64`, `.v64`, `.pce`, `.gdi`, `.cdi`, `.cso`, `.fds`, `.rvz`, `.wbfs`); a format that is not supported (`.iso`,
  `.chd`, `.7z`, `.ecm`, `.mdf`, `.mds`, `.zip` inside a `.zip`, or a `.cue` that does not describe the one disc image next to
  it); a PS1 game with several tracks, by its `.cue` or by other `.bin`/`.img` files next to the disc image; an empty or broken
  `.zip`, or one whose console game cannot be read (encrypted, for example).
- **A disc image that cannot be read is not seen:** a `.bin` or `.img` that is encrypted, or packed in a way Python does not
  read (Deflate64, for example), is not recognised, and with no other console file the `.zip` is added as arcade.
- **Two zips that each hold `rom.nes`** collide, and `--title` does not help: unzip one and rename the file.
- **A Mega Drive game named `.bin`** inside a `.zip` is taken as arcade: rename it to `.md`.

See `decisions/017-zip-and-systems.md`.

### Screenshots

An added game has no video. Right after `add` (or "+ Agregar juego"), `shots.py` looks for an in-game screenshot and turns it
into `movies-propias/<name on the card>.avi` (mpeg4, 304x224, one still frame). The next `build.py` puts it in the package.

- **Needs `ffmpeg`** on the `PATH` (optional) and internet. Without either, or with no screenshot for the game, the game is
  added all the same: the command says why, and the page marks it "sin imagen".
- **What is sent:** the list of screenshots of the system (NES, GBA, or MAME and FBNeo for arcade) is downloaded and matched
  on this computer; then only the chosen file name is asked for. The names you typed are not sent. A file that
  `thumbnails.libretro.com` answers 404 for is asked to libretro's repository of that system on `raw.githubusercontent.com`.
- **How it matches:** NES and GBA by the title and the other names of the game; arcade by the description of its set in the
  lists of `meta/` (else by the title). The exact arcade description wins, then USA, World and Europe; hacks, protos, betas,
  demos, pirates, homebrew (`(HB)`) and files with a `[h]`, `[p]`, `[t]`, `[tr]` or `[b]` code go last.
- **A video that is already there is kept**, also when the same `.zip` is added again with `--emu`.
- **Shared names:** when two games have the same name on the card (`x.nes` and `x.gba`), they share one video, so none is made.
  A row that the catalog hides is not on the card and does not count.
- **`remove` deletes a video only if the search made it** (its comment says `pandora-shot`) and no other game uses the name.
  Your own videos stay.

From another script, without the page. `game` is a row as `pandora.visible` gives it:

```python
import shots
choices = shots.candidates(data_folder, game)   # [{'system': ..., 'name': ...}], best first
shots.apply(data_folder, game, choices[0])      # replaces its video; ValueError says why not
```

See `decisions/016-screenshots.md`.

### Your own videos

Besides the screenshots above, you can put a file in `movies-propias/`, in the data folder, with the name the game has
**on the card** and `.avi`:
`movies-propias/SuperMarioAdvance2SuperMarioWorld.avi`. An added console game has only letters and numbers in that
name; an added arcade `.zip` keeps `_` too (`my_game.zip` needs `my_game.avi`). `build.py` and "Pasar a consola" copy it to
`movies/` in the package, where it is the video of that game.

- **What goes in:** an `.avi` of a visible or added game, whatever its letter case. The factory videos seen are 304 pixels wide
  (h264 at 304x220, mpeg4 at 304x224); only the `.avi` header is checked, and nothing is converted.
- **What stays out:** an `.avi` that matches no listed game, or that is not an AVI file, is named in an `Aviso:` line and the
  rest of the package is built.
- **Without the folder** the package is the same as before.
- **A video taken out of the folder stays on a written card.** Never delete or edit `movies/` on the card: the next write
  would stop. To go back, put the old `.avi` in `movies-propias/` (a factory one is in `movies/` of the factory GAME folder)
  and write again, or use `undo` right after the write.

See `decisions/015-own-videos.md`.

### The page

```sh
python3 page.py                   # opens the page in the browser; Ctrl-C closes it
python3 page.py --favs <folder>   # with the stars read from the card (games4000.db and config.bin)
<python with Pillow> page.py --game <factory GAME folder> --theme <theme folder>   # both card buttons
```

- **What it shows:** a tab for all the games, one for the favourites and one for each category, in the order of the console.
  The search box finds any part of a name, in every category, as `find` does.
  The tab for all the games lists each one once, while the console repeats the favourites on top of its own list.
- **Tap a star** to mark or unmark a game: it is saved at once in `changes.json`, for the next `build.py`, as `fav` and `unfav`
  do. It reaches the card with "Pasar a consola". A saved category of that game stays. A star tapped back to its last known mark (that of the
  read of the card, else of the catalog) drops the saved favourite, so the console keeps its own. If saving fails, the star
  goes back and the page says why.
- **Pending stars:** the page counts the saved stars that differ from the last read of the card, or all of them when there is
  no read. Category changes are not counted.
- **"+ Agregar juego"** adds a console game or a `.zip` file as `pandora.py add` does, with the same refusals. Title and
  category are optional; for an arcade `.zip` the emulator is too (leave it empty for a console game). To change the emulator
  of an added game, pick the same `.zip` again and write the number: what you leave empty is kept. Up to 1 GB.
- **A game that was not tried on the console** is marked "a probar".
- **✕ on a game marked "agregado"** takes it out, after asking, as `pandora.py remove` does. Factory games have no such button.
  A file already on the card stays there, unused.
- **Rows stay put:** an unmarked game stays in Favoritos, and a marked one in Deportes, until the tab or the search changes.
  Reload to see what `pandora.py` saved.
- **"Traer de la tarjeta"** reads the favourites of the original card: the stars are then those of the card plus the pending
  ones, and for the same game the computer wins. It only takes a card that `card.py` has written before (`card.py read`).
- **"Pasar a consola"** asks for confirmation and runs `card.py write --card original --build`, with all its checks and its
  save. It needs `--game` and `--theme`. The pending changes are cleared only when the write ends well.
- **Password:** both buttons run `card.py` with `sudo`, which asks for the Mac's password in a dialog of macOS
  (`askpass.py`). The page never sees it. macOS only.
- **While it works** the stars, adding and removing are disabled and nothing else can start. Do not pull the card. Ctrl-C does not stop a write:
  `page.py` waits for it to end. To finish a cut write press the same button again; `undo` is in the terminal.
- **Without the card** the page says so and nothing changes.
- **After a write to the card** from the terminal, run `page.py --favs <copy folder>/package`: until then the page compares
  with the read it had.
- **Stars:** those of the last `--favs`, which is checked and copied to `last-read/`, and the saved changes. A folder that
  does not fit the games stops the command and the last copy stays. Without any copy they are those of the catalog, and the
  page says so.
- **Only this computer:** it listens on 127.0.0.1, under an address with a secret that changes on each run.

The page and its messages are in Spanish. See `decisions/011-local-page.md`,
`decisions/012-page-stars.md`, `decisions/013-page-card.md` and `decisions/014-page-add.md`.

### Category buttons

`build.py` puts each game under one button with `classics.py`: Arcade, Shooters, Fighting, Beat 'em up and Sports are lists
of catalog ids, and Others holds the rest (and Sports too). `theme.py` draws the buttons with the PNG files in `icons/`
(Fluent Emoji, MIT): `joystick`, `rocket`, `martial_arts_uniform`, `boxing_glove`, `trophy` and `package`.
`pandora.py cat` takes the Spanish names: Naves (Shooters), Peleas (Fighting), Deportes (Sports) and Otros (Others).
See `decisions/004-repeats-and-categories.md`.

Each button, Others and the main list start with the most popular games, by the one ranking in `classics.py` (most played
in Argentina and Spain in the 80s and 90s); the rest of Others follows A-Z. See `decisions/005-popularity-order.md`.

### Repeated games

`repeats.py` names each row by catalog id and factory set name. `catalog.py` hides the repeats (`HIDE`), shows rows its
other steps hid by mistake (`SHOW`) and moves or removes favourite marks (`STAR`, `UNSTAR`). The kept row is also found
by the names of the rows it hides, as far as the search key has room. `catalog.py` stops, writing nothing, if a row does not
match, if a kept row is also hidden by the list, or if a kept row is not visible.

### Western names

`catalog.py` needs `meta/western_names.tsv` in the data folder, one row per renamed game, tab separated: DB id, current name,
Western name and source (`mame` or `hand`). Lines starting with `#` are comments. It stops if the file is missing, an id is
unknown or a name does not match its game.
A listed game shows only the Western name, and its search key has both names within 72 characters. When both do not fit,
the Japanese one is cut at a whole word.
`mame` rows come from the clone links of MAME's [`hash/nes.xml`](https://github.com/mamedev/mame/blob/master/hash/nes.xml)
(CC0-1.0). `hand` rows were approved one by one. See `decisions/002-western-names.md`.

## Writing the card

> [!WARNING]
> `card.py` was written for the two cards of its author. For `test` it checks the exact size, the partition table and the package
> that `--from` names. For `original` it also checks the SHA-256 of the whole card, or the files of the last write. Another card of the same size and table could pass
> as `test`, so check which card is connected. The values are constants at the top of the script.
> Changing them is at your own risk: keep a full image of your card first.

macOS only. `PACKAGE` is an output folder of `build.py`. Put `PANDORA_DATA` after `sudo`, or `sudo` drops it.

### Update the original card

```sh
sudo PANDORA_DATA=<data folder> <python with Pillow> card.py write --card original --build <factory GAME folder> <theme folder>
```

`card.py` builds the package itself: with the favourites, recent games and settings on the card, the changes saved with
`pandora.py` (for the same game, the computer wins), the added games and your own videos. `<factory GAME folder>` is only read.

- **First write of a factory card:** nothing is read from the card, so its marks are not taken.
- **Later writes:** the card is accepted when it is the same one and its files are those of the last write. `config.bin` and
  `rcp_roms` change while playing: only their shape is checked. Any other difference stops it and names the files. A card put
  back to factory passes by its image.
- **After a cut,** the same command finishes with the package saved before writing; favourites marked and games added later wait
  for the next write. After a cut `undo`, run `undo` again.
- **"La tarjeta está lista":** the card is written and checked, and something on the computer failed afterwards. Fix what the
  message names and run the command it asks for before playing. When only `changes.json` failed in a write, it ends `LISTO`
  with a warning and the saved favourites wait for the next write. A repeated `undo` puts back again what the write
  had replaced, with a copy of what changed since then; added files that you changed are kept.
- **A file the console changed:** if the last write added or replaced it, run `undo`. A changed added file is kept, a
  replaced one is put back with a copy of the change, and the next write that has the file replaces it. The console may
  change it again.
- **`undo`** also puts back the saved favourites that the write used, unless there is a newer one or the game is gone.

### The other forms

```sh
# 64 GB test card: --from is the package it holds now
sudo PANDORA_DATA=<data folder> python3 card.py write --card test <PACKAGE> --from <package on the card>
# original card, a package built by hand: only while it is equal to pandora-sd.img, and the whole card is read first
sudo PANDORA_DATA=<data folder> python3 card.py write --card original <PACKAGE>
# put back what was there before the last write: the line of the card that was written
sudo PANDORA_DATA=<data folder> python3 card.py undo --card test
sudo PANDORA_DATA=<data folder> python3 card.py undo --card original
# copy games4000.db and config.bin of a card written before into an empty folder; no file on the card is written
sudo PANDORA_DATA=<data folder> python3 card.py read --card original <empty folder>
```

- What the package replaces is saved first, in `<data folder>/copias-tarjeta/`. Do not delete it while you may want to undo.
- After a cut (card pulled, Ctrl-C, power), run the same command again to finish, or `undo` to go back.
- The messages are in Spanish. `PARADO` says what was not done and `LISTO` that the card can go to the console.
- A second `card.py` stops while one is working.
- To rehearse, attach a disk image of the card's size and add `--image diskN`, without `sudo`.

A `PACKAGE` goes to the original card only while it equals its image; later writes take `--build`. See
`decisions/006-card-script.md`.
