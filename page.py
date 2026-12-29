"""Open a page on this computer to browse the console's games by category, search them and tap their stars, which are saved
in changes.json for the next build.py. It never writes to a card.

Usage: PANDORA_DATA=<data folder> python3 page.py [--favs FOLDER]
FOLDER has games4000.db and config.bin read from the card: the page shows its marks, and keeps a copy in last-read/ in the
data folder for the next runs. It listens on 127.0.0.1 only, under a secret that changes on each run. Ctrl-C stops it."""
import argparse,hmac,json,os,re,secrets,shutil,sqlite3,sys,webbrowser
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import build,pandora
from added import glued

PAGE=Path(__file__).with_name('page.html')
LIMIT=200    # bytes of a POST: a star takes about 30
TEXT='text/plain; charset=utf-8'
NOTICE='Las estrellas son las del catálogo y los cambios guardados. Para ver las de la consola: page.py --favs CARPETA.'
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
    info=lambda r:build.FAV if r['fav'] else r['extra']      # as write_db: a favourite loses the mark of Deportes
    tabs=[('Todos',list(range(len(games)))),('Favoritos',[i for i,r in enumerate(games) if r['fav']])]
    tabs+=[(name,[i for i,r in enumerate(games) if r['cat']==cat and (not extra or info(r)==extra)])
           for name,(cat,extra) in build.buttons().items()]
    unsent=sum('fav' in saved.fits.get(str(r['id']),{}) and (not favs or r['fav']!=k['fav']) for r,k in zip(games,known))
    return dict(notice='' if favs else NOTICE,tabs=tabs,unsent=unsent,
                games=[dict(id=r['id'],name=build.balanced(r['label']),fav=bool(r['fav']),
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
        if asked!='data': return self.reply(404)
        self.answer(lambda:state(self.server.folder))
    def do_POST(self):
        sizes=self.headers.get_all('Content-Length',[])
        size=int(sizes[0]) if len(sizes)==1 and re.fullmatch('[0-9]{1,9}',sizes[0]) else 0
        sent=self.rfile.read(min(size,LIMIT+1))    # before any refusal: closing with it unread resets the connection
        asked=self.asked(origin_needed=True)
        if asked is None: return
        if self.headers.get_all('Content-Type')!=['application/json']: return self.reply(403)
        if asked!='star': return self.reply(404)
        if size>LIMIT: return self.reply(413)
        try: body=json.loads(sent)
        except ValueError: body=None
        if not(len(sent)==size and type(body) is dict and set(body)=={'id','fav'} and type(body['id']) is int
               and type(body['fav']) is bool): return self.reply(400)
        self.answer(lambda:star(self.server.folder,body['id'],body['fav']))
    def answer(self,make):
        try: shown=make()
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
def server(folder):
    web=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    web.folder=folder; web.secret=secrets.token_urlsafe(32); web.nonce=secrets.token_urlsafe(16)
    web.url=f'http://127.0.0.1:{web.server_port}/{web.secret}/'
    return web
def main(argv=None):
    parser=argparse.ArgumentParser(prog='page.py',description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--favs',metavar='FOLDER',help='games4000.db and config.bin read from the card: show its marks')
    args=parser.parse_args(argv)
    where=''
    try:
        folder=pandora.data_folder()
        with pandora.locked(folder):
            if args.favs is not None: where=f'--favs {args.favs}: '; keep_favs(folder,args.favs)
            favs=last_read(folder)
            if favs and args.favs is None: where=f'la lectura guardada en {favs} (se cambia con --favs): '
            saved=load(folder,favs)[1]
        web=server(folder)
    except(ValueError,OSError,sqlite3.Error) as e: print(f'No abrí la página: {where}{e}',file=sys.stderr); return 1
    with web:
        pandora.warn(saved.rows,saved.changes)
        if not favs: print(NOTICE)
        print('Abro la página en el navegador. Para cerrarla: Ctrl-C.',flush=True)
        if not webbrowser.open(web.url): print(f'No pude abrirlo. Abrí esta dirección: {web.url}',flush=True)
        try: web.serve_forever()
        except KeyboardInterrupt: print()
    return 0
if __name__=='__main__': sys.exit(main())
