#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A Tátrai Nemzeti Park (TANAP) évente ismétlődő szezonális lezárásai az OSM turistaútjaira illesztve.

Forrás: a TANAP hivatalos, közlönyben közzétett listája (42 tétel, útszámmal és szakaszhatárokkal):
  https://www.tanap.sk/wp-content/uploads/TZCH_uzavera_zoznam.pdf
A lista tényadatait (útszám, színjel, két végpont, időszak) az alábbi SEG tábla tartalmazza. A vonal az OSM-ből jön (© OpenStreetMap, ODbL).

A két végpontot az OSM-ben név (útjelző tábla, csúcs, hágó, menedékház, tó) vagy két út találkozása adja meg, a kettő közt a megadott
számú és színű úton haladunk. Amit nem lehet biztosan megtalálni, azt NEM rajzoljuk ki: a „miss” listába kerül, és az app szövegben kiírja.

használat: build_tanap.py kivágat.osm.pbf ki.json [összefoglaló.md]
"""
import heapq, json, math, re, sys, time, unicodedata
from collections import defaultdict

import osmium
from shapely.affinity import scale
from shapely.geometry import LineString
from shapely.ops import unary_union

URL = 'https://www.tanap.sk/wp-content/uploads/TZCH_uzavera_zoznam.pdf'
PER = {'A': ['11-01', '05-31'], 'B': ['11-01', '04-30'], 'C': ['12-15', '04-30']}
HU = {'red': 'piros', 'blue': 'kék', 'green': 'zöld', 'yellow': 'sárga'}
R, B, G, Y = 'red', 'blue', 'green', 'yellow'
# tétel, időszak, völgy vagy csúcs, szín, útszám, honnan (felirat), hová (felirat), honnan (keresés), hová (keresés), közbenső pont (keresés)
# keresés: változatok sorrendben, az első használható dönt; „@2902”: ahol a 2902-es úttal találkozik; „$”: az út vége;
# „~” előtaggal: csak közelítő hely (völgy, információs tábla), az ilyen szakasz „az eleje bizonytalan” jelzést kap
# „=szélesség,hosszúság”: ismert hely, ha az OSM-kivonatban nincs neve
# közbenső pont: változatok listája, vagy több, sorban érintendő pont esetén ilyen listák egy tuple-ben; szín „*”: bármelyik jelzett út
SEG = [
 (1, 'A', 'Bielovodská dolina', B, '2907', 'horáreň v Bielovodskej doline', 'sedlo Prielom', ['bielovodska dolina.*horaren', 'horaren.*bielov.*', 'bielovodska horaren', 'bielovodska polana', '=49.237886,20.100831'], ['(sedlo )?prielom'], None),
 (2, 'A', 'Javorová dolina', G, '5807', 'Pod Muráňom', 'Sedielko', ['(horaren )?pod muranom', '@2911'], ['(sedlo )?sedielko'], None),
 (3, 'A', 'Zadné Meďodoly', B, '2911', 'horáreň pod Muráňom', 'Kopské sedlo', ['(horaren )?pod muranom', '@5807'], ['kopske sedlo', '@0930'], None),
 (4, 'A', 'Monkova dolina', '*', '0930', 'Monkova dolina', 'Kopské sedlo', ['monkova dolina', 'monkova dolina.*', '~monkova dolina.*'], ['kopske sedlo', '@2911'], ['siroke sedlo']),
 (5, 'A', 'Kopské sedlo', B, '2911', 'Veľké Biele pleso', 'Kopské sedlo', ['velke biele pleso'], ['kopske sedlo'], None),
 (5, 'A', 'Kopské sedlo', R, '0930', 'Veľké Biele pleso', 'Kopské sedlo', ['velke biele pleso'], ['kopske sedlo'], None),
 (6, 'A', 'Jahňací štít', Y, '8861', 'Zelené pleso', 'Jahňací štít', ['(chata pri )?zelenom plese', 'chata pri zelenom plese', 'zelene pleso', '@0930'], ['jahnaci stit'], None),
 (7, 'A', 'Sedlo pod Svišťovkou', R, '0930', 'Zelené pleso', 'Sedlo pod Svišťovkou', ['chata pri zelenom plese', 'zelene pleso'], ['(sedlo )?pod (velkou )?svistovkou', 'velka svistovka'], None),
 (7, 'A', 'Sedlo pod Svišťovkou', R, '0930', 'Skalnaté pleso, csillagvizsgáló', 'Sedlo pod Svišťovkou', ['(hvezdaren|observatorium|astronomick).*', 'skalnate pleso', 'skalnata chata'], ['(sedlo )?pod (velkou )?svistovkou', 'velka svistovka'], None),
 (8, 'A', 'Malá Studená dolina', G, '5807', 'Téryho chata', 'Sedielko', ['teryho chata'], ['(sedlo )?sedielko'], None),
 (8, 'A', 'Malá és Veľká Studená dolina', Y, '8860', 'Téryho chata', 'Zbojnícka chata', ['teryho chata'], ['zbojnicka chata'], ['(sedlo )?priecne sedlo']),
 (9, 'A', 'Veľká Studená dolina', B, '2907', 'Zbojnícka chata', 'sedlo Prielom', ['zbojnicka chata'], ['(sedlo )?prielom'], None),
 (10, 'A', 'Slavkovský štít', B, '2906', 'Slavkovská vyhliadka', 'Slavkovský štít', ['slavkovska vyhliadka', '(slavkovsky stit )?vyhliadka'], ['slavkovsky stit'], None),
 (11, 'A', 'Velická dolina', G, '5806', 'Velické pleso', 'Zamrznuté pleso', ['velicke pleso', 'sliezsky dom'], ['(nad )?zamrznut.*pleso.*', '@2907'], ['polsky hreben']),
 (11, 'A', 'Východná Vysoká', Y, '8851', 'Poľský hrebeň', 'Východná Vysoká', ['(sedlo )?polsky hreben', '@5806'], ['vychodna vysoka', '$'], None),
 (12, 'A', 'Velická–Mengusovská dolina', R, '0930', 'Sliezsky dom', 'Popradské pleso fölötti elágazás', ['sliezsky dom'], ['nad popradskym plesom', 'popradske pleso.*'], ['batizovske pleso']),
 (12, 'A', 'Batizovská dolina', Y, '8855', 'Batizovské pleso', 'Vyšné Hágy', ['batizovske pleso', '@0930'], ['odbocka.*hagy', 'vysne hagy.*', '$'], None),
 (13, 'A', 'Mengusovská dolina', B, '2902', 'Nad Žabím potokom', 'Vyšné Kôprovské sedlo', ['nad zabim potokom', '@0933'], ['vysne koprovske sedlo', 'koprovske sedlo', '@0934'], None),
 (13, 'A', 'Kôprovský štít', R, '0934', 'Vyšné Kôprovské sedlo', 'Kôprovský štít', ['vysne koprovske sedlo', 'koprovske sedlo', '@2902'], ['koprovsky stit'], None),
 (13, 'A', 'Rysy', R, '0933', 'Nad Žabím potokom', 'Rysy', ['nad zabim potokom', '@2902'], ['rysy.*'], None),
 (14, 'A', 'Mengusovská dolina', R, '0930', 'Trigan', 'Popradské pleso fölötti elágazás', ['trigan'], ['nad popradskym plesom', 'popradske pleso.*'], None),
 (15, 'A', 'Mlynická dolina', Y, '8853', 'vodopád Skok', 'Bystrá lávka', ['(vodopad )?skok'], ['(sedlo )?bystra lavka', 'bystre sedlo'], None),
 (16, 'A', 'Furkotská dolina', Y, '8853', 'Pod Furkotskou dolinou', 'Bystrá lávka', ['pod furkotskou doli.*', '@0930'], ['(sedlo )?bystra lavka', 'bystre sedlo'], None),
 (16, 'A', 'Furkotská dolina', B, '2836a', 'Škutnastá poľana', 'Štrbské Pleso', ['skutnasta polana', '@8853'], ['.*cerpacia stanica.*', '@0930', '$'], ['chata pod soliskom']),
 (17, 'A', 'Kriváň', B, '2903', 'Jamské pleso', 'Kriváň', ['jamske pleso', '@0930'], ['krivan'], None),
 (17, 'A', 'Kriváň', G, '5803', 'Tri studničky', 'Krivánsky žľab', ['(horaren )?tri studnicky'], ['krivansky zlab', '@2903'], None),
 (18, 'A', 'Kôprová dolina', B, '2902', 'Kmeťov vodopád', 'Vyšné Kôprovské sedlo', ['kmetov vodopad.*'], ['vysne koprovske sedlo', 'koprovske sedlo', '@0934'], None),
 (18, 'A', 'Kôprová dolina', G, '5801', 'Hlinská dolina, ústie', 'sedlo Závory', ['hlinska dolina.*', '@2902'], ['(sedlo )?zavory'], None),
 (18, 'A', 'Kôprová dolina', R, '0932', 'Pod Temnými smrečinami', 'Nižné Temnosmrečinské pleso', ['pod temnymi smrecinami', 'temne smreciny.*', '@5801'], ['nizne temnosmrecinske pleso', '$'], None),
 (19, 'A', 'Tichá dolina', Y, '8851', 'Liptovský košiar', 'Suché sedlo', ['(ticha dolina )?(liptovsky )?kosiar', '@0931'], ['suche sedlo', 'suchy priechod', '$'], None),
 (19, 'A', 'Tichá dolina', R, '0931', 'Liptovský košiar', 'Hladké sedlo', ['(ticha dolina )?(liptovsky )?kosiar', '@8851'], ['hladke sedlo'], ['(sedlo )?zavory']),
 (20, 'A', 'Kamenistá dolina', B, '2901', 'salašisko', 'Pyšné sedlo', ['.*salasisko.*', '~kamenista dolina.*'], ['pysne sedlo'], None),
 (21, 'A', 'Bystrá dolina', Y, '8622', 'Pod Bystrou', 'Bystrá', ['pod bystrou'], ['bystra'], None),
 (22, 'A', 'Račkova dolina', Y, '8621', 'Prostredné', 'Račkovo sedlo', ['.*prostredn.*', '=49.171288,19.810723'], ['rackovo sedlo'], None),
 (22, 'A', 'Račkova dolina', B, '2712', 'Pod Klinom', 'Bystrá', ['pod klinom', '@8621'], ['bystra', '@8622'], None),
 (22, 'A', 'Račkova dolina', G, '5617', 'Gáborov zadok', 'Gáborovo sedlo', ['gaborov zadok', '@8621'], ['gaborovo sedlo'], None),
 (23, 'A', 'Otrhance', G, '5610', 'Jamnícka és Račkova dolina torkolata', 'Hrubý vrch', ['.*(jamnick|rackov).*(jamnick|rackov).*', '~rackova dolina.*', '~@2711'], ['hruby vrch'], None),
 (24, 'A', 'Jamnícka dolina', B, '2711', 'Pod Smrekom', 'Jamnícke sedlo', ['(jamnicka dolina )?pod smrekom', '@5610'], ['jamnicke sedlo'], None),
 (24, 'A', 'Jamnícka dolina', G, '5610', 'Pod Hrubým vrchom', 'Hrubý vrch', ['pod hrubym vrchom', '@2711'], ['hruby vrch'], None),
 (24, 'A', 'Jamnícka dolina', G, '5610', 'Pod Smrekom', 'Žiarske sedlo', ['(jamnicka dolina )?pod smrekom', '@2711'], ['ziarske sedlo'], None),
 (25, 'A', 'Baranec', G, '5613', 'Chata Orešnica', 'Baranec', ['(horska )?(chata )?oresnica', 'odbocka nad oresnicou'], ['baranec'], None),
 (26, 'A', 'Holý vrch', B, '2714', 'Pod Holým vrchom', 'Holý vrch', ['pod holym vrchom'], ['holy vrch'], None),
 (27, 'A', 'Žiarska dolina', G, '5610', 'Žiarska chata', 'Baníkov', ['ziarska chata'], ['banikov'], None),
 (27, 'A', 'Žiarska dolina', B, '2707', 'Pod Homôľkou', 'Smutné sedlo', ['pod homolkou'], ['smutne sedlo'], None),
 (28, 'A', 'Parichvost', B, '2710', 'Pod Lyscom', 'Baníkovské sedlo', ['pod lyscom', '@5611'], ['banikovske sedlo'], None),
 (28, 'A', 'Hlboká dolina', G, '5611', 'Pod Lyscom', 'Salatín', ['pod lyscom', '@2710'], ['salatin'], None),
 (28, 'A', 'Bobrovecká dolina', Y, '8617', 'Pod Lyscom', 'sedlo Pálenica', ['pod lyscom', '@2710'], ['(sedlo )?palenica'], None),
 (29, 'A', 'Sivý vrch', G, '5608', 'Predúvratie', 'Sivý vrch', ['(sedlo )?preduvratie'], ['sivy vrch'], None),
 (30, 'A', 'A Nyugati-Tátra főgerince', R, '0862b', 'Hutianske sedlo', 'Pyšné sedlo', ['(vysne )?hutiansk[ey] sedlo', '(biela skala.*horaren|horaren.*biel.*skal.*)'], ['pysne sedlo'], (['sivy vrch'], ['salatin'], ['banikov'], ['volovec'], ['hruby vrch'])),
 (31, 'A', 'Sedlo Pálenica', Y, '8617', 'Pribisko, Zadný Ivanov', 'sedlo Pálenica', ['pribisko.*', 'zadny ivanov.*'], ['(sedlo )?palenica'], None),
 (32, 'A', 'Brestová', B, '2766', 'Roháče-Spálená, völgyállomás', 'Brestová', ['.*spalena.*'], ['brestova'], None),
 (33, 'A', 'Predný Salatín', G, '5564', 'Roháče-Spálená, hegyállomás', 'Predný Salatín, a 2766-os kék út', ['salatinska dolina.*lanovka.*', '$'], ['predny salatin.*', '@2766'], None),
 (34, 'A', 'Zelená dolina', B, '2764', 'Roháčsky vodopád', 'Roháčske plesá', ['rohacsky vodopad'], ['rohacske ples(a|o).*', '.*rohacske ples(a|o)', '@5610'], None),
 (34, 'A', 'Zelená dolina', G, '5610', 'Roháčske plesá', 'Baníkov', ['rohacske ples(a|o).*', '.*rohacske ples(a|o)', '@2764'], ['banikov'], None),
 (34, 'A', 'Spálená dolina', Y, '8567', 'Roháčsky vodopád', 'Baníkovské sedlo', ['rohacsky vodopad'], ['banikovske sedlo'], None),
 (35, 'A', 'Smutná dolina', B, '2707', 'Ťatliakovo jazero', 'Smutné sedlo', ['tatliakov.*'], ['smutne sedlo'], None),
 (35, 'A', 'Smutná dolina', G, '5610', 'Ťatliakovo jazero', 'Roháčske plesá', ['tatliakov.*'], ['rohacske ples(a|o).*', '.*rohacske ples(a|o)', '@2764'], None),
 (36, 'A', 'Jamnícke sedlo – Lúčna', B, '2711', 'Jamnícke sedlo', 'Lúčna', ['jamnicke sedlo'], ['lucna'], None),
 (37, 'A', 'Sedlo Zábrať', G, '5610', 'Ťatliakovo jazero', 'sedlo Zábrať', ['tatliakov.*'], ['(sedlo )?zabrat'], None),
 (38, 'A', 'Látaná dolina', Y, '8566', 'Látaná dolina', 'Rákoň', ['latana dolina.*', '~latana dolina.*'], ['rakon', '(sedlo )?zabrat'], None),
 (38, 'A', 'Látaná dolina', G, '5612', 'Zadná Látaná', 'Lúčna', ['zadna latana.*'], ['lucna'], None),
 (39, 'A', 'Lúčna', G, '5612', 'Zverovka, Pučatina', 'Lúčna', ['.*pucatin.*', '(chata )?zverovka.*'], ['lucna'], None),
 (40, 'A', 'Bobrovecká dolina', B, '2711', 'Pod Umrlou', 'Bobrovecké sedlo', ['(sedlo )?pod umrlou', '(sedlo )?umrla'], ['bobrovecke sedlo'], None),
 (41, 'B', 'Juráňova dolina', R, '0847b', 'Juráňova dolina, ústie', 'Pod Umrlou', ['juranova dolina.*usti.*', '$', 'juranova dolina.*', '~juranova dolina.*'], ['(sedlo )?pod umrlou', '(sedlo )?umrla', '@2711'], None),
 (42, 'C', 'Symbolický cintorín', Y, '8854', 'Popradská poľana', 'Popradské pleso', ['popradska polana.*', '$'], ['popradske pleso.*', '(chata )?(pri )?popradsk(e|om) ples(o|e)', '$'], None),
]
# szám nélküli tanösvények a listán: az OSM-ben nem azonosíthatók biztosan
# ismert hossz km-ben (tétel, hányadik szakasza): ha az illesztett ennek 75%-ánál rövidebb, a szakasz csak „részben” kész
EXP = {(1, 1): 10.8, (4, 1): 5.5, (16, 1): 4.7, (22, 1): 4.4, (30, 1): 25}
NONUM = [(3, 'Zadné Meďodoly (tanösvény)'), (14, 'Popradské pleso, Cesta lesom medzi plesami (tanösvény)'), (34, 'Ťatliakova chata – Roháčske plesá (tanösvény)')]


def norm(s):
    s = unicodedata.normalize('NFD', (s or '').lower())
    s = ''.join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r'\(.*?\)', ' ', s)
    s = re.sub(r'\b\d[\d ,.]*\s*m\b.*$', ' ', s)
    s = re.sub(r'[^a-z ]+', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return re.sub(r'^(razcestie|razc|rozcestie|smerovnik)\s+', '', s)


def hav(a, b):
    k = math.radians(1)
    return 6371000 * 2 * math.asin(math.sqrt(math.sin((b[0] - a[0]) * k / 2) ** 2 + math.cos(a[0] * k) * math.cos(b[0] * k) * math.sin((b[1] - a[1]) * k / 2) ** 2))


REFK = re.compile(r'(?<!\d)0*(\d{3,4}[a-z]?)(?![\da-z])')


def refs(t):
    out = set()
    for k in ('ref', 'ref:sk', 'ref:kst', 'kst:ref', 'local_ref', 'reg_ref', 'name', 'old_ref'):
        out |= set(REFK.findall((t.get(k) or '').lower()))
    return out


def rk(ref):
    return ref.lower().lstrip('0')


def same(have, want):
    """0862b és 0862: az OSM-ben a betűjel gyakran hiányzik."""
    return want in have or re.sub(r'[a-z]$', '', want) in have


class Rels(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.w = defaultdict(lambda: (set(), set()))

    def relation(self, r):
        t = r.tags
        if t.get('route') not in ('hiking', 'foot') or t.get('state') in ('proposed', 'disused', 'abandoned'):
            return
        c = (t.get('osmc:symbol') or '').split(':')[0] or (t.get('colour') or t.get('color') or '').lower()
        rf = refs(t)
        for m in r.members:
            if m.type == 'w':
                if c in HU:
                    self.w[m.ref][0].add(c)
                self.w[m.ref][1].update((c, x) for x in rf)


class Ways(osmium.SimpleHandler):
    def __init__(self, marked):
        super().__init__()
        self.mk, self.P, self.E, self.names = marked, {}, [], defaultdict(list)

    @staticmethod
    def rank(t, way):
        # a völgy, gerinc vagy védett terület vonala végigkíséri az utat, ezért kezdőpontnak félrevezető
        if t.get('information') == 'guidepost':
            return 0
        if t.get('natural') in ('valley', 'ridge', 'arete', 'gully', 'wood', 'grassland', 'scrub', 'bare_rock', 'scree', 'cliff') or t.get('information') \
                or t.get('leisure') or t.get('landuse') or t.get('place') in ('region', 'locality') and way:
            return 2
        return 1

    def node(self, n):
        s = n.tags.get('name')
        if s and not n.tags.get('shop') and not n.tags.get('amenity'):
            k0 = self.rank(n.tags, False)
            self.names[norm(s)].append((n.location.lat, n.location.lon, k0))
            for k in ('alt_name', 'name:sk', 'old_name'):
                if n.tags.get(k):
                    self.names[norm(n.tags.get(k))].append((n.location.lat, n.location.lon, k0))

    def way(self, w):
        L = [(n.ref, n.location.lat, n.location.lon) for n in w.nodes if n.location.valid()]
        if len(L) < 2:
            return
        s = w.tags.get('name')
        if s and not w.tags.get('highway') and not w.tags.get('waterway') and not w.tags.get('boundary'):
            k0 = self.rank(w.tags, True)
            self.names[norm(s)] += [(a, b, k0) for _, a, b in L]
        if w.tags.get('highway') and (w.id in self.mk or w.tags.get('highway') in ('path', 'footway', 'track', 'steps', 'service', 'unclassified', 'residential')):
            for i, a, b in L:
                self.P[i] = (a, b)
            c, r = self.mk[w.id] if w.id in self.mk else ((), ())
            self.E.append((w.id, [i for i, _, _ in L], frozenset(c), frozenset(r)))


class Net:
    def __init__(self, W):
        self.W, self.adj = W, defaultdict(list)
        self.byref, self.bycol = defaultdict(set), defaultdict(set)
        for k, (wid, ns, c, r) in enumerate(W.E):
            for x in c:
                self.bycol[x].update(ns)
            for x in r:
                self.byref[x].update(ns)
            for a, b in zip(ns, ns[1:]):
                d = hav(W.P[a], W.P[b])
                self.adj[a].append((b, d, k))
                self.adj[b].append((a, d, k))

    def nodes(self, col, want):
        if col == '*':
            return set().union(*self.bycol.values()) if self.bycol else set()
        S = set()
        for (c, x), v in self.byref.items():
            if (c == col or c not in HU) and same({x}, want):
                S |= v
        return S

    def find(self, alts, S, col, want):
        """Az első használható változat: (az út csomópontjai, hogyan)."""
        for a in alts:
            ap = a.startswith('~')
            a = a.lstrip('~')
            if a.startswith('='):
                q = tuple(float(x) for x in a[1:].split(','))
                d, n = min(((hav(self.W.P[n], q), n) for n in S), default=(9e9, None))
                if d <= 300:
                    return {n}, f'ismert hely ({d:.0f} m)'
            elif a.startswith('@'):
                o = rk(a[1:])
                T = {n for (c, x), v in self.byref.items() if same({x}, o) for n in v} & S
                if T:
                    return T, ('≈ ' if ap else '') + a
            elif a == '$':
                T = {n for n in S if len({b for b, _, _ in self.adj[n] if b in S}) == 1}
                if T:
                    return T, 'az út vége'
            else:
                rx, C = re.compile(a), {}
                for k, L in self.W.names.items():
                    if not rx.fullmatch(k):
                        continue
                    for p in L:
                        if p[2] == 2 and not ap:
                            continue
                        d, n = min(((hav(self.W.P[n], p), n) for n in S if abs(self.W.P[n][0] - p[0]) < .004 and abs(self.W.P[n][1] - p[1]) < .006), default=(9e9, None))
                        if d <= 300:
                            C.setdefault(p[2], []).append((n, k, d))
                if C:
                    L = C[min(C)]   # ha van útjelző tábla, az dönt
                    return {n for n, _, _ in L}, ('≈ ' if ap else '') + f'{L[0][1]} ({max(d for *_, d in L):.0f} m)'
        return None, ''

    def path(self, A, T, col, want):
        D, prev, H = {}, {}, []
        for a in A:
            D[a] = 0
            heapq.heappush(H, (0, a))
        while H:
            c, n = heapq.heappop(H)
            if c > D.get(n, 9e9):
                continue
            if n in T:
                out = []
                while n in prev:
                    m, d, k = prev[n]
                    out.append((m, n, d, k))
                    n = m
                return out[::-1]
            if c > 90000:
                return None
            for m, d, k in self.adj[n]:
                _, _, cs, rs = self.W.E[k]
                f = 1 if any((x == col or col == '*' or x not in HU) and same({y}, want) for x, y in rs) else 1.4 if col in cs or col == '*' and cs else 5 if cs else 12
                if c + d * f < D.get(m, 9e9):
                    D[m] = c + d * f
                    prev[m] = (n, d, k)
                    heapq.heappush(H, (D[m], m))
        return None


def main():
    pbf, outp = sys.argv[1:3]
    rel = Rels()
    rel.apply_file(pbf)
    W = Ways(rel.w)
    W.apply_file(pbf, locations=True)
    N = Net(W)
    print(f'{len(W.E)} út, {len(rel.w)} jelzett, {len(W.names)} név')
    KX = math.cos(math.radians(49.2))
    M = 1 / 111320
    items, miss, rows, done, diag = [], [f'{n}' for _, n in NONUM], [], {k: None for k in PER}, []
    cnt = defaultdict(int)
    for no, per, val, col, ref, la, lb, fa, fb, via in SEG:
        cnt[no] += 1
        lab = f"{val}: {HU.get(col, 'jelzett út')} {ref}, {la} – {lb}"
        want, why = rk(ref), ''
        A = T = P = None
        ha = hb = ''
        for by, S in (('szám', N.nodes(col, want)), ('csak szín', N.bycol[col] if col in HU else set())):
            if not S:
                continue
            nx = (lambda L: L) if by == 'szám' else (lambda L: [x for x in L if x != '$'])
            A, ha = N.find(nx(fa), S, col, want)
            T, hb = N.find(nx(fb), S, col, want)
            P, why = None, ''
            if not A or not T:
                why = 'nincs meg: ' + ' és '.join(x for x, y in ((la, A), (lb, T)) if not y)
                continue
            A = A - T if A - T else A
            stops = []
            for v in (via if isinstance(via, tuple) else (via,) if via else ()):
                V, _ = N.find(v, S, col, want)
                if not V and isinstance(via, tuple):
                    continue
                if not V:
                    why = 'nincs meg a közbenső pont: ' + v[0]
                    break
                stops.append(V)
            if why:
                continue
            P, at = [], A
            for V in stops + [T]:
                q = N.path(at, V, col, want)
                if q is None:
                    P = None
                    break
                P += q
                at = {q[-1][1]} if q else at & V
            if P:
                break
            why = 'nincs összekötő út'
        else:
            if not why:
                why = 'nincs ilyen út az OSM-ben'
        km = crow = share = 0
        if P:
            L = sum(d for *_, d, _ in P)
            km = L / 1000
            on = sum(d for *_, d, k in P if col in W.E[k][2] or col == '*' and W.E[k][2] or any(same({y}, want) for _, y in W.E[k][3]))
            share = on / L if L else 0
            pa, pb = W.P[P[0][0]], W.P[P[-1][1]]
            crow = hav(pa, pb) / 1000
            if share < .9:
                why = f'csak {share:.0%} halad a jelzésen'
            elif km < .15:
                why = 'gyanúsan rövid'
            elif not via and km > 3.5 * crow + 1.5:
                why = 'gyanúsan kanyargós'
        part = ''
        ex = EXP.get((no, cnt[no]))
        if not why and ha.startswith('≈'):
            part = 'az eleje bizonytalan, lejjebb is zárva lehet'
        if not why and ex and km < .75 * ex:
            part = f'csak részben: {km:.1f} km a kb. {ex:.1f} km-ből'
        if why or part:
            # az ellenőrzéshez: milyen nevű táblák, pontok vannak az út mentén
            near = sorted({(p[2], k) for k, L in W.names.items() for p in L if k and p[2] < 2 and any(abs(W.P[n][0] - p[0]) < .0015 and abs(W.P[n][1] - p[1]) < .0022 for n in N.nodes(col, want))}) if col != '*' else \
                sorted({(p[2], k) for k, L in W.names.items() for p in L if val.lower().split()[0][:5] in k})
            diag.append(f"- {no}. {lab}: " + (', '.join(k for _, k in near[:60]) or 'nincs név az út mentén'))
        if part:
            miss.append(f'{lab} ({part})')
        if why:
            miss.append(lab)
            rows.append((no, lab, km, share, by, ha, hb, 'KIMARAD: ' + why))
            print('::warning::', no, lab, why)
            continue
        g = LineString([(W.P[P[0][0]][1] * KX, W.P[P[0][0]][0])] + [(W.P[b][1] * KX, W.P[b][0]) for _, b, _, _ in P])
        full = g.buffer(20 * M, 3).simplify(3 * M)
        if done[per] is not None and g.intersection(done[per]).length > .9 * g.length:
            rows.append((no, lab, km, share, by, ha, hb, 'már benne van egy másik tételben'))
            continue
        done[per] = full if done[per] is None else unary_union([done[per], full])
        q = scale(full, 1 / KX, 1, origin=(0, 0))
        q = [x for x in getattr(q, 'geoms', [q])]
        b = scale(full, 1 / KX, 1, origin=(0, 0)).bounds
        items.append({'id': f'sk{no}-{cnt[no]}', 'n': lab + (' (' + part + ')' if part.startswith('az eleje') else ''), 'r': PER[per], 'b': [round(v, 5) for v in b], 'no': no,
                      'g': [[[[round(x, 5), round(y, 5)] for x, y in r.coords] for r in (p.exterior, *p.interiors)] for p in q]})
        rows.append((no, lab, km, share, by, ha, hb, 'RÉSZBEN: ' + part if part else 'rendben'))
    J = {'v': 1, 'at': time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime()), 'src': 'TANAP', 'u': URL, 'items': items, 'miss': miss}
    json.dump(J, open(outp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    head = f'{len(items)} szakasz a térképen, {sum(1 for r in rows if r[-1].startswith("már"))} átfedő, {sum(1 for r in rows if r[-1].startswith("RÉSZBEN"))} csak részben, {sum(1 for r in rows if r[-1].startswith("KIMARAD")) + len(NONUM)} kimaradt (ebből {len(NONUM)} szám nélküli tanösvény)'
    print(head)
    if len(sys.argv) > 3:
        with open(sys.argv[3], 'a', encoding='utf-8') as f:
            f.write(f'**{head}**\n\n| Tétel | Szakasz | km | Jelzésen | Azonosítás | Eleje | Vége | Eredmény |\n|---|---|---|---|---|---|---|---|\n')
            for r in rows:
                f.write(f'| {r[0]} | {r[1]} | {r[2]:.1f} | {r[3]:.0%} | {r[4]} | {r[5]} | {r[6]} | {r[7]} |\n')
            if diag:
                f.write('\n**Nevek az út mentén, az ellenőrzéshez**\n\n' + '\n'.join(diag) + '\n')
    if len(items) < len(SEG) * .5:
        print('::error::a szakaszok több mint fele nem illeszthető, a korábbi fájl marad')
        sys.exit(2)


if __name__ == '__main__':
    main()
