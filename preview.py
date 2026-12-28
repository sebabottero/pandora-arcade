"""Compose the console screens as the JSON describes them (simulation: badges/star position are approximate).

Usage: preview.py GAME_DIR OUT_PREFIX QUERY [THEME_DIR [LANG]]. LANG is a language of the console (default en); files in
THEME_DIR/dx.<LANG>.1280x720 win over the card's. An empty THEME_DIR is no theme.
The three PNG files must be outside the original card copy and GAME_DIR."""
import io,json,sqlite3,struct,subprocess,sys,os,zlib
from PIL import Image,ImageDraw,ImageFont
import build
GAME,OUT,Q=sys.argv[1:4]; THEME=sys.argv[4] if len(sys.argv)>4 else None; LANG=sys.argv[5] if len(sys.argv)>5 else 'en'
if LANG not in build.LANGS: raise ValueError(f"idioma desconocido: {LANG!r}; uno de {', '.join(build.LANGS)}")
FOLDER=f'dx.{LANG}.1280x720'; THEME=THEME and os.path.join(THEME,FOLDER)
def checked(path):
    """The real file behind path, if it may be written. check_out gets a name below it: it would list the file itself."""
    return os.path.dirname(build.check_out(GAME,os.path.join(path,'_')))
LIST,MENU,SEARCH=[checked(OUT+end) for end in('_lista.png','_menu.png','_buscar.png')]   # all three before writing any
H=os.environ.get('PANDORA_DATA') or os.path.dirname(os.path.abspath(__file__)); D=f'{GAME}/{FOLDER}'; KEY=open(H+'/key.bin','rb').read()
def find(rel):
    new=THEME and os.path.join(THEME,rel)
    return new if new and os.path.exists(new) else os.path.join(D,rel)
def load(p):
    b=open(find(p.replace('res/','')),'rb').read(); w,h,c,st,_=struct.unpack_from('<5I',b,8); z=zlib.decompress(b[28:])
    z=(int.from_bytes(z,'big')^int.from_bytes((KEY*(len(z)//936+1))[:len(z)],'big')).to_bytes(len(z),'big')
    return Image.frombuffer({3:'RGB',4:'RGBA'}[c],(w,h),z,'raw',{3:'RGB',4:'RGBA'}[c],st,1).convert('RGBA')
info=json.load(open(find('info.json')))['graphics']['fonts']; db=sqlite3.connect(f'file:{GAME}/games4000.db?mode=ro&immutable=1',uri=True)
def font(k): f=info[k]; return ImageFont.truetype(f['path'].replace('res/',D+'/'),f['size']),(f['r'],f['g'],f['b'])
def frame(game,w,h):
    """A real frame of the game's preview video, whole inside the video box."""
    png=subprocess.run(['ffmpeg','-loglevel','error','-ss','1','-i',f'{GAME}/movies/{game}.avi','-frames:v','1','-f','image2pipe','-c:v','png','-'],check=True,capture_output=True).stdout
    im=Image.open(io.BytesIO(png)).convert('RGBA'); k=min(w/im.width,h/im.height); im=im.resize((round(im.width*k),round(im.height*k)),Image.LANCZOS)
    box=Image.new('RGBA',(w,h),(0,0,0,255)); box.alpha_composite(im,((w-im.width)//2,(h-im.height)//2)); return box
def screen(file,rows,out,tab=None,q=None,sel=0):
    S=Image.new('RGBA',(1280,720)); d=ImageDraw.Draw(S); put=lambda p,x,y:S.alpha_composite(load(p),(x,y)) if x>=0 else None
    def number(w,value): f,c=font(w['font']); d.text((w['x'],w['y']),value,font=f,fill=c)
    for w in json.load(open(f'{D}/{file}_screen_info.json'))['widgets']:
        t=w['type']
        if w.get('hide') and t!='menu_3x3' or w.get('name') in('joystick1','joystick2','main_freeplay','battery') or str(w.get('name')).startswith('video_cont'): continue
        if t=='image': put(w['path'],w.get('x',0),w.get('y',0))
        elif t=='text' and w.get('name')=='countdown': number(w,'99')
        elif t=='video_player' and tab is None and q is None: S.alpha_composite(frame(rows[sel][4],w['w'],w['h']),(w['x'],w['y']))
        elif t=='gamelist_dx':
            for s in w['widgets']:
                if s['type']=='image': put(s['path'],s['x'],s['y'])
                elif s['type']=='animate': put(s['pathes'][3],s['x'],s['y']+sel*64)
                elif s.get('name')=='page_text': number(s,'1')
            for i,(id,n,ty,fav,_) in enumerate(rows[:10]):
                y=i*64; k='select' if i==sel else 'unselect'; put(w[{1:'fight',2:'pass',3:'shoot',4:'sport',5:'puzzle'}[ty]+f'_{k}_path'],w['type_icon_x'],w['type_icon_y']+y)
                f,c=font('id_'+k); fav or d.text((w['id_x'],w['id_y']+y),str(id),font=f,fill=c); f,c=font('name_'+k); d.text((w['name_x'],w['name_y']+y),n,font=f,fill=c)
                if fav: put('res/aus/icon_fav.aus',72,w['type_icon_y']+y+16)
        elif t=='keyboard' and q is not None:
            for s in w['widgets']:
                if s.get('path') and s.get('name')!='enter_img': put(s['path'],s['x'],s['y'])
            # one highlighted key: the last letter typed, if this keyboard has it (the Korean one has no H, for example)
            if q[-1].upper() in w['key_grid_chars']:
                i=w['key_grid_chars'].index(q[-1].upper())
                put(w['key_grid_imgs'][i],w['key_grid_x']+i%w['key_grid_cols']*w['key_grid_dx'],w['key_grid_y']+i//w['key_grid_cols']*w['key_grid_dy'])
            f,c=font('search_char'); d.text((704,214),q,font=f,fill=c)
        elif t=='menu_3x3' and q is None and tab is not None:
            put(w['class_bg'],w['x'],w['y']); put(w['class_img'][tab],w['mx']+w['mdx']*(tab%3),w['my']+w['mdy']*(tab//3))
    S.convert('RGB').save(out)
FIRST='order by g.extra_info=5 desc,g.id limit 10'   # the console puts the favourites first by itself
B=f"select g.id,n.name,g.game_type,g.extra_info=5,g.game from tbl_game g join tbl_{LANG} n using(id) "
screen('main_menu',db.execute(B+FIRST).fetchall(),LIST)
screen('main_class_menu',db.execute(B+FIRST).fetchall(),MENU,tab=2)
r=db.execute(B+"where n.idx like ? order by g.id",(f'%{Q}%',)).fetchall(); print(Q,len(r),[x[1] for x in r[:14]]); screen('main_class_menu',r,SEARCH,q=Q)
