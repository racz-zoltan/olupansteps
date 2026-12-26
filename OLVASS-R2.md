# Térképcsempék az R2-re – lépésről lépésre

## 1. Fájlok a repóba
A zip tartalmát másold a GitHub-repód gyökerébe (ugyanoda, ahol az app is van):

    .github/workflows/tiles.yml   ← a munkafolyamat (hetente fut, kézzel is indítható)
    .github/workflows/dem.yml     ← domborzat (kézzel indítható)
    tiles/build_trails.py         ← OSM turistautak → jelzésréteg
    tiles/build_horse.py          ← OSM lovas adatok → lovas réteg (a jelzésréteg „horse” rétege)
    tiles/count_horse.py          ← lovas adatok számlálása (a futás összefoglalójába)
    tiles/region.geojson          ← a részletes térkép területe (sokszög)

VS Code-ban: másold be, majd Commit + Push. (Vagy a GitHub weboldalán: Add file → Upload files,
a `.github/workflows` mappát úgy, hogy a fájl útvonala pontosan `.github/workflows/tiles.yml` legyen.)

## 2. Titkos kulcsok (Secrets)
GitHub → a repó → Settings → Secrets and variables → Actions → New repository secret. Négy darab:

| Név                   | Érték                                                         |
|-----------------------|---------------------------------------------------------------|
| R2_ACCOUNT_ID         | Cloudflare Account ID (R2 oldal jobb oldalán)                 |
| R2_ACCESS_KEY_ID      | a tokennél kapott Access Key ID                               |
| R2_SECRET_ACCESS_KEY  | a tokennél kapott Secret Access Key                           |
| R2_BUCKET             | a bucket neve, pl. turaterv-tiles                             |

## 3. Első futtatás kézzel
GitHub → Actions fül → bal oldalt „Térképcsempék (R2)” → Run workflow → Run workflow.
Kb. 20–60 perc. Ha zöld pipa: a bucketben megjelenik a `basemap-hu.pmtiles` és a `trails-hu.pmtiles`.

Az alaptérkép két részből áll egy fájlban: Európa áttekintő zoomokon (0–10; Izland – Törökország keleti vége,
egész Norvégia, a teljes Földközi-tenger), a részletes régió pedig teljes részletességgel (11–15): Magyarország (a határ menti sávval), Szlovénia, Ausztria, Szlovákia,
6 km ráhagyással. Ugyanerre a területre készül a turistajelzés-réteg és a domborzat is.
A területet a `tiles/region.geojson`, az áttekintőt az `EU_BBOX`, a zoomokat az `EU_MAXZOOM` / `MAXZOOM` adja;
az OSM-kivonatok országait a `COUNTRIES` sor. Újabb ország felvételéhez a sokszöget és a COUNTRIES sort kell bővíteni.
A fájlnevek (basemap-hu, trails-hu, dem/) maradtak, így az appban nincs teendő.
Ha piros X: kattints rá, nyisd le a hibás lépést, és küldd el a végét.

## 4. Az appban
Térkép fül → beállítások:
- „…vagy PMTiles URL”: `https://<a bucket nyilvános címe>/basemap-hu.pmtiles` → Betöltés,
  az Alaptérképnél válaszd a turistatérképet (PMTiles).
- „Turistajelzések PMTiles URL”: `https://<a bucket nyilvános címe>/trails-hu.pmtiles` → Mentés.

Kipróbálás böngészőben: https://pmtiles.io → a fájl URL-jét beírva meg kell jelennie.

## 5. Domborzat (szintvonalak, árnyékolás) – egyszeri futtatás
1. Másold a repóba: `.github/workflows/dem.yml` és `tiles/export_dem.py` (a többi fájl maradhat).
2. GitHub → Actions → „Domborzat (R2)” → Run workflow. Kb. 10–30 perc; a bucketben megjelenik egy `dem/` mappa
   sok kis fájllal és egy `dem/meta.json`.
3. Az appban: Térkép → beállítások → „Domborzat mappa URL”: `https://<nyilvános cím>/dem` → Mentés.
   (Mappa, nem fájl: a végére ne írj perjelet vagy fájlnevet.)

A domborzat ritkán változik, ezt nem kell hetente futtatni.

## 6. Offline mentés az appban
Térkép → beállítások → „Környék mentése offline”: a betöltött túra környékét (kb. 2 km-es sávval) a telefonra
menti: alaptérkép (ha a saját PMTiles van kiválasztva), turistajelzések, domborzat, feliratok.


## Sátorháló (tents/)

A `Sátorháló (R2)` munkafolyamat (havonta, vagy kézzel) írja: `tents/index.json` és `tents/geo-<ország>-<dátum>.json.gz`. Az app „Sátorral” füle olvassa. Az `offline/` országcsomagokat nem érinti; új beállítás vagy kulcs nem kell hozzá. A 20 km-nél hosszabb (legfeljebb 24 km-es) szakaszok az index külön `long` listájában vannak; az app csak a „Lehet benne egy hosszabb nap” kapcsolóval használja őket. Az `other` lista a halványan jelölt kempingeké (2 km-en belüli, összevont szomszéd, vagy az OSM szerint nem sátras hely, az okkal).

A napi utak ötödik eleme a nehézség adata (az első hely → második hely irányában): `[emelkedő, lejtő, leghosszabb mászás oda, vissza, szint az elején, a végén, a legmagasabb pont, perc oda, perc vissza, legnehezebb sac_scale (0: nincs jelölve), jelöletlen nehézségű ösvény hossza méterben]`. A magasság a Mapterhorn domborzatából jön, a futás maga tölti le. A fokozat szabálya az appban (`stGr`) és az összefoglaló táblázatokban (`grade` a `build_tents.py`-ban) ugyanaz: teljesítménykilométer = táv km-ben + 100 m emelkedőnként 1; könnyű 22-ig és 500 m emelkedőig, nehéz 28 vagy 800 m fölött, a kettő között közepes; `sac_scale` 3-tól legalább közepes, 4-től nehéz; 2500 m fölött eggyel nehezebb. Ha a szabály változik, mindkét helyen át kell írni.

