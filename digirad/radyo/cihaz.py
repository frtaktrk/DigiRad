"""Radyo örnekleri (IQ) sağlayan arka uçlar: USB'deki RTL-SDR, rtl_tcp sunucusu ve benzetim."""

from __future__ import annotations

import ctypes as C
import ctypes.util
import math
import queue
import socket
import struct
import threading
import time
from pathlib import Path

import numpy as np

from ..yollar import EV
from . import adsb

ARACLAR = EV / "araclar"
DLL_ADLARI = ("rtlsdr.dll", "librtlsdr.dll")
GERI_CAGRI = C.CFUNCTYPE(None, C.POINTER(C.c_ubyte), C.c_uint32, C.c_void_p)


class RadyoHatasi(Exception):
    """Mesajı doğrudan kullanıcıya gösterilebilir."""


class CihazYok(RadyoHatasi):
    pass


def baytlari_iq(ham: bytes) -> np.ndarray:
    v = (np.frombuffer(ham, np.uint8).astype(np.float32) - 127.5) / 127.5
    return (v[0::2] + 1j * v[1::2]).astype(np.complex64)


def dll_bul() -> str | None:
    for ad in DLL_ADLARI:
        if (ARACLAR / ad).is_file():
            return str(ARACLAR / ad)
    return ctypes.util.find_library("rtlsdr") or ctypes.util.find_library("librtlsdr")


