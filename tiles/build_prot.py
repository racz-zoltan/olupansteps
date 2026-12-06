#!/usr/bin/env python3
"""Védett természeti területek a jelzésréteghez (OSM).

Használat:  build_prot.py <bemenet.osm.pbf> <területek.geojsonseq> <címkepontok.geojsonseq>

Bemenet: boundary=protected_area / boundary=national_park / leisure=nature_reserve vonalak és multipoligon-relációk
(a hivatkozott vonalakkal, pontokkal együtt, ahogy az osmium tags-filter alapból kiírja).

Kimenet:
  területek (a csempe „prot” rétege): poligonok, tulajdonságok:
      c   osztály: np nemzeti park, tvk tájvédelmi körzet, tt természetvédelmi terület,
                   fv fokozottan védett terület, er erdőrezervátum
      n   név (ha van)
  címkepontok (a csempe „poi” rétegébe kerülnek, k=prot): a terület belsejében egy pont a névvel és az osztállyal (pc)

A Natura 2000 és a nem természetvédelmi (pl. vízbázis-) védelem kimarad: túl nagy, és nem erről szól a túra.
"""
import json
import sys

import osmium
from shapely import wkb
from shapely.geometry import mapping

WKB = osmium.geom.WKBFactory()


def pclass(t):
    pt = (t.get('protection_title') or '').lower()
    nm = (t.get('name:hu') or t.get('name') or '').lower()
    pc = (t.get('protect_class') or '').strip()
    if pc in ('97', '98', '99') or 'natura' in pt or 'natura 2000' in nm:
        return None
    if t.get('boundary') == 'national_park' or pc == '2' or 'nemzeti park' in pt:
        return 'np'
    if 'fokozottan' in pt or 'fokozottan' in nm:
        return 'fv'
    if 'erdőrezervátum' in pt or 'erdőrezervátum' in nm:
        return 'er'
    if 'tájvédelmi' in pt or 'tájvédelmi' in nm or pc == '5':
        return 'tvk'
    if t.get('leisure') == 'nature_reserve' or pc in ('1', '1a', '1b', '3', '4', '6') or 'természetvédelmi' in pt or 'természetvédelmi' in nm:
        return 'tt'
    return None


class H(osmium.SimpleHandler):
    def __init__(self, fa, fp):
        super().__init__()
        self.fa, self.fp, self.n, self.seen = fa, fp, 0, set()

    def area(self, a):
        t = {k.k: k.v for k in a.tags}
        c = pclass(t)
        if not c:
            return
        try:
            g = wkb.loads(WKB.create_multipolygon(a), hex=True)
        except Exception:
            return
        if g.is_empty:
            return
        g = g.simplify(0.00015, preserve_topology=True)
        if g.is_empty:
            return
        name = t.get('name:hu') or t.get('name') or ''
        # km²-ben, durván (47° szélességen)
        km2 = g.area * 111.3 * 75.9
        key = (name, round(g.centroid.x, 3), round(g.centroid.y, 3))
        if key in self.seen:
            return
        self.seen.add(key)
        rnd = lambda o: json.loads(json.dumps(o), parse_float=lambda x: round(float(x), 5))
        z = 7 if c == 'np' or km2 > 150 else 8 if km2 > 30 else 10 if km2 > 2 else 11
        props = {'c': c}
        if name:
            props['n'] = name
        self.fa.write(json.dumps({'type': 'Feature', 'tippecanoe': {'minzoom': z}, 'properties': props, 'geometry': rnd(mapping(g))}, ensure_ascii=False) + '\n')
        if name:
            p = g.representative_point()
            pz = 9 if km2 > 30 else 11 if km2 > 2 else 12
            self.fp.write(json.dumps({'type': 'Feature', 'tippecanoe': {'minzoom': pz}, 'properties': {'k': 'prot', 'pc': c, 'n': name},
                                      'geometry': {'type': 'Point', 'coordinates': [round(p.x, 5), round(p.y, 5)]}}, ensure_ascii=False) + '\n')
        self.n += 1


def main():
    src, out_a, out_p = sys.argv[1:4]
    with open(out_a, 'w') as fa, open(out_p, 'w') as fp:
        h = H(fa, fp)
        h.apply_file(src, locations=True)
    print(f'{h.n} védett terület kiírva')


if __name__ == '__main__':
    main()
