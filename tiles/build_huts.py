#!/usr/bin/env python3
"""Hüttétől hüttéig: menedékházak, völgyi megállók és a köztük lévő napi gyalogutak az appnak (először Ausztria).

  build_huts.py country <szűrt.osm.pbf> <kód> <kimenet.json>
  build_huts.py publish <kimeneti mappa> <verzió> <domborzat.pmtiles> <összes .json…>
        index.json + geo-<cella>-<verzió>.json.gz + ways-<verzió>.json.gz
A domborzat kivágásához a „build_tents.py region” parancs használható ugyanezekre a .json fájlokra.

Megállapodás (2026-12-24):
  - a nap hosszát az idő szabja meg, nem a táv: legfeljebb 7 óra az app számítása szerint, ÉS legfeljebb 8,5 óra a hegyi
    táblák képlete szerint (300 m fel, 500 m le, 4 km óránként; a nagyobb és a kisebb fele); a külön kérhető hosszabb nap 9, illetve 11 óra;
  - alpesi út (sac_scale 4–6) és biztosított mászóút (via ferrata, itt: 7) csak akkor, ha nincs rövid kerülő; az app alapból kihagyja az ajánlatokból;
  - a túra a völgyből indul és oda ér le: buszmegálló vagy vasútállomás;
  - indulás és érkezés lehet fogaskerekű, sikló, kabinos felvonó felső állomása is (libegő csak akkor, ha az OSM szerint nyáron jár): így a nagy
    mászás kimarad. Az ilyen első és utolsó szakasz rövidebb is lehet; az app kapcsolóval kihagyja őket;
  - az Alpenverein leírásait és nyomvonalait nem vesszük át, minden adat az OpenStreetMapből való.

Hely (spots): [név, település, szélesség, hosszúság, szint, megálló (1 busz, 2 vonat, 4 felvonó felső állomása), cella, férőhely, nyitva, web, telefon, magasság (m), felvonó]
  felvonó (csak ahol a megálló 4-es): [alsó állomás, szélesség, hosszúság, vonal neve, fajta (1 fogaskerekű, 2 sikló, 3 kabinos, 4 libegő), nyár (2 jár, 1 nincs jelölve),
    megálló az alsó állomás közelében (1 busz, 2 vonat)]
  szint: 2 kiszolgált ház, 1 önellátó vagy bizonytalan (kérdezz rá), 3 völgyi megálló
Napi út (legs, long): [a, b, hossz (m), jelzett %, magassági adatok (mint a sátras hálónál), a nevesített utak sorszámai]
Nevesített út (ways): [név, OSM-reláció]; a vonalai a ways fájlban: {"sorszám": [kódolt vonal, …]}
"""
import gzip
import json
import math
import os
import re
import sys
import time
from collections import Counter, defaultdict

import numpy as np

import build_lifts as bl
import build_tents as bt
import count_tents as ct
from count_tents import hav

T_MAX, T_LONG = 7 * 60, 9 * 60            # az app ideje (perc), a nehezebb irányban
B_MAX, B_LONG = 8.5 * 60, 11 * 60         # a táblák képlete (perc)
T_MIN = 60                                # ennél rövidebb szakasz nem egy nap
T_MINL = 25                               # felvonó felső állomásától vagy állomásáig rövidebb is lehet
LIFT_UP = 150                             # ennyivel legyen a felső állomás az alsó fölött (m)
D_MAX = 22000                             # jelöltek táv szerint (m)
SPOT_H, SPOT_V = 700, 900                 # összevonás: ház, megálló (m)
VF = 7
FAC = {4: 1.6, 5: 2.5, 6: 4.0, VF: 6.0}   # a nehéz út „drágább”: ha van kerülő, azt választjuk
KEEP = 9                                  # egy házból legfeljebb ennyi továbbvezető nap
NO = re.compile(r'winterraum|winterlager|jagdh|j[aä]gerh|jagdhaus|notunterk|unterstand|schutzh[uü]tte\b.*\boffen|bergrettung|bergwacht|heizraum|material', re.I)
CLUB = re.compile(r'alpenverein|\b(?:ö|oe)av\b|\bdav\b|\bavs\b|\bcai\b|naturfreund|touristenklub|\bötk\b|sektion|section|bergsteiger|alpine gesellschaft|akadem', re.I)
HIGH = re.compile(r'h[oö]henweg|h[oö]henroute|h[uü]ttenrunde|h[uü]ttentour|h[uü]ttenweg|h[uü]ttentrek|h[uü]ttenwander|runde\b.*h[uü]tte|panoramaweg|karnischer|'
                  r'adlerweg|arnoweg|nockberge-?trail|kat[ -]?walk|via alpina|weitwanderweg|alpe[- ]adria|luchs ?trail|lasörling|lasorling|venediger|glockner|tauern|traverse|reibn', re.I)

