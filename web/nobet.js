// Nöbet: 24 saatlik günlük. Ne zaman dinlendi, ne duyuldu, hangisi hâlâ incelenmedi.
import { el, metin, renk, listele } from "./yardimci.js";
import { imzaYazisi, ulkeAdi } from "./baglanti.js";
import { sayi, mhzYazisi, uzunSure, boyutYazisi, nobetBasamagi, dinlenenOran } from "./olcek.js";

const SURELER = [[1, "1 saat"], [24, "24 saat"], [168, "7 gün"], [720, "30 gün"]];
const KAPSAM = [["wifi", "WiFi"], ["ble", "Bluetooth"], ["radyo", "Radyo"], ["tam", "Tam izleme"]];
const OLAY = { yeni: "İlk kez duyuldu", kayboldu: "Kayboldu", dondu: "Geri geldi", guclendi: "Güçlendi", takip: "Takip etiketi olabilir" };
const RENKLER = ["su-1", "su-2", "su-3", "kara-1", "kara-2", "kara-3"];
const GRUPLAR = [
  ["radyo", "Radyo yayınları", "Alıcının duyduğu frekanslar. Güç, o frekanstaki gürültüden farktır. Bir satırda Kaynağı bul'a basıp dizüstünle evde gezersen güç arttıkça kaynağa yaklaşırsın."],
  ["telefon", "Telefon bantları", "Telefonların baz istasyonuna yayın yaptığı bantlar. Güçlü yayın varsa yakında en az bir telefon veya SIM kartlı cihaz var demektir. Telefonlar aynı frekansları paylaştığı için kaç tane olduğu buradan anlaşılamaz. 2100 MHz ve üstü bu alıcının dışındadır."],
  ["wifi", "WiFi yayınları", ""],
  ["ble", "Bluetooth yayınları", "Telefon ve kulaklıkların çoğu adresini birkaç dakikada bir değiştirir. Bunlar tek tek izlenemediği için üreticisine göre tek satırda toplanır. Takip etiketleri de adresini yaklaşık günde bir değiştirir; tanıdık işaretini ertesi gün yeniden koyman gerekebilir."],
  ["komsu", "Yerel ağındaki cihazlar", "Bu bilgisayarın yakın zamanda konuştuğu cihazlar. Modeme bağlı her cihaz görünmeyebilir."],
  ["baglanti", "İnternet bağlantıları", "Bu bilgisayardaki programların ne zaman nereye bağlandığı. Gönderilen içerik ve evdeki öbür cihazların bağlantıları görülmez. Kısa süren ve UDP bağlantıları, veri miktarı ve site adları yalnızca Bağlantılar ekranındaki tam izleme açıkken yazılır."],
  ["port", "Dışarıdan bağlantı bekleyen programlar", ""],
];
const onem = (c) => (c.tanim?.startsWith("Tanımlı") ? 0 : c.tanim?.startsWith("Alıcının") ? 2 : 1);
const an = (t) => new Date(t * 1000).toLocaleString("tr-TR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const guc = (c, d) => (d == null ? "" : c.kaynak === "wifi" || c.kaynak === "ble" ? `−${sayi(Math.abs(Math.round(d)))} dBm` : `${sayi(d)} dB`);
const adi = (c) => (c.kaynak === "radyo" && !c.grup && c.mhz ? mhzYazisi(c.mhz, 3) : c.ad || (c.kaynak === "wifi" ? "Gizli ağ" : c.kaynak === "ble" ? "Adsız cihaz" : c.kimlik));

export function nobetKur(kok, gonder, onBul) {
  let n = null, durum = null, saat = 24, kip = "yeni", ara = "";
  const iste = (tip, ek) => gonder({ tip, saat, ...ek });
  const halYazi = el("p", { class: "nobet-hal" }), ogrenYazi = el("p", { class: "giris" });
  const baslat = el("button", { class: "birincil", metin: "Nöbeti başlat", onclick: () => iste("nobet_baslat") });
  const bitir = onayli("Nöbeti bitir", "Evet, bitir", () => iste("nobet_bitir"));
  const ogren = onayli("Yeniden öğren", "24 saat yeniden öğren", () => iste("nobet_ogren"));
  const sil = onayli("Günlüğü sil", "Bütün günlüğü kalıcı sil", () => iste("nobet_sil"));
  const excelOlay = el("a", { class: "dugme", metin: "Olayları Excel'e aktar", href: "/nobet/olaylar.csv", download: "" });
  const excelDk = el("a", { class: "dugme", metin: "Bütün günlüğü Excel'e aktar", href: "/nobet/dakikalar.csv", download: "" });
  const excelBag = el("a", { class: "dugme", metin: "Bağlantıları Excel'e aktar", href: "/nobet/baglantilar.csv", download: "" });
  const excelSite = el("a", { class: "dugme", metin: "Site adlarını Excel'e aktar", href: "/nobet/siteler.csv", download: "" });
  const siteSil = onayli("Site adlarını sil", "Adları kalıcı sil", () => { gonder({ tip: "site_sil" }); iste("nobet"); });
  const sureDugme = SURELER.map(([s, ad]) => el("button", { metin: ad, onclick: () => { saat = s; iste("nobet"); ciz(); } }));
  const kapsam = el("div"), eksen = el("div", { class: "dar" });
  const olaylar = el("ol", { class: "olaylar" }), olayBos = el("p", { class: "ikincil" });
  const kipDugme = [["yeni", "İncelenmemiş"], ["tanidik", "Tanıdıklarım"], ["hepsi", "Hepsi"]].map(([k, ad]) => [k, ad, el("button", { onclick: () => { kip = k; ciz(); } })]);
  const arama = el("input", { type: "search", placeholder: "Ad, frekans veya adres ara", "aria-label": "Günlükte ara", oninput: () => { ara = arama.value; ciz(); } });
  const listeBos = el("p", { class: "ikincil" });
  const gruplar = GRUPLAR.map(([k, ad, yazi]) => { const liste = el("div"); return { k, liste, bolum: el("section", { class: "nobet-grup" }, el("h4", { metin: ad }), yazi && el("p", { class: "giris", metin: yazi }), liste) }; });
  const icerik = el("div", { hidden: true },
    el("section", { class: "bolum" }, el("h3", { metin: "Ne zaman dinlendi" }), el("p", { class: "giris", metin: "Taralı yerlerde dinleme yoktu: bilgisayar uyuyordu, DigiRad kapalıydı veya alıcı takılı değildi. O sürede ne olduğu bilinmez." }),
      el("div", { class: "kipler", role: "group", "aria-label": "Gösterilen süre" }, sureDugme), el("div", { class: "nz zaman-ekseni" }, el("span"), eksen, el("span")), kapsam),
    el("section", { class: "bolum" }, el("h3", { metin: "Olaylar" }), olayBos, olaylar),
    el("section", { class: "bolum" }, el("h3", { metin: "Duyulan yayınlar" }),
      el("p", { class: "giris", metin: "Bir cihaz nöbetten önce de orada olabilir, bu yüzden DigiRad hiçbirini kendiliğinden güvenli saymaz. Evdeki bir cihazı kapatınca satırı kesiliyorsa o satır odur; Tanıyorum'a bas. Geriye kalanlar bakman gerekenlerdir." }),
      el("div", { class: "kayit-arac" }, el("div", { class: "kipler", role: "group", "aria-label": "Yayın süzgeci" }, kipDugme.map((x) => x[2])), arama), listeBos, gruplar.map((g) => g.bolum)));
  kok.append(el("h2", { metin: "Nöbet" }), halYazi, ogrenYazi, el("div", { class: "denetim" }, baslat, bitir, excelOlay, excelBag, excelSite, excelDk, siteSil, ogren, sil), icerik,
    el("section", { class: "bolum" }, el("h3", { metin: "Şüpheli bir cihaz bulursan" }), el("p", { class: "giris", metin: "Dokunmadan ve sökmeden önce yerinde fotoğrafını çek, bu günlüğü Excel'e aktarıp sakla ve polise veya savcılığa başvur. Listenin temiz olması dinlenmediğini kanıtlamaz: yalnızca kayıt yapan veya kablolu bir cihaz yayın yapmaz." })));

  function onayli(ad, onayAdi, is_) {
    let z = null;
    const d = el("button", { metin: ad, onclick: () => {
      if (z) { clearTimeout(z); z = null; metin(d, ad); d.classList.remove("sil-onay"); return is_(); }
      metin(d, onayAdi); d.classList.add("sil-onay");
      z = setTimeout(() => { z = null; metin(d, ad); d.classList.remove("sil-onay"); }, 5000);
    } });
    return d;
  }

  function tuval(t, kaynak, noktalar) {
    const o = devicePixelRatio, g = (t.width = Math.max(1, Math.round(t.clientWidth * o))), y = (t.height = Math.max(1, Math.round(t.clientHeight * o))), k = t.getContext("2d");
    const sure = n.bit - n.bas, X = (z) => Math.round(((z - n.bas) / sure) * g);
    // Önce her yer taralı, sonra dinlenen aralıklar temizlenir
    k.strokeStyle = renk("cizgi"); k.lineWidth = o; k.beginPath();
    for (let x = -y; x < g; x += 7 * o) { k.moveTo(x, y); k.lineTo(x + y, 0); }
    k.stroke();
    k.fillStyle = renk(noktalar ? "derin" : "su-3");
    for (const [a, b] of n.dinleme[kaynak] ?? []) { k.clearRect(X(a), 0, Math.max(1, X(b) - X(a)), y); k.fillRect(X(a), 0, Math.max(1, X(b) - X(a)), y); }
    if (!noktalar) return;
    const renkler = RENKLER.map(renk), sirt = renk("ikincil"), ince = Math.max(1, Math.round(o)), en = Math.max(ince, Math.ceil((Math.max(n.dilim, 60) / sure) * g));
    for (const [d, v] of noktalar) {
      const b = nobetBasamagi(kaynak, v), h = Math.round(((b + 1) / 6) * y), x = X(n.bas + d * n.dilim);
      k.fillStyle = renkler[b]; k.fillRect(x, y - h, en, h);
      k.fillStyle = sirt; k.fillRect(x, y - h, en, ince);
    }
  }

  const hedefYazisi = (c) => c.hedefler.map((h) => h.ad ?? h.ip).filter((h) => !c.ad.endsWith(h)).join(", ");
  const alt = (c) => c.kaynak === "baglanti" ? [c.tanim, c.trafik && `${boyutYazisi(c.trafik[0])} gitti, ${boyutYazisi(c.trafik[1])} geldi`, hedefYazisi(c) && `son adresler ${hedefYazisi(c)}`, [...new Set(c.hedefler.map((h) => ulkeAdi(h.ulke)).filter(Boolean))].join(" ve "), c.program?.isaret].filter(Boolean).join(", ") : [c.kaynak === "radyo" || c.kaynak === "port" || !c.ad || c.kaynak === "komsu" ? c.tanim : [c.tanim, !c.grup && c.kimlik].filter(Boolean).join(", "),
    c.kaynak === "ble" && c.grup ? `aynı dakikada en çok ${sayi(Math.max(...c.noktalar.map((p) => p[2])))} adres` : null].filter(Boolean).join(", ") || c.kimlik;

  function ciz() {
    const acik = !!durum?.nobet.acik;
    baslat.hidden = acik; bitir.hidden = ogren.hidden = !acik; sil.hidden = acik || !n?.var; excelOlay.hidden = excelBag.hidden = excelDk.hidden = !n?.var; excelSite.hidden = siteSil.hidden = !n?.site_sayisi;
    sureDugme.forEach((d, i) => d.setAttribute("aria-pressed", SURELER[i][0] === saat));
    const radyo = durum?.kaynaklar.find((k) => k.ad === "radyo");
    metin(halYazi, acik && n?.baslangic ? `Nöbet ${uzunSure(Math.max(0, Date.now() / 1000 - n.baslangic))} önce başladı. Bilgisayar kendiliğinden uyumaz; kapağını açık, fişini takılı bırak.` : acik ? "Nöbet sürüyor."
      : "Nöbet kapalı. Başlatınca duyulan her yayın dakika dakika günlüğe yazılır; ilk kez duyulan, kaybolan ve güçlenenler ayrıca listelenir.");
    const sonOgrenme = Math.max(0, ...Object.values(n?.ogrenme ?? {})) - Date.now() / 1000;
    metin(ogrenYazi, !acik ? "Konuşma ve veri içeriği kaydedilmez, yalnızca hangi yayının ne zaman ve ne güçte duyulduğu yazılır." : [sonOgrenme > 0 ? `Çevreni öğreniyor, ${uzunSure(sonOgrenme)} kaldı. Bu sürede ilk kez duyulanlar olay yazılmaz ama aşağıda incelenmemiş olarak durur.` : "", radyo && radyo.hal !== "calisiyor" ? `Radyo: ${radyo.mesaj}` : ""].filter(Boolean).join(" "));
    icerik.hidden = !n?.var;
    if (kok.hidden || !n?.var) return;
    const bugun = n.bit - n.bas <= 86400;
    eksen.replaceChildren(...[0, 0.5, 1].map((o) => el("span", { metin: bugun ? new Date((n.bas + o * (n.bit - n.bas)) * 1000).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" }) : an(n.bas + o * (n.bit - n.bas)) })));
    listele(kapsam, KAPSAM, (k) => k[0], ([k, ad]) => el("div", { class: "nz" }, el("span", { class: "kim" }, el("span", { class: "isaret", "data-k": k, "aria-hidden": "true" }), el("b", { metin: ad })), el("canvas", { class: "ince" }), el("span", { class: "dar" })), (d, [k]) => {
      metin(d.lastElementChild, `%${sayi(100 * dinlenenOran(n.dinleme[k] ?? [], n.bas, n.bit))} dinlendi`); tuval(d.children[1], k, null);
    });
    const tanidik = new Set(n.cihazlar.filter((c) => c.tanidik).map((c) => c.no)), gorunenOlay = n.olaylar.filter((o) => !tanidik.has(o.no));
    metin(olayBos, gorunenOlay.length ? "" : `Seçilen sürede olay yok.${sonOgrenme > 0 ? " Öğrenme sürerken bu beklenir." : ""}`);
    listele(olaylar, gorunenOlay, (o) => o.id, (o) => el("li", {}, el("time", { class: "dar", metin: an(o.zaman) }), el("span", { class: "isaret", "data-k": o.kaynak, "aria-hidden": "true" }), el("div", {}, el("b"), el("p", { class: "ikincil" }))), (d, o) => {
      metin(d.querySelector("b"), `${OLAY[o.tur] ?? o.tur}: ${adi(o)}`); metin(d.querySelector("p"), [o.metin, o.guc != null && `Güç ${guc(o, o.guc)}.`].filter(Boolean).join(" "));
    });
    const say = { yeni: n.cihazlar.filter((c) => !c.tanidik).length, tanidik: tanidik.size, hepsi: n.cihazlar.length };
    for (const [k, ad, d] of kipDugme) { metin(d, `${ad} (${sayi(say[k])})`); d.setAttribute("aria-pressed", k === kip); }
    const a = ara.toLocaleLowerCase("tr"), gorunen = n.cihazlar.filter((c) => (kip === "hepsi" || !!c.tanidik === (kip === "tanidik")) && [adi(c), c.kimlik, c.tanim, ...(c.hedefler ?? []).flatMap((h) => [h.ip, h.ad])].join(" ").toLocaleLowerCase("tr").includes(a));
    metin(listeBos, !n.cihazlar.length ? "Henüz yayın yok. İlk satırlar bir dakika dolunca gelir." : !gorunen.length ? (ara ? "Bu aramayla eşleşen yayın yok." : kip === "yeni" ? "İncelenmemiş yayın kalmadı." : "Henüz bir yayını tanıdık olarak işaretlemedin.") : n.gizlenen ? `En az duyulan ${sayi(n.gizlenen)} yayın gösterilmiyor, Excel dosyalarında yer alır.` : "");
    for (const g of gruplar) {
      const l = gorunen.filter((c) => c.kaynak === g.k);
      if (g.k === "radyo") l.sort((x, y) => onem(x) - onem(y)); // açıklaması olmayan frekanslar önce
      g.bolum.hidden = !l.length;
      listele(g.liste, l, (c) => c.no, (c) => el("div", { class: "nz" }, el("span", { class: "kim" }, el("span", { class: "isaret", "data-k": c.kaynak, "aria-hidden": "true" }), el("b"), el("small")), el("canvas", { "aria-hidden": "true" }), el("span", { class: "dar" }),
        el("span", { class: "dugmeler" }, c.kaynak === "radyo" && !c.grup && el("button", { metin: "Kaynağı bul", onclick: () => onBul(c.mhz) }), el("button", { class: "tani" }))), (d, c) => {
        metin(d.querySelector("b"), adi(c)); metin(d.querySelector("small"), alt(c));
        d.title = `İlk ${an(c.ilk)}, son ${an(c.son)}. Toplam ${uzunSure(c.dakika * 60)} duyuldu.${c.program ? ` ${[c.program.aciklama, `imza: ${imzaYazisi(c.program)}`, c.program.yol].filter(Boolean).join(", ")}` : ""}`;
        metin(d.children[2], guc(c, c.en_guclu));
        const t = d.querySelector(".tani"); metin(t, c.tanidik ? "İşareti kaldır" : "Tanıyorum"); t.onclick = () => iste("nobet_tani", { no: c.no, deger: !c.tanidik });
        tuval(d.children[1], c.kaynak, c.noktalar);
      });
    }
  }
  let bekleyen = 0;
  new ResizeObserver(() => { cancelAnimationFrame(bekleyen); bekleyen = requestAnimationFrame(ciz); }).observe(kok);
  setInterval(() => { if (!kok.hidden && !document.hidden) iste("nobet"); }, 20000);

  return {
    gorunur() { iste("nobet"); ciz(); }, tema: ciz,
    guncelle(d) { const degisti = durum?.nobet.acik !== d.nobet.acik; durum = d; if (degisti) ciz(); },
    veri(m) { if (m.saat === saat) { n = m; ciz(); } },
  };
}
