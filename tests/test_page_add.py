"""page.py: adding a game by sending its file, and removing an added one. The rules are those of pandora.py add and remove."""
import fcntl
import io
import json
import os
import shutil
import socket
import struct
import tempfile
import threading
import time
import unittest
import zipfile
from unittest import mock
from urllib.parse import quote

from test_added import CONSOLES, FACTORY, GBA, NES, SNES, Added
from test_build import snapshot
from test_shots import NES_LIST, Libretro, ffmpeg
from test_page import Server

import build
import page
import shots

ADDED = 100000


class Files(Added, Server):
    def setUp(self):
        super().setUp()
        self.web = self.serve()

    def headers(self, sent, **more):
        return {'Host': f'127.0.0.1:{self.web.server_port}', 'Origin': f'http://127.0.0.1:{self.web.server_port}',
                'Content-Type': 'application/octet-stream', 'Content-Length': str(len(sent)), **more}

    def send(self, path, name=None, **fields):
        """The file as the page sends it: the fields that are not set have no header."""
        with open(path, 'rb') as f:
            sent = f.read()
        named = {'X-Name': name if name is not None else os.path.basename(path),
                 **{f'X-{k.title()}': v for k, v in fields.items()}}
        headers = self.headers(sent, **{k: quote(str(v), safe='') for k, v in named.items()})
        status, _, body = self.get(self.web, 'add', 'POST', sent=sent, **headers)
        return status, body

    def add(self, path, **fields):
        status, body = self.send(path, **fields)
        self.assertEqual(status, 200, body)
        return json.loads(body)

    def remove(self, id):
        sent = json.dumps(dict(id=id)).encode()
        status, _, body = self.get(self.web, 'remove', 'POST', sent=sent,
                                   **self.headers(sent, **{'Content-Type': 'application/json'}))
        return status, body

    def tab(self, state, name):
        return [state['games'][i]['id'] for i in dict(state['tabs'])[name]]

    def refused(self, status, says, path, **how):
        before = snapshot(self.data)
        got, body = self.send(path, **how)
        self.assertEqual((got, snapshot(self.data)), (status, before), body)
        self.assertIn(says, body)
        return body


