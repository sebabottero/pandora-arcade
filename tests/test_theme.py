"""Menu theme rules learnt on the console: .aus pixels are RGB(A), and a favourite's mark replaces its number.

Standard library only: PIL is a mock, and the card is a tiny fake in a temp folder.
"""
import json
import os
import re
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
import build  # noqa: E402


def aus(width=1, height=1):
    return b'\0' * 8 + struct.pack('<5I', width, height, 4, width * 4, 0) + zlib.compress(b'\0' * (width * height * 4))


def run_preview(tmp, out=None, pil=None, lang='en', keys=(), query='X', extra=()):
    """Run preview.py on two games, the last a favourite far down the list. Returns the PIL mock."""
    game = tmp / 'GAME'
    theme = game / f'dx.{lang}.1280x720'
    (theme / 'aus').mkdir(parents=True)
    (tmp / 'key.bin').write_bytes(b'k' * 936)
    for name in ('icon_fav', 'icon'):
        (theme / 'aus' / f'{name}.aus').write_bytes(aus())
    (theme / 'aus' / 'key.aus').write_bytes(aus(3, 3))
    font = dict(path='res/f.ttf', size=1, r=0, g=0, b=0)
    fonts = {f'{k}_{s}': font for k in ('id', 'name') for s in ('select', 'unselect')}
    fonts['search_char'] = font
    (theme / 'info.json').write_text(json.dumps({'graphics': {'fonts': fonts}}))
    games = dict(type='gamelist_dx', widgets=[], id_x=0, id_y=0, name_x=0, name_y=0, type_icon_x=0, type_icon_y=0,
                 fight_select_path='res/aus/icon.aus', fight_unselect_path='res/aus/icon.aus')
    board = dict(type='keyboard', widgets=[], key_grid_chars=list(keys), key_grid_imgs=['res/aus/key.aus'] * len(keys),
                 key_grid_x=0, key_grid_y=0, key_grid_cols=1, key_grid_dx=1, key_grid_dy=1)
    for screen in ('main_menu', 'main_class_menu'):
        widgets = [games, board] if keys and screen == 'main_class_menu' else [games]
        (theme / f'{screen}_screen_info.json').write_text(json.dumps({'widgets': widgets}))
    db = sqlite3.connect(game / 'games4000.db')
    db.executescript("create table tbl_game(id integer, game_type integer, extra_info integer, game text);"
                     f"create table tbl_{lang}(id integer, name text, idx text);"
                     "insert into tbl_game values(30,1,5,'a'),(2,1,0,'b');"
                     f"insert into tbl_{lang} values(30,'Favourite','X'),(2,'Other','X');")
    db.commit()
    db.close()
    pil = pil or types.ModuleType('PIL')
    pil.Image, pil.ImageDraw, pil.ImageFont = mock.MagicMock(), mock.MagicMock(), mock.MagicMock()
    env = {'PANDORA_DATA': str(tmp), 'HOME': str(tmp / 'home')}
    with mock.patch.dict(sys.modules, {'PIL': pil}), mock.patch.dict(os.environ, env), \
            mock.patch.object(sys, 'argv', ['preview.py', str(game), str(out or tmp / 'out'), query, *extra]), mock.patch('builtins.print'):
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


