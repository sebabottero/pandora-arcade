"""Add and remove the games of the owner, for pandora.py: added.json and the copies in added/, in the data folder.

build.py reads them and puts the games in the package. Nothing here writes to a card."""
import collections,contextlib,filecmp,json,lzma,os,re,shutil,tempfile,zipfile,zlib
from pathlib import Path
import build,catalog as cleaning

# a zip with one of these inside is a console game, not an arcade one. .bin and .img are not here: arcade sets use them
DREAMCAST=('.gdi','.cdi')                # their tracks look like games, so these are told first
NO_EMULATOR=('.nds','.n64','.z64','.v64','.pce','.cso','.fds','.rvz','.wbfs',*DREAMCAST)
NO_FORMAT=('.iso','.cue','.chd','.7z','.zip','.ecm','.mdf','.mds')
CONSOLE=(*(s for s in build.SYSTEMS if s not in('.zip','.bin','.img')),*NO_EMULATOR,*NO_FORMAT)
SECTOR=2352                              # of a raw PS1 disc image
SYNC=b'\0'+b'\xff'*10+b'\0'              # how each of its sectors starts
LOGO=bytes.fromhex('ceed6666cc0d000b')   # how the header of every Game Boy game goes on at 0x104
LIMIT,DISC_LIMIT=64<<20,1<<30            # bytes unpacked from a .zip: a cartridge, a PS1 disc
# how a zip that cannot be read fails: zipfile and its three decompressors
READ_ERRORS=(zipfile.BadZipFile,zlib.error,lzma.LZMAError,OSError,EOFError,RuntimeError,NotImplementedError,ValueError)
def save(path,data):
    new=path.with_name(path.name+'.new')
    new.write_text(json.dumps(data,ensure_ascii=False,indent=1)+'\n',encoding='utf8'); os.replace(new,path)
def glued(name):
    """As the search of the console: capitals and digits only. Empty when nothing is left."""
    key=build.searchkey(name,limit=9999).split()[0]
    return '' if key=='X' and 'X' not in name.upper() else key
def button_name(text):
    name=next((name for name in build.buttons() if name.lower()==text.lower()),None)
    if not name: raise ValueError(f"no existe la categoría {text!r}. Las que hay: {', '.join(build.buttons())}")
    return name
def sega(head): return b'SEGA' in(head[0x100:0x104],head[0x101:0x105])
def check_file(path,suffix,told):
    """Refuse what is not a game of its system, by its content. An arcade .zip was already listed by game_file."""
    if suffix=='.zip': return
    size=os.path.getsize(path)
    with open(path,'rb') as f: head=f.read(17*SECTOR)
    if suffix=='.nes': good=head[:4]==b'NES\x1a'
    elif suffix=='.gba': good=head[0xB2:0xB3]==b'\x96'
    elif suffix in('.sfc','.smc'): good=size>=32<<10 and size%1024 in(0,512)    # 512: a copier header
    elif suffix in('.gb','.gbc'): good=head[0x104:0x104+len(LOGO)]==LOGO
    elif suffix in('.gg','.sms'): good=size>=8<<10 and size%8192 in(0,512)
    elif suffix in('.md','.gen'): good=sega(head)
    elif suffix=='.smd': good=head[8:10]==b'\xaa\xbb' or sega(head)
    elif suffix=='.pbp': good=head[:4]==b'\0PBP'
    else: good=head.startswith(SYNC) and b'PLAYSTATION' in head[16*SECTOR:]
    if not good: raise ValueError(f'no es un archivo {suffix}: {told}')
def entries(z):
    """(entry, its name without folders) of what may be a game: not the folders, the extras of macOS or a readme."""
    for info in z.infolist():
        if info.is_dir(): continue
        name=info.filename
        if not info.flag_bits&0x800:        # no UTF-8 mark: zipfile read it as cp437, and many are UTF-8 all the same
            with contextlib.suppress(UnicodeError): name=name.encode('cp437').decode()
        *folders,base=re.split(r'[/\\]',name)
        if '__macosx' in(f.lower() for f in folders) or base.lower().startswith(('._','readme')): continue
        yield info,base
def console_suffix(z,info,base):
    """The suffix that makes this entry a console game, or None. .bin, .img and .md are one only by their content: one
    that cannot be read is left as part of an arcade set."""
    suffix='.'+base.rpartition('.')[2].lower() if '.' in base else ''
    if suffix not in('.bin','.img','.md'): return suffix if suffix in CONSOLE else None
    try:
        with z.open(info) as f: head=f.read(0x105)
    except READ_ERRORS: return None
    return suffix if(sega(head) if suffix=='.md' else head.startswith(SYNC)) else None
