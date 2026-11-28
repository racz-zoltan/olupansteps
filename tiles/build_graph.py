#!/usr/bin/env python3
"""Gyalogos úthálózat offline útvonaltervezéshez (Túraterv).

Bemenet:  highways.osm.pbf  (osmium tags-filter w/highway w/route=ferry kivonat egy országról)
          routes.osm.pbf    (a turistajelzések relációi: route=hiking|foot, a csempékhez már kivágott kivonat)
          dem.pmtiles       (nem kötelező) Terrarium-kódolású domborzat: ebből kap minden csomópont magasságot
Kimenet:  graph-<cc>.bin    egyetlen fájl, cellákra bontva, hogy a telefon csak a szükséges részt olvassa be.

Fájlformátum (kicsi és véletlen eléréssel olvasható):
  'TTG1' | uint32 LE: a fejléc hossza | fejléc JSON | cellák gzip-pelt JSON-jai egymás után
  fejléc: {"v":2,"cc":"hu","cell":0.1,"built":"…","ele":true|false,"cells":{"<x>_<y>":[eltolás,hossz],…}}
  cella:  {"n":[[id,lat*1e5,lon*1e5,magasság m|null],…], "w":[[id,"highway",jel,[node id,…],tulajdonságok],…]}
          jel: 0 = nincs jelzés, 1 = nemzetközi/országos, 2 = regionális, 3 = helyi, 4 = egyéb jelzett út
          tulajdonságok (bitmező): 0–2. bit sac_scale (0 nincs, 1 hiking … 6 difficult_alpine_hiking),
            3–5. bit tracktype (0 nincs, 1–5 grade1–5), 6–8. bit burkolat (0 ismeretlen, 1 szilárd, 2 tömörített/murva,
            3 földes/füves, 4 nehéz: sár, homok, kő, törmelék), 9–10. bit trail_visibility (0 jó/ismeretlen, 1 bad, 2 horrible, 3 no)
(Az 1-es változatban a csomópont magassága és az út tulajdonságai hiányoznak; az app mindkettőt olvassa.)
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
SAC = {'hiking': 1, 'mountain_hiking': 2, 'demanding_mountain_hiking': 3, 'alpine_hiking': 4,
       'demanding_alpine_hiking': 5, 'difficult_alpine_hiking': 6}
SURF = {**{k: 1 for k in ('paved', 'asphalt', 'concrete', 'concrete:plates', 'concrete:lanes', 'paving_stones', 'sett',
                          'cobblestone', 'unhewn_cobblestone', 'bricks', 'metal', 'wood', 'chipseal')},
        **{k: 2 for k in ('compacted', 'fine_gravel', 'gravel', 'pebblestone', 'grass_paver')},
        **{k: 3 for k in ('unpaved', 'ground', 'dirt', 'earth', 'grass', 'soil', 'woodchips')},
        **{k: 4 for k in ('mud', 'sand', 'rock', 'stone', 'scree', 'shingle')}}
VIS = {'bad': 1, 'horrible': 2, 'no': 3}


def attrs(t):
    tt = t.get('tracktype', '')
    tt = int(tt[5]) if tt.startswith('grade') and tt[5:6] in '12345' and len(tt) == 6 else 0
    return (SAC.get(t.get('sac_scale', ''), 0) | tt << 3 | SURF.get(t.get('surface', ''), 0) << 6
            | VIS.get(t.get('trail_visibility', ''), 0) << 9)


def sample_dem(path, pts, zoom):
    """pts: [(lat, lon), …] → magasságok (m, egész) vagy None. Bilineáris mintavétel a Terrarium-csempékből."""
    import io
    import numpy as np
    from PIL import Image
    from pmtiles.reader import MmapSource, Reader
    out = [None] * len(pts)
    if not pts:
        return out
    with open(path, 'rb') as f:
        r = Reader(MmapSource(f))
        h = r.header()
        z = min(zoom, h['max_zoom'])
        comp = h.get('tile_compression')
        comp = int(getattr(comp, 'value', comp) or 1)
        a = np.array(pts, dtype=np.float64)
        n = 2 ** z
        lat = np.radians(a[:, 0])
        x = (a[:, 1] + 180.0) / 360.0 * n
        y = (1.0 - np.log(np.tan(lat) + 1.0 / np.cos(lat)) / math.pi) / 2.0 * n
        tx, ty = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
        key = tx * n + ty
        order = np.argsort(key, kind='stable')
        ks, starts = np.unique(key[order], return_index=True)
        ends = list(starts[1:]) + [len(order)]
        res = np.full(len(pts), np.nan)
        for k, s0, s1 in zip(ks, starts, ends):
            idx = order[s0:s1]
            X, Y = int(k // n), int(k % n)
            data = r.get(z, X, Y)
            if not data:
                continue
            if comp == 2:
                data = gzip.decompress(data)
            img = np.asarray(Image.open(io.BytesIO(data)).convert('RGB'), dtype=np.float64)
            S = img.shape[0]
            el = img[:, :, 0] * 256.0 + img[:, :, 1] + img[:, :, 2] / 256.0 - 32768.0
            px = np.clip((x[idx] - X) * S - 0.5, 0, S - 1)
            py = np.clip((y[idx] - Y) * S - 0.5, 0, S - 1)
            x0, y0 = np.floor(px).astype(int), np.floor(py).astype(int)
            x1, y1 = np.minimum(x0 + 1, S - 1), np.minimum(y0 + 1, S - 1)
            fx, fy = px - x0, py - y0
            v = (el[y0, x0] * (1 - fx) * (1 - fy) + el[y0, x1] * fx * (1 - fy)
                 + el[y1, x0] * (1 - fx) * fy + el[y1, x1] * fx * fy)
            res[idx] = v
        for i, v in enumerate(res):
            if not math.isnan(v) and -500 < v < 9000:
                out[i] = int(round(v))
    return out


def hav(a, b):
    R = 6371000.0
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def walkable(t):
    if t.get('route') == 'ferry' and not t.get('highway'):
        # komp: gyalogosan használható, ha nincs kifejezetten tiltva (az app fix várakozási költséget tesz rá)
        return None if t.get('foot') == 'no' or t.get('access') in ('private', 'no') else 'ferry'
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
        self.ways = []      # (id, hw, [(nid, lat, lon), …], tulajdonságok)
        self.use = defaultdict(int)

    def way(self, w):
        hw = walkable(w.tags)
        if not hw:
            return
        pts = [(n.ref, round(n.lat, 6), round(n.lon, 6)) for n in w.nodes if n.location.valid()]  # a hiányzó pontokat kihagyjuk
        if len(pts) < 2:
            return
        self.ways.append((w.id, hw, pts, attrs(w.tags)))
        for i, p in enumerate(pts):
            # a végpontok és a közös pontok csomópontok
            self.use[p[0]] += 2 if i in (0, len(pts) - 1) else 1


def main():
    if len(sys.argv) < 5:
        sys.exit('használat: build_graph.py highways.osm.pbf routes.osm.pbf <országkód> kimenet.bin [dem.pmtiles [nagyítás]]')
    hw_pbf, rt_pbf, cc, out = sys.argv[1:5]
    dem = sys.argv[5] if len(sys.argv) > 5 and sys.argv[5] else None
    dem_z = int(sys.argv[6]) if len(sys.argv) > 6 else 12
    t0 = time.time()
    R = Routes()
    R.apply_file(rt_pbf)
    W = Ways()
    W.apply_file(hw_pbf, locations=True, idx='flex_mem')
    print(f'{cc}: {len(W.ways)} út, {len(R.mark)} jelzett útszakasz, {time.time() - t0:.0f} mp', flush=True)

    simp, coords = [], {}
    for wid, hw, pts, at in W.ways:
        kept = [pts[0]]
        for i in range(1, len(pts) - 1):
            p = pts[i]
            if W.use[p[0]] > 1 or hav(kept[-1][1:], p[1:]) >= KEEP_M:
                kept.append(p)
        kept.append(pts[-1])
        simp.append((wid, hw, kept, at))
        for p in kept:
            coords[p[0]] = (p[1], p[2])
    # a komp végpontja néha a vízben, a mólón áll, és nem közös pont az úthálózattal: rövid (≤200 m) összekötést húzunk a legközelebbi útpontig
    grid = defaultdict(list)
    for wid, hw, kept, at in simp:
        if hw != 'ferry':
            for p in kept:
                grid[(int(p[1] * 500), int(p[2] * 350))].append(p)
    links, lid = 0, -1
    for wid, hw, kept, at in list(simp):
        if hw != 'ferry':
            continue
        for p in (kept[0], kept[-1]):
            if W.use[p[0]] > 2:
                continue
            best, bd = None, 200.0
            gy, gx = int(p[1] * 500), int(p[2] * 350)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    for q in grid.get((gy + dy, gx + dx), ()):
                        d = hav(p[1:], q[1:])
                        if d < bd:
                            best, bd = q, d
            if best:
                simp.append((lid, 'footway', [p, best], 0))
                lid -= 1
                links += 1
    if links:
        print(f'{cc}: {links} kompvég összekötve az úthálózattal', flush=True)
    W.ways = None
    ele = {}
    if dem:
        ids = list(coords)
        try:
            vals = sample_dem(dem, [coords[i] for i in ids], dem_z)
            ele = dict(zip(ids, vals))
            ok = sum(v is not None for v in vals)
            print(f'{cc}: magasság {ok}/{len(ids)} csomóponthoz, {time.time() - t0:.0f} mp', flush=True)
        except Exception as e:  # domborzat nélkül is legyen úthálózat
            print(f'::warning::{cc}: a domborzat nem olvasható ({e}), az úthálózat magasság nélkül készül', flush=True)
    cells = defaultdict(lambda: {'n': {}, 'w': []})
    nodes_total = 0
    for wid, hw, kept, at in simp:
        nodes_total += len(kept)
        mk = R.mark.get(wid, 0)
        keys = {(math.floor(p[2] / CELL), math.floor(p[1] / CELL)) for p in kept}
        rec = [wid, hw, mk, [p[0] for p in kept], at]
        for k in keys:
            c = cells[k]
            c['w'].append(rec)
            for p in kept:
                c['n'][p[0]] = (round(p[1] * 1e5), round(p[2] * 1e5), ele.get(p[0]))

    blobs, index, off = [], {}, 0
    for (x, y), c in sorted(cells.items()):
        js = json.dumps({'n': [[i, a, b, e] for i, (a, b, e) in c['n'].items()], 'w': c['w']}, separators=(',', ':')).encode()
        gz = gzip.compress(js, 9)
        index[f'{x}_{y}'] = [off, len(gz)]
        off += len(gz)
        blobs.append(gz)
    head = json.dumps({'v': 2, 'cc': cc, 'ele': bool(ele), 'cell': CELL, 'built': time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime()), 'cells': index},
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
