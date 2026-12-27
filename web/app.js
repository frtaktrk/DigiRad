import { el, metin, listele } from "./yardimci.js";
import { gecer } from "./olcek.js";
import { sahneKur } from "./sahne.js";
import { panelKur } from "./panel.js";
import { kanallarKur } from "./kanallar.js";
import { baglantiKur } from "./baglanti.js";
import { radyoKur } from "./radyo.js";
import { kayitlarKur } from "./kayitlar.js";
import { nobetKur } from "./nobet.js";
import { sesiAc, pcmCal, bip } from "./ses.js";

const $ = (id) => document.getElementById(id);
const KAYNAK = { wifi: "WiFi", ble: "Bluetooth", uydu: "Uydu", radyo: "Radyo", demo: "Demo" };
const TURLER = [["wifi", "WiFi"], ["ble", "Bluetooth"], ["uydu", "Uydular"], ["ucak", "Uçaklar"], ["sensor", "Sensörler"]];
const EKRANLAR = ["cevre", "nobet", "kanallar", "radyo", "ag", "kayitlar"];
const suzgec = { turler: {}, enAzDbm: -100, ara: "" };
let durum = null, secili = null, gorunum = "cevre", sesAcik = false, ws = null, bildirim = null, kopuk = false, kayitHali = null;

const gonder = (m) => ws?.readyState === WebSocket.OPEN && ws.send(JSON.stringify(m));

function sec(k) {
  secili = k && k !== secili ? k : null;
  sesAcik = sesAcik && !!secili;
  if (secili) { gonder({ tip: "gecmis", anahtar: secili }); $("yan").scrollTo({ top: 0 }); }
  sahne.sec(secili);
  yenile();
}

const sahne = sahneKur($("sahne"), sec);
const panel = panelKur($("yan"), {
  onSec: (k) => { if (k && gorunum !== "cevre" && gorunum !== "kanallar") git("cevre"); sec(k); },
  onSesleBul: () => { sesAcik = !sesAcik; if (sesAcik) sesiAc(); yenile(); },
  onAra: (v) => { suzgec.ara = v; yenile(); },
});
const kanallar = kanallarKur($("g-kanallar"), sec), baglanti = baglantiKur($("g-ag"), gonder), radyo = radyoKur($("g-radyo"), gonder), kayitlar = kayitlarKur($("g-kayitlar"), gonder);
const nobet = nobetKur($("g-nobet"), gonder, (mhz) => { git("radyo"); radyo.bul(mhz); });

// Süzgeç
const turDugme = TURLER.map(([k, ad]) => el("button", { class: "tur", "aria-pressed": "true", onclick: (e) => {
  const a = suzgec.turler[k] === false; suzgec.turler[k] = a; e.currentTarget.setAttribute("aria-pressed", a); yenile();
} }, el("span", { class: "isaret", "data-k": k, "aria-hidden": "true" }), ad));
const sinirYazi = el("span", { class: "dar" });
const sinir = el("input", { type: "range", min: -100, max: -30, step: 5, value: -100, "aria-label": "En düşük sinyal gücü", oninput: () => { suzgec.enAzDbm = +sinir.value; yenile(); } });
$("suzgec").append(...turDugme, el("label", {}, sinir, sinirYazi));

function yenile() {
  metin(sinirYazi, suzgec.enAzDbm <= -100 ? "Bütün güçler" : `En az −${-suzgec.enAzDbm} dBm`);
  if (!durum) return;
  const gorunen = durum.cihazlar.filter((c) => gecer(c, suzgec));
  sahne.guncelle(gorunen);
  panel.guncelle(durum, gorunen, secili, sesAcik);
  if (gorunum === "kanallar") kanallar.guncelle(durum, secili);
  if (gorunum === "ag") baglanti.guncelle(durum);
  radyo.guncelle(durum);
  nobet.guncelle(durum);
  document.querySelector('[data-gorunum="nobet"]').dataset.acik = durum.nobet.acik;
  TURLER.forEach(([k], i) => { turDugme[i].hidden = i > 1 && !durum.cihazlar.some((c) => c.kaynak === k); });
  listele($("kaynaklar"), durum.kaynaklar, (k) => k.ad, () => el("li", {}, el("span", { class: "nokta", "aria-hidden": "true" }), el("span")), (n, k) => {
    n.dataset.hal = k.hal; n.title = k.mesaj; metin(n.children[1], `${KAYNAK[k.ad] ?? k.ad}${{ calisiyor: "", hata: ": sorun var", yok: ": takılı değil", kapali: ": kapalı", basliyor: ": başlıyor" }[k.hal] ?? ""}`);
  });
  metin($("duraklat"), durum.duraklatildi ? "Devam et" : "Duraklat"); $("duraklat").setAttribute("aria-pressed", durum.duraklatildi);
  if (gorunum === "kayitlar" && kayitHali !== durum.kayit) kayitlar.gorunur();
  kayitHali = durum.kayit;
  metin($("kayit"), durum.kayit ? "Kaydı bitir" : "Kaydet"); $("kayit").setAttribute("aria-pressed", !!durum.kayit);
  serit();
}

