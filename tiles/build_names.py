#!/usr/bin/env python3
"""Névjegyzék egy országra (Túraterv): minden nevesített hely, amelyet egy AI által javasolt túraállomás jelenthet
(látnivaló, épület, templom, szobor, emléktábla, kút, étterem, bolt, megálló, település, pecsételőhely…).
Az app ebből teszi a helyére az AI-túra állomásait, net nélkül és külső szolgáltatás nélkül.

használat: build_names.py names.osm.pbf <országkód> names-<cc>.bin [starts-<cc>.json]
  (a starts a build_starts.py kimenete: a jelzett utak melletti parkolók és útjelző táblák, név nélkül is)
  (a names.osm.pbf egy osmium tags-filter kivonat: előbb nwr/name nwr/checkpoint, majd a lenti kulcsokra szűrve,
   a hivatkozott pontokkal együtt, így a területként rajzolt helyek a középpontjukkal kerülnek be)

Fájlformátum (mint az úthálózaté, cellákra bontva, véletlen eléréssel olvasható):
  'TTN1' | uint32 LE: a fejléc hossza | fejléc JSON | cellák gzip-pelt JSON-jai egymás után
  fejléc: {"v":1,"cc":"hu","cell":0.1,"built":"…","cells":{"<x>_<y>":[eltolás,hossz,ujjlenyomat],…}}
  cella:  {"p":[[név, lat*1e5, lon*1e5, "kulcs=érték", ref, pecsételőhely(0/1), {t: telefon, w: weboldal} (csak szálláshelynél, ha van) vagy {e: magasság, h: toronymagasság} (csúcs, nyereg, kilátó, ha van),
                parkolónál {r: távolság a jelzett úttól, f: fizetős 1 / ingyenes 0, q: férőhely, h: legfeljebb ennyi óra}, táblánál {e: magasság}],…]}
"""
import gzip, hashlib, json, math, re, struct, sys, time
from collections import defaultdict

import osmium

CELL = 0.1
CLOSED_RE = re.compile(r'nem üzemel|nincs üzemben|bezár|megszűnt|zárva tart|felhagy|closed|out of (order|service)|not in (operation|use)|abandoned', re.I)
EL_RE = re.compile(r'^\s*(-?\d+(?:[.,]\d+)?)\s*(m|méter)?\s*$')
ELE_KINDS = {'natural=peak', 'natural=volcano', 'natural=saddle', 'tourism=viewpoint', 'tower:type=observation'}
LODGE_RE = re.compile(r'^(tourism=(alpine_hut|wilderness_hut|guest_house|hostel|hotel|motel|chalet|apartment|camp_site|camp_pitch)|building=hotel|amenity=shelter)$')
KEYS = ('tourism', 'historic', 'man_made', 'amenity', 'leisure', 'natural', 'building', 'railway', 'shop', 'place',
        'office', 'craft', 'aerialway', 'memorial', 'healthcare', 'sport', 'club')
SKIP_BUILDING = {'house', 'detached', 'residential', 'apartments', 'garage', 'garages', 'shed', 'roof', 'hut', 'barn',
                 'farm_auxiliary', 'semidetached_house', 'terrace', 'yes'}


def kind(t):
    if t.get('checkpoint'):
        return 'checkpoint=' + t['checkpoint']
    if t.get('highway') == 'bus_stop':
        return 'highway=bus_stop'
    if t.get('highway') == 'pedestrian':
        # sétálóutca és tér (a városi séták gyakori megállói: Széchenyi tér, Baross út); a tér területként vagy a nevéről ismerhető fel
        nm = (t.get('name:hu') or t.get('name') or '').lower()
        return 'place=square' if t.get('area') == 'yes' or re.search(r'(\btér|\btere|platz|námestie|trg|square)$', nm) else 'highway=pedestrian'
    if t.get('tower:type') == 'observation':
        return 'tower:type=observation'
    # vár, rom, erőd: a történelmi fajta számít akkor is, ha kilátópontnak vagy látnivalónak is jelölték
    if t.get('historic') in ('castle', 'ruins', 'fort', 'manor') and t.get('tourism') in (None, 'viewpoint', 'attraction'):
        return 'historic=' + t['historic']
    for k in KEYS:
        v = t.get(k)
        if v and not (k == 'building' and v in SKIP_BUILDING and len(t) <= 3):
            return f'{k}={v}'
    return None


