#!/usr/bin/env python3
# Copyright (C) 2026 Rácz Zoltán (Olupan) · SPDX-License-Identifier: AGPL-3.0-or-later
"""Hivatalos lavinajelentések (CAAML v6 JSON) és körzethatárok tömör másolata az appnak.

Csak a jelentés adatai kerülnek át (fokozat, tengerszint, kitettség, lavinaprobléma, érvényesség); a szöveges elemzést
nem másoljuk, az app a szolgálat saját oldalára visz. Semmit nem számolunk és nem becslünk hozzá.
Ha egy forrás nem elérhető, a korábbi jelentése megmarad: a lejártát az app kiírja.

használat: build_avalanche.py előző.json előző-körzetek.json ki.json ki-körzetek.json
Próbához: AV_BASE=mappa (a letöltések helyett mappa/<kód>.json és mappa/reg_<kód>.json), AV_NOW=ISO időpont
"""
import json, os, sys, time, urllib.request
from datetime import datetime, timedelta, timezone
from shapely.geometry import shape, MultiPolygon

LW = 'https://static.{l}.lawinen-warnung.eu/bulletins/latest/{c}_de_CAAMLv6.json'
AR = 'https://avalanche.report/bulletins/latest/{c}_{g}_CAAMLv6.json'
# kód: (jelentés címe, szolgálat neve, hivatalos oldal, licenc)
SRC = {
    'AT-02': (AR.format(c='AT-02', g='de'), 'Lawinenwarndienst Kärnten', 'https://lawinenwarndienst.ktn.gv.at', 'CC BY 4.0'),
    'AT-03': (LW.format(l='at-03', c='AT-03'), 'Lawinenwarndienst Niederösterreich', 'https://www.lawinenwarndienst-niederoesterreich.at', 'CC BY 4.0'),
    'AT-04': (LW.format(l='at-04', c='AT-04'), 'Lawinenwarndienst Oberösterreich', 'https://oberoesterreich.avalanche-warnings.eu', 'CC BY 4.0'),
    'AT-05': (LW.format(l='at-05', c='AT-05'), 'Lawinenwarndienst Salzburg', 'https://lawine.salzburg.at', 'CC BY 4.0'),
    'AT-06': (LW.format(l='at-06', c='AT-06'), 'Lawinenwarndienst Steiermark', 'https://www.lawine-steiermark.at', 'CC BY 4.0'),
    'AT-07': (AR.format(c='AT-07', g='de'), 'Lawinenwarndienst Tirol', 'https://lawinen.report', 'CC BY 4.0'),
    'AT-08': (LW.format(l='at-08', c='AT-08'), 'Lawinenwarndienst Vorarlberg', 'https://warnung.vorarlberg.at', 'CC BY 4.0'),
    'DE-BY': (LW.format(l='de-by', c='DE-BY'), 'Lawinenwarndienst Bayern', 'https://lawinenwarndienst.bayern.de/', 'CC BY 4.0'),
    'IT-32-BZ': (AR.format(c='IT-32-BZ', g='de'), 'Lawinenwarndienst Südtirol', 'https://lawinen.report', 'CC BY 4.0'),
    'IT-32-TN': (AR.format(c='IT-32-TN', g='it'), 'Meteotrentino', 'https://valanghe.report', 'CC BY 4.0'),
    'SI': (LW.format(l='si', c='SI').replace('_de_', '_en_'), 'ARSO', 'https://meteo.arso.gov.si/met/en/weather/bulletin/mountain/avalanche/bulletin/', 'CC BY 4.0'),
    'CH': ('https://aws.slf.ch/api/bulletin/caaml/de/json', 'WSL-Institut für Schnee- und Lawinenforschung SLF', 'https://whiterisk.ch/de/conditions', 'CC BY 4.0'),
    'SK': ('https://static.laviny.sk/bulletins/latest/en_CAAMLv6_2022.json', 'Stredisko lavínovej prevencie, Horská záchranná služba', 'https://laviny.sk/', ''),
}
REG = 'https://regions.avalanches.org/micro-regions/latest/{c}_micro-regions.geojson.json'
LV = {'low': 1, 'moderate': 2, 'considerable': 3, 'high': 4, 'very_high': 5, 'no_snow': 0, 'no_rating': 0}
PR = {'new_snow', 'wind_slab', 'persistent_weak_layers', 'wet_snow', 'gliding_snow', 'cornices', 'favourable_situation', 'no_distinct_avalanche_problem'}
ASP = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW']
UA = 'OlupanSeta/1.0 (+https://seta.olupan.com; olupan@proton.me)'
BASE = os.environ.get('AV_BASE')
NOW = datetime.fromisoformat(os.environ['AV_NOW'].replace('Z', '+00:00')) if os.environ.get('AV_NOW') else datetime.now(timezone.utc)