function serit() {
  const m = [];
  if (kopuk) m.push("DigiRad'a ulaşılamıyor, yeniden deneniyor. DigiRad penceresinin açık olduğunu denetle.");
  if (durum) {
    if (durum.demo) m.push("Demo: gösterilen cihazlar uydurmadır. Gerçek sinyaller için DigiRad'ı demo olmadan aç.");
    m.push(...durum.kaynaklar.filter((k) => k.hal === "hata").map((k) => k.mesaj));
    if (durum.duraklatildi) m.push("Dinleme duraklatıldı, son görüntü donduruldu.");
    if (durum.nobet.hata) m.push("Nöbet günlüğüne yazılamıyor. Diskte yer olduğunu ve veri klasörünün yazılabilir olduğunu denetle.");
    if (durum.kayit) m.push(`Kaydediliyor: ${durum.kayit}`);
  }
  if (bildirim) m.push(bildirim);
  const s = $("serit");
  s.classList.toggle("hata", kopuk || !!durum?.kaynaklar.some((k) => k.hal === "hata"));
  s.hidden = !m.length;
  if (s._son !== m.join("|")) { s._son = m.join("|"); s.replaceChildren(...m.map((x) => el("p", { metin: x }))); }
}

function git(g) {
  gorunum = g;
  for (const b of document.querySelectorAll("[data-gorunum]")) b.dataset.gorunum === g ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current");
  for (const x of EKRANLAR) $(`g-${x}`).hidden = x !== g;
  $("yan").hidden = g === "kayitlar" || g === "nobet"; // canlı liste kayıttaki cihazlarla karışmasın
  sahne.gorunur(g === "cevre");
  if (g === "radyo") radyo.gorunur();
  if (g === "kayitlar") kayitlar.gorunur();
  if (g === "nobet") nobet.gorunur();
  history.replaceState(null, "", `#${g}`);
  yenile();
}
document.querySelectorAll("[data-gorunum]").forEach((b) => b.addEventListener("click", () => git(b.dataset.gorunum)));
$("duraklat").onclick = () => gonder({ tip: durum?.duraklatildi ? "devam" : "duraklat" });
$("kayit").onclick = () => gonder({ tip: durum?.kayit ? "kayit_durdur" : "kayit_baslat" });
$("ustten").onclick = () => sahne.bak(true);
$("egik").onclick = () => sahne.bak(false);
addEventListener("keydown", (e) => { if (e.key === "Escape" && secili) sec(null); });

function tema(t) {
  document.documentElement.dataset.tema = t;
  metin($("tema"), t === "gece" ? "Gündüz" : "Gece");
  sahne.tema(); radyo.tema(); kayitlar.tema(); nobet.tema();
}
$("tema").onclick = () => { const t = document.documentElement.dataset.tema === "gece" ? "gunduz" : "gece"; localStorage.setItem("tema", t); tema(t); };
tema(localStorage.getItem("tema") ?? (matchMedia("(prefers-color-scheme: dark)").matches ? "gece" : "gunduz"));

function baglan() {
  ws = new WebSocket(`ws://${location.host}/ws`);
  ws.binaryType = "arraybuffer";
  ws.onopen = () => { kopuk = false; serit(); if (gorunum === "kayitlar") kayitlar.gorunur(); if (gorunum === "nobet") nobet.gorunur(); };
  ws.onmessage = ({ data }) => {
    if (typeof data !== "string") return pcmCal(data);
    const m = JSON.parse(data);
    if (m.tip === "durum") {
      durum = m; yenile();
      if (secili) gonder({ tip: "gecmis", anahtar: secili });
      const c = sesAcik && durum.cihazlar.find((x) => x.anahtar === secili);
      if (c && !c.soluk) bip(c.dbm);
    } else if (m.tip === "gecmis" && m.anahtar === secili) panel.gecmis(m);
    else if (m.tip === "spektrum") radyo.kare(m);
    else if (m.tip === "kayitlar") kayitlar.liste(m.liste);
    else if (m.tip === "kayit_ici") kayitlar.ac(m);
    else if (m.tip === "nobet") nobet.veri(m);
    else if (m.tip === "bildirim") { bildirim = m.mesaj; serit(); setTimeout(() => { bildirim = null; serit(); }, 7000); }
  };
  ws.onclose = () => { kopuk = true; serit(); setTimeout(baglan, 2000); };
}
baglan();
git(EKRANLAR.includes(location.hash.slice(1)) ? location.hash.slice(1) : "cevre");
