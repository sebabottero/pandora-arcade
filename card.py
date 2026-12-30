"""Copy a package built by build.py to the console's microSD, build and copy a new one, or take it back. macOS only.

Usage: sudo PANDORA_DATA=<data folder> python3 card.py write --card test|original PACKAGE [--from FOLDER]
       sudo PANDORA_DATA=<data folder> python3 card.py write --card original --build GAME THEME
       sudo PANDORA_DATA=<data folder> python3 card.py undo --card test|original
       sudo PANDORA_DATA=<data folder> python3 card.py read --card original OUT
--build makes the package with what is on the card: its favourites, recent games and settings, plus what pandora.py saved.
GAME is the factory copy (only read) and THEME the theme folder; it needs Pillow.
--image diskN rehearses on an attached disk image, without sudo. --from (test card only) is the package on the card now.
read copies games4000.db and config.bin of a card written before to OUT, an empty folder, and writes no file on it.
What is replaced is saved first under PANDORA_DATA/copias-tarjeta/. Rules: docs/decisions/006-card-script.md and
013-page-card.md."""
import argparse, contextlib, fcntl, hashlib, json, os, plistlib, re, shutil, signal, sqlite3, struct, subprocess, sys
import tempfile, time
from pathlib import Path

if __name__ == '__main__':
    sys.dont_write_bytecode = True      # under sudo, the compiled modules would belong to root
import build, pandora

SIZES = {'test': 63_864_569_856, 'original': 31_299_993_600}
# Both from pandora-sd.img, the image of the original card: the whole disk and its first sector (the partition table).
ORIGINAL_SHA256 = 'a2bb9c309d16bf4cfb4723738fc1c09a0a856d8629d4cf5eed77eb2170cf9c9e'
FIRST_SECTOR_SHA256 = 'fb9228e69670c38ff5255d7b120fb0cfa57b7c68b3cf3beb48577f93285106a3'
# Partition 3 holds the games. macOS only opens it as FAT32 (0x0C); the console's table says Linux (0x83).
TYPE_AT, LINUX, FAT32 = 482, 0x83, 0x0C
PARTITION = 434176 * 512
TMP = '.cardtmp'
DB = 'games4000.db'
REQUIRED = (DB, 'config.bin', 'rcp_roms', 'dx.en.1280x720/info.json')
# The console rewrites these two while playing: on a written card only their shape is checked.
PLAYED = ('config.bin', 'rcp_roms')


class Stop(Exception):
    """The message is for the owner of the card, so it is in Spanish."""


class Disk:
    """Everything that touches the real disk. The tests replace it."""
    def __init__(self, name):
        self.name, self.raw = name, f'/dev/r{name}'

    @staticmethod
    def diskutil(*args):
        return subprocess.run(['diskutil', *args], check=True, capture_output=True).stdout

    @classmethod
    def external(cls):
        return plistlib.loads(cls.diskutil('list', '-plist', 'external', 'physical'))['WholeDisks']

    @classmethod
    def info(cls, name):
        return plistlib.loads(cls.diskutil('info', '-plist', name))

    def read(self, offset, size):
        with open(self.raw, 'rb', buffering=0) as f:
            f.seek(offset)
            return f.read(size)

    def chunks(self):
        with open(self.raw, 'rb', buffering=0) as f:
            while chunk := f.read(4 << 20):
                yield chunk

    def write_sector(self, data):
        fd = os.open(self.raw, os.O_WRONLY)
        try:
            if os.pwrite(fd, data, 0) != len(data):
                raise OSError('the sector was not written whole')
        finally:
            os.close(fd)
        os.sync()
        time.sleep(4)   # macOS reads the table again

    def unmount(self):
        self.diskutil('unmountDisk', f'/dev/{self.name}')

    def mount(self, read_only=False):
        self.diskutil('mount', *(['readOnly'] if read_only else []), 'nobrowse', f'{self.name}s3')
        info = self.info(f'{self.name}s3')
        if read_only and info.get('WritableVolume'):
            raise Stop('macOS no abrió la partición en modo de solo lectura')
        return info.get('MountPoint')

    def eject(self):
        self.diskutil('eject', f'/dev/{self.name}')


def say(text):
    with contextlib.suppress(OSError):  # a closed terminal must not stop the type byte from going back
        print(text, flush=True)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    try:
        return Path(path).read_bytes()
    except FileNotFoundError:
        return None


def sync_to_disk(fd):
    """macOS fsync leaves the data in the drive's cache; F_FULLFSYNC does not, where it is accepted."""
    full = getattr(fcntl, 'F_FULLFSYNC', None)
    if full is not None:
        with contextlib.suppress(OSError):
            fcntl.fcntl(fd, full)
            return
    os.fsync(fd)


