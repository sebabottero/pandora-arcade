"""build.py on a tiny fake card. Standard library only: Pillow is replaced by a stub.

HOME is a temp folder with a fake Documents/Pandora, so no test can reach the real original."""
import contextlib
import io
import json
import os
import runpy
import shutil
import sqlite3
import struct
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import build  # noqa: E402
import classics  # noqa: E402
from test_catalog import data_folder, run_catalog  # noqa: E402

COLUMNS = ('id', 'game', 'suffix', 'game_type', 'emu_type', 'extra_info', 'max_life', 'min_life', 'difficulty',
           'wait_time', 'charge_type', 'support_state', 'support_hd', 'arcade')
FONT = types.SimpleNamespace(getlength=lambda text: 10 * len(text))
PIL = types.SimpleNamespace(ImageFont=types.SimpleNamespace(truetype=lambda *args: FONT))


def game(id, name, fav=False, keep=True, **more):
    return dict(id=id, game=name, suffix='.zip', emu=9, extra=0, cat=2, label=name.title(), platform='NES', fav=fav,
                keep=keep, cfg=[0, int(fav), id, id + 1], **more)


# ids with gaps, catalog order unlike the menu order, one hidden game, recents in a third order
CATALOG = [game(2, 'zeta', fav=True), game(5, 'alpha', recent=2), game(9, 'mango', keep=False, recent=1),
           game(14, 'bravo', recent=0, copy=['extra/bravo.bin', 'roms/bravo.bin']), game(20, 'delta', fav=True, recent=3)]
MENU = ['alpha', 'bravo', 'delta', 'zeta']


def card(folder, games=CATALOG):
    """A GAME folder with what build() reads."""
    (folder / 'extra').mkdir(parents=True)
    (folder / 'extra' / 'bravo.bin').write_bytes(b'rom')
    db = sqlite3.connect(folder / 'games4000.db')
    db.execute(f"create table tbl_game({','.join(COLUMNS)})")
    for language in build.LANGS:
        db.execute(f'create table tbl_{language}(id, name, idx)')
    for r in games:
        db.execute(f"insert into tbl_game values({','.join('?' * len(COLUMNS))})",
                   (r['id'], r['game'], r['suffix'], 2, 9, 0, 0, 0, 0, 360, 1, 1, 1, 0))
        for language in build.LANGS:
            label = r.get('label') or r['name']
            db.execute(f'insert into tbl_{language} values(?,?,?)', (r['id'], label, label.upper()))
    db.commit()
    db.close()
    (folder / 'config.bin').write_bytes(bytes(16 * len(games)))
    (folder / 'rcp_roms').write_text('0\n')


def snapshot(folder):
    """Everything under folder, so a refusal can be shown to have created and changed nothing."""
    seen = {}
    for path in sorted(folder.rglob('*')):
        content = os.readlink(path) if path.is_symlink() else path.read_bytes() if path.is_file() else None
        seen[str(path.relative_to(folder))] = (content, path.lstat().st_mtime_ns)
    return seen


class Fake(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name).resolve()
        self.home = self.temp / 'home'
        self.original = self.home / 'Documents' / 'Pandora'
        card(self.original / 'GAME')
        (self.original / 'empty').mkdir()
        self.game = self.temp / 'clone'
        card(self.game)
        self.theme = self.temp / 'theme'
        for language in build.LANGS:
            folder = self.theme / f'dx.{language}.1280x720'
            (folder / 'aus').mkdir(parents=True)
            (folder / 'info.json').write_text('{}')
            (folder / 'aus' / 'main.aus').write_bytes(b'art')
        self.out = self.temp / 'out'
        # the fake catalog has none of the listed classics: tests/test_classics.py covers the lists
        for patch in (mock.patch.dict(os.environ, {'HOME': str(self.home)}), mock.patch.dict(sys.modules, {'PIL': PIL}),
                      mock.patch.object(classics, 'apply', lambda catalog: catalog)):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.temp)

    def assert_sandboxed(self, *paths):
        """Checked BEFORE every build: the protected folder and every path given to it are inside the temp folder."""
        for path in (os.path.expanduser('~/Documents/Pandora'), *paths):
            self.assertTrue(os.path.realpath(path).startswith(f'{self.temp}{os.sep}'), f'not a test folder: {path}')

    def build(self, out, game=None, theme=None, catalog=CATALOG, **more):
        game, theme = game or self.game, theme or self.theme
        self.assert_sandboxed(game, out, theme)
        return build.build(str(game), str(out), catalog, theme=str(theme), **more)

    def assert_refused(self, message, out, **kwargs):
        before = snapshot(self.temp)
        with self.assertRaisesRegex(ValueError, message):
            self.build(out, **kwargs)
        self.assertEqual(snapshot(self.temp), before, 'a refused build must not create or change anything')


