/* Közös rész a Túraterv és a Nyomozós séta között:
   - módválasztó sáv (Túraterv ⇄ Nyomozás) a lap tetején, mai lépésszámmal
   - lépésszámláló GPS-ből (megtett táv / lépéshossz), napi összesítő, mindkét mód ugyanabba gyűjt
   - service worker regisztráció (közös offline gyorsítótár)
   Minden adat csak ezen az eszközön, localStorage-ban van. */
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
    get(){try{return localStorage.getItem('app_theme')||'auto'}catch(e){return'auto'}},
    isDark(){const t=this.get();return t==='dark'||t==='psy'||(t==='auto'&&!mq.matches)},
    // Kaleidoszkóp: sötét felület (gombok, kártyák, ablakok), de pasztell, meglepő színű térkép
    isPsy(){return this.get()==='psy'},
    mapDark(){return this.isDark()&&!this.isPsy()},
    set(t){try{t==='auto'?localStorage.removeItem('app_theme'):localStorage.setItem('app_theme',t)}catch(e){}this.apply();dispatchEvent(new CustomEvent('apptheme'))},
    apply(){const t=this.get(),r=document.documentElement;if(t==='auto')delete r.dataset.theme;else r.dataset.theme=t==='psy'?'dark':t;if(t==='psy')r.dataset.psy='1';else delete r.dataset.psy;
      const c=this.isDark()?'#111923':'#F5F2EA';document.querySelectorAll('meta[name=theme-color]').forEach(m=>{if(t==='auto'){m.content=m.media.includes('dark')?'#111923':'#F5F2EA'}else m.content=c});
      const b=document.getElementById('themeBtn');if(b){const I={auto:'<circle cx="12" cy="12" r="8" fill="none" stroke="currentColor" stroke-width="2"/><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor"/>',
          light:'<circle cx="12" cy="12" r="4.2" fill="currentColor"/><g stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M5.3 18.7l1.6-1.6M17.1 6.9l1.6-1.6"/></g>',
          dark:'<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z" fill="currentColor"/>',
          psy:'<g fill="none" stroke-width="2"><circle cx="12" cy="7.2" r="4.2" stroke="#F4A6C8"/><circle cx="7.8" cy="14.6" r="4.2" stroke="#D9E87A"/><circle cx="16.2" cy="14.6" r="4.2" stroke="#9FD8F0"/></g>'};
        const L={auto:'Automatikus (rendszer szerint)',light:'Világos',dark:'Sötét',psy:'Kaleidoszkóp'}[t];b.innerHTML=`<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" style="display:block;margin:auto">${I[t]}</svg>`;b.title='Megjelenés: '+L;b.setAttribute('aria-label','Megjelenés: '+L)}}
  };
  window.AppTheme=AppTheme;
  /* Kaleidoszkóp-térkép: pasztell, de szokatlan színek (púderkék föld, sárgászöld víz, piszkos narancs növényzet, bordó épületek, lila és korall utak).
     A Protomaps „light” ízére épül, így a feliratok sötétek maradnak világos udvarral. */
  window.psyFlavor=base=>{const f=Object.assign({},base);
    Object.assign(f,{background:'#CFE3F2',earth:'#D6E8F5',wood_a:'#D9A066',wood_b:'#C98F55',park_a:'#E0AE78',park_b:'#D49E66',scrub_a:'#E6BC8C',scrub_b:'#DBAE7C',
      water:'#D2E070',buildings:'#9A4A60',industrial:'#C9B6EA',school:'#F5E29C',hospital:'#A9DFD0',pedestrian:'#F3CFE0',sand:'#F6E7A6',beach:'#F6E7A6',zoo:'#BFE3C3',glacier:'#F2FAFD',
      minor_casing:'#9B7FB3',minor_service_casing:'#AD95C2',link_casing:'#9B7FB3',other:'#FFF8EE',minor_service:'#FFF8EE',minor_a:'#FFF3E2',minor_b:'#FFF3E2',link:'#FFF3E2',
      major:'#F6A988',major_casing_early:'#B8604A',major_casing_late:'#B8604A',highway:'#8E74D8',highway_casing_early:'#4E3A8E',highway_casing_late:'#4E3A8E',
      bridges_minor_casing:'#9B7FB3',bridges_major_casing:'#B8604A',bridges_major:'#F6A988',bridges_highway:'#8E74D8',
      railway:'#3E2F55',boundaries:'#5B3E8C',roads_label_minor:'#2A1F3D',roads_label_major:'#21172F',roads_label_minor_halo:'#F4FAFF',roads_label_major_halo:'#F4FAFF',
      city_label:'#1E142C',city_label_halo:'#F4FAFF',subplace_label:'#3B2D52',subplace_label_halo:'#F4FAFF',address_label:'#4A3C5E',
      ocean_label:'#4D5A12',water_label:'#4D5A12',
      landcover:Object.assign({},base.landcover,{forest:'rgba(217,160,102,1)',grassland:'rgba(230,188,140,1)',farmland:'rgba(240,212,170,1)',scrub:'rgba(222,176,124,1)',urban_area:'rgba(201,195,230,1)',barren:'rgba(225,215,200,1)',glacier:'rgba(242,250,253,1)'})});
    return f};
  /* ---------- induló képernyő és várakozó réteg ---------- */
  const PROTO=true; // prototípus: a technikai részletek is látszanak a várakozó rétegen
  const HIKER="<svg class=\"anim\" viewBox=\"0 0 240 140\" aria-hidden=\"true\"><g class=\"hk-hills\" fill=\"var(--t-line,#262C33)\" opacity=\".7\"><g><path d=\"M0 118 L0 96 Q30 70 60 92 T120 88 T180 80 T240 96 L240 118Z\"/></g><g transform=\"translate(240 0)\"><path d=\"M0 118 L0 96 Q30 70 60 92 T120 88 T180 80 T240 96 L240 118Z\"/></g></g><g fill=\"var(--t-panel2,#171B1F)\"><circle cx=\"40\" cy=\"40\" r=\"0\"/></g><line x1=\"0\" y1=\"118\" x2=\"240\" y2=\"118\" stroke=\"var(--t-muted,#7D8895)\" stroke-width=\"2\" stroke-linecap=\"round\"/><g fill=\"var(--t-muted,#7D8895)\"><ellipse class=\"hk-fp\" cx=\"114\" cy=\"117\" rx=\"5\" ry=\"2.2\" style=\"animation-delay:-0.0s\"/><ellipse class=\"hk-fp\" cx=\"122\" cy=\"120\" rx=\"5\" ry=\"2.2\" style=\"animation-delay:-0.5s\"/><ellipse class=\"hk-fp\" cx=\"114\" cy=\"117\" rx=\"5\" ry=\"2.2\" style=\"animation-delay:-1.0s\"/><ellipse class=\"hk-fp\" cx=\"122\" cy=\"120\" rx=\"5\" ry=\"2.2\" style=\"animation-delay:-1.5s\"/><ellipse class=\"hk-fp\" cx=\"114\" cy=\"117\" rx=\"5\" ry=\"2.2\" style=\"animation-delay:-2.0s\"/><ellipse class=\"hk-fp\" cx=\"122\" cy=\"120\" rx=\"5\" ry=\"2.2\" style=\"animation-delay:-2.5s\"/><ellipse class=\"hk-fp\" cx=\"114\" cy=\"117\" rx=\"5\" ry=\"2.2\" style=\"animation-delay:-3.0s\"/><ellipse class=\"hk-fp\" cx=\"122\" cy=\"120\" rx=\"5\" ry=\"2.2\" style=\"animation-delay:-3.5s\"/></g><g class=\"hk-body\" stroke=\"currentColor\" stroke-width=\"5\" stroke-linecap=\"round\" fill=\"none\"><line class=\"hk-leg b\" x1=\"120\" y1=\"88\" x2=\"120\" y2=\"116\" opacity=\".55\"/><line class=\"hk-arm b\" x1=\"121\" y1=\"65\" x2=\"121\" y2=\"84\" opacity=\".55\"/><rect x=\"104\" y=\"60\" width=\"13\" height=\"24\" rx=\"4\" fill=\"var(--t-acc,#3DDCFF)\" stroke=\"none\"/><line x1=\"121\" y1=\"62\" x2=\"120\" y2=\"88\"/><line class=\"hk-leg\" x1=\"120\" y1=\"88\" x2=\"120\" y2=\"116\"/><g class=\"hk-arm\"><line x1=\"121\" y1=\"65\" x2=\"121\" y2=\"84\"/><line x1=\"121\" y1=\"84\" x2=\"121\" y2=\"118\" stroke-width=\"2.4\" stroke=\"var(--t-acc,#3DDCFF)\"/></g><circle cx=\"123\" cy=\"51\" r=\"7.5\" fill=\"currentColor\" stroke=\"none\"/><path d=\"M113 47.5 h20 M117 47 q0 -8 6 -8 q6 0 6 8z\" stroke-width=\"2.6\" fill=\"var(--t-acc,#3DDCFF)\" stroke=\"var(--t-acc,#3DDCFF)\"/></g></svg>", HARE="<svg class=\"anim\" viewBox=\"0 0 240 140\" aria-hidden=\"true\"><g class=\"hrb-far\" fill=\"var(--t-line,#262C33)\" opacity=\".55\"><g transform=\"translate(0 0)\"><path d=\"M0 118 L0 104 Q30 92 60 102 T120 104 L120 118Z\"/></g><g transform=\"translate(120 0)\"><path d=\"M0 118 L0 104 Q30 92 60 102 T120 104 L120 118Z\"/></g><g transform=\"translate(240 0)\"><path d=\"M0 118 L0 104 Q30 92 60 102 T120 104 L120 118Z\"/></g></g><ellipse cx=\"120\" cy=\"122\" rx=\"122\" ry=\"10\" fill=\"#4f8a4b\" opacity=\".45\"/><line x1=\"0\" y1=\"118\" x2=\"240\" y2=\"118\" stroke=\"#4f8a4b\" stroke-width=\"2\" stroke-linecap=\"round\"/><g class=\"hrb-near\"><g><g stroke=\"#4f8a4b\" stroke-width=\"2\" fill=\"none\" stroke-linecap=\"round\"><path class=\"hr-grass\" d=\"M18 118 q2 -10 0 -16 M22 118 q1 -8 4 -13 M14 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.2s\"/><path class=\"hr-grass\" d=\"M62 118 q2 -10 0 -16 M66 118 q1 -8 4 -13 M58 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.8s\"/><path class=\"hr-grass\" d=\"M104 118 q2 -10 0 -16 M108 118 q1 -8 4 -13 M100 118 q-1 -7 -4 -11\" style=\"animation-delay:-0.6s\"/><path class=\"hr-grass\" d=\"M150 118 q2 -10 0 -16 M154 118 q1 -8 4 -13 M146 118 q-1 -7 -4 -11\" style=\"animation-delay:-0.9s\"/><path class=\"hr-grass\" d=\"M196 118 q2 -10 0 -16 M200 118 q1 -8 4 -13 M192 118 q-1 -7 -4 -11\" style=\"animation-delay:-0s\"/><path class=\"hr-grass\" d=\"M226 118 q2 -10 0 -16 M230 118 q1 -8 4 -13 M222 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.4s\"/></g><path d=\"M8 118 V111\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"8\" cy=\"109\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"8\" cy=\"109\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M30 118 V108\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"30\" cy=\"106\" r=\"2.7\" fill=\"#ffffff\"/><circle cx=\"30\" cy=\"106\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M46 118 V112\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"46\" cy=\"110\" r=\"2.7\" fill=\"#c79be0\"/><circle cx=\"46\" cy=\"110\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M84 118 V110\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"84\" cy=\"108\" r=\"2.7\" fill=\"#ffffff\"/><circle cx=\"84\" cy=\"108\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M96 118 V113\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"96\" cy=\"111\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"96\" cy=\"111\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M128 118 V107\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"128\" cy=\"105\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"128\" cy=\"105\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M140 118 V112\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"140\" cy=\"110\" r=\"2.7\" fill=\"#ffffff\"/><circle cx=\"140\" cy=\"110\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M172 118 V109\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"172\" cy=\"107\" r=\"2.7\" fill=\"#c79be0\"/><circle cx=\"172\" cy=\"107\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M184 118 V113\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"184\" cy=\"111\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"184\" cy=\"111\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M214 118 V108\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"214\" cy=\"106\" r=\"2.7\" fill=\"#ffffff\"/><circle cx=\"214\" cy=\"106\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M234 118 V112\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"234\" cy=\"110\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"234\" cy=\"110\" r=\"1\" fill=\"#e0a12a\"/></g><g transform=\"translate(240 0)\"><g stroke=\"#4f8a4b\" stroke-width=\"2\" fill=\"none\" stroke-linecap=\"round\"><path class=\"hr-grass\" d=\"M18 118 q2 -10 0 -16 M22 118 q1 -8 4 -13 M14 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.2s\"/><path class=\"hr-grass\" d=\"M62 118 q2 -10 0 -16 M66 118 q1 -8 4 -13 M58 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.8s\"/><path class=\"hr-grass\" d=\"M104 118 q2 -10 0 -16 M108 118 q1 -8 4 -13 M100 118 q-1 -7 -4 -11\" style=\"animation-delay:-0.6s\"/><path class=\"hr-grass\" d=\"M150 118 q2 -10 0 -16 M154 118 q1 -8 4 -13 M146 118 q-1 -7 -4 -11\" style=\"animation-delay:-0.9s\"/><path class=\"hr-grass\" d=\"M196 118 q2 -10 0 -16 M200 118 q1 -8 4 -13 M192 118 q-1 -7 -4 -11\" style=\"animation-delay:-0s\"/><path class=\"hr-grass\" d=\"M226 118 q2 -10 0 -16 M230 118 q1 -8 4 -13 M222 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.4s\"/></g><path d=\"M8 118 V111\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"8\" cy=\"109\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"8\" cy=\"109\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M30 118 V108\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"30\" cy=\"106\" r=\"2.7\" fill=\"#ffffff\"/><circle cx=\"30\" cy=\"106\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M46 118 V112\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"46\" cy=\"110\" r=\"2.7\" fill=\"#c79be0\"/><circle cx=\"46\" cy=\"110\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M84 118 V110\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"84\" cy=\"108\" r=\"2.7\" fill=\"#ffffff\"/><circle cx=\"84\" cy=\"108\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M96 118 V113\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"96\" cy=\"111\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"96\" cy=\"111\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M128 118 V107\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"128\" cy=\"105\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"128\" cy=\"105\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M140 118 V112\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"140\" cy=\"110\" r=\"2.7\" fill=\"#ffffff\"/><circle cx=\"140\" cy=\"110\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M172 118 V109\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"172\" cy=\"107\" r=\"2.7\" fill=\"#c79be0\"/><circle cx=\"172\" cy=\"107\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M184 118 V113\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"184\" cy=\"111\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"184\" cy=\"111\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M214 118 V108\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"214\" cy=\"106\" r=\"2.7\" fill=\"#ffffff\"/><circle cx=\"214\" cy=\"106\" r=\"1\" fill=\"#e0a12a\"/><path d=\"M234 118 V112\" stroke=\"#4f8a4b\" stroke-width=\"1.2\"/><circle cx=\"234\" cy=\"110\" r=\"2.7\" fill=\"#F2C14E\"/><circle cx=\"234\" cy=\"110\" r=\"1\" fill=\"#e0a12a\"/></g></g><g transform=\"translate(0 118)\"><g transform=\"translate(128 0)\"><g transform=\"scale(-1 1)\"><g class=\"hr-hop\"><ellipse cx=\"0\" cy=\"-12\" rx=\"15\" ry=\"9.5\" fill=\"#a5835a\"/><ellipse cx=\"-7\" cy=\"-4\" rx=\"8\" ry=\"3.4\" fill=\"#8d6d47\"/><circle cx=\"-15\" cy=\"-14\" r=\"3.6\" fill=\"#f4efe6\"/><circle cx=\"12\" cy=\"-19\" r=\"6.5\" fill=\"#a5835a\"/><ellipse class=\"hr-ear\" cx=\"11\" cy=\"-31\" rx=\"2.6\" ry=\"9\" fill=\"#a5835a\"/><ellipse class=\"hr-ear\" cx=\"15\" cy=\"-30\" rx=\"2.6\" ry=\"9\" fill=\"#8d6d47\" style=\"animation-delay:-.3s\"/><circle cx=\"15\" cy=\"-20\" r=\"1.3\" fill=\"#1c1a16\"/><circle cx=\"18.3\" cy=\"-17.6\" r=\"1.1\" fill=\"#d98c8c\"/><ellipse cx=\"9\" cy=\"-4\" rx=\"3\" ry=\"2\" fill=\"#8d6d47\"/></g></g></g></g></svg>";
  const DEER="<svg class=\"anim\" viewBox=\"0 0 240 140\" aria-hidden=\"true\"><g class=\"drb-far\" fill=\"var(--t-line,#262C33)\" opacity=\".55\"><g transform=\"translate(0 0)\"><path d=\"M0 118 L0 104 Q30 92 60 102 T120 104 L120 118Z\"/></g><g transform=\"translate(120 0)\"><path d=\"M0 118 L0 104 Q30 92 60 102 T120 104 L120 118Z\"/></g><g transform=\"translate(240 0)\"><path d=\"M0 118 L0 104 Q30 92 60 102 T120 104 L120 118Z\"/></g></g><ellipse cx=\"120\" cy=\"122\" rx=\"122\" ry=\"10\" fill=\"#4f8a4b\" opacity=\".45\"/><line x1=\"0\" y1=\"118\" x2=\"240\" y2=\"118\" stroke=\"#4f8a4b\" stroke-width=\"2\" stroke-linecap=\"round\"/><g class=\"drb-near\"><g><g stroke=\"#4f8a4b\" stroke-width=\"2\" fill=\"none\" stroke-linecap=\"round\"><path class=\"hr-grass\" d=\"M18 118 q2 -10 0 -16 M22 118 q1 -8 4 -13 M14 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.2s\"/><path class=\"hr-grass\" d=\"M70 118 q2 -10 0 -16 M74 118 q1 -8 4 -13 M66 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.8s\"/><path class=\"hr-grass\" d=\"M126 118 q2 -10 0 -16 M130 118 q1 -8 4 -13 M122 118 q-1 -7 -4 -11\" style=\"animation-delay:-0.6s\"/><path class=\"hr-grass\" d=\"M166 118 q2 -10 0 -16 M170 118 q1 -8 4 -13 M162 118 q-1 -7 -4 -11\" style=\"animation-delay:-0.9s\"/><path class=\"hr-grass\" d=\"M214 118 q2 -10 0 -16 M218 118 q1 -8 4 -13 M210 118 q-1 -7 -4 -11\" style=\"animation-delay:-0s\"/></g><circle cx=\"34\" cy=\"109\" r=\"2.6\" fill=\"#F2C14E\"/><circle cx=\"92\" cy=\"112\" r=\"2.6\" fill=\"#ffffff\"/><circle cx=\"148\" cy=\"107\" r=\"2.6\" fill=\"#F2C14E\"/><circle cx=\"190\" cy=\"111\" r=\"2.6\" fill=\"#ffffff\"/><circle cx=\"230\" cy=\"108\" r=\"2.6\" fill=\"#F2C14E\"/></g><g transform=\"translate(240 0)\"><g stroke=\"#4f8a4b\" stroke-width=\"2\" fill=\"none\" stroke-linecap=\"round\"><path class=\"hr-grass\" d=\"M18 118 q2 -10 0 -16 M22 118 q1 -8 4 -13 M14 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.2s\"/><path class=\"hr-grass\" d=\"M70 118 q2 -10 0 -16 M74 118 q1 -8 4 -13 M66 118 q-1 -7 -4 -11\" style=\"animation-delay:-1.8s\"/><path class=\"hr-grass\" d=\"M126 118 q2 -10 0 -16 M130 118 q1 -8 4 -13 M122 118 q-1 -7 -4 -11\" style=\"animation-delay:-0.6s\"/><path class=\"hr-grass\" d=\"M166 118 q2 -10 0 -16 M170 118 q1 -8 4 -13 M162 118 q-1 -7 -4 -11\" style=\"animation-delay:-0.9s\"/><path class=\"hr-grass\" d=\"M214 118 q2 -10 0 -16 M218 118 q1 -8 4 -13 M210 118 q-1 -7 -4 -11\" style=\"animation-delay:-0s\"/></g><circle cx=\"34\" cy=\"109\" r=\"2.6\" fill=\"#F2C14E\"/><circle cx=\"92\" cy=\"112\" r=\"2.6\" fill=\"#ffffff\"/><circle cx=\"148\" cy=\"107\" r=\"2.6\" fill=\"#F2C14E\"/><circle cx=\"190\" cy=\"111\" r=\"2.6\" fill=\"#ffffff\"/><circle cx=\"230\" cy=\"108\" r=\"2.6\" fill=\"#F2C14E\"/></g></g><g transform=\"translate(0 118)\"><g transform=\"translate(100 0)\"><g class=\"dr-bob\"><g transform=\"translate(-11 -27)\"><line class=\"dr-l b\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"26\" stroke=\"#8a4b2a\" stroke-width=\"3.2\" stroke-linecap=\"round\"/></g><g transform=\"translate(12 -27)\"><line class=\"dr-l\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"26\" stroke=\"#8a4b2a\" stroke-width=\"3.2\" stroke-linecap=\"round\"/></g><ellipse cx=\"0\" cy=\"-31\" rx=\"19\" ry=\"9.5\" fill=\"#b0643a\"/><ellipse cx=\"-16.5\" cy=\"-31\" rx=\"4\" ry=\"6\" fill=\"#f3ece0\"/><g transform=\"translate(14 -33)\"><g class=\"dr-neck\" style=\"--down:112deg\"><rect x=\"-40\" y=\"-40\" width=\"80\" height=\"80\" fill=\"none\"/><circle cx=\"0\" cy=\"0\" r=\"6\" fill=\"#b0643a\"/><path d=\"M-5 2 L4 3 L13 -24 L5 -27 Z\" fill=\"#b0643a\"/><g class=\"dr-side\"><ellipse class=\"dr-ear\" cx=\"4\" cy=\"-31\" rx=\"2.4\" ry=\"5.2\" fill=\"#8a4b2a\" transform=\"rotate(-18 4 -31)\"/><path d=\"M6 -29 q-1 -6 0 -10 M6 -35 l-3 -2\" stroke=\"#6b4a2c\" stroke-width=\"1.6\" fill=\"none\" stroke-linecap=\"round\"/><ellipse cx=\"11\" cy=\"-27\" rx=\"7.5\" ry=\"5.2\" fill=\"#b0643a\" transform=\"rotate(20 11 -27)\"/><path d=\"M12 -30 L21 -24 L19 -21 L11 -23 Z\" fill=\"#b0643a\"/><circle cx=\"20.6\" cy=\"-22.6\" r=\"1.6\" fill=\"#1c1a16\"/><path d=\"M15 -21.5 q3 1.2 5 0\" stroke=\"#f3ece0\" stroke-width=\"1.4\" fill=\"none\"/><circle cx=\"11.5\" cy=\"-28.5\" r=\"1.25\" fill=\"#1c1a16\"/></g><g class=\"dr-front\"><ellipse cx=\"4.5\" cy=\"-33\" rx=\"2.6\" ry=\"5.5\" fill=\"#8a4b2a\" transform=\"rotate(-38 4.5 -33)\"/><ellipse cx=\"17.5\" cy=\"-33\" rx=\"2.6\" ry=\"5.5\" fill=\"#8a4b2a\" transform=\"rotate(38 17.5 -33)\"/><path d=\"M8.5 -33 q-1 -6 -1 -10 M8 -38 l-3 -2 M13.5 -33 q1 -6 1 -10 M14 -38 l3 -2\" stroke=\"#6b4a2c\" stroke-width=\"1.6\" fill=\"none\" stroke-linecap=\"round\"/><path d=\"M11 -35 C17 -35 18 -28 15 -21 C13.5 -18 8.5 -18 7 -21 C4 -28 5 -35 11 -35 Z\" fill=\"#b0643a\"/><ellipse cx=\"11\" cy=\"-20.6\" rx=\"3.6\" ry=\"2.6\" fill=\"#f3ece0\"/><ellipse cx=\"11\" cy=\"-21.6\" rx=\"2.3\" ry=\"1.6\" fill=\"#1c1a16\"/><circle cx=\"8.4\" cy=\"-28.5\" r=\"1.3\" fill=\"#1c1a16\"/><circle cx=\"13.6\" cy=\"-28.5\" r=\"1.3\" fill=\"#1c1a16\"/></g></g></g><g transform=\"translate(-7 -27)\"><line class=\"dr-l\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"26\" stroke=\"#b0643a\" stroke-width=\"3.2\" stroke-linecap=\"round\"/></g><g transform=\"translate(16 -27)\"><line class=\"dr-l b\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"26\" stroke=\"#b0643a\" stroke-width=\"3.2\" stroke-linecap=\"round\"/></g></g></g></g></svg>";
  window.ANIM={HIKER,HARE,DEER};
  // induló képernyő: amint minden betöltődött (térképkönyvtár, betűk), elhalványul; legalább 0,6 mp-ig látszik, hogy ne villanjon
  (function(){const t0=performance.now();const hide=()=>{const sp=document.getElementById('splash');if(!sp||sp.classList.contains('out'))return;
      setTimeout(()=>{sp.classList.add('out');setTimeout(()=>sp.remove(),400)},Math.max(0,600-(performance.now()-t0)))};
    if(document.readyState==='complete')hide();else addEventListener('load',hide);setTimeout(hide,10000)})();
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
  background:var(--t-panel);color:var(--t-text);border-bottom:1px solid var(--t-line);font:600 14px Inter,system-ui,sans-serif;position:sticky;top:0;z-index:1001}
