"""Turn identified.json into catalog.json: one entry per real game, clean title, category, favourites kept.

Usage: catalog.py GAME_DIR REVIEW.md. In the review file, a line "- [x] name `id`" keeps that game visible (it can be
played without reading) and "- [?] name `id`" keeps it visible but doubtful.
meta/western_names.tsv in the data folder lists the games shown under their Western name, and repeats.py the rows
hidden as repeats of another."""
import json,re,struct,collections,sys,os
import build,repeats

FIGHT,ACTION,SHOOT,SPORT,PUZZLE=1,2,3,4,5
ALIAS={'kof01':'kof2001','kof02':'kof2002','cth2003':'kof2002','kf2k':'kof2003','rotdn':'rotd','powerin4':'matrim','svc':'svc','wof':'wof','dino':'dino','capt':'captcomm','punisher':'punisher'}
HACK=re.compile(r'invinc|hack|infinit|unlimit|enhanc|no harm|\bplus\b|life|strength|super version|edition|upgrade|\bboss\b|random|bullets?\b|one hit',re.I)
MODE=re.compile(r'(p4|pb|pbt|t)$')
TITLE={'rockman':'megaman','akumajoudracula':'castlevania','akumajoudensetsu':'castlevaniaiiidraculascurse','dracula2norointofuuin':'castlevaniaiisimonsquest','gokujoparodius':'parodius','probotector':'contra','teenagemutantheroturtles':'teenagemutantninjaturtles','pacland':'pacland'}
for i in range(2,7): TITLE[f'rockman{i}']=TITLE[f'rockman{i}'+'x']=f'megaman{i}'
ASIAN=re.compile(r'Japan|China|Taiwan|Asia|Hong Kong|Korea')
WESTERN=re.compile(r'\b(USA|Europe|World|Australia|Germany|France|Spain|Italy|Sweden|UK|Brazil|Canada|Netherlands|Scandinavia)\b')
NEEDS_READING=(('Role','RPG'),('Strategy','estrategia'),('Adventure','aventura'))
BOARD=re.compile(r'mahjong|mah-jong|majan|shogi|shougi|\bigo\b|maque|janshi|xiangqi|chinese chess|\bjong\b|gambler jiko chuushinha',re.I)
def clean(t):
    t=re.split(r'\s/\s',t)[0]; t=re.sub(r'\s*[\(\[].*?[\)\]]','',t); t=re.sub(r'\s+',' ',t).strip(' -')
    m=re.match(r'^(.*?), (The|A|An)\b(.*)$',t);
    return f'{m[2]} {m[1]}{m[3]}' if m else t
def norm(t):
    k=re.sub(r'[^a-z0-9]','',clean(t).lower().replace('&','and')); k=re.sub(r'^the','',k); return TITLE.get(k,k)
def title_label(r): return clean(r.get('title') or r['name']) or r['name'].strip() or r['game']
def renames(path,R):
    """id -> Western name. A row is: id, current name, Western name, source. The first two must match one game."""
    if not os.path.exists(path): raise ValueError(f'the Western names list is missing: {path}')
    current={r['id']:title_label(r) for r in R}; out={}
    for n,line in enumerate(open(path,encoding='utf8').read().splitlines(),1):
        if not line.strip() or line.startswith('#'): continue
        where=f'{path} line {n}'; row=line.split('\t')
        if len(row)!=4 or not row[0].isdigit() or not row[2].strip(): raise ValueError(f'{where}: not "id, current name, Western name, source": {line!r}')
        i=int(row[0])
        if i not in current: raise ValueError(f'{where}: no game has id {i}')
        if row[1]!=current[i]: raise ValueError(f'{where}: the list says {row[1]!r} but game {i} is {current[i]!r}')
        if i in out: raise ValueError(f'{where}: game {i} is listed twice')
        out[i]=row[2]
    return out
def parent(r,known):
    g=r['game']
    if r.get('parent'): return r['parent']
    for a,b in ALIAS.items():
        if g.startswith(a) and a!=b: return b
    m=MODE.sub('',g)
    for n in range(len(g),3,-1):
        if g[:n] in known: return known[g[:n]]['parent']
    for a,b in ALIAS.items():
        if g.startswith(a): return b
    return m
