import sqlite3

from digirad.gozlem import Gozlem
from digirad.kayit import Kayit, TaninanAglar


def test_kayit_dongusu(tmp_path):
    k, g = Kayit(tmp_path), Gozlem("wifi", "A", 1.0, ad="Çatı", dbm=-50, mhz=2442, kanal=7)
    k.yaz(g)
    yol = k.baslat(1798161029.0)
    assert k.baslat(1798161030.0) == yol  # ikinci basış yeni dosya açmaz
    k.yaz(g)
    k.yaz(g)
    k.durdur()
    k.yaz(g)
    assert k.yol is None and yol.name.startswith("kayit-") and yol.suffix == ".sqlite"
    b = sqlite3.connect(yol)
    assert b.execute("select kaynak, kimlik, ad, dbm, mhz, kanal from gozlem").fetchall() == [("wifi", "A", "Çatı", -50, 2442, 7)] * 2
    b.close()


def test_taninan_aglar(tmp_path):
    t = TaninanAglar(tmp_path / "t.json")
    assert t.yeni_mi("A", 0) is False  # ilk çalıştırma ölçü alınır, her şeyi yeni saymaz
    t.kaydet()
    t = TaninanAglar(tmp_path / "t.json")
    assert t.yeni_mi("A", 100) is False and t.yeni_mi("B", 100) is True and t.yeni_mi("B", 200) is True
    (tmp_path / "t.json").write_text("bozuk", encoding="utf-8")
    assert TaninanAglar(tmp_path / "t.json").yeni_mi("C", 0) is False
