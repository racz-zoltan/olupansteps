#!/usr/bin/env python3
"""Offline helykereső és kategóriajegyzék egy országra (Túraterv): települések, csúcsok, kilátók, források, menedékházak,
megállók, valamint a kategóriás kereséshez: étterem/kávézó, élelmiszerbolt, ivóvíz, gyógyszertár, mosdó, szállás.

használat: build_places.py poi.osm.pbf places-<cc>.json.gz [starts-<cc>.json]
  (a starts a build_starts.py kimenete: „parking” a jelzett utak melletti parkoló, „guide” a névvel felvett útjelző tábla)
  (a poi.osm.pbf egy osmium tags-filter kivonat, a hivatkozott pontokkal együtt, így a területként rajzolt helyek,
   pl. egy szupermarket épülete, a középpontjukkal kerülnek be)
Kimenet (gzip-pelt JSON): {"v":1,"p":[[név (magyarul, ha van), lat*1e5, lon*1e5, fajta, település, nyitvatartás, ihatóság, helyi név, cím,
                                        telefon, weboldal, e-mail, jelzők, magasság, ellenőrzés, leírás], …]}
  jelzők: „f1” fizetős, „f0” ingyenes; „wy” akadálymentes, „wl” részben, „wn” kerekesszékkel nem járható (pl. „f0wy”);
          „xs” van szaunája, „xt” gőzfürdője, „xg” edzőterme (OSM sauna, steam_bath / hammam, fitness_centre / gym címke a helyen),
          „xb” fürdője (amenity=public_bath egy másik fajtájú helyen, pl. szállodán), „xp” medencéje (swimming_pool=*)
  magasság: az OSM ele címkéje egész méterben; ellenőrzés: check_date / survey:date, ÉÉÉÉ-HH; leírás: legfeljebb 700 karakter (az app 200 után „Tovább” gombbal nyitja)
  (az adatlaphoz: ami net nélkül is hasznos a terepen)
(a cím az OSM addr:* címkéiből: utca házszám, és ha eltér a legközelebbi településtől, a cím szerinti település; a végükről az üres mezők elmaradnak)
A „település” a legközelebbi falu/város neve (nem települési helyeknél), hogy a találatlistában meg lehessen különböztetni
az azonos nevű helyeket (pl. több „Kálvária” vagy „Szent István-forrás”).
"""
import gzip, json, math, re, sys
from collections import defaultdict

import osmium

PLACE = {'city': 'city', 'town': 'town', 'village': 'village', 'hamlet': 'hamlet', 'suburb': 'suburb', 'quarter': 'suburb',
         'neighbourhood': 'suburb', 'isolated_dwelling': 'locality', 'locality': 'locality'}


EAT = {'restaurant', 'cafe', 'fast_food', 'pub', 'bar', 'biergarten', 'ice_cream', 'food_court'}
SHOP = {'supermarket', 'convenience', 'bakery', 'greengrocer', 'butcher', 'deli', 'farm', 'general', 'pastry'}
SLEEP = {'hotel': 'hotel', 'guest_house': 'guesthouse', 'hostel': 'hostel', 'motel': 'hotel', 'apartment': 'guesthouse', 'chalet': 'guesthouse'}
NONAME = {'water', 'toilets', 'spring', 'bus', 'tram'}   # ezek név nélkül is bekerülnek (a kategória lesz a nevük)


