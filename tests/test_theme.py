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
sys.path.insert(0, str(ROOT))   # theme.py imports build.py


def run_preview(tmp, out=None, pil=None):
    """Run preview.py on two games, the last a favourite far down the list. Returns the PIL mock."""
    game = tmp / 'GAME'
    theme = game / 'dx.en.1280x720'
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
    db = sqlite3.connect(game / 'games4000.db')
    db.executescript("create table tbl_game(id integer, game_type integer, extra_info integer, game text);"
                     "create table tbl_en(id integer, name text, idx text);"
                     "insert into tbl_game values(30,1,5,'a'),(2,1,0,'b');"
                     "insert into tbl_en values(30,'Favourite','X'),(2,'Other','X');")
    db.commit()
    db.close()
    pil = pil or types.ModuleType('PIL')
    pil.Image, pil.ImageDraw, pil.ImageFont = mock.MagicMock(), mock.MagicMock(), mock.MagicMock()
    env = {'PANDORA_DATA': str(tmp), 'HOME': str(tmp / 'home')}
    with mock.patch.dict(sys.modules, {'PIL': pil}), mock.patch.dict(os.environ, env), \
            mock.patch.object(sys, 'argv', ['preview.py', str(game), str(out or tmp / 'out'), 'X']), mock.patch('builtins.print'):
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


def written(pil):
    """The paths preview.py asked PIL to write."""
    return [call.args[0] for call in pil.Image.new.return_value.convert.return_value.save.call_args_list]


