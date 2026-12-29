"""card.py write --build: the original card written again, on the fake disks of test_card.py."""
import contextlib
import json
import os
import shutil
import sqlite3
import struct
import sys
import unittest
from pathlib import Path
from unittest import mock

from test_card import INFO, ORIGINAL, WHOLE, Base, FakeDisk, config, database, tree
from test_build import PIL, card as game_folder, game

import build
import card
import classics
import pandora

# ids in this order are the positions of the card. contra is a favourite of the catalog, galaga is not.
GAMES = [game(1, 'contra', fav=True), game(2, 'galaga'), game(3, 'tetris', recent=0), game(4, 'mario', recent=1)]
CONTRA, GALAGA, TETRIS, MARIO = 'contra', 'galaga', 'tetris', 'mario'


class Update(Base):
    """write --card original --build GAME THEME: the package is built here, with what is on the card."""
    def setUp(self):
        super().setUp()
        self.game, self.theme = self.tmp / 'GAME', self.tmp / 'theme'
        game_folder(self.game, GAMES)
        (self.game / 'config.bin').write_bytes(config(1, 0, 0, 0))
        for language in build.LANGS:
            folder = self.theme / f'dx.{language}.1280x720'
            folder.mkdir(parents=True)
            (folder / 'info.json').write_text('{"theme": 1}')
        self.factory = {'games4000.db': (self.game / 'games4000.db').read_bytes(), 'config.bin': config(1, 0, 0, 0),
                        'rcp_roms': b'0\n', INFO: b'{"factory": 1}', 'roms/keep.zip': b'a rom the script never touches'}
        self.changes = self.data / 'changes.json'
        self.set_catalog(GAMES)
        for patch in (mock.patch.object(classics, 'apply', lambda catalog: catalog), mock.patch.dict(sys.modules, {'PIL': PIL}),
                      mock.patch.dict(os.environ, {'HOME': str(self.tmp / 'home')})):
            patch.start()
            self.addCleanup(patch.stop)

    def set_catalog(self, games):
        (self.data / 'catalog.json').write_text(json.dumps(games))

    def save_changes(self, **favs):
        """contra=False, galaga=True: the marks saved on the Mac."""
        ids = {r['game']: str(r['id']) for r in GAMES}
        self.changes.write_text(json.dumps({ids[name]: {'game': name, 'fav': fav} for name, fav in favs.items()}))

    def saved_changes(self):
        return json.loads(self.changes.read_text()) if self.changes.exists() else {}

    def original(self, **more):
        return self.plug(size=ORIGINAL, files=self.factory, **more)

    def update(self, *more):
        return self.run_card('write', '--card', 'original', '--build', self.game, self.theme, *more)

    def written(self, **more):
        """A card written once, with no saved change."""
        disk = self.original(**more)
        self.assertEqual(self.update(), 0, self.out)
        return disk

    def on_card(self, disk):
        """name -> its four numbers, and the names of the recent games."""
        db = sqlite3.connect((disk['part'] / 'games4000.db').resolve().as_uri() + '?mode=ro&immutable=1', uri=True)
        names = [name for name, in db.execute('select game from tbl_game order by id')]
        db.close()
        records = dict(zip(names, struct.iter_unpack('<4i', (disk['part'] / 'config.bin').read_bytes())))
        return records, [names[int(n)] for n in (disk['part'] / 'rcp_roms').read_text().split()]

    def marked(self, disk):
        return {name for name, record in self.on_card(disk)[0].items() if record[1]}

    def play(self, disk, marked=None, settings=None, recents=None):
        """What the console changes: config.bin and rcp_roms, by position."""
        records, _ = self.on_card(disk)
        names = list(records)
        rows = [[first, int(name in marked) if marked is not None else mark, third, fourth]
                for name, (first, mark, third, fourth) in records.items()]
        for name, values in (settings or {}).items():
            rows[names.index(name)][2:] = values
        (disk['part'] / 'config.bin').write_bytes(b''.join(struct.pack('<4i', *row) for row in rows))
        if recents is not None:
            (disk['part'] / 'rcp_roms').write_text(''.join(f'{names.index(name)}\n' for name in recents))

    def snapshot(self, disk):
        return tree(disk['part'])

    def refused_update(self, disk, says, *more):
        """Nothing on the card changes and it is left ready."""
        before = tree(disk['part']), self.saved_changes()
        disk['log'].clear()
        self.assertEqual(self.update(*more), 1, self.out)
        self.assertIn(says, self.out)
        self.assertEqual((tree(disk['part']), self.saved_changes()), before)
        self.assertNotIn(('mount', 'rw'), disk['log'])
        self.assert_ready(disk)

    def cut_copy(self, disk, *more, action=None):
        """The write (or action) dies at its first file on the card."""
        replace = card.os.replace

        def cut(src, dst):
            if Path(dst).is_relative_to(disk['part']):
                raise OSError('cut')
            replace(src, dst)

        with mock.patch.object(card.os, 'replace', cut):
            self.assertEqual(action() if action else self.update(*more), 1, self.out)


