#!/usr/bin/env python3
"""Gyalogos úthálózat offline útvonaltervezéshez (Túraterv).

Bemenet:  highways.osm.pbf  (osmium tags-filter w/highway w/route=ferry kivonat egy országról)
          routes.osm.pbf    (a turistajelzések relációi: route=hiking|foot, a csempékhez már kivágott kivonat)
          dem.pmtiles       (nem kötelező) Terrarium-kódolású domborzat: ebből kap minden csomópont magasságot
          military.osm.pbf  (nem kötelező) katonai területek (landuse=military, military=*): az ezeken átmenő utak jelölést kapnak
Kimenet:  graph-<cc>.bin    egyetlen fájl, cellákra bontva, hogy a telefon csak a szükséges részt olvassa be.

Fájlformátum (kicsi és véletlen eléréssel olvasható):
  'TTG1' | uint32 LE: a fejléc hossza | fejléc JSON | cellák gzip-pelt JSON-jai egymás után
  fejléc: {"v":2,"cc":"hu","cell":0.1,"built":"…","ele":true|false,"cells":{"<x>_<y>":[eltolás,hossz,ujjlenyomat],…}}
          ujjlenyomat: a cella tartalmának rövid kivonata (SHA-1, 12 hexa); a heti frissítésnél a telefon csak az eltérő cellákat tölti le
  cella:  {"n":[[id,lat*1e5,lon*1e5,magasság m|null],…], "w":[[id,"highway",jel,[node id,…],tulajdonságok],…]}
          jel: 0 = nincs jelzés, 1 = nemzetközi/országos, 2 = regionális, 3 = helyi, 4 = egyéb jelzett út
          tulajdonságok (bitmező): 0–2. bit sac_scale (0 nincs, 1 hiking … 6 difficult_alpine_hiking),
            3–5. bit tracktype (0 nincs, 1–5 grade1–5), 6–8. bit burkolat (0 ismeretlen, 1 szilárd, 2 tömörített/murva,
            3 földes/füves, 4 nehéz: sár, homok, kő, törmelék), 9–10. bit trail_visibility (0 jó/ismeretlen, 1 bad, 2 horrible, 3 no),
            11. bit: katonai területen halad át (lő- és gyakorlótér: lőgyakorlat idején életveszélyes),
            12–13. bit erdőárnyék (0–3), 14–15. bit lóval (0 nincs adat, 1 szabad: yes/permissive/destination…,
            2 kijelölt lovas út: designated/official, 3 tilos vagy nem ajánlott: no, private, unsuitable, discouraged, dismount…),
            16–17. bit horse_scale (0 nincs, 1 common/demanding, 2 difficult, 3 critical/dangerous/impossible),
            18. bit: jelzett lovas útvonal (route=horse) része, 19. bit: gyalog tilos (csak lóval szabad),
            20. bit: kerékpáros infrastruktúra (highway=cycleway, kerékpársáv vagy -út az úttesten: cycleway*=lane/track…,
            bicycle=designated, bicycle_road / cyclestreet), 21. bit: jelzett kerékpáros útvonal (route=bicycle|mtb) része,
            22. bit: kerékpárral tilos vagy tolni kell (bicycle=no / dismount), 23. bit: csak kerékpárral járható (gyalog tilos, kerékpárral szabad)
          az út rekordjának 6. eleme (ha van): azoknak a jelzett útvonal-relációknak az OSM-azonosítói, amelyeken az út szerepel
  „rels” álcella (ugyanúgy gzip-pelt JSON, ujjlenyomattal, így a cellánkénti frissítés ezt is kezeli):
          {"r":[[reláció id, név, jel (mk, mint a csempén), szín, betűjel, szaggatott 0/1, from, to, [minLat, minLon, maxLat, maxLon]*1e5],…]}
          ebből rajzolja ki az app a koppintott turistaút teljes szakaszát a szintprofillal
(Az 1-es változatban a csomópont magassága és az út tulajdonságai hiányoznak; az app mindkettőt olvassa.)
A cellakulcs: x = floor(lon/cell), y = floor(lat/cell). Egy út minden olyan cellába bekerül, amelyet érint (a teljes
egyszerűsített pontsorával), így a cellahatáron átmenő élek mindkét oldalon megvannak; az app az azonos azonosítókat egyszer veszi.

Az app ugyanazzal a tervezővel számol rajta, mint az Overpass-adaton (buildGraph/astar): a jelzett utak előnyben,
jelöletlen ösvény csak végszükségben, lépcső kerülhető.
"""
import gzip, hashlib, json, math, struct, sys, time
from collections import defaultdict

import osmium

from build_trails import rel_mark

CELL = 0.1
KEEP_M = 30          # az egyszerűsítésnél ennél sűrűbben nem tartunk meg köztes pontot (a csomópontok mindig megmaradnak)
SKIP_HW = {'motorway', 'motorway_link', 'construction', 'proposed', 'raceway', 'bus_guideway', 'abandoned', 'disused',
           'platform', 'elevator', 'emergency_bay', 'rest_area', 'services', 'escape', 'busway'}
NET = {'iwn': 1, 'nwn': 1, 'rwn': 2, 'lwn': 3}
SAC = {'hiking': 1, 'mountain_hiking': 2, 'demanding_mountain_hiking': 3, 'alpine_hiking': 4,
       'demanding_alpine_hiking': 5, 'difficult_alpine_hiking': 6}
SURF = {**{k: 1 for k in ('paved', 'asphalt', 'concrete', 'concrete:plates', 'concrete:lanes', 'paving_stones', 'sett',
                          'cobblestone', 'unhewn_cobblestone', 'bricks', 'metal', 'wood', 'chipseal')},
        **{k: 2 for k in ('compacted', 'fine_gravel', 'gravel', 'pebblestone', 'grass_paver')},
        **{k: 3 for k in ('unpaved', 'ground', 'dirt', 'earth', 'grass', 'soil', 'woodchips')},
        **{k: 4 for k in ('mud', 'sand', 'rock', 'stone', 'scree', 'shingle')}}
