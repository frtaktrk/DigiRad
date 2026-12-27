from contextlib import closing
import csv
import io

import pytest

from digirad.gozlem import Gozlem
from digirad.nobet import GUN, Nobet

T0 = 1798156800.0  # dakika başı
HEPSI = {"wifi": True, "ble": True, "radyo": True, "telefon": True}


class Oyna:
    """Saati dışarıdan verir; günleri saniyeler içinde oynatır."""

    def __init__(self, klasor, acik=True):
        self.n, self.t = Nobet(klasor), T0
        if acik:
            self.n.baslat(self.t)

    def dakika(self, adet=1, *duyulan, haller=HEPSI, yayinlar=()):
        for _ in range(adet):
            self.n.tik(self.t, haller)
            for g in duyulan:
                self.n.duy(g(self.t) if callable(g) else g)
            if yayinlar:
                self.n.radyo(list(yayinlar), self.t)
            self.n.tik(self.t + 30, haller)
            self.t += 60
        self.n.tik(self.t, haller)

    def olaylar(self, tur=None):
        return [o for o in self.n.oku(self.t, 24 * 30)["olaylar"] if tur in (None, o["tur"])]

    def cihaz(self, kimlik):
        return next(c for c in self.n.oku(self.t, 24)["cihazlar"] if c["kimlik"] == kimlik)


@pytest.fixture
def o(tmp_path):
    x = Oyna(tmp_path)
    yield x
    x.n.kapat()


def wifi(kimlik="AA", dbm=-70, ad="Ev"):
    return Gozlem("wifi", kimlik, T0, ad=ad, dbm=dbm, mhz=2442)


def ble(kimlik, dbm=-75, **ek):
    return Gozlem("ble", kimlik, T0, dbm=dbm, mhz=2440, ek=ek)


def yayin(mhz, fark=15.0, genislik=.02, anlik=False, bant=None):
    return {"mhz": mhz, "genislik": genislik, "fark": fark, "anlik": anlik, "bant": bant}


def test_ogrenmede_duyulan_olay_uretmez_ama_incelenmemis_kalir(o):
    o.dakika(10, wifi())
    c = o.cihaz("AA")
    assert not o.olaylar("yeni") and c["ogrenildi"] and not c["tanidik"] and c["dakika"] == 10 and c["ort"] == -70


def test_ogrenme_bitince_yeni_yayin_olay_olur(o):
    o.dakika(1, wifi())
    o.t += GUN
    o.dakika(2, wifi("BB", ad="Yabancı"))
    assert not o.olaylar("yeni")  # bir iki dakikalık geçişler olay sayılmaz
    o.dakika(3, wifi("BB", ad="Yabancı"))
    (olay,) = o.olaylar("yeni")
    assert olay["ad"] == "Yabancı" and not o.cihaz("BB")["ogrenildi"]
    o.dakika(1, wifi("CC", dbm=-45))  # çok yakındaysa beklenmez
    assert len(o.olaylar("yeni")) == 2


def test_adres_degistiren_cihazlar_tek_satirda_sayilir(o):
    o.dakika(1, wifi())
    o.t += GUN
    for i in range(30):
        o.dakika(1, *(ble(f"4{j}:00:00:00:00:{i:02X}", rastgele_adres=True, uretici="Apple") for j in range(3)))
    cihazlar = [c for c in o.n.oku(o.t, 24)["cihazlar"] if c["kaynak"] == "ble"]
    assert len(cihazlar) == 1 and cihazlar[0]["grup"] and max(p[2] for p in cihazlar[0]["noktalar"]) == 3
    assert not o.olaylar("kayboldu") and len(o.olaylar("yeni")) <= 1


def test_apple_bul_agi_adresleri_yeni_cihaz_sayilmaz(o):
    o.dakika(1, wifi())
    o.t += GUN
    for i in range(6):  # 15 dakikada bir yeni adres
        o.dakika(15, ble(f"C{i}:00", tur="Apple Bul ağı cihazı", uretici="Apple"))
    assert len(o.olaylar("yeni")) == 1 and len([c for c in o.n.oku(o.t, 24)["cihazlar"] if c["kaynak"] == "ble"]) == 1


