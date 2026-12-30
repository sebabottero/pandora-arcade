"""Screenshots of a game, as the video that the console shows for it: movies-propias/<name on the card>.avi.

candidates(data, game) lists the libretro screenshots that match a game and apply(data, game, choice) makes one of them
its video, with ffmpeg. auto(data, game) is what an add runs and discard(data, name) what a removal does. data is the data
folder and game a row as pandora.visible gives it. It contacts thumbnails.libretro.com, and libretro's GitHub repositories
for a file that the server lacks: only the list of a system and the chosen file name are asked for, never a name that the
owner typed."""
import contextlib,fcntl,html,http.client,json,os,re,shutil,struct,subprocess,tempfile,time,urllib.error,urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote,unquote,urlsplit
import added,build,catalog as cleaning

SERVER='https://thumbnails.libretro.com/'
MIRROR='https://raw.githubusercontent.com/libretro-thumbnails/'
SYSTEMS={'NES':('Nintendo - Nintendo Entertainment System',),'GBA':('Nintendo - Game Boy Advance',),
         'Arcade':('MAME','FBNeo - Arcade Games')}
METAS=('fbneo.dat','fbneo_ng.dat','mame2010.xml','mame2003plus.xml')    # as identify.py
LIST_BYTES,IMAGE_BYTES,SIDE=16<<20,2<<20,4096
MARK='pandora-shot'    # the comment in the videos made here: a removal deletes only those
NO_NET='Sin imagen: no pude conectar con libretro (¿hay internet?).'
NO_FILE='Sin imagen: no pude bajar una captura que sirva.'
class NoImage(ValueError):
    """Why a game gets no video, as it is said to the owner."""
def guard(folder):
    """Refuse a folder inside the original card content."""
    folder=Path(folder).resolve(); original=os.path.expanduser('~/Documents/Pandora')
    if os.path.exists(original) and any(p.exists() and p.samefile(original) for p in(folder,*folder.parents)):
        raise ValueError(f'la carpeta de datos está dentro de una carpeta protegida: {original}')
@contextlib.contextmanager
def locked(folder):
    """One command at a time, from reading the saved files to saving them."""
    handle=os.open(folder,os.O_RDONLY)
    try: fcntl.flock(handle,fcntl.LOCK_EX); yield
    finally: os.close(handle)

