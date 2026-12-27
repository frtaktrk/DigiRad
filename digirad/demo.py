"""Donanımsız deneme için uydurma cihazlar. Buradaki hiçbir ad, adres veya sinyal gerçek değildir."""

from __future__ import annotations

import asyncio
import math
import random
import time
from typing import Any

from .aciklama import tanimla
from .ble import TAKIP
from .gozlem import Durum, Gozlem, Yayinla
from .hesap import kanal_bul

AGLAR = [
    ("Çınar Evi", 2437, -48, {"guvenlik": "WPA2/WPA3", "genislik": 20, "merkez": 2437, "istemci": 7, "doluluk": 31, "kusak": "WiFi 6", "bagli": True}),
    ("Çınar Evi 5G", 5500, -56, {"guvenlik": "WPA3", "genislik": 80, "merkez": 5530, "istemci": 3, "doluluk": 8, "kusak": "WiFi 6"}),
    ("Komşu_Ağı", 2427, -67, {"guvenlik": "WPA2", "genislik": 40, "merkez": 2437, "istemci": 2, "doluluk": 44, "kusak": "WiFi 4"}),
    ("Kafe Misafir", 2462, -74, {"guvenlik": "Açık", "genislik": 20, "merkez": 2462, "istemci": 12, "doluluk": 62, "kusak": "WiFi 5"}),
    ("<img src=x onerror=alert(1)>", 5180, -79, {"guvenlik": "WPA2", "genislik": 80, "merkez": 5210, "kusak": "WiFi 5"}),
    (None, 6115, -71, {"guvenlik": "WPA3", "genislik": 160, "merkez": 6185, "kusak": "WiFi 6E"}),
]
CIHAZLAR = [
    ("Kulaklık", -44, {"uretici": "Sony", "tur": "Fast Pair aksesuarı", "adres_turu": "Üretici adresi"}),
    ("Akıllı saat", -51, {"uretici": "Garmin", "tur": "Nabız ölçer", "hizmetler": ["Nabız", "Pil"], "adres_turu": "Sabit rastgele adres"}),
    (None, -66, {"uretici": "Apple", "tur": TAKIP, "takip": True, "adres_turu": "Sabit rastgele adres"}),
    (None, -72, {"uretici": "Apple", "tur": "Apple cihazı", "rastgele_adres": True, "adres_turu": "Değişen gizlilik adresi"}),
    ("TV", -63, {"uretici": "Samsung", "adres_turu": "Üretici adresi"}),
    (None, -81, {"uretici": "Microsoft", "tur": "Windows bilgisayarı", "rastgele_adres": True, "adres_turu": "Değişen gizlilik adresi"}),
    ("Salon termometresi", -70, {"uretici": "Xiaomi", "tur": "Ortam sensörü", "hizmetler": ["Ortam ölçümü"], "adres_turu": "Üretici adresi"}),
    (None, -92, {"uretici": "Google", "rastgele_adres": True, "adres_turu": "Değişen gizlilik adresi"}),
]


class DemoKaynagi:
    ad = "demo"
    konum = (39.93, 32.85, 900.0)  # demo uçaklarının çevresinde döndüğü nokta

    async def calistir(self, yayinla: Yayinla, durum: Durum) -> None:
        r, n = random.Random(3), 0
        durum("calisiyor", "Uydurma cihazlar gösteriliyor")
        while True:
            t = time.time()
            for i, (ad, mhz, dbm, ek) in enumerate(AGLAR):
                k, bant = kanal_bul(mhz)
                yayinla(Gozlem("wifi", f"02:00:5E:00:00:{i:02X}", t, ad, round(dbm + 3 * math.sin(n / 11 + i) + r.gauss(0, 1.2)), mhz, k, bant, ek=ek))
            for i, (ad, dbm, ek) in enumerate(CIHAZLAR):
                if r.random() < .8 or n == 0:
                    yayinla(Gozlem("ble", f"C2:00:5E:00:01:{i:02X}", t, ad, round(min(-20, dbm + 5 * math.sin(n / 17 + 2 * i) + r.gauss(0, 2))), 2440, bant="2.4", ek=ek))
            for i in range(9):
                yayinla(Gozlem("uydu", f"GPS-{i + 1:02}", t, f"GPS {i + 1:02}", mhz=1575.42, bant="L1", azimut=(i * 47 + n / 60) % 360,
                               yukseklik=18 + (i * 29) % 65, ek={"tur": "GPS uydusu", "snr": 28 + (i * 7) % 20}))
            n += 1
            await asyncio.sleep(1)


async def demo_eslesmis() -> list[dict]:
    return [{"ad": "Kablosuz fare", "bagli": True}, {"ad": "Kulaklık", "bagli": True}, {"ad": "Oyun kolu", "bagli": False}]


class DemoAg:
    """203.0.113.0/24 ve 198.51.100.0/24 belgeler için ayrılmış, gerçekte kullanılmayan adreslerdir."""

    def __init__(self) -> None:
        def b(program, ip, ad, port, hizmet, kapsam="internet", adet=1) -> dict[str, Any]:
            tanim, dayanak = tanimla(ad, port)
            return {"program": program, "ip": ip, "ad": ad, "isletmeci": None, "ulke": None, "port": port, "protokol": "tcp", "hizmet": hizmet, "tanim": tanim, "dayanak": dayanak,
                    "kapsam": kapsam, "adet": adet}

        def p(aciklama, imzalayan=None, *isaret) -> dict[str, Any]:
            return {"yol": f"C:\\Demo\\{aciklama}", "ust": "explorer.exe", "imza": "gecerli" if imzalayan else "yok", "imzalayan": imzalayan, "aciklama": aciklama, "gecici": len(isaret) > 1, "isaretler": list(isaret)}

        self.goruntu: dict[str, Any] = {
            "baglantilar": [b("tarayici.exe", "203.0.113.10", "ornek-haber.example", 443, "HTTPS", adet=6),
                            b("tarayici.exe", "203.0.113.24", "video.example", 443, "HTTPS", adet=2),
                            b("muzik.exe", "198.51.100.7", "akis.example", 443, "HTTPS"),
                            b("eposta.exe", "198.51.100.40", None, 993, "E-posta"),
                            b("guncelleyici.exe", "203.0.113.99", None, 80, "HTTP (şifresiz)"),
                            b("dosyalar.exe", "192.168.1.30", "yazici.example", 445, "Dosya paylaşımı", "yerel ağ")],
            "dinleyenler": [{"program": "Windows sistemi", "port": 445}],
            "komsular": [{"ip": "192.168.1.1", "mac": "02:00:5E:10:00:01", "rastgele_adres": False},
                         {"ip": "192.168.1.30", "mac": "02:00:5E:10:00:30", "rastgele_adres": False}], "trafik": [],
            "programlar": {"tarayici.exe": p("Örnek tarayıcı", "Örnek Yazılım"), "muzik.exe": p("Örnek müzik", "Örnek Yazılım"), "eposta.exe": p("Örnek e-posta", "Örnek Yazılım"),
                           "dosyalar.exe": p("Örnek dosyalar", "Örnek Yazılım"), "guncelleyici.exe": p("Örnek güncelleyici", None, "İmzasız", "Geçici klasörden çalışıyor")}}

    async def calistir(self) -> None:
        n = 0
        while True:
            self.goruntu["trafik"] = [{"ad": "Wi-Fi", "gelen": 9e5 * (1.2 + math.sin(n / 5)), "giden": 9e4 * (1.3 + math.cos(n / 7))}]
            n += 1
            await asyncio.sleep(2)