class PreviewLanguage(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)

    def sizes(self, pil):
        return [call.args[1] for call in pil.Image.frombuffer.call_args_list]

    def test_criterion_3_lang_picks_its_card_folder_theme_folder_and_names(self):
        theme = self.tmp / 'theme'
        (theme / 'dx.ko.1280x720' / 'aus').mkdir(parents=True)
        (theme / 'dx.ko.1280x720' / 'aus' / 'icon.aus').write_bytes(aus(5, 5))   # only in the theme
        pil = run_preview(self.tmp, lang='ko', extra=(str(theme), 'ko'))
        self.assertIn((5, 5), self.sizes(pil))
        self.assertIn('Favourite', [call.args[1] for call in pil.ImageDraw.Draw.return_value.text.call_args_list])

    def test_criterion_3_a_letter_that_is_not_on_the_keyboard_highlights_no_key(self):
        pil = run_preview(self.tmp, keys=('ㅂ', ''), query='MARIOX')
        self.assertNotIn((3, 3), self.sizes(pil))
        self.assertEqual(len(written(pil)), 3)

    def test_an_empty_theme_folder_shows_the_card_folder_of_the_language(self):
        pil = run_preview(self.tmp, lang='sp', extra=('', 'sp'))
        self.assertEqual(len(written(pil)), 3)
        self.assertIn('Favourite', [call.args[1] for call in pil.ImageDraw.Draw.return_value.text.call_args_list])

    def test_the_last_letter_typed_is_highlighted(self):
        self.assertIn((3, 3), self.sizes(run_preview(self.tmp, keys=('X',))))

    def test_an_unknown_language_stops_before_writing(self):
        pil = types.ModuleType('PIL')
        with self.assertRaisesRegex(ValueError, 'idioma'):
            run_preview(self.tmp, pil=pil, extra=('', 'jp'))
        self.assertEqual(written(pil), [])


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
        def write(xy, text, font=None, fill=None, **_):
            picture.marks.update({('text', text, fill), ('at', text, xy), ('font', text, font.path)})
        pen = mock.MagicMock()
        pen.text = write
        pen.polygon = lambda points, fill: picture.marks.add(('star', fill))
        return pen

    def truetype(path, *_):
        font = mock.MagicMock(path=str(path))
        font.getlength.return_value = 0
        return font

    pil = types.ModuleType('PIL')
    pil.Image = types.SimpleNamespace(
        new=new, LANCZOS=1, merge=merged, composite=lambda a, b, mask: merged(a.mode, (a, b, mask)),
        frombuffer=lambda mode, size, data, *_: Picture(size, mode, {('art', data.decode())} if data else ()),
        open=lambda path: Picture((256, 256), marks={('png', Path(path).read_text())}))
    pil.ImageDraw = types.SimpleNamespace(Draw=draw)
    pil.ImageFont = types.SimpleNamespace(truetype=truetype)
    return pil


LANGS = ('en', 'sp', 'cn', 'ko', 'tw')
KEYBOARD = ['key_a', 'key_b', 'key_del']
NAMES = ['main_bg', 'select_bg', 'icon_fav', 'class_bg', 'class_latest', 'class_search', 'class_3d', *BUTTONS,
         'main_time', 'main_page', 'main_logo_1280x720', 'main_video', 'main_coin_bg', 'main_tip_function',
         'main_tip_help', 'main_tip_enter', 'main_freeplay', 'main_help_exitmenu', 'main_help_pause',
         'main_help_start_3s', 'main_help_start_coin', *KEYBOARD, 'search_bg', 'char_select_enter', 'font_3d',
         *(f'select_0{i}' for i in range(1, 9)),
         *(f'icon_0{i}_{kind}' for i in (1, 2) for kind in ('fight', 'pass', 'shoot', 'sport', 'puzzle', 'add'))]
FACTORY_FONT = 'res/ttfs/wqy-microhei.ttc'


def geometry(lang, name):
    """(width, height, channels) of a picture of the fake card: as on the real one, some change with the language."""
    if name == 'main_bg':
        return 1280, 720, 3
    if lang in ('cn', 'tw') and name in ('main_time', 'main_page', 'main_tip_function', 'main_tip_help',
                                         'main_tip_enter', 'main_freeplay', 'search_bg'):
        return 70, 66, 4
    if lang == 'ko' and name == 'key_b':
        return 64, 64, 3
    return 64, 64, 4


