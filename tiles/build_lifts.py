#!/usr/bin/env python3
"""Fogaskerekűk, siklók, kabinos felvonók és libegők vonala és állomásai az appnak.

  build_lifts.py country <szűrt.osm.pbf> <kód> <kimenet.json>
  build_lifts.py region <sav.geojson> <összes .json…>            a domborzat kivágásához (az állomások köre)
  build_lifts.py publish <kimenet.json> <verzió> <domborzat.pmtiles> <összes .json…>      lifts/index.json

lifts/index.json: {"v":1, "ver":…, "cc":[…], "l":[[név, fajta, nyár, web, nyitva, [[állomás, szélesség, hosszúság, magasság], …], [kódolt vonal, …]], …]}
  fajta: 1 fogaskerekű, 2 sikló, 3 kabinos felvonó, 4 libegő; az állomások magasság szerint, alulról felfelé; a névtelen állomás neve üres
  nyár:  2 az OSM szerint nyáron is jár, 1 nincs jelölve, 0 csak télen jár
Megállapodás (2026-12-24): semmit nem hagyunk el szótlanul. A bizonytalan vagy csak téli libegő is rajta van, az app kiírja, mit tudunk róla.
Kimarad: teherfelvonó, magánterület, megszűnt vagy épülő vonal, siklift (azon nem lehet gyalogosan utazni).
"""
import json
import re
import sys
from collections import Counter, defaultdict

import osmium

import build_tents as bt
from count_tents import hav

I = re.I
AER = {'cable_car': 3, 'gondola': 3, 'mixed_lift': 3, 'chair_lift': 4}
RW = {'rail', 'narrow_gauge', 'light_rail', 'tram', 'preserved'}
RACK = re.compile(r'zahnrad|fogaskerek|ozubnic|zuba[cč]k|schneebergbahn|schafbergbahn|achenseebahn', I)
GEN = re.compile(r'^(?:(?:berg|tal|mittel|gipfel|zwischen)?station|(?:horn[aá]|doln[aá]|zgornja|spodnja) (?:stanica|stanice|postaja)|(?:als[oó]|fels[oő]|k[oö]z[eé]ps[oő]) [aá]llom[aá]s|berg|tal|mitte)$', I)
MIN = {1: 300, 2: 150, 3: 200, 4: 150}
SUMMER = re.compile(r'\b(?:may|jun|jul|aug|sep)\b|24/7', I)
WINTER = re.compile(r'\b(?:nov|dec|jan|feb|mar|apr)\b', I)


def season(t):
    """2 nyáron is jár, 1 nincs jelölve, 0 csak télen."""
    s, a, oh = (t.get('seasonal') or '').lower(), (t.get('aerialway:summer') or t.get('summer') or '').lower(), t.get('opening_hours') or ''
    if a == 'no' or s == 'winter' and a not in ('yes', 'only'):
        return 0
    if a in ('yes', 'only') or 'summer' in s or (t.get('aerialway:bicycle') or '') in ('yes', 'summer') or SUMMER.search(oh):
        return 2
    return 0 if WINTER.search(oh) else 1


def bad(t):
    return t.get('access') in ('private', 'no') or t.get('foot') == 'no' or t.get('usage') in ('industrial', 'military', 'freight') or t.get('service') \
        or any(t.get(k) in ('yes', 'true') for k in ('disused', 'abandoned', 'construction', 'proposed')) or t.get('indoor') == 'yes'