class Merge(Update):
    def test_criterion_5_contra_unmarked_on_the_console_and_galaga_marked_on_the_mac(self):
        disk = self.written()
        self.assertEqual(self.marked(disk), {CONTRA})
        self.play(disk, marked=[])
        self.save_changes(galaga=True)
        self.assertEqual(self.update(), 0, self.out)
        self.assertEqual(self.marked(disk), {GALAGA})
        self.assert_ready(disk)

    def test_the_mac_wins_for_the_same_game(self):
        disk = self.written()
        self.play(disk, marked=[GALAGA])
        self.save_changes(galaga=False, contra=True)
        self.assertEqual(self.update(), 0, self.out)
        self.assertEqual(self.marked(disk), {CONTRA})

    def test_the_recents_and_settings_of_the_card_are_kept(self):
        disk = self.written()
        self.play(disk, settings={MARIO: (7, 8)}, recents=[GALAGA, CONTRA])
        self.assertEqual(self.update(), 0, self.out)
        records, recents = self.on_card(disk)
        self.assertEqual((records[MARIO][2:], recents), ((7, 8), [GALAGA, CONTRA]))

    def test_the_first_write_reads_nothing_from_the_card(self):
        disk = self.original()
        self.assertEqual(self.update(), 0, self.out)
        self.assertEqual(self.on_card(disk)[1], [TETRIS, MARIO])      # of the catalog, not the card's "0"
        self.assertFalse((self.saves()[0] / 'card').exists())

    def test_the_package_built_is_kept_with_the_save(self):
        disk = self.written()
        save, = self.saves()
        self.assertEqual(tree(save / 'package'), {rel: data for rel, data in tree(disk['part']).items() if rel != 'roms/keep.zip'
                                                  and rel != 'roms'})


class Saving(Update):
    """Criterion 6: what is replaced is saved first, compared, and the card left ready."""
    def test_criterion_6_a_later_write_saves_what_it_replaces(self):
        disk = self.written()
        self.play(disk, settings={MARIO: (7, 8)})
        before = self.snapshot(disk)
        self.save_changes(galaga=True)
        disk['log'].clear()
        self.assertEqual(self.update(), 0, self.out)
        saved = tree(self.saves()[-1] / 'files')
        self.assertEqual({rel: data for rel, data in saved.items() if data is not None},
                         {rel: data for rel, data in before.items() if data is not None and rel in saved})
        self.assertIn('config.bin', saved)
        self.assertEqual([entry[1] for entry in disk['log'] if entry[0] == 'type'], [0x0C, 0x83])
        self.assertEqual(disk['log'][1:4], [('type', 0x0C), ('unmount',), ('mount', 'ro')])
        self.assert_ready(disk)

    def test_the_whole_card_is_not_read_again(self):
        disk = self.written()
        with mock.patch.object(FakeDisk, 'chunks', side_effect=AssertionError('read whole')):
            self.assertEqual(self.update(), 0, self.out)
        self.assert_ready(disk)

    def test_a_backup_that_fails_stops_before_writing(self):
        for part in ('card', 'files', 'package'):
            with self.subTest(part):
                shutil.rmtree(self.data / 'copias-tarjeta', ignore_errors=True)
                disk = self.written()
                write = card.write_synced
                with mock.patch.object(card, 'write_synced',
                                       lambda path, data: write(path, b'bad' if part in Path(path).parts else data)):
                    self.refused_update(disk, 'PARADO')

    def test_a_written_file_that_differs_is_not_reported_as_done(self):
        disk = self.written()
        self.save_changes(galaga=True)

        def lose_a_write():
            if disk['mounted'] == 'rw':
                (disk['part'] / INFO).write_bytes(b'garbage')

        disk['on_unmount'] = lose_a_write
        self.assertEqual(self.update(), 1, self.out)
        self.assertIn(INFO, self.out)
        self.assertEqual(self.states()[-1], 'writing')
        self.assertEqual(self.saved_changes(), {'2': {'game': GALAGA, 'fav': True}})
        self.assert_ready(disk)


