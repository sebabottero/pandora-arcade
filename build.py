"""Write the cleaned catalog, favourites and theme to a new or empty output folder. Never deletes ROMs.

Usage: build.py GAME_DIR OUT_DIR THEME_DIR [FAVOURITES_DIR]. catalog.json is read from PANDORA_DATA, else from next to
this script. THEME_DIR has one dx.<language>.1280x720 folder per language, as theme.py writes it. FAVOURITES_DIR has
the games4000.db, config.bin and rcp_roms read from the card: its marks replace the catalog's, and its per-game settings
and recent games are kept (not the settings of an added game whose emulator changed).
The changes saved by pandora.py (changes.json, next to catalog.json) win over both. The games added with it (added.json and
the files in added/) join the catalog. movies-propias/<name of the game on the card>.avi, next to catalog.json, is the video
of that game."""
import collections,json,re,struct,sqlite3,shutil,os,sys
from pathlib import Path
import classics
H=os.environ.get('PANDORA_DATA') or os.path.dirname(os.path.abspath(__file__))
FAV,NONE=5,0   # extra_info 5 ("3d") is reused: its menu tile now reads "Favoritos"
ROWFONT='OpenSans-Semibold.ttf'; ROWSIZE=25; ROWPX=385
LANGS=('en','sp','cn','ko','tw')
GBA_CFG='videoThreadEnable=1\ngame_buffer_width = "256"\ngame_buffer_height = "240"\naudio_sample=1\n'   # as DragonBallAdventureA.cfg
key=lambda r:f"{r['game']}|{r['suffix']}|{r['emu']}"
# added games: suffix -> system, emulator (None: several) and the letters of a file name
SYSTEMS={'.nes':('NES',9,'[A-Za-z0-9]+'),'.gba':('GBA',10,'[A-Za-z0-9]+'),'.zip':('Arcade',None,'[a-z0-9_]+'),
         **{suffix:(system,emu,'[A-Za-z0-9]+') for system,emu,suffixes in(('SNES',15,'.sfc .smc'),('GBC',12,'.gb .gbc'),
            ('GG',13,'.gg'),('SMS',13,'.sms'),('MD',17,'.md .gen .smd'),('PS1',16,'.bin .img .pbp')) for suffix in suffixes.split()}}
# the systems with no factory game to copy: the card folder of their emulator, and the database fields that are not the
# model's. The model of their other fields is the first factory GBA game.
FOLDERS={12:'romsgbc',13:'romsgg',15:'romssfc',16:'romsp',17:'romsmd'}
FIELDS=dict(max_life=0,min_life=0,difficulty=0,wait_time=360,charge_type=0,support_state=1,support_hd=1,arcade=0)
OWN_FIELDS={16:dict(arcade=1,wait_time=1140),17:dict(arcade=1)}
BIOS=('neogeo','pgm')   # an arcade game with one of these names would replace the BIOS
FIRST_ID=100000         # ids of added games: the factory ones are far below
def balanced(s): return re.sub(r'\s*\([^)]*$','',s).strip() or s
def searchkey(label,alt=(),limit=72):
    """Full title, first glued and then spaced, so SUPERMARIO, MARIO and MARIO BROS all hit. Factory keys reach 73 bytes.
    alt: other names of the game, its proper one first. Only that one can cost the glued form and then its last
    words; each of the others is added when it fits whole."""
    import unicodedata
    def words(name):
        t=unicodedata.normalize('NFKD',name).encode('ascii','ignore').decode().upper()
        return ' '.join(re.findall(r'[A-Z0-9]+',t.replace("'",'')))
    sp=words(label); glued=sp.replace(' ','')
    key=glued+' '+sp if ' ' in sp and len(glued)+1+len(sp)<=limit else glued[:limit]
    names=[n for n in map(words,alt) if f' {n} ' not in f' {sp} ']   # the shown name already has it
    if names:
        # a longer name that holds the first one takes its place when it costs nothing
        first=max((n for n in names if f' {names[0]} ' in f' {n} ' and len(key+' '+n)<=limit),key=len,default=names[0])
        if len(key+' '+first)<=limit: key+=' '+first
        else:
            key=sp[:limit]
            for word in first.split():
                if len(key)+1+len(word)>limit: break
                key+=' '+word
        for name in names:
            if f' {name} ' not in f' {key} ' and len(key+' '+name)<=limit: key+=' '+name
    return key or 'X'
