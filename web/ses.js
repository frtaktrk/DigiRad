// FM yayın sesi ve "sesle bul" bipleri. Tarayıcı kuralı gereği ilk tıklamadan sonra çalışır.
let baglam = null, sonraki = 0;
const HIZ = 48000;

export function sesiAc() {
  baglam ??= new AudioContext();
  if (baglam.state === "suspended") baglam.resume();
}

export function pcmCal(tampon) {
  if (!baglam) return;
  const v = new Int16Array(tampon), b = baglam.createBuffer(1, v.length, HIZ), k = b.getChannelData(0);
  for (let i = 0; i < v.length; i++) k[i] = v[i] / 32768;
  const s = baglam.createBufferSource();
  s.buffer = b; s.connect(baglam.destination);
  const simdi = baglam.currentTime;
  if (sonraki < simdi + 0.03 || sonraki > simdi + 1.2) sonraki = simdi + 0.25; // gecikme biriktirme
  s.start(sonraki);
  sonraki += b.duration;
}

export function bip(dbm) {
  if (!baglam || dbm == null) return;
  const g = Math.min(1, Math.max(0, (dbm + 100) / 65)), o = baglam.createOscillator(), k = baglam.createGain(), t = baglam.currentTime;
  o.frequency.value = 260 + g * 1100;
  k.gain.setValueAtTime(0.0001, t); k.gain.exponentialRampToValueAtTime(0.12, t + 0.01); k.gain.exponentialRampToValueAtTime(0.0001, t + 0.13);
  o.connect(k).connect(baglam.destination); o.start(t); o.stop(t + 0.15);
}
