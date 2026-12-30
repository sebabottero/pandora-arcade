"""Search, add and remove games, and save changes of favourites and categories for the next build.py.

Usage: pandora.py find NAME [--favs FOLDER] | fav GAME | unfav GAME | cat GAME CATEGORY |
       add FILE [--title T] [--cat C] [--emu N] | remove GAME
GAME is a catalog id, which is exact, or a part of the name of one game: with more matches nothing changes. The changes go to
changes.json in PANDORA_DATA, apart from catalog.json, which catalog.py writes again. add takes a game of a console, a
.zip with one inside or an arcade .zip, and records it in added.json, then looks for its screenshot (shots.py). It never writes to a card."""
import argparse,json,os,re,sqlite3,sys,types
from pathlib import Path
import added,build,classics,shots
from added import glued,save
from shots import locked

NOTE='Nota: mientras sea favorito, la consola no lo muestra en Deportes (sí en Favoritos y en Otros).'
def data_folder():
    folder=os.environ.get('PANDORA_DATA')
    if not folder: raise ValueError('falta PANDORA_DATA: la carpeta de datos, con catalog.json')
    folder=Path(folder).resolve(); shots.guard(folder)
    return folder
def visible(catalog,changes,favs=None,gone=()):
    """The games as build.py would write them, in the order of the menu. catalog already has the added games."""
    games=build.plain_names(build.order(classics.apply(catalog)),catalog)
    if favs is not None: games=build.with_favs(games,favs,gone)
    return build.with_changes(build.with_buttons(games),changes)
def matches(text,games):
    text=glued(text)
    return [r for r in games if text and any(text in glued(name) for name in(r['label'],*r.get('alt',())))]
def button(r): return next((name for name,pair in build.buttons().items() if pair==(r['cat'],r['extra'])),'?')
def show(games):
    for r in games:
        print(f"{r['id']:>6}  {r['platform']:<6}  {button(r):<11}  {'★' if r['fav'] else '-'}  {build.balanced(r['label'])}{'  (a probar)' if r.get('try') else ''}")
def one(text,games,kind='visible'):
    """The game that text names, or None after saying why. A number is always an id."""
    found=matches(text,games)
    if re.fullmatch('0|[1-9][0-9]*',text):
        r=next((r for r in games if str(r['id'])==text),None)
        others=[m for m in found if m is not r]
        if not r: print(f'No cambié nada: ningún juego {kind} tiene el id {text}.')
        if others: print(f'Un número es siempre un id. Estos juegos tienen {text} en el nombre:'); show(others)
        return r
    if len(found)==1: return found[0]
    print(f'No cambié nada: {len(found)} juegos coinciden con {text!r}.'+(' Elegí uno por su id:' if found else ''))
    show(found)
    return None
def saved(folder):
    """What the commands write, to tell whether a failed one left anything behind. An added file, which may be a whole disc,
    by its size and time."""
    files=[folder/'changes.json',folder/'added.json',*sorted((folder/'added').glob('*'))]
    def state(p):
        if p.parent.name!='added': return p.read_bytes()
        s=p.stat(); return s.st_size,s.st_mtime_ns
    return {p.name:state(p) for p in files if p.is_file() and p.suffix!='.new'}   # a temp file is nothing saved
def warn(catalog,changes):
    for problem in build.stale(catalog,changes): print(f'Aviso: {problem}',file=sys.stderr)
def load(folder):
    """The saved files. rows: the catalog with the added games. names: id -> name there, which is what a change saves, as
    visible() gives a game with copy its name on the card. fits: the changes that are still of the game with that id."""
    catalog=json.loads((folder/'catalog.json').read_text(encoding='utf8')); changes=build.read_changes(folder/'changes.json')
    data=build.read_added(folder/'added.json')
    rows=catalog+[build.added_row(g) for g in data['games']]
    names={str(r['id']):r['game'] for r in rows}
    fits={i:c for i,c in changes.items() if names.get(i)==c['game']}
    return types.SimpleNamespace(catalog=catalog,data=data,changes=changes,rows=rows,names=names,fits=fits)