def platform(r):
    if r['emu']==9: return 'NES'
    if r['emu'] in(7,16): return 'PS1'
    return {10:'GBA',12:'GBC',13:'GG',14:'MD',17:'MD',15:'SNES'}.get(r['emu'],'Arcade')
def category(r):
    g=(r.get('genre') or '').lower(); n=(r.get('title') or r['name'] or '').lower()
    if g:
        if g.startswith('fighter / versus') or g=='fighting' or g=='fighter / 2d': return FIGHT
        if g.startswith(('platform / shooter',)): return ACTION
        if g.startswith(("shoot",'lightgun','maze / shooter')): return SHOOT
        if g.startswith(('sports','racing','driving','hunting')): return SPORT
        if g.startswith(('fighter','platform',"beat'em",'action','climbing','adventure','role','multiplay','maze / fighter')): return ACTION
        return PUZZLE
    for c,w in((SPORT,r'soccer|football|futbol|tennis|baseball|stadium|basket|golf|race|racing|rally|bowling|hockey|volley|olympic|wrestl|motor|grand prix|yakyuu|boxing|sumo|track|pool|billiard|judo|skate|badminton|league'),
               (PUZZLE,r'puzzle|tetris|mahjong|pachinko|chess|shogi|igo|quiz|block|pinball|poker|casino|jong|bubble|warehouse|columns|slot|lunar ball|card|gem\b'),
               (FIGHT,r'street fight|fatal fury|king of fighters|\bkof|mortal|tekken|samurai sho|world heroes|art of fighting|virtua fighter|bloody roar|versus'),
               (SHOOT,r'19\d\d|gradius|salamander|raiden|galax|galag|invader|space|plane|air|star |fighter|shoot|tank|gun|missile|zap|1942|twin ?bee|battle city|sky|laser')):
        if re.search(w,n): return c
    # unidentified: trust the factory type, except "puzzle", which the vendor used as a dumping ground
    return r['type'] if r['type']!=PUZZLE and not(r['emu']==9 and r['type']==FIGHT) else ACTION
def region(t):
    s=0
    if re.search(r'World|Euro|USA|US\b|English',t): s+=12
    if re.search(r'Japan|Korea|Asia|China|Taiwan|Hong|Hispanic',t): s-=8
    if re.search(r'bootleg|hack|prototype|\bbeta|\bset [2-9]|alt|pirate|Aftermarket|Unl|location|Virtual|GameCube',t,re.I): s-=20
    return s
def tags(t): return re.findall(r'\(([^)]*)\)',t)
def bare(t): return re.sub(r'[^a-z0-9]','',re.sub(r'\(.*?\)|\[.*?\]','',re.split(r'\s/\s',t)[0]).lower())
def western_names(titles):
    """Names of the No-Intro titles released in the West."""
    return {bare(t) for t in titles if any(WESTERN.search(x) for x in tags(t))}
def language_rule(system,title,name,genre,fav,western,mark=''):
    """(why it is hidden, why it is doubtful, only in Japanese or Chinese). Only NES games are judged.
    mark is what the review file says about this game: 'x', '?' or nothing."""
    if system!='NES': return '','',False
    if not title:
        return '','' if bare(name) in western else 'sin identificar, parece japonés o chino',False
    t=tags(title)
    if any(WESTERN.search(x) for x in t) or not any(ASIAN.search(x) for x in t): return '','',False
    english=any('En' in re.split(r'[,+]',x) for x in t); g=genre or ''
    why=doubt=''
    reading=next((word for start,word in NEEDS_READING if g.startswith(start)),'')
    if BOARD.search(title): why='mahjong, shogi o go en japonés o chino'
    elif reading and not english:
        if mark=='?': doubt='no es seguro que se pueda jugar sin leer'
        else: why=reading+' en japonés o chino: hay que leer'
    return '' if fav or mark=='x' else why,doubt,not english
def marks(text):
    """id -> 'x' or '?' for the marked lines of the review file."""
    return {int(i):m.lower() for m,i in re.findall(r'^- \[([xX?])\] .*`(\d+)`\s*$',text,re.M)}