class Output(Fake):
    def read(self):
        db = sqlite3.connect(self.out / 'games4000.db')
        rows = db.execute('select id, game from tbl_game order by id').fetchall()
        names = {language: db.execute(f'select count(*) from tbl_{language}').fetchone()[0] for language in build.LANGS}
        db.close()
        records = list(struct.iter_unpack('<4i', (self.out / 'config.bin').read_bytes()))
        return rows, names, records

    def test_one_record_per_row_and_hidden_games_left_out(self):
        result = self.build(self.out)
        rows, names, records = self.read()
        self.assertEqual(rows, list(enumerate(MENU, 1)))
        self.assertEqual(names, dict.fromkeys(build.LANGS, len(MENU)))
        self.assertEqual(len(records), len(rows))
        self.assertEqual((result['games'], result['favs']), (4, 2))

    def test_favourites_and_recents_stay_on_their_games(self):
        self.build(self.out)
        rows, _, records = self.read()
        by_game = {name: record for (_, name), record in zip(rows, records)}
        self.assertEqual({name for name, record in by_game.items() if record[1] == 1}, {'zeta', 'delta'})
        self.assertEqual({name: record[2:] for name, record in by_game.items()},
                         {r['game']: tuple(r['cfg'][2:]) for r in CATALOG if r['keep']})
        recents = [rows[int(position)][1] for position in (self.out / 'rcp_roms').read_text().split()]
        self.assertEqual(recents, ['bravo', 'alpha', 'delta'])

    def test_favourites_take_their_alphabetical_place(self):
        """The console lists the favourites first by itself: putting them first here too showed them twice in a row."""
        games = [game(1, 'the mango'), game(2, 'zeta', fav=True), game(3, 'delta', fav=True), game(4, 'alpha')]
        self.assertEqual([r['game'] for r in build.order(games)], ['alpha', 'delta', 'the mango', 'zeta'])

    def test_the_given_theme_and_the_copied_files_are_in_the_output(self):
        self.build(self.out)
        self.assertEqual((self.out / 'dx.en.1280x720' / 'info.json').read_text(), '{}')
        self.assertEqual((self.out / 'dx.en.1280x720' / 'aus' / 'main.aus').read_bytes(), b'art')
        self.assertEqual((self.out / 'roms' / 'bravo.bin').read_bytes(), b'rom')

    def test_an_existing_empty_output_folder_is_fine(self):
        self.out.mkdir()
        self.assertEqual(self.build(self.out)['games'], 4)

    def test_a_missing_theme_stops_before_writing(self):
        self.assert_refused('tema', self.out, theme=self.temp / 'no-such-theme')

    def test_a_theme_without_info_json_stops_before_writing(self):
        for language in build.LANGS:
            info = self.theme / f'dx.{language}.1280x720' / 'info.json'
            with self.subTest(language):
                info.unlink()
                self.assert_refused('tema', self.out)
                info.write_text('{}')

    def test_criterion_4_each_language_folder_of_the_theme_goes_to_its_own_folder(self):
        for language in build.LANGS:
            (self.theme / f'dx.{language}.1280x720' / 'aus' / 'main.aus').write_bytes(language.encode())
        self.build(self.out)
        self.assertEqual({p.parent.parent.name: p.read_bytes() for p in self.out.glob('dx.*/aus/main.aus')},
                         {f'dx.{language}.1280x720': language.encode() for language in build.LANGS})

    def test_criterion_4_a_theme_that_lacks_a_language_folder_stops_before_writing(self):
        for language in build.LANGS:
            folder, away = self.theme / f'dx.{language}.1280x720', self.temp / 'away'
            with self.subTest(language):
                folder.rename(away)
                self.assert_refused('tema', self.out)
                away.rename(folder)

    def run_script(self, script, data):
        """The command line, as the user runs it."""
        data.mkdir(exist_ok=True)
        (data / 'catalog.json').write_text(json.dumps(CATALOG))
        self.assert_sandboxed(self.game, self.out, self.theme)
        argv = [str(script), str(self.game), str(self.out), str(self.theme)]
        with mock.patch.object(sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()):
            runpy.run_path(str(script), run_name='__main__')
        self.assertEqual(len(self.read()[0]), len(MENU))

    def test_the_catalog_comes_from_pandora_data(self):
        with mock.patch.dict(os.environ, {'PANDORA_DATA': str(self.temp / 'data')}):
            self.run_script(ROOT / 'build.py', self.temp / 'data')

    def test_without_pandora_data_the_catalog_is_next_to_the_script(self):
        script = self.temp / 'data' / 'build.py'
        script.parent.mkdir()
        shutil.copyfile(ROOT / 'build.py', script)
        with mock.patch.dict(os.environ):
            os.environ.pop('PANDORA_DATA', None)
            self.run_script(script, script.parent)


class Acceptance(Fake):
    def command_line(self, out):
        """build.py as the user runs it, with the data folder in PANDORA_DATA."""
        data = self.temp / 'data'
        data.mkdir(exist_ok=True)
        (data / 'catalog.json').write_text(json.dumps(CATALOG))
        self.assert_sandboxed(self.game, out, self.theme, data)
        argv = [str(ROOT / 'build.py'), str(self.game), str(out), str(self.theme)]
        with mock.patch.dict(os.environ, {'PANDORA_DATA': str(data)}), mock.patch.object(sys, 'argv', argv), \
                contextlib.redirect_stdout(io.StringIO()):
            runpy.run_path(argv[0], run_name='__main__')

    def test_criterion_1_given_pandora_data_when_build_runs_then_current_catalog_and_theme_one_config_record_per_row_favourites_kept_no_hidden_game_listed(self):
        self.command_line(self.out)
        db = sqlite3.connect(self.out / 'games4000.db')
        rows = db.execute('select id, game, extra_info from tbl_game order by id').fetchall()
        tables = {language: db.execute(f'select id, name from tbl_{language} order by id').fetchall()
                  for language in build.LANGS}
        db.close()
        records = list(struct.iter_unpack('<4i', (self.out / 'config.bin').read_bytes()))
        self.assertEqual([name for _, name, _ in rows], MENU)
        self.assertEqual(len(records), len(rows))
        favourites = {'delta', 'zeta'}
        self.assertEqual({name for (_, name, _), record in zip(rows, records) if record[1]}, favourites)
        self.assertEqual({name for _, name, extra in rows if extra == build.FAV}, favourites)
        # every language names the game that now has that id, and nothing else (so no hidden game)
        self.assertEqual(tables, dict.fromkeys(build.LANGS, [(i, name.title()) for i, name in enumerate(MENU, 1)]))
        recents = [int(position) for position in (self.out / 'rcp_roms').read_text().split()]
        self.assertTrue(all(0 <= position < len(rows) for position in recents))
        self.assertEqual({str(p.relative_to(self.out / 'dx.en.1280x720')): p.read_bytes()
                          for p in (self.out / 'dx.en.1280x720').rglob('*') if p.is_file()},
                         {'info.json': b'{}', 'aus/main.aus': b'art'})

    def test_criterion_2_given_an_output_inside_documents_pandora_also_through_a_symlink_or_relative_path_then_error_before_writing(self):
        (self.temp / 'link').symlink_to(self.original)
        for out in (self.original / 'new', self.temp / 'link' / 'new', 'home/Documents/Pandora/new', 'link/empty'):
            with self.subTest(out=str(out)):
                before = snapshot(self.temp / 'home')
                with self.assertRaisesRegex(ValueError, Guard.PROTECTED):
                    self.command_line(out)
                self.assertEqual(snapshot(self.temp / 'home'), before)
                self.assertFalse(self.out.exists())


