"""Spektrum ve FM çözme."""

from __future__ import annotations

from typing import Any

import numpy as np

SES_HIZI = 48_000
FM_HIZI = 240_000


def spektrum(iq: np.ndarray, nokta: int) -> np.ndarray:
    """Ortalama güç spektrumu, dBFS (tam ölçekli ton = 0 dB). Düşük frekans solda."""
    pencere = np.hanning(nokta).astype(np.float32)
    dilim = iq[: len(iq) // nokta * nokta].reshape(-1, nokta) * pencere
    guc = (np.abs(np.fft.fft(dilim, axis=1)) ** 2).mean(axis=0) / pencere.sum() ** 2
    db = 10 * np.log10(np.fft.fftshift(guc) + 1e-14)
    # Alıcının tam merkezindeki yapay DC çizgisini komşularıyla doldur
    m = nokta // 2
    db[m - 1 : m + 2] = (db[m - 3] + db[m + 3]) / 2 if db[m] < max(db[m - 3], db[m + 3]) + 25 else db[m - 1 : m + 2]
    return db


def tepeler(db: np.ndarray, bas: float, bit: float, esik: float = 10, en_cok: int = 12) -> list[dict[str, Any]]:
    """Gürültü tabanından belirgin çıkan bölgelerin en güçlü noktaları."""
    taban = float(np.median(db))
    ustte = np.concatenate([[False], db > taban + esik, [False]])
    kenar = np.flatnonzero(ustte[1:] != ustte[:-1])
    birlestir = max(1, len(db) // 200)
    bolgeler: list[list[int]] = []
    for a, b in zip(kenar[::2], kenar[1::2]):
        if bolgeler and a - bolgeler[-1][1] <= birlestir:
            bolgeler[-1][1] = b
        else:
            bolgeler.append([a, b])
    adim = (bit - bas) / len(db)
    bulunan = []
    for a, b in bolgeler:
        guclu = db[a:b]
        i = a + float(np.flatnonzero(guclu >= guclu.max() - 1).mean())
        bulunan.append({"mhz": round(bas + i * adim, 4), "db": round(float(guclu.max()), 1),
                        "fark": round(float(guclu.max()) - taban, 1)})
    return sorted(sorted(bulunan, key=lambda t: -t["db"])[:en_cok], key=lambda t: t["mhz"])


class FmCozucu:
    """240 kS/s IQ -> 48 kHz mono ses. Bloklar arasında kesintisizdir."""

    def __init__(self) -> None:
        n = 121
        k = np.arange(n) - n // 2
        alcak = np.sinc(2 * 15_000 / FM_HIZI * k) * np.hamming(n)
        ton = np.exp(-np.arange(96) / (50e-6 * FM_HIZI))  # Avrupa'da 50 µs vurgu giderme
        f = np.convolve(alcak / alcak.sum(), ton / ton.sum())
        self._f = f.astype(np.float32)
        self._kuyruk = np.zeros(len(f) - 1, np.float32)
        self._son = np.complex64(1)
        self._kayma = 0

    def coz(self, iq: np.ndarray) -> np.ndarray:
        x = np.concatenate([[self._son], iq])
        self._son = iq[-1]
        sapma = np.angle(x[1:] * np.conj(x[:-1])).astype(np.float32) * (FM_HIZI / (2 * np.pi * 75_000))
        tampon = np.concatenate([self._kuyruk, sapma])
        self._kuyruk = tampon[-(len(self._f) - 1) :]
        suzulmus = np.convolve(tampon, self._f, "valid")
        ses = suzulmus[self._kayma :: 5]
        self._kayma = (self._kayma - len(suzulmus)) % 5
        return ses