def test_genis_altyapi_yayini_sabit_bloklarda_izlenir(o):
    for parca in ([yayin(944.2, 20, 1.2, bant="GSM")], [yayin(943.8, 18, .3, bant="GSM"), yayin(944.4, 17, .6, bant="GSM", anlik=True)], [yayin(944.21, 20, 1.3, bant="GSM")]):
        o.dakika(1, yayinlar=parca)
    o.dakika(2, yayinlar=[yayin(474, 30, 7.6, bant="Karasal TV")])
    radyo = [c for c in o.n.oku(o.t, 24)["cihazlar"] if c["kaynak"] == "radyo"]
    assert {c["kimlik"] for c in radyo} == {"943-944", "944-945", "470-478"} and all(c["grup"] for c in radyo)


def test_tv_bandindaki_dar_verici_gizlenmez(o):
    tv = [yayin(474, 30, 7.6, bant="Karasal TV"), yayin(477.9, 14, .1, bant="Karasal TV")]
    o.dakika(3, yayinlar=tv)
    o.t += GUN
    o.dakika(3, yayinlar=[yayin(500.0, 15, bant="Karasal TV"), *tv])  # boş kanalda telsiz mikrofon
    (olay,) = o.olaylar("yeni")
    assert olay["mhz"] == 500
    radyo = {c["kimlik"]: c["grup"] for c in o.n.oku(o.t, 24)["cihazlar"] if c["kaynak"] == "radyo"}
    assert radyo == {"470-478": 1, "500.000": 0}


def test_kaybolma_ve_donus(o):
    o.dakika(61, wifi())
    o.dakika(14)
    assert not o.olaylar("kayboldu")
    o.dakika(3)
    assert len(o.olaylar("kayboldu")) == 1
    o.dakika(5, wifi())
    assert len(o.olaylar("dondu")) == 1 and len(o.olaylar("kayboldu")) == 1


def test_uyku_ve_ariza_kaybolma_sayilmaz(o):
    o.dakika(61, wifi())
    o.t += 3 * 3600  # bilgisayar uyudu
    o.dakika(10)
    assert not o.olaylar("kayboldu")
    o.dakika(60, haller={**HEPSI, "wifi": False})  # WiFi kapalı
    o.dakika(10)
    assert not o.olaylar("kayboldu")
    araliklar = o.n.oku(o.t, 24)["dinleme"]["wifi"]
    assert len(araliklar) == 3 and len(o.n.oku(o.t, 24)["dinleme"]["ble"]) == 2
    assert araliklar[1][0] - araliklar[0][1] >= 3 * 3600


def test_guclenme_bir_kez_yazilir(o):
    o.dakika(70, wifi(dbm=-80))
    o.dakika(4, wifi(dbm=-60))
    assert not o.olaylar("guclendi")
    o.dakika(10, wifi(dbm=-60))
    assert len(o.olaylar("guclendi")) == 1


def test_takip_etiketi_ve_taniyorum(o):
    o.dakika(29, ble("C2", takip=True, uretici="Apple"))
    assert not o.olaylar("takip")
    o.dakika(5, ble("C2", takip=True, uretici="Apple"))
    assert len(o.olaylar("takip")) == 1
    o.n.tani(o.cihaz("C2")["no"], True)
    o.t += GUN
    o.dakika(60, ble("C2", takip=True, uretici="Apple"))
    assert len(o.olaylar("takip")) == 1 and o.cihaz("C2")["tanidik"]
    with pytest.raises(ValueError):
        o.n.tani(9999, True)


