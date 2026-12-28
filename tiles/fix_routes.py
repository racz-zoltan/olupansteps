#!/usr/bin/env python3
"""Hiányos turistaút-relációk kiegészítése a saját nevüket viselő útdarabokkal.

  fix_routes.py <relációk.osm.pbf> <nevesített ösvények.osm.pbf> <kimenet.osm.pbf> [kód]

Az OSM-ben előfordul, hogy egy útvonal-relációból kimarad egy közbülső darab (pl. az út kettévágásakor), pedig maga az út
ugyanazt a nevet viseli (Izland: Laugavegur). Ilyenkor a térképen a jelzett vonal megszakad.
Csak akkor egészítünk ki, ha MINDEN igaz:
  – az útdarab neve egyezik a reláció nevével (vagy a név a reláció nevének kettőspont, zárójel előtti része),
  – nem tagja a relációnak (változatként sem),
  – az ilyen útdarabokból álló lánc a reláció két különböző szabad végét köti össze,
  – a lánc legfeljebb 3 km.
Más nevű vagy névtelen úttal nem hidalunk át semmit: ott a térképen marad a szakadás.
"""
import math
import re
import sys
from collections import defaultdict

import osmium

MAXL = 3000
norm = lambda s: re.sub(r'\s+', ' ', (s or '').strip().lower())


def hav(a, b):
    k = math.cos(math.radians((a[0] + b[0]) / 2))
    return math.hypot(a[0] - b[0], (a[1] - b[1]) * k) * 111320


class RelRead(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.rel, self.wn = {}, {}

    def relation(self, r):
        t = r.tags
        if t.get('type') == 'route' and t.get('route') in ('hiking', 'foot') and t.get('name') and t.get('state') not in ('proposed', 'disused', 'abandoned'):
            n = norm(t['name'])
            self.rel[r.id] = ({n, norm(re.split(r'[:(]', n)[0])} - {''}, [m.ref for m in r.members if m.type == 'w'],
                              {m.ref for m in r.members if m.type == 'w' and m.role in ('alternative', 'excursion', 'approach', 'connection')}, t['name'])

    def way(self, w):
        if len(w.nodes) > 1:
            self.wn[w.id] = [n.ref for n in w.nodes]


class NameRead(osmium.SimpleHandler):
    def __init__(self, names):
        super().__init__()
        self.names, self.by = names, defaultdict(dict)

    def way(self, w):
        n = norm(w.tags.get('name'))
        if n in self.names and len(w.nodes) > 1 and w.tags.get('foot') != 'no' and w.tags.get('access') not in ('no', 'private'):
            try:
                P = [(x.lat, x.lon) for x in w.nodes]
            except osmium.InvalidLocationError:
                return
            self.by[n][w.id] = ([x.ref for x in w.nodes], sum(hav(a, b) for a, b in zip(P, P[1:])))


def chains(main, cand):
    """A relációból hiányzó, két szabad véget összekötő láncok: [(út-azonosítók, hossz)]"""
    use = defaultdict(int)
    for nd in main:
        for i, x in enumerate(nd):
            use[x] += 1 if i in (0, len(nd) - 1) else 2
    loose = {x for nd in main for x in (nd[0], nd[-1]) if use[x] == 1}
    # összefüggő darabok: csak két KÜLÖNBÖZŐ darab közé teszünk hidat
    par = {}

    def root(x):
        while par.setdefault(x, x) != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    for nd in main:
        for x in nd[1:]:
            par[root(x)] = root(nd[0])
    at = defaultdict(list)
    for w, (nd, d) in cand.items():
        at[nd[0]].append((w, nd[-1], d))
        at[nd[-1]].append((w, nd[0], d))
    out = []
    for s in sorted(loose):
        best, Q = {s: (0, [])}, [(0, s, [])]
        while Q:
            Q.sort()
            d, u, L = Q.pop(0)
            if u != s and u in loose and root(u) != root(s):
                out.append((L, d))
                par[root(u)] = root(s)
                break
            if u != s and use.get(u):
                continue
            for w, v, x in at.get(u, ()):
                if w not in L and d + x <= MAXL and (v not in best or d + x < best[v][0]):
                    best[v] = (d + x, L + [w])
                    Q.append((d + x, v, L + [w]))
    return out


def main():
    src, named, dst = sys.argv[1:4]
    cc = sys.argv[4] if len(sys.argv) > 4 else ''
    r = RelRead()
    r.apply_file(src)
    n = NameRead({x for v in r.rel.values() for x in v[0]})
    n.apply_file(named, locations=True)
    add, md = {}, []
    for rid, (names, W, side, nm) in r.rel.items():
        cand = {w: v for x in names for w, v in n.by.get(x, {}).items() if w not in W}
        mainw = [r.wn[w] for w in W if w not in side and w in r.wn]
        if not cand or not mainw:
            continue
        C = chains(mainw, cand)
        if C:
            add[rid] = [w for L, _ in C for w in L]
            md.append((nm, rid, C))
    want = {w for L in add.values() for w in L}
    nodes = {x for v in n.by.values() for w, (nd, _) in v.items() if w in want for x in nd}
    # kiírás a szokásos sorrendben (pontok, utak, relációk azonosító szerint): az eredeti fájl + a hiányzó utak és pontjaik
    Wy = {}
    # a pontok helyét külön jegyezzük meg (az osmium-objektumok csak a visszahívásban élnek)
    loc = {}

    class Loc(osmium.SimpleHandler):
        def node(self, o):
            if o.id in nodes:
                loc[o.id] = (o.location.lon, o.location.lat, dict(o.tags), o.version)

        def way(self, o):
            if o.id in want:
                Wy[o.id] = ([x.ref for x in o.nodes], dict(o.tags), o.version)
    Loc().apply_file(named)
    mut = osmium.osm.mutable
    wr = osmium.SimpleWriter(dst, overwrite=True)
    pn, pw = sorted(loc), sorted(Wy)

    def flush(L, upto, fn):
        while L and (upto is None or L[0] <= upto):
            i = L.pop(0)
            if upto is None or i != upto:     # ha az eredetiben is megvan, az marad
                fn(i)
    wn = lambda i: wr.add_node(mut.Node(id=i, location=loc[i][:2], tags=loc[i][2], version=loc[i][3] or 1))
    ww = lambda i: wr.add_way(mut.Way(id=i, nodes=Wy[i][0], tags=Wy[i][1], version=Wy[i][2] or 1))

    class Copy(osmium.SimpleHandler):
        def node(self, o):
            flush(pn, o.id, wn)
            wr.add_node(o)

        def way(self, o):
            flush(pn, None, wn)
            flush(pw, o.id, ww)
            wr.add_way(o)

        def relation(self, o):
            flush(pn, None, wn)
            flush(pw, None, ww)
            if o.id in add:
                M = [(m.type, m.ref, m.role) for m in o.members] + [('w', w, '') for w in add[o.id]]
                wr.add_relation(o.replace(members=M))
            else:
                wr.add_relation(o)
    Copy().apply_file(src)
    flush(pn, None, wn)
    flush(pw, None, ww)
    wr.close()
    print(f'### Kiegészített turistautak – {cc}\n\n' + (''.join(f'- {nm} (reláció {i}): {len(C)} hiány, ' + ', '.join(f'{d:.0f} m (út {", ".join(map(str, L))})' for L, d in C) + '\n' for nm, i, C in sorted(md)[:60]) or 'Nem kellett kiegészíteni.\n')
          + (f'\n…és még {len(md) - 60}\n' if len(md) > 60 else ''))


if __name__ == '__main__':
    main()
