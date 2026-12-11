# Olupan Séta

Offline térképes túratervező navigációval, és valós helyszíneken játszható nyomozós séták.
Telepíthető webapp (PWA): **https://seta.olupan.com**

- **Túraterv** (`turaterv.html`): offline térkép (OpenStreetMap-adatokból), útvonaltervezés, környékbeli körtúrák,
  navigáció, felvétel, poszt a megtett útról.
- **Nyomozós séták** (`nyomozas.html`): kitalált történetek valós helyszíneken, állomásokkal, feladatokkal, AR-képekkel.

## Felépítés

| Hely | Mi van benne |
|---|---|
| `index.html` | az utoljára használt módba nyit |
| `turaterv.html`, `nyomozas.html` | a két felület |
| `common.js`, `shell.js`, `shell.css`, `anim.css`, `fonts.css` | közös kód és stílus |
| `sw.js`, `manifest.webmanifest` | offline működés, telepítés |
| `lib/`, `vendor/`, `fonts/`, `assets/` | külső összetevők, lásd `lib/OLVASS-licencek.txt` |
| `audio/` | a hívások hangfájljai (a `tts/` gyártja) |
| `tiles/`, `.github/workflows/` | a térképcsempék és az offline országcsomagok gyártása |

## Helyi futtatás

A service worker miatt HTTP-n kell kiszolgálni, például:

```
python3 -m http.server 8000
```

majd `http://localhost:8000/`.

## Munkafolyamatok

| Munkafolyamat | Mit csinál | Mikor fut |
|---|---|---|
| `tiles.yml` | térképcsempék, jelzésréteg, offline országcsomagok | hetente, vagy kézzel |
| `patch.yml` | a napi OSM-változások átvezetése | naponta |
| `shade.yml` | árnyékadatok | havonta |
| `dem.yml` | domborzati adatok | kézzel |
| `check.yml` | országcsomagok ellenőrzése | kézzel |
| `r2-storage.yml` | a tárhely jelentése és takarítása | kézzel |
| `audio.yml` | a hívások hangfájljai | a `nyomozas.html` vagy a `tts/` változásakor |

A szükséges titkos kulcsok nevét az `OLVASS-R2.md` és az `OLVASS-HANG.md` sorolja fel.
A kulcsok csak a GitHub Secretsben vannak, a tárolóban nem.

## Licenc

A forráskód AGPL-3.0-or-later. A nyomozós séták történetei, szövegei, feladatai és hangfájljai,
valamint az Olupan Séta név és logó **nem** tartoznak ide: minden jog fenntartva. Részletek: `LICENC.md`.

Térképadat: © OpenStreetMap közreműködők, ODbL 1.0.
