"""Windows wlanapi üzerinden WiFi yayınlarını (beacon / probe response) okur."""

from __future__ import annotations

import asyncio
import ctypes as C
import logging
import time
from ctypes import wintypes as W
from dataclasses import dataclass
from typing import Any

from .gozlem import Durum, Gozlem, Yayinla
from .hesap import kanal_bul

gunluk = logging.getLogger(__name__)

FILETIME_FARKI = 11_644_473_600
WPS_ALANLARI = {0x1021: "uretici", 0x1023: "model", 0x1011: "cihaz_adi"}


class WifiHatasi(Exception):
    @property
    def mesaj(self) -> str:
        return str(self)


@dataclass(frozen=True)
class HamBss:
    mac: bytes
    ssid: bytes
    rssi: int
    khz: int
    host_ts: int
    ie: bytes = b""
    yetenek: int = 0
    bagli: bool = False


# --- Çözümleme -------------------------------------------------------------


def ssid_coz(ham: bytes) -> str | None:
    return ham.decode("utf-8", "replace") if ham.strip(b"\0") else None


def filetime_unix(ts: int) -> float:
    return ts / 1e7 - FILETIME_FARKI


def _parcalar(ie: bytes):
    i = 0
    while i + 2 <= len(ie):
        kod, uz = ie[i], ie[i + 1]
        govde = ie[i + 2 : i + 2 + uz]
        if len(govde) < uz:
            return
        yield kod, govde
        i += 2 + uz


def _rsn_guvenlik(g: bytes) -> str:
    """RSN öğesindeki AKM listesinden okunur güvenlik adı üretir."""
    cift = int.from_bytes(g[6:8], "little")
    i = 8 + 4 * cift
    adet = int.from_bytes(g[i : i + 2], "little")
    akm = {g[i + 2 + 4 * k + 3] for k in range(adet) if i + 2 + 4 * k + 3 < len(g)}
    if akm & {8, 9, 24, 25}:
        return "WPA2/WPA3" if akm & {2, 6} else "WPA3"
    if 18 in akm:
        return "OWE (parolasız, şifreli)"
    if akm & {1, 5, 11, 12, 13}:
        return "WPA Kurumsal"
    return "WPA2"


def _wps(g: bytes) -> dict[str, str]:
    sonuc, i = {}, 4
    while i + 4 <= len(g):
        tur, uz = int.from_bytes(g[i : i + 2], "big"), int.from_bytes(g[i + 2 : i + 4], "big")
        deger = g[i + 4 : i + 4 + uz]
        if tur in WPS_ALANLARI and len(deger) == uz:
            metin = deger.decode("utf-8", "replace").strip("\0 ")
            if metin:
                sonuc[WPS_ALANLARI[tur]] = metin
        i += 4 + uz
    return sonuc


def _merkez_mhz(taban: int, kanal: int) -> int:
    return taban + 5 * kanal


def ie_coz(ie: bytes, mhz: float, yetenek: int) -> dict[str, Any]:
    """Yayın paketindeki bilgi öğelerinden güvenlik, kuşak, genişlik ve yük bilgisini çıkarır."""
    e: dict[str, Any] = {"genislik": 20, "merkez": round(mhz)}
    guvenlik, wpa, kusak = None, False, 0
    for kod, g in _parcalar(ie):
        if kod == 48 and len(g) >= 8:
            guvenlik = _rsn_guvenlik(g)
        elif kod == 11 and len(g) >= 3:
            e["istemci"] = int.from_bytes(g[:2], "little")
            e["doluluk"] = round(g[2] / 255 * 100)
        elif kod == 7 and len(g) >= 2 and g[:2].isalpha():
            e["ulke"] = g[:2].decode("ascii", "replace")
        elif kod == 45:
            kusak = max(kusak, 4)
        elif kod == 191:
            kusak = max(kusak, 5)
        elif kod == 61 and len(g) >= 2 and e["genislik"] == 20:
            yan = g[1] & 3
            if yan in (1, 3):
                e["genislik"], e["merkez"] = 40, round(mhz) + (10 if yan == 1 else -10)
        elif kod == 192 and len(g) >= 3 and g[0] >= 1 and g[1]:
            genis = g[0] == 2 or (g[2] and abs(g[2] - g[1]) == 8)
            orta = g[2] if g[0] == 1 and genis else g[1]
            e["genislik"], e["merkez"] = (160 if genis else 80), _merkez_mhz(5000, orta)
        elif kod == 255 and g:
            if g[0] == 35:
                kusak = max(kusak, 6)
            elif g[0] == 108:
                kusak = max(kusak, 7)
            elif g[0] == 36 and mhz > 5945 and len(g) >= 7 and g[3] & 0x02:
                # HE Operation: 6 GHz bilgisi, isteğe bağlı alanların en sonundadır
                alti = g[-5:]
                gen = alti[1] & 3
                orta = alti[3] if gen == 3 and alti[3] else alti[2]
                if orta:
                    e["genislik"], e["merkez"] = (20, 40, 80, 160)[gen], _merkez_mhz(5950, orta)
        elif kod == 221 and g[:4] == b"\x00\x50\xf2\x01":
            wpa = True
        elif kod == 221 and g[:4] == b"\x00\x50\xf2\x04":
            e.update(_wps(g))
    e["guvenlik"] = guvenlik or ("WPA" if wpa else "WEP" if yetenek & 0x10 else "Açık")
    if kusak:
        e["kusak"] = f"WiFi {6 if kusak == 6 else kusak}" + ("E" if kusak == 6 and mhz > 5945 else "")
    return e