def apply_repeats(R):
    """One row per game, from repeats.py. It stops if the list does not fit these rows. The kept row takes the label and
    alt names of the rows it hides, so the search still finds them (but never at the cost of its own name typed without
    spaces), and the favourite mark of any of them."""
    rows={r['id']:r for r in R}
    def row(key):
        i,game=key; r=rows.get(i)
        if not r or r['game']!=game: raise ValueError(f'repeats.py: game {i} is not {game!r}')
        return r
    for r in map(row,repeats.SHOW): r.update(keep=True,why='')
    stars=[(row(a),row(b)) for a,b in repeats.STAR.items()]
    for old,new in stars: old['fav'],new['fav']=False,True
    for r in map(row,repeats.UNSTAR): r['fav']=False
    pairs=[(row(a),row(b)) for a,b in repeats.HIDE.items()]
    hidden={r['id'] for r,_ in pairs}
    for _,kept in pairs+stars:
        if kept['id'] in hidden: raise ValueError(f"repeats.py: chain, game {kept['id']} is kept and hidden")
        if not kept['keep']: raise ValueError(f"repeats.py: the kept game is not visible: {kept['id']} ({kept['why']})")
    names=collections.defaultdict(list)
    for r,kept in sorted(pairs,key=lambda p:'title' not in p[0]):   # titles before factory names
        r.update(keep=False,why='duplicado de '+kept['label']); kept['fav']|=r['fav']
        names[kept['id']]+=[r['label'].removesuffix(' (4P)'),*r.get('alt',())]
    for i,found in names.items():
        label=rows[i]['label']; alt=list(rows[i].get('alt',()))
        glued=build.searchkey(label,limit=999).split()[0]   # with room to spare, the key starts with it
        holds=lambda names:build.searchkey(label,names).startswith(glued)
        for n in found:
            if n!=label and n not in alt and (holds([*alt,n]) or not holds(alt)): alt.append(n)
        if alt: rows[i]['alt']=alt

