#!/usr/bin/env python3
"""Az offline csomagok jegyzéke (offline/index.json) a dátummal verziózott fájlokhoz.

A fájlnevek változnak (pl. graph-hu-20261130.bin), így a Cloudflare gyorsítótára hosszan, biztonságosan tárolhatja őket;
csak ez a kis jegyzék friss mindig (no-cache). A térkép havonta frissül (addig az előző havi fájl marad), a jelzésréteg minden futáskor,
az úthálózat, a hely- és a névjegyzék hetente, a domborzat egyszer (nem változik); az úthálózatnál és a névjegyzéknél a telefon csak a megváltozott cellákat tölti le.

  offline_index.py check  előző.json <cc> <fajta> <VER> [FULL]   → kiírja: reuse | build
  offline_index.py build  előző.json <mappa> <VER> <OFFLINE> <maxzoom>  → az új jegyzék a kimenetre
  offline_index.py keep   új.json                                  → a jegyzékben hivatkozott fájlok (takarításhoz)
"""
import json, os, sys, time

KINDS = {'basemap': 'pmtiles', 'trails': 'pmtiles', 'graph': 'bin', 'places': 'json.gz', 'names': 'bin', 'dem': 'pmtiles'}
MONTHLY = ('basemap',)   # a jelzésréteg kicsi, és benne vannak a pontszerű helyek is: minden futáskor frissül
STATIC = ('dem',)   # a domborzat nem változik: egyszer készül el, utána mindig az marad (csak kézi „full” indításra újul)
NAMES = {'hu': 'Magyarország', 'at': 'Ausztria', 'si': 'Szlovénia', 'sk': 'Szlovákia', 'cz': 'Csehország', 'is': 'Izland'}


def load(p):
    try:
        return json.load(open(p))
    except Exception:
        return {}


def prev_entry(prev, cc, kind):
    for c in prev.get('countries', []):
        if c.get('cc') == cc:
            e = c.get('files', {}).get(kind)
            if e and e.get('ver'):
                return e
    return None


def check(prevp, cc, kind, ver, full='0'):
    e = prev_entry(load(prevp), cc, kind)
    reuse = e and full != '1' and (kind in STATIC or (kind in MONTHLY and e['ver'][:6] == ver[:6]))
    print('reuse' if reuse else 'build')


def shape_of(path):
    try:
        from shapely.geometry import shape
        g = shape(json.load(open(path))['features'][0]['geometry']).simplify(0.02)
        rnd = lambda c: [[round(x, 3), round(y, 3)] for x, y in c]
        polys = [g] if g.geom_type == 'Polygon' else list(g.geoms)
        return [round(v, 3) for v in g.bounds], [rnd(pl.exterior.coords) for pl in polys if pl.area > 0.01]
    except Exception as ex:
        print('::warning:: körvonal nélkül:', path, ex, file=sys.stderr)
        return None, None


def build(prevp, d, ver, offline, maxzoom):
    prev = load(prevp)
    out = []
    for X in offline.split():
        cc = X.split(':')[1]
        f = {}
        for kind, ext in KINDS.items():
            fn = f'{kind}-{cc}-{ver}.{ext}'
            if os.path.exists(os.path.join(d, fn)):
                # 'modified': a v91 előtti appok ezzel ismerik fel a frissítést
                f[kind] = {'file': 'offline/' + fn, 'size': os.path.getsize(os.path.join(d, fn)), 'ver': ver,
                           'modified': f'{ver[:4]}-{ver[4:6]}-{ver[6:8]}T{ver[8:10] or "00"}:{ver[10:12] or "00"}:00'}
            else:
                e = prev_entry(prev, cc, kind)   # nem készült új (havi fájl, vagy a forrás nem volt elérhető): az előző marad
                if e:
                    f[kind] = e
        if not f:
            continue
        seqf = os.path.join(d, f'seq-{cc}.txt')
        if 'graph' in f and f['graph'].get('ver') == ver and os.path.exists(seqf):
            s = open(seqf).read().strip()
            if s.isdigit():
                f['graph']['seq'] = int(s)   # a Geofabrik-kivonat replikációs sorszáma: innen számol a napi javítócsomag
        e = {'cc': cc, 'name': NAMES.get(cc, cc), 'files': f, 'total': sum(v['size'] for v in f.values())}
        bb, sh = shape_of(os.path.join(d, f'{cc}.geojson'))
        if bb:
            e['bbox'], e['shape'] = bb, sh
        else:
            for c in prev.get('countries', []):
                if c.get('cc') == cc and c.get('shape'):
                    e['bbox'], e['shape'] = c['bbox'], c['shape']
        out.append(e)
    idx = {'v': 2, 'built': time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime()), 'maxzoom': int(maxzoom), 'countries': out}
    ov = f'overview-{ver}.pmtiles'
    if os.path.exists(os.path.join(d, ov)):
        idx['overview'] = {'file': 'offline/' + ov, 'size': os.path.getsize(os.path.join(d, ov)), 'ver': ver}
    elif prev.get('overview'):
        idx['overview'] = prev['overview']
    json.dump(idx, sys.stdout, ensure_ascii=False, indent=1)
    for c in out:
        print(c['name'], round(c['total'] / 1e6), 'MB', {k: (round(v['size'] / 1e6, 1), v.get('ver')) for k, v in c['files'].items()}, file=sys.stderr)


def keep(p):
    idx = load(p)
    for c in idx.get('countries', []):
        for e in c.get('files', {}).values():
            print(e['file'])
    if idx.get('overview'):
        print(idx['overview']['file'])


if __name__ == '__main__':
    cmd = sys.argv[1]
    {'check': check, 'build': build, 'keep': keep}[cmd](*sys.argv[2:])
