import os
import sys

import pytest

from digirad import kimlik
from digirad.aciklama import tanimla
from digirad.ipsahibi import ag_bul
from digirad.isletmeci import kim_bul


def test_ag_listesi():
    assert ag_bul("8.8.8.8") == ("Google LLC", "US") and ag_bul("2606:4700::1111")[0].startswith("Cloudflare")
    assert ag_bul("::ffff:8.8.8.8")[0] == "Google LLC"
    for ip in ("192.168.1.1", "203.0.113.5", "0.0.0.0", "255.255.255.255", "fe80::1%4", "bozuk"):
        assert ag_bul(ip) == (None, None)


def test_sirket_adlari_birlesir():
    assert kim_bul("98.66.133.186") == ("Microsoft", "US")  # sabit listede yok, ağ adı "Microsoft Corporation"
    assert kim_bul("88.224.1.1")[1] == "TR"


@pytest.mark.parametrize("ad,port,pr,beklenen", [
    ("fe2cr.UPDATE.microsoft.com", 443, "tcp", ("Windows güncellemesi", "site adından")), ("kotuwindowsupdate.com", 443, "tcp", ("Şifreli web", "porttan, tahmin")),
    (None, 443, "udp", ("Şifreli web (QUIC)", "porttan, tahmin")), ("x.example", 4444, "tcp", ("TCP 4444", "bilinmiyor")), ("com", 80, "tcp", ("Şifresiz web", "porttan, tahmin"))])
def test_tanim(ad, port, pr, beklenen):
    assert tanimla(ad, port, pr) == beklenen


def test_svchost_hizmet_adiyla_yazilir():
    assert kimlik.program_adi("svchost.exe", ["Windows Update"]) == "svchost.exe (Windows Update)"
    assert kimlik.program_adi("svchost.exe", ["c", "b", "a"]) == "svchost.exe (a, b ve 1 hizmet daha)"
    assert "bilinmiyor" in kimlik.program_adi("svchost.exe", []) and kimlik.program_adi("a.exe", []) == "a.exe"


def test_hizmetler_gercekten_okunur():
    assert sum(map(len, kimlik.hizmetler().values())) > 20


def test_imza_ve_okunamayan_dosya(tmp_path):
    imzasiz = tmp_path / "deneme '; exit $(1) ğ.exe"
    imzasiz.write_bytes(b"MZ")
    s = kimlik.imzalari_oku([r"C:\Windows\explorer.exe", str(imzasiz), str(tmp_path / "yok.exe")])
    assert s[r"C:\Windows\explorer.exe"]["imza"] == "gecerli" and "Microsoft" in s[r"C:\Windows\explorer.exe"]["imzalayan"]
    assert s[str(imzasiz)]["imza"] in ("yok", "okunamadi") and s[str(tmp_path / "yok.exe")]["imza"] == "okunamadi"


def test_kendi_surecimiz():
    k = kimlik.Kimlikler()
    s = k.surec(os.getpid())
    assert s["program"].lower() == "python.exe" and s["yol"] and s["ust"]
    assert k.dosya(s["yol"])["imza"] == "bekliyor"
    k.tazele({s["yol"]})
    assert k.dosya(s["yol"])["imza"] in ("gecerli", "yok") and k.surec(4)["program"] == "Windows sistemi"
    assert k.surec(99999999)["program"] is None


def test_isaretler(tmp_path, monkeypatch):
    monkeypatch.setattr(kimlik.tempfile, "gettempdir", lambda: str(tmp_path))
    assert kimlik.gecici_mi(str(tmp_path / "a.exe")) and not kimlik.gecici_mi(str(tmp_path) + "2" + os.sep + "a.exe") and not kimlik.gecici_mi(sys.executable)
    assert kimlik.isaretler({"imza": "yok", "gecici": True}) == ["İmzasız", "Geçici klasörden çalışıyor"] and kimlik.isaretler({"imza": "okunamadi"}) == []
