// Küçük DOM yardımcıları. Metin yalnızca textContent ile yazılır; cihaz adları yabancı veridir.
const SVG = "http://www.w3.org/2000/svg";

function doldur(d, ozellikler, cocuklar) {
  for (const [k, v] of Object.entries(ozellikler ?? {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) d.addEventListener(k.slice(2), v);
    else if (k === "metin") d.textContent = v;
    else d.setAttribute(k, v === true ? "" : v);
  }
  d.append(...cocuklar.flat().filter((c) => c != null && c !== false));
  return d;
}
export const el = (ad, ozellikler, ...cocuklar) => doldur(document.createElement(ad), ozellikler, cocuklar);
export const svg = (ad, ozellikler, ...cocuklar) => doldur(document.createElementNS(SVG, ad), ozellikler, cocuklar);
export const metin = (d, m) => { if (d.textContent !== m) d.textContent = m; };
export const renk = (ad) => getComputedStyle(document.documentElement).getPropertyValue(`--${ad}`).trim();

// Anahtarlı liste: satırları yeniden kullanır, böylece odak ve kaydırma korunur
export function listele(kap, ogeler, anahtar, kur, guncelle) {
  const eski = kap._satir ?? (kap._satir = new Map()), yeni = new Map();
  ogeler.forEach((o, i) => {
    const k = anahtar(o);
    let d = eski.get(k);
    if (!d) d = kur(o);
    eski.delete(k);
    yeni.set(k, d);
    guncelle(d, o);
    if (kap.children[i] !== d) kap.insertBefore(d, kap.children[i] ?? null);
  });
  for (const d of eski.values()) d.remove();
  kap._satir = yeni;
}
