"""shots.py with a made-up libretro and a made-up ffmpeg: nothing here reaches the network or runs a program."""
import contextlib
import http.client
import json
import os
import struct
import subprocess
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock
from urllib.parse import quote, unquote

from test_added import FACTORY, GBA, NES, Added, factory
from test_build import ROOT, snapshot

import shots

FETCH = shots.fetch         # Added.setUp replaces it
RUN_FFMPEG = shots.run_ffmpeg       # Shots.setUp replaces it
PNG = b'\x89PNG\r\n\x1a\n' + struct.pack('>I4s2I', 13, b'IHDR', 256, 240) + bytes(9)
NES_LIST, GBA_LIST = 'Nintendo - Nintendo Entertainment System', 'Nintendo - Game Boy Advance'
MAME, FBNEO = 'MAME', 'FBNeo - Arcade Games'
GITHUB = 'https://raw.githubusercontent.com/libretro-thumbnails/'


class Libretro:
    """The server: {system: [file names]}. A file is PNG, what files says, or a 404 when that is None. mirrored: the files
    that its GitHub repositories have, a 404 for the rest."""

    def __init__(self, **lists):
        self.lists = {NES_LIST: [], GBA_LIST: [], MAME: [], FBNEO: [], **lists}
        self.files, self.mirrored, self.asked = {}, {}, []

    def __call__(self, url, limit, seconds=30):
        self.asked.append(url)
        if url.startswith(GITHUB):
            _, branch, folder, name = unquote(url).removeprefix(GITHUB).split('/')
            assert (branch, folder) == ('master', 'Named_Snaps'), url
            return self.answer(url, self.mirrored.get(name))
        assert url.startswith('https://thumbnails.libretro.com/'), url
        system, folder, name = unquote(url).removeprefix('https://thumbnails.libretro.com/').split('/')
        assert folder == 'Named_Snaps'
        if not name:
            links = ''.join(f'<a href="{quote(n)}">{n}</a>\n' for n in self.lists[system])
            return f'<a href="?C=N">Name</a><a href="../">up</a>\n{links}'.encode()
        return self.answer(url, self.files.get(name, PNG))

    def answer(self, url, content):
        if content is None:
            raise urllib.error.HTTPError(url, 404, 'Not Found', {}, None)
        return content


def ffmpeg(argv):
    """A video as ffmpeg writes it: the comment comes before the frames, here past the first 4 KB."""
    comment = argv[argv.index('-metadata') + 1].encode()
    Path(argv[-1]).write_bytes(b'RIFF\0\0\0\0AVI ' + bytes(5000) + comment + b'LIST\0\0\0\0movi frame')