def test_radyo_yayini_eslesir_ve_dogrulanir(o):
    o.dakika(1, yayinlar=[yayin(98.4, 30, .18, bant="FM radyo")])
    o.dakika(1, yayinlar=[yayin(98.41, 30, .17, bant="FM radyo"), yayin(300.0, 12)])
    radyo = [c for c in o.n.oku(o.t, 24)["cihazlar"] if c["kaynak"] == "radyo"]
    assert len(radyo) == 1 and radyo[0]["dakika"] == 2  # tek ve zayıf duyulan henüz yazılmaz
    o.t += GUN
    o.dakika(2, yayinlar=[yayin(300.002, 12)])  # bir günden eski aday unutulur, iki kez duyulmalı
    (olay,) = o.olaylar("yeni")
    assert olay["mhz"] == pytest.approx(300, abs=.01)
    o.dakika(1, yayinlar=[yayin(418.0, 25, anlik=True)])  # güçlü kısa yayın tek seferde yazılır
    assert len(o.olaylar("yeni")) == 2 and "kısa" in o.olaylar("yeni")[0]["metin"].lower()


def test_telefon_bantlari_sayi_vermez(o):
    o.dakika(3, yayinlar=[yayin(884.2, 22), yayin(901.6, 31), yayin(1720, 18)])
    tel = [c for c in o.n.oku(o.t, 24)["cihazlar"] if c["kaynak"] == "telefon"]
    assert {c["kimlik"] for c in tel} == {"880-915", "1710-1766"} and all(c["grup"] for c in tel)
    assert next(c for c in tel if c["kimlik"] == "880-915")["en_guclu"] == 31
    assert not [c for c in o.n.oku(o.t, 24)["cihazlar"] if c["kaynak"] == "radyo"]


def test_radyo_sonradan_gelirse_kendi_ogrenmesi_olur(o):
    yok = {"wifi": True, "ble": True}
    o.dakika(1, wifi(), haller=yok)
    o.t += 5 * GUN
    o.dakika(5, wifi(), yayinlar=[yayin(98.4, 30), yayin(500, 30, 7)])
    assert not o.olaylar("yeni")


def test_kazanc_degisince_radyo_gucu_yeniden_ogrenilir(o):
    o.n.radyo_ayari("30/0")
    o.dakika(70, yayinlar=[yayin(98.4, 20)])
    o.n.radyo_ayari("49/0")
    o.dakika(20, yayinlar=[yayin(98.4, 38)])
    assert not o.olaylar("guclendi")


def test_ag_degisiklikleri(o):
    ag = {"dinleyenler": [{"program": "a.exe", "port": 80}, {"program": "svc.exe", "port": 49670}], "komsular": [{"ip": "192.168.1.1", "mac": "02:00", "rastgele_adres": False}]}
    o.n.ag(ag)
    o.dakika(1)
    o.t += GUN
    ag2 = {"dinleyenler": [*ag["dinleyenler"], {"program": "svc.exe", "port": 51000}, {"program": "yeni.exe", "port": 4444}],
           "komsular": [*ag["komsular"], {"ip": "192.168.1.9", "mac": "02:01", "rastgele_adres": True}]}
    o.n.ag(ag2)
    o.dakika(1)
    yeni = o.olaylar("yeni")
    assert {y["kaynak"] for y in yeni} == {"port", "komsu"} and len(yeni) == 2  # değişken port numarası yeni sayılmaz


def test_yeniden_acilinca_surer(tmp_path):
    a = Oyna(tmp_path)
    a.dakika(61, wifi())
    a.n.kapat()
    b = Oyna(tmp_path, acik=False)
    b.t = a.t + 7200
    assert b.n.acik  # nöbet kullanıcı bitirene kadar sürer
    b.dakika(5, wifi())
    c = b.cihaz("AA")
    assert c["dakika"] == 66 and not b.olaylar("yeni") and len(b.n.oku(b.t, 24)["dinleme"]["wifi"]) == 2
    b.n.bitir(b.t)
    b.n.kapat()
    assert not Nobet(tmp_path).acik


def test_yeniden_ogren_isaretleri_korur(o):
    o.dakika(2, wifi())
    o.n.tani(o.cihaz("AA")["no"], True)
    o.t += 2 * GUN
    o.n.yeniden_ogren(o.t)
    o.dakika(6, wifi(), wifi("BB", ad="B"))
    assert not o.olaylar("yeni") and o.cihaz("AA")["tanidik"] and o.cihaz("BB")["ogrenildi"]


