"""Write the cleaned catalog, favourites and theme to a new or empty output folder. Never deletes ROMs.

Usage: build.py GAME_DIR OUT_DIR THEME_DIR [FAVOURITES_DIR]. catalog.json is read from PANDORA_DATA, else from next to
this script. THEME_DIR has one dx.<language>.1280x720 folder per language, as theme.py writes it. FAVOURITES_DIR has
the games4000.db and config.bin read from the card: its marks replace the catalog's.
The changes saved by pandora.py (changes.json, next to catalog.json) win over both."""
import json,re,struct,sqlite3,shutil,os,sys
from pathlib import Path
import classics
H=os.environ.get('PANDORA_DATA') or os.path.dirname(os.path.abspath(__file__))
FAV,NONE=5,0   # extra_info 5 ("3d") is reused: its menu tile now reads "Favoritos"
ROWFONT='OpenSans-Semibold.ttf'; ROWSIZE=25; ROWPX=385
LANGS=('en','sp','cn','ko','tw')
GBA_CFG='videoThreadEnable=1\ngame_buffer_width = "256"\ngame_buffer_height = "240"\naudio_sample=1\n'   # as DragonBallAdventureA.cfg
key=lambda r:f"{r['game']}|{r['suffix']}|{r['emu']}"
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
    db=sqlite3.connect(Path(game,'games4000.db').resolve().as_uri()+'?mode=ro&immutable=1',uri=True)   # as_uri: a "#" or "%" in the path
    rows=db.execute('select game,suffix,emu_type from tbl_game order by id').fetchall(); db.close()
    d=open(game+'/config.bin','rb').read()
    if len(d)!=16*len(rows): raise ValueError('config.bin no coincide con la base de juegos')
    return {f'{g}|{s}|{e}':list(struct.unpack_from('<4i',d,i*16)) for i,(g,s,e) in enumerate(rows)}
def with_favs(games,folder):
    """The games with the marks of the card, and no others."""
    marked={k for k,cfg in read_favs(folder).items() if cfg[1]}
    lost=marked-set(map(key,games))
    if lost: raise ValueError(f'favoritos de la tarjeta que no están en la lista: {sorted(lost)}')
    return [dict(r,fav=key(r) in marked) for r in games]
def plain_names(games,catalog):
    """An added game (copy) gets a file name without spaces: the console starts games with a text command."""
    done=[]; used={(r['game'].lower(),r['suffix'].lower()) for r in catalog if not r.get('copy')}   # the card ignores the letter case
    for r in games:
        if r.get('copy'):
            s,d=r['copy']; name=re.sub('[^A-Za-z0-9]','',r['game'])
            if (name.lower(),r['suffix'].lower()) in used: raise ValueError(f'dos juegos con el mismo archivo: {name}')
            used.add((name.lower(),r['suffix'].lower()))
            r=dict(r,game=name,copy=[s,f'{os.path.dirname(d)}/{name}{os.path.splitext(d)[1]}'])
        done.append(r)
    return done
def buttons():
    """Button name -> (game_type, extra_info)."""
    return {**{name:(cat,extra) for name,(cat,extra,_) in classics.LISTS.items()},'Otros':(classics.OTHERS,0)}
def read_changes(path):
    """{catalog id as text: {'game': its name in the catalog, 'fav': bool, 'cat': button name}}, with fav, cat or both.
    No file is no changes; anything else that is not exactly that stops, as a guess would lose or invent a change."""
    def once(pairs):
        if len(dict(pairs))!=len(pairs): raise ValueError('una clave está repetida')
        return dict(pairs)
    try:
        with open(path,encoding='utf8') as f: changes=json.load(f,object_pairs_hook=once)
        if type(changes) is not dict: raise ValueError('no es un objeto')
        for i,c in changes.items():
            if not(re.fullmatch('0|[1-9][0-9]*',i) and type(c) is dict and type(c.get('game')) is str and {'game'}<set(c)<={'game','fav','cat'}
                    and type(c.get('fav',True)) is bool and ('cat' not in c or type(c['cat']) is str and c['cat'] in buttons())):
                raise ValueError(f'el cambio {i!r} no es válido: {c!r}')
    except FileNotFoundError: return {}
    except ValueError as e: raise ValueError(f'{path} está dañado: {e}') from e
    return changes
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
        g=dict(old[r['id']])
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
        if names.get(r['id'])!=r['game']: raise ValueError(f"la base de {game} no es la del catálogo: no está, o es otro, el juego {r['id']} {r['game']!r}")
def build(game,out,catalog,theme,favs=None,changes=None):
    """game: folder with the DB to start from. out: a new or empty folder. theme: what goes over each dx.<language>.1280x720.
    favs: folder with the DB and config.bin read from the card. changes: from read_changes()."""
    out=check_out(game,out)
    folders=[f'dx.{l}.1280x720' for l in LANGS]
    for folder in folders:
        if not os.path.isfile(f'{theme}/{folder}/info.json'): raise ValueError(f'falta el tema o su info.json: {theme}/{folder}')
    games=order(classics.apply(catalog)); check_ids(game,games)
    for r in games:     # the name comes from the card's DB: a "../" in it must not write elsewhere
        d=r['copy'][1] if r.get('copy') else ''
        # no "..", not even one that comes back: the folders on the way are created, and may be elsewhere
        if os.path.isabs(d) or '..' in d.split('/'): raise ValueError(f'destino de copia fuera de la salida: {d}')
    if bad:=stale(catalog,changes or {}): raise ValueError('\n'.join(bad))
    games=plain_names(games,catalog)
    if favs is not None: games=with_favs(games,favs)
    games=with_changes(games,changes or {})   # last: classics.apply sets every category and with_favs every mark
    os.makedirs(out,exist_ok=True)
    font=load_font(game)
    tmp=out+'/games4000.db.new'; write_db(game+'/games4000.db',tmp,games,font)
    cfg=b''.join(struct.pack('<4i',0,int(r['fav']),r['cfg'][2],r['cfg'][3]) for r in games)
    rec=sorted((r['recent'],i) for i,r in enumerate(games) if 'recent' in r)
    copied=[]
    for r in games:
        if r.get('copy'):
            s,d=r['copy']; s=s if os.path.isabs(s) else game+'/'+s
            if not os.path.exists(out+'/'+d): os.makedirs(os.path.dirname(out+'/'+d),exist_ok=True); shutil.copyfile(s,out+'/'+d); copied.append(d)
            if d.endswith('.gba'): Path(out,d).with_suffix('.cfg').write_text(GBA_CFG)
    for folder in folders: shutil.copytree(f'{theme}/{folder}',f'{out}/{folder}',dirs_exist_ok=True,copy_function=shutil.copyfile)
    for n,b in(('config.bin',cfg),('rcp_roms',''.join(f'{i}\n' for _,i in rec).encode())):
        open(out+'/'+n+'.new','wb').write(b); os.replace(out+'/'+n+'.new',out+'/'+n)
    os.replace(tmp,out+'/games4000.db')
    return dict(games=len(games),favs=sum(r['fav'] for r in games),copied=copied)
if __name__=='__main__': print(build(sys.argv[1],sys.argv[2],json.load(open(H+'/catalog.json')),*sys.argv[3:5],changes=read_changes(H+'/changes.json')))
