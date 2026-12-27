// WiFi kanal doluluğu: her ağ, kapladığı frekans kadar geniş ve gücü kadar yüksek bir kesit
import { el, svg, metin } from "./yardimci.js";
import { gosterimAdi } from "./olcek.js";

const BANTLAR = [
  { bant: "2.4", ad: "2,4 GHz", bas: 2400, bit: 2495, kanallar: Array.from({ length: 13 }, (_, i) => [i + 1, 2412 + 5 * i]), not: "Uzağa ulaşır, ama yalnızca 1, 6 ve 11 birbirine karışmaz. Bluetooth da bu banttadır." },
  { bant: "5", ad: "5 GHz", bas: 5150, bit: 5900, kanallar: [36, 44, 52, 60, 100, 108, 116, 124, 132, 140, 149, 157, 165].map((k) => [k, 5000 + 5 * k]), not: "Daha hızlı ve genellikle daha sakin." },
  { bant: "6", ad: "6 GHz", bas: 5925, bit: 6525, kanallar: [1, 17, 33, 49, 65, 81, 97, 113].map((k) => [k, 5950 + 5 * k]), not: "Yalnızca WiFi 6E ve WiFi 7 cihazları kullanır." },
];
const G = 1000, Y = 230, TABAN = 200;

export function kanallarKur(kok, onSec) {
  const oneri = el("p", { class: "giris" });
  kok.append(el("h2", { metin: "WiFi kanalları" }), oneri);
  const cizimler = BANTLAR.map((b) => {
    const x = (f) => ((f - b.bas) / (b.bit - b.bas)) * G, govde = svg("g");
    const zemin = svg("g", {}, ...[-90, -70, -50, -30].map((d) => [svg("line", { class: "izgara", x1: 0, x2: G, y1: yuk(d), y2: yuk(d) }), svg("text", { x: G - 6, y: yuk(d) - 4, "text-anchor": "end", metin: `${d} dBm`.replace("-", "−") })]).flat(),
      svg("line", { class: "izgara", x1: 0, x2: G, y1: TABAN, y2: TABAN }), ...b.kanallar.map(([k, f]) => svg("text", { x: x(f), y: Y - 9, "text-anchor": "middle", metin: k })));
    const bos = el("p", { class: "ikincil" });
    kok.append(el("section", { class: "bolum" }, el("h3", { metin: b.ad }), el("p", { class: "giris", metin: b.not }), el("div", { class: "tablo-kap" }, svg("svg", { class: "cizim", viewBox: `0 0 ${G} ${Y}`, role: "img", "aria-label": `${b.ad} kanal kullanımı` }, zemin, govde)), bos));
    return { b, x, govde, bos };
  });
  return {
    guncelle(d, secili) {
      const k = d.kanal;
      metin(oneri, !k ? "Her tepe bir ağdır: genişliği kapladığı frekans, yüksekliği gücüdür. Üst üste binen tepeler havayı paylaşır."
        : k.kanal === k.simdiki || !k.belirgin ? `Ağın kanal ${k.simdiki} üzerinde. ${k.cakisan ? `${k.cakisan} ağla çakışıyor ama değiştirmek belirgin bir fark yaratmaz.` : "Çakışan başka ağ duyulmuyor."}`
          : `Ağın kanal ${k.simdiki} üzerinde ve ${k.cakisan} ağla çakışıyor. Kanal ${k.kanal} şu an daha sakin.`);
      for (const { b, x, govde, bos } of cizimler) {
        const aglar = d.cihazlar.filter((c) => c.kaynak === "wifi" && c.bant === b.bant && c.dbm != null).sort((a, z) => (a.ek.bagli ? 1 : 0) - (z.ek.bagli ? 1 : 0) || a.dbm - z.dbm);
        metin(bos, aglar.length ? "" : "Bu bantta ağ duyulmuyor.");
        const dolu = [];
        govde.replaceChildren(...aglar.map((c) => {
          const m = c.ek.merkez ?? c.mhz, y = (c.ek.genislik ?? 20) / 2, [a, z, u] = [x(m - y), x(m + y), yuk(c.dbm)], e = (z - a) * 0.16;
          return svg("g", { class: `tepe${c.ek.bagli ? " bagli" : ""}${c.anahtar === secili ? " secili" : ""}`, onclick: () => onSec(c.anahtar) },
            svg("path", { d: `M${a} ${TABAN} C${a + e} ${TABAN} ${a + e * 0.6} ${u} ${a + e * 2} ${u} L${z - e * 2} ${u} C${z - e * 0.6} ${u} ${z - e} ${TABAN} ${z} ${TABAN} Z` }), svg("title", { metin: `${gosterimAdi(c)}, ${c.dbm} dBm` }));
        }), ...[...aglar].reverse().map((c) => {
          const cx = Math.min(G - 60, Math.max(60, x(c.ek.merkez ?? c.mhz)));
          let ty = yuk(c.dbm) - 8;
          while (dolu.some(([a, b2]) => Math.abs(a - cx) < 120 && Math.abs(b2 - ty) < 15) && ty > 16) ty -= 15;
          dolu.push([cx, ty]);
          return svg("g", { class: "tepe", onclick: () => onSec(c.anahtar) }, svg("text", { x: cx, y: ty, metin: gosterimAdi(c).slice(0, 26) }));
        }));
      }
    },
  };
}
const yuk = (dbm) => TABAN - ((Math.min(-25, Math.max(-100, dbm)) + 100) / 75) * (TABAN - 34);
