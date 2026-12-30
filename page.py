"""Open a page on this computer to browse the console's games by category, search them and tap their stars, which are saved
in changes.json for the next build.py, and to add and remove games as pandora.py add and remove do. Its two card buttons run card.py with sudo (macOS): one reads the favourites of the
original card, the other writes it.

Usage: PANDORA_DATA=<data folder> python3 page.py [--favs FOLDER] [--game FOLDER --theme FOLDER]
--game is the factory copy (only read) and --theme the theme folder, as in card.py write --build: the write button needs both.
--favs FOLDER has games4000.db and config.bin read from the card: the page shows its marks, and keeps a copy in last-read/ in the
data folder for the next runs. It listens on 127.0.0.1 only, under a secret that changes on each run. Ctrl-C stops it."""
import argparse,hmac,json,os,re,secrets,shutil,signal,sqlite3,subprocess,sys,tempfile,threading,webbrowser
from urllib.parse import unquote
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import build,card,pandora,shots
from added import glued

SCRIPTS=Path(__file__).resolve().parent
PAGE=SCRIPTS/'page.html'
LIMIT=200    # bytes of a POST: a star takes about 30
UPLOAD=1<<30    # bytes of a game file: a CD is up to some 735 MB
TOO_BIG='El archivo es demasiado grande: el máximo es 1 GB.'
# added.py words its refusals for the command line: what to do in the page
HINTS={'--title':'En esta página: completá el campo «Título».',
       '--emu':'En esta página, solo para un .zip de arcade: elegilo y completá el campo «Emulador». '
               'Para un juego de consola, dejalo vacío.'}
TEXT='text/plain; charset=utf-8'
NOTICE='Las estrellas son las del catálogo y los cambios guardados. Para ver las de la consola: «Traer de la tarjeta».'
BUSY='Hay una operación con la tarjeta en marcha: esperá a que termine.'
NO_CARD='No veo la tarjeta de la consola. Conectala al Mac y probá otra vez, o cerrá este aviso.'
def last_read(folder):
    """The kept copy of the last read of the card, or None. keep_favs may have been cut between its two renames."""
    return next((str(p) for p in(folder/'last-read',folder/'last-read.old') if p.is_dir()),None)
def load(folder,favs):
    """The games in menu order, as pandora.py find sees them, with the marks last known (those of the read in favs, else of
    the catalog) and without the saved changes, which build.with_changes puts on them. Also the saved files."""
    saved=pandora.load(folder)
    catalog=build.with_added(saved.catalog,saved.data,folder/'added')
    return pandora.visible(catalog,{},favs,saved.data['gone']),saved
def keep_favs(folder,source):
    """Copy the two files read from the card to last-read/, only if they fit the games. They stay a pair: they are copied
    and checked apart, and then their folder takes the place of the last one by renaming."""
    new,last,old=(folder/n for n in('last-read.new','last-read','last-read.old'))
    shutil.rmtree(new,ignore_errors=True); new.mkdir()      # left by a cut run
    try:
        for name in('games4000.db','config.bin'): shutil.copyfile(Path(source,name),new/name)
        load(folder,str(new))
    except BaseException: shutil.rmtree(new); raise
    if last.exists(): shutil.rmtree(old,ignore_errors=True); os.rename(last,old)
    os.rename(new,last); shutil.rmtree(old,ignore_errors=True)
def view(folder):
    """What the page shows: each game once, each tab as positions in that list, in the order of the console, and how many
    saved stars the console does not have: those that differ from the kept read, or all when there is none."""
    favs=last_read(folder); known,saved=load(folder,favs); games=build.with_changes(known,saved.fits)
    videos={name.casefold() for name in build.own_videos(folder/'movies-propias',games)[0]}
    info=lambda r:build.FAV if r['fav'] else r['extra']      # as write_db: a favourite loses the mark of Deportes
    tabs=[('Todos',list(range(len(games)))),('Favoritos',[i for i,r in enumerate(games) if r['fav']])]
    tabs+=[(name,[i for i,r in enumerate(games) if r['cat']==cat and (not extra or info(r)==extra)])
           for name,(cat,extra) in build.buttons().items()]
    unsent=sum('fav' in saved.fits.get(str(r['id']),{}) and (not favs or r['fav']!=k['fav']) for r,k in zip(games,known))
    return dict(notice='' if favs else NOTICE,tabs=tabs,unsent=unsent,
                games=[dict(id=r['id'],name=build.balanced(r['label']),fav=bool(r['fav']),added=bool(r.get('added')),**{'try':bool(r.get('try'))},
                            noimage=bool(r.get('added')) and f"{r['game']}.avi".casefold() not in videos,
                            keys=[glued(n) for n in(r['label'],*r.get('alt',()))]) for r in games])