def fit(label,font):
    if font.getlength(label)<=ROWPX: return label
    while font.getlength(label+'...')>ROWPX: label=label[:-1]
    return label.rstrip(' -:')+'...'
def shown(labels,font):
    """label -> the text of its row. Labels cut to the same text get a shorter start and the words that tell them apart."""
    cuts={}
    for label in labels: cuts.setdefault(fit(label,font),set()).add(label)
    texts={}
    for cut,same in cuts.items():
        shared=os.path.commonprefix([label.split() for label in same])   # whole words; a label alone shares them all
        for label in same:
            tail=' '.join(label.split()[len(shared):]).lstrip('- ').split(' - ')[0]
            texts[label]=cut
            if shared and tail:
                start=' '.join(shared)
                # a very long ending: the start keeps a third of the row and fit() cuts the ending
                while font.getlength(start+'... '+tail)>ROWPX and font.getlength(start+'...')>ROWPX/3: start=start[:-1]
                texts[label]=fit(start.rstrip(' -:')+'... '+tail,font)
    return texts
def load_font(game):
    from PIL import ImageFont   # here, not at the top: the tests run without Pillow
    return ImageFont.truetype(f'{game}/dx.en.1280x720/ttfs/{ROWFONT}',ROWSIZE)
def order(cat):
    """Most popular first (rank, from classics.apply; a game without one counts as 0), then alphabetical. Favourites too:
    the console lists them first by itself, and again in their place."""
    k=[r for r in cat if r['keep']]
    return sorted(k,key=lambda r:(r.get('rank',0),re.sub(r'^(the|a|an) ','',r['label'].lower()).lstrip("'\"!¡¿ "),r['platform']))
def read_favs(game):
    """Favourites marked on the console itself: config.bin is indexed by position, ordered by id."""
    return dict(card_rows(game))
def card_rows(game):
    """(game|suffix|emu, its four numbers in config.bin) for each row of the card, by position."""
    db=sqlite3.connect(Path(game,'games4000.db').resolve().as_uri()+'?mode=ro&immutable=1',uri=True)   # as_uri: a "#" or "%" in the path
    rows=db.execute('select game,suffix,emu_type from tbl_game order by id').fetchall(); db.close()
    d=open(game+'/config.bin','rb').read()
    if len(d)!=16*len(rows): raise ValueError('config.bin no coincide con la base de juegos')
    return [(f'{g}|{s}|{e}',list(struct.unpack_from('<4i',d,i*16))) for i,(g,s,e) in enumerate(rows)]
def with_favs(games,folder,gone=()):
    """The games with the marks of the card, and no others, its per-game settings (not those of an added game whose
    emulator changed) and its recents (rcp_roms, when the folder has it). gone: "game|suffix" of the added games removed."""
    rows=card_rows(folder); cfgs=dict(rows)
    added={f"{r['game']}|{r['suffix']}":key(r) for r in games if 'base' in r}
    now=lambda k:added.get(k.rsplit('|',1)[0],k)    # an added game: with whatever emulator it had then
    marked={now(k) for k,cfg in cfgs.items() if cfg[1]}
    lost={k for k in marked-set(map(key,games)) if k.rsplit('|',1)[0] not in gone}
    if lost: raise ValueError(f'favoritos de la tarjeta que no están en la lista: {sorted(lost)}')
    recents=None
    if os.path.isfile(folder+'/rcp_roms'):
        recents={}
        for n in map(int,Path(folder,'rcp_roms').read_text().split()):
            if 0<=n<len(rows): recents.setdefault(now(rows[n][0]),len(recents))
    done=[]
    for r in games:
        k=key(r); r=dict(r,fav=k in marked)
        if k in cfgs: r['cfg']=cfgs[k]; r['first']=cfgs[k][0]
        if recents is not None:
            r.pop('recent',None)
            if k in recents: r['recent']=recents[k]
        done.append(r)
    return done
