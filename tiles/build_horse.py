#!/usr/bin/env python3
"""Lovas réteg az OSM-ből (Séta / Túraterv): vonalak és pontok egy GeoJSONSeq-fájlba (tippecanoe -L horse:...).

használat: build_horse.py horse.osm.pbf horse.geojsonseq

A bemenet a tiles.yml lovas szűrése (bridleway, horse=*, horse_scale=*, route=horse, lovas pontok, a hivatkozott
vonalakkal és pontokkal). Kimenet, tulajdonságok:
  vonalak  t  'r' jelzett lovas útvonal (route=horse) tagja: name, rank (3 nemzetközi/országos, 2 regionális, 1 helyi/egyéb)
              'b' lovaglóút vagy kijelölt lovas út (highway=bridleway, horse=designated/official)
              'x' lóval tilos vagy nem ajánlott út (horse=no, private, unsuitable, discouraged, dismount …)
           s  horse_scale csoport (1 common/demanding, 2 difficult, 3 critical/dangerous/impossible), ha meg van adva
  pontok   p  water (itatóhely), riding (lovarda), hall (lovardacsarnok), arena (lovaspálya), hitch (kikötő),
              feed (etetőhely), board (lóelhelyezés), stay (lovat is fogadó szállás); n: név, ha van
Egy út, amely jelzett lovas útvonal tagja, csak 'r'-ként kerül ki (a lovaglóút jelölést a rajz úgyis tartalmazza).
"""
import json
import sys

import osmium

NO = {'no', 'private', 'unsuitable', 'discouraged', 'dismount', 'critical', 'forestry', 'agricultural', 'delivery'}
HSCALE = {'common': 1, 'demanding': 1, 'difficult': 2, 'critical': 3, 'dangerous': 3, 'impossible': 3}
STAY = {'hotel', 'guest_house', 'hostel', 'motel', 'chalet', 'apartment', 'camp_site', 'alpine_hut', 'wilderness_hut'}
RANK = {'ihn': 3, 'nhn': 3, 'rhn': 2}
PMIN = {'water': 12, 'riding': 12, 'board': 12, 'stay': 13, 'feed': 13, 'hall': 13, 'arena': 14, 'hitch': 14}


def poi(t):
    a, le = t.get('amenity'), t.get('leisure')
    if le == 'horse_riding':
        return 'riding'
    if a == 'animal_boarding' and 'horse' in (t.get('animal_boarding') or '').split(';'):
        return 'board'
    if a == 'hitching_post':
        return 'hitch'
    if a == 'watering_place':
        return 'water'
    if a == 'feeding_place' and 'horse' in (t.get('feeding:for') or '').split(';'):
        return 'feed'
    if t.get('building') == 'riding_hall':
        return 'hall'
    if le == 'pitch' and 'equestrian' in (t.get('sport') or '').split(';'):
        return 'arena'
    if t.get('tourism') in STAY and t.get('horse') in ('yes', 'designated'):
        return 'stay'
    return None


class Rels(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.wr = {}   # út id -> (név, rang) a legmagasabb rangú lovas útvonalból

    def relation(self, r):
        t = r.tags
        if t.get('type') != 'route' or t.get('route') != 'horse' or t.get('state') in ('proposed', 'disused', 'abandoned'):
            return
        rk = RANK.get(t.get('network', ''), 1)
        nm = t.get('name') or t.get('ref') or ''
        for m in r.members:
            if m.type == 'w':
                old = self.wr.get(m.ref)
                if old is None or rk > old[1]:
                    self.wr[m.ref] = (nm, rk)


class Out(osmium.SimpleHandler):
    def __init__(self, rels, f):
        super().__init__()
        self.rels, self.f, self.n = rels, f, {}

    def put(self, geom, props, minz=None):
        o = {'type': 'Feature', 'properties': props, 'geometry': geom}
        if minz:
            o['tippecanoe'] = {'minzoom': minz}
        self.f.write(json.dumps(o, ensure_ascii=False, separators=(',', ':')) + '\n')
        k = props.get('t') or props.get('p')
        self.n[k] = self.n.get(k, 0) + 1

    def node(self, n):
        k = poi(n.tags)
        if k:
            p = {'p': k}
            if n.tags.get('name'):
                p['n'] = n.tags['name']
            self.put({'type': 'Point', 'coordinates': [round(n.lon, 6), round(n.lat, 6)]}, p, PMIN[k])

    def way(self, w):
        t = w.tags
        try:
            c = [[round(x.lon, 6), round(x.lat, 6)] for x in w.nodes]
        except osmium.InvalidLocationError:
            return
        if len(c) < 2:
            return
        k = poi(t)
        if k:
            # terület (lovarda, pálya, csarnok): a pontjai átlaga elég a jelölőhöz
            p = {'p': k}
            if t.get('name'):
                p['n'] = t['name']
            pts = c[:-1] if c[0] == c[-1] and len(c) > 2 else c
            self.put({'type': 'Point', 'coordinates': [round(sum(x[0] for x in pts) / len(pts), 6),
                                                       round(sum(x[1] for x in pts) / len(pts), 6)]}, p, PMIN[k])
            return
        if not t.get('highway'):
            return
        h = (t.get('horse') or '').strip().lower()
        s = HSCALE.get(t.get('horse_scale', ''), 0)
        g = {'type': 'LineString', 'coordinates': c}
        rel = self.rels.wr.get(w.id)
        if rel:
            p = {'t': 'r', 'rank': rel[1]}
            if rel[0]:
                p['name'] = rel[0]
        elif h in NO:
            p = {'t': 'x'}
        elif t.get('highway') == 'bridleway' or h in ('designated', 'official'):
            p = {'t': 'b'}
        else:
            return
        if s:
            p['s'] = s
        self.put(g, p, 10 if p['t'] == 'r' else 12)


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    r = Rels()
    r.apply_file(sys.argv[1])
    with open(sys.argv[2], 'w', encoding='utf-8') as f:
        o = Out(r, f)
        o.apply_file(sys.argv[1], locations=True)
    print('lovas réteg: ' + ', '.join(f'{k}: {v}' for k, v in sorted(o.n.items())), file=sys.stderr)


if __name__ == '__main__':
    main()
