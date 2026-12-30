"""card.py write --build over several writes: games added and removed between them, undos, and cuts.

On the fake disks of test_card.py, with the real pandora.py and build.py."""
import contextlib
import io
import json
import os
import shutil
import unittest
from pathlib import Path
from unittest import mock

from test_added import CONSOLES, FACTORY, GBA, NES, offline
from test_build import card as game_folder
from test_card import INFO, FakeDisk, config, tree
from test_card_update import GALAGA, TETRIS, Update

import build
import card
import pandora
import shots
from test_shots import MAME, NES_LIST, Libretro, ffmpeg


class Games(Update):
    """A card with the factory games of test_added.py, so pandora.py can add to them."""
    def setUp(self):
        super().setUp()
        shutil.rmtree(self.game)
        game_folder(self.game, FACTORY)
        self.factory.update({'games4000.db': (self.game / 'games4000.db').read_bytes(),
                             'config.bin': config(*[0] * len(FACTORY))})
        self.set_catalog(FACTORY)
        offline(self)

    def cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = pandora.main([str(a) for a in args])
        self.assertEqual(code, 0, out.getvalue())

    def file(self, name, content):
        (self.tmp / 'mine').mkdir(exist_ok=True)
        path = self.tmp / 'mine' / name
        path.write_bytes(content)
        return path

    def zip(self, name):
        import zipfile
        out = io.BytesIO()
        with zipfile.ZipFile(out, 'w') as z:
            z.writestr(zipfile.ZipInfo('p1.bin'), b'made up')
        return self.file(name, out.getvalue())

    def again(self):
        self.assertEqual(self.update(), 0, self.out)

    def test_a_game_marked_on_the_console_keeps_the_mark_after_its_emulator_changes(self):
        path = self.zip('newset.zip')
        self.cli('add', path)
        disk = self.written()
        self.play(disk, marked=['newset'], recents=['newset'])
        self.cli('add', path, '--emu', '51')
        for _ in range(2):      # the write that moves it, and the one after
            self.again()
            self.assertEqual((self.marked(disk), self.on_card(disk)[1]), ({'newset'}, ['newset']))
        for folder in ('roms', 'roms_3h'):      # the old file stays unused, and is still the one that was written
            self.assertEqual((disk['part'] / folder / 'newset.zip').read_bytes(), path.read_bytes())
        self.assert_ready(disk)

    def test_a_removed_game_marked_on_the_console_leaves_the_list_but_not_the_card(self):
        path = self.file('Brew.nes', NES)
        self.cli('add', path)
        disk = self.written()
        self.play(disk, marked=['Brew', 'contra'], recents=['Brew', 'contra'])
        self.cli('remove', '100000')
        for _ in range(2):
            self.again()
            self.assertNotIn('Brew', self.on_card(disk)[0])
            self.assertEqual((self.marked(disk), self.on_card(disk)[1]), ({'contra'}, ['contra']))
        self.assertEqual((disk['part'] / 'roms' / 'Brew.nes').read_bytes(), NES)
        path.write_bytes(NES + b'a better dump')     # the same name again, over the file left on the card
        self.cli('add', path)
        self.again()
        self.again()
        self.assertEqual((disk['part'] / 'roms' / 'Brew.nes').read_bytes(), NES + b'a better dump')
        self.assert_ready(disk)

    def test_a_removed_game_added_again_in_other_letter_case_does_not_block_later_writes(self):
        """The card is FAT32: Brew.nes and brew.nes are one file."""
        self.cli('add', self.file('Brew.nes', NES))
        disk = self.written()
        self.cli('remove', '100000')
        self.cli('add', self.file('brew.nes', NES + b'a better dump'))
        self.again()
        old, new = disk['part'] / 'roms' / 'Brew.nes', disk['part'] / 'roms' / 'brew.nes'
        if not (old.exists() and old.samefile(new)):     # a disk that tells the case apart: make them one, as FAT does
            os.rename(new, old)
            os.link(old, new)
        self.again()

    def test_a_gba_game_and_its_cfg_stay_accepted_until_the_console_changes_the_cfg(self):
        self.cli('add', self.file('Super.gba', GBA))
        disk = self.written()
        cfg = disk['part'] / 'romsmgba' / 'Super.cfg'
        self.assertEqual(cfg.read_text(), build.GBA_CFG)
        self.again()
        self.cli('remove', '100000')
        self.again()
        self.again()        # the .gba and the .cfg left behind are as written
        cfg.write_text('changed on the console')
        self.refused_update(disk, 'romsmgba/Super.cfg')

    def test_criterion_7_undo_after_a_removal_brings_the_game_back_with_its_file(self):
        self.cli('add', self.file('Brew.nes', NES))
        disk = self.written()
        self.play(disk, marked=['Brew'])
        before = tree(disk['part'])
        self.cli('remove', '100000')
        self.again()
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual(tree(disk['part']), before)
        self.again()
        self.assertNotIn('Brew', self.on_card(disk)[0])


    def test_criterion_7_undo_puts_back_the_favourite_of_an_added_game(self):
        self.cli('add', self.file('Brew.nes', NES))
        self.cli('fav', '100000')
        saved = self.saved_changes()
        self.written()
        self.assertEqual(self.saved_changes(), {})
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual(self.saved_changes(), saved)


    def test_criterion_9_the_folders_of_the_new_systems_are_written_and_undone(self):
        disk = self.written()
        before = tree(disk['part'])
        games = {f'{folder}/new{suffix[1:]}{suffix}': content for suffix, (content, _, _, folder) in CONSOLES.items()}
        for rel, content in games.items():
            self.assertFalse((disk['part'] / rel).parent.exists())
            self.cli('add', self.file(Path(rel).name, content))
        self.again()
        self.assertEqual({rel: (disk['part'] / rel).read_bytes() for rel in games}, games)
        self.assert_ready(disk)
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual(tree(disk['part']), before)
        self.assert_ready(disk)
        for _ in range(2):      # written again, then accepted as the card has it
            self.again()
        self.assertEqual({rel: (disk['part'] / rel).read_bytes() for rel in games}, games)


    def test_criterion_9_a_file_of_a_new_folder_that_a_write_replaces_is_saved_and_comes_back(self):
        disk = self.written()
        (disk['part'] / 'romsp').mkdir()
        (disk['part'] / 'romsp' / 'Disc.pbp').write_bytes(b'not of this write')
        self.cli('add', self.file('Disc.pbp', CONSOLES['.pbp'][0]))
        self.again()
        self.assertEqual((self.saves()[-1] / 'files' / 'romsp' / 'Disc.pbp').read_bytes(), b'not of this write')
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual((disk['part'] / 'romsp' / 'Disc.pbp').read_bytes(), b'not of this write')

    def test_criterion_9_a_new_folder_file_changed_after_its_write_stops_the_next_one(self):
        self.cli('add', self.file('Disc.sfc', CONSOLES['.sfc'][0]))
        disk = self.written()
        (disk['part'] / 'romssfc' / 'Disc.sfc').write_bytes(b'changed on the console')
        self.refused_update(disk, 'romssfc/Disc.sfc')