class Accepted(Update):
    """Which written card is taken as the one of the last write."""
    def refused_change(self, rel, data, says=None, disk=None):
        disk = disk or self.written()
        if data is None:
            (disk['part'] / rel).unlink()
        else:
            (disk['part'] / rel).parent.mkdir(exist_ok=True)
            (disk['part'] / rel).write_bytes(data)
        self.refused_update(disk, says or rel)
        self.assertIn('tampoco es igual a su imagen', self.out)
        self.assertNotIn('ya se escribió', self.out)
        shutil.rmtree(self.data / 'copias-tarjeta')

    def test_a_file_of_the_last_write_that_changed_or_is_gone_stops_it(self):
        other = database('contra', 'galaga', 'tetris', 'other')
        for rel, data in ((INFO, b'changed'), (INFO, None), ('games4000.db', other), ('dx.sp.1280x720/info.json', b'x')):
            with self.subTest(rel=rel, data=data and data[:8]):
                self.refused_change(rel, data)

    def test_a_game_list_that_is_missing_or_unreadable_is_named(self):
        """Its rows cannot be counted: the shapes of the other two files are not looked at."""
        for data in (None, b'not a database'):
            with self.subTest(data):
                self.refused_change('games4000.db', data, says='cambió: games4000.db')

    def test_the_image_check_reads_the_card_unmounted_and_saves_it_read_only_again(self):
        self.written()
        disk = self.original()      # put back to factory
        chunks, write, reading, saving = FakeDisk.chunks, card.write_synced, [], set()

        def spy_chunks(fake):
            reading.append(fake.it['mounted'])
            return chunks(fake)

        def spy_write(path, data):
            if 'files' in Path(path).parts:
                saving.add(disk['mounted'])
            write(path, data)

        with mock.patch.object(FakeDisk, 'chunks', spy_chunks), mock.patch.object(card, 'write_synced', spy_write):
            self.assertEqual(self.update(), 0, self.out)
        self.assertEqual((reading, saving), ([None], {'ro'}))

    def test_a_card_that_passed_by_its_image_has_no_marks_to_lose(self):
        self.written()
        (self.saves()[0] / 'files' / 'config.bin').unlink()     # the old save, to compare with, is damaged
        self.original()
        self.assertEqual(self.update(), 0, self.out)
        self.assertNotIn('se van a perder', self.out)

    def test_config_and_recents_must_have_the_right_shape(self):
        for rel, data in (('config.bin', config(1, 0, 0)), ('config.bin', None), ('rcp_roms', None), ('rcp_roms', b'4\n'),
                          ('rcp_roms', b'-1\n'), ('rcp_roms', b'junk\n'), ('rcp_roms', b'\xff\n')):
            with self.subTest(rel=rel, data=data):
                self.refused_change(rel, data)

    def test_the_last_position_and_no_recents_are_a_right_shape(self):
        disk = self.written()
        for recents in (b'3\n', b''):
            (disk['part'] / 'rcp_roms').write_bytes(recents)
            self.assertEqual(self.update(), 0, self.out)

    def test_a_file_of_an_older_package_is_still_expected(self):
        more = self.theme / 'dx.en.1280x720' / 'old.aus'
        more.write_bytes(b'only in the first package')
        disk = self.written()
        more.unlink()
        self.assertEqual(self.update(), 0, self.out)
        self.refused_change('dx.en.1280x720/old.aus', b'x', disk=disk)

    def test_after_an_undo_the_card_has_what_was_restored(self):
        disk = self.written()
        self.save_changes(galaga=True)
        more = self.theme / 'dx.en.1280x720' / 'new.aus'
        more.write_bytes(b'added by the second write')
        self.assertEqual(self.update(), 0, self.out)
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual(self.update(), 0, self.out)
        self.assertEqual(self.marked(disk), {CONTRA, GALAGA})
        self.assertEqual(self.undo('original'), 0, self.out)
        self.refused_change('dx.en.1280x720/new.aus', b'added by the second write', disk=disk)

    def test_after_an_undone_first_write_a_changed_factory_file_still_stops_it(self):
        disk = self.written()
        self.assertEqual(self.undo('original'), 0, self.out)
        self.refused_change(INFO, b'changed', disk=disk)

    def test_a_card_put_back_to_factory_passes_by_its_image(self):
        disk = self.written()
        disk = self.original()
        self.assertEqual(self.update(), 0, self.out)
        self.assertEqual(self.states(), ['done', 'done'])
        self.assertFalse((self.saves()[-1] / 'card').exists())
        self.assert_ready(disk)

    def test_after_a_factory_restore_the_writes_before_it_are_forgotten(self):
        more = self.theme / 'dx.en.1280x720' / 'old.aus'
        more.write_bytes(b'only in the package before the restore')
        self.written()
        more.unlink()
        disk = self.original()      # put back to factory outside this script
        self.assertEqual(self.update(), 0, self.out)
        self.assertEqual(self.update(), 0, self.out)
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual(self.update(), 0, self.out)
        self.assert_ready(disk)

    def test_a_package_by_hand_on_a_restored_card_also_forgets_them(self):
        more = self.theme / 'dx.en.1280x720' / 'old.aus'
        more.write_bytes(b'only in the package before the restore')
        self.written()
        hand = self.tmp / 'hand'
        shutil.copytree(self.saves()[0] / 'package', hand)
        (hand / 'dx.en.1280x720' / 'old.aus').unlink()
        more.unlink()
        disk = self.original()
        self.assertEqual(self.write('original', package=hand), 0, self.out)
        self.assertEqual(self.update(), 0, self.out)
        self.assert_ready(disk)

    def test_after_a_restore_an_undone_write_is_the_factory_list_again(self):
        self.written()
        self.assertEqual(self.update(), 0, self.out)
        disk = self.original()
        self.assertEqual(self.update(), 0, self.out)
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual(self.update(), 0, self.out)
        self.assertFalse((self.saves()[-1] / 'card').exists())
        self.assert_ready(disk)

    def test_another_volume_is_not_taken_for_the_card(self):
        disk = self.written()
        raw = disk['raw'].read_bytes()
        disk['raw'].write_bytes(raw[:579] + b'\x01\x02\x03\x04' + raw[583:])
        self.refused_update(disk, 'no es igual a su imagen')

    def test_another_size_is_not_taken_for_the_card(self):
        disk = self.written()
        disk['size'] = ORIGINAL - 512
        self.refused_update(disk, 'no encuentro')

    def test_a_journal_that_never_reached_writing_accepts_no_card(self):
        disk = self.original()
        self.stop_while_saving_update()
        self.assertEqual(self.states(), ['saving'])
        disk['raw'].write_bytes(WHOLE + b'used')
        self.refused_update(disk, 'no es igual')
        self.assertEqual(self.states(), ['cancelled'])
        self.refused_update(disk, 'no es igual')

    def stop_while_saving_update(self):
        with mock.patch.object(card, 'save_card', side_effect=OSError('pulled')):
            self.assertEqual(self.update(), 1, self.out)

    def test_a_rehearsal_does_not_count_for_the_real_card(self):
        disk = self.original(bus='Disk Image')
        self.assertEqual(self.update('--image', 'disk4'), 0, self.out)
        disk['bus'] = 'USB'
        self.refused_update(disk, 'no es igual a su imagen')

    def test_the_old_way_is_only_for_a_factory_card(self):
        disk = self.written()
        before = self.snapshot(disk)
        self.assertEqual(self.write('original'), 1, self.out)
        self.assertIn('--build', self.out)
        self.assertEqual(self.snapshot(disk), before)

    def test_after_an_undone_first_write_the_catalog_is_used_and_lost_marks_are_announced(self):
        disk = self.written()
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual(self.update(), 0, self.out)
        self.assertNotIn('se van a perder', self.out)
        self.assertEqual(self.undo('original'), 0, self.out)
        (disk['part'] / 'config.bin').write_bytes(config(1, 0, 0, 1))
        self.assertEqual(self.update(), 0, self.out)
        self.assertIn('se van a perder', self.out)
        self.assertEqual(self.marked(disk), {CONTRA})
        self.assertFalse((self.saves()[-1] / 'card').exists())


