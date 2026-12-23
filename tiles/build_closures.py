#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Erdőlátogatási korlátozások (Magyarország) a heyjoe.hu nyílt GeoJSON-jából, az appnak tömörítve.

Forrás: https://heyjoe.hu/index.php?oldal=erdolatogatasi_korlatozas_terkep
A heyjoe.hu saját webes térképen való felhasználást enged, hivatkozást kér: az app minden helyen kiírja.

A napok a leírás végén, külön sorokban állnak: „<br>2027-01-16 - 2027-01-16<br>”. Csak ezt olvassuk ki, a mondatokból
nem következtetünk. Ha nincs ilyen sor, a start és az end mező számít.

használat: build_closures.py be.geojson előző.json|- ki.json [ÉÉÉÉ-HH-NN]
Hibás vagy gyanúsan hiányos bemenetnél 2-es kóddal kilép, és nem ír fájlt (a korábbi marad érvényben).
"""
import datetime as dt, html, json, re, sys, time
from urllib.parse import urlparse

from shapely.affinity import scale
from shapely import force_2d
from shapely.geometry import shape
from shapely.ops import unary_union
from shapely.validation import make_valid

KX = 0.675                      # cos(47,5°): így a fok mindkét irányban közel ugyanannyi méter
M = 1 / 111320                  # egy méter, fokban
DAY = re.compile(r'(?:^|[\s>])(20\d\d-\d\d-\d\d)\s*[-–]\s*(20\d\d-\d\d-\d\d)(?=$|[\s<])')
# a jelzett turistautak kivétele: csak egyértelmű megfogalmazásnál
TRX = re.compile(r'(?:turista|jelzett)[^.!?]{0,90}(?:kivétel|kivéve)|(?:kivétel|kivéve)[^.!?]{0,90}(?:turista|jelzett)'
                 r'|nem (?:érinti|vonatkozik)[^.!?]{0,60}(?:turista|jelzett)|(?:turista|jelzett)[^.!?]{0,60}nem (?:érint|vonatkozik)', re.I)


def iso(s):
    try:
        return dt.date.fromisoformat(s or '')
    except (ValueError, TypeError):
        return None


def days(p, today):
    out = set()
    for a, b in DAY.findall(re.sub(r'<br\s*/?>', '\n', p.get('description') or '')):
        a, b = iso(a), iso(b)
        if a and b and a <= b:
            out.add((a, b))
    if not out:
        a, b = iso(p.get('start')), iso(p.get('end'))
        if a and b and a <= b:
            out.add((a, b))
    return sorted((a.isoformat(), b.isoformat()) for a, b in out if b >= today)


def text(s):
    s = re.sub(r'<br\s*/?>|</p>|</li>', '\n', s or '', flags=re.I)
    s = html.unescape(re.sub(r'<[^>]*>', '', s))
    L = [re.sub(r'\s+', ' ', x).strip() for x in s.split('\n')]
    s = '\n'.join(x for x in L if x and not re.fullmatch(r'20\d\d-\d\d-\d\d\s*[-–]\s*20\d\d-\d\d-\d\d', x))
    if len(s) > 1200:
        s = s[:1200].rsplit(' ', 1)[0] + ' …'
    return s


def name(s):
    """„Mecsekerdő Zrt.: 02-501160-406 (Nyugat-Mecsek Vadászterület)” → „Mecsekerdő Zrt.: Nyugat-Mecsek Vadászterület”"""
    s = re.sub(r'\s+', ' ', html.unescape(s or '')).strip()
    t = re.sub(r'\b\d\d-\d{6}-\d{3}\b\s*', '', s).strip()
    if t != s:
        t = re.sub(r':\s*\((.+)\)$', r': \1', t)
    return t.rstrip(' :') or 'Korlátozás'


def link(u):
    u = (u or '').strip()
    q = urlparse(u)
    return u if q.scheme in ('http', 'https') and q.netloc else ''


def rings(g):
    """Egyszerűsített, méterben közel egyenletes sokszög; a vonalból (lezárt útszakasz) 20 m széles sáv lesz."""
    g = scale(make_valid(force_2d(shape(g))), KX, 1, origin=(0, 0))
    if g.geom_type.endswith(('LineString', 'Point')) or g.area < 5e4 * M * M:   # vonal vagy 5 hektárnál kisebb folt
        g = g.buffer(20 * M, 4)
    g = scale(g.simplify(8 * M), 1 / KX, 1, origin=(0, 0))
    return [p for p in getattr(g, 'geoms', [g]) if p.geom_type == 'Polygon' and not p.is_empty]


def build(src, today):
    F = src.get('features')
    if src.get('type') != 'FeatureCollection' or not isinstance(F, list):
        raise ValueError('nem FeatureCollection')
    by, bad = {}, 0
    for f in F:
        try:
            p = f['properties']
            d = days(p, today)
            if not d:
                continue
            P = rings(f['geometry'])
            if not P:
                raise ValueError('üres terület')
            k = str(p.get('id'))
            by.setdefault(k, {'p': p, 'd': d, 'g': []})['g'] += P
        except Exception as e:  # noqa: BLE001  egy hibás elem miatt a többi ne vesszen el
            bad += 1
            print('::warning::kihagyott elem:', (f or {}).get('properties', {}).get('id') if isinstance(f, dict) else '?', e)
    out = []
    for k, x in by.items():
        g = unary_union(x['g'])
        P = [q for q in getattr(g, 'geoms', [g]) if q.geom_type == 'Polygon']
        t = text(x['p'].get('description'))
        b = g.bounds
        o = {'id': k, 'n': name(x['p'].get('ceg')), 'd': x['d'], 'x': t,
             'b': [round(v, 5) for v in b],
             'g': [[[[round(a, 5), round(c, 5)] for a, c in r.coords] for r in (q.exterior, *q.interiors)] for q in P]}
        u = link(x['p'].get('url'))
        if u:
            o['u'] = u
        if TRX.search(t):
            o['tr'] = 1
        out.append(o)
    out.sort(key=lambda o: (o['d'][0], o['id']))
    return out, len(F), bad


def main():
    inp, prev, outp = sys.argv[1:4]
    today = iso(sys.argv[4]) if len(sys.argv) > 4 else dt.date.today()
    try:
        L, n, bad = build(json.load(open(inp, encoding='utf-8-sig')), today)
    except Exception as e:  # noqa: BLE001
        print('::error::a forrás nem olvasható:', e)
        sys.exit(2)
    old = 0
    try:
        P = json.load(open(prev, encoding='utf-8')) if prev != '-' else {}
        old = sum(1 for o in P.get('items', []) if o['d'][-1][1] >= today.isoformat())
    except Exception:  # noqa: BLE001
        pass
    # ami tegnap még érvényes volt, az ma nem tűnhet el tömegesen: akkor inkább a tegnapi lista marad
    if (n and bad > n * .2) or (old >= 10 and len(L) < old * .4):
        print(f'::error::gyanúsan hiányos lista ({len(L)} érvényes, korábban {old}, hibás {bad}/{n}), a korábbi marad')
        sys.exit(2)
    J = {'v': 1, 'at': time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime()), 'src': 'heyjoe.hu', 'items': L}
    json.dump(J, open(outp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(f'{len(L)} érvényes korlátozás ({n} elemből, {bad} hibás), a jelzett utak kivételét {sum(1 for o in L if o.get("tr"))} leírás említi')


if __name__ == '__main__':
    main()
