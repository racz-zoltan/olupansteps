// Hangfájlok a nyomozós séták telefonhívásaihoz.
// A nyomozas.html-ből kigyűjti az összes hívás szövegét, és ami még nincs meg, azt legyártja (Azure vagy ElevenLabs).
// A fájl neve a szöveg és a hívó ujjlenyomata (audio/<hash>.mp3): ha átírod a szöveget, új hash lesz, és csak az az egy készül el újra.
// Használat: node tts/make_audio.mjs [--dry] [--force]
//   APP_DIR (alap: .)  ide kerül az audio/ mappa, itt van a nyomozas.html
//   TTS_PROVIDER: edge (alap, regisztráció nélkül: a Microsoft Edge felolvasója, magyar Noémi/Tamás hang, `pip install edge-tts`)
//                 piper (nyílt forrású, helyben fut, magyar Anna/Imre hang, `pip install piper-tts`), azure, elevenlabs
//   Ha az edge nem elérhető, magától a piperre vált.
import fs from 'node:fs';import os from 'node:os';import {execFileSync} from 'node:child_process';import path from 'node:path';import crypto from 'node:crypto';
const APP=process.env.APP_DIR||'.',DRY=process.argv.includes('--dry'),FORCE=process.argv.includes('--force');
const html=fs.readFileSync(path.join(APP,'nyomozas.html'),'utf8');
const a=html.indexOf('const SCENS={'),b=html.indexOf('\n};',a);if(a<0||b<0)throw new Error('SCENS nem található a nyomozas.html-ben');
const lit=html.slice(a+'const SCENS='.length,b+2);
const SCENS=new Function('return ('+lit+')')();
// ugyanaz, mint az appban: SHA-1 a "hívó\nszöveg"-ből, az első 16 hexa jegy
export const key=(from,text)=>crypto.createHash('sha1').update(`${from}\n${text}`,'utf8').digest('hex').slice(0,16);
const calls=[];
for(const [sid,sc] of Object.entries(SCENS)){
  for(const st of sc.stations||[])for(const m of st.arrive||[])if(m.type==='call')calls.push({sid,where:st.id,from:m.from,text:m.text});
  const F=sc.final||{};for(const [w,c] of [['final',F.call],['betray',F.betray?.call]])if(c)calls.push({sid,where:w,from:c.from,text:c.text})}
