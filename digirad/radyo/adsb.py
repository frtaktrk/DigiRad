"""Uçakların 1090 MHz'de herkese açık yaydığı ADS-B paketlerini bulur ve çözer (2,4 MS/s)."""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass, field

import numpy as np

HIZ = 2_400_000
URETEC = 0xFFF409
HARFLER = "#ABCDEFGHIJKLMNOPQRSTUVWXYZ##### ###############0123456789######"
CPR = 131072
ONEK = (0, 2, 7, 9)
SESSIZ = (1, 3, 4, 5, 6, 8, 10, 11, 12, 13, 14, 15)

_TABLO = []
for _i in range(256):
    _c = _i << 16
    for _ in range(8):
        _c = (_c << 1) ^ URETEC if _c & 0x800000 else _c << 1
    _TABLO.append(_c & 0xFFFFFF)


def _crc(veri: bytes) -> int:
    c = 0
    for b in veri:
        c = ((c << 8) & 0xFFFFFF) ^ _TABLO[(c >> 16) ^ b]
    return c


def crc_kalani(paket: bytes) -> int:
    return _crc(paket[:-3]) ^ int.from_bytes(paket[-3:], "big")


PENCERE = 22
ORTUSME = 306  # ardışık bloklar bu kadar örnek paylaşırsa hiçbir paket kaybolmaz veya yinelenmez


def _ara_degerler() -> np.ndarray:
    """2,4 MS/s'deki 6 örnekten 8 MS/s'de 20 ara değer üreten süzgeçler."""
    k = np.arange(PENCERE)[:, None] - (7 + .3 * np.arange(20))[None]
    h = np.sinc(k) * np.where(np.abs(k) < 8, np.cos(np.pi * k / 16) ** 2, 0)
    return (h / h.sum(axis=0)).astype(np.float32)


ARA = _ara_degerler()


def paketleri_bul(iq: np.ndarray) -> Iterator[tuple[bytes, float]]:
    """CRC'si doğru 112 bitlik paketleri ve göreli güçlerini (dBFS) sırayla verir.

    Blok boyu 6'nın katı olmalı. Darbeler 0,5 µs sürer ve örnek anlarına denk gelmez; bu yüzden
    sinyal önce darbe başına dört değere çıkarılır, paket her çeyrek darbe konumunda aranır.
    """
    if len(iq) < PENCERE:
        return
    p = np.lib.stride_tricks.sliding_window_view(iq, PENCERE)[::6]
    m = np.hypot(p.real @ ARA, p.imag @ ARA).ravel()
    n = len(m) - 960
    if n <= 0:
        return
    yuksek = sum(m[4 * k : n + 4 * k] for k in ONEK) / len(ONEK)
    dusuk = sum(m[4 * k : n + 4 * k] for k in SESSIZ) / len(SESSIZ)
    aday = np.flatnonzero(yuksek > 2 * dusuk)
    # Önce yalnızca ilk beş biti (paket türü 17 veya 18) çöz; gürültünün çoğu burada elenir
    bas = m[aday[:, None] + 4 * np.arange(16, 26)]
    aday = aday[np.isin((bas[:, 0::2] > bas[:, 1::2]) @ np.array([16, 8, 4, 2, 1]), (17, 18))]
    sonraki = 0
    for i in aday:
        if i < sonraki:
            continue
        d = m[i + 64 : i + 960 : 4]
        paket = np.packbits(d[0::2] > d[1::2]).tobytes()
        if crc_kalani(paket) == 0:
            yield paket, 20 * math.log10(float(yuksek[i]) + 1e-9)
            sonraki = i + 940


def _nl(enlem: float) -> int:
    if abs(enlem) >= 87:
        return 1 if abs(enlem) > 87 else 2
    if enlem == 0:
        return 59
    a = 1 - (1 - math.cos(math.pi / 30)) / math.cos(math.radians(enlem)) ** 2
    return math.floor(2 * math.pi / math.acos(a))


def _konum(cift: tuple[int, int], tek: tuple[int, int], son_tek: bool) -> tuple[float, float] | None:
    yc, xc, yt, xt = cift[0] / CPR, cift[1] / CPR, tek[0] / CPR, tek[1] / CPR
    j = math.floor(59 * yc - 60 * yt + .5)
    ec, et = 6 * (j % 60 + yc), 360 / 59 * (j % 59 + yt)
    ec, et = (e - 360 if e >= 270 else e for e in (ec, et))
    if _nl(ec) != _nl(et):
        return None
    enlem = et if son_tek else ec
    nl = _nl(enlem)
    n = max(nl - son_tek, 1)
    m = math.floor(xc * (nl - 1) - xt * nl + .5)
    boylam = 360 / n * (m % n + (xt if son_tek else xc))
    return enlem, (boylam + 180) % 360 - 180


