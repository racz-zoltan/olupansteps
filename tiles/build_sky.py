#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Az égbolt nézet adatfájlja: csillagok, csillagképek vonalai, a Tejút foltjai és a magyar leírások → lib/egbolt.json

Csillagadatok: d3-celestial 0.7.35 (Olaf Frohn, BSD 3-Clause; npm pack d3-celestial). A leírások saját szövegek.
A népi nevek és mondák forrásai: Magyar Néprajzi Lexikon (Göncölszekér szócikk); Kozma Judit: Magyar és német népi csillagnevek és
csillagképnevek jelentései (Névtani Értesítő 31, 2009); csillagaszat.hu, Magyar népi csillagnevek; Balassa–Ortutay: Hungarian Ethnography and Folklore.
A leírások nem módosíthatók forrás nélkül; ahol nincs megbízható magyar adat, ott nincs népi név.

használat: build_sky.py package/data lib/egbolt.json
"""
import json, sys

# t: mi ez, e: érdekesség, m: monda, f: népi nevek, h: néphagyomány
CON = {
'UMa': dict(n='Nagy Medve', t='Az északi ég legismertebb csillagképe. Hét fényes csillaga a Göncölszekér; a Medve ennél jóval nagyobb. A szekér Magyarországról soha nem nyugszik le.', e='A szekér két hátsó csillagát összekötve és a távolságot ötször felmérve a Sarkcsillaghoz jutsz, vagyis megvan az észak. A rúd középső csillaga, a Mizar mellett jó szemmel egy halvány társ is látszik, az Alcor.', m='A görög mondában Zeusz megszerette Kallisztó nimfát. Héra bosszúból medvévé változtatta, Zeusz pedig az égre emelte, hogy fia, Arkasz a vadászaton meg ne ölje.', f='Göncölszekér, Göncöl szekere, Szent Péter szekere, Illés szekere, Jób szekere, Jancsika szekere, Ökrösszekér, Vezércsillag, Utasok csillaga', h='A mondák szerint a szekér a Tejúton jár, és gyakran szalmát visz. Rúdja azért görbe, mert Szent Péter nekihajtott vele a mennyország kapujának, vagy mert a szekér kikerült valakit, kátyúba szaladt és felborult. A rúd mellett az Alcor a Kisbéres vagy Ostoros: ő hajtja az ökröket. Nagyszalontán úgy tartották, Jób ül rajta, és a csillagokra vigyáz.'),
'UMi': dict(n='Kis Medve', t='Kisebb, halványabb szekér alak. A rúdja végén áll a Sarkcsillag, amely körül az egész ég körbefordulni látszik.', e='A Sarkcsillag magassága fokban megegyezik a földrajzi szélességgel: Magyarországon nagyjából 47 fok, Izlandon 65 fok.', m='Az egyik görög monda szerint ő Arkasz, Kallisztó fia, akit Zeusz az anyja mellé helyezett az égre.', f='Kis Göncöl, Göncöl mása, Kis szekér, Nagyasszony társzekere, Tündérasszony palotája'),
'Cas': dict(n='Kassziopeia', t='Öt fényes csillaga W vagy M betűt formáz, attól függően, hogyan fordult az ég. A Sarkcsillagnak a Göncölszekérrel átellenes oldalán van, itthonról nem nyugszik le.', e='Ha a Göncölszekér alacsonyan van vagy hegy takarja, a Kassziopeia segít megtalálni az északot. 1572-ben itt lángolt fel az a csillag, amelyet Tycho Brahe figyelt meg, és amely fényes nappal is látszott.', m='Etióp királyné volt, aki azzal kérkedett, hogy szebb a tengeri nimfáknál. Poszeidón ezért tengeri szörnyet küldött az országára, a gőgös királyné pedig trónján ülve kering az égen, néha fejjel lefelé.', f='Kútgémcsillag, Szentkút, Boszorkánykút, Kocsma'),
'Cep': dict(n='Cepheusz', t='Házikóra emlékeztető, közepesen halvány csillagkép a Kassziopeia és a Sarkcsillag között.', e='Delta nevű csillaga 5,4 naponként fényesedik fel és halványul el. Az ilyen csillagok, a cefeidák segítségével mérték meg először a szomszédos galaxisok távolságát.', m='Etiópia királya, Kassziopeia férje és Androméda apja, aki a jóslat szerint csak a lánya feláldozásával menthette meg az országát.', f='Részeg ember, Kunyhó', h='A csillagkép a Tejút hajlatánál van. A Szeged környéki és nagyszalontai történet szerint Krisztus és Szent Péter szekere itt került ki egy részeg embert, ezért görbül meg az égi út.'),
'Dra': dict(n='Sárkány', t='Hosszan kanyargó csillagkép a Kis Medve körül. Itthonról egész évben látszik.', e='Az egyik csillaga, a Thuban volt a sarkcsillag nagyjából ötezer éve, amikor az egyiptomi piramisok készültek. A Föld tengelye lassan körbeimbolyog, ezért változik, mi áll az északi sark fölött.', m='Ládón, a százfejű sárkány, aki a Heszperidák aranyalmáit őrizte. Héraklész győzte le.'),
'And': dict(n='Androméda', t='Pegazus nagy négyszögének sarkából induló csillagsor. Ősszel és tél elején látszik a legjobban.', e='Sötét helyen szabad szemmel is látszik benne egy halvány, elmosódott folt: az Androméda-galaxis. Kb. 2,5 millió fényévre van, ez a legtávolabbi dolog, amit a legtöbb ember távcső nélkül láthat.', m='A királylányt sziklához láncolták, hogy anyja kérkedéséért a tengeri szörny áldozata legyen. Perszeusz mentette meg, és feleségül vette.'),
'Per': dict(n='Perszeusz', t='Fényes csillagkép a Tejút sávjában, a Kassziopeia alatt. Ősszel és télen áll magasan.', e='Az Algol nevű csillaga 2 nap és 21 óránként néhány órára láthatóan elhalványul, mert egy halványabb társa elvonul előtte. Innen indulnak ki látszólag az augusztusi hullócsillagok, a Perseidák is.', m='A hős, aki levágta a kígyóhajú Medúza fejét. Az Algol a Medúza szeme; a neve arabul a démon fejét jelenti.'),
'Peg': dict(n='Pegazus', t='Az őszi ég nagy négyszöge. Ha belül alig látsz csillagot, az a környék fényeinek vagy a párának a jele.', e='Az 51 Pegasi volt az első Naphoz hasonló csillag, amely körül bolygót találtak, 1995-ben. A felfedezők 2019-ben Nobel-díjat kaptak.', m='Szárnyas ló, aki a Medúza véréből született. Patája nyomán fakadt a költők forrása a Helikon hegyén.', f='Nagytáltos'),
'Ori': dict(n='Orion', t='A téli ég legfeltűnőbb csillagképe: három egy sorban álló csillag az öve, fölötte a vörös Betelgeuse, alatta a kékesfehér Rigel.', e='Az öv alatt elmosódott folt látszik: az Orion-köd, ahol most is csillagok születnek, kb. 1300 fényévre. Az övet balra lefelé meghosszabbítva a Szíriuszhoz, jobbra fölfelé az Aldebaranhoz jutsz.', m='Óriás vadász, aki azzal dicsekedett, hogy minden állatot legyőz. A Föld istennője skorpiót küldött rá. Azóta sosem látszanak együtt: mire a Skorpió felkel, az Orion lenyugszik.', f='Kaszás, Kaszáscsillag, Három kaszás, Szent Péter pálcája, Bírópálca, Juhászbot, Mennyország kapuja', h='Az öv három csillaga három kaszás, akik rendet vágnak az égen. Mögöttük jön Sánta Kata, a Szíriusz: ő viszi nekik az ebédet, de sántít, ezért soha nem éri utol őket.'),
'Tau': dict(n='Bika', t='V alakú csillagcsoport a Bika feje, benne a narancsszínű Aldebarannal. A hátán ül a Fiastyúk. Késő ősszel és télen látszik.', e='A V csillagai a Hüádok, a hozzánk egyik legközelebbi csillaghalmaz, kb. 150 fényévre. Az Aldebaran nem tartozik közéjük, csak útközben van, 65 fényévre. A Bika egyik szarvánál 1054-ben kínai csillagászok nappal is látható új csillagot jegyeztek fel: a maradványa a Rák-köd.', m='Zeusz fehér bika képében rabolta el Európé királylányt, és a hátán vitte át a tengeren Krétára.', f='a Hüádok: Kaptár, Méhkas, Ásócsillag, Kikelet hírmondója'),
'Aur': dict(n='Szekeres', t='Nagy ötszög a téli égen, legfényesebb csillaga a sárgás Capella. A Capella Magyarország nagy részéről nem nyugszik le.', e='A Capella valójában két, egymás körül keringő óriáscsillag, amelyek 104 naponként fordulnak körbe.', m='Erikhthoniosz athéni király, akinek a monda a négyes fogat feltalálását tulajdonítja. A Capella a kecske, akinek a tejével a csecsemő Zeuszt táplálták.', f='Kecskés csillag, Gödölyék, Fényes csillag'),
'Gem': dict(n='Ikrek', t='Két közel egyforma fényes csillaga a Castor és a Pollux, belőlük két párhuzamos csillagsor indul az Orion felé. Télen és tavasszal látszik.', e='A Castor egyetlen pontnak látszik, de hat csillagból álló rendszer. Innen érkeznek december közepén a Geminidák, az év egyik leggazdagabb hullócsillagzápora.', m='Kasztór és Polüdeukész ikertestvérek voltak, de csak az egyik volt halhatatlan. Amikor Kasztór elesett, a testvére megosztotta vele a halhatatlanságát.', f='Páros csillag, Két árva csillag, Bojtár kettőse'),
'CMa': dict(n='Nagy Kutya', t='Az Oriontól balra lefelé, benne az egész éjszakai ég legfényesebb csillaga, a Szíriusz.', e='A kánikula szó a latin canicula, kiskutya szóból jön: a rómaiak a legforróbb napokat a Szíriusz hajnali megjelenéséhez kötötték.', m='Orion vadászkutyája, amely gazdája nyomában jár az égen.', f='a Szíriusz: Sánta Kata, Sántalány, Ebédhordó csillag, Árvaleány pillantása, Zúzmaracsillag', h='Sánta Kata viszi az ételt a három kaszásnak, az Orion övének. Nagyszalontán tojást, máshol pálinkát visz. A botladozását a csillag erős pislákolásával magyarázták.'),
'CMi': dict(n='Kis Kutya', t='Apró csillagkép, egyetlen feltűnő csillaggal, a Procyonnal.', e='A Procyon, a Szíriusz és a Betelgeuse majdnem szabályos háromszöget alkot: ez a téli háromszög. A Procyon neve görögül azt jelenti: a kutya előtt, mert kicsivel a Szíriusz előtt kel fel.', m='Orion kisebbik vadászkutyája.', f='Ebecske'),
'Leo': dict(n='Oroszlán', t='A tavaszi ég nagy csillagképe. Elöl fordított kérdőjel alakú sarló a feje és a sörénye, alján a Regulus.', e='A Regulus olyan gyorsan forog, hogy láthatóan belapul: egy fordulata kevesebb mint egy nap, pedig jóval nagyobb a Napnál. Novemberben innen jönnek a Leonidák.', m='A nemeai oroszlán, akinek a bőrét semmilyen fegyver nem sebezte meg. Héraklész puszta kézzel fojtotta meg, ez volt az első munkája.', f='Sarló'),
'Vir': dict(n='Szűz', t='Nagy kiterjedésű tavaszi csillagkép egyetlen igazán fényes csillaggal, a kékesfehér Spicával.', e='A Göncölszekér rúdjának ívét meghosszabbítva előbb az Arcturushoz, aztán a Spicához érsz. A csillagkép irányában több mint ezer galaxisból álló halmaz van, kb. 54 millió fényévre.', m='Démétér, a termés istennője vagy a lánya, Perszephoné, kezében búzakalásszal. A Spica latinul kalászt jelent.'),
'Boo': dict(n='Ökörhajcsár', t='Papírsárkány alakú csillagkép a Göncölszekér rúdjának folytatásában. Legfényesebb csillaga a narancsszínű Arcturus.', e='Az Arcturus az északi félgömb legfényesebb csillaga, 37 fényévre van. A fényével nyitották meg az 1933-as chicagói világkiállítást.', m='Arkasz, Kallisztó fia, aki a medvévé változtatott anyját hajtja a sark körül. Az Arcturus neve medveőrzőt jelent.', f='az Arcturus: Ökrész, Ökörhajcsár, Ökörpásztor, Boszorkány szeme'),
'CrB': dict(n='Északi Korona', t='Félkör alakú, könnyen felismerhető kis csillagív az Ökörhajcsár mellett. Tavasszal és nyáron látszik.', e='Van benne egy ritkán kitörő csillag, a T Coronae Borealis. 1866-ban és 1946-ban néhány napra szabad szemmel is látható lett, máskor távcső kell hozzá.', m='Ariadné menyasszonyi koronája. Dionüszosz dobta az égre, amikor feleségül vette a Naxosz szigetén magára hagyott lányt.', f='Patkócsillag, Koszorúcsillag, Sarlós csillag, Krisztus urunk asztala, Apostolok csillaga, Rózsáskert'),
'Her': dict(n='Herkules', t='Nagy, de nem túl fényes nyári csillagkép a Vega és az Északi Korona között. A közepe egy ferde négyszög.', e='A négyszög szélén távcsővel gömbhalmaz látszik, több százezer csillag. Ide küldték 1974-ben az arecibói rádióüzenetet, amely kb. 25 ezer év múlva ér oda.', m='A görögök legnagyobb hőse, aki tizenkét munkát végzett el. Az égen fejjel lefelé térdel, lába a legyőzött sárkány fején.'),
'Lyr': dict(n='Lant', t='Kicsi, de feltűnő: a Vega a nyári ég legfényesebb csillaga, alatta apró rombusz.', e='A Vega, a Deneb és az Altair a nyári háromszög. Kb. 12 ezer év múlva a Vega lesz a sarkcsillag közelében álló legfényesebb csillag.', m='Orpheusz lantja, amellyel az állatokat és a sziklákat is elbűvölte, és amellyel az alvilágból akarta visszahozni feleségét, Eurüdikét.', f='a Vega: Csősz, Csőszcsillag', h='A Tejúton elszórt szalma történetében a Vega a Csősz, aki az égi szérűt őrzi, és a szalmatolvaj után ered.'),
'Cyg': dict(n='Hattyú', t='Nagy kereszt a Tejút sávjában: a Deneb a farka, hosszú nyaka lefelé mutat. Nyáron a fejünk fölött repül.', e='A Deneb több mint ezer fényévre van, mégis a legfényesebbek közé tartozik, mert sok tízezerszer fényesebb a Napnál. A nyak végén az Albireo kis távcsőben egy arany és egy kék csillagra válik szét.', m='Zeusz hattyú képében közeledett Lédához, a spártai királynéhoz.', f='Kereszt, Keresztcsillag, Magyar kereszt, Esküvői menet, Három hadnagy; a Deneb: Vezércsillag, Nászvezető'),
'Aql': dict(n='Sas', t='A nyári háromszög alsó csúcsa az Altair, két oldalán egy-egy halványabb csillaggal.', e='Az Altair csak 17 fényévre van, és olyan gyorsan forog, hogy egy fordulat kb. 9 óra. Kelet-Ázsiában ő a pásztor, a Vega a szövőlány: a Tejút választja el őket, és évente egyszer találkozhatnak.', m='Zeusz sasa, aki a villámait hordta, és aki az Olümposzra vitte Ganümédészt.', f='az Altair: Égi pásztor, Tévelygő juhász, Juhász'),
'Del': dict(n='Delfin', t='Apró, csinos rombusz farokkal, a Sas mellett. Nyáron és ősszel látszik.', e='Két csillaga, a Sualocin és a Rotanev neve visszafelé olvasva Nicolaus Venator: egy palermói csillagász latinosított neve, aki így csempészte be magát egy 1814-es katalógusba.', m='A delfin, aki a tengerbe vetett Arión énekest a hátán vitte partra.', f='Kiskereszt, Hálóscsillag, Fúróscsillag, Lehel kürtje'),
'Sco': dict(n='Skorpió', t='Nyáron, alacsonyan a déli égen. Szívében a vörös Antares; a farka itthonról csak részben emelkedik a látóhatár fölé.', e='Az Antares neve azt jelenti: a Mars vetélytársa, mert színre hasonlítanak. Akkora, hogy a Nap helyén a Mars pályáján is túlérne.', m='A skorpió, amely Oriont megölte. A két csillagkép ezért sosincs egyszerre az égen.', f='Bögöly; az Antares: Szépasszony'),
'Sgr': dict(n='Nyilas', t='Fényesebb csillagai teáskannát formáznak, nyáron, délen, alacsonyan.', e='Ebben az irányban van a Tejútrendszer közepe, kb. 27 ezer fényévre, benne négymillió naptömegű fekete lyukkal. Ezért itt a legfényesebb a Tejút.', m='Íjat feszítő kentaur, aki a Skorpióra céloz.', f='Törökszekér'),
'Cap': dict(n='Bak', t='Halvány, lefelé mutató háromszög a nyár végi és őszi déli égen.', e='Az állatöv egyik leghalványabb csillagképe. Jobb felső sarkában az Algedi szabad szemmel is kettős.', m='Pán isten, aki a szörny elől a Nílusba ugrott, de ijedtében csak a teste alsó fele vált hallá.'),
'Aqr': dict(n='Vízöntő', t='Nagy, halvány őszi csillagkép a Pegazus alatt.', e='Itt van a TRAPPIST-1, egy kis vörös csillag 40 fényévre, hét, nagyjából Föld méretű bolygóval.', m='Ganümédész, a szép trójai fiú, akit Zeusz sasa vitt az Olümposzra, hogy az istenek pohárnoka legyen.'),
'Psc': dict(n='Halak', t='Két halvány csillagsor V alakban, a Pegazus négyszöge alatt és mellett.', e='A tavaszpont, ahol a Nap a tavaszi napéjegyenlőségkor áll, ma ebben a csillagképben van. Az ókorban még a Kosban volt.', m='Aphrodité és Erósz hallá változva menekült a szörnyeteg Tüphón elől, és zsinórral kötötték össze magukat, hogy el ne veszítsék egymást.'),
'Ari': dict(n='Kos', t='Három-négy csillagból álló, enyhén hajlott sor a Fiastyúk és a Pegazus között.', e='Kétezer éve itt volt a tavaszpont, ezért kezdődik az állatöv ma is a Kossal.', m='Az aranygyapjas kos, amelynek a bőréért Iaszón és az argonauták Kolkhiszba hajóztak.'),
'Cnc': dict(n='Rák', t='Az állatöv leghalványabb csillagképe az Ikrek és az Oroszlán között.', e='A közepén sötét helyen ködös folt látszik: a Jászol nevű csillaghalmaz. Az ókorban időt jósoltak belőle: ha tiszta égen sem látszott, esőt vártak.', m='A rák, amelyet Héra küldött, hogy megcsípje a Hüdrával küzdő Héraklészt. A hős eltaposta.'),
'Lib': dict(n='Mérleg', t='Halvány négyszög a Szűz és a Skorpió között. Az állatöv egyetlen tárgya.', e='Két fő csillagának arab eredetű neve, a Zubenelgenubi és a Zubeneschamali azt jelenti: déli és északi olló. Régen ugyanis a Skorpió ollói voltak.', m='A rómaiak Asztraia, az igazságosság istennőjének mérlegét látták benne.'),
'Cet': dict(n='Cet', t='Nagy kiterjedésű őszi csillagkép a déli égen, a Halak alatt.', e='A Mira, vagyis a csodálatos nevű csillaga nagyjából 11 hónaponként szabad szemmel láthatóvá fényesedik, aztán hónapokra eltűnik.', m='A tengeri szörny, amelynek Androméda lett volna az áldozata. Perszeusz győzte le.'),
'Oph': dict(n='Kígyótartó', t='Nagy nyári csillagkép a Herkules és a Skorpió között, két oldalán a Kígyó két felével.', e='A Nap december első felében ezen is áthalad, mégsem számít állatövi jegynek. Itt látszott 1604-ben az utolsó szupernóva a Tejútrendszerben, amelyet szabad szemmel is megfigyeltek.', m='Aszklépiosz, a gyógyítás istene, aki a halottakat is feltámasztotta, ezért Zeusz villámmal sújtotta. A kígyós bot máig az orvosok jele.'),
'Lep': dict(n='Nyúl', t='Kis csillagkép az Orion lába alatt.', e='Itt van Hind bíborcsillaga, az egyik legvörösebb ismert csillag. Távcső kell hozzá.', m='A nyúl, amelyet Orion és kutyái üldöznek az égen.'),
'Eri': dict(n='Eridánusz', t='Hosszú, kanyargó folyó az Orion Rigel csillagától lefelé. A vége itthonról sosem látszik.', e='Epszilon nevű csillaga csak 10,5 fényévre van, és bolygórendszere is van.', m='Phaethón ebbe a folyóba zuhant, amikor elragadta apja, a napisten szekerét, és nem bírt a lovakkal.'),
'Hya': dict(n='Északi Vízikígyó', t='Az égbolt legnagyobb csillagképe, mégsem feltűnő. Tavasszal hosszan kígyózik a Rák, az Oroszlán és a Szűz alatt.', e='Egyetlen fényesebb csillaga az Alphard, a magányos: a környékén tényleg nincs más fényes csillag.', m='A lernai Hüdra, amelynek minden levágott feje helyén kettő nőtt. Héraklész a sebeket kiégetve győzte le.'),
'Com': dict(n='Bereniké Haja', t='Halvány, de sötét égen szép csillagszórás az Oroszlán farka mögött.', e='Az egyik kevés csillagkép, amelyet valódi emberről neveztek el. Itt van a Tejútrendszer északi sarka: erre nézünk ki legkönnyebben a galaxisunkból.', m='II. Bereniké egyiptomi királyné levágta és a templomnak ajánlotta a haját, hogy férje épségben térjen haza a háborúból. A hajfonat eltűnt, és az udvari csillagász az égen mutatta meg.', f='Aranyhajú csillag'),
'PsA': dict(n='Déli Hal', t='Ősszel, alacsonyan délen egyetlen fényes csillaga látszik, a Fomalhaut.', e='A Fomalhautot porgyűrű veszi körül, amelyet a Hubble és a Webb űrtávcső is lefényképezett. 25 fényévre van.', m='A hal, amely a Vízöntő korsójából kiömlő vizet issza.'),
'Crv': dict(n='Holló', t='Kis, szabálytalan négyszög a tavaszi déli égen, a Spica mellett.', m='Apollón hollója, akit vízért küldött, de a madár megvárta, amíg megérik a füge, aztán hazudott a késésről. Büntetésül mellette van az égen a Serleg, amelyből nem ihat.'),
'Crt': dict(n='Serleg', t='Halvány, kehely alakú csillagkép a Holló mellett.', m='Apollón serlege, amelyben a hollónak vizet kellett volna hoznia.'),
'Ser': dict(n='Kígyó', t='Az egyetlen csillagkép, amely két különálló részből áll: a feje és a farka között a Kígyótartó van.'),
'Tri': dict(n='Háromszög', t='Kis, karcsú háromszög az Androméda alatt.', e='Itt van a Háromszög-galaxis. Kivételesen sötét égen néhányan szabad szemmel is látják.'),
'CVn': dict(n='Vadászebek', t='Két fontosabb csillaga a Göncölszekér rúdja alatt van.', e='A Cor Caroli, vagyis Károly szíve nevű csillagát egy angol király emlékére nevezték el.'),
'Lyn': dict(n='Hiúz', t='Nagyon halvány csillagkép a Nagy Medve előtt.', e='Hevelius nevezte el a 17. században. Azt írta, hiúzszem kell hozzá.'),
'LMi': dict(n='Kis Oroszlán', t='Halvány csillagkép a Nagy Medve és az Oroszlán között. Hevelius alkotta a 17. században.'),
'Cam': dict(n='Zsiráf', t='Nagy, üresnek látszó terület a Sarkcsillag és a Szekeres között. Újkori csillagkép, itthonról nem nyugszik le.'),
'Lac': dict(n='Gyík', t='Kis cikcakk a Hattyú és a Kassziopeia között. Hevelius alkotta a 17. században.'),
'Vul': dict(n='Kis Róka', t='Halvány csillagkép a Hattyú alatt.', e='1967-ben itt fedezték fel az első pulzárt, egy pontosan ismétlődő rádiójeleket adó, gyorsan forgó neutroncsillagot.'),
'Sge': dict(n='Nyíl', t='Az egyik legkisebb csillagkép, mégis tényleg nyílnak látszik a Sas fölött.', m='Az egyik monda szerint az a nyíl, amellyel Héraklész lelőtte a Prométheuszt kínzó sast.'),
'Equ': dict(n='Csikó', t='A második legkisebb csillagkép a Pegazus orra előtt.', f='Kistáltos, Csitkó'),
'Sct': dict(n='Pajzs', t='Kis csillagkép a Sas alatt, ahol a Tejút különösen fényes.', e='Sobieski János lengyel király pajzsa: Hevelius az 1683-as bécsi csata emlékére nevezte el.'),
'Mon': dict(n='Egyszarvú', t='Halvány csillagkép az Oriontól balra, a téli háromszög belsejében.'),
'Sex': dict(n='Szextáns', t='Nagyon halvány csillagkép az Oroszlán alatt. Hevelius a csillagászati mérőeszközéről nevezte el.'),
'Pup': dict(n='Hajófar', t='Az ókori Argó hajó fara. Itthonról csak a felső része látszik, télen, délen, alacsonyan.', m='Iaszón és az argonauták hajójának hátsó része. A régi nagy csillagképet a 18. században darabolták fel.'),
'Cen': dict(n='Kentaur', t='Nagy déli csillagkép. Itthonról csak a felső széle emelkedik a látóhatár fölé, tavasszal.', e='Itt van a Naphoz legközelebbi csillag, a Proxima Centauri, 4,2 fényévre, de Magyarországról sosem látszik.'),
'Lup': dict(n='Farkas', t='Déli csillagkép a Skorpió mellett. Itthonról csak az északi része látszik, nyár elején.'),
'Col': dict(n='Galamb', t='Kis csillagkép a Nyúl alatt, télen, alacsonyan délen.', m='A Noé bárkájáról kiengedett galambról nevezték el a 16. században.'),
'CrA': dict(n='Déli Korona', t='Halvány ív a Nyilas alatt, itthonról éppen a látóhatár fölött.'),
'Gru': dict(n='Daru', t='Déli csillagkép, itthonról csak az északi széle látszik ősszel.'),
'For': dict(n='Kemence', t='Halvány csillagkép az Eridánusz kanyarulatában.', e='Itt készült a Hubble űrtávcső egyik híres mélységi felvétele: egy látszólag üres foltban kb. tízezer galaxis látszott.'),
'Scl': dict(n='Szobrász', t='Halvány csillagkép a Cet alatt. A Tejútrendszer déli sarka van benne.'),
}
REST = dict(Ant='Légszivattyú', Aps='Paradicsommadár', Ara='Oltár', Cae='Véső', Car='Hajógerinc', Cha='Kaméleon', Cir='Körző', Cru='Dél Keresztje', Dor='Aranyhal', Hor='Ingaóra', Hyi='Déli Vízikígyó', Ind='Indián', Men='Táblahegy', Mic='Mikroszkóp', Mus='Légy', Nor='Szögmérő', Oct='Oktáns', Pav='Páva', Phe='Főnix', Pic='Festő', Pyx='Tájoló', Ret='Háló', Tel='Távcső', TrA='Déli Háromszög', Tuc='Tukán', Vel='Vitorla', Vol='Repülőhal')

# fényes csillagok saját lappal: HIP-szám → leírás; c: a csillagkép
STAR = {
32349: dict(n='Szíriusz', t='Az éjszakai ég legfényesebb csillaga. Csak 8,6 fényévre van.', e='Alacsonyan erősen pislákol, és néha színeket villant: ezt a földi légkör okozza. Egy Föld méretű, de naptömegű kihűlő csillag, fehér törpe kering körülötte.', m='Az egyiptomiak hajnali megjelenését figyelték, mert nagyjából akkor áradt ki a Nílus.', f='Sánta Kata, Sántalány, Ebédhordó csillag, Árvaleány pillantása, Zúzmaracsillag, Ebcsillag', h='Sánta Kata viszi az ebédet az Orion három kaszásának, de sántít, ezért soha nem éri utol őket.'),
69673: dict(n='Arcturus', t='Az északi égbolt legfényesebb csillaga, narancsszínű óriás, 37 fényévre.', e='A Göncölszekér rúdjának ívét követve találod meg.', m='Neve medveőrzőt jelent: a Nagy Medve mögött jár.', f='Ökrész, Ökörhajcsár, Ökörpásztor, Boszorkány szeme'),
91262: dict(n='Vega', t='A nyári ég legfényesebb csillaga, a Lant csillagképben, 25 fényévre.', e='1850-ben ez volt az első csillag a Nap után, amelyet lefényképeztek.', f='Csősz, Csőszcsillag', h='Az égi szérű őre, aki a Tejúton elszórt szalma tolvaját üldözi.'),
24608: dict(n='Capella', t='Sárgás, nagyon fényes csillag a Szekeresben, 43 fényévre.', e='Magyarország nagy részéről sosem nyugszik le: nyáron alacsonyan, északon látszik.', m='A kecske, akinek a tejével a csecsemő Zeuszt táplálták.', f='Kecskegida, Fényes csillag, Őszi csillag'),
24436: dict(n='Rigel', t='Az Orion kékesfehér lábcsillaga, több mint 800 fényévre.', e='Kék színe forróságot jelez: a felszíne kb. kétszer olyan forró, mint a Napé.'),
37279: dict(n='Procyon', t='A Kis Kutya fényes csillaga, 11 fényévre: az egyik legközelebbi szomszédunk.', f='Ebecske'),
27989: dict(n='Betelgeuse', t='Az Orion vörös vállcsillaga, óriási és életének végén járó csillag, több száz fényévre.', e='Csillagászati értelemben hamarosan, akár százezer éven belül felrobban. 2019 végén feltűnően elhalványult, mert porfelhőt dobott le magáról.'),
97649: dict(n='Altair', t='A Sas csillagkép fényes csillaga, a nyári háromszög alsó csúcsa, 17 fényévre.', m='Kelet-Ázsiában a pásztor, akit a Tejút választ el a szövőlánytól, a Vegától.', f='Égi pásztor, Tévelygő juhász, Juhász'),
21421: dict(n='Aldebaran', t='A Bika narancsszínű szeme, 65 fényévre.', e='Neve arabul követőt jelent, mert a Fiastyúk után jár az égen.'),
65474: dict(n='Spica', t='A Szűz kékesfehér csillaga, kb. 250 fényévre.', e='Két forró csillag, amelyek négy nap alatt kerülik meg egymást.', m='A búzakalász Démétér kezében.'),
80763: dict(n='Antares', t='A Skorpió vörös szíve, kb. 550 fényévre.', e='Neve azt jelenti: a Mars vetélytársa.', f='Szépasszony'),
37826: dict(n='Pollux', t='Az Ikrek fényesebbik csillaga, 34 fényévre.', e='Óriásbolygó kering körülötte.', m='Polüdeukész, a halhatatlan ikertestvér.', f='a Castorral együtt: Két árva csillag, Bojtár kettőse'),
36850: dict(n='Castor', t='Az Ikrek másik fényes csillaga, kb. 50 fényévre.', e='Hat csillagból álló rendszer.', m='Kasztór, a halandó ikertestvér.', f='a Polluxszal együtt: Két árva csillag, Bojtár kettőse'),
113368: dict(n='Fomalhaut', t='Az őszi déli ég magányos fényes csillaga, 25 fényévre.', e='Neve arabul a hal szája.'),
102098: dict(n='Deneb', t='A Hattyú farka, a nyári háromszög legtávolabbi csúcsa, több mint ezer fényévre.', f='Vezércsillag, Nászvezető, Hadvezető'),
49669: dict(n='Regulus', t='Az Oroszlán szíve, 79 fényévre.', e='Neve latinul kis királyt jelent. A Hold és a bolygók időnként egészen közel haladnak el mellette.'),
11767: dict(n='Sarkcsillag', t='Az északi irányt mutatja: a legpontosabb iránytű derült éjszaka. Nem a legfényesebb csillag, csak közepesen fényes.', e='Azért áll egy helyben, mert a Föld tengelye majdnem pontosan feléje mutat.', f='Északi csillag, Ég köldöke, Göncöl térítője, Szent Péter agara'),
65378: dict(n='Mizar és Alcor', t='A Göncölszekér rúdjának középső csillaga és halvány kísérője.', e='Régi látáspróba: a legtöbb ember szabad szemmel is szét tudja választani őket. Kb. 80 fényévre vannak.', f='az Alcor: Kisbéres, Ostoros, Hüvelykpici, Lovacska, Göncölhajtó csillag', h='A kis csillag a szekér ökreit hajtja.'),
14576: dict(n='Algol', t='A Perszeusz változó fényű csillaga, kb. 90 fényévre.', e='2 nap 21 óránként néhány órára harmadára halványul, mert a társa eltakarja.', m='A Medúza szeme. Neve arabul a démon feje.'),
}
OBJ = {
'ple': dict(n='Fiastyúk', p=[56.75, 24.12], t='Apró, szoros csillagcsoport a Bika hátán. Szabad szemmel hat-hét csillaga látszik, távcsővel több száz.', e='Valódi csillaghalmaz: egyszerre született fiatal csillagok, kb. 440 fényévre. A neve más nyelveken Plejádok.', m='Atlasz hét lánya, akiket Orion üldözött. Zeusz galambbá, aztán csillaggá változtatta őket. Azért látszik csak hat, mert egyikük szégyenében elrejtőzött.', f='Fiastik, Hetevény, Csibéstyúk, Kotlóscsillag, Szitáslyuk, Hét vezér, Fürtöscsillag'),
'mw': dict(n='Tejút', t='Halvány, ködös sáv az égen: a saját galaxisunk korongja oldalról nézve, több százmilliárd csillag együttes fénye.', e='Csak sötét, városoktól távoli égen látszik, holdfény nélkül. Nyáron a legfényesebb, délen, a Nyilas irányában, mert ott van a galaxis közepe.', m='A görögök szerint Héra kiömlött teje.', f='Hadak útja, Országút, Szalmásút, Tejes út, Csaba útja, Isten útja, Jézus útja, Tündérek járása, Lelkek útja, Madarak útja', h='A székely hagyomány szerint ezen az úton tér vissza Csaba királyfi serege, hogy megsegítse a népét. Szőregen azt mesélték, hogy Szent Péter ökrös szekeréről szóródott szét a szalma, amikor a csősz elől menekült.'),
'sun': dict(n='Nap', t='Soha ne nézz bele, távcsővel végképp ne: azonnali és maradandó szemkárosodást okoz.'),
'moon': dict(n='Hold', t='', e='A holdkelte napról napra átlagosan kb. 50 perccel később van. Telihold napnyugtakor kel, és egész éjjel világít.', h='A néphit szerint a foltjaiban Szent Dávid ül és hegedül, vagy hárfázik.'),
'mer': dict(n='Merkúr', t='A Naphoz legközelebbi bolygó. Csak szürkületben, a látóhatár közelében látszik, évente néhány hétig.'),
'ven': dict(n='Vénusz', t='A Nap és a Hold után az ég legfényesebb égiteste. Mindig a Nap közelében jár: este nyugaton vagy hajnalban keleten látszik.', e='Sűrű felhőzete visszaveri a napfényt, alatta kb. 460 Celsius-fok van.', m='A szerelem római istennőjéről kapta a nevét.', f='Esthajnalcsillag, Pásztorcsillag, Vacsoracsillag, Álomhozó csillag, Hajnalcsillag, Pirkadathozó'),
'mar': dict(n='Mars', t='Vöröses színű bolygó. Kb. kétévente kerül közel a Földhöz, ilyenkor nagyon fényes.', e='A színét a felszínét borító vasoxid, vagyis rozsda adja.', m='A háború római istene.', f='Hadakozó csillag, Vérszemű csillag'),
'jup': dict(n='Jupiter', t='A legnagyobb bolygó, egyenletes, sárgásfehér fényű. Fényesebb minden csillagnál.', e='Egy közönséges kézi távcsővel is látszik mellette a négy nagy holdja, amelyeket Galilei fedezett fel 1610-ben.', m='A római főisten, a görög Zeusz megfelelője.'),
'sat': dict(n='Szaturnusz', t='Sárgás, nyugodt fényű bolygó. A gyűrűjéhez távcső kell, legalább 25-30-szoros nagyítással.', e='Kb. 29 és fél év alatt kerüli meg a Napot, ezért évekig ugyanabban a csillagképben marad.', m='A vetés és az idő római istene.', f='Székelyek csillaga'),
}


def main():
    D, outp = sys.argv[1:3]
    L = lambda f: json.load(open(f'{D}/{f}', encoding='utf-8'))  # noqa: E731
    ra = lambda x: round(x % 360, 2)  # noqa: E731
    S = [[ra(f['geometry']['coordinates'][0]), round(f['geometry']['coordinates'][1], 2), round(f['properties']['mag'], 1), round(float(f['properties'].get('bv') or 0), 1), f['id']]
         for f in L('stars.6.json')['features'] if f['properties']['mag'] <= 5.3]
    S.sort(key=lambda s: s[2])
    flat = [v for s in S for v in s[:4]]
    idx = {s[4]: i for i, s in enumerate(S)}
    st = []
    for hip, x in STAR.items():
        st.append({'i': idx[hip], **x})
    con, lines = [], {}
    for f in L('constellations.lines.json')['features']:
        lines.setdefault(f['id'], []).extend([[round(v, 2) for p in l for v in (p[0] % 360, p[1])] for l in f['geometry']['coordinates']])
    seen = set()
    for f in L('constellations.json')['features']:
        k = f['id']
        if k in seen:
            continue
        seen.add(k)
        x = CON.get(k) or {'n': REST[k], 't': 'Déli csillagkép. Magyarországról nem vagy csak alig látszik.'}
        con.append({'id': k, 'la': f['properties']['la'], 'r': int(f['properties']['rank']), 'l': lines[k], **x})
    # Tejút: a kontúrokból ritka pontfelhő (fok, fok, hány egymásba ágyazott szint fedi)
    from shapely.geometry import shape, Point
    from shapely.prepared import prep
    from shapely.validation import make_valid
    import math
    G = [prep(make_valid(shape(f['geometry']))) for f in L('mw.json')['features']]
    mw, d = [], 2.6
    y = -88
    while y <= 88:
        n = max(1, int(360 * math.cos(math.radians(y)) / d))
        for i in range(n):
            x = -180 + 360 * (i + .5) / n
            c = sum(g.contains(Point(x, y)) for g in G)
            if c:
                mw += [round(x % 360), round(y), c]
        y += d
    # bolygópályák (JPL közelítő elemek, 1800–2050): a, e, i, L, W, N és évszázados változásuk
    pl = {}
    for k, f in L('planets.json').items():
        if k in ('mer', 'ven', 'ter', 'mar', 'jup', 'sat'):
            q = f['elements'][0]
            pl[k] = [q.get(x, 0) for x in ('a', 'e', 'i', 'L', 'W', 'N', 'da', 'de', 'di', 'dL', 'dW', 'dN')]
    assert len(pl) == 6, pl.keys()
    J = {'v': 1, 'pl': pl, 'src': 'd3-celestial (Olaf Frohn, BSD 3-Clause)', 's': flat, 'st': st, 'con': con, 'mw': mw, 'obj': OBJ}
    json.dump(J, open(outp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(len(S), 'csillag,', len(con), 'csillagkép,', len(CON), 'leírással,', len(mw) // 3, 'Tejút-pont')


if __name__ == '__main__':
    main()