class CardFavourites(Fake):
    """The favourites marked on the console replace those of the catalog."""
    def marked(self, *names, games=CATALOG):
        folder = self.temp / 'read'
        card(folder, games)
        rows = sorted(games, key=lambda r: r['id'])
        (folder / 'config.bin').write_bytes(b''.join(struct.pack('<4i', 0, r['game'] in names, 7, 7) for r in rows))
        return str(folder)

    def read(self):
        db = sqlite3.connect(self.out / 'games4000.db')
        rows = db.execute('select game, extra_info from tbl_game order by id').fetchall()
        db.close()
        return rows, list(struct.iter_unpack('<4i', (self.out / 'config.bin').read_bytes()))

    def test_they_replace_the_ones_of_the_catalog(self):
        before = json.dumps(CATALOG)
        result = self.build(self.out, favs=self.marked('alpha', 'zeta'))
        rows, records = self.read()
        self.assertEqual(result['favs'], 2)
        self.assertEqual({name for (name, _), record in zip(rows, records) if record[1]}, {'alpha', 'zeta'})
        self.assertEqual({name for name, extra in rows if extra == build.FAV}, {'alpha', 'zeta'})
        self.assertEqual({record[2:] for record in records}, {(7, 7)}, 'the settings of the card are kept')
        self.assertEqual(json.dumps(CATALOG), before)

    def test_a_removed_favourite_goes_back_to_its_button(self):
        catalog = [dict(r, extra=3) for r in CATALOG]
        self.build(self.out, catalog=catalog, favs=self.marked('alpha'))
        self.assertEqual(dict(self.read()[0]), {'alpha': build.FAV, 'bravo': 3, 'delta': 3, 'zeta': 3})

    def test_no_marks_at_all_is_a_choice_too(self):
        self.assertEqual(self.build(self.out, favs=self.marked())['favs'], 0)

    def test_a_marked_game_that_is_not_listed_stops_before_writing(self):
        folder = self.marked('mango', 'alpha')      # mango is hidden
        self.assert_refused('mango', self.out, favs=folder)

    def test_a_folder_with_a_hash_in_its_name_is_read_and_leaves_nothing_behind(self):
        folder = self.temp / 'read#1%20'
        os.rename(self.marked('alpha'), folder)
        self.build(self.out, favs=str(folder))
        self.assertEqual([name for (name, _), record in zip(*self.read()) if record[1]], ['alpha'])
        self.assertFalse((self.temp / 'read').exists())

    def test_an_empty_folder_name_is_not_taken_as_no_folder(self):
        with self.assertRaises((OSError, sqlite3.Error)):
            self.build(self.out, favs='')
        self.assertFalse(self.out.exists())

    def test_an_added_game_is_marked_by_its_new_name(self):
        games = [dict(game(3, 'My Game'), copy=['extra/bravo.bin', 'roms/My Game.zip'])]
        shutil.rmtree(self.game)
        card(self.game, games)
        self.build(self.out, catalog=games, favs=self.marked('MyGame', games=[game(3, 'MyGame')]))
        self.assertEqual(self.read()[0], [('MyGame', build.FAV)])

    def test_the_command_line_takes_the_folder_last(self):
        folder, data = self.marked('bravo'), self.temp / 'data'
        data.mkdir()
        (data / 'catalog.json').write_text(json.dumps(CATALOG))
        argv = [str(ROOT / 'build.py'), str(self.game), str(self.out), str(self.theme), folder]
        self.assert_sandboxed(*argv[1:])
        with mock.patch.dict(os.environ, {'PANDORA_DATA': str(data)}), mock.patch.object(sys, 'argv', argv), \
                contextlib.redirect_stdout(io.StringIO()):
            runpy.run_path(argv[0], run_name='__main__')
        rows, records = self.read()
        self.assertEqual([name for (name, _), record in zip(rows, records) if record[1]], ['bravo'])