VIS = {'bad': 1, 'horrible': 2, 'no': 3}
# horse=* értékei három csoportban (az elírt, ismeretlen értékek: 0 = nincs adat)
HORSE = {**{k: 1 for k in ('yes', 'permissive', 'destination', 'customers', 'permit')},
         **{k: 2 for k in ('designated', 'official')},
         **{k: 3 for k in ('no', 'private', 'unsuitable', 'discouraged', 'dismount', 'critical', 'forestry', 'agricultural', 'delivery')}}
HSCALE = {'common': 1, 'demanding': 1, 'difficult': 2, 'critical': 3, 'dangerous': 3, 'impossible': 3}
HORSE_RT_BIT = 1 << 18
NOFOOT_BIT = 1 << 19
BIKE_INF_BIT = 1 << 20
BIKE_RT_BIT = 1 << 21
BIKE_NO_BIT = 1 << 22
BIKE_ONLY_BIT = 1 << 23
BIKE_LANE = {'lane', 'track', 'opposite_lane', 'opposite_track', 'share_busway', 'opposite_share_busway'}
BIKE_OKV = ('yes', 'designated', 'permissive', 'official')


def bike_inf(t):
    if t.get('highway') == 'cycleway' or (t.get('bicycle') or '').strip().lower() in ('designated', 'official'):
        return True
    if t.get('bicycle_road') == 'yes' or t.get('cyclestreet') == 'yes':
        return True
    return any(t.get(k) in BIKE_LANE for k in ('cycleway', 'cycleway:both', 'cycleway:right', 'cycleway:left'))


def bike_only(t):
    """Gyalog tilos, de kerékpárral szabad (pl. foot=no kerékpárút): csak a kerékpáros mód használja."""
    if not no_foot(t):
        return False
    b = (t.get('bicycle') or '').strip().lower()
    return b in BIKE_OKV or (t.get('highway') == 'cycleway' and b not in ('no', 'private', 'dismount') and t.get('access') not in ('private', 'no'))


RDP_M = 2.0           # a kanyarpontok megtartásának tűrése (m): ennél jobban eltérő köztes pont megmarad


def rdp(pts, a0, b0, keep):
    """Douglas–Peucker a pts[a0..b0] szakaszon (helyi síkvetületben, verem, nem rekurzió): a tűrésnél jobban kiugró pontokat keep-be jelöli."""
    kx = 111320 * math.cos(math.radians(pts[a0][1]))
    st = [(a0, b0)]
    while st:
        a, b = st.pop()
        if b - a < 2:
            continue
        ax, ay = pts[a][2] * kx, pts[a][1] * 110540
        dx, dy = pts[b][2] * kx - ax, pts[b][1] * 110540 - ay
        l2 = dx * dx + dy * dy
        best, bi = -1.0, -1
        for i in range(a + 1, b):
            px, py = pts[i][2] * kx - ax, pts[i][1] * 110540 - ay
            t = 0.0 if l2 == 0 else max(0.0, min(1.0, (px * dx + py * dy) / l2))
            d = math.hypot(px - t * dx, py - t * dy)
            if d > best:
                best, bi = d, i
        if best > RDP_M:
            keep[bi] = True
            st.append((a, bi))
            st.append((bi, b))


def attrs(t):
    tt = t.get('tracktype', '')
    tt = int(tt[5]) if tt.startswith('grade') and tt[5:6] in '12345' and len(tt) == 6 else 0
    return (SAC.get(t.get('sac_scale', ''), 0) | tt << 3 | SURF.get(t.get('surface', ''), 0) << 6
            | VIS.get(t.get('trail_visibility', ''), 0) << 9
            | HORSE.get((t.get('horse') or '').strip().lower(), 0) << 14 | HSCALE.get(t.get('horse_scale', ''), 0) << 16
            | (NOFOOT_BIT if no_foot(t) and not bike_only(t) else 0)
            | (BIKE_INF_BIT if bike_inf(t) else 0)
            | (BIKE_NO_BIT if (t.get('bicycle') or '').strip().lower() in ('no', 'dismount', 'private') else 0)
            | (BIKE_ONLY_BIT if bike_only(t) else 0))


