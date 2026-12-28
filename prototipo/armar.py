"""Fill the game manager prototype with the user's catalog. Writes <data folder>/prototipo/gestor.html.

Usage: armar.py. The data folder is PANDORA_DATA, or the one next to the repo's scripts."""
import json,os
from pathlib import Path

HERE=Path(__file__).resolve().parent
DATA=Path(os.environ.get('PANDORA_DATA') or HERE.parent)

def manager(catalog):
    games=[{'n':r['label'],'p':r['platform'],'c':r['cat'],'f':r['fav'],'k':r['keep'],'w':r['why'],'a':r['asian'],
            'd':r['doubt'],'r':not r['keep'] and 'japonés o chino' in r['why']} for r in catalog]
    games.sort(key=lambda g:(not g['f'],g['n'].lower()))
    page=(HERE/'plantilla.html').read_text(encoding='utf8'); assert '/*DATA*/[]' in page
    out=DATA/'prototipo'; out.mkdir(exist_ok=True)
    # never the template's own name: without PANDORA_DATA this folder is the one that holds the template
    # "</" would close the script tag in the middle of a game name
    (out/'gestor.html').write_text(page.replace('/*DATA*/[]',json.dumps(games,ensure_ascii=False).replace('</','<\\/')),encoding='utf8')

if __name__=='__main__': manager(json.loads((DATA/'catalog.json').read_text(encoding='utf8')))
