/* Fejlesztői mód (közös a túraappban és a nyomozós játékban). A bekapcsoláshoz jelszó kell; a jelszót nem tároljuk, csak az Argon2id-lenyomatát
   (só + lenyomat), és belépéskor ugyanígy számolunk. Sikeres belépés után a lenyomat kerül a tárolóba; a mód csak akkor él, ha az pontosan egyezik. */
window.Dev=(()=>{const K={salt:'e51855f2c3327a01ef79f9460a4af68e',hash:'89cc7ad91b1d10cfb131cb729171ce22993dbe6977d6b59b1004b5ebc788af5e',t:3,m:32768,p:1,len:32},$=q=>document.querySelector(q);let P=null;
  const on=()=>{try{return localStorage.getItem('ny_devk')===K.hash}catch(e){return false}};
  const load=()=>P||(P=new Promise((ok,no)=>{if(window.hashwasm)return ok(window.hashwasm);const sc=document.createElement('script');sc.src='vendor/argon2.umd.min.js';sc.onload=()=>ok(window.hashwasm);sc.onerror=()=>{P=null;no(new Error('argon2'))};document.head.appendChild(sc)}));
  async function check(pw){const hw=await load(),salt=new Uint8Array(K.salt.match(/../g).map(h=>parseInt(h,16)));
    const h=await hw.argon2id({password:pw.normalize('NFC'),salt,parallelism:K.p,iterations:K.t,memorySize:K.m,hashLength:K.len,outputType:'hex'});
    let d=0;for(let i=0;i<h.length;i++)d|=h.charCodeAt(i)^K.hash.charCodeAt(i);return d===0&&h.length===K.hash.length}
  // #devRow kapcsoló, #devPw űrlap, #devPwIn jelszómező, #devPwMsg üzenet; kikapcsolni jelszó nélkül lehet
  function bind(cb){const dr=$('#devRow'),f=$('#devPw'),inp=$('#devPwIn'),msg=$('#devPwMsg');if(!dr)return;const du=()=>{dr.setAttribute('aria-pressed',String(on()))},say=t=>{msg.textContent=t;msg.hidden=!t};
    try{localStorage.removeItem('ny_dev')}catch(e){}du();
    dr.onclick=()=>{if(on()){try{localStorage.removeItem('ny_devk')}catch(e){}du();f.hidden=true;say('');cb?.();return}
      f.hidden=!f.hidden;say('');if(!f.hidden){inp.value='';inp.focus()}};
    f.onsubmit=async e=>{e.preventDefault();const pw=inp.value;if(!pw)return;const b=f.querySelector('button');b.disabled=true;say('Ellenőrzés…');
      try{if(await check(pw)){localStorage.setItem('ny_devk',K.hash);f.hidden=true;say('');du();cb?.()}else{say('Hibás jelszó.');inp.select()}}
      catch(err){say('Az ellenőrzés most nem sikerült. Próbáld újra.')}
      finally{b.disabled=false;if(f.hidden)inp.value=''}};
    // a másik lapon (játék / túraapp) átkapcsolva itt is frissül
    addEventListener('storage',e=>{if(e.key==='ny_devk'){du();cb?.()}});addEventListener('pageshow',e=>{if(e.persisted){du();cb?.()}})}
  return{on,bind}})();
/* Közös térképes keret (Túraterv és Nyomozás): lapok, rövid értesítés, időjárás, kétállású iránytű, csak-térkép nézet, fülváltás jelzése.
   Használat: Shell.init({map, onMe:(lat,lon)=>…, onOpen:{kulcs:()=>…}}). A lapok azonosítója: id="sh-<kulcs>". */
