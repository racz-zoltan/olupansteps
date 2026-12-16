#!/usr/bin/env python3
"""Turistajelzés-réteg az OSM-ből (Túraterv).

Bemenet: OSM PBF, amiben a hiking/foot útvonal-relációk és a tagjaik (utak, pontok) vannak
         (osmium tags-filter ... r/route=hiking,foot).
Kimenet: soronként egy GeoJSON Feature (GeoJSONSeq) a tippecanoe-nak.
        Egy harmadik paraméterrel külön fájlba kerülnek a kerékpáros útvonalak (route=bicycle/mtb):
        tulajdonságaik: name, rank (4 nemzetközi/országos … 1 helyi), mtb (1 = hegyikerékpáros).

Minden út (way) annyiszor kerül ki, ahány jelzett útvonal fut rajta; az "o" tulajdonság az
egymás melletti eltolás sorszáma (pl. kék és piros sáv ugyanazon az úton: -0.5 és +0.5).
Tulajdonságok – ugyanazok, mint az app saját (Overpass-ból épített) rétegében:
  c    a jelzés színe (#rrggbb)        mk   szín_alak, pl. blue_bar, red_cross (ikonhoz)
  lab  rövid betűjel, pl. K, P+, Z▲    d    1 = szaggatott vonal (nem sáv jelzés)
  o    eltolás sorszáma                 rank 4 országos/nemz., 3 regionális, 2 helyi, 1 egyéb
  name az útvonal neve (pl. Országos Kéktúra)
"""
import json
import math
import sys

import osmium

TC = {'blue': ('#1f5fd6', 'K'), 'red': ('#d62828', 'P'), 'yellow': ('#d9a400', 'S'),
      'green': ('#23913a', 'Z'), 'black': ('#333333', 'F'), 'white': ('#777777', ''),
      # lila: Mária utak (LM), kápolnához vezető jelzések; narancs, barna: egyes tanösvények, helyi utak
      'purple': ('#7b2fa8', 'L'), 'orange': ('#e8731a', 'N'), 'brown': ('#8b5a2b', 'B')}
TSH = {'bar': ('', 0), 'cross': ('+', 1), 'triangle': ('▲', 1), 'L': ('L', 1), 'circle': ('●', 1),
       'turned_T': ('T', 1), 'stripe': ('', 0), 'dot': ('●', 1),
       # a négyzet és társai NEM sáv jelzések: szaggatott vonallal, saját betűjellel (pl. K■ ≠ Kéktúra/K sáv)
       'rectangle': ('■', 1), 'rectangle_line': ('□', 1), 'diamond': ('◆', 1), 'diamond_line': ('◇', 1),
       'x': ('X', 1), 'arch': ('∩', 1), 'pointer': ('▶', 1), 'hexagon': ('⬢', 1), 'chapel': ('✝', 1),
       'triangle_turned': ('▼', 1), 'triangle_line': ('△', 1), 'circle_line': ('○', 1), 'lower': ('▄', 1),
       'corner': ('◤', 1), 'slash': ('/', 1), 'backslash': ('\\', 1), 'right': ('>', 1), 'left': ('<', 1)}
RANK = {'iwn': 4, 'nwn': 4, 'rwn': 3, 'lwn': 2}
COLOR_ORDER = ['blue', 'red', 'yellow', 'green', 'purple', 'orange', 'brown', 'black', 'white']


def mark(tags):
    sym = (tags.get('osmc:symbol') or '').split(':')
    fg = (sym[2] if len(sym) > 2 else '').split('_')
    col = fg[0] if fg[0] in TC else (sym[0] if sym and sym[0] in TC else '')
    # betűjel (pl. a Mária utak „M”-je: blue:white:::M:blue, purple:purple::M10:white): a szöveg a 4–5. mezőben van
    txt = ''
    if not fg[0]:
        for k in (4, 3):
            if len(sym) > k and sym[k] and sym[k] not in TC and not sym[k].endswith(tuple('_' + x for x in TSH)):
                txt = sym[k][:4]
                break
    if txt:
        col = sym[0] if sym[0] in TC else col
        if not col:
            return None
        kind = 'txtf' if len(sym) > 1 and sym[1] == col else 'txt'   # txtf: színes alapon fehér betű (pl. M10)
        return {'c': TC[col][0], 'mk': f'{col}_{kind}_{txt}', 'lab': TC[col][1] + txt, 'd': 1, 'col': col, 'shape': kind + '_' + txt}
    shape = '_'.join(fg[1:]) or 'bar'
    if not col:
        return None
    # ismeretlen forma: inkább szaggatott, mint hogy sáv jelzésnek (pl. Kéktúrának) látsszon
    sh = TSH.get(shape, ('', 1))   # ismeretlen alak: csak a színbetű, szaggatott vonal
    return {'c': TC[col][0], 'mk': f'{col}_{shape}', 'lab': TC[col][1] + sh[0], 'd': sh[1],
            'col': col, 'shape': shape}


