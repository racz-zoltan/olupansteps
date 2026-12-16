#!/usr/bin/env bash
# OSM-országkivonat letöltése tartalék tükörrel.
# használat: tiles/fetch_osm.sh <geofabrik-név, pl. czech-republic> <kimeneti .osm.pbf>
# 1) Geofabrik (download.geofabrik.de); a szerver időnként elutasítja a felhős gépeket (curl 7: „nem sikerült csatlakozni”)
# 2) OpenStreetMap France tükre (download.openstreetmap.fr, napi kivonatok; a nevekben aláhúzás: czech_republic)
set -uo pipefail
C="$1"; OUT="$2"
ok(){ [ -s "$OUT" ] && osmium fileinfo "$OUT" >/dev/null 2>&1; }
if curl -sSfL --retry 3 --retry-delay 30 --retry-all-errors --retry-connrefused --connect-timeout 30 -o "$OUT" "https://download.geofabrik.de/europe/$C-latest.osm.pbf" && ok; then
  echo "$C: Geofabrik"; exit 0; fi
echo "::warning::$C: a Geofabrik nem érhető el, letöltés az OpenStreetMap France tükréről"
F=$(echo "$C" | tr '-' '_')
if curl -sSfL --retry 4 --retry-delay 45 --retry-all-errors --retry-connrefused --connect-timeout 30 -o "$OUT" "https://download.openstreetmap.fr/extracts/europe/$F-latest.osm.pbf" && ok; then
  echo "$C: openstreetmap.fr"; exit 0; fi
rm -f "$OUT"; echo "::error::$C: egyik forrásból sem sikerült letölteni az OSM-kivonatot"; exit 1
