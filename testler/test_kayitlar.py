import csv
import io
import sqlite3

import pytest

from digirad.gozlem import Gozlem
from digirad.kayit import Kayit
from digirad.kayitlar import DILIM, Kayitlar

T0 = 1798161029.0


@pytest.fixture
def kayit(tmp_path):
    k = Kayit(tmp_path)
    yol = k.baslat(T0)
    for n in range(1000):
        k.yaz(Gozlem("wifi", "AA", T0 + n, ad="Çatı" if n else None, dbm=-50 - n % 3, mhz=2442, kanal=7))
    k.yaz(Gozlem("ble", "BB", T0 + 5, ad="=HYPERLINK(\"x\")", dbm=-80, mhz=2440.5, ek={"uretici": "Sony"}))
    k.yaz(Gozlem("uydu", "GPS-1", T0 + 9, ad="GPS 1"))
    k.durdur()
    return yol


def test_liste_ve_ozet(kayit, tmp_path):
    (tmp_path / "kayit-20260101-000000.sqlite").write_bytes(b"bozuk dosya" * 200)
    (tmp_path / "kayit-gizli.sqlite").write_bytes(b"")
    k = Kayitlar(tmp_path)
    ilk, bozuk = k.liste()
    assert (ilk["ad"], ilk["okuma"], ilk["cihaz"], round(ilk["sure"]), ilk["baslangic"]) == (kayit.name, 1002, 3, 999, T0)
    assert bozuk["bozuk"]
    with pytest.raises(ValueError, match="okunamadı"):
        k.oku(tmp_path / bozuk["ad"])
    assert k.liste(acik=kayit)[0].get("suruyor") and "okuma" not in k.liste(acik=kayit)[0]


def test_kayit_dilimlere_indirgenir(kayit, tmp_path):
    d = Kayitlar(tmp_path).oku(kayit)
    wifi, ble, uydu = d["cihazlar"]  # en güçlü sinyal önce
    assert (wifi["ad"], wifi["okuma"], wifi["en_guclu"], wifi["en_zayif"], wifi["kanal"]) == ("Çatı", 1000, -50, -52, 7)
    assert DILIM <= len(wifi["noktalar"]) <= DILIM + 1 and all(-52 <= v <= -50 for _, v in wifi["noktalar"])
    assert ble["noktalar"] == [[1, -80]] and uydu["noktalar"] == [] and uydu["en_guclu"] is None


def test_ilk_surumun_kaydi_acilir(tmp_path):
    yol = tmp_path / "kayit-20261225-095409.sqlite"
    b = sqlite3.connect(yol)
    b.execute("create table gozlem(zaman real, kaynak text, kimlik text, ad text, dbm integer, mhz real, kanal integer)")
    b.execute("insert into gozlem values(1, 'ble', 'BB', null, -70, 2440, null)")
    b.commit()
    b.close()
    k = Kayitlar(tmp_path)
    assert k.oku(yol)["cihazlar"][0]["tanim"] is None and b"Bluetooth" in b"".join(k.csv(yol))


def test_bos_kayit(tmp_path):
    k = Kayit(tmp_path)
    yol = k.baslat(T0)
    k.durdur()
    assert Kayitlar(tmp_path).oku(yol)["cihazlar"] == [] and b"".join(Kayitlar(tmp_path).csv(yol)).count(b"\n") == 1


def test_csv_turkce_excel_icin(kayit, tmp_path):
    ham = b"".join(Kayitlar(tmp_path).csv(kayit))
    assert ham.startswith(b"\xef\xbb\xbf")
    satirlar = list(csv.reader(io.StringIO(ham.decode("utf-8-sig")), delimiter=";"))
    assert len(satirlar) == 1003 and satirlar[0][0] == "Zaman"
    ble = next(s for s in satirlar if s[1] == "Bluetooth")
    assert ble[2].startswith("'=") and ble[3] == "Sony" and ble[6] == "2440,5" and ble[7] == ""


@pytest.mark.parametrize("ad", ["../ayarlar.json", "taninan_aglar.json", "kayit-20260101-000000.sqlite", "", None, 5, "kayit-20260101-000000.sqlite/.."])
def test_baska_dosyaya_erisilemez(kayit, tmp_path, ad):
    with pytest.raises(ValueError, match="bulunamadı"):
        Kayitlar(tmp_path).yol(ad)
    with pytest.raises(ValueError, match="sürüyor"):
        Kayitlar(tmp_path).yol(kayit.name, acik=kayit)
