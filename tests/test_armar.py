"""The script that fills the prototypes. Standard library only: it runs on a copy of prototipo/ in a temp folder."""
import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

PROTOTYPES = Path(__file__).resolve().parent.parent / 'prototipo'


def game(label, fav=False, keep=True, why=''):
    return {'label': label, 'platform': 'NES', 'cat': 2, 'fav': fav, 'keep': keep, 'why': why, 'asian': True, 'doubt': ''}


class Armar(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        # the worst case: the data folder is the one that holds the templates, as when PANDORA_DATA is not set
        self.data = Path(temp.name)
        shutil.copytree(PROTOTYPES, self.data / 'prototipo', ignore=shutil.ignore_patterns('__pycache__', 'frames'))
        spec = importlib.util.spec_from_file_location('armar_copy', self.data / 'prototipo' / 'armar.py')
        self.armar = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.armar)
        self.armar.DATA = self.data

    def templates(self):
        return {name: (self.data / 'prototipo' / name).read_bytes() for name in ('plantilla.html', 'batocera.html')}

    def manager_games(self, catalog):
        self.armar.manager(catalog)
        page = (self.data / 'prototipo' / 'gestor.html').read_text(encoding='utf8')
        return page, json.loads(page.split('const D=')[1].split(',C={')[0])

    def test_filling_never_overwrites_a_template(self):
        before = self.templates()
        for template in before:
            self.armar.fill(template, [])
        self.assertEqual(self.templates(), before)

    def test_only_games_the_language_rule_hid_are_flagged(self):
        _, games = self.manager_games([game('Hidden', keep=False, why='RPG en japonés o chino: hay que leer'),
                                       game('Twin', keep=False, why='duplicado de Hidden'), game('Kept')])
        self.assertEqual({g['n']: g['r'] for g in games}, {'Hidden': True, 'Twin': False, 'Kept': False})

    def test_favourites_go_first_then_by_name_ignoring_case(self):
        _, games = self.manager_games([game('beta'), game('Alpha'), game('zeta', fav=True), game('Gamma')])
        self.assertEqual([g['n'] for g in games], ['zeta', 'Alpha', 'beta', 'Gamma'])

    def test_a_game_name_cannot_close_the_script_tag(self):
        name = 'Bad </script><b>name'
        page, games = self.manager_games([game(name)])
        self.assertNotIn(name, page)
        self.assertEqual(games[0]['n'], name)


if __name__ == '__main__':
    unittest.main()
