#!/usr/bin/env python3
"""Turistajelzés-réteg az OSM-ből (Túraterv).

Bemenet: OSM PBF, amiben a hiking/foot útvonal-relációk és a tagjaik (utak, pontok) vannak
         (osmium tags-filter ... r/route=hiking,foot).
Kimenet: soronként egy GeoJSON Feature (GeoJSONSeq) a tippecanoe-nak.

Minden út (way) annyiszor kerül ki, ahány jelzett útvonal fut rajta; az "o" tulajdonság az
egymás melletti eltolás sorszáma (pl. kék és piros sáv ugyanazon az úton: -0.5 és +0.5).
Tulajdonságok – ugyanazok, mint az app saját (Overpass-ból épített) rétegében:
  c    a jelzés színe (#rrggbb)        mk   szín_alak, pl. blue_bar, red_cross (ikonhoz)
  lab  rövid betűjel, pl. K, P+, Z▲    d    1 = szaggatott vonal (nem sáv jelzés)
  o    eltolás sorszáma                 rank 4 országos/nemz., 3 regionális, 2 helyi, 1 egyéb
  name az útvonal neve (pl. Országos Kéktúra)
"""
import json
import sys

import osmium

TC = {'blue': ('#1f5fd6', 'K'), 'red': ('#d62828', 'P'), 'yellow': ('#d9a400', 'S'),
      'green': ('#23913a', 'Z'), 'black': ('#333333', 'F'), 'white': ('#777777', '')}
TSH = {'bar': ('', 0), 'cross': ('+', 1), 'triangle': ('▲', 1), 'L': ('L', 1), 'circle': ('●', 1),
       'turned_T': ('T', 1), 'stripe': ('', 0), 'dot': ('●', 1)}
RANK = {'iwn': 4, 'nwn': 4, 'rwn': 3, 'lwn': 2}
COLOR_ORDER = ['blue', 'red', 'yellow', 'green', 'black', 'white']


def mark(tags):
    sym = (tags.get('osmc:symbol') or '').split(':')
    fg = (sym[2] if len(sym) > 2 else '').split('_')
    col = fg[0] if fg[0] in TC else (sym[0] if sym and sym[0] in TC else '')
    shape = '_'.join(fg[1:]) or 'bar'
    if not col:
        return None
    sh = TSH.get(shape, ('', 0))
    return {'c': TC[col][0], 'mk': f'{col}_{shape}', 'lab': TC[col][1] + sh[0], 'd': sh[1],
            'col': col, 'shape': shape}


class Rels(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.rels = {}          # rel id -> props
        self.way_rels = {}      # way id -> [rel id]

    def relation(self, r):
        t = dict(r.tags)
        if t.get('route') not in ('hiking', 'foot'):
            return
        m = mark(t)
        if not m:
            return
        m['rank'] = RANK.get(t.get('network', ''), 1)
        m['name'] = t.get('name') or t.get('ref') or ''
        self.rels[r.id] = m
        for mem in r.members:
            if mem.type == 'w':
                self.way_rels.setdefault(mem.ref, []).append(r.id)


class Ways(osmium.SimpleHandler):
    def __init__(self, rels, out):
        super().__init__()
        self.rels, self.out, self.n = rels, out, 0

    def way(self, w):
        ids = self.rels.way_rels.get(w.id)
        if not ids:
            return
        try:
            coords = [[round(n.lon, 6), round(n.lat, 6)] for n in w.nodes]
        except osmium.InvalidLocationError:
            return
        if len(coords) < 2:
            return
        # ugyanaz a jelzés kétszer (pl. két szakasz-reláció) csak egyszer kell
        uniq, seen = [], set()
        for rid in ids:
            m = self.rels.rels[rid]
            if m['mk'] in seen:
                continue
            seen.add(m['mk'])
            uniq.append(m)
        # állandó sorrend, hogy a szomszédos utakon ne cseréljenek oldalt a vonalak
        uniq.sort(key=lambda m: (-m['rank'], COLOR_ORDER.index(m['col']), m['shape']))
        k = len(uniq)
        for i, m in enumerate(uniq):
            props = {'c': m['c'], 'mk': m['mk'], 'lab': m['lab'], 'd': m['d'], 'o': i - (k - 1) / 2,
                     'rank': m['rank'], 'name': m['name']}
            self.out.write(json.dumps({'type': 'Feature', 'properties': props,
                                       'geometry': {'type': 'LineString', 'coordinates': coords}},
                                      ensure_ascii=False) + '\n')
            self.n += 1


def main():
    src, dst = sys.argv[1], sys.argv[2]
    rels = Rels()
    rels.apply_file(src)
    print(f'{len(rels.rels)} jelzett útvonal, {len(rels.way_rels)} út', file=sys.stderr)
    with open(dst, 'w', encoding='utf-8') as out:
        ways = Ways(rels, out)
        ways.apply_file(src, locations=True)
    print(f'{ways.n} vonal kiírva', file=sys.stderr)


if __name__ == '__main__':
    main()
