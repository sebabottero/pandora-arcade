"""pandora.py on a fake data folder, and its saved changes through the real catalog.py, classics.py and build.py."""
import contextlib
import io
import json
import os
import runpy
import shutil
import sqlite3
import struct
import subprocess
import sys
from unittest import mock

from test_build import CATALOG, ROOT, Fake, card, game, snapshot
from test_catalog import data_folder, run_catalog

import build
import classics
import pandora

SPORTS, OTHERS = dict(cat=5, extra=3), dict(cat=5, extra=0)
GAMES = [dict(game(1, 'contra'), label='Contra (US', platform='Arcade'),
         dict(game(2, 'scontra'), label='Super Contra', cat=3),
         dict(game(3, 'mm3', fav=True), label='Mega Man 3', alt=['Rockman 3'], **OTHERS),
         dict(game(4, 'hidden', keep=False), label='Contra Force'),
         dict(game(5, 'nineteen'), label='1'),
         dict(game(6, 'golf'), label='Golf', **SPORTS),
         dict(game(7, 'My Game'), label='Añadido', copy=['extra/bravo.bin', 'roms/My Game.zip'])]


class Cli(Fake):
    def setUp(self):
        super().setUp()
        self.data = self.temp / 'data'
        self.data.mkdir()
        self.changes = self.data / 'changes.json'
        self.write_catalog(GAMES)
        patch = mock.patch.dict(os.environ, {'PANDORA_DATA': str(self.data)})
        patch.start()
        self.addCleanup(patch.stop)

    def write_catalog(self, games):
        (self.data / 'catalog.json').write_text(json.dumps(games))

    def run_cli(self, *args):
        """(exit code, everything it printed)"""
        self.assert_sandboxed(os.environ.get('PANDORA_DATA', self.temp / 'none'))
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = pandora.main(list(args))
        return code, out.getvalue()

    def ok(self, *args):
        code, text = self.run_cli(*args)
        self.assertEqual(code, 0, text)
        return text

    def refused(self, *args):
        """Nothing in the data folder is created or changed."""
        before = snapshot(self.temp)
        code, text = self.run_cli(*args)
        self.assertEqual(code, 1, text)
        self.assertEqual(snapshot(self.temp), before)
        return text

    def saved(self):
        return json.loads(self.changes.read_text(encoding='utf8'))

    def rows(self, text):
        """id -> the rest of its row, for the lines that list a game."""
        cells = [line.split() for line in text.splitlines()]
        return {int(c[0]): ' '.join(c[1:]) for c in cells if len(c) > 2 and c[0].isdigit()}

    def card_marks(self, *names):
        """A folder as read from the card, where an added game has its plain name."""
        games = [r for r in build.plain_names(GAMES, GAMES) if r['keep']]
        folder = self.temp / 'read'
        card(folder, games)
        (folder / 'config.bin').write_bytes(b''.join(struct.pack('<4i', 0, r['game'] in names, 0, 0) for r in games))
        return str(folder)


class Find(Cli):
    def test_criterion_1_find_lists_the_visible_matches_with_id_system_category_and_mark(self):
        self.assertEqual(self.rows(self.ok('find', 'contra')), {1: 'Arcade Arcade - Contra', 2: 'NES Naves - Super Contra'})
        self.assertEqual(self.rows(self.ok('find', 'mega man')), {3: 'NES Otros ★ Mega Man 3'})
        self.assertEqual(self.rows(self.ok('find', 'golf')), {6: 'NES Deportes - Golf'})

    def test_it_matches_as_the_console_does_and_by_the_other_name(self):
        for text in ('MEGAMAN', 'mega-man', 'rockman 3', 'ROCKMAN'):
            with self.subTest(text):
                self.assertEqual(list(self.rows(self.ok('find', text))), [3])

    def test_nothing_found_or_nothing_to_search(self):
        for text in ('zelda', 'force', '', '?!'):
            with self.subTest(text):
                self.assertEqual(self.rows(self.refused('find', text)), {})

    def test_saved_changes_are_shown(self):
        self.ok('cat', '1', 'Peleas')
        self.ok('fav', '1')
        self.assertEqual(self.rows(self.ok('find', 'contra'))[1], 'Arcade Peleas ★ Contra')

    def test_without_favs_it_says_whose_marks_it_shows(self):
        self.assertIn('--favs', self.ok('find', 'contra'))

    def test_favs_shows_the_marks_of_the_card_also_of_an_added_game_and_a_saved_change_wins(self):
        folder = self.card_marks('MyGame', 'contra')
        self.ok('unfav', '1')
        self.assertIn('★', self.rows(self.ok('find', 'anadido', '--favs', folder))[7])
        self.assertNotIn('★', self.ok('find', 'mega man', '--favs', folder))
        self.assertNotIn('★', self.ok('find', 'contra', '--favs', folder))

    def test_a_favs_folder_without_a_database_is_an_error_and_not_a_traceback(self):
        self.assertIn('Error', self.refused('find', 'contra', '--favs', str(self.temp / 'no-such-folder')))

    def test_a_saved_change_that_no_longer_fits_is_a_warning(self):
        self.ok('fav', '1')
        self.write_catalog([dict(r, keep=r['id'] != 1) for r in GAMES])
        text = self.ok('find', 'super contra')
        self.assertIn('oculto', text)
        self.assertEqual(list(self.rows(text)), [2])

    def test_criterion_1_the_saved_change_of_another_game_with_that_id_is_not_shown(self):
        self.changes.write_text('{"1": {"game": "other", "fav": true, "cat": "Naves"}}')
        text = self.ok('find', 'contra')
        self.assertEqual(self.rows(text)[1], 'Arcade Arcade - Contra')
        self.assertIn("ahora es 'contra'", text)

    def test_every_command_warns_of_a_saved_change_that_no_longer_fits(self):
        self.changes.write_text('{"99": {"game": "ghost", "fav": true}}')
        for command in (('find', 'golf'), ('fav', '2'), ('unfav', '2'), ('cat', '2', 'Peleas'), ('fav', 'contra'), ('fav', '99')):
            with self.subTest(command):
                self.assertIn("99 'ghost' no está", self.run_cli(*command)[1])

    def test_no_warning_for_the_entry_that_the_command_replaces(self):
        """Deleting it, as the warning asks, would lose the new change."""
        self.changes.write_text('{"1": {"game": "other", "cat": "Naves"}}')
        self.assertNotIn('Aviso', self.ok('fav', '1'))


