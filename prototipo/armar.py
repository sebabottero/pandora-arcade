"""Fill the HTML prototypes with the user's catalog. Writes to <data folder>/prototipo/.

Usage: armar.py [GAME_DIR CARBON_DIR]. Without arguments only the manager is built; with them, also the
Batocera screens (needs ffmpeg). The data folder is PANDORA_DATA, or the one next to the repo's scripts."""
import base64,json,os,shutil,subprocess,sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
DATA=Path(os.environ.get('PANDORA_DATA') or HERE.parent)
# Carbon files the Batocera page draws with (CC BY-NC-SA, by Fabrice Caruso and others): never copied into git
THEME=('art/fonts/Cabin-Regular.ttf','art/fonts/Cabin-Bold.ttf','art/logos/mame.svg','art/logos/auto-favorites-es.svg',
       'art/shadow.png')

def fill(template,data,fonts=''):
    page=(HERE/template).read_text(encoding='utf8').replace('/*FONTS*/',fonts); assert '/*DATA*/[]' in page,template
    out=DATA/'prototipo'; out.mkdir(exist_ok=True)
    # never the template's own name: without PANDORA_DATA this folder is the one that holds the templates
    # "</" would close the script tag in the middle of a game name
    (out/{'plantilla.html':'gestor.html','batocera.html':'batocera-pantallas.html'}[template]).write_text(
        page.replace('/*DATA*/[]',json.dumps(data,ensure_ascii=False).replace('</','<\\/')),encoding='utf8')

def manager(catalog):
    games=[{'n':r['label'],'p':r['platform'],'c':r['cat'],'f':r['fav'],'k':r['keep'],'w':r['why'],'a':r['asian'],
            'd':r['doubt'],'r':not r['keep'] and 'japonés o chino' in r['why']} for r in catalog]
    fill('plantilla.html',sorted(games,key=lambda g:(not g['f'],g['n'].lower())))

def batocera(catalog,game_dir,carbon):
    for name in THEME:
        (DATA/'batocera'/name).parent.mkdir(parents=True,exist_ok=True); shutil.copy(carbon/name,DATA/'batocera'/name)
    (DATA/'batocera'/'CREDITS.txt').write_text('es-theme-carbon by Fabrice Caruso, based on Carbon by Eric Hettervik and '
        'simple by Nils Bonenberger.\nLicence: CC BY-NC-SA. https://github.com/fabricecaruso/es-theme-carbon\n')
    kept=[r for r in catalog if r['keep']]; by_name=lambda r:r['label'].lower()
    screens={'lista':sorted((r for r in kept if r['platform']=='Arcade'),key=lambda r:(not r['fav'],by_name(r))),
             'buscar':sorted((r for r in kept if 'mario' in by_name(r)),key=by_name),
             'favoritos':sorted((r for r in kept if r['fav']),key=by_name)}
    selected={'lista':'Metal Slug X+','buscar':'Mario Bros','favoritos':'Street Fighter III 3rd Strike: Fight for the Future'}
    frames=DATA/'prototipo'/'frames'; frames.mkdir(parents=True,exist_ok=True); data={}
    for screen,games in screens.items():
        sel=next(i for i,r in enumerate(games) if r['label']==selected[screen])
        video=game_dir/'movies'/(games[sel]['game']+'.avi')
        subprocess.run(['ffmpeg','-loglevel','error','-y','-ss','1','-i',str(video),'-frames:v','1',str(frames/(screen+'.png'))],check=True)
        data[screen]={'sel':sel,'total':len(games),'favs':sum(r['fav'] for r in games),
                      'games':[[r['label'],r['platform'],r['fav']] for r in games[:19]]}
    # inline: a browser does not load a font from another folder of a local page
    fonts=''.join("@font-face{font-family:Cabin;font-weight:%d;src:url(data:font/ttf;base64,%s)}"%
                  (weight,base64.b64encode((carbon/f'art/fonts/Cabin-{name}.ttf').read_bytes()).decode())
                  for weight,name in ((400,'Regular'),(700,'Bold')))
    fill('batocera.html',data,fonts)

def main(args):
    catalog=json.loads((DATA/'catalog.json').read_text(encoding='utf8'))
    manager(catalog)
    if args: batocera(catalog,Path(args[0]),Path(args[1]))

if __name__=='__main__': main(sys.argv[1:])