def fake_card(game):
    """The five factory folders. The pixels of each picture are its language, so a copied pictogram says where it is from."""
    for lang in LANGS:
        folder = game / f'dx.{lang}.1280x720'
        (folder / 'aus').mkdir(parents=True)
        pixels = zlib.compress(bytes(b ^ ord('k') for b in lang.encode()))
        for name in NAMES:
            width, height, channels = geometry(lang, name)
            header = struct.pack('<5I', width, height, channels, width * channels, 0)
            (folder / 'aus' / f'{name}.aus').write_bytes(b'\0' * 8 + header + pixels)
        board = dict(name='keyboard', key_grid_imgs=[f'res/aus/{key}.aus' for key in KEYBOARD],
                     key_grid_chars=['ㅂ', '', ''] if lang == 'ko' else ['A', 'B', ''], key_grid_cols=10)
        (folder / 'main_class_menu_screen_info.json').write_text(json.dumps({'widgets': [board]}))
        logo = dict(type='image', path='res/aus/main_logo_1280x720.aus', x=718 if lang == 'en' else 648, y=0)
        (folder / 'main_menu_screen_info.json').write_text(json.dumps({'widgets': [logo]}))
        font = dict(path=FACTORY_FONT, size=27, r=1, g=1, b=1)
        fonts = {k: font for k in ('name_select', 'name_unselect', 'id_select', 'id_unselect', 'search_char')}
        (folder / 'info.json').write_text(json.dumps({'graphics': {'fonts': fonts}, 'machine': {'language': lang}}))


def pictures(out, lang):
    """name -> (marks, (width, height, channels)) of every picture theme.py saved for that language."""
    saved = {}
    for path in (out / f'dx.{lang}.1280x720' / 'aus').glob('*.aus'):
        raw = path.read_bytes()
        data = zlib.decompress(raw[28:])
        marks = eval(bytes(b ^ ord('k') for b in data).decode())   # our own repr of a set
        saved[path.stem] = marks, struct.unpack_from('<3I', raw, 8)
    return saved


def run_theme(tmp, drawings, out=None, script=ROOT / 'theme.py', change=None):
    """Run theme.py on a fake factory card. Returns the marks of every Spanish picture it saved."""
    fake_card(tmp / 'GAME')
    if change:
        change(tmp / 'GAME')
    (tmp / 'icons').mkdir()
    for name in drawings:
        (tmp / 'icons' / f'{name}.png').write_text(name)
    (tmp / 'key.bin').write_bytes(b'k' * 936)
    with mock.patch.dict(sys.modules, {'PIL': fake_pil()}), mock.patch.dict(os.environ, {'PANDORA_DATA': str(tmp), 'HOME': str(tmp / 'home')}), \
            mock.patch.object(sys, 'argv', ['theme.py', str(tmp / 'GAME'), str(out or tmp / 'out')]):
        runpy.run_path(str(script))
    return {name: marks for name, (marks, _) in pictures(tmp / 'out', 'sp').items()}


def help_texts(leave, *rows):
    return {*rows, '1P START', leave}