def kind(t):
    a = t.get('amenity')
    if a in EAT:
        return 'eat'
    if a == 'pharmacy':
        return 'pharmacy'
    if a in ('drinking_water', 'water_point') or (t.get('man_made') == 'water_tap' and t.get('drinking_water') == 'yes'):
        return 'water'
    if a == 'toilets' and t.get('access') not in ('private', 'no', 'customers'):
        return 'toilets'
    if a == 'marketplace' or t.get('shop') in SHOP:
        return 'shop'
    if t.get('tourism') in SLEEP:
        return SLEEP[t['tourism']]
    # wellness és sport (a „Mi van a közelben?” szűrőihez)
    if t.get('leisure') == 'sauna':
        return 'steam' if t.get('sauna') == 'steam' else 'sauna'
    if a == 'public_bath':
        bt = t.get('bath:type')
        if bt in ('steam', 'hammam'):
            return 'steam'
        return 'thermal' if bt in ('thermal', 'hot_spring', 'onsen') else 'bath'
    # fürdés: élményfürdő, uszoda (a magán- és ki nem nyitott medencék nélkül), szabad strand
    le, sp = t.get('leisure'), t.get('sport') or ''
    if le == 'water_park':
        return 'waterpark'
    if (le == 'swimming_pool' and t.get('access') not in ('private', 'no')) or (le == 'sports_centre' and 'swimming' in sp):
        return 'pool'
    if le == 'bathing_place':
        return 'bathing'
    if le == 'fitness_centre' or (le == 'sports_centre' and 'fitness' in sp):
        return 'gym'
    if t.get('railway') == 'tram_stop' or (t.get('public_transport') == 'platform' and t.get('tram') == 'yes'):
        return 'tram'
    p = t.get('place')
    if p in PLACE:
        return PLACE[p]
    if t.get('tower:type') == 'observation':
        return 'tower'
    n = t.get('natural')
    if n in ('peak', 'saddle', 'spring', 'cave_entrance', 'volcano'):
        return n
    tr = t.get('tourism')
    if tr in ('viewpoint', 'alpine_hut', 'wilderness_hut', 'camp_site', 'attraction', 'museum'):
        return tr
    if t.get('amenity') == 'shelter':
        return 'shelter'
    r = t.get('railway')
    if r in ('station', 'halt'):
        return 'station'
    if t.get('highway') == 'bus_stop' or (t.get('public_transport') == 'platform' and t.get('bus') == 'yes'):
        return 'bus'
    if t.get('amenity') == 'ferry_terminal':
        return 'ferry'
    h = t.get('historic')
    if h in ('castle', 'ruins', 'fort'):
        return h
    # emlékmű, emlékhely (névvel; a kis emléktáblák, botlatókövek, sírok nem)
    if h == 'monument' or (h == 'memorial' and t.get('memorial') not in MEMO_SKIP):
        return 'monument'
    return None


MEMO_SKIP = {'plaque', 'stolperstein', 'blue_plaque', 'stele', 'cross', 'war_memorial', 'grave'}
OHK = {'eat', 'shop', 'pharmacy', 'toilets', 'hotel', 'guesthouse', 'hostel', 'sauna', 'steam', 'bath', 'thermal', 'pool', 'waterpark', 'gym'}
WATER = {'lake', 'reservoir', 'pond', 'lagoon', 'oxbow', 'basin'}



def dw_state(t, default='u'):
    """Ihatóság az OSM-címkékből: y iható, n nem iható, c feltételesen (saját felelősségre, forralva), u ismeretlen;
    utána 's', ha időszakos (kiszáradhat). Forrás: drinking_water, drinking_water:legal, seasonal, intermittent."""
    dw, lg = t.get('drinking_water', ''), t.get('drinking_water:legal', '')
    if dw == 'no' or lg == 'no':
        s = 'n'
    elif dw in ('yes', 'treated') or lg == 'yes':
        s = 'y'
    elif dw in ('conditional', 'boil', 'untreated'):
        s = 'c'
    else:
        s = default
    if t.get('seasonal') == 'yes' or t.get('intermittent') == 'yes' or t.get('drinking_water:seasonal') == 'yes':
        s += 's'
    return s


def first(t, *keys):
    for k in keys:
        v = (t.get(k) or '').strip()
        if v:
            return v.split(';')[0].strip()
    return ''


def short(v, n=200):
    v = ' '.join(v.split())
    if len(v) <= n:
        return v
    cut = v[:n].rsplit(' ', 1)[0]
    return cut.rstrip(',;:–-') + '…'