const V=JSON.parse(fs.readFileSync(new URL('./voices.json',import.meta.url),'utf8'));
let prov=(process.env.TTS_PROVIDER||'edge').trim();
const voiceFor=(from,p=prov)=>{const t=V[p]||{};const k=Object.keys(t).find(k=>!k.startsWith('_')&&k!=='*'&&from.includes(k));return(t[k]||t['*']).voice};
const esc=s=>s.replace(/[<>&'"]/g,c=>({'<':'&lt;','>':'&gt;','&':'&amp;',"'":'&apos;','"':'&quot;'}[c]));
// kiejtési segítség: a rövidítéseket kiírjuk
const speakable=t=>t.replace(/\bkb\./g,'körülbelül').replace(/\bpl\./g,'például').replace(/\bstb\./g,'és a többi');
const TMP=fs.mkdtempSync(path.join(os.tmpdir(),'tts-'));
// Edge felolvasó (edge-tts): ugyanazok a Microsoft neurális hangok, mint az Azure-ban, kulcs nélkül
async function edge(text,voice){const i=path.join(TMP,'in.txt'),o=path.join(TMP,'out.mp3');fs.writeFileSync(i,speakable(text));
  execFileSync('edge-tts',['--voice',voice,'--file',i,'--write-media',o],{stdio:['ignore','ignore','pipe'],timeout:120000});return fs.readFileSync(o)}
// Piper: nyílt forrású, a gépen fut; a hangmodellt első használatkor letölti (Hugging Face, rhasspy/piper-voices)
async function piperModel(voice){const d=process.env.PIPER_DIR||path.join(os.tmpdir(),'piper-voices');fs.mkdirSync(d,{recursive:true});
  const [lang,name,q]=[voice.split('-')[0],voice.split('-')[1],voice.split('-')[2]],base=`https://huggingface.co/rhasspy/piper-voices/resolve/main/${lang.split('_')[0]}/${lang}/${name}/${q}/${voice}`;
  for(const ext of['.onnx','.onnx.json']){const f=path.join(d,voice+ext);if(fs.existsSync(f))continue;const r=await fetch(base+ext);if(!r.ok)throw new Error(`Piper-hang letöltése nem sikerült: ${voice}${ext} HTTP ${r.status}`);fs.writeFileSync(f,Buffer.from(await r.arrayBuffer()))}
  return path.join(d,voice+'.onnx')}
async function piper(text,voice){const mdl=await piperModel(voice),o=path.join(TMP,'out.wav'),m=path.join(TMP,'out.mp3');
  execFileSync('piper',['-m',mdl,'-f',o],{input:speakable(text).replace(/\n+/g,' '),stdio:['pipe','ignore','pipe'],timeout:300000});
  execFileSync('ffmpeg',['-loglevel','error','-y','-i',o,'-ac','1','-b:a','48k',m]);return fs.readFileSync(m)}
async function azure(text,voice){
  const ssml=`<speak version="1.0" xml:lang="hu-HU"><voice name="${voice}">${speakable(text).split(/\n\s*\n/).map(p=>esc(p.trim())).join('<break time="600ms"/>')}</voice></speak>`;
  const r=await fetch(`https://${process.env.AZURE_SPEECH_REGION}.tts.speech.microsoft.com/cognitiveservices/v1`,{method:'POST',headers:{'Ocp-Apim-Subscription-Key':process.env.AZURE_SPEECH_KEY,'Content-Type':'application/ssml+xml','X-Microsoft-OutputFormat':'audio-24khz-48kbitrate-mono-mp3','User-Agent':'nyomozas-tts'},body:ssml});
  if(!r.ok)throw new Error(`Azure HTTP ${r.status}: ${(await r.text()).slice(0,200)}`);return Buffer.from(await r.arrayBuffer())}
async function eleven(text,voice){
  const r=await fetch(`https://api.elevenlabs.io/v1/text-to-speech/${voice}?output_format=mp3_44100_64`,{method:'POST',headers:{'xi-api-key':process.env.ELEVENLABS_API_KEY,'Content-Type':'application/json'},
    body:JSON.stringify(Object.assign({text:speakable(text),model_id:V.elevenlabs?._model||'eleven_multilingual_v2'},/v3|2_5/.test(V.elevenlabs?._model||'')?{language_code:'hu'}:{}))});
  if(!r.ok)throw new Error(`ElevenLabs HTTP ${r.status}: ${(await r.text()).slice(0,200)}`);return Buffer.from(await r.arrayBuffer())}
const dir=path.join(APP,'audio');fs.mkdirSync(dir,{recursive:true});
const idxF=path.join(dir,'index.json');const old=fs.existsSync(idxF)?JSON.parse(fs.readFileSync(idxF,'utf8')):{};
const idx={};let made=0,chars=0,skip=0;
for(const c of calls){const h=key(c.from,c.text),f=path.join(dir,h+'.mp3');
  idx[h]={scen:c.sid,where:c.where,from:c.from,chars:c.text.length,voice:old[h]?.voice||null};
  // megvan és a beállított hangon készült: kész. Ha más hangon (pl. hangcsere, vagy tartalék hanggal készült), újragyártjuk.
  const want=`${prov}:${voiceFor(c.from)}`;
  if(fs.existsSync(f)&&!FORCE&&idx[h].voice===want){skip++;continue}
  if(DRY){console.log(`${fs.existsSync(f)?'MÁS HANGON':'HIÁNYZIK'} ${h}  ${c.sid}/${c.where}  ${c.from}  (${c.text.length} karakter)`);continue}
  let p=prov,v=voiceFor(c.from,p),buf;process.stdout.write(`készül ${h}  ${c.sid}/${c.where}  ${c.from} → ${p}:${v} … `);
  try{buf=p==='edge'?await edge(c.text,v):p==='piper'?await piper(c.text,v):p==='azure'?await azure(c.text,v):await eleven(c.text,v)}
  catch(e){if(p!=='edge')throw e;console.log(`az Edge most nem ment (${String(e.stderr||e.message).trim().split('\n').pop().slice(0,120)}), tartalék: piper`);
    p='piper';v=voiceFor(c.from,p);buf=await piper(c.text,v)}
  fs.writeFileSync(f,buf);idx[h].voice=`${p}:${v}`;made++;chars+=c.text.length;console.log(`${Math.round(buf.length/1024)} kB`)}
// a már nem használt (régi szövegű) hangfájlok törlése
let del=0;if(!DRY)for(const f of fs.readdirSync(dir))if(f.endsWith('.mp3')&&!idx[f.slice(0,-4)]){fs.unlinkSync(path.join(dir,f));del++}
if(!DRY)fs.writeFileSync(idxF,JSON.stringify(idx,null,1)+'\n');
console.log(`\nHívások: ${calls.length} · megvolt: ${skip} · most készült: ${made} (${chars} karakter) · törölve: ${del} · felolvasó: ${prov}`);
