"""One row per game: the rows catalog.py hides as repeats (docs/decisions/004-repeats-and-categories.md).

A row is (catalog id, factory set name): catalog.py stops if the two do not match. Every pair was chosen by hand or
checked against the ROM content: no title rule runs here."""
# hidden row -> the row that stays. Written below as the kept row and the rows it hides.
HIDE={hidden:kept for kept,copies in (
    ((4,'kof98eck'),((2,'kof98n'),(3,'kof98com'),(33,'kof98m'),(34,'kof98ul'),(225,'kof98sr'),(226,'kof98c'),   # The King of Fighters '98 - The Slugfest
        (261,'kof98r'),(262,'kof98pw'),(263,'kof98ur'),(264,'kof98chris'),(265,'kof98cn'),(266,'kof98cosmic'),
        (268,'kof98lv'),(269,'kof98nc'),(270,'kof98pc'),(271,'kof98baoz'),(272,'kof98f8'),(273,'kof98lkr'),
        (274,'kof98gh'),(275,'kof98fh'),)),
    ((7,'kof01'),((228,'cthd2003'),(286,'kof2k1js'),(287,'kof2k1rpf'),(289,'kof2001st'),(290,'kof2001x'),   # The King of Fighters 2001
        (291,'kof2k1plus'),(292,'kof2001psx'),(293,'kof2k1blue'),)),
    ((8,'kof02'),((10,'kf2k5uni'),(294,'kof2k2u'),(295,'kof2k2js'),(296,'kof2k2lkr'),(297,'kof2k2fl'),   # The King of Fighters 2002
        (298,'kof2k2no'),)),
    ((9,'kof2003'),((299,'kof03evo'),)),   # The King of Fighters 2003
    ((31,'kof96'),((3724,'1965'),)),   # The King of Fighters '96
    ((35,'kof99h'),((36,'kof99combo'),(277,'kof99uplus'),(278,'kof99dc'),(279,'kof99evo'),(281,'kof99r'),)),   # The King of Fighters '99 - Millennium Battle
    ((42,'doubledp'),((311,'doubledq'),)),   # Double Dragon (Neo Geo)
    ((46,'lastblad'),((332,'lastbaldb2'),)),   # The Last Blade
    ((115,'yiear'),((3721,'878'),)),   # Yie Ar Kung-Fu
    ((156,'breakers'),((313,'breakreb'),)),   # Breakers
    ((169,'rbffspec'),((315,'rbffspfc'),)),   # Real Bout Fatal Fury Special
    ((171,'fatfursp'),((312,'fatfurbs'),(4270,'1864'),)),   # Fatal Fury Special
    ((182,'wh1h'),((321,'wh1boss'),)),   # World Heroes
    ((183,'wh2'),((322,'wh2boss'),)),   # World Heroes 2
    ((184,'wh2jh'),((323,'wh2jboss'),)),   # World Heroes 2 Jet
    ((185,'whp'),((324,'whpboss'),)),   # World Heroes Perfect
    ((366,'mslug5pl'),((365,'mslug5nd'),)),   # Metal Slug 5+ Plus
    ((381,'dino'),((7876,'dinop4'),)),   # Cadillacs and Dinosaurs
    ((388,'wof'),((7907,'wofp4'),)),   # Warriors of Fate
    ((393,'knights'),((7914,'knightsp4'),)),   # Knights of the Round
    ((395,'captcomm'),((7911,'captcommp4'),)),   # Captain Commando
    ((396,'kod'),((7912,'kodp4'),)),   # The King of Dragons
    ((414,'batcir'),((7917,'batcirp4'),)),   # Battle Circuit
    ((415,'ddtodu'),((7918,'ddtodup4'),)),   # Dungeons & Dragons: Tower of Doom
    ((417,'avsp'),((7921,'avspp4'),)),   # Alien vs. Predator
    ((424,'hook'),((7913,'hookp4'),)),   # Hook
    ((432,'silentd'),((7922,'silentdp4'),)),   # Silent Dragon
    ((434,'robocop'),((3290,'fc_500_232'),)),   # Robocop
    ((442,'pow'),((3078,'fc_1033'),(5061,'540'),)),   # P.O.W. - Prisoners of War
    ((444,'baddudes'),((2843,'fc_0681'),)),   # Bad Dudes vs. Dragonninja
    ((455,'hharry'),((4293,'1000'),)),   # Hammerin' Harry
    ((459,'ddragon'),((3031,'fc_0957'),)),   # Double Dragon
    ((460,'ddragon2'),((3032,'fc_0958'),(3412,'fc_500_146'),)),   # Double Dragon II: The Revenge
    ((461,'ddragon3'),((3033,'fc_0959'),(3413,'fc_500_342'),)),   # Double Dragon 3: The Rosetta Stone
    ((501,'aliensyn'),((3123,'fc_1142'),)),   # Alien Syndrome
    ((506,'cabal'),((3630,'883'),)),   # Cabal
    ((507,'captaven'),((3514,'fc_350_0023'),(3798,'1626'),)),   # Captain America and The Avengers
    ((522,'toki'),((5175,'11'),(7846,'691'),)),   # Toki
    ((523,'trojan'),((4914,'fc_350_0563'),(5187,'351'),)),   # Trojan
    ((530,'gberet'),((5045,'532'),)),   # Green Beret
    ((536,'renegade'),((2971,'fc_0852'),)),   # Renegade
    ((542,'wboy'),((601,'wboy2'),(602,'wbdeluxe'),)),   # Wonder Boy
    ((549,'gwar'),((3542,'fc_350_0052'),(4807,'fc_350_0391'),(4809,'fc_350_0393'),)),   # Guerrilla War
    ((550,'hbarrel'),((2934,'fc_0807'),(5672,'627'),)),   # Heavy Barrel
    ((551,'jackal'),((3209,'fc_500_073'),(4714,'fc_350_0248'),)),   # Jackal
    ((557,'contra'),((2742,'fc_0536'),(4747,'fc_350_0286'),)),   # Contra
    ((558,'scontra'),((3282,'fc_500_356'),(4725,'fc_350_0259'),)),   # Super Contra
    ((564,'arabian'),((2596,'fc_0333'),)),   # Arabian
    ((571,'rallybik'),((4213,'849'),)),   # Rally Bike
    ((585,'karatblz'),((7916,'karatblzup4'),)),   # Karate Blazers
    ((588,'ddsom'),((7919,'ddsomup4'),)),   # Dungeons & Dragons: Shadow over Mystara
    ((589,'roadf'),((2860,'fc_0713'),(3226,'fc_500_353'),(4190,'93'),(4192,'459'),(4657,'fc_350_0188'),)),   # Road Fighter
    ((593,'ikki'),((2975,'fc_0858'),)),   # Ikki
    ((608,'athena'),((3115,'fc_1125'),)),   # Athena
    ((613,'shadowld'),((3119,'fc_1131'),)),   # Shadowland
    ((618,'lkage'),((3125,'fc_1154'),(5033,'286'),)),   # The Legend of Kage
    ((635,'spelunkr'),((2660,'fc_0422'),(4822,'fc_350_0411'),)),   # Spelunker
    ((650,'karnov'),((2802,'fc_0630'),)),   # Karnov
    ((659,'xybots'),((4042,'1767'),)),   # Xybots
    ((661,'victroad'),((3374,'fc_500_094'),(3642,'1196'),)),   # Victory Road
    ((665,'citycon'),((2931,'fc_0803'),)),   # City Connection
    ((675,'seganinj'),((3517,'fc_350_0026'),)),   # Sega Ninja
    ((699,'pacland'),((2626,'fc_0372'),(4812,'fc_350_0398'),)),   # Pac-Land
    ((703,'drgnbstr'),((3073,'fc_1024'),(3457,'fc_500_071'),)),   # Dragon Buster
    ((736,'airwolf'),((2808,'fc_0636'),)),   # Airwolf
    ((738,'chukatai'),((3481,'fc_500_268'),)),   # Chuka Taisen
    ((739,'insectx'),((2997,'fc_0907'),)),   # Insector X
    ((740,'parodius'),((2521,'fc_0215'),(4629,'fc_350_0156'),(4630,'fc_350_0157'),)),   # Parodius Da!: Shinwa kara Owarai e
    ((743,'silkworm'),((3604,'1636'),(5666,'55'),)),   # Silk Worm
    ((788,'1942a'),((2508,'fc_0197'),(5674,'1'),)),   # 1942
    ((789,'1943u'),((2509,'fc_0198'),(3163,'fc_500_135'),(3494,'fc_350_0003'),)),   # 1943: The Battle of Midway
    ((816,'twincobr'),((3653,'1571'),)),   # Twin Cobra
    ((849,'exedexes'),((3045,'fc_0982'),)),   # Exed Exes
    ((853,'xevious'),((3065,'fc_1012'),)),   # Xevious
    ((863,'tndrcade'),((3818,'1481'),)),   # Thundercade
    ((864,'aso'),((2511,'fc_0200'),(3170,'fc_500_220'),)),   # ASO - Armored Scrum Object
    ((868,'terracre'),((3011,'fc_0931'),)),   # Terra Cresta
    ((872,'gyrodine'),((3144,'fc_1195'),)),   # Gyrodine
    ((876,'argusg'),((2540,'fc_0244'),)),   # Argus
    ((905,'bucky'),((3082,'fc_1038'),(3558,'fc_350_0070'),(5111,'216'),)),   # Bucky O'Hare
    ((919,'sharrier'),((3046,'fc_0983'),)),   # Space Harrier
    ((956,'starforc'),((3107,'fc_1114'),(5681,'368'),)),   # Star Force
    ((960,'chopliftbl'),((2611,'fc_0355'),)),   # Choplifter
    ((962,'formatz'),((2582,'fc_0311'),)),   # Formation Z
    ((986,'exerion'),((2745,'fc_0539'),)),   # Exerion
    ((988,'rthunder'),((2823,'fc_0658'),)),   # Rolling Thunder
    ((996,'seicross'),((2933,'fc_0806'),)),   # Seicross
    ((998,'salamand'),((3000,'fc_0913'),(4639,'fc_350_0167'),)),   # Salamander
    ((999,'elevator'),((2666,'fc_0430'),)),   # Elevator Action
    ((1011,'fcombat'),((3255,'fc_500_062'),(3400,'fc_500_169'),)),   # Field Combat
    ((1018,'skykid'),((3662,'1027'),)),   # Sky Kid
    ((1127,'armwar'),((7920,'armwarr1p4'),)),   # Armored Warriors
    ((1285,'paperboy'),((3042,'fc_0974'),)),   # Paperboy
    ((1327,'sidepckt'),((2736,'fc_0527'),)),   # Side Pocket
    ((1328,'trackfld'),((2597,'fc_0334'),(4867,'fc_350_0489'),(4868,'fc_350_0490'),)),   # Track & Field
    ((1332,'brubber'),((2932,'fc_0804'),)),   # Burnin' Rubber
    ((1334,'ldrun'),((3060,'fc_1000'),(5050,'338'),(5064,'375'),)),   # Lode Runner
    ((1338,'spdodgeb'),((2963,'fc_0843'),(3383,'fc_500_151'),(4668,'fc_350_0199'),(5462,'475'),)),   # Super Dodge Ball
    ((1361,'hyperspt'),((2610,'fc_0354'),)),   # Hyper Sports
    ((1428,'atetris'),((2679,'fc_0452'),(3245,'fc_500_233'),(4924,'fc_350_0573'),)),   # Tetris
    ((1433,'puyo'),((2898,'fc_0766'),)),   # Puyo Puyo
    ((1437,'tnzs'),((4019,'1597'),)),   # The NewZealand Story
    ((1442,'pbobblen'),((5069,'435'),)),   # Puzzle Bobble
    ((1485,'arkanoid'),((2638,'fc_0389'),(4100,'284'),(4604,'fc_350_0126'),(4911,'fc_350_0558'),(5409,'327'),)),   # Arkanoid
    ((1491,'rbisland'),((3198,'fc_500_190'),)),   # Rainbow Islands
    ((1510,'snowbros'),((3114,'fc_1123'),(4739,'fc_350_0274'),)),   # Snow Bros. - Nick & Tom
    ((1525,'dondokod'),((2708,'fc_0492'),(3575,'fc_350_0087'),(4877,'fc_350_0500'),)),   # Don Doko Don
    ((1530,'rodland'),((3121,'fc_1133'),)),   # Rod-Land
    ((1531,'btime'),((2728,'fc_0518'),)),   # Burger Time
    ((1537,'mspacman'),((4179,'1117'),(4813,'fc_350_0399'),)),   # Ms. Pac-Man
    ((1543,'digdug'),((2636,'fc_0386'),(5077,'337'),)),   # Dig Dug
    ((1546,'mappy'),((2870,'fc_0726'),(4673,'fc_350_0204'),(5067,'483'),(5117,'302'),)),   # Mappy
    ((1547,'milliped'),((2996,'fc_0906'),(5715,'396'),)),   # Millipede
    ((1553,'pacman'),((2625,'fc_0371'),(3545,'fc_350_0055'),)),   # Pac-Man
    ((1557,'popeye'),((4844,'fc_350_0440'),)),   # Popeye
    ((1558,'sonson'),((3097,'fc_1079'),)),   # Son Son
    ((1640,'pacmania'),((3970,'1519'),)),   # Pac-Mania
    ((1659,'travrusa'),((2694,'fc_0472'),)),   # Traverse USA
    ((1675,'ssprint'),((2599,'fc_0336'),)),   # Super Sprint
    ((1722,'lemmings'),((4166,'1529'),)),   # Lemmings
    ((1731,'dkong'),((2260,'desterth'),)),   # Donkey Kong
    ((1769,'arknoid2'),((2639,'fc_0390'),)),   # Arkanoid - Revenge of DOH
    ((1831,'pooyan'),((3151,'fc_1223'),(3509,'fc_350_0018'),(5668,'24'),)),   # Pooyan
    ((1846,'puzznic'),((2828,'fc_0665'),)),   # Puzznic
    ((1901,'todruaga'),((2677,'fc_0449'),)),   # The Tower of Druaga
    ((1915,'rampart'),((2832,'fc_0669'),)),   # Rampart
    ((1942,'shanghai'),((4340,'730'),)),   # Shanghai
    ((1943,'shangha2'),((3003,'fc_0921'),(3404,'fc_500_302'),)),   # Shanghai II
    ((1950,'palamed'),((3071,'fc_1021'),)),   # Palamedes
    ((1956,'wits'),((3088,'fc_1047'),)),   # Wit's
    ((1959,'chaknpop'),((3147,'fc_1201'),)),   # Chack'n Pop
    ((1960,'plotting'),((2952,'fc_0829'),(4085,'371'),(5418,'594'),)),   # Plotting
    ((1975,'fitegolf'),((5519,'1225'),)),   # Lee Trevino's Fighting Golf
    ((1982,'fshark'),((3505,'fc_350_0014'),(3506,'fc_350_0015'),(3932,'1923'),(4850,'fc_350_0451'),)),   # Flying Shark
    ((1988,'galaxiaj'),((1439,'zerotime'),)),   # Galaxian
    ((1991,'galivan'),((3129,'fc_1168'),)),   # Cosmo Police Galivan
    ((2018,'bladestl'),((3814,'1796'),)),   # Blades of Steel
    ((2072,'mp_sonic'),((5011,'fc_350_0786'),)),   # Sonic The Hedgehog
    ((2090,'strahl'),((5563,'491'),)),   # Koutetsu Yousai
    ((2095,'thunderl'),((2765,'fc_0567'),)),   # Thunder & Lightning
    ((2116,'ikari3'),((2923,'fc_0795'),(3375,'fc_500_054'),)),   # Ikari III - The Rescue
    ((2127,'cobracom'),((3118,'fc_1130'),)),   # Cobra-Command
    ((2144,'commando'),((3139,'fc_1187'),(3475,'fc_500_041'),(4602,'fc_350_0124'),)),   # Commando
    ((2189,'baluba'),((2715,'fc_0500'),)),   # Baluba-louk no Densetsu
    ((2209,'brkthru'),((4224,'1752'),)),   # Break Thru
    ((2214,'bwing'),((2513,'fc_0202'),)),   # B-Wings
    ((2224,'chasehq'),((2531,'fc_0235'),)),   # Chase H.Q.
    ((2291,'qbert'),((7847,'693'),)),   # Q*bert
    ((2312,'roadblst'),((3917,'1523'),)),   # Road Blasters
    ((2313,'roadrunn'),((4211,'1194'),)),   # Road Runner
    ((2314,'robocp2j'),((2755,'fc_0555'),)),   # Robocop 2
    ((2340,'solomon'),((3043,'fc_0980'),)),   # Solomon's Key
    ((2397,'tigerh'),((2735,'fc_0526'),)),   # Tiger-Heli
    ((2414,'trog'),((4138,'1233'),)),   # Trog
    ((2439,'wfortune'),((4116,'1164'),)),   # Wheel Of Fortune
    ((2453,'xenophob'),((4438,'998'),)),   # Xenophobe
    ((2460,'yard'),((2506,'fc_0195'),)),   # 10 Yard Fight
    ((2478,'pkunwar'),((2942,'fc_0818'),)),   # Penguin-Kun Wars
    ((2484,'gngt'),((2905,'fc_0773'),)),   # Ghosts'n Goblins
    ((2485,'kungfum'),((2621,'fc_0367'),(4601,'fc_350_0122'),)),   # Kung-Fu Master
    ((2497,'bouldash'),((3077,'fc_1030'),)),   # Boulder Dash
    ((2507,'fc_0196'),((3167,'fc_500_294'),)),   # '89 Dennou Kyuusei Uranai
    ((2514,'fc_0207'),((5568,'10'),)),   # FC Genjin - Freakthoropus Computerus
    ((2524,'fc_0227'),((5094,'14'),(5201,'15'),)),   # SD Hero Soukessen - Taose! Aku no Gundan
    ((2534,'fc_0238'),((5466,'480'),)),   # Tecmo World Cup Soccer
    ((2546,'fc_0250'),((3180,'fc_500_093'),(4959,'fc_350_0672'),)),   # Elnark no Zaihou
    ((2547,'fc_0252'),((4078,'478'),)),   # Nuts & Milk
    ((2548,'fc_0253'),((3181,'fc_500_392'),)),   # Ai Sensei no Oshiete - Watashi no Hoshi
    ((2556,'fc_0262'),((4880,'fc_350_0504'),)),   # Baltron
    ((2568,'fc_0291'),((4940,'fc_350_0625'),)),   # Dynamite Bowl
    ((2570,'fc_0293'),((3538,'fc_350_0048'),)),   # Hokuto no Ken 2
    ((2578,'fc_0304'),((4838,'fc_350_0434'),)),   # Pizza Pop!
    ((2587,'fc_0319'),((4760,'fc_350_0302'),(4761,'fc_350_0303'),(4890,'fc_350_0527'),(5189,'310'),)),   # Demon Sword - Release the Power
    ((2591,'fc_0323'),((7735,'554'),)),   # Bokosuka Wars
    ((2598,'fc_0335'),((3200,'fc_500_107'),)),   # Bio Miracle Bokutte Upa
    ((2602,'fc_0339'),((5001,'fc_350_0755'),)),   # Super Rugby
    ((2606,'fc_0348'),((5004,'fc_350_0765'),(5711,'586'),)),   # Super Xevious - Gump no Nazo
    ((2609,'fc_0353'),((5003,'fc_350_0763'),)),   # Super Dyna
    ((2612,'fc_0356'),((4988,'fc_350_0726'),(4989,'fc_350_0730'),)),   # Kung-Fu Heroes
    ((2619,'fc_0365'),((4986,'fc_350_0723'),(5686,'575'),)),   # Choujikuu Yousai - Macross
    ((2620,'fc_0366'),((5010,'fc_350_0785'),)),   # Over Horizon
    ((2623,'fc_0369'),((4908,'fc_350_0551'),(4909,'fc_350_0552'),)),   # Jackie Chan's Action Kung-Fu
    ((2624,'fc_0370'),((3207,'fc_500_278'),(4833,'fc_350_0428'),)),   # City Adventure Touch - Mystery of Triangle
    ((2640,'fc_0391'),((4855,'fc_350_0458'),)),   # Ganbare Goemon 2
    ((2641,'fc_0392'),((4853,'fc_350_0456'),(4854,'fc_350_0457'),(4856,'fc_350_0459'),)),   # Ganbare Goemon! - Karakuri Douchuu
    ((2647,'fc_0403'),((3222,'fc_500_181'),(4841,'fc_350_0437'),)),   # Daiku no Gen-san 2 - Akage no Dan no Gyakushuu
    ((2651,'fc_0407'),((5694,'225'),)),   # Galaga
    ((2652,'fc_0408'),((4859,'fc_350_0464'),)),   # Tsuppari Oozumou
    ((2656,'fc_0414'),((3340,'fc_500_105'),)),   # Eggerland - Meikyuu no Fukkatsu
    ((2657,'fc_0416'),((3212,'fc_500_082'),)),   # Derby Stallion - Zenkoku Ban
    ((2661,'fc_0423'),((4823,'fc_350_0412'),)),   # Spelunker II - Yuusha e no Chousen
    ((2664,'fc_0426'),((4881,'fc_350_0506'),(4882,'fc_350_0507'),(5688,'270'),)),   # Crisis Force
    ((2681,'fc_0455'),((3246,'fc_500_124'),(4898,'fc_350_0539'),(4899,'fc_350_0540'),(4900,'fc_350_0542'),)),   # Castlevania III - Dracula's Curse
    ((2682,'fc_0456'),((3249,'fc_500_045'),(4902,'fc_350_0544'),)),   # Akumajou Special - Boku Dracula-kun
    ((2692,'fc_0470'),((4800,'fc_350_0383'),)),   # Thexder
    ((2695,'fc_0473'),((4950,'fc_350_0647'),)),   # Crazy Climber
    ((2696,'fc_0474'),((4954,'fc_350_0663'),)),   # Urusei Yatsura - Lum no Wedding Bell
    ((2701,'fc_0484'),((5559,'100'),)),   # Hudson's Adventure Island
    ((2702,'fc_0485'),((5051,'101'),)),   # Adventure Island II
    ((2703,'fc_0486'),((4636,'fc_350_0164'),)),   # Adventure Island 3
    ((2704,'fc_0487'),((5032,'103'),)),   # Takahashi Meijin no Bouken-jima IV
    ((2707,'fc_0491'),((3758,'956'),)),   # Gojira
    ((2709,'fc_0493'),((4878,'fc_350_0501'),)),   # Don Doko Don 2
    ((2717,'fc_0506'),((4770,'fc_350_0327'),)),   # Championship Bowling
    ((2719,'fc_0509'),((3270,'fc_500_031'),)),   # Gegege no Kitarou - Youkai Daimakyou
    ((2720,'fc_0510'),((4745,'fc_350_0284'),)),   # Splatterhouse - Wanpaku Graffiti
    ((2749,'fc_0547'),((5181,'390'),)),   # Robocco Wars
    ((2761,'fc_0562'),((3546,'fc_350_0056'),)),   # Mr. Gimmick
    ((2762,'fc_0563'),((3294,'fc_500_416'),)),   # Garfield no Isshukan
    ((2774,'fc_0583'),((5102,'83'),)),   # Kamen no Ninja - Akakage
    ((2776,'fc_0585'),((3534,'fc_350_0044'),)),   # Sword Master
    ((2780,'fc_0594'),((5092,'561'),)),   # Urban Champion
    ((2782,'fc_0596'),((5013,'fc_350_0791'),)),   # Jumpin' Kid - Jack to Mame no Ki Monogatari
    ((2789,'fc_0607'),((5192,'207'),)),   # Castlequest
    ((2792,'fc_0614'),((4015,'1570'),)),   # Kyuukyoku Stadium 3
    ((2794,'fc_0616'),((3862,'1569'),)),   # Kyuukyoku Harikiri
    ((2805,'fc_0633'),((5156,'515'),)),   # Konami Wai Wai World
    ((2813,'fc_0641'),((3597,'fc_350_0111'),)),   # Kyouryuu Sentai Zyuranger
    ((2814,'fc_0642'),((3318,'fc_500_004'),)),   # Mighty Final Fight
    ((2816,'fc_0648'),((4746,'fc_350_0285'),)),   # Sakigake!! Otoko Juku - Shippuu Ichi Gou Sei
    ((2825,'fc_0661'),((3504,'fc_350_0013'),)),   # Power Blazer
    ((2830,'fc_0667'),((3324,'fc_500_225'),(5685,'464'),)),   # Summer Carnival '92 - Recca
    ((2834,'fc_0672'),((3325,'fc_500_025'),(5708,'675'),(5714,'674'),)),   # Dragon Spirit - The New Legend
    ((2837,'fc_0675'),((3328,'fc_500_048'),)),   # Advanced Dungeons & Dragons - Dragons of Flame
    ((2841,'fc_0679'),((3257,'fc_500_065'),(4836,'fc_350_0432'),)),   # Dragon Scroll - Yomigaerishi Maryuu
    ((2846,'fc_0689'),((3338,'fc_500_276'),)),   # Dragon Power
    ((2855,'fc_0698'),((5086,'442'),)),   # Mega Man 5
    ((2864,'fc_0719'),((4752,'fc_350_0294'),)),   # Donald Land
    ((2865,'fc_0721'),((3263,'fc_500_139'),(5053,'291'),)),   # Cat Ninden Teyandee
    ((2866,'fc_0722'),((5185,'432'),)),   # Tom & Jerry
    ((2875,'fc_0731'),((3279,'fc_500_260'),)),   # America Oudan Ultra Quiz - Shijou Saidai no Tatakai
    ((2883,'fc_0741'),((5150,'407'),)),   # Yume Penguin Monogatari
    ((2893,'fc_0760'),((4074,'341'),)),   # Moai-kun
    ((2894,'fc_0761'),((4608,'fc_350_0130'),)),   # The Flintstones - The Rescue of Dino & Hoppy
    ((2929,'fc_0801'),((5411,'436'),)),   # Bubble Bobble - Part 2
    ((2943,'fc_0819'),((5096,'71'),)),   # Binary Land
    ((2944,'fc_0820'),((1754,'balonfgt'),)),   # Balloon Fight
    ((2946,'fc_0822'),((5107,'110'),)),   # Front Line
    ((2964,'fc_0844'),((3384,'fc_500_203'),(5082,'474'),)),   # Nintendo World Cup
    ((2966,'fc_0846'),((3386,'fc_500_213'),(5456,'471'),)),   # Nekketsu! Street Basket - Ganbare Dunk Heroes
    ((2967,'fc_0848'),((5463,'467'),)),   # Ike Ike! Nekketsu Hockey-bu - Subette Koronde Dairantou
    ((2969,'fc_0850'),((5040,'469'),)),   # Downtown - Nekketsu Monogatari
    ((2970,'fc_0851'),((5458,'465'),)),   # Crash 'n The Boys - Street Challenge
    ((2972,'fc_0853'),((5457,'472'),)),   # Kunio-kun no Nekketsu Soccer League
    ((2977,'fc_0861'),((5115,'289'),)),   # Ninja-kun - Ashura no Shou
    ((2979,'fc_0863'),((3586,'fc_350_0099'),)),   # Ninja Gaiden
    ((2980,'fc_0864'),((3392,'fc_500_084'),(3588,'fc_350_0101'),(5056,'296'),)),   # Ninja Gaiden II
    ((2981,'fc_0865'),((3393,'fc_500_321'),(3589,'fc_350_0102'),(3590,'fc_350_0103'),(5058,'297'),)),   # Ninja Gaiden III
    ((2983,'fc_0867'),((3583,'fc_350_0096'),(5038,'294'),(5039,'292'),)),   # Teenage Mutant Ninja Turtles III - The Manhattan Project
    ((2984,'fc_0868'),((4755,'fc_350_0297'),(4756,'fc_350_0298'),)),   # Ninja Crusaders
    ((2994,'fc_0903'),((5035,'46'),(5063,'47'),)),   # Mitsume ga Tooru
    ((3002,'fc_0918'),((4920,'fc_350_0569'),)),   # Tetris 2
    ((3004,'fc_0922'),((3405,'fc_500_160'),)),   # Erika to Satoru no Yume Bouken
    ((3014,'fc_0934'),((4502,'191'),)),   # Saint Seiya - Ougon Densetsu Kanketsu Hen
    ((3017,'fc_0937'),((3554,'fc_350_0065'),)),   # Holy Diver
    ((3035,'fc_0961'),((5692,'139'),)),   # Twin Eagle
    ((3036,'fc_0964'),((4810,'fc_350_0394'),)),   # Gorby no Pipeline Daisakusen
    ((3038,'fc_0968'),((5119,'406'),)),   # Pajama Hero - Nemo
    ((3040,'fc_0972'),((5036,'398'),)),   # Disney's Chip 'n Dale Rescue Rangers
    ((3041,'fc_0973'),((5048,'399'),)),   # Disney's Chip 'n Dale Rescue Rangers 2
    ((3053,'fc_0991'),((467,'btlecity'),(3557,'fc_350_0068'),(4731,'fc_350_0266'),(5655,'202'),(5657,'203'),   # BattleCity
        (5676,'200'),(5680,'204'),)),
    ((3056,'fc_0994'),((3549,'fc_350_0059'),)),   # DuckTales
    ((3061,'fc_1001'),((5106,'374'),)),   # Championship Lode Runner
    ((3068,'fc_1018'),((5706,'612'),)),   # Predator
    ((3069,'fc_1019'),((3169,'fc_500_119'),)),   # Aces - Iron Eagle III
    ((3070,'fc_1020'),((3428,'fc_500_305'),)),   # Zunou Senkan Galg
    ((3072,'fc_1023'),((5146,'518'),)),   # Amagon
    ((3100,'fc_1085'),((3440,'fc_500_409'),)),   # Armadillo
    ((3101,'fc_1089'),((4743,'fc_350_0278'),)),   # Banana Prince
    ((3103,'fc_1094'),((3572,'fc_350_0084'),(5667,'263'),)),   # Disney's The Little Mermaid
    ((3111,'fc_1119'),((4615,'fc_350_0139'),)),   # Star Wars
    ((3113,'fc_1121'),((3446,'fc_500_257'),)),   # Star Wars - The Empire Strikes Back
    ((3130,'fc_1169'),((5687,'246'),)),   # Gradius
    ((3131,'fc_1170'),((5661,'433'),(5691,'245'),)),   # Gradius II
    ((3134,'fc_1181'),((5152,'384'),)),   # Moon Crystal
    ((3135,'fc_1183'),((4659,'fc_350_0190'),(4661,'fc_350_0192'),)),   # Bomberman
    ((3136,'fc_1184'),((5163,'604'),)),   # Bomberman II
    ((3204,'fc_500_150'),((4979,'fc_350_0713'),)),   # Datach Ultraman Kurabu
    ((3213,'fc_500_021'),((5016,'fc_350_0794'),)),   # Derby Stallion
    ((3227,'fc_500_299'),((3560,'fc_350_0072'),)),   # Iron Tank - The Invasion of Normandy
    ((3235,'fc_500_422'),((5043,'521'),)),   # srw2
    ((3260,'fc_500_095'),((4815,'fc_350_0401'),)),   # Columbus
    ((3305,'fc_500_251'),((3525,'fc_350_0034'),(5142,'82'),)),   # Kamen Ninja Hanamaru
    ((3309,'fc_500_240'),((4698,'fc_350_0231'),)),   # Jingke Xin Zhuan
    ((3312,'fc_500_426'),((4610,'fc_350_0132'),)),   # Flying Hero
    ((3319,'fc_500_248'),((5054,'304'),)),   # Final Fight 3
    ((3395,'fc_500_264'),((5057,'293'),(5081,'299'),)),   # Teenage Mutant Ninja Turtles II - The Arcade Game
    ((3411,'fc_500_167'),((3735,'524'),)),   # kinnik
    ((3433,'fc_500_142'),((5155,'336'),)),   # Dig Dug II - Trouble in Paradise
    ((3438,'fc_500_123'),((4711,'fc_350_0245'),)),   # Saiyuuki World
    ((3498,'fc_350_0007'),((4483,'607'),(4492,'1962'),(4499,'394'),(4525,'393'),)),   # fc heavy fighter
    ((3570,'fc_350_0082'),((3571,'fc_350_0083'),(4876,'fc_350_0499'),)),   # Fengshen Bang not meet the e
    ((3615,'1217'),((4719,'fc_350_0253'),)),   # Garry Kitchen's Battletank
    ((3634,'1299'),((4991,'fc_350_0732'),)),   # Zombie Nation
    ((3637,'850'),((3210,'fc_500_205'),(4786,'fc_350_0361'),)),   # After Burner
    ((3640,'1294'),((4617,'fc_350_0141'),)),   # Journey to Silius
    ((3652,'1045'),((5143,'460'),)),   # Taiyou no Yuusha - Fighbird
    ((3654,'838'),((4777,'fc_350_0345'),(4778,'fc_350_0346'),)),   # Stinger
    ((3655,'839'),((5690,'97'),)),   # TwinBee 3 - Poko Poko Daimaou
    ((3686,'934'),((4939,'fc_350_0623'),)),   # Starship Hector
    ((3755,'957'),((4817,'fc_350_0404'),)),   # Godzilla 2 - War of the Monsters
    ((3756,'1404'),((2863,'fc_0718'),)),   # Punch-Out!!
    ((3761,'1338'),((3867,'1537'),)),   # Tsuppari Wars
    ((3790,'765'),((5174,'557'),)),   # Rescue - The Embassy Mission
    ((3796,'1890'),((3283,'fc_500_046'),)),   # Contra Force
    ((3831,'1354'),((4634,'fc_350_0162'),)),   # The Jungle Book
    ((3858,'1833'),((2430,'vsslalom'),)),   # Slalom
    ((3881,'1371'),((4656,'fc_350_0184'),)),   # Vice - Project Doom
    ((3888,'1424'),((4938,'fc_350_0621'),)),   # Rollergames
    ((3985,'1830'),((4942,'fc_350_0635'),)),   # Fester's Quest
    ((4076,'577'),((5220,'496'),(5419,'535'),)),   # Super millionaire
    ((4091,'1903'),((4873,'fc_350_0495'),)),   # Magic gem
    ((4156,'1467'),((3190,'fc_500_288'),)),   # Bakushou!! Jinsei Gekijou 2
    ((4214,'1449'),((1357,'excitebk'),(3365,'fc_500_070'),(4191,'95'),(4202,'96'),)),   # Excitebike
    ((4276,'1849'),((4741,'fc_350_0276'),)),   # Wacky Races
    ((4298,'1455'),((4658,'fc_350_0189'),)),   # Robo Warrior
    ((4308,'1026'),((3500,'fc_350_0009'),)),   # Kid Kool and the Quest for the Seven Wonder Herbs
    ((4326,'1483'),((4675,'fc_350_0207'),)),   # G.I. Joe - The Atlantis Factor
    ((4339,'1204'),((4892,'fc_350_0529'),)),   # Devil Man
    ((4397,'1512'),((4851,'fc_350_0454'),)),   # Smash T.V.
    ((4426,'1639'),((4941,'fc_350_0633'),)),   # Chubby Cherub
    ((4489,'383'),((4579,'401'),)),   # Final Fantasy VII - Zuizhong Huanxiang 7
    ((4498,'381'),((4620,'fc_350_0146'),(4622,'fc_350_0148'),)),   # Zuizhong Huanxiang III
    ((4500,'570'),((4548,'571'),)),   # Du Wang - Moses Wager
    ((4767,'fc_350_0318'),((2973,'fc_0854'),(5055,'65'),)),   # Code Name - Viper
    ((4870,'fc_350_0492'),((4871,'fc_350_0493'),)),   # Isolated Warrior
    ((4875,'fc_350_0497'),((5042,'90'),)),   # Tiny Toon Adventures
    ((4886,'fc_350_0523'),((3596,'fc_350_0110'),)),   # Darkwing Duck
    ((4893,'fc_350_0533'),((3601,'fc_350_0115'),)),   # Castlevania
    ((4896,'fc_350_0536'),((3602,'fc_350_0116'),(4545,'311'),(4997,'fc_350_0747'),)),   # Castlevania II: Simon's Quest
    ((4917,'fc_350_0566'),((4612,'fc_350_0134'),)),   # Astyanax
    ((4929,'fc_350_0600'),((4060,'1430'),)),   # Bases Loaded
    ((4945,'fc_350_0640'),((4946,'fc_350_0641'),)),   # Clash at Demonhead
    ((4957,'fc_350_0670'),((4672,'fc_350_0203'),)),   # Shatterhand
    ((4970,'fc_350_0701'),((2627,'fc_0375'),(4967,'fc_350_0698'),(4968,'fc_350_0699'),(4969,'fc_350_0700'),   # Shadow of the Ninja
        (4971,'fc_350_0702'),(4972,'fc_350_0703'),(5049,'572'),)),
    ((4994,'fc_350_0738'),((5197,'631'),)),   # Panic Restaurant
    ((5118,'105'),((3447,'fc_500_201'),)),   # Ice climber
    ((5176,'425'),((5200,'426'),)),   # Shuihu Zhuan
    ((5186,'499'),((7732,'506'),)),   # Allied death squads
    ((5459,'1024'),((5700,'630'),)),   # Abadox - The Deadly Inner War
    ((5481,'847'),((4781,'fc_350_0356'),)),   # Ice Hockey
    ((5489,'1397'),((4930,'fc_350_0601'),)),   # Bo Jackson Baseball
    ((5517,'1908'),((4749,'fc_350_0288'),(5195,'645'),)),   # Totally Rad
    ((5553,'1277'),((3360,'fc_500_308'),)),   # Famista '89 - Kaimaku Ban!!
    ((5614,'907'),((4965,'fc_350_0683'),)),   # Nangoku Shirei!! - Spy vs Spy
    ((5645,'1069'),((7722,'243'),)),   # Willow
    ((7755,'1111'),((3547,'fc_350_0057'),)),   # Doraemon
    ((7773,'1134'),((7720,'268'),)),   # Legacy of the Wizard
    ((7824,'1377'),((3419,'fc_500_224'),)),   # Tenka no Goikenban - Mito Koumon
    ((7839,'1154'),((4928,'fc_350_0595'),)),   # Pachinko Daisakusen
    ((7851,'kov'),((7926,'kovp4'),)),   # Knights of Valour
    ((7852,'kovpls'),((7927,'kovplsp4'),)),   # KOV 2007
    ((7853,'kovplus'),((7928,'kovplusp4'),)),   # Knights of Valour Plus
    ((7860,'kovshp'),((7931,'kovshp4'),)),   # Knights of Valour Super Heroes Plus
    ((7865,'olds103t'),((7924,'olds103tp4'),)),   # Xiyou Shi E Zhuan Super
    ((7866,'oldsplus'),((7925,'oldsplusp4'),)),   # Oriental Legend 2
    ((28895,'SMB3'),((28890,'Super Mario Advance 4_ Super Mario Bros. 3'),)),   # Super Mario Bros. 3
) for hidden in copies}
# rows the other steps of catalog.py hide by mistake
SHOW=((1988,'galaxiaj'),(459,'ddragon'),(7,'kof01'),(8,'kof02'),
      (7850,'theglad'),(663,'dday'))
STAR={(42,'doubledp'):(459,'ddragon')}   # the favourite mark moves to the game the owner meant
UNSTAR=((5563,'491'),)   # not the game its name says