class Consumed(Update):
    """A saved favourite stops counting once it is on the real original card."""
    CHANGES = {'2': {'game': GALAGA, 'fav': True, 'cat': 'Naves'}, '1': {'game': CONTRA, 'fav': False},
               '3': {'game': TETRIS, 'cat': 'Peleas'}}

    def setUp(self):
        super().setUp()
        self.changes.write_text(json.dumps(self.CHANGES))

    KEPT = {'2': {'game': GALAGA, 'cat': 'Naves'}, '3': {'game': TETRIS, 'cat': 'Peleas'}}

    def test_only_fav_is_consumed_and_an_entry_left_with_only_the_game_goes(self):
        disk = self.original()
        self.assertEqual(self.update(), 0, self.out)
        self.assertEqual(self.saved_changes(), self.KEPT)
        self.assertEqual(self.marked(disk), {GALAGA})
        journal = json.loads((self.saves()[0] / 'journal.json').read_text())
        self.assertEqual(journal['favs'], {'2': {'game': GALAGA, 'fav': True}, '1': {'game': CONTRA, 'fav': False}})

    def test_a_rehearsal_or_a_package_built_by_hand_consumes_nothing(self):
        disk = self.original(bus='Disk Image')
        self.assertEqual(self.update('--image', 'disk4'), 0, self.out)
        self.assertEqual(self.saved_changes(), self.CHANGES)
        disk = self.plug(size=ORIGINAL)
        self.assertEqual(self.write('original'), 0, self.out)
        self.assertEqual(self.saved_changes(), self.CHANGES)

    def test_a_value_changed_meanwhile_is_kept(self):
        disk = self.original()
        newer = {'2': {'game': GALAGA, 'fav': False}, '1': {'game': 'another', 'fav': False}}
        compare = card.compare

        def then_change(*args):
            compare(*args)
            self.changes.write_text(json.dumps(newer))

        with mock.patch.object(card, 'compare', then_change):
            self.assertEqual(self.update(), 0, self.out)
        self.assertEqual(self.saved_changes(), newer)

    def test_it_is_consumed_after_the_card_is_ready_and_before_done_under_the_lock(self):
        disk = self.original()
        seen, locked, replace = [], pandora.locked, card.os.replace

        def spy_lock(folder):
            seen.append(('lock', Path(folder)))
            return locked(folder)

        def spy(src, dst):
            if Path(dst) == self.changes:
                seen.append(('changes', disk['raw'].read_bytes()[482], self.states()[-1]))
            replace(src, dst)

        with mock.patch.object(pandora, 'locked', spy_lock), mock.patch.object(card.os, 'replace', spy):
            self.assertEqual(self.update(), 0, self.out)
        self.assertEqual(seen, [('lock', self.data), ('lock', self.data), ('changes', 0x83, 'writing')])

    def test_the_file_stays_the_owners(self):
        self.original()
        given, synced, write = [], [], card.write_synced

        def spy(path, data):
            synced.append(Path(path).name)
            write(path, data)

        with mock.patch.object(card.os, 'chown', lambda path, *ids: given.append((Path(path).name, ids))), \
                mock.patch.object(card, 'write_synced', spy):
            self.assertEqual(self.update(), 0, self.out)
        self.assertIn('changes.json.new', synced)
        owner = (self.changes.stat().st_uid, self.changes.stat().st_gid)
        self.assertIn(('changes.json.new', owner), given)

    def test_a_cut_before_the_end_removes_nothing_and_finishing_it_does(self):
        disk = self.original()
        self.cut_copy(disk)
        self.assertEqual(self.saved_changes(), self.CHANGES)
        self.assertEqual(self.update(), 0, self.out)
        self.assertEqual(self.saved_changes(), self.KEPT)

    def test_criterion_7_undo_puts_them_back(self):
        disk = self.original()
        self.assertEqual(self.update(), 0, self.out)
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual(self.saved_changes(), self.CHANGES)
        self.assertEqual({rel: data for rel, data in self.snapshot(disk).items() if data is not None}, self.factory)
        self.assertNotIn('No volví', self.out)

    def test_undo_keeps_a_newer_value_and_skips_a_game_that_is_gone(self):
        self.original()
        self.assertEqual(self.update(), 0, self.out)
        self.changes.write_text(json.dumps({'2': {'game': GALAGA, 'fav': False}}))
        self.set_catalog([r for r in GAMES if r['game'] != CONTRA])
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual(self.saved_changes(), {'2': {'game': GALAGA, 'fav': False}})
        for words in (f'{GALAGA} (tiene un cambio más nuevo)', f'{CONTRA} (ya no está)'):
            self.assertIn(words, self.out)
        self.assertEqual(self.states(), ['undone'])

    def test_undo_skips_an_id_that_is_now_another_game_in_the_saved_file(self):
        self.original()
        self.assertEqual(self.update(), 0, self.out)
        self.changes.write_text(json.dumps({'1': {'game': 'another', 'cat': 'Naves'}}))
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual(self.saved_changes()['1'], {'game': 'another', 'cat': 'Naves'})

    def test_undo_puts_them_back_under_the_lock(self):
        self.original()
        self.assertEqual(self.update(), 0, self.out)
        seen, locked, replace = [], pandora.locked, card.os.replace

        @contextlib.contextmanager
        def spy_lock(folder):
            with locked(folder):
                seen.append('locked')
                yield
                seen.append('unlocked')

        def spy(src, dst):
            if Path(dst) == self.changes:
                seen.append('changes')
            replace(src, dst)

        with mock.patch.object(pandora, 'locked', spy_lock), mock.patch.object(card.os, 'replace', spy):
            self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual(seen, ['locked', 'changes', 'unlocked'])

    def test_undo_of_a_cut_write_leaves_them(self):
        disk = self.original()
        self.cut_copy(disk)
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual(self.saved_changes(), self.CHANGES)


