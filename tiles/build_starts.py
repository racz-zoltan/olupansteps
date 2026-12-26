#!/usr/bin/env python3
"""Parkolók (túrák kiindulópontjai) és turista útjelző táblák az OSM-ből.

  build_starts.py country <szűrt.osm.pbf> <útvonalak.osm.pbf> <kód> <kimenet.json>
  build_starts.py tiles <kimenet.geojsonseq> <országonkénti .json…>        a jelzésréteg „poi” rétegébe

Parkoló: nyilvános (nem magán, nem csak vendégeknek), és legfeljebb 300 m-re van egy jelzett turistaúttól. Ahol 600 m-en belül sok
parkoló van (város), ott csak közelről látszik. Tábla: information=guidepost, jelzett út mellett (60 m), vagy hiking=yes címkével.

kimenet.json: {"cc":…, "p":[[osm-azonosító, név, szélesség, hosszúság, távolság a jelzett úttól (m), jelzők, sűrűség], …],
                       "g":[[osm-azonosító, név, szélesség, hosszúság, magasság | null, a tábla száma], …]}
  jelzők: {"f": 1 fizetős | 0 ingyenes, "q": férőhely, "h": legfeljebb ennyi óra}; ami nincs az OSM-ben, az kimarad (az app kiírja, hogy nincs adat)
"""
import json
import math
import os
import re
import sys
from collections import defaultdict

import osmium

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_trails import Rels  # noqa: E402  ugyanaz a jelzettút-szabály, mint a térképen

PARK_M, GUIDE_M, DENSE_M, DENSE_N = 300, 60, 600, 8
CLOSED = {'private', 'no', 'customers', 'permit', 'residents', 'employees', 'delivery', 'military', 'staff', 'members', 'tenants', 'forestry', 'agricultural'}
NOT_LOT = {'garage_boxes', 'carports', 'sheds', 'lane', 'street_side', 'on_kerb', 'half_on_kerb', 'depot', 'layby_hgv'}
CELL = 0.004                    # kb. 440 m: a szomszédos cellák 300 m-es kereséshez elegendők


def dist(a, b):
    return 111320 * math.hypot(a[0] - b[0], (a[1] - b[1]) * math.cos(math.radians(a[0])))


def seg(p, a, b):
    k = math.cos(math.radians(p[0]))
    ax, ay, bx, by = (a[1] - p[1]) * k, a[0] - p[0], (b[1] - p[1]) * k, b[0] - p[0]
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    t = max(0, min(1, -(ax * dx + ay * dy) / l2)) if l2 else 0
    return 111320 * math.hypot(ax + t * dx, ay + t * dy)


def cell(p, w=1.0):
    return math.floor(p[0] / CELL / w), math.floor(p[1] / (CELL * 1.6) / w)


def around(p, w=1.0):
    y, x = cell(p, w)
    return [(y + i, x + j) for i in (-1, 0, 1) for j in (-1, 0, 1)]


