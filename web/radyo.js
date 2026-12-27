// RTL-SDR denetimi: spektrum, şelale, bant taraması, uçaklar, FM ve sensörler
import { el, metin, listele, renk } from "./yardimci.js";
import { sayi, mhzYazisi, uzaklikYazisi, yayinGucu } from "./olcek.js";
import { sesiAc, bip } from "./ses.js";

const KIPLER = [["tarama", "Bant tara"], ["spektrum", "Spektrum"], ["ucak", "Uçaklar"], ["fm", "FM dinle"], ["sensor", "Sensörler"]];
const ACIKLAMA = {
  tarama: "Geniş bir aralığı parça parça ölçer ve yayın yapan frekansları bulur.", spektrum: "Tek bir frekansın çevresindeki 2 MHz'i canlı izler.",
  ucak: "Uçakların 1090 MHz'de herkese açık yaydığı kimlik, irtifa ve konumu çözer.", fm: "FM radyo yayınını çözer ve hoparlörden çalar.", sensor: "433 MHz'deki hava istasyonu, termometre ve lastik basıncı sensörlerini okur.",
};
const HAZIR = {
  tarama: [["FM radyo", 87.5, 108], ["Havacılık", 118, 137], ["433 MHz", 430, 440], ["Karasal TV", 470, 694], ["868 MHz", 863, 870], ["GSM / 4G", 925, 960]],
  spektrum: [["FM 98", 98], ["Havacılık 127", 127], ["433,92", 433.92], ["868,3", 868.3], ["ADS-B 1090", 1090]],
};

