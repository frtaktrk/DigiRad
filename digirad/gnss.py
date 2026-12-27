"""USB GNSS alıcısının NMEA çıktısından uyduların gerçek yönünü ve kendi konumumuzu okur."""

from __future__ import annotations

import asyncio
import time

import serial
from serial.tools import list_ports

from .gozlem import Durum, Gozlem, Yayinla

TAKIMYILDIZ = {"GP": "GPS", "GL": "GLONASS", "GA": "Galileo", "GB": "BeiDou", "BD": "BeiDou", "GQ": "QZSS"}
UBLOX_VID = 0x1546


class NmeaCozucu:
    def __init__(self) -> None:
        self.konum: tuple[float, float, float] | None = None

    def isle(self, satir: str, simdi: float) -> list[Gozlem]:
        satir = satir.strip()
        if not satir.startswith("$") or satir[-3:-2] != "*":
            return []
        govde, ozet = satir[1:-3], 0
        for b in govde.encode("latin-1", "replace"):
            ozet ^= b
        try:
            if ozet != int(satir[-2:], 16):
                return []
            a = govde.split(",")
            if a[0][2:] == "GSV":
                return self._uydular(a, simdi)
            if a[0][2:] == "GGA" and a[6] not in ("", "0"):
                self.konum = (self._derece(a[2], a[3]), self._derece(a[4], a[5]), float(a[9] or 0) + float(a[11] or 0))
        except (ValueError, IndexError):
            pass
        return []

    @staticmethod
    def _derece(v: str, yon: str) -> float:
        nokta = v.index(".") - 2
        d = int(v[:nokta]) + float(v[nokta:]) / 60
        return -d if yon in "SW" else d

    @staticmethod
    def _uydular(a: list[str], simdi: float) -> list[Gozlem]:
        sistem, sonuc = TAKIMYILDIZ.get(a[0][:2], a[0][:2]), []
        for i in range(4, len(a) - 3, 4):
            no, yuk, az, snr = a[i : i + 4]
            if no and yuk and az:
                ek = {"tur": f"{sistem} uydusu"}
                if snr:
                    ek["snr"] = int(snr)
                sonuc.append(Gozlem("uydu", f"{sistem}-{no}", simdi, ad=f"{sistem} {no}", mhz=1575.42 if sistem != "GLONASS" else 1602.0,
                                    bant="L1", azimut=float(az), yukseklik=float(yuk), ek=ek))
        return sonuc


class GnssKaynagi:
    ad = "uydu"

    def __init__(self, port: str | None = None, hiz: int = 9600) -> None:
        self._port, self._hiz, self._cozucu = port, hiz, NmeaCozucu()

    @property
    def konum(self):
        return self._cozucu.konum

    def _bul(self) -> str | None:
        # Bilinmeyen seri portları açmak Bluetooth cihazlarını uyandırabilir; kendiliğinden yalnızca u-blox denenir
        return self._port or next((p.device for p in list_ports.comports() if p.vid == UBLOX_VID), None)

    async def calistir(self, yayinla: Yayinla, durum: Durum) -> None:
        while True:
            port = await asyncio.to_thread(self._bul)
            if not port:
                durum("yok", "USB GNSS alıcısı takılı değil")
                await asyncio.sleep(15)
                continue
            try:
                s = await asyncio.to_thread(serial.Serial, port, self._hiz, timeout=1)
            except (serial.SerialException, OSError):
                durum("hata", f"{port} açılamadı. Alıcının takılı olduğunu ve başka programca kullanılmadığını denetle.")
                await asyncio.sleep(10)
                continue
            try:
                durum("calisiyor", f"Uydular {port} üzerinden okunuyor")
                while True:
                    satir = await asyncio.to_thread(s.readline)
                    for g in self._cozucu.isle(satir.decode("ascii", "replace"), time.time()):
                        yayinla(g)
            except (serial.SerialException, OSError):
                durum("hata", "GNSS alıcısının bağlantısı kesildi")
                await asyncio.sleep(5)
            finally:
                s.close()
