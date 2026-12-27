from digirad.farkindalik import bulgular, kanal_onerisi

BOS_AG = {"baglantilar": [], "dinleyenler": [], "komsular": [], "trafik": []}


def w(ad, kanal=1, dbm=-50, bant="2.4", mhz=2412, merkez=2412, **ek):
    ek = {"guvenlik": "WPA2", "genislik": 20, "merkez": merkez, **ek}
    return {"anahtar": f"wifi:{ad}{kanal}{ek['guvenlik']}", "kaynak": "wifi", "ad": ad, "kanal": kanal, "bant": bant, "mhz": mhz,
            "dbm": dbm, "ek": ek, "ilk_gorulme": 0, "son_gorulme": 0, "soluk": False}


def idler(*c, ag=BOS_AG, simdi=0):
    return {b["id"]: b for b in bulgular(list(c), ag, simdi)}


def test_bagli_ag_guvenligi():
    assert idler(w("Ev", bagli=True))["bagli_ag"]["onem"] == "iyi"
    b = idler(w("Kafe", bagli=True, guvenlik="Açık"))["bagli_ag"]
    assert b["onem"] == "uyari" and "Kafe" in b["baslik"]


def test_acik_ve_ikiz_ag():
    b = idler(w("Ev"), w("Ev", kanal=6, guvenlik="Açık"))
    assert b["acik_ag"]["anahtarlar"] == ["wifi:Ev6Açık"] and b["ikiz_ag"]["onem"] == "uyari"
    assert "ikiz_ag" not in idler(w("Ev"), w("Ev", kanal=6))
    assert "ikiz_ag" not in idler(w("Ev", guvenlik="WPA2"), w("Ev", kanal=6, guvenlik="WPA2/WPA3"))


def test_takip_etiketi_sureyle_onem_kazanir():
    t = {"anahtar": "ble:1", "kaynak": "ble", "ad": None, "dbm": -60, "ek": {"takip": True}, "ilk_gorulme": 0,
         "son_gorulme": 700, "soluk": False, "bant": "2.4", "mhz": 2440, "kanal": None}
    assert idler({**t, "son_gorulme": 60})["takip"]["onem"] == "bilgi"
    assert idler(t)["takip"]["onem"] == "uyari"


def test_sifresiz_baglanti():
    ag = {**BOS_AG, "baglantilar": [{"program": "x.exe", "port": 80, "kapsam": "internet", "ip": "1.1.1.1", "ad": None, "hizmet": "HTTP (şifresiz)", "adet": 1}]}
    assert "x.exe" in idler(ag=ag)["sifresiz"]["aciklama"]


def test_kanal_onerisi():
    o = kanal_onerisi([w("a", 1, -40, bagli=True), w("b", 1, -45), w("c", 6, -80, mhz=2437, merkez=2437)])
    assert o["kanal"] == 11 and o["simdiki"] == 1 and o["cakisan"] == 1
    assert kanal_onerisi([w("a", 100, bant="5", mhz=5500, merkez=5500, bagli=True)]) is None
    assert kanal_onerisi([]) is None


def test_bos_ortam():
    assert bulgular([], BOS_AG, 0) == []