class KeptByUndo(Games):
    """An added file the console changed: undo keeps it, and the next write takes it as it is."""
    CFG = 'romsmgba/Super.cfg'

    def kept(self, content=b'changed on the console'):
        self.cli('add', self.file('Super.gba', GBA))
        disk = self.written()
        (disk['part'] / self.CFG).write_bytes(content)
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertIn(self.CFG, self.out)
        return disk

    def test_the_next_write_accepts_it_and_saves_a_copy_before_replacing_it(self):
        disk = self.kept()
        self.again()
        self.assertEqual((disk['part'] / self.CFG).read_text(), build.GBA_CFG)
        self.assertEqual((self.saves()[-1] / 'files' / self.CFG).read_bytes(), b'changed on the console')
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual((disk['part'] / self.CFG).read_bytes(), b'changed on the console')
        self.again()

    def test_it_stops_again_if_it_changes_after_the_undo(self):
        disk = self.kept()
        (disk['part'] / self.CFG).write_bytes(b'changed once more')
        self.refused_update(disk, self.CFG)

    def test_it_is_accepted_once_deleted(self):
        disk = self.kept()
        (disk['part'] / self.CFG).unlink()
        self.again()

    def test_an_added_file_that_undo_did_delete_still_stops_it_if_it_comes_back(self):
        disk = self.kept()
        (disk['part'] / 'romsmgba' / 'Super.gba').write_bytes(GBA)
        self.refused_update(disk, 'romsmgba/Super.gba')

    def test_a_cut_undo_repeated_still_records_it(self):
        self.cli('add', self.file('Super.gba', GBA))
        disk = self.written()
        (disk['part'] / self.CFG).write_bytes(b'changed on the console')
        self.cut_copy(disk, action=lambda: self.undo('original'))
        self.assertEqual(self.undo('original'), 0, self.out)
        self.again()

    def test_it_is_read_again_after_mounting_like_the_restored_ones(self):
        self.cli('add', self.file('Super.gba', GBA))
        disk = self.written()
        cfg = disk['part'] / self.CFG
        cfg.write_bytes(b'changed on the console')

        def lose_it():      # only the undo removes the added .gba: after that, what is on the card differs
            if not (disk['part'] / 'romsmgba' / 'Super.gba').exists():
                cfg.write_bytes(b'garbage')

        disk['on_unmount'] = lose_it
        self.assertEqual(self.undo('original'), 1, self.out)
        self.assertIn(self.CFG, self.out)
        self.assertEqual(self.states(), ['undoing'])

    def test_one_kept_by_the_undo_of_a_later_write_stays_accepted_after_the_game_is_removed(self):
        """The card was written before the game was added: the next write reads the card, not the factory list."""
        disk = self.written()
        self.cli('add', self.file('Super.gba', GBA))
        self.again()
        (disk['part'] / self.CFG).write_bytes(b'changed on the console')
        self.assertEqual(self.undo('original'), 0, self.out)
        self.cli('remove', '100000')
        self.again()
        self.again()        # no write since names the file: what undo recorded still counts
        self.assertEqual((disk['part'] / self.CFG).read_bytes(), b'changed on the console')
        (disk['part'] / self.CFG).write_bytes(b'changed once more')
        self.refused_update(disk, self.CFG)

    def test_an_undo_recorded_before_kept_files_were_noted_is_still_accepted(self):
        self.written()
        self.assertEqual(self.undo('original'), 0, self.out)
        path = self.saves()[-1] / 'journal.json'
        journal = json.loads(path.read_text())
        del journal['kept']
        path.write_text(json.dumps(journal))
        self.again()