class Add(Files):
    def test_criterion_6_each_kind_of_file_shows_up_in_its_category(self):
        for at, (path, category, more) in enumerate((
                (self.file('New One.nes', NES), 'Peleas', {}),
                (self.file('advance.GBA', GBA), 'Naves', {}),
                (self.zip('newset.zip'), 'Arcade', dict(emu=51)))):
            with self.subTest(path):
                state = self.add(path, category=category, **more)
                new = state['new']
                self.assertEqual((new['id'], new['category']), (ADDED + at, category))
                self.assertIn(new['id'], self.tab(state, category))
                self.assertIn(new['id'], self.tab(state, 'Todos'))
                self.assertEqual({g['id'] for g in state['games'] if g['added']}, set(range(ADDED, ADDED + at + 1)))
        self.assertEqual(state['new']['emu'], 51)
        rows = self.built()
        self.assertEqual((rows['newset']['emu_type'], rows['NewOne']['suffix']), (51, '.nes'))

    def test_criterion_6_the_record_is_the_one_of_pandora_add(self):
        path = self.file('My Game_ 2 (USA).nes', NES)
        self.ok('add', path, '--title', 'Añil & Co', '--cat', "beat 'em up")
        by_command = self.added(), snapshot(self.data / 'added').keys()
        shutil.rmtree(self.data / 'added')
        (self.data / 'added.json').unlink()
        self.add(path, title='Añil & Co', category="beat 'em up")
        self.assertEqual((self.added(), snapshot(self.data / 'added').keys()), by_command)

    def test_criterion_6_what_pandora_add_refuses_is_refused_with_its_words(self):
        for path, says in ((self.file('notes.txt', b'x'), 'solo se agregan'),
                           (self.file('broken.zip', b'not a zip'), 'roto'),
                           (self.file('fake.nes', b'x' * 40), 'no es un archivo .nes'),
                           (self.file('mario.nes', NES), 'ya está en el catálogo'),
                           (self.zip('neogeo.zip'), 'BIOS')):
            with self.subTest(says):
                body = self.refused(422, says, path)       # the page names the file, the command its whole path
                told = self.run_cli('add', path)[1].replace(os.path.realpath(path), os.path.basename(path))
                self.assertIn(body, told)

    def test_criterion_6_a_refusal_that_names_a_command_option_says_what_to_do_in_the_page(self):
        path = self.zip('newset.zip')
        self.add(path)
        self.refused(422, 'campo «Emulador»', path)
        self.refused(422, 'campo «Título»', self.file('(USA).nes', NES))

    def test_criterion_6_the_same_zip_with_another_emulator_keeps_its_title_and_category(self):
        path = self.zip('newset.zip')
        self.add(path, title='Mine', category='Naves')
        self.ok('cat', str(ADDED), 'Peleas')            # newer than the one of add: it stays
        state = self.add(path, emu=51)
        record, = self.added()['games']
        self.assertEqual((record['emu'], record['title'], record['cat']), (51, 'Mine', 'Naves'))
        self.assertEqual(state['new']['category'], 'Peleas')
        state = self.add(path, emu=11, category='Arcade')       # asked for here: it replaces the saved one
        self.assertEqual(state['new']['category'], 'Arcade')
        self.assertIn(ADDED, self.tab(state, 'Arcade'))

    def test_criterion_6_the_warning_of_a_renamed_zip_is_sent(self):
        state = self.add(self.zip('New Set.zip'))
        self.assertIn('nombre de set', state['new']['warnings'][0])

    def test_criterion_8_a_gba_name_with_spaces_and_symbols_has_none_on_the_card_and_it_has_its_cfg(self):
        state = self.add(self.file('Super Mario Advance 2 - Super Mario World (USA, Australia).gba', GBA))
        self.assertIn(ADDED, self.tab(state, 'Otros'))
        name = 'SuperMarioAdvance2SuperMarioWorldUSAAustralia'
        self.assertIn(name, self.built())
        self.assertEqual((self.out / 'romsmgba' / f'{name}.gba').read_bytes(), GBA)
        self.assertEqual((self.out / 'romsmgba' / f'{name}.cfg').read_text(), build.GBA_CFG)


class Consoles(Files):
    def test_criterion_8_the_page_takes_the_new_suffixes_and_refuses_as_the_command_does(self):
        for suffix, (content, *_) in CONSOLES.items():
            with self.subTest(suffix):
                state = self.add(self.file(f'new{suffix[1:]}{suffix}', content))
                self.assertEqual((state['new']['try'], state['new']['emu']), (True, None))
        state = self.add(self.zip('mine.zip'))
        self.assertEqual({g['try'] for g in state['games'] if g['added']}, {True})
        self.assertFalse(any(g['try'] for g in state['games'] if not g['added']))
        self.assertFalse(self.add(self.file('mine.nes', NES))['new']['try'])
        for path, says, more in ((self.file('a.sfc', b'x'), 'no es un archivo .sfc', {}),
                                 (self.zip('b.zip', 'game.nds'), 'no tiene emulador', {}),
                                 (self.zip('c.zip', 'a.sfc', 'b.gb'), 'varios juegos', {}),
                                 (self.zip('d.zip', 'game.chd'), 'formato no soportado', {}),
                                 (self.file('e.sfc', SNES), 'dejalo vacío', dict(emu=15))):
            with self.subTest(says):
                self.refused(422, says, path, **more)

    def test_criterion_8_a_console_zip_sent_to_the_page_is_that_game_and_a_refusal_names_no_folder(self):
        out = io.BytesIO()
        with zipfile.ZipFile(out, 'w') as z:
            z.writestr('../../Cool.sfc', SNES)
            z.writestr('readme.txt', b'x')
        path = self.file('download.zip', out.getvalue())
        self.assertIn('dejalo vacío', self.refused(422, '--emu es solo', path, emu=11))
        new = self.add(path)['new']
        self.assertEqual((new['emu'], new['try']), (None, True))
        self.assertEqual([g['game'] + g['suffix'] for g in self.added()['games']], ['Cool.sfc'])
        body = self.refused(422, 'no es un archivo .sfc', self.zip('bad.zip', 'bad.sfc'))
        self.assertIn('bad.zip (bad.sfc)', body)
        self.assertNotIn(os.sep, body)

    def test_criterion_8_the_page_offers_the_suffixes_and_both_have_the_same_limit(self):
        source = page.PAGE.read_text(encoding='utf8')
        accepted = source.split('type="file" accept="')[1].split('"')[0].split(',')
        self.assertEqual(sorted(accepted), sorted(build.SYSTEMS))
        self.assertEqual(page.UPLOAD, 1 << 30)
        self.assertIn('const UPLOAD=1024*1024*1024;', source)


