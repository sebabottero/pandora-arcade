"""The rule that hides NES games only in Japanese or Chinese. Standard library only, no data files."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import catalog  # noqa: E402

BOARD = 'mahjong, shogi o go en japonés o chino'
RPG = 'RPG en japonés o chino: hay que leer'
STRATEGY = 'estrategia en japonés o chino: hay que leer'
ADVENTURE = 'aventura en japonés o chino: hay que leer'
UNSURE = 'no es seguro que se pueda jugar sin leer'
UNKNOWN = 'sin identificar, parece japonés o chino'
WESTERN = catalog.western_names(['Ice Climber (USA, Europe)', 'Sokoban (World)', 'Famicom Jump (Japan)'])
READING = (('Final Fantasy (Japan)', 'Role-playing (RPG)', RPG), ('Daisenryaku (Japan)', 'Strategy', STRATEGY),
           ('Akira (Japan)', 'Adventure', ADVENTURE))


def rule(title, genre=None, name='', platform='NES', fav=False, mark=''):
    return catalog.language_rule(platform, title, name or title or '', genre, fav, WESTERN, mark)

class LanguageRule(unittest.TestCase):
    def test_board_games_are_hidden(self):
        for title, genre in (('4 Nin Uchi Mahjong (Japan) (Rev 1)', 'Board'),
                             ('Morita Shougi (Japan)', 'Board'),
                             ('Hayauchi Super Igo (Japan)', None),
                             ('Taiwan 16 Maque (Taiwan)', None),
                             ('Chuugoku Janshi Story - Tonfuu (Japan)', 'Board'),
                             ('Zhongguo Xiangqi - Chinese Chese (Asia) (TXC) (Extract)', 'Board'),
                             ('Hidden Chinese Chess - An Qi (Taiwan)', 'Strategy'),
                             ('Mahjong Academy (Taiwan) (Ja)', 'Board'),
                             ('Gambler Jiko Chuushinha (Japan)', 'Strategy'),
                             ('Gambler Jiko Chuushinha 2 (Japan)', None)):
            with self.subTest(title):
                self.assertEqual(rule(title, genre)[0], BOARD)

    def test_games_that_need_reading_are_hidden_even_with_a_western_name(self):
        for title, genre, why in READING:
            with self.subTest(title):
                self.assertEqual(rule(title, genre), (why, '', True))

    def test_games_with_english_stay_visible_without_a_mark(self):
        for title, genre, _ in READING:
            with self.subTest(title):
                self.assertEqual(rule(title.replace('(Japan)', '(Japan) (En)'), genre), ('', '', False))

    def test_a_game_marked_playable_stays_visible_without_a_mark(self):
        for title, genre, _ in READING:
            with self.subTest(title):
                self.assertEqual(rule(title, genre, mark='x'), ('', '', True))

    def test_a_game_marked_unsure_stays_visible_and_doubtful(self):
        for title, genre, _ in READING:
            with self.subTest(title):
                self.assertEqual(rule(title, genre, mark='?'), ('', UNSURE, True))

    def test_other_japanese_games_are_only_flagged_as_asian(self):
        self.assertEqual(rule('Family Jockey (Japan)', 'Sports'), ('', '', True))
        self.assertEqual(rule('Akumajou Densetsu (Japan)', None), ('', '', True))

    def test_western_releases_are_never_hidden_or_doubtful(self):
        for title, genre in (('Tiles of Fate (USA)', 'Board'), ('Dragon Warrior (USA)', 'Role-playing (RPG)'),
                             ('Romance (Japan, USA)', 'Strategy'), ('Solstice (Europe)', 'Adventure'),
                             ('Othello (World)', 'Board')):
            with self.subTest(title):
                self.assertEqual(rule(title, genre), ('', '', False))

    def test_unidentified_games_are_doubtful_unless_the_name_is_western(self):
        self.assertEqual(rule(None, name='Sichuan mahjong'), ('', UNKNOWN, False))
        self.assertEqual(rule(None, name='Ice climber '), ('', '', False))
        self.assertEqual(rule(None, name='Sokoban'), ('', '', False))
        self.assertEqual(rule(None, name='Famicom Jump'), ('', UNKNOWN, False))

    def test_only_nes_is_judged(self):
        self.assertEqual(rule('Dragon Quest (Japan)', 'Role-playing (RPG)', platform='SNES'), ('', '', False))
        self.assertEqual(rule(None, name='maque', platform='Arcade'), ('', '', False))

    def test_a_favourite_is_never_hidden(self):
        self.assertEqual(rule('4 Nin Uchi Mahjong (Japan)', 'Board', fav=True)[0], '')
        self.assertEqual(rule('Final Fantasy (Japan)', 'Role-playing (RPG)', fav=True)[0], '')

    def test_a_board_game_marked_playable_stays_visible(self):
        self.assertEqual(rule('4 Nin Uchi Mahjong (Japan)', 'Board', mark='x'), ('', '', True))


class ReviewFile(unittest.TestCase):
    def test_reads_the_x_and_question_marks_and_skips_the_rest(self):
        text = ('## RPG: 1 visibles\n- [x] Family Mahjong `3296`\n- [ ] Morita Shougi `4136`\n- [?] Willow (NES) `5645`\n'
                '- [X] Akira `2541`\n`[x]` se puede, `[?]` no es seguro `9999`\n')
        self.assertEqual(catalog.marks(text), {3296: 'x', 5645: '?', 2541: 'x'})


if __name__ == '__main__':
    unittest.main()
