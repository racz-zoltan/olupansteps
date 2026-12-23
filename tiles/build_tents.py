#!/usr/bin/env python3
"""Sátorháló az appnak: sátorhelyek és a köztük lévő napi gyalogutak (országonként és a határokon át).

  build_tents.py country <szűrt.osm.pbf> <kód> <ne_countries.geojson> <kimenet.json>
  build_tents.py strip   <ne_countries.geojson> <kódA> <kódB> <sáv.geojson>          a határ két oldalán 24-24 km
  build_tents.py border  <egyesített, sávra vágott.osm.pbf> <A.json> <B.json> <sáv.geojson> <kimenet.json>
  build_tents.py publish <kimeneti mappa> <verzió> <összes .json…>                   index.json + geo-<kód>-<verzió>.json.gz

Megállapodás (2026-12-23): napi legfeljebb 20 km (a 20–24 km-es szakaszok külön listában, túránként legfeljebb egy, csak ha a felhasználó kéri); három megbízhatósági szint:
  2 biztos     – az OSM szerint sátras (tents=yes, sátorhely);
  1 valószínű  – a neve szerint kemping vagy sátorhely, vagy van elérhetősége („kérdezz rá”);
  kimarad      – ifjúsági, gyermek- és cserkésztábor, fesztivál, kölcsönző, vadkemping, és a névtelen hely, ha nincs sátrasnak jelölve.
Izlandon az ösvény és a földút is „jó út” (kevés a jelzés az OSM-ben), és a névvel felvett kemping is valószínű.
"""
import gzip
import json
import math
import os
import re
import sys
import time

import numpy as np

import count_tents as ct
from count_tents import hav

A3 = {'hu': 'HUN', 'si': 'SVN', 'at': 'AUT', 'sk': 'SVK', 'cz': 'CZE', 'is': 'ISL'}
STRIP = 24000
# kizárva akkor is, ha az OSM szerint sátras
BAD = re.compile(r'ifj[uú]s[aá]gi|gyermek|gyerekt|cserk[eé]s|[uú]tt[oö]r|di[aá]kkemp|di[aá]kt[aá]b|jurt|fesztiv|festival|k[oö]lcs[oö]nz|verleih|p[uů]j[cč]ovn|'
                 r'vad\s?kemping|wild\s?camp|wildes camp|divok|scout|skaut|pfadfind|jungschar|jugendlager|kinder(lager|camp)|tabornik|taborni[sš]k|rokovnja|'
                 r'd[eě]tsk|detsk|letn[ií] (stanov[yý] )?t[aá]bor|stanov[yý] t[aá]bor|t[aá]borov[aá] z[aá]klad|pion[yý]r|pionier|p[rř]evis|jeskyn|\bLDT\b|lakókocsi', re.I)
# a „tábor” önmagában szervezett tábor (magyarul, csehül, szlovákul); a táborhely, tábořiště, táborisko viszont sátorhely
CAMPISH = re.compile(r'k[eé]mp|camp(?!us)|autocamp|t[aá]borhely|t[aá]borozóhely|s[aá]tor|s[aá]toroz|t[aá]bo[rř]i[sš][tť]|t[aá]borisko|nocovi|zeltpl|zelten|tjald|tjaldst|\bATC\b|\btents?\b|šotori', re.I)
TABOR = re.compile(r't[aá]bor\b', re.I)
GLAMP = re.compile(r'glamp', re.I)
LODGE = re.compile(r'vend[eé]gh[aá]z|panzi|pension|penzi[oó]n|hotel|hostel|apartm|[uü]d[uü]l[oő]|chat(a|ov)|ubytov', re.I)