def texts_of(spanish):
    """picture -> the texts drawn in it."""
    pick = (lambda es, en: es) if spanish else (lambda es, en: en)
    tiles = {'class_latest': pick('Recientes', 'Recent'), 'class_search': pick('Buscar', 'Search'),
             'class_3d': pick('Favoritos', 'Favorites'), 'class_3p4p': pick('Deportes', 'Sports'),
             'class_type_fight': pick('Peleas', 'Fighting'), 'class_type_pass': 'Arcade',
             'class_type_shoot': pick('Naves', 'Shooters'), 'class_type_sport': "Beat 'em up",
             'class_type_puzzle': pick('Otros', 'Others')}
    rows = pick(('Elegir juego', 'palanca arriba / abajo', 'Cambiar página', 'palanca izq. / der.', 'Jugar', 'botón A',
                 'Buscar y categorías', 'Salir del juego'),
                ('Choose a game', 'stick up / down', 'Change page', 'stick left / right', 'Play', 'A button',
                 'Search and categories', 'Exit the game'))
    hold = pick('mantené 1P START 3 seg', 'hold 1P START 3 sec')
    return {**{name: {label} for name, label in tiles.items()}, 'class_bg': set(tiles.values()),
            'main_time': {pick('TIEMPO', 'TIME')}, 'main_page': {pick('PÁGINA', 'PAGE')},
            'main_logo_1280x720': {'PANDORA'}, 'main_tip_function': {pick('Buscar / Menú', 'Search / Menu')},
            'main_tip_help': {pick('Ayuda', 'Help')}, 'main_tip_enter': {pick('Jugar', 'Play')},
            'main_freeplay': {pick('JUEGO LIBRE', 'FREE PLAY')},
            'main_help_exitmenu': help_texts(hold, *rows),
            'main_help_pause': help_texts(pick('botón PAUSA', 'PAUSE button'), *rows),
            'main_help_start_3s': help_texts(hold, *rows),
            'main_help_start_coin': help_texts(pick('1P START + MONEDA', '1P START + COIN'), *rows),
            'search_bg': {'A', 'B', pick('BUSCAR', 'SEARCH')}, 'key_a': {'A'}, 'key_b': {'B'},
            'char_select_enter': {pick('BUSCAR', 'SEARCH')}}