def main(G,review=None):
    H=os.environ.get('PANDORA_DATA') or os.path.dirname(os.path.abspath(__file__))
    R=json.load(open(H+'/identified.json')); cfg=open(G+'/config.bin','rb').read()
    assert len(cfg)==16*len(R),'config.bin does not match the DB: use the original backup'
    for r in R: r['cfg']=list(struct.unpack_from('<4i',cfg,r['pos']*16)); r['fav']=r['cfg'][1]==1
    rec=[int(x) for x in open(G+'/rcp_roms') if x.strip()]
    for n,i in enumerate(rec): R[i]['recent']=n
    known={r['game']:r for r in R if 'title' in r and r['suffix']!='.nes'}
    western_label=renames(H+'/meta/western_names.tsv',R)
    # NES only: a renamed game and the Western one already there are the same family
    alias={norm(title_label(r)):norm(western_label[r['id']]) for r in R if r['id'] in western_label and platform(r)=='NES'}
    def same(p,k): return alias.get(k,k) if p=='NES' else k
    fam=collections.defaultdict(list)
    for r in R:
        r['platform']=p=platform(r); t=r.get('title') or r['name']; r['label']=title_label(r)
        if r['id'] in western_label: r['alt']=[r['label']]; r['label']=western_label[r['id']]
        r['hack']=p=='NES' and 'title' not in r and bool(HACK.search(r['name'])) or p=='Arcade' and 'title' not in r
        r['cat']=category(r);
        r['p4']=r['game'].endswith('p4') and r['extra'] in(3,4)
        base=MODE.sub('',r['game']); r['mode']=not r['files'] and base!=r['game'] and any(x['game']==base for x in R)
        fam[(p,parent(r,known) if p=='Arcade' else same(p,norm(t)))].append(r)
    # arcade sets with different parents but the same clean title are one game too
    def score(r):
        t=r.get('title') or ''
        return (r['fav'])*1000+(bool(r['files']))*300+('title' in r)*60+(not r['hack'])*50+(r.get('parent')==r['game'])*30+('recent' in r)*25+(r['extra'] in(0,1,5))*8+region(t)-(r['extra'] in(2,6))*20+(r['charge'] if 'charge' in r else 0)-r['pos']/1e5
    merged={}
    for k,v in fam.items():
        b=max(v,key=score); merged.setdefault((k[0],same(k[0],norm(b.get('title') or b['name'])) or k[1]),[]).extend(v)
    for k,v in merged.items():
        b=max(v,key=score); keep={id(b)}|{id(r) for r in v if r['fav']}
        p4=[r for r in v if r['p4']]
        if p4: keep.add(id(max(p4,key=lambda r:(b['game'].startswith(r['game'][:-2]),score(r)))))
        for r in v:
            r['family']='%s|%s'%k; r['keep']=id(r) in keep
            r['why']='' if r['keep'] else 'duplicado de '+b['label']
        # the one kept is found by every name; a title goes before the factory name of an unidentified copy
        alt=list(dict.fromkeys(a for r in sorted([b]+v,key=lambda r:'title' not in r) for a in r.get('alt',())))
        if alt: b['alt']=alt
    for r in R:
        if r['keep'] and not r['files'] and not r['mode'] and not r['p4']: r['keep']=False; r['why']='falta el archivo del juego'
        if r['keep'] and r['platform']=='NES' and r['hack'] and not r['fav']: r['keep']=False; r['why']='versión hackeada / con trampas'
        if r['p4'] and r['keep']: r['label']=merged and max(merged[tuple(r['family'].split('|',1))],key=score)['label']+' (4P)'
    # GBA files the owner added in August were assigned to the NES emulator: point them to the GBA one
    for r in R:
        gba=[f for f in os.listdir(G+'/romssfc') if r['emu']==9 and r['suffix']=='.zip' and r['label'].startswith('Super Mario Advance') and f.startswith(r['label'][:21]) and f.endswith('.gba')]
        if gba: r.update(emu=10,suffix='.gba',platform='GBA',files=['romsmgba/'+r['game']+'.gba'],copy=['romssfc/'+gba[0],'romsmgba/'+r['game']+'.gba'],keep=True,why='',added=True,cat=ACTION,label=r['label'].replace('_',':'))
    # games only in Japanese or Chinese: hide the unreadable ones, flag the doubtful ones
    western=western_names(re.findall(r'name "(.*?)"\n',open(H+'/meta/nes_nointro.dat',encoding='utf8',errors='replace').read()))
    reviewed=marks(open(review,encoding='utf8').read()) if review else {}
    for r in R:
        why,r['doubt'],r['asian']=language_rule(r['platform'],r.get('title'),r['name'],r.get('genre'),r['fav'],western,reviewed.get(r['id'],''))
        if why and r['keep']: r['keep']=False; r['why']=why
    apply_repeats(R)
    # variants kept side by side (several favourites) need different names
    seen=collections.defaultdict(list)
    for r in R:
        if r['keep']: seen[r['label'].lower()].append(r)
    for v in seen.values():
        if len(v)>1:
            for r in v:
                if r['platform']!='Arcade': r['label']+=f" ({r['platform']})"
        v2=collections.defaultdict(list)
        for r in v: v2[r['label']].append(r)
        for w in v2.values():
            for r in w[1:]: r['label']=(r['name'].strip() if r['name'].strip() not in v2 else f"{r['label']} [{r['game']}]")
    F=('id','game','suffix','emu','extra','platform','label','name','cat','type','fav','recent','keep','why','doubt','asian','family','cfg','files','genre','copy','added','alt')
    json.dump([{k:r[k] for k in F if k in r} for r in R],open(H+'/catalog.json','w'),ensure_ascii=False,indent=0)
    K=[r for r in R if r['keep']];C=collections.Counter
    print('total',len(R),'keep',len(K),C(r['platform'] for r in K)); print('removed',C(r['why'].split(' de ')[0] for r in R if not r['keep']))
    print('cats before',C(r['type'] for r in R),'after',C(r['cat'] for r in K),'changed among kept',sum(r['cat']!=r['type'] for r in K))
    print('favs',[r['label'] for r in K if r['fav']],len([r for r in R if r['fav']]))
    print('asian',sum(r['asian'] for r in R if r['keep'] or 'japonés o chino' in r['why']),'doubtful',C(r['doubt'] for r in K if r['doubt']))
    print('dup labels',[l for l,n in C(r['label'].lower() for r in K).items() if n>1][:20])
    import random;random.seed(4)
    for r in random.sample(K,45): print(r['platform'],r['cat'],r['label'],'|',r['name'],'|',r.get('genre'))
    print([ (r['label'],r['why'],r['game']) for r in random.sample([r for r in R if not r['keep']],30)])

if __name__=='__main__':
    # without it, games that repeats.py keeps are hidden by the language rule
    if len(sys.argv)<3: sys.exit('usage: catalog.py GAME_DIR REVIEW.md (the review file is required)')
    main(*sys.argv[1:3])