class CardReady(Update):
    """Once the card is compared and closed, a failure on the computer is not told as a half written card."""
    PENDING = {'2': {'game': GALAGA, 'fav': True}}

    def pending(self):
        disk = self.original()
        self.save_changes(galaga=True)
        return disk

    def told_ready(self, disk, code):
        self.assertEqual(code, 1, self.out)
        self.assertIn('La tarjeta está lista', self.out)
        self.assertNotIn('a medias', self.out)
        self.assertNotIn('No cambié', self.out)
        self.assert_ready(disk)

    def test_criterion_2_a_write_that_cannot_update_the_changes_ends_done_with_a_warning(self):
        for error in (OSError('disk full'), ValueError('changes.json is damaged')):
            with self.subTest(error):
                shutil.rmtree(self.data / 'copias-tarjeta', ignore_errors=True)
                disk = self.pending()
                with mock.patch.object(card, 'save_changes', side_effect=error):
                    self.assertEqual(self.update(), 0, self.out)
                for words in ('la tarjeta está lista', 'no pude actualizar changes.json', str(error), 'LISTO'):
                    self.assertIn(words, self.out)
                self.assertEqual((self.states(), self.saved_changes()), (['done'], self.PENDING))
                self.assert_ready(disk)
                self.assertEqual(self.update(), 0, self.out)     # the next write applies and consumes them
                self.assertEqual((self.marked(disk), self.saved_changes()), ({CONTRA, GALAGA}, {}))

    def test_criterion_2_ctrl_c_while_waiting_for_the_lock(self):
        disk, locked, calls = self.pending(), pandora.locked, []

        def waiting(folder):
            calls.append(folder)
            if len(calls) == 2:     # the first one reads what the build needs
                raise KeyboardInterrupt
            return locked(folder)

        with mock.patch.object(pandora, 'locked', waiting):
            self.told_ready(disk, self.update())
        self.assertIn('No actualicé changes.json', self.out)
        self.assertEqual(self.saved_changes(), self.PENDING)
        self.assertEqual(self.update(), 0, self.out)
        self.assertEqual((self.states(), self.saved_changes()), (['done'], {}))

    def test_criterion_2_a_journal_that_cannot_say_done(self):
        disk, write = self.pending(), card.Saves.write

        def full(folder, journal):
            if journal['state'] == 'done':
                raise OSError('disk full')
            write(folder, journal)

        with mock.patch.object(card.Saves, 'write', staticmethod(full)):
            self.told_ready(disk, self.update())
        self.assertIn('disk full', self.out)
        self.assertNotIn('No actualicé', self.out)      # it was updated
        self.assertEqual((self.states(), self.saved_changes()), (['writing'], {}))
        self.assertEqual(self.update(), 0, self.out)
        self.assertEqual(self.states(), ['done'])

    def test_criterion_2_an_undo_that_cannot_put_the_favourites_back_has_to_be_repeated(self):
        disk = self.pending()
        self.assertEqual(self.update(), 0, self.out)
        with mock.patch.object(card, 'save_changes', side_effect=OSError('disk full')):
            self.told_ready(disk, self.undo('original'))
        for words in ('No actualicé changes.json', 'disk full', '"undo"'):
            self.assertIn(words, self.out)
        self.assertEqual(self.states(), ['undoing'])
        self.assertEqual(self.update(), 1, self.out)    # the card is ready: it is not told as half written now either
        self.assertIn('ejecuta "undo" antes de jugar', self.out)
        self.assertNotIn('a medias', self.out)
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual((self.states(), self.saved_changes()), (['undone'], self.PENDING))

    def test_criterion_2_an_undo_that_cannot_say_undone(self):
        disk, write = self.pending(), card.Saves.write
        self.assertEqual(self.update(), 0, self.out)

        def full(folder, journal):
            if journal['state'] == 'undone':
                raise OSError('disk full')
            write(folder, journal)

        with mock.patch.object(card.Saves, 'write', staticmethod(full)):
            self.told_ready(disk, self.undo('original'))
        self.assertNotIn('No actualicé', self.out)
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual((self.states(), self.saved_changes()), (['undone'], self.PENDING))

    def test_criterion_2_a_card_that_could_not_be_closed_is_never_called_ready(self):
        write_sector = FakeDisk.write_sector

        def stays_open(fake, data):
            if data[482] == 0x0C:
                write_sector(fake, data)

        for command in ('write', 'undo'):
            with self.subTest(command):
                shutil.rmtree(self.data / 'copias-tarjeta', ignore_errors=True)
                disk = self.pending()
                if command == 'undo':
                    self.assertEqual(self.update(), 0, self.out)
                with mock.patch.object(FakeDisk, 'write_sector', stays_open):
                    self.assertEqual(self.update() if command == 'write' else self.undo('original'), 1, self.out)
                self.assertIn('NO está lista', self.out)
                self.assertNotIn('La tarjeta está lista', self.out)
                self.assertEqual(disk['raw'].read_bytes()[482], 0x0C)

    def test_ctrl_c_while_ejecting_asks_for_no_repeat(self):
        disk = self.pending()
        with mock.patch.object(FakeDisk, 'eject', side_effect=KeyboardInterrupt):
            self.told_ready(disk, self.update())
        self.assertIn('expúlsala', self.out)
        self.assertNotIn('ejecuta otra vez', self.out)
        self.assertEqual((self.states(), self.saved_changes()), (['done'], {}))