def state(folder):
    with pandora.locked(folder): return view(folder)
def star(folder,i,fav):
    """Save the star of one game and give what the page shows then. None, saving nothing: that game is not shown."""
    with pandora.locked(folder):
        known,saved=load(folder,last_read(folder))
        mark=next((r['fav'] for r in known if r['id']==i),None)
        if mark is None: return None
        i=str(i); change={**saved.fits.get(i,{}),'game':saved.names[i],'fav':fav}
        if fav==bool(mark): del change['fav']                # back to the known mark: nothing to take to the console
        if set(change)=={'game'}: saved.changes.pop(i,None)
        else: saved.changes[i]=change
        pandora.save(folder/'changes.json',saved.changes)
        return view(folder)
class Refused(Exception):
    """A request of the page that is not done: the status and what the page says."""
    def __init__(self,code,why): super().__init__(why); self.code=code
def add(folder,path,title,cat,emu):
    """Add the file as pandora.py add does: (the row of the new game, what the page says of it)."""
    with pandora.locked(folder):
        try: game,warnings,row=pandora.add_game(folder,pandora.load(folder),path,title,cat,emu)
        except ValueError as e:
            why=str(e).replace(str(path),path.name)      # the temp folder of the upload means nothing to the user
            raise Refused(422,'\n'.join([why,*(hint for option,hint in HINTS.items() if option in why)])) from e
        return row,dict(id=game['id'],category=pandora.button(row),emu=game['emu'] if game['suffix']=='.zip' else None,warnings=warnings,**{'try':row['try']})
def remove(folder,i):
    with pandora.locked(folder):
        if not pandora.remove_game(folder,pandora.load(folder),i):
            raise Refused(404,'Solo se pueden sacar los juegos agregados, y ese no está entre ellos: recargá la página.')
        return view(folder)
def upload(headers):
    """(file name, title, category, emulator) of an added file, from URL-encoded headers. No header or an empty one: None."""
    name,title,cat,emu=(unquote(headers.get(f'X-{n}',''),errors='strict') or None for n in('Name','Title','Category','Emu'))
    # a name alone: it is created in a temp folder
    if not name or name in('.','..') or '/' in name or '\0' in name or len(name.encode())>255:
        raise ValueError('el nombre del archivo no sirve')
    if emu is not None and not re.fullmatch('[0-9]{1,6}',emu): raise ValueError('el emulador es un número')
    return name,title,cat,None if emu is None else int(emu)
def run_card(argv,env):
    """sudo, then card.py. In its own session: a Ctrl-C or a closed terminal must reach neither while the card is open."""
    done=subprocess.run(argv,env=env,stdin=subprocess.DEVNULL,capture_output=True,start_new_session=True)
    return done.returncode,done.stdout.decode(errors='replace'),done.stderr.decode(errors='replace')
def has_pillow():
    """As the write will run: without the variables and the user folder that -E -s leave out."""
    return not subprocess.run([sys.executable,'-E','-s','-c','import PIL'],capture_output=True).returncode
def outcome(code,out,err):
    """What card.py said, for the page: from PARADO on, or else the end of stderr (sudo's own reasons are there)."""
    lines=out.splitlines(); stop=next((n for n,line in enumerate(lines) if line.startswith('PARADO:')),None)
    if not code: said=[l for l in lines if l.startswith(('Aviso:','No pude','Termino con'))]
    elif stop is not None: said=lines[stop:]
    else: said=err.strip().splitlines()[-5:] or [f'card.py terminó con el error {code}']
    # half: the same command finishes it. Not so when the reason itself asks for "undo".
    half=any(l.startswith('La tarjeta puede estar a medias') for l in lines) and '"undo"' not in lines[stop or 0]
    return dict(done=not code,message='\n'.join(said),unready='NO está lista' in out,half=half)
