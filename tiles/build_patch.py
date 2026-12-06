#!/usr/bin/env python3
"""Napi összesített javítócsomag egy országra (Túraterv).

A heti úthálózat (graph-<cc>-<ver>.bin) óta a Geofabrik napi változásfájljaiban (.osc.gz) lezárt, építés alá került,
gyalogosan tiltottá vált vagy törölt utak listája, valamint a visszatérő korlátozások (tiles/restrictions.json).
Összesített: mindig a heti alap óta történt összes változást tartalmazza, így aki napokig nem nyitotta meg az appot,
annak is elég ezt az egy fájlt letöltenie. Új utakat nem ad hozzá (azok a következő heti csomaggal jönnek).

használat: build_patch.py graph.bin <országkód> <alapverzió> restrictions.json kimenet.json változás1.osc.gz [változás2.osc.gz …]
  (a változásfájlok növekvő sorszám szerint: a későbbi állapot az érvényes)
"""
import gzip, json, os, struct, sys, time

import osmium

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_graph import walkable  # noqa: E402  ugyanaz a járhatósági szabály, mint a heti hálózatnál


def base_ways(path):
    b = open(path, 'rb').read()
    hl = struct.unpack('<I', b[4:8])[0]
    h = json.loads(b[8:8 + hl])
    ids = set()
    for v in h['cells'].values():
        off, ln = v[0], v[1]
        c = json.loads(gzip.decompress(b[8 + hl + off:8 + hl + off + ln]))
        for w in c.get('w', ()):   # a „rels” álcellában nincs út
            if w[0] > 0:
                ids.add(w[0])
    return ids


def reason(t):
    if t.get('highway') == 'construction' or t.get('construction'):
        return 'construction'
    if t.get('access') in ('no', 'private') or t.get('foot') in ('no', 'private'):
        return 'access'
    if not t.get('highway') and t.get('route') != 'ferry':
        return 'removed'
    return 'closed'


class C(osmium.SimpleHandler):
    def __init__(self, ids):
        super().__init__()
        self.ids, self.state = ids, {}

    def way(self, w):
        if w.id not in self.ids:
            return
        if w.deleted:
            self.state[w.id] = 'deleted'
            return
        t = {k: v for k, v in w.tags}
        self.state[w.id] = None if walkable(t) else reason(t)   # None: (újra) járható, nem kell tiltani


def main():
    g, cc, base, restr, out, *oscs = sys.argv[1:]
    ids = base_ways(g)
    h = C(ids)
    for f in oscs:
        h.apply_file(f)
    blocked = {str(k): v for k, v in sorted(h.state.items()) if v}
    try:
        R = json.load(open(restr)).get('items', [])
    except Exception:
        R = []
    R = [r for r in R if r.get('cc') in (None, cc)]
    patch = {'v': 1, 'cc': cc, 'base': base, 'built': time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime()),
             'days': len(oscs), 'blocked': blocked, 'restrictions': R}
    json.dump(patch, open(out, 'w'), ensure_ascii=False, separators=(',', ':'))
    print(f'{cc}: {len(ids)} út az alapban, {len(oscs)} napi változásfájl, {len(blocked)} lezárt/törölt út, {len(R)} visszatérő korlátozás → {out}')


if __name__ == '__main__':
    main()
