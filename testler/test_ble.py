import asyncio

import pytest

from digirad import ble
from digirad.ble import reklam_coz, reklamdan_gozlem


def uuid16(k):
    return f"0000{k:04x}-0000-1000-8000-00805f9b34fb"


def test_reklam():
    g = reklamdan_gozlem("aa:bb:cc:dd:ee:ff", "", -67, 4, 10.0)
    assert (g.anahtar, g.ad, g.dbm, g.verici_dbm) == ("ble:AA:BB:CC:DD:EE:FF", None, -67, 4)
    assert g.mhz == 2440 and g.kanal is None and g.bant == "2.4"


@pytest.mark.parametrize("rssi", [-127, 0, 20])
def test_gecersiz_guc_yok_sayilir(rssi):
    assert reklamdan_gozlem("aa", None, rssi, None, 1.0).dbm is None


@pytest.mark.parametrize("uretici,hizmet_veri,uuidler,tur", [
    ({76: bytes([0x12, 25, 0x10]) + bytes(24)}, {}, [], "Takip etiketi olabilir"),
    ({76: bytes([0x12, 2, 0x10, 0])}, {}, [], "Apple Bul ağı cihazı"),
    ({76: bytes([0x02, 0x15]) + bytes(21)}, {}, [], "Konum vericisi (iBeacon)"),
    ({76: bytes([0x10, 5, 1, 2, 3, 4, 5])}, {}, [], "Apple cihazı"),
    ({}, {uuid16(0xFD5A): b"\x01"}, [], "Takip etiketi olabilir"),
    ({}, {uuid16(0xFEAA): b"\x40" + bytes(20)}, [], "Takip etiketi olabilir"),
    ({}, {uuid16(0xFEAA): b"\x10" + bytes(4)}, [], "Konum vericisi (Eddystone)"),
    ({}, {}, [uuid16(0x180D)], "Nabız ölçer"),
    ({6: bytes([1, 9])}, {}, [], "Windows bilgisayarı"),
    ({}, {}, [], None)])
def test_siniflandirma(uretici, hizmet_veri, uuidler, tur):
    assert reklam_coz("AA:00:00:00:00:00", None, uretici, hizmet_veri, uuidler).get("tur") == tur


def test_takip_bayragi_yalniz_sahibinden_uzaktakine():
    uzak = reklam_coz("A", None, {76: bytes([0x12, 25, 0x10]) + bytes(24)}, {}, [])
    yakin = reklam_coz("A", None, {76: bytes([0x12, 2, 0x10, 0])}, {}, [])
    assert uzak["takip"] is True and "takip" not in yakin


def test_adres_turu():
    assert reklam_coz("5A:00:00:00:00:00", 1, {}, {}, [])["adres_turu"] == "Değişen gizlilik adresi"
    assert reklam_coz("DA:00:00:00:00:00", 1, {}, {}, [])["adres_turu"] == "Sabit rastgele adres"
    assert reklam_coz("5A:00:00:00:00:00", 0, {}, {}, [])["adres_turu"] == "Üretici adresi"


@pytest.mark.parametrize("veri", [b"", b"\x12", b"\x12\x19", b"\x02"])
def test_kisa_uretici_verisi_cokmez(veri):
    assert reklam_coz("A", None, {76: veri, 117: b""}, {uuid16(0xFEAA): b""}, ["bozuk"])["uretici"] == "Apple"


class SahteTarayici:
    acilis = []

    def __init__(self, cb, **_):
        self.cb = cb

    async def __aenter__(self):
        y = SahteTarayici.acilis.pop(0) if SahteTarayici.acilis else None
        if y:
            raise y
        return self

    async def __aexit__(self, *_):
        return False


def _calistir(monkeypatch, acilis, radyo_acik=True, sessizlik=30.0):
    SahteTarayici.acilis = list(acilis)
    monkeypatch.setattr(ble, "BleakScanner", SahteTarayici)

    async def radyo():
        return radyo_acik

    monkeypatch.setattr(ble, "bluetooth_acik_mi", radyo)
    haller = []

    async def calis():
        k = ble.BleKaynagi()
        k.yeniden_deneme, k.sessizlik, k.denetim = 0.01, sessizlik, 0.01
        gorev = asyncio.create_task(k.calistir(lambda g: None, lambda h, m: haller.append((h, m))))
        await asyncio.sleep(0.15)
        gorev.cancel()

    asyncio.run(calis())
    return haller


def test_tarayici_acilmazsa_hata_bildirir_ve_yeniden_dener(monkeypatch):
    haller = _calistir(monkeypatch, [RuntimeError("x")])
    assert [h for h, _ in haller[:2]] == ["hata", "calisiyor"] and "Bluetooth" in haller[0][1]


def test_sessizlik(monkeypatch):
    kapali = _calistir(monkeypatch, [], radyo_acik=False, sessizlik=0.0)
    assert any(h == "hata" and "Bluetooth kapalı" in m for h, m in kapali)
    assert all(h == "calisiyor" for h, _ in _calistir(monkeypatch, [], radyo_acik=True, sessizlik=0.0))
