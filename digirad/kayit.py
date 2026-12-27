"""Diskte tutulan veriler: isteğe bağlı sinyal kaydı ve daha önce görülmüş WiFi ağları."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from .gozlem import Gozlem


class Kayit:
    def __init__(self, klasor: Path) -> None:
        self._klasor, self.yol = klasor, None
        self._b: sqlite3.Connection | None = None
        self._commit = 0.0

    def baslat(self, simdi: float) -> Path:
        if self.yol:
            return self.yol
        self._klasor.mkdir(parents=True, exist_ok=True)
        self.yol = self._klasor / time.strftime("kayit-%Y%m%d-%H%M%S.sqlite", time.localtime(simdi))
        self._b = sqlite3.connect(self.yol)
        self._b.execute("create table if not exists gozlem(zaman real, kaynak text, kimlik text, ad text, dbm integer, mhz real, kanal integer, tanim text)")
        self._b.commit()
        return self.yol

    def yaz(self, g: Gozlem) -> None:
        if not self._b:
            return
        tanim = g.ek.get("tur") or g.ek.get("uretici")  # çoğu Bluetooth cihazı ad yaymaz
        self._b.execute("insert into gozlem values(?,?,?,?,?,?,?,?)", (g.zaman, g.kaynak, g.kimlik, g.ad, g.dbm, g.mhz, g.kanal, tanim))
        if time.monotonic() - self._commit > 1:
            self._b.commit()
            self._commit = time.monotonic()

    def durdur(self) -> None:
        if self._b:
            self._b.commit()
            self._b.close()
        self._b = self.yol = None


class TaninanAglar:
    """İlk kez görülen WiFi yayınlarını ayırt eder. İlk çalıştırmada duyulanları ölçü alır."""

    YENI_SAYILMA = 600.0

    def __init__(self, yol: Path) -> None:
        self._yol, self._ilk = yol, False
        try:
            veri = json.loads(yol.read_text("utf-8"))
            self._gorulen = {str(k): float(v) for k, v in veri.items()}
        except (OSError, ValueError, AttributeError, TypeError):
            self._gorulen, self._ilk = {}, True
        self._degisti = False

    def yeni_mi(self, kimlik: str, simdi: float) -> bool:
        if kimlik not in self._gorulen:
            self._gorulen[kimlik] = 0.0 if self._ilk else simdi
            self._degisti = True
        ilk = self._gorulen[kimlik]
        return bool(ilk) and simdi - ilk < self.YENI_SAYILMA

    def kaydet(self) -> None:
        if self._degisti:
            self._yol.parent.mkdir(parents=True, exist_ok=True)
            self._yol.write_text(json.dumps(self._gorulen), "utf-8")
            self._degisti = False