def extras(t, k):
    """telefon, weboldal, e-mail, jelzők, magasság, ellenőrzés dátuma, leírás (az adatlaphoz)"""
    if k in PLACE.values() or k in ('bus', 'tram'):
        return [''] * 7     # településeknél, megállóknál ezek nem kellenek (és sok helyet foglalnának)
    tel = first(t, 'phone', 'contact:phone', 'contact:mobile', 'mobile')
    web = first(t, 'website', 'contact:website', 'url')
    web = re.sub(r'^https?://(www\.)?', '', web).rstrip('/')[:100]
    mail = first(t, 'email', 'contact:email')[:80]
    fl = ''
    fee = t.get('fee')
    if fee in ('yes', 'no'):
        fl += 'f1' if fee == 'yes' else 'f0'
    wc = t.get('wheelchair')
    if wc in ('yes', 'limited', 'no'):
        fl += 'w' + wc[0]
    # a helyhez tartozó szauna, gőzfürdő, edzőterem (pl. szálloda wellnessrészlege, ha az OSM-ben a szállodán rögzítették):
    # „xs” szauna, „xt” gőzfürdő, „xg” edzőterem — a „Mi van a közelben?” szűrői ezeket is megtalálják
    sa = (t.get('sauna') or '').lower()
    if sa and sa != 'no':
        fl += 'xt' if 'steam' in sa else 'xs'
        if 'steam' in sa and ';' in sa:
            fl += 'xs'
    if 'xt' not in fl and (t.get('steam_bath') in ('yes',) or t.get('hammam') in ('yes',) or t.get('bath:type') in ('steam', 'hammam')):
        fl += 'xt'
    if t.get('fitness_centre') == 'yes' or t.get('gym') == 'yes' or (t.get('leisure') == 'sports_centre' and 'fitness' in (t.get('sport') or '') and 'swimming' in (t.get('sport') or '')):
        fl += 'xg'
    # „xb” fürdője van (pl. szálloda amenity=public_bath címkével), „xp” medencéje (swimming_pool=yes / indoor / outdoor)
    if k != 'bath' and k != 'thermal' and t.get('amenity') == 'public_bath' and t.get('bath:type') not in ('steam', 'hammam'):
        fl += 'xb'
    if (t.get('swimming_pool') or 'no') not in ('no', 'private') and k != 'pool':
        fl += 'xp'
    ele = ''
    m = re.match(r'^\s*(-?\d+(?:[.,]\d+)?)\s*(m)?\s*$', t.get('ele') or '')
    if m:
        ele = round(float(m.group(1).replace(',', '.')))
    cd = first(t, 'check_date', 'survey:date')
    cd = cd[:7] if re.match(r'^\d{4}-\d{2}', cd) else ''
    ds = first(t, 'description:hu', 'description')
    if not ds and t.get('inscription'):
        ds = 'Felirat: ' + t['inscription']
    return [tel, web, mail, fl, ele, cd, short(ds, 700) if ds else '']


