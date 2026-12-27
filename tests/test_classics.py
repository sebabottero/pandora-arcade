"""The classic lists as category buttons (docs/decisions/004) and their popularity order (005): the real tables over a
fake catalog, built by build.py."""
import collections
import sqlite3
import struct
import unittest
from unittest import mock

import test_build   # first: it puts the repo on sys.path
import build
import classics
import repeats

REAL = classics.apply   # test_build's fixture replaces it with identity
LISTED = {id: name for _, _, games in classics.LISTS.values() for id, name in games.items()}
OTHERS = (900001, 900002)
BUTTONS = {'Arcade': (2, 0), 'Naves': (3, 0), 'Peleas': (1, 0), "Beat 'em up": (4, 0), 'Deportes': (5, 3)}
# classics the owner named or approved: each must stay under its button
AGREED = {'Arcade': (356, 358, 360, 362, 364, 366, 368,   # the seven favourite Metal Slug
                     557, 558, 2144, 2484, 412,   # Contra, Super Contra, Commando, Ghosts'n and Ghouls'n
                     1655, 28895, 2852, 4893, 1553, 1731),   # Mario, Mega Man 2, Castlevania, Pac-Man, Donkey Kong
          'Naves': (3048, 1988, 2651, 787, 3130, 721),   # Space Invaders, Galaxian, Galaga, 1941, Gradius, R-Type
          'Peleas': (139, 188, 11441, 42),   # Street Fighter II, Mortal Kombat, Tekken 3, Double Dragon (Neo Geo)
          "Beat 'em up": (392, 611, 459, 2036),   # Final Fight, Golden Axe, Double Dragon, arcade Battletoads
          'Deportes': (2099, 2010)}   # Out Run, NBA Jam
# page 1 of each button as the owner approved it: (id, series), most popular first
PAGE1 = {
    'Arcade': ((1553, 'Pac-Man'), (356, 'Metal Slug'), (542, 'Wonder Boy'), (1510, 'Snow Bros.'), (1428, 'Tetris'),
               (28895, 'Mario'), (1514, 'Bubble Bobble'), (1457, 'Pang'), (2484, "Ghosts'n Goblins"), (557, 'Contra')),
    'Naves': ((788, '1942'), (3048, 'Space Invaders'), (2651, 'Galaga'), (721, 'R-Type'), (3637, 'After Burner'),
              (731, 'U.N. Squadron'), (775, 'Raiden'), (3130, 'Gradius'), (861, 'Moon Cresta'), (780, 'Strikers 1945')),
    'Peleas': ((139, 'Street Fighter'), (1, 'The King of Fighters'), (188, 'Mortal Kombat'), (11441, 'Tekken'),
               (165, 'Fatal Fury'), (99, 'Marvel'), (187, 'Dragon Ball Z'), (158, 'Samurai Shodown'),
               (162, 'Art of Fighting'), (2427, 'Virtua Fighter')),
    "Beat 'em up": ((381, 'Cadillacs and Dinosaurs'), (392, 'Final Fight'), (459, 'Double Dragon'), (611, 'Golden Axe'),
                    (610, 'The Simpsons'), (499, 'Turtles'), (395, 'Captain Commando'), (391, 'The Punisher'),
                    (483, 'Altered Beast'), (2485, 'Kung-Fu Master')),
    'Deportes': ((2099, 'Out Run'), (4214, 'Excitebike'), (1295, 'Super Sidekicks'), (1675, 'Super Sprint'),
                 (1310, 'Street Hoop'), (1306, "Tecmo World Cup '90"), (589, 'Road Fighter'), (1889, 'Pole Position'),
                 (1328, 'Track & Field'), (2010, 'NBA Jam'))}
# pages 1 and 2 of the main list and page 1 of Otros as approved: the order across buttons, not taken from RANK
MAIN_TOP = (1553, 139, 381, 356, 542, 1, 1510, 1428, 28895, 392, 788, 459, 1514, 188, 3048, 1457, 611, 2484, 2099, 610)
OTROS_PAGE1 = (2099, 4214, 1295, 1675, 1310, 8, 2136, 1306, 589, 1889)
# games with no rank, in catalog order; their catalog, id and A-Z orders all differ
UNRANKED = {900003: 'Berry', 900001: 'Cherry', 900002: 'The Apple'}
UNRANKED_AZ = [900002, 900003, 900001]