class CardSettings(Fake):
    """With the files read from the card, its recent games and per-game settings are kept."""
    def read_card(self, rows, recents=None):
        """A folder as read from the card. rows: (name, first, mark, third, fourth) in the order of the card's ids."""
        folder = self.temp / 'read'
        card(folder, [game(i, row[0]) for i, row in enumerate(rows, 1)])
        (folder / 'config.bin').write_bytes(b''.join(struct.pack('<4i', *row[1:]) for row in rows))
        if recents is None:
            (folder / 'rcp_roms').unlink()
        else:
            (folder / 'rcp_roms').write_text(''.join(f'{n}\n' for n in recents))
        return str(folder)

    def built(self):
        db = sqlite3.connect(self.out / 'games4000.db')
        names = [name for name, in db.execute('select game from tbl_game order by id')]
        db.close()
        records = dict(zip(names, struct.iter_unpack('<4i', (self.out / 'config.bin').read_bytes())))
        return records, [names[int(n)] for n in (self.out / 'rcp_roms').read_text().split()]

    def test_the_settings_go_with_their_game_and_a_new_game_has_those_of_the_catalog(self):
        # alpha, bravo and delta are not on the card: zeta is on it, at another position
        folder = self.read_card([('zeta', 4, 1, 8, 9), ('alpha', 5, 0, 6, 7)])
        self.build(self.out, favs=folder)
        records, _ = self.built()
        self.assertEqual((records['zeta'], records['alpha']), ((4, 1, 8, 9), (5, 0, 6, 7)))
        self.assertEqual((records['bravo'], records['delta']), ((0, 0, 14, 15), (0, 0, 20, 21)))

    def test_the_recents_of_the_card_are_kept_in_order_and_an_unlisted_one_is_dropped(self):
        rows = [(name, 0, 0, 1, 1) for name in ('zeta', 'mango', 'delta', 'alpha')]     # mango is hidden
        self.build(self.out, favs=self.read_card(rows, recents=[2, 1, 0, 2]))
        self.assertEqual(self.built()[1], ['delta', 'zeta'])

    def test_a_recent_position_that_the_card_does_not_have_is_dropped(self):
        rows = [(name, 0, 0, 1, 1) for name in ('zeta', 'alpha')]
        self.build(self.out, favs=self.read_card(rows, recents=[8, 1, -1]))
        self.assertEqual(self.built()[1], ['alpha'])

    def test_no_recents_on_the_card_is_none_in_the_package(self):
        self.build(self.out, favs=self.read_card([('zeta', 0, 0, 1, 1)], recents=[]))
        self.assertEqual(self.built()[1], [])

    def test_a_folder_without_rcp_roms_keeps_the_recents_of_the_catalog(self):
        self.build(self.out, favs=self.read_card([('zeta', 0, 0, 1, 1)]))
        self.assertEqual(self.built()[1], ['bravo', 'alpha', 'delta'])

    def test_two_rows_with_the_same_name_on_the_card_do_not_move_the_recents(self):
        rows = [(name, 0, 0, 1, 1) for name in ('zeta', 'zeta', 'alpha')]
        self.build(self.out, favs=self.read_card(rows, recents=[2]))
        self.assertEqual(self.built()[1], ['alpha'])


class AddedGames(Fake):
    """The console starts a game with a text command: a space in the file name of an added game breaks it."""
    NAME = 'Super Game 2_ The World'
    CATALOG = [dict(game(3, NAME), suffix='.gba', emu=10, copy=['extra/bravo.bin', f'romsmgba/{NAME}.gba']),
               game(4, 'fire hawk')]

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.game)
        card(self.game, self.CATALOG)

    def test_the_file_and_its_row_get_the_same_name_without_spaces(self):
        before = json.dumps(self.CATALOG)
        self.build(self.out, catalog=self.CATALOG)
        self.assertEqual(json.dumps(self.CATALOG), before)
        self.assertEqual(self.CATALOG[0]['game'], self.NAME, 'the catalog given is not changed')
        db = sqlite3.connect(self.out / 'games4000.db')
        names = {name for name, in db.execute('select game from tbl_game')}
        shown = {name for name, in db.execute('select name from tbl_en')}
        db.close()
        self.assertEqual(names, {'SuperGame2TheWorld', 'fire hawk'}, 'a factory game keeps the name of its file')
        self.assertIn(self.NAME.title(), shown)
        self.assertEqual((self.out / 'romsmgba' / 'SuperGame2TheWorld.gba').read_bytes(), b'rom')

    def test_a_gba_game_gets_the_settings_file_the_factory_ones_have(self):
        self.build(self.out, catalog=self.CATALOG)
        self.assertEqual(sorted(p.name for p in (self.out / 'romsmgba').iterdir()),
                         ['SuperGame2TheWorld.cfg', 'SuperGame2TheWorld.gba'])
        self.assertIn('game_buffer_width = "256"\n', (self.out / 'romsmgba' / 'SuperGame2TheWorld.cfg').read_text())

    def test_only_a_gba_game_gets_one(self):
        shutil.rmtree(self.game)
        card(self.game)
        self.build(self.out)
        self.assertEqual([p.name for p in (self.out / 'roms').iterdir()], ['bravo.bin'])

    def test_two_added_games_with_the_same_plain_name_stop_before_writing(self):
        catalog = [self.CATALOG[0], dict(self.CATALOG[0], id=4, game='Super Game 2: The World')]
        shutil.rmtree(self.game)
        card(self.game, catalog)
        self.assert_refused('SuperGame2TheWorld', self.out, catalog=catalog)

    def test_a_name_already_used_by_another_game_stops_before_writing(self):
        for name in ('SuperGame2TheWorld', 'supergame2theworld'):       # the card ignores the letter case
            for keep in (True, False):      # the file of a hidden game is on the card too
                with self.subTest(name=name, keep=keep):
                    catalog = [self.CATALOG[0], dict(self.CATALOG[1], game=name, suffix='.gba', emu=10, keep=keep)]
                    shutil.rmtree(self.game)
                    card(self.game, catalog)
                    self.assert_refused('SuperGame2TheWorld', self.out, catalog=catalog)