def done_writes(folder):
    """(number, save folder) of the finished writes of a real card."""
    found=set()
    for path in folder.glob('copias-tarjeta/*/journal.json'):
        try:
            journal=json.loads(path.read_text())
            if journal['state']=='done' and not journal['rehearsal']: found.add((int(journal['n']),path.parent))
        except(OSError,ValueError,KeyError,TypeError): pass
    return found
class Jobs:
    """The card operation, one at a time, and what became of the last one. build: (GAME, THEME) of the write, or None.
    pandora.locked is never held while card.py runs: it takes that lock itself."""
    def __init__(self,folder,build):
        self.folder,self.build=folder,build; self.runner,self.pillow=run_card,has_pillow
        self.lock=threading.Lock(); self.state=dict(busy=False); self.worker=None; self.closed=False
    def start(self,action):
        """(202, state) once it runs, or why nothing was started."""
        with self.lock:
            if self.closed or self.state['busy']: return 409,BUSY
            if action=='write' and not self.build:
                return 409,'Para pasar a consola, cerrá la página y abrila con: page.py --game CARPETA --theme CARPETA'
            try: cards=card.plugged('original'); ready=action=='read' or bool(cards) and self.pillow()
            except(OSError,KeyError,ValueError,subprocess.SubprocessError) as e: return 503,f'No pude buscar la tarjeta: {e}'
            if not cards: return 503,NO_CARD
            if len(cards)>1: return 503,'Veo más de una tarjeta de ese tamaño: dejá conectada solo la de la consola.'
            if not ready: return 409,'A este Python le falta Pillow: abrí la página con el que lo tiene.'
            self.state=state=dict(busy=True,action=action)
            self.worker=threading.Thread(target=self.run,args=(action,),daemon=False)    # the request thread is a daemon
            self.worker.start()
            return 202,state
    def run(self,action):
        state=dict(action=action,done=False,message='No pude terminar.',unready=False,half=False)
        try: state.update(self.read() if action=='read' else self.write())
        except Exception as e: state['message']=f'No pude terminar: {e}'
        finally: self.state=dict(state,busy=False)
    def card_py(self,*args):
        argv=['sudo','-k','-A',f'PANDORA_DATA={self.folder}',sys.executable,'-E','-s',str(SCRIPTS/'card.py'),*args]
        return outcome(*self.runner(argv,{**os.environ,'SUDO_ASKPASS':str(SCRIPTS/'askpass.py')}))
    def read(self):
        with tempfile.TemporaryDirectory() as out:
            got=self.card_py('read','--card','original',out)
            if got['done']:
                with pandora.locked(self.folder): keep_favs(self.folder,out)
            return got
    def write(self):
        before=done_writes(self.folder)
        got=self.card_py('write','--card','original','--build',*self.build)
        if got['done']:     # what is on the card now is the package that was just written
            try:
                new=done_writes(self.folder)-before
                if not new: raise ValueError('no encuentro la copia de esta escritura')
                with pandora.locked(self.folder): keep_favs(self.folder,max(new)[1]/'package')
            except Exception as e:
                got['message']+=(f'\nLa tarjeta quedó escrita, pero no pude actualizar las estrellas de la página ({e}): '
                                 'usá «Traer de la tarjeta».')
        return got
    def close(self):
        """Nothing new starts, and what runs is waited for: it is never killed. False: it did not end well, and as no
        page is left to show why, it is printed."""
        with self.lock: self.closed=True
        if not(self.worker and self.worker.is_alive()): return True
        card.say('La tarjeta está abierta: espero a que termine. No la saques.')
        self.worker.join()
        end=self.state
        said=('terminó bien.' if end['done'] else 'NO terminó bien.')
        if end['unready']: said='NO terminó bien: la tarjeta NO está lista para la consola.'
        card.say(f"La operación con la tarjeta {said}\n{end['message']}")
        return end['done']