class RtlUsb:
    """librtlsdr üzerinden USB alıcı."""

    benzetim = False

    def __init__(self, sira: int = 0, ppm: int = 0, dll=None) -> None:
        self._sira, self._ppm, self._dll, self._d = sira, ppm, dll, C.c_void_p()
        self._akan: threading.Thread | None = None
        self._kuyruk: queue.Queue[bytes] = queue.Queue(maxsize=256)
        self._artik = bytearray()
        self.ad = "RTL-SDR"

    def _yukle(self):
        if self._dll is None:
            yol = dll_bul()
            if yol is None:
                raise CihazYok("RTL-SDR sürücü dosyası bulunamadı. Sürücü paketinin 64 bit klasöründeki bütün .dll "
                               "dosyalarını DigiRad'ın araclar klasörüne koy.")
            try:
                self._dll = C.CDLL(yol)
            except OSError as h:
                neden = {126: "yanında olması gereken bir dosya eksik. Sürücü paketindeki bütün .dll dosyalarını araclar "
                              "klasörüne kopyala.",
                         193: "32 bit sürüm. Paketin 64 bit (x64) klasöründeki dosyaları kullan."}
                raise CihazYok(f"{Path(yol).name} bulundu ama açılamadı: "
                               + neden.get(getattr(h, "winerror", None), "dosya bozuk olabilir, yeniden indir.")) from h
        d = self._dll
        d.rtlsdr_get_device_name.restype = C.c_char_p
        d.rtlsdr_get_device_name.argtypes = [C.c_uint32]
        d.rtlsdr_open.argtypes = [C.POINTER(C.c_void_p), C.c_uint32]
        for ad in ("close", "reset_buffer"):
            getattr(d, f"rtlsdr_{ad}").argtypes = [C.c_void_p]
        for ad in ("set_center_freq", "set_sample_rate"):
            getattr(d, f"rtlsdr_{ad}").argtypes = [C.c_void_p, C.c_uint32]
        for ad in ("set_tuner_gain_mode", "set_tuner_gain", "set_agc_mode", "set_freq_correction"):
            getattr(d, f"rtlsdr_{ad}").argtypes = [C.c_void_p, C.c_int]
        d.rtlsdr_get_tuner_gains.argtypes = [C.c_void_p, C.POINTER(C.c_int)]
        d.rtlsdr_read_sync.argtypes = [C.c_void_p, C.c_void_p, C.c_int, C.POINTER(C.c_int)]
        d.rtlsdr_read_async.argtypes = [C.c_void_p, GERI_CAGRI, C.c_void_p, C.c_uint32, C.c_uint32]
        d.rtlsdr_cancel_async.argtypes = [C.c_void_p]
        return d

    def ac(self) -> None:
        d = self._yukle()
        if d.rtlsdr_get_device_count() <= self._sira:
            raise CihazYok("RTL-SDR takılı değil. USB alıcıyı takınca buradan başlatabilirsin.")
        self.ad = (d.rtlsdr_get_device_name(self._sira) or b"RTL-SDR").decode("utf-8", "replace")
        if d.rtlsdr_open(C.byref(self._d), self._sira):
            self._d = C.c_void_p()
            raise RadyoHatasi("RTL-SDR bulundu ama açılamadı. Zadig ile WinUSB sürücüsünü kur ve alıcıyı kullanan "
                              "başka program varsa kapat.")
        if self._ppm:
            d.rtlsdr_set_freq_correction(self._d, self._ppm)
        self.kazanc(None)

    def ayarla(self, merkez_hz: int, hiz: int) -> None:
        d = self._dll
        if d.rtlsdr_set_sample_rate(self._d, hiz) or d.rtlsdr_set_center_freq(self._d, merkez_hz):
            raise RadyoHatasi(f"Alıcı {merkez_hz / 1e6:.3f} MHz'e ayarlanamadı. Bu frekans alıcının aralığı dışında olabilir.")
        d.rtlsdr_reset_buffer(self._d)

    def kazanc(self, db: float | None) -> None:
        d = self._dll
        if db is None:
            d.rtlsdr_set_tuner_gain_mode(self._d, 0)
            return
        d.rtlsdr_set_tuner_gain_mode(self._d, 1)
        n = d.rtlsdr_get_tuner_gains(self._d, None)
        if n > 0:
            liste = (C.c_int * n)()
            d.rtlsdr_get_tuner_gains(self._d, liste)
            d.rtlsdr_set_tuner_gain(self._d, min(liste, key=lambda g: abs(g - db * 10)))

    def akis(self) -> None:
        """Kesintisiz okumayı başlatır. Tek tek okumada bloklar arasında örnek kaybolur, ses çıtırdar."""

        def gelen(tampon, n, _):
            try:
                self._kuyruk.put_nowait(C.string_at(tampon, n))
            except queue.Full:  # çözücü yetişemiyor: bu parçayı atla, bellek büyümesin
                pass

        self._geri = GERI_CAGRI(gelen)  # C tarafı kullandığı sürece bellekte kalmalı
        self._dll.rtlsdr_reset_buffer(self._d)
        self._akan = threading.Thread(
            target=self._dll.rtlsdr_read_async, args=(self._d, self._geri, None, 0, 16384), daemon=True)
        self._akan.start()

    def _akistan(self, boy: int) -> bytes:
        son = time.monotonic() + 3
        while len(self._artik) < boy:
            try:
                self._artik += self._kuyruk.get(timeout=.25)
            except queue.Empty:
                if not self._akan.is_alive() or time.monotonic() > son:
                    raise RadyoHatasi("Alıcıdan veri kesildi. USB bağlantısını denetle.") from None
        ham = bytes(self._artik[:boy])
        del self._artik[:boy]
        return ham

    def oku(self, n: int) -> np.ndarray:
        if self._akan:
            return baytlari_iq(self._akistan(2 * n))
        boy = -(-n * 2 // 16384) * 16384  # USB aktarımı 16 KB katları ister
        tampon, okunan = C.create_string_buffer(boy), C.c_int()
        if self._dll.rtlsdr_read_sync(self._d, tampon, boy, C.byref(okunan)) or okunan.value < 2 * n:
            raise RadyoHatasi("Alıcıdan veri kesildi. USB bağlantısını denetle.")
        return baytlari_iq(tampon.raw[: 2 * n])

    def kapat(self) -> None:
        if self._akan:
            for _ in range(15):
                self._dll.rtlsdr_cancel_async(self._d)
                self._akan.join(.2)
                if not self._akan.is_alive():
                    break
            else:  # sürücü hâlâ okuyor: açıkken kapatmak programı çökertir
                return
            self._akan = None
        if self._d:
            self._dll.rtlsdr_close(self._d)
            self._d = C.c_void_p()


class RtlTcp:
    """rtl_tcp ile paylaşılan alıcı (örneğin çatıdaki bir Raspberry Pi)."""

    benzetim = False

    def __init__(self, adres: str, port: int = 1234, zaman_asimi: float = 5.0) -> None:
        self._adres, self._port, self._za, self._s = adres, port, zaman_asimi, None
        self.ad = f"rtl_tcp {adres}:{port}"

    def ac(self) -> None:
        try:
            self._s = socket.create_connection((self._adres, self._port), self._za)
            self._s.settimeout(self._za)
            if self._al(12)[:4] != b"RTL0":
                raise RadyoHatasi(f"{self._adres}:{self._port} adresindeki program rtl_tcp değil.")
        except OSError as h:
            self.kapat()
            raise RadyoHatasi(f"rtl_tcp sunucusuna bağlanılamadı ({self._adres}:{self._port}).") from h

    def _al(self, n: int) -> bytes:
        parcalar = bytearray()
        while len(parcalar) < n:
            p = self._s.recv(min(65536, n - len(parcalar)))
            if not p:
                raise RadyoHatasi("rtl_tcp bağlantısı kapandı.")
            parcalar += p
        return bytes(parcalar)

    def _komut(self, kod: int, deger: int) -> None:
        try:
            self._s.sendall(struct.pack(">BI", kod, deger & 0xFFFFFFFF))
        except OSError as h:
            raise RadyoHatasi("rtl_tcp bağlantısı koptu.") from h

    def ayarla(self, merkez_hz: int, hiz: int) -> None:
        self._komut(2, hiz)
        self._komut(1, merkez_hz)

    def kazanc(self, db: float | None) -> None:
        self._komut(3, 0 if db is None else 1)
        self._komut(8, 0) if db is None else self._komut(4, round(db * 10))

    def akis(self) -> None:
        pass  # TCP zaten kesintisiz akar

    def oku(self, n: int) -> np.ndarray:
        try:
            return baytlari_iq(self._al(2 * n))
        except OSError as h:
            raise RadyoHatasi("rtl_tcp sunucusundan veri gelmiyor.") from h

    def kapat(self) -> None:
        if self._s:
            self._s.close()
            self._s = None


class Benzetim:
    """Donanımsız deneme için yapay radyo ortamı. Ürettiği hiçbir sinyal gerçek değildir."""

    benzetim = True
    ad = "Benzetim"
    # (MHz, genlik, tür)
    YAYINLAR = [(91.2, .10, "fm"), (94.7, .04, "fm"), (98.4, .20, "fm"), (103.0, .08, "fm"), (106.1, .05, "fm"),
                (127.5, .03, "ton"), (145.5, .02, "ton"), (433.92, .12, "darbe"), (868.3, .06, "darbe"),
                (937.4, .05, "genis"), (944.2, .07, "genis"), (806.0, .06, "genis"),
                (418.2, .015, "ton"), (897.4, .05, "darbe")]

    def __init__(self, gercek_zaman: bool = True, merkez: tuple[float, float] = (39.93, 32.85)) -> None:
        self._gz, self._yer = gercek_zaman, merkez
        self._f, self._hiz, self._n = 100_000_000, 2_048_000, 0
        self._rng = np.random.default_rng(7)

    def ac(self) -> None:
        self._bas, self._n = time.monotonic(), 0
        self._acilis = time.monotonic() if self._gz else 0.0  # aralıklı yayınlar frekans değişince baştan başlamasın

    def ayarla(self, merkez_hz: int, hiz: int) -> None:
        self._f, self._hiz, self._n, self._bas = merkez_hz, hiz, 0, time.monotonic()

    def kazanc(self, db: float | None) -> None:
        pass

    def kapat(self) -> None:
        pass

    def akis(self) -> None:
        pass

    def oku(self, n: int) -> np.ndarray:
        t = (self._n + np.arange(n)) / self._hiz
        self._kaydir = self._bas - self._acilis if self._gz else 0.0
        iq = self._rng.normal(0, .006, n) + 1j * self._rng.normal(0, .006, n)
        for mhz, genlik, tur in self.YAYINLAR:
            kayma = mhz * 1e6 - self._f
            if abs(kayma) > self._hiz / 2:
                continue
            tasiyici = np.exp(2j * np.pi * kayma * t)
            if tur == "fm":
                # Akor çalan yapay istasyon; faz, sinüslerin integralidir
                faz = sum(18_000 / f * np.sin(2 * np.pi * f * t) for f in (262 * mhz / 98.4, 330, 392))
                iq += genlik * tasiyici * np.exp(1j * faz)
            elif tur == "darbe":
                iq += genlik * tasiyici * (np.sin(2 * np.pi * .9 * (t + self._kaydir) + mhz) > .6)
            elif tur == "genis":
                g = self._rng.normal(0, 1, n) + 1j * self._rng.normal(0, 1, n)
                pencere = max(1, int(self._hiz / 200_000))
                iq += genlik * tasiyici * np.convolve(g, np.ones(pencere) / np.sqrt(pencere), "same") * .5
            else:
                iq += genlik * tasiyici
        if abs(self._f - 1_090_000_000) < 500_000:
            self._ucaklar(iq, n)
        self._n += n
        if self._gz:
            time.sleep(max(0.0, min(1.0, self._n / self._hiz - (time.monotonic() - self._bas))))
        return iq.astype(np.complex64)

    def _ucaklar(self, iq: np.ndarray, n: int) -> None:
        sn = time.time() if self._gz else self._n / self._hiz
        for i, (icao, cagri, ft) in enumerate((("4B0001", "DEMO01", 35000), ("4B0002", "DEMO02", 12000), ("4B0003", "DEMO03", 24000))):
            aci = sn / 240 + i * 2.1
            enlem = self._yer[0] + (.25 + .2 * i) * np.cos(aci)
            boylam = self._yer[1] + (.3 + .25 * i) * np.sin(aci)
            paketler = [adsb.konum_paketi(icao, enlem, boylam, ft, k) for k in (0, 1)] + [
                adsb.kimlik_paketi(icao, cagri), adsb.hiz_paketi(icao, 250 + 60 * i, (math.degrees(aci) + 90) % 360)]
            for k, p in enumerate(paketler):
                d = adsb.paket_dalgasi(p) * (.5 - .1 * i)
                bas = 400 + (i * 4 + k) * 600
                if bas + len(d) < n:
                    iq[bas : bas + len(d)] += d
