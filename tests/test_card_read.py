"""card.py read: the favourites of the original card copied to a folder, on the fake disks of test_card.py."""
import contextlib
import fcntl
import os
import shutil
import signal
import unittest
from unittest import mock

from test_card import ORIGINAL, WHOLE, FakeDisk, config, sector, tree
from test_card_update import GALAGA, Update

import card

FILES = ('games4000.db', 'config.bin')


class Read(Update):
    def setUp(self):
        super().setUp()
        self.out_folder = self.tmp / 'out'

    def read(self, *more, out=None):
        return self.run_card('read', '--card', 'original', out or self.out_folder, *more)

    def got(self):
        return tree(self.out_folder) if self.out_folder.exists() else {}

    def on(self, disk):
        return {name: (disk['part'] / name).read_bytes() for name in FILES}

    def played(self):
        """A card written once, with a mark made on the console."""
        disk = self.written()
        self.play(disk, marked=[GALAGA])
        disk['log'].clear()
        return disk

    def refused(self, disk, says, *more, **how):
        raw, part = disk['raw'].read_bytes(), tree(disk['part'])
        disk['log'].clear()
        self.assertEqual(self.read(*more, **how), 1, self.out)
        self.assertIn(says, self.out)
        self.assertEqual((disk['raw'].read_bytes(), tree(disk['part']), disk['log'], self.got()), (raw, part, [], {}))


class Reading(Read):
    def test_criterion_4_the_two_files_are_copied_and_the_type_byte_is_back(self):
        disk = self.played()
        before = tree(disk['part'])
        self.assertEqual(self.read(), 0, self.out)
        self.assertEqual(self.got(), self.on(disk))
        self.assertEqual(tree(disk['part']), before)
        self.assert_ready(disk)
        self.assertEqual([e for e in disk['log'] if e[0] in ('type', 'mount', 'eject')],
                         [('type', 0x0C), ('mount', 'ro'), ('type', 0x83), ('eject',)])

    def test_criterion_4_a_fault_at_any_step_leaves_0x83_and_the_files_as_they_were(self):
        def ctrl_c(why):
            # restore() ignores the signal, so a real Ctrl-C does not arrive while it works
            if signal.getsignal(signal.SIGINT) is signal.SIG_IGN:
                return OSError(why)
            return KeyboardInterrupt(why)

        for error in (OSError, ctrl_c):
            disk = self.played()
            before, at, fired = tree(disk['part']), 0, True
            while fired:
                at += 1
                shutil.rmtree(self.out_folder, ignore_errors=True)
                disk['mounted'] = None
                self.fault.arm(at, error=error)
                code = self.read()
                fired = self.fault.fired
                with self.subTest(error=error.__name__, at=at):
                    self.assertEqual(tree(disk['part']), before, self.out)
                    self.assert_ready(disk)
                    self.assertNotIn(('mount', 'rw'), disk['log'])
                    if code == 0:
                        self.assertEqual(self.got(), self.on(disk))
            self.assertGreater(at, 5)
            self.fault.arm(0)
            shutil.rmtree(self.data / 'copias-tarjeta')

    def test_under_sudo_what_is_read_belongs_to_the_owner(self):
        self.played()
        owned = {}
        with mock.patch.dict(os.environ, {'SUDO_UID': '501', 'SUDO_GID': '20'}), \
             mock.patch.object(card.os, 'chown', lambda path, *ids: owned.__setitem__(str(path), ids)):
            self.assertEqual(self.read(), 0, self.out)
        for path in (self.out_folder, *(self.out_folder / name for name in FILES)):
            self.assertEqual(owned.get(os.path.realpath(path)), (501, 20), path)

    def test_a_card_whose_write_was_undone_is_read(self):
        disk = self.written()
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual(self.read(), 0, self.out)
        self.assertEqual(self.got(), self.on(disk))


class Links(Read):
    def test_under_sudo_a_link_does_not_hand_its_target_over(self):
        mine, root = self.tmp / 'mine', self.tmp / 'owned'
        mine.write_bytes(b'mine')
        root.mkdir()
        (root / 'link').symlink_to(mine)
        given = []
        with mock.patch.dict(os.environ, {'SUDO_UID': '501', 'SUDO_GID': '20'}), \
             mock.patch.object(card.os, 'chown', lambda path, *ids: given.append(path)):
            card.give_back(root)
        self.assertEqual(given, [str(root)])

    def test_a_link_put_in_out_while_the_card_is_read_is_not_written_through(self):
        self.played()
        mine = self.tmp / 'mine'
        mine.write_bytes(b'mine')
        mount = FakeDisk.mount

        def plant(disk, read_only=False):
            self.out_folder.mkdir(exist_ok=True)
            (self.out_folder / 'config.bin').symlink_to(mine)
            return mount(disk, read_only)

        with mock.patch.object(FakeDisk, 'mount', plant):
            self.assertEqual(self.read(), 1, self.out)
        self.assertEqual(mine.read_bytes(), b'mine')


