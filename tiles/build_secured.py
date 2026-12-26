#!/usr/bin/env python3
"""Drótköteles, létrás szakaszok és mászóutak (via ferrata) az appnak: figyelmeztető jel a térképen és a túrán, mint a gázlóknál.

  build_secured.py country <szűrt.osm.pbf> <kód> <kimenet.json>
  build_secured.py publish <kimenet.json> <verzió> <összes .json…>        secured/index.json

secured/index.json: {"v":1, "ver":…, "cc":[…], "w":[[fajta, nehézség, név, kódolt vonal], …], "p":[[fajta, szélesség, hosszúság], …],
                     "t":[[5 | 6, név, kódolt vonal], …]}   hegymászó terep: sac_scale demanding_alpine_hiking (T5) és difficult_alpine_hiking (T6)
  fajta: 1 drótkötéllel vagy kapaszkodóval biztosított rész (safety_rope, assisted_trail), 2 létra vagy vaslépcső (ladder, rungs),
         3 mászóút (highway=via_ferrata vagy via_ferrata_scale); a nehézség a mászóút fokozata, ahogy az OSM-ben áll
Csak az kerül bele, ami az OpenStreetMapben jelölve van: ahol az app nem jelez, ott is lehet drótkötél. Az app ezt ki is írja.
"""
import json
import re
import sys
from collections import Counter

import osmium

import build_tents as bt
from count_tents import hav

T56 = {'demanding_alpine_hiking': 5, 'difficult_alpine_hiking': 6}
NO = {'', 'no', 'none', '0', 'missing', 'removed'}


def yes(t, k):
    """Az OSM-ben sokféle érték áll itt (yes, left, wire_rope, chain, darabszám…): minden igennek számít, ami nem kifejezett nem."""
    return (t.get(k) or '').strip().lower() not in NO


def kind(t, way):
    """(fajta, nehézség) vagy None"""
    v = (t.get('via_ferrata_scale') or '').strip()
    if t.get('highway') == 'via_ferrata' or v.lower() not in ('', '0', 'no', 'none'):
        return 3, v[:12]
    if way and not t.get('highway'):       # játszótéri létra, épület létrája
        return None
    if t.get('highway') == 'ladder' or yes(t, 'ladder') or yes(t, 'rungs'):
        return 2, ''
    if yes(t, 'safety_rope') or yes(t, 'assisted_trail'):
        return 1, ''
    return None


class Read(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.w, self.p, self.probe, self.t = [], [], [], []

    def ok(self, t):
        return t.get('access') not in ('private', 'no') and t.get('indoor') != 'yes' and not t.get('playground')

    def node(self, n):
        if len(n.tags) and n.location.valid():
            k = kind(n.tags, False)
            if k and self.ok(n.tags):
                self.p.append([k[0], round(n.location.lat, 5), round(n.location.lon, 5)])

    def way(self, w):
        t = w.tags
        nm = (t.get('name') or '').strip()
        if re.search(r'wassersteig', nm, re.I):
            P = [(n.lat, n.lon) for n in w.nodes if n.location.valid()]
            if P and hav(P[0], (47.742, 15.827)) < 3000:
                self.probe.append((w.id, {k: t[k] for k in ('sac_scale', 'safety_rope', 'assisted_trail', 'via_ferrata_scale', 'ladder') if k in t}))
        a = T56.get(t.get('sac_scale') or '')
        if a and t.get('highway') and self.ok(t):
            P = [(round(n.lat, 6), round(n.lon, 6)) for n in w.nodes if n.location.valid()]
            if len(P) > 1:
                self.t.append([a, nm[:60], bt.enc(bt.rdp(P, 3)), sum(hav(x, y) for x, y in zip(P, P[1:]))])
        k = kind(t, True)
        if not k or not self.ok(t):
            return
        P = [(round(n.lat, 6), round(n.lon, 6)) for n in w.nodes if n.location.valid()]
        if len(P) > 1:
            self.w.append([k[0], k[1], nm[:60], bt.enc(bt.rdp(P, 3)), round(sum(hav(a, b) for a, b in zip(P, P[1:]))), P[0]])


def do_country(path, cc, out):
    r = Read()
    r.apply_file(path, locations=True, idx='flex_mem')
    json.dump({'cc': cc, 'w': [x[:4] for x in r.w], 'p': r.p, 't': [x[:3] for x in r.t]}, open(out, 'w'), ensure_ascii=False)
    c, m, p = Counter(x[0] for x in r.w), Counter(), Counter(x[0] for x in r.p)
    for x in r.w:
        m[x[0]] += x[4]
    print(f'### Drótköteles utak – {cc}\n\n| | szakasz | km | pont |\n|---|---:|---:|---:|')
    for k, n in ((1, 'drótkötéllel biztosított'), (2, 'létra, vaslépcső'), (3, 'mászóút (via ferrata)')):
        print(f'| {n} | {c[k]} | {m[k] / 1000:.0f} | {p[k]} |')
    for k in (5, 6):
        z = [x[3] for x in r.t if x[0] == k]
        print(f'| hegymászó terep, T{k} | {len(z)} | {sum(z) / 1000:.0f} | |')
    if cc == 'at':
        print('\nPróba, Wassersteig (Krummbachstein): ' + ('; '.join(f'{i}: {t or "nincs rajta ilyen címke"}' for i, t in r.probe) or 'ezen a néven nincs út az OSM-ben'))
        n = sum(1 for x in r.w if 'wassersteig' in x[2].lower() and hav(x[5], (47.742, 15.827)) < 3000)
        print(f'\nEbből az appba kerülő biztosított szakasz: **{n}**')
    print()


def do_publish(out, ver, files):
    W, P, T, cc = {}, {}, {}, []
    for f in files:
        D = json.load(open(f))
        cc.append(D['cc'])
        for x in D['w']:
            W.setdefault(x[3], x)          # a határ menti út két ország kivágásában is benne lehet
        for x in D.get('t', []):
            T.setdefault(x[2], x)
        for x in D['p']:
            P.setdefault(tuple(x), x)
    if len(W) < 300:
        sys.exit(f'gyanúsan kevés szakasz ({len(W)}): nem töltjük fel')
    s = json.dumps({'v': 1, 'ver': ver, 'cc': sorted(cc), 'w': list(W.values()), 'p': list(P.values()), 't': list(T.values())}, ensure_ascii=False, separators=(',', ':'))
    open(out, 'w').write(s)
    print(f'Összesen **{len(W)}** szakasz, {len(P)} pont és {len(T)} hegymászó (T5–T6) út, {len(s.encode()) / 1e6:.1f} MB\n')


if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == 'country' and len(a) == 4:
        do_country(*a[1:])
    elif a and a[0] == 'publish' and len(a) > 3:
        do_publish(a[1], a[2], a[3:])
    else:
        sys.exit(__doc__)