class Read(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.w, self.st, self.skip = [], [], Counter()     # utak; állomások: (név, lat, lon, 'a' felvonó | 'r' vasút)

    def station(self, t, la, lo):
        n = (t.get('name:hu') or t.get('name') or '').strip()[:80]
        if t.get('aerialway') == 'station':
            self.st.append((n, la, lo, 'a'))
        elif t.get('railway') in ('station', 'halt') and t.get('station') != 'subway':
            self.st.append((n, la, lo, 'r'))

    def node(self, n):
        if len(n.tags) and n.location.valid():
            self.station(n.tags, n.location.lat, n.location.lon)

    def way(self, w):
        t = w.tags
        P = [(round(n.lat, 6), round(n.lon, 6)) for n in w.nodes if n.location.valid()]
        if len(P) < 2:
            return
        if w.is_closed():      # épületként rajzolt állomás
            self.station(t, sum(p[0] for p in P[1:]) / (len(P) - 1), sum(p[1] for p in P[1:]) / (len(P) - 1))
            return
        rw, k = t.get('railway'), AER.get(t.get('aerialway') or '', 0)
        rack = rw in RW and (t.get('rack') not in (None, 'no') or bool(RACK.search(t.get('name') or '')))
        if rw == 'funicular':
            k = 2
        if not k and rw not in RW:
            return
        if bad(t):
            if k or rack:
                self.skip['magán, teher, üzemi vagy megszűnt'] += 1
            return
        self.w.append({'k': k, 'rw': rw or '', 'rack': rack, 'n': (t.get('name:hu') or t.get('name') or '').strip()[:80], 'a': w.nodes[0].ref, 'b': w.nodes[-1].ref,
                       'refs': [n.ref for n in w.nodes], 'P': P, 'd': sum(hav(a, b) for a, b in zip(P, P[1:])), 'y': season(t),
                       'web': (t.get('website') or t.get('contact:website') or t.get('url') or '').split(';')[0].strip()[:160], 'oh': (t.get('opening_hours') or '').strip()[:80]})


def groups(W, key, ends):
    """Összeérő utak csoportjai (key: csak az egyformák köthetők össze)."""
    par = list(range(len(W)))

    def f(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    at = {}
    for i, w in enumerate(W):
        for n in ends(w):
            k = (key(w), n)
            if k in at:
                par[f(i)] = f(at[k])
            else:
                at[k] = i
    G = defaultdict(list)
    for i in range(len(W)):
        G[f(i)].append(W[i])
    return list(G.values())


def seg(p, a, b):
    """Pont távolsága a szakasztól (m)."""
    import math
    kx = 111320 * math.cos(math.radians(p[0]))
    ax, ay, bx, by = (a[1] - p[1]) * kx, (a[0] - p[0]) * 110540, (b[1] - p[1]) * kx, (b[0] - p[0]) * 110540
    dx, dy = bx - ax, by - ay
    q = dx * dx + dy * dy
    t = max(0, min(1, -(ax * dx + ay * dy) / q)) if q else 0
    return math.hypot(ax + t * dx, ay + t * dy)


def parse(path, log=lambda m: None):
    """[{n, k, y, web, oh, st: [[név, lat, lon], …], g: [[(lat, lon), …], …]}]"""
    from shapely.geometry import LineString
    from shapely.ops import linemerge
    r = Read()
    r.apply_file(path, locations=True, idx='flex_mem')
    G = []
    # felvonó és sikló: az összeérő, azonos fajtájú és nevű darabok egy vonal
    G += [(g[0]['k'], g) for g in groups([w for w in r.w if w['k']], lambda w: (w['k'], w['n'].lower()), lambda w: (w['a'], w['b']))]
    # fogaskerekű: ha az összefüggő pálya legalább negyede fogaslécű, az egész vonal az (a sík szakasz is); különben csak a fogasléces rész
    for g in groups([w for w in r.w if not w['k']], lambda w: w['rw'], lambda w: w['refs']):
        R = [w for w in g if w['rack']]
        if not R:
            continue
        if sum(w['d'] for w in R) >= .25 * sum(w['d'] for w in g):
            G.append((1, g))
        else:
            G += [(1, h) for h in groups(R, lambda w: 0, lambda w: w['refs'])]
    grid = defaultdict(list)
    for s in r.st:
        grid[(int(s[1] // .01), int(s[2] // .015))].append(s)
    out = []
    for k, g in G:
        if sum(w['d'] for w in g) < MIN[k]:
            r.skip['nagyon rövid'] += 1
            continue
        nm = Counter()
        for w in g:
            nm[w['n']] += w['d'] if w['n'] else 0
        n = nm.most_common(1)[0][0]
        L = [LineString([(b, a) for a, b in w['P']]) for w in g]
        m = linemerge(L) if len(L) > 1 else L[0]
        P = [[(y, x) for x, y in q.coords] for q in getattr(m, 'geoms', [m])]
        near, seen = [], set()
        for w in g:
            for a, b in zip(w['P'], w['P'][1:]):
                n_ = max(1, int(hav(a, b) / 400))
                for q in range(n_ + 1):
                    c = (int((a[0] + (b[0] - a[0]) * q / n_) // .01), int((a[1] + (b[1] - a[1]) * q / n_) // .015))
                    for i in (-1, 0, 1):
                        for j in (-1, 0, 1):
                            if (c[0] + i, c[1] + j) not in seen:
                                seen.add((c[0] + i, c[1] + j))
                                near += grid.get((c[0] + i, c[1] + j), [])
        S = []

        def put(name, la, lo, lim=120):
            if all(hav((la, lo), s[1:]) >= lim for s in S):
                S.append([name, round(la, 5), round(lo, 5)])
        E = Counter(x for w in g for x in (w['a'], w['b']))
        T = [p for w in g for x, p in ((w['a'], w['P'][0]), (w['b'], w['P'][-1])) if E[x] == 1]
        if k == 1:
            for s in sorted((s for s in near if s[3] == 'r' and s[0]), key=lambda s: s[0]):
                if min(seg(s[1:3], a, b) for w in g for a, b in zip(w['P'], w['P'][1:])) <= 60:
                    put(*s[:3])
        else:
            for p in T:        # a végállomás a kötél vége; a neve a legközelebbi állomásé, ha az beszédes
                q = sorted((hav(p, s[1:3]), s) for s in near if s[3] == ('r' if k == 2 else 'a') or k == 2)
                nn = next((s[0] for d, s in q if d <= 90 and s[0] and not GEN.match(s[0])), '')
                if all(hav(p, s[1:]) >= 100 for s in S):
                    S.append([nn, round(p[0], 5), round(p[1], 5)])
            for s in near:     # középállomás
                if (s[3] == 'a') == (k != 2) and min(seg(s[1:3], a, b) for w in g for a, b in zip(w['P'], w['P'][1:])) <= 40:
                    put('' if GEN.match(s[0]) else s[0], s[1], s[2], 200)
        if len(S) < 2:
            r.skip['egy állomás van csak jelölve'] += 1
            continue
        out.append({'n': n, 'k': k, 'y': max(w['y'] for w in g), 'web': next((w['web'] for w in g if w['web']), ''), 'oh': next((w['oh'] for w in g if w['oh']), ''), 'st': S, 'g': P})
    log(f'{len(out)} vonal, kimaradt: {dict(r.skip)}')
    return out


KN = {1: 'fogaskerekű', 2: 'sikló', 3: 'kabinos felvonó', 4: 'libegő'}
MUST = {'at': [(1, 'schneebergbahn'), (1, 'schafberg'), (3, r'\brax')], 'hu': [(1, 'fogaskerek|^60$|zahnrad'), (2, 'sikl'), (4, 'libeg')], 'sk': [(2, 'hrebienok|starý smokovec|pozemn|lanov')]}


def do_country(path, cc, out):
    L = parse(path, lambda m: print(m, file=sys.stderr))
    json.dump({'cc': cc, 'l': [{**x, 'g': [bt.enc(bt.rdp(p, 8)) for p in x['g']]} for x in L]}, open(out, 'w'), ensure_ascii=False)
    c = Counter((x['k'], x['y']) for x in L)
    print(f'### Felvonók – {cc}\n\n| | nyáron is jár | nincs jelölve | csak télen |\n|---|---:|---:|---:|')
    for k in KN:
        print(f'| {KN[k]} | {c[k, 2]} | {c[k, 1]} | {c[k, 0]} |')
    for k in (1, 2):
        print(f'\n{KN[k].capitalize()}: ' + (', '.join(sorted(f"{x['n'] or 'névtelen'} ({', '.join(s[0] or '?' for s in x['st'])})" for x in L if x['k'] == k)) or 'nincs'))
    for k, p in MUST.get(cc, []):
        if not any(x['k'] == k and re.search(p, ' '.join([x['n']] + [s[0] for s in x['st']]), I) for x in L):
            print(f'::warning::{cc}: nincs meg ez a vonal ({KN[k]}): {p}', file=sys.stderr)
            print(f'\n**Hiányzik ({KN[k]}): {p}**')
    print()


def region(P, out):
    from shapely.geometry import Point, mapping
    from shapely.ops import unary_union
    u = unary_union([Point(b, a).buffer(.002, 2) for a, b in P])
    json.dump({'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {}, 'geometry': mapping(u)}]}, open(out, 'w'))


def do_publish(out, ver, dem, files):
    if isinstance(dem, str):
        from build_graph import sample_dem
        src = dem
        dem = lambda P: sample_dem(src, P, 12)  # noqa: E731
    L, cc, seen = [], [], set()
    for f in files:
        D = json.load(open(f))
        cc.append(D['cc'])
        for x in D['l']:
            key = (x['k'], tuple(sorted((round(s[1], 3), round(s[2], 3)) for s in x['st'])))
            if key not in seen:       # a határon átnyúló vonal két ország kivágásában is benne lehet
                seen.add(key)
                L.append(x)
    z = iter(dem([(s[1], s[2]) for x in L for s in x['st']]))
    no = n = 0
    R = []
    for x in L:
        S = [[*s, next(z)] for s in x['st']]
        n += len(S)
        no += sum(s[3] is None for s in S)
        S = sorted(([*s[:3], s[3] or 0] for s in S), key=lambda s: s[3])
        R.append([x['n'], x['k'], x['y'], x['web'], x['oh'], S, x['g']])
    if len(R) < 300 or no > .02 * n:
        sys.exit(f'gyanús adat ({len(R)} vonal, {no}/{n} állomáshoz nincs magasság): nem töltjük fel')
    s = json.dumps({'v': 1, 'ver': ver, 'cc': sorted(cc), 'l': R}, ensure_ascii=False, separators=(',', ':'))
    open(out, 'w').write(s)
    print(f'Összesen **{len(R)}** vonal, {n} állomás, {len(s.encode()) / 1e6:.1f} MB\n')


if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == 'country' and len(a) == 4:
        do_country(*a[1:])
    elif a and a[0] == 'region' and len(a) > 2:
        region([(s[1], s[2]) for f in a[2:] for x in json.load(open(f))['l'] for s in x['st']], a[1])
    elif a and a[0] == 'publish' and len(a) > 4:
        do_publish(a[1], a[2], a[3], a[4:])
    else:
        sys.exit(__doc__)