class Handler(BaseHTTPRequestHandler):
    timeout=30    # a body shorter than its length must not hold its thread for good
    def asked(self,origin_needed=False):
        """What is asked after the secret, or None after a 403."""
        own=f'127.0.0.1:{self.server.server_port}'; parts=self.path.split('/'); origin=f'http://{own}'
        # Host: a site that points its own name here (DNS rebinding) sends that name
        if(self.headers.get_all('Host')!=[own] or self.headers.get_all('Origin',[] if origin_needed else [origin])!=[origin]
           or len(parts)!=3 or not hmac.compare_digest(parts[1].encode('iso-8859-1'),self.server.secret.encode())):
            return self.reply(403)
        return parts[2]
    def do_GET(self):
        asked=self.asked()
        if asked is None: return
        if asked=='': return self.reply(200,PAGE.read_bytes().replace(b'NONCE',self.server.nonce.encode()),'text/html; charset=utf-8')
        if asked=='ping': return self.reply(200)
        if asked=='card': return self.reply(200,json.dumps(self.server.jobs.state).encode(),'application/json')
        if asked!='data': return self.reply(404)
        self.answer(lambda:state(self.server.folder))
    def do_POST(self):
        if self.path.endswith('/add'): return self.do_add()
        sizes=self.headers.get_all('Content-Length',[])
        size=int(sizes[0]) if len(sizes)==1 and re.fullmatch('[0-9]{1,9}',sizes[0]) else 0
        sent=self.rfile.read(min(size,LIMIT+1))    # before any refusal: closing with it unread resets the connection
        asked=self.asked(origin_needed=True)
        if asked is None: return
        if self.headers.get_all('Content-Type')!=['application/json']: return self.reply(403)
        if asked not in('star','card','remove'): return self.reply(404)
        if size>LIMIT: return self.reply(413)
        try: body=json.loads(sent)
        except ValueError: body=None
        if not(len(sent)==size and type(body) is dict): return self.reply(400)
        if asked=='card':
            if set(body)!={'action'} or body['action'] not in('read','write'): return self.reply(400)
            code,said=self.server.jobs.start(body['action'])
            if code!=202: return self.reply(code,said.encode(),TEXT)
            return self.reply(202,json.dumps(said).encode(),'application/json')
        if asked=='remove':
            if not(set(body)=={'id'} and type(body['id']) is int): return self.reply(400)
            return self.answer(lambda:self.idle(remove,self.server.folder,body['id']))
        if not(set(body)=={'id','fav'} and type(body['id']) is int and type(body['fav']) is bool): return self.reply(400)
        if self.server.jobs.state['busy']: return self.reply(409,BUSY.encode(),TEXT)
        self.answer(lambda:star(self.server.folder,body['id'],body['fav']))
    def idle(self,make,*args):
        """Add or remove a game, never while card.py works: the lock keeps a card button from starting meanwhile."""
        with self.server.jobs.lock:
            if self.server.jobs.state['busy']: raise Refused(409,BUSY)
            return make(*args)
    def do_add(self):
        """The body is the file. A request that is not of the page is refused unread. One of the page is read whole before it
        is answered, or the answer is lost with the connection."""
        if self.asked(origin_needed=True) is None: return
        if self.headers.get_all('Content-Type')!=['application/octet-stream']: return self.reply(403)
        sizes=self.headers.get_all('Content-Length',[])
        if not(len(sizes)==1 and re.fullmatch('[0-9]{1,18}',sizes[0])): return self.reply(400)
        left=int(sizes[0]); refused=None
        try: name,title,cat,emu=upload(self.headers)
        except ValueError as e: refused=Refused(400,f'No pude leer el pedido: {e}.')
        if not refused and left>UPLOAD: refused=Refused(413,TOO_BIG)
        if not refused and self.server.jobs.state['busy']: refused=Refused(409,BUSY)
        with tempfile.TemporaryDirectory() as temp:
            out=None
            try:
                if not refused: out=open(Path(temp,name),'wb')
            except OSError as e: refused=Refused(500,str(e))
            while left and(chunk:=self.rfile.read(min(left,1<<20))):
                left-=len(chunk)
                try:
                    if not refused: out.write(chunk)
                except OSError as e: refused=Refused(500,str(e))
            try:
                if out: out.close()
            except OSError as e: refused=refused or Refused(500,str(e))
            if left: refused=refused or Refused(400,'El archivo llegó incompleto.')
            if refused: return self.reply(refused.code,str(refused).encode(),TEXT)
            self.answer(lambda:self.add_with_image(Path(temp,name),title,cat,emu))
    def add_with_image(self,*args):
        """The image is searched with no lock held, as it may take long: the game is already added."""
        row,new=self.idle(add,self.server.folder,*args)
        new['noimage']=shots.auto(self.server.folder,row)
        return dict(state(self.server.folder),new=new)
    def answer(self,make):
        try: shown=make()
        except Refused as e: return self.reply(e.code,str(e).encode(),TEXT)
        except(ValueError,OSError,sqlite3.Error) as e: return self.reply(500,str(e).encode(),TEXT)
        if shown is None: return self.reply(404,'Ese juego no está en la lista: recargá la página.'.encode(),TEXT)
        self.reply(200,json.dumps(shown).encode(),'application/json')
    def reply(self,code,body=b'',kind='text/plain'):
        nonce=f"'nonce-{self.server.nonce}'"
        self.send_response(code)
        for name,value in(('Content-Type',kind),('Cache-Control','no-store'),('Referrer-Policy','no-referrer'),
                ('X-Content-Type-Options','nosniff'),('X-Frame-Options','DENY'),
                ('Content-Security-Policy',f"default-src 'none'; script-src {nonce}; style-src {nonce}; connect-src 'self'; "
                                           "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")):
            self.send_header(name,value)
        self.end_headers(); self.wfile.write(body)
    def send_error(self,code,*args): self.reply(403)    # a method or a request line that is not supported
    def log_message(self,*args): pass                   # the request line has the secret
