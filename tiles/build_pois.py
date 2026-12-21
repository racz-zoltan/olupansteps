#!/usr/bin/env python3
"""Pontszerű helyek a térképre (OSM): tömegközlekedési megállók névvel, látnivalók, szállások, kempingek, közkutak, források.

Bemenet: osmium tags-filterrel előszűrt .osm.pbf; kimenet: GeoJSON-sorok (tippecanoe -L poi:...).
Tulajdonságok:  k  fajta (peak, saddle, bus, tram, train, ferry, museum, memhouse, attraction, viewpoint, castle, ruins, monument,
                       hostel, guesthouse, hut, camp, hotel, water, spring, well, cave, tower,
                       church, chapel, shrine, synagogue, mosque, worship, school, univ, eat, fastfood, pub, cafe, shop, pharmacy)
                n  név (ha van)
                e  magasság méterben (csúcs, nyereg; az OSM ele címkéjéből)
                z  ha a hely csak 14-esnél nagyobb nagyításon jelenjen meg (sűrű fajták: szállodák, éttermek, iskolák stb.)
A 'tippecanoe.minzoom' szabja meg, hányas nagyítástól kerül a csempébe. A csempék legnagyobb nagyítása 14, ezért ennél
nagyobb minzoom nem lehet (különben a hely egyetlen csempébe sem kerülne be): a 14 fölötti értéket a 'z' tulajdonság viszi
tovább, és az app szűr rá.
"""
MAXZ = 14
import json
import re
import sys

import osmium

SHOP = {'supermarket', 'convenience', 'bakery', 'greengrocer', 'butcher', 'deli', 'farm', 'general', 'pastry'}
MEMO_SKIP = {'plaque', 'stolperstein', 'blue_plaque', 'stele', 'cross', 'war_memorial', 'grave'}


RELB = {'church', 'cathedral', 'chapel', 'synagogue', 'mosque', 'basilica', 'temple', 'shrine', 'monastery'}


def relig(t):
    """Vallási hely: templom (dóm, bazilika, székesegyház), kápolna, útmenti szentély, zsinagóga, mecset; akkor is, ha
    múzeumnak vagy látnivalónak is jelölték (pl. Rumbach utcai zsinagóga). (fajta, minzoom) vagy None"""
    am, b, hi = t.get('amenity'), t.get('building'), t.get('historic')
    pw = t.get('place_of_worship')
    if hi == 'wayside_shrine' or pw == 'shrine' or (am == 'place_of_worship' and b == 'shrine'):
        return ('shrine', 15) if (t.get('name') or hi == 'wayside_shrine') else None
    if am != 'place_of_worship' and b not in RELB:
        return None
    if b == 'monastery' and am != 'place_of_worship':
        return None
    rl = t.get('religion') or ('jewish' if b == 'synagogue' else 'muslim' if b == 'mosque' else 'christian' if b in ('church', 'cathedral', 'chapel', 'basilica') else '')
    name = (t.get('name') or '').lower()
    if rl == 'jewish':
        return 'synagogue', 14 if b == 'synagogue' else 15
    if rl == 'muslim':
        return 'mosque', 14
    if rl == 'christian':
        if b == 'chapel' or pw == 'chapel' or 'kápolna' in name:
            return 'chapel', 15
        big = b in ('cathedral', 'basilica') or re.search(r'bazilika|székesegyház|dóm\b|katedrális', name)
        return 'church', 13 if big else 14
    return ('worship', 15) if am == 'place_of_worship' else None