@dataclass
class Ucak:
    icao: str
    son: float = 0.0
    cagri: str | None = None
    enlem: float | None = None
    boylam: float | None = None
    irtifa_ft: int | None = None
    hiz_kt: float | None = None
    rota: float | None = None
    dikey_ft_dk: int | None = None
    paket: int = 0
    _cpr: dict[int, tuple[float, tuple[int, int]]] = field(default_factory=dict, repr=False)

    @property
    def kesin(self) -> bool:
        """Gürültüden çok seyrek de olsa doğru CRC çıkabilir; tek paket uçak sayılmaz."""
        return self.paket >= 2


class UcakTakip:
    def __init__(self) -> None:
        self.ucaklar: dict[str, Ucak] = {}

    def isle(self, paket: bytes, simdi: float) -> Ucak:
        icao = paket[1:4].hex().upper()
        for k in [k for k, u in self.ucaklar.items() if simdi - u.son > 300]:
            del self.ucaklar[k]
        u = self.ucaklar.setdefault(icao, Ucak(icao))
        u.son = simdi
        u.paket += 1
        me = int.from_bytes(paket[4:11], "big")
        tur = me >> 51
        if 1 <= tur <= 4:
            u.cagri = "".join(HARFLER[me >> (42 - 6 * i) & 63] for i in range(8)).replace("#", "").strip() or None
        elif 9 <= tur <= 18:
            irtifa = me >> 36 & 0xFFF
            if irtifa & 0x10:
                u.irtifa_ft = ((irtifa >> 5) << 4 | irtifa & 0xF) * 25 - 1000
            tek = me >> 34 & 1
            u._cpr[tek] = (simdi, (me >> 17 & 0x1FFFF, me & 0x1FFFF))
            if len(u._cpr) == 2 and abs(u._cpr[0][0] - u._cpr[1][0]) <= 10:
                k = _konum(u._cpr[0][1], u._cpr[1][1], bool(tek))
                if k:
                    u.enlem, u.boylam = k
        elif tur == 19 and me >> 48 & 7 in (1, 2):
            carpan = 4 if me >> 48 & 7 == 2 else 1
            vx, vy = me >> 32 & 0x3FF, me >> 21 & 0x3FF
            if vx and vy:
                x = (vx - 1) * carpan * (-1 if me >> 42 & 1 else 1)
                y = (vy - 1) * carpan * (-1 if me >> 31 & 1 else 1)
                u.hiz_kt, u.rota = math.hypot(x, y), math.degrees(math.atan2(x, y)) % 360
            vr = me >> 10 & 0x1FF
            if vr:
                u.dikey_ft_dk = (vr - 1) * 64 * (-1 if me >> 19 & 1 else 1)
        return u


# --- Kodlayıcı: benzetim ve testler için ----------------------------------


def _paketle(icao: str, me: int) -> bytes:
    govde = bytes([0x8D]) + bytes.fromhex(icao) + me.to_bytes(7, "big")
    return govde + _crc(govde).to_bytes(3, "big")


def kimlik_paketi(icao: str, cagri: str) -> bytes:
    me = 4 << 51
    for i, h in enumerate(cagri.ljust(8)[:8]):
        me |= HARFLER.index(h) << (42 - 6 * i)
    return _paketle(icao, me)


def konum_paketi(icao: str, enlem: float, boylam: float, irtifa_ft: int, tek: int) -> bytes:
    de = 360 / (60 - tek)
    y = math.floor(CPR * ((enlem % de) / de) + .5)
    enlem_r = de * (y / CPR + math.floor(enlem / de))
    db = 360 / max(_nl(enlem_r) - tek, 1)
    x = math.floor(CPR * ((boylam % db) / db) + .5)
    n = (irtifa_ft + 1000) // 25
    irtifa = (n >> 4) << 5 | 0x10 | n & 0xF
    return _paketle(icao, 11 << 51 | irtifa << 36 | tek << 34 | (y % CPR) << 17 | x % CPR)


def hiz_paketi(icao: str, hiz_kt: float, rota: float) -> bytes:
    x, y = hiz_kt * math.sin(math.radians(rota)), hiz_kt * math.cos(math.radians(rota))
    return _paketle(icao, 19 << 51 | 1 << 48 | (x < 0) << 42 | (round(abs(x)) + 1) << 32 | (y < 0) << 31 | (round(abs(y)) + 1) << 21)


def paket_dalgasi(paket: bytes) -> np.ndarray:
    """Paketin 2,4 MS/s'deki genliği (288 örnek)."""
    d = np.zeros(16 + 224, np.float32)
    d[list(ONEK)] = 1
    bit = np.unpackbits(np.frombuffer(paket, np.uint8))
    d[16::2], d[17::2] = bit, 1 - bit
    return np.repeat(d, 6).reshape(-1, 5).mean(axis=1)  # 12 MS/s'den 2,4 MS/s'ye
