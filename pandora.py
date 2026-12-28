"""Search the games, and save changes of favourites and categories for the next build.py.

Usage: pandora.py find NAME [--favs FOLDER] | fav GAME | unfav GAME | cat GAME CATEGORY
GAME is a catalog id, which is exact, or a part of the name of one game: with more matches nothing changes. The changes go to
changes.json in PANDORA_DATA, apart from catalog.json, which catalog.py writes again. It never writes to a card."""
import argparse,contextlib,fcntl,json,os,re,sqlite3,sys
from pathlib import Path
import build,classics

NOTE='Nota: mientras sea favorito, la consola no lo muestra en Deportes (sí en Favoritos y en Otros).'
def data_folder():
    folder=os.environ.get('PANDORA_DATA')
    if not folder: raise ValueError('falta PANDORA_DATA: la carpeta de datos, con catalog.json')
    folder=Path(folder).resolve(); original=os.path.expanduser('~/Documents/Pandora')
    if os.path.exists(original) and any(p.exists() and p.samefile(original) for p in(folder,*folder.parents)):
        raise ValueError(f'la carpeta de datos está dentro de una carpeta protegida: {original}')
    return folder
def visible(catalog,changes,favs=None):
    """The games as build.py would write them, in the order of the menu."""
    games=build.plain_names(build.order(classics.apply(catalog)),catalog)
    return build.with_changes(build.with_favs(games,favs) if favs is not None else games,changes)
def glued(name):
    """As the search of the console: capitals and digits only. Empty when nothing is left."""
    key=build.searchkey(name,limit=9999).split()[0]
    return '' if key=='X' and 'X' not in name.upper() else key
def matches(text,games):
    text=glued(text)
    return [r for r in games if text and any(text in glued(name) for name in(r['label'],*r.get('alt',())))]
def button(r): return next((name for name,pair in build.buttons().items() if pair==(r['cat'],r['extra'])),'?')
def show(games):
    for r in games:
        print(f"{r['id']:>6}  {r['platform']:<6}  {button(r):<11}  {'★' if r['fav'] else '-'}  {build.balanced(r['label'])}")
def one(text,games):
    """The game that text names, or None after saying why. A number is always an id."""
    found=matches(text,games)
    if re.fullmatch('0|[1-9][0-9]*',text):
        r=next((r for r in games if str(r['id'])==text),None)
        others=[m for m in found if m is not r]
        if not r: print(f'No cambié nada: ningún juego visible tiene el id {text}.')
        if others: print(f'Un número es siempre un id. Estos juegos tienen {text} en el nombre:'); show(others)
        return r
    if len(found)==1: return found[0]
    print(f'No cambié nada: {len(found)} juegos coinciden con {text!r}.'+(' Elegí uno por su id:' if found else ''))
    show(found)
    return None
def save(path,changes):
    new=path.with_name(path.name+'.new')
    new.write_text(json.dumps(changes,ensure_ascii=False,indent=1)+'\n',encoding='utf8'); os.replace(new,path)
@contextlib.contextmanager
def locked(folder):
    """One command at a time, from reading the saved files to saving them."""
    handle=os.open(folder,os.O_RDONLY)
    try: fcntl.flock(handle,fcntl.LOCK_EX); yield
    finally: os.close(handle)
def warn(catalog,changes):
    for problem in build.stale(catalog,changes): print(f'Aviso: {problem}',file=sys.stderr)
def run(args,folder):
    """The exit code: 1 when nothing was found or changed."""
    path=folder/'changes.json'
    catalog=json.loads((folder/'catalog.json').read_text(encoding='utf8')); changes=build.read_changes(path)
    names={str(r['id']):r['game'] for r in catalog}   # what is saved: visible() gives an added game its name on the card
    fits={i:c for i,c in changes.items() if names.get(i)==c['game']}
    if args.command=='find':
        warn(catalog,changes)
        found=matches(args.name,visible(catalog,fits,args.favs)); show(found)
        if not found: print(f'Ningún juego visible coincide con {args.name!r}.')
        if any(r['fav'] and button(r)=='Deportes' for r in found): print(NOTE)
        if args.favs is None: print('Favoritos: los del catálogo y los cambios guardados. Con --favs CARPETA, los de la consola.')
        return 0 if found else 1
    if args.command=='cat':
        category=next((name for name in build.buttons() if name.lower()==args.category.lower()),None)
        if not category: raise ValueError(f"no existe la categoría {args.category!r}. Las que hay: {', '.join(build.buttons())}")
        change=dict(cat=category)
    else: change=dict(fav=args.command=='fav')
    r=one(args.game,visible(catalog,fits))
    if r:
        i=str(r['id'])
        changes[i]={**fits.get(i,{}),'game':names[i],**change}; save(path,changes)
    warn(catalog,changes)       # after the change: an entry that it replaced is not one to delete
    if not r: return 1
    r,=build.with_changes([r],{i:changes[i]})
    print('Guardado para el próximo build.py:'); show([r])
    if button(r)=='Deportes' and args.command!='unfav': print(NOTE)
    return 0
def main(argv=None):
    parser=argparse.ArgumentParser(prog='pandora.py',description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    commands=parser.add_subparsers(dest='command',required=True)
    find=commands.add_parser('find',help='list the visible games with this in their name'); find.add_argument('name')
    find.add_argument('--favs',metavar='FOLDER',help='games4000.db and config.bin read from the card: show its marks')
    for name,text in(('fav','mark a favourite'),('unfav','remove the mark'),('cat','move a game to another button')):
        commands.add_parser(name,help=text).add_argument('game')
    commands.choices['cat'].add_argument('category')
    args=parser.parse_args(argv)
    try:
        folder=data_folder()
        with locked(folder): return run(args,folder)
    except(ValueError,OSError,sqlite3.Error) as e: print(f'Error, no cambié nada: {e}',file=sys.stderr); return 1
if __name__=='__main__': sys.exit(main())