class Change(Cli):
    def test_criterion_1_more_than_one_match_changes_nothing_and_lists_the_candidates(self):
        for saved_before in (False, True):
            if saved_before:
                self.ok('fav', '6')
            for command in (('fav', 'contra'), ('unfav', 'contra'), ('cat', 'contra', 'Peleas')):
                with self.subTest(command, saved_before=saved_before):
                    self.assertEqual(list(self.rows(self.refused(*command))), [1, 2])

    def test_no_match_changes_nothing(self):
        for command in (('fav', 'zelda'), ('unfav', 'zelda'), ('cat', 'zelda', 'Peleas'), ('fav', ''), ('fav', '?')):
            with self.subTest(command):
                self.refused(*command)

    def test_one_match_is_saved_with_the_catalog_name_of_the_game(self):
        self.assertIn('Super Contra', self.ok('fav', 'supercontra'))
        self.ok('unfav', 'rockman')
        self.ok('cat', 'super contra', "BEAT 'EM UP")
        self.ok('fav', 'anadido')
        self.assertEqual(self.saved(), {'2': {'game': 'scontra', 'fav': True, 'cat': "Beat 'em up"},
                                        '3': {'game': 'mm3', 'fav': False}, '7': {'game': 'My Game', 'fav': True}})

    def test_unfav_is_saved_even_when_the_catalog_has_no_mark(self):
        """The mark may be on the console only."""
        self.ok('unfav', '1')
        self.assertEqual(self.saved(), {'1': {'game': 'contra', 'fav': False}})

    def test_an_id_is_exact_and_a_name_with_the_same_digits_is_pointed_out(self):
        text = self.ok('fav', '1')
        self.assertEqual(list(self.saved()), ['1'])
        self.assertIn(5, self.rows(text), 'the game named "1" has id 5')

    def test_a_hidden_or_unknown_id_is_refused(self):
        for number in ('4', '99'):
            with self.subTest(number):
                self.refused('fav', number)

    def test_criterion_1_a_number_that_is_no_id_is_not_taken_as_a_name(self):
        """'fav 1942' with no such id changes nothing, also when exactly one game has 1942 in its name."""
        self.write_catalog([*GAMES, dict(game(8, 'year'), label='1942')])
        for command in (('fav', '1942'), ('unfav', '1942'), ('cat', '1942', 'Peleas')):
            with self.subTest(command):
                self.assertEqual(list(self.rows(self.refused(*command))), [8])

    def test_criterion_2_a_second_change_of_an_added_game_keeps_the_first_up_to_the_build(self):
        """Its name on the card is not its catalog name."""
        self.ok('cat', '7', 'Peleas')
        self.ok('fav', '7')
        self.assertEqual(self.saved(), {'7': {'game': 'My Game', 'fav': True, 'cat': 'Peleas'}})
        self.assertEqual(self.rows(self.ok('find', 'anadido'))[7], 'NES Peleas ★ Añadido')
        shutil.rmtree(self.game)
        card(self.game, GAMES)
        self.build(self.out, catalog=GAMES, changes=build.read_changes(self.changes))
        db = sqlite3.connect(self.out / 'games4000.db')
        row = db.execute("select game_type, extra_info from tbl_game where game='MyGame'").fetchone()
        db.close()
        self.assertEqual(row, (1, build.FAV))

    def test_an_unknown_category_is_refused_and_the_valid_ones_are_listed(self):
        text = self.refused('cat', '1', 'shooters')
        for name in (*classics.LISTS, 'Otros'):
            self.assertIn(name, text)

    def test_deportes_says_that_a_favourite_is_not_shown_there(self):
        self.assertIn('Deportes', self.ok('fav', 'golf'))
        self.assertIn('mientras sea favorito', self.ok('cat', '1', 'Deportes'))
        self.assertIn('mientras sea favorito', self.ok('find', 'golf'))
        self.assertNotIn('mientras sea favorito', self.ok('fav', '2'))

    def test_the_old_change_of_another_game_with_that_id_is_dropped(self):
        self.changes.write_text('{"1": {"game": "other", "cat": "Naves"}}')
        self.ok('fav', '1')
        self.assertEqual(self.saved(), {'1': {'game': 'contra', 'fav': True}})

    def test_a_damaged_file_is_left_as_it_is(self):
        for text in ('', '[]', '{"1": {"game": "contra", "fav": "false"}}'):
            with self.subTest(text):
                self.changes.write_text(text)
                self.assertIn('changes.json', self.refused('fav', '2'))

    def test_a_cut_write_keeps_the_file_that_was_there(self):
        self.ok('fav', '1')
        before = self.changes.read_bytes()
        with mock.patch.object(pandora.os, 'replace', side_effect=OSError('cut')):
            self.assertEqual(self.run_cli('fav', '2')[0], 1)
        self.assertEqual(self.changes.read_bytes(), before)

    def test_a_second_command_waits_and_no_change_is_lost(self):
        """The second starts when the first has read the file and has not saved it yet."""
        read, second = build.read_changes, []

        def read_then_start_another(path):
            changes = read(path)
            # its own process, so it needs the same patch as Fake: no listed classics in the fake catalog
            code = "import sys,classics,pandora; classics.apply=lambda c: c; sys.exit(pandora.main(['fav','2']))"
            second.append(subprocess.Popen([sys.executable, '-c', code], cwd=ROOT, stdout=subprocess.DEVNULL))
            self.addCleanup(second[0].kill)
            with contextlib.suppress(subprocess.TimeoutExpired):
                second[0].wait(2)       # without a lock it ends here, and the first then saves over its change
            return changes

        with mock.patch.object(build, 'read_changes', read_then_start_another):
            self.ok('fav', '1')
        self.assertEqual(second[0].wait(60), 0)
        self.assertEqual(sorted(self.saved()), ['1', '2'])


