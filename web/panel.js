// Yan sütun: bulgular, seçili cihaz ve cihaz listesi
import { el, svg, metin, listele } from "./yardimci.js";
import { gosterimAdi, uzaklikYazisi, sureYazisi, grafikNoktalari, mhzYazisi, sayi } from "./olcek.js";

const TUR_ADI = { wifi: "WiFi", ble: "Bluetooth LE", ucak: "Uçak", uydu: "Uydu", sensor: "Kablosuz sensör" };
const gucYazisi = (c) => (c.dbm != null ? `${c.dbm} dBm`.replace("-", "−") : c.ek.snr != null ? `${c.ek.snr} dB-Hz` : c.ek.goreli_db != null ? `${sayi(c.ek.goreli_db, 1)} dB göreli` : "");

function altYazi(c) {
  if (c.kaynak === "wifi") return [`Kanal ${c.kanal ?? "?"}`, c.ek.guvenlik, c.ek.bagli && "bağlısın"].filter(Boolean).join(", ");
  if (c.kaynak === "ucak") return [c.ek.irtifa_m != null && `${sayi(c.ek.irtifa_m)} m`, c.ek.hiz_kmsa && `${sayi(c.ek.hiz_kmsa)} km/sa`].filter(Boolean).join(", ") || "Konum bekleniyor";
  if (c.kaynak === "uydu") return `Yükseklik ${sayi(c.yon.yukseklik)}°, azimut ${sayi(c.yon.azimut)}°`;
  if (c.ek.olcumler) return Object.values(c.ek.olcumler).join(", ");
  const ad = gosterimAdi(c);
  return [c.ek.tur, c.ek.uretici].filter((x) => x && x !== ad && !ad.startsWith(x)).join(", ") || c.kimlik;
}