def gozleme_cevir(b: HamBss) -> Gozlem:
    mhz = b.khz / 1000
    kanal, bant = kanal_bul(mhz)
    ek = ie_coz(b.ie, mhz, b.yetenek)
    ek["rastgele_adres"] = bool(b.mac[0] & 2)
    if b.bagli:
        ek["bagli"] = True
    return Gozlem(
        kaynak="wifi", kimlik=b.mac.hex(":").upper(), zaman=filetime_unix(b.host_ts), ad=ssid_coz(b.ssid),
        dbm=b.rssi if -120 <= b.rssi <= -1 else None, mhz=mhz, kanal=kanal, bant=bant, ek=ek)


def hata_mesaji(kod: int) -> str:
    kod &= 0xFFFFFFFF
    if kod == 5:
        return ("Windows Konum izni kapalı. Ayarlar > Gizlilik ve güvenlik > Konum bölümünden "
                "konumu ve masaüstü uygulamalarının erişimini aç.")
    if kod == 0x80342002:
        return "WiFi kapalı. Windows'ta WiFi'yi açınca tarama kendiliğinden başlar."
    if kod == 1062:
        return "Windows WLAN hizmeti çalışmıyor. Hizmetler'den 'WLAN Otomatik Yapılandırma'yı başlat."
    return f"WiFi taraması başarısız (Windows hata kodu {kod})."


# --- wlanapi ---------------------------------------------------------------


class _Guid(C.Structure):
    _fields_ = [("a", C.c_uint32), ("b", C.c_uint16), ("c", C.c_uint16), ("d", C.c_ubyte * 8)]


class _Arayuz(C.Structure):
    _fields_ = [("guid", _Guid), ("aciklama", C.c_wchar * 256), ("durum", C.c_uint)]


class _Ssid(C.Structure):
    _fields_ = [("uz", C.c_ulong), ("veri", C.c_ubyte * 32)]


class _Hizlar(C.Structure):
    _fields_ = [("uz", C.c_ulong), ("veri", C.c_ushort * 126)]


class _Bss(C.Structure):
    _fields_ = [
        ("ssid", _Ssid), ("phy", C.c_ulong), ("mac", C.c_ubyte * 6), ("tur", C.c_int), ("phy_tur", C.c_int),
        ("rssi", C.c_long), ("kalite", C.c_ulong), ("bolgede", C.c_ubyte), ("beacon", C.c_ushort),
        ("ts", C.c_ulonglong), ("host_ts", C.c_ulonglong), ("yetenek", C.c_ushort), ("khz", C.c_ulong),
        ("hizlar", _Hizlar), ("ie_ofset", C.c_ulong), ("ie_boy", C.c_ulong)]


assert C.sizeof(_Bss) == 360, "WLAN_BSS_ENTRY yerleşimi beklenenden farklı"

_api = None


