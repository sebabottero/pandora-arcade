"""Add and remove the games of the owner, for pandora.py: added.json and the copies in added/, in the data folder.

build.py reads them and puts the games in the package. Nothing here writes to a card."""
import collections,filecmp,json,os,re,shutil,zipfile
from pathlib import Path
import build,catalog as cleaning

# a zip with one of these inside is a console game, not an arcade one (.bin is left out: arcade sets use it)
CONSOLE=('.nes','.fds','.gb','.gbc','.gba','.sfc','.smc','.md','.gen','.smd','.gg','.sms','.n64','.z64','.pce')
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
def check_file(path,suffix):
    """Refuse what is not a game of the three systems, by its content. A zip is listed, never extracted."""
    if suffix=='.zip':
        try:
            with zipfile.ZipFile(path) as z: names=[n for n in z.namelist() if not n.endswith('/')]
        except(zipfile.BadZipFile,NotImplementedError) as e: raise ValueError(f'el .zip está roto: {path}') from e
        if not names: raise ValueError(f'el .zip está vacío: {path}')
        inside=[n for n in names if n.lower().endswith(CONSOLE)]
        if inside: raise ValueError(f'el .zip tiene un juego de consola ({inside[0]}): agregá ese archivo sin comprimir')
        return
    with open(path,'rb') as f: head=f.read(0xB3)
    if not(head[:4]==b'NES\x1a' if suffix=='.nes' else head[0xB2:]==b'\x96'): raise ValueError(f'no es un archivo {suffix}: {path}')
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
    """Copy the file, record the game and save added.json. The same .zip with emu changes a game added before.
    Returns (the record, warnings, its id if the category asked for replaces one saved with 'cat')."""
    source=Path(path); suffix=source.suffix.lower()
    if suffix not in build.SYSTEMS: raise ValueError(f"solo se agregan {', '.join(build.SYSTEMS)}: {source.name}")
    system,console,letters=build.SYSTEMS[suffix]
    if console and emu is not None: raise ValueError('--emu es solo para juegos arcade (.zip)')
    if cat is not None: cat=button_name(cat)
    check_file(source,suffix)
    stem=source.stem.lower() if suffix=='.zip' else source.stem
    name=''.join(c for c in stem if re.fullmatch(letters,c))
    if not name: raise ValueError(f'el nombre del archivo no tiene letras ni números: {source.name}')
    if name.lower() in build.BIOS: raise ValueError(f'{name} es un BIOS de la consola, no un juego')
    old=next((g for g in added['games'] if g['suffix']==suffix and g['game'].lower()==name.lower()),None)
    copy=folder/'added'/(name+suffix)
    if old and not(emu is not None and copy.is_file() and filecmp.cmp(source,copy,shallow=False)):
        raise ValueError(f"ya está agregado: {old['title']} (id {old['id']}). Para cambiar el emulador: el mismo .zip con --emu")
    if title is None: title=old['title'] if old else cleaning.clean(source.stem)
    title=title.strip()
    if not(title.isprintable() and build.balanced(title).strip()): raise ValueError('falta un título: usá --title')
    rows=catalog+[build.added_row(g) for g in added['games']]
    existing=same_game(rows,name,suffix,title,system,old and old['id'])
    if existing: raise ValueError(f'ya está en el catálogo: {existing}')
    model=arcade_model(catalog,name,emu) if not console else next(iter(build.factory(catalog,system,console)),None)
    if not model: raise ValueError(f'el catálogo no tiene un juego de fábrica de {system} para usar de modelo')
    record=dict(id=old['id'] if old else added['next'],game=old['game'] if old else name,suffix=suffix,emu=model['emu'],title=title,
                cat=cat or(old['cat'] if old else 'Otros'),base=[model['id'],model['game']])
    if old: added['games'][added['games'].index(old)]=record
    else:
        copy.parent.mkdir(exist_ok=True)
        new=copy.with_name(copy.name+'.new'); shutil.copyfile(source,new); os.replace(new,copy)
        added['games'].append(record); added['next']+=1
        added['gone']=[k for k in added['gone'] if k!=f'{name}|{suffix}']
    save(folder/'added.json',added)
    warnings=['el nombre del archivo no es un nombre de set: la consola puede no cargarlo'] if suffix=='.zip' and stem!=name else []
    return record,warnings,old['id'] if old and cat else None
def remove(folder,added,changes,record):
    """changes.json first, then added.json, then the copy: a cut in the middle leaves nothing that stops a build."""
    if changes.pop(str(record['id']),None): save(folder/'changes.json',changes)
    added['games'].remove(record); added['gone'].append(f"{record['game']}|{record['suffix']}")
    save(folder/'added.json',added)
    (folder/'added'/(record['game']+record['suffix'])).unlink(missing_ok=True)