def test_eski_dakikalar_silinir_olaylar_kalir(o):
    o.dakika(1)
    o.t += GUN
    o.dakika(6, wifi())
    o.t += 100 * GUN
    o.dakika(2)
    assert not list(o.n.csv("dakikalar"))[1:] or b"Ev" not in b"".join(o.n.csv("dakikalar"))
    assert b"Ev" in b"".join(o.n.csv("olaylar"))


def test_csv(o):
    o.dakika(3, wifi(ad="=cmd()"))
    satir = list(csv.reader(io.StringIO(b"".join(o.n.csv("dakikalar")).decode("utf-8-sig")), delimiter=";"))
    assert satir[0][0] == "Zaman" and len(satir) == 4 and "'=cmd()" in satir[1]
    with pytest.raises(ValueError):
        list(o.n.csv("baska"))


def test_kapaliyken_yazmaz_ve_silinir(tmp_path):
    n = Nobet(tmp_path)
    n.duy(wifi())
    n.tik(T0, HEPSI)
    n.radyo([yayin(98)], T0)
    n.ag({"dinleyenler": [], "komsular": []})
    assert not n.acik and not n.yol.exists() and n.oku(T0, 24)["cihazlar"] == []
    n.baslat(T0)
    with pytest.raises(ValueError):
        n.sil()
    n.bitir(T0 + 5)
    n.sil()
    assert not n.yol.exists()


def test_saat_geri_alinirsa_calisir(o):
    o.dakika(5, wifi())
    o.t -= 3600
    o.dakika(5, wifi())
    assert o.cihaz("AA")["dakika"] >= 5


def test_dinlemenin_baslangici_hemen_diske_yazilir(tmp_path):
    n = Nobet(tmp_path)
    n.baslat(T0)
    n.tik(T0 + 1, HEPSI)
    assert set(n.oku(T0 + 2, 1)["dinleme"]) == {*HEPSI, "port", "komsu", "baglanti"}
    n.kapat()


def bag(program, ip, sirket=None, port=443, kapsam="internet", ad=None):
    return {"program": program, "ip": ip, "ad": ad, "isletmeci": sirket, "port": port, "hizmet": {443: "HTTPS", 80: "HTTP (şifresiz)"}.get(port), "kapsam": kapsam, "adet": 1}


def baglan(o, dakika, *b):
    """Bağlantılar dakikanın yalnızca bir anında açık; dakika sonunda kapanmış oluyor."""
    for _ in range(dakika):
        o.n.tik(o.t, HEPSI)
        o.n.ag({"baglantilar": list(b)})
        o.n.tik(o.t + 5, HEPSI)
        o.n.ag({"baglantilar": []})
        o.t += 60
    o.n.tik(o.t, HEPSI)


def test_baglantilar_program_ve_sirkete_gore_yazilir(o):
    baglan(o, 2, bag("a.exe", "8.8.8.8", "Google"), bag("a.exe", "8.8.4.4", "Google", ad="dns.google"), bag("a.exe", "203.0.113.5", port=80), bag("a.exe", "192.168.1.5", kapsam="yerel ağ"))
    c = {x["ad"]: x for x in o.n.oku(o.t, 24)["cihazlar"] if x["kaynak"] == "baglanti"}
    assert set(c) == {"a.exe: Google", "a.exe: 203.0.113.5"}  # yerel ağ dışarı giden sayılmaz
    assert c["a.exe: Google"]["dakika"] == 2 and c["a.exe: Google"]["noktalar"][0][2] == 2
    assert {h["ip"]: h["ad"] for h in c["a.exe: Google"]["hedefler"]} == {"8.8.8.8": None, "8.8.4.4": "dns.google"}
    assert c["a.exe: 203.0.113.5"]["tanim"] == "Şifresiz web"


