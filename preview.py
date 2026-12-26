"""Compose the console screens as the JSON describes them (simulation: badges/star position are approximate)."""
import json,sqlite3,sys,os
sys.argv=[sys.argv[0],*sys.argv[1:]]; GAME,OUT,Q=sys.argv[1:4]
from PIL import Image,ImageDraw,ImageFont
import struct,zlib
H=os.path.dirname(os.path.abspath(__file__)); D=GAME+'/dx.en.1280x720'; KEY=open(H+'/key.bin','rb').read()
def load(p):
    b=open(p.replace('res/',D+'/'),'rb').read(); w,h,c,st,_=struct.unpack_from('<5I',b,8); z=zlib.decompress(b[28:])
    z=(int.from_bytes(z,'big')^int.from_bytes((KEY*(len(z)//936+1))[:len(z)],'big')).to_bytes(len(z),'big')
    return Image.frombuffer({3:'RGB',4:'RGBA'}[c],(w,h),z,'raw',{3:'BGR',4:'BGRA'}[c],st,1).convert('RGBA')
info=json.load(open(D+'/info.json'))['graphics']['fonts']; db=sqlite3.connect(f'file:{GAME}/games4000.db?mode=ro&immutable=1',uri=True)
def font(k): f=info[k]; return ImageFont.truetype(f['path'].replace('res/',D+'/'),f['size']),(f['r'],f['g'],f['b'])
def screen(file,rows,out,tab=None,q=None,sel=0):
    S=Image.new('RGBA',(1280,720)); d=ImageDraw.Draw(S); put=lambda p,x,y:S.alpha_composite(load(p),(x,y)) if x>=0 else None
    for w in json.load(open(f'{D}/{file}_screen_info.json'))['widgets']:
        t=w['type']
        if w.get('hide') and t!='menu_3x3' or w.get('name') in('joystick1','joystick2','main_freeplay','battery') or str(w.get('name')).startswith('video_cont'): continue
        if t=='image': put(w['path'],w.get('x',0),w.get('y',0))
        elif t=='gamelist_dx':
            for s in w['widgets']:
                if s['type']=='image': put(s['path'],s['x'],s['y'])
                elif s['type']=='animate': put(s['pathes'][3],s['x'],s['y']+sel*64)
            for i,(id,n,ty,fav) in enumerate(rows[:10]):
                y=i*64; k='select' if i==sel else 'unselect'; put(w[{1:'fight',2:'pass',3:'shoot',4:'sport',5:'puzzle'}[ty]+f'_{k}_path'],w['type_icon_x'],w['type_icon_y']+y)
                f,c=font('id_'+k); d.text((w['id_x'],w['id_y']+y),str(id),font=f,fill=c); f,c=font('name_'+k); d.text((w['name_x'],w['name_y']+y),n,font=f,fill=c)
                if fav: put('res/aus/icon_fav.aus',545,w['type_icon_y']+y+16)
        elif t=='keyboard' and q is not None:
            for s in w['widgets']:
                if s.get('path') and s.get('name')!='enter_img': put(s['path'],s['x'],s['y'])
            d.text((704,214),q,font=ImageFont.truetype(D+'/ttfs/OpenSans-Bold.ttf',28),fill='white')
        elif t=='menu_3x3' and q is None and tab is not None:
            put(w['class_bg'],w['x'],w['y']); put(w['class_img'][tab],w['mx']+w['mdx']*(tab%3),w['my']+w['mdy']*(tab//3))
    S.convert('RGB').save(out)
B="select g.id,n.name,g.game_type,g.extra_info=5 and g.id<=24 from tbl_game g join tbl_en n using(id) "
screen('main_menu',db.execute(B+'order by g.id limit 10').fetchall(),OUT+'_lista.png')
screen('main_class_menu',db.execute(B+'order by g.id limit 10').fetchall(),OUT+'_menu.png',tab=2)
r=db.execute(B+"where n.idx like ? order by g.id",(f'%{Q}%',)).fetchall(); print(Q,len(r),[x[1] for x in r[:14]]); screen('main_class_menu',r,OUT+'_buscar.png',q=Q)
