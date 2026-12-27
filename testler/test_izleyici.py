import json
import socket
import subprocess
import sys
import time
from struct import pack

import pytest

from digirad import izleyici as iz
from digirad.ag import AgIzleyici

KAYNAK = str(iz.KAYNAK)


def paket(uzak, yerel, uport, yport, boy=100, pid=7):
    aile = socket.AF_INET6 if ":" in uzak else socket.AF_INET
    return pack("<II", pid, boy) + socket.inet_pton(aile, uzak) + socket.inet_pton(aile, yerel) + pack(">HH", uport, yport) + b"\0" * 8


def u16(s):
    return s.encode("utf-16-le") + b"\0\0"


@pytest.fixture
def t():
    return iz.Toplayici(lambda pid: {"ad": f"p{pid}.exe", "yol": None, "ust": None})


def test_tcp_ve_udp_yonleri(t):
    t.isle(iz.AG, 10, 0, 1, paket("203.0.113.5", "192.168.1.2", 443, 50000))
    t.isle(iz.AG, 11, 0, 1, paket("203.0.113.5", "192.168.1.2", 443, 50000, 900))
    t.isle(iz.AG, 42, 0, 1, paket("203.0.113.6", "192.168.1.2", 443, 50001, 10))
    t.isle(iz.AG, 43, 0, 1, paket("192.168.1.2", "203.0.113.6", 50001, 443, 20))  # UDP alırken uzak uç kaynak alanındadır
    t.isle(iz.AG, 26, 0, 1, paket("2001:db8::5", "2001:db8::2", 443, 50000, 5))
    m = t.al()
    assert {tuple(x) for x in m["trafik"]} == {(7, "tcp", "203.0.113.5", 443, "giden", 100, 900), (7, "udp", "203.0.113.6", 443, "giden", 10, 20)} | {x for x in map(tuple, m["trafik"]) if ":" in x[2]}
    assert m["surecler"][7]["ad"] == "p7.exe" and t.al() == {"surecler": {}, "adlar": [], "trafik": []}


def test_yerel_ve_coklu_yayin_atlanir_gelen_baglanti_bilinir(t):
    t.isle(iz.AG, 10, 0, 1, paket("127.0.0.1", "127.0.0.1", 80, 5))
    t.isle(iz.AG, 10, 0, 1, paket("192.168.1.2", "192.168.1.2", 80, 5))
    t.isle(iz.AG, 42, 0, 1, paket("239.255.255.250", "192.168.1.2", 1900, 5))
    assert not t.al()["trafik"]
    t.isle(iz.AG, 15, 0, 1, paket("203.0.113.9", "192.168.1.2", 61000, 8000, 0))
    t.isle(iz.AG, 11, 0, 1, paket("203.0.113.9", "192.168.1.2", 61000, 8000, 50))
    assert t.al()["trafik"] == [[7, "tcp", "203.0.113.9", 8000, "gelen", 0, 50]]


def test_dns(t):
    v = u16("Site.Example") + pack("<IQI", 1, 0, 0) + u16("type:  5 a.example;203.0.113.5;::ffff:203.0.113.6;")
    t.isle(iz.DNS, 3008, 0, 42, v)
    v = u16("b.example") + pack("<IIII", 1, 0, 0, 0) + u16("203.0.113.7;") + pack("<IQ", 43, 0)
    t.isle(iz.DNS, 3020, 2, 1, v)
    t.isle(iz.DNS, 3008, 0, 42, u16("yok.example") + pack("<IQI", 1, 0, 9003) + u16(""))
    t.isle(iz.DNS, 3008, 0, 42, u16("yazici.local") + pack("<IQI", 1, 0, 0) + u16("192.168.1.9;"))
    assert t.al()["adlar"] == [[42, "site.example", ["203.0.113.5", "203.0.113.6"]], [43, "b.example", ["203.0.113.7"]]]


@pytest.mark.parametrize("surum", [0, 1, 3, 4])
def test_hemen_kapanan_programin_adi(t, surum):
    yol = u16(r"\Device\HarddiskVolume99\x\kisa ğ.exe")
    v = {0: pack("<IQII", 9, 0, 5, 1), 1: pack("<IQIII", 9, 0, 5, 1, 0)}.get(surum) or pack("<IQQIQIIII", 9, 0, 0, 5, 0, 1, 0, 0, 0) + bytes([1, 1, 0, 0, 0, 0, 0, 16]) + pack("<I", 8192)
    t.isle(iz.SUREC, 1, surum, 0, v + yol)
    assert t.al()["surecler"][9] == {"ad": "kisa ğ.exe", "yol": r"\Device\HarddiskVolume99\x\kisa ğ.exe", "ust": "p5.exe"}