def get(url, local):
    if BASE:
        return json.load(open(os.path.join(BASE, local + '.json'), encoding='utf-8'))
    err = None
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/json'}), timeout=60) as q:
                return json.loads(q.read(40_000_000).decode('utf-8-sig'))
        except Exception as e:
            err = e
            time.sleep(8 * (k + 1))
    raise err


def ts(x):
    return datetime.fromisoformat(str(x).replace('Z', '+00:00')).astimezone(timezone.utc)


iso = lambda d: d.strftime('%Y-%m-%dT%H:%MZ')


def bound(x):
    if x in (None, ''):
        return None
    if str(x).lower() == 'treeline':
        return 'T'
    return int(float(x))


def band(o):
    e = o.get('elevation') or {}
    return bound(e.get('lowerBound')), bound(e.get('upperBound'))


def per(o):
    return {'earlier': 1, 'later': 2}.get(o.get('validTimePeriod'), 0)


def bulletin(b, code):
    regs = {r['regionID']: r.get('name') or '' for r in b.get('regions') or [] if r.get('regionID', '').startswith(code + '-')}
    vt = b.get('validTime') or {}
    if not regs or not vt.get('startTime') or not vt.get('endTime'):
        return None
    d = []
    for x in b.get('dangerRatings') or []:
        if x.get('mainValue') not in LV:
            raise ValueError('ismeretlen fokozat: ' + str(x.get('mainValue')))
        d.append([LV[x['mainValue']], *band(x), per(x)])
    if not d:
        return None
    p = []
    for x in b.get('avalancheProblems') or []:
        if x.get('problemType') not in PR:
            raise ValueError('ismeretlen lavinaprobléma: ' + str(x.get('problemType')))
        a = [ASP.index(q) for q in x.get('aspects') or [] if q in ASP]
        p.append([x['problemType'], *band(x), sorted(a), per(x)])
    t = b.get('tendency')
    t = (t[0] if t else None) if isinstance(t, list) else t
    o = {'c': code, 'r': regs, 's': iso(ts(vt['startTime'])), 'e': iso(ts(vt['endTime'])), 'p': iso(ts(b.get('publicationTime') or vt['startTime'])), 'd': d, 'q': p}
    if t and t.get('tendencyType') in ('decreasing', 'increasing', 'steady'):
        o['t'] = {'decreasing': -1, 'steady': 0, 'increasing': 1}[t['tendencyType']]
    return o


def load(f):
    try:
        j = json.load(open(f, encoding='utf-8'))
        return j if j.get('v') == 1 else {}
    except Exception:
        return {}


def polygons(code):
    G, today = {}, NOW.strftime('%Y-%m-%d')
    for f in get(REG.format(c=code), 'reg_' + code)['features']:
        p = f['properties']
        if (p.get('end_date') and p['end_date'] < today) or (p.get('start_date') and p['start_date'] > today):
            continue
        g = shape(f['geometry']).buffer(0).simplify(.0009, preserve_topology=True)
        P = list(g.geoms) if isinstance(g, MultiPolygon) else [g]
        # a kis lyukakat elhagyjuk, a koordináták kb. 10 méteresre kerekítve
        G[p['id']] = [[[[round(x, 4), round(y, 4)] for x, y in ring] for ring in [q.exterior.coords, *[i.coords for i in q.interiors if i.length > .03]]] for q in P if q.area > 1e-6]
    return G


