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
      if(this._key){const kk=get('lepes_kulcs',{});kk[this._key]=(kk[this._key]||0)+d;set('lepes_kulcs',kk)}
      ui();dispatchEvent(new CustomEvent('lepes'))},
    exportJSON(){return JSON.stringify({app:'turaterv-nyomozas',stride:cfg().stride,napok:Object.fromEntries(Object.entries(get('lepes_nap',{})).map(([d,v])=>[d,{meter:Math.round(v.m),lepes:this.fromMeters(v.m)}]))},null,1)}
  };
  window.Steps=Steps;

  /* ---------- módválasztó sáv ---------- */
  const css=`#modeBar{display:flex;align-items:center;gap:6px;padding:6px 10px;background:#0b0e12;border-bottom:1px solid #2a313b;font:600 14px Inter,system-ui,sans-serif;position:relative;z-index:1001}
#modeBar .seg{display:flex;background:#1b2028;border-radius:10px;padding:3px;gap:3px}
#modeBar .seg a{color:#9aa6b2;text-decoration:none;padding:7px 12px;border-radius:8px;min-height:34px;display:flex;align-items:center;gap:6px;white-space:nowrap}
#modeBar .seg a.on{background:#e0a526;color:#1a1405}
#modeBar .steps{margin-left:auto;color:#cfd6dd;background:none;border:1px solid #2a313b;border-radius:9px;padding:6px 10px;font:inherit;cursor:pointer;white-space:nowrap}
#modeBar .steps.live{border-color:#3fb26b}
#stepDlg{border:0;border-radius:14px;background:#1d222a;color:#eef1f4;padding:18px;width:min(420px,92vw);font:15px/1.5 Inter,system-ui,sans-serif}
#stepDlg::backdrop{background:#000a}
#stepDlg button,#stepDlg input{min-height:42px;border-radius:10px;border:1px solid #2e3540;background:#262c35;color:#eef1f4;font:600 15px system-ui;padding:0 12px}
#stepDlg .bars{display:flex;align-items:flex-end;gap:4px;height:90px;margin:10px 0}
#stepDlg .bars div{flex:1;background:#e0a526;border-radius:3px 3px 0 0;min-height:2px;position:relative}
#stepDlg .bars span{position:absolute;bottom:-18px;left:0;right:0;text-align:center;font-size:11px;color:#9aa6b2}`;
  function mount(){
    const st=document.createElement('style');st.textContent=css;document.head.appendChild(st);
    const bar=document.createElement('div');bar.id='modeBar';
    bar.innerHTML=`<nav class="seg" aria-label="Mód"><a href="turaterv.html" class="${MODE==='turaterv'?'on':''}">🥾 Túraterv</a><a href="nyomozas.html" class="${MODE==='nyomozas'?'on':''}">🔍 Nyomozás</a></nav><button class="steps" id="stepChip" aria-label="Mai lépések">👣 0</button>`;
    document.body.prepend(bar);
    const dlg=document.createElement('dialog');dlg.id='stepDlg';document.body.appendChild(dlg);
    bar.querySelector('#stepChip').onclick=()=>{renderDlg();dlg.showModal()};
    ui()}
  function renderDlg(){const dlg=document.getElementById('stepDlg'),all=get('lepes_nap',{}),days=[];
    for(let i=6;i>=0;i--){const d=new Date(Date.now()-i*864e5),k=d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');days.push([k,Steps.fromMeters(all[k]?.m||0),'VHKSCPS'[d.getDay()]])}
    const mx=Math.max(1,...days.map(d=>d[1])),t=Steps.day();
    dlg.innerHTML=`<h3 style="margin:0 0 4px">👣 Ma ${Steps.todaySteps().toLocaleString('hu-HU')} lépés</h3>
      <div style="color:#9aa6b2;font-size:14px">${(t.m/1000).toFixed(2).replace('.',',')} km gyalog · túrán ${Steps.fromMeters(t.src.turaterv||0).toLocaleString('hu-HU')}, nyomozáson ${Steps.fromMeters(t.src.nyomozas||0).toLocaleString('hu-HU')} lépés</div>
      <div class="bars">${days.map(d=>`<div style="height:${Math.round(d[1]/mx*100)}%" title="${d[0]}: ${d[1]}"><span>${d[2]}</span></div>`).join('')}</div>
      <p style="color:#9aa6b2;font-size:13px;margin-top:26px">GPS-ből számolva: csak akkor gyűlik, amikor egy túra vagy nyomozás fut, és gyaloglási sebességnél (járművön nem). A pontos számot a telefon lépésszámlálója adja, ez becslés.</p>
      <label style="display:block;font-size:14px;margin:8px 0 4px">Lépéshossz (méter)</label>
      <div style="display:flex;gap:8px"><input id="strideIn" type="number" step="0.01" min="0.4" max="1.2" value="${Steps.stride()}" style="width:110px"><button id="strideOk">Mentés</button></div>
      <p style="color:#9aa6b2;font-size:12px;margin:4px 0 0">Ökölszabály: testmagasság × 0,415 (pl. 180 cm → 0,75 m).</p>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:14px"><button id="stepExp">Exportálás (JSON)</button><button id="stepClose" style="margin-left:auto">Bezárás</button></div>`;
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
