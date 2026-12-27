"""card.py on fake disks: a folder is the game partition, a small bytes file is the disk. Standard library only.

Nothing here runs diskutil on a real disk or needs root."""
import contextlib
import hashlib
import io
import json
import os
import plistlib
import shutil
import signal
import sqlite3
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import card  # noqa: E402

TEST, ORIGINAL = 63_864_569_856, 31_299_993_600
PART3 = 434176 * 512
INFO, A, B, GBA = ('dx.en.1280x720/info.json', 'dx.en.1280x720/aus/a.aus', 'dx.en.1280x720/aus/b.aus',
                   'romsmgba/Mario_ World.gba')


def database(*names):
    with tempfile.TemporaryDirectory() as folder:
        db = sqlite3.connect(f'{folder}/db')
        db.execute('create table tbl_game(id, game)')
        db.executemany('insert into tbl_game values(?,?)', list(enumerate(names, 1)))
        db.commit()
        db.close()
        return Path(folder, 'db').read_bytes()


def config(*favs, life=3):
    return b''.join(struct.pack('<4i', 0, fav, life, 9) for fav in favs)


OLD = {'games4000.db': database('one', 'two'), 'config.bin': config(1, 0), 'rcp_roms': b'0\n1\n',
       INFO: b'{"old": 1}', A: b'old art ' * 20}
NEW = {'games4000.db': database('two', 'one', 'three'), 'config.bin': config(0, 1, 0), 'rcp_roms': b'1\n',
       INFO: b'{"new": 2}', A: b'new art ' * 25, B: b'more art' * 10, GBA: b'gba rom ' * 30}
CARD = {**OLD, 'roms/keep.zip': b'a rom the script never touches'}
FULL = {**CARD, **NEW}