def main(pf, prf, of, orf):
    prev, preg = load(pf), load(prf)
    out, src, rep = [], {}, []
    for code, (url, name, page, lic) in SRC.items():
        old = [o for o in prev.get('items', []) if o['c'] == code]
        ok = (prev.get('src', {}).get(code) or {}).get('ok', '')
        new, err = [], ''
        try:
            new = [x for x in (bulletin(b, code) for b in get(url, code)['bulletins']) if x]
            ok = iso(NOW)
        except Exception as e:
            err = f'{type(e).__name__}: {e}'[:160]
        # a még érvényes régi is marad, ha az új csak később lép életbe; a lejárt utolsó tíz napig marad meg
        seen, keep = set(), []
        for o in sorted(new + old, key=lambda o: (o['p'], o['s']), reverse=True):
            k = (o['s'], tuple(sorted(o['r'])))
            if k in seen or ts(o['e']) < NOW - timedelta(days=10):
                continue
            seen.add(k)
            # csak azok a körzetek, amelyekre nincs frissebb kiadás ugyanarra vagy korábban kezdődő, most is érvényes időszakra
            live = {r for q in keep if ts(q['s']) <= max(ts(o['s']), NOW) for r in q['r']}
            r = {a: n for a, n in o['r'].items() if a not in live}
            if r:
                keep.append({**o, 'r': r})
        out += keep
        src[code] = {'n': name, 'u': page, 'l': lic, 'ok': ok}
        cur = [o for o in keep if ts(o['s']) <= NOW < ts(o['e'])]
        rep.append((code, len(new), max([ts(o['e']) for o in cur], default=None), max([x[0] for o in cur for x in o['d']], default=None), err))
    # körzethatárok: ritkán változnak, ezért csak hetente, vagy ha ismeretlen körzet jött
    ids = {}
    for o in out:
        ids.setdefault(o['c'], set()).update(o['r'])
    G, rat = dict(preg.get('g', {})), dict(preg.get('at', {}))
    rch, miss = False, []
    for code in SRC:
        have = {k for k in G if k.startswith(code + '-')}
        if not have or ids.get(code, set()) - have or not rat.get(code) or ts(rat[code]) < NOW - timedelta(days=7):
            try:
                P = polygons(code)
                if P:
                    # a régi körzetkód is marad, amíg jelentés hivatkozik rá
                    N = {**{k: v for k, v in G.items() if k.startswith(code + '-') and k in ids.get(code, set())}, **P}
                    if N != {k: G[k] for k in have}:
                        rch = True
                    G = {**{k: v for k, v in G.items() if k not in have}, **N}
                    rat[code] = iso(NOW)
            except Exception as e:
                rep.append((code + ' körzetek', 0, None, None, f'{type(e).__name__}: {e}'[:160]))
        miss += sorted(ids.get(code, set()) - set(G))
    rv = iso(NOW) if rch or not preg.get('rv') else preg['rv']
    json.dump({'v': 1, 'rv': rv, 'at': rat, 'g': G}, open(orf, 'w', encoding='utf-8'), separators=(',', ':'))
    json.dump({'v': 1, 'at': iso(NOW), 'rv': rv, 'src': src, 'items': out}, open(of, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('| Szolgálat | Jelentés | Érvényes eddig | Legnagyobb fokozat | Hiba |\n|---|---|---|---|---|')
    for c, n, e, m, x in rep:
        print(f"| {c} | {n} | {iso(e) if e else 'nincs érvényes'} | {'' if m is None else m} | {x.replace('|', '/')} |")
    print(f'\n{len(G)} körzet határa' + (f", határ nélkül: {', '.join(miss)}" if miss else ''))
    if not out and not G:
        sys.exit('egyetlen forrás sem volt elérhető')


if __name__ == '__main__':
    main(*sys.argv[1:5])
