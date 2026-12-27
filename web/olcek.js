// Ölçek ve yazı hesapları. DOM'a dokunmaz, Node ile sınanır.
const sayi = (v, hane = 0) => v.toLocaleString("tr-TR", { maximumFractionDigits: hane, minimumFractionDigits: hane });

export const HALKALAR = [1, 3, 10, 30, 100];
export const GOK_YARICAPI = 9.6;
export const ADIM_10DB = 0.5; // sahnede 10 dB'nin yüksekliği

export const yaricap = (m) => (10 * Math.log10(1 + m)) / Math.log10(101);
export const genlik = (dbm) => (dbm == null ? 0 : (Math.min(75, Math.max(0, dbm + 100)) / 10) * ADIM_10DB);
export const yayilim = (a) => 0.5 + a * 0.24;

// Tepeleri toplamak yerine en yükseğe yakınsar; böylece yükseklik dBm ölçeğini korur
export function araziYuksekligi(tepeler, x, z) {
  let s = 0;
  for (const t of tepeler) {
    const g = t.a * Math.exp(-((x - t.x) ** 2 + (z - t.z) ** 2) / (2 * t.s * t.s));
    s += g ** 4;
  }
  return s ** 0.25;
}

export function konum(c) {
  const az = (c.yon.azimut * Math.PI) / 180;
  if (!c.yon.temsili && c.yon.yukseklik != null) {
    const yuk = (Math.max(0, c.yon.yukseklik) * Math.PI) / 180, r = GOK_YARICAPI * Math.cos(yuk);
    return { x: r * Math.sin(az), y: GOK_YARICAPI * Math.sin(yuk), z: -r * Math.cos(az), gok: true };
  }
  if (!c.uzaklik) return null;
  const r = yaricap(c.uzaklik.orta);
  return { x: r * Math.sin(az), y: 0, z: -r * Math.cos(az), gok: false };
}

export function gecer(c, { turler, enAzDbm, ara }) {
  if (turler[c.kaynak] === false) return false;
  if (c.dbm != null && c.dbm < enAzDbm) return false;
  if (!ara) return true;
  const metin = [gosterimAdi(c), c.kimlik, c.ek.uretici, c.ek.tur].join(" ").toLocaleLowerCase("tr");
  return metin.includes(ara.toLocaleLowerCase("tr"));
}

export function uzaklikYazisi(u) {
  if (!u) return "bilinmiyor";
  if (u.olculdu) return u.alt < 1000 ? `${sayi(u.alt)} m` : `${sayi(u.alt / 1000)} km`;
  const h = u.alt < 3 ? 1 : 0;
  return `${sayi(u.alt, h)}–${sayi(u.ust, u.ust < 3 ? 1 : 0)} m${u.ust_sinirda ? "+" : ""}`;
}

export function gosterimAdi(c) {
  if (c.ad) return c.ad;
  if (c.kaynak === "wifi") return "Gizli ağ";
  if (c.kaynak === "ucak") return `Uçak ${c.kimlik}`;
  if (c.ek.tur) return c.ek.tur;
  if (c.ek.uretici && !c.ek.uretici.startsWith("Bilinmiyor")) return `${c.ek.uretici} cihazı`;
  return "Adsız cihaz";
}

export function grafikNoktalari(noktalar, gen, yuk) {
  if (!noktalar.length) return "";
  const t0 = noktalar[0][0], sure = noktalar.at(-1)[0] - t0 || 1, yuvarla = (v) => Math.round(v * 10) / 10;
  return noktalar.map(([t, d]) => `${yuvarla(((t - t0) / sure) * gen)},${yuvarla(yuk - ((Math.min(-30, Math.max(-100, d)) + 100) / 70) * yuk)}`).join(" ");
}

export const hizYazisi = (b) => (b >= 1e6 ? `${sayi(b / 1e6, 1)} MB/sn` : `${sayi(b / 1e3, 1)} KB/sn`);
export const sureYazisi = (sn) => (sn < 1.5 ? "şimdi" : sn < 90 ? `${Math.round(sn)} sn önce` : `${Math.floor(sn / 60)} dk önce`);
export function uzunSure(sn) {
  const s = Math.round(sn);
  if (s < 60) return `${s} sn`;
  if (s < 3600) return `${Math.floor(s / 60)} dk ${s % 60} sn`;
  return `${Math.floor(s / 3600)} sa ${Math.floor((s % 3600) / 60)} dk`;
}
export const boyutYazisi = (b) => (b >= 1e6 ? `${sayi(b / 1e6, 1)} MB` : `${sayi(Math.max(1, b / 1e3))} KB`);
// Arazideki eşyükselti renkleriyle aynı: her 10 dB bir basamak
export const gucBasamagi = (dbm) => Math.min(5, Math.max(0, Math.floor((dbm + 90) / 10)));
// Nöbet şeridi: WiFi ve Bluetooth dBm, radyo gürültüden fark (dB). Gücü olmayanlar orta yükseklikte.
export const nobetBasamagi = (kaynak, v) => (v == null ? 2 : kaynak === "wifi" || kaynak === "ble" ? gucBasamagi(v) : Math.min(5, Math.max(0, Math.floor((v - 8) / 7))));
export const dinlenenOran = (araliklar, bas, bit) => Math.min(1, araliklar.reduce((t, [a, b]) => t + Math.max(0, Math.min(b, bit) - Math.max(a, bas)), 0) / Math.max(1, bit - bas));
// Seçilen frekansın (MHz) gürültüden farkı; kaynağa yaklaştıkça artar
export function yayinGucu(db, bas, bit, mhz, yari = 0.06) {
  const adim = (bit - bas) / db.length, a = Math.max(0, Math.floor((mhz - yari - bas) / adim)), z = Math.min(db.length, Math.ceil((mhz + yari - bas) / adim));
  return Math.max(...db.slice(a, z)) - [...db].sort((x, y) => x - y)[Math.floor(db.length * 0.3)];
}
// Dilimleri sürekli parçalara ayırır; cihazın uzun süre duyulmadığı yer boş kalır
export function parcalar(noktalar, enCokBosluk) {
  const p = [];
  for (const n of noktalar) (p.length && n[0] - p.at(-1).at(-1)[0] <= enCokBosluk ? p.at(-1) : (p.push([]), p.at(-1))).push(n);
  return p;
}
// Frekansta binlik ayırıcı yok: "2.437 MHz" iki buçuk megahertz sanılabilir
export const mhzYazisi = (v, hane = 0) => `${v.toLocaleString("tr-TR", { useGrouping: false, maximumFractionDigits: hane })} MHz`;
export { sayi };
