/* Közös térképes keret (Túraterv és Nyomozás): lapok, rövid értesítés, időjárás, kétállású iránytű, csak-térkép nézet, fülváltás jelzése.
   Használat: Shell.init({map, onMe:(lat,lon)=>…, onOpen:{kulcs:()=>…}}). A lapok azonosítója: id="sh-<kulcs>". */
(function(){
  const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
  const hav=(a,b)=>{const R=6371e3,r=x=>x*Math.PI/180,dl=r(b[0]-a[0]),dn=r(b[1]-a[1]);const h=Math.sin(dl/2)**2+Math.cos(r(a[0]))*Math.cos(r(b[0]))*Math.sin(dn/2)**2;return 2*R*Math.asin(Math.sqrt(h))};
  const S=window.Shell={cur:'',onOpen:{},onClose:null,map:null,
    open(k){if(!k){S.close();return}const el=document.getElementById('sh-'+k);if(!el)return;
      $$('.sheet.on').forEach(x=>{if(x!==el)x.classList.remove('on')});el.classList.add('on');if(S.cur!==k)el.scrollTop=0;S.cur=k;$('#sheetBg')?.classList.add('on');
      const keys=$$('#tabbar [data-sh]:not([data-home])').map(b=>b.dataset.sh);
      $$('#tabbar [data-sh]').forEach(b=>b.classList.toggle('on',b.dataset.sh===k||(b.hasAttribute('data-home')&&!keys.includes(k))));
      $$('#pills [data-sh]').forEach(b=>b.classList.toggle('on',b.dataset.sh===k));
      S.onOpen[k]?.();if(k==='wx')wxRender()},
    close(){$$('.sheet.on').forEach(x=>x.classList.remove('on'));const was=S.cur;S.cur='';$('#sheetBg')?.classList.remove('on');
      $$('#tabbar [data-sh]').forEach(b=>b.classList.toggle('on',b.hasAttribute('data-home')));$$('#pills [data-sh]').forEach(b=>b.classList.remove('on'));S.onClose?.(was)},
    toggle(k){S.cur===k?S.close():S.open(k)},
    toast(t,ms=4500){const el=$('#tst');if(!el)return;clearTimeout(S._tt);if(!t){el.hidden=true;return}el.textContent=t;el.hidden=false;S._tt=setTimeout(()=>el.hidden=true,ms)},
    dark(){return window.AppTheme?AppTheme.isDark():matchMedia('(prefers-color-scheme: dark)').matches},
    init(o){S.map=o.map;S.onMe=o.onMe;Object.assign(S.onOpen,o.onOpen||{});wire();if(S.map)mapParts()}};

  function wire(){
    $$('[data-sh]').forEach(b=>b.addEventListener('click',()=>{const k=b.dataset.sh;if(!k){S.close();return}S.toggle(k)}));
    $$('[data-close]').forEach(b=>b.onclick=()=>S.close());
    $('#sheetBg')&&($('#sheetBg').onclick=()=>S.close());
    addEventListener('keydown',e=>{if(e.key==='Escape')S.close()});
    // lefelé húzással is bezárható, ha a lap tetején vagyunk
    $$('.sheet').forEach(sh=>{let y0=null;sh.addEventListener('touchstart',e=>{y0=sh.scrollTop<=0?e.touches[0].clientY:null},{passive:true});
      sh.addEventListener('touchmove',e=>{if(y0==null)return;const dy=e.touches[0].clientY-y0;if(dy>0)sh.style.transform=`translateY(${dy}px)`},{passive:true});
      sh.addEventListener('touchend',e=>{if(y0==null)return;const dy=e.changedTouches[0].clientY-y0;sh.style.transform='';y0=null;if(dy>110)S.close()})});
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

  /* ---------- iránytű: 1. koppintás észak felül, 2. koppintás menetirány felül (a térkép forog, előtted az út), 3. vissza ---------- */
  let mode='free',me=null,hd=null,wId=null,lastEase=0,gpsHd=null;
  function setMode(m){mode=m;const b=$('#northBtn');if(!b)return;b.classList.toggle('on',m==='head');
    $('#northIc')&&($('#northIc').innerHTML=m==='head'?'<path d="M12 3 19 20 12 16 5 20z" fill="currentColor"/>':'<circle cx="12" cy="12" r="10"/><path d="m12 5 3 9h-6z" fill="currentColor"/>');
    b.setAttribute('aria-label',m==='head'?'Menetirány felül (koppints: észak felül)':'Észak felül')}
  function follow(){if(mode!=='head'||!me||!S.map)return;const n=Date.now();if(n-lastEase<250)return;lastEase=n;
    const b=gpsHd!=null?gpsHd:hd,H=S.map.getContainer().clientHeight;
    S.map.easeTo({center:[me[1],me[0]],bearing:b??S.map.getBearing(),offset:[0,Math.round(H*.22)],zoom:Math.max(S.map.getZoom(),16),pitch:0,duration:300})}
  function onOri(e){let h=null;if(e.webkitCompassHeading!=null)h=e.webkitCompassHeading;else if(e.absolute&&e.alpha!=null)h=360-e.alpha;if(h==null)return;
    hd=(h+(screen.orientation?.angle||0)+360)%360;follow()}
  async function startHead(){
    try{if(window.DeviceOrientationEvent?.requestPermission){const r=await DeviceOrientationEvent.requestPermission();if(r!=='granted')S.toast('Iránytű nélkül a haladási irányt a GPS-ből számoljuk.')}}catch(e){}
    addEventListener('deviceorientationabsolute',onOri);addEventListener('deviceorientation',onOri);
    if(navigator.geolocation&&wId==null)wId=navigator.geolocation.watchPosition(p=>{me=[p.coords.latitude,p.coords.longitude];
      gpsHd=(p.coords.speed>1.2&&p.coords.heading!=null&&!isNaN(p.coords.heading))?p.coords.heading:null;S.onMe?.(me[0],me[1]);follow()},
      e=>S.toast('Nincs helyadat: '+e.message),{enableHighAccuracy:true,maximumAge:2000});
    setMode('head');S.toast('Menetirány felül: a térkép veled fordul, előtted az út.',3000)}
  function stopHead(){removeEventListener('deviceorientationabsolute',onOri);removeEventListener('deviceorientation',onOri);
    if(wId!=null){navigator.geolocation.clearWatch(wId);wId=null}setMode('free')}
  S.heading=()=>mode==='head';

  function mapParts(){const M=S.map;
    // a térképforrások („i”) mindig becsukva induljanak
    const shut=()=>document.querySelectorAll('.maplibregl-ctrl-attrib.maplibregl-compact-show').forEach(e=>{e.classList.remove('maplibregl-compact-show');e.removeAttribute('open')});
    M.on('load',shut);M.on('styledata',()=>setTimeout(shut,0));setTimeout(shut,500);
    const nb=$('#northBtn');
    if(nb)nb.onclick=()=>{if(mode==='head'){stopHead();M.easeTo({bearing:0,pitch:0,duration:400});S.toast('Észak felül',1500)}
      else if(Math.abs(M.getBearing())>1||M.getPitch()>1){M.easeTo({bearing:0,pitch:0,duration:400})}
      else startHead()};
    M.on('rotate',()=>{const ic=$('#northIc');if(ic&&mode!=='head')ic.style.transform=`rotate(${-M.getBearing()}deg)`;else if(ic)ic.style.transform=''});
    M.on('dragstart',e=>{if(mode==='head'&&e.originalEvent){stopHead();S.toast('Követés kikapcsolva',1500)}});
    const lb=$('#locBtn');
    if(lb)lb.onclick=()=>{if(!navigator.geolocation){S.toast('Ez a böngésző nem ad helyadatot.');return}
      S.toast('Helyzet keresése…');navigator.geolocation.getCurrentPosition(p=>{me=[p.coords.latitude,p.coords.longitude];S.onMe?.(me[0],me[1]);
        M.flyTo({center:[me[1],me[0]],zoom:Math.max(M.getZoom(),15)});S.toast('')},e=>S.toast('Nincs helyadat: '+e.message),{enableHighAccuracy:true,timeout:15000,maximumAge:30000})};
    if($('#wxChip')){$('#wxChip').onclick=()=>S.toggle('wx');
      M.on('load',()=>wxLoad());let t=0;M.on('moveend',()=>{clearTimeout(t);t=setTimeout(()=>wxLoad(),1500)});setInterval(()=>wxLoad(),30*6e4);
      if(M.loaded())wxLoad()}}

  /* ---------- időjárás a térkép közepén (Open-Meteo, kulcs nélkül; a hely két tizedesre kerekítve megy ki) ---------- */
  const WMO=c=>c===0?['☀️','derült']:c<=2?['🌤️','gyengén felhős']:c===3?['☁️','borult']:c<=48?['🌫️','köd']:c<=57?['🌦️','szitálás']:c<=67?['🌧️','eső']:c<=77?['❄️','havazás']:c<=82?['🌦️','zápor']:c<=86?['🌨️','hózápor']:['⛈️','zivatar'];
  let WX=null,wxAt=null,wxBusy=false;
  async function wxLoad(force){if(wxBusy||!S.map)return;const c=S.map.getCenter(),la=+c.lat.toFixed(2),lo=+c.lng.toFixed(2);
    if(!force&&WX&&wxAt&&Date.now()-wxAt.t<30*6e4&&hav([wxAt.la,wxAt.lo],[la,lo])<8000)return;
    wxBusy=true;try{const r=await fetch(`https://api.open-meteo.com/v1/forecast?latitude=${la}&longitude=${lo}&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,precipitation&hourly=temperature_2m,precipitation_probability,weather_code&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,sunrise,sunset&timezone=auto&forecast_days=3`);
      if(!r.ok)throw new Error('HTTP '+r.status);WX=await r.json();wxAt={t:Date.now(),la,lo};
      $('#wxIc').textContent=WMO(WX.current.weather_code)[0];$('#wxT').textContent=Math.round(WX.current.temperature_2m)+'°';$('#wxChip').hidden=false;if(S.cur==='wx')wxRender()}
    catch(e){if(!WX)$('#wxChip').hidden=true}finally{wxBusy=false}}
  function wxRender(){const b=$('#wxBody');if(!b)return;if(!WX){b.innerHTML='<p class="wxnote">Az időjárás most nem érhető el.</p>';return}
    const C=WX.current,[ic,tx]=WMO(C.weather_code),H=WX.hourly,now=Date.now(),hm=s=>s.slice(11,16);
    let i0=H.time.findIndex(t=>new Date(t).getTime()>=now-36e5);if(i0<0)i0=0;
    const hrs=H.time.slice(i0,i0+12).map((t,k)=>{const i=i0+k;return`<div><b>${hm(t)}</b><span>${WMO(H.weather_code[i])[0]}</span>${Math.round(H.temperature_2m[i])}°<br><small>${H.precipitation_probability[i]??0}%</small></div>`}).join('');
    const D=WX.daily,dn=t=>new Date(t+'T12:00').toLocaleDateString('hu-HU',{weekday:'long'});
    b.innerHTML=`<div class="wxnow"><span class="big">${ic}</span><div><b>${Math.round(C.temperature_2m)}°</b><div>${tx}, hőérzet ${Math.round(C.apparent_temperature)}°</div><div class="wxnote">Szél ${Math.round(C.wind_speed_10m)} km/h${C.precipitation?` · csapadék ${C.precipitation} mm`:''}</div></div></div>
      <div class="wxh">${hrs}</div>
      <ul class="wxd">${D.time.map((t,i)=>`<li><b>${i?dn(t):'Ma'}</b><span>${WMO(D.weather_code[i])[0]}</span><span class="mt">${D.precipitation_probability_max[i]??0}% · ${D.precipitation_sum[i]} mm</span><span>${Math.round(D.temperature_2m_min[i])}° / <b>${Math.round(D.temperature_2m_max[i])}°</b></span></li>`).join('')}</ul>
      <p class="wxnote">Napkelte ${hm(D.sunrise[0])}, napnyugta ${hm(D.sunset[0])}. A térkép közepére vonatkozik (Open-Meteo).</p>`}
})();
