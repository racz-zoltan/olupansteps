#!/usr/bin/env python3
"""Sátorháló: felmérés arról, hol lehet egy országban sátorhelytől sátorhelyig vándorolni.

használat: count_tents.py <ország szűrt kivonata .osm.pbf> <országkód> [kimeneti mappa]

A bemenet (osmium tags-filter): w/highway r/route=hiking,foot nwr/tourism=camp_site,camp_pitch,caravan_site
  n/highway=bus_stop nw/public_transport=platform n/railway=station,halt n/place=city,town,village,hamlet
Az appot és az R2 tárolót nem érinti: csak számol, összefoglalót (Markdown), adatot (JSON) és mintatúrákat (GPX) ír.

Szabályok (megállapodás, 2026-12-23):
  - egy nap legfeljebb 20 km (nagy zsákkal), legalább 5 km;
  - csak sátrazásra jelölt hely. „szigorú”: az OSM-ben kifejezetten sátras (tents=yes, vagy sátorhelyként felvett camp_pitch);
    „bővebb”: ezek és azok a kempingek, amelyeknél az OSM nem ír a sátorról semmit. A sátrat kizáró (tents=no), magán, csak
    csoportos, csak lakókocsis és bezárt hely mindkettőből kimarad. Esőbeálló, kilátó, vadkemping nem számít;
  - két hely akkor van összekötve, ha a napi út legalább fele jelzett turistaút;
  - ahol megszakad a lánc, busz vagy vonat hidalhat át, de csak két rendes sátorhely között, amelyeknél közel van megálló.
    A menetrendet ez a felmérés nem ismeri: a híd csak LEHETŐSÉG.
"""
import json
import math
import os
import re
import sys
import time
from array import array
from collections import Counter, defaultdict
from xml.sax.saxutils import escape

import numpy as np
import osmium
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_graph import SAC, no_foot, walkable  # ugyanaz a járhatósági szabály, mint az app úthálózatánál

DAY_MAX, DAY_MIN = 20000, 5000     # egy nap hossza (m)
DAY_LONG = 24000                  # az egyetlen megengedett hosszabb nap (csak külön kérésre, build_tents.py)
MARKED_MIN = 0.5                   # a napi út ennyi része legyen jelzett
SNAP = 600                         # a sátorhely és a legközelebbi út között legfeljebb ennyi (m)
SPOT = 2000                        # ennél közelebbi helyek egy állomásnak számítanak (m)
STOP_BUS, STOP_RAIL = 1200, 2000   # megálló a sátorhelytől légvonalban (m)
HOP_MIN, HOP_MAX = 8000, 40000     # áthidalás légvonalban (m)
CLOSED = re.compile(r'nem üzemel|bezárt|megszűnt|felhagy|closed permanently|permanently closed|out of business|abandoned|geschlossen dauerhaft', re.I)
YES = {'yes', 'designated', 'only', 'permissive', 'customers'}
ROAD_MAX = 1000                    # jelöletlen autóút (elsőrendű, másodrendű) lakott helyen kívül egy napi úton legfeljebb ennyi (m)
TOWN = {'residential', 'living_street', 'pedestrian'}
BIG = {'primary', 'primary_link', 'trunk', 'trunk_link', 'secondary', 'secondary_link'}


def tent_level(t):
    """(szint, ok): 2 = kifejezetten sátras, 1 = kemping, sátorról nincs adat, 0 = kizárva; None = nem kemping."""
    k = t.get('tourism')
    if k not in ('camp_site', 'camp_pitch', 'caravan_site'):
        return None
    te = (t.get('tents') or '').lower()
    if te == 'no':
        return 0, 'sátorral nem használható'
    if t.get('access') in ('private', 'no', 'members'):
        return 0, 'magánterület'
    if t.get('group_only') == 'yes' or t.get('scout') == 'yes':
        return 0, 'csak csoportnak'
    if t.get('permanent_camping') == 'only' or t.get('caravans') == 'only' or t.get('static_caravans') == 'only':
        return 0, 'csak lakókocsi'
    if any(t.get(p) for p in ('disused', 'abandoned')) or t.get('opening_hours') in ('closed', 'off') \
            or CLOSED.search(' '.join(t.get(x) or '' for x in ('name', 'description', 'note', 'fixme'))):
        return 0, 'bezárt'
    if te in YES:
        return 2, ''
    if k == 'caravan_site':
        return 0, 'csak lakókocsi'
    if k == 'camp_pitch':
        if t.get('caravans') in YES or t.get('camp_pitch') == 'caravan' or t.get('camp_pitch:type') in ('caravan', 'motorhome'):
            return 0, 'csak lakókocsi'
        return 2 if t.get('camp_pitch') == 'tent' or t.get('camp_pitch:type') == 'tent' else 1, ''
    if t.get('camp_site') == 'pitch' or t.get('backcountry') == 'yes':
        return 2, ''
    return 1, ''