NOHIGH = re.compile(r'pilgerweg|jakobsweg|radweg|themenweg', re.I)

def hut_level(t):
    """(szint, ok); None = nem menedékház."""
    k = t.get('tourism')
    if k not in ('alpine_hut', 'wilderness_hut'):
        return None
    nm = (t.get('name') or '').strip()
    if any(t.get(x) for x in ('disused', 'abandoned')) or t.get('opening_hours') in ('closed', 'off') \
            or ct.CLOSED.search(' '.join(t.get(x) or '' for x in ('name', 'description', 'note', 'fixme'))):
        return 0, 'bezárt'
    if t.get('access') in ('private', 'no', 'members'):
        return 0, 'magánterület'
    if not nm:
        return 0, 'névtelen'
    if NO.search(nm):
        return 0, 'vadászház, téli szoba, szükségszállás'
    beds = [t.get(x) for x in ('beds', 'capacity', 'capacity:beds', 'capacity:persons')]
    if any(b == '0' for b in beds):
        return 0, 'nincs szállás'
    if k == 'wilderness_hut':
        return 1, ''
    if any(beds) or t.get('reservation') or CLUB.search(' '.join(t.get(x) or '' for x in ('operator', 'brand', 'owner', 'network', 'ref'))) \
            or any(t.get(x) for x in ('website', 'contact:website', 'phone', 'contact:phone', 'email', 'contact:email')):
        return 2, ''
    return 1, ''


class Rel(ct.Rel):
    """Jelzett utak, és külön a nevesített magashegyi útvonalak (a szakasz-relációk a szülő nevét kapják)."""

    def __init__(self):
        super().__init__()
        self.w, self.r, self.nm = {}, {}, {}

    def relation(self, r):
        super().relation(r)
        t = r.tags
        if t.get('route') in ('hiking', 'foot') and t.get('state') not in ('proposed', 'disused', 'abandoned'):
            self.w[r.id] = [m.ref for m in r.members if m.type == 'w' and m.role not in ('alternative', 'excursion', 'approach', 'connection')]
            self.r[r.id] = [m.ref for m in r.members if m.type == 'r' and m.role not in ('alternative', 'excursion', 'approach', 'connection')]
            self.nm[r.id] = (t.get('name') or '').strip()

    def high(self):
        """{reláció: (név, út-azonosítók)} – csak a legfelső szintű, magashegyi nevű útvonal."""
        kids = {c for L in self.r.values() for c in L}
        out, names = {}, {}

        def ways(i, seen):
            if i in seen:
                return []
            seen.add(i)
            return self.w.get(i, []) + [x for c in self.r.get(i, []) for x in ways(c, seen)]
        for i, n in self.nm.items():
            if not HIGH.search(n) or NOHIGH.search(n):
                continue
            if i in kids and any(i in L and HIGH.search(self.nm.get(p, '')) for p, L in self.r.items()):
                continue
            base = re.sub(r'\s*[-–,:(]?\s*\(?(etappe|abschnitt|teil|stage|tag|variante|nr\.?|no\.?)\s*\d.*$', '', n, flags=re.I).strip(' -–,:(')
            k = names.setdefault(base.lower(), i)
            nm, W = out.get(k, (base, []))
            out[k] = (nm, W + ways(i, set()))
        return out