def test_yalnizca_ilk_kez_baglanan_program_olay_olur(o):
    baglan(o, 1, bag("a.exe", "8.8.8.8", "Google"))
    o.t += GUN
    baglan(o, 2, bag("a.exe", "1.1.1.1", "Cloudflare"), bag("casus.exe", "203.0.113.9"), bag("casus.exe", "203.0.113.10"))
    (olay,) = o.olaylar("yeni")
    assert olay["kaynak"] == "baglanti" and olay["ad"].startswith("casus.exe") and "internete" in olay["metin"]
    baglan(o, 1, bag("casus.exe", "203.0.113.77"))
    o.dakika(60)
    assert len(o.olaylar()) == 1  # yeni adres ve bağlantının kapanması olay değildir


def test_uykudan_sonraki_baglanti_onceki_dakikaya_yazilmaz(o):
    baglan(o, 1, bag("a.exe", "8.8.8.8", "Google"))
    o.t += 3 * 3600
    once = o.t
    baglan(o, 1, bag("b.exe", "8.8.8.8", "Google"))
    b = next(c for c in o.n.oku(o.t, 24)["cihazlar"] if (c["ad"] or "").startswith("b.exe"))
    assert b["ilk"] >= once


def test_baglanti_csv(o):
    baglan(o, 3, bag("a.exe", "8.8.8.8", "Google", ad="=x"))
    satir = list(csv.reader(io.StringIO(b"".join(o.n.csv("baglantilar")).decode("utf-8-sig")), delimiter=";"))
    assert len(satir) == 2 and satir[1][:10] == ["a.exe", "Google", "", "'=x", "8.8.8.8", "443", "TCP", "giden", "Şifreli web", "porttan, tahmin"] and satir[1][12:15] == ["3", "0", "0"]


def test_bir_tur_otekini_listeden_dusurmez(o):
    from digirad.nobet import EN_COK_CIHAZ
    baglan(o, 2, *(bag("a.exe", f"203.0.{i // 250}.{i % 250}") for i in range(EN_COK_CIHAZ + 50)))
    o.dakika(1, wifi())
    s = o.n.oku(o.t, 24)
    assert "wifi" in {c["kaynak"] for c in s["cihazlar"]} and s["gizlenen"] == 50


def test_eski_surumun_gunlugu_acilir(tmp_path):
    a = Oyna(tmp_path)
    a.dakika(2, wifi())
    a.n._b.execute("drop table hedef")
    a.n.kapat()
    b = Oyna(tmp_path, acik=False)
    b.t = a.t
    baglan(b, 1, bag("a.exe", "8.8.8.8", "Google"))
    assert not b.olaylar() and len(b.n.oku(b.t, 24)["cihazlar"]) == 2
    b.n.kapat()


def tam(program, ip, giden=0, gelen=0, ad=None, protokol="tcp", port=443, yon="giden", sirket=None):
    return {**bag(program, ip, sirket, port, ad=ad), "protokol": protokol, "yon": yon, "giden": giden, "gelen": gelen, "ulke": "TR"}


def test_tam_izleme_bayt_ve_protokol_yazar(o):
    haller = {**HEPSI, "tam": True}
    for _ in range(2):
        o.n.tik(o.t, haller)
        for sn in (1, 2):
            o.n.trafik([tam("a.exe", "203.0.113.5", 100, 5, "site.example"), tam("a.exe", "203.0.113.5", 7, 0, protokol="udp")], [("a.exe", "site.example")], o.t + sn)
        o.t += 60
    o.n.tik(o.t, haller)
    (c,) = [c for c in o.n.oku(o.t, 24)["cihazlar"] if c["kaynak"] == "baglanti"]
    assert c["trafik"] == [2 * 2 * 107, 20] and {h["protokol"] for h in c["hedefler"]} == {"tcp", "udp"}
    satir = list(csv.reader(io.StringIO(b"".join(o.n.csv("baglantilar")).decode("utf-8-sig")), delimiter=";"))[1:]
    assert sorted((s[6], s[13], s[14]) for s in satir) == [("TCP", "400", "20"), ("UDP", "28", "0")]
    site = list(csv.reader(io.StringIO(b"".join(o.n.csv("siteler")).decode("utf-8-sig")), delimiter=";"))[1:]
    assert len(site) == 1 and site[0][:2] == ["a.exe", "site.example"] and site[0][-1] == "4"