class OwnVideos(Games):
    """movies-propias in the data folder, written to the card with the rest of the package."""
    AVI = b'RIFF\x10\x00\x00\x00AVI LIST made up'
    MINE, OTHER = 'movies/contra.avi', 'movies/unrelated.avi'

    def video(self, name, content=AVI):
        (self.data / 'movies-propias').mkdir(exist_ok=True)
        (self.data / 'movies-propias' / name).write_bytes(content)

    def card_with_videos(self, **files):
        """A card written once, that had these videos from before."""
        self.factory[self.OTHER] = b'a factory video of another game'
        self.factory.update(files)
        return self.written()

    def test_criterion_13_write_puts_a_new_video_and_undo_removes_it(self):
        disk = self.card_with_videos()
        before = tree(disk['part'])
        self.video('contra.avi')
        self.video('nobody.avi')
        self.again()
        self.assertEqual((disk['part'] / self.MINE).read_bytes(), self.AVI)
        self.assertIn('Aviso: nobody.avi no coincide con ningún juego: no va en la tarjeta.', self.out)
        self.assertEqual((disk['part'] / self.OTHER).read_bytes(), b'a factory video of another game')
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual(tree(disk['part']), before)
        self.again()        # and a write after that one is accepted
        self.assert_ready(disk)

    def test_criterion_13_undo_restores_the_video_that_was_replaced(self):
        disk = self.card_with_videos(**{self.MINE: b'the factory video'})
        before = tree(disk['part'])
        self.video('contra.avi')
        self.again()
        self.assertEqual((disk['part'] / self.MINE).read_bytes(), self.AVI)
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual(tree(disk['part']), before)
        self.assert_ready(disk)

    def test_criterion_13_a_video_taken_out_stays_on_the_card_and_the_old_one_comes_back_by_writing_it(self):
        disk = self.card_with_videos(**{self.MINE: b'the factory video'})
        self.video('contra.avi')
        self.again()
        (self.data / 'movies-propias' / 'contra.avi').unlink()
        self.again()
        self.again()        # still accepted: an earlier write left it there
        self.assertEqual((disk['part'] / self.MINE).read_bytes(), self.AVI)
        old = self.AVI + b' as GAME/movies has it'
        self.video('contra.avi', old)
        self.again()
        self.assertEqual((disk['part'] / self.MINE).read_bytes(), old)
        self.assert_ready(disk)

    def test_criterion_13_a_write_cut_at_the_video_is_finished_and_undone(self):
        disk = self.card_with_videos()
        before = tree(disk['part'])
        self.video('contra.avi')
        replace = card.os.replace

        def cut(src, dst):
            if Path(dst).is_relative_to(disk['part']) and Path(dst).suffix == '.avi':
                raise OSError('cut')
            replace(src, dst)

        with mock.patch.object(card.os, 'replace', cut):
            self.assertEqual(self.update(), 1, self.out)
        self.assertFalse((disk['part'] / self.MINE).exists())
        self.again()
        self.assertEqual((disk['part'] / self.MINE).read_bytes(), self.AVI)
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual(tree(disk['part']), before)
        self.assert_ready(disk)

    def test_criterion_13_a_video_that_cannot_be_read_stops_before_the_card_is_written(self):
        disk = self.card_with_videos(**{self.MINE: b'the factory video'})
        before = tree(disk['part'])
        self.video('contra.avi')
        path = self.data / 'movies-propias' / 'contra.avi'
        path.chmod(0)
        self.addCleanup(path.chmod, 0o600)
        self.assertEqual(self.update(), 1, self.out)
        self.assertIn('no puedo construir el paquete', self.out)
        self.assertEqual(tree(disk['part']), before)
        self.assert_ready(disk)

    def test_criterion_13_a_file_that_is_not_an_avi_leaves_the_video_of_the_card_as_it_is(self):
        disk = self.card_with_videos(**{self.MINE: b'the factory video'})
        self.video('contra.avi', b'a renamed mp4')
        self.again()
        self.assertEqual((disk['part'] / self.MINE).read_bytes(), b'the factory video')
        self.assertIn('Aviso: contra.avi no es un video .avi: no va en la tarjeta.', self.out)


