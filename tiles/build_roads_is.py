#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Az izlandi hegyi utak és a nem járható utak állapota a Vegagerðin (izlandi közútkezelő) nyílt adataiból.

Állapot: https://gagnaveita.vegagerdin.is/api/faerd2017_1 (JSON vagy XML), vonal: gis:faerdferlar2017_1 (WFS), kapcsolat: IdButur.
Csak a téli szolgálat nélküli (EKKI_MOKAD) és a lezárt, járhatatlan vagy nehezen járható utak kerülnek a fájlba.

használat: build_roads_is.py állapot vonalak.json ki.json
"""
import json, sys, time
import xml.etree.ElementTree as ET
from collections import Counter

from shapely.geometry import shape
from shapely import force_2d

# osztály: 3 lezárva vagy járhatatlan, 2 csak terepjáróval vagy nehezen, 1 járható, 0 nincs adat
ST = {
    'LOKAD': (3, 'Lezárva'), 'OFAERT_VEDUR': (3, 'Járhatatlan az időjárás miatt'), 'OFAERT_ANNAD': (3, 'Járhatatlan, vagy télen nem tartják karban'), 'OFAERT': (3, 'Járhatatlan'),
    'FAERT_FJALLABILUM': (2, 'Csak terepjáróval járható'), 'THUNGFAERT': (2, 'Nehezen járható'), 'THAEFINGUR': (2, 'Nehezen járható'),
    'GREIDFAERT': (1, 'Járható'), 'HALKUBLETTIR': (1, 'Járható, helyenként jeges'), 'HALKA': (1, 'Járható, de csúszós'), 'FLUGHALT': (1, 'Rendkívül csúszós'),
    'SNJOTHEKJA': (1, 'Járható, de havas'), 'KRAP': (1, 'Járható, de latyakos'),
    'EKKI_I_THJONUSTU': (0, 'Nincs adat: az úton most nincs szolgálat'), 'OTHEKKT': (0, 'Nincs adat'), 'VANTAR': (0, 'Nincs adat'),
}


def load(path):
    b = open(path, 'rb').read().lstrip(b'\xef\xbb\xbf \r\n\t')
    if b[:1] in (b'[', b'{'):
        J = json.loads(b)
        while isinstance(J, dict):
            J = next((v for v in J.values() if isinstance(v, (list, dict))), [])
        return [{k.lower(): v for k, v in r.items()} for r in J if isinstance(r, dict)]
    out = []
    for e in ET.fromstring(b).iter():
        r = {c.tag.rsplit('}', 1)[-1].lower(): (c.text or '').strip() or None for c in e}
        if 'idbutur' in r:
            out.append(r)
    return out


def key(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def main():
    fs, fg, outp = sys.argv[1:4]
    try:
        S, F = load(fs), json.load(open(fg, encoding='utf-8'))['features']
    except Exception as e:  # noqa: BLE001
        print('::error::a forrás nem olvasható:', e)
        sys.exit(2)
    G = {}
    for f in F:
        k = key(f['properties'].get('IDBUTUR'))
        if k and f.get('geometry'):
            G.setdefault(k, []).append(f)
    out, miss, unk, at = [], [], Counter(), ''
    for r in S:
        k, c = key(r.get('idbutur')), (r.get('astandyfirbord') or '').upper()
        at = max(at, r.get('dagskeyrtut') or '')
        if not k:
            continue
        if c not in ST and c:
            unk[c] += 1
        q, t = ST.get(c) or ((3, 'Járhatatlan') if c.startswith('OFAERT') else (3, 'Lezárva') if c.startswith('LOKAD') else (0, r.get('astandlysingen') or 'Nincs adat'))
        if (r.get('astandvidbotaruppl') or '') == 'ALLUR_AKSTUR_BANN':
            q, t = 3, 'Lezárva, minden járműnek tilos'
        hl = (r.get('snjomokstursregla') or '') == 'EKKI_MOKAD'
        if not hl and q < 2:
            continue
        L = []
        for f in G.get(k, []):
            g = force_2d(shape(f['geometry'])).simplify(.0002)
            L += [[[round(x, 5), round(y, 5)] for x, y in p.coords] for p in getattr(g, 'geoms', [g]) if p.geom_type == 'LineString' and not p.is_empty]
        if not L:
            miss.append(r.get('stuttnafnbuts'))
            continue
        o = {'id': k, 'n': r.get('fulltnafnbuts') or r.get('stuttnafnbuts') or '', 'c': q, 's': t, 't': (r.get('dagsskrad') or '')[:16] + 'Z', 'g': L}
        if hl:
            o['h'] = 1
        out.append(o)
    n = Counter(o['c'] for o in out)
    print(f'{len(S)} útszakasz, ebből a fájlban {len(out)}: {n[3]} lezárt vagy járhatatlan, {n[2]} nehezen járható, {n[1]} járható, {n[0]} adat nélkül; vonal nélkül maradt {len(miss)}')
    if unk:
        print('::warning::ismeretlen állapotkódok:', dict(unk))
    if len(S) < 100 or len(out) < 30 or len(miss) > .5 * (len(out) + len(miss)):
        print('::error::gyanúsan hiányos adat, a korábbi fájl marad')
        sys.exit(2)
    J = {'v': 1, 'at': (at or time.strftime('%Y-%m-%dT%H:%M', time.gmtime()))[:16] + 'Z', 'src': 'Vegagerðin', 'items': out}
    json.dump(J, open(outp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))


if __name__ == '__main__':
    main()