class SameHost(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        to=urlsplit(newurl)
        if(to.scheme,to.netloc)!=('https',urlsplit(req.full_url).netloc): raise urllib.error.URLError(f'redirección rechazada: {newurl}')
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def fetch(url,limit,seconds=30):
    """The body of an https URL, of at most limit bytes and within seconds in all: what comes is not trusted."""
    if urlsplit(url).scheme!='https': raise ValueError(f'solo https: {url}')
    end=time.monotonic()+seconds; data=bytearray()
    with urllib.request.build_opener(SameHost).open(url,timeout=15) as answer:
        while chunk:=answer.read1(1<<16):
            data+=chunk
            if len(data)>limit or time.monotonic()>end: raise OSError('respuesta demasiado grande o lenta')
        if answer.length: raise OSError('respuesta cortada')
    return bytes(data)
def download(url,limit,seconds=30):
    try: return fetch(url,limit,seconds)
    except urllib.error.HTTPError as e:
        if e.code==404: return None
        raise NoImage(NO_NET) from e
    except(OSError,http.client.HTTPException) as e: raise NoImage(NO_NET) from e
def address(system,name=''): return f"{SERVER}{quote(system,safe='')}/Named_Snaps/{quote(name,safe='')}"
def image_of(choice):
    """The file of a choice, or None. The server lacks some that the repository of the system has."""
    system,name=choice['system'],choice['name']
    image=download(address(system,name),IMAGE_BYTES,15)
    if image is not None: return image
    # a symlink of git comes as the name of another file: no PNG, and not followed
    try: return download(f"{MIRROR}{system.replace(' ','_')}/master/Named_Snaps/{quote(name,safe='')}",IMAGE_BYTES,15)
    except NoImage: return None     # GitHub failing says nothing of the next file

def card_name(game):
    name=game['game']
    if not name or name.startswith('.') or any(c in name for c in '/\\\0'): raise ValueError(f'el nombre del juego no sirve: {name!r}')
    return name
def descriptions(data,name):
    """What the arcade lists call this set, as libretro writes it in a file name."""
    found=[]
    for meta in METAS:
        try:
            with open(data/'meta'/meta,'rb') as f:
                for _,e in ET.iterparse(f):
                    if e.tag not in('game','machine'): continue
                    if e.get('name')==name:
                        if title:=e.findtext('description'): found.append(re.sub(r'[&*/:<>?\\|"]','_',title))
                        break
                    e.clear()
        except(OSError,ET.ParseError): pass    # no such list, or one truncated upstream
    return found
def forms(title):
    """As the console searches a title, and as catalog.py compares two."""
    title=cleaning.clean(build.balanced(title.replace(' _ ',' & ')))
    return {form for form in(added.glued(title),cleaning.norm(title)) if form}
def region(stem):
    tags=' '.join(re.findall(r'[\(\[]([^\)\]]*)',stem))
    # [h..] hack, [p..] pirate, [t..] trainer or translation, [b..] bad dump; (HB) homebrew
    if re.search(r'\b(hack|proto\w*|beta|pirate|bootleg|demo|unl)\b',tags,re.I) or re.search(r'\[[hptb][^\]]*\]|\(HB\)',stem): return 5
    return next((rank for rank,word in enumerate((r'USA?',r'World',r'Euro(pe)?'),1) if re.search(rf'\b{word}\b',tags)),4)
def candidates(data,game):
    """The screenshots of this game, best first: [{system, name}]. None for a system without them."""
    data=Path(data); name=card_name(game); systems=SYSTEMS.get(game['platform'],())
    if not systems: return []
    exact=descriptions(data,name) if game['platform']=='Arcade' else []
    wanted=set().union(*map(forms,(game['label'],*game.get('alt',()),*exact)))
    exact={title.casefold() for title in exact}; found=[]
    for order,system in enumerate(systems):
        listed=download(address(system),LIST_BYTES)
        if listed is None: raise NoImage(NO_NET)
        for link in re.findall(r'href="([^"/?]+\.png)"',listed.decode(errors='replace')):
            file=unquote(html.unescape(link)); stem=file[:-4]
            if any(c in file for c in '/\\\0'): continue
            rank=0 if stem.casefold() in exact else region(stem) if wanted&forms(stem) else None
            if rank is not None: found.append((rank,order,len(file),file,system))
    return [dict(system=system,name=file) for *_,file,system in sorted(found)]

def find_ffmpeg(): return shutil.which('ffmpeg')
def run_ffmpeg(argv): subprocess.run(argv,check=True,capture_output=True,stdin=subprocess.DEVNULL,timeout=60)
def is_png(content):
    """A PNG of a sane size: a small file can hold a picture that fills the memory."""
    if not content or len(content)<24 or content[:8]!=b'\x89PNG\r\n\x1a\n' or content[12:16]!=b'IHDR': return False
    return all(0<side<=SIDE for side in struct.unpack('>2I',content[16:24]))
def rows(data):
    """id -> name on the card, of the games that pandora.visible puts there and of every added game."""
    catalog=json.loads((data/'catalog.json').read_text(encoding='utf8'))
    # a hidden row is not on the card. As build.plain_names: a row with copy loses its spaces and symbols
    names={r['id']:re.sub('[^A-Za-z0-9]','',r['game']) if r.get('copy') and 'base' not in r else r['game'] for r in catalog if r['keep']}
    return {**names,**{g['id']:g['game'] for g in build.read_added(data/'added.json')['games']}}
def videos(data,name):
    """The .avi of this game. The card ignores the letter case."""
    folder=data/'movies-propias'
    return [p for p in folder.iterdir() if p.name.casefold()==f'{name}.avi'.casefold()] if folder.is_dir() else []
def check_alone(data,game):
    """One name on the card is one video: with two games under it, neither is touched."""
    name=card_name(game)
    if any(other.casefold()==name.casefold() for i,other in rows(data).items() if i!=game['id']):
        raise NoImage(f'No le puse imagen: otro juego se llama «{name}» en la tarjeta, y los dos comparten el video.')
def put(data,game,choices,replace):
    """Make the video of the first choice that downloads as a PNG, of three at most."""
    ffmpeg=find_ffmpeg()
    if not ffmpeg: raise NoImage('Sin imagen: falta ffmpeg en este Mac.')
    for choice in choices[:3]:
        image=image_of(choice)
        if is_png(image): break
    else: raise NoImage(NO_FILE)
    name=card_name(game); folder=data/'movies-propias'; folder.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        source=Path(temp,'shot.png'); source.write_bytes(image)
        handle,made=tempfile.mkstemp(prefix='.shot-',suffix='.new',dir=folder); os.close(handle)    # not .avi: build.py skips it
        made=Path(made)
        try:
            # the format of the videos seen on the console: mpeg4 FMP4 304x224, one frame
            try: run_ffmpeg([ffmpeg,'-nostdin','-loglevel','error','-y','-protocol_whitelist','file','-f','png_pipe','-i',str(source),
                             '-vf','scale=304:224,setsar=1','-frames:v','1','-r','1','-c:v','mpeg4','-vtag','FMP4','-pix_fmt','yuv420p',
                             '-metadata',f'comment={MARK}','-f','avi',str(made)])
            except(OSError,subprocess.SubprocessError) as e: raise NoImage('Sin imagen: ffmpeg no pudo hacer el video.') from e
            if made.read_bytes()[:4]!=b'RIFF': raise NoImage('Sin imagen: ffmpeg no pudo hacer el video.')
            with locked(data):      # the download took its time: look again
                check_alone(data,game)
                if game['id']>=build.FIRST_ID and rows(data).get(game['id'])!=name:
                    raise NoImage(f'No le puse imagen: «{name}» ya no está entre los agregados.')
                old=videos(data,name)
                if old and not replace: return
                new=folder/f'{name}.avi'; os.replace(made,new)    # first: a failure leaves the old one
                for path in old:    # another letter case: the same file on a disk that ignores it, which keeps the old name
                    if path.name==new.name or not path.exists(): continue
                    if path.samefile(new): os.rename(path,new)
                    else: path.unlink()
        finally: made.unlink(missing_ok=True)
def apply(data,game,choice):
    """Make this choice of candidates(data, game) the video of the game, over the one it had. ValueError says why not."""
    data=Path(data); guard(data); check_alone(data,game)
    if choice not in candidates(data,game): raise NoImage('Esa captura no está entre las de este juego.')
    put(data,game,[choice],replace=True)
def auto(data,game):
    """Give a game without video its best screenshot. It never raises: None when it has an image, else why not."""
    try:
        data=Path(data); guard(data); check_alone(data,game)
        if videos(data,card_name(game)): return None
        if not find_ffmpeg(): raise NoImage('Sin imagen: falta ffmpeg en este Mac.')
        choices=candidates(data,game)
        if not choices: raise NoImage('Sin imagen: no encontré una captura de este juego.')
        put(data,game,choices,replace=False)
    except NoImage as e: return str(e)
    except Exception as e: return f'Sin imagen: {e}'     # whatever fails, the game stays added
    return None
def discard(data,name):
    """Delete the video of this name if the search made it and no game uses the name. It takes no lock: the caller holds it."""
    data=Path(data); guard(data)
    if any(other.casefold()==name.casefold() for other in rows(data).values()): return
    for path in videos(data,name):
        with open(path,'rb') as f: head=f.read(1<<16)
        if MARK.encode() in head.split(b'movi')[0]: path.unlink()
