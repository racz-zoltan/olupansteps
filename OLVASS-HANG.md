# Hívások hangja – hangfájlok a nyomozós sétákhoz

A hívások szövegét egy jó minőségű szövegfelolvasó (TTS) mondja fel. A hangfájlokat egy GitHub-munkafolyamat gyártja le,
és a repó `audio/` mappájába teszi. Ha átírsz egy hívást a `nyomozas.html`-ben és feltöltöd, a munkafolyamat magától
legyártja az új hangot, a régit pedig törli. Kézzel semmit nem kell újragyártani.

## 1. Fájlok a repóba
- `tts/make_audio.mjs`, `tts/voices.json`
- `.github/workflows/audio.yml`

## 2. Felolvasó
Alapból **semmilyen regisztráció nem kell**: a munkafolyamat a Microsoft Edge böngésző „Felolvasás” szolgáltatását használja
(`edge-tts`), a magyar Noémi (Vera) és Tamás (Kertész úr) hanggal. Ha ez egyszer nem érhető el, magától a **Piper**
nyílt forrású magyar hangjaira vált (Anna, Imre), ami a GitHub gépén fut.

Az `edge-tts` nem hivatalos Microsoft-felület: működik, de a Microsoft bármikor megváltoztathatja. Ezért van a Piper tartaléknak.
Saját kulccsal Azure vagy ElevenLabs is választható (`TTS_PROVIDER` a munkafolyamatban), de ehhez nem kell hozzányúlnod.

## 3. Első futtatás
Actions › „Hívások hangja” › Run workflow. Kb. egy perc alatt elkészül a 12 hangfájl, és bekerül a repóba.
A Vercel ezután magától kiteszi őket.

## 4. Később
- **Szöveg módosítása:** csak töltsd fel a módosított `nyomozas.html`-t, a munkafolyamat magától lefut.
- **Hangcsere** (`voices.json`): feltöltés után a munkafolyamat magától újragyártja az érintett hívásokat.
- Amíg egy hívásnak nincs hangfájlja, az app azt csak szövegként mutatja.

## Ellenőrzés gép nélkül
`node tts/make_audio.mjs --dry` kiírja, melyik hívásnak hiányzik a hangja.