def chunks(z,info,broken):
    """The content of an entry. Only a failure to read it is a broken zip: not one to write what was read."""
    try:
        with z.open(info) as f:
            while chunk:=f.read(1<<20): yield chunk
    except READ_ERRORS as e: raise ValueError(broken) from e
def no_emulator(told): return ValueError(f'la consola no tiene emulador para ese juego: {told}')
def one_game(z,source,broken):
    """(entry, name, suffix) of the console game inside the zip, or None: it is an arcade game."""
    if all(i.is_dir() for i in z.infolist()): raise ValueError(f'el .zip está vacío: {source}')
    games=list(entries(z))
    found=[(info,base,suffix) for info,base in games if(suffix:=console_suffix(z,info,base))]
    for _,base,suffix in found:
        if suffix in DREAMCAST: raise no_emulator(f'{source} ({base})')
    sheets=[]                           # (files, tracks) of each .cue
    for info,_,suffix in found:
        if suffix!='.cue': continue
        text=next(chunks(z,info,broken),b'').decode('utf-8-sig','replace')
        sheets.append(tuple(len(re.findall(rf'(?im)^\s*{word}\s',text)) for word in('FILE','TRACK')))
        if max(sheets[-1])>1: raise ValueError(f'no se admiten juegos de PS1 con varias pistas (.cue): {source}')
    # one disc of one track next to its sheet: the data file is the game
    data=sum(suffix in('.bin','.img') for *_,suffix in found)
    if sheets==[(1,1)] and data==1: found=[f for f in found if f[2]!='.cue']
    # a .bin or .img with no sync next to a disc is one of its audio tracks
    if data and data<sum(base.lower().endswith(('.bin','.img')) for _,base in games):
        raise ValueError(f'el .zip tiene un juego de PS1 con varias pistas, y solo se admite un archivo por juego: {source}')
    # a .cue that stayed next to its one disc, and a .mds next to its .mdf: one game, so the reason is the format
    cues=[f for f in found if f[2]=='.cue']
    if cues and len(found)==len(cues)+1 and any(suffix in('.bin','.img','.pbp') for *_,suffix in found): found=cues[:1]
    if found and all(suffix in('.mdf','.mds') for *_,suffix in found): found=found[:1]
    if len(found)>1:
        raise ValueError(f'el .zip tiene varios juegos ({found[0][1]} y {found[1][1]}): agregá de a uno, cada uno en su .zip: {source}')
    return found[0] if found else None
@contextlib.contextmanager
def game_file(source):
    """(the file to copy, its name without suffix, its suffix, what a refusal calls it). A .zip with one console game is
    that game, unpacked apart from the data folder under a fixed name; one with none is an arcade game, as it is."""
    stem,suffix=source.stem,source.suffix.lower()
    if suffix!='.zip': yield source,stem,suffix,str(source); return
    broken=f'el .zip está roto: {source}'
    with open(source,'rb') as f, tempfile.TemporaryDirectory() as temp:     # a missing file fails here, as itself
        try: z=zipfile.ZipFile(f)
        except READ_ERRORS as e: raise ValueError(broken) from e
        told,file=str(source),source
        with z:
            if game:=one_game(z,source,broken):
                info,base,suffix=game; stem=base[:-len(suffix)]; told=f'{source} ({base})'
                if suffix in NO_EMULATOR: raise no_emulator(told)
                if suffix not in build.SYSTEMS or suffix=='.zip': raise ValueError(f'el .zip trae un formato no soportado: {told}')
                limit=DISC_LIMIT if build.SYSTEMS[suffix][0]=='PS1' else LIMIT
                file=Path(temp,'game'+suffix); size=0
                with open(file,'wb') as target:
                    for chunk in chunks(z,info,broken):
                        size+=len(chunk)
                        if size>limit: raise ValueError(f'es demasiado grande, el máximo son {limit>>20} MB: {told}')
                        target.write(chunk)
        yield file,stem,suffix,told
def arcade_model(catalog,name,emu):
    """The factory game to copy: of the emulator asked for, else of the family of the name, else of the most used one."""
    rows=[r for r in catalog if r['platform']=='Arcade' and r.get('files') and not r.get('copy')]
    emus=collections.Counter(r['emu'] for r in rows)
    if emu is not None and emu not in emus:
        raise ValueError(f"no hay juegos arcade con el emulador {emu}. Los que hay: {', '.join(map(str,sorted(emus)))}")
    family=lambda r:len(os.path.commonprefix([name,r['game'].lower()]))
    near=max((r for r in rows if family(r)>=4),key=lambda r:(family(r),r['keep'],-r['id']),default=None)
    if emu is None: emu=near['emu'] if near else max(emus,key=lambda e:(emus[e],-e),default=None)
    if near and near['emu']==emu: return near
    return next(iter(build.factory(catalog,'Arcade',emu)),None)