class OwnVideos(Fake):
    """movies-propias/<card name>.avi in the data folder goes into the package as the video of that game."""
    AVI = b'RIFF\x10\x00\x00\x00AVI LIST made up'

    def setUp(self):
        super().setUp()
        self.videos = self.temp / 'movies-propias'

    def video(self, name, content=AVI):
        self.videos.mkdir(exist_ok=True)
        (self.videos / name).write_bytes(content)

    def movies(self, out):
        return {p.name: p.read_bytes() for p in (out / 'movies').glob('*')}

    def test_criterion_13_the_video_of_a_listed_game_goes_in_under_its_name_on_the_card(self):
        catalog = [*CATALOG, game(21, 'My Game', copy=['extra/bravo.bin', 'roms/My Game.nes'])]
        catalog[1] = game(5, 'alpha', recent=2, files=['roms/alpha.nes'])
        shutil.rmtree(self.game)
        card(self.game, catalog)
        added = dict(next=100001, gone=[], games=[dict(id=100000, game='Brew', suffix='.nes', emu=9, title='Brew',
                                                       cat='Otros', base=[5, 'alpha'])])
        (self.temp / 'added').mkdir()
        (self.temp / 'added' / 'Brew.nes').write_bytes(b'brew')
        self.video('ZETA.AVI')          # a factory game, in other letter case
        self.video('MyGame.avi', self.AVI + b' 2')
        self.video('Brew.avi', self.AVI + b' 3')
        result = self.build(self.out, catalog=catalog, added=added, copies=str(self.temp / 'added'),
                            movies=str(self.videos))
        self.assertEqual(self.movies(self.out), {'zeta.avi': self.AVI, 'MyGame.avi': self.AVI + b' 2',
                                                 'Brew.avi': self.AVI + b' 3'})
        self.assertEqual(result['skipped'], [])

    def test_criterion_13_without_the_folder_the_package_does_not_change(self):
        self.build(self.out)
        other = self.temp / 'other'
        self.build(other, movies=str(self.videos))
        files = lambda folder: {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob('*') if p.is_file()}
        self.assertEqual(files(other), files(self.out))
        self.assertFalse((other / 'movies').exists())

    def test_criterion_13_a_video_of_no_listed_game_or_that_is_not_an_avi_is_left_out_and_named(self):
        self.video('nobody.avi')
        self.video('mango.avi')             # a hidden game
        self.video('alpha.avi', b'not a video')
        self.video('delta.mp4')
        self.video('._zeta.avi')            # what macOS leaves next to a file
        self.video('notes.txt')
        result = self.build(self.out, movies=str(self.videos))
        self.assertEqual(self.movies(self.out), {})
        self.assertEqual(result['skipped'], ['alpha.avi no es un video .avi: no va en la tarjeta.',
                                             'mango.avi no coincide con ningún juego: no va en la tarjeta.',
                                             'nobody.avi no coincide con ningún juego: no va en la tarjeta.'])

    def test_criterion_13_a_file_too_short_to_be_an_avi_is_left_out_and_a_folder_is_ignored(self):
        self.video('alpha.avi', b'')
        self.video('zeta.avi', b'RIFF')
        (self.videos / 'bravo.avi').mkdir()
        result = self.build(self.out, movies=str(self.videos))
        self.assertEqual(self.movies(self.out), {})
        self.assertEqual(result['skipped'], ['alpha.avi no es un video .avi: no va en la tarjeta.',
                                             'zeta.avi no es un video .avi: no va en la tarjeta.'])

    def test_criterion_13_a_video_that_cannot_be_read_stops_the_build_before_it_writes(self):
        self.video('alpha.avi')
        (self.videos / 'alpha.avi').chmod(0)
        self.addCleanup((self.videos / 'alpha.avi').chmod, 0o600)
        with self.assertRaises(OSError):
            self.build(self.out, movies=str(self.videos))
        self.assertFalse(self.out.exists())

    def test_criterion_13_the_command_line_takes_the_folder_of_the_data_and_names_what_it_leaves_out(self):
        data = self.temp / 'data'
        data.mkdir()
        (data / 'movies-propias').mkdir()
        (data / 'movies-propias' / 'alpha.avi').write_bytes(self.AVI)
        (data / 'movies-propias' / 'nobody.avi').write_bytes(self.AVI)
        (data / 'catalog.json').write_text(json.dumps(CATALOG))
        self.assert_sandboxed(self.game, self.out, self.theme)
        argv = [str(ROOT / 'build.py'), str(self.game), str(self.out), str(self.theme)]
        said = io.StringIO()
        with mock.patch.dict(os.environ, {'PANDORA_DATA': str(data)}), mock.patch.object(sys, 'argv', argv), \
             contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            runpy.run_path(argv[0], run_name='__main__')
        self.assertEqual(self.movies(self.out), {'alpha.avi': self.AVI})
        self.assertIn('Aviso: nobody.avi no coincide', said.getvalue())