class Refused(Read):
    def test_a_card_never_written_is_refused_with_no_byte_changed(self):
        self.refused(self.original(), 'nunca se escribió')

    def test_a_write_cut_while_saving_does_not_count(self):
        disk = self.original()
        write = card.write_synced

        def cut(path, data):
            if 'files' in path.parts:
                raise OSError('cut')
            write(path, data)

        with mock.patch.object(card, 'write_synced', cut):
            self.assertEqual(self.update(), 1, self.out)
        self.refused(disk, 'nunca se escribió')

    def test_a_write_left_half_way_is_finished_first(self):
        disk = self.written()
        self.save_changes(galaga=True)
        self.cut_copy(disk)
        self.refused(disk, 'sin terminar')

    def test_the_journal_of_a_rehearsal_does_not_count_for_the_real_card(self):
        image = self.plug(size=ORIGINAL, files=self.factory, bus='Disk Image')
        self.assertEqual(self.update('--image', 'disk4'), 0, self.out)
        self.assertEqual(self.read('--image', 'disk4'), 0, self.out)
        shutil.rmtree(self.out_folder)
        image['bus'] = 'USB'
        self.refused(image, 'nunca se escribió')

    def test_a_clone_of_the_written_card_is_read_in_a_rehearsal(self):
        disk = self.written()
        disk['bus'] = 'Disk Image'
        self.assertEqual(self.read('--image', 'disk4'), 0, self.out)
        self.assertEqual(self.got(), self.on(disk))

    def test_an_out_that_has_files_or_is_protected_stops_before_the_disk(self):
        disk = self.written()
        full = self.tmp / 'full'
        full.mkdir()
        (full / 'config.bin').write_bytes(b'mine')
        protected = self.tmp / 'home' / 'Documents' / 'Pandora'
        protected.mkdir(parents=True)
        for out in (full, protected / 'out'):
            with self.subTest(out.name), mock.patch.object(FakeDisk, 'external', side_effect=AssertionError('disk')):
                self.refused(disk, 'no puedo dejar', out=out)
        self.assertEqual((full / 'config.bin').read_bytes(), b'mine')
        self.assertEqual(list(protected.iterdir()), [])

    def test_a_card_without_the_game_list_says_so_and_is_left_ready(self):
        disk = self.written()
        (disk['part'] / 'games4000.db').unlink()
        self.assertEqual(self.read(), 1, self.out)
        self.assertIn('games4000.db', self.out)
        self.assertEqual(self.got(), {})
        self.assert_ready(disk)


class Interrupted(Read):
    """What an earlier cut, another card or a card that stops answering may leave."""
    def test_criterion_4_a_card_left_as_0x0c_ends_as_0x83(self):
        disk = self.played()
        with open(disk['raw'], 'r+b') as raw:
            raw.write(sector(0x0C))
        self.assertEqual(self.read(), 0, self.out)
        self.assertEqual(self.got(), self.on(disk))
        self.assert_ready(disk)

    def test_criterion_4_another_card_of_the_same_size_is_refused_with_no_byte_changed(self):
        disk = self.written()
        with open(disk['raw'], 'r+b') as raw:
            raw.seek(512 + 67)                  # the serial of partition 3
            raw.write(b'\x99\x88\x77\x66')
        self.refused(disk, 'nunca se escribió')

    def test_criterion_4_a_disk_with_another_partition_table_is_refused_with_no_byte_changed(self):
        disk = self.written()
        with open(disk['raw'], 'r+b') as raw:
            raw.seek(100)
            raw.write(b'other')
        self.refused(disk, 'tabla de particiones')

    def test_criterion_4_an_unfinished_undo_is_not_read(self):
        disk = self.written()
        self.cut_copy(disk, action=lambda: self.undo('original'))
        self.refused(disk, 'sin terminar')

    def test_criterion_4_a_partition_that_cannot_be_closed_is_said_and_nothing_is_copied(self):
        self.played()
        write = FakeDisk.write_sector

        def stuck(disk, data):
            if data[482] == 0x83:
                raise OSError('write protected')
            write(disk, data)

        with mock.patch.object(FakeDisk, 'write_sector', stuck):
            self.assertEqual(self.read(), 1, self.out)
        self.assertIn('NO está lista', self.out)
        self.assertEqual(self.got(), {})


class Alone(Read):
    """One process on the card at a time."""
    @contextlib.contextmanager
    def another(self):
        handle = os.open(self.data / 'copias-tarjeta', os.O_RDONLY)
        try:
            fcntl.flock(handle, fcntl.LOCK_EX)
            yield
        finally:
            os.close(handle)

    def test_read_write_and_undo_stop_while_another_works_on_the_card(self):
        disk = self.written()
        before = disk['raw'].read_bytes(), tree(disk['part'])
        disk['log'].clear()
        with self.another():
            for name, run in (('read', self.read), ('write', self.update), ('undo', lambda: self.undo('original'))):
                with self.subTest(name):
                    self.assertEqual(run(), 1, self.out)
                    self.assertIn('otra operación', self.out)
        self.assertEqual((disk['raw'].read_bytes(), tree(disk['part']), disk['log']), (*before, []))
        self.assertEqual(self.read(), 0, self.out)


class Present(Read):
    def test_the_card_is_seen_without_root(self):
        with mock.patch.object(card.os, 'geteuid', lambda: 501):
            self.assertEqual(card.plugged('original'), [])
            self.plug()                                                 # the test card is not the original one
            self.assertEqual(card.plugged('original'), [])
            self.plug('disk5', size=ORIGINAL)
            self.assertEqual(card.plugged('original'), ['disk5'])


if __name__ == '__main__':
    unittest.main()