def tier(t, cc):
    """(szint, ok). A közös kizárások (tents=no, magán, csak lakókocsi, bezárt…) a count_tents szabályai."""
    r = ct.tent_level(t)
    if r is None or not r[0]:
        return r
    nm = ' '.join(t.get(k) or '' for k in ('name', 'name:hu', 'official_name')).strip()
    if BAD.search(nm):
        return 0, 'szervezett tábor, fesztivál, vadkemping'
    camp = CAMPISH.search(GLAMP.sub('', nm))
    if TABOR.search(nm) and not camp:
        return 0, 'szervezett tábor, fesztivál, vadkemping'
    if r[0] == 2:
        return (1, '') if GLAMP.search(nm) and not camp else (2, '')
    if not nm:
        return 0, 'névtelen, sátorról nincs adat'
    if camp or cc == 'is':
        return 1, ''
    if GLAMP.search(nm) or LODGE.search(nm):
        return 0, 'glamping vagy vendégház, sátorról nincs adat'
    if any(t.get(k) for k in ('website', 'contact:website', 'phone', 'contact:phone', 'email', 'contact:email')):
        return 1, ''
    return 0, 'nem derül ki, hogy lehet-e sátrazni'


# a térképen halványan, az okkal együtt jelezzük (a szervezett tábor, magánterület és bezárt hely nem kell)
SHOW = ('csak lakókocsi', 'sátorral nem használható', 'nem derül ki, hogy lehet-e sátrazni', 'glamping vagy vendégház, sátorról nincs adat')


class Read(ct.Read):
    def __init__(self, marked, cc=None):
        super().__init__(marked)
        self.cc, self.cid = cc, ''
        self.other = []   # névvel felvett kempingek, amelyek nem kerültek a hálóba

    def node(self, n):
        self.cid = f'n{n.id}'
        super().node(n)

    def way(self, w):
        self.cid = f'w{w.id}'
        super().way(w)

    def area(self, a):
        self.cid = f"{'w' if a.from_way() else 'r'}{a.orig_id()}"
        super().area(a)

    def camp(self, t, la, lo, big):
        if self.cc is None:   # határsáv: a helyek az országos listákból jönnek
            return
        r = tier(t, self.cc)
        if r is None:
            return
        if not r[0]:
            self.skip[r[1]] += 1
            nm = (t.get('name:hu') or t.get('name') or '').strip()
            if nm and r[1] in SHOW:
                self.other.append({'id': self.cid, 'n': nm[:80], 'p': (round(la, 5), round(lo, 5)), 'why': r[1]})
            return
        g = lambda *k: next(((t.get(x) or '').split(';')[0].strip() for x in k if t.get(x)), '')
        self.camps.append({'id': self.cid, 'n': g('name:hu', 'name')[:80], 'p': (round(la, 5), round(lo, 5)), 'lv': r[0], 'big': big,
                           'pitch': t.get('tourism') == 'camp_pitch', 'fee': g('fee')[:20], 'open': g('opening_hours', 'seasonal')[:60],
                           'web': g('website', 'contact:website', 'url')[:160], 'tel': g('phone', 'contact:phone')[:40]})


def rdp(P, tol=4.0):
    """Douglas–Peucker (m), hogy a nyomvonal kicsi legyen."""
    if len(P) < 3:
        return P
    kx = 111320 * math.cos(math.radians(P[0][0]))
    X = np.array([(p[1] * kx, p[0] * 110540) for p in P])
    keep = np.zeros(len(P), bool)
    keep[0] = keep[-1] = True
    st = [(0, len(P) - 1)]
    while st:
        a, b = st.pop()
        if b - a < 2:
            continue
        v, w = X[b] - X[a], X[a + 1:b] - X[a]
        l2 = float(v @ v)
        t = np.clip(w @ v / l2, 0, 1) if l2 else np.zeros(len(w))
        d = np.hypot(*(w - np.outer(t, v)).T)
        i = int(d.argmax())
        if d[i] > tol:
            keep[a + 1 + i] = True
            st += [(a, a + 1 + i), (a + 1 + i, b)]
    return [p for p, k in zip(P, keep) if k]


