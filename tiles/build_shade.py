#!/usr/bin/env python3
"""Erdőárnyék-táblázat egy országra (külön munkafolyamatban: .github/workflows/shade.yml).

Az utak erdős hányada (0–3) OSM-útazonosítónként. A heti gráfépítés (build_graph.py) ezt a kész táblázatot
olvassa be, így az erdő-sokszögek nagy memóriaigénye nem terheli a heti futást.

Használat: build_shade.py hw.osm.pbf wood.osm.pbf CC kimenet.shd
Formátum: b'SHD1', uint32 darabszám, int64 útazonosítók (növekvő), uint8 szintek (1–3; a 0 nincs benne).
"""
import struct
import sys
import time

import numpy as np
import osmium
import shapely

from build_graph import hav, is_wood, military_polys, peak_mb, walkable

STEP_M = 30        # ~30 m-enként vett pontok, mint a gráf megtartott pontjai
BATCH = 120000     # ennyi út egyszerre (a memória kordában tartásához)


def main():
    if len(sys.argv) < 5:
        sys.exit(__doc__)
    hw_pbf, wood_pbf, cc, out = sys.argv[1:5]
    t0 = time.time()
    polys = military_polys(wood_pbf, is_wood, tol=0.00007)
    tree = shapely.STRtree(polys)
    print(f'{cc}: {len(polys)} erdő/fás terület, {time.time() - t0:.0f} mp, csúcsmemória {peak_mb()} MB', flush=True)

    ids_out, lv_out = [], []
    batch = []  # (wid, [(lon, lat), ...])

    def flush():
        if not batch:
            return
        xs, ys, wi = [], [], []
        for k, (wid, pts) in enumerate(batch):
            for i, p in enumerate(pts):
                xs.append(p[0]); ys.append(p[1]); wi.append(k)
                if i:
                    q = pts[i - 1]
                    xs.append((p[0] + q[0]) / 2); ys.append((p[1] + q[1]) / 2); wi.append(k)
        g = shapely.points(np.array(xs), np.array(ys))
        wi = np.array(wi, dtype=np.int32)
        inside = np.zeros(len(wi), dtype=bool)
        pi, _ = tree.query(g, predicate='intersects')
        inside[pi] = True
        tot = np.bincount(wi, minlength=len(batch))
        hit = np.bincount(wi, weights=inside, minlength=len(batch))
        for k, (wid, _) in enumerate(batch):
            if tot[k]:
                lv = int(round(3 * hit[k] / tot[k]))
                if lv:
                    ids_out.append(wid); lv_out.append(lv)
        batch.clear()

    class H(osmium.SimpleHandler):
        n = 0

        def way(self, w):
            if not walkable(w.tags):
                return
            pts, last = [], None
            for nd in w.nodes:
                if not nd.location.valid():
                    continue
                p = (nd.location.lon, nd.location.lat)
                if last is None or hav((last[1], last[0]), (p[1], p[0])) >= STEP_M:
                    pts.append(p); last = p
            if w.nodes and w.nodes[-1].location.valid():
                e = (w.nodes[-1].location.lon, w.nodes[-1].location.lat)
                if not pts or pts[-1] != e:
                    pts.append(e)
            if pts:
                batch.append((w.id, pts)); H.n += 1
                if len(batch) >= BATCH:
                    flush()

    H().apply_file(hw_pbf, locations=True, idx='flex_mem')
    flush()
    ids = np.array(ids_out, dtype='<i8'); lv = np.array(lv_out, dtype=np.uint8)
    o = np.argsort(ids, kind='stable'); ids, lv = ids[o], lv[o]
    with open(out, 'wb') as f:
        f.write(b'SHD1' + struct.pack('<I', len(ids)))
        f.write(ids.tobytes()); f.write(lv.tobytes())
    print(f'{cc}: {H.n} út, ebből {len(ids)} halad (részben) erdőben → {out}, {time.time() - t0:.0f} mp, csúcsmemória {peak_mb()} MB')


if __name__ == '__main__':
    main()