class Content(Fake):
    def test_only_favourites_keep_the_favoritos_mark(self):
        catalog = [dict(r, extra=build.FAV) for r in CATALOG]   # as left by an earlier build
        self.build(self.out, catalog=catalog)
        db = sqlite3.connect(self.out / 'games4000.db')
        marks = dict(db.execute('select game, extra_info from tbl_game'))
        db.close()
        self.assertEqual(marks, {'delta': build.FAV, 'zeta': build.FAV, 'alpha': build.NONE, 'bravo': build.NONE})

    def test_factory_asian_names_follow_their_game_to_its_new_id(self):
        db = sqlite3.connect(self.game / 'games4000.db')
        for language in ('cn', 'ko', 'tw'):
            db.execute(f"update tbl_{language} set name = '{language} ' || name")
        db.commit()
        db.close()
        self.build(self.out)
        db = sqlite3.connect(self.out / 'games4000.db')
        for language in ('cn', 'ko', 'tw'):
            self.assertEqual([name for name, in db.execute(f'select name from tbl_{language} order by id')],
                             [f'{language} {name.title()}' for name in MENU])
        db.close()

    def test_building_straight_from_the_original_only_reads_it(self):
        before = snapshot(self.home)
        self.assertEqual(self.build(self.out, game=self.original / 'GAME')['games'], len(MENU))
        self.assertEqual(snapshot(self.home), before)


    def test_a_database_that_fails_the_integrity_check_stops_the_build(self):
        db = sqlite3.connect(self.game / 'games4000.db')
        db.execute('create table damaged(n check(n > 0))')   # build.py leaves it as it is, bad row included
        db.execute('pragma ignore_check_constraints = 1')
        db.execute('insert into damaged values(-1)')
        db.commit()
        db.close()
        opened, connect = [], sqlite3.connect

        def recorded(*args, **kwargs):
            opened.append(connect(*args, **kwargs))
            return opened[-1]

        with mock.patch.object(build.sqlite3, 'connect', recorded), \
                self.assertRaisesRegex(ValueError, 'dañada.*CHECK constraint'):
            self.build(self.out)
        self.assertFalse((self.out / 'games4000.db').exists())
        for db in opened:
            with self.assertRaises(sqlite3.ProgrammingError):    # closed, also the one that failed
                db.execute('select 1')


class SearchKey(unittest.TestCase):
    LONG = 'Rockman 3 - Dr. Wily no Saigo!'

    def test_a_key_without_another_name_is_the_same_as_before(self):
        for label, key in (('Super Mario Bros. 3', 'SUPERMARIOBROS3 SUPER MARIO BROS 3'), ('Contra', 'CONTRA'),
                           ('Pok\u00e9mon Ghosts\'n', 'POKEMONGHOSTSN POKEMON GHOSTSN'), ('!', 'X'),
                           ('A' * 40 + ' ' + 'B' * 40, 'A' * 40 + 'B' * 32)):
            with self.subTest(label):
                self.assertEqual(build.searchkey(label), key)
                self.assertEqual(build.searchkey(label, []), key)

    def test_the_japanese_name_follows_the_key_of_today(self):
        self.assertEqual(build.searchkey('Mega Man 3', [self.LONG]),
                         'MEGAMAN3 MEGA MAN 3 ROCKMAN 3 DR WILY NO SAIGO')

    def test_a_name_already_inside_another_is_not_repeated(self):
        self.assertEqual(build.searchkey('Mega Man 3', ['Rockman 3', self.LONG, self.LONG]),
                         'MEGAMAN3 MEGA MAN 3 ROCKMAN 3 DR WILY NO SAIGO')

    def test_the_name_of_a_loose_copy_never_costs_the_glued_form(self):
        self.assertEqual(build.searchkey('Mega Man 3', [self.LONG, 'Rockman 3- dr.wily the end o']),
                         'MEGAMAN3 MEGA MAN 3 ROCKMAN 3 DR WILY NO SAIGO')

    def test_a_further_name_that_fits_whole_is_added(self):
        self.assertEqual(build.searchkey('Contra', ['Gryzor', 'A' * 60, 'Probotector']), 'CONTRA GRYZOR PROBOTECTOR')

    def test_a_name_already_inside_the_shown_one_adds_nothing(self):
        label = 'Operation Wolf - Take No Prisoners'
        self.assertEqual(build.searchkey(label, ['Operation Wolf']), build.searchkey(label))

    def test_over_the_limit_the_glued_form_goes_and_both_names_stay_whole(self):
        key = build.searchkey('Ninja Gaiden II - The Dark Sword of Chaos', ['Ninja Ryukenden II'])
        self.assertEqual(key, 'NINJA GAIDEN II THE DARK SWORD OF CHAOS NINJA RYUKENDEN II')

    def test_still_over_the_limit_whole_japanese_words_are_added_until_72(self):
        key = build.searchkey('Teenage Mutant Ninja Turtles III - The Manhattan Project',
                              ['Teenage Mutant Ninja Turtles 2 - The Manhattan Project'])
        self.assertEqual(key, 'TEENAGE MUTANT NINJA TURTLES III THE MANHATTAN PROJECT TEENAGE MUTANT')
        self.assertLessEqual(len(key), 72)


class WesternNames(Fake):
    def test_criterion_6_both_names_are_in_the_search_key_from_catalog_py_to_the_database(self):
        records = data_folder(self.temp / 'data')
        game = self.temp / 'named'
        card(game, records)
        catalog = list(run_catalog(self.temp / 'data', game).values())
        self.build(self.out, game=game, catalog=catalog)
        db = sqlite3.connect(self.out / 'games4000.db')
        for language in ('en', 'sp'):
            keys = dict(db.execute(f'select name, idx from tbl_{language}'))
            for name, japanese in (('Mega Man 3', 'ROCKMAN 3'), ('Ghosts\'n Goblins', 'MAKAIMURA')):
                with self.subTest(language=language, name=name):
                    self.assertIn(name.upper().replace("'", ''), keys[name])
                    self.assertIn(japanese, keys[name])
                    self.assertLessEqual(len(keys[name]), 72)
            self.assertNotIn('Makaimura', keys)
        db.close()