class Read(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.p, self.g = [], []

    def add(self, i, t, lat, lon):
        nm = ' '.join((t.get('name:hu') or t.get('name') or '').split())[:60]
        if t.get('information') == 'guidepost':
            m = re.match(r'^\s*(-?\d+(?:[.,]\d+)?)\s*m?\s*$', t.get('ele') or '')
            self.g.append([i, nm, lat, lon, round(float(m[1].replace(',', '.'))) if m else None, (t.get('ref') or '')[:20], t.get('hiking') == 'yes'])
        elif t.get('amenity') == 'parking':
            if t.get('access') in CLOSED or t.get('motor_vehicle') in CLOSED or t.get('motorcar') in CLOSED or t.get('parking') in NOT_LOT:
                return
            f = {}
            if t.get('fee') == 'no':
                f['f'] = 0
            elif t.get('fee'):          # yes, vagy időszakhoz kötött (pl. „Mo-Fr 08:00-18:00”): fizetősnek számít
                f['f'] = 1
            c = t.get('capacity') or ''
            if c.isdigit() and 0 < int(c) < 20000:
                f['q'] = int(c)
            m = re.match(r'^\s*(\d+)\s*(h|hour|hours|hr)\s*$', t.get('maxstay') or '')
            if m:
                f['h'] = int(m[1])
            self.p.append([i, nm, lat, lon, None, f])

    def node(self, n):
        if n.tags and n.location.valid():
            self.add(f'n{n.id}', n.tags, n.location.lat, n.location.lon)

    def way(self, w):
        if not len(w.tags) or w.tags.get('amenity') != 'parking':
            return
        P = [(n.lat, n.lon) for n in w.nodes if n.location.valid()]
        if len(P) > 3 and P[0] == P[-1]:
            P = P[:-1]
        if P:
            self.add(f'w{w.id}', w.tags, sum(a[0] for a in P) / len(P), sum(a[1] for a in P) / len(P))


class Near(osmium.SimpleHandler):
    """A jelzett utak szakaszai közül csak azok, amelyek egy parkoló vagy tábla közelében mennek: minden pont legkisebb távolsága."""

    def __init__(self, rels, pts):
        super().__init__()
        self.rels, self.d, self.grid = rels, {}, defaultdict(list)
        for i, p in pts:
            self.grid[cell(p)].append((i, p))

    def way(self, w):
        if w.id not in self.rels.way_rels:
            return
        P = [(n.lat, n.lon) for n in w.nodes if n.location.valid()]
        for a, b in zip(P, P[1:]):
            n = max(1, math.ceil(dist(a, b) / 300))
            cs = {c for k in range(n + 1) for c in around((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n))}
            for c in cs:
                for i, p in self.grid.get(c, ()):
                    d = seg(p, a, b)
                    if d < self.d.get(i, PARK_M + 1):
                        self.d[i] = d


def thin(L, r, better):
    """r méteren belül egy marad (a jobb)"""
    keep, grid = [], defaultdict(list)
    for x in sorted(L, key=better):
        if any(dist((x[2], x[3]), (y[2], y[3])) < r for c in around((x[2], x[3])) for y in grid.get(c, ())):
            continue
        grid[cell((x[2], x[3]))].append(x)
        keep.append(x)
    return keep


def do_country(src, routes, cc, out):
    r = Read()
    r.apply_file(src, locations=True, idx='flex_mem')
    rels = Rels()
    rels.apply_file(routes)
    n = Near(rels, [(x[0], (x[2], x[3])) for x in r.p + r.g])
    n.apply_file(routes, locations=True, idx='flex_mem')
    # a sűrűséghez minden nyilvános parkoló számít, nem csak a jelzett út melletti
    dense = defaultdict(list)
    for x in r.p:
        dense[cell((x[2], x[3]), 1.5)].append(x)
    P = [x for x in r.p if n.d.get(x[0], 1e9) <= PARK_M]
    P = thin(P, 40, lambda x: (not x[1], -x[5].get('q', 0), x[0]))
    pp = []
    for x in P:
        q = (x[2], x[3])
        k = sum(dist(q, (y[2], y[3])) <= DENSE_M for c in around(q, 1.5) for y in dense.get(c, ()))
        pp.append([x[0], x[1], round(x[2], 6), round(x[3], 6), round(n.d[x[0]]), x[5], int(k > DENSE_N)])
    G = [x for x in r.g if x[6] or n.d.get(x[0], 1e9) <= GUIDE_M]
    G = thin(G, 12, lambda x: (not x[1], x[4] is None, x[0]))
    gg = [[x[0], x[1], round(x[2], 6), round(x[3], 6), x[4], x[5]] for x in G]
    json.dump({'cc': cc, 'p': pp, 'g': gg}, open(out, 'w'), ensure_ascii=False, separators=(',', ':'))
    pc = lambda a, b: f'{100 * a / b:.0f}%' if b else '–'
    print(f'### Parkolók és útjelző táblák – {cc}\n\n| | összes az OSM-ben | az appba kerül | névvel | egyéb |\n|---|---:|---:|---:|---|')
    print(f'| parkoló | {len(r.p)} nyilvános | {len(pp)} (ebből városi: {sum(x[6] for x in pp)}) | {pc(sum(bool(x[1]) for x in pp), len(pp))} | díjadat: {pc(sum("f" in x[5] for x in pp), len(pp))}, férőhely: {pc(sum("q" in x[5] for x in pp), len(pp))} |')
    print(f'| útjelző tábla | {len(r.g)} | {len(gg)} | {pc(sum(bool(x[1]) for x in gg), len(gg))} | magasság: {pc(sum(x[4] is not None for x in gg), len(gg))} |\n')


def do_tiles(out, files):
    seen, n = set(), 0
    with open(out, 'w', encoding='utf-8') as f:
        def put(z, pr, lat, lon):
            if z > 14:                  # a csempék 14-es nagyításig készülnek, a többit az app szűri
                pr['z'], z = z, 14
            f.write(json.dumps({'type': 'Feature', 'tippecanoe': {'minzoom': z}, 'properties': pr,
                                'geometry': {'type': 'Point', 'coordinates': [lon, lat]}}, ensure_ascii=False) + '\n')
        for path in files:
            D = json.load(open(path))
            for i, nm, lat, lon, _, fl, city in D['p']:
                if i in seen:           # a határ menti hely két ország kivágásában is benne lehet
                    continue
                seen.add(i)
                put(16 if city else 12 if nm else 13, {'k': 'parking', **({'n': nm} if nm else {}), **fl}, lat, lon)
                n += 1
            for i, nm, lat, lon, e, ref in D['g']:
                if i in seen:
                    continue
                seen.add(i)
                put(14 if nm else 15, {'k': 'guide', **({'n': nm} if nm else {}), **({'e': e} if e is not None else {}), **({'r': ref} if ref else {})}, lat, lon)
                n += 1
    print(f'{n} parkoló és útjelző tábla a térképre', file=sys.stderr)


if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == 'country' and len(a) == 5:
        do_country(*a[1:])
    elif a and a[0] == 'tiles' and len(a) > 2:
        do_tiles(a[1], a[2:])
    else:
        sys.exit(__doc__)
