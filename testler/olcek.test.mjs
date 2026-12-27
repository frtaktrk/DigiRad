import test from "node:test";
import assert from "node:assert/strict";
import { yaricap, konum, gecer, uzaklikYazisi, grafikNoktalari, gosterimAdi, hizYazisi, sureYazisi, mhzYazisi, uzunSure, boyutYazisi, gucBasamagi, parcalar, genlik, araziYuksekligi, ADIM_10DB, nobetBasamagi, dinlenenOran, yayinGucu } from "../web/olcek.js";

const yakin = (a, b, h = 1e-6) => assert.ok(Math.abs(a - b) < h, `${a} ≈ ${b}`);
const c = (ek = {}) => ({ kaynak: "wifi", ad: "Ev", dbm: -50, uzaklik: { orta: 100 }, yon: { azimut: 0, yukseklik: null, temsili: true }, ek: {}, ...ek });

test("yarıçap logaritmik", () => { assert.equal(yaricap(0), 0); yakin(yaricap(100), 10); assert.ok(yaricap(3) > yaricap(1)); });
test("yer konumu", () => {
  const k = konum(c()); yakin(k.x, 0); yakin(k.z, -10);
  yakin(konum(c({ yon: { azimut: 90, yukseklik: null, temsili: true } })).x, 10);
  assert.equal(konum(c({ uzaklik: null })), null);
});
test("gök konumu", () => {
  const k = konum(c({ kaynak: "uydu", uzaklik: null, yon: { azimut: 90, yukseklik: 90, temsili: false } }));
  yakin(k.x, 0, 1e-9); assert.ok(k.y > 9 && k.gok);
});
test("genlik ve arazi: 10 dB bir eğri", () => {
  yakin(genlik(-60) - genlik(-70), ADIM_10DB); assert.equal(genlik(null), 0); assert.equal(genlik(-120), 0);
  yakin(araziYuksekligi([{ x: 0, z: 0, a: 2, s: 1 }], 0, 0), 2); assert.equal(araziYuksekligi([], 1, 1), 0);
});
test("süzgeç", () => {
  const f = { turler: { wifi: true, ble: true }, enAzDbm: -90, ara: "" };
  assert.ok(gecer(c(), f)); assert.ok(!gecer(c({ dbm: -91 }), f)); assert.ok(gecer(c({ dbm: null }), f));
  assert.ok(!gecer(c(), { ...f, turler: { wifi: false } }));
  assert.ok(gecer(c({ ad: "ÇINAR IŞIK" }), { ...f, ara: "ışık" })); assert.ok(!gecer(c(), { ...f, ara: "yok" }));
});
test("uzaklık yazısı", () => {
  assert.equal(uzaklikYazisi({ alt: 5.56, ust: 15.55 }), "6–16 m");
  assert.equal(uzaklikYazisi({ alt: 0.66, ust: 1.48 }), "0,7–1,5 m");
  assert.equal(uzaklikYazisi({ alt: 41.9, ust: 100, ust_sinirda: true }), "42–100 m+");
  assert.equal(uzaklikYazisi({ alt: 41234, ust: 41234, olculdu: true }), "41 km");
  assert.equal(uzaklikYazisi(null), "bilinmiyor");
});
test("grafik", () => {
  assert.equal(grafikNoktalari([], 100, 50), ""); assert.equal(grafikNoktalari([[0, -100], [10, -30]], 100, 50), "0,50 100,0");
  assert.ok(!grafikNoktalari([[5, -60]], 100, 50).includes("NaN"));
});
test("adlar", () => {
  assert.equal(gosterimAdi(c({ ad: null })), "Gizli ağ");
  assert.equal(gosterimAdi(c({ kaynak: "ble", ad: null, ek: { uretici: "Apple", tur: "Apple cihazı" } })), "Apple cihazı");
  assert.equal(gosterimAdi(c({ kaynak: "ble", ad: null, ek: { uretici: "Google" } })), "Google cihazı");
  assert.equal(gosterimAdi(c({ kaynak: "ble", ad: null, ek: { uretici: "Bilinmiyor (0x1234)" } })), "Adsız cihaz");
});
test("birimler", () => {
  assert.equal(mhzYazisi(2437), "2437 MHz"); assert.equal(mhzYazisi(433.92, 2), "433,92 MHz");
  assert.equal(hizYazisi(1_250_000), "1,3 MB/sn"); assert.equal(hizYazisi(900), "0,9 KB/sn");
  assert.equal(sureYazisi(0.4), "şimdi"); assert.equal(sureYazisi(42), "42 sn önce"); assert.equal(sureYazisi(150), "2 dk önce");
});

test("kayıt yazıları ve parçaları", () => {
  assert.equal(uzunSure(10.4), "10 sn"); assert.equal(uzunSure(125), "2 dk 5 sn"); assert.equal(uzunSure(7500), "2 sa 5 dk");
  assert.equal(boyutYazisi(8192), "8 KB"); assert.equal(boyutYazisi(2.5e6), "2,5 MB");
  assert.deepEqual([-120, -90, -81, -80, -41, -40, -20].map(gucBasamagi), [0, 0, 0, 1, 4, 5, 5]);
  assert.deepEqual(parcalar([[0, -50], [2, -51], [9, -60]], 3), [[[0, -50], [2, -51]], [[9, -60]]]);
  assert.deepEqual(parcalar([], 3), []);
});

test("nöbet şeridi ve kaynak gücü", () => {
  assert.deepEqual([["wifi", -40], ["radyo", 8], ["radyo", 60], ["telefon", 22], ["port", null]].map(([k, v]) => nobetBasamagi(k, v)), [5, 0, 5, 2, 2]);
  yakin(dinlenenOran([[-10, 50], [80, 200]], 0, 100), 0.7); assert.equal(dinlenenOran([], 0, 100), 0);
  const db = Array.from({ length: 1000 }, (_, i) => (i === 500 ? -30 : -80));
  yakin(yayinGucu(db, 97, 99, 98), 50); yakin(yayinGucu(db, 97, 99, 98.5), 0);
});