class SameNames(Fake):
    """The stub font is 10 px a character: 38 fit in a row, and a longer name is 35 and "..."."""

    def shown(self, *labels):
        """What each game reads in the menu, by language."""
        games = [dict(game(i, f'g{i}'), label=label) for i, label in enumerate(labels, 1)]
        source = self.temp / 'long'
        card(source, games)
        self.build(self.out, game=source, catalog=games)
        db = sqlite3.connect(self.out / 'games4000.db')
        of = dict(db.execute('select game, id from tbl_game'))
        names = {}
        for language in build.LANGS:
            rows = dict(db.execute(f'select id, name from tbl_{language}'))
            names[language] = [rows[of[f'g{i}']] for i in range(1, len(labels) + 1)]
        db.close()
        shutil.rmtree(self.out)
        shutil.rmtree(source)
        for language in ('en', 'sp'):
            self.assertTrue(all(FONT.getlength(name) <= build.ROWPX for name in names[language]), names[language])
        self.assertEqual(names['en'], names['sp'])
        return names

    def test_names_cut_to_the_same_text_show_what_tells_them_apart(self):
        turtles = 'Teenage Mutant Ninja Hero Turtles '
        names = self.shown(turtles + 'II - The Arcade Game', turtles + 'III - The Manhattan Project')
        self.assertEqual(names['en'], ['Teenage Mutant Ninja Hero Turtle... II', 'Teenage Mutant Ninja Hero Turtl... III'])

    def test_the_start_gets_shorter_to_leave_room_and_the_dash_is_not_shown(self):
        start = 'Advanced Dungeons and Dragons Series - '
        names = self.shown(start + 'Dragons of Flame', start + 'Heroes of the Lance - Part')
        self.assertEqual(names['en'], ['Advanced Dungeons... Dragons of Flame', 'Advanced Dungeo... Heroes of the Lance'])

    def test_a_game_with_nothing_after_the_shared_start_keeps_its_cut_name(self):
        rangers = "Disney's Chip 'n Dale Rescue Rangers"
        names = self.shown(rangers + ' - The Game', rangers + ' - The Game 2')
        self.assertEqual(names['en'], ["Disney's Chip 'n Dale Rescue Ranger...", "Disney's Chip 'n Dale Rescue Rang... 2"])

    def test_a_subtitle_right_after_the_shared_start_is_shown_without_its_dash(self):
        rangers = "Disney's Chip 'n Dale Rescue Rangers Go"
        names = self.shown(rangers, rangers + ' - Returns')
        self.assertEqual(names['en'], ["Disney's Chip 'n Dale Rescue Ranger...", "Disney's Chip 'n Dale Rescu... Returns"])

    def test_names_cut_to_the_same_text_with_no_word_in_common_keep_the_cut_name(self):
        word = 'Supercalifragilisticexpialidocious'
        names = self.shown(word + 'erness', word + 'erwise')    # one word each, the same for 36 characters
        self.assertEqual(names['en'], [word + 'e...'] * 2)

    def test_a_very_long_ending_is_cut_and_part_of_the_start_stays(self):
        start = 'The Legend of the Seven Golden Cities '
        names = self.shown(start + 'A' * 40, start + 'B' * 40)
        self.assertEqual(names['en'], ['The Legen... ' + 'A' * 22 + '...', 'The Legen... ' + 'B' * 22 + '...'])

    def test_a_cut_name_that_no_other_game_has_stays_as_it_was(self):
        labels = ('Teenage Mutant Ninja Turtles III - The Manhattan Project', 'Contra')
        self.assertEqual(self.shown(*labels)['en'], ['Teenage Mutant Ninja Turtles III...', 'Contra'])

    def test_the_asian_names_of_an_added_game_stay_cut_as_before(self):
        turtles = 'Teenage Mutant Ninja Hero Turtles '
        games = [dict(game(i, f'g{i}', added=True), label=turtles + n) for i, n in enumerate(('II - Arcade', 'III - Project'), 1)]
        card(self.temp / 'long', games)
        self.build(self.out, game=self.temp / 'long', catalog=games)
        db = sqlite3.connect(self.out / 'games4000.db')
        for language in ('cn', 'ko', 'tw'):
            self.assertEqual([name for name, in db.execute(f'select name from tbl_{language} order by id')],
                             [build.fit(r['label'], FONT) for r in games])
        keys = [key for key, in db.execute('select idx from tbl_en order by id')]
        self.assertEqual(keys, [build.searchkey(r['label']) for r in games])
        db.close()


