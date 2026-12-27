import asyncio

import pytest

from digirad import wifi
from digirad.wifi import HamBss, WifiHatasi, gozleme_cevir, hata_mesaji, ie_coz, ssid_coz

TS = 134426346295488511
RSN_WPA2 = bytes.fromhex("30140100000fac040100000fac040100000fac020000")
RSN_WPA3 = bytes.fromhex("30140100000fac040100000fac040100000fac080000")


def ham(ssid=b"Ev", ie=b"", khz=2442000, yetenek=0x11, rssi=-52):
    return HamBss(bytes.fromhex("aabbccddeeff"), ssid, rssi, khz, TS, ie, yetenek)


def test_ssid():
    assert ssid_coz(b"") is None and ssid_coz(b"\0" * 8) is None
    assert ssid_coz("Çatı".encode()) == "Çatı"
    assert "\ufffd" in ssid_coz(b"Ev\xff")


def test_cevirme():
    g = gozleme_cevir(ham())
    assert (g.anahtar, g.ad, g.dbm, g.mhz, g.kanal) == ("wifi:AA:BB:CC:DD:EE:FF", "Ev", -52, 2442.0, 7)
    assert g.zaman == pytest.approx(1798161029.549, abs=0.01)
    assert gozleme_cevir(ham(rssi=0)).dbm is None


@pytest.mark.parametrize("ie,yetenek,beklenen", [
    (RSN_WPA2, 0x11, "WPA2"), (RSN_WPA3, 0x11, "WPA3"), (b"", 0x11, "WEP"), (b"", 0x01, "Açık")])
def test_guvenlik(ie, yetenek, beklenen):
    assert ie_coz(ie, 2442, yetenek)["guvenlik"] == beklenen


def test_bss_yuku_ve_kusak():
    ie = bytes([11, 5, 7, 0, 128, 0, 0]) + bytes([45, 26]) + bytes(26) + bytes([255, 2, 35, 0])
    e = ie_coz(ie, 2442, 1)
    assert e["istemci"] == 7 and e["doluluk"] == 50 and e["kusak"] == "WiFi 6"


def test_genislik_ve_merkez():
    ht40 = bytes([61, 22, 1, 1]) + bytes(20)
    assert (ie_coz(ht40, 2412, 1)["genislik"], ie_coz(ht40, 2412, 1)["merkez"]) == (40, 2422)
    vht80 = bytes([192, 5, 1, 106, 0, 0, 0])
    assert (ie_coz(vht80, 5500, 1)["genislik"], ie_coz(vht80, 5500, 1)["merkez"]) == (80, 5530)
    vht160 = bytes([192, 5, 1, 106, 114, 0, 0])
    assert (ie_coz(vht160, 5500, 1)["genislik"], ie_coz(vht160, 5500, 1)["merkez"]) == (160, 5570)
    assert ie_coz(b"", 2442, 1)["genislik"] == 20


def test_wps_uretici():
    govde = bytes.fromhex("0050f204") + bytes.fromhex("10210004") + b"Acme" + bytes.fromhex("10230003") + b"X-1"
    e = ie_coz(bytes([221, len(govde)]) + govde, 2442, 1)
    assert e["uretici"] == "Acme" and e["model"] == "X-1"


@pytest.mark.parametrize("bozuk", [b"\x30", b"\x30\xff\x01", bytes([11, 1, 5]), bytes([192, 0]), bytes([255, 0]),
                                   bytes([221, 6]) + bytes.fromhex("0050f204") + b"\x10\x21", bytes([48, 3, 1, 0, 0])])
def test_bozuk_ie_cokmez(bozuk):
    assert ie_coz(bozuk, 2442, 1)["genislik"] == 20


def test_hata_mesajlari():
    assert "Konum" in hata_mesaji(5)
    assert "WiFi kapalı" in hata_mesaji(0x80342002)
    assert "1168" in hata_mesaji(1168)


def test_hata_sonrasi_yeniden_dener(monkeypatch):
    yanitlar = iter([WifiHatasi("x"), [ham()]])

    def sahte(*_):
        y = next(yanitlar, [])
        if isinstance(y, Exception):
            raise y
        return y

    monkeypatch.setattr(wifi, "tara_ve_oku", sahte)
    haller, gozlemler = [], []

    async def calis():
        k = wifi.WifiKaynagi(aralik=0.01)
        k.yeniden_deneme = 0
        gorev = asyncio.create_task(k.calistir(gozlemler.append, lambda h, m: haller.append(h)))
        await asyncio.sleep(0.2)
        gorev.cancel()

    asyncio.run(calis())
    assert haller[:2] == ["hata", "calisiyor"] and len(gozlemler) == 1