def make_tree(folder, files):
    for rel, data in files.items():
        path = Path(folder, rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def tree(folder):
    """Every file and folder, so a leftover temp file or an empty new folder shows."""
    return {p.relative_to(folder).as_posix(): p.read_bytes() if p.is_file() else None for p in Path(folder).rglob('*')}


def expected(files):
    with tempfile.TemporaryDirectory() as folder:
        make_tree(folder, files)
        return tree(folder)


def sector(kind=0x83):
    s = bytearray(512)
    s[482] = kind
    s[486:490] = (434176).to_bytes(4, 'little')
    s[510:] = b'\x55\xaa'
    return bytes(s)


BOOT = bytes(67) + bytes.fromhex('d68cb415') + bytes(512 - 71)
WHOLE = sector() + BOOT + b'the rest of the disk'


class Fault:
    """Makes the n-th change (write, replace, delete, mount, unmount, type byte) fail."""
    def __init__(self):
        self.arm(0)

    def arm(self, at, mode='fail', pulled=False, error=OSError):
        self.at, self.mode, self.pulled, self.error = at, mode, pulled, error
        self.count, self.fired, self.dead = 0, False, False

    def hit(self):
        self.count += 1
        if self.count != self.at:
            return False
        self.fired, self.dead = True, self.pulled
        return True

    def step(self):
        if self.hit():
            raise self.error('injected')


class FakeDisk:
    """Stands in for card.Disk. Class state is the Mac: which disks are plugged in."""
    disks = {}

    def __init__(self, name):
        self.it = self.disks[name]

    @classmethod
    def external(cls):
        return [name for name, d in cls.disks.items() if d['external']]

    @classmethod
    def info(cls, name):
        d = cls.disks[name]
        return {'TotalSize': d['size'], 'BusProtocol': d['bus'], 'Internal': d['internal'],
                'RemovableMedia': d['removable']}

    def alive(self):
        if self.it['fault'].dead:
            raise OSError('the card is not there')

    def read(self, offset, size):
        self.alive()
        with open(self.it['raw'], 'rb') as f:
            f.seek({0: 0, PART3: 512}[offset])
            return f.read(size)

    def chunks(self):
        self.alive()
        data = self.it['raw'].read_bytes()
        yield data[:700]
        yield data[700:]

    def write_sector(self, data):
        self.alive()
        self.it['fault'].step()
        self.it['log'].append(('type', data[482]))
        with open(self.it['raw'], 'r+b') as f:
            f.write(data)

    def unmount(self):
        self.alive()
        self.it['fault'].step()
        self.it['log'].append(('unmount',))
        if self.it['on_unmount']:
            self.it['on_unmount']()

    def mount(self):
        self.alive()
        self.it['fault'].step()
        assert self.it['raw'].read_bytes()[482] == 0x0C, 'macOS does not mount a Linux partition'
        self.it['log'].append(('mount',))
        return str(self.it['part'])

    def eject(self):
        self.alive()
        self.it['log'].append(('eject',))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.data = self.tmp / 'data'
        self.data.mkdir()
        self.new, self.old = self.tmp / 'new', self.tmp / 'old'
        make_tree(self.new, NEW)
        make_tree(self.old, OLD)
        self.fault = Fault()
        for patch in (mock.patch.object(card, 'Disk', FakeDisk), mock.patch.object(FakeDisk, 'disks', {}),
                      mock.patch.object(card, 'FIRST_SECTOR_SHA256', hashlib.sha256(sector()).hexdigest()),
                      mock.patch.object(card, 'ORIGINAL_SHA256', hashlib.sha256(WHOLE).hexdigest()),
                      mock.patch.object(card.os, 'geteuid', lambda: 0),
                      mock.patch.object(card.time, 'sleep', lambda seconds: None),
                      mock.patch.dict(os.environ, {'PANDORA_DATA': str(self.data)})):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop('SUDO_UID', None)
        self.inject()

    def inject(self):
        """The writes, replaces and deletes card.py makes on the Mac and on the card go through the fault."""
        fault = self.fault
        write, replace, remove = card.write_synced, os.replace, os.remove

        def bad_write(path, data):
            if fault.hit():
                if fault.mode == 'half':
                    write(path, data[:len(data) // 2])
                raise fault.error('injected')
            write(path, data)

        def bad_replace(src, dst):
            if fault.hit():
                # FAT may lose the atomicity: the target is left half written or gone
                if fault.mode == 'half' and not str(dst).endswith('journal.json'):
                    data = Path(src).read_bytes()
                    Path(dst).write_bytes(data[:len(data) // 2] + bytes(len(data) - len(data) // 2))
                    remove(src)
                elif fault.mode == 'gone' and not str(dst).endswith('journal.json'):
                    Path(dst).unlink(missing_ok=True)
                raise fault.error('injected')
            replace(src, dst)

        def bad_remove(path):
            fault.step()
            remove(path)

        for patch in (mock.patch.object(card, 'write_synced', bad_write), mock.patch.object(card.os, 'replace', bad_replace),
                      mock.patch.object(card.os, 'remove', bad_remove)):
            patch.start()
            self.addCleanup(patch.stop)

    def plug(self, name='disk4', size=TEST, files=CARD, **more):
        part, raw = self.tmp / f'{name}-part', self.tmp / f'{name}-raw'
        shutil.rmtree(part, ignore_errors=True)
        make_tree(part, files)
        raw.write_bytes(WHOLE)
        FakeDisk.disks[name] = dict(size=size, bus='USB', internal=False, removable=True, external=True, part=part,
                                    raw=raw, fault=self.fault, log=[], on_unmount=None) | more
        return FakeDisk.disks[name]

    def run_card(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = card.main([str(a) for a in argv])
        self.out = out.getvalue()
        return code

    def write(self, kind='test', *more, package=None):
        source = ['--from', self.old] if kind == 'test' and '--from' not in more else []
        return self.run_card('write', '--card', kind, package or self.new, *source, *more)

    def undo(self, kind='test', *more):
        return self.run_card('undo', '--card', kind, *more)

    def saves(self):
        root = self.data / 'copias-tarjeta'
        return sorted(p.parent for p in root.glob('*/journal.json')) if root.exists() else []

    def assert_ready(self, disk):
        self.assertEqual(disk['raw'].read_bytes()[:512], sector())

    def assert_nothing_written(self, disk, files=CARD):
        self.assertEqual(tree(disk['part']), expected(files), self.out)
        self.assertNotIn('type', [entry[0] for entry in disk['log']], self.out)
        self.assert_ready(disk)

    def refused(self, disk, *argv, says, files=CARD, **options):
        self.assertEqual(self.write(*argv, **options), 1, self.out)
        self.assertIn(says, self.out)
        self.assert_nothing_written(disk, files)


class WhichDisk(Base):
    def test_no_card_of_that_size(self):
        self.refused(self.plug(size=TEST - 512), says='no encuentro')

    def test_two_cards_of_that_size(self):
        first, second = self.plug(), self.plug('disk5')
        self.refused(first, says='hay dos')
        self.assert_nothing_written(second)

    def test_only_external_removable_usb_disks_count(self):
        for field, value in (('internal', True), ('removable', False), ('bus', 'SATA'), ('external', False)):
            with self.subTest(field):
                FakeDisk.disks.clear()
                self.refused(self.plug(**{field: value}), says='no encuentro')

    def test_the_original_size_is_not_taken_for_the_test_card(self):
        original = self.plug(size=ORIGINAL)
        self.refused(original, says='no encuentro')
        test = self.plug('disk5')
        self.assertEqual(self.write('test'), 0, self.out)
        self.assert_nothing_written(original)
        self.assertEqual(tree(test['part']), expected(FULL))

    def test_wrong_partition_table(self):
        for offset, value in ((446, 1), (486, 1), (482, 0x07)):
            with self.subTest(offset=offset):
                disk = self.plug()
                changed = bytearray(WHOLE)
                changed[offset] = value
                disk['raw'].write_bytes(changed)
                self.assertEqual(self.write(), 1)
                self.assertIn('tabla de particiones', self.out)
                self.assertEqual(disk['raw'].read_bytes(), changed)
                self.assertEqual(tree(disk['part']), expected(CARD))

    def test_a_real_card_needs_sudo(self):
        disk = self.plug()
        with mock.patch.object(card.os, 'geteuid', lambda: 501):
            self.refused(disk, says='sudo')

    def test_image_rehearsal_needs_no_sudo(self):
        disk = self.plug(bus='Disk Image', external=False, removable=False)
        with mock.patch.object(card.os, 'geteuid', lambda: 501):
            self.assertEqual(self.write('test', '--image', 'disk4'), 0, self.out)
        self.assertEqual(tree(disk['part']), expected(FULL))

    def test_image_must_be_a_disk_image_of_the_size_of_the_card(self):
        for more, says in (({}, 'no es una imagen'), ({'bus': 'Disk Image', 'size': ORIGINAL}, 'tamaño')):
            with self.subTest(says):
                self.refused(self.plug(**more), 'test', '--image', 'disk4', says=says)

    def test_image_takes_only_a_disk_name(self):
        for name in ('disk4s3', '/dev/disk4', 'disk9'):
            with self.subTest(name):
                self.refused(self.plug(bus='Disk Image'), 'test', '--image', name, says=name)

    def test_a_rehearsal_does_not_count_for_the_real_card(self):
        self.plug(size=ORIGINAL, bus='Disk Image')
        self.fault.arm(12)
        self.assertEqual(self.write('original', '--image', 'disk4'), 1)
        self.fault.arm(0)
        real = self.plug(size=ORIGINAL)
        real['raw'].write_bytes(WHOLE + b'used')
        self.refused(real, 'original', says='no es igual')

    def test_the_data_folder_must_be_given(self):
        disk = self.plug()
        del os.environ['PANDORA_DATA']
        self.refused(disk, says='PANDORA_DATA')


class LeftOpen(Base):
    """A cut can leave the type byte at 0x0C before there is anything saved."""
    def test_undo_without_a_save_still_leaves_the_card_ready(self):
        disk = self.plug()
        disk['raw'].write_bytes(sector(0x0C) + WHOLE[512:])
        self.assertEqual(self.undo(), 1)
        self.assertIn('no hay copia', self.out)
        self.assert_ready(disk)

    def test_a_write_that_stops_for_a_missing_from_still_leaves_the_card_ready(self):
        disk = self.plug()
        disk['raw'].write_bytes(sector(0x0C) + WHOLE[512:])
        self.assertEqual(self.run_card('write', '--card', 'test', self.new), 1)
        self.assert_ready(disk)


class OriginalCard(Base):
    def test_a_changed_card_is_not_touched_not_even_the_type_byte(self):
        disk = self.plug(size=ORIGINAL)
        disk['raw'].write_bytes(WHOLE[:-1] + b'?')
        self.refused(disk, 'original', says='no es igual')
        self.assertEqual(disk['log'], [])
        self.assertEqual(self.saves(), [])

    def test_the_card_that_matches_the_image_is_written(self):
        disk = self.plug(size=ORIGINAL)
        self.assertEqual(self.write('original'), 0, self.out)
        self.assertEqual(tree(disk['part']), expected(FULL))
        self.assert_ready(disk)

    def test_from_is_only_for_the_test_card(self):
        disk = self.plug(size=ORIGINAL)
        self.refused(disk, 'original', '--from', self.old, says='--from')


class TestCard(Base):
    def test_from_is_required(self):
        disk = self.plug()
        self.assertEqual(self.run_card('write', '--card', 'test', self.new), 1)
        self.assertIn('--from', self.out)
        self.assertEqual(tree(disk['part']), expected(CARD))
        self.assert_ready(disk)

    def check(self, files, says):
        disk = self.plug(files=files)
        self.assertEqual(self.write(), 1, self.out)
        self.assertIn(says, self.out)
        self.assertEqual(tree(disk['part']), expected(files))
        self.assert_ready(disk)
        self.assertEqual(self.saves(), [])

    def test_another_game_list(self):
        self.check({**CARD, 'games4000.db': database('one', 'other')}, 'lista de juegos')

    def test_changed_favourites(self):
        self.check({**CARD, 'config.bin': config(1, 1)}, 'favoritos')

    def test_recents_and_settings_that_differ_are_announced_and_replaced(self):
        disk = self.plug(files={**CARD, 'rcp_roms': b'1\n0\n', 'config.bin': config(1, 0, life=5)})
        self.assertEqual(self.write(), 0, self.out)
        self.assertIn('recientes', self.out)
        self.assertIn('ajustes', self.out)
        self.assertEqual(tree(disk['part']), expected(FULL))

    def test_nothing_is_announced_when_they_are_the_same(self):
        self.plug()
        self.write()
        self.assertNotIn('recientes', self.out)
        self.assertNotIn('ajustes', self.out)


class Writing(Base):
    def test_everything_replaced_is_saved_and_recorded(self):
        self.plug()
        self.assertEqual(self.write(), 0, self.out)
        save, = self.saves()
        journal = json.loads((save / 'journal.json').read_text())
        self.assertEqual(tree(save / 'files'), expected(OLD))
        self.assertEqual(journal['replaced'], {rel: hashlib.sha256(data).hexdigest() for rel, data in OLD.items()})
        self.assertEqual(journal['added'], sorted([B, GBA]))
        self.assertEqual(journal['package'], {rel: hashlib.sha256(data).hexdigest() for rel, data in NEW.items()})
        self.assertEqual((journal['card'], journal['serial'], journal['state']), ('test', 'd68cb415', 'done'))
        self.assertEqual(save.parent, self.data / 'copias-tarjeta')

    def test_everything_is_saved_before_the_first_write_and_the_game_list_goes_last(self):
        disk = self.plug()
        replace, seen = card.os.replace, []

        def spy(src, dst):
            if Path(dst).is_relative_to(disk['part']):
                seen.append(Path(dst).relative_to(disk['part']).as_posix())
                self.assertEqual(tree(self.saves()[0] / 'files'), expected(OLD))
            replace(src, dst)

        with mock.patch.object(card.os, 'replace', spy):
            self.assertEqual(self.write(), 0, self.out)
        self.assertEqual(sorted(seen), sorted(NEW))
        self.assertEqual(seen[-1], 'games4000.db')

    def test_mac_side_files_and_old_temp_files_are_removed(self):
        disk = self.plug(files={**CARD, '._config.bin': b'mac', 'dx.en.1280x720/aus/._a.aus': b'mac',
                                '._dx.en.1280x720': b'mac', 'rcp_roms.cardtmp': b'half'})
        self.assertEqual(self.write(), 0, self.out)
        self.assertEqual(tree(disk['part']), expected(FULL))

    def test_written_files_are_compared_after_mounting_again(self):
        disk = self.plug()

        def lose_a_write():     # what the Mac had in memory is not what reached the card
            if (disk['part'] / B).exists():
                (disk['part'] / B).write_bytes(b'garbage')

        disk['on_unmount'] = lose_a_write
        self.assertEqual(self.write(), 1, self.out)
        self.assertIn(B, self.out)
        self.assertEqual(json.loads((self.saves()[0] / 'journal.json').read_text())['state'], 'writing')
        self.assert_ready(disk)

    def test_the_type_byte_is_working_only_while_working(self):
        disk = self.plug()
        self.assertEqual(self.write(), 0, self.out)
        self.assertEqual([entry[1] for entry in disk['log'] if entry[0] == 'type'], [0x0C, 0x83])
        self.assertEqual(disk['log'][-1], ('eject',))
        self.assert_ready(disk)

    def test_a_card_that_cannot_be_put_back_is_reported_as_not_ready(self):
        disk = self.plug()
        write_sector, calls = FakeDisk.write_sector, []

        def only_once(fake, data):
            calls.append(data)
            if len(calls) > 1:
                raise OSError('pulled')
            write_sector(fake, data)

        with mock.patch.object(FakeDisk, 'write_sector', only_once):
            self.assertEqual(self.write(), 1)
        self.assertIn('NO está lista', self.out)
        self.assertEqual(disk['raw'].read_bytes()[482], 0x0C)
        self.assertEqual(self.write(), 0, self.out)
        self.assert_ready(disk)

    def test_a_type_byte_that_silently_stays_is_reported_as_not_ready(self):
        disk = self.plug()
        write_sector = FakeDisk.write_sector

        def ignores_the_way_back(fake, data):
            if data[482] == 0x0C:
                write_sector(fake, data)

        with mock.patch.object(FakeDisk, 'write_sector', ignores_the_way_back):
            self.assertEqual(self.write(), 1, self.out)
        self.assertIn('NO está lista', self.out)
        self.assertNotIn('LISTO', self.out)
        self.assertEqual(disk['raw'].read_bytes()[482], 0x0C)

    def test_ctrl_c_puts_the_type_byte_back(self):
        disk = self.plug()
        replace = card.os.replace

        def interrupted(src, dst):
            if Path(dst).is_relative_to(disk['part']):
                raise KeyboardInterrupt
            replace(src, dst)

        with mock.patch.object(card.os, 'replace', interrupted):
            self.assertEqual(self.write(), 1)
        self.assertIn('a medias', self.out)
        self.assert_ready(disk)

    def test_nothing_interrupts_putting_the_type_byte_back(self):
        self.plug()
        write_sector, seen = FakeDisk.write_sector, {}

        def spy(fake, data):
            seen[data[482]] = [signal.getsignal(n) for n in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)]
            write_sector(fake, data)

        before = signal.getsignal(signal.SIGINT)
        with mock.patch.object(FakeDisk, 'write_sector', spy):
            self.assertEqual(self.write(), 0, self.out)
        self.assertEqual(seen[0x83], [signal.SIG_IGN] * 3)
        self.assertEqual(signal.getsignal(signal.SIGINT), before)

    def test_another_package_cannot_start_over_an_unfinished_one(self):
        disk = self.plug()
        self.fault.arm(25, pulled=True)
        self.assertEqual(self.write(), 1)
        self.fault.arm(0)
        before = tree(disk['part']), tree(self.data)
        make_tree(self.tmp / 'other', {**NEW, A: b'other art'})
        self.assertEqual(self.write(package=self.tmp / 'other'), 1)
        self.assertIn('otro paquete', self.out)
        self.assertEqual((tree(disk['part']), tree(self.data)), before)
        self.assert_ready(disk)

    def interrupted_after_saving(self):
        disk = self.plug()
        replace = card.os.replace

        def cut(src, dst):
            if Path(dst).is_relative_to(disk['part']):
                raise OSError('cut')
            replace(src, dst)

        with mock.patch.object(card.os, 'replace', cut):
            self.assertEqual(self.write(), 1)
        return disk

    def test_after_a_cut_a_file_that_is_neither_old_nor_new_stops_it(self):
        disk = self.interrupted_after_saving()
        (disk['part'] / 'config.bin').write_bytes(config(1, 1))
        before = tree(disk['part']), tree(self.data)
        self.assertEqual(self.write(), 1)
        self.assertIn('config.bin', self.out)
        self.assertIn('undo', self.out)
        self.assertEqual((tree(disk['part']), tree(self.data)), before)
        self.assert_ready(disk)

    def test_after_a_cut_the_good_save_is_kept_and_from_is_not_needed(self):
        disk = self.interrupted_after_saving()
        (disk['part'] / 'rcp_roms').write_bytes(NEW['rcp_roms'])
        before = tree(self.saves()[0] / 'files')
        self.assertEqual(self.run_card('write', '--card', 'test', self.new), 0, self.out)
        self.assertEqual(len(self.saves()), 1)
        self.assertEqual(tree(self.saves()[0] / 'files'), before)
        self.assertEqual(tree(disk['part']), expected(FULL))

    def test_a_damaged_save_stops_before_writing(self):
        for action in (self.write, self.undo):
            with self.subTest(action.__name__):
                shutil.rmtree(self.data / 'copias-tarjeta', ignore_errors=True)
                disk = self.interrupted_after_saving()
                (self.saves()[0] / 'files' / INFO).write_bytes(b'broken')
                before = tree(disk['part'])
                self.assertEqual(action(), 1)
                self.assertIn('copia', self.out)
                self.assertEqual(tree(disk['part']), before)
                self.assert_ready(disk)

    def test_the_saves_are_given_back_to_the_user_who_ran_sudo(self):
        self.plug()
        given = []
        with mock.patch.dict(os.environ, {'SUDO_UID': '501', 'SUDO_GID': '20'}), \
                mock.patch.object(card.os, 'chown', lambda path, *ids: given.append((Path(path), ids))):
            self.assertEqual(self.write(), 0, self.out)
        owned = {path for path, ids in given if ids == (501, 20)}
        save = self.saves()[0]
        self.assertLessEqual({save.parent, save, save / 'journal.json', save / 'files' / 'config.bin'}, owned)


class Undo(Base):
    def test_undo_brings_back_the_first_content(self):
        for kind, size in (('test', TEST), ('original', ORIGINAL)):
            with self.subTest(kind):
                disk = self.plug(size=size)
                self.assertEqual(self.write(kind), 0, self.out)
                self.assertEqual(self.undo(kind), 0, self.out)
                self.assertEqual(tree(disk['part']), expected(CARD))
                self.assert_ready(disk)

    def test_undo_twice_changes_nothing(self):
        disk = self.plug()
        self.write()
        self.undo()
        disk['log'].clear()
        self.assertEqual(self.undo(), 0, self.out)
        self.assertIn('ya está deshecho', self.out)
        self.assert_nothing_written(disk)

    def test_undo_without_a_save(self):
        disk = self.plug()
        self.assertEqual(self.undo(), 1)
        self.assertIn('no hay copia', self.out)
        self.assert_nothing_written(disk)

    def test_undo_takes_the_newest_save(self):
        disk = self.plug()
        self.assertEqual(self.write(), 0, self.out)
        newer = self.tmp / 'newer'
        make_tree(newer, {**NEW, INFO: b'{"newer": 3}'})
        self.assertEqual(self.write('test', '--from', self.new, package=newer), 0, self.out)
        self.assertEqual(self.undo(), 0, self.out)
        self.assertEqual(tree(disk['part']), expected(FULL))

    def test_the_test_card_can_be_written_again_after_undo(self):
        disk = self.plug()
        self.write()
        self.undo()
        self.assertEqual(self.write(), 0, self.out)
        self.assertEqual(tree(disk['part']), expected(FULL))

    def test_what_the_console_changed_later_is_kept_on_the_mac(self):
        disk = self.plug()
        self.write()
        (disk['part'] / 'rcp_roms').write_bytes(b'2\n')
        self.assertEqual(self.undo(), 0, self.out)
        self.assertIn('rcp_roms', self.out)
        self.assertEqual([p.read_bytes() for p in (self.saves()[0] / 'changed').rglob('rcp_roms*')], [b'2\n'])
        self.assertEqual(tree(disk['part']), expected(CARD))

    def test_an_added_file_that_is_no_longer_the_package_one_stays(self):
        disk = self.plug()
        self.write()
        (disk['part'] / GBA).write_bytes(b'something else')
        self.assertEqual(self.undo(), 0, self.out)
        self.assertIn(GBA, self.out)
        self.assertEqual(tree(disk['part']), expected({**CARD, GBA: b'something else'}))


class Package(Base):
    def check(self, says, change):
        disk = self.plug()
        shutil.rmtree(self.new)
        make_tree(self.new, NEW)
        change()
        self.refused(disk, says=says)
        self.assertEqual(self.saves(), [])

    def test_incomplete(self):
        for rel in ('games4000.db', 'config.bin', 'rcp_roms', INFO):
            with self.subTest(rel):
                self.check(rel, (self.new / rel).unlink)

    def test_half_built(self):
        self.check('.new', lambda: (self.new / 'games4000.db.new').write_bytes(b'x'))

    def test_symlinks(self):
        for name, target in (('link', 'config.bin'), ('folder', 'dx.en.1280x720')):
            with self.subTest(name):
                self.check('enlace', lambda: os.symlink(self.new / target, self.new / name))

    def test_config_without_a_row_per_game(self):
        self.check('config.bin', lambda: (self.new / 'config.bin').write_bytes(config(0, 1)))

    def test_no_room_on_the_card(self):
        disk = self.plug()
        with mock.patch.object(card.shutil, 'disk_usage', lambda path: mock.Mock(free=1000)):
            self.assertEqual(self.write(), 1)
        self.assertIn('espacio', self.out)
        self.assertEqual(tree(disk['part']), expected(CARD))
        self.assert_ready(disk)

    def test_finder_files_in_the_package_do_not_travel(self):
        disk = self.plug()
        make_tree(self.new, {'.DS_Store': b'finder', 'dx.en.1280x720/._info.json': b'mac'})
        self.assertEqual(self.write(), 0, self.out)
        self.assertEqual(tree(disk['part']), expected(FULL))


class Cuts(Base):
    """Every single change fails in turn: alone, leaving half a file, or with the card gone from then on."""
    MODES = [(mode, pulled) for mode in ('fail', 'half', 'gone') for pulled in (False, True)]

    def cuts(self, action, prepare, then):
        """For every n and mode: make `action` fail at its n-th change, then check what `then(disk)` does."""
        for mode, pulled in self.MODES:
            for at in range(1, 200):
                shutil.rmtree(self.data / 'copias-tarjeta', ignore_errors=True)
                self.fault.arm(0)
                disk = prepare()
                self.fault.arm(at, mode, pulled)
                code = action()
                if not self.fault.fired:
                    self.assertGreater(at, 10, 'the sweep did not reach the writes')
                    break
                with self.subTest(at=at, mode=mode, pulled=pulled):
                    if not pulled:      # the card still answers
                        self.assert_ready(disk)
                    elif disk['raw'].read_bytes()[482] != 0x83:
                        self.assertIn('NO está lista', self.out)
                    if code == 0:       # a glitch that was retried: then it has to be whole
                        self.assertIn(tree(disk['part']), (expected(FULL), expected(CARD)), self.out)
                    self.fault.arm(0)
                    then(disk)
            else:
                self.fail('the sweep did not end')

    def sweep(self, kind, size):
        def fresh():
            FakeDisk.disks.clear()
            return self.plug(size=size)

        def written():
            disk = fresh()
            self.assertEqual(self.write(kind), 0, self.out)
            return disk

        def write_again(disk):
            done = self.saves() and json.loads((self.saves()[-1] / 'journal.json').read_text())['state'] == 'done'
            if not done:        # a finished one only had the eject left
                self.assertEqual(self.write(kind), 0, self.out)
            self.assertEqual(tree(disk['part']), expected(FULL), self.out)
            self.assert_ready(disk)

        def undo(disk, code=None):
            self.assertEqual(self.undo(kind), (0 if self.saves() else 1) if code is None else code, self.out)
            self.assertEqual(tree(disk['part']), expected(CARD), self.out)
            self.assert_ready(disk)

        self.cuts(lambda: self.write(kind), fresh, write_again)
        self.cuts(lambda: self.write(kind), fresh, undo)
        self.cuts(lambda: self.undo(kind), written, lambda disk: undo(disk, 0))

    def test_test_card(self):
        self.sweep('test', TEST)

    def test_original_card(self):
        self.sweep('original', ORIGINAL)


class RealDisk(unittest.TestCase):
    """The one class the other tests replace: which commands it runs and which bytes it touches."""
    def setUp(self):
        self.calls = []

        def run(args, **options):
            self.calls.append(args[1:])
            plist = {'WholeDisks': ['disk4'], 'MountPoint': '/Volumes/GAMES'}
            return mock.Mock(stdout=plistlib.dumps(plist))

        patch = mock.patch.object(card.subprocess, 'run', run)
        patch.start()
        self.addCleanup(patch.stop)

    def test_commands(self):
        disk = card.Disk('disk4')
        self.assertEqual(card.Disk.external(), ['disk4'])
        card.Disk.info('disk4')
        disk.unmount()
        self.assertEqual(disk.mount(), '/Volumes/GAMES')
        disk.eject()
        self.assertEqual(self.calls, [
            ['list', '-plist', 'external', 'physical'], ['info', '-plist', 'disk4'], ['unmountDisk', '/dev/disk4'],
            ['mount', 'nobrowse', 'disk4s3'], ['info', '-plist', 'disk4s3'], ['eject', '/dev/disk4']])

    def test_raw_reads_and_the_sector_write(self):
        with tempfile.NamedTemporaryFile() as raw, mock.patch.object(card.time, 'sleep'):
            raw.write(b'\x01' * 1500)
            raw.flush()
            disk = card.Disk('disk4')
            self.assertEqual(disk.raw, '/dev/rdisk4')
            disk.raw = raw.name
            disk.write_sector(b'\x02' * 512)
            self.assertEqual(disk.read(0, 512), b'\x02' * 512)
            self.assertEqual(disk.read(512, 4), b'\x01' * 4)
            self.assertEqual(b''.join(disk.chunks()), b'\x02' * 512 + b'\x01' * 988)


if __name__ == '__main__':
    unittest.main()