class H(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.items = []

    def add(self, t, lat, lon):
        nm = t.get('name:hu') or t.get('name') or ''
        ck = 1 if t.get('checkpoint') else 0
        ref = t.get('ref', '')
        if not nm and not ck:
            return
        k = kind(t)
        if not k:
            return
        it = [nm, round(lat * 1e5), round(lon * 1e5), k, ref[:20], ck]
        if LODGE_RE.match(k):
            # szálláshelynél az elérhetőség (ha az OSM-ben szerepel): a többnapos túra füzetében jelenik meg
            c = {}
            tel = (t.get('phone') or t.get('contact:phone') or '').split(';')[0].strip()
            web = (t.get('website') or t.get('contact:website') or t.get('url') or '').split(';')[0].strip()
            if tel:
                c['t'] = tel[:40]
            if web:
                c['w'] = web[:160]
            # megjegyzés szerint esetleg nem üzemel (elavult is lehet): a tervező hátrébb sorolja, a túrafüzet figyelmeztet
            txt = ' '.join(t.get(x) or '' for x in ('description', 'description:hu', 'note', 'fixme', 'opening_hours'))
            if CLOSED_RE.search(txt):
                c['x'] = 1
            if c:
                it.append(c)
        elif k in ELE_KINDS:
            # csúcsok, kilátók magassága (ele) és a kilátótorony magassága (height): a Látkép (kamerás nézet) használja
            c = {}
            for key, f in (('ele', 'e'), ('height', 'h')):
                m = EL_RE.match(t.get(key) or '')
                if m:
                    v = round(float(m.group(1).replace(',', '.')))
                    if (-450 < v < 9000) if f == 'e' else (0 < v < 200):
                        c[f] = v
            if c:
                it.append(c)
        self.items.append(it)

    def node(self, n):
        if n.tags and n.location.valid():
            self.add(n.tags, n.location.lat, n.location.lon)

    def way(self, w):
        if len(w.tags) == 0:
            return
        pts = [(n.lat, n.lon) for n in w.nodes if n.location.valid()]
        if pts:
            self.add(w.tags, sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def main():
    src, cc, out = sys.argv[1:4]
    starts = json.load(open(sys.argv[4])) if len(sys.argv) > 4 else {'p': [], 'g': []}
    t0 = time.time()
    h = H()
    h.apply_file(src, locations=True, idx='flex_mem')
    seen, cells = set(), defaultdict(list)
    # a parkolók és a táblák a saját adataikkal; ugyanaz a tábla a névjegyzékben „tourism=information” néven is benne lehet: az kimarad,
    # kivéve ha pecsételőhely
    ex = [[x[1], round(x[2] * 1e5), round(x[3] * 1e5), 'amenity=parking', '', 0, {'r': x[4], **x[5]}] for x in starts['p']]
    ex += [[x[1], round(x[2] * 1e5), round(x[3] * 1e5), 'information=guidepost', x[5], 0] + ([{'e': x[4]}] if x[4] is not None else []) for x in starts['g']]
    dup = {(x[0], x[1] + i, x[2] + j) for x in ex if x[0] for i in (-1, 0, 1) for j in (-1, 0, 1)}
    h.items = [x for x in h.items if x[5] or x[3] not in ('tourism=information', 'amenity=parking') or (x[0], x[1], x[2]) not in dup]
    for x in ex:
        cells[(math.floor(x[2] / 1e5 / CELL), math.floor(x[1] / 1e5 / CELL))].append(x)
    for x in h.items:
        key = (x[0], x[1] // 30, x[2] // 30)   # ugyanaz a hely pontként és területként is: egyszer
        if key in seen:
            continue
        seen.add(key)
        cells[(math.floor(x[2] / 1e5 / CELL), math.floor(x[1] / 1e5 / CELL))].append(x)
    blobs, index, off = [], {}, 0
    for (cx, cy), L in sorted(cells.items()):
        L.sort(key=lambda r: (r[1], r[2], r[0]))
        js = json.dumps({'p': L}, ensure_ascii=False, separators=(',', ':')).encode()
        gz = gzip.compress(js, 9, mtime=0)
        index[f'{cx}_{cy}'] = [off, len(gz), hashlib.sha1(js).hexdigest()[:12]]
        off += len(gz)
        blobs.append(gz)
    head = json.dumps({'v': 1, 'cc': cc, 'cell': CELL, 'built': time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime()), 'cells': index},
                      separators=(',', ':')).encode()
    with open(out, 'wb') as f:
        f.write(b'TTN1')
        f.write(struct.pack('<I', len(head)))
        f.write(head)
        for b in blobs:
            f.write(b)
    print(f'{cc}: {len(seen)} nevesített hely, {len(cells)} cella, {(8 + len(head) + off) / 1e6:.1f} MB → {out}, {time.time() - t0:.0f} mp')


if __name__ == '__main__':
    main()
