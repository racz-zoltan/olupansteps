#!/usr/bin/env python3
"""Lefedettség-ellenőrzés egy országcsomag térképfájljára (PMTiles).

használat: check_coverage.py csomag.pmtiles orszag.geojson [--minzoom N] [--maxzoom N]

Nagyításonként kiszámolja, mely csempék metszik az ország (ráhagyásos) sokszögét, és ezek közül
melyek hiányoznak a fájlból. A csempék adatát nem olvassa, csak a könyvtárat, így gyors.
Hiánynál a munkafolyamat naplójában figyelmeztetést ír, a hiányzó csempék helyével (a csempe
középpontjának koordinátája), hogy látszódjon, melyik környék üres.

Megjegyzés: az alaptérképnél a nagy, üres vízfelületek csempéi is megvannak (a Protomaps nem hagyja ki
őket), a domborzatnál minden csempe kell. A turistautak rétege ritka (csak ahol jelzett út van), arra nem való.
"""
import json
import math
import sys

from pmtiles.tile import deserialize_directory, deserialize_header, tileid_to_zxy
from shapely.geometry import box, shape
from shapely.prepared import prep


def tile_ids(path):
    """A fájlban lévő összes csempe azonosítója (a futáshossz-kódolt bejegyzéseket kibontva)."""
    with open(path, 'rb') as f:
        def get(off, ln):
            f.seek(off)
            return f.read(ln)

        h = deserialize_header(get(0, 127))
        ids = set()
        stack = [(h['root_offset'], h['root_length'])]
        while stack:
            off, ln = stack.pop()
            for e in deserialize_directory(get(off, ln)):  # a könyvtárat a függvény maga bontja ki (gzip)
                if e.run_length == 0:
                    stack.append((h['leaf_directory_offset'] + e.offset, e.length))
                else:
                    ids.update(range(e.tile_id, e.tile_id + e.run_length))
        return h, ids


def tile_box(z, x, y):
    n = 2 ** z
    lon0, lon1 = x / n * 360 - 180, (x + 1) / n * 360 - 180
    lat = lambda yy: math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * yy / n))))
    return lon0, lat(y + 1), lon1, lat(y)


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        sys.exit(__doc__)
    path, geo = a[0], a[1]
    opt = {a[i]: int(a[i + 1]) for i in range(2, len(a) - 1, 2)}
    g = json.load(open(geo))
    G = shape(g['features'][0]['geometry'] if 'features' in g else g)
    P = prep(G)
    h, ids = tile_ids(path)
    zmin = max(opt.get('--minzoom', h['min_zoom']), h['min_zoom'])
    zmax = min(opt.get('--maxzoom', h['max_zoom']), h['max_zoom'])
    have = {}
    for t in ids:
        z, x, y = tileid_to_zxy(t)
        if zmin <= z <= zmax:
            have.setdefault(z, set()).add((x, y))
    b = G.bounds
    total_miss = 0
    report = []
    for z in range(zmin, zmax + 1):
        n = 2 ** z
        x0 = max(0, int((b[0] + 180) / 360 * n))
        x1 = min(n - 1, int((b[2] + 180) / 360 * n))
        ty = lambda la: int((1 - math.log(math.tan(math.radians(la)) + 1 / math.cos(math.radians(la))) / math.pi) / 2 * n)
        y0, y1 = max(0, ty(b[3])), min(n - 1, ty(b[1]))
        hz = have.get(z, set())
        exp = miss = 0
        holes = []
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                if not P.intersects(box(*tile_box(z, x, y))):
                    continue
                exp += 1
                if (x, y) not in hz:
                    miss += 1
                    if len(holes) < 12:
                        lo0, la0, lo1, la1 = tile_box(z, x, y)
                        holes.append(f'{(la0 + la1) / 2:.3f},{(lo0 + lo1) / 2:.3f}')
        total_miss += miss
        report.append(f'z{z}: {exp - miss}/{exp}' + (f' — hiányzik {miss} (pl. {"; ".join(holes)})' if miss else ''))
    name = path.rsplit('/', 1)[-1]
    print(f'{name}: lefedettség z{zmin}–z{zmax}')
    for r in report:
        print('  ' + r)
    if total_miss:
        print(f'::warning::{name}: {total_miss} csempe hiányzik a határon belül (részletek a naplóban)')
    else:
        print(f'{name}: minden nagyításon minden csempe megvan')


if __name__ == '__main__':
    main()
