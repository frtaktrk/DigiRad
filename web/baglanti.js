// Bu bilgisayarın ağ bağlantıları: solda programlar, sağda bağlandıkları yerler
import { el, svg, metin, listele } from "./yardimci.js";
import { hizYazisi, boyutYazisi, sayi } from "./olcek.js";

const ARA = 44, EN_COK = 10, G = 1000;

const ulkeler = new Intl.DisplayNames(["tr"], { type: "region", style: "short" });
export const ulkeAdi = (k) => { try { return k ? ulkeler.of(k) : null; } catch { return k; } };
const IMZA = { yok: "imzasız", bozuk: "imzası bozuk", guvenilmez: "imzasına güvenilmiyor", okunamadi: "okunamadı", bekliyor: "okunuyor" };
export const imzaYazisi = (p) => (p.imza === "gecerli" ? p.imzalayan ?? "geçerli" : IMZA[p.imza] ?? "");

export function baglantiKur(kok, gonder) {
  const izleHal = el("p", { class: "giris" }), izleDugme = el("button", { onclick: () => gonder({ tip: "tam_izleme", acik: !izleAcik }) });
  const program = el("tbody");
  let izleAcik = false;
  const trafik = el("p", { class: "giris dar" }), cizim = svg("svg", { class: "cizim", role: "img", "aria-label": "Programlar ve bağlandıkları adresler" }), bos = el("p", { class: "ikincil" });
  const komsu = el("tbody"), dinleyen = el("tbody");
  const tablo = (basliklar, govde) => el("div", { class: "tablo-kap" }, el("table", {}, el("thead", {}, el("tr", {}, ...basliklar.map((b) => el("th", { metin: b })))), govde));
  kok.append(el("h2", { metin: "Bu bilgisayarın bağlantıları" }), trafik,
    el("p", { class: "giris", metin: "Kalın çizgi daha çok açık bağlantı demektir. Kesikli çizgi şifresiz HTTP'dir. Bilgiler Windows'tan ve DigiRad'ın içindeki listeden okunur; ağa sorgu gönderilmez. Şirket ve ülke, adresi internete duyuran ağa aittir: site o şirketin sunucusunda barınıyor, sunucu başka ülkede duruyor olabilir." }),
    el("section", { class: "bolum" }, el("h3", { metin: "Tam izleme" }), izleHal, el("div", { class: "denetim" }, izleDugme)),
    el("section", { class: "bolum" }, el("div", { class: "tablo-kap" }, cizim), bos),
    el("section", { class: "bolum" }, el("h3", { metin: "Programların kimliği" }), el("p", { class: "giris", metin: "İmza, dosyayı kimin yayımladığını gösterir. İmzasız olması tek başına kötü değildir, küçük programların çoğu imzasızdır; tanımadığın bir program imzasızsa ve geçici klasörden çalışıyorsa araştır." }), tablo(["Program", "Ne olduğu", "İmzalayan", "Başlatan", "Dosya"], program)),
    el("div", { class: "iki" },
      el("section", { class: "bolum" }, el("h3", { metin: "Yerel ağdaki komşular" }), el("p", { class: "giris", metin: "Bilgisayarının yakın zamanda konuştuğu cihazlar." }), tablo(["IP adresi", "MAC adresi"], komsu)),
      el("section", { class: "bolum" }, el("h3", { metin: "Dışarıdan bağlantı bekleyen programlar" }), el("p", { class: "giris", metin: "Güvenlik duvarı izin verirse yerel ağdan ulaşılabilir." }), tablo(["Program", "Port"], dinleyen))));

  const kisalt = (m, n) => (m.length > n ? `${m.slice(0, n - 1)}…` : m);
  const adSatirlari = (p) => { const i = p.indexOf(" ("); return i < 0 ? [kisalt(p, 32)] : [p.slice(0, i), kisalt(p.slice(i + 2, -1), 38)]; };  // svchost.exe (hizmet adı)
  const hedef = (x) => {
    const ad = x.ad && (x.ad_kesin === false ? `${x.ad} olabilir` : x.ad), y = [ad, x.isletmeci, ad ? null : x.ip].filter(Boolean).join(", ");
    return kisalt(y, 62);
  };

  return {
    guncelle({ ag, izleme, demo }) {
      izleAcik = ["calisiyor", "izin"].includes(izleme.hal);
      izleDugme.disabled = demo;
      izleDugme.classList.toggle("birincil", !izleAcik);
      metin(izleDugme, izleAcik ? "Tam izlemeyi kapat" : "Tam izlemeyi aç");
      metin(izleHal, demo ? "Demoda kullanılamaz." : izleme.hal === "calisiyor" ? `Açık. Bütün programların TCP ve UDP bağlantıları, taşıdıkları veri miktarı ve sordukları site adları izleniyor. İçerik görülmez.${izleme.kayip ? ` Windows ${sayi(izleme.kayip)} olayı yetiştiremedi; o kadar bilgi eksik.` : ""}`
        : izleme.mesaj || "Kapalı. Açınca Windows yönetici izni ister. Kısa süren ve UDP bağlantıları, veri miktarı ve site adları da görünür; nöbet açıksa bunlar günlüğe yazılır, yani gezilen siteler de. Bu bilgisayarı başkaları da kullanıyorsa onlara söyle.");
      metin(trafik, ag.trafik.filter((t) => t.gelen + t.giden > 0).map((t) => `${t.ad}: ${hizYazisi(t.gelen)} geliyor, ${hizYazisi(t.giden)} gidiyor`).join("; ") || "Şu an ağ trafiği yok.");
      const sira = new Map(), fazla = new Map();
      const b = ag.baglantilar.filter(({ program: p }) => {  // çok bağlantı açan bir program ötekileri listeden düşürmesin
        sira.set(p, (sira.get(p) ?? 0) + 1);
        if (sira.get(p) > EN_COK) fazla.set(p, sira.get(p) - EN_COK);
        return sira.get(p) <= EN_COK;
      });
      metin(bos, !ag.baglantilar.length ? "Açık bağlantı yok." : fazla.size ? `Her programın en çok ${EN_COK} hedefi çizilir. Gösterilmeyenler: ${[...fazla].map(([p, n]) => `${p} ${sayi(n)}`).join(", ")}.` : "");
      cizim.style.display = b.length ? "" : "none";
      const Y = b.length * ARA + 24;
      cizim.setAttribute("viewBox", `0 0 ${G} ${Y}`);
      const gruplar = Map.groupBy ? Map.groupBy(b, (x) => x.program) : b.reduce((m, x) => m.set(x.program, [...(m.get(x.program) ?? []), x]), new Map());
      const yollar = [], yazilar = [];
      let i = 0;
      for (const [program, liste] of gruplar) {
        const orta = 12 + (i + liste.length / 2) * ARA, kalin = liste.map((x) => Math.min(11, 1.5 + x.adet * 1.4)), top = kalin.reduce((a, c) => a + c, 0);
        let kay = orta - top / 2;
        liste.forEach((x, j) => {
          const y = 12 + (i + 0.5) * ARA, y0 = kay + kalin[j] / 2, sifresiz = [80, 8080].includes(x.port) && x.kapsam === "internet";
          kay += kalin[j];
          yollar.push(svg("path", { d: `M300 ${y0} C420 ${y0} 390 ${y} 500 ${y}`, fill: "none", stroke: `var(--${sifresiz ? "uyari" : x.kapsam === "internet" ? "ble" : "ucak"})`, "stroke-width": kalin[j], "stroke-opacity": 0.6, "stroke-dasharray": sifresiz ? "9 6" : null }));
          yazilar.push(svg("text", { x: 510, y: y - 2, style: "fill:var(--murekkep);font-size:15px", metin: hedef(x) }),
            svg("text", { x: 510, y: y + 15, metin: [x.yon === "gelen" ? "dışarıdan bağlandı" : null, x.tanim, x.kapsam === "internet" ? ulkeAdi(x.ulke) : x.kapsam, x.adet > 1 ? `${sayi(x.adet)} bağlantı` : null, x.giden + x.gelen > 0 ? `${boyutYazisi(x.giden)} gitti, ${boyutYazisi(x.gelen)} geldi` : null].filter(Boolean).join(", ") }));
          i++;
        });
        yazilar.push(svg("rect", { x: 294, y: orta - top / 2, width: 6, height: Math.max(3, top), style: "fill:var(--murekkep)" }), ...adSatirlari(program).map((m, j, l) => svg("text", { x: 284, y: orta + 5 + (j - (l.length - 1) / 2) * 17, "text-anchor": "end", style: j ? null : "fill:var(--murekkep);font-size:16px;font-weight:600", metin: m })));
      }
      cizim.replaceChildren(...yollar, ...yazilar);
      const satir = (kap, l, k, hucre) => listele(kap, l, k, () => el("tr", {}, el("td"), el("td", { class: "dar" })), (n, x) => hucre(x).forEach((v, j) => metin(n.children[j], v)));
      const programlar = Object.entries(ag.programlar ?? {}).sort((a, c) => c[1].isaretler.length - a[1].isaretler.length || a[0].localeCompare(c[0], "tr"));
      listele(program, programlar, (x) => x[0], () => el("tr", {}, ...Array.from({ length: 5 }, () => el("td"))), (n, [ad, p]) => {
        [ad, [p.aciklama, ...p.isaretler].filter(Boolean).join(". "), imzaYazisi(p), p.ust ?? "", p.yol ?? ""].forEach((v, j) => metin(n.children[j], v));
      });
      satir(komsu, ag.komsular, (x) => x.ip, (x) => [x.ip, x.mac + (x.rastgele_adres ? " (rastgele adres)" : "")]);
      satir(dinleyen, ag.dinleyenler, (x) => x.program + x.port, (x) => [x.program, String(x.port)]);
    },
  };
}
