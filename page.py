"""Open a page on this computer to browse the console's games by category and search them. It changes no saved game or mark.

Usage: PANDORA_DATA=<data folder> python3 page.py [--favs FOLDER]
FOLDER has games4000.db and config.bin read from the card: the page shows its marks, and keeps a copy in last-read/ in the
data folder for the next runs. It listens on 127.0.0.1 only, under a secret that changes on each run. Ctrl-C stops it."""
import argparse,hmac,json,os,secrets,shutil,sqlite3,sys,webbrowser
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import build,pandora
from added import glued

PAGE=Path(__file__).with_name('page.html')
NOTICE='Las estrellas son las del catálogo y los cambios guardados. Para ver las de la consola: page.py --favs CARPETA.'
def last_read(folder):
    """The kept copy of the last read of the card, or None. keep_favs may have been cut between its two renames."""
    return next((str(p) for p in(folder/'last-read',folder/'last-read.old') if p.is_dir()),None)
def load(folder,favs):
    """The games as the next build.py would write them, in menu order, as pandora.py find sees them. Also the catalog with
    the added games and the saved changes, to warn about them."""
    catalog=json.loads((folder/'catalog.json').read_text(encoding='utf8')); changes=build.read_changes(folder/'changes.json')
    data=build.read_added(folder/'added.json')
    rows=catalog+[build.added_row(g) for g in data['games']]
    names={str(r['id']):r['game'] for r in rows}
    fits={i:c for i,c in changes.items() if names.get(i)==c['game']}
    return pandora.visible(build.with_added(catalog,data,folder/'added'),fits,favs,data['gone']),rows,changes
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
def state(folder):
    """What the page shows: each game once, and each tab as positions in that list, in the order of the console."""
    with pandora.locked(folder):
        favs=last_read(folder); games=load(folder,favs)[0]
    info=lambda r:build.FAV if r['fav'] else r['extra']      # as write_db: a favourite loses the mark of Deportes
    tabs=[('Todos',list(range(len(games)))),('Favoritos',[i for i,r in enumerate(games) if r['fav']])]
    tabs+=[(name,[i for i,r in enumerate(games) if r['cat']==cat and (not extra or info(r)==extra)])
           for name,(cat,extra) in build.buttons().items()]
    return dict(notice='' if favs else NOTICE,tabs=tabs,
                games=[dict(id=r['id'],name=build.balanced(r['label']),fav=bool(r['fav']),
                            keys=[glued(n) for n in(r['label'],*r.get('alt',()))]) for r in games])
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        own=f'127.0.0.1:{self.server.server_port}'; parts=self.path.split('/'); origin=f'http://{own}'
        # Host: a site that points its own name here (DNS rebinding) sends that name
        if(self.headers.get_all('Host')!=[own] or self.headers.get_all('Origin',[origin])!=[origin] or len(parts)!=3
           or not hmac.compare_digest(parts[1].encode('iso-8859-1'),self.server.secret.encode())): return self.reply(403)
        if parts[2]=='': return self.reply(200,PAGE.read_bytes().replace(b'NONCE',self.server.nonce.encode()),'text/html; charset=utf-8')
        if parts[2]=='ping': return self.reply(200)
        if parts[2]!='data': return self.reply(404)
        try: body=json.dumps(state(self.server.folder)).encode()
        except(ValueError,OSError,sqlite3.Error) as e: return self.reply(500,str(e).encode(),'text/plain; charset=utf-8')
        self.reply(200,body,'application/json')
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
            games,rows,changes=load(folder,favs)
        web=server(folder)
    except(ValueError,OSError,sqlite3.Error) as e: print(f'No abrí la página: {where}{e}',file=sys.stderr); return 1
    with web:
        pandora.warn(rows,changes)
        if not favs: print(NOTICE)
        print('Abro la página en el navegador. Para cerrarla: Ctrl-C.',flush=True)
        if not webbrowser.open(web.url): print(f'No pude abrirlo. Abrí esta dirección: {web.url}',flush=True)
        try: web.serve_forever()
        except KeyboardInterrupt: print()
    return 0
if __name__=='__main__': sys.exit(main())
