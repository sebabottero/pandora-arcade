"""pandora.py add and remove with made-up files, and their games through build.py with the real classics.apply.

Only the lists of classics.py are replaced, by ids of the fake catalog."""
import contextlib
import io
import json
import os
import runpy
import shutil
import sqlite3
import struct
import sys
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest import mock

from test_build import ROOT, card, snapshot
from test_pandora import Cli

import build
import classics
import shots


def factory(id, name, platform, emu, suffix, folder, label, keep=True, **more):
    return dict(id=id, game=name, suffix=suffix, emu=emu, extra=0, cat=2, label=label, platform=platform, fav=False, keep=keep,
                cfg=[0, 0, 10 * id, 10 * id + 1], files=[f'{folder}/{name}{suffix}'], **more)


FACTORY = [factory(1, 'mario', 'NES', 9, '.nes', 'roms', 'Mario (NES)'),
           factory(2, 'Zelda II', 'NES', 9, '.nes', 'roms', 'Zelda II', keep=False),
           factory(3, 'sma', 'GBA', 10, '.gba', 'romsmgba', 'The Legend'),
           factory(4, 'contra', 'Arcade', 11, '.zip', 'roms', 'Contra', alt=['Gryzor']),
           factory(5, 'kof97', 'Arcade', 11, '.zip', 'roms', 'KOF 97'),
           factory(6, 'kof98', 'Arcade', 11, '.zip', 'roms', 'KOF 98'),
           factory(7, 'mslug', 'Arcade', 51, '.zip', 'roms_3h', 'Metal Slug'),
           factory(8, 'mslug2', 'Arcade', 51, '.zip', 'roms_3h', 'Metal Slug 2'),
           factory(9, 'driver', 'Arcade', 24, '.zip', 'romsfba2012driver', 'Driver', keep=False)]
NES = b'NES\x1a' + bytes(60)
GBA = bytes(0xB2) + b'\x96' + bytes(20)
EMPTY = dict(next=100000, games=[], gone=[])


def offline(case):
    """An add looks for a screenshot: no test reaches the network, and ffmpeg counts as installed."""
    for name, fake in (('fetch', mock.Mock(side_effect=urllib.error.URLError('no network in tests'))),
                       ('find_ffmpeg', lambda: '/made/up/ffmpeg')):
        patch = mock.patch.object(shots, name, fake)
        patch.start()
        case.addCleanup(patch.stop)