def add_game(folder,files,path,title=None,cat=None,emu=None):
    """added.add, and drop the category saved with cat: the one asked for here is newer. files: from load(folder).
    Returns (the record, warnings, its row as the next build.py has it)."""
    game,warnings,recat=added.add(folder,files.catalog,files.data,path,title,cat,emu)
    i=str(game['id']); changes=files.changes
    if recat is not None and 'cat' in changes.get(i,{}):
        del changes[i]['cat']
        if set(changes[i])=={'game'}: del changes[i]
        save(folder/'changes.json',changes)
    row,=build.with_changes([build.added_row(game)],{i:changes[i]} if i in changes else {})
    return game,warnings,row
def remove_game(folder,files,i):
    """Take out the added game with this id. None, changing nothing: it is not an added game."""
    record=next((g for g in files.data['games'] if g['id']==i),None)
    if record:
        added.remove(folder,files.data,files.changes,record)
        shots.discard(folder,record['game'])
    return record
def run(args,folder):
    """The exit code: 1 when nothing was found or changed."""
    path=folder/'changes.json'
    files=load(folder)
    catalog,data,changes,rows,names,fits=files.catalog,files.data,files.changes,files.rows,files.names,files.fits
    if args.command=='add':
        game,warnings,row=add_game(folder,files,args.file,args.title,args.cat,args.emu)
        warn(catalog+[build.added_row(g) for g in data['games']],changes)
        for warning in warnings: print(f'Aviso: {warning}',file=sys.stderr)
        print('Agregado para el próximo build.py:'); show([row])
        args.row=row        # main looks for its image with the lock let go
        if game['suffix']=='.zip': print(f"Emulador {game['emu']}, a probar en la consola. Otro: el mismo add con --emu N")
        return 0
    if args.command=='remove':
        mine=build.with_changes(rows[len(catalog):],{i:c for i,c in changes.items() if names.get(i)==c['game']})
        r=one(args.game,mine,'agregado')
        if r:
            remove_game(folder,files,r['id'])
            print('Sacado:'); show([r])
            rows=[x for x in rows if x['id']!=r['id']]
        warn(rows,changes)
        return 0 if r else 1
    everything=lambda favs=None:visible(build.with_added(catalog,data,folder/'added'),fits,favs,data['gone'])
    if args.command=='find':
        warn(rows,changes)
        found=matches(args.name,everything(args.favs)); show(found)
        if not found: print(f'Ningún juego visible coincide con {args.name!r}.')
        if any(r['fav'] and button(r)=='Deportes' for r in found): print(NOTE)
        if args.favs is None: print('Favoritos: los del catálogo y los cambios guardados. Con --favs CARPETA, los de la consola.')
        return 0 if found else 1
    if args.command=='cat':
        change=dict(cat=added.button_name(args.category))
    else: change=dict(fav=args.command=='fav')
    r=one(args.game,everything())
    if r:
        i=str(r['id'])
        changes[i]={**fits.get(i,{}),'game':names[i],**change}; save(path,changes)
    warn(rows,changes)          # after the change: an entry that it replaced is not one to delete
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
    add=commands.add_parser('add',help='add a console game or a .zip file'); add.add_argument('file')
    add.add_argument('--title'); add.add_argument('--cat',help='its button; Otros when not given')
    add.add_argument('--emu',type=int,help='arcade: the emulator number')
    commands.add_parser('remove',help='take an added game out').add_argument('game')
    args=parser.parse_args(argv)
    nothing='Error, no cambié nada'
    try:
        folder=data_folder()
        with locked(folder):
            before=saved(folder)
            try: code=run(args,folder)
            except BaseException:
                if saved(folder)!=before: nothing='Error, el cambio quedó a medias (revisalo con find y repetí el comando)'
                raise
        if row:=getattr(args,'row',None):
            print('Busco su imagen…',flush=True)
            why=shots.auto(folder,row)
            if why: print(f'Aviso: {why}',file=sys.stderr)
            else: print('Tiene imagen.')
        return code
    except(ValueError,OSError,sqlite3.Error) as e: print(f'{nothing}: {e}',file=sys.stderr); return 1
if __name__=='__main__': sys.exit(main())
