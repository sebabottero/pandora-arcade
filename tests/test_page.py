"""page.py: what its local server refuses, and the games it sends, against the rows build.py writes."""
import contextlib
import http.client
import io
import json
import os
import shutil
import socket
import threading
import unittest
from pathlib import Path
from unittest import mock

from test_added import FACTORY, NES, Added
from test_build import snapshot
from test_pandora import GAMES, Cli

import build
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

    def get(self, web, rest='', method='GET', secret=None, path=None, **headers):
        headers = {'Host': f'127.0.0.1:{web.server_port}', **headers}
        conn = http.client.HTTPConnection('127.0.0.1', web.server_port, timeout=30)
        conn.putrequest(method, path or f'/{web.secret if secret is None else secret}/{rest}', skip_host=True)
        for name, value in headers.items():
            if value is not None:
                conn.putheader(name, value)
        conn.endheaders()
        answer = conn.getresponse()
        body = answer.read()
        conn.close()
        return answer.status, dict(answer.getheaders()), body.decode()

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

    def marked(self, state):
        return {g['id'] for g in state['games'] if g['fav']}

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