def plain_names(games,catalog):
    """An added game (copy) gets a file name without spaces: the console starts games with a text command."""
    done=[]; used={(r['game'].lower(),r['suffix'].lower()) for r in catalog if not r.get('copy')}   # the card ignores the letter case
    for r in games:
        if r.get('copy') and 'base' not in r:     # one added with pandora.py already has its final name
            s,d=r['copy']; name=re.sub('[^A-Za-z0-9]','',r['game'])
            if (name.lower(),r['suffix'].lower()) in used: raise ValueError(f'dos juegos con el mismo archivo: {name}')
            used.add((name.lower(),r['suffix'].lower()))
            r=dict(r,game=name,copy=[s,f'{os.path.dirname(d)}/{name}{os.path.splitext(d)[1]}'])
        done.append(r)
    return done
def buttons():
    """Button name -> (game_type, extra_info)."""
    return {**{name:(cat,extra) for name,(cat,extra,_) in classics.LISTS.items()},'Otros':(classics.OTHERS,0)}
def read_json(path,check,empty):
    """A file that pandora.py saves. No file is empty; anything that check() does not accept stops."""
    def once(pairs):
        if len(dict(pairs))!=len(pairs): raise ValueError('una clave está repetida')
        return dict(pairs)
    try:
        with open(path,encoding='utf8') as f: data=json.load(f,object_pairs_hook=once)
        check(data)
    except FileNotFoundError: return empty
    except ValueError as e: raise ValueError(f'{path} está dañado: {e}') from e
    return data
def read_changes(path):
    """{catalog id as text: {'game': its name in the catalog, 'fav': bool, 'cat': button name}}, with fav, cat or both.
    No file is no changes; anything else that is not exactly that stops, as a guess would lose or invent a change."""
    def check(changes):
        if type(changes) is not dict: raise ValueError('no es un objeto')
        for i,c in changes.items():
            if not(re.fullmatch('0|[1-9][0-9]*',i) and type(c) is dict and type(c.get('game')) is str and {'game'}<set(c)<={'game','fav','cat'}
                    and type(c.get('fav',True)) is bool and ('cat' not in c or type(c['cat']) is str and c['cat'] in buttons())):
                raise ValueError(f'el cambio {i!r} no es válido: {c!r}')
    return read_json(path,check,{})
def read_added(path):
    """{'next': the next id, 'games': [{id, game, suffix, emu, title, cat, base: [id, game] of its factory model}],
    'gone': ["game|suffix" removed]}. The paths on disk are made from these fields, so each one is checked."""
    def valid(g,next_id):
        if not(type(g) is dict and set(g)=={'id','game','suffix','emu','title','cat','base'}): return False
        if not(all(type(g[k]) is str for k in('game','suffix','title','cat')) and type(g['id']) is int and type(g['emu']) is int): return False
        if g['suffix'] not in SYSTEMS: return False
        _,emu,letters=SYSTEMS[g['suffix']]; base=g['base']
        return (FIRST_ID<=g['id']<next_id and re.fullmatch(letters,g['game']) is not None and g['game'].lower() not in BIOS
                and emu in(None,g['emu']) and g['title'].isprintable() and balanced(g['title']).strip()!='' and g['cat'] in buttons()
                and type(base) is list and len(base)==2 and type(base[0]) is int and type(base[1]) is str)
    def check(a):
        if not(type(a) is dict and set(a)=={'next','games','gone'} and type(a['next']) is int and a['next']>=FIRST_ID
               and type(a['games']) is list and type(a['gone']) is list): raise ValueError('no tiene la forma esperada')
        for k in a['gone']:
            if not(type(k) is str and re.fullmatch(rf"[A-Za-z0-9_]+\|\.({'|'.join(s[1:] for s in SYSTEMS)})",k)): raise ValueError(f'un juego sacado no es válido: {k!r}')
        for g in a['games']:
            if not valid(g,a['next']): raise ValueError(f'el juego no es válido: {g!r}')
        for same in([g['id'] for g in a['games']],[(g['game'].lower(),g['suffix']) for g in a['games']]):
            if len(set(same))!=len(same): raise ValueError('un juego está repetido')
    return read_json(path,check,dict(next=FIRST_ID,games=[],gone=[]))