def _wlan():
    global _api
    if _api is None:
        try:
            api = C.WinDLL("wlanapi")
        except (OSError, AttributeError) as h:
            raise WifiHatasi("Bu bilgisayarda Windows WiFi arayüzü bulunamadı.") from h
        P = C.POINTER
        for ad, args in {
            "WlanOpenHandle": [W.DWORD, C.c_void_p, P(W.DWORD), P(W.HANDLE)],
            "WlanCloseHandle": [W.HANDLE, C.c_void_p],
            "WlanEnumInterfaces": [W.HANDLE, C.c_void_p, P(C.c_void_p)],
            "WlanScan": [W.HANDLE, P(_Guid), C.c_void_p, C.c_void_p, C.c_void_p],
            "WlanGetNetworkBssList": [W.HANDLE, P(_Guid), C.c_void_p, C.c_int, W.BOOL, C.c_void_p, P(C.c_void_p)],
            "WlanQueryInterface": [W.HANDLE, P(_Guid), C.c_int, C.c_void_p, P(W.DWORD), P(C.c_void_p), C.c_void_p],
        }.items():
            f = getattr(api, ad)
            f.argtypes, f.restype = args, W.DWORD
        api.WlanFreeMemory.argtypes, api.WlanFreeMemory.restype = [C.c_void_p], None
        _api = api
    return _api


def _denetle(kod: int) -> None:
    if kod:
        raise WifiHatasi(hata_mesaji(kod))


def _bagli_mac(api, tutamac, guid) -> bytes | None:
    boy, veri = W.DWORD(), C.c_void_p()
    if api.WlanQueryInterface(tutamac, C.byref(guid), 7, None, C.byref(boy), C.byref(veri), None):
        return None
    try:
        # WLAN_CONNECTION_ATTRIBUTES: 520 bayt başlık, 36 SSID, 4 tür, ardından BSSID
        return C.string_at(veri.value + 560, 6) if boy.value >= 566 else None
    finally:
        api.WlanFreeMemory(veri)


def _bss_listesi(api, tutamac, guid) -> list[HamBss]:
    liste = C.c_void_p()
    _denetle(api.WlanGetNetworkBssList(tutamac, C.byref(guid), None, 3, False, None, C.byref(liste)))
    try:
        bagli = _bagli_mac(api, tutamac, guid)
        adet = C.c_uint32.from_address(liste.value + 4).value
        sonuc = []
        for i in range(adet):
            adres = liste.value + 8 + i * C.sizeof(_Bss)
            b = _Bss.from_address(adres)
            mac = bytes(b.mac)
            sonuc.append(HamBss(
                mac=mac, ssid=bytes(b.ssid.veri[: min(b.ssid.uz, 32)]), rssi=b.rssi, khz=b.khz, host_ts=b.host_ts,
                ie=C.string_at(adres + b.ie_ofset, b.ie_boy) if b.ie_boy else b"", yetenek=b.yetenek,
                bagli=mac == bagli))
        return sonuc
    finally:
        api.WlanFreeMemory(liste)


def tara_ve_oku(bekleme: float = 4.0) -> list[HamBss]:
    """Taze tarama ister, bekler ve bütün bağdaştırıcıların duyduğu yayınları döndürür. Engelleyen çağrıdır."""
    api = _wlan()
    surum, tutamac, liste = W.DWORD(), W.HANDLE(), C.c_void_p()
    _denetle(api.WlanOpenHandle(2, None, C.byref(surum), C.byref(tutamac)))
    try:
        _denetle(api.WlanEnumInterfaces(tutamac, None, C.byref(liste)))
        try:
            adet = C.c_uint32.from_address(liste.value).value
            guidler = [
                _Guid.from_buffer_copy(_Arayuz.from_address(liste.value + 8 + i * C.sizeof(_Arayuz)).guid)
                for i in range(adet)]
        finally:
            api.WlanFreeMemory(liste)
        if not guidler:
            raise WifiHatasi("WiFi bağdaştırıcısı bulunamadı.")
        for guid in guidler:
            _denetle(api.WlanScan(tutamac, C.byref(guid), None, None, None))
        time.sleep(bekleme)
        return [b for guid in guidler for b in _bss_listesi(api, tutamac, guid)]
    finally:
        api.WlanCloseHandle(tutamac, None)


class WifiKaynagi:
    ad = "wifi"
    yeniden_deneme = 10.0

    def __init__(self, aralik: float = 12.0) -> None:
        self.aralik = aralik

    async def calistir(self, yayinla: Yayinla, durum: Durum) -> None:
        while True:
            basla = time.monotonic()
            try:
                kayitlar = await asyncio.to_thread(tara_ve_oku)
            except WifiHatasi as h:
                durum("hata", h.mesaj)
                await asyncio.sleep(self.yeniden_deneme)
                continue
            durum("calisiyor", f"{len(kayitlar)} yayın duyuldu")
            for b in kayitlar:
                try:
                    yayinla(gozleme_cevir(b))
                except (ValueError, IndexError):
                    gunluk.exception("WiFi kaydı çözülemedi")
            await asyncio.sleep(max(0.0, self.aralik - (time.monotonic() - basla)))