class Added(Cli):
    APPLY = staticmethod(classics.apply)

    def setUp(self):
        super().setUp()
        self.write_catalog(FACTORY)
        shutil.rmtree(self.game)
        card(self.game, FACTORY)
        (self.game / 'roms').mkdir()
        lists = {name: (cat, extra, {1: 'x'} if name == 'Naves' else {})
                 for name, (cat, extra, _) in classics.LISTS.items()}
        for name, value in (('apply', self.APPLY), ('LISTS', lists), ('KNOWN', {}), ('RANK', (1,))):
            patch = mock.patch.object(classics, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        offline(self)

    def file(self, name, content):
        (self.temp / 'mine').mkdir(exist_ok=True)
        path = self.temp / 'mine' / name
        path.write_bytes(content)
        return str(path)

    def zip(self, name, *entries):
        out = io.BytesIO()
        with zipfile.ZipFile(out, 'w') as z:
            for entry in entries or ('p1.bin',):
                z.writestr(zipfile.ZipInfo(entry), b'made up')
        return self.file(name, out.getvalue())

    def added(self):
        return json.loads((self.data / 'added.json').read_text(encoding='utf8'))

    def built(self, *more):
        """game -> its row, its name in the English menu and its mark, from build.py as the user runs it."""
        shutil.rmtree(self.out, ignore_errors=True)
        argv = [str(ROOT / 'build.py'), str(self.game), str(self.out), str(self.theme), *more]
        self.assert_sandboxed(*argv[1:], self.data)
        with mock.patch.object(sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()):
            runpy.run_path(argv[0], run_name='__main__')
        db = sqlite3.connect(self.out / 'games4000.db')
        db.row_factory = sqlite3.Row
        rows = [dict(r) for r in db.execute('select g.*, e.name shown from tbl_game g join tbl_en e using(id) order by id')]
        db.close()
        marks = list(struct.iter_unpack('<4i', (self.out / 'config.bin').read_bytes()))
        return {r['game']: dict(r, cfg=mark) for r, mark in zip(rows, marks, strict=True)}

    def package(self):
        return {str(p.relative_to(self.out)): p.read_bytes() for p in self.out.rglob('*') if p.is_file()}

    def read_from_card(self, *marked):
        """The last package as read from the card, with these games marked on the console."""
        rows = self.built()
        folder = self.temp / 'read'
        shutil.rmtree(folder, ignore_errors=True)
        shutil.copytree(self.out, folder)
        (folder / 'config.bin').write_bytes(b''.join(struct.pack('<4i', 0, name in marked, 0, 0) for name in rows))
        return str(folder)

    def refused_build(self, message):
        before = snapshot(self.temp)
        with self.assertRaisesRegex(ValueError, message):
            self.built()
        self.assertEqual(snapshot(self.temp), before, 'a refused build must not create or change anything')


class Console(Added):
    def test_criterion_3_a_nes_and_a_gba_file_enter_with_system_title_and_category(self):
        nes = self.file('My Game_ 2 (USA) [!].nes', NES)
        self.assertIn('My Game_ 2', self.ok('add', nes, '--cat', 'peleas'))
        self.ok('add', self.file('advance.GBA', GBA), '--title', 'Super Advance')
        self.assertEqual(self.rows(self.ok('find', 'my game')), {100000: 'NES Peleas - My Game_ 2'})
        self.assertEqual(self.rows(self.ok('find', 'super advance')), {100001: 'GBA Otros - Super Advance'})
        shutil.rmtree(self.temp / 'mine')        # the build uses the copy in the data folder
        rows = self.built()
        pick = lambda r: (r['suffix'], r['emu_type'], r['game_type'], r['extra_info'], r['shown'], r['cfg'])
        cat, extra, _ = classics.LISTS['Peleas']
        self.assertEqual(pick(rows['MyGame2USA']), ('.nes', 9, cat, extra, 'My Game_ 2', (0, 0, 10, 11)))
        self.assertEqual(pick(rows['advance']), ('.gba', 10, classics.OTHERS, 0, 'Super Advance', (0, 0, 30, 31)))
        self.assertEqual((self.out / 'roms' / 'MyGame2USA.nes').read_bytes(), NES)
        self.assertEqual((self.out / 'romsmgba' / 'advance.gba').read_bytes(), GBA)
        self.assertEqual((self.out / 'romsmgba' / 'advance.cfg').read_text(), build.GBA_CFG)

    def test_a_later_cat_and_fav_win_over_the_category_of_add(self):
        self.ok('add', self.file('new.nes', NES), '--cat', 'Peleas')
        self.ok('cat', '100000', 'Deportes')
        self.ok('fav', 'new')
        row = self.built()['new']
        self.assertEqual((row['game_type'], row['extra_info'], row['cfg'][1]), (classics.LISTS['Deportes'][0], build.FAV, 1))

    def test_criterion_3_a_game_already_in_the_catalog_is_refused_and_named(self):
        self.ok('add', self.file('new.nes', NES))
        for args, existing in (((self.file('Mario.nes', NES),), 'Mario (NES)'),
                               ((self.file('ZeldaII.nes', NES),), 'Zelda II'),          # hidden: its file is on the card
                               ((self.file('other.nes', NES), '--title', 'MARIO'), 'Mario (NES)'),
                               ((self.file('x.nes', NES), '--title', 'Mario (Japan)'), 'Mario (NES)'),
                               ((self.file('legend.gba', GBA), '--title', 'Legend, The'), 'The Legend'),
                               ((self.zip('gryzorj.zip'), '--title', 'Gryzor'), 'Contra'),
                               ((self.zip('contra.zip'),), 'Contra'),
                               ((self.file('new.nes', NES + b'2'),), 'new'),
                               ((self.file('again.nes', NES), '--title', 'New'), 'new')):
            with self.subTest(args):
                self.assertIn(existing, self.refused('add', *args))
        self.ok('add', self.file('contra.nes', NES))        # the arcade game is of another system

    def test_a_title_that_differs_in_and_or_in_a_leading_the_is_the_same_game(self):
        self.write_catalog([*FACTORY, factory(10, 'tj', 'NES', 9, '.nes', 'roms', 'Tom & Jerry'),
                            factory(11, 'g2', 'NES', 9, '.nes', 'roms', 'The Goonies II')])
        for title, existing in (('Tom and Jerry', 'Tom & Jerry'), ('Goonies II', 'The Goonies II'), ('Legend', None)):
            with self.subTest(title):
                args = 'add', self.file('other.nes', NES), '--title', title
                if existing:
                    self.assertIn(existing, self.refused(*args))
                else:       # "The Legend" is a GBA game: another system
                    self.ok(*args)

    def test_a_copy_row_is_never_the_model_of_an_added_game(self):
        copied = factory(0, 'mslugz', 'Arcade', 51, '.zip', 'roms', 'Copied', copy=['extra/a.bin', 'roms/mslugz.zip'])
        self.write_catalog([copied, *FACTORY])
        self.ok('add', self.zip('mslugz2.zip'))
        self.assertEqual(self.added()['games'][0]['base'], [7, 'mslug'])

    def test_add_and_remove_warn_about_a_change_that_no_longer_fits(self):
        self.changes.write_text(json.dumps({'999999': dict(game='gone', fav=True)}))
        self.assertIn('999999', self.ok('add', self.zip('newset.zip')))
        self.assertIn('999999', self.ok('remove', '100000'))

    def test_a_file_that_is_no_game_of_these_systems_is_refused(self):
        broken = self.file('broken.zip', b'PK\x03\x04 cut')
        empty = self.file('empty.zip', b'PK\x05\x06' + bytes(18))
        for args in ((self.file('a.nes', b'not a game'),), (self.file('a.gba', NES),), (self.file('a.smc', NES),),
                     (broken,), (empty,), (self.zip('b.zip', 'Contra (USA).NES'),), (self.zip('c.zip', 'x/y.gba'),),
                     (self.zip('neogeo.zip'),), (self.zip('PGM.zip'),), (self.zip('!!.zip'),),
                     (self.file('(USA).nes', NES),), (str(self.temp / 'missing.nes'),),
                     (self.file('d.nes', NES), '--emu', '9'), (self.zip('e.zip'), '--emu', '9'),
                     (self.file('f.nes', NES), '--cat', 'shooters')):
            with self.subTest(args):
                self.assertIn('no cambié nada', self.refused('add', *args))


class Arcade(Added):
    def emu(self, name):
        return {g['game']: g['emu'] for g in self.added()['games']}[name]

    def test_criterion_4_a_zip_enters_with_the_most_likely_emulator_marked_to_try(self):
        for name, emu in (('mslugx', 51), ('kof2000', 11), ('zzz', 11)):     # two by family, one by the most used
            with self.subTest(name):
                self.assertIn('a probar', self.ok('add', self.zip(f'{name}.zip')))
                self.assertEqual(self.emu(name), emu)
        self.assertIn('(a probar)', self.ok('find', 'mslugx'))
        self.assertNotIn('a probar', self.ok('find', 'contra'))
        rows = self.built()
        self.assertEqual((rows['mslugx']['emu_type'], rows['mslugx']['cfg'][2:]), (51, (70, 71)))
        self.assertTrue((self.out / 'roms_3h' / 'mslugx.zip').is_file())
        self.assertTrue((self.out / 'roms' / 'zzz.zip').is_file())

    def test_the_set_name_is_kept_in_lower_case_and_another_name_is_warned_about(self):
        self.assertNotIn('nombre de set', self.ok('add', self.zip('MP_Sonic.zip')))
        self.assertIn('nombre de set', self.ok('add', self.zip('Some Game (World).zip')))
        self.assertEqual(sorted(g['game'] for g in self.added()['games']), ['mp_sonic', 'somegameworld'])
        self.assertIn('mp_sonic', self.built())

    def test_criterion_4_add_again_with_emu_changes_the_emulator(self):
        path = self.zip('newset.zip')
        self.ok('add', path)
        self.ok('cat', '100000', 'Naves')
        self.ok('add', path, '--emu', '24', '--title', 'Better Title', '--cat', 'Peleas')
        self.assertEqual([(g['id'], g['emu']) for g in self.added()['games']], [(100000, 24)])
        row = self.built()['newset']
        self.assertEqual((row['emu_type'], row['shown'], row['game_type']), (24, 'Better Title', classics.LISTS['Peleas'][0]))
        self.assertTrue((self.out / 'romsfba2012driver' / 'newset.zip').is_file())
        self.assertFalse((self.out / 'roms' / 'newset.zip').exists())
        self.refused('add', path)
        self.refused('add', self.zip('newset.zip', 'other.bin'), '--emu', '11')
        self.refused('add', path, '--emu', '99')

    def test_an_added_game_keeps_the_settings_of_the_card_while_its_emulator_stays(self):
        self.ok('add', self.zip('newset.zip'))
        folder = Path(self.read_from_card('newset'))      # third and fourth: 0, 0
        config = bytearray((folder / 'config.bin').read_bytes())
        for at in range(0, len(config), 16):
            config[at + 8:at + 16] = struct.pack('<2i', 5, 6)
        (folder / 'config.bin').write_bytes(config)
        self.assertEqual(self.built(str(folder))['newset']['cfg'], (0, 1, 5, 6))

    def test_criterion_4_remove_takes_the_added_game_out_of_the_package(self):
        self.built()
        factory_only = self.package()
        self.ok('add', self.zip('newset.zip'))
        self.ok('add', self.zip('newset2.zip'))
        self.ok('fav', '100000')
        for text in ('newset', 'contra', '4'):      # two matches, a factory game by name and by id
            with self.subTest(text):
                self.refused('remove', text)
        self.ok('remove', '100000')
        self.ok('remove', 'newset2')
        self.assertEqual(self.saved(), {})
        self.assertEqual(list((self.data / 'added').iterdir()), [])
        self.built()
        self.assertEqual(self.package(), factory_only)
        self.ok('add', self.zip('newset.zip'))
        self.assertEqual(self.added()['games'][0]['id'], 100002, 'an id is not used again')

    def test_a_mark_of_the_card_does_not_block_the_build_after_emu_or_remove(self):
        path = self.zip('newset.zip')
        self.ok('add', path)
        folder = self.read_from_card('newset')
        self.ok('add', path, '--emu', '51')
        self.assertEqual(self.built(folder)['newset']['cfg'], (0, 1, 70, 71))     # the card's mark, the new model's settings
        self.assertIn('★', self.ok('find', 'newset', '--favs', folder))
        self.ok('remove', 'newset')
        self.assertNotIn('newset', self.built(folder))
        self.ok('find', 'contra', '--favs', folder)


class Package(Added):
    """What build.py does with added.json."""

    def test_without_added_json_the_package_is_the_same_byte_by_byte(self):
        self.built()
        before = self.package()
        (self.data / 'added.json').write_text(json.dumps(EMPTY))
        self.built()
        self.assertEqual(self.package(), before)

    def test_a_damaged_or_hostile_file_stops_before_writing(self):
        self.ok('add', self.zip('newset.zip'))
        good = self.added()
        entry = good['games'][0]
        hostile = [dict(good, games=[dict(entry, **change)]) for change in (
            dict(game='../../x'), dict(game='a/b'), dict(game=''), dict(game='neogeo'), dict(game=5), dict(suffix='.sh'),
            dict(suffix=[]), dict(emu='11'), dict(emu=True), dict(emu=99), dict(id=1), dict(id=100001), dict(title=''),
            dict(title='a\nb'), dict(cat='x'), dict(cat=[]), dict(base=[4]), dict(base=[4, 'other']), dict(base='contra'),
            dict(game='contra'), dict(more=1), dict(copy=['/etc/hosts', '../x']))]
        hostile += [[], None, dict(good, more=1), dict(good, next=True), dict(good, games={}), dict(good, games=[entry, entry]),
                    dict(good, games=[entry, dict(entry, id=100001)], next=100002), dict(good, gone=['../x']),
                    dict(good, gone=[5]), {k: v for k, v in good.items() if k != 'gone'}]
        for text in ['', '{', '{"next": 100000, "next": 100000, "games": [], "gone": []}', *map(json.dumps, hostile)]:
            with self.subTest(text):
                (self.data / 'added.json').write_text(text)
                self.refused_build('added.json')

    def test_a_game_that_no_longer_fits_the_catalog_stops_and_remove_is_the_way_out(self):
        self.ok('add', self.zip('newset.zip'))        # its model is contra, id 4
        for change in ([r for r in FACTORY if r['id'] != 4],
                       [*FACTORY, factory(10, 'newset', 'Arcade', 11, '.zip', 'roms', 'Now Factory')]):
            with self.subTest(len(change)):
                self.write_catalog(change)
                shutil.rmtree(self.game)
                card(self.game, change)
                self.refused_build('pandora.py remove 100000')
                self.assertIn('pandora.py remove 100000', self.refused('find', 'kof'))
        self.ok('remove', 'newset')
        self.assertNotIn('Now Factory', self.ok('find', 'kof'))

    def test_a_missing_copy_stops_before_writing(self):
        self.ok('add', self.zip('newset.zip'))
        (self.data / 'added' / 'newset.zip').unlink()
        self.refused_build('newset')

    def test_a_file_already_in_the_game_folder_stops_before_writing(self):
        self.ok('add', self.file('new.gba', GBA))
        (self.game / 'romsmgba').mkdir()
        for name in ('NEW.gba', 'New.cfg'):
            with self.subTest(name):
                (self.game / 'romsmgba' / name).write_bytes(b'factory')
                self.refused_build(name)
                (self.game / 'romsmgba' / name).unlink()
        self.built()


class Hostile(Added):
    """Names and files that come from outside."""

    def test_names_on_disk_have_only_letters_and_numbers_and_nothing_is_written_elsewhere(self):
        self.ok('add', self.file('a;rm -rf $(x) & ..nes', NES), '--title', '../../"x\'); drop table tbl_game;--')
        self.ok('add', self.zip("..\\..'set.zip", '../../evil.bin', '/abs.bin'))
        self.assertEqual(sorted(p.name for p in (self.data / 'added').iterdir()), ['armrfx.nes', 'set.zip'])
        self.built()
        self.assertEqual(sorted(str(p.relative_to(self.out)) for p in self.out.glob('roms*/*')),
                         ['roms/armrfx.nes', 'roms/set.zip'])
        self.assertEqual([p.name for p in self.temp.rglob('*') if p.name in ('evil.bin', 'abs.bin')], [])

    def test_a_title_that_cannot_be_shown_is_refused(self):
        path = self.file('new.nes', NES)
        for title in ('', '   ', 'a\nb', 'a\x1b[2J'):
            with self.subTest(repr(title)):
                self.assertIn('título', self.refused('add', path, '--title', title))

    def test_a_damaged_added_json_is_never_written_over_by_a_command(self):
        path = self.zip('newset.zip')
        self.ok('add', path)
        entry = self.added()['games'][0]
        for content in (b'{', b'\xff\xfe', json.dumps(dict(self.added(), games=[dict(entry, game='../../x')])).encode()):
            (self.data / 'added.json').write_bytes(content)
            for args in (('add', self.zip('other.zip')), ('add', path, '--emu', '51'), ('remove', '100000'),
                         ('fav', 'contra'), ('find', 'contra')):
                with self.subTest(content=content[:20], args=args):
                    self.assertIn('added.json', self.refused(*args))


class Interrupted(Added):
    """A command cut in the middle leaves nothing that stops a build, and running it again finishes it."""

    def cut_at(self, name):
        real = os.replace

        def replace(source, target):
            if Path(target).name == name:
                raise KeyboardInterrupt
            real(source, target)

        return mock.patch.object(os, 'replace', replace)

    def interrupted(self, cut, *args):
        with cut, self.assertRaises(KeyboardInterrupt):
            self.run_cli(*args)

    def test_an_interrupted_add_leaves_the_package_as_it_was(self):
        self.built()
        before = self.package()
        path = self.zip('newset.zip')
        for name in ('newset.zip', 'added.json'):        # while copying, then while recording
            with self.subTest(name):
                self.interrupted(self.cut_at(name), 'add', path)
                self.built()
                self.assertEqual(self.package(), before)
        self.ok('add', path)
        self.assertEqual([g['id'] for g in self.added()['games']], [100000])
        self.built()
        self.assertEqual((self.out / 'roms' / 'newset.zip').read_bytes(), (self.data / 'added' / 'newset.zip').read_bytes())

    def test_an_interrupted_remove_can_be_run_again(self):
        self.built()
        before = self.package()
        for name in ('changes.json', 'added.json'):
            with self.subTest(name):
                self.ok('add', self.zip(f'{name[:-5]}set.zip'))
                game = self.added()['games'][0]
                self.ok('fav', str(game['id']))
                self.interrupted(self.cut_at(name), 'remove', str(game['id']))
                self.assertIn(game['game'], self.built())
                self.ok('remove', str(game['id']))
                self.built()
                self.assertEqual(self.package(), before)

    def test_a_copy_left_by_an_interrupted_remove_is_replaced_by_the_next_add(self):
        self.ok('add', self.file('new.nes', NES))
        self.interrupted(mock.patch.object(Path, 'unlink', side_effect=KeyboardInterrupt), 'remove', '100000')
        self.assertNotIn('new', self.built())
        self.ok('add', self.file('new.nes', NES + b'second'))
        self.built()
        self.assertEqual((self.out / 'roms' / 'new.nes').read_bytes(), NES + b'second')


class HalfDone(Added):
    """"no cambié nada" is only said when nothing was saved."""

    def failing(self, name):
        real = os.replace

        def replace(source, target):
            if Path(target).name == name:
                raise OSError('full')
            real(source, target)

        return mock.patch.object(os, 'replace', replace)

    def says_it_was_left_half_done(self, fail, *args):
        with fail:
            code, text = self.run_cli(*args)
        self.assertEqual(code, 1, text)
        self.assertNotIn('no cambié nada', text)
        self.assertIn('a medias', text)

    def test_a_remove_that_fails_after_dropping_the_change(self):
        self.ok('add', self.zip('newset.zip'))
        self.ok('fav', '100000')
        self.says_it_was_left_half_done(self.failing('added.json'), 'remove', '100000')

    def test_a_remove_that_fails_at_the_copy(self):
        self.ok('add', self.zip('newset.zip'))
        self.says_it_was_left_half_done(mock.patch.object(Path, 'unlink', side_effect=OSError('busy')), 'remove', '100000')

    def test_an_add_that_fails_after_recording_the_game(self):
        path = self.zip('newset.zip')
        self.ok('add', path)
        self.ok('cat', '100000', 'Naves')
        self.says_it_was_left_half_done(self.failing('changes.json'), 'add', path, '--emu', '51', '--cat', 'Peleas')

    def test_a_failure_before_saving_anything_still_says_nothing_changed(self):
        with self.failing('newset.zip'):
            code, text = self.run_cli('add', self.zip('newset.zip'))
        self.assertEqual(code, 1, text)
        self.assertIn('no cambié nada', text)


class Marks(Added):
    """Favourites of the card and saved changes, around add --emu and remove."""

    def test_add_again_with_emu_keeps_the_saved_favourite_and_category(self):
        path = self.zip('newset.zip')
        self.ok('add', path)
        self.ok('fav', '100000')
        self.ok('cat', '100000', 'Naves')
        for more, category in (((), 'Naves'), (('--cat', 'Peleas'), 'Peleas')):
            with self.subTest(more):
                self.assertIn('★', self.ok('add', path, '--emu', '51', *more))
                row = self.built()['newset']
                self.assertEqual((row['extra_info'], row['game_type'], row['cfg'][1]), (build.FAV, classics.LISTS[category][0], 1))

    def test_a_removed_and_added_again_game_keeps_the_mark_of_the_card(self):
        path = self.file('New.nes', NES)
        self.ok('add', path)
        folder = self.read_from_card('New')
        self.ok('remove', '100000')
        self.ok('add', path)
        self.assertEqual(self.added()['gone'], [])
        self.assertEqual(self.built(folder)['New']['cfg'][1], 1)

    def test_a_mark_of_a_game_that_was_never_removed_still_stops_the_build(self):
        self.ok('add', self.zip('newset.zip'))
        self.ok('add', self.zip('other.zip'))
        folder = self.read_from_card('newset')
        self.ok('remove', 'other')
        (self.data / 'added.json').unlink()        # lost, not removed: nothing says the mark can go
        shutil.rmtree(self.out)
        with self.assertRaisesRegex(ValueError, 'newset'):
            self.built(folder)
        self.assertFalse(self.out.exists())


if __name__ == '__main__':
    unittest.main()
