"""Bitmiş sinyal kayıtlarını listeler, özetler, CSV'ye çevirir ve siler. Kayıt dosyalarını değiştirmez."""

from __future__ import annotations

import csv
import io
import re
import sqlite3
import time
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import Any

AD_BICIMI = re.compile(r"kayit-\d{8}-\d{6}\.sqlite")
DILIM, EN_COK_CIHAZ = 240, 400
TURLER = {"wifi": "WiFi", "ble": "Bluetooth", "uydu": "Uydu", "ucak": "Uçak", "sensor": "Sensör"}


class Kayitlar:
    def __init__(self, klasor: Path) -> None:
        self._klasor = klasor
        self._ozetler: dict[tuple[str, int, int], dict[str, Any]] = {}

    def yol(self, ad: Any, acik: Path | None = None) -> Path:
        """Yalnızca kayıt klasöründeki, bitmiş bir kaydın yolunu verir."""
        if not isinstance(ad, str) or not AD_BICIMI.fullmatch(ad) or not (self._klasor / ad).is_file():
            raise ValueError("Bu kayıt bulunamadı.")
        if acik and acik.name == ad:
            raise ValueError("Bu kayıt hâlâ sürüyor. Önce \"Kaydı bitir\"e bas.")
        return self._klasor / ad

    @staticmethod
    def _ac(yol: Path, **k) -> sqlite3.Connection:
        return sqlite3.connect(yol.resolve().as_uri() + "?mode=ro", uri=True, **k)

    @staticmethod
    def _tanim(b: sqlite3.Connection) -> str:
        """İlk sürümün kayıtlarında tanım sütunu yoktur."""
        return "tanim" if any(s[1] == "tanim" for s in b.execute("pragma table_info(gozlem)")) else "null"

    def liste(self, acik: Path | None = None) -> list[dict[str, Any]]:
        sonuc, ozetler = [], {}
        for y in sorted(self._klasor.glob("kayit-*.sqlite"), reverse=True):
            if not AD_BICIMI.fullmatch(y.name):
                continue
            s = y.stat()
            k = {"ad": y.name, "boyut": s.st_size, "baslangic": time.mktime(time.strptime(y.stem, "kayit-%Y%m%d-%H%M%S"))}
            if acik and acik.name == y.name:
                sonuc.append({**k, "suruyor": True})
                continue
            anahtar = (y.name, s.st_mtime_ns, s.st_size)
            if anahtar not in self._ozetler:
                try:
                    with closing(self._ac(y)) as b:
                        n, sure = b.execute("select count(*), coalesce(max(zaman) - min(zaman), 0) from gozlem").fetchone()
                        cihaz = b.execute("select count(*) from (select 1 from gozlem group by kaynak, kimlik)").fetchone()[0]
                    self._ozetler[anahtar] = {"okuma": n, "sure": sure, "cihaz": cihaz}
                except sqlite3.Error:
                    self._ozetler[anahtar] = {"bozuk": True}
            ozetler[anahtar] = self._ozetler[anahtar]
            sonuc.append({**k, **ozetler[anahtar]})
        self._ozetler = ozetler
        return sonuc

    def oku(self, yol: Path) -> dict[str, Any]:
        """Kaydı en çok 240 zaman dilimine indirger; saatler süren kayıtlar da hızlı açılır."""
        try:
            with closing(self._ac(yol)) as b:
                bas, bit = b.execute("select min(zaman), max(zaman) from gozlem").fetchone()
                if bas is None:
                    return {"ad": yol.name, "bas": 0, "bit": 0, "dilim": 1, "cihazlar": []}
                dilim = max(1.0, (bit - bas) / DILIM)
                # max(ad): sonradan öğrenilen ad, adsız okumaların önüne geçer
                satirlar = b.execute(
                    f"select kaynak, kimlik, max(ad), max({self._tanim(b)}), max(mhz), max(kanal), count(*), min(zaman), max(zaman), min(dbm), max(dbm), avg(dbm) "
                    "from gozlem group by kaynak, kimlik order by max(dbm) desc, count(*) desc").fetchall()
                noktalar: dict[tuple[str, str], list] = {(s[0], s[1]): [] for s in satirlar[:EN_COK_CIHAZ]}
                for kaynak, kimlik, n, dbm in b.execute(
                        "select kaynak, kimlik, cast((zaman - ?) / ? as integer) d, avg(dbm) from gozlem "
                        "where dbm is not null group by kaynak, kimlik, d order by d", (bas, dilim)):
                    if (kaynak, kimlik) in noktalar:
                        noktalar[kaynak, kimlik].append([n, round(dbm, 1)])
        except sqlite3.Error as h:
            raise ValueError("Bu kayıt okunamadı, dosya bozuk olabilir.") from h
        alanlar = ("kaynak", "kimlik", "ad", "tanim", "mhz", "kanal", "okuma", "ilk", "son", "en_zayif", "en_guclu", "ortalama")
        return {"ad": yol.name, "bas": bas, "bit": bit, "dilim": dilim, "gizlenen": max(0, len(satirlar) - EN_COK_CIHAZ),
                "cihazlar": [{**dict(zip(alanlar, s)), "noktalar": noktalar[s[0], s[1]]} for s in satirlar[:EN_COK_CIHAZ]]}

    def csv(self, yol: Path) -> Iterator[bytes]:
        """Türkçe Excel'in çift tıklayınca doğru açtığı biçim: UTF-8 imzası, noktalı virgül, ondalık virgül."""
        tampon = io.StringIO()
        yaz = csv.writer(tampon, delimiter=";", lineterminator="\r\n")
        yaz.writerow(["Zaman", "Tür", "Ad", "Tanım", "Adres", "Güç (dBm)", "Frekans (MHz)", "Kanal"])
        with closing(self._ac(yol, check_same_thread=False)) as b:
            imlec = b.execute(f"select zaman, kaynak, ad, {self._tanim(b)}, kimlik, dbm, mhz, kanal from gozlem order by zaman")
            yield b"\xef\xbb\xbf"
            while satirlar := imlec.fetchmany(2000):
                for z, kaynak, ad, tanim, kimlik, dbm, mhz, kanal in satirlar:
                    yaz.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(z)), TURLER.get(kaynak, kaynak), _duz(ad), _duz(tanim), _duz(kimlik), dbm,
                                  None if mhz is None else f"{mhz:g}".replace(".", ","), kanal])
                yield tampon.getvalue().encode()
                tampon.seek(0)
                tampon.truncate()
            yield tampon.getvalue().encode()


def _duz(m: str | None) -> str | None:
    """Cihaz adları yabancı veridir; Excel'in bunları formül sayıp çalıştırmasını engeller."""
    return "'" + m if m and m[0] in "=+-@\t\r" else m
