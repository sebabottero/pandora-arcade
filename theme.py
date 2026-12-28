"""Generate the new look from the factory art, one dx.<language>.1280x720 folder per language. Output: only the changed files.
Spanish texts in sp, English ones in every other language.

Usage: theme.py GAME_DIR [OUT_DIR]. OUT_DIR must be new or empty. The data folder (PANDORA_DATA, or next to this script) holds key.bin and
fonts/ (Bungee and Rubik, used only inside images: the firmware keeps drawing its text with OpenSans) and
icons/ (the button drawings as PNG: only their alpha is used)."""
import json,math,os,struct,sys,zlib
from PIL import Image,ImageDraw,ImageFont
import build
H=os.environ.get('PANDORA_DATA') or os.path.dirname(os.path.abspath(__file__))
GAME=sys.argv[1]; T=sys.argv[2] if len(sys.argv)>2 else H+'/theme'
EN_ART=GAME+'/dx.en.1280x720'   # the factory pictograms always come from here
ICON={n:Image.open(f'{H}/icons/{n}.png').getchannel('A') for n in   # first: a missing one must stop before writing
      ('trophy','martial_arts_uniform','joystick','rocket','boxing_glove','package')}
T=build.check_out(GAME,T)
KEY=open(H+'/key.bin','rb').read()
xor=lambda b:(int.from_bytes(b,'big')^int.from_bytes((KEY*(len(b)//len(KEY)+1))[:len(b)],'big')).to_bytes(len(b),'big')
def load(n,folder):
    b=open(f'{folder}/aus/{n}.aus','rb').read(); w,h,c,st,_=struct.unpack_from('<5I',b,8)
    return Image.frombuffer({3:'RGB',4:'RGBA'}[c],(w,h),xor(zlib.decompress(b[28:])),'raw',{3:'RGB',4:'RGBA'}[c],st,1).copy()
def art(n): return load(n,EN_ART)

BG=(11,14,26); YELLOW=(255,206,31); PANEL=(21,26,43); LINE=(62,74,112); WHITE=(255,255,255); SOFT=(206,214,235); KEYCAP=(48,58,90)
# the texts are written in Spanish; a text that is not here stops the script
ENGLISH={'Recientes':'Recent','Buscar':'Search','Favoritos':'Favorites','Deportes':'Sports','Peleas':'Fighting','Arcade':'Arcade',
         'Naves':'Shooters',"Beat 'em up":"Beat 'em up",'Otros':'Others','TIEMPO':'TIME','PÁGINA':'PAGE','Buscar / Menú':'Search / Menu',
         'Ayuda':'Help','Jugar':'Play','JUEGO LIBRE':'FREE PLAY','BUSCAR':'SEARCH','Elegir juego':'Choose a game',
         'palanca arriba / abajo':'stick up / down','Cambiar página':'Change page','palanca izq. / der.':'stick left / right',
         'botón A':'A button','Buscar y categorías':'Search and categories','1P START':'1P START','Salir del juego':'Exit the game',
         'mantené 1P START 3 seg':'hold 1P START 3 sec','botón PAUSA':'PAUSE button','1P START + MONEDA':'1P START + COIN'}
# the firmware's name of each game type -> colour and drawing of its button and its row icons
CAT={'fight':((255,107,74),'martial_arts_uniform'),'pass':((74,222,128),'joystick'),'shoot':((56,189,248),'rocket'),
     'sport':((244,114,182),'boxing_glove'),'puzzle':((214,220,235),'package')}
def font(size,name='Rubik',weight='Bold'):
    f=ImageFont.truetype(f'{H}/fonts/{name}.ttf',size)
    if name=='Rubik': f.set_variation_by_name(weight)
    return f
def text(im,xy,t,f,fill=WHITE,anchor='mm',maxw=None):
    while maxw and f.getlength(t)>maxw: f=f.font_variant(size=f.size-1) if 'Bungee' in f.path else font(f.size-1)
    ImageDraw.Draw(im).text(xy,t,font=f,fill=fill,anchor=anchor)
def panel(im,box,radius=16,fill=PANEL,line=LINE,width=2):
    ImageDraw.Draw(im).rounded_rectangle(box,radius,fill=fill,outline=line,width=width)
def stamp(im,xy,mask,color):
    """Paint color through the mask."""
    layer=Image.new('RGBA',mask.size,color+(0,)); layer.putalpha(mask); im.alpha_composite(layer,xy)
def draw(im,xy,size,icon,color): stamp(im,xy,ICON[icon].resize((size,size),Image.LANCZOS),color)
def star(size,color):
    big=Image.new('RGBA',(size*4,size*4)); c=size*2
    pts=[(c+(c if i%2==0 else c*.45)*math.sin(i*math.pi/5),c-(c if i%2==0 else c*.45)*math.cos(i*math.pi/5)) for i in range(10)]
    ImageDraw.Draw(big).polygon(pts,fill=color); return big.resize((size,size),Image.LANCZOS)

def tinted(src,color,floor):
    """A factory pictogram in one colour; its own light and shade stay."""
    a=src.getchannel('A'); light=src.convert('L')
    seen=[v for v,o in zip(light.tobytes(),a.tobytes()) if o>200]; lo,hi=min(seen),max(seen)
    shade=light.point(lambda v:int(255*(floor+(1-floor)*min(1,max(0,(v-lo)/max(1,hi-lo))))))
    out=Image.new('RGBA',src.size)
    if color==BG:   # dark on the yellow row: shade goes to transparency, not to a lighter colour
        stamp(out,(0,0),Image.composite(shade,Image.new('L',src.size),a.point(lambda v:255 if v>60 else 0)),BG)
    else: stamp(out,(0,0),a,(0,0,0)); out=Image.composite(Image.merge('RGBA',[*(shade.point(lambda s,c=c:s*c//255) for c in color),a]),out,a)
    return out

def logo_x(folder):
    widgets=json.load(open(folder+'/main_menu_screen_info.json'))['widgets']
    return next(w['x'] for w in widgets if str(w.get('path')).endswith('/main_logo_1280x720.aus'))

def make(lang):
    S=f'{GAME}/dx.{lang}.1280x720'; OUT=f'{T}/dx.{lang}.1280x720'; os.makedirs(OUT+'/aus',exist_ok=True)
    say=(lambda t:t) if lang=='sp' else ENGLISH.__getitem__
    def canvas(n): return Image.new('RGBA',load(n,S).size)
    def save(n,im):
        o=load(n,S); assert (im.size,im.mode)==(o.size,o.mode),n   # same geometry the firmware expects
        c=len(im.mode); z=zlib.compress(xor(im.tobytes('raw',{3:'RGB',4:'RGBA'}[c])),9)
        open(f'{OUT}/aus/{n}.aus','wb').write(b'\xffZAUSTAR'+struct.pack('<5I',im.width,im.height,c,im.width*c,len(z))+z)

    # flat background (14 screens share it) and quiet rows
    save('main_bg',Image.new('RGB',(1280,720),BG))
    rows=canvas('select_bg')
    for i in range(10): panel(rows,(2,i*64+4,572,i*64+58),10,(20,25,41),None,0)
    save('select_bg',rows)
    for i in range(1,9):   # the animation only breathes a little
        r=canvas(f'select_0{i}'); k=1-min(i-1,9-i)*.012
        panel(r,(2,5,572,59),10,tuple(int(v*k) for v in YELLOW),None,0); save(f'select_0{i}',r)

    for cat,(color,icon) in CAT.items():
        for n,ink in(('01',color),('02',BG)):   # 02 is the one on the yellow row
            im=canvas(f'icon_{n}_{cat}'); draw(im,(16,16),32,icon,ink); save(f'icon_{n}_{cat}',im)
    src=art('icon_01_add'); save('icon_01_add',tinted(src,SOFT,.55)); save('icon_02_add',tinted(src,BG,.7))
    # On a favourite the firmware draws this mark instead of the number (console test). The dark rim shows it on the yellow row.
    fav=canvas('icon_fav'); fav.alpha_composite(star(30,BG),(1,0)); fav.alpha_composite(star(22,YELLOW),(5,4)); save('icon_fav',fav)

    # menu: the selected tile is solid yellow with dark text
    TILES=[('class_latest','Recientes',SOFT,None),('class_search','Buscar',SOFT,None),('class_3d','Favoritos',YELLOW,None),
           ('class_3p4p','Deportes',(167,139,250),'trophy'),   # the 3-4 player button
           *((f'class_type_{cat}',label,*CAT[cat]) for cat,label in
             zip(CAT,('Peleas','Arcade','Naves',"Beat 'em up",'Otros'),strict=True))]
    def tile(name,label,color,icon,on):
        im=canvas(name); ink=BG if on else color
        panel(im,(19,19,167,167),20,YELLOW if on else (32,39,62),YELLOW if on else LINE)
        if name=='class_3d': im.alpha_composite(star(84,ink),(51,34))
        elif icon: draw(im,(47,33),92,icon,ink)
        else:   # keep the factory pictogram: lift it off its dark tile by brightness
            ic=art(name).crop((30,20,156,122)).convert('RGB')
            mask=ic.convert('HSV').split()[2].point(lambda v:max(0,min(255,int((v-70)*2.6))))
            light=ic.convert('L').point(lambda v:min(255,int(255*(.35+.65*v/200))))
            stamp(im,(30,24),Image.composite(light,Image.new('L',ic.size),mask),ink)
        text(im,(93,144),say(label),font(22),BG if on else WHITE,maxw=140); return im
    menu=canvas('class_bg'); panel(menu,(2,2,527,523),22,(16,21,37))
    for i,(n,*look) in enumerate(TILES):
        save(n,tile(n,*look,True)); menu.alpha_composite(tile(n,*look,False),(12+154*(i%3),8+158*(i//3)))
    save('class_bg',menu)

    # header: the firmware writes the numbers at x=140 (time) and x=145 (page) inside these images
    for n,label,icon in (('main_time','TIEMPO',50),('main_page','PÁGINA',52)):
        im=canvas(n); im.paste(art(n).crop((0,0,icon,44)),(0,0)); text(im,(icon+2,23),say(label),font(21),anchor='lm',maxw=134-icon-2); save(n,im)
    # only x 40..530 and y 20.. show: beyond that the logo sticks out behind the menu panel or off screen
    # every screen puts it where its folder says: drawn further right where that is left of the English one
    logo=canvas('main_logo_1280x720'); text(logo,(235+logo_x(EN_ART)-logo_x(S),82),'PANDORA',font(64,'Bungee'),YELLOW,maxw=380); save('main_logo_1280x720',logo)
    for n,inner in (('main_video',(9,13,550,331)),('main_coin_bg',None)):
        im=canvas(n); panel(im,(2,2,im.width-3,im.height-3))
        if inner: ImageDraw.Draw(im).rectangle(inner,fill=(0,0,0,255))
        save(n,im)
    def tip(n,label):
        im=canvas(n); im.paste(art(n).crop((0,0,50,36)),(0,0)); text(im,(56,18),say(label),font(19),anchor='lm',maxw=im.width-60); save(n,im)
    tip('main_tip_function','Buscar / Menú'); tip('main_tip_help','Ayuda'); tip('main_tip_enter','Jugar')
    free=canvas('main_freeplay'); text(free,(free.width//2,20),say('JUEGO LIBRE'),font(24),maxw=free.width-12); save('main_freeplay',free)
    for n,leave in (('main_help_exitmenu','mantené 1P START 3 seg'),('main_help_pause','botón PAUSA'),
                    ('main_help_start_3s','mantené 1P START 3 seg'),('main_help_start_coin','1P START + MONEDA')):
        o=load(n,S); im=Image.new('RGBA',o.size,BG+(255,) if o.mode=='RGB' else (0,0,0,0)); panel(im,(2,2,o.width-3,o.height-3))
        for j,(a,b) in enumerate((('Elegir juego','palanca arriba / abajo'),('Cambiar página','palanca izq. / der.'),('Jugar','botón A'),('Buscar y categorías','1P START'),('Salir del juego',leave))):
            text(im,(28,48+j*62),say(a),font(23),YELLOW,'lm'); text(im,(532,48+j*62),say(b),font(19,weight='Medium'),anchor='rm',maxw=270)
        save(n,im.convert(o.mode))

    # keyboard: search_bg holds the keys, char_select_* is the highlighted key that the firmware puts over them
    info=json.load(open(S+'/main_class_menu_screen_info.json'))
    board=next(w for w in info['widgets'] if w.get('name')=='keyboard')
    def glyph(key):
        """Trash, space and delete: reuse the factory pictogram."""
        return art(key).crop((5,5,49,49)).convert('L').point(lambda v:max(0,min(255,(v-120)*3)))
    keys=canvas('search_bg'); panel(keys,(1,1,keys.width-2,keys.height-2))
    # OpenSans and Rubik have no Korean: those keys use the font of the card
    key_font=(lambda size:ImageFont.truetype(S+'/ttfs/wqy-microhei.ttc',size)) if lang=='ko' else font
    panel(keys,(31,17,529,63),10,(4,6,12))
    lens=ImageDraw.Draw(keys); lens.ellipse((494,28,512,46),outline=SOFT,width=4); lens.line((509,43,520,54),fill=SOFT,width=5)
    for i,(path,char) in enumerate(zip(board['key_grid_imgs'],board['key_grid_chars'],strict=True)):
        name=os.path.basename(path)[:-4]; col,row=i%board['key_grid_cols'],i//board['key_grid_cols']
        special=name.split('_')[-1] in('delall','del','space')
        # 44 px faces placed so that the 54 px highlight covers them whole
        x,y=36+col*50,87+row*50; panel(keys,(x,y,x+43,y+43),7,KEYCAP,(128,142,190))
        on=canvas(name); panel(on,(0,0,53,53),9,YELLOW,WHITE)
        if special: stamp(keys,(x,y),glyph(name),WHITE); stamp(on,(5,5),glyph(name),BG)
        elif char: text(keys,(x+22,y+23),char,key_font(30)); text(on,(27,28),char,key_font(38),BG)
        if load(name,S).mode=='RGB':   # no transparency in this one: its corners take the colour of the key under it
            flat=Image.new('RGBA',on.size,KEYCAP+(255,)); flat.alpha_composite(on); on=flat.convert('RGB')
        save(name,on)
    panel(keys,(33,288,525,326),9,KEYCAP,(128,142,190)); text(keys,(279,308),say('BUSCAR'),font(24)); save('search_bg',keys)
    enter=canvas('char_select_enter'); panel(enter,(3,0,495,38),9,YELLOW,WHITE); text(enter,(249,20),say('BUSCAR'),font(26),BG); save('char_select_enter',enter)

    save('font_3d',canvas('font_3d'))   # favourites already show the star
    j=json.load(open(S+'/info.json')); f=j['graphics']['fonts']
    def paint(k,rgb,**kw): f[k].update(r=rgb[0],g=rgb[1],b=rgb[2],**kw)
    # build.py measures the titles with OpenSans-Semibold 25. OpenSans has no Chinese or Korean: those names keep the factory font
    row={'path':'res/ttfs/OpenSans-Semibold.ttf','size':25} if lang in('en','sp') else {}
    paint('name_select',BG,**row); paint('name_unselect',SOFT,**row)
    paint('id_select',(70,50,0),path='res/ttfs/OpenSans-Semibold.ttf',size=19); paint('id_unselect',(150,166,205),path='res/ttfs/OpenSans-Semibold.ttf',size=19)
    paint('search_char',WHITE)
    json.dump(j,open(OUT+'/info.json','w'),indent=2)   # last: build.py refuses a folder without it

for lang in build.LANGS: make(lang)
