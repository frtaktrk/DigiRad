import numpy as np
import pytest

from digirad.radyo import adsb


def test_crc_ve_bozuk_paket():
    p = bytes.fromhex("8D4840D6202CC371C32CE0576098")
    assert adsb.crc_kalani(p) == 0
    assert adsb.crc_kalani(p[:5] + b"\0" + p[6:]) != 0


def test_kimlik():
    t = adsb.UcakTakip()
    u = t.isle(bytes.fromhex("8D4840D6202CC371C32CE0576098"), 1.0)
    assert (u.icao, u.cagri) == ("4840D6", "KLM1023")


def test_konum_ve_irtifa():
    t = adsb.UcakTakip()
    t.isle(bytes.fromhex("8D40621D58C386435CC412692AD6"), 1.0)
    u = t.isle(bytes.fromhex("8D40621D58C382D690C8AC2863A7"), 2.0)
    assert u.enlem == pytest.approx(52.2572, abs=1e-4) and u.boylam == pytest.approx(3.91937, abs=1e-4)
    assert u.irtifa_ft == 38000


def test_eski_cift_konum_uretmez():
    t = adsb.UcakTakip()
    t.isle(bytes.fromhex("8D40621D58C386435CC412692AD6"), 1.0)
    assert t.isle(bytes.fromhex("8D40621D58C382D690C8AC2863A7"), 30.0).enlem is None


def test_hiz():
    u = adsb.UcakTakip().isle(bytes.fromhex("8D485020994409940838175B284F"), 1.0)
    assert u.hiz_kt == pytest.approx(159.2, abs=0.1) and u.rota == pytest.approx(182.88, abs=0.01)
    assert u.dikey_ft_dk == -832


def test_kodla_coz_gidis_donus():
    t = adsb.UcakTakip()
    for tek in (0, 1):
        u = t.isle(adsb.konum_paketi("4B1234", 39.93, 32.85, 35000, tek), 1.0 + tek)
    assert (u.enlem, u.boylam) == pytest.approx((39.93, 32.85), abs=1e-3) and u.irtifa_ft == 35000
    assert t.isle(adsb.kimlik_paketi("4B1234", "THY123"), 3).cagri == "THY123"
    u = t.isle(adsb.hiz_paketi("4B1234", 420, 250), 4)
    assert u.hiz_kt == pytest.approx(420, abs=1) and u.rota == pytest.approx(250, abs=.3)


def test_iq_icinden_paket_bulur():
    rng = np.random.default_rng(1)
    p1, p2 = bytes.fromhex("8D4840D6202CC371C32CE0576098"), adsb.kimlik_paketi("4B1234", "THY123")
    iq = (rng.normal(0, .02, 20000) + 1j * rng.normal(0, .02, 20000)).astype(np.complex64)
    for bas, p in ((1000, p1), (9001, p2)):
        d = adsb.paket_dalgasi(p)
        iq[bas : bas + len(d)] += d * 0.5
    assert [p for p, _ in adsb.paketleri_bul(iq)] == [p1, p2]


def test_gurultude_paket_uydurmaz():
    rng = np.random.default_rng(2)
    iq = (rng.normal(0, .3, 400000) + 1j * rng.normal(0, .3, 400000)).astype(np.complex64)
    assert list(adsb.paketleri_bul(iq)) == []


# RTL2832 çipinin varsayılan süzgeci (librtlsdr, fir_default), 28,8 MHz'de çalışır
_YARIM = [-54, -36, -41, -40, -32, -14, 14, 53, 101, 156, 215, 273, 327, 372, 404, 421]
CIP_SUZGECI = np.array(_YARIM + _YARIM[::-1]) / (2 * sum(_YARIM))


def cipten_gecir(paket, kayma, rng, snr_db=15):
    """Paketi 28,8 MHz'de, çözücünün kodlayıcısını kullanmadan üretir; çip süzgecinden geçirip 2,4 MS/s'ye indirir."""
    darbe = np.zeros(240)
    darbe[[0, 2, 7, 9]] = 1
    bit = np.unpackbits(np.frombuffer(paket, np.uint8))
    darbe[16::2], darbe[17::2] = bit, 1 - bit
    t = np.arange(12 * 396)
    i = np.floor((t - 600 - kayma) / 14.4).astype(int)
    ic = (i >= 0) & (i < 240)
    x = np.where(ic, darbe[np.clip(i, 0, 239)], 0) * np.exp(2j * np.pi * (rng.uniform() + rng.uniform(-3e4, 3e4) * t / 28.8e6))
    y, s = np.convolve(x, CIP_SUZGECI, "same")[::12], 10 ** (-snr_db / 20) / 2**.5
    return (y + rng.normal(0, s, len(y)) + 1j * rng.normal(0, s, len(y))).astype(np.complex64)


@pytest.mark.parametrize("kayma", [0, 2, 4, 6, 8, 10, 12, 14])
def test_ornekleme_anina_denk_gelmeyen_darbeleri_cozer(kayma):
    rng, paket = np.random.default_rng(kayma), bytes.fromhex("8D4840D6202CC371C32CE0576098")
    bulunan = sum([p for p, _ in adsb.paketleri_bul(cipten_gecir(paket, kayma, rng))] == [paket] for _ in range(40))
    assert bulunan >= 38


def test_blok_sinirindaki_paket_bir_kez_bulunur():
    p = adsb.kimlik_paketi("4B1234", "THY123")
    for yer in range(560, 920, 7):
        x = np.full(1812, .001, np.complex64)
        x[yer : yer + 288] += adsb.paket_dalgasi(p)
        bloklar = x[:906], x[906 - adsb.ORTUSME : 1812 - adsb.ORTUSME]
        assert sum(len(list(adsb.paketleri_bul(b))) for b in bloklar) == 1, yer


def test_tek_paket_ucak_saymaz():
    """Gürültüden nadiren doğru CRC çıkabilir; uçak ancak ikinci paketle kesinleşir."""
    t = adsb.UcakTakip()
    p = bytes.fromhex("8D4840D6202CC371C32CE0576098")
    assert not t.isle(p, 1.0).kesin
    assert t.isle(p, 2.0).kesin
