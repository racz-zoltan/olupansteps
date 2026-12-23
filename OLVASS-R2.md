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

## Erdőlátogatási korlátozások (closures.yml)

Az „Erdőlátogatási korlátozások (R2)” munkafolyamat naponta egyszer (03:17 UTC) letölti a heyjoe.hu nyílt listáját, tömöríti, és
`offline/closures.json` néven az R2-re teszi. Első alkalommal kézzel kell elindítani: Actions → Erdőlátogatási korlátozások (R2) → Run workflow.
Új kulcs nem kell, ugyanazokat a Secretseket használja. Ha a forrás nem érhető el vagy gyanúsan hiányos, a futás hibával áll le, és a korábbi lista marad.
