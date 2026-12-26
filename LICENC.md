# Licenc

Olupan Séta – túratervező és nyomozós séta
Copyright (C) 2026 Rácz Zoltán (Olupan)

## Forráskód: AGPL-3.0-or-later

A tároló teljes saját forráskódja a **GNU Affero General Public License 3.0 vagy későbbi**
(AGPL-3.0-or-later) licenc alatt áll, lásd a `LICENSE` fájlt. Ide tartozik:

- a webapp: `index.html`, `turaterv.html`, `nyomozas.html` (a lent felsorolt kivételekkel), `common.js`,
  `shell.js`, `shell.css`, `anim.css`, `fonts.css`, `sw.js`, `manifest.webmanifest`;
- a munkafolyamatok (`.github/workflows/`), a térképcsempe-szkriptek (`tiles/`) és a hangfájl-gyártó (`tts/`).

Aki módosított változatot ad tovább, vagy szolgáltatásként (weboldalként) futtatja, annak a módosított
forráskódot is közzé kell tennie ugyanezen licenc alatt.

## Nem tartozik az AGPL alá – minden jog fenntartva

- a nyomozós séták történetei, szereplői, szövegei, feladatai, feladványai és rajzai
  (a `nyomozas.html` `SCENS` része, a megjelölt kezdettől a végéig);
- a hívások hangfájljai (`audio/`), mert a történetek szövegéből készülnek;
- az Olupan Séta és az Olupan név, valamint a logók és az alkalmazásikonok (`icons/`).

Ezek felhasználásához, másolásához, átdolgozásához és közzétételéhez előzetes írásbeli engedély kell.
A forráskód nyilvánossága nem ad engedélyt ezekre.

## Külső összetevők

Saját licencük szerint, a részletek a `lib/OLVASS-licencek.txt` fájlban:

- MapLibre GL JS, PMTiles, Protomaps basemaps, maplibre-contour – BSD-3-Clause
- hash-wasm (Argon2id, `vendor/argon2.umd.min.js`) – MIT
- qrcode.js – MIT
- Lucide ikonok – ISC
- Maki térképi ikonok (Mapbox) – CC0 1.0
- Temaki térképi ikonok (Rapid) – CC0 1.0
- Inter és Noto Sans betűtípus – SIL Open Font License 1.1; Special Elite – Apache License 2.0
- Térképadat: © OpenStreetMap közreműködők, ODbL 1.0
- Lavinajelentések: az osztrák tartományok, Bajorország, Dél-Tirol, Trentino, Szlovénia (Lawinenwarndienste, avalanche.report, ARSO)
  és Svájc (WSL-Institut für Schnee- und Lawinenforschung SLF) hivatalos jelentéseinek adatai, CC BY 4.0, kivonatolva;
  Szlovákia: Stredisko lavínovej prevencie, Horská záchranná služba (laviny.sk). Körzethatárok: EAWS (regions.avalanches.org)
- Erdőlátogatási korlátozások: heyjoe.hu (saját webes térképen hivatkozással felhasználható,
  https://heyjoe.hu/index.php?oldal=erdolatogatasi_korlatozas_terkep)
- Tátrai lezárások: a TANAP hivatalos listája (https://www.tanap.sk/wp-content/uploads/TZCH_uzavera_zoznam.pdf), vonal: © OpenStreetMap, ODbL 1.0
- Csillagok, csillagképvonalak, Tejút (lib/egbolt.json): d3-celestial, © Olaf Frohn, BSD 3-Clause; a leírások a Séta saját szövegei
- Izlandi útállapotok: Vegagerðin, nyílt adat forrásmegjelöléssel (https://gagnaveita.vegagerdin.is/)