class Image(Files):
    """Criterion 9 in the page: the screenshot is searched after the add, with no lock held."""

    def images(self, state):
        return {g['id']: g['noimage'] for g in state['games'] if g['noimage'] or g['added']}

    def test_criterion_9_the_page_says_that_the_image_was_found(self):
        held = []
        net = Libretro(**{NES_LIST: ['mine (USA).png']})

        def fetch(*args):
            handle = os.open(self.data, os.O_RDONLY)
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)      # raises when somebody holds it
            finally:
                os.close(handle)
            held.append(self.web.jobs.lock.locked())
            return net(*args)

        with mock.patch.object(shots, 'fetch', fetch), mock.patch.object(shots, 'run_ffmpeg', ffmpeg):
            state = self.add(self.file('mine.nes', NES))
        self.assertEqual((held, state['new']['noimage'], self.images(state)), ([False, False], None, {ADDED: False}))
        self.assertTrue((self.data / 'movies-propias' / 'mine.avi').is_file())
        status, body = self.remove(ADDED)
        self.assertEqual((status, list((self.data / 'movies-propias').iterdir())), (200, []), body)

    def test_criterion_9_without_internet_the_game_is_added_and_shown_as_without_image(self):
        state = self.add(self.file('mine.nes', NES))
        self.assertIn('Sin imagen: no pude conectar', state['new']['noimage'])
        self.assertIn(ADDED, self.tab(state, 'Otros'))
        self.assertEqual(self.images(state), {ADDED: True})


class ImageShown(Files):
    """Criterion 9: "sin imagen" in what the page shows, also after a reload."""

    def shown(self):
        status, _, body = self.get(self.web, 'data')
        self.assertEqual(status, 200, body)
        return {g['id']: g['noimage'] for g in json.loads(body)['games'] if g['added']}

    def net(self, *names, **patches):
        for name, fake in (('fetch', Libretro(**{NES_LIST: list(names)})), ('run_ffmpeg', ffmpeg), *patches.items()):
            patch = mock.patch.object(shots, name, fake)
            patch.start()
            self.addCleanup(patch.stop)

    def test_criterion_9_with_no_result_the_page_adds_the_game_and_shows_it_without_image(self):
        self.net('Another (USA).png')
        state = self.add(self.file('mine.nes', NES))
        self.assertIn('no encontré', state['new']['noimage'])
        self.assertEqual(self.shown(), {ADDED: True})

    def test_criterion_9_without_ffmpeg_the_page_adds_the_game_and_shows_it_without_image(self):
        self.net('mine (USA).png', find_ffmpeg=lambda: None)
        state = self.add(self.file('mine.nes', NES))
        self.assertIn('falta ffmpeg', state['new']['noimage'])
        self.assertEqual(self.shown(), {ADDED: True})

    def test_criterion_9_a_game_that_shares_a_video_is_not_shown_as_without_image(self):
        self.net('mine (USA).png')
        self.add(self.file('mine.nes', NES))
        state = self.add(self.file('Mine.gba', GBA), title='Another')
        self.assertIn('comparten el video', state['new']['noimage'])
        self.assertEqual(self.shown(), {ADDED: False, ADDED + 1: False})


