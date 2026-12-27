import pytest

from digirad.gnss import NmeaCozucu


def satir(govde):
    c = 0
    for h in govde.encode():
        c ^= h
    return f"${govde}*{c:02X}"


def test_uydular_ve_konum():
    n = NmeaCozucu()
    u = n.isle(satir("GPGSV,1,1,02,05,45,120,42,12,10,300,"), 5.0)
    assert [(g.kimlik, g.azimut, g.yukseklik, g.ek.get("snr")) for g in u] == [("GPS-05", 120, 45, 42), ("GPS-12", 300, 10, None)]
    assert u[0].kaynak == "uydu" and u[0].dbm is None
    n.isle(satir("GNGGA,101010,3955.8000,N,03251.0000,E,1,08,1.0,938.0,M,36.0,M,,"), 5.0)
    assert n.konum == pytest.approx((39.93, 32.85, 974.0))


@pytest.mark.parametrize("s", ["", "çöp", "$GPGSV,1,1,01,05,45,120,42*00", satir("GPGSV,1,1,01,05,,,42"), satir("GPGSV,1"),
                               satir("GNGGA,101010,,,,,0,00,,,M,,M,,"), satir("GNGGA")])
def test_bozuk_satir(s):
    n = NmeaCozucu()
    assert n.isle(s, 1.0) == [] and n.konum is None


def test_takimyildiz():
    assert NmeaCozucu().isle(satir("GAGSV,1,1,01,07,30,010,33,7"), 1.0)[0].kimlik == "Galileo-07"
