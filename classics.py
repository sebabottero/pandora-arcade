"""The six category buttons: five lists of 80s/90s classics and "Otros" (docs/decisions/003-classic-categories.md).

A list is (game_type, extra_info, {catalog id: name}). The console shows a button by one of the two: Deportes by
extra_info 3, the others by game_type."""
OTHERS=5   # game_type of "Otros": every game in no list, and Deportes too, as no sixth game_type is in use
LISTS={
    'Deportes':(5,3,{
        2099:'Out Run',2327:'Super Hang-On',1889:'Pole Position',2297:'Rally-X',4214:'Excitebike',1328:'Track & Field',
        3812:'Double Dribble',2018:'Blades of Steel',2533:'Tecmo Bowl',3756:'Punch-Out!!',2010:'NBA Jam',
        1342:'Windjammers',1320:'Neo Turf Masters',1295:'Super Sidekicks'}),
    'Peleas':(1,0,{
        392:'Final Fight',611:'Golden Axe',483:'Altered Beast',454:'Shinobi',685:'Rastan',536:'Renegade',
        460:'Double Dragon II: The Revenge',381:'Cadillacs and Dinosaurs',391:'The Punisher',395:'Captain Commando',
        396:'The King of Dragons',393:'Knights of the Round',499:'Teenage Mutant Hero Turtles: Turtles in Time',
        457:'X-Men',7869:'Sunset Riders',139:'Street Fighter II: The World Warrior',
        140:"Street Fighter II': Champion Edition",141:"Street Fighter II': Hyper Fighting",
        137:'Super Street Fighter II Turbo',22315:'Street Fighter Alpha 3',188:'Mortal Kombat',
        11864:'Mortal Kombat II',171:'Fatal Fury Special',159:'Samurai Shodown II',
        4:"The King of Fighters '98 - The Slugfest",11441:'Tekken 3',42:'Double Dragon',
        129:'Street Fighter III 3rd Strike: Fight for the Future',136:'Super Street Fighter II: The New Challengers',
        610:'The Simpsons'}),
    'Arcade 80s':(2,0,{
        1537:'Ms. Pac-Man',1731:'Donkey Kong',1733:'Donkey Kong Junior',1732:'Donkey Kong 3',2488:'Frogger',
        1543:'Dig Dug',1546:'Mappy',1540:'Pengo',2291:'Q*bert',1542:'Centipede',1531:'Burger Time',1545:'Lady Bug',
        1603:'Mr. Do!',1485:'Arkanoid',1532:'Bomb Jack',1285:'Paperboy',2485:'Kung-Fu Master',1457:'Pang',
        1456:'Super Pang',1514:'Bubble Bobble',1491:'Rainbow Islands',1510:'Snow Bros. - Nick & Tom',1520:'Tumble Pop',
        1428:'Tetris',1442:'Puzzle Bobble',1847:'Columns',1553:'Pac-Man',1552:'Super Pac-Man',1655:'Mario Bros',
        542:'Wonder Boy',543:'Wonder Boy: Monster Land',544:'Wonder Boy III - Monster Lair',601:'Wonder Boy [wboy2]',
        602:'Wonder Boy Deluxe'}),
    'Naves':(3,0,{
        3048:'Space Invaders',2651:'Galaga',1440:"Galaga '88",787:'1941: Counter Attack',788:'1942',
        789:'1943: The Battle of Midway',2144:'Commando',3130:'Gradius',721:'R-Type',853:'Xevious',775:'Raiden',
        816:'Twin Cobra',622:'Moon Patrol',2742:'Contra',558:'Super Contra',2484:"Ghosts'n Goblins",
        412:"Ghouls'n Ghosts",356:'Metal Slug+',358:'Metal Slug 2+',360:'Metal Slug X+',362:'Metal Slug 3+',
        364:'Metal Slug 4+ Plus',366:'Metal Slug 5+ Plus',368:'Metal Slug 6+ Plus'}),
    'Consola':(4,0,{
        28892:'Super Mario Advance 2: Super Mario World',4893:'Castlevania',2681:"Castlevania III - Dracula's Curse",
        2852:'Mega Man 2',2853:'Mega Man 3',3056:'DuckTales',3040:"Disney's Chip 'n Dale Rescue Rangers",
        3394:'Teenage Mutant Ninja Turtles',2036:'Battletoads',3135:'Bomberman',2637:'Duck Hunt',5118:'Ice climber',
        2944:'Balloon Fight',5596:'Kid Icarus',3053:'BattleCity',28898:'Super Mario Bros. 2',
        28895:'Super Mario Bros. 3',4068:'The Simpsons - Bart vs. the World'}),
}
def apply(catalog):
    """A copy of the catalog with each game's button. It stops if a listed game is not there to be shown."""
    shown={r['id'] for r in catalog if r['keep']}
    gone=[f'{i} {name}' for *_,games in LISTS.values() for i,name in games.items() if i not in shown]
    if gone: raise ValueError(f"faltan en el catálogo, u ocultos, juegos de las listas: {', '.join(gone)}")
    button={i:(cat,extra) for cat,extra,games in LISTS.values() for i in games}
    return [dict(r,cat=cat,extra=extra) for r in catalog for cat,extra in[button.get(r['id'],(OTHERS,0))]]
