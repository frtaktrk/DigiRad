import pytest

from digirad.hesap import kanal_bul, temsili_azimut, uzaklik_araligi, yer_konumu


@pytest.mark.parametrize("mhz,beklenen", [
    (2412, (1, "2.4")), (2442, (7, "2.4")), (2484, (14, "2.4")),
    (5500, (100, "5")), (5955, (1, "6")), (900, (None, None))])
def test_kanal(mhz, beklenen):
    assert kanal_bul(mhz) == beklenen


@pytest.mark.parametrize("arg,alt,ust,orta,sinir", [
    (("wifi", -50, 2442), 5.56, 15.55, 9.30, False),
    (("wifi", -63, 5500), 9.30, 35.46, 18.16, False),
    (("wifi", -85, 2417), 41.89, 100, 64.72, True),
    (("ble", -67, 2440), 4.68, 11.81, 7.43, False)])
def test_uzaklik(arg, alt, ust, orta, sinir):
    u = uzaklik_araligi(*arg)
    assert (u.alt, u.ust, u.orta) == pytest.approx((alt, ust, orta), abs=0.01)
    assert u.ust_sinirda is sinir


def test_cok_yakin_alt_sinirda_kalir_ve_sirali():
    u = uzaklik_araligi("ble", -20, 2440)
    assert u.alt == 0.3 and u.alt <= u.orta <= u.ust


def test_yakinda_aralik_tek_sayiya_cokmez():
    u = uzaklik_araligi("ble", -40, 2440)
    assert u.ust / u.alt >= 2 and u.alt < u.orta < u.ust


def test_bildirilen_verici_gucu_kullanilir():
    assert uzaklik_araligi("ble", -67, 2440, 8).orta > uzaklik_araligi("ble", -67, 2440).orta


def test_azimut_sabit_ve_aralikta():
    a = temsili_azimut("ble:AA")
    assert a == temsili_azimut("ble:AA") != temsili_azimut("ble:AB")
    assert 0 <= a < 360


def test_yer_konumu():
    # 1 derece enlem kuzey yaklaşık 111 km, yön 0; ufkun biraz altı/üstü
    az, yuk, m = yer_konumu((39.0, 35.0, 0), (40.0, 35.0, 10000))
    assert min(az, 360 - az) < 0.1 and m == pytest.approx(111_600, rel=0.02)
    assert 3 < yuk < 6
    assert yer_konumu((39.0, 35.0, 0), (39.0, 36.0, 10000))[0] == pytest.approx(90, abs=1)
