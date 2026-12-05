/* Közös rész a Túraterv és a Nyomozós séta között:
   - módválasztó sáv (Túraterv ⇄ Nyomozás) a lap tetején, mai lépésszámmal
   - lépésszámláló GPS-ből (megtett táv / lépéshossz), napi összesítő, mindkét mód ugyanabba gyűjt
   - service worker regisztráció (közös offline gyorsítótár)
   Minden adat csak ezen az eszközön, localStorage-ban van. */
/* Térképszerver-kérések saját jelzéssel (?o=<alkalmazás címe>): a Cloudflare gyorsítótára így minden címnek (seta.olupan.com,
   olupansteps.vercel.app) külön példányt tart, mindig az adott címnek szóló CORS-fejléccel. Az R2 a lekérdező paramétert figyelmen kívül hagyja. */
(function(){try{const hosts=new Set(['tiles.olupan.com']);try{const o=JSON.parse(localStorage.getItem('tt_opt')||'{}');for(const u of[o.pmUrl,o.trUrl,o.demUrl])if(u)hosts.add(new URL(u).hostname)}catch(e){}
  const tag='o='+encodeURIComponent((location.hostname.split('.')[0]||'app').toLowerCase()),of=window.fetch.bind(window);
  const mark=u=>{try{const x=new URL(u,location.href);if(!hosts.has(x.hostname)||x.searchParams.has('o'))return null;x.searchParams.set('o',tag.slice(2));return x.href}catch(e){return null}};
  window.R2tag=u=>mark(u)||u;
  window.fetch=function(i,o){try{if(typeof i==='string'||i instanceof URL){const m=mark(String(i));if(m)i=m}else if(i&&i.url){const m=mark(i.url);if(m)i=new Request(m,i)}}catch(e){}return of(i,o)}}catch(e){}})();