class Resume(Update):
    def cut_update(self):
        disk = self.written()
        self.save_changes(galaga=True)
        self.cut_copy(disk)
        self.assertEqual(self.states()[-1], 'writing')
        return disk

    def test_the_saved_package_is_used_and_newer_favourites_wait(self):
        disk = self.cut_update()
        self.save_changes(galaga=True, tetris=True)
        (self.data / 'catalog.json').write_text('[]')
        with mock.patch.object(build, 'build', side_effect=AssertionError('built again')):
            self.assertEqual(self.update(), 0, self.out)
        self.assertIn('próxima', self.out)
        self.assertEqual(self.marked(disk), {CONTRA, GALAGA})
        self.assertEqual(self.saved_changes(), {'3': {'game': TETRIS, 'fav': True}})

    def test_a_damaged_or_missing_saved_package_stops_and_names_the_folder(self):
        for damage in (lambda f: (f / INFO).write_bytes(b'broken'), lambda f: (f / INFO).unlink(), shutil.rmtree):
            shutil.rmtree(self.data / 'copias-tarjeta', ignore_errors=True)
            disk = self.cut_update()
            save = self.saves()[-1]
            damage(save / 'package')
            self.refused_update(disk, str(save))
            self.assertIn('usa "undo" para volver atrás. Solo si empezaste esta copia sin --build', self.out)

    def test_a_cut_undo_is_finished_with_undo(self):
        disk = self.written()
        self.cut_copy(disk, action=lambda: self.undo('original'))
        self.refused_update(disk, 'undo')
        self.assertEqual(self.states(), ['undoing'])
        self.assertEqual(self.undo('original'), 0, self.out)