export function radyoKur(kok, gonder) {
  let kip = "tarama", son = null, durum = null, enFazla = null, alt = -80, ust = -10;
  const alan = (ad, deger, o = {}) => el("input", { type: "number", step: "0.1", value: deger, "aria-label": ad, ...o });
  const mhz = alan("Frekans, MHz", 98.4), bas = alan("Başlangıç, MHz", 87.5), bit = alan("Bitiş, MHz", 108), kazanc = alan("Kazanç, dB", "", { step: 1, min: 0, max: 50, placeholder: "otomatik" });
  const benzetim = el("input", { type: "checkbox" });
  const L = (ad, d) => el("label", {}, ad, d);
  const lMhz = L("Frekans (MHz)", mhz), lBas = L("Başlangıç (MHz)", bas), lBit = L("Bitiş (MHz)", bit);
  const kipDugme = KIPLER.map(([k, ad]) => el("button", { metin: ad, onclick: () => { kip = k; ciz(); } }));
  const hazir = el("div", { class: "hazir" }), kipYazi = el("p", { class: "giris" }), durumYazi = el("p", { class: "okuma" });
  const baslat = el("button", { class: "birincil", metin: "Başlat", onclick: () => basla() }), durdur = el("button", { metin: "Durdur", onclick: () => gonder({ tip: "radyo", mod: "kapali" }) });
  const sp = el("canvas", { id: "spektrum" }), se = el("canvas", { id: "selale" }), okuma = el("p", { class: "okuma dar ikincil" }), uyari = el("p", { class: "benzetim", metin: "Benzetim: bu sinyaller yapaydır, çevrende duyulmuyor.", hidden: true });
  // Kaynağı bul: seçili frekansın gücü büyük yazıyla ve sesle
  let bulMhz = null, bulGuc = null, bulEnCok = 0, bulSes = false, bulBip = 0;
  const bulBaslik = el("h3"), bulSayi = el("strong"), bulNot = el("span", { class: "ikincil" }), bulCubuk = el("div", { class: "bul-cubuk" }, el("i"), el("b"));
  const bulSesDugme = el("button", { metin: "Sesle bul", "aria-pressed": "false", onclick: () => { bulSes = !bulSes; if (bulSes) sesiAc(); bulSesDugme.setAttribute("aria-pressed", bulSes); } });
  const bulBolum = el("section", { class: "bolum", hidden: true }, bulBaslik, el("p", { class: "giris", metin: "Dizüstünü yavaşça gezdir, her yerde birkaç saniye bekle. Güç arttıkça kaynağa yaklaşıyorsun. Gösterge hep tavandaysa kazancı düşürüp Başlat'a bas. Aralıklı yayınlar yalnızca yayın yaptıkları anda görünür." }),
    el("div", { class: "olcum" }, bulSayi, bulNot), bulCubuk, el("div", { class: "denetim" }, bulSesDugme, el("button", { metin: "En yükseği sıfırla", onclick: () => { bulEnCok = 0; } })));
  const cizimBolum = el("section", {}, uyari, el("div", { class: "radyo-cizim" }, sp, se), okuma);
  const tepeGovde = el("tbody"), tepeBolum = el("section", { class: "bolum" }, el("h3", { metin: "Bulunan yayınlar" }), tablo(["Frekans", "Gürültüden fark", "Bant", ""], tepeGovde));
  const ucakGovde = el("tbody"), ucakBos = el("p", { class: "ikincil" }), enlem = alan("Enlem", "", { step: "0.0001" }), boylam = alan("Boylam", "", { step: "0.0001" });
  const konumYazi = el("p", { class: "ikincil" });
  const ucakBolum = el("section", { class: "bolum" }, el("h3", { metin: "Duyulan uçaklar" }), tablo(["Uçuş", "İrtifa", "Hız", "Rota", "Uzaklık"], ucakGovde), ucakBos,
    el("div", { class: "denetim" }, L("Enlemin", enlem), L("Boylamın", boylam), el("button", { metin: "Konumumu kaydet", onclick: () => { const eksik = [enlem, boylam].find((a) => Number.isNaN(a.valueAsNumber)); if (eksik) eksik.focus(); else gonder({ tip: "konum", enlem: enlem.valueAsNumber, boylam: boylam.valueAsNumber, yukseklik: 0 }); } }), el("button", { metin: "Konumu sil", onclick: () => gonder({ tip: "konum", enlem: null }) })), konumYazi);
  const sensorGovde = el("tbody"), sensorBos = el("p", { class: "ikincil", metin: "Henüz sensör duyulmadı. Çoğu sensör dakikada bir yayın yapar." }), sensorBolum = el("section", { class: "bolum" }, el("h3", { metin: "Duyulan sensörler" }), tablo(["Sensör", "Ölçümler"], sensorGovde), sensorBos);
  const kurulum = el("section", { class: "bolum" }, el("h3", { metin: "RTL-SDR alıcısını hazırlama" }), el("ol", { class: "adimlar" },
    el("li", { metin: "RTL-SDR alıcısını antenine, sonra USB'ye tak." }), el("li", { metin: "Zadig programıyla alıcıya WinUSB sürücüsünü kur (Bulk-In, Interface 0)." }),
    el("li", {}, "Alıcının üreticisinin yayımladığı sürücü paketinin 64 bit (x64) klasöründeki bütün ", el("code", { metin: ".dll" }), " dosyalarını DigiRad'ın ", el("code", { metin: "araclar" }), " klasörüne koy."),
    el("li", {}, "Sensörler için ", el("code", { metin: "rtl_433.exe" }), " dosyasını da aynı klasöre ekle."), el("li", { metin: "Bu sayfada bir kip seçip Başlat'a bas. DigiRad'ı yeniden açman gerekmez." })),
    el("p", { class: "giris", metin: "Alıcın gelmeden bütün kipleri \"Benzetimle dene\" ile görebilirsin." }));
  kok.append(el("h2", { metin: "Radyo" }), durumYazi, el("div", { class: "kipler", role: "group", "aria-label": "Radyo kipi" }, ...kipDugme), kipYazi,
    el("div", { class: "denetim" }, lMhz, lBas, lBit, L("Kazanç (dB)", kazanc), el("label", { class: "yanyana" }, benzetim, "Benzetimle dene"), baslat, durdur), hazir, bulBolum, cizimBolum, ucakBolum, sensorBolum, tepeBolum, kurulum);

  function basla(istek = {}) {
    if (istek.mhz) { kip = istek.mod; mhz.value = istek.mhz; }
    if (kip === "fm") sesiAc();
    enFazla = null;
    if (kip !== "spektrum" || mhz.valueAsNumber !== bulMhz) bulMhz = null;
    const i = { tip: "radyo", mod: kip, benzetim: benzetim.checked };
    if (kip === "tarama") Object.assign(i, { bas: bas.valueAsNumber, bit: bit.valueAsNumber });
    if (kip === "spektrum" || kip === "fm") i.mhz = mhz.valueAsNumber;
    if (kazanc.value !== "") i.kazanc = kazanc.valueAsNumber;
    gonder(i); ciz();
  }

  function ciz() {
    kipDugme.forEach((d, i) => d.setAttribute("aria-pressed", KIPLER[i][0] === kip));
    metin(kipYazi, ACIKLAMA[kip]);
    lMhz.hidden = !["spektrum", "fm"].includes(kip); lBas.hidden = lBit.hidden = kip !== "tarama";
    bulBolum.hidden = kip !== "spektrum" || bulMhz == null; cizimBolum.hidden = tepeBolum.hidden = ["ucak", "sensor"].includes(kip); ucakBolum.hidden = kip !== "ucak"; sensorBolum.hidden = kip !== "sensor";
    if (kip === "fm" && !(mhz.valueAsNumber >= 87.5 && mhz.valueAsNumber <= 108)) mhz.value = 98.4;
    hazir.replaceChildren(...(HAZIR[kip] ?? []).map(([ad, a, b]) => el("button", { metin: ad, onclick: () => { if (kip === "tarama") { bas.value = a; bit.value = b; } else mhz.value = a; basla(); } })));
  }

  const tuval = (t) => {
    const o = Math.min(2, devicePixelRatio), g = Math.round(t.clientWidth * o), y = Math.round(t.clientHeight * o);
    if (t.width !== g || t.height !== y) { t.width = g; t.height = y; }
    return [t.getContext("2d"), g, y, o];
  };

  function spektrumCiz() {
    const [k, g, y, o] = tuval(sp);
    if (!g) return;
    k.clearRect(0, 0, g, y);
    const f = (d) => y - ((d - alt) / (ust - alt)) * (y - 26 * o), X = (i, n) => (i / (n - 1)) * g;
    k.font = `${13 * o}px Bahnschrift, "Segoe UI", sans-serif`; k.fillStyle = renk("ikincil"); k.strokeStyle = renk("cizgi"); k.lineWidth = o;
    for (let d = Math.ceil(alt / 20) * 20; d < ust; d += 20) { k.beginPath(); k.moveTo(0, f(d)); k.lineTo(g, f(d)); k.stroke(); k.fillText(`${d} dB`.replace("-", "−"), 5 * o, f(d) - 4 * o); }
    if (!son) { k.textAlign = "center"; k.font = `${16 * o}px Bahnschrift, "Segoe UI", sans-serif`; k.fillText("Başlat'a basınca spektrum burada çizilir", g / 2, y / 2); k.textAlign = "left"; return; }
    const db = son.db, yol = (v) => { k.beginPath(); v.forEach((d, i) => (i ? k.lineTo(X(i, v.length), f(d)) : k.moveTo(0, f(d)))); };
    yol(db); k.lineTo(g, y); k.lineTo(0, y); k.closePath(); k.fillStyle = renk("su-2"); k.fill();
    yol(enFazla); k.strokeStyle = renk("kara-3"); k.lineWidth = o; k.stroke();
    yol(db); k.strokeStyle = renk("ble"); k.lineWidth = 1.6 * o; k.stroke();
    k.fillStyle = renk("ikincil"); k.textAlign = "center";
    const adim = [0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100].find((a) => (son.bit - son.bas) / a <= 9);
    for (let m = Math.ceil(son.bas / adim) * adim; m < son.bit; m += adim) { const x = ((m - son.bas) / (son.bit - son.bas)) * g; if (x > 40 * o && x < g - 30 * o) k.fillText(mhzYazisi(m, adim < 0.1 ? 2 : adim < 1 ? 1 : 0).replace(" MHz", ""), x, 15 * o); }
    k.fillStyle = renk("wifi");
    for (const t of son.tepeler ?? []) { const x = ((t.mhz - son.bas) / (son.bit - son.bas)) * g, ty = Math.max(20 * o, f(t.db) - 9 * o); k.beginPath(); k.moveTo(x, ty + 5 * o); k.lineTo(x - 4 * o, ty - 3 * o); k.lineTo(x + 4 * o, ty - 3 * o); k.fill(); }
    k.textAlign = "left";
  }

  function selaleCiz() {
    const [k, g, y] = tuval(se);
    if (!g) return;
    const satir = Math.max(2, Math.round(y / 110));
    k.drawImage(se, 0, 0, g, y - satir, 0, satir, g, y - satir);
    const db = son.db, resim = k.createImageData(g, 1);
    for (let x = 0; x < g; x++) {
      const v = Math.min(1, Math.max(0, (db[Math.floor((x / g) * db.length)] - alt) / (ust - alt))), r = renkler[Math.round(v * 255)];
      resim.data.set(r, x * 4);
    }
    for (let i = 0; i < satir; i++) k.putImageData(resim, 0, i);
  }
  let renkler = [];
  function tema() {
    const t = el("canvas", { width: 256, height: 1 }), k = t.getContext("2d", { willReadFrequently: true }), gr = k.createLinearGradient(0, 0, 256, 0);
    ["derin", "su-2", "su-3", "kara-1", "kara-3", "wifi"].forEach((r, i) => gr.addColorStop([0, 0.2, 0.38, 0.55, 0.75, 1][i], renk(r)));
    k.fillStyle = gr; k.fillRect(0, 0, 256, 1);
    const v = k.getImageData(0, 0, 256, 1).data;
    renkler = Array.from({ length: 256 }, (_, i) => [v[i * 4], v[i * 4 + 1], v[i * 4 + 2], 255]);
    spektrumCiz();
  }

  sp.addEventListener("pointermove", (e) => {
    if (!son) return;
    const o = e.offsetX / sp.clientWidth, i = Math.min(son.db.length - 1, Math.max(0, Math.floor(o * son.db.length)));
    metin(okuma, `${mhzYazisi(son.bas + o * (son.bit - son.bas), 3)}, ${sayi(son.db[i], 1)} dB`);
  });
  sp.addEventListener("click", (e) => { if (son && durum?.radyo.mod !== "fm") basla({ mod: "spektrum", mhz: +(son.bas + (e.offsetX / sp.clientWidth) * (son.bit - son.bas)).toFixed(3) }); });
  new ResizeObserver(() => spektrumCiz()).observe(sp);

  function kare(m) {
    if (son && (son.bas !== m.bas || son.bit !== m.bit)) { enFazla = null; se.getContext("2d").clearRect(0, 0, se.width, se.height); }
    // Süren taramada önceki turun tepeleri kalır, işaretler yanıp sönmez
    if (!m.tamam && son?.bas === m.bas && son.bit === m.bit) m.tepeler = son.tepeler;
    son = m;
    enFazla = enFazla?.length === m.db.length ? enFazla.map((v, i) => Math.max(v - 0.15, m.db[i])) : [...m.db];
    const s = [...m.db].sort((a, b) => a - b), a = s[Math.floor(s.length * 0.1)] - 6, z = Math.max(s.at(-1) + 6, a + 45);
    alt += (a - alt) * 0.2; ust += (z - ust) * 0.2;
    uyari.hidden = !m.benzetim;
    if (bulMhz != null && m.mod === "spektrum") bulCiz(m);
    if (kok.hidden) return;
    spektrumCiz();
    if (m.tamam) {
      selaleCiz();
      listele(tepeGovde, m.tepeler, (t) => t.mhz.toFixed(m.mod === "tarama" ? 1 : 2), () => el("tr", {}, el("td", { class: "dar" }), el("td", { class: "dar" }), el("td"), el("td", {}, el("button"))), (n, t) => {
        const fm = t.mhz >= 87.5 && t.mhz <= 108;
        metin(n.children[0], mhzYazisi(t.mhz, 2)); metin(n.children[1], `${sayi(t.fark)} dB`); metin(n.children[2], t.bant ?? "");
        const d = n.children[3].firstChild; metin(d, fm ? "Dinle" : "Yakından bak");
        d.onclick = () => basla({ mod: fm ? "fm" : "spektrum", mhz: fm ? Math.round(t.mhz * 10) / 10 : t.mhz });
      });
    }
  }

  function bulCiz(m) {
    const v = Math.max(0, yayinGucu(m.db, m.bas, m.bit, bulMhz));
    bulGuc = bulGuc == null ? v : bulGuc + (v - bulGuc) * 0.35; bulEnCok = Math.max(bulEnCok, bulGuc);
    metin(bulSayi, `${sayi(bulGuc)} dB`); metin(bulNot, bulGuc < 6 ? "Şu an duyulmuyor." : `En yüksek ${sayi(bulEnCok)} dB`);
    bulCubuk.children[0].style.width = `${Math.min(100, (bulGuc / 70) * 100)}%`; bulCubuk.children[1].style.left = `${Math.min(100, (bulEnCok / 70) * 100)}%`;
    if (bulSes && bulGuc >= 6 && performance.now() - bulBip > 350) { bulBip = performance.now(); bip(bulGuc - 100); }
  }

  function bul(f) {
    if (kazanc.value === "") kazanc.value = 30; // otomatik kazanç yaklaşınca kendini kısar, güç karşılaştırılamaz
    if (durum?.demo) benzetim.checked = true;
    bulMhz = +f.toFixed(3); bulGuc = null; bulEnCok = 0;
    metin(bulBaslik, `Kaynağı bul: ${mhzYazisi(bulMhz, 3)}`);
    basla({ mod: "spektrum", mhz: bulMhz });
    bulBolum.scrollIntoView({ block: "start" });
  }

  function guncelle(d) {
    const ilk = !durum;
    durum = d;
    if (ilk && !["kapali", "nobet"].includes(d.radyo.mod)) { kip = d.radyo.mod; ciz(); }
    const r = d.kaynaklar.find((k) => k.ad === "radyo");
    metin(durumYazi, r.mesaj); durumYazi.style.color = r.hal === "hata" ? "var(--uyari)" : "";
    metin(durdur, d.nobet.acik ? "Nöbete dön" : "Durdur"); durdur.disabled = ["kapali", "nobet"].includes(d.radyo.mod);
    benzetim.disabled = d.demo; if (d.demo) benzetim.checked = true;
    kurulum.hidden = r.hal === "calisiyor" && !d.radyo.benzetim && !d.demo;
    const ucak = d.cihazlar.filter((c) => c.kaynak === "ucak");
    listele(ucakGovde, ucak, (c) => c.kimlik, () => el("tr", {}, ...Array.from({ length: 5 }, () => el("td", { class: "dar" }))), (n, c) => [c.ad ?? c.kimlik, c.ek.irtifa_m != null ? `${sayi(c.ek.irtifa_m)} m` : "—", c.ek.hiz_kmsa != null ? `${sayi(c.ek.hiz_kmsa)} km/sa` : "—", c.ek.rota != null ? `${c.ek.rota}°` : "—", c.uzaklik ? uzaklikYazisi(c.uzaklik) : "—"].forEach((v, i) => metin(n.children[i], v)));
    metin(ucakBos, ucak.length ? "" : d.radyo.mod === "ucak" && r.hal === "calisiyor" ? "Dinleniyor. Uçak görmek için anten gökyüzünü görmeli." : "Uçak kipini başlatınca burada listelenir.");
    metin(konumYazi, d.konum ? `Konumun kayıtlı (${sayi(d.konum.enlem, 3)}, ${sayi(d.konum.boylam, 3)}) ve yalnızca bu bilgisayarda duruyor. Uçaklar haritada gerçek yönleriyle görünür.` : "Uçakların haritada gerçek yönleriyle görünmesi için konumunu gir. Yalnızca bu bilgisayarda saklanır.");
    const sensor = d.cihazlar.filter((c) => c.kaynak === "sensor");
    listele(sensorGovde, sensor, (c) => c.kimlik, () => el("tr", {}, el("td"), el("td", { class: "dar" })), (n, c) => { metin(n.children[0], c.kimlik); metin(n.children[1], Object.entries(c.ek.olcumler).map(([k, v]) => `${k} ${v}`).join(", ")); });
    sensorBos.hidden = !!sensor.length;
  }
  ciz();
  return { kare, guncelle, tema, bul, gorunur: () => spektrumCiz() };
}
const tablo = (basliklar, govde) => el("div", { class: "tablo-kap" }, el("table", {}, el("thead", {}, el("tr", {}, ...basliklar.map((b) => el("th", { metin: b })))), govde));