class DataFolder(Cli):
    def test_it_needs_pandora_data(self):
        """Without it the changes would be saved inside the repo."""
        del os.environ['PANDORA_DATA']
        self.assertIn('PANDORA_DATA', self.refused('fav', '1'))

    def test_it_never_writes_in_the_original(self):
        shutil.copyfile(self.data / 'catalog.json', self.original / 'empty' / 'catalog.json')
        (self.temp / 'link').symlink_to(self.original / 'empty')
        for folder in (self.original / 'empty', self.temp / 'link'):
            with self.subTest(str(folder)), mock.patch.dict(os.environ, {'PANDORA_DATA': str(folder)}):
                self.assertIn('protegida', self.refused('fav', '1'))


class Survives(Cli):
    """Criterion 2, with the real classics.apply: only its lists are replaced, by ids of the fake catalog."""
    APPLY = staticmethod(classics.apply)

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.data)
        self.source = self.temp / 'named'
        card(self.source, data_folder(self.data))
        lists = {name: (cat, extra, {'Naves': {3: 'x'}, 'Deportes': {15: 'x'}}.get(name, {}))
                 for name, (cat, extra, _) in classics.LISTS.items()}
        for name, value in (('apply', self.APPLY), ('LISTS', lists), ('KNOWN', {}), ('RANK', (3, 15))):
            patch = mock.patch.object(classics, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        run_catalog(self.data, self.source)

    def built(self, *more):
        """game -> (game_type, extra_info, mark), from build.py as the user runs it."""
        shutil.rmtree(self.out, ignore_errors=True)
        argv = [str(ROOT / 'build.py'), str(self.source), str(self.out), str(self.theme), *more]
        self.assert_sandboxed(*argv[1:], self.data)
        with mock.patch.object(sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()):
            runpy.run_path(argv[0], run_name='__main__')
        db = sqlite3.connect(self.out / 'games4000.db')
        rows = db.execute('select game, game_type, extra_info from tbl_game order by id').fetchall()
        db.close()
        marks = [r[1] for r in struct.iter_unpack('<4i', (self.out / 'config.bin').read_bytes())]
        return {name: (*rest, mark) for (name, *rest), mark in zip(rows, marks, strict=True)}

    def test_criterion_2_a_favourite_and_a_category_survive_catalog_py_and_classics_py(self):
        labels = {r['id']: r['label'] for r in json.loads((self.data / 'catalog.json').read_text())}
        for number, name in ((3, 'Naves'), (15, 'Deportes')):      # classics.apply sets them, before any change
            self.assertEqual(self.rows(self.ok('find', labels[number]))[number].split()[1], name)
        before = self.built()
        self.assertEqual((before['g3'], before['g15'], before['g14']), ((3, 0, 0), (5, 3, 0), (5, 0, 0)))
        self.ok('cat', '3', 'Peleas')       # from Naves
        self.ok('cat', '15', 'Otros')       # from Deportes: only extra_info changes
        self.ok('cat', '14', 'Deportes')    # from Otros
        self.ok('fav', '1')
        run_catalog(self.data, self.source)
        after = self.built()
        self.assertEqual(after, {**before, 'g3': (1, 0, 0), 'g15': (5, 0, 0), 'g14': (5, 3, 0), 'g1': (5, build.FAV, 1)})

    def test_a_saved_change_wins_over_the_card_and_a_category_leaves_its_mark_alone(self):
        shown = self.built()
        folder = self.temp / 'read'
        shutil.copytree(self.out, folder)
        (folder / 'config.bin').write_bytes(b''.join(struct.pack('<4i', 0, name in ('g1', 'g3'), 0, 0) for name in shown))
        self.ok('unfav', '1')
        self.ok('cat', '3', 'Peleas')
        self.ok('fav', '15')
        marks = {name for name, (*_, mark) in self.built(str(folder)).items() if mark}
        self.assertEqual(marks, {'g3', 'g15'})

    def test_an_empty_file_of_changes_builds_the_same_as_none(self):
        self.built()
        before = {p.relative_to(self.out): p.read_bytes() for p in self.out.rglob('*') if p.is_file()}
        self.changes.write_text('{}')
        self.built()
        self.assertEqual({p.relative_to(self.out): p.read_bytes() for p in self.out.rglob('*') if p.is_file()}, before)

    def test_a_damaged_file_stops_the_build_before_writing(self):
        self.changes.write_text('{')
        with self.assertRaisesRegex(ValueError, 'changes.json'):
            self.built()
        self.assertFalse(self.out.exists())


class SavedInBuild(Fake):
    def test_a_game_that_is_missing_hidden_or_another_stops_before_writing(self):
        for number, name, why in (('99', 'ghost', 'no está'), ('9', 'mango', 'oculto'), ('5', 'beta', 'alpha')):
            with self.subTest(why):
                self.assert_refused(f'changes.json.*{number} .*{name}.*{why}', self.out, changes={number: {'game': name, 'fav': True}})

    def test_an_added_game_is_changed_by_its_catalog_name(self):
        games = [dict(game(3, 'My Game'), copy=['extra/bravo.bin', 'roms/My Game.zip'])]
        shutil.rmtree(self.game)
        card(self.game, games)
        result = self.build(self.out, catalog=games, changes={'3': {'game': 'My Game', 'fav': True}})
        self.assertEqual(result['favs'], 1)

    def test_the_catalog_given_is_not_changed(self):
        before = json.dumps(CATALOG)
        self.build(self.out, changes={'5': {'game': 'alpha', 'fav': True, 'cat': 'Naves'}})
        self.assertEqual(json.dumps(CATALOG), before)

    def test_only_a_file_of_the_exact_form_is_read(self):
        path = self.temp / 'changes.json'
        self.assertEqual(build.read_changes(path), {})
        good = '{"5": {"game": "alpha", "fav": false, "cat": "Otros"}}'
        path.write_text(good)
        self.assertEqual(build.read_changes(path), json.loads(good))
        for bad in ('', 'null', '[]', '{"5": []}', '{"05": {"game": "a", "fav": true}}', '{"x": {"game": "a", "fav": true}}',
                    '{"5": {"fav": true}}', '{"5": {"game": 5, "fav": true}}', '{"5": {"game": "a"}}',
                    '{"5": {"game": "a", "fav": "false"}}', '{"5": {"game": "a", "fav": 1}}', '{"5": {"game": "a", "cat": "x"}}',
                    '{"5": {"game": "a", "cat": []}}', '{"5": {"game": "a", "fav": true, "more": 1}}',
                    '{"5": {"game": "a", "fav": true}, "5": {"game": "a", "fav": false}}'):
            with self.subTest(bad):
                path.write_text(bad)
                with self.assertRaisesRegex(ValueError, 'changes.json'):
                    build.read_changes(path)
        path.write_bytes(b'\xff')
        with self.assertRaisesRegex(ValueError, 'changes.json'):
            build.read_changes(path)
