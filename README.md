# pandora-arcade

**The factory menu lists The King of Fighters '98 in 23 rows, hacked versions included. This leaves one.**

Some arcade consoles come with thousands of games and a menu that buries the good ones. These Python scripts turn the
5,451 rows of a Pandora Games 21S (AUSTAR-L01) into 3,024 games you can find. It runs on the real console, with the factory
firmware and without deleting a single ROM: a hidden game stays on the card.

| | From the factory | With pandora-arcade |
|---|---|---|
| **Game list** | 5,451 rows | 3,024 games. Hidden: 2,041 repeats, 178 hacked versions and 206 NES games that need reading Japanese or Chinese |
| **Order** | The vendor's | Best known classics first |
| **Names** | "Rockman 3" | "Mega Man 3", and searching either name finds it |
| **Buttons** | Categories with hundreds of games | Hand-picked: arcade, shooters, fighting, beat 'em up, sports |
| **Look** | Factory theme | Own theme, drawn by code |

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
- **Some text is in Spanish:** the theme (buttons, help and keyboard), many messages of the scripts and the game
  manager prototype.

## Start here

```sh
git clone https://github.com/sebabottero/pandora-arcade.git
cd pandora-arcade
python3 -m unittest discover -s tests   # Python 3.11 or later, nothing to install
```

Then read [docs/usage.md](docs/usage.md) to run it on your files. `theme.py`, `build.py` and `preview.py` need Pillow, and
`preview.py` also needs ffmpeg.

| File | What it does |
|---|---|
| `identify.py` | Matches every game in the console database to its real title |
| `catalog.py`, `repeats.py` | Choose the visible row of each game and its name |
| `classics.py` | The lists behind the buttons and the popularity order |
| `theme.py`, `preview.py` | Build the menu theme and draw simulated console screens |
| `build.py`, `card.py` | Write the new menu files, and copy them to the microSD (macOS) |
| `prototipo/` | Prototype of a game manager. It saves nothing |

## Status

[Version 1.0.0](CHANGELOG.md) runs on a real console, from a test card and from the original one. The full-size star that marks the
favourites has not been checked there yet.

## Legal

- **Unofficial.** This project has no relation with the maker of the console or with any game publisher. Names and trademarks
  belong to their owners and are used only to identify the games.
- **No games here:** no ROMs, BIOS, factory art, firmware or keys, and no links to them. Use it only with content you have the right to use.
- **Licence:** the code is [MIT](LICENSE.md). It does not cover `prototipo/batocera.html`, a page removed from the repo but still in
  its history: it imitated [es-theme-carbon](https://github.com/fabricecaruso/es-theme-carbon) by Fabrice Caruso (CC BY-NC-SA),
  based on Carbon by Eric Hettervik and simple by Nils Bonenberger.