class Languages(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        run_theme(self.tmp, [drawing for *_, drawing in BUTTONS.values()])
        self.saved = {lang: pictures(self.tmp / 'out', lang) for lang in LANGS}

    def texts(self, lang):
        found = {name: {m[1] for m in marks if m[0] == 'text'} for name, (marks, _) in self.saved[lang].items()}
        return {name: texts for name, texts in found.items() if texts}

    def info(self, lang):
        return json.loads((self.tmp / 'out' / f'dx.{lang}.1280x720' / 'info.json').read_text())

    def test_criterion_1_in_english_every_text_drawn_is_english(self):
        self.assertEqual(self.texts('en'), texts_of(spanish=False))

    def test_criterion_2_in_spanish_the_same_pictures_have_the_spanish_texts(self):
        self.assertEqual(self.texts('sp'), texts_of(spanish=True))
        self.assertEqual(set(self.saved['sp']), set(self.saved['en']))

    def test_criterion_3_chinese_and_korean_have_the_design_in_english(self):
        english = texts_of(spanish=False)
        korean = {name: texts for name, texts in english.items() if name != 'key_b'}   # its Korean key is empty
        korean.update(search_bg={'ㅂ', 'SEARCH'}, key_a={'ㅂ'})
        for lang, expected in (('cn', english), ('tw', english), ('ko', korean)):
            with self.subTest(lang):
                self.assertEqual(self.texts(lang), expected)
                self.assertEqual(set(self.saved[lang]), set(self.saved['en']))

    def test_criterion_3_every_picture_keeps_the_size_and_channels_of_its_language(self):
        for lang in LANGS:
            for name, (_, shape) in self.saved[lang].items():
                with self.subTest(f'{lang} {name}'):
                    self.assertEqual(shape, geometry(lang, name))

    def test_criterion_3_factory_pictograms_come_from_the_english_folder(self):
        for lang in LANGS:
            for name in ('class_latest', 'main_time', 'main_page', 'main_tip_help', 'icon_01_add', 'search_bg', 'key_del'):
                with self.subTest(f'{lang} {name}'):
                    self.assertEqual({m[1] for m in self.saved[lang][name][0] if m[0] == 'art'}, {'en'})

    def test_criterion_3_korean_keys_use_the_font_of_the_card(self):
        fonts = {m[2] for m in self.saved['ko']['key_a'][0] if m[0] == 'font'}
        self.assertEqual(fonts, {str(self.tmp / 'GAME' / 'dx.ko.1280x720' / 'ttfs' / 'wqy-microhei.ttc')})
        self.assertNotIn('wqy', str({m[2] for m in self.saved['en']['key_a'][0] if m[0] == 'font'}))

    def test_criterion_3_game_names_keep_the_factory_font_where_the_theme_font_has_no_letters(self):
        for lang in LANGS:
            with self.subTest(lang):
                info = self.info(lang)
                self.assertEqual(info['machine']['language'], lang)
                name = info['graphics']['fonts']['name_unselect']
                western = lang in ('en', 'sp')
                self.assertEqual((name['path'], name['size']),
                                 ('res/ttfs/OpenSans-Semibold.ttf', 25) if western else (FACTORY_FONT, 27))
                self.assertEqual((name['r'], name['g'], name['b']), (206, 214, 235))

    def test_the_logo_is_drawn_where_the_english_screen_has_it(self):
        at = {lang: next(m[2] for m in self.saved[lang]['main_logo_1280x720'][0] if m[0] == 'at') for lang in LANGS}
        self.assertEqual(at, {'en': (235, 82), **dict.fromkeys(('sp', 'cn', 'ko', 'tw'), (305, 82))})


def files(folder):
    """Every file under folder with its content and time of last change."""
    return {str(p.relative_to(folder)): (p.read_bytes(), p.stat().st_mtime_ns) for p in folder.rglob('*') if p.is_file()}


class SameDesign(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        run_theme(self.tmp, [drawing for *_, drawing in BUTTONS.values()])
        self.saved = {lang: pictures(self.tmp / 'out', lang) for lang in LANGS}

    def placed(self, lang, name):
        """position -> text of a picture."""
        return {m[2]: m[1] for m in self.saved[lang][name][0] if m[0] == 'at'}

    def test_criterion_2_in_spanish_it_has_the_same_design_each_text_in_the_place_of_its_english_one(self):
        spanish, english = texts_of(spanish=True), texts_of(spanish=False)
        # the logo moves with the screen of its language; class_bg holds tiles that this fake cannot place
        for name in set(self.saved['en']) - {'main_logo_1280x720', 'class_bg'}:
            with self.subTest(name):
                es, en = self.placed('sp', name), self.placed('en', name)
                self.assertEqual(set(es), set(en), 'the same places')
                self.assertEqual(set(es.values()), spanish.get(name, set()))
                self.assertEqual(set(en.values()), english.get(name, set()))
                drawn = lambda lang: {m for m in self.saved[lang][name][0] if m[0] in ('ink', 'star', 'png')}
                self.assertEqual(drawn('sp'), drawn('en'))

    def test_criterion_1_in_english_each_help_row_says_what_its_spanish_row_says(self):
        rows = (('Choose a game', 'stick up / down'), ('Change page', 'stick left / right'), ('Play', 'A button'),
                ('Search and categories', '1P START'))
        for name, leave in (('main_help_exitmenu', 'hold 1P START 3 sec'), ('main_help_pause', 'PAUSE button'),
                            ('main_help_start_3s', 'hold 1P START 3 sec'), ('main_help_start_coin', '1P START + COIN')):
            with self.subTest(name):
                placed = self.placed('en', name)
                lines = {}
                for (x, y), label in sorted(placed.items()):
                    lines.setdefault(y, []).append(label)
                self.assertEqual([tuple(lines[y]) for y in sorted(lines)], [*rows, ('Exit the game', leave)])


class Stops(unittest.TestCase):
    """What theme.py leaves behind when it cannot finish, and what build.py does with it."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name).resolve()
        self.drawings = [drawing for *_, drawing in BUTTONS.values()]

    def assert_build_refuses(self, tmp, folder):
        out = tmp / 'package'
        with mock.patch.dict(os.environ, {'HOME': str(tmp / 'home')}), \
                self.assertRaisesRegex(ValueError, f'falta el tema.*{folder}'):
            build.build(str(tmp / 'GAME'), str(out), [], theme=str(tmp / 'out'))
        self.assertFalse(out.exists())

    def finished(self, tmp):
        return {p.parent.name for p in (tmp / 'out').glob('*/info.json')}

    def test_criterion_4_a_text_without_translation_stops_the_theme_and_build_refuses_what_is_left(self):
        source = (ROOT / 'theme.py').read_text()
        # the first tile, a help row and the search key (the last part drawn)
        for number, (text, entry) in enumerate((('Recientes', "'Recientes':'Recent'"),
                                                ('Salir del juego', "'Salir del juego':'Exit the game'"),
                                                ('BUSCAR', "'BUSCAR':'SEARCH'"))):
            with self.subTest(text):
                tmp = self.tmp / str(number)
                tmp.mkdir()
                self.assertEqual(source.count(entry), 1)
                script = tmp / 'theme.py'   # a copy that lacks one translation; theme.py itself is not touched
                script.write_text(source.replace(entry, "'-':'-'"))
                with self.assertRaisesRegex(KeyError, text):
                    run_theme(tmp, self.drawings, script=script)
                self.assertTrue((tmp / 'out' / 'dx.en.1280x720' / 'aus' / 'main_bg.aus').exists(), 'partial')
                self.assertEqual(self.finished(tmp), set())
                self.assert_build_refuses(tmp, 'dx.en.1280x720')

    def test_criterion_4_a_theme_cut_short_by_a_missing_factory_file_is_refused_by_build(self):
        # en, sp and cn are complete; ko stops half way
        with self.assertRaisesRegex(FileNotFoundError, 'font_3d'):
            run_theme(self.tmp, self.drawings,
                      change=lambda game: (game / 'dx.ko.1280x720' / 'aus' / 'font_3d.aus').unlink())
        self.assertEqual(self.finished(self.tmp), {f'dx.{lang}.1280x720' for lang in ('en', 'sp', 'cn')})
        self.assert_build_refuses(self.tmp, 'dx.ko.1280x720')

    def test_the_five_factory_folders_are_only_read(self):
        before = {}
        run_theme(self.tmp, self.drawings, change=lambda game: before.update(files(game)))
        self.assertEqual(files(self.tmp / 'GAME'), before)

    def test_an_output_inside_any_language_folder_of_the_original_stops_before_writing(self):
        original = self.tmp / 'home' / 'Documents' / 'Pandora'
        fake_card(original / 'GAME')
        before = files(original)
        for lang in LANGS:
            with self.subTest(lang):
                tmp = self.tmp / lang
                tmp.mkdir()
                (tmp / 'home').symlink_to(self.tmp / 'home')
                out = original / 'GAME' / f'dx.{lang}.1280x720' / 'theme'
                with self.assertRaisesRegex(ValueError, 'protegida.*Documents/Pandora'):
                    run_theme(tmp, self.drawings, out)
                self.assertFalse(out.exists())
                self.assertEqual(files(original), before)


class Readme(unittest.TestCase):
    """The pictures themselves are checked by eye: the tests have no way to read the text in a PNG."""
    def test_criterion_5_both_screens_and_their_descriptions_are_in_english(self):
        readme = (ROOT / 'README.md').read_text()
        screens = dict((path, alt) for alt, path in re.findall(r'!\[([^\]]*)\]\((docs/img/[^)]+)\)', readme))
        self.assertEqual(set(screens), {'docs/img/menu.png', 'docs/img/search.png'})
        spanish = set().union(*texts_of(spanish=True).values()) - set().union(*texts_of(spanish=False).values())
        for path, alt in screens.items():
            with self.subTest(path):
                self.assertTrue(alt)
                self.assertEqual([t for t in spanish if re.search(rf'\b{re.escape(t)}\b', alt)], [])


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
        self.assertTrue((self.tmp / 'out' / 'dx.sp.1280x720' / 'info.json').exists())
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