class Guard(Fake):
    PROTECTED = 'carpeta protegida.*Documents/Pandora'

    def test_the_original_itself(self):
        self.assert_refused(self.PROTECTED, self.original)

    def test_an_empty_folder_inside_the_original(self):
        self.assert_refused(self.PROTECTED, self.original / 'empty')

    def test_a_folder_that_does_not_exist_yet_inside_the_original(self):
        self.assert_refused(self.PROTECTED, self.original / 'new' / 'deeper')

    def test_a_relative_path(self):
        self.assert_refused(self.PROTECTED, 'home/Documents/Pandora/new')

    def test_inside_any_of_the_five_language_folders_of_the_original(self):
        for language in build.LANGS:
            folder = self.original / 'GAME' / f'dx.{language}.1280x720'
            folder.mkdir()
            with self.subTest(language):
                self.assert_refused(self.PROTECTED, folder)     # empty: only the guard can refuse it
                self.assert_refused(self.PROTECTED, folder / 'new')

    def test_through_a_symlink(self):
        (self.temp / 'link').symlink_to(self.original)
        self.assert_refused(self.PROTECTED, self.temp / 'link' / 'new')

    def test_through_a_symlink_followed_by_dot_dot(self):
        # as text this is temp/new; on disk it is Documents/Pandora/new
        (self.temp / 'link').symlink_to(self.original / 'GAME')
        self.assert_refused(self.PROTECTED, f'{self.temp}/link/../new')

    def test_an_output_that_is_itself_a_symlink_into_the_original(self):
        (self.temp / 'to-empty').symlink_to(self.original / 'empty')
        (self.temp / 'to-nothing').symlink_to(self.original / 'not-yet')   # dangling
        for out in (self.temp / 'to-empty', self.temp / 'to-nothing'):
            with self.subTest(out.name):
                self.assert_refused(self.PROTECTED, out)

    def test_a_chain_of_relative_symlinks(self):
        (self.temp / 'first').symlink_to('second')
        (self.temp / 'second').symlink_to('home/Documents')
        self.assert_refused(self.PROTECTED, 'first/Pandora/new')

    def test_a_relative_path_from_inside_the_original(self):
        os.chdir(self.original / 'empty')
        for out in ('.', 'new', '../new'):
            with self.subTest(out):
                self.assert_refused(self.PROTECTED, out)

    def test_an_original_that_is_a_symlink_to_another_folder(self):
        disk = self.temp / 'disk'
        self.original.rename(disk)
        self.original.symlink_to(disk)
        for out in (disk / 'new', self.original / 'new'):
            with self.subTest(str(out)):
                self.assert_refused(self.PROTECTED, out)

    def test_what_is_written_is_the_path_that_was_checked(self):
        # "missing/.." must not leave a stray folder behind, inside or outside the original
        self.build(f'{self.original}/missing/../../../../out')
        self.assertFalse((self.original / 'missing').exists())
        self.assertTrue((self.out / 'games4000.db').is_file())

    def test_another_letter_case(self):
        if not (self.home / 'documents' / 'pandora').exists():
            self.skipTest('this disk tells letter cases apart: that is another folder')
        self.assert_refused('carpeta protegida', self.home / 'documents' / 'PANDORA' / 'new')

    def test_no_original_on_this_machine(self):
        shutil.rmtree(self.original)
        self.assertEqual(self.build(self.out)['games'], 4)

    def test_the_game_folder_and_anything_inside_it(self):
        (self.game / 'empty').mkdir()
        for out in (self.game, self.game / 'empty', self.game / 'new'):
            with self.subTest(out):
                self.assert_refused('carpeta protegida.*clone', out)

    def test_a_database_where_a_visible_id_is_another_game_or_no_game(self):
        # as the GAME folder of an earlier package: its ids are not the ones of the catalog
        for change, message in (("update tbl_game set game = 'stranger' where id = 5", "5 'alpha'"),
                                ('delete from tbl_game where id = 14', "14 'bravo'")):
            with self.subTest(message):
                game = self.temp / message.split()[0]
                card(game)
                db = sqlite3.connect(game / 'games4000.db')
                db.execute(change)
                db.commit()
                db.close()
                self.assert_refused(message, self.temp / f'out-{game.name}', game=game)

    def test_a_game_folder_with_url_characters_in_its_name_is_read_as_it_is(self):
        for name in ('card #1', 'card?x', 'card%41'):
            with self.subTest(name):
                card(self.temp / 'in' / name)
                self.assertEqual(self.build(self.temp / f'out {name}', game=self.temp / 'in' / name)['games'], len(MENU))
                self.assertEqual([p.name for p in (self.temp / 'in').iterdir()], [name])
                shutil.rmtree(self.temp / 'in')

    def test_a_hidden_game_that_is_not_in_the_database_does_not_matter(self):
        self.assertEqual(self.build(self.out, catalog=[*CATALOG, game(99, 'ghost', keep=False)])['games'], len(MENU))

    def test_an_output_that_is_not_empty(self):
        self.out.mkdir()
        (self.out / 'games4000.db').symlink_to(self.original / 'GAME' / 'games4000.db')
        self.assert_refused('no está vacía', self.out)

    def test_a_symlink_loop_cannot_hide_a_way_into_the_original(self):
        # Python 3.11 stops resolving at the loop and leaves the link after ".." as it is
        (self.temp / 'loop').symlink_to('loop')
        (self.temp / 'to-game').symlink_to(self.original / 'GAME')
        (self.temp / 'to-empty').symlink_to(self.original / 'empty')
        for out in (f'{self.temp}/loop/../to-game/new', f'{self.temp}/loop/../to-empty'):
            with self.subTest(out):
                self.assert_refused('enlaces en bucle|carpeta protegida', out)

    def test_a_copy_destination_that_leaves_the_output(self):
        # the second one only shares the start of its name with the output folder
        for out, destination in ((self.temp / 'first', '../home/Documents/Pandora/GAME/evil.gba'),
                                 (self.out, 'roms/../../outside/evil.gba')):
            catalog = [dict(r, copy=['extra/bravo.bin', destination]) if 'copy' in r else r for r in CATALOG]
            with self.subTest(destination):
                self.assert_refused('copia fuera de la salida', out, catalog=catalog)

    def test_a_copy_destination_that_leaves_the_output_and_comes_back(self):
        # as text each one ends inside the output; the folders made on the way would be in the original
        (self.temp / 'side').symlink_to(self.original / 'GAME')
        for name, destination in (('one', '../home/Documents/Pandora/GAME/newdir/../../../../../one/f1'),
                                  ('two', '../side/../two/f2'),
                                  ('three', f'{self.temp}/three/f3')):
            catalog = [dict(r, copy=['extra/bravo.bin', destination]) if 'copy' in r else r for r in CATALOG]
            with self.subTest(destination):
                self.assert_refused('copia fuera de la salida', self.temp / name, catalog=catalog)


if __name__ == '__main__':
    unittest.main()
