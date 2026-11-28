#!/usr/bin/env python3
"""Offline helykereső jegyzék egy országra (Túraterv): települések, csúcsok, kilátók, források, menedékházak, megállók.

használat: build_places.py ország.osm.pbf places-<cc>.json.gz
Kimenet (gzip-pelt JSON): {"v":1,"p":[[név, lat*1e5, lon*1e5, fajta, település], …]}
A „település” a legközelebbi falu/város neve (nem települési helyeknél), hogy a találatlistában meg lehessen különböztetni
az azonos nevű helyeket (pl. több „Kálvária” vagy „Szent István-forrás”).
"""
import gzip, json, math, sys
from collections import defaultdict

import osmium

PLACE = {'city': 'city', 'town': 'town', 'village': 'village', 'hamlet': 'hamlet', 'suburb': 'suburb', 'quarter': 'suburb',
         'neighbourhood': 'suburb', 'isolated_dwelling': 'locality', 'locality': 'locality'}


def kind(t):
    p = t.get('place')
    if p in PLACE:
        return PLACE[p]
    n = t.get('natural')
    if n in ('peak', 'saddle', 'spring', 'cave_entrance', 'volcano'):
        return n
    tr = t.get('tourism')
    if tr in ('viewpoint', 'alpine_hut', 'wilderness_hut', 'camp_site', 'attraction', 'museum'):
        return tr
    if t.get('amenity') == 'shelter':
        return 'shelter'
    r = t.get('railway')
    if r in ('station', 'halt'):
        return 'station'
    if t.get('highway') == 'bus_stop' or (t.get('public_transport') == 'platform' and t.get('bus') == 'yes'):
        return 'bus'
    if t.get('amenity') == 'ferry_terminal':
        return 'ferry'
    h = t.get('historic')
    if h in ('castle', 'ruins', 'fort'):
        return h
    return None


class H(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.items = []

    def node(self, n):
        t = n.tags
        nm = t.get('name:hu') or t.get('name')
        if not nm:
            return
        k = kind(t)
        if k and n.location.valid():
            self.items.append([nm, round(n.location.lat * 1e5), round(n.location.lon * 1e5), k])


def main():
    src, out = sys.argv[1:3]
    h = H()
    h.apply_file(src)
    # a legközelebbi település (rácsos kereséssel)
    towns = [x for x in h.items if x[3] in ('city', 'town', 'village')]
    grid = defaultdict(list)
    for x in towns:
        grid[(x[1] // 5000, x[2] // 5000)].append(x)
    def near(la, lo):
        best, bd = '', 1e18
        gy, gx = la // 5000, lo // 5000
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                for t in grid.get((gy + dy, gx + dx), ()):
                    d = (t[1] - la) ** 2 + ((t[2] - lo) * math.cos(math.radians(la / 1e5))) ** 2
                    if d < bd:
                        bd, best = d, t[0]
        return best
    seen, res = set(), []
    for x in h.items:
        key = (x[0], x[1] // 50, x[2] // 50, x[3])   # ugyanaz a hely kétszer (pl. megálló két oldala): egyszer
        if key in seen:
            continue
        seen.add(key)
        res.append(x + ([''] if x[3] in PLACE.values() else [near(x[1], x[2])]))
    data = json.dumps({'v': 1, 'p': res}, ensure_ascii=False, separators=(',', ':')).encode()
    with open(out, 'wb') as f:
        f.write(gzip.compress(data, 9))
    print(f'{out}: {len(res)} hely, {len(data) / 1e6:.1f} MB → tömörítve {len(gzip.compress(data, 9)) / 1e6:.1f} MB')


if __name__ == '__main__':
    main()