def write_synced(path, data):
    with open(path, 'wb') as f:
        f.write(data)
        f.flush()
        sync_to_disk(f.fileno())


def store(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    write_synced(path, data)


def fsync_folder(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        sync_to_disk(fd)
    finally:
        os.close(fd)


def parents(rel):
    return [p.as_posix() for p in Path(rel).parents][:-1]


def in_order(rels):
    """The game list last: until then the card does not look finished."""
    return sorted(rels, key=lambda rel: (rel == DB, rel))


def half(data, *whole):
    """What a cut write leaves: the start of a file, perhaps followed by zeros."""
    start = data.rstrip(b'\0')
    return any(w is not None and len(data) <= len(w) and w.startswith(start) for w in whole)


def count_games(path):
    db = sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro&immutable=1', uri=True)
    try:
        return db.execute('select count(*) from tbl_game').fetchone()[0]
    finally:
        db.close()


def marks(config):
    """The favourite mark is the second number of each 16-byte record."""
    return [mark for _, mark, _, _ in struct.iter_unpack('<4i', config)]


def since_factory(written):
    """The writes from the last one that found the card in factory state: it forgets the ones before."""
    start = max((n for n, (_, journal) in enumerate(written) if journal.get('factory')), default=0)
    return written[start:]


def expected(written):
    """What the finished writes and undos left on the card: path -> the hashes it may have, None for not being there.
    A file that undo kept, as the console had changed it, may have that content or be gone. The card ignores the letter case, so two spellings are one file and the last one wins."""
    want = {}
    for _, journal in written:
        if journal['state'] == 'undone':
            kept = journal.get('kept', {})
            left = [(rel, (old,)) for rel, old in journal['replaced'].items()]
            left += [(rel, (kept.get(rel), None)) for rel in journal['added']]
        else:
            left = [(rel, (new,)) for rel, new in journal['package'].items()]
        for rel, wanted in left:
            want[rel.casefold()] = rel, wanted
    return dict(want.values())


def differences(card, want):
    """The files that are not as the last write left them."""
    wrong = []
    for rel, wanted in want.items():
        data = read(card / rel)
        if rel not in PLAYED and (None if data is None else sha(data)) not in wanted:
            wrong.append(rel)
    if DB not in wrong:     # without the right game list the shapes cannot be told
        rows = count_games(card / DB)
        if len(read(card / 'config.bin') or b'') != 16 * rows:
            wrong.append('config.bin')
        recents = read(card / 'rcp_roms')
        if recents is None or not all(n.isdigit() and int(n) < rows for n in recents.split()):
            wrong.append('rcp_roms')
    return sorted(wrong)


def load_package(folder):
    """{relative path: content}. Refuses a folder that is not a whole build.py output."""
    root = Path(folder)
    files = {}
    for here, folders, names in os.walk(root):
        for name in folders + names:
            if os.path.islink(os.path.join(here, name)):
                raise Stop(f'{folder} tiene un enlace simbólico: {name}')
        for name in names:
            if name == '.DS_Store' or name.startswith('._'):     # Finder's, not the package's
                continue
            if name.endswith(('.new', TMP)):
                raise Stop(f'{folder} está a medio construir: tiene {name}. Constrúyelo otra vez.')
            path = Path(here, name)
            files[path.relative_to(root).as_posix()] = path.read_bytes()
    for rel in REQUIRED:
        if rel not in files:
            raise Stop(f'a {folder} le falta {rel}: no es un paquete completo')
    rows = count_games(root / DB)
    if len(files['config.bin']) != 16 * rows:
        raise Stop(f'config.bin de {folder} no tiene una fila por juego ({rows} juegos)')
    return files


def plugged(kind):
    """The disks that look like that card. Needs no root."""
    found = []
    for name in Disk.external():
        info = Disk.info(name)
        if (info.get('TotalSize') == SIZES[kind] and info.get('BusProtocol') == 'USB'
                and info.get('Internal') is False and info.get('RemovableMedia') is True):
            found.append(name)
    return found


def find(kind, image):
    """The one disk this run may touch. Never guesses."""
    size = SIZES[kind]
    if image is not None:
        if not re.fullmatch(r'disk\d+', image):
            raise Stop(f'{image}: --image necesita un nombre como disk4')
        try:
            info = Disk.info(image)
        except (KeyError, OSError, subprocess.CalledProcessError) as e:
            raise Stop(f'no puedo leer {image}: ¿está conectada la imagen?') from e
        if info.get('BusProtocol') != 'Disk Image':
            raise Stop(f'{image} no es una imagen de disco')
        if info.get('TotalSize') != size:
            raise Stop(f'{image} no tiene el tamaño de la tarjeta "{kind}"')
        return image
    if os.geteuid() != 0:
        raise Stop('ejecútalo con sudo')
    found = plugged(kind)
    if not found:
        raise Stop(f'no encuentro la tarjeta "{kind}" ({size / 1e9:.0f} GB): métela en el lector')
    if len(found) > 1:
        raise Stop(f'hay dos o más discos de {size / 1e9:.0f} GB: deja conectada solo la tarjeta')
    return found[0]


def table(disk):
    """The first sector, only if it is the console's: the type byte of partition 3 is all that may differ."""
    sector = disk.read(0, 512)
    linux = sector[:TYPE_AT] + bytes([LINUX]) + sector[TYPE_AT + 1:]
    if len(sector) != 512 or sector[TYPE_AT] not in (LINUX, FAT32) or sha(linux) != FIRST_SECTOR_SHA256:
        raise Stop('la tabla de particiones no es la de la tarjeta de la consola')
    return sector


def set_type(disk, kind):
    sector = table(disk)
    if sector[TYPE_AT] == kind:
        return
    disk.unmount()
    disk.write_sector(sector[:TYPE_AT] + bytes([kind]) + sector[TYPE_AT + 1:])
    if table(disk)[TYPE_AT] != kind:
        raise Stop('el cambio en la tabla de particiones no quedó escrito')


def restore(disk):
    """Back to 0x83, read back. It tries again, and Ctrl-C or a closed terminal have to wait."""
    before = {n: signal.signal(n, signal.SIG_IGN) for n in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    try:
        for attempt in (1, 2, 3):
            try:
                set_type(disk, LINUX)
                return
            except (Stop, OSError, subprocess.CalledProcessError) as e:
                if attempt == 3:
                    raise Stop(f'la tarjeta NO está lista para la consola: no pude cerrar la partición ({e}). '
                               'Vuelve a meterla y ejecuta otra vez el mismo comando.') from e
                time.sleep(2)
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)


def mount(disk, read_only=False):
    disk.unmount()      # a volume that is already mounted, also by macOS itself, would stay as it is
    folder = disk.mount(read_only)
    if not folder or not Path(folder, 'dx.en.1280x720').is_dir():
        raise Stop('no encuentro los juegos en la partición 3')
    return Path(folder)


@contextlib.contextmanager
def opened(disk):
    """The games partition can be mounted inside. The type byte is back to 0x83 however this ends."""
    try:
        set_type(disk, FAT32)
        yield
    finally:
        restore(disk)


class Saves:
    """One folder per write under PANDORA_DATA/copias-tarjeta: what was there, what was added, and a journal."""
    def __init__(self, root, card, rehearsal, serial):
        self.root, self.who = root, dict(card=card, rehearsal=rehearsal, serial=serial)
        self.all = []
        for path in root.glob('*/journal.json'):
            try:
                journal = json.loads(path.read_text())
                journal['card'], journal['rehearsal'], journal['serial'], journal['state'], journal['package']
                self.all.append((int(journal['n']), path.parent, journal))
            except (OSError, ValueError, KeyError, TypeError) as e:     # it may be the only way back: never skipped
                raise Stop(f'no puedo leer el diario de la copia guardada. Mira esta carpeta antes de seguir: '
                           f'{path.parent}') from e
        self.all.sort(key=lambda entry: entry[0])
        self.mine = [(folder, j) for _, folder, j in self.all if all(j[k] == v for k, v in self.who.items())]

    def new(self, package):
        n = self.all[-1][0] + 1 if self.all else 1
        name = f"{time.strftime('%Y%m%d-%H%M%S')}-{n}-{self.who['card']}{'-ensayo' * self.who['rehearsal']}"
        folder = self.root / name
        folder.mkdir(parents=True, exist_ok=True)     # one without a journal is what a cut left
        journal = dict(self.who, n=n, package={rel: sha(data) for rel, data in package.items()}, state='saving')
        self.write(folder, journal)
        fsync_folder(self.root)
        return folder, journal

    @staticmethod
    def write(folder, journal):
        write_synced(folder / 'journal.tmp', json.dumps(journal, indent=1).encode())
        os.replace(folder / 'journal.tmp', folder / 'journal.json')
        fsync_folder(folder)

    def set(self, folder, journal, state):
        journal['state'] = state
        self.write(folder, journal)


def give_back(root):
    """Under sudo the saves would belong to root."""
    if os.geteuid() != 0 or 'SUDO_UID' not in os.environ:
        return
    ids = int(os.environ['SUDO_UID']), int(os.environ['SUDO_GID'])
    for here, _, names in os.walk(root):
        for path in [here] + [os.path.join(here, name) for name in names]:
            if not os.path.islink(path):    # a link must not hand its target over
                os.chown(path, *ids)


def check_from(card, source, package):
    """The test card must hold the package in source, and the favourites it was built with."""
    if read(card / DB) != source[DB]:
        if read(card / DB) == package[DB]:
            raise Stop('la tarjeta ya tiene la lista de juegos de este paquete. Pruébala en la consola; '
                       'para volver a lo anterior usa "undo".')
        raise Stop('la lista de juegos de la tarjeta no es la del paquete de --from')
    config = read(card / 'config.bin') or b''
    if len(config) != len(source['config.bin']) or marks(config) != marks(source['config.bin']):
        raise Stop('los favoritos de la tarjeta no son los de --from: marcaste o quitaste alguno en la consola. '
                   'Construye el paquete otra vez con esos favoritos.')
    if read(card / 'rcp_roms') != source['rcp_roms']:
        say('Aviso: los recientes de la tarjeta son distintos y se van a reemplazar.')
    if config != source['config.bin']:
        say('Aviso: hay otros ajustes de juegos distintos en la tarjeta (config.bin) y se van a reemplazar.')


def keep(folder, files):
    """A copy next to the journal, read back."""
    for rel, data in sorted(files.items()):
        store(folder / rel, data)
        if read(folder / rel) != data:
            raise Stop(f'no pude guardar {rel}')


def save_changes(path, changes):
    """changes.json, synced, still the owner's under sudo."""
    owner = (path if path.exists() else path.parent).stat()
    new = path.with_name(path.name + '.new')
    new.touch()
    if os.geteuid() == 0:   # before the rename: a cut must not leave a file of root that pandora.py cannot write
        os.chown(new, owner.st_uid, owner.st_gid)
    write_synced(new, (json.dumps(changes, ensure_ascii=False, indent=1) + '\n').encode())
    os.replace(new, path)
    fsync_folder(path.parent)


def save_card(card, folder, journal, package):
    """Copy what the package is going to replace, and record what it adds."""
    journal.update(replaced={}, added=[])
    for rel, data in sorted(package.items()):
        now = read(card / rel)
        if now is None:
            journal['added'].append(rel)
            store(folder / 'added' / rel, data)     # to know it again in an undo
        else:
            store(folder / 'files' / rel, now)
            if read(folder / 'files' / rel) != now:
                raise Stop(f'no pude guardar {rel}')
            journal['replaced'][rel] = sha(now)
    journal['added_folders'] = sorted({p for rel in journal['added'] for p in parents(rel) if not (card / p).is_dir()})
    # a mount that vanished reads as "no such file": that would look like an added file
    if not (card / 'dx.en.1280x720').is_dir() or DB not in journal['replaced']:
        raise Stop('la partición de juegos dejó de verse mientras guardaba')
    for here, _, _ in os.walk(folder):
        fsync_folder(here)


def check_save(folder, journal):
    for part, hashes in (('files', journal['replaced']), ('added', {r: journal['package'][r] for r in journal['added']})):
        for rel, wanted in hashes.items():
            data = read(folder / part / rel)
            if data is None or sha(data) != wanted:
                raise Stop(f'la copia guardada de {rel} está dañada o falta: {folder}')


def check_cut(card, folder, package):
    """After a cut every file is the saved one, the package one, missing or half written."""
    for rel, new in package.items():
        now, old = read(card / rel), read(folder / 'files' / rel)
        if now is not None and now not in (old, new) and not half(now, old, new):
            raise Stop(f'{rel} cambió en la tarjeta después del corte. Usa "undo" para volver atrás '
                       '(guarda una copia de lo que haya).')


def put(card, rel, data):
    path = card / rel
    temp = path.with_name(path.name + TMP)
    store(temp, data)
    if read(temp) != data:
        raise Stop(f'no quedó bien: {rel}')
    os.replace(temp, path)


def tidy(card, rels):
    """Remove the temp files and the macOS side files of what is written."""
    for rel in {p for rel in rels for p in [rel, *parents(rel)]}:
        path = card / rel
        for name in (f'._{path.name}', path.name + TMP, f'._{path.name}{TMP}'):
            if path.with_name(name).is_file():
                os.remove(path.with_name(name))


def check_space(card, package):
    if shutil.disk_usage(card).free < sum(map(len, package.values())) + (1 << 20):
        raise Stop('no hay espacio libre suficiente en la tarjeta')


def compare(disk, hashes, gone=()):
    """Unmount and mount again, so what is read comes from the card and not from the Mac's memory."""
    card = mount(disk)
    for rel, wanted in hashes.items():
        data = read(card / rel)
        if data is None or sha(data) != wanted:
            raise Stop(f'no quedó bien en la tarjeta: {rel}')
    for rel in gone:
        if (card / rel).exists():
            raise Stop(f'no se borró de la tarjeta: {rel}')


class Run:
    def __init__(self, args):
        self.args = args
        self.half_done = False  # True from the moment the card may hold a mix
        self.ready = None       # once the card is compared and closed: what is left to do
        data = os.environ.get('PANDORA_DATA')
        if not data:    # never next to the script: a save in a worktree would be lost with it
            raise Stop('falta PANDORA_DATA, la carpeta de datos donde se guardan las copias: '
                       'sudo PANDORA_DATA=<carpeta> python3 card.py ...')
        if not os.path.isdir(data):
            raise Stop(f'no existe la carpeta de datos: {data}')
        self.root = Path(data, 'copias-tarjeta')

    @contextlib.contextmanager
    def alone(self):
        """One process on the card at a time. Not the data folder itself: pandora.locked takes that one inside."""
        self.root.mkdir(exist_ok=True)
        handle = os.open(self.root, os.O_RDONLY)
        try:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise Stop('ya hay otra operación con la tarjeta en marcha: espera a que termine') from None
            yield
        finally:
            os.close(handle)

    def check_build(self):
        """Everything build.py needs, read before the disk is touched."""
        game, theme = self.args.build
        data = self.root.parent
        for language in build.LANGS:
            info = Path(theme, f'dx.{language}.1280x720', 'info.json')
            if not info.is_file():
                raise Stop(f'al tema le falta {info}')
        if not os.path.isfile(f'{game}/{DB}'):
            raise Stop(f'{game} no tiene {DB}')
        try:
            build.load_font(game)
            with pandora.locked(data):
                self.inputs = dict(catalog=json.loads((data / 'catalog.json').read_text(encoding='utf8')),
                                   changes=build.read_changes(data / 'changes.json'),
                                   added=build.read_added(data / 'added.json'), copies=str(data / 'added'),
                                   movies=str(data / 'movies-propias'))
        except ImportError as e:
            raise Stop('a este Python le falta Pillow: ejecuta card.py con el que lo tiene') from e
        except (OSError, ValueError) as e:
            raise Stop(f'no puedo construir el paquete: {e}') from e

    def build_package(self, favs=None):
        """favs: the folder with the files read from the card. None: the card is still the factory's."""
        game, theme = self.args.build
        say('Construyendo el paquete...')
        with tempfile.TemporaryDirectory() as out:
            try:
                for line in build.build(game, out, theme=theme, favs=favs, **self.inputs)['skipped']:
                    say(f'Aviso: {line}')
            except (OSError, ValueError, sqlite3.Error) as e:
                raise Stop(f'no puedo construir el paquete: {e}') from e
            return load_package(out)

    def saved_package(self, folder, journal):
        """The package of a --build that was cut, never built again: the card is half way to that one."""
        if journal['state'] == 'undoing':
            restore(self.disk)
            raise Stop('hay un "undo" sin terminar: ejecuta "undo" antes de jugar o de escribir otra vez.')
        package = {rel: read(folder / 'package' / rel) for rel in journal['package']}
        if any(data is None or sha(data) != journal['package'][rel] for rel, data in package.items()):
            restore(self.disk)
            raise Stop(f'falta o está dañado el paquete guardado en {folder} y la tarjeta puede estar a medias: '
                       'usa "undo" para volver atrás. Solo si empezaste esta copia sin --build, termínala con ese paquete.')
        say('Termino con el paquete guardado. Lo que hayas marcado o agregado después queda para la próxima escritura.')
        return package

    def prepare_written(self, card):
        """A card written before, mounted read only: accepted by its files, or else by its image.
        Returns the mounted folder, the new save, its journal and the package."""
        written = since_factory(self.written())
        wrong = differences(card, expected(written))
        if wrong:
            self.disk.unmount()
            self.check_original(wrong)      # a card put back to factory
            card = mount(self.disk, read_only=True)
        factory = bool(wrong) or all(j['state'] == 'undone' for _, j in written)
        if factory and not wrong:   # the factory list again: its marks do not fit the catalog
            before = read(written[0][0] / 'files' / 'config.bin')
            if before is None or marks(read(card / 'config.bin')) != marks(before):
                say('Aviso: la tarjeta tiene marcas de la consola sobre la lista de fábrica y se van a perder.')
        folder, journal = self.saves.new({})
        journal['factory'] = factory
        if not factory:
            keep(folder / 'card', {rel: read(card / rel) for rel in (DB, *PLAYED)})
        package = self.build_package(None if factory else str(folder / 'card'))
        journal['package'] = {rel: sha(data) for rel, data in package.items()}
        return card, folder, journal, package

    def consume(self, journal):
        """The favourites that are now on the card stop counting, unless changed since."""
        if not journal.get('favs'):
            return
        path = self.root.parent / 'changes.json'
        with pandora.locked(self.root.parent):
            changes, done = build.read_changes(path), False
            for i, wrote in journal['favs'].items():
                now = changes.get(i)
                if now and now.get('fav') == wrote['fav'] and now['game'] == wrote['game']:
                    del now['fav']
                    if set(now) == {'game'}:
                        del changes[i]
                    done = True
            if done:
                save_changes(path, changes)

    def put_back(self, journal):
        """An undone write: its favourites count again, unless there is a newer value or the game is gone."""
        if not journal.get('favs'):
            return
        data, skipped = self.root.parent, []
        with pandora.locked(data):
            rows = json.loads((data / 'catalog.json').read_text(encoding='utf8'))
            rows += [build.added_row(g) for g in build.read_added(data / 'added.json')['games']]
            changes, done = build.read_changes(data / 'changes.json'), False
            for i, wrote in journal['favs'].items():
                now = changes.get(i, {})
                if build.stale(rows, {i: wrote}) or now.get('game', wrote['game']) != wrote['game']:
                    skipped.append(f"{wrote['game']} (ya no está)")
                elif 'fav' not in now:
                    changes[i], done = {**now, **wrote}, True
                elif now['fav'] != wrote['fav']:
                    skipped.append(f"{wrote['game']} (tiene un cambio más nuevo)")
            if done:
                save_changes(data / 'changes.json', changes)
        if skipped:
            say(f"No volví a guardar estos favoritos: {', '.join(skipped)}.")

    def connect(self):
        self.disk = Disk(find(self.args.card, self.args.image))
        table(self.disk)
        serial = self.disk.read(PARTITION, 512)[67:71].hex()    # FAT32 volume serial number
        try:
            self.saves = Saves(self.root, self.args.card, self.args.image is not None, serial)
        except Stop:
            restore(self.disk)
            raise

    def written(self):
        """The journals of this card that reached "writing", oldest first. The others never changed a file."""
        return [(folder, j) for folder, j in self.saves.mine if 'replaced' in j]

    def check_original(self, wrong=()):
        """The whole card against the image, before anything changes. A cut may have left 0x0C: read as 0x83."""
        say('Leyendo toda la tarjeta para compararla con su imagen (varios minutos)...')
        whole, first = hashlib.sha256(), True
        for chunk in self.disk.chunks():
            if first:
                chunk, first = chunk[:TYPE_AT] + bytes([LINUX]) + chunk[TYPE_AT + 1:], False
            whole.update(chunk)
        if whole.hexdigest() == ORIGINAL_SHA256:
            return
        restore(self.disk)      # changes nothing unless a cut left 0x0C
        if wrong:
            raise Stop(f"la tarjeta no tiene lo que dejó la última escritura (cambió: {', '.join(wrong)}) y tampoco es "
                       'igual a su imagen. Guarda este mensaje.')
        if self.written():
            raise Stop('la tarjeta original ya no es igual a su imagen porque ya se escribió una vez con este script. '
                       'Es lo esperado y la tarjeta está bien. Para escribirla otra vez usa --build GAME THEME '
                       'en vez del paquete.')
        if self.saves.mine:     # a journal is only made after the card matched, and macOS mounts a card left as 0x0C
            raise Stop('la tarjeta original ya no es igual a su imagen. Lo era, pero la copia se cortó mientras guardaba. '
                       'La cambió el Mac al volver a meterla, o la consola: este script no escribió ningún archivo. '
                       'Guarda este mensaje: para seguir hay que cambiar el script.')
        raise Stop('la tarjeta original no es igual a su imagen pandora-sd.img. Guarda este mensaje y no la uses '
                   'en la consola hasta saber por qué.')

    def finish(self, folder, journal, state):
        self.saves.set(folder, journal, state)
        self.ready = 'Si no se expulsó, expúlsala desde el Finder.'
        self.eject()

    def eject(self):
        try:
            self.disk.eject()
        except (OSError, subprocess.CalledProcessError):
            say('No pude expulsar la tarjeta: expúlsala desde el Finder.')

    def read(self):
        """The favourites of the card, copied to OUT. The one exception to the rules of write: there is no image check and
        no save, because the only byte written is the type byte, and only on a card this script has written before."""
        try:
            out = build.check_out(os.path.expanduser('~/Documents/Pandora'), self.args.out)
        except (OSError, ValueError) as e:
            raise Stop(f'no puedo dejar ahí lo leído: {e}') from e
        self.connect()
        # a rehearsal may read a clone of the real card; the real card never counts a rehearsal
        known = [j for _, _, j in self.saves.all if 'replaced' in j and j['card'] == self.args.card
                 and j['serial'] == self.saves.who['serial'] and (self.args.image or not j['rehearsal'])]
        if not known:
            restore(self.disk)      # a cut while saving leaves only the type byte changed
            raise Stop('esta tarjeta nunca se escribió con este script, así que no la abro para leerla: escríbela primero')
        if any(j['state'] in ('writing', 'undoing') for j in known):
            restore(self.disk)
            raise Stop('hay una escritura sin terminar y la tarjeta puede estar a medias: termínala antes de leerla')
        with opened(self.disk):
            card = mount(self.disk, read_only=True)
            files = {name: read(card / name) for name in (DB, 'config.bin')}
            for name, data in files.items():
                if data is None:
                    raise Stop(f'a la tarjeta le falta {name}')
        os.makedirs(out, exist_ok=True)
        for name, data in files.items():
            with open(Path(out, name), 'xb') as f:      # as root: a file or a link put there since the check stops it
                f.write(data)
        give_back(out)
        self.eject()
        say('LISTO: leí los favoritos de la tarjeta. Ya puedes sacarla.')

    def write(self):
        args = self.args
        if args.source and args.card != 'test':
            raise Stop('--from es solo para la tarjeta de prueba')
        if args.build and args.package:
            raise Stop('pon el paquete o --build, no los dos')
        if not args.build and not args.package:
            raise Stop('falta el paquete (o --build GAME THEME)')
        package = source = None
        if args.build:
            if args.card != 'original':
                raise Stop('--build es solo para la tarjeta original')
            self.check_build()
        else:
            package = load_package(args.package)
            source = load_package(args.source) if args.source else None
        self.connect()
        for folder, journal in self.saves.mine:
            if journal['state'] == 'saving':    # no file was written: start again, with every check
                self.saves.set(folder, journal, 'cancelled')
        unfinished = [(f, j) for f, j in self.saves.mine if j['state'] in ('writing', 'undoing')]
        folder, journal = unfinished[-1] if unfinished else (None, None)
        by_files = False    # a written original card is checked inside, by its files
        if journal:
            if args.build:
                package = self.saved_package(folder, journal)
            self.half_done = True
            if journal['package'] != {rel: sha(data) for rel, data in package.items()}:
                restore(self.disk)
                raise Stop('hay una copia sin terminar con otro paquete. Termínala con ese paquete o usa "undo".')
            check_save(folder, journal)
            say('Sigo la copia que quedó sin terminar.')
        elif args.card == 'original':
            by_files = bool(args.build and self.written())
            if not by_files:
                self.check_original()
                if args.build:
                    package = self.build_package()
        elif not source:
            restore(self.disk)
            raise Stop('para la tarjeta de prueba hace falta --from con el paquete que tiene ahora')
        with opened(self.disk):
            if journal:
                card = mount(self.disk)
                check_cut(card, folder, package)
                tidy(card, package)
                check_space(card, package)
                self.saves.set(folder, journal, 'writing')
            else:       # read only until the save is complete: a cut leaves the card's bytes as they were
                card = mount(self.disk, read_only=True)
                if args.card == 'test':
                    check_from(card, source, package)
                if by_files:
                    card, folder, journal, package = self.prepare_written(card)
                else:
                    folder, journal = self.saves.new(package)
                    journal['factory'] = args.card == 'original'    # it has just passed the image check
                if args.build:
                    keep(folder / 'package', package)
                    if args.image is None:  # only the real card consumes them: see consume()
                        journal['favs'] = {i: {'game': c['game'], 'fav': c['fav']}
                                           for i, c in self.inputs['changes'].items() if 'fav' in c}
                say('Guardando lo que hay en la tarjeta...')
                save_card(card, folder, journal, package)
                check_space(card, package)
                self.saves.set(folder, journal, 'writing')
                card = mount(self.disk)
            self.half_done = True
            say('Copiando el paquete...')
            tidy(card, package)
            for rel in in_order(package):
                put(card, rel, package[rel])
            tidy(card, package)
            say('Comprobando...')
            compare(self.disk, journal['package'])
        self.ready = 'No actualicé changes.json: ejecuta otra vez el mismo comando antes de jugar.'
        try:
            self.consume(journal)
        except (OSError, ValueError) as e:      # they stay saved: the next write applies them again
            say(f'Aviso: la tarjeta está lista, pero no pude actualizar changes.json ({e}). Los favoritos guardados '
                'siguen ahí y la próxima escritura los vuelve a aplicar.')
        self.ready = 'No pude anotar que terminé: ejecuta otra vez el mismo comando antes de jugar.'
        self.finish(folder, journal, 'done')
        say(f'LISTO: escribí y comprobé {len(package)} archivos. Saca la tarjeta y pruébala en la consola.\n'
            f'Lo que había está en {folder}')

    def undo(self):
        self.connect()
        if not self.written():
            restore(self.disk)      # a cut while saving leaves only the type byte changed
            raise Stop('no hay copia guardada de esta tarjeta: no hay nada que deshacer')
        folder, journal = self.written()[-1]
        if journal['state'] == 'undone':
            restore(self.disk)
            say('El último cambio ya está deshecho: no escribí ningún archivo.')
            return
        self.half_done = journal['state'] != 'done'
        check_save(folder, journal)
        if folder != self.saves.mine[-1][0]:
            say('El último intento no cambió la tarjeta: deshago la escritura anterior.')
        say(f'Deshago la escritura guardada en {folder}')
        replaced, added = journal['replaced'], journal['added']
        changed, kept = [], {}
        self.saves.set(folder, journal, 'undoing')
        with opened(self.disk):
            card = mount(self.disk)
            self.half_done = True
            tidy(card, journal['package'])
            say('Devolviendo lo que había...')
            for rel in in_order(replaced):
                now = read(card / rel)
                if now is not None and sha(now) not in (replaced[rel], journal['package'][rel]):
                    store(folder / 'changed' / f'{rel}.{sha(now)[:8]}', now)
                    changed.append(rel)
                put(card, rel, read(folder / 'files' / rel))
            for rel in added:
                now, new = read(card / rel), read(folder / 'added' / rel)
                if now is None:
                    continue
                if now == new or half(now, new):
                    os.remove(card / rel)
                else:
                    kept[rel] = sha(now)
            tidy(card, journal['package'])
            for rel in sorted(journal['added_folders'], reverse=True):  # the deepest first
                if (card / rel).is_dir() and not os.listdir(card / rel):
                    os.rmdir(card / rel)
            say('Comprobando...')
            journal['kept'] = kept      # saved with "undone": the next write takes these as they are
            compare(self.disk, {**replaced, **kept}, [rel for rel in added if rel not in kept])
        # only a repeated undo can put the favourites back, so the journal stays "undoing"
        self.ready = 'No actualicé changes.json: corrige el error y ejecuta otra vez "undo" antes de jugar.'
        self.put_back(journal)
        self.ready = 'No pude anotar que terminé: ejecuta otra vez "undo" antes de jugar.'
        self.finish(folder, journal, 'undone')
        if changed:
            say(f"Eran distintos (cambiados en la consola o a medias): {', '.join(changed)}. "
                f"Guardé una copia en {folder / 'changed'}")
        if kept:
            say(f"No borré estos, porque ya no son los del paquete: {', '.join(kept)}")
        say('LISTO: la tarjeta tiene otra vez lo que había. Sácala y pruébala en la consola.')


def main(argv):
    parser = argparse.ArgumentParser(prog='card.py')
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('write', 'undo', 'read'):
        command = commands.add_parser(name)
        command.add_argument('--card', choices=['original'] if name == 'read' else SIZES, required=True)
        command.add_argument('--image', metavar='diskN')
        if name == 'read':
            command.add_argument('out', metavar='OUT')
        if name == 'write':
            command.add_argument('package', nargs='?')
            command.add_argument('--build', nargs=2, metavar=('GAME', 'THEME'))
            command.add_argument('--from', dest='source', metavar='FOLDER')
    args = parser.parse_args(argv)
    run = None
    try:
        run = Run(args)
        with run.alone():
            getattr(run, args.command)()
        return 0
    except (Exception, KeyboardInterrupt) as e:
        why = e if isinstance(e, Stop) else 'interrumpido' if isinstance(e, KeyboardInterrupt) else repr(e)
        say(f'PARADO: {why}')
        if run and run.ready:
            say(f'La tarjeta está lista para la consola. {run.ready}')
        elif run and run.half_done:
            say('La tarjeta puede estar a medias. Siguiente paso: ejecuta otra vez el mismo comando para terminar, '
                'o "undo" para volver atrás.')
        else:
            say('No cambié ningún archivo de la tarjeta.')
        return 1
    finally:
        if run:
            give_back(run.root)


if __name__ == '__main__':
    def interrupt(*_):
        raise KeyboardInterrupt
    for number in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, interrupt)
    sys.exit(main(sys.argv[1:]))