class Read(ct.Read):
    def __init__(self, marked):
        super().__init__(marked)
        self.cid, self.stops = '', []

    def node(self, n):
        self.cid = f'n{n.id}'
        t = n.tags
        if len(t) and n.location.valid():
            rail = t.get('railway') in ('station', 'halt') and t.get('station') not in ('subway', 'light_rail', 'miniature') and t.get('usage') != 'tourism'
            if rail or t.get('highway') == 'bus_stop' or t.get('public_transport') == 'platform' and t.get('bus') == 'yes':
                self.stops.append({'id': self.cid, 'n': (t.get('name') or '').strip()[:80], 'p': (round(n.location.lat, 5), round(n.location.lon, 5)), 'rail': rail})
        super().node(n)

    def way(self, w):
        self.cid = f'w{w.id}'
        n = len(self.cnt)
        super().way(w)
        if len(self.cnt) > n:
            t = w.tags
            if t.get('highway') == 'via_ferrata' or t.get('via_ferrata_scale') not in (None, '', '0'):
                self.wsac[-1] = VF
            self.wfac[-1] *= FAC.get(self.wsac[-1], 1.0)

    def area(self, a):
        self.cid = f"{'w' if a.from_way() else 'r'}{a.orig_id()}"
        if a.tags.get('tourism') in ('alpine_hut', 'wilderness_hut'):
            P = [(n.lat, n.lon) for r in a.outer_rings() for n in r if n.location.valid()]
            if P:
                self.camp(a.tags, sum(p[0] for p in P) / len(P), sum(p[1] for p in P) / len(P), True)

    def camp(self, t, la, lo, big):
        r = hut_level(t)
        if r is None:
            return
        if not r[0]:
            self.skip[r[1]] += 1
            return
        g = lambda *k: next(((t.get(x) or '').split(';')[0].strip() for x in k if t.get(x)), '')
        el = re.match(r'\s*(\d{3,4})', g('ele').replace('.', '') if re.match(r'\d\.\d{3}$', g('ele')) else g('ele'))
        bd = re.match(r'\s*(\d{1,3})\b', g('beds', 'capacity:beds', 'capacity', 'capacity:persons'))
        self.camps.append({'id': self.cid, 'n': g('name:hu', 'name')[:80], 'p': (round(la, 5), round(lo, 5)), 'lv': r[0], 'big': False, 'pitch': False,
                           'beds': int(bd[1]) if bd else 0, 'open': ((t.get('opening_hours') or t.get('seasonal') or '').strip())[:80], 'ele': int(el[1]) if el else 0,
                           'web': g('website', 'contact:website', 'url')[:160], 'tel': g('phone', 'contact:phone', 'contact:mobile')[:40]})


