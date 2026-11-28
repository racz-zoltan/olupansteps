#!/usr/bin/env python3
"""Gyalogos úthálózat offline útvonaltervezéshez (Túraterv).

Bemenet:  highways.osm.pbf  (osmium tags-filter w/highway kivonat egy országról)
          routes.osm.pbf    (a turistajelzések relációi: route=hiking|foot, a csempékhez már kivágott kivonat)
Kimenet:  graph-<cc>.bin    egyetlen fájl, cellákra bontva, hogy a telefon csak a szükséges részt olvassa be.

Fájlformátum (kicsi és véletlen eléréssel olvasható):
  'TTG1' | uint32 LE: a fejléc hossza | fejléc JSON | cellák gzip-pelt JSON-jai egymás után
  fejléc: {"v":1,"cc":"hu","cell":0.1,"built":"…","cells":{"<x>_<y>":[eltolás,hossz],…}}
  cella:  {"n":[[id,lat*1e5,lon*1e5],…], "w":[[id,"highway",jel,[node id,…]],…]}
          jel: 0 = nincs jelzés, 1 = nemzetközi/országos, 2 = regionális, 3 = helyi, 4 = egyéb jelzett út
A cellakulcs: x = floor(lon/cell), y = floor(lat/cell). Egy út minden olyan cellába bekerül, amelyet érint (a teljes
egyszerűsített pontsorával), így a cellahatáron átmenő élek mindkét oldalon megvannak; az app az azonos azonosítókat egyszer veszi.

Az app ugyanazzal a tervezővel számol rajta, mint az Overpass-adaton (buildGraph/astar): a jelzett utak előnyben,
jelöletlen ösvény csak végszükségben, lépcső kerülhető.
"""
import gzip, json, math, struct, sys, time
from collections import defaultdict

import osmium

CELL = 0.1
KEEP_M = 30          # az egyszerűsítésnél ennél sűrűbben nem tartunk meg köztes pontot (a csomópontok mindig megmaradnak)
SKIP_HW = {'motorway', 'motorway_link', 'construction', 'proposed', 'raceway', 'bus_guideway', 'abandoned', 'disused',
           'platform', 'elevator', 'emergency_bay', 'rest_area', 'services', 'escape', 'busway'}
NET = {'iwn': 1, 'nwn': 1, 'rwn': 2, 'lwn': 3}


def hav(a, b):
    R = 6371000.0
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def walkable(t):
    hw = t.get('highway')
    if not hw or hw in SKIP_HW:
        return None
    if hw == 'service' and t.get('service') in ('driveway', 'parking_aisle', 'drive-through'):
        return None
    foot = t.get('foot', '')
    if foot == 'no':
        return None
    if t.get('access') in ('private', 'no') and foot not in ('yes', 'designated', 'permissive'):
        return None
    if t.get('area') == 'yes':
        return None
    return hw


class Routes(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.mark = {}

    def relation(self, r):
        t = r.tags
        if t.get('route') not in ('hiking', 'foot'):
            return
        code = NET.get(t.get('network', ''), 4)
        for m in r.members:
            if m.type == 'w':
                old = self.mark.get(m.ref)
                if old is None or code < old:
                    self.mark[m.ref] = code


class Ways(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.ways = []      # (id, hw, [(nid, lat, lon), …])
        self.use = defaultdict(int)

    def way(self, w):
        hw = walkable(w.tags)
        if not hw:
            return
        pts = [(n.ref, round(n.lat, 6), round(n.lon, 6)) for n in w.nodes if n.location.valid()]  # a hiányzó pontokat kihagyjuk
        if len(pts) < 2:
            return
        self.ways.append((w.id, hw, pts))
        for i, p in enumerate(pts):
            # a végpontok és a közös pontok csomópontok
            self.use[p[0]] += 2 if i in (0, len(pts) - 1) else 1


def main():
    if len(sys.argv) < 5:
        sys.exit('használat: build_graph.py highways.osm.pbf routes.osm.pbf <országkód> kimenet.bin')
    hw_pbf, rt_pbf, cc, out = sys.argv[1:5]
    t0 = time.time()
    R = Routes()
    R.apply_file(rt_pbf)
    W = Ways()
    W.apply_file(hw_pbf, locations=True, idx='flex_mem')
    print(f'{cc}: {len(W.ways)} út, {len(R.mark)} jelzett útszakasz, {time.time() - t0:.0f} mp', flush=True)

    cells = defaultdict(lambda: {'n': {}, 'w': []})
    nodes_total = 0
    for wid, hw, pts in W.ways:
        kept = [pts[0]]
        for i in range(1, len(pts) - 1):
            p = pts[i]
            if W.use[p[0]] > 1 or hav(kept[-1][1:], p[1:]) >= KEEP_M:
                kept.append(p)
        kept.append(pts[-1])
        nodes_total += len(kept)
        mk = R.mark.get(wid, 0)
        keys = {(math.floor(p[2] / CELL), math.floor(p[1] / CELL)) for p in kept}
        rec = [wid, hw, mk, [p[0] for p in kept]]
        for k in keys:
            c = cells[k]
            c['w'].append(rec)
            for p in kept:
                c['n'][p[0]] = (round(p[1] * 1e5), round(p[2] * 1e5))

    blobs, index, off = [], {}, 0
    for (x, y), c in sorted(cells.items()):
        js = json.dumps({'n': [[i, a, b] for i, (a, b) in c['n'].items()], 'w': c['w']}, separators=(',', ':')).encode()
        gz = gzip.compress(js, 9)
        index[f'{x}_{y}'] = [off, len(gz)]
        off += len(gz)
        blobs.append(gz)
    head = json.dumps({'v': 1, 'cc': cc, 'cell': CELL, 'built': time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime()), 'cells': index},
                      separators=(',', ':')).encode()
    with open(out, 'wb') as f:
        f.write(b'TTG1')
        f.write(struct.pack('<I', len(head)))
        f.write(head)
        for b in blobs:
            f.write(b)
    size = 8 + len(head) + off
    print(f'{cc}: {len(cells)} cella, {nodes_total} pont (egyszerűsítve), {size / 1e6:.1f} MB → {out}, {time.time() - t0:.0f} mp')


if __name__ == '__main__':
    main()