#modeBar .seg{display:flex;background:var(--t-panel2);border:1px solid var(--t-line);border-radius:10px;padding:3px;gap:3px}
#modeBar .seg a{color:var(--t-muted);text-decoration:none;padding:7px 11px;border-radius:8px;min-height:34px;display:flex;align-items:center;gap:6px;white-space:nowrap}
#modeBar .seg a.on{background:var(--t-acc);color:var(--t-accText)}
#modeBar .tb{background:var(--t-panel2);color:var(--t-text);border:1px solid var(--t-line);border-radius:9px;min-width:38px;min-height:38px;font:inherit;cursor:pointer;white-space:nowrap;padding:0 9px}
#modeBar .steps{margin-left:auto}
#modeBar .steps.live{border-color:var(--t-ok)}
#stepDlg{border:1px solid var(--t-line);border-radius:14px;background:var(--t-panel);color:var(--t-text);padding:18px;width:min(420px,92vw);font:15px/1.5 Inter,system-ui,sans-serif}
#stepDlg::backdrop{background:rgba(0,0,0,.55)}
#stepDlg button,#stepDlg input{min-height:42px;border-radius:10px;border:1px solid var(--t-line);background:var(--t-panel2);color:var(--t-text);font:600 16px system-ui;padding:0 12px}
#stepDlg .mt{color:var(--t-muted)}
#stepDlg input.editIn,.editIn{border:2px dashed var(--t-acc)!important;background:var(--t-bg,var(--t-panel2))!important;text-align:center;font-size:18px!important}
#stepDlg input.editIn:focus,.editIn:focus{border-style:solid!important;outline:none}
#stepDlg .bars{display:flex;align-items:flex-end;gap:4px;height:90px;margin:10px 0}
#stepDlg .bars div{flex:1;background:var(--t-acc);border-radius:3px 3px 0 0;min-height:2px;position:relative}
#stepDlg .bars span{position:absolute;bottom:-18px;left:0;right:0;text-align:center;font-size:11px;color:var(--t-muted)}
@media (max-width:370px){#modeBar .seg a{padding:7px 8px}}`;
  function mount(){
    const st=document.createElement('style');st.textContent=css;document.head.appendChild(st);
    const bar=document.createElement('div');bar.id='modeBar';
    bar.innerHTML=`<nav class="seg" aria-label="Mód"><a href="turaterv.html" class="${MODE==='turaterv'?'on':''}">🥾 Túraterv</a><a href="nyomozas.html" class="${MODE==='nyomozas'?'on':''}">🔍 Nyomozás</a></nav><button class="tb steps" id="stepChip" aria-label="Mai lépések">👣 0</button><button class="tb" id="themeBtn">◐</button>`;
    document.body.prepend(bar);
    const dlg=document.createElement('dialog');dlg.id='stepDlg';document.body.appendChild(dlg);
    bar.querySelector('#stepChip').onclick=()=>{renderDlg();dlg.showModal()};
    bar.querySelector('#themeBtn').onclick=()=>{const o=['auto','light','dark','psy'];AppTheme.set(o[(o.indexOf(AppTheme.get())+1)%4])};
    AppTheme.apply();
    // a sáv magassága: az oldal saját ragadós fejléce/menüje alatta álljon meg
    const setH=()=>document.documentElement.style.setProperty('--mbH',bar.offsetHeight+'px');setH();
    if(window.ResizeObserver)new ResizeObserver(setH).observe(bar);else addEventListener('resize',setH);
    ui()}
  function renderDlg(){const dlg=document.getElementById('stepDlg'),all=get('lepes_nap',{}),days=[];
    for(let i=6;i>=0;i--){const d=new Date(Date.now()-i*864e5),k=d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');days.push([k,Steps.fromMeters(all[k]?.m||0),'VHKSCPS'[d.getDay()]])}
    const mx=Math.max(1,...days.map(d=>d[1])),t=Steps.day();
    dlg.innerHTML=`<h3 style="margin:0 0 4px">👣 Ma ${Steps.todaySteps().toLocaleString('hu-HU')} lépés</h3>
      <div style="color:var(--t-muted);font-size:14px">${(t.m/1000).toFixed(2).replace('.',',')} km gyalog · túrán ${Steps.fromMeters(t.src.turaterv||0).toLocaleString('hu-HU')}, nyomozáson ${Steps.fromMeters(t.src.nyomozas||0).toLocaleString('hu-HU')} lépés</div>
      <div class="bars">${days.map(d=>`<div style="height:${Math.round(d[1]/mx*100)}%" title="${d[0]}: ${d[1]}"><span>${d[2]}</span></div>`).join('')}</div>
      ${(()=>{const T=Steps.totals(),B=Steps.badges();return `<div style="margin-top:26px;font-size:14px">Összesen <b>${T.all.toLocaleString('hu-HU')}</b> lépés · túrákon ${T.turaterv.toLocaleString('hu-HU')} · nyomozáson ${T.nyomozas.toLocaleString('hu-HU')}</div>
      <div style="font-size:14px;margin-top:4px">Jelvények: ${B.earned.length?B.earned.slice(-5).map(x=>`<span title="${Steps.badgeName(x)}">${Steps.badgeIcon(x)}</span>`).join(' ')+` (${B.earned.length})`:'még nincs'}${B.next?` · következő: ${Steps.badgeName(B.next)}`:''}</div>`})()}
      <p style="color:var(--t-muted);font-size:13px;margin-top:10px">Csak akkor számol, amikor egy nyomozós játék vagy egy túra Indulása fut, és gyaloglási sebességnél (járművön nem). GPS-ből becsüljük, a pontos számot a telefon lépésszámlálója adja.</p>
      <label for="strideIn" style="display:block;font-size:14px;margin:8px 0 4px;font-weight:600">✎ Lépéshossz (méter) – átírható</label>
      <div style="display:flex;gap:8px"><input id="strideIn" class="editIn" type="number" inputmode="decimal" step="0.01" min="0.4" max="1.2" value="${Steps.stride()}" style="width:120px"><button id="strideOk">Mentés</button></div>
      <p style="color:var(--t-muted);font-size:12px;margin:4px 0 0">Ökölszabály: testmagasság × 0,415 (pl. 180 cm → 0,75 m).</p>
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
