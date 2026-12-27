from digirad.depo import Depo
from digirad.gozlem import Gozlem


def g(kaynak="wifi", kimlik="A", zaman=0.0, dbm=-50, mhz=2442, **k):
    return Gozlem(kaynak=kaynak, kimlik=kimlik, zaman=zaman, dbm=dbm, mhz=mhz, **k)


def tek(d, simdi=0.0):
    return next(iter(d.goruntu(simdi)), None)


def test_ortanca():
    d = Depo()
    for i, v in enumerate((-50, -52, -90, -51, -53)):
        d.ekle(g(zaman=i, dbm=v))
    assert tek(d, 5)["dbm"] == -52


def test_ayni_zaman_yinelenmez():
    d = Depo()
    assert d.ekle(g(zaman=1)) is True and d.ekle(g(zaman=1)) is False
    assert len(d.gecmis("wifi:A")) == 1


def test_yaslanma():
    for kaynak, soluk, sil in (("wifi", 60, 180), ("ble", 30, 120), ("ucak", 30, 90)):
        d = Depo()
        d.ekle(g(kaynak=kaynak))
        assert tek(d, soluk - 1)["soluk"] is False and tek(d, soluk + 1)["soluk"] is True
        assert tek(d, sil + 1) is None


def test_cok_eski_kayit_alinmaz():
    d = Depo()
    assert d.ekle(g(zaman=0), simdi=500) is False and d.goruntu(500) == [] and list(d.olaylar) == []


def test_500_siniri():
    d = Depo()
    for i in range(501):
        d.ekle(g(kaynak="ble", kimlik=str(i), zaman=i / 1000))
    kimlikler = {c["kimlik"] for c in d.goruntu(1)}
    assert len(kimlikler) == 500 and "0" not in kimlikler


def test_ad_ve_ek_kaybolmaz():
    d = Depo()
    d.ekle(g(kaynak="ble", ad="Ev", ek={"uretici": "X"}))
    d.ekle(g(kaynak="ble", zaman=1, ad=None, ek={"tur": "Y"}))
    c = tek(d, 1)
    assert c["ad"] == "Ev" and c["ek"] == {"uretici": "X", "tur": "Y"} and c["ilk_gorulme"] == 0


def test_baglanti_isareti_kalkar():
    d = Depo()
    d.ekle(g(ek={"bagli": True}))
    d.ekle(g(zaman=1, ek={}))
    assert "bagli" not in tek(d, 1)["ek"]


def test_dbm_yoksa_uzaklik_yok():
    d = Depo()
    d.ekle(g(dbm=None))
    assert tek(d)["uzaklik"] is None and tek(d)["dbm"] is None


def test_yon():
    d = Depo()
    d.ekle(g())
    d.ekle(g(kaynak="uydu", kimlik="G1", dbm=None, mhz=1575.42, azimut=90, yukseklik=10))
    c = {x["kaynak"]: x["yon"] for x in d.goruntu(0)}
    assert c["wifi"]["temsili"] is True and c["wifi"]["yukseklik"] is None
    assert c["uydu"] == {"azimut": 90, "yukseklik": 10, "temsili": False}


def test_gecmis_10_dakika():
    d = Depo()
    d.ekle(g(zaman=0))
    d.ekle(g(zaman=601))
    assert d.gecmis("wifi:A") == [(601, -50)] and d.gecmis("yok") == []


def test_olaylar_ve_benzetim_silme():
    d = Depo()
    d.ekle(g(ad="Ev"))
    d.ekle(g(kaynak="ucak", kimlik="X", ek={"benzetim": True}))
    d.benzetimi_sil()
    assert [c["kimlik"] for c in d.goruntu(0)] == ["A"]
    d.goruntu(500)
    assert [(o["tur"], o["ad"]) for o in d.olaylar if o["kaynak"] == "wifi"] == [("geldi", "Ev"), ("gitti", "Ev")]
