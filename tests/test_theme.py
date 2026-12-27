"""Menu theme rules learnt on the console: .aus pixels are RGB(A), and a favourite's mark replaces its number.

Standard library only: PIL is a mock, and the card is a tiny fake in a temp folder.
"""
import json
import os
import runpy
import sqlite3
import struct
import sys
import tempfile
import types
import unittest
import zlib
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent


def run_preview(tmp):
    """Run preview.py on two games, the last a favourite far down the list. Returns the PIL mock."""
    theme = tmp / 'dx.en.1280x720'
    (theme / 'aus').mkdir(parents=True)
    (tmp / 'key.bin').write_bytes(b'k' * 936)
    aus = b'\0' * 8 + struct.pack('<5I', 1, 1, 4, 4, 0) + zlib.compress(b'\0' * 4)
    for name in ('icon_fav', 'icon'):
        (theme / 'aus' / f'{name}.aus').write_bytes(aus)
    font = dict(path='res/f.ttf', size=1, r=0, g=0, b=0)
    fonts = {f'{k}_{s}': font for k in ('id', 'name') for s in ('select', 'unselect')}
    (theme / 'info.json').write_text(json.dumps({'graphics': {'fonts': fonts}}))
    games = dict(type='gamelist_dx', widgets=[], id_x=0, id_y=0, name_x=0, name_y=0, type_icon_x=0, type_icon_y=0,
                 fight_select_path='res/aus/icon.aus', fight_unselect_path='res/aus/icon.aus')
    for screen in ('main_menu', 'main_class_menu'):
        (theme / f'{screen}_screen_info.json').write_text(json.dumps({'widgets': [games]}))
    db = sqlite3.connect(tmp / 'games4000.db')
    db.executescript("create table tbl_game(id integer, game_type integer, extra_info integer, game text);"
                     "create table tbl_en(id integer, name text, idx text);"
                     "insert into tbl_game values(30,1,5,'a'),(2,1,0,'b');"
                     "insert into tbl_en values(30,'Favourite','X'),(2,'Other','X');")
    db.commit()
    db.close()
    pil = types.ModuleType('PIL')
    pil.Image, pil.ImageDraw, pil.ImageFont = mock.MagicMock(), mock.MagicMock(), mock.MagicMock()
    with mock.patch.dict(sys.modules, {'PIL': pil}), mock.patch.dict(os.environ, {'PANDORA_DATA': str(tmp)}), \
            mock.patch.object(sys, 'argv', ['preview.py', str(tmp), str(tmp / 'out'), 'X']), mock.patch('builtins.print'):
        runpy.run_path(str(ROOT / 'preview.py'))
    return pil


class Preview(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.pil = run_preview(Path(folder.name))

    def test_no_number_under_a_favourite_mark(self):
        texts = [call.args[1] for call in self.pil.ImageDraw.Draw.return_value.text.call_args_list]
        self.assertIn('Favourite', texts)
        self.assertIn('2', texts)
        self.assertNotIn('30', texts)
        self.assertLess(texts.index('Favourite'), texts.index('Other'), 'the console lists the favourites first')

    def test_aus_pixels_are_read_as_rgb(self):
        modes = {call.args[4] for call in self.pil.Image.frombuffer.call_args_list}
        self.assertEqual(modes, {'RGBA'})


class Theme(unittest.TestCase):
    """Source checks: theme.py needs the real card art to run."""
    source = (ROOT / 'theme.py').read_text()

    def test_aus_pixels_are_read_and_written_as_rgb(self):
        self.assertNotIn('BGR', self.source)

    def test_the_favourite_mark_is_a_full_size_star(self):
        self.assertIn('fav.alpha_composite(star(30,BG),(1,0)); fav.alpha_composite(star(22,YELLOW),(5,4))', self.source)


if __name__ == '__main__':
    unittest.main()