def cluster(P, dist, order):
    """Egymáshoz közeli pontokból egy képviselő."""
    out, grid = [], defaultdict(list)
    for c in sorted(P, key=order):
        gx, gy = int(c['p'][1] // .02), int(c['p'][0] // .02)
        if any(hav(s['p'], c['p']) < dist for dx in (-1, 0, 1) for dy in (-1, 0, 1) for s in grid[(gx + dx, gy + dy)]):
            continue
        out.append(c)
        grid[(gx, gy)].append(c)
    return out


def network(path, R, H, V, high, log):
    from scipy.sparse.csgraph import dijkstra
    from scipy.spatial import cKDTree
    net = ct.Net(R)
    log(f'úthálózat: {net.n} csomópont, {len(net.key)} él')
    for L, m in ((H, ct.SNAP), (V, 250)):
        if not L:
            continue
        d, ix = net.tree.query(net.xy([s['p'] for s in L]))
        for k, s in enumerate(L):
            s.update(node=int(net.good_i[ix[k]]) if d[k] <= m else None, snap=float(d[k]) if d[k] <= m else 0)
    H = [s for s in H if s['node'] is not None]
    V = [s for s in V if s['node'] is not None]
    log(f'{len(H)} ház, {len(V)} völgyi megálló az úthálózaton')
    hn, vn = np.array([s['node'] for s in H], dtype=np.int64), np.array([s['node'] for s in V], dtype=np.int64)
    E = {}

    def leg(P, sa, sb, mk):
        ids = np.array([e for e, _ in P])
        L = float(net.len[ids].sum()) + sa['snap'] + sb['snap']
        m = float(net.len[ids][net.mk[ids]].sum()) / L
        return {'d': L, 'mk': m, 'P': P} if m >= mk and float(net.len[ids][net.road[ids]].sum()) <= 2 * ct.ROAD_MAX and L <= D_MAX else None
    for i, s in enumerate(H):
        d, pred = dijkstra(net.M, directed=False, indices=int(hn[i]), limit=D_MAX * 1.9, return_predecessors=True)
        for j in np.nonzero(np.isfinite(d[hn]))[0]:
            if j <= i or hav(s['p'], H[j]['p']) < 1500:
                continue
            P = net.path(pred, hn[j])
            e = P and leg(P, s, H[j], ct.MARKED_MIN)
            if e:
                E[('h', i, 'h', int(j))] = e
        # lejárat: a legközelebbi megállók, különböző völgyekben (egymástól legalább 4 km-re)
        if len(vn):
            got, gotl = [], []
            for j in sorted(np.nonzero(np.isfinite(d[vn]))[0], key=lambda q: d[vn[q]]):
                lf = 'lift' in V[j]
                if hav(s['p'], V[j]['p']) < 400:
                    if lf:
                        s.setdefault('nl', V[j]['lift'])
                        continue
                    s['near'] = max(s.get('near', 0), 2 if V[j]['rail'] else 1)
                    continue
                G_, far, top = (gotl, 1500, 3) if lf else (got, 4000, 4)
                if len(G_) >= top or any(hav(V[j]['p'], V[g]['p']) < far for g in G_):
                    continue
                P = net.path(pred, vn[j])
                e = P and leg(P, s, V[j], .4)
                if e:
                    E[('h', i, 'v', int(j))] = e
                    G_.append(j)
                    if len(got) >= 4 and len(gotl) >= 3:
                        break
        if i % 200 == 199:
            log(f'{i + 1} ház kész')
    log(f'{len(E)} jelölt')
    want = {int(net.w[x]) for e in E.values() for x, _ in e['P']} | {w for _, W in high.values() for w in W}
    G = ct.Geo(want)
    if want:
        G.apply_file(path, locations=True, idx='flex_mem')
    on = defaultdict(set)
    for r, (_, W) in high.items():
        for w in W:
            on[w].add(r)
    used, legs = {}, []
    for (_, i, kb, j), e in E.items():
        a, b = H[i], (H if kb == 'h' else V)[j]
        pts, sh = [a['p']], Counter()
        for x, u in e['P']:
            q = G.g.get(int(net.w[x]), [])[net.i[x]:net.j[x] + 1]
            pts += q if net.u[x] == u else q[::-1]
            for r in on.get(int(net.w[x]), ()):
                sh[r] += float(net.len[x])
        pts.append(b['p'])
        ids = np.array([x for x, _ in e['P']])
        ln, sc = net.len[ids], net.sac[ids]
        top = next((k for k in range(VF, 0, -1) if float(ln[sc >= k].sum()) >= (15 if k == VF else 30)), 0)
        nm = [r for r, v in sh.most_common() if v >= .4 * e['d']][:3]
        used[a['id']], used[b['id']] = a, b
        legs.append([a['id'], b['id'], round(e['d']), round(100 * e['mk']), bt.enc(bt.rdp(pts, 6)), top, round(float(ln[sc < 0].sum())), nm])
    return used, legs, G.g


def lines(W, g):
    """A nevesített út tagjai minél hosszabb vonalakká fűzve, egyszerűsítve."""
    from shapely.geometry import LineString
    from shapely.ops import linemerge
    L = [LineString([(b, a) for a, b in g[w]]) for w in dict.fromkeys(W) if len(g.get(w, ())) > 1]
    if not L:
        return [], 0
    m = linemerge(L) if len(L) > 1 else L[0]
    P = [[(y, x) for x, y in q.coords] for q in getattr(m, 'geoms', [m])]
    return [bt.enc(bt.rdp(p, 12)) for p in P], sum(hav(a, b) for p in P for a, b in zip(p, p[1:]))


def do_country(path, cc, out):
    from scipy.spatial import cKDTree
    t0 = time.time()
    log = lambda m: print(f'[{time.time() - t0:.0f} s] {m}', file=sys.stderr, flush=True)
    r = Rel()
    r.apply_file(path)
    high = r.high()
    R = Read(r.marked)
    R.apply_file(path, locations=True, idx='flex_mem')
    H = cluster(R.camps, SPOT_H, lambda c: (-c['lv'], -c['beds'], c['n']))
    V = cluster([s for s in R.stops if s['n']], SPOT_V, lambda c: (not c['rail'], c['id']))
    # felvonók: minden állomás jelölt; hogy melyik a felső, az a domborzatból a feltöltésnél derül ki
    LF = [x for x in bl.parse(path, log) if x['y'] and (x['k'] <= 3 or x['y'] == 2)]
    kx = math.cos(math.radians(47))
    xy = lambda p: (p[1] * kx * 111320, p[0] * 110540)
    near = {b: cKDTree([xy(s['p']) for s in q]) if q else None for b, q in ((1, [s for s in R.stops if not s['rail']]), (2, [s for s in R.stops if s['rail']]))}
    lifts = [{'n': x['n'], 'k': x['k'], 'y': x['y'], 'web': x['web'], 'st': [[*s, sum(b for b, t in near.items() if t and t.query(xy(s[1:3]))[0] < 1200)] for s in x['st']]} for x in LF]
    VL = cluster([{'id': f'L{cc}{i}_{j}', 'n': s[0] or (x['n'] or 'Felvonó') + ', felső állomás', 'p': (s[1], s[2]), 'rail': False, 'lift': [i, j]} for i, x in enumerate(lifts) for j, s in enumerate(x['st'])],
                 200, lambda c: c['id'])
    V += VL
    log(f'{len(lifts)} felvonó, {len(VL)} állomás; {len(R.camps)} ház, összevonva {len(H)}; {len(R.stops)} megálló, összevonva {len(V)}; {len(high)} nevesített út')
    vi = {s['id'] for s in V}
    used, legs, g = network(path, R, H, V, high, log)
    pl = cKDTree([xy(p) for p in R.places]) if R.places else None
    for s in H:
        used.setdefault(s['id'], s)
    S = []
    for s in used.values():
        v = s['id'] in vi
        town = ''
        if pl:
            d, k = pl.query(xy(s['p']))
            town = R.places[k][2] if d < (2500 if v else 0) else ''
        S.append({'id': s['id'], 'n': s['n'], 'town': '' if town.lower() in s['n'].lower() else town, 'p': s['p'], 'lv': 3 if v else s['lv'], 'cc': cc,
                  'stop': (2 if s['rail'] else 1) if v else s.get('near', 0), 'beds': s.get('beds', 0), 'open': s.get('open', ''), 'web': s.get('web', ''),
                  'tel': s.get('tel', ''), 'ele': s.get('ele', 0), **({'lift': s.get('lift') or s['nl']} if 'lift' in s or 'nl' in s else {})})
    # nevesített út az, amelyik legalább 12 km, és legalább két menedékház mellett (500 m) megy el
    hp = cKDTree([xy(s['p']) for s in H]) if H else None
    ways = []
    for i, (n, W) in high.items():
        L, ln = lines(W, g)
        near = set()
        if hp and L:
            for q in hp.query_ball_point([xy(p) for t in L for p in bt.resample(bt.dec(t), 150)[0]], 500):
                near.update(q)
        if ln >= 12000 and len(near) >= 2:
            ways.append({'id': i, 'n': n, 'km': round(ln / 1000), 'huts': len(near), 'g': L})
    json.dump({'cc': cc, 'spots': S, 'legs': legs, 'lifts': lifts, 'ways': ways, 'skip': dict(R.skip)}, open(out, 'w'), ensure_ascii=False)
    print(f'### Hüttétől hüttéig – {cc}\n\nKiszolgált ház: **{sum(s["lv"] == 2 for s in H)}**, önellátó vagy bizonytalan: **{sum(s["lv"] == 1 for s in H)}**; '
          f'jelölt napi út: **{len(legs)}**\n\nKimaradt: ' + (', '.join(f'{k}: {v}' for k, v in R.skip.most_common()) or 'semmi') + '\n')
    print('Nevesített utak: ' + (', '.join(f"{w['n']} ({w['km']} km, {w['huts']} ház)" for w in sorted(ways, key=lambda w: -w['huts'])) or 'nincs') + '\n')
    log('kész')


def board(up, dn, d):
    """A hegyi táblák képlete (DIN 33466): perc."""
    v, h = up / 300 + dn / 500, d / 4000
    return 60 * (max(v, h) + min(v, h) / 2)


def tops(D, dem):
    """{hely: felvonó-adat} a felső állomásokhoz: honnan és mivel lehet feljutni (legfeljebb három, egymáshoz érő vonallal)."""
    X = D.get('lifts') or []
    z = iter(dem([(s[1], s[2]) for x in X for s in x['st']]))
    N = [(i, s, next(z)) for i, x in enumerate(X) for s in x['st']]
    of = defaultdict(list)
    for q in N:
        of[q[0]].append(q)
    grid = defaultdict(list)
    for q in N:
        grid[(round(q[1][1] * 200), round(q[1][2] * 140))].append(q)
    first = [0]
    for x in X:
        first.append(first[-1] + len(x['st']))
    out = {}
    for sp in D['spots']:
        if 'lift' not in sp:
            continue
        i, j = sp['lift']
        me = N[first[i] + j]
        if me[2] is None:
            continue
        best, seen, F = None, {i}, [(i, [i])]
        while F:
            l, path = F.pop(0)
            for q in of[l]:
                if q[2] is None:
                    continue
                if me[2] - q[2] >= LIFT_UP:      # inkább ahova busz vagy vonat jár, aztán a kevesebb átszállás, aztán a mélyebb
                    v = (-bool(q[1][3]), len(path), q[2])
                    if best is None or v < best[0]:
                        best = v, q, path
                if len(path) < 3:
                    gy, gx = round(q[1][1] * 200), round(q[1][2] * 140)
                    for a in (-1, 0, 1):
                        for b in (-1, 0, 1):
                            for w in grid.get((gy + a, gx + b), ()):
                                if w[0] not in seen and hav(w[1][1:3], q[1][1:3]) < 200:
                                    seen.add(w[0])
                                    F.append((w[0], path + [w[0]]))
        if best:
            _, q, path = best
            P = [X[l] for l in reversed(path)]
            nm = ', '.join(dict.fromkeys(x['n'] for x in P if x['n']))
            out[sp['id']] = [q[1][0], q[1][1], q[1][2], nm, min(x['k'] for x in P) if len({x['k'] for x in P}) == 1 else 3, min(x['y'] for x in P), q[1][3]]
    return out


def do_publish(out, ver, dem, files):
    os.makedirs(out, exist_ok=True)
    S, L, W, ccs = {}, [], {}, set()
    if isinstance(dem, str):
        from build_graph import sample_dem
        src = dem
        dem = lambda P: sample_dem(src, P, 12)  # noqa: E731
    TOP = {}
    for f in files:
        D = json.load(open(f))
        ccs.add(D['cc'])
        T = tops(D, dem)
        TOP.update(T)
        # az alsó állomás nem kiindulópont: oda busszal vagy vonattal a rendes megállókon át lehet jutni
        no = {s['id'] for s in D['spots'] if s['lv'] == 3 and 'lift' in s and s['id'] not in T}
        # a fogaskerekű és a sikló felső állomása az OSM-ben rendes vasútállomás is: ne szerepeljen kétszer, völgyi megállóként
        up = [s['p'] for s in D['spots'] if s['lv'] == 3 and s['id'] in T and T[s['id']][4] <= 2]
        no |= {s['id'] for s in D['spots'] if s['lv'] == 3 and 'lift' not in s and s['stop'] == 2 and any(hav(s['p'], p) < 300 for p in up)}
        D['spots'] = [s for s in D['spots'] if s['id'] not in no]
        D['legs'] = [l for l in D['legs'] if l[0] not in no and l[1] not in no]
        for s in D['spots']:
            if s['id'] in T:
                s['stop'] = 4 if s['lv'] == 3 else s['stop'] | 4
        for s in D['spots']:
            S.setdefault(s['id'], s)
        L += D['legs']
        for w in D['ways']:
            W.setdefault(w['id'], w)
    EL = bt.climbs([l[4] for l in L], dem, [l[2] for l in L])
    no = sum(e is None for e in EL)
    if not L or no > .05 * len(L):
        sys.exit(f'a napi utak {no}/{len(L)} részéhez nincs domborzat: nem töltjük fel')
    C = []
    for l, e in zip(L, EL):
        if not e:
            continue
        t, b = max(e[7], e[8]), max(board(e[0], e[1], l[2]), board(e[1], e[0], l[2]))
        if min(e[7], e[8]) < (T_MINL if S[l[1]]['lv'] == 3 and S[l[1]]['stop'] & 4 else T_MIN) or t > T_LONG or b > B_LONG:
            continue
        C.append({'l': l, 'e': e, 't': t, 'long': t > T_MAX or b > B_MAX, 'v': S[l[1]]['lv'] == 3})
    # ritkítás: ne legyen külön nap az, ami egy másik ház érintésével két rendes nap; házanként legfeljebb KEEP folytatás
    A = defaultdict(dict)
    for c in C:
        if not c['v']:
            A[c['l'][0]][c['l'][1]] = A[c['l'][1]][c['l'][0]] = c
    keep = {id(c) for c in C if c['v']}
    for i, N in A.items():
        got = []
        for j, c in sorted(N.items(), key=lambda q: (q[1]['l'][5] >= 4, q[1]['long'], q[1]['t'])):
            if any(k in A[j] and N[k]['t'] >= 150 and A[j][k]['t'] >= 150 and N[k]['t'] + A[j][k]['t'] <= 1.12 * c['t'] for k in got):
                continue
            got.append(j)
            if len(got) >= KEEP:
                break
        keep.update(id(N[j]) for j in got)
    # a kiszolgált házak közti utat a bizonytalan helyek ne szorítsák ki
    for i, N in A.items():
        if S[i]['lv'] == 2:
            q = sorted((c for j, c in N.items() if S[j]['lv'] == 2), key=lambda c: (c['l'][5] >= 4, c['long'], c['t']))[:KEEP - 3]
            keep.update(id(c) for c in q)
    C = sorted((c for c in C if id(c) in keep), key=lambda c: c['long'])
    # megálló csak akkor kell, ha vezet onnan út; ház mindig látszik
    use = {x for c in C for x in c['l'][:2]} | {i for i, s in S.items() if s['lv'] != 3}
    ids = {}
    for i in S:
        if i in use:
            ids[i] = len(ids)
    cell = lambda s: f"{math.floor(s['p'][1])}x{math.floor(s['p'][0] * 2)}"
    P = [S[i] for i in ids]
    z = dem([tuple(s['p']) for s in P])
    spots = [[s['n'], s['town'], *s['p'], s['lv'], s['stop'], cell(s), s['beds'] or '', s['open'], s['web'], s['tel'],
              s['ele'] or (round(h) if h is not None else 0), *([TOP[s['id']]] if s['id'] in TOP else [])] for s, h in zip(P, z)]
    wi = {w: n for n, w in enumerate(W)}
    legs, geo = [], defaultdict(dict)
    for n, c in enumerate(C):
        a, b, d, m, g, sac, unk, nm = c['l']
        legs.append([ids[a], ids[b], d, m, c['e'] + [sac, unk], [wi[x] for x in nm if x in wi]])
        geo[cell(S[a])][n] = g
    ns = sum(not c['long'] for c in C)
    if sum(s['lv'] == 2 for s in P) < 150 or ns < 300:
        sys.exit(f"gyanúsan kevés adat ({len(P)} hely, {ns} napi út): nem töltjük fel")
    put = lambda f, o: open(os.path.join(out, f), 'wb').write(gzip.compress(json.dumps(o, separators=(',', ':')).encode(), 9, mtime=0))
    F = {c: f'geo-{c}-{ver}.json.gz' for c in geo}
    for c, g in geo.items():
        put(F[c], g)
    put(f'ways-{ver}.json.gz', {wi[i]: w['g'] for i, w in W.items()})
    json.dump({'v': 1, 'ver': ver, 'kind': 'hut', 'cc': sorted(ccs), 'geo': F, 'wayf': f'ways-{ver}.json.gz', 'ways': [[w['n'], i] for i, w in W.items()],
               'spots': spots, 'legs': legs[:ns], 'long': legs[ns:]}, open(os.path.join(out, 'index.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    G = [bt.grade(c['l'][2], max(c['e'][:2]), c['e'][6], c['l'][5]) for c in C]
    alp = sum(c['l'][5] >= 4 for c in C)
    lone = sum(s['lv'] == 2 and not any(ids[S_] in l[:2] for l in legs[:ns]) for S_, s in S.items() if S_ in ids) if len(legs) < 20000 else '?'
    print(f"### Hüttétől hüttéig, összesen\n\n| | |\n|---|---:|\n| kiszolgált ház | {sum(s['lv'] == 2 for s in P)} |\n| önellátó vagy bizonytalan | {sum(s['lv'] == 1 for s in P)} |\n"
          f"| völgyi megálló | {sum(s['lv'] == 3 and s['stop'] != 4 for s in P)} |\n| felvonó vagy fogaskerekű felső állomása | {sum(s['lv'] == 3 and s['stop'] == 4 for s in P)} |\n| napi út (7 óráig) | {ns} |\n| hosszabb nap (9 óráig) | {len(C) - ns} |\n| ebből völgyi fel- vagy lejárat | {sum(c['v'] and S[c['l'][1]]['stop'] != 4 for c in C)} |\n| ebből felvonó felső állomásáról vagy állomásáig | {sum(c['v'] and S[c['l'][1]]['stop'] == 4 for c in C)} |\n"
          f"| könnyű / közepes / nehéz | {' / '.join(str(G.count(k)) for k in (1, 2, 3))} |\n| alpesi út vagy mászóút van benne | {alp} |\n| kiszolgált ház napi út nélkül | {lone} |\n"
          f"| nevesített út | {len(W)} |\n")


if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == 'country' and len(a) == 4:
        do_country(*a[1:])
    elif a and a[0] == 'publish' and len(a) > 4:
        do_publish(a[1], a[2], a[3], a[4:])
    else:
        sys.exit(__doc__)
