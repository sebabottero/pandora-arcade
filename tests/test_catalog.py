"""The NES language rule and the Western names list. Standard library only, fake data folders in temp."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import catalog  # noqa: E402
import repeats  # noqa: E402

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

def record(id, title=None, name='', emu=9, genre='Platform', files=True, **more):
    """A row of identified.json. The game is named after its id."""
    r = dict(id=id, pos=0, game=f'g{id}', suffix='.nes' if emu == 9 else '.zip', emu=emu, extra=0, type=2,
             name=name or title, genre=genre, files=[f'roms/g{id}'] if files else [], **more)
    return dict(r, title=title) if title else r


# main() prints samples of 45 visible and 30 hidden games: these fill them. The first one takes the "recent" mark
FILLER = [record(1000 + i, f'Filler {i} (USA)', files=i < 45) for i in range(75)]
GAMES = [record(1, 'Rockman 3 - Dr. Wily no Saigo! (Japan)'),
         record(2, name='Rockman 3- dr.wily the end o'),
         record(3, 'Ghosts\'n Goblins (USA)'),
         record(4, 'Makaimura (Japan)'),
         record(5, 'Makaimura (Japan) (Pirate)'),
         record(6, name='Makaimura'),
         record(7, 'Argos no Senshi (Japan)'),
         record(8, 'Ys (Japan)', genre='Role-playing (RPG)'),
         record(9, 'Jungle King (Japan)', emu=0, parent='junglek'),
         record(10, 'Jungle Hunt (US)', emu=0, parent='other'),
         record(11, 'Ys (Japan)', emu=7),
         record(12, 'Ys The Vanished Omens (USA)', emu=7),
         record(13, 'Jungle King (Japan)'),
         record(14, 'Jungle Hunt (USA)'),
         record(15, 'Rygar (USA)'),
         record(16, name='Argus vendor copy'),
         record(17, 'Argos no Kyoushi (Japan)')]
NAMES = [(1, 'Rockman 3 - Dr. Wily no Saigo!', 'Mega Man 3', 'mame'),
         (2, 'Rockman 3- dr.wily the end o', 'Mega Man 3', 'hand'),
         (4, 'Makaimura', 'Ghosts\'n Goblins', 'mame'),
         (8, 'Ys', 'Ys The Vanished Omens', 'mame'),
         (9, 'Jungle King', 'Jungle Hunt', 'hand'),
         (16, 'Argus vendor copy', 'Rygar', 'hand'),
         (17, 'Argos no Kyoushi', 'Rygar', 'mame')]


def data_folder(folder, names=NAMES, games=GAMES):
    """identified.json and meta/ in folder. names: the rows of the Western names list, None for no list."""
    (folder / 'meta').mkdir(parents=True)
    records = [dict(r, pos=pos) for pos, r in enumerate(FILLER + games)]
    (folder / 'identified.json').write_text(json.dumps(records))
    (folder / 'meta' / 'nes_nointro.dat').write_text('')
    if names is not None:
        rows = ''.join('\t'.join(map(str, row)) + '\n' for row in names)
        (folder / 'meta' / 'western_names.tsv').write_text('# id, current, Western, source\n' + rows)
    return records


def run_catalog(data, game, **tables):
    """catalog.main() as the command line runs it, without its report. game has config.bin and rcp_roms.
    tables: what repeats.py holds for this run; the real ids are not the fake ones, so they start empty."""
    (game / 'romssfc').mkdir(exist_ok=True)
    with mock.patch.dict(os.environ, {'PANDORA_DATA': str(data)}), contextlib.redirect_stdout(io.StringIO()), \
            contextlib.redirect_stderr(io.StringIO()), \
            mock.patch.multiple(repeats, **{'HIDE': {}, 'SHOW': (), 'STAR': {}, 'UNSTAR': (), **tables}):
        catalog.main(str(game))
    return {r['id']: r for r in json.loads((data / 'catalog.json').read_text())}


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


class WesternNames(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)

    def run_main(self, names=NAMES):
        data, game = self.temp / 'data', self.temp / 'game'
        records = data_folder(data, names)
        game.mkdir()
        (game / 'config.bin').write_bytes(bytes(16 * len(records)))
        (game / 'rcp_roms').write_text('0\n')
        return run_catalog(data, game)

    def test_a_listed_game_shows_only_its_western_name_and_keeps_the_japanese_one(self):
        game = self.run_main()[1]
        self.assertEqual((game['label'], game['keep']), ('Mega Man 3', True))
        # its own name first, then the one of the copy it replaces
        self.assertEqual(game['alt'], ['Rockman 3 - Dr. Wily no Saigo!', 'Rockman 3- dr.wily the end o'])

    def test_a_listed_copy_is_hidden_as_a_duplicate(self):
        copy = self.run_main()[2]
        self.assertEqual((copy['keep'], copy['why']), (False, 'duplicado de Mega Man 3'))

    def test_an_unlisted_game_keeps_its_name(self):
        game = self.run_main()[7]
        self.assertEqual((game['label'], game['keep']), ('Argos no Senshi', True))
        self.assertNotIn('alt', game)

    def test_the_western_game_already_listed_stays_and_collects_the_japanese_names(self):
        games = self.run_main()
        self.assertEqual((games[3]['label'], games[3]['keep'], games[3]['alt']),
                         ('Ghosts\'n Goblins', True, ['Makaimura']))
        self.assertEqual({games[i]['family'] for i in (3, 4, 5, 6)}, {'NES|ghostsngoblins'})
        # the listed one, the pirate with the same clean title and the untitled copy all stay hidden
        self.assertEqual([games[i]['keep'] for i in (4, 5, 6)], [False] * 3)

    def test_a_game_with_the_same_clean_title_but_not_listed_is_not_renamed(self):
        games = self.run_main()
        self.assertEqual([games[i]['label'] for i in (5, 6)], ['Makaimura'] * 2)

    def test_the_language_rule_still_reads_the_original_title(self):
        game = self.run_main()[8]
        self.assertEqual((game['label'], game['keep'], game['why']), ('Ys The Vanished Omens', False, RPG))

    def test_an_arcade_row_only_renames(self):
        games = self.run_main()
        self.assertEqual([games[i]['keep'] for i in (9, 10)], [True, True])
        self.assertEqual(games[9]['alt'], ['Jungle King'])
        self.assertTrue(games[9]['label'].startswith('Jungle'))
        self.assertNotEqual(games[9]['family'], games[10]['family'])

    def test_the_name_of_an_identified_game_comes_before_the_one_of_a_loose_copy(self):
        game = self.run_main()[15]   # the Western copy stays, and the loose one is read before the identified one
        self.assertEqual((game['keep'], game['alt']), (True, ['Argos no Kyoushi', 'Argus vendor copy']))

    def test_a_renamed_nes_name_does_not_merge_games_of_another_system(self):
        games = self.run_main()
        self.assertEqual([games[i]['keep'] for i in (11, 12)], [True, True])
        self.assertEqual([games[i]['family'] for i in (11, 12)], ['PS1|ys', 'PS1|ysthevanishedomens'])

    def test_a_renamed_arcade_name_does_not_merge_nes_games(self):
        games = self.run_main()
        self.assertEqual([games[i]['keep'] for i in (13, 14)], [True, True])
        self.assertEqual([games[i]['family'] for i in (13, 14)], ['NES|jungleking', 'NES|junglehunt'])

    def test_a_missing_list_or_a_row_that_does_not_match_stops_before_writing(self):
        for name, names, message in (
                ('missing', None, 'western_names.tsv'),
                ('unknown', [(999, 'Makaimura', 'Ghosts', 'mame')], 'line 2.*999'),
                ('wrong', [(4, 'Makaimura 2', 'Ghosts', 'mame')], 'line 2.*Makaimura 2.*Makaimura'),
                ('short', [(4, 'Makaimura', 'Ghosts')], 'line 2'),
                ('empty', [(4, 'Makaimura', '', 'mame')], 'line 2'),
                ('twice', [NAMES[0], NAMES[0]], 'line 3')):
            with self.subTest(name):
                self.temp = self.temp / name
                self.temp.mkdir()
                with self.assertRaisesRegex(ValueError, message):
                    self.run_main(names)
                self.assertFalse((self.temp / 'data' / 'catalog.json').exists())
                self.temp = self.temp.parent


class ConfigSize(unittest.TestCase):
    def test_a_config_bin_of_another_size_is_refused_before_writing(self):
        # python -O drops asserts, and this run keeps its own: that case needs a process of its own
        run = 'import sys, pathlib, test_catalog; test_catalog.run_catalog(*map(pathlib.Path, sys.argv[1:]))'
        env = dict(os.environ, PYTHONPATH=os.path.dirname(os.path.abspath(__file__)), PYTHONDONTWRITEBYTECODE='1')
        for flags in ([], ['-O']):
            # one row short, and one row too many: the second one reads fine if nothing checks the size
            for extra in (-1, 1):
                with self.subTest(flags=flags, extra=extra), tempfile.TemporaryDirectory() as temp:
                    data, game = Path(temp) / 'data', Path(temp) / 'game'
                    records = data_folder(data)
                    game.mkdir()
                    (game / 'config.bin').write_bytes(bytes(16 * (len(records) + extra)))
                    (game / 'rcp_roms').write_text('0\n')
                    done = subprocess.run([sys.executable, *flags, '-c', run, str(data), str(game)],
                                          env=env, capture_output=True, text=True)
                    self.assertIn('ValueError: config.bin does not match the DB', done.stderr)
                    self.assertNotEqual(done.returncode, 0)
                    self.assertFalse((data / 'catalog.json').exists())


if __name__ == '__main__':
    unittest.main()