def rel_mark(t):
    """Egy gyalogos útvonal-reláció jele és adatai (a csempe és az útvonalgráf ugyanezt használja), vagy None."""
    if t.get('route') not in ('hiking', 'foot') or t.get('state') in ('proposed', 'disused', 'abandoned'):
        return None
    m = mark(t)
    if not m and t.get('jel'):
        # osmc:symbol nélküli/hibás magyar reláció: a jel=* első betűje a szín (k, p, s, z, l), a többi az alak
        j = t['jel'].lower()
        col = {'k': 'blue', 'p': 'red', 's': 'yellow', 'z': 'green', 'l': 'purple', 'f': 'black'}.get(j[:1])
        sh = {'': 'bar', '+': 'cross', '3': 'triangle', 'q': 'rectangle', 'b': 'L', 'l': 'L', 'c': 'circle', 't': 'turned_T'}.get(j[1:])
        if col and j[1:] == 'm':
            m = mark({'osmc:symbol': f'{col}:white:::M:{col}'})
        elif col and sh:
            m = mark({'osmc:symbol': f'{col}:white:{col}_{sh}'})
    if not m:
        return None
    m['rank'] = RANK.get(t.get('network', ''), 1)
    m['name'] = t.get('name') or t.get('ref') or ''
    return m


class Rels(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.rels = {}          # rel id -> props
        self.way_rels = {}      # way id -> [rel id]
        self.bike = {}          # rel id -> props (kerékpáros)
        self.way_bike = {}      # way id -> [rel id]

    def relation(self, r):
        t = dict(r.tags)
        if t.get('route') in ('bicycle', 'mtb'):
            net = t.get('network', '')
            self.bike[r.id] = {'name': t.get('name') or t.get('ref') or '',
                               'rank': {'icn': 4, 'ncn': 4, 'rcn': 3, 'lcn': 2}.get(net, 1),
                               'mtb': 1 if t.get('route') == 'mtb' else 0}
            for mem in r.members:
                if mem.type == 'w':
                    self.way_bike.setdefault(mem.ref, []).append(r.id)
            return
        m = rel_mark(t)
        if not m:
            return   # nem gyalogos jelzés, tervezett (még nem felfestett) útvonal, vagy nincs értelmezhető jele
        self.rels[r.id] = m
        for mem in r.members:
            if mem.type == 'w':
                self.way_rels.setdefault(mem.ref, []).append(r.id)


class Ways(osmium.SimpleHandler):
    def __init__(self, rels, out, bike_out=None):
        super().__init__()
        self.rels, self.out, self.bike_out, self.n, self.nb = rels, out, bike_out, 0, 0

    def way(self, w):
        ids = self.rels.way_rels.get(w.id)
        bids = self.rels.way_bike.get(w.id) if self.bike_out else None
        if not ids and not bids:
            return
        try:
            coords = [[round(n.lon, 6), round(n.lat, 6)] for n in w.nodes]
        except osmium.InvalidLocationError:
            return
        if len(coords) < 2:
            return
        if bids:
            b = max((self.rels.bike[i] for i in bids), key=lambda m: m['rank'])
            self.bike_out.write(json.dumps({'type': 'Feature', 'tippecanoe': {'minzoom': 7 if b['rank'] >= 3 else 9}, 'properties': b,
                                            'geometry': {'type': 'LineString', 'coordinates': coords}},
                                           ensure_ascii=False) + '\n')
            self.nb += 1
        if not ids:
            return
        # ugyanaz a jelzés kétszer (pl. két szakasz-reláció) csak egyszer kell
        uniq, seen = [], set()
        for rid in ids:
            m = self.rels.rels[rid]
            if m['mk'] in seen:
                continue
            seen.add(m['mk'])
            uniq.append(m)
        # állandó sorrend, hogy a szomszédos utakon ne cseréljenek oldalt a vonalak
        uniq.sort(key=lambda m: (-m['rank'], COLOR_ORDER.index(m['col']), m['shape']))
        k = len(uniq)
        # a kis nagyításokon (7–8) csak a fontosabb hálózat: a sűrű cseh (KČT) jelzéshálózat egy 7-es csempébe több mint
        # 200 000 vonalat tenne, és a tippecanoe leállna; a helyi utak 9-estől, a többi 8-astól kerül a csempékbe
        mz = 7 if max(m['rank'] for m in uniq) >= 3 else 8 if max(m['rank'] for m in uniq) == 2 else 9
        # a rövid útdarabok (kereszteződések közti néhány tíz méter) kis nagyításon nem látszanak, de a csempe vonalszámát ők adják
        L = sum(math.hypot((b[0] - a[0]) * math.cos(math.radians(a[1])), b[1] - a[1]) for a, b in zip(coords, coords[1:])) * 111320
        mz = max(mz, 10 if L < 150 else 9 if L < 600 else 8 if L < 1500 else 7)
        for i, m in enumerate(uniq):
            props = {'c': m['c'], 'mk': m['mk'], 'lab': m['lab'], 'd': m['d'], 'o': i - (k - 1) / 2,
                     'rank': m['rank'], 'name': m['name']}
            self.out.write(json.dumps({'type': 'Feature', 'tippecanoe': {'minzoom': mz}, 'properties': props,
                                       'geometry': {'type': 'LineString', 'coordinates': coords}},
                                      ensure_ascii=False) + '\n')
            self.n += 1


def main():
    src, dst = sys.argv[1], sys.argv[2]
    bike_dst = sys.argv[3] if len(sys.argv) > 3 else None
    rels = Rels()
    rels.apply_file(src)
    print(f'{len(rels.rels)} jelzett útvonal, {len(rels.way_rels)} út; kerékpáros: {len(rels.bike)} útvonal', file=sys.stderr)
    bike_out = open(bike_dst, 'w', encoding='utf-8') if bike_dst else None
    with open(dst, 'w', encoding='utf-8') as out:
        ways = Ways(rels, out, bike_out)
        ways.apply_file(src, locations=True)
    if bike_out:
        bike_out.close()
    print(f'{ways.n} turistavonal, {ways.nb} kerékpáros vonal kiírva', file=sys.stderr)


if __name__ == '__main__':
    main()
