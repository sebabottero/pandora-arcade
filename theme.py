"""Generate the new look for dx.en.1280x720 from the factory art. Output: theme/ (only changed files)."""
import json,os,struct,sys,zlib
from PIL import Image,ImageDraw,ImageFont,ImageEnhance
H=os.path.dirname(os.path.abspath(__file__)); S=sys.argv[1]+'/dx.en.1280x720'; T=H+'/theme'; os.makedirs(T+'/aus',exist_ok=True)
KEY=open(H+'/key.bin','rb').read()
xor=lambda b:(int.from_bytes(b,'big')^int.from_bytes((KEY*(len(b)//len(KEY)+1))[:len(b)],'big')).to_bytes(len(b),'big')
def load(n,d=None):
    b=open(f'{d or S}/aus/{n}.aus','rb').read(); w,h,c,st,_=struct.unpack_from('<5I',b,8)
    return Image.frombuffer({3:'RGB',4:'RGBA'}[c],(w,h),xor(zlib.decompress(b[28:])),'raw',{3:'BGR',4:'BGRA'}[c],st,1).copy()
def save(n,im):
    o=load(n); assert (im.size,im.mode)==(o.size,o.mode),n   # same geometry the firmware expects
    c=len(im.mode); z=zlib.compress(xor(im.tobytes('raw',{3:'BGR',4:'BGRA'}[c])),9)
    open(f'{T}/aus/{n}.aus','wb').write(b'\xffZAUSTAR'+struct.pack('<5I',im.width,im.height,c,im.width*c,len(z))+z)
F=lambda s,n='OpenSans-Bold':ImageFont.truetype(f'{S}/ttfs/{n}.ttf',s)
CY=(64,212,255,255); W=(255,255,255,255); GOLD=(255,205,60,255); PANEL=(16,20,34,255)
def text(im,xy,t,f,fill=W,anchor='mm',maxw=None):
    while maxw and f.getlength(t)>maxw: f=f.font_variant(size=f.size-1)
    ImageDraw.Draw(im).text(xy,t,font=f,fill=fill,anchor=anchor)
# calmer background: titles must win over the artwork
bg=ImageEnhance.Brightness(load('main_bg')).enhance(.38); save('main_bg',bg)
rows=Image.new('RGBA',(580,640)); d=ImageDraw.Draw(rows)
for i in range(10): d.rounded_rectangle((2,i*64+4,572,i*64+58),12,fill=(16,20,34,225 if i%2 else 200))
save('select_bg',rows)
for i in range(1,9):
    r=Image.new('RGBA',(580,64)); a=min(i-1,9-i)
    ImageDraw.Draw(r).rounded_rectangle((2,5,572,59),12,fill=(20,84+a*6,170+a*8,130),outline=CY,width=4); save(f'select_0{i}',r)
TILES=[('class_latest','Recientes'),('class_search','Buscar'),('class_3d','Favoritos'),('class_3p4p','3-4 jugadores'),('class_type_fight','Peleas'),('class_type_pass','Acción'),('class_type_shoot','Disparos'),('class_type_sport','Deportes y autos'),('class_type_puzzle','Puzzle y más')]
star=ImageFont.truetype(f'{S}/ttfs/wqy-microhei.ttc',104)
def tile(name,label,on):
    src=load(name); im=Image.new('RGBA',src.size); d=ImageDraw.Draw(im)
    d.rounded_rectangle((17,17,169,169),20,fill=(22,92,180,255) if on else (30,36,56,255),outline=CY if on else (58,68,98,255),width=5 if on else 2)
    if name=='class_3d': d.text((93,76),'★',font=star,fill=GOLD,anchor='mm')
    else:   # keep the factory pictogram: lift it off its dark tile by brightness
        ic=src.crop((30,20,156,122)); m=ic.convert('RGB').convert('HSV').split()[2].point(lambda v:max(0,min(255,int((v-70)*2.6))))
        im.paste(ic,(30,24),m)
    text(im,(93,144),label,F(21),maxw=140); return im
panel=load('class_bg'); p=Image.new('RGBA',panel.size); ImageDraw.Draw(p).rounded_rectangle((2,2,527,523),22,fill=PANEL,outline=(58,68,98,255),width=2)
for i,(n,l) in enumerate(TILES):
    save(n,tile(n,l,True)); t=tile(n,l,False); p.alpha_composite(t,(12+154*(i%3),8+158*(i//3)))
save('class_bg',p)
def tip(n,label):
    o=load(n); im=Image.new('RGBA',o.size); im.paste(o.crop((0,0,50,36)),(0,0)); text(im,(56,18),label,F(20),anchor='lm',maxw=o.width-60); save(n,im)
tip('main_tip_function','Buscar / Menú'); tip('main_tip_help','Ayuda'); tip('main_tip_enter','Jugar')
for n in('main_help_exitmenu','main_help_pause','main_help_start_3s','main_help_start_coin'):
    im=Image.new('RGBA',(561,346)) if load(n).mode=='RGBA' else Image.new('RGB',(561,346)); d=ImageDraw.Draw(im); d.rounded_rectangle((2,2,558,343),18,fill=PANEL[:len(im.mode)],outline=(58,68,98),width=2)
    ex={'main_help_exitmenu':'mantené 1P START 3 seg','main_help_pause':'botón PAUSA','main_help_start_3s':'mantené 1P START 3 seg','main_help_start_coin':'1P START + MONEDA'}[n]
    for j,(a,b) in enumerate((('Elegir juego','palanca arriba / abajo'),('Cambiar página','palanca izq. / der.'),('Jugar','botón A'),('Buscar y categorías','1P START'),('Salir del juego',ex))):
        text(im,(28,48+j*62),a,F(24),fill=CY[:len(im.mode)],anchor='lm'); text(im,(532,48+j*62),b,F(22,'OpenSans-Semibold'),anchor='rm',fill=W[:len(im.mode)])
    save(n,im)
save('font_3d',Image.new('RGBA',(118,42)))   # favourites already show the factory star
j=json.load(open(S+'/info.json')); f=j['graphics']['fonts']
for k in('name_select','name_unselect'): f[k].update(path='res/ttfs/OpenSans-Semibold.ttf',size=25,r=255 if k=='name_select' else 222,g=255 if k=='name_select' else 228,b=255 if k=='name_select' else 240)
for k in('id_select','id_unselect'): f[k].update(path='res/ttfs/OpenSans-Semibold.ttf',size=19,r=150,g=170,b=205)
json.dump(j,open(T+'/info.json','w'),indent=2)