(function(){
  const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
  const hav=(a,b)=>{const R=6371e3,r=x=>x*Math.PI/180,dl=r(b[0]-a[0]),dn=r(b[1]-a[1]);const h=Math.sin(dl/2)**2+Math.cos(r(a[0]))*Math.cos(r(b[0]))*Math.sin(dn/2)**2;return 2*R*Math.asin(Math.sqrt(h))};
  const S=window.Shell={cur:'',onOpen:{},onClose:null,map:null,
    open(k){if(!k){S.close();return}const el=document.getElementById('sh-'+k);if(!el)return;sheetIn(el);
      $$('.sheet.on').forEach(x=>{if(x!==el)leave(x)});leave(el,true);el.classList.add('on');if(S.cur!==k){el.scrollTop=0;el.classList.remove('full');S.grabLbl?.(el)}S.cur=k;$('#sheetBg')?.classList.toggle('on',!el.classList.contains('peek'));
      const keys=$$('#tabbar [data-sh]:not([data-home])').map(b=>b.dataset.sh);
      $$('#tabbar [data-sh]').forEach(b=>b.classList.toggle('on',b.dataset.sh===k||(b.hasAttribute('data-home')&&!keys.includes(k))));
      $$('#pills [data-sh]').forEach(b=>b.classList.toggle('on',b.dataset.sh===k));
      S.onOpen[k]?.();if(k==='wx')wxRender()},
    close(src){$$('.sheet.on').forEach(x=>leave(x));const was=S.cur;S.cur='';$('#sheetBg')?.classList.remove('on');
      $$('#tabbar [data-sh]').forEach(b=>b.classList.toggle('on',b.hasAttribute('data-home')));$$('#pills [data-sh]').forEach(b=>b.classList.remove('on'));S.onClose?.(was,src)},
    toggle(k){S.cur===k?S.close():S.open(k)},
    toast(t,ms=4500){const el=$('#tst');if(!el)return;clearTimeout(S._tt);if(!t){el.hidden=true;return}el.textContent=t;el.hidden=false;S._tt=setTimeout(()=>el.hidden=true,ms)},
    dark(){return window.AppTheme?AppTheme.isDark():matchMedia('(prefers-color-scheme: dark)').matches},
    // a térkép sötét-e (a Kaleidoszkóp témában a felület sötét, a térkép világos pasztell)
    mapDark(){return window.AppTheme?.mapDark?AppTheme.mapDark():this.dark()},
    psy(){return false},
    big(){return!!window.AppTheme?.isBig?.()},
    cvd(){return!!window.AppTheme?.isCvd?.()},
    init(o){S.map=o.map;S.onMe=o.onMe;Object.assign(S.onOpen,o.onOpen||{});wire();watchSheets();if(S.map){mapParts();S.mapFit()}}};

  // lap becsukása a pillanatnyi helyéről (akár félbehagyott mozgásból is): előbb lezárjuk a köztes állapotot, onnan indul a kicsúszás
  function leave(sh,keep){if(sh._pk!=null){finish(sh);if(!keep){void sh.offsetHeight}sh.style.transition='';sh.style.transform=''}if(!keep)sh.classList.remove('on')}
  // ===== lapok: magasságváltás eltolással (csak transform), a lap alja közben kitöltve =====
  const SE='cubic-bezier(.32,.72,0,1)',RMq=()=>matchMedia('(prefers-reduced-motion: reduce)').matches;
  // a lap pillanatnyi függőleges eltolása (px), akár futó átmenet közben is
  function curY(sh){const t=getComputedStyle(sh).transform;if(!t||t==='none')return 0;const m=t.match(/matrix(3d)?\(([^)]+)\)/);if(!m)return 0;const v=m[2].split(',').map(Number);return m[1]?v[13]:v[5]}
  // ha a lap a helyénél feljebb kerül (kis túlhúzás, új tartalom), alatta a lap színe látszik. A kitöltést egyszer tesszük fel,
  // mozgás közben nem nyúlunk hozzá: az árnyék folyamatos újrarajzolása a sorok remegését okozta.
  function skirt(sh,gap){if(gap<=1){if(sh._sk){sh._sk=0;sh.style.boxShadow='';sh.style.clipPath=''}return}if(sh._sk>=gap)return;const h=Math.max(40,sh.offsetHeight),n=Math.min(12,Math.ceil(gap/h)),col=getComputedStyle(sh).backgroundColor,L=['0 -8px 30px rgba(0,0,0,.35)'];
    for(let k=1;k<=n;k++)L.push(`0 ${k*h}px 0 0 ${col}`);sh._sk=gap;sh.style.boxShadow=L.join(',');sh.style.clipPath='inset(-40px 0 -200vh 0)'}
  // Félmagas ↔ teljes magasság: a lap a mozgás alatt végig teljes magasságú, csak lejjebb van tolva, így a húzás közben már a valódi
  // tartalom látszik alul, és a mozdulat alatt semmit sem kell újratördelni. A „full” osztály csak a mozgás legvégén kerül le.
  // sh._pk: a félmagas állás eltolása (px), amíg a lap ilyen köztes állapotban van.
  const isFull=sh=>sh.classList.contains('full')&&sh._pk==null;
  const bars=sh=>[...sh.querySelectorAll('.cock,.mpok')].filter(x=>x.offsetHeight);
  // Az alul tapadó gombsor a mozgás idejére kikerül a lapból, és a képernyőhöz rögzül: így tényleg áll. (Az iPhone a tapadó elemeket külön
  // szálon mozgatja, ezért a lappal együtt tolt és visszaellensúlyozott gombsor lemaradt, és alóla kilátszott a tartalom.)
  function lift(sh,B,pt,ft){sh._bars=B;B.forEach((x,i)=>{const r=x.getBoundingClientRect(),cs=getComputedStyle(x),ph=document.createElement('div');ph.style.cssText=`height:${r.height}px;margin:${cs.margin};flex:none`;
    x._css=x.style.cssText;x._pt=pt[i];x._ft=ft[i];x._ph=ph;x.replaceWith(ph);document.body.appendChild(x);x.style.cssText+=`;position:fixed;left:${r.left}px;width:${r.width}px;top:${pt[i]}px;bottom:auto;margin:0;box-sizing:border-box;z-index:${(+getComputedStyle(sh).zIndex||1500)+1}`})}
  function drop(sh){for(const x of sh._bars||[]){x.style.cssText=x._css||'';if(x._ph?.isConnected)x._ph.replaceWith(x);else x.remove();x._ph=null}sh._bars=null}
  // a gombsorok teteje a képernyőn, a lap nyugalmi helyzetében
  const tops=(sh,B)=>{const t=sh.style.transform;sh.style.transform='none';const a=B.map(x=>x.getBoundingClientRect().top);sh.style.transform=t;return a};
  function place(sh,y){sh.style.transform=y?`translate3d(0,${y}px,0)`:'';const o=sh._pk||0,q=o>0?Math.max(0,Math.min(1,y/o)):1;for(const x of sh._bars||[]){const b=(x._ft-x._pt)*(1-q)+Math.max(0,y-o);x.style.transform=Math.abs(b)>.5?`translate3d(0,${b}px,0)`:''}}
  function trans(sh,t){sh.style.transition=t;for(const x of sh._bars||[])x.style.transition=t==='none'?'none':t}
  // félmagasból: teljes magasságúra tesszük, és ugyanoda toljuk vissza (szemre nem változik semmi)
  function grow(sh){if(sh._pk!=null)return sh._pk;const y=curY(sh),h0=sh.offsetHeight;trans(sh,'none');const B=bars(sh),pt=tops(sh,B);sh.classList.add('full');const h1=sh.offsetHeight,off=h1-h0;
    if(off<2){sh.classList.remove('full');return 0}sh._pk=off;sh._h=h1;lift(sh,B,pt,tops(sh,B));trans(sh,'none');place(sh,y+off);return off}
  // teljesből: megmérjük, mennyivel lejjebb van a félmagas állás
  function measure(sh){if(sh._pk!=null)return sh._pk;const y=curY(sh);trans(sh,'none');const h1=sh.offsetHeight,st=sh.scrollTop,B=bars(sh),ft=tops(sh,B);sh.classList.remove('full');const h0=sh.offsetHeight,pt=tops(sh,B);sh.classList.add('full');sh.scrollTop=st;sh._h=h1;sh._pk=Math.max(0,h1-h0);lift(sh,B,pt,ft);sh.scrollTop=st;place(sh,y);return sh._pk}
  // a köztes állapot lezárása: k='peek' félmagas, k='full' teljes
  function finish(sh,k){clearTimeout(sh._st);if(sh._pk==null)return;k=k||sh._goal||'peek';const off=sh._pk,y=curY(sh);trans(sh,'none');
    if(k==='peek'){const st=sh.scrollTop;sh._pk=null;sh.classList.remove('full');drop(sh);sh._h=sh.offsetHeight;sh.scrollTop=st;const rest=y-off;sh.style.transform=Math.abs(rest)>1?`translate3d(0,${rest}px,0)`:''}
    else{const st=sh.scrollTop;sh._pk=null;drop(sh);sh.scrollTop=st;sh.style.transform=Math.abs(y)>1?`translate3d(0,${y}px,0)`:''}
    sh._goal=null;skirt(sh,0);void sh.offsetHeight}
  const durOf=(d,v)=>Math.round(Math.max(240,Math.min(420,Math.abs(d)/Math.max(.6,Math.abs(v||0))*2.2)));
  // csúszás a kiválasztott állásba (goal: 'full' vagy 'peek')
  function slide(sh,goal,v){const to=goal==='full'?0:sh._pk||0,d=curY(sh)-to;sh._goal=goal;S.grabLbl?.(sh);const end=()=>{if(sh._drag)return;finish(sh,goal);sh.style.transition='none';sh.style.transform='';void sh.offsetHeight;sh.style.transition=S.kb?'none':'';
      if(goal==='peek'&&sh.scrollTop>0)sh.scrollTo({top:0,behavior:RMq()?'auto':'smooth'})};
    clearTimeout(sh._st);if(Math.abs(d)<1||RMq()||S.kb){end();return}
    const dur=durOf(d,v);void sh.offsetHeight;trans(sh,`transform ${dur}ms ${SE}`);place(sh,to);sh._st=setTimeout(end,dur+30)}
  // koppintásra váltás
  function toggleFull(sh){if(S.kb||RMq()){finish(sh);sh.classList.toggle('full');if(!sh.classList.contains('full'))sh.scrollTop=0;S.grabLbl?.(sh);return}
    const open=sh._goal?sh._goal==='peek':!sh.classList.contains('full');if(open){if(!grow(sh)){return}slide(sh,'full',0)}else{measure(sh);slide(sh,'peek',0)}}
  // elengedés vagy magasságváltás után: a lap a mostani helyéről csúszik a végállásba (a sebesség a görbe elejét adja)
  function settle(sh,v){const y=curY(sh);if(Math.abs(y)<1||RMq()){sh.style.transform='';skirt(sh,0);return}
    const dur=Math.round(Math.max(220,Math.min(420,Math.abs(y)/Math.max(.6,Math.abs(v||0))*2.2)));
    if(y<0)skirt(sh,-y);sh.style.transition='none';sh.style.transform=`translateY(${y}px)`;void sh.offsetHeight;
    sh.style.transition=`transform ${dur}ms ${SE}`;sh.style.transform='';clearTimeout(sh._st);sh._st=setTimeout(()=>{if(sh._drag)return;sh.style.transition=S.kb?'none':'';skirt(sh,0)},dur+40)}
  // magasság-figyelő: ha egy nyitott lap magassága megváltozik (félmagas ↔ teljes, a kereső alacsony/harmad állása, új tartalom),
  // a lap nem ugrik: az előző tetejéről csúszik az újra. Csak transform animálódik, az elrendezés egyszer számolódik.
  const RO=typeof ResizeObserver==='function'?new ResizeObserver(es=>{for(const e of es){const sh=e.target,h=e.borderBoxSize?.[0]?.blockSize??sh.offsetHeight,prev=sh._h;sh._h=h;
    if(prev==null||!sh.classList.contains('on')||sh._drag||S.kb||performance.now()-(sh._openAt||0)<520||RMq())continue;const dh=h-prev;if(Math.abs(dh)<2)continue;
    if(sh._pk!=null)continue;const y=curY(sh)+dh;sh.style.transition='none';sh.style.transform=`translateY(${y}px)`;if(y<0)skirt(sh,-y);settle(sh,0)}}):null;
  function watchSheet(sh){RO?.observe(sh);new MutationObserver(()=>{const on=sh.classList.contains('on');if(on&&!sh._wasOn)sh._openAt=performance.now();sh._wasOn=on}).observe(sh,{attributes:true,attributeFilter:['class']})}
  // a menet közben létrejövő lapok is ide kerülnek
  const sheetIn=sh=>{if(sh._in)return;sh._in=true;watchSheet(sh);wireSheet(sh)};
  function watchSheets(){$$('.sheet').forEach(sheetIn);new MutationObserver(ms=>{for(const m of ms)for(const n of m.addedNodes)if(n.classList?.contains('sheet'))sheetIn(n)}).observe(document.body,{childList:true})}
  S.grabLbl=sh=>{const g=sh.querySelector('.grab');if(!g||!sh.classList.contains('peek'))return;g.setAttribute('role','button');g.tabIndex=0;const full=sh._goal?sh._goal==='full':sh.classList.contains('full');g.setAttribute('aria-label',full?'Lap kisebbre':'Lap teljes magasságban');g.setAttribute('aria-expanded',String(full))};
  function wireSheet(sh){
    // Koppintás a húzás helyett (kesztyűben, hidegben is): a fogantyúra vagy a lap fejlécére koppintva a félig nyitott lap teljes magasságúra nyílik, újabb koppintásra visszacsukódik
    const tog=()=>{if(!sh.classList.contains('peek')||sh.classList.contains('mini')||performance.now()-(sh._dragAt||0)<350)return;toggleFull(sh)};
    const onGrab=e=>e.target.closest('.grab')?.parentNode===sh;
    sh.addEventListener('click',e=>{if(onGrab(e)){tog();return}const h=e.target.closest('.sh-h');if(!h||h!==sh.querySelector('.sh-h')||e.target.closest('button,a,input,select,[data-close]'))return;tog()});
    sh.addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&onGrab(e)){e.preventDefault();tog()}});
    S.grabLbl(sh);
    // Lapok húzása a fogantyúról vagy a fejlécről (a tartalom görgetése nem mozgatja a lapot).
    // Húzás közben a lap 1:1 követi az ujjat (átmenet nélkül); elengedéskor a megtett út VAGY a sebesség dönt:
    // lefelé: a teljes magasságú lap félmagasságra csukódik, a félmagas vagy sima lap bezárul; felfelé: a félmagas lap teljes magasságra nyílik.
    // A végállásba a lap onnan indul, ahol az ujj elengedte (a magasságváltást a lenti magasság-figyelő eltolással animálja).
    let d=null;
      const vy=q=>{for(let i=q.length-1;i>0;i--)if(q.at(-1).t-q[i-1].t>=60)return(q.at(-1).y-q[i-1].y)/(q.at(-1).t-q[i-1].t);return q.length>1?(q.at(-1).y-q[0].y)/Math.max(1,q.at(-1).t-q[0].t):0};
      let raf=0,ty=0;const paint=()=>{raf=0;place(sh,ty);if(ty<0)skirt(sh,140);const bg=$('#sheetBg');if(bg?.classList.contains('on')){bg.style.transition='none';bg.style.opacity=String(Math.max(0,1-Math.max(0,ty)/Math.max(1,d?.h||1)))}};
      sh.addEventListener('touchstart',e=>{if(d||e.touches.length>1)return;if(!e.target.closest('.grab,.sh-h')||e.target.closest('button,a,input,select,.noswipe'))return;
        const y=e.touches[0].clientY;d={y0:y,pts:[{y,t:e.timeStamp}],h:sh.offsetHeight,on:false,base:0}},{passive:true});
      sh.addEventListener('touchmove',e=>{if(!d)return;if(e.touches.length>1)return;if(e.cancelable)e.preventDefault(); // a lap tartalma ne görögjön a húzással együtt
        const y=e.touches[0].clientY;let dy=y-d.y0;
        if(!d.on){if(Math.abs(dy)<6)return;d.on=true;sh._drag=true;clearTimeout(sh._st);
          const pk=sh.classList.contains('peek')&&!sh.classList.contains('mini')&&!S.kb;d.from=pk?(sh._goal||(sh.classList.contains('full')&&sh._pk==null?'full':'peek')):'';
          const cy=curY(sh);trans(sh,'none');if(sh._pk!=null)place(sh,cy);else if(cy)sh.style.transform=`translate3d(0,${cy}px,0)`;
          if(d.from==='peek')grow(sh);else if(d.from==='full')measure(sh);
          d.base=curY(sh);d.y0=y;dy=0} // a 6 képpontnyi holtsáv után innen indul, nem ugrik
        d.pts.push({y,t:e.timeStamp});if(d.pts.length>8)d.pts.shift();
        // 1:1 követés; a felső végállás fölött csak kis, erősödő ellenállással mozdul
        ty=d.base+dy;if(ty<0)ty=-Math.min(28,Math.sqrt(-ty)*2.4);if(!raf)raf=requestAnimationFrame(paint)},{passive:false});
      const end=e=>{if(!d)return;const st=d;d=null;sh._drag=false;if(raf){cancelAnimationFrame(raf);raf=0;d=st;paint();d=null}const bg=$('#sheetBg');if(!st.on)return;sh._dragAt=performance.now();
        const dy=(e.changedTouches?.[0]?.clientY??st.pts.at(-1).y)-st.y0,v=vy(st.pts),fast=Math.abs(v)>.4;
        const down=dy>0&&(dy>Math.min(140,st.h*.35)||(fast&&v>0&&dy>12)),up=dy<0&&(dy<-60||(fast&&v<0&&dy<-12));
        const bgOff=()=>{if(bg){void bg.offsetHeight;bg.style.transition='';bg.style.opacity=''}};
        if(st.from==='full'&&sh._pk!=null){slide(sh,down&&sh._pk>1?'peek':'full',v);bgOff();return}
        if(down){if(sh._pk!=null)finish(sh,'peek');void sh.offsetHeight;sh.style.transition='';sh.style.transform='';skirt(sh,0);S.close('user');bgOff();return}
        if(st.from==='peek'&&sh._pk!=null){slide(sh,up?'full':'peek',v);bgOff();return}
        settle(sh,v);bgOff()};
      sh.addEventListener('touchend',end);sh.addEventListener('touchcancel',end)}

  function wire(){
    $$('[data-sh]').forEach(b=>b.addEventListener('click',()=>{const k=b.dataset.sh;if(!k){S.close();return}S.toggle(k)}));
    $$('[data-close]').forEach(b=>b.onclick=()=>S.close('user'));
    // szerkeszthető mezők: belekoppintva a meglévő szöveg kijelölődik, így gépeléssel azonnal felülírható, törléssel üríthető (nem tér vissza)
    document.addEventListener('focusin',e=>{const el=e.target;if(!(el instanceof HTMLInputElement)||!/^(text|search|number|url|email|tel|)$/.test(el.type)||el.readOnly||el.disabled||el.dataset.keep!=null||el.value==='')return;
      setTimeout(()=>{try{if(document.activeElement===el)el.select()}catch(_){}},0)});
    // az időjárás a keresősáv (felső sáv) jobb szélére kerül
    {const tb=$('#topbar'),wx=$('#wxChip');if(tb&&wx){wx.classList.remove('fl');tb.appendChild(wx)}}
    // alsó sáv: csak ikon; a felirat aria-label és title lesz, a szöveg képernyőolvasónak rejtve marad
    $$('#tabbar>button,#tabbar>a').forEach(b=>{const t=[...b.childNodes].filter(n=>n.nodeType===3&&n.textContent.trim());const tx=t.map(n=>n.textContent.trim()).join(' ');if(!tx)return;t.forEach(n=>{const sp=document.createElement('span');sp.className='sr';sp.textContent=n.textContent;n.replaceWith(sp)});if(!b.getAttribute('aria-label'))b.setAttribute('aria-label',tx);b.title=tx});
    $('#sheetBg')&&($('#sheetBg').onclick=()=>S.close('user'));
    addEventListener('keydown',e=>{if(e.key==='Escape')S.close()});
    // módváltás a fülsávon: töltésjelző a megnyomott ikonon, amíg a másik mód betölt
    $$('#tabbar a[href],#modeSw').forEach(a=>a.addEventListener('click',()=>a.classList.add('busy')));
    addEventListener('pageshow',()=>$$('#tabbar .busy,#modeSw.busy').forEach(a=>a.classList.remove('busy')));
    // csak a térkép
    const fs=$('#fsBtn');if(fs)fs.onclick=()=>{const on=document.body.classList.toggle('bare');fs.classList.toggle('on',on);fs.setAttribute('aria-label',on?'Funkciógombok visszaállítása':'Funkciógombok elrejtése');if(on)S.close();
      try{sessionStorage.setItem('bare',on?'1':'')}catch(e){}};
    try{if(sessionStorage.getItem('bare')){document.body.classList.add('bare');fs?.classList.add('on')}}catch(e){}
    // a gombsor görgetése ne mozgassa a térképet
    const P=$('#pills');if(P)['touchstart','touchmove','wheel','pointerdown'].forEach(ev=>P.addEventListener(ev,e=>e.stopPropagation(),{passive:true}));
  }

  /* ===== erőteljesebb térkép: az alaptérkép színeit telítettebbé, a vonalakat vastagabbá és sötétebbé, a feliratokat határozottabbá tesszük ===== */
  S.punch=(()=>{
  const re=/^(#[0-9a-f]{3,8}|rgba?\([^)]*\)|hsla?\([^)]*\))$/i;
  function parse(s){s=s.trim();let r,g,b,a=1,m;
    if(s[0]==='#'){let h=s.slice(1);if(h.length<=4)h=[...h].map(c=>c+c).join('');r=parseInt(h.slice(0,2),16);g=parseInt(h.slice(2,4),16);b=parseInt(h.slice(4,6),16);if(h.length===8)a=parseInt(h.slice(6,8),16)/255}
    else if((m=s.match(/^rgba?\(([^)]*)\)/i))){const p=m[1].split(/[ ,\/]+/).filter(Boolean).map(parseFloat);[r,g,b]=p;if(p[3]!=null)a=p[3]}
    else if((m=s.match(/^hsla?\(([^)]*)\)/i))){const p=m[1].split(/[ ,\/]+/).filter(Boolean).map(parseFloat);const[hh,ss,ll]=[p[0],p[1]/100,p[2]/100];if(p[3]!=null)a=p[3];
      const k=n=>(n+hh/30)%12,q=ss*Math.min(ll,1-ll),f=n=>ll-q*Math.max(-1,Math.min(k(n)-3,9-k(n),1));[r,g,b]=[f(0)*255,f(8)*255,f(4)*255]}
    else return null;if([r,g,b].some(x=>isNaN(x)))return null;return{r,g,b,a}}
  function toHsl({r,g,b}){r/=255;g/=255;b/=255;const mx=Math.max(r,g,b),mn=Math.min(r,g,b),l=(mx+mn)/2;let h=0,s=0;
    if(mx!==mn){const d=mx-mn;s=l>.5?d/(2-mx-mn):d/(mx+mn);h=mx===r?((g-b)/d+(g<b?6:0)):mx===g?((b-r)/d+2):((r-g)/d+4);h*=60}return[h,s,l]}
  const fmt=(h,s,l,a)=>`hsla(${h.toFixed(1)},${(Math.max(0,Math.min(1,s))*100).toFixed(1)}%,${(Math.max(0,Math.min(1,l))*100).toFixed(1)}%,${+a.toFixed(3)})`;
  // a színtérképező függvény rétegtípus és téma szerint
  // a színdússágot (krómát) szorozzuk, nem a HSL-telítettséget: így a sötétített halvány színekből sem lesz rikító neon
  function mapper(kind,dark,id=''){return c=>{let[h,s,l]=toHsl(c);const C=s*(1-Math.abs(2*l-1));let k=1;
    if(kind==='fill'){if(dark){if(l<.2)k=1.12;else{k=1.35;l=Math.min(1,l*1.08)}}else if(l>.93){k=1.25;l-=.012}else{k=1.5;l-=.045}}
    else if(kind==='line'){if(dark){k=1.3;l=Math.min(.92,l+(1-l)*.18)}
      else if(/case|casing|outline/i.test(id)){k=1.25;if(l<.98)l=l-(l-.35)*.32}   // útszegély: határozottan sötétebb
      else if(/fill/i.test(id)||(l>.86&&!/rail|path|boundar|admin/i.test(id))){k=1.6;if(l<.98)l-=.035}                    // útkitöltés: világos marad, csak színesebb
      else{k=1.35;l=l-(l-.35)*.25}}
    else if(kind==='text'){if(dark){l=Math.min(1,l+(1-l)*.25)}else{k=1.1;if(l<=.85)l*=.6}}
    const den=1-Math.abs(2*l-1);s=den>1e-3?Math.min(1,C*k/den):0;
    return fmt(h,s,l,c.a)}}
  const walk=(v,f)=>{if(typeof v==='string'){if(!re.test(v.trim()))return v;const c=parse(v);return c?f(c):v}
    if(Array.isArray(v))return v.map(x=>walk(x,f));if(v&&typeof v==='object'){const o={};for(const k in v)o[k]=walk(v[k],f);return o}return v};
  // számértékek szorzása (szélesség) vagy 1 felé húzása (átlátszatlanság): zoom-kifejezésnél csak a kimeneti értékeket módosítjuk
  function num(v,f){if(typeof v==='number')return f(v);
    if(Array.isArray(v)&&(v[0]==='interpolate'||v[0]==='interpolate-hcl'||v[0]==='interpolate-lab')){const o=v.slice(0,3);for(let i=3;i<v.length;i+=2)o.push(v[i],num(v[i+1],f));return o}
    if(Array.isArray(v)&&v[0]==='step'){const o=v.slice(0,2);o.push(num(v[2],f));for(let i=3;i<v.length;i+=2)o.push(v[i],num(v[i+1],f));return o}
    if(Array.isArray(v)&&v[0]==='match')return v.map((x,i)=>i>=3&&(i%2===1||i===v.length-1)?num(x,f):x);
    if(Array.isArray(v)&&v[0]==='case')return v.map((x,i)=>i>=2&&(i%2===0||i===v.length-1)?num(x,f):x);
    if(v&&typeof v==='object'&&Array.isArray(v.stops))return Object.assign({},v,{stops:v.stops.map(([z,x])=>[z,typeof x==='number'?f(x):x])});return v}
  return function(layers,dark){return layers.map(L=>{if(!L.paint)return L;const l=JSON.parse(JSON.stringify(L)),p=l.paint,id=l.id||'';
    const road=/road|street|highway|motorway|trunk|primary|secondary|tertiary|minor|service|path|track|rail|bridge|tunnel/i.test(id);
    const water=/water|river|stream|canal/i.test(id);const bound=/boundar|admin/i.test(id);
    if(l.type==='background')p['background-color']=walk(p['background-color'],mapper('fill',dark));
    if(l.type==='fill'){for(const k of['fill-color','fill-outline-color'])if(p[k]!=null)p[k]=walk(p[k],mapper('fill',dark));
      if(p['fill-opacity']!=null)p['fill-opacity']=num(p['fill-opacity'],o=>o+(1-o)*.45)}
    if(l.type==='line'){if(p['line-color']!=null)p['line-color']=walk(p['line-color'],mapper('line',dark,id));
      if(p['line-width']!=null&&(road||water||bound))p['line-width']=num(p['line-width'],w=>w*(water?1.2:1.3));
      if(p['line-opacity']!=null)p['line-opacity']=num(p['line-opacity'],o=>o+(1-o)*.5)}
    if(l.type==='symbol'){if(p['text-color']!=null)p['text-color']=walk(p['text-color'],mapper('text',dark));
      if(p['text-halo-width']!=null)p['text-halo-width']=num(p['text-halo-width'],w=>Math.max(w,1.4));
      if(l.layout?.['text-size']!=null&&/place|city|town|village|label_place|places/i.test(id))l.layout['text-size']=num(l.layout['text-size'],s=>s*1.08)}
    return l})}
})();

  /* ---------- iránytű: 1. koppintás észak felül, 2. koppintás menetirány felül (a térkép forog, előtted az út), 3. vissza ---------- */
  /* mozgás simítása. Az érzékelő zajos és egész fokokra kerekít, a GPS másodpercenként egyszer ad helyet: a célértékhez folyamatosan csúszunk, nem ugrunk.
     glideA: irány (fok): kis eltérésnél lassabb, nagy fordulásnál gyors; a slack foknyi kézremegést nem követi. glideP: helyzet: a két mérés között egyenletesen halad */
  S.glideA=(slack=0)=>{let v=null;return{get:()=>v,reset(){v=null},step(t,dt){if(t==null)return v;if(v==null)return v=(t+360)%360;let d=((t-v+540)%360)-180,a=Math.abs(d);if(a<=slack)return v;
    const tau=a>30?110:a>4?110+(30-a)*6:266+(4-a)*40;d-=Math.sign(d)*slack;return v=(v+d*(1-Math.exp(-Math.min(dt,250)/tau))+360)%360}}};
  S.glideP=()=>{let a=null,b=null,t0=0,T=0,last=0;const at=n=>{if(!b)return null;const k=T?Math.min(1,(n-t0)/T):1;return[a[0]+(b[0]-a[0])*k,a[1]+(b[1]-a[1])*k]};
    return{at,moving:n=>!!b&&n-t0<T,to(p,n){if(b&&b[0]===p[0]&&b[1]===p[1])return;const c=at(n),m=c?Math.hypot((p[0]-c[0])*111320,(p[1]-c[1])*111320*Math.cos(p[0]*Math.PI/180)):1e9,gap=n-last;last=n;
      a=c&&m<80&&gap<6000?c:p;b=p;t0=n;T=a===p?0:Math.max(300,Math.min(1200,gap))}}};
  let mode='free',me=null,hd=null,hdAt=0,wId=null,lastEase=0,gpsHd=null,gpsAt=0,pauseUntil=0,fz=null;
  // csak friss iránynak hiszünk: ha 3 mp-e nem jött iránytű-adat, nincs irány (nem mutatunk megfagyott pászmát, nem zöld a gomb)
  const hdLive=()=>hd!=null&&Date.now()-hdAt<3000,gpsLive=()=>gpsHd!=null&&Date.now()-gpsAt<6000;
  function liveUI(){const b=$('#northBtn');if(!b)return;const live=mode==='head'&&(hdLive()||gpsLive());b.classList.toggle('on',live);b.classList.toggle('wait',mode==='head'&&!live)}
  setInterval(liveUI,1000); // fz: a követés közben kézzel választott nagyítás
  function setMode(m){mode=m;const b=$('#northBtn');if(!b)return;liveUI();
    $('#northIc')&&($('#northIc').innerHTML=m==='head'?'<path d="M12 3 19 20 12 16 5 20z" fill="currentColor"/>':'<circle cx="12" cy="12" r="10"/><path d="m12 5 3 9h-6z" fill="currentColor"/>');
    b.setAttribute('aria-label',m==='head'?'Menetirány felül (koppints: észak felül)':'Észak felül')}
  function follow(){if(mode!=='head'||!me||!S.map||S.followHold?.())return; // followHold: keresés, tervezés, rajzolás közben a térkép nem ugrik el
    const n=Date.now();if(n<pauseUntil||n<(S.camHold||0)||n-lastEase<90)return;const dt=n-lastEase;lastEase=n;
    // navigáció közben az útvonal iránya (az app adja, simítva); különben a GPS iránya mozgás közben, állva az iránytű
    const cur=S.map.getBearing(),H=S.map.getContainer().clientHeight;if(dt>600||fB.get()==null){fB.reset();fB.step(cur,0)}
    const tg=S.navHd?.()??(gpsLive()?gpsHd:hdLive()?hd:null),b=tg==null?cur:fB.step(tg,dt);fP.to(me,n);const c=fP.at(n);
    // navigáció közben a helyzetpont a kokpit fölötti látható rész alsó negyedében legyen (ne tapadjon a kokpithoz), a térkép 40°-ban megdöntve, előre látsz
    const nt=S.navTop?.(),oy=nt?Math.round(nt*.74-H/2):Math.round(H*.22),pt=nt?40:0;
    const z=fz??Math.max(S.map.getZoom(),16),k=[c[0].toFixed(6),c[1].toFixed(6),b.toFixed(1),oy,pt,z].join();if(k===lastK&&n-lastC<1500)return; // nincs mit mozdítani: a térkép pihen
    // az azonos easeId miatt az egymásba érő mozdulatok egyetlen folyamatos mozgásnak számítanak; 2 mp-enként jelzünk mozgásvéget, hogy a rétegek frissüljenek
    const id=n-lastEnd>2000?(lastEnd=n,'seta-k'):'seta-k'+lastEnd;lastK=k;lastC=n;
    S.inFollow=true;try{S.map.easeTo({center:[c[1],c[0]],bearing:b,offset:[0,oy],zoom:z,pitch:pt,duration:260,easing:t=>t,easeId:id,essential:true})}finally{S.inFollow=false}}
  const fB=S.glideA(1),fP=S.glideP();let lastK='',lastC=0,lastEnd=0;
  setInterval(()=>{if(mode==='head'&&!document.hidden)follow()},100);
  function onOri(e){let h=null;if(e.webkitCompassHeading!=null)h=e.webkitCompassHeading;else if(e.absolute&&e.alpha!=null)h=360-e.alpha;if(h==null)return;
    hd=(h+(screen.orientation?.angle||0)+360)%360;hdAt=Date.now();if(!b0){b0=1;liveUI()}}let b0=0;
  // auto: magától indul (az app megnyitásakor, túra betöltésekor)
  async function startHead(auto){if(auto&&S.locOk&&!await S.locOk())return;fz=null;
    // iOS: az iránytű engedélyét csak koppintásra lehet kérni. Induláskor nem kérjük (zavaró): addig csak a helyzetet követjük, a gomb körvonalas; a gombra koppintva jön az engedélykérés
    if(!auto)try{if(window.DeviceOrientationEvent?.requestPermission){const r=await DeviceOrientationEvent.requestPermission();if(r!=='granted')S.toast('Iránytű nélkül a haladási irányt a GPS-ből számoljuk.')}}catch(e){}
    addEventListener('deviceorientationabsolute',onOri);addEventListener('deviceorientation',onOri);
    if(navigator.geolocation&&wId==null)wId=navigator.geolocation.watchPosition(p=>{me=[p.coords.latitude,p.coords.longitude];
      gpsHd=(p.coords.speed>1.2&&p.coords.heading!=null&&!isNaN(p.coords.heading))?p.coords.heading:null;if(gpsHd!=null)gpsAt=Date.now();S.onMe?.(me[0],me[1],p.coords.accuracy,gpsLive()?gpsHd:hdLive()?hd:null);follow()},
      e=>S.toast('Nincs helyadat: '+e.message),{enableHighAccuracy:true,maximumAge:2000});
    setMode('head');if(!auto)S.toast('Menetirány felül: a térkép veled fordul, előtted az út.',3000)}
  function stopHead(){removeEventListener('deviceorientationabsolute',onOri);removeEventListener('deviceorientation',onOri);hd=null;gpsHd=null;b0=0;
    if(wId!=null){navigator.geolocation.clearWatch(wId);wId=null}setMode('free')}
  S.heading=()=>mode==='head';
  S.hd=()=>gpsLive()?gpsHd:hdLive()?hd:null;S.cmp=()=>hdLive()?hd:null;
  // követés (menetirány felül) kikapcsolása kívülről, pl. a „túra egészben” gombnál
  S.stopFollow=()=>{if(mode==='head')stopHead()};
  // követés bekapcsolása kívülről (aktív túra „Követés” gombja); ha már követ, visszaugrik a helyzetedre
  /* iOS (főleg telepített PWA-ban) a zsebmód, a képernyőzár vagy a háttérből visszatérés után néha „elgörgeti” a dokumentumot,
     bár az overflow:hidden. Ilyenkor a gombok a helyükön látszanak, de az érintés máshová esik (a hangot az iránytű kapcsolja,
     vagy semmi sem reagál). Minden ilyen alkalom után visszaállítjuk a görgetést. */
  /* iOS (telepített PWA) hiba: a billentyűzet első megnyitása után a látható terület alul beszűkül és nem nő vissza,
     a lent rögzített elemek feljebb úsznak, alattuk üres sáv marad. Ha a terület kisebb a képernyőnél, egy teljes magasságú
     elem (a térkép) ki-be kapcsolásával újraszámoltatjuk a nézetet. */
  // a térkép mindig a teljes kijelzőt töltse ki (induláskor és módváltás után az iOS később adja meg a végleges méretet)
  S.mapFit=()=>{const f=()=>{try{S.map?.resize()}catch(e){}};[250,800,2000,4000].forEach(ms=>setTimeout(f,ms));try{visualViewport?.addEventListener('resize',f)}catch(e){}
    addEventListener('pageshow',()=>{setTimeout(f,150);setTimeout(f,900)});document.addEventListener('visibilitychange',()=>{if(!document.hidden)setTimeout(f,200)})};
  // billentyűzet: ha egy lapon belül gépelünk, a lap a képernyő TETEJÉRE ugrik (még a billentyűzet nyílása előtt, már az érintéskor),
  // és a magassága a billentyűzet fölötti látható rész. Így az iOS nem görgeti el az oldalt a beviteli mező miatt, és nem ugrál:
  // a lap felső széle a biztonsági sáv (kamerasziget, óra) alatt marad, alja a billentyűzet fölött.
  {let kbSh=null;const vv=window.visualViewport;
    const fit=()=>{if(!kbSh)return;const off=vv?Math.max(0,vv.offsetTop):0,h=vv?vv.height:innerHeight;
      kbSh.style.top=`calc(env(safe-area-inset-top) + ${Math.round(6+off)}px)`;kbSh.style.maxHeight=`calc(${Math.round(h-14)}px - env(safe-area-inset-top))`};
    // a lap aljára tapadó gombsor (Felvétel, Zsebmód…) is takar: a mezőnek e fölé kell kerülnie
    const barH=(sh,el)=>{let m=0;const sb=sh.getBoundingClientRect();for(const x of sh.querySelectorAll('*')){if(!x.offsetHeight||x.contains(el))continue;const c=getComputedStyle(x);if(c.position!=='sticky'||c.bottom==='auto')continue;m=Math.max(m,sb.bottom-x.getBoundingClientRect().top)}return m<sb.height*.6?m:0};
    const show=el=>{try{if(!kbSh)return;const r=el.getBoundingClientRect(),s=kbSh.getBoundingClientRect(),vh=vv?vv.height+vv.offsetTop:innerHeight,bot=Math.min(s.bottom-barH(kbSh,el),vh)-16,top=s.top+56;
      if(r.bottom>bot)kbSh.scrollBy({top:r.bottom-bot});else if(r.top<top)kbSh.scrollBy({top:r.top-top})}catch(_){}};
    const typing=el=>/^(INPUT|TEXTAREA)$/.test(el?.tagName)&&!/^(checkbox|radio|range|button|file|submit)$/.test(el.type);
    const grab=el=>{const sh=el?.closest?.('.sheet');if(!sh||!typing(el))return;if(kbSh&&kbSh!==sh)drop(kbSh);kbSh=sh;S.kb=true;sh.style.transition='none';
      if(sh.classList.contains('peek')&&!sh.classList.contains('full')){sh.classList.add('full');S.grabLbl?.(sh)}sh.classList.add('kbtop');fit()};
    const drop=k=>{k.classList.remove('kbtop');k.style.top='';k.style.maxHeight='';setTimeout(()=>{k.style.transition=''},60)};
    // (érintéskor nem mozdítjuk: a lap az ujj alól elugorva a koppintás máshova, pl. a térképre eshet, és az bezárja a lapot)
    document.addEventListener('focusin',e=>{grab(e.target);if(kbSh){[0,120,350,650].forEach(ms=>setTimeout(()=>{fit();if(ms>=350&&document.activeElement===e.target)show(e.target)},ms))}});
    document.addEventListener('focusout',()=>{if(!kbSh)return;setTimeout(()=>{if(!kbSh)return;const a=document.activeElement;if(a&&kbSh.contains(a)&&typing(a))return;drop(kbSh);kbSh=null;S.kb=false},160)});
    // a billentyűzet végleges magassága később is megérkezhet: ilyenkor újra láthatóvá tesszük a mezőt
    let vh0=0;vv?.addEventListener('resize',()=>{fit();if(kbSh&&Math.abs(vv.height-vh0)>20){vh0=vv.height;const a=document.activeElement;if(typing(a))requestAnimationFrame(()=>show(a))}});vv?.addEventListener('scroll',fit)}
  let vpPeak=innerHeight;
  const vpFull=()=>{const p=innerHeight>innerWidth;return p?Math.max(screen.width,screen.height):Math.min(screen.width,screen.height)};
  const vpSA=()=>{try{return matchMedia('(display-mode: standalone)').matches||navigator.standalone}catch(e){return false}};
  S.vpRestore=()=>{if(!vpSA())return;const ref=Math.max(vpPeak,vpFull());if(ref-innerHeight<=4)return;
    if(/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName))return;
    const m=document.getElementById('map');if(!m)return;const st=m.style.display;m.style.display='none';void m.offsetHeight;m.style.display=st;
    setTimeout(()=>{try{S.map?.resize()}catch(e){}},50)};
  addEventListener('resize',()=>{vpPeak=Math.max(vpPeak,innerHeight)});
  document.addEventListener('focusout',e=>{if(/^(INPUT|TEXTAREA|SELECT)$/.test(e.target?.tagName))setTimeout(S.vpRestore,140)});
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')setTimeout(S.vpRestore,200)});
  addEventListener('pageshow',()=>setTimeout(S.vpRestore,300));setTimeout(()=>S.vpRestore(),800);
  S.fixView=()=>{if(S.kb)return;const f=()=>{try{if(scrollX||scrollY)scrollTo(0,0);const d=document.scrollingElement||document.documentElement;d.scrollTop=0;d.scrollLeft=0;document.body.scrollTop=0;document.body.scrollLeft=0}catch(e){}};
    f();requestAnimationFrame(f);setTimeout(f,120);setTimeout(f,400)};
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')S.fixView()});
  addEventListener('pageshow',()=>S.fixView());addEventListener('orientationchange',()=>setTimeout(S.fixView,300));
  window.visualViewport?.addEventListener('resize',()=>S.fixView());
  document.addEventListener('focusout',e=>{if(/^(INPUT|TEXTAREA|SELECT)$/.test(e.target?.tagName))setTimeout(S.fixView,60)});
  // zsebmód-réteg: kilépés dupla koppintással. Az érintést magunk kezeljük (preventDefault), így nincs nagyítás,
  // és a második koppintásból nem lesz „szellem-kattintás” az alatta lévő gombra.
  S.pocket=(el,onExit)=>{let last=0;const exit=()=>{el.classList.remove('on');S.fixView();onExit?.()};
    el.addEventListener('touchend',e=>{e.preventDefault();const n=Date.now();if(n-last<450){last=0;setTimeout(exit,60)}else last=n},{passive:false});
    el.addEventListener('touchstart',e=>e.preventDefault(),{passive:false});
    el.addEventListener('click',()=>{const n=Date.now();if(n-last<450){last=0;exit()}else last=n})};
  S.startFollow=auto=>{if(mode!=='head')startHead(auto);else{pauseUntil=0;follow()}};

  /* ---------- iránytű-ablak: az iránytű gomb hosszú nyomására áttetsző lapon nagy iránytű, koordináta, pontosság, magasság, napkelte/napnyugta ---------- */
  const CARD=['É','ÉK','K','DK','D','DNY','NY','ÉNY'],card=h=>CARD[Math.round(h/45)%8];
  function sunTimes(d,lat,lon){const rad=Math.PI/180,J0=Date.UTC(d.getFullYear(),d.getMonth(),d.getDate(),12)/864e5+2440587.5,n=Math.round(J0-2451545+.0008),Js=n-lon/360,
      M=(357.5291+.98560028*Js)%360,C=1.9148*Math.sin(M*rad)+.02*Math.sin(2*M*rad)+.0003*Math.sin(3*M*rad),L=(M+C+282.9372)%360,
      Jt=2451545+Js+.0053*Math.sin(M*rad)-.0069*Math.sin(2*L*rad),sd=Math.sin(L*rad)*Math.sin(23.4397*rad),cd=Math.cos(Math.asin(sd)),
      cw=(Math.sin(-.833*rad)-Math.sin(lat*rad)*sd)/(Math.cos(lat*rad)*cd);if(cw<-1||cw>1)return null;const w=Math.acos(cw)/rad,dt=J=>new Date((J-2440587.5)*864e5);
    return{rise:dt(Jt-w/360),set:dt(Jt+w/360)}}
  const hm=t=>t.toLocaleTimeString('hu-HU',{hour:'numeric',minute:'2-digit'});
  function dialSvg(){let t='';for(let a=0;a<360;a+=2){const L=a%30===0?12:a%10===0?8:4,r1=80,r2=80-L,s=Math.sin(a*Math.PI/180),c=-Math.cos(a*Math.PI/180);
      t+=`<line x1="${(s*r1).toFixed(2)}" y1="${(c*r1).toFixed(2)}" x2="${(s*r2).toFixed(2)}" y2="${(c*r2).toFixed(2)}" stroke="#e9eef2" stroke-width="${a%10===0?1.4:.7}"/>`}
    for(let a=0;a<360;a+=30)t+=`<text x="0" y="-88" transform="rotate(${a})" text-anchor="middle" dominant-baseline="middle" font-size="10.5" fill="#2a3138" font-weight="600">${a}</text>`;
    const cl=[['É',0,'#ff6b66'],['K',90,'#e9eef2'],['D',180,'#e9eef2'],['NY',270,'#e9eef2']].map(([s,a,c])=>{const x=Math.sin(a*Math.PI/180)*56,y=-Math.cos(a*Math.PI/180)*56;
      return`<text x="${x.toFixed(1)}" y="${y.toFixed(1)}" transform="rotate(${a} ${x.toFixed(1)} ${y.toFixed(1)})" text-anchor="middle" dominant-baseline="middle" font-size="16" fill="${c}" font-weight="600">${s}</text>`}).join('');
    return`<svg viewBox="-112 -118 224 230" aria-hidden="true"><circle r="109" fill="rgba(140,140,140,.55)"/><circle r="100" fill="#f3f6f8"/><circle r="81" fill="#2b3a48"/>
      <g id="cmpRot">${t}${cl}<path d="M0 -50 L10 -2 L-10 -2 Z" fill="#cfd5db"/><path d="M0 50 L10 2 L-10 2 Z" fill="#cfd5db"/><path d="M0 -50 L6.2 -20 L-6.2 -20 Z" fill="#e5322d"/><path d="M0 50 L6.2 20 L-6.2 20 Z" fill="#1c6fe8"/><circle r="5" fill="#3a4651" stroke="#cfd5db" stroke-width="1.5"/></g>
      <line x1="0" y1="-116" x2="0" y2="-101" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/></svg>`}
  let cm=null,cmW=null,cmRot=0,cmLast=null,cmPos=null;
  function cmOri(e){let h=null;if(e.webkitCompassHeading!=null)h=e.webkitCompassHeading;else if(e.absolute&&e.alpha!=null)h=360-e.alpha;if(h==null||!cm)return;
    h=(h+(screen.orientation?.angle||0)+360)%360;
    if(cmLast==null){cmF.reset();cmT=0}cmLast=h;if(!cmRaf)cmRaf=requestAnimationFrame(cmStep)}
  // képkockánként, simítva forgatjuk a számlapot
  const cmF=S.glideA(0);let cmRaf=0,cmT=0;
  function cmStep(t){cmRaf=0;if(!cm||cm.hidden||cmLast==null)return;const v=cmF.step(cmLast,cmT?t-cmT:0);cmT=t;cmRot=-v;$('#cmpRot').style.transform=`rotate(${cmRot.toFixed(2)}deg)`;
    const x=`${Math.round(v)%360}° ${card(v)}`,d=$('#cmpDeg');if(d.textContent!==x)d.textContent=x;if(Math.abs(((cmLast-v+540)%360)-180)>.05)cmRaf=requestAnimationFrame(cmStep);else cmT=0}
  function cmInfo(){if(!cmPos)return;const c=cmPos.coords;$('#cmpLL').textContent=`${c.latitude.toFixed(6)}, ${c.longitude.toFixed(6)}`;
    $('#cmpAcc').textContent=Math.round(c.accuracy)+' m';$('#cmpAlt').textContent=c.altitude!=null&&!isNaN(c.altitude)?Math.round(c.altitude)+' m':'–';
    const now=new Date(),t=sunTimes(now,c.latitude,c.longitude);
    if(!t){$('#cmpSun').textContent='–';return}
    const tm=sunTimes(new Date(now.getTime()+864e5),c.latitude,c.longitude);
    const [ic,lab,at]=now<t.rise?['↑','Napkelte',t.rise]:now<t.set?['↓','Napnyugta',t.set]:['↑','Napkelte holnap',tm.rise];
    $('#cmpSun').textContent=`${ic} ${hm(at)}`;$('#cmpSun').parentElement.title=lab;$('#cmpSunL').textContent=lab}
  function cmBuild(){if(cm)return cm;cm=document.createElement('div');cm.id='cmpM';cm.className='cmpm';cm.hidden=true;cm.setAttribute('role','dialog');cm.setAttribute('aria-label','Iránytű');
    cm.innerHTML=`<button class="rb cmp-x" aria-label="Bezárás"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg></button>
      <div class="cmp-deg" id="cmpDeg" aria-live="polite">–</div><div class="cmp-dial">${dialSvg()}</div>
      <div class="cmp-ll" id="cmpLL">Helyzet keresése…</div>
      <div class="cmp-row"><span title="GPS-pontosság"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/></svg><b id="cmpAcc">–</b></span>
        <span title="Tengerszint feletti magasság (GPS)"><svg viewBox="0 0 24 24"><path d="m3 18 6-9 4 6 3-4 5 7z"/></svg><b id="cmpAlt">–</b></span>
        <span><svg viewBox="0 0 24 24"><path d="M4 18h16M7 14a5 5 0 0 1 10 0M12 4v3M5.6 7.6l1.4 1.4M18.4 7.6 17 9"/></svg><b id="cmpSun">–</b><small id="cmpSunL"></small></span></div>
      <div class="cmp-btns"><button class="cmp-me" id="cmpMe"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/></svg>Saját helyzet</button>${S.onShare?'<button class="cmp-me" id="cmpShr"><svg viewBox="0 0 24 24"><circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="m8.59 13.51 6.83 3.98M15.41 6.51l-6.82 3.98"/></svg>Megosztás</button>':''}</div>`;
    document.body.appendChild(cm);
    cm.addEventListener('click',e=>{if(e.target===cm||e.target.closest('.cmp-x'))cmClose()});
    cm.querySelector('#cmpMe').onclick=()=>{cmClose();$('#locBtn')?.click()};cm.querySelector('#cmpShr')&&(cm.querySelector('#cmpShr').onclick=()=>{S.onShare()});return cm}
  function cmOpen(){cmBuild();cm.hidden=false;requestAnimationFrame(()=>cm.classList.add('on'));cmLast=null;
    if(navigator.geolocation&&cmW==null)cmW=navigator.geolocation.watchPosition(p=>{cmPos=p;cmInfo()},e=>{$('#cmpLL').textContent='Nincs helyadat: '+e.message},{enableHighAccuracy:true,maximumAge:3000,timeout:20000})}
  let cmBusy=false;async function cmSensors(){if(cmBusy)return;cmBusy=true;setTimeout(()=>cmBusy=false,1600);try{if(window.DeviceOrientationEvent?.requestPermission){const r=await DeviceOrientationEvent.requestPermission();if(r!=='granted'){$('#cmpDeg').innerHTML='<small class="cmp-msg">Nincs iránytű-engedély. Az iPhone-on: zárd be és nyisd meg újra az appot, majd engedélyezd.</small>';return}}}catch(e){}
    addEventListener('deviceorientationabsolute',cmOri);addEventListener('deviceorientation',cmOri);
    setTimeout(()=>{if(cm&&!cm.hidden&&cmLast==null){$('#cmpDeg').innerHTML='<button class="cmp-on" id="cmpOn">Iránytű bekapcsolása</button>';$('#cmpOn').onclick=e=>{e.stopPropagation();$('#cmpDeg').textContent='…';cmSensors()}}},1500)}
  function cmClose(){if(!cm)return;cm.classList.remove('on');setTimeout(()=>cm.hidden=true,220);removeEventListener('deviceorientationabsolute',cmOri);removeEventListener('deviceorientation',cmOri);
    if(cmW!=null){navigator.geolocation.clearWatch(cmW);cmW=null}}
  addEventListener('keydown',e=>{if(e.key==='Escape'&&cm&&!cm.hidden)cmClose()});
  // hosszú nyomás: 550 ms után nyílik; a felengedés (kattintás) már felhasználói mozdulat, ott kérjük az iOS iránytű-engedélyt
  function longPress(nb){let t=0,fired=false,x0=0,y0=0;
    nb.addEventListener('pointerdown',e=>{fired=false;x0=e.clientX;y0=e.clientY;clearTimeout(t);t=setTimeout(()=>{fired=true;navigator.vibrate?.(15);cmOpen();
      // amíg az ujj lent van, az ablak átengedi az eseményeket: így a felengedéskor a gomb kapja a kattintást (ez kell az iOS iránytű-engedélyhez)
      cm.style.pointerEvents='none';addEventListener('pointerup',()=>setTimeout(()=>{cm.style.pointerEvents=''},60),{once:true})},550)});
    nb.addEventListener('pointermove',e=>{if(Math.hypot(e.clientX-x0,e.clientY-y0)>12)clearTimeout(t)});
    ['pointerup','pointercancel','pointerleave'].forEach(ev=>nb.addEventListener(ev,()=>clearTimeout(t)));
    nb.addEventListener('contextmenu',e=>e.preventDefault());
    nb.addEventListener('touchend',()=>{if(fired)cmSensors()});
    nb.addEventListener('click',e=>{if(!fired)return;fired=false;e.preventDefault();e.stopImmediatePropagation();cmSensors()},{capture:true})}
  S.compass={open:()=>{cmOpen();cmSensors()},close:cmClose};

  function mapParts(){const M=S.map;
    // nagyítás koppintással (kesztyűben a két ujjas csippentés nehéz): + / − gombpár a jobb oldali oszlop alján
    {const rc=$('#rcol');if(rc&&!$('#zoomPair')){const z=document.createElement('div');z.id='zoomPair';z.className='fab';z.setAttribute('role','group');z.setAttribute('aria-label','Nagyítás');
      z.innerHTML='<button class="rb" id="zIn" aria-label="Nagyítás"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg></button><button class="rb" id="zOut" aria-label="Kicsinyítés"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14"/></svg></button>';
      rc.appendChild(z);const zb=d=>{const t=Math.max(2,Math.min(20,(mode==='head'&&fz!=null?fz:M.getZoom())+d));if(mode==='head'){fz=t;pauseUntil=Date.now()+350}M.easeTo({zoom:t,duration:300})};$('#zIn').onclick=()=>zb(1);$('#zOut').onclick=()=>zb(-1)}}
    // a térképforrások („i”) mindig becsukva induljanak
    const shut=()=>document.querySelectorAll('.maplibregl-ctrl-attrib.maplibregl-compact-show').forEach(e=>{e.classList.remove('maplibregl-compact-show');e.removeAttribute('open')});
    M.on('load',shut);M.on('styledata',()=>setTimeout(shut,0));setTimeout(shut,500);
    const nb=$('#northBtn');
    if(nb)longPress(nb);
    if(nb)nb.onclick=()=>{if(mode==='head'&&!b0&&window.DeviceOrientationEvent?.requestPermission&&!nb._ask){nb._ask=1;pauseUntil=0;DeviceOrientationEvent.requestPermission().then(r=>{if(r!=='granted')S.toast('Iránytű nélkül a haladási irányt mozgás közben a GPS-ből számoljuk.',4500)}).catch(()=>{});return}
      if(mode==='head'){stopHead();M.easeTo({bearing:0,pitch:0,duration:400});S.toast('Észak felül',1500)}
      else if(Math.abs(M.getBearing())>1||M.getPitch()>1){M.easeTo({bearing:0,pitch:0,duration:400})}
      else startHead()};
    M.on('rotate',()=>{const ic=$('#northIc');if(!ic)return;if(mode==='head'){ic.style.transform='';ic._r=0;return}const t=-M.getBearing(),p=ic._r||0;ic._r=p+(((t-p)%360+540)%360-180);ic.style.transform=`rotate(${ic._r}deg)`});
    // játék közben (S.keepFollow) a térkép elhúzása csak szünetelteti a követést: 10 mp múlva visszaáll a helyzetedre
    // nagyítás (csippentés, gomb) nem kapcsolja ki a követést: a választott nagyítás megmarad. Csak egyujjas, érdemi (≥60 px) elhúzás kapcsolja ki;
    // a csippentés elején gyakran egy ujj ér le előbb, abból is „elhúzás” lesz: ezt a végén a megtett út és az ujjak száma alapján szűrjük
    let dg=null;const nT=e=>e?.originalEvent?.touches?.length||0;
    M.on('dragstart',e=>{if(mode!=='head'||!e.originalEvent)return;const c=M.project(M.getCenter());dg={x:c.x,y:c.y,multi:nT(e)>1,c0:M.getCenter()};pauseUntil=Date.now()+60000});
    M.on('drag',e=>{if(dg&&nT(e)>1)dg.multi=true});
    M.on('dragend',()=>{if(!dg||mode!=='head')return;const p=M.project(dg.c0),c=M.project(M.getCenter()),moved=Math.hypot(c.x-p.x,c.y-p.y),multi=dg.multi;dg=null;
      if(multi||moved<60){pauseUntil=Date.now()+300;return}
      if(S.keepFollow?.()){pauseUntil=Date.now()+10000;S.toast('A követés 10 mp múlva folytatódik',1500)}else{pauseUntil=0;stopHead();S.toast('Követés kikapcsolva',1500)}});
    M.on('zoomstart',e=>{if(mode==='head'&&e.originalEvent)pauseUntil=Math.max(pauseUntil,Date.now()+1500)});
    M.on('zoomend',e=>{if(mode==='head'&&e.originalEvent){fz=M.getZoom();if(!dg)pauseUntil=Date.now()+300}});
    const lb=$('#locBtn');
    if(lb)lb.onclick=()=>{if(!navigator.geolocation){S.toast('Ez a böngésző nem ad helyadatot.');return}
      S.toast('Helyzet keresése…');navigator.geolocation.getCurrentPosition(p=>{me=[p.coords.latitude,p.coords.longitude];S.onMe?.(me[0],me[1],p.coords.accuracy);
        M.flyTo({center:[me[1],me[0]],zoom:Math.max(M.getZoom(),15)});S.toast('')},e=>S.toast('Nincs helyadat: '+e.message),{enableHighAccuracy:true,timeout:15000,maximumAge:30000})};
    if($('#wxChip')){$('#wxChip').onclick=()=>S.toggle('wx');
      M.on('load',()=>wxLoad());let t=0;M.on('moveend',()=>{clearTimeout(t);t=setTimeout(()=>wxLoad(),1500)});setInterval(()=>wxLoad(),30*6e4);
      if(M.loaded())wxLoad()}}

  /* ---------- időjárás a térkép közepén (Open-Meteo, kulcs nélkül; a hely két tizedesre kerekítve megy ki) ---------- */
  // időjárás-ikonok: Lucide (ISC licenc), az időjárás szerint színezve; éjjel hold
  const WXP={"sun":"M8.0 12.0a4.0 4.0 0 1 0 8.0 0a4.0 4.0 0 1 0 -8.0 0M12 2v2M12 20v2m4.93 4.93 1.41 1.41m17.66 17.66 1.41 1.41M2 12h2M20 12h2m6.34 17.66-1.41 1.41m19.07 4.93-1.41 1.41","moon":"M20.985 12.486a9 9 0 1 1-9.473-9.472c.405-.022.617.46.402.803a6 6 0 0 0 8.268 8.268c.344-.215.825-.004.803.401","cloud-sun":"M12 2v2m4.93 4.93 1.41 1.41M20 12h2m19.07 4.93-1.41 1.41M15.947 12.65a4 4 0 0 0-5.925-4.128M13 22H7a5 5 0 1 1 4.9-6H13a3 3 0 0 1 0 6Z","cloud-moon":"M13 16a3 3 0 0 1 0 6H7a5 5 0 1 1 4.9-6zM18.376 14.512a6 6 0 0 0 3.461-4.127c.148-.625-.659-.97-1.248-.714a4 4 0 0 1-5.259-5.26c.255-.589-.09-1.395-.716-1.248a6 6 0 0 0-4.594 5.36","cloud":"M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z","fog":"M4 14.899A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 2.5 8.242M16 17H7M17 21H9","drizzle":"M4 14.899A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 2.5 8.242M8 19v1M8 14v1M16 19v1M16 14v1M12 21v1M12 16v1","rain":"M4 14.899A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 2.5 8.242M16 14v6M8 14v6M12 16v6","snow":"m10 20-1.25-2.5L6 18M10 4 8.75 6.5 6 6m14 20 1.25-2.5L18 18m14 4 1.25 2.5L18 6m17 21-3-6h-4m17 3-3 6 1.5 3M2 12h6.5L10 9m20 10-1.5 2 1.5 2M22 12h-6.5L14 15m4 10 1.5 2L4 14m7 21 3-6-1.5-3m7 3 3 6h4","shower":"M12 2v2m4.93 4.93 1.41 1.41M20 12h2m19.07 4.93-1.41 1.41M15.947 12.65a4 4 0 0 0-5.925-4.128M3 20a5 5 0 1 1 8.9-4H13a3 3 0 0 1 2 5.24M11 20v2M7 19v2","snowshower":"M4 14.899A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 2.5 8.242M8 15h.01M8 19h.01M12 17h.01M12 21h.01M16 15h.01M16 19h.01","storm":"M6 16.326A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 .5 8.973m13 12-3 5h4l-3 5"},WXC={sun:'#F2A900',moon:'#C7B9FF','cloud-sun':'#F2A900','cloud-moon':'#A9B6FF',cloud:'#8FA3B8',fog:'#94A3B8',drizzle:'#4FA3E0',rain:'#2F80D1',snow:'#7CC8F2',shower:'#2F80D1',snowshower:'#7CC8F2',storm:'#8B5CF6'};
  const wxSvg=(k,sz=22)=>`<svg viewBox="0 0 24 24" width="${sz}" height="${sz}" aria-hidden="true" fill="none" stroke="${WXC[k]}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="display:block"><path d="${WXP[k]}"/></svg>`;
  const WMOk=(c,day=1)=>c===0?(day?'sun':'moon'):c<=2?(day?'cloud-sun':'cloud-moon'):c===3?'cloud':c<=48?'fog':c<=57?'drizzle':c<=67?'rain':c<=77?'snow':c<=82?'shower':c<=86?'snowshower':'storm';
  const WMO=(c,day=1,sz)=>[wxSvg(WMOk(c,day),sz),c===0?(day?'derült':'tiszta ég'):c<=2?'gyengén felhős':c===3?'borult':c<=48?'köd':c<=57?'szitálás':c<=67?'eső':c<=77?'havazás':c<=82?'zápor':c<=86?'hózápor':'zivatar'];
  let WX=null,wxAt=null,wxBusy=false;
  // időjárás: kikapcsolva (nem kérdezünk le külső szolgáltatást – adatvédelmi döntés)
  async function wxLoad(force){return;if(wxBusy||!S.map)return;const c=S.map.getCenter(),la=+c.lat.toFixed(2),lo=+c.lng.toFixed(2);
    if(!force&&WX&&wxAt&&Date.now()-wxAt.t<30*6e4&&hav([wxAt.la,wxAt.lo],[la,lo])<8000)return;
    wxBusy=true;try{const r=await fetch(`https://api.open-meteo.com/v1/forecast?latitude=${la}&longitude=${lo}&current=temperature_2m,apparent_temperature,weather_code,is_day,wind_speed_10m,precipitation&hourly=temperature_2m,precipitation_probability,weather_code,is_day&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,sunrise,sunset&timezone=auto&forecast_days=3`);
      if(!r.ok)throw new Error('HTTP '+r.status);WX=await r.json();wxAt={t:Date.now(),la,lo};
      $('#wxIc').innerHTML=WMO(WX.current.weather_code,WX.current.is_day??1)[0];$('#wxT').textContent=Math.round(WX.current.temperature_2m)+'°';$('#wxChip').hidden=false;if(S.cur==='wx')wxRender()}
    catch(e){if(!WX)$('#wxChip').hidden=true}finally{wxBusy=false}}
  function wxRender(){const b=$('#wxBody');if(!b)return;if(!WX){b.innerHTML='<p class="wxnote">Az időjárás most nem érhető el.</p>';return}
    const C=WX.current,[ic,tx]=WMO(C.weather_code,C.is_day??1,44),H=WX.hourly,now=Date.now(),hm=s=>s.slice(11,16);
    let i0=H.time.findIndex(t=>new Date(t).getTime()>=now-36e5);if(i0<0)i0=0;
    const hrs=H.time.slice(i0,i0+12).map((t,k)=>{const i=i0+k;return`<div><b>${hm(t)}</b><span>${WMO(H.weather_code[i],H.is_day?.[i]??1,24)[0]}</span>${Math.round(H.temperature_2m[i])}°<br><small>${H.precipitation_probability[i]??0}%</small></div>`}).join('');
    const D=WX.daily,dn=t=>new Date(t+'T12:00').toLocaleDateString('hu-HU',{weekday:'long'});
    b.innerHTML=`<div class="wxnow"><span class="big">${ic}</span><div><b>${Math.round(C.temperature_2m)}°</b><div>${tx}, hőérzet ${Math.round(C.apparent_temperature)}°</div><div class="wxnote">Szél ${Math.round(C.wind_speed_10m)} km/h${C.precipitation?` · csapadék ${C.precipitation} mm`:''}</div></div></div>
      <div class="wxh">${hrs}</div>
      <ul class="wxd">${D.time.map((t,i)=>`<li><b>${i?dn(t):'Ma'}</b><span>${WMO(D.weather_code[i],1,24)[0]}</span><span class="mt">${D.precipitation_probability_max[i]??0}% · ${D.precipitation_sum[i]} mm</span><span>${Math.round(D.temperature_2m_min[i])}° / <b>${Math.round(D.temperature_2m_max[i])}°</b></span></li>`).join('')}</ul>
      <p class="wxnote">Napkelte ${hm(D.sunrise[0])}, napnyugta ${hm(D.sunset[0])}. A térkép közepére vonatkozik (Open-Meteo).</p>`}
})();
