#!/usr/bin/env python3
"""Híres hosszú túraútvonalak folytonos vonala az appnak (kis nagyításon a jelzésréteg csak töredékeket tartalmaz).

  build_fam.py country <relációk.osm.pbf> <kód> <kimenet.json>      (osmium tags-filter … r/route=hiking,foot)
  build_fam.py publish <kimenet.json> <verzió> <összes .json…>       fam/routes.json: {"v":1,"ver":…,"r":[[név, k, [kódolt vonal, …]], …]}
k: 1 = a magyar Országos Kékkör része (kék sáv), 2 = többi (rózsaszín sáv)
A név az OSM-ben többféle lehet (Országos Kéktúra, OKT 11., K, OKT, DDK-06…): a LIST minden sora egy útvonal.
"""
import json
import re
import sys
from collections import defaultdict

import build_huts as bh
import count_tents as ct

I = re.I
LIST = {
    'hu': [('Országos Kéktúra', 1, re.compile(r'orsz[aá]gos k[eé]k|\bOKT\b', I)),
           ('Rockenbauer Pál Dél-dunántúli Kéktúra', 1, re.compile(r'rockenbauer|\b(?:RP-?)?DDK\b|d[eé]l-?dun[aá]nt[uú]li k[eé]k', I)),
           ('Alföldi Kéktúra', 1, re.compile(r'[aA]lf[oö]ldi [kK][eé]k|\bAKT?\b'))],
    'sk': [('Cesta hrdinov SNP', 2, re.compile(r'hrdinov SNP|\bcesta SNP\b', I))],
    'cz': [('Stezka Českem', 2, re.compile(r'stezka [cč]eskem', I)), ('Via Czechia', 2, re.compile(r'via czechia', I))],
    'si': [('Slovenska planinska pot', 2, re.compile(r'slovenska planinska pot', I)), ('Alpe Adria Trail', 2, re.compile(r'alpe[- ]adria[- ]trail', I)),
           ('Via Alpina', 2, re.compile(r'via alpina', I)), ('Juliana Trail', 2, re.compile(r'juliana trail|pot juliana', I))],
    'is': [('Laugavegur', 2, re.compile(r'laugaveg', I)), ('Fimmvörðuháls', 2, re.compile(r'fimmv[oö]r[dð]uh', I))],
}
MIN = {'at': 24000, 'is': 8000}     # ennél rövidebb „híres” út csak tanösvény vagy névrokon (m)
NOT = re.compile(r'v[aá]ltozat|alternat|elterel|tervezett|variant|ausweich|r[eé]gi nyomvonal|kapcsol[oó]d|bek[oö]t', I)


def ways(r, i, seen):
    if i in seen:
        return []
    seen.add(i)
    return r.w.get(i, []) + [x for c in r.r.get(i, []) for x in ways(r, c, seen)]


def routes(r, cc):
    """[(név, k, út-azonosítók)]"""
    if cc == 'at':     # Ausztriában a hüttés hálózat nevesített útjai
        return [(n, 2, W) for n, W in r.high().values() if not NOT.search(n)]
    out = []
    for name, k, rx in LIST.get(cc, []):
        W, seen = [], set()
        for i, n in r.nm.items():
            if rx.search(n) and not NOT.search(n):
                W += ways(r, i, seen)
        out.append((name, k, W))
    return out


def do_country(path, cc, out):
    r = bh.Rel()
    r.apply_file(path)
    L = routes(r, cc)
    g = ct.Geo({w for _, _, W in L for w in W})
    if g.want:
        g.apply_file(path, locations=True, idx='flex_mem')
    R, md = [], [f'### Híres útvonalak – {cc}', '']
    for name, k, W in L:
        P, m = bh.lines(W, g.g)
        ok = m >= MIN.get(cc, 20000)
        if ok:
            R.append([name, k, P])
        if ok or cc != 'at':
            md.append(f'- {name}: **{m / 1000:.0f} km**, {len(P)} darab' + ('' if ok else ' – túl rövid, kimaradt' if m else ' – NINCS MEG az OSM-ben ezen a néven'))
    json.dump({'cc': cc, 'r': R}, open(out, 'w'), ensure_ascii=False)
    print('\n'.join(md) + '\n')


def do_publish(out, ver, files):
    R = defaultdict(lambda: [2, []])
    for f in files:
        for n, k, P in json.load(open(f))['r']:
            R[n][0] = min(R[n][0], k)
            have = set(R[n][1])
            R[n][1] += [p for p in P if p not in have]
    if sum(k == 1 for k, _ in R.values()) < 3 or len(R) < 15:
        sys.exit(f'gyanúsan kevés útvonal ({len(R)}): nem töltjük fel')
    s = json.dumps({'v': 1, 'ver': ver, 'r': [[n, k, P] for n, (k, P) in R.items()]}, ensure_ascii=False, separators=(',', ':'))
    open(out, 'w').write(s)
    print(f'Összesen **{len(R)}** útvonal, {len(s.encode()) / 1e6:.1f} MB\n')


if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == 'country' and len(a) == 4:
        do_country(*a[1:])
    elif a and a[0] == 'publish' and len(a) > 3:
        do_publish(a[1], a[2], a[3:])
    else:
        sys.exit(__doc__)
