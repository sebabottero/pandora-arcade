"""Copy a package built by build.py to the console's microSD, or take it back. macOS only (diskutil).

Usage: sudo PANDORA_DATA=<data folder> python3 card.py write --card test|original PACKAGE [--from FOLDER]
       sudo PANDORA_DATA=<data folder> python3 card.py undo --card test|original
--image diskN rehearses on an attached disk image, without sudo. --from (test card only) is the package on the card now.
What is replaced is saved first under PANDORA_DATA/copias-tarjeta/. Rules: docs/decisions/006-card-script.md."""
import argparse, contextlib, hashlib, json, os, plistlib, re, shutil, signal, sqlite3, struct, subprocess, sys, time
from pathlib import Path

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

    def mount(self):
        self.diskutil('mount', 'nobrowse', f'{self.name}s3')
        return self.info(f'{self.name}s3').get('MountPoint')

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


def write_synced(path, data):
    with open(path, 'wb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def store(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    write_synced(path, data)


def fsync_folder(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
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
    db = sqlite3.connect((root / DB).resolve().as_uri() + '?mode=ro&immutable=1', uri=True)
    try:
        rows = db.execute('select count(*) from tbl_game').fetchone()[0]
    finally:
        db.close()
    if len(files['config.bin']) != 16 * rows:
        raise Stop(f'config.bin de {folder} no tiene una fila por juego ({rows} juegos)')
    return files


def find(kind, image):
    """The one disk this run may touch. Never guesses."""
    size = SIZES[kind]
    if image:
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
    found = []
    for name in Disk.external():
        info = Disk.info(name)
        if (info.get('TotalSize') == size and info.get('BusProtocol') == 'USB'
                and info.get('Internal') is False and info.get('RemovableMedia') is True):
            found.append(name)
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


def mount(disk):
    folder = disk.mount()
    if not folder or not Path(folder, 'dx.en.1280x720').is_dir():
        raise Stop('no encuentro los juegos en la partición 3')
    return Path(folder)


@contextlib.contextmanager
def opened(disk):
    """The games partition, mounted. The type byte is back to 0x83 however this ends."""
    try:
        set_type(disk, FAT32)
        yield mount(disk)
    finally:
        restore(disk)


class Saves:
    """One folder per write under PANDORA_DATA/copias-tarjeta: what was there, what was added, and a journal."""
    def __init__(self, root, card, rehearsal, serial):
        self.root, self.who = root, dict(card=card, rehearsal=rehearsal, serial=serial)
        self.all = []
        for path in root.glob('*/journal.json'):
            journal = json.loads(path.read_text())
            self.all.append((journal['n'], path.parent, journal))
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
            os.chown(path, *ids)


def check_from(card, source):
    """The test card must hold the package in source, and the favourites it was built with."""
    if read(card / DB) != source[DB]:
        raise Stop('la lista de juegos de la tarjeta no es la del paquete de --from')
    config = read(card / 'config.bin') or b''
    # the favourite mark is the second number of each 16-byte record
    marks = lambda data: [mark for _, mark, _, _ in struct.iter_unpack('<4i', data)]
    if len(config) != len(source['config.bin']) or marks(config) != marks(source['config.bin']):
        raise Stop('los favoritos de la tarjeta no son los de --from: marcaste o quitaste alguno en la consola. '
                   'Construye el paquete otra vez con esos favoritos.')
    if read(card / 'rcp_roms') != source['rcp_roms']:
        say('Aviso: los recientes de la tarjeta son distintos y se van a reemplazar.')
    if config != source['config.bin']:
        say('Aviso: hay otros ajustes de juegos distintos en la tarjeta (config.bin) y se van a reemplazar.')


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


def compare(disk, hashes, gone=()):
    """Unmount and mount again, so what is read comes from the card and not from the Mac's memory."""
    disk.unmount()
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
        data = os.environ.get('PANDORA_DATA')
        if not data:    # never next to the script: a save in a worktree would be lost with it
            raise Stop('falta PANDORA_DATA, la carpeta de datos donde se guardan las copias: '
                       'sudo PANDORA_DATA=<carpeta> python3 card.py ...')
        if not os.path.isdir(data):
            raise Stop(f'no existe la carpeta de datos: {data}')
        self.root = Path(data, 'copias-tarjeta')

    def connect(self):
        self.disk = Disk(find(self.args.card, self.args.image))
        table(self.disk)
        serial = self.disk.read(PARTITION, 512)[67:71].hex()    # FAT32 volume serial number
        self.saves = Saves(self.root, self.args.card, bool(self.args.image), serial)

    def finish(self, folder, journal, state):
        self.saves.set(folder, journal, state)
        try:
            self.disk.eject()
        except (OSError, subprocess.CalledProcessError):
            say('No pude expulsar la tarjeta: expúlsala desde el Finder.')

    def write(self):
        args = self.args
        if args.source and args.card != 'test':
            raise Stop('--from es solo para la tarjeta de prueba')
        package = load_package(args.package)
        source = load_package(args.source) if args.source else None
        self.connect()
        opening = [(f, j) for f, j in self.saves.mine if j['state'] not in ('done', 'undone')]
        folder, journal = opening[-1] if opening else (None, None)
        if journal:
            self.half_done = journal['state'] != 'saving'
            if journal['package'] != {rel: sha(data) for rel, data in package.items()}:
                restore(self.disk)
                raise Stop('hay una copia sin terminar con otro paquete. Termínala con ese paquete o usa "undo".')
            if journal['state'] != 'saving':
                check_save(folder, journal)
            say('Sigo la copia que quedó sin terminar.')
        elif args.card == 'original':
            say('Leyendo toda la tarjeta para compararla con su imagen (varios minutos)...')
            whole = hashlib.sha256()
            for chunk in self.disk.chunks():
                whole.update(chunk)
            if whole.hexdigest() != ORIGINAL_SHA256:
                raise Stop('la tarjeta original no es igual a su imagen pandora-sd.img. Guarda este mensaje y no la uses '
                           'en la consola hasta saber por qué.')
            folder, journal = self.saves.new(package)
        elif not source:
            restore(self.disk)
            raise Stop('para la tarjeta de prueba hace falta --from con el paquete que tiene ahora')
        with opened(self.disk) as card:
            if journal is None:
                check_from(card, source)
                folder, journal = self.saves.new(package)
            if journal['state'] == 'saving':
                say('Guardando lo que hay en la tarjeta...')
                save_card(card, folder, journal, package)
            else:
                check_cut(card, folder, package)
            tidy(card, package)
            if shutil.disk_usage(card).free < sum(map(len, package.values())) + (1 << 20):
                raise Stop('no hay espacio libre suficiente en la tarjeta')
            self.saves.set(folder, journal, 'writing')
            self.half_done = True
            say('Copiando el paquete...')
            for rel in in_order(package):
                put(card, rel, package[rel])
            tidy(card, package)
            say('Comprobando...')
            compare(self.disk, journal['package'])
        self.finish(folder, journal, 'done')
        say(f'LISTO: escribí y comprobé {len(package)} archivos. Saca la tarjeta y pruébala en la consola.\n'
            f'Lo que había está en {folder}')

    def undo(self):
        self.connect()
        if not self.saves.mine:
            restore(self.disk)      # a cut before the first save leaves only the type byte changed
            raise Stop('no hay copia guardada de esta tarjeta: no hay nada que deshacer')
        folder, journal = self.saves.mine[-1]
        if journal['state'] in ('undone', 'saving'):
            restore(self.disk)
            if journal['state'] == 'saving':    # it stopped while saving: the card was never written
                self.saves.set(folder, journal, 'undone')
            say('El último cambio ya está deshecho: no escribí ningún archivo.')
            return
        self.half_done = journal['state'] != 'done'
        check_save(folder, journal)
        replaced, added = journal['replaced'], journal['added']
        changed, kept = [], []
        self.saves.set(folder, journal, 'undoing')
        with opened(self.disk) as card:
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
                    kept.append(rel)
            tidy(card, journal['package'])
            for rel in sorted(journal['added_folders'], reverse=True):  # the deepest first
                if (card / rel).is_dir() and not os.listdir(card / rel):
                    os.rmdir(card / rel)
            say('Comprobando...')
            compare(self.disk, replaced, [rel for rel in added if rel not in kept])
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
    for name in ('write', 'undo'):
        command = commands.add_parser(name)
        command.add_argument('--card', choices=SIZES, required=True)
        command.add_argument('--image', metavar='diskN')
        if name == 'write':
            command.add_argument('package')
            command.add_argument('--from', dest='source', metavar='FOLDER')
    args = parser.parse_args(argv)
    run = None
    try:
        run = Run(args)
        getattr(run, args.command)()
        return 0
    except (Exception, KeyboardInterrupt) as e:
        why = e if isinstance(e, Stop) else 'interrumpido' if isinstance(e, KeyboardInterrupt) else repr(e)
        say(f'PARADO: {why}')
        if run and run.half_done:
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