def enc(P):
    """Google-féle vonalláncolás, 5 tizedes."""
    o, la, lo = [], 0, 0
    for p in P:
        for v, q in ((round(p[0] * 1e5), 0), (round(p[1] * 1e5), 1)):
            d = v - (lo if q else la)
            if q:
                lo = v
            else:
                la = v
            d = ~(d << 1) if d < 0 else d << 1
            while d >= 32:
                o.append(chr((32 | d & 31) + 63))
                d >>= 5
            o.append(chr(d + 63))
    return ''.join(o)


def network(path, R, S, ice, log):
    """S helyek közti napi utak: [(i, j, hossz, jelzett arány, vonal)]."""
    if ice:   # Izland: az ösvény és a földút a jelzett úttal egyenértékű
        for k, p in enumerate(R.wpt):
            if p:
                R.wfac[k] = 1.0
    net = ct.Net(R)
    log(f'úthálózat: {net.n} csomópont, {len(net.key)} él')
    real = net.mk
    if ice:
        net.mk = net.mk | net.pt
    X = net.xy([s['p'] for s in S])
    d, ix = net.tree.query(X)
    for k, s in enumerate(S):
        ok = d[k] <= (ct.SNAP * 1.5 if s.get('big') else ct.SNAP)
        s.update(node=int(net.good_i[ix[k]]) if ok else None, snap=float(d[k]) if ok else 0)
    E = {k: e for k, e in ct.legs(net, S, ct.DAY_LONG).items() if e['mk'] >= ct.MARKED_MIN}
    log(f"{len(E)} napi út, ebből {sum(e['d'] > ct.DAY_MAX for e in E.values())} hosszabb 20 km-nél")
    g = ct.Geo({int(net.w[e]) for v in E.values() for e, _ in v['P']})
    if E:
        g.apply_file(path, locations=True, idx='flex_mem')
    out = []
    for (i, j), e in sorted(E.items()):
        pts = [S[i]['p']]
        for x, u in e['P']:
            q = g.g.get(int(net.w[x]), [])[net.i[x]:net.j[x] + 1]
            pts += q if net.u[x] == u else q[::-1]
        pts.append(S[j]['p'])
        ids = np.array([x for x, _ in e['P']])
        out.append((i, j, round(e['d']), round(100 * float(net.len[ids][real[ids]].sum()) / e['d']), enc(rdp(pts))))
    return out, net


def countries(ne):
    from shapely.geometry import shape
    F = json.load(open(ne))['features']
    return {cc: shape(next(f for f in F if f['properties'].get('ADM0_A3') == a)['geometry']) for cc, a in A3.items()}