def test_tam_izleme_ilk_acilinca_sahte_olay_uretmez(o):
    baglan(o, 1, bag("a.exe", "8.8.8.8", "Google"))
    o.t += 2 * GUN
    haller = {**HEPSI, "tam": True}
    def bir(program):
        o.n.tik(o.t, haller)
        o.n.trafik([tam(program, "203.0.113.5")], [], o.t)
        o.t += 60
        o.n.tik(o.t, haller)
    bir("eskiden-gorulmeyen.exe")
    assert not o.olaylar("yeni")
    o.t += GUN + 60
    bir("casus.exe")
    assert [x["ad"] for x in o.olaylar("yeni")] == ["casus.exe: 203.0.113.5"]


def test_gelen_baglanti_ve_imzasiz_program_olayda_yazar(o):
    baglan(o, 1, bag("a.exe", "8.8.8.8", "Google"))
    o.t += GUN + 60
    o.n.tik(o.t, HEPSI)
    k = {"yol": "C:/x/a.exe", "aciklama": None, "imza": "yok", "imzalayan": None, "ust": None, "isaretler": ["İmzasız"]}
    o.n.ag({"baglantilar": [], "programlar": {"a.exe": k}})
    o.n.trafik([tam("a.exe", "203.0.113.9", yon="gelen", port=8000)], [], o.t)
    o.n.tik(o.t + 60, HEPSI)
    (olay,) = o.olaylar("yeni")
    assert olay["metin"] == "İnternetten bu programa ilk kez bağlanıldı. İmzasız."


def test_site_adlari_dosyadan_da_silinir(o):
    o.n.tik(o.t, HEPSI)
    o.n.trafik([tam("a.exe", "203.0.113.5", 1, 1, "cok-gizli-site.example")], [("a.exe", "cok-gizli-site.example")], o.t)
    o.n.tik(o.t + 60, HEPSI)
    o.n.trafik([tam("a.exe", "203.0.113.5", 1, 1, "cok-gizli-site.example")], [], o.t + 61)
    o.n.adlari_sil()
    o.n.tik(o.t + 120, HEPSI)
    o.n.bitir(o.t + 130)
    assert b"cok-gizli-site" not in b"".join(y.read_bytes() for y in o.n.yol.parent.glob("nobet.sqlite*"))
    assert o.n.oku(o.t + 130, 1)["cihazlar"]


def test_onceki_surumun_hedefleri_tasinir(tmp_path):
    import sqlite3
    a = Oyna(tmp_path)
    baglan(a, 1, bag("a.exe", "8.8.8.8", "Google", ad="dns.google"))
    a.n.kapat()
    with closing(sqlite3.connect(a.n.yol)) as b:
        for s in ("alter table hedef rename to y", "create table hedef(no integer, ip text, port integer, ad text, hizmet text, ilk real, son real, dakika integer, primary key(no, ip, port)) without rowid",
                  "insert into hedef select no, ip, port, ad, hizmet, ilk, son, dakika from y", "drop table y", "alter table dakika drop column giden", "alter table dakika drop column gelen", "drop table site", "drop table program"):
            b.execute(s)
        b.commit()
    assert a.n.oku(a.t, 24)["cihazlar"]  # kapalı nöbetin eski dosyası da okunur
    b = Oyna(tmp_path, acik=False)
    b.t = a.t
    (c,) = [c for c in b.n.oku(b.t, 24)["cihazlar"] if c["kaynak"] == "baglanti"]
    assert c["hedefler"] == [{"ip": "8.8.8.8", "port": 443, "protokol": "tcp", "ad": "dns.google", "ulke": None}]
    b.n.kapat()