def same_game(rows,name,suffix,title,system,own=None):
    """The label of the game that already has this file, or this title on this system. own: the id being added again."""
    def forms(t):   # as the console searches it, and as catalog.py compares titles ("&"/"and", a leading "The")
        t=cleaning.clean(build.balanced(t))
        return {form for form in(glued(t),cleaning.norm(t)) if form}
    wanted=forms(title)
    for r in rows:
        if r['id']==own: continue
        if r['suffix'].lower()==suffix and name.lower() in(r['game'].lower(),re.sub('[^A-Za-z0-9]','',r['game']).lower()): return r['label']
        if r['keep'] and r['platform']==system and any(wanted&forms(t) for t in(r['label'],*r.get('alt',()))):
            return r['label']
    return None
def add(folder,catalog,added,path,title=None,cat=None,emu=None):
    """Copy the file, record the game and save added.json. A .zip with a console game inside adds that game. The same
    arcade .zip with emu changes a game added before.
    Returns (the record, warnings, its id if the category asked for replaces one saved with 'cat')."""
    source=Path(path); suffix=source.suffix.lower()
    if suffix not in build.SYSTEMS: raise ValueError(f"solo se agregan {', '.join(build.SYSTEMS)}: {source.name}")
    not_arcade='--emu es solo para juegos arcade (.zip)'
    if build.SYSTEMS[suffix][1] and emu is not None: raise ValueError(not_arcade)
    if cat is not None: cat=button_name(cat)
    with game_file(source) as(file,stem,suffix,told):
        system,console,letters=build.SYSTEMS[suffix]
        if console and emu is not None: raise ValueError(not_arcade)     # again: a .zip may hold a console game
        check_file(file,suffix,told)
        own=stem.lower() if suffix=='.zip' else stem
        name=''.join(c for c in own if re.fullmatch(letters,c))
        if not name: raise ValueError(f'el nombre del archivo no tiene letras ni números: {Path(told).name}')
        if name.lower() in build.BIOS: raise ValueError(f'{name} es un BIOS de la consola, no un juego')
        old=next((g for g in added['games'] if g['suffix']==suffix and g['game'].lower()==name.lower()),None)
        copy=folder/'added'/(name+suffix)
        if old and not(emu is not None and copy.is_file() and filecmp.cmp(file,copy,shallow=False)):
            hint='. Para cambiar el emulador: el mismo .zip con --emu' if suffix=='.zip' else ''
            raise ValueError(f"ya está agregado: {old['title']} (id {old['id']}){hint}")
        if title is None: title=old['title'] if old else cleaning.clean(stem)
        title=title.strip()
        if not(title.isprintable() and build.balanced(title).strip()): raise ValueError('falta un título: usá --title')
        rows=catalog+[build.added_row(g) for g in added['games']]
        existing=same_game(rows,name,suffix,title,system,old and old['id'])
        if existing: raise ValueError(f'ya está en el catálogo: {existing}')
        # a system with no factory game takes the other fields of a GBA one
        lender,its=('GBA',10) if console in build.FOLDERS else(system,console)
        model=arcade_model(catalog,name,emu) if not console else next(iter(build.factory(catalog,lender,its)),None)
        if not model: raise ValueError(f'el catálogo no tiene un juego de fábrica de {lender} para usar de modelo')
        record=dict(id=old['id'] if old else added['next'],game=old['game'] if old else name,suffix=suffix,emu=console or model['emu'],
                    title=title,cat=cat or(old['cat'] if old else 'Otros'),base=[model['id'],model['game']])
        if old: added['games'][added['games'].index(old)]=record
        else:
            copy.parent.mkdir(exist_ok=True)
            new=copy.with_name(copy.name+'.new'); shutil.copyfile(file,new); os.replace(new,copy)
            added['games'].append(record); added['next']+=1
            added['gone']=[k for k in added['gone'] if k!=f'{name}|{suffix}']
        save(folder/'added.json',added)
        warnings=['el nombre del archivo no es un nombre de set: la consola puede no cargarlo'] if suffix=='.zip' and own!=name else []
        return record,warnings,old['id'] if old and cat else None
def remove(folder,added,changes,record):
    """changes.json first, then added.json, then the copy: a cut in the middle leaves nothing that stops a build."""
    if changes.pop(str(record['id']),None): save(folder/'changes.json',changes)
    added['games'].remove(record); added['gone'].append(f"{record['game']}|{record['suffix']}")
    save(folder/'added.json',added)
    (folder/'added'/(record['game']+record['suffix'])).unlink(missing_ok=True)