function ayrintilar(c, simdi) {
  const e = c.ek, evet = (v) => (v == null ? null : v);
  return [
    ["Tür", e.tur ?? TUR_ADI[c.kaynak]], ["Kimlik", c.kimlik], ["Uzaklık", c.uzaklik ? (c.uzaklik.olculdu ? "" : "yaklaşık ") + uzaklikYazisi(c.uzaklik) : null],
    ["Kanal", c.kanal != null ? `${c.kanal} (${c.bant.replace(".", ",")} GHz bandı)` : null],
    ["Frekans", c.kaynak === "ble" ? "2,4 GHz bandı" : c.mhz ? mhzYazisi(c.mhz, 2) : null],
    ["Kanal genişliği", e.genislik ? `${e.genislik} MHz` : null], ["Güvenlik", evet(e.guvenlik)], ["Kuşak", evet(e.kusak)],
    ["Bağlı cihaz sayısı", evet(e.istemci)], ["Kanal doluluğu", e.doluluk != null ? `%${e.doluluk}` : null], ["Üretici", evet(e.uretici)], ["Model", evet(e.model ?? e.cihaz_adi)],
    ["Durum", e.tur === "Apple Bul ağı cihazı" ? "Sahibinin yakınında" : null], ["Hizmetler", e.hizmetler?.join(", ")], ["Adres", evet(e.adres_turu)],
    ["İrtifa", e.irtifa_m != null ? `${sayi(e.irtifa_m)} m` : null], ["Hız", e.hiz_kmsa != null ? `${sayi(e.hiz_kmsa)} km/sa` : null], ["Rota", e.rota != null ? `${e.rota}°` : null],
    ["Yön", c.yon.temsili ? "bilinmiyor" : `azimut ${sayi(c.yon.azimut)}°, yükseklik ${sayi(c.yon.yukseklik ?? 0)}°`],
    ...Object.entries(e.olcumler ?? {}), ["İlk duyulma", new Date(c.ilk_gorulme * 1000).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" })],
    ["Son duyulma", sureYazisi(simdi - c.son_gorulme)],
  ].filter(([, v]) => v != null && v !== "");
}

export function panelKur(kok, { onSec, onSesleBul, onAra }) {
  const bulguListe = el("div"), bulguBos = el("p", { class: "ikincil", metin: "Sinyaller toplanıyor. Bulgular birkaç saniye içinde burada görünür." });
  const bulguBolum = el("section", {}, el("h2", { metin: "Farkındalık" }), bulguListe, bulguBos);
  const ad = el("h2"), guc = el("strong"), durum = el("span", { class: "ikincil" }), dl = el("dl"), not_ = el("p", { class: "not" });
  const cizgi = svg("polyline"), grafik = svg("svg", { class: "grafik", viewBox: "0 0 320 74", preserveAspectRatio: "none", role: "img", "aria-label": "Son 10 dakikanın sinyal gücü" }, cizgi);
  const sesle = el("button", { "aria-pressed": "false", metin: "Sesle bul", onclick: () => onSesleBul() });
  const detay = el("section", { hidden: true },
    el("div", { class: "detay-ust" }, ad, el("button", { metin: "Kapat", onclick: () => onSec(null) })),
    el("div", { class: "olcum" }, guc, durum), grafik, dl, sesle, not_);
  const sayac = el("span", { class: "ikincil dar" }), liste = el("div"), bos = el("p", { class: "ikincil" });
  const ara = el("input", { type: "search", id: "ara", placeholder: "Ad, üretici veya adres ara", "aria-label": "Cihaz ara", oninput: () => onAra(ara.value.trim()) });
  const olayListe = el("ul", { class: "duz" }), esListe = el("ul", { class: "duz" });
  kok.append(detay, bulguBolum,
    el("section", {}, el("div", { class: "liste-ust" }, el("h2", { metin: "Duyulanlar" }), sayac), ara, liste, bos),
    el("section", {}, el("details", { open: true }, el("summary", { metin: "Eşleşmiş Bluetooth cihazların" }), esListe)),
    el("section", {}, el("details", {}, el("summary", { metin: "Gelenler ve gidenler" }), olayListe)));

  return {
    guncelle(d, gorunen, secili, sesAcik) {
      const c = d.cihazlar.find((x) => x.anahtar === secili);
      detay.hidden = !c;
      if (c) {
        metin(ad, gosterimAdi(c)); metin(guc, gucYazisi(c) || "—");
        metin(durum, c.soluk ? "artık duyulmuyor" : c.dbm == null ? "" : c.dbm >= -55 ? "çok güçlü" : c.dbm >= -67 ? "güçlü" : c.dbm >= -80 ? "orta" : "zayıf");
        listele(dl, ayrintilar(c, d.zaman).flatMap(([k, v]) => [["dt", k, k], ["dd", k, v]]), (o) => o[0] + o[1], (o) => el(o[0]), (n, o) => metin(n, String(o[2])));
        grafik.style.display = sesle.style.display = c.dbm == null ? "none" : "";
        sesle.setAttribute("aria-pressed", sesAcik); metin(sesle, sesAcik ? "Sesi kapat" : "Sesle bul");
        metin(not_, c.ek.benzetim ? "Bu cihaz benzetimdir, gerçek değildir." : c.kaynak === "ble" && c.ek.rastgele_adres ? "Bu adres zamanla değişir. Aynı cihaz ileride başka bir adresle görünebilir."
          : c.dbm != null ? "Haritadaki taralı halka, cihazın bulunabileceği uzaklık aralığıdır. Sesle bul açıkken yaklaştıkça ses incelir." : "");
      }
      listele(bulguListe, d.bulgular, (b) => b.id + b.baslik, (b) => el("div", { class: "bulgu" }, el("h3"), el("p"), b.anahtarlar.length ? el("button", { metin: "Haritada göster", onclick: (e) => onSec(e.target.dataset.a) }) : null),
        (n, b) => { n.dataset.onem = b.onem; metin(n.children[0], b.baslik); metin(n.children[1], b.aciklama); if (n.children[2]) n.children[2].dataset.a = b.anahtarlar[0] ?? ""; });
      bulguBos.hidden = !!d.bulgular.length;

      metin(sayac, gorunen.length === d.cihazlar.length ? `${gorunen.length}` : `${gorunen.length} / ${d.cihazlar.length}`);
      const sirali = [...gorunen].sort((a, b) => a.soluk - b.soluk || (b.dbm ?? -150) - (a.dbm ?? -150) || a.anahtar.localeCompare(b.anahtar));
      listele(liste, sirali, (x) => x.anahtar,
        (x) => el("button", { class: "satir", onclick: () => onSec(x.anahtar) }, el("span", { class: "isaret", "data-k": x.kaynak, "aria-hidden": "true" }), el("span", { class: "ad" }), el("span", { class: "guc dar" }), el("span", { class: "alt" }), el("span", { class: "uzak dar" })),
        (n, x) => {
          n.classList.toggle("soluk", x.soluk); n.setAttribute("aria-pressed", x.anahtar === secili);
          metin(n.children[1], gosterimAdi(x)); metin(n.children[2], gucYazisi(x)); metin(n.children[3], altYazi(x)); metin(n.children[4], x.uzaklik ? uzaklikYazisi(x.uzaklik) : "");
        });
      metin(bos, gorunen.length ? "" : d.cihazlar.length ? "Bu süzgeçle eşleşen cihaz yok. Aramayı temizle veya güç sınırını düşür." : "Henüz sinyal duyulmadı. İlk WiFi taraması yaklaşık 5 saniye sürer.");

      listele(esListe, d.eslesmis.length ? d.eslesmis : [{ ad: "Eşleşmiş cihaz bulunamadı", bagli: null }], (x) => x.ad, () => el("li", {}, el("span"), el("span", { class: "ikincil" })),
        (n, x) => { metin(n.children[0], x.ad); metin(n.children[1], x.bagli == null ? "" : x.bagli ? "bağlı" : "bağlı değil"); });
      const olaylar = d.olaylar.map((o, i) => ({ ...o, k: `${o.zaman}${o.anahtar}${o.tur}` })).reverse().slice(0, 25);
      listele(olayListe, olaylar, (o) => o.k, () => el("li", {}, el("span"), el("span", { class: "ikincil dar" })), (n, o) => {
        metin(n.children[0], `${gosterimAdi({ ...o, kimlik: o.anahtar.split(":").slice(1).join(":"), ek: { tur: o.aciklama } })} ${o.tur === "geldi" ? "duyuldu" : "kayboldu"}`);
        metin(n.children[1], new Date(o.zaman * 1000).toLocaleTimeString("tr-TR"));
      });
    },
    gecmis(m) { cizgi.setAttribute("points", grafikNoktalari(m.noktalar, 320, 74)); },
  };
}