class Shots(Added):
    def setUp(self):
        super().setUp()
        self.commands = []
        self.net = Libretro(**{NES_LIST: ['Mine (USA).png', 'Mine (Japan).png'], GBA_LIST: ['Mine (Europe).png'],
                               MAME: ['Contra (US).png']})
        for name, value in (('fetch', self.net), ('run_ffmpeg', lambda argv: self.commands.append(argv) or ffmpeg(argv))):
            patch = mock.patch.object(shots, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def videos(self):
        folder = self.data / 'movies-propias'
        return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []

    def video(self, name, content=b'RIFF\0\0\0\0AVI LIST movi of the owner'):
        (self.data / 'movies-propias').mkdir(exist_ok=True)
        (self.data / 'movies-propias' / name).write_bytes(content)
        return content

    def row(self, name, platform='NES', id=1, label=None, **more):
        return dict(id=id, game=name, platform=platform, suffix='.nes', label=label or name, **more)

    def names(self, row):
        return [c['name'] for c in shots.candidates(self.data, row)]

    def add(self, name='mine.nes', content=NES, *more):
        """pandora.py add, which must end well: what it printed."""
        return self.ok('add', self.file(name, content), *more)


class Module(Shots):
    def test_criterion_11_a_script_lists_and_applies_the_screenshots_of_one_game_without_the_page(self):
        loaded = subprocess.run([sys.executable, '-c', 'import shots, sys; print(*sorted({"pandora", "page"} & set(sys.modules)))'],
                                cwd=ROOT, check=True, capture_output=True, text=True).stdout
        self.assertEqual(loaded.strip(), '')
        game = self.row('mario', label='Mine')
        choices = shots.candidates(self.data, game)
        self.assertEqual(choices, [dict(system=NES_LIST, name='Mine (USA).png'), dict(system=NES_LIST, name='Mine (Japan).png')])
        shots.apply(self.data, game, choices[1])
        self.assertEqual(self.videos(), ['mario.avi'])
        self.assertIn('Mine%20%28Japan%29.png', self.net.asked[-1])
        argv = ' '.join(self.commands[-1])
        for part in ('-nostdin', '-f png_pipe', '-protocol_whitelist file', 'scale=304:224', '-frames:v 1', '-r 1', '-c:v mpeg4',
                     '-vtag FMP4', '-pix_fmt yuv420p', '-metadata comment=pandora-shot', '-f avi'):
            self.assertIn(part, argv)
        self.assertFalse(self.commands[-1][-1].endswith('.avi'), 'a half made file must not be taken by build.py')

    def test_criterion_11_apply_replaces_the_video_and_takes_only_a_name_of_the_list(self):
        game = self.row('mario', label='Mine')
        self.video('MARIO.AVI')
        shots.apply(self.data, game, dict(system=NES_LIST, name='Mine (USA).png'))
        self.assertEqual(self.videos(), ['mario.avi'])
        self.assertIn(b'pandora-shot', (self.data / 'movies-propias' / 'mario.avi').read_bytes())
        before = snapshot(self.data)
        for choice in (dict(system=NES_LIST, name='Other (USA).png'), dict(system=NES_LIST, name='../x.png'),
                       dict(system=GBA_LIST, name='Mine (Europe).png'), dict(system='x', name='Mine (USA).png')):
            with self.subTest(choice), self.assertRaises(ValueError):
                shots.apply(self.data, game, choice)
        self.assertEqual(snapshot(self.data), before)

    def test_the_best_match_goes_first(self):
        self.net.lists[NES_LIST] = [f'{n}.png' for n in (
            'Tom _ Jerry (Japan)', 'Tom _ Jerry (USA) (Proto)', 'Tom _ Jerry (Europe)', 'Tom _ Jerry (World)',
            'Tom _ Jerry (USA, Europe)', 'Tom _ Jerry (USA) [Hack]', 'Tom _ Jerry 2 (USA)', 'Jerry (USA)')]
        self.assertEqual(self.names(self.row('tj', label='Tom & Jerry (NES)')),
                         [f'Tom _ Jerry {n}.png' for n in ('(USA, Europe)', '(World)', '(Europe)', '(Japan)', '(USA) [Hack]',
                                                           '(USA) (Proto)')])
        self.net.lists[NES_LIST] = ['Legend of Zelda, The (USA).png', 'Mega Man 3 (USA).png']
        self.assertEqual(self.names(self.row('z', label='The Legend of Zelda')), ['Legend of Zelda, The (USA).png'])
        self.assertEqual(self.names(self.row('r', label='Other', alt=['Rockman 3'])), ['Mega Man 3 (USA).png'])

    def test_an_arcade_game_is_found_by_the_description_of_its_set(self):
        meta = self.data / 'meta'
        meta.mkdir()
        entry = '<datafile><game name="{}"><description>{}</description></game></datafile>'
        (meta / 'fbneo.dat').write_text(entry.format('sfz', 'Zero: Fighting (Euro 1)'))
        (meta / 'mame2010.xml').write_text('<mame><game name="other"><description>x</desc')      # truncated
        (meta / 'mame2003plus.xml').write_text(entry.format('sfz', 'Street Fighter Alpha (US)'))
        self.net.lists.update({MAME: ['Zero_ Fighting (USA).png', 'Street Fighter Alpha (US).png', 'Mine (US).png'],
                               FBNEO: ['Zero_ Fighting (Euro 1).png']})
        choices = shots.candidates(self.data, self.row('sfz', 'Arcade', label='Mine'))
        self.assertEqual([(c['system'], c['name']) for c in choices],
                         [(MAME, 'Street Fighter Alpha (US).png'), (FBNEO, 'Zero_ Fighting (Euro 1).png'),
                          (MAME, 'Mine (US).png'), (MAME, 'Zero_ Fighting (USA).png')])
        self.assertEqual(self.names(self.row('unknown', 'Arcade', label='Mine')), ['Mine (US).png'])

    def test_another_system_has_no_screenshot_and_a_name_with_a_path_is_refused(self):
        self.assertEqual(shots.candidates(self.data, self.row('mario', 'SNES')), [])
        self.assertEqual(self.net.asked, [])
        for name in ('../mario', 'a/b', 'a\\b'):
            with self.subTest(name), self.assertRaises(ValueError):
                shots.candidates(self.data, self.row(name, label='Mine'))

    def test_the_original_card_content_is_never_written(self):
        home = self.temp / 'home'
        original = home / 'Documents' / 'Pandora'
        original.mkdir(parents=True, exist_ok=True)
        (original / 'catalog.json').write_text('[]')
        (original / 'movies-propias').mkdir()
        (original / 'movies-propias' / 'mario.avi').write_bytes(b'pandora-shot')
        before = snapshot(home)
        with mock.patch.dict(os.environ, {'HOME': str(home)}):
            for act in (lambda: shots.apply(original, self.row('mario', label='Mine'), dict(system=NES_LIST, name='Mine (USA).png')),
                        lambda: shots.discard(original, 'mario')):
                with self.assertRaisesRegex(ValueError, 'protegida'):
                    act()
            self.assertIn('protegida', shots.auto(original, self.row('mario', label='Mine')))
        self.assertEqual(snapshot(home), before)


class OnAdd(Shots):
    """Criterion 9, through pandora.py add."""

    def test_criterion_9_an_added_game_gets_its_screenshot_as_video(self):
        for name, content in (('mine.nes', NES), ('advance.gba', GBA)):      # one title, two systems
            self.assertNotIn('Sin imagen', self.add(name, content, '--title', 'Mine'))
        self.assertEqual(self.videos(), ['advance.avi', 'mine.avi'])
        self.built()
        self.assertIn('movies/mine.avi', self.package())

    def without_image(self, says):
        text = self.add()
        self.assertIn(says, text)
        self.assertEqual(([g['game'] for g in self.added()['games']], self.videos()), (['mine'], []))

    def test_criterion_9_with_no_result_the_game_is_added_without_image(self):
        self.net.lists[NES_LIST] = ['Another (USA).png']
        self.without_image('Sin imagen: no encontré')

    def test_criterion_9_with_no_internet_the_game_is_added_without_image(self):
        with mock.patch.object(shots, 'fetch', side_effect=urllib.error.URLError('unreachable')):
            self.without_image('Sin imagen: no pude conectar')

    def test_criterion_9_without_ffmpeg_the_game_is_added_and_nothing_is_asked_to_the_network(self):
        with mock.patch.object(shots, 'find_ffmpeg', lambda: None):
            self.without_image('Sin imagen: falta ffmpeg')
        self.assertEqual(self.net.asked, [])

    def test_criterion_9_a_bad_download_leaves_the_game_without_image(self):
        huge = PNG[:16] + struct.pack('>2I', 60000, 60000) + PNG[24:]
        for content in (b'<html>not found</html>', huge, None):
            with self.subTest(content=content and content[:20]):
                self.net.files = {'Mine (USA).png': content, 'Mine (Japan).png': content}
                self.without_image('Sin imagen: no pude bajar')
                self.ok('remove', 'mine')
        self.assertEqual(self.commands, [])

    def test_criterion_9_a_video_that_ffmpeg_cannot_make_leaves_no_file(self):
        def fails(argv):
            Path(argv[-1]).write_bytes(b'half')
            raise subprocess.CalledProcessError(1, argv)

        with mock.patch.object(shots, 'run_ffmpeg', fails):
            self.without_image('Sin imagen: ffmpeg no pudo')

    def test_a_missing_or_wrong_file_of_the_list_gives_way_to_the_next_one(self):
        self.net.lists[NES_LIST] = [f'Mine (USA) ({n}).png' for n in (1, 2, 3, 4)]
        self.net.files = {'Mine (USA) (1).png': None, 'Mine (USA) (2).png': b'Mine (USA).png'}
        self.add()
        self.assertEqual(self.videos(), ['mine.avi'])
        self.assertEqual(len(self.net.asked), 5)        # the list, three files and the mirror of the missing one
        self.ok('remove', 'mine')
        self.net.files['Mine (USA) (3).png'] = None
        self.without_image('Sin imagen: no pude bajar')

    def test_a_file_that_the_server_lacks_is_taken_from_its_github_repository(self):
        for system, repository, platform in ((NES_LIST, 'Nintendo_-_Nintendo_Entertainment_System', 'NES'),
                                             (GBA_LIST, 'Nintendo_-_Game_Boy_Advance', 'GBA'),
                                             (MAME, 'MAME', 'Arcade'), (FBNEO, 'FBNeo_-_Arcade_Games', 'Arcade')):
            with self.subTest(system):
                name = 'Mine (USA, Australia).png'
                self.net.lists = {**dict.fromkeys(self.net.lists, []), system: [name]}
                self.net.files, self.net.mirrored = {name: None}, {name: PNG}
                game = self.row('mario', platform, label='Mine')
                shots.apply(self.data, game, dict(system=system, name=name))
                self.assertEqual(self.net.asked[-1],
                                 f'{GITHUB}{repository}/master/Named_Snaps/Mine%20%28USA%2C%20Australia%29.png')
        self.assertEqual(self.videos(), ['mario.avi'])

    def test_the_mirror_is_asked_only_after_a_404_and_its_failures_give_way_to_the_next_file(self):
        self.net.files = {'Mine (USA).png': b'<html>'}
        self.add()
        self.assertEqual([url for url in self.net.asked if url.startswith(GITHUB)], [])
        self.ok('remove', 'mine')
        self.net.files = {'Mine (USA).png': None}
        for mirrored in (b'Mine (World).png', urllib.error.URLError('unreachable')):       # a symlink of git; no GitHub
            with self.subTest(mirrored=mirrored):
                def fetch(url, *args):
                    if url.startswith(GITHUB) and isinstance(mirrored, Exception):
                        raise mirrored
                    return self.net(url, *args)

                self.net.mirrored = {'Mine (USA).png': mirrored}
                with mock.patch.object(shots, 'fetch', fetch):
                    self.assertNotIn('Sin imagen', self.add())
                self.assertIn('Mine%20%28Japan%29.png', self.net.asked[-1])
                self.assertFalse(any('World' in url for url in self.net.asked), 'a name sent by the server is not followed')
                self.ok('remove', 'mine')

    def test_criterion_9_a_video_that_is_already_there_is_not_replaced(self):
        mine = self.video('Mine.avi')
        self.assertNotIn('Sin imagen', self.add())
        self.assertEqual((self.videos(), (self.data / 'movies-propias' / 'Mine.avi').read_bytes()), (['Mine.avi'], mine))
        self.assertEqual(self.net.asked, [])

    def test_criterion_9_the_same_zip_with_another_emulator_keeps_its_video(self):
        path = self.zip('newset.zip')
        self.net.lists[MAME] = ['newset.png']
        self.ok('add', path)
        self.video('newset.avi')
        asked = list(self.net.asked)
        self.ok('add', path, '--emu', '51')
        self.assertEqual((self.videos(), self.net.asked), (['newset.avi'], asked))

    def test_two_games_with_one_name_on_the_card_share_the_video_so_nothing_is_written(self):
        self.add('mine.nes')
        (self.data / 'movies-propias' / 'mine.avi').unlink()
        text = self.add('Mine.gba', GBA, '--title', 'Another')
        self.assertIn('comparten el video', text)
        self.assertNotIn('Sin imagen', text)
        self.assertEqual(self.videos(), [])
        self.assertIn('comparten el video', self.add('contra.gba', GBA, '--title', 'Third'))     # a factory arcade game
        self.assertEqual(self.videos(), [])
        with self.assertRaisesRegex(ValueError, 'comparten el video'):
            shots.apply(self.data, self.row('contra', 'Arcade', id=4, label='Contra'), dict(system=MAME, name='Contra (US).png'))

    def test_a_game_removed_while_its_image_is_searched_gets_no_video(self):
        def removing(argv):
            (self.data / 'added.json').write_text(json.dumps(dict(self.added(), games=[])))
            ffmpeg(argv)

        with mock.patch.object(shots, 'run_ffmpeg', removing):
            self.assertIn('ya no está', self.add())
        self.assertEqual(self.videos(), [])


class Removed(Shots):
    def test_criterion_9_remove_deletes_the_video_that_the_search_made(self):
        self.add()
        self.assertEqual(self.videos(), ['mine.avi'])
        self.ok('remove', 'mine')
        self.assertEqual(self.videos(), [])

    def test_remove_keeps_a_video_of_the_owner(self):
        self.video('mine.avi')
        self.add()
        self.ok('remove', 'mine')
        self.assertEqual(self.videos(), ['mine.avi'])

    def test_discard_ignores_the_letter_case_and_keeps_the_video_of_another_game(self):
        for name in ('NoBody.AVI', 'contra.avi'):
            self.video(name, b'RIFF\0\0\0\0AVI ' + bytes(5000) + b'comment=pandora-shot LIST movi')
        self.video('after.avi', b'RIFF\0\0\0\0AVI LIST movi pandora-shot')      # in the frames: not the mark
        for name in ('nobody', 'contra', 'after', 'missing'):
            shots.discard(self.data, name)
        self.assertEqual(self.videos(), ['after.avi', 'contra.avi'])


class Edges(Shots):
    """Edge cases of criteria 9 and 11."""

    def test_criterion_11_a_script_that_imports_only_shots_applies_one(self):
        script = (
            'import sys, pathlib, shots\n'
            'listed = b\'<a href="Mine.png">x</a>\'\n'
            f'shots.fetch = lambda url, *a: listed if url.endswith("/") else bytes.fromhex("{PNG.hex()}")\n'
            'shots.find_ffmpeg = lambda: "/made/up/ffmpeg"\n'
            'shots.run_ffmpeg = lambda argv: pathlib.Path(argv[-1]).write_bytes(b"RIFF made up")\n'
            'game = dict(id=1, game="mario", platform="NES", label="Mine")\n'
            'shots.apply(sys.argv[1], game, shots.candidates(sys.argv[1], game)[0])\n'
            'print(*sorted({"pandora", "page"} & set(sys.modules)))\n')
        done = subprocess.run([sys.executable, '-c', script, str(self.data)], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, ''), done.stderr)
        self.assertEqual(self.videos(), ['mario.avi'])

    def test_criterion_11_an_apply_that_fails_says_why_and_keeps_the_video_it_had(self):
        game, choice = self.row('mario', label='Mine'), dict(system=NES_LIST, name='Mine (USA).png')
        mine = self.video('mario.avi')
        for name, fake, says in (
                ('fetch', mock.Mock(side_effect=urllib.error.URLError('unreachable')), 'no pude conectar'),
                ('find_ffmpeg', lambda: None, 'falta ffmpeg'),
                ('run_ffmpeg', mock.Mock(side_effect=subprocess.TimeoutExpired('ffmpeg', 60)), 'ffmpeg no pudo'),
                ('run_ffmpeg', lambda argv: Path(argv[-1]).write_bytes(b'not a video'), 'ffmpeg no pudo')):
            with self.subTest(says), mock.patch.object(shots, name, fake):
                with self.assertRaisesRegex(ValueError, says):
                    shots.apply(self.data, game, choice)
                self.assertEqual((self.videos(), (self.data / 'movies-propias' / 'mario.avi').read_bytes()),
                                 (['mario.avi'], mine))

    def test_an_apply_that_cannot_put_the_new_video_keeps_the_one_it_had(self):
        mine = self.video('mario.avi')
        with mock.patch.object(shots.os, 'replace', side_effect=OSError(5, 'Input/output error')), self.assertRaises(OSError):
            shots.apply(self.data, self.row('mario', label='Mine'), dict(system=NES_LIST, name='Mine (USA).png'))
        self.assertEqual(self.videos(), ['mario.avi'], 'the video it had is gone and there is no new one')
        self.assertEqual((self.data / 'movies-propias' / 'mario.avi').read_bytes(), mine)

    def test_criterion_9_a_video_put_there_during_the_search_is_not_replaced(self):
        def meanwhile(argv):
            self.video('MINE.avi', b'RIFF of the owner')
            ffmpeg(argv)

        with mock.patch.object(shots, 'run_ffmpeg', meanwhile):
            self.assertNotIn('Sin imagen', self.add())
        self.assertEqual(self.videos(), ['MINE.avi'])
        self.assertEqual((self.data / 'movies-propias' / 'MINE.avi').read_bytes(), b'RIFF of the owner')

    def test_criterion_9_whatever_fails_in_the_search_the_game_is_added(self):
        for error in (RuntimeError('boom'), http.client.IncompleteRead(b''),
                      urllib.error.HTTPError('https://x', 500, 'no', {}, None), TimeoutError('slow')):
            with self.subTest(error=error), mock.patch.object(shots, 'fetch', side_effect=error):
                text = self.add()
                self.assertIn('Sin imagen', text)
                self.assertEqual(([g['game'] for g in self.added()['games']], self.videos()), (['mine'], []))
                self.ok('remove', 'mine')

    def test_criterion_9_the_name_that_the_owner_typed_is_not_sent_and_the_downloads_are_limited(self):
        limits, net = [], self.net
        self.net.lists[NES_LIST] = ['Zebra Secret (USA).png']
        with mock.patch.object(shots, 'fetch', lambda url, limit, seconds=30: limits.append(limit) or net(url, limit)):
            self.add('private.nes', NES, '--title', 'Zebra Secret')
        self.assertEqual(self.videos(), ['private.avi'])
        self.assertEqual(limits, [16 << 20, 2 << 20])
        base = f'https://thumbnails.libretro.com/{quote(NES_LIST)}/Named_Snaps/'
        self.assertEqual(net.asked, [base, base + quote('Zebra Secret (USA).png', safe='')])

    def test_ffmpeg_runs_without_a_shell_without_input_and_with_a_time_limit(self):
        with mock.patch.object(shots.subprocess, 'run') as run:
            RUN_FFMPEG(['ffmpeg', '-x'])
        self.assertEqual(run.call_args.args, (['ffmpeg', '-x'],))
        options = run.call_args.kwargs
        self.assertEqual((options.get('shell', False), options['check'], options['stdin']), (False, True, subprocess.DEVNULL))
        self.assertGreater(options['timeout'], 0)

    def test_a_row_that_loses_its_symbols_on_the_card_shares_the_video_too(self):
        path = self.data / 'catalog.json'
        catalog = json.loads(path.read_text(encoding='utf8'))
        path.write_text(json.dumps(catalog + [dict(id=999, game='Ma-ri o', copy=['a', 'b'], keep=True)]))
        self.assertIn('comparten el video', shots.auto(self.data, self.row('mario', label='Mine')))
        self.assertEqual((self.videos(), self.net.asked), ([], []))

    def test_criterion_11_a_hidden_row_is_not_on_the_card_so_it_shares_no_video(self):
        self.write_catalog([*FACTORY, factory(1103, 'contra', 'Arcade', 51, '.zip', 'roms_3h', 'Contra', keep=False)])
        game = self.row('contra', 'Arcade', id=4, label='Contra')
        shots.apply(self.data, game, shots.candidates(self.data, game)[0])
        self.assertEqual(self.videos(), ['contra.avi'])
        shots.discard(self.data, 'contra')          # the visible one still has the name
        self.assertEqual(self.videos(), ['contra.avi'])
        self.write_catalog([factory(1103, 'contra', 'Arcade', 51, '.zip', 'roms_3h', 'Contra', keep=False)])
        shots.discard(self.data, 'contra')          # only a hidden row has it now
        self.assertEqual(self.videos(), [])

    def test_hacked_bad_and_homebrew_dumps_go_last(self):
        codes = ['(USA)[h2][iNES title]', '(USA)[p1]', '(USA)[t1]', '(USA)[tr pt TRB][100%]', '(USA)[b]', '(HB)']
        self.net.lists[NES_LIST] = [f'Mine {code}.png' for code in (*codes, '(Japan)', '(USA) [!]')]
        names = self.names(self.row('mario', label='Mine'))
        self.assertEqual(names[:2], ['Mine (USA) [!].png', 'Mine (Japan).png'])
        self.assertEqual(set(names[2:]), {f'Mine {code}.png' for code in codes})

    def test_a_listed_name_that_decodes_to_a_path_is_left_out(self):
        listed = b'<a href="..%2FMine%20%28USA%29.png">a</a><a href="..%5CMine.png">b</a><a href="Mine.png">c</a>'
        with mock.patch.object(shots, 'fetch', lambda *args: listed):
            self.assertEqual(self.names(self.row('mario', label='Mine')), ['Mine.png'])

    def test_criterion_9_remove_keeps_the_video_while_another_game_has_the_name(self):
        self.add('mine.nes')
        self.add('Mine.gba', GBA, '--title', 'Another')
        self.ok('remove', '100001')
        self.assertEqual(self.videos(), ['mine.avi'])