def do_country(path, cc, ne, out):
    from scipy.spatial import cKDTree
    from shapely import prepare
    from shapely.geometry import Point
    t0 = time.time()
    log = lambda m: print(f'[{time.time() - t0:.0f} s] {m}', file=sys.stderr, flush=True)
    r = ct.Rel()
    r.apply_file(path)
    R = Read(r.marked, cc)
    R.apply_file(path, locations=True, idx='flex_mem')
    polys = countries(ne)
    for g in polys.values():
        prepare(g)
    # a kivonat a határon kicsit túlnyúlik: a szomszéd (saját csomaggal rendelkező) ország helyei onnan jönnek
    other = [g for c, g in polys.items() if c != cc]
    camps = [c for c in R.camps if not any(g.contains(Point(c['p'][1], c['p'][0])) for g in other)]
    mg = []
    S = ct.spots(camps, mg)
    # az összevont szomszédok is látszanak a térképen (csak névvel; a parcellák nem)
    O = [o for o in R.other if not any(g.contains(Point(o['p'][1], o['p'][0])) for g in other)]
    O += [{'id': c['id'], 'n': c['n'], 'p': c['p'], 'why': '', 'at': s['id']} for c, s in mg if c['n'] and not (c['n'] == s['n'] and hav(c['p'], s['p']) < 400)]
    log(f'{len(camps)} sátorhely, {len(S)} állomás')
    legs, net = network(path, R, S, cc == 'is', log)
    if S:
        X = net.xy([s['p'] for s in S])
        near = lambda L, m: cKDTree(net.xy(L)).query(X)[0] <= m if L else np.zeros(len(S), bool)
        bus, rail = near(R.bus, ct.STOP_BUS), near(R.rail, ct.STOP_RAIL)
        pl = cKDTree(net.xy([p[:2] for p in R.places])).query(X) if R.places else None
        for k, s in enumerate(S):
            s.update(bus=bool(bus[k]), rail=bool(rail[k]), cc=cc, town=R.places[pl[1][k]][2] if pl is not None and pl[0][k] < 6000 else '')
            s.pop('node'), s.pop('snap')
    json.dump({'cc': cc, 'spots': S, 'legs': [[S[i]['id'], S[j]['id'], d, m, g] for i, j, d, m, g in legs], 'skip': dict(R.skip), 'other': O},
              open(out, 'w'), ensure_ascii=False)
    md = [f'### Sátorháló – {cc}', '', f"Biztos: **{sum(s['lv'] == 2 for s in S)}**, valószínű: **{sum(s['lv'] == 1 for s in S)}** állomás; napi út: **{sum(l[2] <= ct.DAY_MAX for l in legs)}**, 20–24 km-es: **{sum(l[2] > ct.DAY_MAX for l in legs)}**", '',
          f"Halvány jelölés: **{len(O)}** kemping (összevont szomszéd vagy sátrat nem jelöl)", '', 'Kimaradt: ' + (', '.join(f'{k}: {v}' for k, v in R.skip.most_common()) or 'semmi'), '']
    print('\n'.join(md))
    log('kész')