class H(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.items = []
        self.paths = defaultdict(list)   # nevesített ösvények darabjai: név → [(hossz, középpont lat, lon, másik név)]

    def add(self, t, lat, lon, k=None):
        k = k or kind(t)
        if not k:
            return
        nm = t.get('name:hu') or t.get('name') or ''
        # a helyi név is kereshető legyen (pl. „Blejsko jezero” mellett „Bledi-tó”), ha a magyar név más
        alt = t.get('name') or ''
        if alt == nm:
            # ha nincs külön helyi név, a közismert másik név (alt_name) is kereshető legyen
            alt = (t.get('alt_name') or '').split(';')[0].strip()
            if alt == nm:
                alt = ''
        if not nm and k not in NONAME:
            return
        # nyitvatartás (OSM opening_hours) a kategóriás helyeknél: az app ebből írja ki, nyitva van-e most
        oh = (t.get('opening_hours') or '')[:120] if k in OHK else ''
        dw = dw_state(t, 'y' if t.get('amenity') in ('drinking_water', 'water_point') else 'u') if k in ('water', 'spring') else ''
        # cím (ha az OSM-ben rögzítették): hogy a találatlistában meg lehessen különböztetni pl. két Tescót egy városban
        st = t.get('addr:street') or t.get('addr:place') or ''
        hn = t.get('addr:housenumber') or ''
        ad = (st + (' ' + hn if hn else '')).strip() if st else ''
        city = t.get('addr:city') or ''
        self.items.append([nm, round(lat * 1e5), round(lon * 1e5), k, oh, dw, alt, ad, city] + extras(t, k))

    def node(self, n):
        if n.tags and n.location.valid():
            self.add(n.tags, n.location.lat, n.location.lon)

    def way(self, w):
        hw = w.tags.get('highway')
        if hw in ('path', 'via_ferrata', 'footway', 'track', 'steps', 'bridleway'):
            self.path(w, hw)
            return
        # területként rajzolt hely (bolt, étterem, szálloda épülete): a pontjai átlaga
        if len(w.tags) == 0 or w.tags.get('highway') or w.tags.get('natural') == 'water':
            return
        pts = [(n.lat, n.lon) for n in w.nodes if n.location.valid()]
        if len(pts) >= 3:
            self.add(w.tags, sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


    def path(self, w, hw):
        t = w.tags
        nm = (t.get('name:hu') or t.get('name') or '').strip()
        # városi járdák, parkok sétányai nélkül: ami nem ösvény, annak túraútra utaló jelölése kell
        if len(nm) < 4 or not re.search(r'[^\W\d]{3}', nm) or t.get('area') == 'yes':
            return
        if hw not in ('path', 'via_ferrata') and not (t.get('sac_scale') or t.get('trail_visibility') or t.get('via_ferrata_scale') or t.get('osmc:symbol')):
            return
        if t.get('footway') in ('sidewalk', 'crossing') or t.get('access') in ('no', 'private') and not t.get('foot'):
            return
        P = [(n.lat, n.lon) for n in w.nodes if n.location.valid()]
        if len(P) < 2:
            return
        k = math.cos(math.radians(P[0][0]))
        D = [111320 * math.hypot(b[0] - a[0], (b[1] - a[1]) * k) for a, b in zip(P, P[1:])]
        half, s, i = sum(D) / 2, 0, 0
        while i < len(D) - 1 and s + D[i] < half:
            s += D[i]
            i += 1
        alt = (t.get('name') or '').strip()
        self.paths[nm].append((sum(D), P[i][0], P[i][1], alt if alt != nm else (t.get('alt_name') or '').split(';')[0].strip()))

    def flush_paths(self):
        # az azonos nevű, 3 km-en belüli darabok egy találatot adnak, a leghosszabb darab közepén; 80 méternél rövidebb nem kell
        for nm, L in self.paths.items():
            G = []
            for x in sorted(L, reverse=True):
                for g in G:
                    if any(111320 * math.hypot(x[1] - y[1], (x[2] - y[2]) * math.cos(math.radians(x[1]))) < 3000 for y in g):
                        g.append(x)
                        break
                else:
                    G.append([x])
            for g in G:
                if sum(x[0] for x in g) >= 80:
                    self.items.append([nm, round(g[0][1] * 1e5), round(g[0][2] * 1e5), 'path', '', '', next((x[3] for x in g if x[3]), ''), '', ''] + extras({}, 'path'))

    def area(self, a):
        # nevesített tavak (a nagyok többnyire multipoligon-relációk): a külső gyűrű pontjainak átlaga
        t = a.tags
        if not (t.get('name') or t.get('name:hu')):
            return
        k = 'lake'
        if t.get('natural') != 'water':
            # nevesített területek: védett terület, nemzeti park, völgy, gleccser, sziget, tájegység (pl. Þórsmörk)
            if kind(t):
                return      # ezt a pont/út feldolgozás már felvette
            if not (t.get('boundary') in ('protected_area', 'national_park') or t.get('leisure') == 'nature_reserve'
                    or t.get('place') in ('locality', 'region', 'area', 'island', 'islet', 'archipelago')
                    or t.get('natural') in ('valley', 'glacier', 'plateau', 'ridge', 'massif', 'peninsula', 'gorge')):
                return
            k = 'area'
        elif t.get('water') and t.get('water') not in WATER:
            return
        try:
            ring = next(iter(a.outer_rings()))
            pts = [(n.lat, n.lon) for n in ring if n.location.valid()]
        except Exception:
            return
        if len(pts) >= 3:
            self.add(t, sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts), k)


def main():
    src, out = sys.argv[1:3]
    h = H()
    h.apply_file(src, locations=True, idx='flex_mem')
    if len(sys.argv) > 3:
        st = json.load(open(sys.argv[3]))
        for x in st['p']:
            h.items.append([x[1], round(x[2] * 1e5), round(x[3] * 1e5), 'parking', '', '', '', '', '', '', '', '', {1: 'f1', 0: 'f0'}.get(x[5].get('f'), ''), '', '', ''])
        for x in st['g']:
            if x[1]:
                h.items.append([x[1], round(x[2] * 1e5), round(x[3] * 1e5), 'guide', '', '', '', '', '', '', '', '', '', x[4] if x[4] is not None else '', '', ''])
    n0 = len(h.items)
    h.flush_paths()
    print(f'{out}: {len(h.items) - n0} nevesített ösvény')
    # a legközelebbi település (rácsos kereséssel)
    towns = [x for x in h.items if x[3] in ('city', 'town', 'village')]
    grid = defaultdict(list)
    for x in towns:
        grid[(x[1] // 5000, x[2] // 5000)].append(x)
    def near(la, lo):
        best, bd = '', 1e18
        gy, gx = la // 5000, lo // 5000
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                for t in grid.get((gy + dy, gx + dx), ()):
                    d = (t[1] - la) ** 2 + ((t[2] - lo) * math.cos(math.radians(la / 1e5))) ** 2
                    if d < bd:
                        bd, best = d, t[0]
        return best
    seen, res = set(), []
    fill = defaultdict(int)
    for x in h.items:
        key = (x[0], x[1] // 50, x[2] // 50, x[3])   # ugyanaz a hely kétszer (pl. megálló két oldala): egyszer
        if key in seen:
            continue
        seen.add(key)
        town = '' if x[3] in PLACE.values() else near(x[1], x[2])
        # 9. mező: cím. A cím szerinti település csak akkor kerül bele, ha nem a legközelebbi településsel azonos
        addr = x[7]
        if addr and x[8] and x[8] != town:
            addr = addr + ', ' + x[8]
        # mezők: 6. opening_hours, 7. ihatóság (y/n/c/u, +s időszakos), 8. helyi (nem magyar) név, 9. cím
        row = x[:4] + [town, x[4], x[5], x[6], addr] + x[9:]
        while len(row) > 5 and row[-1] == '':
            row.pop()
        res.append(row)
        for i in range(9, len(row)):
            if row[i] != '':
                fill[i] += 1
    data = json.dumps({'v': 1, 'p': res}, ensure_ascii=False, separators=(',', ':')).encode()
    with open(out, 'wb') as f:
        f.write(gzip.compress(data, 9))
    print(f'{out}: {len(res)} hely, {len(data) / 1e6:.1f} MB → tömörítve {len(gzip.compress(data, 9)) / 1e6:.1f} MB')
    # az adatlap új mezőinek kitöltöttsége és mérete (mennyit adnak a csomaghoz)
    base = json.dumps({'v': 1, 'p': [r[:9] for r in res]}, ensure_ascii=False, separators=(',', ':')).encode()
    names = {9: 'telefon', 10: 'weboldal', 11: 'e-mail', 12: 'díj/akadálymentesség', 13: 'magasság', 14: 'ellenőrzés', 15: 'leírás'}
    print(f'{out}: adatlap-mezők: ' + ', '.join(f'{names[i]} {fill[i]}' for i in sorted(names)) +
          f'; a helyjegyzék ezek nélkül {len(gzip.compress(base, 9)) / 1e6:.2f} MB lenne (tömörítve)')


if __name__ == '__main__':
    main()
