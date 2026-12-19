#!/usr/bin/env python3
"""Azonos azonosítójú OSM-objektumok közül csak a legújabb változat marad.

Ha az egyik ország friss kivonatát egy másik ország előző futásból mentett (régebbi) kivonatával vonjuk össze,
a határon átnyúló utak, relációk kétféle változatban is bekerülnek (az `osmium merge` csak a teljesen azonos
változatot tartja meg egyszer). A pyosmium helyindexe ezt nem tűri („Way ID twice in input”).
Az `osmium merge` kimenete típus, azonosító és változat szerint rendezett, így az utolsó előfordulás a legújabb.

használat: dedup_osm.py <bemenet.osm.pbf> <kimenet.osm.pbf>
"""
import os
import sys

import osmium
from osmium.osm import mutable


class Dedup(osmium.SimpleHandler):
    def __init__(self, w):
        super().__init__()
        self.w = w
        self.p = None
        self.drop = 0

    def put(self, kind, oid, obj):
        if self.p is not None:
            if self.p[0] == kind and self.p[1] == oid:
                self.drop += 1
            else:
                self.flush()
        self.p = (kind, oid, obj)

    def flush(self):
        if self.p is not None:
            kind, _, obj = self.p
            getattr(self.w, 'add_' + kind)(obj)
            self.p = None

    def node(self, n):
        loc = osmium.osm.Location(n.location.lon, n.location.lat) if n.location.valid() else osmium.osm.Location()
        self.put('node', n.id, mutable.Node(id=n.id, version=n.version, location=loc, tags=dict(n.tags)))

    def way(self, w):
        self.put('way', w.id, mutable.Way(id=w.id, version=w.version, nodes=[r.ref for r in w.nodes], tags=dict(w.tags)))

    def relation(self, r):
        self.put('relation', r.id, mutable.Relation(id=r.id, version=r.version,
                                                    members=[(m.type, m.ref, m.role) for m in r.members], tags=dict(r.tags)))


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, out = sys.argv[1:3]
    if os.path.exists(out):
        os.remove(out)
    w = osmium.SimpleWriter(out)
    h = Dedup(w)
    h.apply_file(src)
    h.flush()
    w.close()
    print(f'{out}: {h.drop} régebbi ismétlődő változat elhagyva', flush=True)


if __name__ == '__main__':
    main()
