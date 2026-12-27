"""Ham gözlemlerden düz Türkçe bulgular çıkarır. Her bulgu dayandığı cihazları gösterir."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

ZAYIF = {"Açık", "WEP", "WPA"}
TAKIP_SURESI = 600


def _ad(c: dict[str, Any]) -> str:
    return c["ad"] or "Adı gizli ağ"


def _guc(dbm: int | None) -> float:
    return 0.0 if dbm is None else 10 ** (dbm / 10)


def _ortusme(c: dict[str, Any], mhz: float, genislik: float = 20) -> float:
    e = c["ek"]
    yari, merkez = e.get("genislik", 20) / 2, e.get("merkez", c["mhz"])
    ortak = min(merkez + yari, mhz + genislik / 2) - max(merkez - yari, mhz - genislik / 2)
    return max(0.0, ortak) / genislik


def kanal_onerisi(cihazlar: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Bağlı ağ 2,4 GHz'deyse 1/6/11 arasından en sakin kanalı bulur."""
    wifi = [c for c in cihazlar if c["kaynak"] == "wifi" and c["bant"] == "2.4"]
    bagli = next((c for c in wifi if c["ek"].get("bagli")), None)
    if not bagli:
        return None
    digerleri = [c for c in wifi if c is not bagli]
    yuk = {k: sum(_guc(c["dbm"]) * _ortusme(c, 2407 + 5 * k) for c in digerleri) for k in (1, 6, 11)}
    simdiki = sum(_guc(c["dbm"]) * _ortusme(c, bagli["mhz"]) for c in digerleri)
    en_iyi = min(yuk, key=lambda k: (yuk[k], k != bagli["kanal"], -k))
    return {"kanal": en_iyi, "simdiki": bagli["kanal"], "cakisan": sum(_ortusme(c, bagli["mhz"]) > 0 for c in digerleri),
            "belirgin": simdiki > 4 * yuk[en_iyi] and simdiki > _guc(-80)}


def bulgular(cihazlar: list[dict[str, Any]], ag: dict[str, Any], simdi: float) -> list[dict[str, Any]]:
    b: list[dict[str, Any]] = []

    def ekle(kimlik: str, onem: str, baslik: str, aciklama: str, kaynaklar=()) -> None:
        b.append({"id": kimlik, "onem": onem, "baslik": baslik, "aciklama": aciklama, "anahtarlar": [c["anahtar"] for c in kaynaklar]})

    wifi = [c for c in cihazlar if c["kaynak"] == "wifi"]
    ble = [c for c in cihazlar if c["kaynak"] == "ble"]

    takip = [c for c in ble if c["ek"].get("takip")]
    if takip:
        sure = max(c["son_gorulme"] - c["ilk_gorulme"] for c in takip)
        uzun = sure >= TAKIP_SURESI
        ekle("takip", "uyari" if uzun else "bilgi",
             f"Yakında {len(takip)} olası takip etiketi var" if not uzun else f"Bir takip etiketi {int(sure // 60)} dakikadır yakınında",
             "Anahtarlık veya çanta etiketi olabilir. Sana ait değilse ve farklı yerlerde de görürsen eşyalarını kontrol et.", takip)

    bagli = next((c for c in wifi if c["ek"].get("bagli")), None)
    if bagli:
        g = bagli["ek"].get("guvenlik", "bilinmiyor")
        if g in ZAYIF:
            ekle("bagli_ag", "uyari", f"Bağlı olduğun {_ad(bagli)} ağı iyi korunmuyor",
                 f"Güvenlik türü: {g}. Yakındakiler trafiğinin şifresiz kısmını okuyabilir.", [bagli])
        else:
            ekle("bagli_ag", "iyi", f"Bağlı olduğun {_ad(bagli)} ağı şifreli", f"Güvenlik türü: {g}.", [bagli])

    adlar = defaultdict(list)
    for c in wifi:
        if c["ad"]:
            adlar[c["ad"]].append(c)
    for ad, grup in adlar.items():
        zayif = [c for c in grup if c["ek"].get("guvenlik") in ZAYIF]
        if zayif and len(zayif) < len(grup):
            ekle("ikiz_ag", "uyari", f"{ad} adı hem korumalı hem korumasız yayınlanıyor",
                 "Misafir ağı veya aynı adı kullanan başka bir yayın olabilir. Korumasız olana bağlanma.", grup)
    acik = [c for c in wifi if c["ek"].get("guvenlik") in ("Açık", "WEP") and c is not bagli]
    if acik:
        ekle("acik_ag", "bilgi", f"Yakında {len(acik)} korumasız WiFi ağı var",
             ", ".join(sorted({_ad(c) for c in acik})) + ". Bağlanırsan trafiğin izlenebilir.", acik)

    yeni = [c for c in wifi if c["ek"].get("yeni")]
    if yeni:
        ekle("yeni_ag", "bilgi", f"{len(yeni)} WiFi yayını ilk kez duyuldu", ", ".join(sorted({_ad(c) for c in yeni})) + ".", yeni)

    o = kanal_onerisi(cihazlar)
    if o and o["belirgin"] and o["kanal"] != o["simdiki"]:
        ekle("kanal", "bilgi", f"WiFi kanalın kalabalık, kanal {o['kanal']} daha sakin",
             f"Kanal {o['simdiki']} üzerinde {o['cakisan']} ağ seninkiyle çakışıyor. Modemin ayarından değiştirebilirsin.", [bagli])

    sifresiz = sorted({x["program"] for x in ag["baglantilar"] if x["kapsam"] == "internet" and x["port"] in (80, 8080)})
    if sifresiz:
        ekle("sifresiz", "bilgi", f"{len(sifresiz)} program şifresiz bağlantı kullanıyor", ", ".join(sifresiz) + " HTTP ile internete bağlı.")
    degisen = [c for c in ble if c["ek"].get("rastgele_adres") and not c["soluk"]]
    if len(degisen) >= 5:
        ekle("gizli_adres", "bilgi", f"{len(degisen)} Bluetooth cihazı kimliğini gizliyor",
             "Bu cihazlar adresini düzenli değiştirir. Aynı cihaz listede birden çok kez görünebilir.", degisen)
    sira = {"uyari": 0, "bilgi": 1, "iyi": 2}
    return sorted(b, key=lambda x: sira[x["onem"]])