class Remove(Files):
    def test_criterion_6_remove_takes_an_added_game_out(self):
        self.add(self.file('mine.nes', NES))
        self.star(self.web, ADDED, True)
        status, body = self.remove(ADDED)
        self.assertEqual(status, 200, body)
        state = json.loads(body)
        self.assertNotIn(ADDED, [g['id'] for g in state['games']])
        self.assertEqual((self.added()['games'], self.saved(), state['unsent']), ([], {}, 0))
        self.assertEqual(list((self.data / 'added').iterdir()), [])

    def test_criterion_6_remove_refuses_a_factory_game_and_changes_nothing(self):
        self.add(self.file('mine.nes', NES))
        before = snapshot(self.data)
        for id in (1, 2, 999):
            with self.subTest(id):
                status, body = self.remove(id)
                self.assertEqual((status, snapshot(self.data)), (404, before), body)
                self.assertIn('agregados', body)
        for body in (b'{}', b'{"id": "100000"}', b'{"id": true}', b'{"id": 100000, "x": 1}'):
            with self.subTest(body):
                status, _, _ = self.get(self.web, 'remove', 'POST', sent=body,
                                        **self.headers(body, **{'Content-Type': 'application/json'}))
                self.assertEqual((status, snapshot(self.data)), (400, before))


class Refused(Files):
    def test_criterion_7_a_file_from_anywhere_but_the_page_is_refused_without_reading_it(self):
        before = snapshot(self.data)
        port = self.web.server_port
        for name, more in dict(wrong_secret=dict(secret='x' * len(self.web.secret)), foreign=dict(Origin='http://example.com'),
                               no_origin=dict(Origin=None), rebinding={'Host': f'evil.example:{port}'},
                               form={'Content-Type': 'multipart/form-data'}).items():
            with self.subTest(name):
                # the headers only: an answer arrives, so the server did not wait for the file
                headers = {**self.headers(b'', **{'Content-Length': '1000000', 'X-Name': 'mine.nes'}), **more}
                status, _, body = self.get(self.web, 'add', 'POST', **headers)
                self.assertEqual((status, body, snapshot(self.data)), (403, '', before))

    def test_criterion_7_a_removal_from_anywhere_but_the_page_is_refused(self):
        self.add(self.file('mine.nes', NES))
        before = snapshot(self.data)
        port = self.web.server_port
        sent = json.dumps(dict(id=ADDED)).encode()
        for name, more in dict(wrong_secret=dict(secret='x' * len(self.web.secret)), foreign=dict(Origin='http://example.com'),
                               no_origin=dict(Origin=None), rebinding={'Host': f'evil.example:{port}'}).items():
            with self.subTest(name):
                headers = {**self.headers(sent, **{'Content-Type': 'application/json'}), **more}
                status, _, body = self.get(self.web, 'remove', 'POST', sent=sent, **headers)
                self.assertEqual((status, body, snapshot(self.data)), (403, '', before))

    def test_criterion_7_a_name_that_is_not_a_file_name_writes_nothing(self):
        path = self.file('mine.nes', NES)
        for name in ('', '../mine.nes', 'a/mine.nes', '..', '.', 'a\0.nes', 'x' * 300 + '.nes'):
            with self.subTest(name):
                self.refused(400, 'nombre', path, name=name)
        self.refused(400, 'emulador', path, name='mine.nes', emu='five')
        headers = self.headers(NES)                  # no name at all
        status, _, body = self.get(self.web, 'add', 'POST', sent=NES, **headers)
        self.assertEqual(status, 400, body)

    def test_criterion_6_a_name_that_is_not_utf_8_is_refused(self):
        headers = self.headers(NES, **{'X-Name': '%ff.nes'})
        status, _, body = self.get(self.web, 'add', 'POST', sent=NES, **headers)
        self.assertEqual(status, 400, body)

    def test_criterion_6_a_file_over_the_limit_is_read_whole_and_refused_with_the_reason(self):
        with mock.patch.object(page, 'UPLOAD', 1 << 20):
            self.refused(413, '1 GB', self.file('big.nes', NES + bytes(3 << 20)))

    def test_criterion_6_a_body_shorter_than_its_length_adds_nothing(self):
        own = f'127.0.0.1:{self.web.server_port}'
        before = snapshot(self.data)
        with socket.create_connection(self.web.server_address, timeout=30) as raw:
            raw.sendall(f'POST /{self.web.secret}/add HTTP/1.1\r\nHost: {own}\r\nOrigin: http://{own}\r\nX-Name: mine.nes\r\n'
                        'Content-Type: application/octet-stream\r\nContent-Length: 900\r\n\r\n'.encode() + NES)
            raw.shutdown(socket.SHUT_WR)
            self.assertIn(b' 400 ', raw.makefile('rb').readline())
        self.assertEqual(snapshot(self.data), before)

    def test_criterion_6_nothing_is_added_or_removed_while_the_card_is_in_use(self):
        path = self.file('mine.nes', NES)
        self.add(self.file('other.nes', NES))
        self.web.jobs.state = dict(busy=True, action='write')
        self.refused(409, 'tarjeta en marcha', path)
        before = snapshot(self.data)
        status, body = self.remove(ADDED)
        self.assertEqual((status, snapshot(self.data)), (409, before), body)

    def test_criterion_6_a_card_operation_that_starts_during_the_upload_still_stops_it(self):
        path = self.file('mine.nes', NES)
        real = tempfile.TemporaryDirectory

        def starts(*args, **kwargs):            # made after the first look at the card
            self.web.jobs.state = dict(busy=True, action='write')
            return real(*args, **kwargs)

        with mock.patch.object(page.tempfile, 'TemporaryDirectory', starts):
            self.refused(409, 'tarjeta en marcha', path)

    def test_criterion_6_a_card_button_waits_while_a_game_is_added_or_removed(self):
        held = []
        for name in ('add_game', 'remove_game'):
            real = getattr(page.pandora, name)
            patch = mock.patch.object(page.pandora, name,
                                      lambda *args, real=real: held.append(self.web.jobs.lock.locked()) or real(*args))
            patch.start()
            self.addCleanup(patch.stop)
        self.add(self.file('mine.nes', NES))
        self.assertEqual(self.remove(ADDED)[0], 200)
        self.assertEqual(held, [True, True])