def sample_dem(path, pts, zoom):
    """pts: [(lat, lon), …] → magasságok (m, egész) vagy None. Bilineáris mintavétel a Terrarium-csempékből."""
    import io
    import numpy as np
    from PIL import Image
    from pmtiles.reader import MmapSource, Reader
    out = [None] * len(pts)
    if not pts:
        return out
    with open(path, 'rb') as f:
        r = Reader(MmapSource(f))
        h = r.header()
        z = min(zoom, h['max_zoom'])
        comp = h.get('tile_compression')
        comp = int(getattr(comp, 'value', comp) or 1)
        a = np.array(pts, dtype=np.float64)
        n = 2 ** z
        lat = np.radians(a[:, 0])
        x = (a[:, 1] + 180.0) / 360.0 * n
        y = (1.0 - np.log(np.tan(lat) + 1.0 / np.cos(lat)) / math.pi) / 2.0 * n
        tx, ty = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
        key = tx * n + ty
        order = np.argsort(key, kind='stable')
        ks, starts = np.unique(key[order], return_index=True)
        ends = list(starts[1:]) + [len(order)]
        res = np.full(len(pts), np.nan)
        for k, s0, s1 in zip(ks, starts, ends):
            idx = order[s0:s1]
            X, Y = int(k // n), int(k % n)
            data = r.get(z, X, Y)
            if not data:
                continue
            if comp == 2:
                data = gzip.decompress(data)
            img = np.asarray(Image.open(io.BytesIO(data)).convert('RGB'), dtype=np.float64)
            S = img.shape[0]
            el = img[:, :, 0] * 256.0 + img[:, :, 1] + img[:, :, 2] / 256.0 - 32768.0
            px = np.clip((x[idx] - X) * S - 0.5, 0, S - 1)
            py = np.clip((y[idx] - Y) * S - 0.5, 0, S - 1)
            x0, y0 = np.floor(px).astype(int), np.floor(py).astype(int)
            x1, y1 = np.minimum(x0 + 1, S - 1), np.minimum(y0 + 1, S - 1)
            fx, fy = px - x0, py - y0
            v = (el[y0, x0] * (1 - fx) * (1 - fy) + el[y0, x1] * fx * (1 - fy)
                 + el[y1, x0] * (1 - fx) * fy + el[y1, x1] * fx * fy)
            res[idx] = v
        for i, v in enumerate(res):
            if not math.isnan(v) and -500 < v < 9000:
                out[i] = int(round(v))
    return out


def hav(a, b):
    R = 6371000.0
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def walkable(t):
    if t.get('route') == 'ferry' and not t.get('highway'):
        # komp: gyalogosan használható, ha nincs kifejezetten tiltva (az app fix várakozási költséget tesz rá)
        return None if t.get('foot') == 'no' or t.get('access') in ('private', 'no') else 'ferry'
    hw = t.get('highway')
    if not hw or hw in SKIP_HW:
        return None
    if hw == 'service' and t.get('service') in ('driveway', 'parking_aisle', 'drive-through'):
        return None
    if t.get('area') == 'yes':
        return None
    if no_foot(t):
        if bike_only(t):
            return hw  # kerékpárút, ahol gyalog tilos: a 23. bit jelöli, csak a kerékpáros mód használja
        # gyalog tilos, de lóval szabad (pl. lovaglóút, védett terület lovas útja): a gráfba kerül, a 19. bit jelöli (csak a lovas mód használja)
        return hw if (t.get('horse') or '').strip().lower() in ('yes', 'designated', 'permissive', 'official') else None
    return hw


def no_foot(t):
    foot = t.get('foot', '')
    return foot == 'no' or (t.get('access') in ('private', 'no') and foot not in ('yes', 'designated', 'permissive'))


class Routes(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.mark = {}
        self.rels = {}       # reláció id -> [név, jel, szín, betűjel, szaggatott, from, to]
        self.relx = {}       # reláció id -> [network, ref] (a táblázat végére: a régebbi app is olvassa)
        self.way_rels = defaultdict(list)
        self.rw = {}         # reláció id -> közvetlen út-tagok
        self.rc = {}         # reláció id -> reláció-tagok (szakaszok: a hosszú utak gyakran szuper-relációk, Etappe 1, 2, …)
        self.code = {}
        self.horse = set()   # route=horse relációk útjai
        self.bike = set()    # route=bicycle|mtb relációk útjai

    def relation(self, r):
        t = r.tags
        if t.get('route') in ('bicycle', 'mtb') and t.get('state') not in ('proposed', 'disused', 'abandoned'):
            # jelzett kerékpáros útvonal: a tagjait jelöljük (a kerékpáros tervező előnyben részesíti őket)
            self.bike.update(m.ref for m in r.members if m.type == 'w')
            return
        if t.get('route') == 'horse' and t.get('state') not in ('proposed', 'disused', 'abandoned'):
            # jelzett lovas útvonal: csak a tagjait jelöljük (az app a lovas módban előnyben részesíti őket)
            self.horse.update(m.ref for m in r.members if m.type == 'w')
            # a relációk táblázatába is (jel: 'horse'), hogy a térképen koppintva a teljes lovas útvonal kiválasztható legyen;
            # a gyalogos tervezés jelzett útjai közé nem kerül (az a mark táblából jön)
            nm = t.get('name') or t.get('ref')
            if nm:
                self.rels[r.id] = [nm, 'horse', '#7A4A1E', t.get('ref') or '', 0, t.get('from') or '', t.get('to') or '']
                self.relx[r.id] = [t.get('network') or '', t.get('ref') or '']
                for m in r.members:
                    if m.type == 'w':
                        self.way_rels[m.ref].append(r.id)
            return
        if t.get('route') not in ('hiking', 'foot'):
            return
        code = NET.get(t.get('network', ''), 4)
        self.code[r.id] = code
        self.rw[r.id] = [m.ref for m in r.members if m.type == 'w']
        ch = [m.ref for m in r.members if m.type == 'r']
        if ch:
            self.rc[r.id] = ch
        for m in r.members:
            if m.type == 'w':
                old = self.mark.get(m.ref)
                if old is None or code < old:
                    self.mark[m.ref] = code
        # a csempén is látható (felfestett, értelmezhető jelű) relációk: a koppintott turistaút kiemeléséhez
        rm = rel_mark(dict(t))
        if not rm and (t.get('name') or t.get('ref')) and t.get('state') not in ('proposed', 'disused', 'abandoned'):
            # felfestett jel nélküli (vagy nem értelmezhető osmc:symbol-ú) reláció: a kereséshez és a túratervezéshez így is kell (pl. sok osztrák út)
            rm = {'name': t.get('name') or t.get('ref'), 'mk': '', 'c': '#B4531F', 'lab': t.get('ref') or '', 'd': 0}
        if rm:
            self.rels[r.id] = [rm['name'], rm['mk'], rm['c'], rm['lab'], rm['d'], t.get('from') or '', t.get('to') or '']
            self.relx[r.id] = [t.get('network') or '', t.get('ref') or '']
            for m in r.members:
                if m.type == 'w':
                    self.way_rels[m.ref].append(r.id)

    def finalize(self):
        """Szuper-relációk: a szakasz-relációk útjai a szuper-relációhoz is tartoznak (így a teljes út kereshető és tervezhető)."""
        n = 0
        for rid, ch in self.rc.items():
            seen, stack, ways = {rid}, list(ch), set()
            while stack:
                c = stack.pop()
                if c in seen:
                    continue
                seen.add(c)
                ways.update(self.rw.get(c, ()))
                stack.extend(self.rc.get(c, ()))
            code = self.code.get(rid, 4)
            for w in ways:
                old = self.mark.get(w)
                if old is None or code < old:
                    self.mark[w] = code
                if rid in self.rels and rid not in self.way_rels[w]:
                    self.way_rels[w].append(rid)
            if rid in self.rels and ways:
                n += 1
        return n


class Ways(osmium.SimpleHandler):
    def __init__(self, horse_ways=()):
        super().__init__()
        self.hw_rt = horse_ways  # jelzett lovas útvonalak útjai: ezek akkor is a gráfba kerülnek, ha gyalog/általában tiltottak
        self.ways = []      # (id, hw, [(nid, lat, lon), …], tulajdonságok)
        self.use = defaultdict(int)
        # gázlók: a gázlóként jelölt pontok (ford=yes …), a gázlóként jelölt utak, a vízfolyások (patak, folyó) vonalai,
        # és a hidas / alagutas utak (ezeken nincs gázló)
        self.ford_nodes = set()
        self.ford_ways = []     # [(lat, lon)] – a gázlóként jelölt út középpontja
        self.water = []         # (fajta, időszakos, név, föld alatt, [(nid, lat, lon), …]) – folyó, patak, árok, csatorna
        self.ford_tag = {}      # gázlópont: (ford értéke, időszakos-e)
        self.probe = []         # próbahely a naplóhoz: a Klapka György utca (Dunakeszi) pontjai
        self.over = set()       # hídon / alagútban haladó utak azonosítói

    def node(self, n):
        if n.tags.get('ford') in FORD_V and n.location.valid():
            self.ford_nodes.add(n.id)
            self.ford_tag[n.id] = (n.tags.get('ford'), seasonal(n.tags))

    def way(self, w):
        t0 = w.tags
        ww = t0.get('waterway')
        if ww in WATER_V:
            pts = [(n.ref, n.lat, n.lon) for n in w.nodes if n.location.valid()]
            if len(pts) >= 2:
                under = t0.get('tunnel') not in (None, 'no') or t0.get('location') in ('underground', 'underwater')
                self.water.append((ww, seasonal(t0), t0.get('name') or '', under, pts))
            return
        if t0.get('name') == 'Klapka György utca':
            self.probe += [(n.lat, n.lon) for n in w.nodes if n.location.valid() and 47.59 < n.lat < 47.67 and 19.08 < n.lon < 19.19]
        hw = walkable(w.tags)
        if not hw and w.id in self.hw_rt:
            # a lovas útvonal tagja (gyakran erdészeti út access=no-val, lovas engedély címke nélkül): a jelzett lovas útvonal
            # maga az engedély; a 19. bit (gyalog tilos) jelöli, így csak a lovas mód használja
            t = w.tags
            h = t.get('highway')
            if h and h not in SKIP_HW and t.get('area') != 'yes' and (t.get('horse') or '') != 'no':
                hw = h
        if not hw:
            return
        pts = [(n.ref, round(n.lat, 6), round(n.lon, 6)) for n in w.nodes if n.location.valid()]  # a hiányzó pontokat kihagyjuk
        if len(pts) < 2:
            return
        self.ways.append((w.id, hw, pts, attrs(w.tags)))
        if w.tags.get('bridge') not in (None, 'no') or w.tags.get('tunnel') not in (None, 'no') or w.tags.get('man_made') == 'bridge':
            self.over.add(w.id)
        if w.tags.get('ford') in FORD_V:
            m = pts[len(pts) // 2]
            self.ford_ways.append((m[1], m[2], w.tags.get('ford'), seasonal(w.tags)))
        for i, p in enumerate(pts):
            # a végpontok és a közös pontok csomópontok
            self.use[p[0]] += 2 if i in (0, len(pts) - 1) else 1


MIL_BIT = 1 << 11
FORD_V = {'yes', 'stepping_stones', 'boat', 'intermittent'}
WATER_V = {'river', 'stream', 'canal', 'drain', 'ditch'}
# híd nélküli patakátkelés: csak akkora pataknál, amelynek a forrásáig legalább ennyi a víz útja (km)
FORD_KM = {'is': 2.5}
FORD_KM0 = 6
FORD_TRACK_KM = 12      # földút alatt a kisebb pataknak jellemzően átereszt építenek (Izlandon nem)


def seasonal(t):
    """Csak időnként van benne víz."""
    return t.get('intermittent') == 'yes' or t.get('seasonal') not in (None, 'no') or t.get('ephemeral') == 'yes' or t.get('ford') == 'intermittent'


def upstream(water):
    """Minden folyó- és patakszakaszhoz: [(a pont sorszáma a szakaszon, a leghosszabb út hossza a forrástól odáig méterben), …].
    A vízfolyásokat az OSM-ben a folyás irányában rajzolják; az átereszek is beleszámítanak, hogy a lánc ne szakadjon meg."""
    flow = [k for k, w in enumerate(water) if w[0] in ('river', 'stream')]
    use = defaultdict(int)
    for k in flow:
        for a, _, _ in water[k][4]:
            use[a] += 1
    out, indeg, cuts = defaultdict(list), defaultdict(int), {}
    for k in flow:
        pts, acc, prev, c = water[k][4], 0.0, None, []
        for i, p in enumerate(pts):
            if i:
                acc += hav(pts[i - 1][1:], p[1:])
            if i in (0, len(pts) - 1) or use[p[0]] > 1:
                if prev is not None and prev[0] != p[0]:
                    out[prev[0]].append((p[0], acc - prev[1]))
                    indeg[p[0]] += 1
                prev = (p[0], acc)
                c.append(i)
        cuts[k] = c
    up, todo = defaultdict(float), [a for a in list(out) if not indeg[a]]
    while todo:
        a = todo.pop()
        for b, d in out[a]:
            up[b] = max(up[b], up[a] + d)
            indeg[b] -= 1
            if not indeg[b]:
                todo.append(b)
    return {k: [(i, up[water[k][4][i][0]]) for i in c] for k, c in cuts.items()}


def find_fords(W, cc=''):
    """Gázlópontok [(lat, lon, 2)]: ahol tényleg vízbe kell lépni.
    Jelölt (ford=* az OSM-ben): marad, kivéve ha a víz időszakos, csak árok vagy csatorna, név nélküli forráság, vagy lakott területen lévő kis patak.
    Jelöletlen: burkolatlan ösvény vagy földút híd nélkül keresztez folyót, vagy akkora patakot, amelyet nem lehet egyszerűen átlépni
    (a forrásától mért hossza alapján). Lakóutcák 120 m-es környezetében a jelöletlen patak kimarad: ott jellemzően áteresz van."""
    import numpy as np
    import shapely
    from shapely import STRtree, LineString
    cc = (cc or '').lower()
    lim = FORD_KM.get(cc, FORD_KM0) * 1000
    lim_track = lim if cc in FORD_KM else FORD_TRACK_KM * 1000
    src = 300 if cc in FORD_KM else 1000
    water, out, why = W.water, {}, defaultdict(int)
    UP = upstream(water)
    kx = 0.68   # a hosszúsági fok zsugorítása (~47°): a távolság így minden irányban nagyjából azonos léptékű

    def lines(L):
        o = np.empty(len(L), dtype=object)
        for i, pts in enumerate(L):
            o[i] = LineString([(lo * kx, la) for _, la, lo in pts])
        return o

    def size(k, la, lo):
        """A patak hossza a forrásától a keresztezésig (m)."""
        pts, best, bi = water[k][4], 1e18, 0
        for i in range(1, len(pts)):
            ax, ay, bx, by = (pts[i-1][2] - lo) * kx, pts[i-1][1] - la, (pts[i][2] - lo) * kx, pts[i][1] - la
            dx, dy = bx - ax, by - ay
            l2 = dx * dx + dy * dy
            t = max(0, min(1, -(ax * dx + ay * dy) / l2)) if l2 else 0
            d = (ax + t * dx) ** 2 + (ay + t * dy) ** 2
            if d < best:
                best, bi = d, i
        c = [q for q in UP.get(k, []) if q[0] <= bi - 1]
        i0, u = c[-1] if c else (0, 0)
        return u + sum(hav(pts[i-1][1:], pts[i][1:]) for i in range(i0 + 1, bi)) + hav(pts[bi-1][1:], (la, lo))

    town = lines([w[2] for w in W.ways if w[1] in ('residential', 'living_street')])
    towns = STRtree(town) if len(town) else None
    in_town = lambda la, lo: towns is not None and len(towns.query(shapely.Point(lo * kx, la), predicate='dwithin', distance=120 / 111320)) > 0
    put = lambda la, lo: out.__setitem__((round(float(la), 5), round(float(lo), 5)), 2)
    wl = lines([w[4] for w in water])
    tree = STRtree(wl) if len(wl) else None
    at_node = defaultdict(list)
    for k, w in enumerate(water):
        for a, _, _ in w[4]:
            if a in W.ford_nodes:
                at_node[a].append(k)

    # 1) az OSM-ben jelölt gázlók
    def tagged(la, lo, val, dry, ks):
        if not ks and tree is not None:
            ks = tree.query(shapely.Point(lo * kx, la), predicate='dwithin', distance=15 / 111320).tolist()
        if dry:
            return 'időszakos víz'
        if any(water[k][0] == 'river' and not water[k][1] for k in ks):
            return None
        if ks and all(water[k][1] for k in ks):
            return 'időszakos víz'
        st = [k for k in ks if water[k][0] == 'stream' and not water[k][1]]
        if ks and not st:
            return 'árok, csatorna'
        big = max((size(k, la, lo) for k in st), default=0)
        if big < 10000 and in_town(la, lo):
            return 'lakott terület'
        if st and big < src and val != 'stepping_stones' and not any(water[k][2] for k in st):
            return 'forráság'
        return None
    seen, drop = set(), []
    for wid, hw, pts, at in W.ways:
        if wid in W.over:
            continue
        for i, la, lo in pts:
            if i in W.ford_nodes and i not in seen:
                seen.add(i)
                x = tagged(la, lo, *W.ford_tag[i], at_node.get(i, []))
                why[x or 'jelölt gázló marad'] += 1
                drop.append((la, lo, x)) if x else put(la, lo)
    for la, lo, val, dry in W.ford_ways:
        x = tagged(la, lo, val, dry, [])
        why[x or 'jelölt gázló marad'] += 1
        drop.append((la, lo, x)) if x else put(la, lo)

    # 2) jelöletlen átkelések
    FIELD = {'path', 'track', 'bridleway'}
    field = [w for w in W.ways if w[1] in FIELD and (w[3] >> 6 & 7) != 1 and w[0] not in W.over]
    gaja = 0
    try:
        hl = lines([w[2] for w in field])
        ok = [k for k, w in enumerate(water) if w[0] in ('river', 'stream') and not w[1] and not w[3]]
        if ok and len(hl):
            a, b = STRtree(wl[ok]).query(hl, predicate='intersects')
            for h, g, k in zip(a, shapely.intersection(hl[a], wl[ok][b]), b):
                k = ok[k]
                river, name = water[k][0] == 'river', water[k][2]
                for x, y in shapely.get_coordinates(g):
                    la, lo = y, x / kx
                    if not river:
                        if size(k, la, lo) < (lim_track if field[h][1] == 'track' else lim):
                            why['kis patak'] += 1
                            continue
                        if in_town(la, lo):
                            why['lakott terület'] += 1
                            continue
                    why['folyó híd nélkül' if river else 'nagyobb patak híd nélkül'] += 1
                    gaja += name == 'Gaja-patak'
                    put(la, lo)
    except Exception as e:
        print(f'::warning::számított gázlók kimaradtak: {e}', flush=True)
    print(f'{cc}: gázlók – ' + ', '.join(f'{k}: {v}' for k, v in sorted(why.items())), flush=True)
    # próbahelyek (Zoltán két példája): a Gaja-patak maradjon, a Klapka György utca tűnjön el
    if cc == 'hu':
        G = [w[4] for w in water if w[2] == 'Gaja-patak']
        gl = shapely.union_all(lines(G)) if G else None
        near = [q for q in out if gl is not None and gl.distance(shapely.Point(q[1] * kx, q[0])) < 15 / 111320]
        print(f'Próba, Gaja-patak: {len(near)} gázló marad (ebből jelöletlen: {gaja}); szakaszok: {sorted({w[0] for w in water if w[2] == "Gaja-patak"})}', flush=True)
        K = lambda la, lo: any(hav((la, lo), p) < 80 for p in W.probe)
        print(f'Próba, Klapka György utca (Dunakeszi): {sum(K(*q) for q in out)} gázló marad; kikerült: {[x for la, lo, x in drop if K(la, lo)]}', flush=True)
    return [(la, lo, t) for (la, lo), t in out.items()]


SHADE_SHIFT = 12     # 2 bit: az út hányad része halad erdőben/fás területen (0 = alig, 1 ≈ harmad, 2 ≈ kétharmad, 3 ≈ szinte végig)


def military_polys(path, pred=None, tol=None):
    """Területek sokszögei (shapely), a pyosmium területösszeállítójával (zárt vonalak és multipoligonok).
    Alapból a katonai területek; pred(tags) más szűrést ad (pl. erdő)."""
    import osmium.geom
    import shapely
    from shapely import wkb
    fab = osmium.geom.WKBFactory()
    out = []
    pred = pred or (lambda t: t.get('landuse') == 'military' or t.get('military') in ('danger_area', 'range', 'training_area'))

    class A(osmium.SimpleHandler):
        def area(self, a):
            t = a.tags
            if pred(t):
                try:
                    g = wkb.loads(fab.create_multipolygon(a), hex=True)
                    if tol:  # erdőknél egyszerűsítés (~7 m): a nagy erdő-sokszögek így töredék memóriát foglalnak
                        g = shapely.simplify(g, tol)
                        if g.is_empty:
                            return
                    out.append(g)
                except Exception:
                    pass
    A().apply_file(path, locations=True, idx='flex_mem')
    return out


def mark_military(simp, polys):
    """A katonai területen áthaladó utak tulajdonságaiba beállítja a MIL_BIT-et; visszaadja az érintett utak számát."""
    import numpy as np
    import shapely
    ids, xs, ys, wi = [], [], [], []
    for k, (wid, hw, kept, at) in enumerate(simp):
        for p in kept:
            xs.append(p[2]); ys.append(p[1]); wi.append(k)
    xs, ys, wi = np.array(xs), np.array(ys), np.array(wi)
    hit = np.zeros(len(simp), dtype=bool)
    for g in polys:
        x0, y0, x1, y1 = g.bounds
        m = (xs >= x0) & (xs <= x1) & (ys >= y0) & (ys <= y1)
        if not m.any():
            continue
        inside = shapely.contains_xy(g, xs[m], ys[m])
        hit[wi[m][inside]] = True
    for k in np.nonzero(hit)[0]:
        wid, hw, kept, at = simp[k]
        simp[k] = (wid, hw, kept, at | MIL_BIT)
    return int(hit.sum())


def is_wood(t):
    return t.get('landuse') == 'forest' or t.get('natural') == 'wood'


def mark_shade(simp, polys, batch=120000):
    """Az utak erdős hányada (a megtartott, kb. 30 m-enként lévő pontok alapján) a SHADE_SHIFT bitekre.
    Darabokban dolgozik (batch út egyszerre): egy nagy, erdős országnál (pl. Ausztria, 2 millió út) az összes pont
    egyszerre több tízmillió geometria lenne, ami kifogyasztja a futtató gép memóriáját."""
    import numpy as np
    import shapely
    tree = shapely.STRtree(polys)
    n = 0
    for s0 in range(0, len(simp), batch):
        part = simp[s0:s0 + batch]
        xs, ys, wi = [], [], []
        for k, (wid, hw, kept, at) in enumerate(part):
            # a szakaszok felezőpontjai is, hogy a kétpontos utak se csak a végpontjukon múljanak
            for i, p in enumerate(kept):
                xs.append(p[2]); ys.append(p[1]); wi.append(k)
                if i:
                    q = kept[i - 1]
                    xs.append((p[2] + q[2]) / 2); ys.append((p[1] + q[1]) / 2); wi.append(k)
        if not xs:
            continue
        pts = shapely.points(np.array(xs), np.array(ys))
        wi = np.array(wi, dtype=np.int32)
        del xs, ys
        inside = np.zeros(len(wi), dtype=bool)
        pi, _ = tree.query(pts, predicate='intersects')
        inside[pi] = True
        del pts, pi
        tot = np.bincount(wi, minlength=len(part))
        hit = np.bincount(wi, weights=inside, minlength=len(part))
        for k in range(len(part)):
            if not tot[k]:
                continue
            lv = int(round(3 * hit[k] / tot[k]))
            if lv:
                wid, hw, kept, at = simp[s0 + k]
                simp[s0 + k] = (wid, hw, kept, at | lv << SHADE_SHIFT)
                n += 1
    return n


def load_shade(path):
    """A shade.yml által készített erdőárnyék-táblázat (build_shade.py): {OSM-útazonosító: szint 1–3}."""
    import numpy as np
    import struct
    with open(path, 'rb') as f:
        if f.read(4) != b'SHD1':
            raise ValueError('nem erdőárnyék-táblázat')
        n = struct.unpack('<I', f.read(4))[0]
        ids = np.frombuffer(f.read(8 * n), dtype='<i8'); lv = np.frombuffer(f.read(n), dtype=np.uint8)
    return dict(zip(ids.tolist(), lv.tolist()))


def peak_mb():
    try:
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    except Exception:
        return -1


def main():
    if len(sys.argv) < 5:
        sys.exit('használat: build_graph.py highways.osm.pbf routes.osm.pbf <országkód> kimenet.bin [dem.pmtiles [nagyítás [military.osm.pbf [wood.osm.pbf]]]]')
    hw_pbf, rt_pbf, cc, out = sys.argv[1:5]
    dem = sys.argv[5] if len(sys.argv) > 5 and sys.argv[5] else None
    dem_z = int(sys.argv[6]) if len(sys.argv) > 6 and sys.argv[6] else 12
    mil = sys.argv[7] if len(sys.argv) > 7 and sys.argv[7] else None
    wood = sys.argv[8] if len(sys.argv) > 8 and sys.argv[8] else None
    t0 = time.time()
    R = Routes()
    R.apply_file(rt_pbf)
    print(f'{cc}: {R.finalize()} szakaszokból álló (szuper-)reláció', flush=True)
    W = Ways(R.horse)
    W.apply_file(hw_pbf, locations=True, idx='flex_mem')
    print(f'{cc}: {len(W.ways)} út, {len(R.mark)} jelzett útszakasz, {time.time() - t0:.0f} mp', flush=True)

    simp, coords = [], {}
    for wid, hw, pts, at in W.ways:
        # megtartjuk: a végpontokat és a közös (csomó)pontokat; a kanyarokat (Douglas–Peucker, RDP_M tűrés), hogy a kirajzolt
        # útvonal ne vágja le a sarkokat; és legalább KEEP_M méterenként egy pontot (a szintprofilhoz)
        keep = [False] * len(pts)
        keep[0] = keep[-1] = True
        for i in range(1, len(pts) - 1):
            if W.use[pts[i][0]] > 1:
                keep[i] = True
        a = 0
        for b in range(1, len(pts)):
            if keep[b]:
                rdp(pts, a, b, keep)
                a = b
        kept = [pts[0]]
        for i in range(1, len(pts) - 1):
            p = pts[i]
            if keep[i] or hav(kept[-1][1:], p[1:]) >= KEEP_M:
                kept.append(p)
        kept.append(pts[-1])
        simp.append((wid, hw, kept, at))
        for p in kept:
            coords[p[0]] = (p[1], p[2])
    # a komp végpontja néha a vízben, a mólón áll, és nem közös pont az úthálózattal: rövid (≤300 m) összekötést húzunk a legközelebbi útpontig
    # A móló vagy az úszóház gyakran különálló, pár méteres útdarab: csak nagy, összefüggő úthálózathoz (≥100 pont) kötünk.
    par = {}

    def root(x):
        while par.setdefault(x, x) != x:
            par[x] = par[par[x]]
            x = par[x]
        return x
    fdeg = defaultdict(int)
    for wid, hw, kept, at in simp:
        if hw == 'ferry':
            fdeg[kept[0][0]] += 1
            fdeg[kept[-1][0]] += 1
            for p in kept[1:-1]:
                fdeg[p[0]] += 2
        else:
            for p, q in zip(kept, kept[1:]):
                x, y = root(p[0]), root(q[0])
                if x != y:
                    par[x] = y
    csize = defaultdict(int)
    for x in list(par):
        csize[root(x)] += 1
    grid = defaultdict(list)
    for wid, hw, kept, at in simp:
        if hw != 'ferry':
            for p in kept:
                if csize[root(p[0])] >= 100:
                    grid[(int(p[1] * 300), int(p[2] * 200))].append(p)
    links, lid = 0, -1
    for wid, hw, kept, at in list(simp):
        if hw != 'ferry':
            continue
        for p in (kept[0], kept[-1]):
            if fdeg[p[0]] != 1 or (p[0] in par and csize[root(p[0])] >= 100):
                continue  # két kompszakasz közös pontja, vagy már rendes úton áll
            best, bd = None, 300.0
            gy, gx = int(p[1] * 300), int(p[2] * 200)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    for q in grid.get((gy + dy, gx + dx), ()):
                        d = hav(p[1:], q[1:])
                        if d < bd:
                            best, bd = q, d
            if best:
                simp.append((lid, 'footway', [p, best], 0))
                lid -= 1
                links += 1
    del par, csize, grid
    if links:
        print(f'{cc}: {links} kompvég összekötve az úthálózattal', flush=True)
    # gázlók: még a teljes úthálózatból (utána W.ways felszabadul a memóriaspórolás miatt)
    fords = find_fords(W, cc)
    W.ways = None
    W.water = None
    if mil:
        try:
            polys = military_polys(mil)
            n = mark_military(simp, polys)
            print(f'{cc}: {len(polys)} katonai terület, {n} út halad át rajtuk', flush=True)
        except Exception as e:
            print(f'::warning::{cc}: a katonai területek nem olvashatók ({e})', flush=True)
    if wood and wood.endswith('.shd'):
        # kész táblázat a külön futó erdőárnyék-munkafolyamatból (kis memória)
        try:
            tab = load_shade(wood); n = 0
            for k, (wid, hw, kept, at) in enumerate(simp):
                lv = tab.get(wid)
                if lv:
                    simp[k] = (wid, hw, kept, at | lv << SHADE_SHIFT); n += 1
            del tab
            print(f'{cc}: erdőárnyék a táblázatból, {n} útszakasz halad (részben) erdőben, csúcsmemória {peak_mb()} MB', flush=True)
        except Exception as e:
            print(f'::warning::{cc}: az erdőárnyék-táblázat nem olvasható ({e})', flush=True)
    elif wood:
        try:
            polys = military_polys(wood, is_wood, tol=0.00007)
            print(f'{cc}: {len(polys)} erdő/fás terület beolvasva, csúcsmemória {peak_mb()} MB', flush=True)
            n = mark_shade(simp, polys)
            del polys
            print(f'{cc}: {n} út halad (részben) erdőben, {time.time() - t0:.0f} mp, csúcsmemória {peak_mb()} MB', flush=True)
        except Exception as e:
            print(f'::warning::{cc}: az erdők nem olvashatók ({e})', flush=True)
    ele = {}
    if dem:
        ids = list(coords)
        try:
            vals = sample_dem(dem, [coords[i] for i in ids], dem_z)
            ele = dict(zip(ids, vals))
            ok = sum(v is not None for v in vals)
            print(f'{cc}: magasság {ok}/{len(ids)} csomóponthoz, {time.time() - t0:.0f} mp', flush=True)
        except Exception as e:  # domborzat nélkül is legyen úthálózat
            print(f'::warning::{cc}: a domborzat nem olvasható ({e}), az úthálózat magasság nélkül készül', flush=True)
    cells = defaultdict(lambda: {'n': {}, 'w': []})
    nodes_total = 0
    rbox, rref = {}, 0
    for wid, hw, kept, at in simp:
        nodes_total += len(kept)
        mk = R.mark.get(wid, 0)
        keys = {(math.floor(p[2] / CELL), math.floor(p[1] / CELL)) for p in kept}
        rec = [wid, hw, mk, [p[0] for p in kept], at | (HORSE_RT_BIT if wid in R.horse else 0) | (BIKE_RT_BIT if wid in R.bike else 0)]
        rs = [r for r in R.way_rels.get(wid, ()) if r in R.rels]
        if rs:
            rec.append(rs)
            rref += len(rs)
            la0, la1 = min(p[1] for p in kept), max(p[1] for p in kept)
            lo0, lo1 = min(p[2] for p in kept), max(p[2] for p in kept)
            for r in rs:
                b = rbox.get(r)
                rbox[r] = [la0, lo0, la1, lo1] if not b else [min(b[0], la0), min(b[1], lo0), max(b[2], la1), max(b[3], lo1)]
        for k in keys:
            c = cells[k]
            c['w'].append(rec)
            for p in kept:
                c['n'][p[0]] = (round(p[1] * 1e5), round(p[2] * 1e5), ele.get(p[0]))

    for la, lo, tagged in fords:
        k = (math.floor(lo / CELL), math.floor(la / CELL))
        if k in cells:
            cells[k].setdefault('f', []).append([int(round(la * 1e5)), int(round(lo * 1e5))] + [tagged])
    print(f'{cc}: {len(fords)} gázló', flush=True)
    blobs, index, off = [], {}, 0
    for (x, y), c in sorted(cells.items()):
        o = {'n': [[i, a, b, e] for i, (a, b, e) in c['n'].items()], 'w': c['w']}
        if c.get('f'):
            o['f'] = c['f']
        js = json.dumps(o, separators=(',', ':')).encode()
        gz = gzip.compress(js, 9, mtime=0)
        index[f'{x}_{y}'] = [off, len(gz), hashlib.sha1(js).hexdigest()[:12]]
        off += len(gz)
        blobs.append(gz)
    # a turistaút-relációk táblázata egy „rels” álcellában (az app csak koppintáskor olvassa be)
    rels_n, rels_gz = 0, 0
    if rbox:
        tab = [[r] + R.rels[r] + [[round(v * 1e5) for v in rbox[r]]] + R.relx.get(r, ['', '']) for r in sorted(rbox)]
        js = json.dumps({'r': tab}, ensure_ascii=False, separators=(',', ':')).encode()
        gz = gzip.compress(js, 9, mtime=0)
        index['rels'] = [off, len(gz), hashlib.sha1(js).hexdigest()[:12]]
        off += len(gz)
        blobs.append(gz)
        rels_n, rels_gz = len(tab), len(gz)
    head = json.dumps({'v': 2, 'cc': cc, 'ele': bool(ele), 'cell': CELL, 'built': time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime()), 'cells': index},
                      separators=(',', ':')).encode()
    with open(out, 'wb') as f:
        f.write(b'TTG1')
        f.write(struct.pack('<I', len(head)))
        f.write(head)
        for b in blobs:
            f.write(b)
    size = 8 + len(head) + off
    print(f'{cc}: {len(cells)} cella, {nodes_total} pont (egyszerűsítve), {size / 1e6:.1f} MB → {out}, {time.time() - t0:.0f} mp')
    print(f'{cc}: turistaút-relációk: {rels_n} reláció, {rref} út–reláció kapcsolat; a táblázat {rels_gz / 1e3:.0f} kB (tömörítve)')


if __name__ == '__main__':
    main()