class Response:
    def __init__(self, *chunks, length=0):
        self.chunks, self.length = list(chunks), length

    def read1(self, size):
        return self.chunks.pop(0) if self.chunks else b''


class Download(unittest.TestCase):
    """shots.fetch, without a network."""

    def fetch(self, response, limit=10, url='https://thumbnails.libretro.com/x'):
        opener = mock.Mock()
        opener.open.return_value = contextlib.nullcontext(response)
        with mock.patch.object(shots.urllib.request, 'build_opener', return_value=opener) as build:
            got = FETCH(url, limit, seconds=5)
        build.assert_called_once_with(shots.SameHost)       # else a redirect could go anywhere
        return got

    def test_it_reads_the_whole_answer_within_its_limits(self):
        self.assertEqual(self.fetch(Response(b'12345', b'67890')), b'1234567890')
        for response in (Response(b'12345', b'678901'), Response(b'123', length=4)):
            with self.assertRaises(OSError):
                self.fetch(response)
        with mock.patch.object(shots.time, 'monotonic', side_effect=[0, 1, 9]), self.assertRaises(OSError):
            self.fetch(Response(b'1', b'2', b'3'))

    def test_only_https_and_only_redirects_to_the_same_server(self):
        with self.assertRaises(ValueError):
            self.fetch(Response(), url='http://thumbnails.libretro.com/x')
        request = shots.urllib.request.Request('https://thumbnails.libretro.com/x')
        follow = lambda url: shots.SameHost().redirect_request(request, None, 302, 'Found', {}, url)
        self.assertEqual(follow('https://thumbnails.libretro.com/y').full_url, 'https://thumbnails.libretro.com/y')
        for url in ('http://thumbnails.libretro.com/y', 'https://example.com/y', 'file:///etc/hosts'):
            with self.subTest(url), self.assertRaises(urllib.error.URLError):
                follow(url)


if __name__ == '__main__':
    unittest.main()
