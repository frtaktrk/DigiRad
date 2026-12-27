"""Duyulan cihazların canlı durumu: yumuşatma, yaşlandırma, geçmiş ve geldi/gitti olayları."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from statistics import median_low
from typing import Any

from .gozlem import Gozlem
from .hesap import temsili_azimut, uzaklik_araligi

PENCERE = {"wifi": 5, "ble": 15}
OMUR = {"wifi": (60, 180), "ble": (30, 120), "ucak": (30, 90), "uydu": (30, 120), "sensor": (180, 900)}
EN_COK_CIHAZ = 500
GECMIS_SN = 600
# Yalnızca son gözlem için geçerli bilgiler; önceki değer taşınmaz
ANLIK = ("bagli", "takip")


@dataclass
class _Cihaz:
    son: Gozlem
    ilk: float
    ad: str | None
    ek: dict[str, Any]
    okumalar: deque
    gecmis: deque = field(default_factory=lambda: deque(maxlen=3000))
    verici: int | None = None


class Depo:
    def __init__(self) -> None:
        self._c: dict[str, _Cihaz] = {}
        self.olaylar: deque[dict[str, Any]] = deque(maxlen=60)

    def _olay(self, tur: str, c: _Cihaz, zaman: float) -> None:
        self.olaylar.append({"tur": tur, "zaman": zaman, "anahtar": c.son.anahtar, "kaynak": c.son.kaynak, "ad": c.ad,
                             "aciklama": c.ek.get("tur") or c.ek.get("uretici")})

    def ekle(self, g: Gozlem, simdi: float | None = None) -> bool:
        """Yeni bilgi getirmeyen veya süresi geçmiş gözlemde False döner."""
        if simdi is not None and simdi - g.zaman > OMUR[g.kaynak][1]:
            return False
        c = self._c.get(g.anahtar)
        if c is None:
            if len(self._c) >= EN_COK_CIHAZ:
                del self._c[min(self._c, key=lambda k: self._c[k].son.zaman)]
            c = self._c[g.anahtar] = _Cihaz(g, g.zaman, g.ad, dict(g.ek), deque(maxlen=PENCERE.get(g.kaynak, 5)))
            self._olay("geldi", c, g.zaman)
        elif g.kaynak == "wifi" and g.zaman <= c.son.zaman:
            return False
        else:
            c.son, c.ad = g, g.ad or c.ad
            c.ek = {**{k: v for k, v in c.ek.items() if k not in ANLIK}, **g.ek}
        if g.verici_dbm is not None:
            c.verici = g.verici_dbm
        if g.dbm is not None:
            c.okumalar.append(g.dbm)
            # Grafikte saniyede birden fazla nokta gerekmez
            if not c.gecmis or g.zaman - c.gecmis[-1][0] >= 1:
                c.gecmis.append((g.zaman, g.dbm))
            while c.gecmis and g.zaman - c.gecmis[0][0] > GECMIS_SN:
                c.gecmis.popleft()
        return True

    def benzetimi_sil(self) -> None:
        for k in [k for k, c in self._c.items() if c.ek.get("benzetim")]:
            del self._c[k]

    def gecmis(self, anahtar: str) -> list[tuple[float, int]]:
        c = self._c.get(anahtar)
        return list(c.gecmis) if c else []

    def goruntu(self, simdi: float | None = None) -> list[dict[str, Any]]:
        simdi = time.time() if simdi is None else simdi
        sonuc = []
        for anahtar, c in list(self._c.items()):
            g, (soluk, sil) = c.son, OMUR[c.son.kaynak]
            yas = simdi - g.zaman
            if yas > sil:
                self._olay("gitti", c, simdi)
                del self._c[anahtar]
                continue
            dbm = median_low(c.okumalar) if c.okumalar else None
            uzaklik = None
            if g.mesafe_m is not None:
                uzaklik = {"alt": g.mesafe_m, "ust": g.mesafe_m, "orta": g.mesafe_m, "ust_sinirda": False, "olculdu": True}
            elif dbm is not None and g.mhz and g.kaynak in ("wifi", "ble"):
                u = uzaklik_araligi(g.kaynak, dbm, g.mhz, c.verici)
                uzaklik = {"alt": round(u.alt, 2), "ust": round(u.ust, 2), "orta": round(u.orta, 2), "ust_sinirda": u.ust_sinirda}
            temsili = g.azimut is None
            sonuc.append({
                "anahtar": anahtar, "kaynak": g.kaynak, "kimlik": g.kimlik, "ad": c.ad, "dbm": dbm, "mhz": g.mhz,
                "kanal": g.kanal, "bant": g.bant, "uzaklik": uzaklik,
                "yon": {"azimut": round(temsili_azimut(anahtar), 1) if temsili else g.azimut, "yukseklik": g.yukseklik, "temsili": temsili},
                "ilk_gorulme": c.ilk, "son_gorulme": g.zaman, "soluk": yas > soluk, "ek": c.ek})
        return sonuc