def test_dos_yolu():
    harf, aygit = next((h, a) for a, h in iz._surucu_harfleri().items() if h == "C:")
    assert iz.dos_yolu(aygit + r"\a.exe") == r"C:\a.exe" and harf == "C:"


# -- boru: yetkisiz, sahte yardımcı gerçek bir alt süreçte çalışır
SAHTE = """
import json, sys, time
from multiprocessing.connection import Client
with Client(sys.argv[1], family="AF_PIPE") as b:
    try:
        for _ in range({kere}):
            b.send_bytes(json.dumps({ileti}).encode()); time.sleep(.05)
    except OSError: pass
"""


def bekle(kosul, sn=8.0):
    son = time.time() + sn
    while time.time() < son:
        if kosul():
            return True
        time.sleep(.02)
    return False


def kur(kere, ileti, pid=None):
    alinan, surecler = [], []

    def ac(boru):
        surecler.append(subprocess.Popen([sys.executable, "-c", SAHTE.format(kere=kere, ileti=ileti), boru]))
        return pid or surecler[0].pid
    return iz.TamIzleme(alinan.append, ac), alinan, surecler


def test_boru_iletir_ve_kapanir():
    i, alinan, s = kur(1000, {"kayip": 3})
    i.baslat()
    assert i.durum["hal"] == "izin" and bekle(lambda: len(alinan) > 2) and i.calisiyor and i.durum["kayip"] == 3
    i.durdur()
    assert bekle(lambda: i.durum["hal"] == "kapali") and s[0].wait(5) == 0


def test_yardimci_oldugunde_bildirilir():
    i, alinan, _ = kur(2, {"kayip": 0})
    i.baslat()
    assert bekle(lambda: i.durum["hal"] == "hata") and len(alinan) == 2


def test_baska_surec_kabul_edilmez():
    i, alinan, _ = kur(50, {}, pid=4)
    i.baslat()
    assert bekle(lambda: i.durum["hal"] == "hata") and not alinan


def test_izin_verilmezse():
    def ac(_):
        raise iz.IzinVerilmedi
    i = iz.TamIzleme(lambda m: None, ac)
    i.baslat()
    assert bekle(lambda: i.durum["hal"] == "kapali") and "izni verilmedi" in i.durum["mesaj"]


def ileti(**k):
    return json.loads(json.dumps({"surecler": {}, "adlar": [], "trafik": [], **k}))


def test_ag_iletiyi_adlandirir():
    a = AgIzleyici()
    s = {str(p): {"ad": f"p{p}.exe", "yol": None, "ust": None} for p in (999001, 999002)}
    b, site = a.ileti(ileti(surecler=s, adlar=[[999001, "site.example", ["203.0.113.5"]]], trafik=[
        [999001, "udp", "203.0.113.5", 443, "giden", 5, 6], [999002, "tcp", "203.0.113.5", 443, "giden", 1, 0], [999003, "tcp", "203.0.113.8", 443, "giden", 0, 0]]), 1000.0)
    assert site == [("p999001.exe", "site.example")]
    assert [(x["program"], x["ad"], x["ad_kesin"]) for x in b] == [("p999001.exe", "site.example", True), ("p999002.exe", "site.example", False), ("Kapanmış program", None, False)]
    a.ileti(ileti(trafik=[[999001, "udp", "203.0.113.5", 443, "giden", 10, 0]]), 1001.0)
    c = a._birlestir([], 1002.0)
    assert (c[-3]["giden"] if c[-3]["program"] == "p999001.exe" else [x["giden"] for x in c if x["program"] == "p999001.exe"][0]) == 15 and len(c) == 3
    a.adlari_unut()
    assert not any(x["ad"] for x in a._birlestir([], 1002.0)) and a._birlestir([], 2000.0) == []


def test_tablodaki_baglanti_iki_kez_gorunmez():
    a = AgIzleyici()
    a.ileti(ileti(surecler={"999001": {"ad": "p.exe", "yol": None, "ust": None}}, trafik=[[999001, "tcp", "203.0.113.5", 443, "giden", 5, 6]]), 1000.0)
    (c,) = a._birlestir([{"program": "p.exe", "ip": "203.0.113.5", "port": 443, "adet": 2, "yon": "giden"}], 1001.0)
    assert (c["giden"], c["gelen"], c["adet"]) == (5, 6, 2)
