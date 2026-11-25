#!/usr/bin/env python3
"""Domborzati PMTiles → egyedi csempefájlok (z/x/y) + meta.json.

Miért nem PMTiles marad? A szintvonalakat rajzoló maplibre-contour könyvtár sima
https://…/{z}/{x}/{y} címekről tölt, a PMTiles-formátumot nem tudja olvasni.
A domborzat ritkán változik, ezért ezt elég egyszer (vagy évente) feltölteni.

Használat: export_dem.py dem-hu.pmtiles kimeneti_mappa
"""
import gzip
import io
import json
import os
import sys

from PIL import Image
from pmtiles.reader import MmapSource, Reader, all_tiles

TYPES = {1: ('mvt', 'application/x-protobuf'), 2: ('png', 'image/png'), 3: ('jpg', 'image/jpeg'),
         4: ('webp', 'image/webp'), 5: ('avif', 'image/avif')}


def main():
    src, out = sys.argv[1], sys.argv[2]
    with open(src, 'rb') as f:
        r = Reader(MmapSource(f))
        h = r.header()
        tt = h['tile_type']
        tt = getattr(tt, 'value', tt)
        ext, mime = TYPES.get(int(tt), ('bin', 'application/octet-stream'))
        n, size, first = 0, 0, None
        comp = h.get('tile_compression')
        comp = int(getattr(comp, 'value', comp) or 1)   # 1 = nincs, 2 = gzip
        for (z, x, y), data in all_tiles(r.get_bytes):
            if comp == 2:
                data = gzip.decompress(data)
            d = os.path.join(out, str(z), str(x))
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, str(y)), 'wb') as t:
                t.write(data)
            if first is None:
                first = Image.open(io.BytesIO(data)).size[0]
            n += 1
            size += len(data)
        meta = {'encoding': 'terrarium', 'tileSize': first or 512, 'minzoom': h['min_zoom'],
                'maxzoom': h['max_zoom'], 'mime': mime, 'tiles': n,
                'attribution': 'Domborzat: Mapterhorn (Copernicus DEM és mások)'}
        with open(os.path.join(out, 'meta.json'), 'w') as m:
            json.dump(meta, m)
        with open('dem_mime.txt', 'w') as m:
            m.write(mime)
        print(f'{n} csempe, {size / 1e6:.1f} MB, {ext}, {meta["tileSize"]} px, z{h["min_zoom"]}–{h["max_zoom"]}')


if __name__ == '__main__':
    main()
