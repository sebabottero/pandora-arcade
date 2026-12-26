"""Identify every game in the console DB: file on disk, CRC, canonical title, genre, clone family."""
import sqlite3,re,zlib,os,json,sys,collections,xml.etree.ElementTree as ET
G=sys.argv[1]; H=os.path.dirname(os.path.abspath(__file__)); M=H+'/meta/'
def dat(f,field):
    out={}
    for b in re.split(r'\ngame \(',open(M+f,encoding='utf8',errors='replace').read())[1:]:
        n=re.search(rf'{field} "(.*?)"\n',b)
        if n:
            for c in re.findall(r'crc ([0-9A-Fa-f]{8})',b): out.setdefault(c.upper(),n[1])
    return out
nes=dat('nes_nointro.dat','name'); gen=dat('nes_genre.dat','genre'); com=dat('nes_genre.dat','comment')
base=lambda t:re.sub(r'[^a-z0-9]','',re.sub(r'\(.*?\)|\[.*?\]','',t).lower())
bytitle={base(com[c]):gen[c] for c in com if c in gen}
arc={}
def parse(f):
    try: yield from ET.iterparse(M+f)
    except ET.ParseError as e: print('warning:',f,'is truncated upstream:',e,file=sys.stderr)
def xml(f,src):
    for _,e in parse(f):
        if e.tag in('game','machine'):
            a=arc.setdefault(e.get('name'),{})
            a.setdefault('title',e.findtext('description')); a.setdefault('parent',e.get('cloneof') or e.get('name')); a.setdefault('src',src)
            if e.get('isbios')=='yes': a['bios']=1
            e.clear()
for f,s in(('fbneo.dat','fbneo'),('fbneo_ng.dat','fbneo'),('mame2010.xml','mame2010'),('mame2003plus.xml','mame2003')): xml(f,s)
cat={}
for l in open(M+'catver.ini',encoding='latin1'):
    m=re.match(r'(\w+)=(.+)',l.strip())
    if m and not re.match(r'^[\d.]+',m[2]): cat.setdefault(m[1],m[2])
files=collections.defaultdict(list)
for d in sorted(os.listdir(G)):
    if d.startswith('roms') and os.path.isdir(G+'/'+d):
        for f in os.listdir(G+'/'+d): files[f.lower()].append(d+'/'+f)
db=sqlite3.connect(f'file:{G}/games4000.db?mode=ro&immutable=1',uri=True)
rows=db.execute('select g.id,g.game,g.suffix,g.game_type,g.emu_type,g.extra_info,n.name from tbl_game g left join tbl_en n using(id) order by g.id').fetchall()
out=[]
for i,(id,game,suf,t,emu,ex,name) in enumerate(rows):
    r=dict(pos=i,id=id,game=game,suffix=suf,type=t,emu=emu,extra=ex,name=name)
    r['files']=files.get((game+suf).lower(),[])
    if suf=='.nes' and r['files']:
        d=open(G+'/'+r['files'][0],'rb').read(); body=d[16:] if d[:4]==b'NES\x1a' else d
        r['crc']='%08X'%zlib.crc32(body); full='%08X'%zlib.crc32(d)
        for c in(r['crc'],full):
            if c in nes or c in com: r['title']=nes.get(c) or com[c]; break
        if 'title' in r: r['genre']=gen.get(r['crc']) or gen.get(full) or bytitle.get(base(r['title']))
    elif suf in('.zip','.7z') and game in arc:
        a=arc[game]; r.update(title=a['title'],parent=a['parent'],genre=cat.get(game) or cat.get(a['parent']))
    out.append(r)
json.dump(out,open(H+'/identified.json','w'),ensure_ascii=False,indent=0)
if __name__=='__main__':
    C=collections.Counter
    print('rows',len(out),'missing file',C((r['emu']) for r in out if not r['files']))
    print('emu->folder',C((r['emu'],r['suffix'],tuple(sorted({f.split('/')[0] for f in r['files']}))) for r in out).most_common(40))
    N=[r for r in out if r['suffix']=='.nes'];A=[r for r in out if r['suffix'] in('.zip','.7z')]
    print('NES',len(N),'identified',sum('title' in r for r in N),'genre',sum(bool(r.get('genre')) for r in N),'uniq crc',len({r.get('crc') for r in N}))
    print('ARC',len(A),'identified',sum('title' in r for r in A),'genre',sum(bool(r.get('genre')) for r in A),'families',len({r.get('parent',r['game']) for r in A}))
    print(C(r.get('genre') for r in N).most_common(40));print(C((r.get('genre')or'?').split(' /')[0] for r in A).most_common(40))
    print('unid arcade',[(r['game'],r['name']) for r in A if 'title' not in r][:50])
    import random;random.seed(1);print('unid nes',[(r['game'],r['name']) for r in random.sample([r for r in N if 'title' not in r],45)])
