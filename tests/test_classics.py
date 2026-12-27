"""The classic lists as category buttons (docs/decisions/004): the real lists over a fake catalog, built by build.py."""
import collections
import sqlite3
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


def catalog(favourites=(), extra=0):
    """Every listed game and two that are in no list, all with the extra an earlier build may have left."""
    return [dict(test_build.game(id, f'g{id}', fav=id in favourites), extra=extra)
            for id in (*LISTED, *OTHERS)]


class Classics(test_build.Fake):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(classics, 'apply', REAL)
        patch.start()
        self.addCleanup(patch.stop)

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
                         {(5, 3): 50, (1, 0): 56, (2, 0): 185, (3, 0): 64, (4, 0): 56, (5, 0): 3})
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


if __name__ == '__main__':
    unittest.main()