class Damage(Files):
    """What goes wrong with an upload leaves the data folder as it was, or in a state that still builds."""
    def setUp(self):
        super().setUp()
        self.uploads = self.temp / 'uploads'
        self.uploads.mkdir()
        patch = mock.patch.object(page.tempfile, 'tempdir', str(self.uploads))
        patch.start()
        self.addCleanup(patch.stop)

    def left_over(self):
        for thread in threading.enumerate():
            if thread is not threading.current_thread() and 'process_request' in thread.name:
                thread.join(10)
        return list(self.uploads.iterdir())

    def test_criterion_6_a_bad_file_of_each_kind_is_refused_and_no_upload_is_left_behind(self):
        for path, says in ((self.file('empty.nes', b''), 'no es un archivo .nes'),
                           (self.file('empty.gba', b''), 'no es un archivo .gba'),
                           (self.file('empty.zip', b''), 'roto'),
                           (self.zip('cut.zip'), None),
                           (self.zip('hidden.zip', 'inside/game.nes'), 'no es un archivo .nes'),
                           (self.file('.nes', NES), 'solo se agregan')):
            if says is None:
                with open(path, 'r+b') as f:
                    f.truncate(30)
                says = 'roto'
            with self.subTest(path):
                self.refused(422, says, path)
        self.assertEqual(self.left_over(), [])

    def test_criterion_6_a_category_that_is_not_one_to_add_to_is_refused(self):
        path = self.file('mine.nes', NES)
        for category in ('Todos', 'Favoritos', 'nope'):
            with self.subTest(category):
                self.refused(422, 'no existe la categoría', path, category=category)

    def test_criterion_6_another_file_with_the_name_of_an_added_one_does_not_replace_it(self):
        self.add(self.zip('newset.zip'))
        other = self.zip('newset.zip', 'another.bin')
        self.refused(422, 'ya está agregado', other, emu=51)
        self.refused(422, 'ya está agregado', other)

    def test_criterion_6_a_length_that_does_not_say_the_size_of_the_file_adds_nothing(self):
        before = snapshot(self.data)
        for length in (None, '', '-1', 'ten', '1' * 19):
            with self.subTest(length):
                headers = self.headers(b'', **{'Content-Length': length, 'X-Name': 'mine.nes'})
                status, _, body = self.get(self.web, 'add', 'POST', **headers)
                self.assertEqual((status, snapshot(self.data)), (400, before), body)

    def test_criterion_6_a_full_disk_during_the_upload_is_told_and_adds_nothing(self):
        class Full:
            def __init__(self, *args): pass
            def write(self, chunk): raise OSError(28, 'No space left on device')
            def close(self): pass

        with mock.patch.object(page, 'open', Full, create=True):
            self.refused(500, 'No space left', self.file('mine.nes', NES + bytes(3 << 20)))
        self.assertEqual(self.left_over(), [])

    def test_criterion_6_a_copy_that_fails_halfway_records_no_game_and_it_can_be_added_again(self):
        path = self.file('mine.nes', NES)

        def half(source, target):
            with open(target, 'wb') as f:
                f.write(NES[:3])
            raise OSError(28, 'No space left on device')

        with mock.patch.object(shutil, 'copyfile', half):
            status, body = self.send(path)
        self.assertEqual(status, 500, body)
        self.assertFalse((self.data / 'added.json').exists())
        self.assertFalse((self.data / 'added' / 'mine.nes').exists())
        self.assertNotIn('mine', self.built())
        self.add(path)
        self.assertEqual((self.data / 'added' / 'mine.nes').read_bytes(), NES)

    def test_criterion_6_a_record_that_cannot_be_saved_leaves_the_earlier_ones_and_still_builds(self):
        self.add(self.file('first.nes', NES))
        before = (self.data / 'added.json').read_bytes()
        replace = os.replace

        def cut(source, target):
            if os.path.basename(target) == 'added.json':
                raise OSError('cut')
            replace(source, target)

        path = self.file('second.nes', NES)
        with mock.patch.object(os, 'replace', cut):
            status, body = self.send(path)
        self.assertEqual((status, (self.data / 'added.json').read_bytes()), (500, before), body)
        rows = self.built()
        self.assertIn('first', rows)
        self.assertNotIn('second', rows)
        self.assertEqual(self.add(path)['new']['id'], ADDED + 1)

    def test_criterion_6_a_damaged_added_json_is_told_and_never_overwritten(self):
        (self.data / 'added.json').write_text('{"next": 1')
        self.refused(422, 'dañado', self.file('mine.nes', NES))
        before = snapshot(self.data)
        status, body = self.remove(ADDED)
        self.assertEqual((status, snapshot(self.data)), (500, before), body)

    def stalled(self, finish):
        """A request of the page that sends less than its length, then what finish does with the connection."""
        own = f'127.0.0.1:{self.web.server_port}'
        before = snapshot(self.data)
        self.web.handle_error = lambda *args: None        # the traceback of a lost connection
        with socket.create_connection(self.web.server_address, timeout=30) as raw:
            raw.sendall(f'POST /{self.web.secret}/add HTTP/1.1\r\nHost: {own}\r\nOrigin: http://{own}\r\nX-Name: mine.nes\r\n'
                        'Content-Type: application/octet-stream\r\nContent-Length: 9000000\r\n\r\n'.encode() + NES)
            finish(raw)
        time.sleep(0.2)
        self.assertEqual((self.left_over(), snapshot(self.data)), ([], before))
        self.assertEqual(self.get(self.web, 'ping')[0], 200)

    def test_criterion_6_an_upload_that_stops_sending_adds_nothing(self):
        with mock.patch.object(page.Handler, 'timeout', 0.3):
            self.stalled(lambda raw: raw.recv(100))

    def test_criterion_6_an_upload_whose_connection_is_reset_adds_nothing(self):
        def reset(raw):
            time.sleep(0.2)
            raw.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))

        self.stalled(reset)

    def test_criterion_6_two_files_sent_at_once_are_both_recorded(self):
        paths = [self.file(f'game{n}.nes', NES) for n in range(4)]
        answers = []
        sending = [threading.Thread(target=lambda path=path: answers.append(self.send(path)[0])) for path in paths]
        for thread in sending:
            thread.start()
        for thread in sending:
            thread.join()
        games = self.added()['games']
        self.assertEqual((answers, sorted(g['id'] for g in games)), ([200] * 4, list(range(ADDED, ADDED + 4))))
        self.assertEqual({p.name for p in (self.data / 'added').iterdir()}, {f'game{n}.nes' for n in range(4)})

    def test_criterion_6_a_removed_game_can_be_added_again(self):
        path = self.file('mine.nes', NES)
        self.add(path)
        self.assertEqual(self.remove(ADDED)[0], 200)
        self.assertEqual(self.add(path)['new']['id'], ADDED + 1)
        self.assertEqual(self.added()['gone'], [])
        self.assertIn('mine', self.built())


if __name__ == '__main__':
    unittest.main()
