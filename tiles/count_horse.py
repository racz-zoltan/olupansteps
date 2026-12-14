#!/usr/bin/env python3
"""Lovas adatok számlálása egy ország szűrt OSM-kivonatában (felmérés a lovas réteg előtt).

használat: count_horse.py horse-<ország>.osm.pbf <ország> [kimenet.json]

A bemenet az a kis kivonat, amelyet a tiles.yml az országos fájlból szűr (lovas címkék, a hivatkozott
vonalakkal és pontokkal). Semmit nem épít, csak megszámolja, mennyi lovas adat van:
  - utak: highway=bridleway, a horse=* értékei, a horse_scale=* értékei (darab és km);
  - jelzett lovas útvonalak: route=horse relációk (hálózat szerint, hosszal, a leghosszabbak nevével);
  - pontok: lovarda, lóelhelyezés, kikötő, itató, etetőhely, lovardacsarnok, lovas szállás.
A táblázatot Markdownként írja ki (a munkafolyamat összefoglalójába), a számokat JSON-ba is.
"""
import json
import sys

import osmium
from osmium.geom import haversine_distance

STAY = {'hotel', 'guest_house', 'hostel', 'motel', 'chalet', 'apartment', 'camp_site', 'alpine_hut', 'wilderness_hut'}


def poi_kind(t):
    """A lovas pont fajtája, vagy None."""
    a, le = t.get('amenity'), t.get('leisure')
    if le == 'horse_riding':
        return 'lovarda'
    if a == 'animal_boarding' and 'horse' in (t.get('animal_boarding') or '').split(';'):
        return 'lóelhelyezés'
    if a == 'hitching_post':
        return 'kikötő'
    if a == 'watering_place':
        return 'itatóhely'
    if a == 'feeding_place' and 'horse' in (t.get('feeding:for') or '').split(';'):
        return 'etetőhely'
    if t.get('building') == 'riding_hall':
        return 'lovardacsarnok'
    if le == 'pitch' and 'equestrian' in (t.get('sport') or '').split(';'):
        return 'lovaspálya'
    if t.get('tourism') in STAY and t.get('horse') in ('yes', 'designated'):
        return 'lovas szállás'
    return None


class Routes(osmium.SimpleHandler):
    """1. menet: a route=horse relációk és a tagjaik."""

    def __init__(self):
        super().__init__()
        self.routes = []
        self.member = set()

    def relation(self, r):
        t = r.tags
        if t.get('type') == 'route' and t.get('route') == 'horse':
            ways = [m.ref for m in r.members if m.type == 'w']
            self.routes.append({'id': r.id, 'name': t.get('name', ''), 'network': t.get('network', '–'), 'ways': ways})
            self.member.update(ways)


class Count(osmium.SimpleHandler):
    """2. menet: utak hossza és a pontok."""

    def __init__(self, member):
        super().__init__()
        self.member = member
        self.wlen = {}
        self.km = {}
        self.n = {}
        self.poi = {}

    def add(self, key, m):
        self.km[key] = self.km.get(key, 0) + m
        self.n[key] = self.n.get(key, 0) + 1

    def node(self, n):
        k = poi_kind(n.tags)
        if k:
            self.poi[k] = self.poi.get(k, 0) + 1

    def way(self, w):
        t = w.tags
        k = poi_kind(t)
        if k:
            self.poi[k] = self.poi.get(k, 0) + 1
        try:
            m = haversine_distance(w.nodes)
        except osmium.InvalidLocationError:
            m = 0
        if w.id in self.member:
            self.wlen[w.id] = m
        hw = t.get('highway')
        if not hw:
            return
        if hw == 'bridleway':
            self.add('highway=bridleway', m)
        h = t.get('horse')
        if h:
            self.add(f'horse={h}', m)
        hs = t.get('horse_scale')
        if hs:
            self.add(f'horse_scale={hs}', m)
        if h == 'no' and hw in ('track', 'path'):
            self.add(f'horse=no ({hw})', m)

    def area(self, a):  # a relációval megadott területeket (pl. lovarda multipoligon) is számoljuk
        if a.from_way():
            return
        k = poi_kind(a.tags)
        if k:
            self.poi[k] = self.poi.get(k, 0) + 1


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        sys.exit(__doc__)
    path, cc = a[0], a[1]
    r = Routes()
    r.apply_file(path)
    c = Count(r.member)
    c.apply_file(path, locations=True)

    nets = {}
    routes = []
    for x in r.routes:
        km = sum(c.wlen.get(w, 0) for w in x['ways']) / 1000
        nets.setdefault(x['network'], [0, 0.0])
        nets[x['network']][0] += 1
        nets[x['network']][1] += km
        routes.append((km, x['name'] or f"(névtelen, r{x['id']})"))
    routes.sort(reverse=True)

    out = {
        'country': cc,
        'ways': {k: {'db': c.n[k], 'km': round(c.km[k] / 1000, 1)} for k in sorted(c.km)},
        'routes': {k: {'db': v[0], 'km': round(v[1], 1)} for k, v in sorted(nets.items())},
        'routes_total': {'db': len(r.routes), 'km': round(sum(v[1] for v in nets.values()), 1)},
        'longest': [{'name': n, 'km': round(k, 1)} for k, n in routes[:15]],
        'pois': dict(sorted(c.poi.items())),
    }

    L = [f'### Lovas adatok – {cc}', '', '| Utak | darab | km |', '|---|---:|---:|']
    L += [f"| `{k}` | {v['db']} | {v['km']} |" for k, v in out['ways'].items()] or ['| (nincs) | 0 | 0 |']
    L += ['', f"**Jelzett lovas útvonalak (route=horse):** {out['routes_total']['db']} db, {out['routes_total']['km']} km", '']
    if nets:
        L += ['| Hálózat | darab | km |', '|---|---:|---:|']
        L += [f"| {k} | {v['db']} | {v['km']} |" for k, v in out['routes'].items()]
        L += ['', 'Leghosszabbak: ' + '; '.join(f"{x['name']} ({x['km']} km)" for x in out['longest'][:10]), '']
    L += ['| Pontok | darab |', '|---|---:|']
    L += [f'| {k} | {v} |' for k, v in out['pois'].items()] or ['| (nincs) | 0 |']
    print('\n'.join(L) + '\n')
    if len(a) > 2:
        with open(a[2], 'w') as f:
            json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