class PreviewOutput(unittest.TestCase):
    """OUT is a prefix: preview.py writes OUT_lista.png, OUT_menu.png and OUT_buscar.png."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.original = self.tmp / 'home' / 'Documents' / 'Pandora'
        self.original.mkdir(parents=True)

    def case(self, name):
        """A new data folder whose fake HOME holds the fake original."""
        tmp = self.tmp / name
        tmp.mkdir()
        (tmp / 'home').symlink_to(self.tmp / 'home')
        return tmp

    def test_an_output_inside_the_original_or_game_stops_before_writing(self):
        (self.tmp / 'link').symlink_to(self.original)
        (self.tmp / 'menu_menu.png').symlink_to(self.original / 'art.png')   # one of the three files, not the prefix
        for name, out, message in (('direct', self.original / 'p', 'protegida.*Documents/Pandora'),
                                   ('folder-link', self.tmp / 'link' / 'p', 'protegida.*Documents/Pandora'),
                                   ('slash', f'{self.original}/', 'protegida.*Documents/Pandora'),
                                   ('file-link', self.tmp / 'menu', 'protegida.*Documents/Pandora'),
                                   ('game', self.tmp / 'game' / 'GAME' / 'p', 'protegida.*GAME')):
            with self.subTest(name):
                pil = types.ModuleType('PIL')
                with self.assertRaisesRegex(ValueError, message):
                    run_preview(self.case(name), out, pil)
                self.assertEqual(written(pil), [])
                self.assertEqual(list(self.original.iterdir()), [])

    def test_a_used_prefix_works_again_and_writes_the_checked_paths(self):
        folder = self.tmp / 'shots'
        folder.mkdir()
        (self.tmp / 'link').symlink_to(folder)
        names = ('_lista.png', '_menu.png', '_buscar.png')
        for case, out, start in (('plain', folder / 'p', 'p'), ('through-link', self.tmp / 'link' / 'p', 'p'),
                                 ('slash', f'{folder}/', '')):   # "dir/" writes inside dir
            with self.subTest(case):
                for name in names:
                    (folder / (start + name)).write_bytes(b'from the last run')
                pil = run_preview(self.case(case), out)
                self.assertEqual(written(pil), [str(folder / (start + name)) for name in names])


class Theme(unittest.TestCase):
    """Source checks: theme.py needs the real card art to run."""
    source = (ROOT / 'theme.py').read_text()

    def test_aus_pixels_are_read_and_written_as_rgb(self):
        self.assertNotIn('BGR', self.source)

    def test_the_favourite_mark_is_a_full_size_star(self):
        self.assertIn('fav.alpha_composite(star(30,BG),(1,0)); fav.alpha_composite(star(22,YELLOW),(5,4))', self.source)


BG, YELLOW = (11, 14, 26), (255, 206, 31)
# button -> game type of its row icons, label, colour, drawing
BUTTONS = {'class_3p4p': (None, 'Deportes', (167, 139, 250), 'trophy'),
           'class_type_fight': ('fight', 'Peleas', (255, 107, 74), 'martial_arts_uniform'),
           'class_type_pass': ('pass', 'Arcade', (74, 222, 128), 'joystick'),
           'class_type_shoot': ('shoot', 'Naves', (56, 189, 248), 'rocket'),
           'class_type_sport': ('sport', "Beat 'em up", (244, 114, 182), 'boxing_glove'),
           'class_type_puzzle': ('puzzle', 'Otros', (214, 220, 235), 'package')}


class Picture:
    """Stands for a PIL image and remembers what was drawn into it; its bytes are that record."""
    def __init__(self, size=(64, 64), mode='RGBA', marks=(), color=None):
        self.size, self.mode, self.marks, self.color = tuple(size), mode, set(marks), color
        self.width, self.height = self.size

    def copy(self, *_):
        return Picture(self.size, self.mode, self.marks)

    getchannel = point = copy

    def convert(self, mode):
        return Picture(self.size, mode, self.marks)

    def resize(self, size, *_):
        return Picture(size, self.mode, self.marks)

    def crop(self, box):
        return Picture((box[2] - box[0], box[3] - box[1]), self.mode, self.marks)

    def split(self):
        return [self.copy()] * 3

    def alpha_composite(self, other, *_):
        self.marks |= other.marks

    paste = alpha_composite

    def putalpha(self, mask):
        """A colour painted through a drawing: ('ink', colour, drawing)."""
        self.marks |= mask.marks | {('ink', self.color, name) for kind, name in
                                    (m for m in mask.marks if m[0] == 'png')}

    def tobytes(self, *encoding):
        return repr(self.marks).encode() if encoding else b'\xff'


def fake_pil():
    def new(mode, size, color=None):
        return Picture(size, mode, color=color and color[:3])

    def merged(mode, pictures):
        return Picture(pictures[0].size, mode, set().union(*(p.marks for p in pictures)))

    def draw(picture):
        pen = mock.MagicMock()
        pen.text = lambda xy, text, fill=None, **_: picture.marks.add(('text', text, fill))
        pen.polygon = lambda points, fill: picture.marks.add(('star', fill))
        return pen

    pil = types.ModuleType('PIL')
    pil.Image = types.SimpleNamespace(
        new=new, LANCZOS=1, merge=merged, composite=lambda a, b, mask: merged(a.mode, (a, b, mask)),
        frombuffer=lambda mode, size, *_: Picture(size, mode),
        open=lambda path: Picture((256, 256), marks={('png', Path(path).read_text())}))
    pil.ImageDraw = types.SimpleNamespace(Draw=draw)
    font = mock.MagicMock(path='Rubik')
    font.getlength.return_value = 0
    pil.ImageFont = types.SimpleNamespace(truetype=lambda *_: font)
    return pil


def run_theme(tmp, drawings, out=None):
    """Run theme.py on a fake factory card. Returns the marks of every picture it saved."""
    card = tmp / 'GAME' / 'dx.en.1280x720'
    (card / 'aus').mkdir(parents=True)
    (tmp / 'icons').mkdir()
    for name in drawings:
        (tmp / 'icons' / f'{name}.png').write_text(name)
    (tmp / 'key.bin').write_bytes(b'k' * 936)
    names = ['main_bg', 'select_bg', 'icon_fav', 'class_bg', 'class_latest', 'class_search', 'class_3d', *BUTTONS,
             'main_time', 'main_page', 'main_logo_1280x720', 'main_video', 'main_coin_bg', 'main_tip_function',
             'main_tip_help', 'main_tip_enter', 'main_freeplay', 'main_help_exitmenu', 'main_help_pause',
             'main_help_start_3s', 'main_help_start_coin', 'key_a', 'search_bg', 'char_select_enter', 'font_3d',
             *(f'select_0{i}' for i in range(1, 9)),
             *(f'icon_0{i}_{kind}' for i in (1, 2) for kind in ('fight', 'pass', 'shoot', 'sport', 'puzzle', 'add'))]
    for name in names:
        width, height, channels = (1280, 720, 3) if name == 'main_bg' else (64, 64, 4)
        header = struct.pack('<5I', width, height, channels, width * channels, 0)
        (card / 'aus' / f'{name}.aus').write_bytes(b'\0' * 8 + header + zlib.compress(b''))
    board = dict(name='keyboard', key_grid_imgs=['res/aus/key_a.aus'], key_grid_chars=['A'], key_grid_cols=1)
    (card / 'main_class_menu_screen_info.json').write_text(json.dumps({'widgets': [board]}))
    fonts = ('name_select', 'name_unselect', 'id_select', 'id_unselect', 'search_char')
    (card / 'info.json').write_text(json.dumps({'graphics': {'fonts': {k: {} for k in fonts}}}))
    with mock.patch.dict(sys.modules, {'PIL': fake_pil()}), mock.patch.dict(os.environ, {'PANDORA_DATA': str(tmp), 'HOME': str(tmp / 'home')}), \
            mock.patch.object(sys, 'argv', ['theme.py', str(tmp / 'GAME'), str(out or tmp / 'out')]):
        runpy.run_path(str(ROOT / 'theme.py'))
    saved = {}
    for path in (tmp / 'out' / 'aus').glob('*.aus'):
        data = zlib.decompress(path.read_bytes()[28:])
        saved[path.stem] = eval(bytes(b ^ ord('k') for b in data).decode())   # our own repr of a set
    return saved


class Buttons(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        self.drawings = [drawing for *_, drawing in BUTTONS.values()]

    def test_criterion_7_every_button_and_row_icon_has_the_approved_label_colour_and_drawing(self):
        saved = run_theme(self.tmp, self.drawings)
        inks = lambda name: {m[1:] for m in saved[name] if m[0] == 'ink'}
        texts = lambda name: {m[1] for m in saved[name] if m[0] == 'text'}
        for button, (kind, label, color, drawing) in BUTTONS.items():
            with self.subTest(button):
                self.assertEqual(inks(button), {(BG, drawing)}, 'selected: dark on yellow')
                self.assertEqual(texts(button), {label})
                self.assertIn(('ink', color, drawing), saved['class_bg'])
                if kind:
                    self.assertEqual(inks(f'icon_01_{kind}'), {(color, drawing)})
                    self.assertEqual(inks(f'icon_02_{kind}'), {(BG, drawing)})
        self.assertEqual({m[1:] for m in saved['class_bg'] if m[0] == 'ink' and m[2] in self.drawings},
                         {(color, drawing) for _, _, color, drawing in BUTTONS.values()})
        for button, label in (('class_latest', 'Recientes'), ('class_search', 'Buscar'), ('class_3d', 'Favoritos')):
            with self.subTest(button):
                self.assertEqual(texts(button), {label})
                self.assertFalse([m for m in saved[button] if m[0] == 'png'])
        self.assertIn(('star', BG), saved['class_3d'])
        self.assertIn(('star', YELLOW), saved['class_bg'])

    def test_a_missing_drawing_stops_before_writing(self):
        with self.assertRaisesRegex(FileNotFoundError, 'package.png'):
            run_theme(self.tmp, self.drawings[:-1])
        self.assertFalse((self.tmp / 'out').exists())

    def test_the_output_is_written_to_the_path_that_was_checked(self):
        # the checked path drops "missing/..": writing to the path as typed would create "missing"
        run_theme(self.tmp, self.drawings, self.tmp / 'missing' / '..' / 'out')
        self.assertTrue((self.tmp / 'out' / 'info.json').exists())
        self.assertFalse((self.tmp / 'missing').exists())

    def test_an_output_that_could_touch_the_original_or_mix_with_old_files_stops_before_writing(self):
        original, used = self.tmp / 'home' / 'Documents' / 'Pandora', self.tmp / 'used'
        original.mkdir(parents=True)
        used.mkdir()
        (used / 'old.aus').write_bytes(b'old')
        (self.tmp / 'link').symlink_to(original)
        for number, (out, message) in enumerate(((original / 'theme', 'protegida.*Documents/Pandora'),
                                                 (self.tmp / 'link' / 'theme', 'protegida.*Documents/Pandora'),
                                                 ('GAME', 'protegida.*GAME'), (used, 'no está vacía'))):
            with self.subTest(str(out)):
                tmp = self.tmp / str(number)
                tmp.mkdir()
                (tmp / 'home').symlink_to(self.tmp / 'home')
                with self.assertRaisesRegex(ValueError, message):
                    run_theme(tmp, self.drawings, tmp / 'GAME' / 'new' if out == 'GAME' else out)
                self.assertEqual(list(original.iterdir()), [])
                self.assertEqual([p.name for p in used.iterdir()], ['old.aus'])
                self.assertFalse((tmp / 'GAME' / 'new').exists())


if __name__ == '__main__':
    unittest.main()