class Screenshots(Games):
    """Criterion 12: a video made by shots.apply, on the card as any other own video."""

    def test_criterion_12_write_puts_the_changed_image_saves_the_old_video_and_undo_restores_it(self):
        net = Libretro(**{MAME: ['Contra (US).png', 'Contra (Japan).png']})
        for name, fake in (('fetch', net), ('run_ffmpeg', ffmpeg)):
            patch = mock.patch.object(shots, name, fake)
            patch.start()
            self.addCleanup(patch.stop)
        self.factory[OwnVideos.MINE] = b'the factory video'
        disk = self.written()
        contra = dict(FACTORY[3])
        first, second = shots.candidates(self.data, contra)
        for choice in (first, second):
            before = tree(disk['part'])
            shots.apply(self.data, contra, choice)
            made = (self.data / 'movies-propias' / 'contra.avi').read_bytes()
            self.again()
            self.assertEqual((disk['part'] / OwnVideos.MINE).read_bytes(), made)
            self.assert_ready(disk)
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual(tree(disk['part']), before)
        self.assert_ready(disk)


class ScreenshotsOnAdd(Games):
    """Criteria 9 and 12: the video that pandora.py add finds, on the card."""

    def setUp(self):
        super().setUp()
        for name, fake in (('fetch', Libretro(**{NES_LIST: ['Brew (USA).png']})), ('run_ffmpeg', ffmpeg)):
            patch = mock.patch.object(shots, name, fake)
            patch.start()
            self.addCleanup(patch.stop)

    def test_criterion_9_the_found_video_is_in_the_next_write_and_removing_the_game_leaves_the_card_copy(self):
        disk = self.written()
        self.cli('add', self.file('Brew.nes', NES))
        made = (self.data / 'movies-propias' / 'Brew.avi').read_bytes()
        self.again()
        self.assertEqual((disk['part'] / 'movies' / 'Brew.avi').read_bytes(), made)
        self.cli('remove', '100000')
        self.assertFalse((self.data / 'movies-propias' / 'Brew.avi').exists())
        self.again()
        self.again()
        self.assertEqual((disk['part'] / 'movies' / 'Brew.avi').read_bytes(), made)
        self.assert_ready(disk)

    def test_criterion_12_the_changed_image_is_written_with_the_same_checks_and_backup(self):
        self.factory['movies/Brew.avi'] = b'a video the card had'
        disk = self.written()
        self.cli('add', self.file('Brew.nes', NES))
        self.again()
        self.assertEqual((self.saves()[-1] / 'files' / 'movies' / 'Brew.avi').read_bytes(), b'a video the card had')
        (disk['part'] / 'movies' / 'Brew.avi').write_bytes(b'changed on the console')
        self.refused_update(disk, 'movies/Brew.avi')


