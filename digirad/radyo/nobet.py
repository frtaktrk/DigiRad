"""Radyo nöbeti: alıcının bütün aralığını dolaşır, gürültüden çıkan her yayını bulur."""

from __future__ import annotations

from typing import Any

import numpy as np

HIZ = 2_048_000
NOKTA = 512  # 4 kHz'lik dilimler: dar bant telsiz mikrofonları da seçilir
KULLAN = 384  # pencerenin süzgeçle bozulmamış orta bölümü
BIT_MHZ = HIZ / NOKTA / 1e6
ADIM_MHZ = KULLAN * BIT_MHZ
OKUNAN = 65_536  # 32 ms
KAZANC_DB = 30.0  # sabit: otomatik kazançla günler arası güç karşılaştırılamaz
ESIK_ORT, ESIK_TEPE = 8.0, 16.0
KOMSU = 20  # gürültü tabanı ±30 MHz'den bulunur; TV veya 4G tek pencereyi doldurup taban sanılmasın
# Kısa ve aralıklı yayınların beklendiği yerler tur başına birkaç kez dinlenir
SIK = [(433, 435), (446, 446.2), (703, 733), (832, 862), (863, 870), (880, 915), (1710, 1766)]
BOLUM = 4
CIZIM = 1024
KAYMA = 25  # tek turlarda pencere 100 kHz kaydırılır; alıcının ortasına denk gelen dar yayın hep gizli kalmasın


def olc(iq: np.ndarray, kayma: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Ortalama ve en yüksek güç (dBFS). En yüksek, ortalamada eriyen kısa darbeleri korur."""
    p = np.hanning(NOKTA).astype(np.float32)
    d = iq[: len(iq) // NOKTA * NOKTA].reshape(-1, NOKTA) * p
    g = np.abs(np.fft.fft(d, axis=1)) ** 2 / p.sum() ** 2
    kenar = (NOKTA - KULLAN) // 2 - kayma

    def db(x: np.ndarray) -> np.ndarray:
        y = np.fft.fftshift(x)
        m = NOKTA // 2  # alıcının merkezindeki yapay çizgi
        y[m - 1 : m + 2] = (y[m - 3] + y[m + 3]) / 2
        return 10 * np.log10(y[kenar : kenar + KULLAN] + 1e-14)

    return db(g.mean(axis=0)), db(g.max(axis=0))


def bolgeler(ort: np.ndarray, tepe: np.ndarray, taban: float, bas: float) -> list[dict[str, Any]]:
    """Bir penceredeki yayınlar; bas pencerenin alt ucu (MHz)."""
    ustte = np.flatnonzero((ort > taban + ESIK_ORT) | (tepe > taban + ESIK_TEPE))
    sonuc = []
    for g in np.split(ustte, np.flatnonzero(np.diff(ustte) > 6) + 1) if len(ustte) else []:
        a, b = int(g[0]), int(g[-1]) + 1
        fo, ft = float(ort[a:b].max() - taban), float(tepe[a:b].max() - taban)
        anlik = fo <= ESIK_ORT
        guc = 10 ** ((tepe if anlik else ort)[a:b] / 10)
        sonuc.append({"mhz": bas + (a + float((guc * np.arange(b - a)).sum() / guc.sum())) * BIT_MHZ, "bas": bas + (a - .5) * BIT_MHZ, "bit": bas + (b - .5) * BIT_MHZ,
                      "fark": ft if anlik else fo, "anlik": anlik})
    return sonuc


def birlestir(parcalar: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pencere sınırında bölünmüş geniş yayınları birleştirir."""
    sonuc: list[dict[str, Any]] = []
    for p in sorted(parcalar, key=lambda x: x["bas"]):
        s = sonuc[-1] if sonuc else None
        if s and p["bas"] - s["bit"] <= .02 and p["anlik"] == s["anlik"]:
            s.update(bit=max(s["bit"], p["bit"]), fark=max(s["fark"], p["fark"]), mhz=(s["bas"] + max(s["bit"], p["bit"])) / 2)
        else:
            sonuc.append(dict(p))
    return [{"mhz": round(s["mhz"], 4), "genislik": round(s["bit"] - s["bas"], 4), "fark": round(s["fark"], 1), "anlik": s["anlik"]} for s in sonuc]


class NobetTaramasi:
    def __init__(self, bas: float, bit: float, bant_adi) -> None:
        self._bas, self._bit, self._bant = bas, bit, bant_adi
        n = max(1, int(np.ceil((bit - bas) / ADIM_MHZ)))
        self._taban = np.full(n, np.nan)
        self._cizim = np.full(CIZIM, np.nan)
        sik = [k for k in range(n) if any(self._alt(k) < b and self._alt(k) + ADIM_MHZ > a for a, b in SIK)]
        # Sıra: turun dörtte biri, sonra sık dinlenen bantlar. None bir geçişin sonudur.
        self._sira: list[tuple[int, str] | None] = []
        for p in np.array_split(np.arange(n), min(BOLUM, n)):
            self._sira += [(int(k), "tur") for k in p]
            if sik and len(sik) < n:
                self._sira += [*((k, "sik") for k in sik), None]
        if self._sira[-1] is not None:
            self._sira.append(None)
        self._i, self._tur = 0, 0
        self._bulunan: dict[str, list] = {"tur": [], "sik": []}

    def _alt(self, k: int) -> float:
        return self._bas + k * ADIM_MHZ

    def kur(self, c) -> None:
        pass

    def adim(self, c) -> list[dict[str, Any]]:
        k, gecis = self._sira[self._i]
        kayma = KAYMA * (self._tur % 2)
        orta = self._alt(k) + ADIM_MHZ / 2 + kayma * BIT_MHZ
        c.ayarla(round(orta * 1e6), HIZ)
        c.oku(16_384)  # ayar değişince ilk örnekler geçersizdir
        ort, tepe = olc(c.oku(OKUNAN), kayma)
        self._taban[k] = np.percentile(ort, 20)
        taban = float(np.nanpercentile(self._taban[max(0, k - KOMSU) : k + KOMSU + 1], 25))
        self._bulunan[gecis] += bolgeler(ort, tepe, taban, self._alt(k))
        yer = ((self._alt(k) + (np.arange(KULLAN) + .5) * BIT_MHZ - self._bas) / (self._bit - self._bas) * CIZIM).astype(int)
        for y in np.unique(yer[yer < CIZIM]):
            self._cizim[y] = ort[yer == y].max()
        self._i += 1
        cikan: list[dict[str, Any]] = []
        if self._sira[self._i] is None:
            self._i += 1
            tur_bitti = self._i >= len(self._sira)
            if tur_bitti:
                self._i = 0
                self._tur += 1
            liste = birlestir(self._bulunan["sik"]) + (birlestir(self._bulunan["tur"]) if tur_bitti else [])
            self._bulunan["sik"] = []
            if tur_bitti:
                self._bulunan["tur"] = []
            for y in liste:
                y["bant"] = self._bant(y["mhz"])
            cikan.append({"tip": "yayinlar", "liste": liste, "tur_bitti": tur_bitti})
            cikan.append(self._kare(tur_bitti))
        elif self._i % 16 == 0:
            cikan.append(self._kare(False))
        return cikan

    def _kare(self, tamam: bool) -> dict[str, Any]:
        bilinen = np.flatnonzero(~np.isnan(self._cizim))
        db = np.interp(np.arange(CIZIM), bilinen, self._cizim[bilinen])
        return {"tip": "spektrum", "bas": self._bas, "bit": self._bit, "db": [round(float(v), 1) for v in db], "tepeler": [], "tamam": tamam}