def hav(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742000 * math.asin(math.sqrt(h))


class Rel(osmium.SimpleHandler):
    """1. menet: a jelzett turistautak tagjai (a szuper-relációk szakaszai maguk is relációk, így benne vannak)."""

    def __init__(self):
        super().__init__()
        self.marked = set()

    def relation(self, r):
        t = r.tags
        if t.get('route') in ('hiking', 'foot') and t.get('state') not in ('proposed', 'disused', 'abandoned'):
            self.marked.update(m.ref for m in r.members if m.type == 'w')


class Read(osmium.SimpleHandler):
    """2. menet: pontok és járható utak."""

    def __init__(self, marked):
        super().__init__()
        self.mk = marked
        self.camps, self.places, self.bus, self.rail = [], [], [], []
        self.skip = Counter()
        # tömör tömbök (Ausztriában több tízmillió pont): csomópont-azonosító, koordináta, pontszám utanként
        self.ref, self.la, self.lo, self.cnt = array('q'), array('i'), array('i'), array('i')
        self.wid, self.wfac, self.wmk, self.wpt = array('q'), array('f'), array('b'), array('b')
        self.wres, self.wbig = array('b'), array('b')   # lakóutca; jelöletlen autóút
        self.wsac = array('b')   # az út nehézsége (sac_scale 1–6); -1: ösvény jelölt nehézség nélkül; 0: út

    def camp(self, t, la, lo, big):
        r = tent_level(t)
        if r is None:
            return
        if not r[0]:
            self.skip[r[1]] += 1
            return
        self.camps.append({'n': t.get('name:hu') or t.get('name') or '', 'p': (round(la, 5), round(lo, 5)), 'lv': r[0], 'big': big,
                           'pitch': t.get('tourism') == 'camp_pitch', 'fee': t.get('fee') or '', 'open': t.get('opening_hours') or t.get('seasonal') or '',
                           'web': (t.get('website') or t.get('contact:website') or '')[:160]})

    def node(self, n):
        t = n.tags
        if not len(t) or not n.location.valid():
            return
        la, lo = n.location.lat, n.location.lon
        self.camp(t, la, lo, False)
        if t.get('railway') in ('station', 'halt') and t.get('station') not in ('subway', 'light_rail', 'miniature') and t.get('usage') != 'tourism':
            self.rail.append((la, lo))
        elif t.get('highway') == 'bus_stop' or t.get('public_transport') == 'platform' and t.get('bus') == 'yes':
            self.bus.append((la, lo))
        if t.get('place') in ('city', 'town', 'village', 'hamlet') and t.get('name'):
            self.places.append((la, lo, t.get('name:hu') or t.get('name')))

    def way(self, w):
        t = w.tags
        hw = t.get('highway')
        if not hw:
            if t.get('tourism') and not w.is_closed():
                P = [(n.lat, n.lon) for n in w.nodes if n.location.valid()]
                if P:
                    self.camp(t, sum(p[0] for p in P) / len(P), sum(p[1] for p in P) / len(P), True)
            return
        if not walkable(t) or no_foot(t):
            return
        ns = [(n.ref, n.lat, n.lon) for n in w.nodes if n.location.valid()]
        if len(ns) < 2:
            return
        mk = w.id in self.mk
        for i, la, lo in ns:
            self.ref.append(i)
            self.la.append(round(la * 1e7))
            self.lo.append(round(lo * 1e7))
        self.cnt.append(len(ns))
        self.wid.append(w.id)
        self.wmk.append(mk)
        self.wpt.append(hw in ('path', 'track', 'footway', 'bridleway', 'steps'))
        self.wsac.append(SAC.get(t.get('sac_scale') or '', -1 if hw == 'path' else 0))
        self.wres.append(hw in TOWN)
        self.wbig.append(hw in BIG and not mk)
        # a jelzett út előnyben, forgalmas út csak szükségből
        self.wfac.append(1.0 if mk else 3.0 if hw in BIG else 1.6 if hw == 'tertiary' else 1.25)

    def area(self, a):  # kempingek területként (zárt vonal vagy multipoligon)
        if a.tags.get('tourism') not in ('camp_site', 'camp_pitch', 'caravan_site'):
            return
        P = [(n.lat, n.lon) for r in a.outer_rings() for n in r if n.location.valid()]
        if P:
            self.camp(a.tags, sum(p[0] for p in P) / len(P), sum(p[1] for p in P) / len(P), True)


class Geo(osmium.SimpleHandler):
    def __init__(self, want):
        super().__init__()
        self.want, self.g = want, {}

    def way(self, w):
        if w.id in self.want:
            self.g[w.id] = [(round(n.lat, 6), round(n.lon, 6)) for n in w.nodes if n.location.valid()]


class Net:
    """Az úthálózat elágazásokra egyszerűsítve (scipy ritka mátrix)."""

    def __init__(self, R):
        allr, wn = np.array(R.ref, dtype=np.int64), np.array(R.cnt, dtype=np.int64)
        ids, first, inv, cnt = np.unique(allr, return_index=True, return_inverse=True, return_counts=True)
        end = np.zeros(len(ids), bool)
        off = np.concatenate([[0], np.cumsum(wn)]).astype(np.int64)
        end[inv[off[:-1]]] = True
        end[inv[off[1:] - 1]] = True
        key = end | (cnt > 1)
        num = np.cumsum(key) - 1
        C = np.column_stack([np.array(R.la, dtype=np.int32)[first] / 1e7, np.array(R.lo, dtype=np.int32)[first] / 1e7])
        R.ref = R.la = R.lo = None
        # lakott hely: a közelben lakóutca van (kb. 130–250 m-es rács)
        cell = lambda P: np.floor(P[:, 0] / .0012).astype(np.int64) * 10 ** 6 + np.floor(P[:, 1] / .0018).astype(np.int64)
        town = np.unique(cell(C[inv[np.repeat(np.array(R.wres, dtype=bool), wn)]]))
        del allr, first, ids
        # köztes csomópont legalább 300 m-enként, hogy az út mellett fekvő kemping is rákapcsolódjon
        U, V, L, W, I, J = [], [], [], [], [], []
        extra, nk = {}, int(key.sum())
        rad = np.radians(C)
        for w in range(len(wn)):
            a, b = off[w], off[w + 1]
            q = inv[a:b]
            la, lo = rad[q, 0], rad[q, 1]
            h = np.sin(np.diff(la) / 2) ** 2 + np.cos(la[:-1]) * np.cos(la[1:]) * np.sin(np.diff(lo) / 2) ** 2
            d = 12742000 * np.arcsin(np.sqrt(h))
            s, acc = 0, 0.0
            for i in range(1, len(q)):
                acc += d[i - 1]
                if key[q[i]] or acc >= 300:
                    for z in (s, i):
                        if not key[q[z]] and q[z] not in extra:
                            extra[q[z]] = nk + len(extra)
                    U.append(num[q[s]] if key[q[s]] else extra[q[s]])
                    V.append(num[q[i]] if key[q[i]] else extra[q[i]])
                    L.append(acc)
                    W.append(w)
                    I.append(s)
                    J.append(i)
                    s, acc = i, 0.0
        self.n = nk + len(extra)
        self.C = np.concatenate([C[key], C[list(extra)] if extra else np.zeros((0, 2))])
        U, V, L, W, I, J = (np.array(x) for x in (U, V, L, W, I, J))
        fac, mk, pt = np.array(R.wfac, dtype=np.float64), np.array(R.wmk, dtype=bool), np.array(R.wpt, dtype=bool)
        a, b = np.minimum(U, V), np.maximum(U, V)
        mid = (self.C[U] + self.C[V]) / 2
        near = np.zeros(len(U), bool)
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                near |= np.isin(cell(mid + np.array([i * .0012, j * .0018])), town)
        road = np.array(R.wbig, dtype=bool)[W] & ~near    # jelöletlen autóút lakott helyen kívül: csak végszükségből
        cost = np.maximum(L, 0.5) * fac[W] * np.where(road, 4.0, 1.0)
        k = a.astype(np.int64) * self.n + b
        o = np.lexsort((cost, k))
        k = k[o]
        f = np.concatenate([[True], k[1:] != k[:-1]]) & (a[o] != b[o])  # párhuzamos élekből a legolcsóbb, hurok nélkül
        o = o[f]
        self.key, self.a, self.len, self.mk = k[f], a[o], L[o], mk[W[o]]
        self.pt = pt[W[o]]
        self.sac = np.array(R.wsac, dtype=np.int8)[W[o]]
        self.road = road[o]
        self.w, self.i, self.j, self.u = np.array(R.wid)[W[o]], I[o], J[o], U[o]
        x, y, c = a[o], b[o], cost[o]
        self.M = csr_matrix((np.concatenate([c, c]), (np.concatenate([x, y]), np.concatenate([y, x]))), shape=(self.n, self.n))
        ln = (self.len * np.where(self.road, 10.0, 1.0)).clip(.5)
        self.Mlen = csr_matrix((np.concatenate([ln, ln]), (np.concatenate([x, y]), np.concatenate([y, x]))), shape=(self.n, self.n))
        _, self.comp = connected_components(self.M, directed=False)
        size = np.bincount(self.comp)
        self.good = size[self.comp] >= 200  # elszigetelt útdarabra nem kapcsolunk rá sátorhelyet
        self.good_i = np.nonzero(self.good)[0]
        if not len(self.good_i):
            self.good_i = np.arange(self.n)
        self.kx = math.cos(math.radians(float(np.median(self.C[:, 0]))))
        self.tree = cKDTree(self.xy(self.C[self.good_i]))

    def xy(self, P):
        P = np.asarray(P, float).reshape(-1, 2)
        return np.column_stack([P[:, 1] * 111320 * self.kx, P[:, 0] * 110540])

    def edge(self, u, v):
        i = np.searchsorted(self.key, int(min(u, v)) * self.n + int(max(u, v)))
        return i

    def path(self, pred, t):
        E, c = [], t
        while pred[c] >= 0:
            E.append((self.edge(pred[c], c), pred[c]))
            c = pred[c]
        return E[::-1]


def spots(camps, merged=None):
    """Egymáshoz közeli helyek (pl. egy tóparti kempingsor) egy állomás: a kifejezetten sátras, nevesített hely képviseli."""
    order = sorted(camps, key=lambda c: (-c['lv'], not c['n'], c['pitch'], -c['big']))
    out, grid = [], defaultdict(list)
    for c in order:
        gx, gy = int(c['p'][1] // .05), int(c['p'][0] // .05)
        near = [s for dx in (-1, 0, 1) for dy in (-1, 0, 1) for s in grid[(gx + dx, gy + dy)] if hav(s['p'], c['p']) < SPOT]
        if near:
            near[0]['more'] += 1
            if merged is not None:
                merged.append((c, near[0]))
            continue
        s = dict(c, more=0)
        out.append(s)
        grid[(gx, gy)].append(s)
    return out


def legs(net, S, top=0):
    """Napi utak: minden állomásból a 20 km-en belül elérhetők (jelzett úton előnyben; ha az túl hosszú, a legrövidebb).

    Ha top nagyobb a napi határnál, azok a párok is bekerülnek, amelyek csak hosszabb úton (legfeljebb top) köthetők össze;
    ahol van 20 km-en belüli jó út, mindig az marad."""
    on = [i for i, s in enumerate(S) if s['node'] is not None]
    node = np.array([S[i]['node'] for i in on], dtype=np.int64)
    E = {}
    for x, i in enumerate(on):
        T = [(net.M, DAY_MAX * 1.6, DAY_MIN, DAY_MAX), (net.Mlen, DAY_MAX + 9 * ROAD_MAX, DAY_MIN, DAY_MAX)]
        if top > DAY_MAX:
            T += [(net.M, top * 1.6, DAY_MAX, top), (net.Mlen, top + 9 * ROAD_MAX, DAY_MAX, top)]
        for M, lim, lo, hi in T:
            d, pred = dijkstra(M, directed=False, indices=int(node[x]), limit=lim, return_predecessors=True)
            for y in np.nonzero(np.isfinite(d[node]))[0]:
                j = on[y]
                if j <= i or ((i, j) in E and E[(i, j)]['mk'] >= MARKED_MIN):
                    continue
                P = net.path(pred, node[y])
                if not P:
                    continue
                ix = np.array([p[0] for p in P])
                L = float(net.len[ix].sum()) + S[i]['snap'] + S[j]['snap']
                if not lo <= L <= hi or float(net.len[ix][net.road[ix]].sum()) > ROAD_MAX:
                    continue
                m = float(net.len[ix][net.mk[ix]].sum()) / L
                if (i, j) not in E or m > E[(i, j)]['mk']:
                    E[(i, j)] = {'d': L, 'mk': m, 'P': P}
    return E


def chains(S, E, limit=200000, top=40, nmax=12):
    """Vándorló láncok: minden nap új helyre, visszafordulás nélkül (két nappal később is legalább 5 km-re)."""
    A = defaultdict(dict)
    for (i, j), e in E.items():
        if e['mk'] >= MARKED_MIN:
            A[i][j] = A[j][i] = e
    best, loops = [], []
    for s in A:
        n = [0]

        def go(path, used):
            n[0] += 1
            if n[0] > limit // max(1, len(A)) + 200:
                return
            ext = False
            for j in sorted(A[path[-1]], key=lambda q: -A[path[-1]][q]['mk']):
                if j == s and 4 <= len(path) + 1 <= 9 and path[1] < path[-1]:
                    loops.append(path + [s])
                if j in used or len(path) > 1 and hav(S[path[-2]]['p'], S[j]['p']) < DAY_MIN:
                    continue
                if len(path) >= nmax:
                    continue
                ext = True
                go(path + [j], used | {j})
            if not ext and len(path) >= 3 and path[0] < path[-1]:
                best.append(path)
        go([s], {s})

    def info(p):
        L = [A[a][b] for a, b in zip(p, p[1:])]
        d = sum(e['d'] for e in L)
        return {'s': p, 'km': d / 1000, 'mk': sum(e['d'] * e['mk'] for e in L) / d, 'days': len(L)}

    def pick(C, key):
        C = sorted((info(p) for p in {tuple(x) for x in C}), key=key)
        out = []
        for c in C:
            q = set(c['s'])
            if all(len(q & set(o['s'])) / min(len(q), len(o['s'])) <= .5 for o in out):
                out.append(c)
            if len(out) >= top:
                break
        return out
    return A, pick(best, lambda c: (-c['days'], -c['mk'])), pick(loops, lambda c: (-c['mk'], -c['days']))


def bridges(S, A, C):
    """Láncok, amelyeket egy buszos vagy vonatos nap köt össze két megállóhoz közeli, rendes sátorhely között."""
    out = []
    T = [i for i, s in enumerate(S) if s['bus'] or s['rail']]
    sub = {}  # a végpontok lehetséges leghosszabb lánca
    for c in C:
        for p in (c['s'], c['s'][::-1]):
            for k in range(len(p)):
                q = p[k:]
                if len(q) > len(sub.get(q[0], ())):
                    sub[q[0]] = q
    for x, i in enumerate(T):
        for j in T[x + 1:]:
            d = hav(S[i]['p'], S[j]['p'])
            if not HOP_MIN <= d <= HOP_MAX or j in A.get(i, {}):
                continue
            a, b = sub.get(i, (i,)), sub.get(j, (j,))
            if set(a) & set(b) or len(a) + len(b) < 4:
                continue
            out.append({'a': list(a)[::-1], 'b': list(b), 'hop': d / 1000, 'rail': bool(S[i]['rail'] and S[j]['rail']),
                        'by': '/'.join([n for k, n in (('rail', 'vonat'), ('bus', 'busz')) if S[i][k] and S[j][k]]) or 'busz és vonat'})
    out.sort(key=lambda t: (-min(4, len(t['a'])) - min(4, len(t['b'])), not t['rail'], t['hop']))
    res = []
    for t in out:
        q = set(t['a'] + t['b'])
        if all(len(q & set(o['a'] + o['b'])) / len(q) <= .5 for o in res):
            res.append(t)
        if len(res) >= 12:
            break
    return len(out), res


def gpx(name, S, seq, E, G, net):
    """A lánc GPX-ben: naponként egy nyomvonalszakasz, a sátorhelyek pontként."""
    o = ['<?xml version="1.0" encoding="UTF-8"?>', '<gpx version="1.1" creator="Olupan Séta – sátorháló-felmérés" xmlns="http://www.topografix.com/GPX/1/1">',
         f'<metadata><name>{escape(name)}</name><desc>Kísérleti felmérés, © OpenStreetMap közreműködők. A nyitvatartást ellenőrizd.</desc></metadata>']
    for i in seq:
        o.append(f'<wpt lat="{S[i]["p"][0]}" lon="{S[i]["p"][1]}"><name>{escape(label(S[i]))}</name><desc>Sátorhely</desc></wpt>')
    o.append(f'<trk><name>{escape(name)}</name>')
    for a, b in zip(seq, seq[1:]):
        P = E[(min(a, b), max(a, b))]['P']
        pts = []
        for e, u in P:
            g = G.get(int(net.w[e]), [])[net.i[e]:net.j[e] + 1]
            pts += g if net.u[e] == u else g[::-1]
        if a > b:
            pts = pts[::-1]
        pts = [S[a]['p']] + [p for k, p in enumerate(pts) if not k or p != pts[k - 1]] + [S[b]['p']]
        o.append('<trkseg>' + ''.join(f'<trkpt lat="{p[0]}" lon="{p[1]}"/>' for p in pts) + '</trkseg>')
    return '\n'.join(o + ['</trk></gpx>'])


def label(s):
    n = s['n'] or 'névtelen sátorhely'
    return n if not s.get('town') or s['town'].lower() in n.lower() else f"{n} ({s['town']})"


def survey(net, R, lv):
    S = spots([c for c in R.camps if c['lv'] >= lv])
    if not S:
        return S, {}, {}, [], [], (0, [])
    X = net.xy([s['p'] for s in S])
    d, ix = net.tree.query(X)
    near = lambda L, m: cKDTree(net.xy(L)).query(X)[0] <= m if L else np.zeros(len(S), bool)
    bus, rail = near(R.bus, STOP_BUS), near(R.rail, STOP_RAIL)
    pl = cKDTree(net.xy([p[:2] for p in R.places])).query(X) if R.places else None
    for k, s in enumerate(S):
        # nagy terület közepe messze eshet az úttól
        ok = d[k] <= (SNAP * 1.5 if s['big'] else SNAP)
        s.update(node=int(net.good_i[ix[k]]) if ok else None, snap=float(d[k]) if ok else 0, bus=bool(bus[k]), rail=bool(rail[k]),
                 town=R.places[pl[1][k]][2] if pl is not None and pl[0][k] < 6000 else '')
    E = legs(net, S)
    A, C, O = chains(S, E)
    return S, E, A, C, O, bridges(S, A, C)


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        sys.exit(__doc__)
    path, cc, out = a[0], a[1], a[2] if len(a) > 2 else '.'
    os.makedirs(out, exist_ok=True)
    t0 = time.time()
    log = lambda m: print(f'[{time.time() - t0:.0f} s] {m}', file=sys.stderr, flush=True)
    r = Rel()
    r.apply_file(path)
    R = Read(r.marked)
    R.apply_file(path, locations=True, idx='flex_mem')
    log(f'{len(R.camps)} sátorhely, {len(R.cnt)} járható út')
    if not len(R.cnt):
        sys.exit('nincs járható út a kivonatban')
    net = Net(R)
    log(f'úthálózat: {net.n} csomópont, {len(net.key)} él')

    n2, n1 = sum(c['lv'] == 2 for c in R.camps), sum(c['lv'] == 1 for c in R.camps)
    md = [f'## Sátorháló – {cc}', '', f'Kifejezetten sátras hely: **{n2}** · kemping, sátorról nincs adat: **{n1}** · kizárva: {sum(R.skip.values())}'
          + (f" ({', '.join(f'{k}: {v}' for k, v in R.skip.most_common())})" if R.skip else ''), '']
    data = {'country': cc, 'rules': {'day_max_m': DAY_MAX, 'marked_min': MARKED_MIN}, 'excluded': dict(R.skip), 'levels': {}}
    res = []
    for lv, nm, fn in ((2, 'Szigorú: csak a kifejezetten sátras helyek', 'szigoru'), (1, 'Bővebb: azok a kempingek is, ahol a sátorról nincs adat', 'bovebb')):
        x = survey(net, R, lv)
        res.append((fn, nm, x))
        log(f'{fn}: {len(x[0])} állomás, {len(x[1])} napi út, {len(x[3])} lánc')
    want = {int(net.w[e]) for _, _, (S, E, A, C, O, B) in res for c in C[:10] + O[:5] for p, q in zip(c['s'], c['s'][1:]) for e, _ in E[(min(p, q), max(p, q))]['P']}
    g = Geo(want)
    if want:
        g.apply_file(path, locations=True, idx='flex_mem')
    for fn, nm, (S, E, A, C, O, (nb, B)) in res:
        good = [e for e in E.values() if e['mk'] >= MARKED_MIN]
        md += [f'### {nm}', '', '| | |', '|---|---:|', f'| állomás (2 km-en belüli helyek összevonva) | {len(S)} |',
               f'| ebből megállóhoz közel (busz 1,2 km, vonat 2 km) | {sum(s["bus"] or s["rail"] for s in S)} |',
               f'| gyalog összeköthető pár, 5–20 km | {len(E)} |', f'| ebből legalább félig jelzett úton | {len(good)} |',
               f'| állomás, amelynek van ilyen szomszédja | {len(A)} |', f'| lehetséges buszos vagy vonatos híd | {nb} |', '']

        def rows(T, kind, k):
            for x, c in enumerate(T[:k], 1):
                f = f'{cc}-{fn}-{kind}-{x}.gpx'
                name = f"{label(S[c['s'][0]])} – {label(S[c['s'][-1]])}, {c['days']} nap" if kind == 'lanc' else f"Kör: {label(S[c['s'][0]])}, {c['days']} nap"
                with open(os.path.join(out, f), 'w') as h:
                    h.write(gpx(name, S, c['s'], E, g.g, net))
                md.append(f"{x}. **{c['days']} nap, {c['km']:.0f} km, {c['mk'] * 100:.0f}% jelzett**: {' → '.join(label(S[i]) for i in c['s'])}")
            md.append('')
        md += ['**Leghosszabb láncok (busz nélkül)**', '']
        rows(C, 'lanc', 10) if C else md.extend(['Nincs legalább kétnapos lánc.', ''])
        if O:
            md += ['**Körtúrák**', '']
            rows(O, 'kor', 5)
        if B:
            md += ['**Láncok egy buszos vagy vonatos nappal** (a menetrend nincs ellenőrizve)', '']
            for x, t in enumerate(B, 1):
                md.append(f"{x}. {' → '.join(label(S[i]) for i in t['a'])} **⇢ {t['by']}, {t['hop']:.0f} km légvonalban ⇢** {' → '.join(label(S[i]) for i in t['b'])}")
            md.append('')
        data['levels'][fn] = {
            'spots': [{k: s[k] for k in ('n', 'town', 'p', 'lv', 'more', 'fee', 'open', 'web', 'bus', 'rail')} for s in S],
            'legs': [[i, j, round(e['d']), round(e['mk'], 2)] for (i, j), e in sorted(E.items())],
            'chains': [{'s': list(c['s']), 'km': round(c['km'], 1), 'marked': round(c['mk'], 2)} for c in C],
            'loops': [{'s': list(c['s']), 'km': round(c['km'], 1), 'marked': round(c['mk'], 2)} for c in O],
            'bridges': [{'a': t['a'], 'b': t['b'], 'hop_km': round(t['hop'], 1), 'rail': t['rail']} for t in B]}
    md = '\n'.join(md) + '\n'
    print(md)
    with open(os.path.join(out, f'{cc}-osszefoglalo.md'), 'w') as f:
        f.write(md)
    with open(os.path.join(out, f'{cc}-satorhalo.json'), 'w') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    log('kész')


if __name__ == '__main__':
    main()
