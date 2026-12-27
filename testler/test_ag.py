from types import SimpleNamespace as N

import pytest

from digirad.ag import TrafikOlcer, arp_coz, baglantilari_ozetle, kapsam_bul


@pytest.mark.parametrize("ip,beklenen", [
    ("127.0.0.1", "bu bilgisayar"), ("::1", "bu bilgisayar"), ("192.168.1.4", "yerel ağ"), ("fe80::1", "yerel ağ"),
    ("8.8.8.8", "internet"), ("::ffff:10.0.0.1", "yerel ağ"), ("bozuk", "bilinmiyor")])
def test_kapsam(ip, beklenen):
    assert kapsam_bul(ip) == beklenen


def test_arp():
    metin = """
Arabirim: 192.168.1.20 --- 0x9
  İnternet Adresi       Fiziksel Adres        Türü
  192.168.1.1           aa-bb-cc-dd-ee-ff     dinamik
  192.168.1.255         ff-ff-ff-ff-ff-ff     statik
  224.0.0.22            01-00-5e-00-00-16     statik
"""
    assert arp_coz(metin) == [{"ip": "192.168.1.1", "mac": "AA:BB:CC:DD:EE:FF", "rastgele_adres": True}]


def b(uzak, durum="ESTABLISHED", pid=1, yerel=("0.0.0.0", 5000)):
    return N(laddr=N(ip=yerel[0], port=yerel[1]), raddr=N(ip=uzak[0], port=uzak[1]) if uzak else (), status=durum, pid=pid)


def test_ozet():
    o = baglantilari_ozetle(
        [b(("8.8.8.8", 443), yerel=("192.168.1.2", 50123)), b(("8.8.8.8", 443), yerel=("192.168.1.2", 50124)), b(("192.168.1.9", 61000)), b(("127.0.0.1", 99)), b(None, "LISTEN"),
         b(None, "LISTEN", yerel=("127.0.0.1", 6000)), b(("1.1.1.1", 443), "TIME_WAIT")],
        {1: "tarayici.exe"}, {"8.8.8.8": "dns.google"})
    assert o["baglantilar"] == [{"program": "tarayici.exe", "ip": "8.8.8.8", "ad": "dns.google", "isletmeci": "Google", "ulke": "US", "port": 443,
                                 "protokol": "tcp", "hizmet": "HTTPS", "tanim": "Şifreli web", "dayanak": "porttan, tahmin", "kapsam": "internet", "adet": 2, "yon": "giden"},
                                {**o["baglantilar"][1], "ip": "192.168.1.9", "port": 5000, "yon": "gelen", "kapsam": "yerel ağ", "adet": 1}]
    assert o["dinleyenler"] == [{"program": "tarayici.exe", "port": 5000}]


def test_trafik():
    t = TrafikOlcer()
    assert t.olc({"Wi-Fi": (0, 0)}, 0.0) == []
    assert t.olc({"Wi-Fi": (2000, 500)}, 2.0) == [{"ad": "Wi-Fi", "gelen": 1000.0, "giden": 250.0}]
    assert t.olc({"Wi-Fi": (10, 10)}, 3.0)[0]["gelen"] == 0  # sayaç sıfırlanırsa eksi hız gösterme


@pytest.mark.parametrize("ip,beklenen", [
    ("8.8.8.8", "Google"), ("104.16.1.1", "Cloudflare"), ("2606:4700::1111", "Cloudflare"), ("17.1.2.3", "Apple"),
    ("52.110.19.194", "Microsoft"), ("::ffff:8.8.8.8", "Google"), ("203.0.113.5", None), ("192.168.1.1", None), ("bozuk", None)])
def test_isletmeci(ip, beklenen):
    from digirad.isletmeci import isletmeci_bul
    assert isletmeci_bul(ip) == beklenen
