// Bitmiş kayıtlar: liste, her cihazın sinyal izi, seçilen cihazın grafiği ve Excel'e aktarma
import { el, svg, metin, renk, listele } from "./yardimci.js";
import { sayi, mhzYazisi, uzunSure, boyutYazisi, gucBasamagi, parcalar } from "./olcek.js";

const TUR = { wifi: "WiFi", ble: "Bluetooth", uydu: "Uydu", ucak: "Uçak", sensor: "Sensör" };
const RENKLER = ["su-1", "su-2", "su-3", "kara-1", "kara-2", "kara-3"];
const EXCEL_SATIRI = 1048575;
const gun = (t) => new Date(t * 1000).toLocaleString("tr-TR", { day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" });
const saat = (t) => new Date(t * 1000).toLocaleTimeString("tr-TR");
const guc = (d) => `−${sayi(Math.abs(Math.round(d)))} dBm`;
const adi = (c) => c.ad || (c.kaynak === "wifi" ? "Gizli ağ" : c.tanim || "Adsız cihaz");

export function kayitlarKur(kok, gonder) {
  let kayit = null, secili = null, ara = "", acilan = null;
  const bos = el("p", { class: "giris" }), liste = el("div"), icerik = el("section", { class: "bolum", hidden: true });
  kok.append(el("h2", { metin: "Kayıtlar" }), el("p", { class: "giris", metin: "Yukarıdaki Kaydet düğmesi duyulan sinyalleri bir dosyaya yazar. Bitirdiğin kayıtlar burada açılır ve yalnızca bu bilgisayarda durur." }), bos, liste, icerik);

  const baslik = el("h3"), ozet = el("p", { class: "giris" }), izler = el("div"), detay = el("div", { class: "iz-detay" });
  const arama = el("input", { type: "search", placeholder: "Ad, tür veya adres ara", "aria-label": "Kayıtta cihaz ara", oninput: () => { ara = arama.value; ciz(); } });
  const eksen = el("div", { class: "dar" }), yok = el("p", { class: "ikincil" });
  const lejant = el("div", { class: "lejant dar", role: "img", "aria-label": "Renkler zayıftan güçlüye sinyal gücünü gösterir" },
    el("span", { metin: "−90 dBm ve altı" }), RENKLER.map((r) => el("i", { style: `background:var(--${r})` })), el("span", { metin: "−40 dBm ve üstü" }));
  icerik.append(baslik, ozet, el("div", { class: "kayit-arac" }, arama, lejant), el("div", { class: "zaman" }, el("span"), eksen, el("span")), izler, yok);

  function kayitSatiri(k) {
    let onay = null;
    const ac = el("button", { class: "birincil", metin: "Aç", onclick: () => { acilan = k.ad; gonder({ tip: "kayit_ac", ad: k.ad }); } });
    const excel = el("a", { class: "dugme", metin: "Excel'e aktar", href: `/kayit/${k.ad.replace(".sqlite", "")}.csv`, download: "" });
    const sil = el("button", { metin: "Sil", onclick: () => {
      if (onay) { clearTimeout(onay); gonder({ tip: "kayit_sil", ad: k.ad }); if (kayit?.ad === k.ad) kapat(); return; }
      metin(sil, "Kalıcı olarak sil"); sil.classList.add("sil-onay");
      onay = setTimeout(() => { onay = null; metin(sil, "Sil"); sil.classList.remove("sil-onay"); }, 5000);
    } });
    return el("article", { class: "kayit" }, el("div", { class: "bilgi" }, el("h3", { metin: gun(k.baslangic) }), el("p", { class: "ikincil dar" })), el("div", { class: "dugmeler" }, ac, excel, sil));
  }

  function kapat() { kayit = secili = null; icerik.hidden = true; }

  function izCiz(tuval, c) {
    const g = (tuval.width = Math.max(1, Math.round(tuval.clientWidth * devicePixelRatio))), y = (tuval.height = Math.round(30 * devicePixelRatio)), k = tuval.getContext("2d");
    const sure = Math.max(1, kayit.bit - kayit.bas), renkler = RENKLER.map(renk), sirt = renk("ikincil"), ince = Math.max(1, Math.round(devicePixelRatio));
    c.noktalar.forEach(([n, d], i) => {
      // Taramalar aralıklıdır: ölçüm bir sonrakine kadar, en çok 15 sn geçerli sayılır
      const t = n * kayit.dilim, son = Math.min(c.noktalar[i + 1]?.[0] * kayit.dilim || Infinity, t + Math.max(kayit.dilim, 15), sure + kayit.dilim), b = gucBasamagi(d), x = Math.round((t / sure) * g), h = Math.round(((b + 1) / 6) * y), en = Math.max(ince, Math.round((son / sure) * g) - x);
      k.fillStyle = renkler[b]; k.fillRect(x, y - h, en, h);
      k.fillStyle = sirt; k.fillRect(x, y - h, en, ince); // zayıf sinyaller de seçilsin
    });
  }

  function detayCiz(c) {
    const G = 1000, Y = 220, SOL = 70, sure = Math.max(1, kayit.bit - kayit.bas), X = (t) => SOL + (t / sure) * (G - SOL - 10), D = (d) => 14 + ((-30 - Math.max(-100, Math.min(-30, d))) / 70) * (Y - 44);
    const bilgi = [TUR[c.kaynak] ?? c.kaynak, c.ad && c.tanim, c.kimlik, c.kanal != null && `kanal ${c.kanal}`, c.kaynak !== "ble" && c.mhz && mhzYazisi(c.mhz, 2)].filter(Boolean).join(", ");
    const ozetler = `${sayi(c.okuma)} okuma, ${saat(c.ilk)} ile ${saat(c.son)} arasında duyuldu.${c.en_guclu != null ? ` En güçlü ${guc(c.en_guclu)}, ortalama ${guc(c.ortalama)}, en zayıf ${guc(c.en_zayif)}.` : " Bu tür için sinyal gücü ölçülmez."}`;
    detay.replaceChildren(el("p", { metin: bilgi }), el("p", { class: "ikincil", metin: ozetler }));
    if (!c.noktalar.length) return;
    const okuma = el("p", { class: "okuma dar", metin: "Değerleri okumak için grafiğin üzerinde gezin." }), isaret = svg("circle", { r: 5, visibility: "hidden" });
    const cizim = svg("svg", { class: "cizim", viewBox: `0 0 ${G} ${Y}`, role: "img", "aria-label": `${adi(c)} sinyal gücünün zamanla değişimi` },
      [-30, -50, -70, -90].map((d) => [svg("line", { class: "izgara", x1: SOL, x2: G, y1: D(d), y2: D(d) }), svg("text", { x: SOL - 8, y: D(d) + 5, "text-anchor": "end", metin: guc(d) })]).flat(),
      [0, 0.25, 0.5, 0.75, 1].map((o) => svg("text", { x: X(o * sure), y: Y - 8, "text-anchor": o === 0 ? "start" : o === 1 ? "end" : "middle", metin: saat(kayit.bas + o * sure) })),
      parcalar(c.noktalar, Math.max(3, 60 / kayit.dilim)).map((p) => p.length > 1
        ? svg("polyline", { points: p.map(([n, d]) => `${X(n * kayit.dilim).toFixed(1)},${D(d).toFixed(1)}`).join(" ") })
        : svg("circle", { cx: X(p[0][0] * kayit.dilim), cy: D(p[0][1]), r: 3 })), isaret);
    cizim.addEventListener("pointermove", (e) => {
      const r = cizim.getBoundingClientRect(), x = ((e.clientX - r.left) / r.width) * G;
      const [n, d] = c.noktalar.reduce((a, b) => (Math.abs(X(b[0] * kayit.dilim) - x) < Math.abs(X(a[0] * kayit.dilim) - x) ? b : a));
      isaret.setAttribute("cx", X(n * kayit.dilim)); isaret.setAttribute("cy", D(d)); isaret.setAttribute("visibility", "visible");
      metin(okuma, `${saat(kayit.bas + n * kayit.dilim)}: ${guc(d)}`);
    });
    detay.append(el("div", { class: "tablo-kap" }, cizim), okuma);
  }

  function ciz() {
    if (!kayit || kok.hidden) return;
    const a = ara.toLocaleLowerCase("tr"), anahtar = (c) => `${c.kaynak}:${c.kimlik}`;
    const gorunen = kayit.cihazlar.filter((c) => [adi(c), c.kimlik, c.tanim, TUR[c.kaynak]].join(" ").toLocaleLowerCase("tr").includes(a));
    detay.remove();
    listele(izler, gorunen, anahtar, (c) => el("button", { class: "iz", onclick: () => { secili = secili === anahtar(c) ? null : anahtar(c); ciz(); } },
      el("span", { class: "kim" }, el("span", { class: "isaret", "data-k": c.kaynak, "aria-hidden": "true" }), el("b"), el("small")), el("canvas", { "aria-hidden": "true" }), el("span", { class: "dar" })), (n, c) => {
      n.setAttribute("aria-pressed", secili === anahtar(c));
      metin(n.querySelector("b"), adi(c)); metin(n.querySelector("small"), c.ad && c.tanim ? c.tanim : c.kimlik);
      metin(n.lastElementChild, c.en_guclu == null ? "" : guc(c.en_guclu)); n.title = "Ayrıntılı grafiği aç veya kapat";
      izCiz(n.querySelector("canvas"), c);
    });
    const s = gorunen.find((c) => anahtar(c) === secili);
    if (s) { detayCiz(s); izler._satir.get(secili).after(detay); }
    metin(yok, !kayit.cihazlar.length ? "Bu kayıtta sinyal yok." : !gorunen.length ? "Bu aramayla eşleşen cihaz yok." : kayit.gizlenen ? `Sinyali en zayıf ${sayi(kayit.gizlenen)} cihaz gösterilmiyor, Excel dosyasında yer alır.` : "");
  }
  let bekleyen = 0;
  new ResizeObserver(() => { cancelAnimationFrame(bekleyen); bekleyen = requestAnimationFrame(ciz); }).observe(kok);

  return {
    gorunur() { gonder({ tip: "kayitlar" }); ciz(); },
    tema: ciz,
    liste(l) {
      metin(bos, l.length ? "" : "Henüz kayıt yok. Kaydet'e bas, bir süre bekle, sonra Kaydı bitir'e bas.");
      listele(liste, l, (k) => k.ad, kayitSatiri, (n, k) => {
        n.classList.toggle("acik", kayit?.ad === k.ad);
        const [ac, excel, sil] = n.querySelector(".dugmeler").children;
        ac.hidden = excel.hidden = !!(k.suruyor || k.bozuk); sil.hidden = !!k.suruyor;
        metin(n.querySelector("p"), k.suruyor ? "Kayıt sürüyor. Açmak için Kaydı bitir'e bas." : k.bozuk ? "Bu dosya okunamıyor, bozulmuş olabilir."
          : `${uzunSure(k.sure)}, ${sayi(k.cihaz)} cihaz, ${sayi(k.okuma)} okuma, ${boyutYazisi(k.boyut)}${k.okuma > EXCEL_SATIRI ? ". Excel yalnızca ilk 1.048.575 okumayı gösterir" : ""}`);
      });
      if (kayit && !l.some((k) => k.ad === kayit.ad)) kapat();
    },
    ac(m) {
      if (m.ad !== acilan) return;
      kayit = m; secili = null; ara = arama.value = "";
      for (const [ad, n] of liste._satir ?? []) n.classList.toggle("acik", ad === m.ad);
      metin(baslik, m.cihazlar.length ? `${gun(m.bas)} kaydı` : "Boş kayıt");
      metin(ozet, "Her satır bir cihaz, soldan sağa zaman. Şerit yükseldikçe sinyal güçlenir, boşluk cihazın duyulmadığı andır. Grafiği için satıra tıkla.");
      eksen.replaceChildren(...[0, 0.5, 1].map((o) => el("span", { metin: saat(m.bas + o * (m.bit - m.bas)) })));
      icerik.hidden = false; ciz();
      icerik.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    },
  };
}