def catalog(favourites=(), extra=0):
    """Every listed and known game and two that are neither, all with the extra an earlier build may have left."""
    return [dict(test_build.game(id, f'g{id}', fav=id in favourites), extra=extra)
            for id in (*LISTED, *classics.KNOWN, *OTHERS)]


class Real(test_build.Fake):
    """The fake card of test_build, with the real classics.apply."""
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(classics, 'apply', REAL)
        patch.start()
        self.addCleanup(patch.stop)


class Classics(Real):
    def built(self, games):
        """Catalog id -> (game_type, extra_info) in the database that build.py writes."""
        card = self.temp / 'listed'
        test_build.card(card, games)
        self.build(self.out, game=card, catalog=games)
        db = sqlite3.connect(self.out / 'games4000.db')
        rows = db.execute('select game, game_type, extra_info from tbl_game').fetchall()
        db.close()
        return {int(game[1:]): (kind, extra) for game, kind, extra in rows}

    def test_criterion_1_given_the_lists_when_built_then_each_button_has_its_games_and_the_rest_are_in_otros(self):
        games = catalog(extra=3) + [dict(test_build.game(900003, 'g900003'), extra=4)]
        marks = self.built(games)
        self.assertEqual(list(classics.LISTS), list(BUTTONS))
        self.assertEqual(len(LISTED), 411, 'an id in two lists')
        self.assertEqual(collections.Counter(marks.values()),
                         {(5, 3): 50, (1, 0): 56, (2, 0): 185, (3, 0): 64, (4, 0): 56, (5, 0): 3 + len(classics.KNOWN)})
        # Out Run, Street Fighter II, Ms. Pac-Man, Space Invaders, Final Fight
        self.assertEqual([marks[id] for id in (2099, 139, 1537, 3048, 392)], [(5, 3), (1, 0), (2, 0), (3, 0), (4, 0)])
        self.assertEqual({marks[id] for id in (*OTHERS, 900003)}, {(5, 0)})

    def test_criterion_2_given_favourites_then_they_keep_favoritos_and_take_the_category(self):
        # Pac-Man, Out Run (Deportes: Favoritos wins over its mark) and one of no list
        marks = self.built(catalog(favourites=(1553, 2099, 900001)))
        self.assertEqual([marks[id] for id in (1553, 2099, 900001)],
                         [(2, build.FAV), (5, build.FAV), (5, build.FAV)])

    def test_criterion_3_given_a_listed_game_missing_or_hidden_then_it_stops_with_id_and_name_before_writing(self):
        missing = [r for r in catalog() if r['id'] != 392]
        hidden = [dict(r, keep=r['id'] != 2099) for r in catalog()]
        for games, message in ((missing, '392 Final Fight'), (hidden, '2099 Out Run')):
            with self.subTest(message):
                self.assert_refused(message, self.out, catalog=games)

    def test_criterion_3_given_the_agreed_classics_then_each_is_under_its_button_and_none_is_hidden_as_a_repeat(self):
        for button, ids in AGREED.items():
            with self.subTest(button):
                self.assertEqual(set(ids) - set(classics.LISTS[button][2]), set())
        self.assertEqual(set(LISTED) & {id for id, _ in repeats.HIDE}, set())

    def test_the_catalog_given_is_left_as_it_was(self):
        games = catalog(extra=4)
        classics.apply(games)
        self.assertEqual(games, catalog(extra=4))