def kind(t):
    """(fajta, minzoom) vagy None"""
    hw, rw, am, tu, hi, na, mm = (t.get(k) for k in ('highway', 'railway', 'amenity', 'tourism', 'historic', 'natural', 'man_made'))
    name = (t.get('name') or '').lower()
    if rw in ('station', 'halt') and t.get('station') not in ('subway', 'light_rail', 'miniature') and t.get('usage') != 'tourism':
        return 'train', 11
    if am == 'ferry_terminal':
        return 'ferry', 11
    if hw == 'bus_stop' or (t.get('public_transport') == 'platform' and t.get('bus') == 'yes'):
        return 'bus', 14
    if rw == 'tram_stop':
        return 'tram', 15
    rk = relig(t)
    if rk:
        return rk
    if tu == 'museum':
        return ('memhouse' if 'emlékház' in name or 'emlékhely' in name else 'museum'), 14
    if tu == 'alpine_hut' or tu == 'wilderness_hut':
        return 'hut', 12
    # kulcsosház, turistaház, menedékház (az OSM-ben gyakran vendégháznak vagy épületnek jelölve): túrázói szállás, mint a hütte
    if (tu in ('chalet', 'guest_house', 'hostel') or t.get('building') in ('hut', 'cabin')) and re.search(r'kulcsosház|turistaház|menedékház|erdei ház|hütte|chata|koča|kulcsos', name):
        return 'hut', 12
    if tu == 'camp_site':
        return 'camp', 12
    if tu == 'hostel':
        return 'hostel', 14
    if tu in ('guest_house', 'chalet'):
        return 'guesthouse', 15
    if tu in ('hotel', 'motel'):
        return 'hotel', 15
    if tu == 'apartment':
        return 'guesthouse', 16
    # a vár, rom, erőd a saját fajtáját kapja akkor is, ha kilátópontnak vagy látnivalónak is jelölték (tourism=viewpoint/attraction)
    if hi == 'castle':
        return 'castle', 13
    if hi in ('ruins', 'fort'):
        return 'ruins', 14
    # kilátótorony (gyakran kilátópontnak is jelölve): külön jel, mint a Mapy-n
    if t.get('tower:type') == 'observation' and (mm == 'tower' or tu == 'viewpoint' or t.get('building') == 'tower'):
        return 'tower', 12 if t.get('name') else 14
    if tu == 'viewpoint':
        return 'viewpoint', 13
    if hi == 'memorial' and ('emlékház' in name):
        return 'memhouse', 14
    if hi == 'monument':
        return 'monument', 15
    # emlékmű, szobor, pestisoszlop (pl. Český Krumlov, Mariánský morový sloup): eddig csak az emlékház és a monument jelent meg
    if hi == 'memorial':
        mt = (t.get('memorial') or '').strip().lower()
        if mt in MEMO_SKIP:
            return None
        if mt in ('plague_column', 'column', 'obelisk') or mm == 'column' or 'oszlop' in name or 'sloup' in name.lower():
            return 'monument', 15
        if mt in ('statue', 'bust', 'sculpture') or t.get('name'):
            return 'monument', 16
        return None
    if tu == 'attraction':
        return 'attraction', 14
    if am == 'drinking_water' or (mm == 'water_well' and t.get('drinking_water') == 'yes'):
        return 'water', 14
    # csúcsok és nyergek (a gerinctúrákhoz, csúcstámadáshoz): minél magasabb a csúcs, annál kisebb nagyításon látszik
    if na in ('peak', 'volcano'):
        e = ele_m(t)
        if not t.get('name'):
            return ('peak', 14) if e is not None else None
        return 'peak', 10 if (e or 0) >= 900 else 11 if (e or 0) >= 600 else 12 if (e or 0) >= 350 else 13
    if na == 'saddle':
        return 'saddle', 13 if t.get('name') else 15
    # templom, zsinagóga, mecset; iskola, egyetem; étterem, kávézó, kocsma
    if am in ('university', 'college'):
        return 'univ', 15
    if am == 'school':
        return 'school', 16
    # étel-ital, bolt, gyógyszertár (a túra közbeni pihenőhöz, bevásárláshoz): az alaptérkép ezeket csak a 15-ös csempékbe teszi,
    # mi pedig 14-esig töltjük le, ezért a saját rétegbe kerülnek; nagy nagyításon (z 16) jelennek meg
    if am in ('restaurant', 'food_court') and t.get('name'):
        return 'eat', 16
    if am == 'fast_food' and t.get('name'):
        return 'fastfood', 16
    if am in ('pub', 'bar', 'biergarten') and t.get('name'):
        return 'pub', 16
    if am in ('cafe', 'ice_cream') and t.get('name'):
        return 'cafe', 16
    if am == 'pharmacy':
        return 'pharmacy', 16
    if t.get('shop') in SHOP or am == 'marketplace':
        return 'shop', 16
    if na == 'cave_entrance':
        return 'cave', 14
    if na == 'spring':
        return 'spring', 13 if t.get('name') else 15
    return None



def ele_m(t):
    """az OSM ele címke egész méterben ("1014", "1014 m", "1014.2"), vagy None"""
    m = re.match(r'^\s*(-?\d+(?:[.,]\d+)?)\s*m?\s*$', t.get('ele') or '')
    return round(float(m.group(1).replace(',', '.'))) if m else None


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


