# pandora-arcade

**Type MARIO and find Mario. On this arcade console, that did not work.**

The factory search only knows initials: Super Mario Bros. 3 is "SMB3" and Pac-Man is "P". No game matches the word MARIO.

These Python scripts give the Pandora Games 21S (AUSTAR-L01) a search by name, one row per game and a menu that starts with
the classics. It runs on the real console, with the factory firmware and without deleting a single ROM.

![The search screen with MARIO typed and five results, from Super Mario Bros. 3 to Saber Marionette J](docs/img/search.png)

## Search by name

| You want | Factory search | With pandora-arcade |
|---|---|---|
| **Super Mario Bros. 3** | `SMB3` | `MARIO`, `SUPER MARIO` or `BROS` |
| **Pac-Man** | `P` | `PACMAN` or `PAC MAN` |
| **Mega Man 3** | `R3`, as it was listed as "Rockman 3" | `MEGA MAN`, `MEGAMAN` or `ROCKMAN` |

Any part of the name works, with or without spaces. About 1 in 20 names only match one of the two ways, as a search key holds 72
characters. This works in the English and Spanish menus: the Chinese and Korean ones keep the factory search for almost every game.

*Both screens are drawn by `preview.py` from the real game list. They are not photos, and the factory icons were replaced.*

## What else changes

![The new menu: classics first in the list, and nine buttons such as Favorites, Sports, Arcade and Shooters](docs/img/menu.png)

| | From the factory | With pandora-arcade |
|---|---|---|
| **Game list** | 5,451 rows. The King of Fighters '98 takes 23, hacked versions included | 3,024 games, and that one takes a single row |
| **Order** | The vendor's | Best known classics first |
| **Buttons** | Categories with hundreds of games | Hand-picked: arcade, shooters, fighting, beat 'em up, sports |
| **Look** | Factory theme | Own theme, drawn by code: Spanish when the console is set to Spanish, English otherwise |

The hidden rows are 2,041 repeats, 178 hacked versions, 206 NES games that need reading Japanese or Chinese, and 2 rows without a
game file. No game file is deleted from the card.

## How it works

```mermaid
flowchart LR
  A[Console database] --> B[identify.py<br>real titles]
  B --> C[catalog.py<br>one row per game]
  C --> D[build.py<br>new menu files]
  T[theme.py<br>menu theme] --> D
  D --> E[card.py<br>microSD, with undo]
```

- **Hard cases are listed by hand:** rules find most repeats, and 529 more are named [row by row](repeats.py). If one does not match
  the database, nothing is written.
- **You can go back:** `card.py` saves what it replaces, compares every file, can finish a cut copy and can undo.
- **Tested without a console:** more than 200 tests run with the Python standard library, no card needed.
- **Every choice is explained:** see the [decisions](docs/decisions), from Western names to the popularity order.

## Before you try it

- **Made for one model.** Other Pandora consoles may use other files. Nobody has tested them with this.
- **Bring your own data.** You need the files of your own console, title lists, fonts, button drawings and an image key. None of
  them is here, and the key cannot be requested here. [The full list](docs/usage.md#data-folder) is in the usage guide.
- **`card.py` will probably refuse your card.** It was written for the author's two cards and checks their exact size and
  partition table. `build.py` writes a normal folder, and [the usage guide](docs/usage.md#writing-the-card) explains the limit.
- **Some text is in Spanish:** many messages of the scripts and the page.

## Start here

```sh
git clone https://github.com/sebabottero/pandora-arcade.git
cd pandora-arcade
python3 -m unittest discover -s tests   # macOS or Linux, Python 3.11 or later
```

Then read [docs/usage.md](docs/usage.md) to run it on your files. `theme.py`, `build.py` and `preview.py` need Pillow, and
`preview.py` also needs ffmpeg.
With ffmpeg installed, a game you add also gets a screenshot from libretro as its preview video.

| File | What it does |
|---|---|
| `identify.py` | Matches every game in the console database to its real title |
| `catalog.py`, `repeats.py` | Choose the visible row of each game and its name |
| `classics.py` | The lists behind the buttons and the popularity order |
| `pandora.py`, `added.py` | Search, add (arcade and console games, also from a downloaded `.zip`) and remove games, and change favourites and categories for the next build |
| `shots.py` | Finds a screenshot of a game and turns it into its preview video |
| `page.py`, `page.html` | A page on your computer to browse and search the games, add and remove your own, tap their stars and take them to the card (macOS) |
| `theme.py`, `preview.py` | Build the menu theme and draw simulated console screens |
| `build.py`, `card.py` | Write the new menu files, and copy them to the microSD, keeping what you marked on the console (macOS) |

## Status

[Version 1.0.0](CHANGELOG.md) runs on a real console, from a test card and from the original one. The full-size star that marks the
favourites has not been checked there yet.

## Legal

- **Unofficial.** This project has no relation with the maker of the console or with any game publisher. Names and trademarks
  belong to their owners and are used only to identify the games.
- **No games here:** no ROMs, BIOS, factory art, firmware or keys, and no links to them. Use it only with content you have the right to use.
- **Icons:** the button drawings in the screens are [Fluent Emoji](https://github.com/microsoft/fluentui-emoji) by Microsoft (MIT), recoloured.
- **Licence:** the code is [MIT](LICENSE.md). It does not cover `prototipo/batocera.html`, a page removed from the repo but still in
  its history: it imitated [es-theme-carbon](https://github.com/fabricecaruso/es-theme-carbon) by Fabrice Caruso (CC BY-NC-SA),
  based on Carbon by Eric Hettervik and simple by Nils Bonenberger.