class InARow(Update):
    def test_criterion_7_each_undo_takes_back_only_the_write_before_it(self):
        art = self.theme / 'dx.en.1280x720'
        disk = self.written()
        (art / 'second.aus').write_bytes(b'2')
        self.save_changes(galaga=True)
        self.again()
        self.assertEqual(self.undo('original'), 0, self.out)
        (art / 'second.aus').unlink()
        (art / 'third.aus').write_bytes(b'3')
        self.play(disk, settings={'mario': (7, 8)})
        self.save_changes(galaga=True, tetris=True)
        before = tree(disk['part'])
        self.again()
        self.assertEqual(self.saved_changes(), {})
        self.assertEqual(self.undo('original'), 0, self.out)
        self.assertEqual(tree(disk['part']), before)
        self.assertEqual(set(self.saved_changes()), {'2', '3'})
        self.assertEqual(self.undo('original'), 0, self.out)        # only one step back
        self.assertEqual(tree(disk['part']), before)
        self.again()
        self.assertEqual(self.marked(disk), {'contra', GALAGA, TETRIS})
        self.assertEqual(self.on_card(disk)[0]['mario'][2:], (7, 8))
        self.assert_ready(disk)

    def again(self):
        self.assertEqual(self.update(), 0, self.out)


class AroundCuts(Update):
    def test_an_opposite_value_saved_after_a_cut_waits_for_the_next_write(self):
        disk = self.written()
        self.save_changes(galaga=True)
        self.cut_copy(disk)
        self.save_changes(galaga=False)
        self.assertEqual(self.update(), 0, self.out)
        self.assertIn(GALAGA, self.marked(disk))
        self.assertEqual(self.saved_changes(), {'2': {'game': GALAGA, 'fav': False}})
        self.assertEqual(self.update(), 0, self.out)
        self.assertNotIn(GALAGA, self.marked(disk))

    def test_criterion_7_a_cut_at_each_point_of_an_undo_still_ends_as_before_the_write(self):
        def fresh():
            shutil.rmtree(self.data / 'copias-tarjeta', ignore_errors=True)
            self.changes.unlink(missing_ok=True)
            (self.theme / 'dx.en.1280x720' / 'new.aus').unlink(missing_ok=True)
            self.fault.arm(0)
            FakeDisk.disks.clear()
            disk = self.written()
            before = tree(disk['part'])
            self.save_changes(galaga=True)
            (self.theme / 'dx.en.1280x720' / 'new.aus').write_bytes(b'added by this write')
            (self.theme / INFO).write_text('{"theme": 2}')
            self.assertEqual(self.update(), 0, self.out)
            self.assertEqual(self.saved_changes(), {})
            return disk, before

        pending = {'2': {'game': GALAGA, 'fav': True}}
        for mode, pulled in ((m, p) for m in ('fail', 'half', 'gone') for p in (False, True)):
            for at in range(1, 200):
                (self.theme / INFO).write_text('{"theme": 1}')
                disk, before = fresh()
                self.fault.arm(at, mode, pulled)
                self.undo('original')
                if not self.fault.fired:
                    self.assertGreater(at, 10)
                    break
                with self.subTest(at=at, mode=mode, pulled=pulled):
                    self.fault.arm(0)
                    disk['mounted'] = None
                    self.assertEqual(self.undo('original'), 0, self.out)
                    self.assertEqual(tree(disk['part']), before, self.out)
                    self.assertEqual(json.loads(self.changes.read_text()), pending)
                    self.assert_ready(disk)
            else:
                self.fail('the sweep did not end')


if __name__ == '__main__':
    unittest.main()
