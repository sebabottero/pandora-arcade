"""page.py: what its local server refuses, and the games it sends, against the rows build.py writes."""
import contextlib
import fcntl
import http.client
import io
import json
import os
import runpy
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from test_added import FACTORY, NES, Added, factory
from test_build import ROOT, snapshot
from test_card import ORIGINAL, FakeDisk
from test_card_update import CONTRA, GALAGA, MARIO, TETRIS, Update
from test_pandora import GAMES, Cli

import askpass
import build
import card
import classics
import page
import pandora
from added import glued


class Server(Cli):
    def serve(self):
        web = page.server(self.data)
        thread = threading.Thread(target=web.serve_forever)
        thread.start()
        self.addCleanup(web.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(web.shutdown)
        return web

    def get(self, web, rest='', method='GET', secret=None, path=None, sent=None, **headers):
        headers = {'Host': f'127.0.0.1:{web.server_port}', **headers}
        conn = http.client.HTTPConnection('127.0.0.1', web.server_port, timeout=30)
        conn.putrequest(method, path or f'/{web.secret if secret is None else secret}/{rest}', skip_host=True)
        for name, value in headers.items():
            if value is not None:
                conn.putheader(name, value)
        conn.endheaders(sent)
        answer = conn.getresponse()
        body = answer.read()
        conn.close()
        return answer.status, dict(answer.getheaders()), body.decode()

    def post(self, web, sent, **more):
        """A star as the page sends it. more replaces or, with None, drops a part of the request."""
        headers = {'Origin': f'http://127.0.0.1:{web.server_port}', 'Content-Type': 'application/json',
                   'Content-Length': str(len(sent)), **more}
        return self.get(web, 'star', 'POST', sent=sent, **{k.replace('_', '-'): v for k, v in headers.items()})

    def star(self, web, id, fav):
        status, _, body = self.post(web, json.dumps(dict(id=id, fav=fav)).encode())
        self.assertEqual(status, 200, body)
        return json.loads(body)

    def marked(self, state):
        return {g['id'] for g in state['games'] if g['fav']}

    def state(self):
        status, _, body = self.get(self.serve(), 'data')
        self.assertEqual(status, 200, body)
        return json.loads(body)


class Refusals(Server):
    def test_criterion_7_only_a_request_of_the_page_itself_is_answered(self):
        web = self.serve()
        own = f'127.0.0.1:{web.server_port}'
        refused = dict(no_secret=dict(path='/'), only_data=dict(path='/data'), wrong=dict(secret='x' * len(web.secret)),
                       empty=dict(secret=''), foreign_origin=dict(Origin='http://example.com'),
                       null_origin=dict(Origin='null'), other_port=dict(Origin='http://127.0.0.1:1'),
                       rebinding=dict(Host=f'evil.example:{web.server_port}'), localhost=dict(Host=f'localhost:{web.server_port}'),
                       no_host=dict(Host=None), post=dict(method='POST'), options=dict(method='OPTIONS'),
                       head=dict(method='HEAD'), made_up=dict(method='BREW'))
        for name, request in refused.items():
            for rest in ('', 'data'):
                with self.subTest(name, rest=rest):
                    status, _, body = self.get(web, rest, **request)
                    self.assertEqual((status, body), (403, ''))
        with socket.create_connection(web.server_address, timeout=30) as raw:    # http.client sends ASCII only
            raw.sendall(f'GET /\xf1/data HTTP/1.1\r\nHost: {own}\r\n\r\n'.encode('iso-8859-1'))
            self.assertIn(b' 403 ', raw.makefile('rb').readline())
        for rest in ('', 'data', 'ping'):
            for origin in (None, f'http://{own}'):
                with self.subTest(rest, origin=origin):
                    self.assertEqual(self.get(web, rest, Origin=origin)[0], 200)

    def test_criterion_7_it_listens_on_this_computer_only_and_each_run_has_its_secret(self):
        first, second = self.serve(), self.serve()
        self.assertEqual(first.server_address[0], '127.0.0.1')
        self.assertGreaterEqual(len(first.secret), 32)
        self.assertNotEqual(first.secret, second.secret)
        self.assertEqual(self.get(second, 'data', secret=first.secret)[0], 403)

    def test_criterion_7_the_answers_cannot_be_framed_cached_or_run_other_code(self):
        status, headers, body = self.get(self.serve())
        self.assertEqual(status, 200)
        policy = headers['Content-Security-Policy']
        for part in ("default-src 'none'", "frame-ancestors 'none'", "connect-src 'self'"):
            self.assertIn(part, policy)
        self.assertNotIn('unsafe', policy)
        nonce = policy.split("'nonce-")[1].split("'")[0]
        self.assertIn(f'<script nonce="{nonce}">', body)
        self.assertEqual(
            [headers[name] for name in ('Referrer-Policy', 'X-Content-Type-Options', 'Cache-Control', 'X-Frame-Options')],
            ['no-referrer', 'nosniff', 'no-store', 'DENY'])

    def test_criterion_7_the_secret_is_not_logged(self):
        log = io.StringIO()
        with contextlib.redirect_stderr(log), contextlib.redirect_stdout(log):
            web = self.serve()
            for request in (dict(), dict(method='BREW'), dict(Origin='null')):
                self.get(web, 'data', **request)
        self.assertNotIn(web.secret, log.getvalue())

    def test_a_name_with_a_closing_tag_stays_text(self):
        name = 'Evil </script><img src=x onerror=alert(1)>'
        self.write_catalog([dict(GAMES[0], label=name)])
        web = self.serve()
        self.assertNotIn('Evil', self.get(web)[2])
        status, headers, body = self.get(web, 'data')
        self.assertEqual(headers['Content-Type'], 'application/json')
        self.assertEqual(json.loads(body)['games'][0]['name'], name)
        source = page.PAGE.read_text(encoding='utf8')
        for unsafe in ('innerHTML', 'insertAdjacentHTML', 'document.write', 'http://', 'https://'):
            self.assertNotIn(unsafe, source)

    def test_a_file_damaged_while_it_runs_is_said_in_the_answer(self):
        web = self.serve()
        self.changes.write_text('{')
        status, _, body = self.get(web, 'data')
        self.assertEqual(status, 500)
        self.assertIn('changes.json', body)


class Stars(Server):
    """A star tapped in the page. The catalog marks game 3 only; the read of the card, contra (1) only."""
    def setUp(self):
        super().setUp()
        self.web = self.serve()

    def read(self):
        shutil.copytree(self.card_marks('contra'), self.data / 'last-read')

    def write_changes(self, **entries):
        self.changes.write_text(json.dumps({i[1:]: c for i, c in entries.items()}))

    def tab(self, state, name):
        return {state['games'][i]['id'] for i in dict(state['tabs'])[name]}

    def test_criterion_2_a_star_is_saved_when_the_answer_arrives_and_stays(self):
        self.assertEqual(self.marked(self.star(self.web, 1, True)), {1, 3})
        self.assertEqual(self.saved(), {'1': dict(game='contra', fav=True)})
        self.assertEqual(self.marked(self.star(self.web, 3, False)), {1})
        self.assertEqual(build.read_changes(self.changes),
                         {'1': dict(game='contra', fav=True), '3': dict(game='mm3', fav=False)})
        self.assertEqual(self.marked(self.state()), {1})

    def test_criterion_2_with_a_read_back_to_its_mark_drops_the_change_and_keeps_the_category(self):
        self.read()
        self.write_changes(_2=dict(game='scontra', cat='Peleas'))
        kept = self.saved()['2']
        self.star(self.web, 2, True)
        self.assertEqual(self.saved()['2'], dict(kept, fav=True))
        self.star(self.web, 2, False)
        self.assertEqual(self.saved(), {'2': kept})
        self.star(self.web, 1, False)
        self.assertEqual(self.saved()['1'], dict(game='contra', fav=False))
        self.star(self.web, 1, True)
        self.assertEqual(self.saved(), {'2': kept})

    def test_criterion_2_without_a_read_the_mark_of_the_catalog_is_the_known_one(self):
        self.star(self.web, 3, False)
        self.assertEqual(self.saved(), {'3': dict(game='mm3', fav=False)})
        self.star(self.web, 3, True)
        self.assertEqual(self.saved(), {})
        self.star(self.web, 1, False)
        self.assertEqual(self.saved(), {})

    def test_criterion_2_the_counter_has_the_stars_that_differ_from_the_read_or_all_without_one(self):
        self.assertEqual(self.state()['unsent'], 0)
        self.write_changes(_1=dict(game='contra', fav=True), _3=dict(game='mm3', fav=True),
                           _2=dict(game='scontra', cat='Peleas'), _4=dict(game='hidden', fav=True),
                           _6=dict(game='other', fav=True))
        self.assertEqual(self.state()['unsent'], 2)
        self.read()
        self.assertEqual(self.state()['unsent'], 1)          # 1 is as read
        self.assertEqual(self.star(self.web, 3, False)['unsent'], 0)
        self.assertEqual(self.star(self.web, 2, True)['unsent'], 1)

    def test_criterion_2_the_answer_has_the_tabs_of_a_new_request(self):
        state = self.star(self.web, 6, True)
        self.assertEqual((self.tab(state, 'Favoritos'), self.tab(state, 'Deportes')), ({3, 6}, set()))
        self.assertEqual(state, self.state())
        state = self.star(self.web, 6, False)
        self.assertEqual((self.tab(state, 'Favoritos'), self.tab(state, 'Deportes')), ({3}, {6}))
        self.assertEqual(state, self.state())

    def test_criterion_2_an_entry_of_another_game_with_that_id_is_replaced(self):
        self.write_changes(_6=dict(game='other', fav=True, cat='Peleas'), _1=dict(game='other', cat='Naves'))
        self.star(self.web, 6, True)
        self.assertEqual(self.saved()['6'], dict(game='golf', fav=True))
        self.star(self.web, 1, False)
        self.assertEqual(self.saved(), {'6': dict(game='golf', fav=True)})

    def unchanged(self, status, sent=b'{"id": 1, "fav": true}', message='', **more):
        before = self.changes.read_bytes()
        got, _, body = self.post(self.web, sent, **more)
        self.assertEqual((got, self.changes.read_bytes()), (status, before), body)
        self.assertIn(message, body)
        return body

    def test_criterion_2_a_game_not_shown_or_a_bad_request_changes_nothing(self):
        self.write_changes(_3=dict(game='mm3', fav=False))
        for id in (4, 99, -1):                              # hidden and unknown
            with self.subTest(id=id):
                self.unchanged(404, json.dumps(dict(id=id, fav=True)).encode(), 'lista')
        for sent in (b'', b'{', b'\xff', b'[1, true]', b'null', b'{"id": "1", "fav": true}', b'{"id": true, "fav": true}',
                     b'{"id": 1.0, "fav": true}', b'{"id": 1, "fav": 1}', b'{"id": 1}', b'{"fav": true}',
                     b'{"id": 1, "fav": true, "cat": "Naves"}'):
            with self.subTest(sent):
                self.unchanged(400, sent)
        with self.subTest('too big'):                       # one over the limit: the server leaves nothing unread
            self.unchanged(413, b'{"id": 1, "fav": true}'.ljust(page.LIMIT + 1))
        for length in (None, 'x', '-1', '0', '9' * 20):     # nothing is sent: the server would not read it
            with self.subTest(length=length):
                self.unchanged(400, b'', Content_Length=length)

    def test_criterion_2_a_body_shorter_than_its_length_changes_nothing(self):
        self.write_changes()
        own = f'127.0.0.1:{self.web.server_port}'
        with socket.create_connection(self.web.server_address, timeout=30) as raw:
            raw.sendall(f'POST /{self.web.secret}/star HTTP/1.1\r\nHost: {own}\r\nOrigin: http://{own}\r\n'
                        'Content-Type: application/json\r\nContent-Length: 90\r\n\r\n{"id": 1, "fav": true}'.encode())
            raw.shutdown(socket.SHUT_WR)
            self.assertIn(b' 400 ', raw.makefile('rb').readline())
        self.assertEqual(self.saved(), {})

    def test_criterion_2_a_failed_save_says_why_and_changes_nothing(self):
        self.write_changes()
        with mock.patch.object(os, 'replace', side_effect=OSError('disk full')):
            self.unchanged(500, message='disk full')
        self.changes.write_text('{')
        self.unchanged(500, message='changes.json')

    def test_criterion_2_a_star_and_a_command_at_the_same_time_lose_no_change(self):
        """The command starts when the star has read the file and has not saved it yet."""
        read, second = build.read_changes, []

        def read_then_start_a_command(path):
            changes = read(path)
            if not second:
                # its own process, so it needs the same patch as Fake: no listed classics in the fake catalog
                code = "import sys,classics,pandora; classics.apply=lambda c: c; sys.exit(pandora.main(['fav','2']))"
                second.append(subprocess.Popen([sys.executable, '-c', code], cwd=ROOT, stdout=subprocess.DEVNULL))
                self.addCleanup(second[0].kill)
                with contextlib.suppress(subprocess.TimeoutExpired):
                    second[0].wait(2)   # without a lock it ends here, and the star then saves over its change
            return changes

        with mock.patch.object(build, 'read_changes', read_then_start_a_command):
            self.star(self.web, 1, True)
        self.assertEqual(second[0].wait(60), 0)
        self.assertEqual(sorted(self.saved()), ['1', '2'])

    def test_criterion_7_a_star_from_anywhere_but_the_page_is_refused(self):
        self.write_changes()
        port = self.web.server_port
        refused = dict(wrong_secret=dict(secret='x' * len(self.web.secret)),
                       foreign_origin=dict(Origin='http://example.com'), null_origin=dict(Origin='null'),
                       no_origin=dict(Origin=None), rebinding=dict(Host=f'evil.example:{port}'), no_host=dict(Host=None),
                       form=dict(Content_Type='application/x-www-form-urlencoded'), text=dict(Content_Type='text/plain'),
                       no_type=dict(Content_Type=None))
        for name, more in refused.items():
            with self.subTest(name):
                self.assertEqual(self.unchanged(403, **more), '')
        self.assertEqual(self.star(self.web, 1, True)['unsent'], 1)      # the same request, from the page


class Buttons(Update):
    """The two card buttons. The runner stands in for sudo: it runs card.py here, on the fake disks."""
    serve, get = Server.serve, Server.get

    def setUp(self):
        super().setUp()
        patch = mock.patch.object(card.signal, 'signal')        # card.py runs in a thread here
        patch.start()
        self.addCleanup(patch.stop)
        self.ran = []
        self.web = self.serve()
        self.web.jobs.build = (str(self.game), str(self.theme))
        self.web.jobs.runner, self.web.jobs.pillow = self.runner, lambda: True

    def runner(self, argv, env):
        self.ran.append((argv, env))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = card.main(argv[argv.index(str(ROOT / 'card.py')) + 1:])
        return code, out.getvalue(), ''

    def send(self, rest, body, **more):
        sent = body if isinstance(body, bytes) else json.dumps(body).encode()
        headers = {'Host': f'127.0.0.1:{self.web.server_port}', 'Origin': f'http://127.0.0.1:{self.web.server_port}',
                   'Content-Type': 'application/json', 'Content-Length': str(len(sent)), **more}
        status, _, text = self.get(self.web, rest, 'POST', sent=sent, **{k.replace('_', '-'): v for k, v in headers.items()})
        return status, text

    def job(self):
        status, _, body = self.get(self.web, 'card')
        self.assertEqual(status, 200, body)
        return json.loads(body)

    def finished(self):
        until = time.monotonic() + 30
        while self.job()['busy']:
            self.assertLess(time.monotonic(), until, 'the card operation did not end')
            time.sleep(.02)
        return self.job()

    def press(self, action):
        status, body = self.send('card', dict(action=action))
        self.assertEqual(status, 202, body)
        return self.finished()

    def shown(self):
        status, _, body = self.get(self.web, 'data')
        self.assertEqual(status, 200, body)
        state = json.loads(body)
        return {g['name'].lower() for g in state['games'] if g['fav']}, state['unsent']

    def files(self):
        return {p.relative_to(self.data).as_posix(): p.read_bytes() for p in self.data.rglob('*') if p.is_file()}

    def test_criterion_3_without_one_card_nothing_starts_and_nothing_changes(self):
        self.save_changes(galaga=True)
        for more, says in ((0, 'No veo la tarjeta'), (2, 'más de una')):
            for name in ('disk4', 'disk5')[:more]:
                self.plug(name, size=ORIGINAL, files=self.factory)
            before = self.files()
            for action in ('read', 'write'):
                with self.subTest(action, cards=more):
                    status, body = self.send('card', dict(action=action))
                    self.assertEqual(status, 503, body)
                    self.assertIn(says, body)
                    self.assertEqual((self.ran, self.files(), self.job()), ([], before, dict(busy=False)))

    def test_criterion_3_a_presence_check_that_fails_is_answered(self):
        with mock.patch.object(card, 'plugged', side_effect=subprocess.CalledProcessError(1, 'diskutil')):
            status, body = self.send('card', dict(action='read'))
        self.assertEqual(status, 503)
        self.assertIn('diskutil', body)
        self.assertFalse(self.job()['busy'])

    def test_criterion_4_the_stars_are_those_of_the_card_plus_the_pending_ones_and_the_mac_wins(self):
        disk = self.written()
        self.play(disk, marked=[GALAGA, MARIO])
        self.save_changes(galaga=False, tetris=True)
        got = self.press('read')
        self.assertEqual((got['done'], got['action']), (True, 'read'), got)
        self.assertEqual(self.shown(), ({MARIO, TETRIS}, 2))
        self.assert_ready(disk)
        (argv, env), = self.ran
        self.assertEqual(argv[:-1], ['sudo', '-k', '-A', f'PANDORA_DATA={self.data}', sys.executable, '-E', '-s',
                                     str(ROOT / 'card.py'), 'read', '--card', 'original'])
        self.assertEqual(env['SUDO_ASKPASS'], str(ROOT / 'askpass.py'))
        self.assertFalse(Path(argv[-1]).exists())               # the folder of the read is gone

    def test_criterion_4_a_read_that_stops_says_why_and_leaves_the_last_read(self):
        self.original()
        got = self.press('read')
        self.assertEqual(got['done'], False)
        self.assertIn('PARADO: esta tarjeta nunca se escribió', got['message'])
        self.assertFalse((self.data / 'last-read').exists())

    def test_criterion_5_the_write_runs_with_these_arguments_and_clears_what_it_wrote(self):
        disk = self.original()
        self.save_changes(galaga=True)
        got = self.press('write')
        self.assertEqual((got['done'], got['unready']), (True, False), got)
        self.assertEqual(self.marked(disk), {CONTRA, GALAGA})
        self.assertEqual(self.saved_changes(), {})
        self.assertEqual(self.shown(), ({CONTRA, GALAGA}, 0))
        (argv, _), = self.ran
        self.assertEqual(argv[7:], [str(ROOT / 'card.py'), 'write', '--card', 'original', '--build',
                                    str(self.game), str(self.theme)])

    def test_criterion_5_a_second_write_refreshes_the_stars_from_its_own_package(self):
        disk = self.written()
        self.save_changes(tetris=True)
        self.assertTrue(self.press('write')['done'])
        self.save_changes(mario=True)
        self.assertTrue(self.press('write')['done'])
        self.assertEqual(self.marked(disk), {CONTRA, TETRIS, MARIO})
        self.assertEqual(self.shown(), ({CONTRA, TETRIS, MARIO}, 0))

    def test_criterion_5_a_write_that_stops_says_why_and_keeps_the_pending_changes(self):
        disk = self.original()
        disk['raw'].write_bytes(disk['raw'].read_bytes() + b'used')
        self.save_changes(galaga=True)
        got = self.press('write')
        self.assertEqual(got['done'], False)
        self.assertTrue(got['message'].startswith('PARADO: '), got)
        self.assertIn('No cambié ningún archivo', got['message'])
        self.assertEqual(self.saved_changes(), {'2': {'game': GALAGA, 'fav': True}})

    def test_criterion_5_a_card_left_open_is_told_apart_and_so_is_a_half_done_one(self):
        self.plug(size=ORIGINAL, files=self.factory)
        said = 'PARADO: la tarjeta NO está lista para la consola: x\nLa tarjeta puede estar a medias.\n'
        self.web.jobs.runner = lambda argv, env: (1, 'Copiando...\n' + said, 'noise')
        got = self.press('write')
        self.assertEqual((got['done'], got['unready'], got['half'], got['message']), (False, True, True, said.strip()))

    def test_criterion_5_the_same_button_is_offered_only_when_it_can_finish(self):
        half = 'La tarjeta puede estar a medias. Siguiente paso: x\n'
        self.assertTrue(page.outcome(1, 'PARADO: cut\n' + half, '')['half'])
        self.assertFalse(page.outcome(1, 'PARADO: config.bin cambió. Usa "undo" para volver atrás.\n' + half, '')['half'])
        said = page.outcome(0, 'Termino con el paquete guardado. Lo que marcaste queda.\nCopiando...\n', '')['message']
        self.assertEqual(said, 'Termino con el paquete guardado. Lo que marcaste queda.')

    def test_criterion_5_without_a_stop_line_the_end_of_stderr_is_shown(self):
        self.plug(size=ORIGINAL, files=self.factory)
        self.web.jobs.runner = lambda argv, env: (1, '', 'one\n' * 9 + 'sudo: no password was provided\n')
        got = self.press('read')
        self.assertIn('sudo: no password was provided', got['message'])
        self.assertLess(len(got['message'].splitlines()), 6)

    def test_criterion_5_a_good_write_whose_refresh_fails_says_the_card_was_written(self):
        self.original()
        with mock.patch.object(page, 'keep_favs', side_effect=OSError('disk full')):
            got = self.press('write')
        self.assertTrue(got['done'])
        self.assertIn('quedó escrita', got['message'])
        self.assertIn('disk full', got['message'])

    def test_criterion_5_what_cannot_start_asks_for_no_password(self):
        self.plug(size=ORIGINAL, files=self.factory)
        for change, says in ((dict(pillow=lambda: False), 'Pillow'), (dict(build=None), '--game')):
            with self.subTest(says), mock.patch.multiple(self.web.jobs, **change):
                status, body = self.send('card', dict(action='write'))
                self.assertEqual(status, 409, body)
                self.assertIn(says, body)
        self.assertEqual(self.ran, [])

    def test_criterion_5_an_error_of_the_runner_leaves_the_page_free(self):
        self.plug(size=ORIGINAL, files=self.factory)
        self.web.jobs.runner = mock.Mock(side_effect=FileNotFoundError('sudo'))
        got = self.press('read')
        self.assertEqual((got['busy'], got['done']), (False, False))
        self.assertIn('sudo', got['message'])

    @contextlib.contextmanager
    def working(self):
        """A card operation that does not end until the block does."""
        self.plug(size=ORIGINAL, files=self.factory)
        go = threading.Event()
        self.web.jobs.runner = lambda argv, env: (1, 'PARADO: x\n' if go.wait(30) else '', '')
        self.assertEqual(self.send('card', dict(action='read'))[0], 202)
        try:
            yield go
        finally:
            go.set()
        self.finished()

    def test_criterion_5_one_operation_at_a_time_and_no_star_meanwhile(self):
        self.save_changes(galaga=True)
        with self.working():
            self.assertEqual(self.job(), dict(busy=True, action='read'))
            for rest, body in (('card', dict(action='write')), ('card', dict(action='read')), ('star', dict(id=1, fav=False))):
                status, text = self.send(rest, body)
                self.assertEqual(status, 409, text)
                self.assertIn('en marcha', text)
            self.assertEqual(self.saved_changes(), {'2': {'game': GALAGA, 'fav': True}})
            handle = os.open(self.data, os.O_RDONLY)            # card.py takes this lock to clear the changes
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(handle)
        self.assertEqual(self.send('star', dict(id=1, fav=False))[0], 200)

    def test_criterion_5_closing_the_page_waits_for_the_card(self):
        with self.working() as go:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                ended = []
                closing = threading.Thread(target=lambda: ended.append(self.web.jobs.close()))
                closing.start()
                closing.join(.3)
                self.assertTrue(closing.is_alive())
                go.set()
                closing.join(30)
            self.assertFalse(closing.is_alive())
            self.assertIn('No la saques', out.getvalue())
            self.assertIn('NO terminó bien.\nPARADO: x', out.getvalue())     # no page is left to show it
            self.assertEqual(ended, [False])
        self.assertEqual(self.send('card', dict(action='read'))[0], 409)       # closed: nothing new starts

    def test_criterion_5_the_runner_is_out_of_reach_of_the_signals_of_the_terminal(self):
        code, out, err = page.run_card([sys.executable, '-c', 'import os,sys;print(os.getsid(0)==os.getpid());'
                                        'print(sys.stdin.read()=="", file=sys.stderr);sys.exit(3)'], dict(os.environ))
        self.assertEqual((code, out, err), (3, 'True\n', 'True\n'))

    def test_criterion_7_the_card_buttons_refuse_what_is_not_the_page(self):
        self.plug(size=ORIGINAL, files=self.factory)
        for more in (dict(Origin='http://example.com'), dict(Origin=None), dict(Host=f'evil.example:{self.web.server_port}'),
                     dict(Content_Type='text/plain')):
            with self.subTest(more):
                self.assertEqual(self.send('card', dict(action='read'), **more), (403, ''))
        self.assertEqual(self.get(self.web, 'card', secret='x' * len(self.web.secret))[0], 403)
        for body in (b'', b'{', b'[]', {}, dict(action='undo'), dict(action=['read']), dict(action='read', game='/tmp')):
            with self.subTest(body=body):
                self.assertEqual(self.send('card', body)[0], 400)
        self.assertEqual(self.send('card', b'{"action": "read"}'.ljust(page.LIMIT + 1))[0], 413)
        self.assertEqual(self.ran, [])


    def last_read(self):
        return snapshot(self.data / 'last-read')

    def test_criterion_4_a_failed_second_read_keeps_the_last_stars_and_the_pending_ones(self):
        disk = self.written()
        self.play(disk, marked=[MARIO])
        self.save_changes(tetris=True)
        self.assertTrue(self.press('read')['done'])
        before = self.last_read(), self.saved_changes(), self.shown()
        whole = {name: (disk['part'] / name).read_bytes() for name in ('games4000.db', 'config.bin')}
        for name, content in (('games4000.db', None), ('config.bin', b'short'), ('games4000.db', b'not a db')):
            with self.subTest(name, content=content):
                for kept, data in whole.items():
                    (disk['part'] / kept).write_bytes(data)
                (disk['part'] / name).unlink() if content is None else (disk['part'] / name).write_bytes(content)
                got = self.press('read')
                self.assertEqual(got['done'], False, got)
                self.assertTrue(got['message'])
                self.assertEqual((self.last_read(), self.saved_changes(), self.shown()), before)
                self.assert_ready(disk)

    def test_criterion_4_a_card_the_read_cannot_close_is_told_apart(self):
        self.written()
        write = FakeDisk.write_sector

        def stuck(disk, data):
            if data[482] == 0x83:
                raise OSError('write protected')
            write(disk, data)

        with mock.patch.object(FakeDisk, 'write_sector', stuck):
            got = self.press('read')
        self.assertEqual((got['done'], got['unready']), (False, True), got)
        self.assertFalse((self.data / 'last-read').exists())

    def test_criterion_5_a_write_keeps_the_console_marks_saves_what_it_replaces_and_counts_from_there(self):
        disk = self.written()
        self.play(disk, marked=[GALAGA, MARIO])
        self.save_changes(galaga=False, tetris=True)
        on_card = (disk['part'] / 'config.bin').read_bytes()
        self.assertTrue(self.press('write')['done'])
        self.assertEqual(self.marked(disk), {MARIO, TETRIS})
        self.assertEqual(self.shown(), ({MARIO, TETRIS}, 0))
        self.assertEqual((self.saves()[-1] / 'files' / 'config.bin').read_bytes(), on_card)
        self.assert_ready(disk)
        for fav, unsent in ((False, 1), (True, 0)):                      # criterion 2 still holds after it
            self.assertEqual(self.send('star', dict(id=4, fav=fav))[0], 200)
            self.assertEqual(self.shown()[1], unsent)

    def test_criterion_5_a_write_cut_half_way_keeps_the_pending_changes_and_the_same_button_finishes_it(self):
        disk = self.written()
        self.assertTrue(self.press('read')['done'])
        self.save_changes(galaga=True)
        before = self.last_read()
        replace = card.os.replace

        def cut(src, dst):
            if Path(dst).is_relative_to(disk['part']):
                raise OSError('cut')
            replace(src, dst)

        with mock.patch.object(card.os, 'replace', cut):
            got = self.press('write')
        self.assertEqual((got['done'], got['half'], got['unready']), (False, True, False), got)
        self.assertEqual(self.saved_changes(), {'2': {'game': GALAGA, 'fav': True}})
        self.assertEqual(self.last_read(), before)
        self.assert_ready(disk)
        got = self.press('write')
        self.assertTrue(got['done'], got)
        self.assertEqual(self.saved_changes(), {})
        self.assertEqual(self.shown(), ({CONTRA, GALAGA}, 0))

    def test_criterion_5_an_unfinished_undo_is_not_said_to_be_finished_by_the_same_button(self):
        disk = self.written()
        self.cut_copy(disk, action=lambda: self.undo('original'))
        got = self.press('write')
        self.assertEqual(got['done'], False, got)
        self.assertIn('ejecuta "undo"', got['message'])
        # half is what makes page.html add: "Pasar a consola" again finishes what was left half way
        self.assertFalse(got['half'], got['message'])

    def test_criterion_5_the_result_is_still_there_after_a_reload(self):
        self.original()
        first = self.press('write')
        self.assertEqual((self.job(), self.job()), (first, first))
        self.assertEqual((first['action'], first['done']), ('write', True), first)

    def test_criterion_5_presses_at_the_same_time_start_one_operation(self):
        self.plug(size=ORIGINAL, files=self.factory)
        go, codes = threading.Event(), []

        def runner(argv, env):
            self.ran.append(argv)
            go.wait(30)
            return 1, 'PARADO: x\n', ''

        def slow(kind):
            time.sleep(.1)
            return ['disk4']

        self.web.jobs.runner = runner
        with mock.patch.object(card, 'plugged', slow):
            threads = [threading.Thread(target=lambda: codes.append(self.send('card', dict(action='write'))[0]))
                       for _ in range(4)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        go.set()
        self.finished()
        self.assertEqual((sorted(codes), len(self.ran)), ([202, 409, 409, 409], 1))

    def test_criterion_7_a_card_button_without_the_secret_of_this_run_starts_nothing(self):
        self.plug(size=ORIGINAL, files=self.factory)
        body = b'{"action": "write"}'
        headers = {'Host': f'127.0.0.1:{self.web.server_port}', 'Origin': f'http://127.0.0.1:{self.web.server_port}',
                   'Content-Type': 'application/json', 'Content-Length': str(len(body))}
        for path in ('/card', f'/{"x" * len(self.web.secret)}/card', f'/{self.serve().secret}/card'):
            with self.subTest(path):
                status, _, text = self.get(self.web, method='POST', path=path, sent=body, **headers)
                self.assertEqual((status, text), (403, ''))
        self.assertEqual((self.ran, self.job()), ([], dict(busy=False)))


class Askpass(unittest.TestCase):
    def test_criterion_4_sudo_gets_the_password_from_a_hidden_dialog_and_python_never_sees_it(self):
        script = ROOT / 'askpass.py'
        self.assertTrue(script.read_text().startswith('#!'))
        self.assertTrue(os.access(script, os.X_OK))
        with mock.patch.object(askpass.os, 'execv') as execv:
            askpass.main()
        program, argv = execv.call_args.args
        self.assertEqual((program, argv[1]), ('/usr/bin/osascript', '-e'))
        for part in ('with hidden answer', 'giving up after', 'activate', 'error number -128'):
            self.assertIn(part, argv[2])


class Run(Added, Server):
    """page.py as the user runs it, without opening a browser or waiting for requests."""
    def setUp(self):
        super().setUp()
        classics.LISTS['Deportes'] = (*classics.LISTS['Deportes'][:2], {5: 'x', 7: 'x'})
        classics.LISTS['Naves'] = (*classics.LISTS['Naves'][:2], {1: 'x'})
        classics.RANK = (1, 5, 7)                  # parent patches restore both
        self.opened = []

    def run_page(self, *args, opens=True):
        out = io.StringIO()
        with mock.patch.object(page.webbrowser, 'open', lambda url: self.opened.append(url) or opens), \
             mock.patch.object(page.ThreadingHTTPServer, 'serve_forever', lambda web: None), \
             contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = page.main(list(args))
        return code, out.getvalue()

    def test_criterion_2_a_star_on_an_added_game_or_one_with_a_copy_saves_its_catalog_name(self):
        self.ok('add', self.file('my game.nes', NES))
        catalog = [*FACTORY, factory(10, 'Old Game', 'NES', 9, '.nes', 'roms', 'Old Game', copy=['a.bin', 'roms/Old Game.nes'])]
        self.write_catalog(catalog)
        rows = catalog + [build.added_row(g) for g in build.read_added(self.data / 'added.json')['games']]
        web = self.serve()
        for id in (10, 100000):
            self.star(web, id, True)
        self.assertEqual({i: c['game'] for i, c in self.saved().items()},
                         {str(r['id']): r['game'] for r in rows if r['id'] in (10, 100000)})
        self.assertEqual(self.saved()['10']['game'], 'Old Game')        # on the card it is OldGame
        self.assertEqual(build.stale(rows, build.read_changes(self.changes)), [])

    def test_criterion_1_each_tab_has_the_rows_of_the_database_that_build_py_writes_in_order(self):
        self.ok('add', self.file('mine.nes', NES), '--cat', 'Peleas')
        folder = self.read_from_card('kof98', 'mario')      # before the saved changes, which win over it
        self.ok('cat', '4', 'Peleas')
        self.ok('unfav', '6')
        self.ok('fav', '5')                                 # a favourite in Deportes
        code, text = self.run_page('--favs', folder)
        self.assertEqual(code, 0, text)
        rows = self.built(folder)
        state = self.state()
        ids = {**{r['game']: r['id'] for r in FACTORY}, 'mine': 100000}
        where = lambda test: [ids[name] for name, row in rows.items() if test(row)]
        expected = [('Todos', where(lambda r: True)), ('Favoritos', where(lambda r: r['extra_info'] == build.FAV))]
        for button, (kind, extra) in build.buttons().items():
            expected.append((button, where(lambda r: r['game_type'] == kind and (not extra or r['extra_info'] == extra))))
        tabs = [(name, [state['games'][i]['id'] for i in at]) for name, at in state['tabs']]
        self.assertEqual(tabs, expected)
        tabs = dict(tabs)
        self.assertEqual((tabs['Favoritos'], tabs['Deportes'], tabs['Peleas']), ([1, 5], [7], [4, 100000]))
        self.assertIn(5, tabs['Otros'])
        self.assertEqual(state['notice'], '')

    def test_criterion_1_search_finds_the_games_of_pandora_matches_by_any_part_of_a_name(self):
        self.ok('add', self.file('anil.nes', NES), '--title', 'Pokémon Añil')
        state = self.state()
        catalog = build.with_added(FACTORY, build.read_added(self.data / 'added.json'), self.data / 'added')
        games = pandora.visible(catalog, {})
        for text, found in (('tal sl', {7, 8}), ('slug2', {8}), ('yzo', {4}), ('GRYZOR', {4}), ('on an', {100000}),
                            ('pokemon', {100000}), ('AÑIL', {100000}), ('o', None), ('driver', set()), ('?!', set()),
                            ('zelda', set())):
            with self.subTest(text):
                query = glued(text)         # the page does the same to what is typed
                shown = {g['id'] for g in state['games'] if query and any(query in key for key in g['keys'])}
                self.assertEqual(shown, {r['id'] for r in pandora.matches(text, games)})
                if found is not None:
                    self.assertEqual(shown, found)

    def test_criterion_5_a_signal_to_page_py_waits_for_the_card_and_a_second_one_does_not_cut_the_wait(self):
        numbers = signal.SIGINT, signal.SIGTERM, signal.SIGHUP

        def unexpected(number, frame):
            raise AssertionError(f'page.py left signal {number} unhandled')

        for number in numbers:
            self.addCleanup(signal.signal, number, signal.getsignal(number))
        for number in numbers:
            with self.subTest(number.name):
                for other in numbers[1:]:
                    signal.signal(other, unexpected)
                signal.signal(signal.SIGINT, signal.default_int_handler)
                ended, webs = [], []

                def runner(argv, env):
                    time.sleep(.2)
                    os.kill(os.getpid(), number)         # while page.py is waiting
                    time.sleep(.2)
                    ended.append(True)
                    return 1, 'PARADO: x\n', ''

                def serve_forever(web):
                    webs.append(web)
                    web.jobs.runner = runner
                    self.assertEqual(web.jobs.start('read')[0], 202)
                    signal.raise_signal(number)

                out = io.StringIO()
                with mock.patch.object(card, 'plugged', lambda kind: ['disk4']), \
                     mock.patch.object(page.webbrowser, 'open', lambda url: True), \
                     mock.patch.object(page.ThreadingHTTPServer, 'serve_forever', serve_forever), \
                     mock.patch.object(sys, 'argv', ['page.py']), \
                     contextlib.redirect_stdout(out), contextlib.redirect_stderr(out), \
                     self.assertRaises(SystemExit) as end:
                    runpy.run_path(str(ROOT / 'page.py'), run_name='__main__')
                self.assertEqual((end.exception.code, ended), (1, [True]), out.getvalue())      # the card stopped
                self.assertIn('PARADO: x', out.getvalue())
                self.assertEqual(webs[0].jobs.state['busy'], False)
                self.assertIn('No la saques', out.getvalue())

    def test_criterion_5_game_and_theme_go_together_and_reach_the_server(self):
        built = []
        make = page.server
        with mock.patch.object(page, 'server', lambda folder, build=None: built.append(build) or make(folder, build)):
            self.assertEqual(self.run_page('--game', 'g', '--theme', 't')[0], 0)
        self.assertEqual(built, [(os.path.abspath('g'), os.path.abspath('t'))])
        with self.assertRaises(SystemExit):
            self.run_page('--game', 'g')

    def test_without_a_read_of_the_card_the_marks_are_those_of_the_catalog_and_it_says_so(self):
        self.write_catalog([dict(r, fav=r['id'] == 4) for r in FACTORY])
        code, text = self.run_page()
        self.assertEqual(code, 0, text)
        self.assertIn('catálogo', text)
        state = self.state()
        self.assertEqual(self.marked(state), {4})
        self.assertIn('catálogo', state['notice'])
        web = self.opened[0]
        self.assertRegex(web, r'^http://127\.0\.0\.1:\d+/[\w-]{32,}/$')
        self.assertNotIn(web.split('/')[3], text)

    def test_a_saved_change_of_another_game_with_that_id_gives_no_star_and_warns(self):
        self.changes.write_text('{"4": {"game": "other", "fav": true}}')
        code, text = self.run_page()
        self.assertEqual(code, 0, text)
        self.assertIn("ahora es 'contra'", text)
        self.assertEqual(self.marked(self.state()), set())

    def test_an_added_game_removed_but_still_marked_on_the_card_does_not_stop_it(self):
        self.ok('add', self.file('mine.nes', NES))
        folder = self.read_from_card('mine', 'kof97')
        self.ok('remove', '100000')
        code, text = self.run_page('--favs', folder)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.marked(self.state()), {5})

    def test_the_address_is_printed_when_the_browser_does_not_open(self):
        code, text = self.run_page(opens=False)
        self.assertEqual(code, 0, text)
        self.assertIn(self.opened[0], text)

    def test_favs_is_kept_for_the_next_runs(self):
        folder = Path(self.read_from_card('kof97'))
        self.assertEqual(self.run_page('--favs', str(folder))[0], 0)
        for name in ('games4000.db', 'config.bin'):
            self.assertEqual((self.data / 'last-read' / name).read_bytes(), (folder / name).read_bytes(), name)
        shutil.rmtree(folder)
        self.assertEqual(self.run_page()[0], 0)
        self.assertEqual(self.marked(self.state()), {5})
        self.assertEqual(sorted(p.name for p in self.data.glob('last-read*')), ['last-read'])

    def test_a_bad_favs_folder_stops_and_leaves_the_last_copy(self):
        self.assertEqual(self.run_page('--favs', self.read_from_card('kof97'))[0], 0)
        good = Path(self.read_from_card('mario'))
        bad = self.temp / 'bad'
        for name, content in (('config.bin', None), ('config.bin', b'short'), ('games4000.db', None), ('games4000.db', b'not a db')):
            with self.subTest(name, content=content):
                shutil.rmtree(bad, ignore_errors=True)
                shutil.copytree(good, bad)
                (bad / name).unlink() if content is None else (bad / name).write_bytes(content)
                before = snapshot(self.data)
                code, text = self.run_page('--favs', str(bad))
                self.assertEqual(code, 1, text)
                self.assertIn(str(bad), text)
                self.assertEqual(snapshot(self.data), before)
        self.assertEqual(len(self.opened), 1)

    def test_a_copy_cut_between_its_renames_keeps_a_whole_pair(self):
        self.assertEqual(self.run_page('--favs', self.read_from_card('kof97'))[0], 0)
        rename = os.rename

        def cut(source, target):
            if Path(source).name == 'last-read.new':
                raise OSError('cut')
            rename(source, target)

        newer = self.read_from_card('mario')
        with mock.patch.object(page.os, 'rename', cut):
            self.assertEqual(self.run_page('--favs', newer)[0], 1)
        self.assertEqual(self.marked(self.state()), {5})
        self.assertEqual(self.run_page('--favs', newer)[0], 0)
        self.assertEqual(self.marked(self.state()), {1})

    def test_a_data_folder_inside_the_original_is_refused(self):
        inside = self.original / 'empty'
        shutil.copyfile(self.data / 'catalog.json', inside / 'catalog.json')
        folder = self.read_from_card('kof97')
        before = snapshot(self.temp)
        with mock.patch.dict(os.environ, {'PANDORA_DATA': str(inside)}):
            code, text = self.run_page('--favs', folder)
        self.assertEqual(code, 1, text)
        self.assertIn('protegida', text)
        self.assertEqual(snapshot(self.temp), before)


if __name__ == '__main__':
    unittest.main()