class H(osmium.SimpleHandler):
    def __init__(self, out):
        super().__init__()
        self.out, self.n, self.seen = out, 0, set()

    def emit(self, t, lon, lat):
        kz = kind(t)
        if not kz:
            return
        k, z = kz
        nm = t.get('name') or ''
        if nm and k not in ('bus', 'tram', 'ferry', 'peak', 'saddle', 'spring', 'water'):
            # ugyanaz a hely pontként és területként (épület, multipoligon) is fel lehet véve: név + ~250 m-es rács szerint egyszer
            key = (k, nm, round(lat * 400), round(lon * 300))
            if key in self.seen:
                return
            self.seen.add(key)
        if k in ('castle', 'ruins') and t.get('tourism') == 'viewpoint':
            # a vár egyben kilátópont is (mint a Mapy-n: mindkét jel látszik); a kilátó ikonja a térképen kicsit odébb kerül (o)
            self.out.write(json.dumps({'type': 'Feature', 'tippecanoe': {'minzoom': 14}, 'properties': {'k': 'viewpoint', 'o': 1},
                                       'geometry': {'type': 'Point', 'coordinates': [round(lon, 6), round(lat, 6)]}}, ensure_ascii=False) + '\n')
            self.n += 1
        if k in ('bus', 'tram'):
            # ugyanaz a megálló több elemként (peron, oszlop): név + ~40 m-es rács szerint egyszer
            key = (k, nm, round(lat * 2500), round(lon * 1700))
            if key in self.seen:
                return
            self.seen.add(key)
        props = {'k': k}
        if z > MAXZ:
            props['z'] = z
            z = MAXZ
        if nm:
            props['n'] = nm
        if k in ('peak', 'saddle'):
            e = ele_m(t)
            if e is not None:
                props['e'] = e
        if k in ('water', 'spring', 'well'):
            props['dw'] = dw_state(t, 'y' if t.get('amenity') == 'drinking_water' else 'u')
        self.out.write(json.dumps({'type': 'Feature', 'tippecanoe': {'minzoom': z}, 'properties': props,
                                   'geometry': {'type': 'Point', 'coordinates': [round(lon, 6), round(lat, 6)]}},
                                  ensure_ascii=False) + '\n')
        self.n += 1

    def node(self, n):
        if n.tags:
            self.emit(n.tags, n.location.lon, n.location.lat)

    def way(self, w):
        if w.tags and w.tags.get('route') == 'ferry':
            # sok kis dunai kompnál nincs külön kikötő-pont: a kompútvonal két végére teszünk komp ikont
            try:
                ends = [(w.nodes[0].lon, w.nodes[0].lat), (w.nodes[-1].lon, w.nodes[-1].lat)]
            except (osmium.InvalidLocationError, IndexError):
                return
            nm = w.tags.get('name') or 'Komp'
            for lon, lat in ends:
                key = ('ferry', round(lat * 2500), round(lon * 1700))
                if key in self.seen:
                    continue
                self.seen.add(key)
                self.out.write(json.dumps({'type': 'Feature', 'tippecanoe': {'minzoom': 11}, 'properties': {'k': 'ferry', 'n': nm},
                                           'geometry': {'type': 'Point', 'coordinates': [round(lon, 6), round(lat, 6)]}}, ensure_ascii=False) + '\n')
                self.n += 1
            return
        if not w.tags or not kind(w.tags):
            return
        try:
            pts = [(nd.lon, nd.lat) for nd in w.nodes]
        except osmium.InvalidLocationError:
            return
        if pts:
            self.emit(w.tags, sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))

    def area(self, a):
        # multipoligon-relációk (pl. a Schallaburg épülete): a zárt vonalakat a way() már kezeli
        if a.from_way() or not a.tags or not kind(a.tags):
            return
        xs = ys = 0.0
        n = 0
        try:
            for ring in a.outer_rings():
                nds = list(ring)
                if len(nds) > 1 and nds[0].ref == nds[-1].ref:
                    nds = nds[:-1]  # a zárópont ne számítson kétszer
                for nd in nds:
                    xs += nd.lon
                    ys += nd.lat
                    n += 1
        except osmium.InvalidLocationError:
            return
        if n:
            self.emit(a.tags, xs / n, ys / n)


def main():
    src, dst = sys.argv[1], sys.argv[2]
    with open(dst, 'w', encoding='utf-8') as out:
        h = H(out)
        h.apply_file(src, locations=True)
    print(f'{h.n} pont kiírva', file=sys.stderr)


if __name__ == '__main__':
    main()