def server(folder,build=None):
    web=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    web.folder=folder; web.jobs=Jobs(folder,build); web.secret=secrets.token_urlsafe(32); web.nonce=secrets.token_urlsafe(16)
    web.url=f'http://127.0.0.1:{web.server_port}/{web.secret}/'
    return web
def main(argv=None):
    parser=argparse.ArgumentParser(prog='page.py',description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--favs',metavar='FOLDER',help='games4000.db and config.bin read from the card: show its marks')
    for name,text in(('--game','the factory copy, only read'),('--theme','the theme folder')):
        parser.add_argument(name,metavar='FOLDER',help=f'{text}: for the write button')
    args=parser.parse_args(argv)
    if(args.game is None)!=(args.theme is None): parser.error('--game y --theme van juntos')
    paths=None if args.game is None else(os.path.abspath(args.game),os.path.abspath(args.theme))
    where=''
    try:
        folder=pandora.data_folder()
        with pandora.locked(folder):
            if args.favs is not None: where=f'--favs {args.favs}: '; keep_favs(folder,args.favs)
            favs=last_read(folder)
            if favs and args.favs is None: where=f'la lectura guardada en {favs} (se cambia con --favs): '
            saved=load(folder,favs)[1]
        web=server(folder,paths)
    except(ValueError,OSError,sqlite3.Error) as e: print(f'No abrí la página: {where}{e}',file=sys.stderr); return 1
    code=0
    with web:
        pandora.warn(saved.rows,saved.changes)
        if not favs: print(NOTICE)
        print('Abro la página en el navegador. Para cerrarla: Ctrl-C.',flush=True)
        if not webbrowser.open(web.url): print(f'No pude abrirlo. Abrí esta dirección: {web.url}',flush=True)
        try: web.serve_forever()
        except KeyboardInterrupt: card.say('')
        finally:
            held={n:signal.signal(n,signal.SIG_IGN) for n in(signal.SIGINT,signal.SIGTERM,signal.SIGHUP)}
            try: code=0 if web.jobs.close() else 1
            finally:
                for number,handler in held.items(): signal.signal(number,handler)
    return code
if __name__=='__main__':
    def interrupt(*_): raise KeyboardInterrupt
    for number in(signal.SIGTERM,signal.SIGHUP): signal.signal(number,interrupt)
    sys.exit(main())
