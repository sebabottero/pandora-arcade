"""Repeated games (docs/decisions/004): one row per game. Fake data folders for catalog.py, plus checks on the lists."""
import os
import runpy
import sqlite3
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_catalog import data_folder, record, run_catalog   # first: it puts the repo on sys.path
import build
import catalog
import classics
import repeats
import test_build

REAL = classics.apply   # test_build's fixture replaces it with identity

GAMES = [record(1, 'Salamander (USA)'),
         record(2, name='Life Force'),
         record(3, 'Kung Fu (USA)'),
         record(4, 'Strider (USA)', emu=0),
         record(5, 'Strider (USA)'),
         record(6, 'Zero Time (USA)', emu=0),
         record(7, 'Galaxian (USA)', emu=0, parent='g6'),   # wrongly hidden as a copy of 6
         record(8, 'Ys (Japan)', genre='Role-playing (RPG)'),
         record(9, 'Super Mario Bros. 3 (USA)'),
         record(10, name='Super Mario Advance 4: Super Mario Bros. 3')]


def key(id):
    return id, f'g{id}'


class Repeats(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.runs = 0

    def catalog(self, favourites=(), **tables):
        self.runs += 1
        self.data, game = self.temp / f'data{self.runs}', self.temp / f'game{self.runs}'
        records = data_folder(self.data, [], GAMES)
        game.mkdir()
        # config.bin: four numbers per row, the second one is the favourite mark
        (game / 'config.bin').write_bytes(b''.join(
            bytes(4) + int(r['id'] in favourites).to_bytes(4, 'little') + bytes(8) for r in records))
        (game / 'rcp_roms').write_text('0\n')
        return run_catalog(self.data, game, **tables)

    def test_criterion_4_given_repeats_then_one_row_stays_and_is_found_by_the_names_of_the_others(self):
        games = self.catalog(HIDE={key(2): key(1), key(3): key(1)})
        self.assertEqual([(games[i]['keep'], games[i]['why']) for i in (2, 3)],
                         [(False, 'duplicado de Salamander')] * 2)
        # the identified name goes before the factory name of a loose copy
        self.assertEqual((games[1]['keep'], games[1]['label'], games[1]['alt']),
                         (True, 'Salamander', ['Kung Fu', 'Life Force']))

    def test_criterion_4_given_a_name_too_long_for_the_search_key_then_the_kept_game_keeps_its_glued_form(self):
        game = self.catalog(HIDE={key(10): key(9), key(2): key(9)})[9]
        self.assertEqual(game['alt'], ['Life Force'])
        self.assertTrue(build.searchkey(game['label'], game['alt']).startswith('SUPERMARIOBROS3 '))

    def test_criterion_4_given_a_favourite_repeat_then_the_kept_row_is_a_favourite(self):
        games = self.catalog(favourites=(2,), HIDE={key(2): key(1)})
        self.assertEqual((games[1]['fav'], games[1]['keep']), (True, True))

    def test_criterion_4_given_a_moved_or_removed_star_then_only_the_new_row_has_it(self):
        games = self.catalog(favourites=(1, 3), STAR={key(1): key(4)}, UNSTAR=(key(3),), HIDE={key(3): key(5)})
        self.assertEqual([games[i]['fav'] for i in (1, 3, 4, 5)], [False, False, True, False])

    def test_criterion_5_given_a_wrongly_hidden_game_then_it_is_shown_and_the_other_is_hidden(self):
        self.assertFalse(self.catalog()[7]['keep'], 'the fake data starts with it hidden')
        games = self.catalog(SHOW=(key(7),), HIDE={key(6): key(7)})
        self.assertEqual([(games[i]['keep'], games[i]['why']) for i in (6, 7)],
                         [(False, 'duplicado de Galaxian'), (True, '')])

    def test_criterion_5_given_two_games_with_one_title_that_are_not_listed_then_both_stay(self):
        games = self.catalog(HIDE={key(2): key(1)})
        self.assertEqual([(games[i]['keep'], games[i]['label']) for i in (4, 5)],
                         [(True, 'Strider'), (True, 'Strider (NES)')])

    def test_repeats_are_applied_before_equal_names_are_told_apart(self):
        games = self.catalog(HIDE={key(4): key(5)})
        self.assertEqual((games[5]['label'], games[4]['why']), ('Strider', 'duplicado de Strider'))
        self.assertNotIn('alt', games[5])

    def test_given_no_review_file_on_the_command_line_then_it_stops_with_the_usage(self):
        script = str(Path(catalog.__file__))
        with mock.patch.dict(os.environ, {'PANDORA_DATA': str(self.temp)}), \
                mock.patch.object(sys, 'argv', [script, str(self.temp)]), \
                self.assertRaisesRegex(SystemExit, 'REVIEW.md'):
            runpy.run_path(script, run_name='__main__')
        self.assertEqual(list(self.temp.iterdir()), [])

    def test_criterion_5_given_a_table_that_does_not_fit_the_catalog_then_it_stops_before_writing(self):
        for name, tables, message in (
                ('unknown id', dict(HIDE={(999, 'g999'): key(1)}), '999'),
                ('unknown kept id', dict(HIDE={key(2): (999, 'g999')}), '999'),
                ('another set', dict(HIDE={(2, 'other'): key(1)}), "2.*other"),
                ('another kept set', dict(HIDE={key(2): (1, 'other')}), "1.*other"),
                ('show', dict(SHOW=((7, 'other'),)), "7.*other"),
                ('star', dict(STAR={key(1): (999, 'g999')}), '999'),
                ('unstar', dict(UNSTAR=((999, 'g999'),)), '999'),
                ('chain', dict(HIDE={key(2): key(1), key(1): key(3)}), 'chain.*1'),
                ('kept row hidden', dict(HIDE={key(6): key(7)}), 'not visible.*7'),
                ('kept row hidden by the language rule', dict(HIDE={key(2): key(8)}), 'not visible.*8'),
                ('star on a hidden row', dict(STAR={key(1): key(7)}), 'not visible.*7')):
            with self.subTest(name):
                with self.assertRaisesRegex(ValueError, message):
                    self.catalog(**tables)
                self.assertFalse((self.data / 'catalog.json').exists())

    def test_criterion_4_given_a_4_player_row_is_hidden_then_the_kept_game_does_not_take_its_4p_name(self):
        games = [record(1, 'Dinosaurs (World)', emu=0, parent='g1'),
                 dict(record(2, 'Dinosaurs (World)', emu=0, parent='g1'), game='g1p4', extra=3)]
        data, game = self.temp / 'data4p', self.temp / 'game4p'
        records = data_folder(data, [], games)
        game.mkdir()
        (game / 'config.bin').write_bytes(bytes(16 * len(records)))
        (game / 'rcp_roms').write_text('0\n')
        self.assertEqual(run_catalog(data, game)[2]['label'], 'Dinosaurs (4P)', 'the fake data has a 4P row')
        kept, hidden = map(run_catalog(data, game, HIDE={(2, 'g1p4'): key(1)}).get, (1, 2))
        self.assertEqual((kept['keep'], kept['label'], hidden['keep']), (True, 'Dinosaurs', False))
        self.assertNotIn('alt', kept)


class Built(test_build.Fake):
    """catalog.py with fake tables and lists, then build.py over a fake card: what the console gets."""
    TABLES = dict(HIDE={key(2): key(1), key(6): key(7), key(3): key(5)}, SHOW=(key(7),),
                  STAR={key(4): key(5)}, UNSTAR=(key(3),))
    LISTS = {'Naves': (3, 0, {1: 'Salamander', 7: 'Galaxian'}), "Beat 'em up": (4, 0, {5: 'Strider'}),
             'Deportes': (5, 3, {9: 'Super Mario Bros. 3'})}

    def setUp(self):
        super().setUp()
        for patch in (mock.patch.object(classics, 'apply', REAL),
                      mock.patch.multiple(classics, LISTS=self.LISTS, KNOWN={}, RANK=(1, 7, 5, 9))):
            patch.start()
            self.addCleanup(patch.stop)
        records = data_folder(self.temp / 'data', [], GAMES)
        self.named = self.temp / 'named'
        test_build.card(self.named, records)
        # factory favourites: a copy (2), a star that moves (4) and one that goes away (3)
        (self.named / 'config.bin').write_bytes(b''.join(
            bytes(4) + int(r['id'] in (2, 3, 4)).to_bytes(4, 'little') + bytes(8) for r in records))
        self.catalog = list(run_catalog(self.temp / 'data', self.named, **self.TABLES).values())

    def test_criterion_4_given_repeats_when_built_then_hidden_rows_are_out_and_favourites_and_buttons_are_right(self):
        self.build(self.out, game=self.named, catalog=self.catalog)
        db = sqlite3.connect(self.out / 'games4000.db')
        rows = db.execute('select game, game_type, extra_info from tbl_game order by id').fetchall()
        keys = dict(db.execute('select g.game, n.idx from tbl_game g join tbl_en n on n.id = g.id'))
        db.close()
        marks = {name: (kind, extra) for name, kind, extra in rows}
        self.assertEqual(set(marks) & {'g2', 'g3', 'g6'}, set())
        self.assertEqual([marks[name] for name in ('g1', 'g4', 'g5', 'g7', 'g9', 'g10')],
                         [(3, build.FAV),   # the favourite copy's star, on the kept row and its button
                          (5, 0),           # the star moved away
                          (4, build.FAV),   # and here
                          (3, 0),           # shown again
                          (5, 3), (5, 0)])
        records = struct.iter_unpack('<4i', (self.out / 'config.bin').read_bytes())
        self.assertEqual({name for (name, *_), record_ in zip(rows, records, strict=True) if record_[1]}, {'g1', 'g5'})
        self.assertIn('LIFE FORCE', keys['g1'])

    def test_criterion_5_given_a_listed_game_hidden_as_a_repeat_then_the_build_stops_before_writing(self):
        lists = {'Naves': (3, 0, {2: 'Life Force'})}
        with mock.patch.multiple(classics, LISTS=lists, RANK=(2,)):
            self.assert_refused('2 Life Force', self.out, game=self.named, catalog=self.catalog)


class Tables(unittest.TestCase):
    """The real lists of repeats.py: the choices the owner made."""
    HIDDEN = {id: kept for (id, _), (kept, _) in repeats.HIDE.items()}

    def test_criterion_4_given_the_owner_s_answers_then_the_star_and_the_kept_rows_are_the_chosen_ones(self):
        self.assertEqual(len(repeats.HIDE), 529, 'a row hidden twice would drop one of the two')
        self.assertEqual(repeats.STAR, {(42, 'doubledp'): (459, 'ddragon')})
        self.assertEqual([id for id, _ in repeats.UNSTAR], [5563])
        # Resident evil, Wonder Boy [wboy2], Wonder Boy Deluxe
        self.assertEqual([self.HIDDEN[id] for id in (5563, 601, 602)], [2090, 542, 542])

    def test_criterion_5_given_different_games_with_similar_names_then_neither_is_hidden_as_the_other(self):
        self.assertIn(459, [id for id, _ in repeats.SHOW])
        self.assertIn(1988, [id for id, _ in repeats.SHOW])
        self.assertEqual(self.HIDDEN[1439], 1988)   # Zero Time is a version of Galaxian
        # Contra, Super Contra, the NES Strider, Willow, Punisher, Battletoads and Hook beside the arcade ones
        self.assertEqual({557, 558, 2036, 2985, 4362, 5645, 4835, 3067} & set(self.HIDDEN), set())

    def test_criterion_5_given_a_nes_copy_of_bubble_bobble_2_then_it_is_not_hidden_as_puzzle_bobble(self):
        self.assertEqual(self.HIDDEN[5411], 2929)

    def test_criterion_4_given_the_copies_found_by_the_review_then_each_is_hidden_under_its_game(self):
        # Super Contra, Tetris, After Burner, Castlevania II, Field Combat, Demon Sword (two copies)
        for copy, kept in ((4725, 558), (4924, 1428), (4786, 3637), (4545, 4896), (3255, 1011), (5189, 2587),
                           (4890, 2587)):
            with self.subTest(copy):
                self.assertEqual(self.HIDDEN.get(copy), kept)

    def test_criterion_4_given_the_4_player_rows_then_the_19_of_them_are_hidden(self):
        self.assertEqual(sum(game.endswith('p4') for _, game in repeats.HIDE), 19)

    def test_criterion_5_given_the_real_tables_then_no_row_that_stays_is_also_hidden(self):
        hidden = {id for id, _ in repeats.HIDE}
        stays = {id for id, _ in (*repeats.HIDE.values(), *repeats.SHOW, *repeats.STAR.values())}
        self.assertEqual(stays & hidden, set())


if __name__ == '__main__':
    unittest.main()