def factory(catalog,system,emu):
    """The factory games with a file that run on this emulator: the visible ones first, then by id."""
    return sorted((r for r in catalog if r['platform']==system and r['emu']==emu and r.get('files') and not r.get('copy')),
                  key=lambda r:(not r['keep'],r['id']))
def added_row(g):
    """An added game as a catalog row, from added.json alone."""
    cat,extra=buttons()[g['cat']]
    return dict(id=g['id'],game=g['game'],suffix=g['suffix'],emu=g['emu'],platform=SYSTEMS[g['suffix']][0],label=g['title'],
                button=g['cat'],cat=cat,extra=extra,fav=False,keep=True,
                **{'try':g['suffix']=='.zip' or SYSTEMS[g['suffix']][1] in FOLDERS})     # not tried on the console
def with_added(catalog,added,copies):
    """The catalog and the added games. copies: the folder with their files. One that does not fit the catalog stops."""
    used={(name.lower(),r['suffix'].lower()) for r in catalog for name in(r['game'],re.sub('[^A-Za-z0-9]','',r['game']))}
    rows=[]
    for g in added['games']:
        where=f"added.json: el juego {g['id']} {g['game']!r}"; way_out=f"; para sacarlo: pandora.py remove {g['id']}"
        if (g['game'].lower(),g['suffix']) in used: raise ValueError(f'{where} usa el archivo de un juego del catálogo{way_out}')
        system,emu,_=SYSTEMS[g['suffix']]; borrows=emu in FOLDERS
        models=factory(catalog,*(('GBA',10) if borrows else (system,g['emu'])))
        model=next((r for r in models if [r['id'],r['game']]==g['base']),None)
        if not model: raise ValueError(f'{where} tiene un modelo que no está en el catálogo{way_out}')
        if borrows: folder,cfg,fields=FOLDERS[emu],[0,0,-1,0],{**FIELDS,**OWN_FIELDS.get(emu,{})}
        else:
            folder=collections.Counter(os.path.dirname(f) for r in models for f in r['files']).most_common(1)[0][0]
            cfg,fields=model['cfg'],{}
        name=g['game']+g['suffix']
        rows.append(dict(added_row(g),cfg=cfg,fields=fields,base=g['base'],added=True,copy=[os.path.abspath(f'{copies}/{name}'),f'{folder}/{name}']))
    return catalog+rows
def check_added(game,games):
    """Each added game has its copy, and neither its file nor its settings are already in the GAME folder."""
    for r in games:
        if 'base' not in r: continue
        source,d=r['copy']
        if not os.path.isfile(source): raise ValueError(f"falta la copia del juego agregado {r['game']!r}: {source}")
        folder,name=os.path.split(f'{game}/{d}'); names={name.lower(),os.path.splitext(name)[0].lower()+'.cfg'}
        there=[f for f in os.listdir(folder) if f.lower() in names] if os.path.isdir(folder) else []      # the card ignores the case
        if there: raise ValueError(f"el juego agregado {r['id']} pisaría {folder}/{there[0]}; para sacarlo: pandora.py remove {r['id']}")
def with_buttons(games):
    """An added game has the button chosen when it was added; classics.apply gave it Otros."""
    return with_changes(games,{str(r['id']):{'cat':r['button']} for r in games if 'button' in r})
def stale(catalog,changes):
    """What is wrong with each saved change whose game is not in the catalog, is hidden or is now another one."""
    rows={str(r['id']):r for r in catalog}; bad=[]
    for i,c in changes.items():
        r=rows.get(i)
        why='no está en el catálogo' if not r else f"ahora es {r['game']!r}" if r['game']!=c['game'] else '' if r['keep'] else 'está oculto'
        if why: bad.append(f"changes.json: el juego {i} {c['game']!r} {why}; para seguir, borrá la entrada {i!r} de ese archivo")
    return bad