class BuildArguments(Update):
    def refused_before_the_disk(self, says, *argv):
        disk = self.original()
        with mock.patch.object(card.Run, 'connect', side_effect=AssertionError('the disk was looked for')):
            self.assertEqual(self.run_card(*argv), 1, self.out)
        self.assertIn(says, self.out)
        self.assertNotIn('the disk was looked for', self.out)
        self.assertEqual(disk['log'], [])
        self.assertEqual(self.saves(), [])

    def build_argv(self, kind='original'):
        return 'write', '--card', kind, '--build', self.game, self.theme

    def test_which_arguments_go_together(self):
        for says, argv in (('solo para la tarjeta original', self.build_argv('test')),
                           ('no los dos', (*self.build_argv(), self.new)),
                           ('falta el paquete', ('write', '--card', 'original')),
                           ('--from', (*self.build_argv(), '--from', self.old))):
            with self.subTest(says):
                self.refused_before_the_disk(says, *argv)

    def test_what_is_needed_to_build_is_checked_before_the_disk(self):
        (self.theme / 'dx.ko.1280x720' / 'info.json').unlink()
        self.refused_before_the_disk('dx.ko', *self.build_argv())
        (self.theme / 'dx.ko.1280x720' / 'info.json').write_text('{}')
        for says, patch in (('Pillow', mock.patch.object(build, 'load_font', side_effect=ImportError('PIL'))),
                            ('ttf', mock.patch.object(build, 'load_font', side_effect=OSError('ttf')))):
            with self.subTest(says), patch:
                self.refused_before_the_disk(says, *self.build_argv())
        for name in ('changes.json', 'added.json', 'catalog.json'):
            with self.subTest(name):
                (self.data / name).write_text('{')
                self.refused_before_the_disk('PARADO', *self.build_argv())
                (self.data / name).unlink()
        self.set_catalog(GAMES)
        (self.game / 'games4000.db').unlink()
        self.refused_before_the_disk('games4000.db', *self.build_argv())

    def test_a_build_that_stops_writes_nothing(self):
        disk = self.written()
        self.changes.write_text(json.dumps({'99': {'game': 'gone', 'fav': True}}))
        self.refused_update(disk, '99')


