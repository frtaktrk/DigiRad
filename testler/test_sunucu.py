import asyncio
import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from digirad.demo import DemoAg, DemoKaynagi
from digirad.gozlem import Gozlem
from digirad.sunucu import uygulama

KOK, WS = "http://127.0.0.1:8770", "ws://127.0.0.1:8770/ws"


class Sahte:
    ad = "wifi"

    def __init__(self):
        self.acilis = 0

    async def calistir(self, yayinla, durum):
        self.acilis += 1
        durum("calisiyor", "")
        n = 0
        while True:
            n += 1
            yayinla(Gozlem("wifi", "AA", time.time(), ad="<b>x</b>", dbm=-50, mhz=2442, kanal=7, bant="2.4", ek={"guvenlik": "WPA2"}))
            await asyncio.sleep(.05)


class Cokuk:
    ad = "ble"

    async def calistir(self, yayinla, durum):
        raise RuntimeError("bozuk")


async def es():
    return [{"ad": "Kulaklık", "bagli": True}]


@pytest.fixture
def kur(tmp_path):
    acik = []

    def f(*kaynaklar, **k):
        u = uygulama(list(kaynaklar) or [Sahte()], tmp_path, eslesmis=es, ag=DemoAg(), aralik=.05, **k)
        c = TestClient(u, base_url=KOK)
        c.__enter__()
        acik.append(c)
        return c

    yield f
    for c in acik:
        c.__exit__(None, None, None)


def baglan(c, origin=KOK, url=WS):
    return c.websocket_connect(url, headers={} if origin is None else {"origin": origin})


def bekle(ws, kosul, tip="durum", en_cok=200):
    for _ in range(en_cok):
        m = ws.receive()
        if m.get("text"):
            import json
            v = json.loads(m["text"])
            if v["tip"] == tip and kosul(v):
                return v
    raise AssertionError("beklenen ileti gelmedi")


def test_yabanci_host(kur):
    c = kur()
    assert c.get("/", headers={"host": "kotu.example"}).status_code == 403
    with pytest.raises(WebSocketDisconnect), baglan(c, url="ws://kotu.example/ws") as ws:
        ws.receive_text()


@pytest.mark.parametrize("origin", ["https://kotu.example", "http://127.0.0.1:9999", "null", None])
def test_yabanci_origin(kur, origin):
    with pytest.raises(WebSocketDisconnect), baglan(kur(), origin) as ws:
        ws.receive_text()


@pytest.mark.parametrize("origin", [KOK, "http://localhost:8770"])
def test_dogru_origin(kur, origin):
    with baglan(kur(), origin) as ws:
        d = bekle(ws, lambda v: v["cihazlar"] and v["eslesmis"])
        assert d["cihazlar"][0]["ad"] == "<b>x</b>" and d["demo"] is False and "bulgular" in d and "ag" in d


def test_guvenlik_basliklari_ve_js_turu(kur):
    c = kur()
    r = c.get("/")
    assert r.status_code == 200 and "default-src 'self'" in r.headers["content-security-policy"]
    assert "unsafe-inline" not in r.headers["content-security-policy"].split("script-src")[1].split(";")[0]
    assert c.get("/vendor/three/three.module.js").headers["content-type"].startswith("text/javascript")
    assert c.get("/docs").status_code == 404 and c.get("/openapi.json").status_code == 404


def test_bir_kaynak_cokerse(kur):
    with baglan(kur(Cokuk(), Sahte())) as ws:
        d = bekle(ws, lambda v: v["cihazlar"] and any(k["hal"] == "hata" for k in v["kaynaklar"]))
        assert {k["ad"]: k["hal"] for k in d["kaynaklar"]}["ble"] == "hata"


def test_duraklat_devam(kur):
    k = Sahte()
    with baglan(kur(k)) as ws:
        bekle(ws, lambda v: v["cihazlar"])
        ws.send_json({"tip": "duraklat"})
        d1 = bekle(ws, lambda v: v["duraklatildi"])
        time.sleep(.2)
        d2 = bekle(ws, lambda v: v["duraklatildi"])
        assert d1["cihazlar"] == d2["cihazlar"] and d1["zaman"] == d2["zaman"] and k.acilis == 1
        ws.send_json({"tip": "devam"})
        bekle(ws, lambda v: not v["duraklatildi"] and v["zaman"] > d1["zaman"])
        assert k.acilis == 2


def test_kayit(kur, tmp_path):
    with baglan(kur()) as ws:
        ws.send_json({"tip": "kayit_baslat"})
        yol = bekle(ws, lambda v: v["kayit"])["kayit"]
        ws.send_json({"tip": "kayit_durdur"})
        bekle(ws, lambda v: v["kayit"] is None)
        assert (tmp_path / yol.split("\\")[-1].split("/")[-1]).exists()


def test_bozuk_ileti(kur):
    with baglan(kur()) as ws:
        for m in ("xx", "[]", '{"tip": "yok"}', '{"tip": "gecmis"}', '{"tip":"radyo","mod":"fm","mhz":500}', '{"tip":"konum","enlem":999,"boylam":1}'):
            ws.send_text(m)
        assert bekle(ws, lambda v: "FM" in v["mesaj"], "bildirim")
        ws.send_json({"tip": "gecmis", "anahtar": "wifi:AA"})
        assert bekle(ws, lambda v: True, "gecmis")["anahtar"] == "wifi:AA"


