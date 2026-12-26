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
MENU = ['delta', 'zeta', 'alpha', 'bravo']


def card(folder):
    """A GAME folder with what build() reads."""
    (folder / 'extra').mkdir(parents=True)
    (folder / 'extra' / 'bravo.bin').write_bytes(b'rom')
    db = sqlite3.connect(folder / 'games4000.db')
    db.execute(f"create table tbl_game({','.join(COLUMNS)})")
    for language in build.LANGS:
        db.execute(f'create table tbl_{language}(id, name, idx)')
    for r in CATALOG:
        db.execute(f"insert into tbl_game values({','.join('?' * len(COLUMNS))})",
                   (r['id'], r['game'], r['suffix'], 2, 9, 0, 0, 0, 0, 360, 1, 1, 1, 0))
        for language in build.LANGS:
            db.execute(f'insert into tbl_{language} values(?,?,?)', (r['id'], r['label'], r['label'].upper()))
    db.commit()
    db.close()
    (folder / 'config.bin').write_bytes(bytes(16 * len(CATALOG)))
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
        (self.theme / 'aus').mkdir(parents=True)
        (self.theme / 'info.json').write_text('{}')
        (self.theme / 'aus' / 'main.aus').write_bytes(b'art')
        self.out = self.temp / 'out'
        for patch in (mock.patch.dict(os.environ, {'HOME': str(self.home)}), mock.patch.dict(sys.modules, {'PIL': PIL})):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.temp)

    def assert_sandboxed(self, *paths):
        """Checked BEFORE every build: the protected folder and every path given to it are inside the temp folder."""
        for path in (os.path.expanduser('~/Documents/Pandora'), *paths):
            self.assertTrue(os.path.realpath(path).startswith(f'{self.temp}{os.sep}'), f'not a test folder: {path}')

    def build(self, out, game=None, theme=None, catalog=CATALOG):
        game, theme = game or self.game, theme or self.theme
        self.assert_sandboxed(game, out, theme)
        return build.build(str(game), str(out), catalog, theme=str(theme))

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
        (self.theme / 'info.json').unlink()
        self.assert_refused('tema', self.out)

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