def with_changes(games,changes):
    """The games with the saved changes, by id: an added game no longer has its catalog name here."""
    done=[]
    for r in games:
        c=changes.get(str(r['id']),{}); r=dict(r,fav=c.get('fav',r['fav']))
        if 'cat' in c: r['cat'],r['extra']=buttons()[c['cat']]
        done.append(r)
    return done
def write_db(src,dst,games,font):
    shutil.copyfile(src,dst); db=sqlite3.connect(dst); c=db.cursor()
    cols=[x[1] for x in c.execute('pragma table_info(tbl_game)')]
    old={r[0]:dict(zip(cols,r)) for r in c.execute('select * from tbl_game')}
    names={l:{r[0]:r[1:] for r in c.execute(f'select id,name,idx from tbl_{l}')} for l in LANGS}
    c.execute('delete from tbl_game')
    for l in LANGS: c.execute(f'delete from tbl_{l}')
    western=shown([balanced(r['label']) for r in games],font)
    for i,r in enumerate(games,1):
        g=dict(old[r.get('base',[r['id']])[0]],**r.get('fields',{}))      # an added game: the fields of its factory model, or its own
        g.update(id=i,game=r['game'],suffix=r['suffix'],emu_type=r['emu'],game_type=r['cat'],extra_info=FAV if r['fav'] else r['extra'] if r['extra'] in(3,4) else NONE)
        c.execute(f"insert into tbl_game({','.join(cols)}) values({','.join('?'*len(cols))})",[g[k] for k in cols])
        for l in LANGS:
            label=balanced(r['label'])
            n=(western[label] if l in('en','sp') else fit(label,font),searchkey(r['label'],r.get('alt',())))
            if l in('cn','ko','tw') and r['id'] in names[l] and not r.get('added'): n=names[l][r['id']]
            c.execute(f'insert into tbl_{l}(id,name,idx) values(?,?,?)',(i,*n))
    db.commit(); c.execute('vacuum'); check=c.execute('pragma integrity_check').fetchone()[0]; db.close()
    if check!='ok': raise ValueError(f'la base generada está dañada: {check}')
def check_out(game,out):
    """The real path of out. Refuse one that could touch the original card copy or the source folder, or that holds files."""
    out=os.path.realpath(out)   # check and write the same path: ".." after a symlink is not what the text says
    # Python 3.11 stops at a symlink loop and leaves what follows unresolved: a second pass then differs
    if os.path.realpath(out)!=out: raise ValueError(f'la ruta de salida tiene enlaces en bucle: {out}')
    chain=[out]
    while chain[-1]!=os.path.dirname(chain[-1]): chain.append(os.path.dirname(chain[-1]))
    for safe in(os.path.expanduser('~/Documents/Pandora'),game):
        # samefile, not text: it also catches another letter case on a disk that ignores it
        if os.path.exists(safe) and any(os.path.exists(p) and os.path.samefile(p,safe) for p in chain):
            raise ValueError(f'la salida está dentro de una carpeta protegida: {safe}')
    if os.path.exists(out) and os.listdir(out): raise ValueError(f'la carpeta de salida no está vacía: {out}')
    return out
def check_ids(game,games):
    """The settings and the Asian names of a row are taken by id: refuse a DB where that id is another game."""
    db=sqlite3.connect(Path(game,'games4000.db').resolve().as_uri()+'?mode=ro&immutable=1',uri=True)   # as_uri: a "#" or "%" in the path
    names=dict(db.execute('select id,game from tbl_game')); db.close()
    for r in games:
        i,name=r.get('base',(r['id'],r['game']))
        if names.get(i)!=name: raise ValueError(f"la base de {game} no es la del catálogo: no está, o es otro, el juego {i} {name!r}")