## Hüttétől hüttéig (huts/)

A `Hüttétől hüttéig (R2)` munkafolyamat (`huts.yml`, havonta vagy kézzel; első alkalommal kézzel kell elindítani) írja: `huts/index.json`, `huts/geo-<cella>-<dátum>.json.gz` (napi utak vonalai, 1° × 0,5°-os cellánként) és `huts/ways-<dátum>.json.gz` (nevesített magashegyi utak). Egyelőre csak Ausztria; új ország a munkafolyamat `country` listájában vehető fel. Új kulcs nem kell.
A szabályok a `tiles/build_huts.py` elején olvashatók: a napot az idő korlátozza (7 óra, külön kérésre 9), a túra völgyi megállóból indul, az alpesi út és a mászóút külön jelölést kap. A futás összefoglalója kiírja a házak, napi utak és nevesített utak számát.

Indulás és érkezés lehet felvonó, sikló vagy fogaskerekű felső állomása is (a hely megállója ilyenkor 4-es, a 13. elem az alsó állomás és a vonal adata). A felismerés a `tiles/build_lifts.py`-ból jön; libegő csak akkor számít, ha az OSM szerint nyáron jár.

## Felvonók és fogaskerekűk (lifts/)

A `Felvonók és fogaskerekűk (R2)` munkafolyamat (`lifts.yml`, havonta vagy kézzel; első alkalommal kézzel kell elindítani) írja: `lifts/index.json` (HU, AT, SK, SI, CZ, IS). A szabályok a `tiles/build_lifts.py` elején olvashatók. A futás összefoglalója névvel felsorolja a fogaskerekűket és a siklókat, és kiírja, ha egy ismert vonal (például a Schneebergbahn) hiányzik. Új kulcs nem kell.

## Parkolók és útjelző táblák

A `Térképcsempék (R2)` heti futása készíti (`tiles/build_starts.py`), külön munkafolyamat és kulcs nem kell. Parkoló: nyilvános, és legfeljebb 300 m-re van jelzett turistaúttól; tábla: `information=guidepost` jelzett út mellett. A jelzésrétegbe (térkép), a névjegyzékbe és a helykeresőbe kerülnek. A futás összefoglalója országonként kiírja a darabszámot és azt, mennyinél ismert a név, a díj, a férőhely és a magasság.

## Drótköteles utak (secured/)

A `Drótköteles utak (R2)` munkafolyamat (`secured.yml`, havonta vagy kézzel; első alkalommal kézzel kell elindítani) írja: `secured/index.json` (HU, AT, SK, SI, CZ, IS): drótkötéllel biztosított részek, létrák, mászóutak (via ferrata), és a T5–T6 fokozatú hegymászó utak az OpenStreetMapből. Az app ebből rajzol keresztcsíkokat, és figyelmeztet a túrán. Csak az szerepel benne, ami az OSM-ben jelölve van. Új kulcs nem kell.

## Híres útvonalak (fam/)

A `Híres útvonalak (R2)` munkafolyamat (`fam.yml`, havonta vagy kézzel; első alkalommal kézzel kell elindítani) írja: `fam/routes.json`. Az útvonalak neve és felismerése a `tiles/build_fam.py` `LIST` táblájában van; a futás összefoglalója kiírja, melyik hány km, és mit nem talált. Az app „Híres hosszú túraútvonalak” rétege olvassa. Új kulcs nem kell.

## Erdőlátogatási korlátozások (closures.yml)

A „Lavinajelentés (R2)” munkafolyamat novembertől májusig naponta többször átveszi a hivatalos lavinajelentések adatait
(offline/avalanche.json) és a körzethatárokat (offline/avalanche-reg.json). Első alkalommal kézzel kell elindítani; az összegzésében
látszik, melyik szolgálat jelentése érkezett meg.

Az „Erdőlátogatási korlátozások (R2)” munkafolyamat naponta egyszer (03:17 UTC) letölti a heyjoe.hu nyílt listáját, tömöríti, és
`offline/closures.json` néven az R2-re teszi. Első alkalommal kézzel kell elindítani: Actions → Erdőlátogatási korlátozások (R2) → Run workflow.
Új kulcs nem kell, ugyanazokat a Secretseket használja. Ha a forrás nem érhető el vagy gyanúsan hiányos, a futás hibával áll le, és a korábbi lista marad.

## Lezárt turistautak, Tátra (closures-sk.yml)

Havonta fut, első alkalommal kézzel kell elindítani: Actions → Lezárt turistautak, Tátra (R2) → Run workflow. Kimenete: `offline/closures-sk.json`.
A futás összefoglalója szakaszonként kiírja, mit talált meg és mi maradt ki. Ha a TANAP kicseréli a listát, figyelmeztet: ekkor a
`tiles/build_tanap.py` tábláját át kell nézni, utána az R2-n lévő `offline/closures-sk.json` törlésével áll vissza a figyelmeztetés.

## Hegyi utak, Izland (roads-is.yml)

Naponta ötször fut, első alkalommal kézzel kell elindítani: Actions → Hegyi utak, Izland (R2) → Run workflow. Kimenete: `offline/roads-is.json`.
Új kulcs egyikhez sem kell. Ha a forrás nem érhető el vagy gyanúsan hiányos, a futás hibával áll le, és a korábbi fájl marad.
