"""Kanal, uzaklık ve yön hesapları."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass

EN_AZ_M, EN_COK_M = 0.3, 100.0
YOL_KAYBI_ACIK, YOL_KAYBI_KAPALI = 2.5, 4.0
EN_DAR_CARPAN = 1.5


@dataclass(frozen=True)
class Uzaklik:
    alt: float
    ust: float
    orta: float
    ust_sinirda: bool


def kanal_bul(mhz: float) -> tuple[int | None, str | None]:
    f = round(mhz)
    if f == 2484:
        return 14, "2.4"
    if 2412 <= f <= 2472:
        return (f - 2407) // 5, "2.4"
    if 5150 <= f <= 5895:
        return (f - 5000) // 5, "5"
    if f == 5935:
        return 2, "6"
    if 5955 <= f <= 7115:
        return (f - 5950) // 5, "6"
    return None, None


def _sikistir(m: float) -> float:
    return min(EN_COK_M, max(EN_AZ_M, m))


def varsayilan_verici_gucu(kaynak: str, mhz: float) -> int:
    if kaynak == "ble":
        return 0
    return 20 if mhz < 3000 else 23


def uzaklik_araligi(kaynak: str, dbm: float, mhz: float, verici_dbm: int | None = None) -> Uzaklik:
    """Log-uzaklık modeli: iki yol kaybı üssüyle alt ve üst sınır."""
    guc = varsayilan_verici_gucu(kaynak, mhz) if verici_dbm is None else verici_dbm
    kayip = guc - (20 * math.log10(mhz) - 27.55) - dbm
    ham = sorted(10 ** (kayip / (10 * n)) for n in (YOL_KAYBI_KAPALI, YOL_KAYBI_ACIK))
    alt, ust = _sikistir(ham[0]), _sikistir(ham[1])
    orta = math.sqrt(alt * ust)
    return Uzaklik(
        alt=_sikistir(min(alt, orta / EN_DAR_CARPAN)),
        ust=_sikistir(max(ust, orta * EN_DAR_CARPAN)),
        orta=orta,
        ust_sinirda=ham[1] > EN_COK_M,
    )


def temsili_azimut(anahtar: str) -> float:
    """Yönü bilinmeyen cihaza kimliğinden türeyen sabit bir açı verir."""
    ozet = hashlib.sha256(anahtar.encode("utf-8")).digest()
    return int.from_bytes(ozet[:4], "big") / 2**32 * 360


def yer_konumu(ben: tuple[float, float, float], hedef: tuple[float, float, float]) -> tuple[float, float, float]:
    """(enlem, boylam, yükseklik m) çiftinden gerçek azimut, yükseklik açısı ve eğik mesafe (m)."""
    a, e2 = 6378137.0, 6.69437999014e-3

    def ecef(p: tuple[float, float, float]) -> tuple[float, float, float]:
        fi, la, h = math.radians(p[0]), math.radians(p[1]), p[2]
        n = a / math.sqrt(1 - e2 * math.sin(fi) ** 2)
        return ((n + h) * math.cos(fi) * math.cos(la), (n + h) * math.cos(fi) * math.sin(la),
                (n * (1 - e2) + h) * math.sin(fi))

    x0, y0, z0 = ecef(ben)
    x1, y1, z1 = ecef(hedef)
    dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
    fi, la = math.radians(ben[0]), math.radians(ben[1])
    dogu = -math.sin(la) * dx + math.cos(la) * dy
    kuzey = -math.sin(fi) * math.cos(la) * dx - math.sin(fi) * math.sin(la) * dy + math.cos(fi) * dz
    yukari = math.cos(fi) * math.cos(la) * dx + math.cos(fi) * math.sin(la) * dy + math.sin(fi) * dz
    yatay = math.hypot(dogu, kuzey)
    return (math.degrees(math.atan2(dogu, kuzey)) % 360, math.degrees(math.atan2(yukari, yatay)),
            math.sqrt(dogu**2 + kuzey**2 + yukari**2))
