"""Write the cleaned catalog into a console GAME folder (or an output folder). Never deletes ROMs."""
import json,re,struct,sqlite3,shutil,os,sys,time
from PIL import ImageFont
H=os.path.dirname(os.path.abspath(__file__))
FAV,NONE=5,0   # extra_info 5 ("3d") is reused: its menu tile now reads "Favoritos"
ROWFONT='OpenSans-Semibold.ttf'; ROWSIZE=25; ROWPX=385
LANGS=('en','sp','cn','ko','tw')
key=lambda r:f"{r['game']}|{r['suffix']}|{r['emu']}"
def balanced(s): return re.sub(r'\s*\([^)]*$','',s).strip() or s
def searchkey(label,limit=72):
    """Full title, first glued and then spaced, so SUPERMARIO, MARIO and MARIO BROS all hit. Factory keys reach 73 bytes."""
    import unicodedata
    t=unicodedata.normalize('NFKD',label).encode('ascii','ignore').decode().upper()
    sp=' '.join(re.findall(r'[A-Z0-9]+',t.replace("'",''))); glued=sp.replace(' ','')
    return (glued+' '+sp if ' ' in sp and len(glued)+1+len(sp)<=limit else glued[:limit]) or 'X'
def fit(label,font):
    if font.getlength(label)<=ROWPX: return label
    while font.getlength(label+'...')>ROWPX: label=label[:-1]
    return label.rstrip(' -:')+'...'
def order(cat):
    k=[r for r in cat if r['keep']]
    return sorted(k,key=lambda r:(not r['fav'],re.sub(r'^(the|a|an) ','',r['label'].lower()).lstrip("'\"!¡¿ "),r['platform']))
def read_favs(game):
    """Favourites marked on the console itself: config.bin is indexed by position, ordered by id."""
    db=sqlite3.connect(f'file:{game}/games4000.db?mode=ro&immutable=1',uri=True)
    rows=db.execute('select game,suffix,emu_type from tbl_game order by id').fetchall(); db.close()
    d=open(game+'/config.bin','rb').read()
    if len(d)!=16*len(rows): raise ValueError('config.bin no coincide con la base de juegos')
    return {f'{g}|{s}|{e}':list(struct.unpack_from('<4i',d,i*16)) for i,(g,s,e) in enumerate(rows)}
def write_db(src,dst,games,font):
    shutil.copyfile(src,dst); db=sqlite3.connect(dst); c=db.cursor()
    cols=[x[1] for x in c.execute('pragma table_info(tbl_game)')]
    old={r[0]:dict(zip(cols,r)) for r in c.execute('select * from tbl_game')}
    names={l:{r[0]:r[1:] for r in c.execute(f'select id,name,idx from tbl_{l}')} for l in LANGS}
    c.execute('delete from tbl_game')
    for l in LANGS: c.execute(f'delete from tbl_{l}')
    for i,r in enumerate(games,1):
        g=dict(old.get(r['id']) or dict(max_life=0,min_life=0,difficulty=0,wait_time=360,charge_type=1,support_state=1,support_hd=1,arcade=0))
        g.update(id=i,game=r['game'],suffix=r['suffix'],emu_type=r['emu'],game_type=r['cat'],extra_info=FAV if r['fav'] else r['extra'] if r['extra'] in(3,4) else NONE)
        c.execute(f"insert into tbl_game({','.join(cols)}) values({','.join('?'*len(cols))})",[g[k] for k in cols])
        for l in LANGS:
            n=(fit(balanced(r['label']),font),searchkey(r['label']))
            if l in('cn','ko','tw') and r['id'] in names[l] and not r.get('added'): n=names[l][r['id']]
            c.execute(f'insert into tbl_{l}(id,name,idx) values(?,?,?)',(i,*n))
    db.commit(); c.execute('vacuum'); assert c.execute('pragma integrity_check').fetchone()[0]=='ok'; db.close()
def build(game,out,catalog,pristine=None,theme=H+'/theme'):
    """game: folder with the DB to start from. out: where to write (may be the same folder)."""
    pristine=pristine or game; games=order(catalog); os.makedirs(out,exist_ok=True)
    font=ImageFont.truetype(f'{game}/dx.en.1280x720/ttfs/{ROWFONT}',ROWSIZE)
    tmp=out+'/games4000.db.new'; write_db(pristine+'/games4000.db',tmp,games,font)
    cfg=b''.join(struct.pack('<4i',0,int(r['fav']),r['cfg'][2],r['cfg'][3]) for r in games)
    rec=sorted((r['recent'],i) for i,r in enumerate(games) if 'recent' in r)
    copied=[]
    for r in games:
        if r.get('copy'):
            s,d=r['copy']; s=s if os.path.isabs(s) else game+'/'+s
            if not os.path.exists(out+'/'+d): os.makedirs(os.path.dirname(out+'/'+d),exist_ok=True); shutil.copyfile(s,out+'/'+d); copied.append(d)
    if os.path.isdir(theme): shutil.copytree(theme,out+'/dx.en.1280x720',dirs_exist_ok=True,copy_function=shutil.copyfile)
    for n,b in(('config.bin',cfg),('rcp_roms',''.join(f'{i}\n' for _,i in rec).encode())):
        open(out+'/'+n+'.new','wb').write(b); os.replace(out+'/'+n+'.new',out+'/'+n)
    os.replace(tmp,out+'/games4000.db')
    return dict(games=len(games),favs=sum(r['fav'] for r in games),copied=copied)
def backup(game,root=H+'/backups'):
    d=f"{root}/{time.strftime('%Y%m%d-%H%M%S')}"; os.makedirs(d)
    for f in('games4000.db','config.bin','rcp_roms','configknl.bin','gameenv.bin','bi.bin','lang'): shutil.copyfile(f'{game}/{f}',f'{d}/{f}')
    shutil.copytree(game+'/dx.en.1280x720',d+'/dx.en.1280x720',copy_function=shutil.copyfile); return d
if __name__=='__main__': print(build(sys.argv[1],sys.argv[2],json.load(open(H+'/catalog.json'))))