(function(){
  const MODE=document.documentElement.dataset.mode||'turaterv';
  try{localStorage.setItem('app_mode',MODE)}catch(e){}
  const get=(k,d)=>{try{return JSON.parse(localStorage.getItem(k))??d}catch(e){return d}};
  const set=(k,v)=>{try{localStorage.setItem(k,JSON.stringify(v))}catch(e){}};
  const today=()=>{const d=new Date();return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0')};
  const hav=(a,b)=>{const R=6371e3,r=x=>x*Math.PI/180,dl=r(b[0]-a[0]),dn=r(b[1]-a[1]);const h=Math.sin(dl/2)**2+Math.cos(r(a[0]))*Math.cos(r(b[0]))*Math.sin(dn/2)**2;return 2*R*Math.asin(Math.sqrt(h))};

  /* ---------- lépések ---------- */
  const cfg=()=>Object.assign({stride:0.72},get('lepes_cfg',{}));   // lépéshossz méterben (testmagasság × ~0,415)
  const Steps={
    stride:()=>cfg().stride,
    setStride(m){const c=cfg();c.stride=Math.min(1.2,Math.max(0.4,+m||0.72));set('lepes_cfg',c);ui()},
    fromMeters:m=>Math.round(m/cfg().stride),
    day(d=today()){return get('lepes_nap',{})[d]||{m:0,src:{}}},
    todaySteps(){return this.fromMeters(this.day().m)},
    keyMeters(k){return get('lepes_kulcs',{})[k]||0},
    _w:null,_last:null,_key:null,
    // start(kulcs): a kulcs a túra vagy pálya azonosítója, ahhoz is gyűjtjük a métereket
    start(key){this._key=key||null;if(this._w!=null||!navigator.geolocation)return;
      this._w=navigator.geolocation.watchPosition(p=>this._feed(p),()=>{},{enableHighAccuracy:true,maximumAge:3000})},
    stop(){if(this._w!=null)navigator.geolocation.clearWatch(this._w);this._w=null;this._last=null},
    active(){return this._w!=null},
    _feed(p){const c=p.coords,pt=[c.latitude,c.longitude],t=p.timestamp||Date.now();
      if(c.accuracy>30)return;                                   // pontatlan jel: kihagyjuk
      const L=this._last;if(!L){this._last={pt,t};return}
      const d=hav(L.pt,pt),dt=(t-L.t)/1000;
      if(d<Math.max(4,c.accuracy*0.5))return;                     // GPS-remegés: még nem mozdultunk
      this._last={pt,t};
      if(dt<=0||d/dt>3.2)return;                                  // 11,5 km/h felett nem gyaloglás (busz, villamos, autó)
      const all=get('lepes_nap',{}),k=today(),day=all[k]||{m:0,src:{}};
      day.m+=d;day.src[MODE]=(day.src[MODE]||0)+d;all[k]=day;
      const ks=Object.keys(all).sort();while(ks.length>400)delete all[ks.shift()];   // kb. egy év
      set('lepes_nap',all);
      {const o=this._tot();o[MODE]=(o[MODE]||0)+d;set('lepes_ossz',o)}               // összesített, nem törlődik
      if(this._key){const kk=get('lepes_kulcs',{});kk[this._key]=(kk[this._key]||0)+d;set('lepes_kulcs',kk)}
      ui();dispatchEvent(new CustomEvent('lepes'))},
    // összesített méterek módonként; az első használatkor a napi naplóból töltjük fel
    _tot(){let o=get('lepes_ossz',null);if(!o){o={turaterv:0,nyomozas:0};for(const v of Object.values(get('lepes_nap',{})))for(const [k,m] of Object.entries(v.src||{}))o[k]=(o[k]||0)+m;set('lepes_ossz',o)}return o},
    totals(){const o=this._tot(),t=this.fromMeters(o.turaterv||0),n=this.fromMeters(o.nyomozas||0);return{turaterv:t,nyomozas:n,all:t+n}},
    // jelvények: 10 ezer, 25 ezer, 50 ezer, 100 ezer, 250 ezer, 500 ezer, 1 millió; utána milliónként 10 millióig, onnan 2 milliónként
    badgeSteps(upTo){const L=[1e4,2.5e4,5e4,1e5,2.5e5,5e5,1e6];for(let x=2e6;x<=1e7;x+=1e6)L.push(x);let x=1.2e7;while(x<=Math.max(upTo*1.0,1.2e7)+2e6){L.push(x);x+=2e6}return L},
    badgeIcon(n){return n<1e5?'👟':n<1e6?'🥾':n<1e7?'🏔️':'🌍'},
    badgeName(n){return n>=1e6?(n/1e6).toLocaleString('hu-HU')+' millió lépés':n.toLocaleString('hu-HU')+' lépés'},
    badges(){const s=this.totals().all,L=this.badgeSteps(s);return{steps:s,earned:L.filter(x=>x<=s),next:L.find(x=>x>s)}},
    exportJSON(){return JSON.stringify({app:'turaterv-nyomozas',stride:cfg().stride,napok:Object.fromEntries(Object.entries(get('lepes_nap',{})).map(([d,v])=>[d,{meter:Math.round(v.m),lepes:this.fromMeters(v.m)}]))},null,1)}
  };
  window.Steps=Steps;

  /* ---------- sötét / világos mód (Világesemények színei) ---------- */
  const mq=matchMedia('(prefers-color-scheme: light)');
  const AppTheme={
    get(){try{let t=localStorage.getItem('app_theme')||'auto';if(t==='psy'){localStorage.setItem('app_theme','dark');t='dark'}localStorage.removeItem('map_psy');return t}catch(e){return'auto'}},
    isDark(){const t=this.get();return t==='dark'||(t==='auto'&&!mq.matches)},
    // akadálymentességi kapcsolók (a világos/sötét témától függetlenek): színtévesztő mód és nagy betűk
    flag(k){try{return localStorage.getItem('map_'+k)==='1'}catch(e){return false}},
    setFlag(k,v){try{v?localStorage.setItem('map_'+k,'1'):localStorage.removeItem('map_'+k)}catch(e){}if(k==='big')this.apply();dispatchEvent(new CustomEvent('apptheme'))},
    isPsy(){return false},isCvd(){return true}, // a színtévesztők számára is jól megkülönböztethető színek az egyetlen színkészlet (nem kapcsolható)
    isBig(){return this.flag('big')},
    mapDark(){return this.isDark()},
    set(t){try{t==='auto'?localStorage.removeItem('app_theme'):localStorage.setItem('app_theme',t)}catch(e){}this.apply();dispatchEvent(new CustomEvent('apptheme'))},
    apply(){const t=this.get(),r=document.documentElement;if(t==='auto')delete r.dataset.theme;else r.dataset.theme=t;if(this.isBig())r.dataset.big='1';else delete r.dataset.big;
      const c=this.isDark()?'#111923':'#F5F2EA';document.querySelectorAll('meta[name=theme-color]').forEach(m=>{if(t==='auto'){m.content=m.media.includes('dark')?'#111923':'#F5F2EA'}else m.content=c});
      const b=document.getElementById('themeBtn');if(b){const I={auto:'<circle cx="12" cy="12" r="8" fill="none" stroke="currentColor" stroke-width="2"/><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor"/>',
          light:'<circle cx="12" cy="12" r="4.2" fill="currentColor"/><g stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M5.3 18.7l1.6-1.6M17.1 6.9l1.6-1.6"/></g>',
          dark:'<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z" fill="currentColor"/>'};
        const L={auto:'Automatikus (rendszer szerint)',light:'Világos',dark:'Sötét'}[t];b.innerHTML=`<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" style="display:block;margin:auto">${I[t]}</svg>`;b.title='Megjelenés: '+L;b.setAttribute('aria-label','Megjelenés: '+L)}}
  };
  window.AppTheme=AppTheme;
  /* Kaleidoszkóp-térkép: pasztell, de szokatlan színek (púderkék föld, sárgászöld víz, piszkos narancs növényzet, bordó épületek, lila és korall utak).
     A Protomaps „light” ízére épül, így a feliratok sötétek maradnak világos udvarral. */
  /* Színtévesztő mód. A színeket Machado–Oliveira–Fernandes (2009) szimulációval mértük vörösvak, zöldvak és kékvak látásra
     (CIEDE2000 színkülönbség): a turistajelzés-színek és a fő térképelemek párjai vörös- és zöldvaknak is legalább ~10 ΔE-re maradnak.
     A jelzésszínek közel maradnak a festett jelzéshez (piros ≈ narancsos piros, zöld ≈ mély zöld), és a vonalon a jelzés betűje is ott van. */
  window.CVD={trail:{blue:'#1f5fd6',red:'#D9481F',yellow:'#FFD60A',green:'#0B6E4F'},trailDark:{blue:'#4F8DFF',red:'#E8431E',yellow:'#FFE55C',green:'#3DA88A'},stop:'#E69F00',pick:'#A3122A'};
  /* Nagy betűk: a felületen a CSS --fs változója nagyít (lásd :root[data-big]), a térképen a feliratok méretét szorozzuk */
  window.bigText=(layers,f=1.25)=>{const sc=v=>{if(typeof v==='number')return Math.round(v*f*10)/10;if(!Array.isArray(v))return v;
      if(v[0]==='interpolate'){const o=v.slice(0,3);for(let i=3;i<v.length;i+=2)o.push(v[i],sc(v[i+1]));return o}
      if(v[0]==='step'){const o=[v[0],v[1],sc(v[2])];for(let i=3;i<v.length;i+=2)o.push(v[i],sc(v[i+1]));return o}return v};
    return layers.map(l=>{if(l.type!=='symbol'||!l.layout||l.layout['text-size']==null)return l;const n=Object.assign({},l,{layout:Object.assign({},l.layout)});n.layout['text-size']=sc(l.layout['text-size']);return n})};
  window.cvdFlavor=(base,dark)=>{const f=Object.assign({},base);
    if(dark)Object.assign(f,{wood_a:'#21423E',wood_b:'#28504A',park_a:'#234640',park_b:'#2A524B',scrub_a:'#1F3B38',scrub_b:'#254641',water:'#1C4A73',buildings:'#3A4656',
      landcover:Object.assign({},base.landcover,{forest:'rgba(33,66,62,1)',grassland:'rgba(30,52,50,1)',scrub:'rgba(31,59,56,1)',urban_area:'rgba(44,48,62,1)'})});
    else Object.assign(f,{background:'#EFE9D6',earth:'#EFE9D6',wood_a:'#7FAA94',wood_b:'#6E9F86',park_a:'#A3C2AC',park_b:'#94B89E',scrub_a:'#B3CDBA',scrub_b:'#A3C2AC',
      water:'#4F8FC0',buildings:'#8C7A62',industrial:'#C9C1B3',pedestrian:'#E2DACB',
      landcover:Object.assign({},base.landcover,{forest:'rgba(110,159,134,1)',grassland:'rgba(179,205,186,1)',farmland:'rgba(236,228,200,1)',scrub:'rgba(163,194,172,1)',urban_area:'rgba(205,191,201,1)',barren:'rgba(228,220,200,1)'})});
    return f};
  /* ---------- induló képernyő és várakozó réteg ---------- */
  const PROTO=true; // prototípus: a technikai részletek is látszanak a várakozó rétegen
  const HIKER="<svg class=\"anim\" viewBox=\"0 0 240 140\" aria-hidden=\"true\"><g class=\"hk-hills\" fill=\"var(--t-line,#262C33)\" opacity=\".7\"><g><path d=\"M0 118 L0 96 Q30 70 60 92 T120 88 T180 80 T240 96 L240 118Z\"/></g><g transform=\"translate(240 0)\"><path d=\"M0 118 L0 96 Q30 70 60 92 T120 88 T180 80 T240 96 L240 118Z\"/></g></g><g fill=\"var(--t-panel2,#171B1F)\"><circle cx=\"40\" cy=\"40\" r=\"0\"/></g><line x1=\"0\" y1=\"118\" x2=\"240\" y2=\"118\" stroke=\"var(--t-muted,#7D8895)\" stroke-width=\"2\" stroke-linecap=\"round\"/><g fill=\"var(--t-muted,#7D8895)\"><ellipse class=\"hk-fp\" cx=\"114\" cy=\"117\" rx=\"5\" ry=\"2.2\" style=\"animation-delay:-0.0s\"/><ellipse class=\"hk-fp\" cx=\"122\" cy=\"120\" rx=\"5\" ry=\"2.2\" style=\"animation-delay:-0.5s\"/><ellipse class=\"hk-fp\" cx=\"114\" cy=\"117\" rx=\"5\" ry=\"2.2\" style=\"animation-delay:-1.0s\"/><ellipse class=\"hk-fp\" cx=\"122\" cy=\"120\" rx=\"5\" ry=\"2.2\" style=\"animation-delay:-1.5s\"/><ellipse class=\"hk-fp\" cx=\"114\" cy=\"117\" rx=\"5\" ry=\"2.2\" style=\"animation-delay:-2.0s\"/><ellipse class=\"hk-fp\" cx=\"122\" cy=\"120\" rx=\"5\" ry=\"2.2\" style=\"animation-delay:-2.5s\"/><ellipse class=\"hk-fp\" cx=\"114\" cy=\"117\" rx=\"5\" ry=\"2.2\" style=\"animation-delay:-3.0s\"/><ellipse class=\"hk-fp\" cx=\"122\" cy=\"120\" rx=\"5\" ry=\"2.2\" style=\"animation-delay:-3.5s\"/></g><g class=\"hk-body\" stroke=\"currentColor\" stroke-width=\"5\" stroke-linecap=\"round\" fill=\"none\"><line class=\"hk-leg b\" x1=\"120\" y1=\"88\" x2=\"120\" y2=\"116\" opacity=\".55\"/><line class=\"hk-arm b\" x1=\"121\" y1=\"65\" x2=\"121\" y2=\"84\" opacity=\".55\"/><rect x=\"104\" y=\"60\" width=\"13\" height=\"24\" rx=\"4\" fill=\"var(--t-acc,#3DDCFF)\" stroke=\"none\"/><line x1=\"121\" y1=\"62\" x2=\"120\" y2=\"88\"/><line class=\"hk-leg\" x1=\"120\" y1=\"88\" x2=\"120\" y2=\"116\"/><g class=\"hk-arm\"><line x1=\"121\" y1=\"65\" x2=\"121\" y2=\"84\"/><line x1=\"121\" y1=\"84\" x2=\"121\" y2=\"118\" stroke-width=\"2.4\" stroke=\"var(--t-acc,#3DDCFF)\"/></g><circle cx=\"123\" cy=\"51\" r=\"7.5\" fill=\"currentColor\" stroke=\"none\"/><path d=\"M113 47.5 h20 M117 47 q0 -8 6 -8 q6 0 6 8z\" stroke-width=\"2.6\" fill=\"var(--t-acc,#3DDCFF)\" stroke=\"var(--t-acc,#3DDCFF)\"/></g></svg>", HARE="<svg class=\"anim\" viewBox=\"0 0 240 140\" aria-hidden=\"true\"><g class=\"hrb-far\" fill=\"var(--t-line,#262C33)\" opacity=\".55\"><g transform=\"translate(0 0)\"><path d=\"M0 118 L0 104 Q30 92 60 102 T120 104 L120 118Z\"/></g><g transform=\"translate(120 0)\"><path d=\"M0 118 L0 104 Q30 92 60 102 T120 104 L120 118Z\"/></g><g transform=\"translate(240 0)\"><path d=\"M0 118 L0 104 Q30 92 60 102 T120 104 L120 118Z\"/></g></g><ellipse cx=\"120\" cy=\"122\" rx=\"122\" ry=\"10\" fill=\"#4f8a4b\" opacity=\".45\"/><line x1=\"0\" y1=\"118\" x2=\"240\" y2=\"118\" stroke=\"#4f8a4b\" stroke-width=\"2\" stroke-linecap=\"round\"/><g class=\"hrb-near\"><g><g stroke=\"#4f8a4b\" stroke-width=\"2\" fill=\"none\" stroke-linecap=\"round\"><path class=\"hr-grass\" d=\"M18 118 q2 -10 0 -16 M22 118 q1 -8 4 -13 M14 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.2s\"/><path class=\"hr-grass\" d=\"M62 118 q2 -10 0 -16 M66 118 q1 -8 4 -13 M58 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.8s\"/><path class=\"hr-grass\" d=\"M104 118 q2 -10 0 -16 M108 118 q1 -8 4 -13 M100 118 q-1 -7 -4 -11\" style=\"animation-delay:-0.6s\"/><path class=\"hr-grass\" d=\"M150 118 q2 -10 0 -16 M154 118 q1 -8 4 -13 M146 118 q-1 -7 -4 -11\" style=\"animation-delay:-0.9s\"/><path class=\"hr-grass\" d=\"M196 118 q2 -10 0 -16 M200 118 q1 -8 4 -13 M192 118 q-1 -7 -4 -11\" style=\"animation-delay:-0s\"/><path class=\"hr-grass\" d=\"M226 118 q2 -10 0 -16 M230 118 q1 -8 4 -13 M222 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.4s\"/></g><path d=\"M8 118 V111\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"8\" cy=\"109\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"8\" cy=\"109\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M30 118 V108\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"30\" cy=\"106\" r=\"2.7\" fill=\"#ffffff\"/><circle cx=\"30\" cy=\"106\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M46 118 V112\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"46\" cy=\"110\" r=\"2.7\" fill=\"#c79be0\"/><circle cx=\"46\" cy=\"110\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M84 118 V110\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"84\" cy=\"108\" r=\"2.7\" fill=\"#ffffff\"/><circle cx=\"84\" cy=\"108\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M96 118 V113\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"96\" cy=\"111\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"96\" cy=\"111\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M128 118 V107\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"128\" cy=\"105\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"128\" cy=\"105\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M140 118 V112\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"140\" cy=\"110\" r=\"2.7\" fill=\"#ffffff\"/><circle cx=\"140\" cy=\"110\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M172 118 V109\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"172\" cy=\"107\" r=\"2.7\" fill=\"#c79be0\"/><circle cx=\"172\" cy=\"107\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M184 118 V113\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"184\" cy=\"111\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"184\" cy=\"111\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M214 118 V108\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"214\" cy=\"106\" r=\"2.7\" fill=\"#ffffff\"/><circle cx=\"214\" cy=\"106\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M234 118 V112\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"234\" cy=\"110\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"234\" cy=\"110\" r=\"1\" fill=\"#e0a12a\"/></g><g transform=\"translate(240 0)\"><g stroke=\"#4f8a4b\" stroke-width=\"2\" fill=\"none\" stroke-linecap=\"round\"><path class=\"hr-grass\" d=\"M18 118 q2 -10 0 -16 M22 118 q1 -8 4 -13 M14 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.2s\"/><path class=\"hr-grass\" d=\"M62 118 q2 -10 0 -16 M66 118 q1 -8 4 -13 M58 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.8s\"/><path class=\"hr-grass\" d=\"M104 118 q2 -10 0 -16 M108 118 q1 -8 4 -13 M100 118 q-1 -7 -4 -11\" style=\"animation-delay:-0.6s\"/><path class=\"hr-grass\" d=\"M150 118 q2 -10 0 -16 M154 118 q1 -8 4 -13 M146 118 q-1 -7 -4 -11\" style=\"animation-delay:-0.9s\"/><path class=\"hr-grass\" d=\"M196 118 q2 -10 0 -16 M200 118 q1 -8 4 -13 M192 118 q-1 -7 -4 -11\" style=\"animation-delay:-0s\"/><path class=\"hr-grass\" d=\"M226 118 q2 -10 0 -16 M230 118 q1 -8 4 -13 M222 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.4s\"/></g><path d=\"M8 118 V111\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"8\" cy=\"109\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"8\" cy=\"109\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M30 118 V108\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"30\" cy=\"106\" r=\"2.7\" fill=\"#ffffff\"/><circle cx=\"30\" cy=\"106\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M46 118 V112\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"46\" cy=\"110\" r=\"2.7\" fill=\"#c79be0\"/><circle cx=\"46\" cy=\"110\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M84 118 V110\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"84\" cy=\"108\" r=\"2.7\" fill=\"#ffffff\"/><circle cx=\"84\" cy=\"108\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M96 118 V113\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"96\" cy=\"111\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"96\" cy=\"111\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M128 118 V107\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"128\" cy=\"105\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"128\" cy=\"105\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M140 118 V112\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"140\" cy=\"110\" r=\"2.7\" fill=\"#ffffff\"/><circle cx=\"140\" cy=\"110\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M172 118 V109\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"172\" cy=\"107\" r=\"2.7\" fill=\"#c79be0\"/><circle cx=\"172\" cy=\"107\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M184 118 V113\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"184\" cy=\"111\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"184\" cy=\"111\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M214 118 V108\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"214\" cy=\"106\" r=\"2.7\" fill=\"#ffffff\"/><circle cx=\"214\" cy=\"106\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M234 118 V112\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"234\" cy=\"110\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"234\" cy=\"110\" r=\"1\" fill=\"#e0a12a\"/></g></g><g transform=\"translate(0 118)\"><g transform=\"translate(128 0)\"><g transform=\"scale(-1 1)\"><g class=\"hr-hop\"><ellipse cx=\"0\" cy=\"-12\" rx=\"15\" ry=\"9.5\" fill=\"#a5835a\"/><ellipse cx=\"-7\" cy=\"-4\" rx=\"8\" ry=\"3.4\" fill=\"#8d6d47\"/><circle cx=\"-15\" cy=\"-14\" r=\"3.6\" fill=\"#f4efe6\"/><circle cx=\"12\" cy=\"-19\" r=\"6.5\" fill=\"#a5835a\"/><ellipse class=\"hr-ear\" cx=\"11\" cy=\"-31\" rx=\"2.6\" ry=\"9\" fill=\"#a5835a\"/><ellipse class=\"hr-ear\" cx=\"15\" cy=\"-30\" rx=\"2.6\" ry=\"9\" fill=\"#8d6d47\" style=\"animation-delay:-.3s\"/><circle cx=\"15\" cy=\"-20\" r=\"1.3\" fill=\"#1c1a16\"/><circle cx=\"18.3\" cy=\"-17.6\" r=\"1.1\" fill=\"#d98c8c\"/><ellipse cx=\"9\" cy=\"-4\" rx=\"3\" ry=\"2\" fill=\"#8d6d47\"/></g></g></g></g></svg>";
  const DEER="<svg class=\"anim\" viewBox=\"0 0 240 140\" aria-hidden=\"true\"><g class=\"drb-far\" fill=\"var(--t-line,#262C33)\" opacity=\".55\"><g transform=\"translate(0 0)\"><path d=\"M0 118 L0 104 Q30 92 60 102 T120 104 L120 118Z\"/></g><g transform=\"translate(120 0)\"><path d=\"M0 118 L0 104 Q30 92 60 102 T120 104 L120 118Z\"/></g><g transform=\"translate(240 0)\"><path d=\"M0 118 L0 104 Q30 92 60 102 T120 104 L120 118Z\"/></g></g><ellipse cx=\"120\" cy=\"122\" rx=\"122\" ry=\"10\" fill=\"#4f8a4b\" opacity=\".45\"/><line x1=\"0\" y1=\"118\" x2=\"240\" y2=\"118\" stroke=\"#4f8a4b\" stroke-width=\"2\" stroke-linecap=\"round\"/><g class=\"drb-near\"><g><g stroke=\"#4f8a4b\" stroke-width=\"2\" fill=\"none\" stroke-linecap=\"round\"><path class=\"hr-grass\" d=\"M18 118 q2 -10 0 -16 M22 118 q1 -8 4 -13 M14 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.2s\"/><path class=\"hr-grass\" d=\"M70 118 q2 -10 0 -16 M74 118 q1 -8 4 -13 M66 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.8s\"/><path class=\"hr-grass\" d=\"M126 118 q2 -10 0 -16 M130 118 q1 -8 4 -13 M122 118 q-1 -7 -4 -11\" style=\"animation-delay:-0.6s\"/><path class=\"hr-grass\" d=\"M166 118 q2 -10 0 -16 M170 118 q1 -8 4 -13 M162 118 q-1 -7 -4 -11\" style=\"animation-delay:-0.9s\"/><path class=\"hr-grass\" d=\"M214 118 q2 -10 0 -16 M218 118 q1 -8 4 -13 M210 118 q-1 -7 -4 -11\" style=\"animation-delay:-0s\"/></g><circle cx=\"34\" cy=\"109\" r=\"2.6\" fill=\"#F2C14E\"/><circle cx=\"92\" cy=\"112\" r=\"2.6\" fill=\"#ffffff\"/><circle cx=\"148\" cy=\"107\" r=\"2.6\" fill=\"#F2C14E\"/><circle cx=\"190\" cy=\"111\" r=\"2.6\" fill=\"#ffffff\"/><circle cx=\"230\" cy=\"108\" r=\"2.6\" fill=\"#F2C14E\"/></g><g transform=\"translate(240 0)\"><g stroke=\"#4f8a4b\" stroke-width=\"2\" fill=\"none\" stroke-linecap=\"round\"><path class=\"hr-grass\" d=\"M18 118 q2 -10 0 -16 M22 118 q1 -8 4 -13 M14 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.2s\"/><path class=\"hr-grass\" d=\"M70 118 q2 -10 0 -16 M74 118 q1 -8 4 -13 M66 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.8s\"/><path class=\"hr-grass\" d=\"M126 118 q2 -10 0 -16 M130 118 q1 -8 4 -13 M122 118 q-1 -7 -4 -11\" style=\"animation-delay:-0.6s\"/><path class=\"hr-grass\" d=\"M166 118 q2 -10 0 -16 M170 118 q1 -8 4 -13 M162 118 q-1 -7 -4 -11\" style=\"animation-delay:-0.9s\"/><path class=\"hr-grass\" d=\"M214 118 q2 -10 0 -16 M218 118 q1 -8 4 -13 M210 118 q-1 -7 -4 -11\" style=\"animation-delay:-0s\"/></g><circle cx=\"34\" cy=\"109\" r=\"2.6\" fill=\"#F2C14E\"/><circle cx=\"92\" cy=\"112\" r=\"2.6\" fill=\"#ffffff\"/><circle cx=\"148\" cy=\"107\" r=\"2.6\" fill=\"#F2C14E\"/><circle cx=\"190\" cy=\"111\" r=\"2.6\" fill=\"#ffffff\"/><circle cx=\"230\" cy=\"108\" r=\"2.6\" fill=\"#F2C14E\"/></g></g><g transform=\"translate(0 118)\"><g transform=\"translate(100 0)\"><g class=\"dr-bob\"><g transform=\"translate(-11 -27)\"><line class=\"dr-l b\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"26\" stroke=\"#8a4b2a\" stroke-width=\"3.2\" stroke-linecap=\"round\"/></g><g transform=\"translate(12 -27)\"><line class=\"dr-l\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"26\" stroke=\"#8a4b2a\" stroke-width=\"3.2\" stroke-linecap=\"round\"/></g><ellipse cx=\"0\" cy=\"-31\" rx=\"19\" ry=\"9.5\" fill=\"#b0643a\"/><ellipse cx=\"-16.5\" cy=\"-31\" rx=\"4\" ry=\"6\" fill=\"#f3ece0\"/><g transform=\"translate(14 -33)\"><g class=\"dr-neck\" style=\"--down:112deg\"><rect x=\"-40\" y=\"-40\" width=\"80\" height=\"80\" fill=\"none\"/><circle cx=\"0\" cy=\"0\" r=\"6\" fill=\"#b0643a\"/><path d=\"M-5 2 L4 3 L13 -24 L5 -27 Z\" fill=\"#b0643a\"/><g class=\"dr-side\"><ellipse class=\"dr-ear\" cx=\"4\" cy=\"-31\" rx=\"2.4\" ry=\"5.2\" fill=\"#8a4b2a\" transform=\"rotate(-18 4 -31)\"/><path d=\"M6 -29 q-1 -6 0 -10 M6 -35 l-3 -2\" stroke=\"#6b4a2c\" stroke-width=\"1.6\" fill=\"none\" stroke-linecap=\"round\"/><ellipse cx=\"11\" cy=\"-27\" rx=\"7.5\" ry=\"5.2\" fill=\"#b0643a\" transform=\"rotate(20 11 -27)\"/><path d=\"M12 -30 L21 -24 L19 -21 L11 -23 Z\" fill=\"#b0643a\"/><circle cx=\"20.6\" cy=\"-22.6\" r=\"1.6\" fill=\"#1c1a16\"/><path d=\"M15 -21.5 q3 1.2 5 0\" stroke=\"#f3ece0\" stroke-width=\"1.4\" fill=\"none\"/><circle cx=\"11.5\" cy=\"-28.5\" r=\"1.25\" fill=\"#1c1a16\"/></g><g class=\"dr-front\"><ellipse cx=\"4.5\" cy=\"-33\" rx=\"2.6\" ry=\"5.5\" fill=\"#8a4b2a\" transform=\"rotate(-38 4.5 -33)\"/><ellipse cx=\"17.5\" cy=\"-33\" rx=\"2.6\" ry=\"5.5\" fill=\"#8a4b2a\" transform=\"rotate(38 17.5 -33)\"/><path d=\"M8.5 -33 q-1 -6 -1 -10 M8 -38 l-3 -2 M13.5 -33 q1 -6 1 -10 M14 -38 l3 -2\" stroke=\"#6b4a2c\" stroke-width=\"1.6\" fill=\"none\" stroke-linecap=\"round\"/><path d=\"M11 -35 C17 -35 18 -28 15 -21 C13.5 -18 8.5 -18 7 -21 C4 -28 5 -35 11 -35 Z\" fill=\"#b0643a\"/><ellipse cx=\"11\" cy=\"-20.6\" rx=\"3.6\" ry=\"2.6\" fill=\"#f3ece0\"/><ellipse cx=\"11\" cy=\"-21.6\" rx=\"2.3\" ry=\"1.6\" fill=\"#1c1a16\"/><circle cx=\"8.4\" cy=\"-28.5\" r=\"1.3\" fill=\"#1c1a16\"/><circle cx=\"13.6\" cy=\"-28.5\" r=\"1.3\" fill=\"#1c1a16\"/></g></g></g><g transform=\"translate(-7 -27)\"><line class=\"dr-l\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"26\" stroke=\"#b0643a\" stroke-width=\"3.2\" stroke-linecap=\"round\"/></g><g transform=\"translate(16 -27)\"><line class=\"dr-l b\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"26\" stroke=\"#b0643a\" stroke-width=\"3.2\" stroke-linecap=\"round\"/></g></g></g></g></svg>";
  window.ANIM={HIKER,HARE,DEER};
  // induló képernyő: amint minden betöltődött (térképkönyvtár, betűk), elhalványul; legalább 0,6 mp-ig látszik, hogy ne villanjon
  (function(){const t0=performance.now();const hide=()=>{const sp=document.getElementById('splash');if(!sp||sp.classList.contains('out'))return;
      setTimeout(()=>{sp.classList.add('out');setTimeout(()=>sp.remove(),400)},Math.max(0,(+sp.dataset.min||600)-(performance.now()-t0)))};
    // data-hold: az oldal maga jelzi (splashdone esemény), ha kész a térkép is
    const hold=document.getElementById('splash')?.dataset.hold;if(hold)addEventListener('splashdone',hide);else if(document.readyState==='complete')hide();else addEventListener('load',hide);setTimeout(hide,hold?12000:10000)})();
  const Wait=(()=>{let depth=0,failed=false,el=null,okT=null;
    const q=s=>el.querySelector(s);
    function ensure(){if(el)return;el=document.createElement('div');el.id='waitOv';el.setAttribute('role','alertdialog');el.setAttribute('aria-live','polite');
      el.innerHTML='<div class="wcard"><div class="wanim"></div><h2 class="wtitle"></h2><div class="wstep"></div><div class="wtech"></div><div class="wbtns" hidden></div></div>';document.body.appendChild(el)}
    function hide(){if(!el)return;clearTimeout(okT);el.classList.remove('on');el.onclick=null;depth=0;failed=false}
    return{
      open(title,anim){ensure();clearTimeout(okT);el.onclick=null;
        if(depth===0||failed){failed=false;depth=0;{const k=anim||['hiker','hare','deer'][Math.floor(Math.random()*3)];q('.wanim').innerHTML=k==='hare'?HARE:k==='deer'?DEER:HIKER}q('.wbtns').hidden=true;q('.wtech').textContent='';q('.wstep').textContent='Egy pillanat…';q('.wtitle').textContent=title||'Dolgozunk rajta'}
        depth++;el.classList.add('on')},
      step(t){if(el&&!failed&&depth>0)q('.wstep').textContent=t},
      tech(t){if(el&&PROTO&&(depth>0||failed))q('.wtech').textContent=t},
      close(okText){if(!el)return;depth=Math.max(0,depth-1);if(depth>0||failed)return;
        if(okText){q('.wanim').innerHTML='<div class="wres ok">✓</div>';q('.wstep').textContent=okText;q('.wbtns').hidden=true;okT=setTimeout(hide,1800);el.onclick=hide}else hide()},
      fail(text,retry){ensure();failed=true;depth=0;clearTimeout(okT);el.classList.add('on');q('.wanim').innerHTML='<div class="wres bad">!</div>';q('.wstep').textContent=text;
        const b=q('.wbtns');b.hidden=false;b.innerHTML=(retry?'<button class="p" data-r>Újra</button>':'')+'<button data-c>Bezárás</button>';
        b.querySelector('[data-c]').onclick=hide;if(retry)b.querySelector('[data-r]').onclick=()=>{hide();retry()}},
      active(){return depth>0},hide};})();
  window.Wait=Wait;

  mq.addEventListener?.('change',()=>{if(AppTheme.get()==='auto'){AppTheme.apply();dispatchEvent(new CustomEvent('apptheme'))}});

  /* ---------- módválasztó sáv ---------- */
  // A sáv ragadós, és a kijelző tetején (iPhone állapotsor, Safari elmosott felső sávja) saját, átlátszatlan háttérrel indul
  const css=`#modeBar{display:flex;align-items:center;gap:6px;padding:calc(6px + env(safe-area-inset-top)) calc(10px + env(safe-area-inset-right)) 6px calc(10px + env(safe-area-inset-left));
  background:var(--t-panel);color:var(--t-text);border-bottom:1px solid var(--t-line);font:600 calc(14px*var(--fs,1)) Inter,system-ui,sans-serif;position:sticky;top:0;z-index:1001}
#modeBar .seg{display:flex;background:var(--t-panel2);border:1px solid var(--t-line);border-radius:10px;padding:3px;gap:3px}
#modeBar .seg a{color:var(--t-muted);text-decoration:none;padding:7px 11px;border-radius:8px;min-height:34px;display:flex;align-items:center;gap:6px;white-space:nowrap}
#modeBar .seg a.on{background:var(--t-acc);color:var(--t-accText)}
#modeBar .tb{background:var(--t-panel2);color:var(--t-text);border:1px solid var(--t-line);border-radius:9px;min-width:38px;min-height:38px;font:inherit;cursor:pointer;white-space:nowrap;padding:0 9px}
#modeBar .steps{margin-left:auto}
#modeBar .steps.live{border-color:var(--t-ok)}
#stepDlg{border:1px solid var(--t-line);border-radius:14px;background:var(--t-panel);color:var(--t-text);padding:18px;width:min(420px,92vw);font:calc(15px*var(--fs,1))/1.5 Inter,system-ui,sans-serif}
#stepDlg::backdrop{background:rgba(0,0,0,.55)}
#stepDlg button,#stepDlg input{min-height:42px;border-radius:10px;border:1px solid var(--t-line);background:var(--t-panel2);color:var(--t-text);font:600 calc(16px*var(--fs,1)) system-ui;padding:0 12px}
#stepDlg .mt{color:var(--t-muted)}
#stepDlg input.editIn,.editIn{border:2px dashed var(--t-acc)!important;background:var(--t-bg,var(--t-panel2))!important;text-align:center;font-size:calc(18px*var(--fs,1))!important}
#stepDlg input.editIn:focus,.editIn:focus{border-style:solid!important;outline:none}
#stepDlg .bars{display:flex;align-items:flex-end;gap:4px;height:90px;margin:10px 0}
#stepDlg .bars div{flex:1;background:var(--t-acc);border-radius:3px 3px 0 0;min-height:2px;position:relative}
#stepDlg .bars span{position:absolute;bottom:-18px;left:0;right:0;text-align:center;font-size:calc(11px*var(--fs,1));color:var(--t-muted)}
@media (max-width:370px){#modeBar .seg a{padding:7px 8px}}`;
  function mount(){
    const st=document.createElement('style');st.textContent=css;document.head.appendChild(st);
    const bar=document.createElement('div');bar.id='modeBar';
    bar.innerHTML=`<nav class="seg" aria-label="Mód"><a href="turaterv.html" class="${MODE==='turaterv'?'on':''}">🥾 Túraterv</a><a href="nyomozas.html" class="${MODE==='nyomozas'?'on':''}">🔍 Nyomozás</a></nav><button class="tb steps" id="stepChip" aria-label="Mai lépések">👣 0</button><button class="tb" id="themeBtn">◐</button>`;
    document.body.prepend(bar);
    const dlg=document.createElement('dialog');dlg.id='stepDlg';document.body.appendChild(dlg);
    bar.querySelector('#stepChip').onclick=()=>{renderDlg();dlg.showModal()};
    bar.querySelector('#themeBtn').onclick=()=>{const o=['auto','light','dark'];AppTheme.set(o[(o.indexOf(AppTheme.get())+1)%3])};
    AppTheme.apply();
    // a sáv magassága: az oldal saját ragadós fejléce/menüje alatta álljon meg
    const setH=()=>document.documentElement.style.setProperty('--mbH',bar.offsetHeight+'px');setH();
    if(window.ResizeObserver)new ResizeObserver(setH).observe(bar);else addEventListener('resize',setH);
    ui()}
  function renderDlg(){const dlg=document.getElementById('stepDlg'),all=get('lepes_nap',{}),days=[];
    for(let i=6;i>=0;i--){const d=new Date(Date.now()-i*864e5),k=d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');days.push([k,Steps.fromMeters(all[k]?.m||0),'VHKSCPS'[d.getDay()]])}
    const mx=Math.max(1,...days.map(d=>d[1])),t=Steps.day();
    dlg.innerHTML=`<h3 style="margin:0 0 4px">👣 Ma ${Steps.todaySteps().toLocaleString('hu-HU')} lépés</h3>
      <div style="color:var(--t-muted);font-size:calc(14px*var(--fs,1))">${(t.m/1000).toFixed(2).replace('.',',')} km gyalog · túrán ${Steps.fromMeters(t.src.turaterv||0).toLocaleString('hu-HU')}, nyomozáson ${Steps.fromMeters(t.src.nyomozas||0).toLocaleString('hu-HU')} lépés</div>
      <div class="bars">${days.map(d=>`<div style="height:${Math.round(d[1]/mx*100)}%" title="${d[0]}: ${d[1]}"><span>${d[2]}</span></div>`).join('')}</div>
      ${(()=>{const T=Steps.totals(),B=Steps.badges();return `<div style="margin-top:26px;font-size:calc(14px*var(--fs,1))">Összesen <b>${T.all.toLocaleString('hu-HU')}</b> lépés · túrákon ${T.turaterv.toLocaleString('hu-HU')} · nyomozáson ${T.nyomozas.toLocaleString('hu-HU')}</div>
      <div style="font-size:calc(14px*var(--fs,1));margin-top:4px">Jelvények: ${B.earned.length?B.earned.slice(-5).map(x=>`<span title="${Steps.badgeName(x)}">${Steps.badgeIcon(x)}</span>`).join(' ')+` (${B.earned.length})`:'még nincs'}${B.next?` · következő: ${Steps.badgeName(B.next)}`:''}</div>`})()}
      <p style="color:var(--t-muted);font-size:calc(13px*var(--fs,1));margin-top:10px">Csak akkor számol, amikor egy nyomozós játék vagy egy túra Indulása fut, és gyaloglási sebességnél (járművön nem). GPS-ből becsüljük, a pontos számot a telefon lépésszámlálója adja.</p>
      <label for="strideIn" style="display:block;font-size:calc(14px*var(--fs,1));margin:8px 0 4px;font-weight:600">✎ Lépéshossz (méter) – átírható</label>
      <div style="display:flex;gap:8px"><input id="strideIn" class="editIn" type="number" inputmode="decimal" step="0.01" min="0.4" max="1.2" value="${Steps.stride()}" style="width:120px"><button id="strideOk">Mentés</button></div>
      <p style="color:var(--t-muted);font-size:calc(12px*var(--fs,1));margin:4px 0 0">Ökölszabály: testmagasság × 0,415 (pl. 180 cm → 0,75 m).</p>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:14px"><button id="stepExp">Exportálás (JSON)</button><button id="stepClose" autofocus style="margin-left:auto">Bezárás</button></div>`;
    dlg.querySelector('#strideOk').onclick=()=>{Steps.setStride(dlg.querySelector('#strideIn').value);renderDlg()};
    dlg.querySelector('#stepClose').onclick=()=>dlg.close();
    dlg.querySelector('#stepExp').onclick=async()=>{const txt=Steps.exportJSON(),f=new File([txt],'lepesek.json',{type:'application/json'});
      try{if(navigator.canShare?.({files:[f]})){await navigator.share({files:[f],title:'Lépések'});return}}catch(e){}
      const a=document.createElement('a');a.href=URL.createObjectURL(f);a.download='lepesek.json';a.click()}}
  function ui(){const c=document.getElementById('stepChip');if(!c)return;c.textContent='👣 '+Steps.todaySteps().toLocaleString('hu-HU');c.classList.toggle('live',Steps.active())}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',mount);else mount();
  setInterval(ui,15000);

  /* ---------- service worker ---------- */
  if('serviceWorker' in navigator&&location.protocol!=='file:')navigator.serviceWorker.register('sw.js').catch(()=>{});
})();

/* ===== Telepítés előtt: a Séta telefonon, főképernyőre tett appként működik jól =====
   - Asztali gépen: tájékoztatás és QR-kód a seta.olupan.com címmel (utána a gépen is kipróbálható).
   - Telefonon böngészőben: böngészőtől függő lépések a főképernyőre tételhez. Az országcsomag (térkép)
     csak a főképernyőre tett appban tölthető le: iPhone-on az app külön tárhelyet használ, mint a Safari,
     így a böngészőben letöltött csomag ott nem lenne meg, csak a helyet foglalná. */
(function(){
  const mm=q=>{try{return matchMedia(q).matches}catch(e){return false}};
  const standalone=()=>mm('(display-mode: standalone)')||navigator.standalone===true;
  const desk=()=>mm('(min-width:900px) and (hover:hover)');
  const ua=navigator.userAgent,IOS=/iPad|iPhone|iPod/.test(ua)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1),AND=/Android/.test(ua);
  let inst=null;addEventListener('beforeinstallprompt',e=>{e.preventDefault();inst=e;if(document.getElementById('gate'))show(true)});
  addEventListener('appinstalled',()=>{inst=null;hide()});
  const SH='<svg viewBox="0 0 24 24" width="20" height="20" style="vertical-align:-4px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round"><path d="M12 3v12M8 7l4-4 4 4"/><path d="M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7"/></svg>';
  const B=t=>`<b>${t}</b>`;
  function how(){
    if(/FBAN|FBAV|Instagram|Messenger|Line\/|GSA\/|TikTok|; wv\)/.test(ua))return[`Most egy alkalmazáson belüli böngészőben vagy (pl. Instagram). Nyisd meg az oldalt ${IOS?'Safariban':'Chrome-ban'}: koppints a ${B('⋯')} menüre, majd ${B(IOS?'Megnyitás külső böngészőben':'Megnyitás böngészőben')}.`,'Ott tudod a főképernyőre tenni.'];
    if(IOS)return /CriOS|FxiOS|EdgiOS/.test(ua)?[`Koppints a címsorban a ${B('Megosztás')} ${SH} ikonra.`,`Válaszd: ${B('Hozzáadás a Főképernyőhöz')}.`,`Indítsd el a Séta ikonjáról.`]
      :[`Koppints alul a ${B('Megosztás')} ${SH} gombra.`,`Görgess le, és válaszd: ${B('Főképernyőhöz adás')}.`,`Koppints a ${B('Hozzáadás')} gombra, majd indítsd el a Séta ikonjáról.`];
    if(inst)return['Egy koppintással telepítheted:'];
    if(AND)return /Firefox/.test(ua)?[`Menü (⋮) → ${B('Telepítés')}.`,'Indítsd el a Séta ikonjáról.']:/SamsungBrowser/.test(ua)?[`Menü (☰) → ${B('Oldal hozzáadása')} → ${B('Kezdőképernyő')}.`,'Indítsd el a Séta ikonjáról.']
      :[`Koppints a böngésző menüjére (⋮).`,`Válaszd: ${B('Alkalmazás telepítése')} vagy ${B('Hozzáadás a kezdőképernyőhöz')}.`,'Indítsd el a Séta ikonjáról.'];
    return['A böngésző menüjében keresd a telepítés vagy a kezdőképernyőhöz adás lehetőségét.']}
  function css(){if(document.getElementById('gateCss'))return;const s=document.createElement('style');s.id='gateCss';s.textContent=`
#gate{position:fixed;inset:0;z-index:9000;background:rgba(10,14,20,.72);-webkit-backdrop-filter:blur(8px);backdrop-filter:blur(8px);display:flex;align-items:center;justify-content:center;padding:20px;padding-bottom:calc(20px + env(safe-area-inset-bottom))}
#gate .gc{width:100%;max-width:460px;max-height:100%;overflow:auto;background:#1B2733;color:#F1EDE4;border:1px solid rgba(241,237,228,.14);border-radius:24px;padding:24px 22px;box-shadow:0 20px 60px rgba(0,0,0,.5);font:16px/1.45 Inter,system-ui,sans-serif}
#gate h2{margin:6px 0 8px;font:800 24px/1.2 Outfit,Inter,system-ui}#gate p{margin:0 0 12px;color:#C9D1D6}
#gate ol{margin:6px 0 14px;padding-left:22px}#gate li{margin:6px 0}
#gate .gi{width:64px;height:64px;border-radius:15px;display:block}
#gate .qr{width:190px;height:190px;background:#fff;border-radius:14px;padding:8px;margin:10px auto 14px}#gate .qr svg{width:100%;height:100%;display:block}
#gate .gb{display:flex;gap:10px;flex-wrap:wrap;margin-top:6px}#gate button{min-height:48px;padding:0 18px;border-radius:14px;border:1px solid rgba(241,237,228,.18);background:#223140;color:#F1EDE4;font:600 16px Inter,system-ui;cursor:pointer}
#gate button.p{background:#00D285;border-color:#00D285;color:#04271B}#gate .lnk{background:none;border:0;color:#AAB6BE;text-decoration:underline;padding:0 4px;min-height:40px}
#gate small{display:block;color:#AAB6BE;font-size:13.5px}`;document.head.appendChild(s)}
  async function qr(el){try{if(!window.qrcode)await new Promise((ok,no)=>{const s=document.createElement('script');s.src='lib/qrcode.js';s.onload=ok;s.onerror=no;document.head.appendChild(s)});
    const q=qrcode(0,'M');q.addData('https://seta.olupan.com/','Byte');q.make();el.innerHTML=q.createSvgTag({cellSize:4,margin:2,scalable:true})}catch(e){el.textContent='seta.olupan.com'}}
  function hide(){document.getElementById('gate')?.remove()}
  function show(force){if(standalone())return;css();hide();const d=document.createElement('div');d.id='gate';d.setAttribute('role','dialog');d.setAttribute('aria-modal','true');
    if(desk()){d.setAttribute('aria-label','A Séta telefonra készült');
      d.innerHTML=`<div class="gc" style="text-align:center"><img class="gi" src="icons/favicon.svg" alt="" style="margin:0 auto"><h2>A Séta telefonra készült</h2>
        <p>Olvasd be a kódot a telefonoddal, nyisd meg, és tedd a főképernyőre. Így appként indul, és a letöltött térképpel net nélkül is vezet.</p><div class="qr" id="gateQr"></div>
        <p style="font:700 18px Inter,system-ui;color:#00D285;margin:0 0 14px">seta.olupan.com</p>
        <div class="gb" style="justify-content:center"><button type="button" class="p" id="gateOk">Kipróbálom a gépen</button></div>
        <small style="margin-top:12px">A gép és a telefon adatai nem szinkronizálódnak.</small></div>`;
      document.body.appendChild(d);qr(d.querySelector('#gateQr'));d.querySelector('#gateOk').onclick=()=>{try{localStorage.setItem('gate_desk','1')}catch(e){}hide()};return}
    const st=how();d.setAttribute('aria-label','Tedd a főképernyőre');
    d.innerHTML=`<div class="gc"><img class="gi" src="icons/favicon.svg" alt=""><h2>Tedd a főképernyőre</h2>
      <p>A Séta főképernyőről indítva működik appként: teljes képernyőn, és a letöltött térképpel net nélkül is.</p>
      <ol>${st.map(x=>`<li>${x}</li>`).join('')}</ol>${inst?'<div class="gb"><button type="button" class="p" id="gateInst">Telepítés</button></div>':''}
      <small>A térképet az appban töltjük le, miután a főképernyőről elindítottad. ${IOS?'iPhone-on a főképernyőre tett app külön tárhelyet használ, mint a böngésző, ezért az itt letöltött térkép ott nem lenne meg.':'Így biztosan ott lesz, ahol használod.'}</small>
      <div class="gb" style="justify-content:flex-end;margin-top:10px"><button type="button" class="lnk" id="gateLook">Most csak körülnézek</button></div></div>`;
    document.body.appendChild(d);d.querySelector('#gateInst')&&(d.querySelector('#gateInst').onclick=async()=>{try{inst.prompt();await inst.userChoice}catch(e){}inst=null;hide()});
    d.querySelector('#gateLook').onclick=()=>{try{sessionStorage.setItem('gate_look','1')}catch(e){}hide()}}
  // térképcsomag letölthető-e itt: főképernyős appban, vagy asztali gépen
  window.Gate={standalone,desk,canPack:()=>standalone()||desk(),show:()=>show(true),
    packBlocked(){if(this.canPack())return false;show(true);return true}};
  function auto(){if(standalone())return;if(desk()){if(localStorage.getItem('gate_desk')!=='1')show()}else{let look=false;try{look=sessionStorage.getItem('gate_look')==='1'}catch(e){}if(!look)show()}}
  const go=()=>setTimeout(auto,1200);if(document.readyState==='complete')go();else addEventListener('load',go);
})();