def own_videos(folder,games):
    """The videos of the owner: (name on the card -> file) for the listed games, and what to say of each .avi left out."""
    if not(folder and os.path.isdir(folder)): return {},[]
    names={f"{r['game']}.avi".casefold():f"{r['game']}.avi" for r in games}      # the card ignores the letter case
    found,skipped={},[]
    for name in sorted(os.listdir(folder)):
        path=os.path.join(folder,name)
        if name.startswith('._') or not name.casefold().endswith('.avi') or not os.path.isfile(path): continue
        with open(path,'rb') as f: head=f.read(12)
        why=('no coincide con ningún juego' if name.casefold() not in names
             else 'no es un video .avi' if head[:4]!=b'RIFF' or head[8:]!=b'AVI ' else '')
        if why: skipped.append(f'{name} {why}: no va en la tarjeta.')
        else: found[names[name.casefold()]]=path
    return found,skipped
def build(game,out,catalog,theme,favs=None,changes=None,added=None,copies=None,movies=None):
    """game: folder with the DB to start from. out: a new or empty folder. theme: what goes over each dx.<language>.1280x720.
    favs: folder with the DB and config.bin read from the card. changes: from read_changes().
    added: from read_added(). copies: the folder with the files of the added games.
    movies: the folder with the videos of the owner; skipped in the result says which ones were left out."""
    out=check_out(game,out)
    folders=[f'dx.{l}.1280x720' for l in LANGS]
    for folder in folders:
        if not os.path.isfile(f'{theme}/{folder}/info.json'): raise ValueError(f'falta el tema o su info.json: {theme}/{folder}')
    if added: catalog=with_added(catalog,added,copies)
    games=order(classics.apply(catalog)); check_ids(game,games)
    for r in games:     # the name comes from the card's DB: a "../" in it must not write elsewhere
        d=r['copy'][1] if r.get('copy') else ''
        # no "..", not even one that comes back: the folders on the way are created, and may be elsewhere
        if os.path.isabs(d) or '..' in d.split('/'): raise ValueError(f'destino de copia fuera de la salida: {d}')
    if bad:=stale(catalog,changes or {}): raise ValueError('\n'.join(bad))
    check_added(game,games)
    games=plain_names(games,catalog)
    if favs is not None: games=with_favs(games,favs,added['gone'] if added else ())
    games=with_changes(with_buttons(games),changes or {})   # last: classics.apply sets every category and with_favs every mark
    videos,skipped=own_videos(movies,games)
    os.makedirs(out,exist_ok=True)
    font=load_font(game)
    tmp=out+'/games4000.db.new'; write_db(game+'/games4000.db',tmp,games,font)
    cfg=b''.join(struct.pack('<4i',r.get('first',0),int(r['fav']),r['cfg'][2],r['cfg'][3]) for r in games)
    rec=sorted((r['recent'],i) for i,r in enumerate(games) if 'recent' in r)
    copied=[]
    for r in games:
        if r.get('copy'):
            s,d=r['copy']; s=s if os.path.isabs(s) else game+'/'+s
            if not os.path.exists(out+'/'+d): os.makedirs(os.path.dirname(out+'/'+d),exist_ok=True); shutil.copyfile(s,out+'/'+d); copied.append(d)
            if d.endswith('.gba'): Path(out,d).with_suffix('.cfg').write_text(GBA_CFG)
    if videos: os.makedirs(out+'/movies',exist_ok=True)
    for name,source in videos.items(): shutil.copyfile(source,f'{out}/movies/{name}')
    for folder in folders: shutil.copytree(f'{theme}/{folder}',f'{out}/{folder}',dirs_exist_ok=True,copy_function=shutil.copyfile)
    for n,b in(('config.bin',cfg),('rcp_roms',''.join(f'{i}\n' for _,i in rec).encode())):
        open(out+'/'+n+'.new','wb').write(b); os.replace(out+'/'+n+'.new',out+'/'+n)
    os.replace(tmp,out+'/games4000.db')
    return dict(games=len(games),favs=sum(r['fav'] for r in games),copied=copied,skipped=skipped)
if __name__=='__main__':
    result=build(sys.argv[1],sys.argv[2],json.load(open(H+'/catalog.json')),*sys.argv[3:5],changes=read_changes(H+'/changes.json'),
                 added=read_added(H+'/added.json'),copies=H+'/added',movies=H+'/movies-propias')
    for line in result['skipped']: print(f'Aviso: {line}',file=sys.stderr)
    print(result)