def do_strip(ne, a, b, out):
    from shapely import transform
    from shapely.geometry import mapping
    P = countries(ne)
    k = np.array([math.cos(math.radians(48)), 1.0])   # a hosszúsági fok zsugorítása, hogy a sáv minden irányban egyforma széles legyen
    buf = lambda g: transform(g, lambda X: X * k).buffer(STRIP / 111000)
    g = transform(buf(P[a]).intersection(buf(P[b])).simplify(.004), lambda X: X / k)
    if g.is_empty:
        sys.exit(f'{a}–{b}: nincs közös határ')
    json.dump({'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {}, 'geometry': mapping(g)}]}, open(out, 'w'))


def do_border(path, fa, fb, strip, out):
    from shapely import prepare
    from shapely.geometry import Point, shape
    t0 = time.time()
    log = lambda m: print(f'[{time.time() - t0:.0f} s] {m}', file=sys.stderr, flush=True)
    A, B = json.load(open(fa)), json.load(open(fb))
    z = shape(json.load(open(strip))['features'][0]['geometry'])
    prepare(z)
    S = {s['id']: s for D in (A, B) for s in D['spots'] if z.contains(Point(s['p'][1], s['p'][0]))}
    S = [dict(s, p=tuple(s['p'])) for s in S.values()]
    have = {frozenset(l[:2]): l[2] for D in (A, B) for l in D['legs']}
    r = ct.Rel()
    r.apply_file(path)
    R = Read(r.marked)
    R.apply_file(path, locations=True, idx='flex_mem')
    log(f'{len(S)} állomás a sávban')
    legs = network(path, R, S, False, log)[0] if S else []
    L = [[S[i]['id'], S[j]['id'], d, m, g] for i, j, d, m, g in legs 
         if (h := have.get(frozenset((S[i]['id'], S[j]['id'])))) is None or h > ct.DAY_MAX >= d]
    json.dump({'cc': '', 'spots': [], 'legs': L, 'skip': {}}, open(out, 'w'), ensure_ascii=False)
    print(f"Határ {A['cc']}–{B['cc']}: **{len(L)}** új napi út\n")


def do_publish(outdir, ver, files):
    os.makedirs(outdir, exist_ok=True)
    D = [json.load(open(f)) for f in files]
    S, L = {}, {}
    for d in D:
        for s in d['spots']:
            S.setdefault(s['id'], s)
    for d in D:
        for a, b, m, k, g in d['legs']:
            if a in S and b in S:
                q = (a, b) if a < b else (b, a)
                w = lambda m, k: (m <= ct.DAY_MAX, k, -m)     # a 20 km-en belüli út mindig előbbre való
                if q not in L or w(m, k) > w(L[q][2], L[q][3]):
                    L[q] = (a, b, m, k, g)
    ids = {i: n for n, i in enumerate(S)}
    ccs = {s['cc'] for s in S.values()}
    # előbb a 20 km-en belüli utak, utána a hosszabbak: a számozás közös, de a listájuk külön van
    LL = sorted(L.values(), key=lambda l: l[2] > ct.DAY_MAX)
    ns = sum(l[2] <= ct.DAY_MAX for l in LL)
    if len(ccs) < len(A3) or len(S) < 500 or ns < 500:
        sys.exit(f'gyanúsan kevés adat ({len(ccs)} ország, {len(S)} állomás, {ns} út): nem töltjük fel')
    # hely: [név, település, szélesség, hosszúság, szint, megálló (1 busz, 2 vonat), ország, díj, nyitva, web, telefon]
    spots = [[s['n'], s['town'], *s['p'], s['lv'], s['bus'] + 2 * s['rail'], s['cc'], s['fee'], s['open'], s['web'], s['tel']] for s in S.values()]
    # halvány kempingek: [név, szélesség, hosszúság, ok sorszáma (0: összevont szomszéd), a képviselő hely sorszáma vagy -1]
    seen, other = set(ids), []
    for d in D:
        for o in d.get('other', []):
            if o['id'] not in seen:
                seen.add(o['id'])
                other.append([o['n'], *o['p'], SHOW.index(o['why']) + 1 if o['why'] else 0, ids.get(o.get('at'), -1)])
    legs, geo = [], {c: {} for c in ccs}
    for n, (a, b, m, k, g) in enumerate(LL):
        legs.append([ids[a], ids[b], m, k])
        geo[S[a]['cc']][n] = g     # a nyomvonal az első hely országának fájljában, a → b irányban
    F = {}
    for c, g in geo.items():
        F[c] = f'geo-{c}-{ver}.json.gz'
        with open(os.path.join(outdir, F[c]), 'wb') as f:
            f.write(gzip.compress(json.dumps(g, separators=(',', ':')).encode(), 9, mtime=0))
    json.dump({'v': 1, 'ver': ver, 'day_max': ct.DAY_MAX, 'long_max': ct.DAY_LONG, 'geo': F, 'spots': spots, 'legs': legs[:ns], 'long': legs[ns:], 'other': other}, open(os.path.join(outdir, 'index.json'), 'w'),
              ensure_ascii=False, separators=(',', ':'))
    cross = sum(S[a]['cc'] != S[b]['cc'] for a, b, *_ in L.values())
    print(f'### Sátorháló összesen\n\n{len(S)} állomás, {ns} napi út és {len(L) - ns} hosszabb (20–24 km) szakasz, ebből {cross} országhatáron át.\n')


if __name__ == '__main__':
    a = sys.argv[1:]
    F = {'country': (do_country, 4), 'strip': (do_strip, 4), 'border': (do_border, 5)}
    if a and a[0] in F and len(a) == F[a[0]][1] + 1:
        F[a[0]][0](*a[1:])
    elif a and a[0] == 'publish' and len(a) > 3:
        do_publish(a[1], a[2], a[3:])
    else:
        sys.exit(__doc__)