def test_konum_saklanir(kur, tmp_path):
    with baglan(kur()) as ws:
        ws.send_json({"tip": "konum", "enlem": 39.9, "boylam": 32.8, "yukseklik": 900})
        assert bekle(ws, lambda v: v["konum"])["konum"]["enlem"] == 39.9
        ws.send_json({"tip": "konum", "enlem": None})
        bekle(ws, lambda v: v["konum"] is None)


def test_benzetim_radyosu(kur):
    with baglan(kur()) as ws:
        ws.send_json({"tip": "radyo", "mod": "fm", "mhz": 98.4, "benzetim": True})
        s = bekle(ws, lambda v: True, "spektrum")
        assert s["benzetim"] is True
        for _ in range(200):
            if (m := ws.receive()).get("bytes"):
                break
        assert len(m["bytes"]) % 2 == 0 and len(m["bytes"]) > 1000


def test_demo_uctan_uca(kur):
    with baglan(kur(DemoKaynagi(), demo=True)) as ws:
        d = bekle(ws, lambda v: len(v["cihazlar"]) >= 14)
        assert d["demo"] is True and any("<" in (c["ad"] or "") for c in d["cihazlar"]) and any(c["ad"] is None for c in d["cihazlar"])


def test_kayit_ekrani_dongusu(kur, tmp_path):
    c = kur()

    def bekle(s, tip):
        while (m := s.receive_json())["tip"] != tip:
            pass
        return m

    with baglan(c) as s:
        s.send_json({"tip": "kayit_baslat"})
        while not s.receive_json().get("kayit"):
            pass
        time.sleep(.3)
        s.send_json({"tip": "kayitlar"})
        ad = bekle(s, "kayitlar")["liste"][0]["ad"]
        s.send_json({"tip": "kayit_sil", "ad": ad})  # süren kayıt silinemez
        assert "sürüyor" in bekle(s, "bildirim")["mesaj"]
        s.send_json({"tip": "kayit_durdur"})
        assert "tamamlandı" in bekle(s, "bildirim")["mesaj"]
        s.send_json({"tip": "kayit_ac", "ad": ad})
        assert bekle(s, "kayit_ici")["cihazlar"][0]["ad"] == "<b>x</b>"
        y = c.get(f"/kayit/{ad.removesuffix('.sqlite')}.csv")
        assert y.status_code == 200 and "attachment" in y.headers["content-disposition"] and "WiFi" in y.text
        assert c.get("/kayit/..%2Fayarlar.csv").status_code == 404
        s.send_json({"tip": "kayit_sil", "ad": ad})
        assert bekle(s, "kayitlar")["liste"] == [] and not (tmp_path / ad).exists()


def _al(s, tip, kosul=lambda m: True, en_cok=400):
    for _ in range(en_cok):
        m = s.receive_json()
        if m["tip"] == tip and kosul(m):
            return m
    raise AssertionError(f"{tip} gelmedi")


def test_nobet_baslar_yeniden_acilinca_surer_ve_biter(kur, tmp_path):
    c = kur()
    with baglan(c) as s:
        s.send_json({"tip": "nobet_baslat"})
        n = _al(s, "nobet")
        assert n["acik"] and n["saat"] == 24
        d = _al(s, "durum", lambda m: m["radyo"]["mod"] == "nobet")
        assert d["nobet"] == {"acik": True, "hata": False}
        s.send_json({"tip": "nobet_sil"})
        assert "önce nöbeti bitir" in _al(s, "bildirim")["mesaj"]
        s.send_json({"tip": "nobet_tani", "no": 999, "deger": True})
        assert "bulunamadı" in _al(s, "bildirim")["mesaj"]
    c.__exit__(None, None, None)
    c2 = kur()
    with baglan(c2) as s:
        assert _al(s, "durum")["nobet"]["acik"]  # program yeniden açıldı
        s.send_json({"tip": "nobet", "saat": 24})
        assert [x["ad"] for x in _al(s, "nobet")["cihazlar"] if x["kaynak"] == "wifi"] == ["<b>x</b>"]
        r = c2.get("/nobet/dakikalar.csv")
        assert r.status_code == 200 and "<b>x</b>" in r.text and "attachment" in r.headers["content-disposition"]
        assert c2.get("/nobet/baska.csv").status_code == 404
        s.send_json({"tip": "nobet_bitir"})
        assert not _al(s, "nobet")["acik"]
        assert _al(s, "durum", lambda m: m["radyo"]["mod"] == "kapali")
        s.send_json({"tip": "nobet_sil"})
        assert not _al(s, "nobet")["var"]


def test_bozuk_nobet_dosyasi_acilisi_engellemez(kur, tmp_path):
    (tmp_path / "nobet.sqlite").write_bytes(b"bozuk dosya" * 500)
    with baglan(kur()) as s:
        assert not _al(s, "durum")["nobet"]["acik"]
        s.send_json({"tip": "nobet"})
        assert _al(s, "bildirim")


def test_benzetim_gercek_nobete_yazilmaz(kur, tmp_path):
    from digirad.sunucu import Merkez

    async def calis():
        m = Merkez([], tmp_path / "x", es, DemoAg(), False, 1, {})
        m.nobet.baslat(time.time())
        gelen = []
        m.nobet.radyo = lambda liste, t: gelen.append(liste)
        m.radyo_kare({"tip": "yayinlar", "liste": [1], "benzetim": True})
        m.radyo_kare({"tip": "yayinlar", "liste": [2], "benzetim": False})
        m.nobet.kapat()
        return gelen

    assert asyncio.run(calis()) == [[2]]