class UpdateCuts(Update):
    """Every change of a later write fails in turn: finishing it or undoing it always ends whole."""
    def test_every_cut(self):
        def fresh():
            shutil.rmtree(self.data / 'copias-tarjeta', ignore_errors=True)
            self.changes.unlink(missing_ok=True)
            self.fault.arm(0)
            FakeDisk.disks.clear()
            disk = self.written()
            self.play(disk, settings={MARIO: (7, 8)})
            self.save_changes(galaga=True)
            return disk

        disk = fresh()
        before = tree(disk['part'])
        self.assertEqual(self.update(), 0, self.out)
        after = tree(disk['part'])
        pending = {'2': {'game': GALAGA, 'fav': True}}
        for mode, pulled, then in ((m, p, t) for m in ('fail', 'half', 'gone') for p in (False, True) for t in ('write', 'undo')):
            for at in range(1, 200):
                disk = fresh()
                saves = len(self.saves())
                self.fault.arm(at, mode, pulled)
                code = self.update()
                warned = code == 0 and 'no pude actualizar changes.json' in self.out
                if not self.fault.fired:
                    self.assertGreater(at, 10)
                    break
                with self.subTest(at=at, mode=mode, pulled=pulled, then=then):
                    if not pulled:
                        self.assert_ready(disk)
                    self.fault.arm(0)
                    disk['mounted'] = None
                    states = self.states()[saves:]
                    reached = states and 'replaced' in json.loads((self.saves()[-1] / 'journal.json').read_text())
                    if then == 'write':
                        if states != ['done']:
                            self.assertEqual(self.update(), 0, self.out)
                        if warned:      # done, with the favourites still saved: the next write consumes them
                            self.assertEqual((states, self.saved_changes()), (['done'], pending))
                            self.assertEqual(self.update(), 0, self.out)
                        self.assertEqual(tree(disk['part']), after, self.out)
                        self.assertEqual(self.saved_changes(), {})
                    elif reached:
                        self.assertEqual(self.undo('original'), 0, self.out)
                        self.assertEqual(tree(disk['part']), before, self.out)
                        self.assertEqual(self.saved_changes(), pending)
                    else:       # this write changed nothing: an undo would take back the one before
                        self.assertEqual((tree(disk['part']), self.saved_changes()), (before, pending))
                        continue
                    self.assert_ready(disk)
            else:
                self.fail('the sweep did not end')


if __name__ == '__main__':
    unittest.main()