class Popularity(Real):
    """The criteria of the popularity order (005)."""
    def games(self, **kwargs):
        unranked = [dict(test_build.game(id, f'g{id}', fav=id in kwargs.get('favourites', ())), label=label)
                    for id, label in UNRANKED.items()]
        return unranked + [r for r in catalog(**kwargs) if r['id'] not in OTHERS]

    def card(self, games):
        """A card whose database holds these games under the ids build.py asks for."""
        folder = self.temp / 'ranked'
        test_build.card(folder, games)
        return folder

    def rows(self, games):
        """(catalog id, game_type, extra_info) of the database build.py writes, by row id."""
        self.build(self.out, game=self.card(games), catalog=games)
        db = sqlite3.connect(self.out / 'games4000.db')
        rows = db.execute('select game, game_type, extra_info from tbl_game order by id').fetchall()
        db.close()
        return [(int(game[1:]), kind, extra) for game, kind, extra in rows]

    def test_order_1_each_button_lists_its_games_by_popularity(self):
        rows = self.rows(self.games())
        for button, (kind, extra) in BUTTONS.items():
            with self.subTest(button):
                ids = [id for id, *mark in rows if mark == [kind, extra]]
                self.assertEqual(ids, [id for id in classics.RANK if id in classics.LISTS[button][2]])
                self.assertEqual(ids[:10], [id for id, _ in PAGE1[button]])

    def test_order_2_page_1_of_each_button_has_ten_different_series(self):
        for button, page in PAGE1.items():
            with self.subTest(button):
                self.assertEqual(len({series for _, series in page}), 10)

    def test_order_3_otros_lists_the_known_games_and_deportes_first_then_the_rest_a_to_z(self):
        rows = self.rows(self.games())
        sports = classics.LISTS['Deportes'][2]
        self.assertEqual([id for id, kind, _ in rows if kind == classics.OTHERS],
                         [id for id in classics.RANK if id in classics.KNOWN or id in sports] + UNRANKED_AZ)

    def test_order_4_the_main_list_is_the_ranking_across_buttons_then_the_rest_a_to_z(self):
        ids = [id for id, _, _ in self.rows(self.games())]
        self.assertEqual(ids, [*classics.RANK, *UNRANKED_AZ])
        self.assertEqual(len(classics.RANK), 511)

    def test_order_3_and_4_page_1_of_otros_and_of_the_main_list_are_the_approved_ones_across_buttons(self):
        rows = self.rows(self.games())
        self.assertEqual(tuple(id for id, _, _ in rows[:len(MAIN_TOP)]), MAIN_TOP)
        self.assertEqual(tuple([id for id, kind, _ in rows if kind == classics.OTHERS][:10]), OTROS_PAGE1)

    def test_order_5_given_a_ranking_that_does_not_fit_then_it_stops_with_id_and_name_before_writing(self):
        self.assertEqual(len(classics.KNOWN), 100, 'an id written twice would drop one of the two')
        games, rank, known = self.games(), classics.RANK, classics.KNOWN
        card = self.card(games)
        for name, message, given, tables in (
                ('missing', 'ocultos.*RANK: 8 The King of Fighters 2002', [r for r in games if r['id'] != 8], {}),
                ('hidden', 'ocultos.*RANK: 2136 Tehkan World Cup', [dict(r, keep=r['id'] != 2136) for r in games], {}),
                ('ranked twice', 'repetidos.*1553 Pac-Man', games, dict(RANK=(*rank, 1553))),
                ('listed, no rank', 'sin puesto.*1553 Pac-Man', games, dict(RANK=tuple(i for i in rank if i != 1553))),
                ('known, no rank', 'sin puesto.*8 The King of Fighters 2002', games,
                 dict(RANK=tuple(i for i in rank if i != 8))),
                ('in neither table', 'ninguna.*900001 Cherry', games, dict(RANK=(*rank, 900001))),
                ('in both tables', 'también en KNOWN: 1553 Pac-Man', games, dict(KNOWN={**known, 1553: 'Pac-Man'}))):
            with self.subTest(name), mock.patch.multiple(classics, **{'RANK': rank, **tables}):
                self.assert_refused(message, self.temp / f'out {name}', game=card, catalog=given)

    def test_order_6_given_a_ranked_favourite_and_recents_then_each_stays_on_its_game(self):
        games = self.games(favourites=(1553, 8, 900001))
        recents = {139: 0, 900002: 1, 2136: 2}
        games = [dict(r, recent=recents[r['id']]) if r['id'] in recents else r for r in games]
        ids = [id for id, _, _ in self.rows(games)]
        self.assertEqual((ids[0], len(ids)), (1553, len(games)))
        self.assertEqual(ids, [*classics.RANK, *UNRANKED_AZ], 'a favourite takes its place, not the top')
        records = dict(zip(ids, struct.iter_unpack('<4i', (self.out / 'config.bin').read_bytes()), strict=True))
        self.assertEqual({id for id, record in records.items() if record[1]}, {1553, 8, 900001})
        self.assertEqual({id: record[2:] for id, record in records.items()}, {id: (id, id + 1) for id in ids})
        self.assertEqual([ids[int(row)] for row in (self.out / 'rcp_roms').read_text().split()], list(recents))


if __name__ == '__main__':
    unittest.main()
