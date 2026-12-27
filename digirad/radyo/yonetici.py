"""Alıcıyı bir kipte çalıştırır. RTL-SDR aynı anda tek iş yapabildiği için kipler birbirini dışlar."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import math
import subprocess
import time
from collections.abc import Callable
from typing import Any

import numpy as np

from ..gozlem import Durum, Gozlem, Yayinla
from ..hesap import yer_konumu
from . import adsb, dsp, rtl433
from . import nobet as nobet_taramasi
from .cihaz import Benzetim, CihazYok, RadyoHatasi, RtlTcp, RtlUsb

gunluk = logging.getLogger(__name__)

KIPLER = ("kapali", "spektrum", "tarama", "ucak", "fm", "sensor")
EN_AZ_MHZ, EN_COK_MHZ, EN_GENIS_TARAMA = 24.0, 1766.0, 400.0
BANTLAR = [
    (87.5, 108, "FM radyo"), (108, 118, "Havacılık seyrüsefer"), (118, 137, "Havacılık konuşma"),
    (144, 146, "Amatör telsiz 2 m"), (156, 162.05, "Denizcilik"), (174, 230, "TV / DAB"),
    (433.05, 434.79, "433 MHz sensör ve kumandalar"), (430, 440, "Amatör telsiz 70 cm"), (446, 446.2, "PMR el telsizi"),
    (470, 694, "Karasal TV"), (703, 733, "Telefondan baz istasyonuna, 700 MHz"), (758, 788, "4G / 5G baz istasyonu, 700 MHz"),
    (791, 821, "4G baz istasyonu"), (832, 862, "Telefondan baz istasyonuna, 800 MHz"), (863, 870, "868 MHz sensör ve akıllı ev"),
    (880, 915, "Telefondan baz istasyonuna, 900 MHz"), (925, 960, "GSM / 3G / 4G baz istasyonu"), (1089, 1091, "Uçaklar (ADS-B)"), (1559, 1610, "Uydu konumlama (GNSS)"),
    (1710, 1766, "Telefondan baz istasyonuna, 1800 MHz"),
]


def bant_adi(mhz: float) -> str | None:
    return next((ad for a, b, ad in BANTLAR if a <= mhz <= b), None)


def _sayi(deger: Any, ad: str, alt: float, ust: float) -> float:
    if isinstance(deger, bool) or not isinstance(deger, (int, float)) or not math.isfinite(deger) or not alt <= deger <= ust:
        raise ValueError(f"{ad} {alt:g}–{ust:g} MHz arasında olmalı.")
    return float(deger)


def istek_dogrula(i: dict[str, Any]) -> dict[str, Any]:
    kip = i.get("mod")
    if kip not in KIPLER:
        raise ValueError("Bilinmeyen radyo kipi.")
    s: dict[str, Any] = {"mod": kip}
    if kip == "spektrum":
        s["mhz"] = _sayi(i.get("mhz"), "Frekans", EN_AZ_MHZ, EN_COK_MHZ)
    elif kip == "fm":
        s["mhz"] = _sayi(i.get("mhz"), "FM frekansı", 87.5, 108)
    elif kip == "tarama":
        s["bas"] = _sayi(i.get("bas"), "Başlangıç", EN_AZ_MHZ, EN_COK_MHZ)
        s["bit"] = _sayi(i.get("bit"), "Bitiş", EN_AZ_MHZ, EN_COK_MHZ)
        if not 1 <= s["bit"] - s["bas"] <= EN_GENIS_TARAMA:
            raise ValueError(f"Tarama genişliği 1–{EN_GENIS_TARAMA:g} MHz olmalı.")
    if i.get("kazanc") is not None:
        k = i["kazanc"]
        if isinstance(k, bool) or not isinstance(k, (int, float)) or not 0 <= k <= 50:
            raise ValueError("Kazanç 0–50 dB arasında olmalı.")
        s["kazanc"] = float(k)
    if i.get("benzetim") is True and kip != "kapali":
        s["benzetim"] = True
    return s


class _Spektrum:
    HIZ = 2_048_000

    def __init__(self, i, y) -> None:
        self._mhz = i["mhz"]

    def kur(self, c) -> None:
        c.ayarla(round(self._mhz * 1e6), self.HIZ)
        c.oku(16384)

    def adim(self, c) -> list[dict]:
        db = dsp.spektrum(c.oku(self.HIZ // 10), 1024)
        yari = self.HIZ / 2e6
        bas, bit = self._mhz - yari, self._mhz + yari
        return [_kare(db, bas, bit)]


def _kare(db: np.ndarray, bas: float, bit: float, tamam: bool = True) -> dict:
    t = dsp.tepeler(db, bas, bit) if tamam else []
    for x in t:
        x["bant"] = bant_adi(x["mhz"])
    return {"tip": "spektrum", "bas": bas, "bit": bit, "db": [round(float(v), 1) for v in db], "tepeler": t, "tamam": tamam}


class _Tarama:
    """Dar pencereleri yan yana ölçüp geniş bir spektrum oluşturur."""

    HIZ, KULLAN = 2_048_000, 0.75

    def __init__(self, i, y) -> None:
        self._bas, self._bit = i["bas"], i["bit"]
        self._adim = self.HIZ * self.KULLAN / 1e6
        self._n = math.ceil((self._bit - self._bas) / self._adim)
        self._db, self._k = np.full(1024, np.nan), 0

    def kur(self, c) -> None:
        pass

    def adim(self, c) -> list[dict]:
        orta = self._bas + (self._k + .5) * self._adim
        c.ayarla(round(orta * 1e6), self.HIZ)
        c.oku(16384)  # ayar değişince ilk örnekler geçersizdir
        db = dsp.spektrum(c.oku(65536), 512)
        f = orta + (np.arange(512) - 256) * self.HIZ / 512 / 1e6
        ic = np.abs(f - orta) <= self._adim / 2
        yer = np.floor((f[ic] - self._bas) / (self._bit - self._bas) * 1024).astype(int)
        uygun = (yer >= 0) & (yer < 1024)
        yeni = np.full(1024, -np.inf)
        np.maximum.at(yeni, yer[uygun], db[ic][uygun])
        dolu = np.isfinite(yeni)
        self._db[dolu] = yeni[dolu]
        self._k += 1
        tamam = self._k >= self._n
        if tamam:
            self._k = 0
        bilinen = np.flatnonzero(~np.isnan(self._db))
        if not tamam and self._k % 4:
            return []
        dolgu = np.interp(np.arange(1024), bilinen, self._db[bilinen])
        if bilinen[-1] < 1000 and not tamam:
            dolgu[bilinen[-1] + 1 :] = self._db[bilinen].min()
        return [_kare(dolgu, self._bas, self._bit, tamam)]


class _Ucak:
    def __init__(self, i, y) -> None:
        self._y, self._takip, self._artik = y, adsb.UcakTakip(), np.zeros(0, np.complex64)
        self._paket = 0

    def kur(self, c) -> None:
        c.ayarla(1_090_000_000, adsb.HIZ)
        c.oku(16384)

    def adim(self, c) -> list[dict]:
        iq = np.concatenate([self._artik, c.oku(adsb.HIZ // 4)])
        self._artik = iq[-adsb.ORTUSME:]
        simdi, degisen = time.time(), {}
        for paket, guc in adsb.paketleri_bul(iq):
            u = self._takip.isle(paket, simdi)
            if u.kesin:
                degisen[u.icao] = (u, guc)
            self._paket += 1
        for u, guc in degisen.values():
            self._y.gozlem(self._gozlem(u, guc, simdi, c.benzetim))
        return [{"tip": "ucak_ozet", "ucak": sum(u.kesin for u in self._takip.ucaklar.values()), "paket": self._paket}]

    def _gozlem(self, u: adsb.Ucak, guc: float, simdi: float, benzetim: bool) -> Gozlem:
        ek = {"tur": "Uçak", "goreli_db": round(guc, 1), "irtifa_m": None if u.irtifa_ft is None else round(u.irtifa_ft * .3048),
              "hiz_kmsa": None if u.hiz_kt is None else round(u.hiz_kt * 1.852), "rota": None if u.rota is None else round(u.rota),
              "enlem": u.enlem, "boylam": u.boylam, "benzetim": benzetim}
        ben, az = self._y.konum(), None
        yuk = mesafe = None
        if ben and u.enlem is not None and u.irtifa_ft is not None:
            az, yuk, mesafe = yer_konumu(ben, (u.enlem, u.boylam, u.irtifa_ft * .3048))
        return Gozlem(kaynak="ucak", kimlik=u.icao, zaman=simdi, ad=u.cagri, mhz=1090, bant="1090",
                      azimut=az, yukseklik=yuk, mesafe_m=mesafe, ek={k: v for k, v in ek.items() if v is not None})


class _Fm:
    def __init__(self, i, y) -> None:
        self._mhz, self._cozucu, self._sayac = i["mhz"], dsp.FmCozucu(), 0

    def kur(self, c) -> None:
        c.ayarla(round(self._mhz * 1e6), dsp.FM_HIZI)
        c.oku(16384)

    def adim(self, c) -> list[dict]:
        iq = c.oku(dsp.FM_HIZI // 10)
        pcm = (np.clip(self._cozucu.coz(iq) * .8, -1, 1) * 32767).astype("<i2").tobytes()
        self._sayac += 1
        kareler: list[dict] = [{"tip": "ses", "pcm": pcm}]
        if self._sayac % 2:
            yari = dsp.FM_HIZI / 2e6
            kareler.append(_kare(dsp.spektrum(iq, 512), self._mhz - yari, self._mhz + yari))
        return kareler


class _Nobet(nobet_taramasi.NobetTaramasi):
    def __init__(self, i, y) -> None:
        super().__init__(*y.nobet_araligi, bant_adi)


ISLER = {"nobet": _Nobet, "spektrum": _Spektrum, "tarama": _Tarama, "ucak": _Ucak, "fm": _Fm}
ACIKLAMA = {"nobet": "Radyo nöbeti", "spektrum": "Spektrum", "tarama": "Bant taraması", "ucak": "Uçak dinleme", "fm": "FM radyo", "sensor": "Sensör dinleme"}


class RadyoYonetici:
    YENIDEN_DENEME = 30.0

    def __init__(self, benzetim: bool = False, tcp: str | None = None, ppm: int = 0,
                 konum: Callable[[], tuple[float, float, float] | None] = lambda: None) -> None:
        self.benzetim, self._tcp, self._ppm, self.konum = benzetim, tcp, ppm, konum
        self.simdiki: dict[str, Any] = {"mod": "kapali"}
        self._degisti = asyncio.Event()
        self.nobette = False  # açıkken alıcı boş kaldığında nöbet taraması yapar
        self.nobet_araligi = (EN_AZ_MHZ, EN_COK_MHZ)
        self._gozlemler: list[Gozlem] = []
        self.gozlem = self._gozlemler.append  # iş parçacığından yalnızca bu listeye yazılır

    def istek(self, i: dict[str, Any]) -> None:
        self.simdiki = istek_dogrula(i)
        if self.nobette and self.simdiki["mod"] == "kapali":
            self.simdiki = {"mod": "nobet"}
        self._degisti.set()

    @property
    def nobet_ayari(self) -> str:
        return f"{nobet_taramasi.KAZANC_DB:g}/{self._ppm}"

    def _cihaz(self, i: dict[str, Any]):
        if self.benzetim or i.get("benzetim"):
            return Benzetim(merkez=(self.konum() or (39.93, 32.85))[:2])
        if self._tcp:
            adres, _, port = self._tcp.partition(":")
            return RtlTcp(adres, int(port or 1234))
        return RtlUsb(ppm=self._ppm)

    async def calistir(self, yayinla: Yayinla, kare: Callable[[dict], None], durum: Durum) -> None:
        while True:
            self._degisti.clear()
            i = self.simdiki
            if i["mod"] == "kapali":
                durum("kapali", "Radyo kapalı")
                await self._degisti.wait()
                continue
            try:
                await (self._sensor(i, yayinla, durum) if i["mod"] == "sensor" else self._is(i, yayinla, kare, durum))
            except (CihazYok, RadyoHatasi) as h:
                bekleme = " Nöbet alıcıyı aramayı sürdürüyor." if i["mod"] == "nobet" else ""
                durum("yok" if isinstance(h, CihazYok) else "hata", str(h) + bekleme)
            except Exception:
                gunluk.exception("Radyo kipi durdu")
                durum("hata", "Radyo kipi beklenmedik biçimde durdu. Yeniden başlatmayı dene.")
            else:
                continue
            with contextlib.suppress(asyncio.TimeoutError):  # nöbet, takılan veya geri gelen alıcıyı kendisi bulur
                await asyncio.wait_for(self._degisti.wait(), self.YENIDEN_DENEME if i["mod"] == "nobet" else None)

    async def _is(self, i, yayinla, kare, durum) -> None:
        c, isi = self._cihaz(i), ISLER[i["mod"]](i, self)
        adim = None
        try:
            await asyncio.to_thread(c.ac)
            # Uçak darbeleri çok kısadır, otomatik kazanç onlara yetişemez: seçilmemişse en yükseği kullan
            c.kazanc(i.get("kazanc", {"ucak": 50.0, "nobet": nobet_taramasi.KAZANC_DB}.get(i["mod"])))
            await asyncio.to_thread(isi.kur, c)
            if i["mod"] not in ("tarama", "nobet"):  # taramalar her adımda frekans değiştirir, ötekiler kesintisiz akış ister
                c.akis()
            durum("calisiyor", ACIKLAMA[i["mod"]] + (" (benzetim, gerçek sinyal değil)" if c.benzetim else f", {c.ad}"))
            while not self._degisti.is_set():
                adim = asyncio.ensure_future(asyncio.to_thread(isi.adim, c))
                for k in await asyncio.shield(adim):
                    if not self._degisti.is_set():
                        kare({**k, "benzetim": c.benzetim, "mod": i["mod"]})
                hazir, self._gozlemler[:] = self._gozlemler[:], []
                for g in hazir:
                    yayinla(g)
        finally:
            if adim and not adim.done():  # okuma sürerken cihazı kapatma
                await asyncio.wait([adim], timeout=3)
            c.kapat()

    async def _sensor(self, i, yayinla, durum) -> None:
        if self.benzetim or i.get("benzetim"):
            durum("calisiyor", "Sensör dinleme (benzetim, gerçek sinyal değil)")
            n = 0
            while not self._degisti.is_set():
                for no, model, taban in ((17, "Demo-Hava", 8.5), (42, "Demo-Oda", 21.0)):
                    g = rtl433.satir_coz(f'{{"model":"{model}","id":{no},"temperature_C":{taban + math.sin(n / 9):.1f},"humidity":45}}', time.time())
                    g.ek["benzetim"] = True
                    yayinla(g)
                n += 1
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(self._degisti.wait(), 2)
            return
        program = rtl433.program_bul()
        if not program:
            raise CihazYok("rtl_433 programı bulunamadı. rtl_433.exe dosyasını DigiRad'ın araclar klasörüne koy.")
        s = await asyncio.create_subprocess_exec(
            *rtl433.komut(program), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        durum("calisiyor", "433 MHz sensörler dinleniyor")
        bekle = asyncio.ensure_future(self._degisti.wait())
        try:
            while True:
                satir = asyncio.ensure_future(s.stdout.readline())
                await asyncio.wait({satir, bekle}, return_when=asyncio.FIRST_COMPLETED)
                if bekle.done():
                    satir.cancel()
                    return
                if not satir.result():
                    raise RadyoHatasi("rtl_433 durdu. Alıcının takılı olduğunu ve başka programca kullanılmadığını denetle.")
                if g := rtl433.satir_coz(satir.result().decode("utf-8", "replace"), time.time()):
                    yayinla(g)
        finally:
            bekle.cancel()
            if s.returncode is None:
                s.terminate()
                await s.wait()
