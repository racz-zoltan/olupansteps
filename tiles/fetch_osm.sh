#!/usr/bin/env bash
# OSM-országkivonat letöltése három, naponta frissülő forrásból.
# használat: tiles/fetch_osm.sh <geofabrik-név, pl. czech-republic> <kimeneti .osm.pbf>
# 1) Geofabrik (download.geofabrik.de); a szerver időnként elutasítja a felhős gépeket (curl 7: „nem sikerült csatlakozni”)
# 2) OpenStreetMap France (download.openstreetmap.fr); NINCS meg nála Magyarország, Izland és Szlovénia
# 3) geo2day.com; mind a hat ország megvan
# Ha egyik sem ad fájlt, két percet, majd öt percet vár, és újra végigpróbálja mindet.
set -uo pipefail
C="$1"; OUT="$2"; F=$(echo "$C" | tr '-' '_')
MIN=$((10 * 1024 * 1024))   # ennél kisebb „országkivonat” csak hibaoldal vagy csonka fájl lehet
WAITS=(${FETCH_WAITS:-120 300})
get(){ # név, cím
  local rc code
  rm -f "$OUT"
  code=$(curl -sSL --fail --retry 2 --retry-delay 15 --connect-timeout 30 --speed-limit 20000 --speed-time 120 -w '%{http_code}' -o "$OUT" "$2"); rc=$?
  if [ $rc -eq 0 ] && [ "$(stat -c %s "$OUT" 2>/dev/null || echo 0)" -ge "$MIN" ] && osmium fileinfo "$OUT" >/dev/null 2>&1; then
    echo "$1" > "$OUT.src"   # honnan jött: a napi javítócsomag (patch.yml) csak a Geofabrik sorszámával működik
    echo "$C: $1 ($(du -h "$OUT" | cut -f1))"; return 0; fi
  echo "$C: a forrás ($1) most nem adott jó fájlt (curl $rc, HTTP ${code:-0})"; return 1
}
for R in 0 1 2; do
  [ $R -gt 0 ] && { echo "$C: ${WAITS[$((R - 1))]} mp várakozás az újabb próba előtt"; sleep "${WAITS[$((R - 1))]}"; }
  get "Geofabrik" "https://download.geofabrik.de/europe/$C-latest.osm.pbf" && exit 0
  case "$F" in hungary | iceland | slovenia) ;; *) get "OpenStreetMap France" "https://download.openstreetmap.fr/extracts/europe/$F-latest.osm.pbf" && exit 0 ;; esac
  get "geo2day.com" "https://geo2day.com/europe/$F.pbf" && exit 0
done
rm -f "$OUT"; echo "::error::$C: egyik forrásból, három körben sem sikerült letölteni az OSM-kivonatot. Futtasd újra a hibás részeket (Re-run failed jobs)."; exit 1
