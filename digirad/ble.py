"""BLE reklam paketlerini dinler ve herkese açık alanlarını çözer. Hiçbir cihaza bağlanmaz."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from bleak import BleakScanner

from .gozlem import Durum, Gozlem, Yayinla

gunluk = logging.getLogger(__name__)

# Bluetooth SIG şirket numaralarından yaygın olanlar
URETICILER = {
    2: "Intel", 6: "Microsoft", 13: "Texas Instruments", 15: "Broadcom", 29: "Qualcomm", 76: "Apple",
    87: "Harman", 89: "Nordic Semiconductor", 93: "Realtek", 107: "Polar", 117: "Samsung", 135: "Garmin",
    158: "Bose", 159: "Suunto", 196: "LG", 224: "Google", 301: "Sony", 369: "Amazon", 474: "Logitech",
    637: "Huawei", 741: "Espressif", 911: "Xiaomi", 1177: "Ruuvi", 1363: "Nintendo",
}
HIZMETLER = {
    0x180A: "Cihaz bilgisi", 0x180D: "Nabız", 0x180F: "Pil", 0x1812: "Klavye/fare", 0x181A: "Ortam ölçümü",
    0x1816: "Bisiklet hız/kadans", 0x1826: "Fitness makinesi", 0x184E: "LE Audio", 0xFD5A: "Samsung SmartTag",
    0xFD6F: "Temas bildirimi", 0xFE2C: "Google Fast Pair", 0xFEAA: "Eddystone / Google Bul",
    0xFEED: "Tile", 0xFCB2: "Takip etiketi standardı", 0xFFF6: "Matter akıllı ev",
}
HIZMET_TURU = {
    0x180D: "Nabız ölçer", 0x1812: "Klavye, fare veya kumanda", 0x181A: "Ortam sensörü",
    0x1816: "Bisiklet sensörü", 0x1826: "Fitness makinesi", 0x184E: "Kulaklık veya hoparlör",
    0xFE2C: "Fast Pair aksesuarı", 0xFFF6: "Akıllı ev cihazı", 0xFD6F: "Temas bildirimi yapan telefon",
}
TAKIP = "Takip etiketi olabilir"


def _uuid16(uuid: str) -> int | None:
    u = uuid.lower()
    if u.endswith("-0000-1000-8000-00805f9b34fb") and u.startswith("0000"):
        try:
            return int(u[4:8], 16)
        except ValueError:
            return None
    return None


def _apple(veri: bytes) -> tuple[str, bool]:
    """Apple reklamındaki ilk iletinin türüne bakar: (tür, takip şüphesi)."""
    if len(veri) >= 3 and veri[0] == 0x12:
        # Uzun biçim: cihaz sahibinden ayrıldığında yayılan Bul ağı paketi
        return (TAKIP, True) if veri[1] >= 0x19 else ("Apple Bul ağı cihazı", False)
    if len(veri) >= 2 and veri[0] == 0x02 and veri[1] == 0x15:
        return "Konum vericisi (iBeacon)", False
    if veri[:1] == b"\x07":
        return "Apple kulaklık", False
    return "Apple cihazı", False


def reklam_coz(adres: str, adres_turu: int | None, uretici: dict[int, bytes], hizmet_veri: dict[str, bytes],
               uuidler: list[str]) -> dict[str, Any]:
    e: dict[str, Any] = {}
    if uretici:
        kod = next((k for k in uretici if k in URETICILER), next(iter(uretici)))
        e["uretici"] = URETICILER.get(kod, f"Bilinmiyor (0x{kod:04X})")
    kodlar = {k: bytes(v) for u, v in hizmet_veri.items() if (k := _uuid16(u)) is not None}
    hepsi = set(kodlar) | {k for u in uuidler if (k := _uuid16(u)) is not None}
    if hepsi:
        e["hizmetler"] = [HIZMETLER.get(k, f"0x{k:04X}") for k in sorted(hepsi)]

    tur, takip = None, False
    feaa = kodlar.get(0xFEAA, b"")
    if 76 in uretici:
        tur, takip = _apple(bytes(uretici[76]))
    if hepsi & {0xFD5A, 0xFEED, 0xFCB2} or feaa[:1] in (b"\x40", b"\x41"):
        tur, takip = TAKIP, True
    elif feaa:
        tur = "Konum vericisi (Eddystone)"
    elif tur is None:
        tur = next((HIZMET_TURU[k] for k in sorted(hepsi) if k in HIZMET_TURU), None)
        if tur is None and 6 in uretici and bytes(uretici[6])[:1] == b"\x01":
            tur = "Windows bilgisayarı"
    if tur:
        e["tur"] = tur
    if takip:
        e["takip"] = True

    if adres_turu == 0:
        e["adres_turu"] = "Üretici adresi"
    elif adres_turu == 1:
        ust = int(adres[:2], 16) >> 6
        e["adres_turu"] = "Sabit rastgele adres" if ust == 3 else "Değişen gizlilik adresi"
        e["rastgele_adres"] = ust != 3
    return e


def reklamdan_gozlem(adres: str, ad: str | None, rssi: int, tx_power: int | None, simdi: float,
                     ek: dict[str, Any] | None = None) -> Gozlem:
    return Gozlem(
        kaynak="ble", kimlik=adres.upper(), zaman=simdi, ad=ad or None,
        dbm=rssi if -120 <= rssi <= -1 else None, mhz=2440, bant="2.4",
        verici_dbm=tx_power if tx_power is not None and -40 <= tx_power <= 20 else None, ek=ek or {})


async def bluetooth_acik_mi() -> bool:
    try:
        from winrt.windows.devices.radios import Radio, RadioKind, RadioState

        radyolar = [r for r in await Radio.get_radios_async() if r.kind == RadioKind.BLUETOOTH]
        return any(r.state == RadioState.ON for r in radyolar)
    except Exception:  # radyo durumu okunamıyorsa dinlemeyi engelleme
        gunluk.debug("Bluetooth radyo durumu okunamadı", exc_info=True)
        return True


class BleKaynagi:
    ad = "ble"
    yeniden_deneme = 10.0
    sessizlik = 30.0
    denetim = 2.0

    def __init__(self) -> None:
        self._son = 0.0

    async def calistir(self, yayinla: Yayinla, durum: Durum) -> None:
        def geldi(cihaz, r) -> None:
            self._son = time.monotonic()
            try:
                ham = r.platform_data[1] if len(r.platform_data) > 1 else None
                olay = getattr(ham, "adv", None) or getattr(ham, "scan", None)
                tur = getattr(olay, "bluetooth_address_type", None)
                ek = reklam_coz(cihaz.address, None if tur is None else int(tur), r.manufacturer_data,
                                r.service_data, r.service_uuids)
                yayinla(reklamdan_gozlem(cihaz.address, r.local_name, r.rssi, r.tx_power, time.time(), ek))
            except Exception:  # bozuk bir paket dinlemeyi durdurmamalı
                gunluk.exception("BLE paketi çözülemedi")

        while True:
            try:
                async with BleakScanner(geldi):
                    durum("calisiyor", "Reklam paketleri dinleniyor")
                    self._son = time.monotonic()
                    while time.monotonic() - self._son <= self.sessizlik:
                        await asyncio.sleep(self.denetim)
                kapali = not await bluetooth_acik_mi()
            except Exception as h:
                gunluk.warning("BLE dinleyicisi açılamadı: %r", h)
                acik = await bluetooth_acik_mi()
                durum("hata", "Bluetooth dinlenemiyor. Bağdaştırıcının açık ve sürücüsünün kurulu olduğunu denetle."
                      if acik else "Bluetooth kapalı. Windows'ta Bluetooth'u açınca dinleme kendiliğinden başlar.")
                await asyncio.sleep(self.yeniden_deneme)
                continue
            if kapali:
                durum("hata", "Bluetooth kapalı. Windows'ta Bluetooth'u açınca dinleme kendiliğinden başlar.")
                await asyncio.sleep(self.yeniden_deneme)
            else:
                await asyncio.sleep(0)
