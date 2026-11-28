#!/usr/bin/env python3
"""Országhatár-sokszögek az offline csomagokhoz (Natural Earth 1:10m, public domain).

használat: country_regions.py ne_10m_admin_0_countries.geojson kimeneti_mappa hu:HUN at:AUT si:SVN sk:SVK
Minden országhoz <mappa>/<kód>.geojson készül, kb. 3 km ráhagyással, hogy a határ menti utak és jelzések is benne legyenek.
"""
import json, sys
from shapely.geometry import shape, mapping

BUF = 0.03  # fok, kb. 2–3 km


def main():
    src, outdir, *pairs = sys.argv[1:]
    feats = json.load(open(src))['features']
    for pair in pairs:
        cc, a3 = pair.split(':')
        hit = [f for f in feats if a3 in (f['properties'].get('ADM0_A3'), f['properties'].get('ISO_A3'), f['properties'].get('SOV_A3'))]
        if not hit:
            sys.exit(f'{a3}: nincs ilyen ország a Natural Earth adatban')
        g = shape(hit[0]['geometry']).buffer(BUF).simplify(0.005)
        json.dump({'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {'cc': cc}, 'geometry': mapping(g)}]},
                  open(f'{outdir}/{cc}.geojson', 'w'))
        b = g.bounds
        print(f'{cc} ({a3}): {b[0]:.2f},{b[1]:.2f} – {b[2]:.2f},{b[3]:.2f}')


if __name__ == '__main__':
    main()
