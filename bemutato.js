/* Olupan Séta – „Mit tud a Séta?” lapozós bemutató (AGPL-3.0-or-later)
   Ugyanaz a bemutató a nyitó oldalon beágyazva (Bemutato.mount), a telepítési útmutatóból és a Beállításokból teljes képernyőn (Bemutato.open).
   A felvételek némák, csak az éppen látható lapé megy; koppintásra megáll, és ha a készülék nem engedi a magától induló lejátszást (pl. energiatakarékos mód), a képe látszik indítógombbal. */
(function(){
  const L=[
    ['rajzolas','Rajzold meg ujjal','Húzd meg, merre mennél. A Séta a valódi utakra igazítja, és kiszámolja a távot, az emelkedőt és az időt.','Egy ujj körbehúz egy kört a Bakonybél melletti erdőben, és a térképen kész útvonal lesz belőle szintprofillal.'],
    ['koppintas','Vagy csak koppints','Jelöld ki a pontokat a térképen, például az állomást és a menedékházat. Az útvonal magától összeáll.','Koppintásra pontok kerülnek a térképre Nagymarostól a Nagy-Hideg-hegyig, és köztük megjelenik az útvonal.'],
    ['lezaras','Szól, ha lezárták az utat','Jelzi a lezárt turistautat, és ha kéred, kikerüli. Télen a lavinajelentést is megmutatja az útvonaladon.','A Baranec felé vezető lezárt út helyett az app másik útvonalat tervez, majd egy hópihe jelölőre koppintva megnyílik a lavinajelentés.'],
    ['repules','Repüld végig indulás előtt','Nézd meg az útvonalat 3D-ben. Az erdőben pedig a letöltött térképpel, térerő nélkül is vezet.','A kamera végigrepül egy hegyi útvonal fölött a Schneebergen.'],
    ['nyomozas','Nyomozz a városban','Járd végig a helyszíneket, gyűjtsd a nyomokat, és fejts meg egy régi rejtélyt.','Bejövő hívás egy levéltárostól, majd egy ujj titkos jeleket hoz elő egy színdarab szövegében.']];
  const calm=(()=>{try{return matchMedia('(prefers-reduced-motion: reduce)').matches}catch(e){return false}})();
  function css(){if(document.getElementById('bemCss'))return;const s=document.createElement('style');s.id='bemCss';s.textContent=`
.bem{--b-tx:#1F2A26;--b-mu:#5B6863;--b-ac:#2F7D6B;--b-on:#fff;--b-ln:#CFC8B8;color:var(--b-tx);font:17px/1.5 Inter,system-ui,-apple-system,sans-serif;display:flex;flex-direction:column;min-height:0}
@media (prefers-color-scheme:dark){.bem{--b-tx:#EEF1F4;--b-mu:#A3AEB8;--b-ac:#6CC3B0;--b-on:#10201C;--b-ln:#3A4858}}
.bem-t{display:flex;overflow-x:auto;scroll-snap-type:x mandatory;scrollbar-width:none;-webkit-overflow-scrolling:touch;flex:1 1 auto;min-height:0;overscroll-behavior-x:contain}.bem-t::-webkit-scrollbar{display:none}
.bem-s{flex:0 0 100%;scroll-snap-align:center;scroll-snap-stop:always;display:flex;flex-direction:column;align-items:center;min-height:0;padding:2px 6px;box-sizing:border-box}
.bem-p{position:relative;height:var(--bem-h,min(52vh,460px));aspect-ratio:480/970;border-radius:26px;overflow:hidden;border:5px solid #1B2321;background:#1B2321;box-shadow:0 10px 30px rgba(0,0,0,.22);padding:0;cursor:pointer;flex:0 1 auto;min-height:0;-webkit-tap-highlight-color:transparent}
.bem-p img,.bem-p video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}.bem-p video{opacity:0;transition:opacity .2s}.bem-p.on video{opacity:1}
.bem-p i{position:absolute;left:50%;top:50%;width:60px;height:60px;margin:-30px;border-radius:50%;background:rgba(15,25,23,.78);display:none;align-items:center;justify-content:center}.bem-p.stop i{display:flex}
.bem-x{flex:none;text-align:center;max-width:23rem;padding-top:14px;min-height:8.6rem}.bem-x h3{margin:0 0 4px;font-size:21px;line-height:1.25}.bem-x p{margin:0;color:var(--b-mu);font-size:16px;line-height:1.45}
.bem-d{display:flex;justify-content:center;flex:none;margin:2px 0 8px}.bem-d button{width:28px;height:28px;padding:0;border:0;background:none;display:flex;align-items:center;justify-content:center;cursor:pointer}.bem-d button::before{content:"";width:8px;height:8px;border-radius:9px;background:var(--b-ln);transition:width .2s,background .2s}.bem-d button[aria-current=true]::before{width:22px;background:var(--b-ac)}
.bem-b{display:flex;gap:10px;justify-content:center;flex:none}.bem-b button,.bem-b a{min-height:50px;box-sizing:border-box;display:inline-flex;align-items:center;justify-content:center;padding:0 24px;border-radius:14px;font:600 17px Inter,system-ui,sans-serif;text-decoration:none;cursor:pointer;border:0;background:var(--b-ac);color:var(--b-on);min-width:min(300px,78vw)}
.bem button:focus-visible,.bem a:focus-visible{outline:3px solid var(--b-ac);outline-offset:2px}
#bemO{position:fixed;inset:0;z-index:9500;background:#F5F2EA;padding:calc(env(safe-area-inset-top) + 8px) 14px calc(env(safe-area-inset-bottom) + 16px);display:flex;flex-direction:column;box-sizing:border-box}
@media (prefers-color-scheme:dark){#bemO{background:#111923}}
#bemO .bem{flex:1;--bem-h:min(calc(100dvh - 330px - env(safe-area-inset-top) - env(safe-area-inset-bottom)),620px)}#bemO .bem-t{align-items:center}
#bemO .bem-c{align-self:flex-end;min-height:44px;padding:0 10px;border:0;background:none;color:#5B6863;font:600 16px Inter,system-ui;cursor:pointer}@media (prefers-color-scheme:dark){#bemO .bem-c{color:#A3AEB8}}
@media (prefers-reduced-motion:reduce){.bem-d button::before,.bem-p video{transition:none}}`;document.head.appendChild(s)}
  // o.end: az utolsó lap gombja {t:felirat, href} vagy {t, go:függvény}
  function mount(el,o={}){css();const w=document.createElement('div');w.className='bem';w.setAttribute('role','region');w.setAttribute('aria-roledescription','lapozó');w.setAttribute('aria-label','Mit tud a Séta?');const E=o.end||null;
    w.innerHTML=`<div class="bem-t" tabindex="-1">${L.map(([k,t,p,a],i)=>`<div class="bem-s" role="group" aria-label="${i+1}. lap, összesen ${L.length}"><button type="button" class="bem-p" aria-label="Felvétel: ${a} Koppintásra megáll vagy elindul."><img src="bemutato/${k}.jpg" alt="" ${i?'loading="lazy"':''}><video muted loop playsinline preload="none" tabindex="-1" aria-hidden="true"></video><i><svg viewBox="0 0 24 24" width="28" height="28" fill="#fff" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg></i></button><div class="bem-x"><h3>${t}</h3><p>${p}</p></div></div>`).join('')}</div>
      <div class="bem-d">${L.map(([,t],i)=>`<button type="button" aria-label="${i+1}. lap: ${t}"></button>`).join('')}</div><div class="bem-b"></div>`;
    el.appendChild(w);const T=w.querySelector('.bem-t'),P=[...w.querySelectorAll('.bem-p')],D=[...w.querySelectorAll('.bem-d button')],B=w.querySelector('.bem-b');let cur=-1,seen=true,dead=false;const held=new Set();
    const play=(i,user)=>{const p=P[i],v=p.querySelector('video');if(!v.src){v.muted=true;v.src='bemutato/'+L[i][0]+'.mp4';v.onplaying=()=>{p.classList.add('on');p.classList.remove('stop')};v.onerror=()=>p.classList.remove('on','stop')}
      if((calm||held.has(i))&&!user){p.classList.add('stop');return}held.delete(i);v.play().catch(e=>{if(e?.name==='NotAllowedError')p.classList.add('stop')})};
    const stop=i=>P[i]?.querySelector('video').pause();
    const go=i=>T.scrollTo({left:i*T.clientWidth,behavior:calm?'auto':'smooth'});
    function set(i){if(i===cur)return;stop(cur);cur=i;D.forEach((d,q)=>d.setAttribute('aria-current',String(q===i)));P.forEach((p,q)=>p.tabIndex=q===i?0:-1);const last=i===L.length-1;
      if(!last||!E)B.innerHTML=last?'<button type="button" data-first>Elölről</button>':'<button type="button" data-next>Tovább</button>';
      else B.innerHTML=E.href?`<a href="${E.href}">${E.t}</a>`:`<button type="button" data-end>${E.t}</button>`;
      const v=P[i].querySelector('video');try{v.currentTime=0}catch(e){}if(seen&&!dead)play(i)}
    B.onclick=e=>{if(e.target.closest('[data-next]'))go(cur+1);else if(e.target.closest('[data-first]'))go(0);else if(e.target.closest('[data-end]'))E.go()};
    D.forEach((d,i)=>d.onclick=()=>go(i));P.forEach((p,i)=>p.onclick=()=>{const v=p.querySelector('video');if(v.src&&!v.paused){v.pause();held.add(i);p.classList.add('stop')}else play(i,true)});
    T.addEventListener('scroll',()=>{const i=Math.max(0,Math.min(L.length-1,Math.round(T.scrollLeft/Math.max(1,T.clientWidth))));set(i)},{passive:true});
    w.addEventListener('keydown',e=>{if(e.key==='ArrowRight'&&cur<L.length-1){e.preventDefault();go(cur+1)}if(e.key==='ArrowLeft'&&cur>0){e.preventDefault();go(cur-1)}});
    const rs=()=>{T.scrollLeft=Math.max(0,cur)*T.clientWidth};addEventListener('resize',rs);
    // csak akkor megy, ha látszik (a nyitó oldalon lejjebb görgetve, illetve háttérben áll)
    const io='IntersectionObserver'in window?new IntersectionObserver(x=>{seen=x[0].isIntersecting;if(cur<0)return;seen?play(cur):stop(cur)},{threshold:.25}):null;io?.observe(T);
    const vis=()=>{if(document.hidden)stop(cur);else if(seen&&!dead)play(cur)};document.addEventListener('visibilitychange',vis);
    set(0);return{el:w,destroy(){dead=true;P.forEach((_,i)=>stop(i));io?.disconnect();removeEventListener('resize',rs);document.removeEventListener('visibilitychange',vis);w.remove()}}}
  function open(o={}){if(document.getElementById('bemO'))return;css();const back=document.activeElement,d=document.createElement('div');d.id='bemO';d.setAttribute('role','dialog');d.setAttribute('aria-modal','true');d.setAttribute('aria-label','Mit tud a Séta?');
    d.innerHTML='<button type="button" class="bem-c">Bezárás</button>';document.body.appendChild(d);const close=()=>{m.destroy();d.remove();removeEventListener('keydown',esc,true);try{back?.focus?.()}catch(e){}};
    const m=mount(d,{end:{t:o.endText||'Kész',go(){close();o.onEnd?.()}}}),esc=e=>{if(e.key==='Escape'){e.stopPropagation();close()}};addEventListener('keydown',esc,true);const c=d.querySelector('.bem-c');c.onclick=close;c.focus({preventScroll:true})}
  window.Bemutato={mount,open};
})();
