"""Nöbet: duyulan yayınların 24 saat süren, dakikalık günlüğü ve ondan çıkan olaylar.

Hiçbir yayın kendiliğinden güvenli sayılmaz; "tanıyorum" işaretini yalnızca kullanıcı koyar.
Dinlenmeyen süreler ayrıca bilinir, böylece sessizlik ile dinlememe birbirine karışmaz.
"""

from __future__ import annotations

import csv
import io
import logging
import math
import sqlite3
import time
from collections import deque
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .aciklama import tanimla
from .gozlem import Gozlem
from .kayitlar import _duz

gunluk = logging.getLogger(__name__)
GUN = 86400.0
OGRENME = GUN
SAKLAMA = 90 * GUN
BOSLUK = 90.0  # iki tik arası bundan uzunsa bilgisayar uyumuş veya donmuştur
DILIM, EN_COK_CIHAZ, EN_COK_OLAY = 288, 150, 400  # cihaz sınırı tür başınadır
KAYIP_EN_AZ, ARALIK_UST = 900.0, 7200.0
OLGUN = 60  # kaybolma ve güçlenme için gereken duyulma dakikası
ARTIS = 12.0
TAKIP_DAKIKA = 30
# Yeni yayının olay sayılması için duyulması gereken dakika; sokaktan geçenler günlüğü doldurmasın
YENI_ESIK = {"wifi": 3, "ble": 5}
YAKIN_DBM = -55
DEGISKEN = ("komsu", "port", "baglanti")  # programlar kapanır, Windows komşu tablosunu boşaltır: kaybolmaları olay değildir
RADYO_KESIN_DB = 20.0
# Tek tek değil topluca izlenen bantlar: burada vericiler frekans paylaşır ve değiştirir
TOPLU = [(703, 733, "telefon", "Telefon yayını, 700 MHz"), (832, 862, "telefon", "Telefon yayını, 800 MHz"),
         (880, 915, "telefon", "Telefon yayını, 900 MHz"), (1710, 1766, "telefon", "Telefon yayını, 1800 MHz"),
         (1088, 1092, "radyo", "Uçak yayınları (ADS-B)")]
# Geniş ve dalgalı altyapı yayınları sabit bloklarda izlenir, yoksa her turda başka parçalara bölünüp "yeni" görünürler
BLOKLAR = [(470, 694, 8, "Karasal TV"), (758, 788, 1, "Baz istasyonu"), (791, 821, 1, "Baz istasyonu"), (925, 960, 1, "Baz istasyonu")]
BUL_AGI = "Apple Bul ağı cihazı"  # adresi sabit türden görünür ama dakikalar içinde değişir
KRISTAL = 28.8  # RTL-SDR saatinin katlarında alıcının kendi ürettiği çizgiler görülür
TURLER = {"wifi": "WiFi", "ble": "Bluetooth", "radyo": "Radyo", "telefon": "Telefon bandı", "port": "Açık port", "komsu": "Yerel ağ", "baglanti": "İnternet bağlantısı"}
IMZA_ADLARI = {"gecerli": "geçerli", "yok": "imzasız", "bozuk": "bozuk", "guvenilmez": "güvenilmiyor", "okunamadi": "okunamadı"}
OLAY_ADLARI = {"yeni": "İlk kez duyuldu", "kayboldu": "Kayboldu", "dondu": "Geri geldi", "guclendi": "Güçlendi", "takip": "Takip etiketi"}

SEMA = """
create table if not exists ayar(ad text primary key, deger text);
create table if not exists bilinen(no integer primary key, kaynak text, kimlik text, ad text, tanim text, mhz real, genislik real, grup integer,
  ilk real, son real, dakika integer, guc_dakika integer, ort real, en_guclu real, aralik real, ogrenildi integer, bildirildi integer, tanidik integer, kayip integer,
  unique(kaynak, kimlik));
create table if not exists dakika(zaman integer, no integer, okuma integer, ort real, en_guclu real, adet integer,
  giden integer not null default 0, gelen integer not null default 0, primary key(zaman, no)) without rowid;
create table if not exists olay(id integer primary key, zaman real, tur text, no integer, kaynak text, kimlik text, ad text, metin text, mhz real, guc real);
create index if not exists olay_zaman on olay(zaman);
create table if not exists hedef(no integer, ip text, port integer, protokol text, yon text, ad text, hizmet text, ilk real, son real, dakika integer, giden integer, gelen integer, ulke text,
  primary key(no, ip, port, protokol, yon)) without rowid;
create table if not exists site(program text, ad text, ilk real, son real, adet integer, primary key(program, ad)) without rowid;
create table if not exists program(program text primary key, yol text, aciklama text, imza text, imzalayan text, ust text, isaret text);
create table if not exists dinleme(id integer primary key, kaynak text, bas real, bit real);
"""
GELEN = " (dışarıdan bağlanılan)"
ALANLAR = ("no", "kaynak", "kimlik", "ad", "tanim", "mhz", "genislik", "grup", "ilk", "son", "dakika", "guc_dakika", "ort", "en_guclu", "aralik",
           "ogrenildi", "bildirildi", "tanidik", "kayip")


@dataclass
class _Yayin:
    no: int
    kaynak: str
    kimlik: str
    ad: str | None
    tanim: str | None
    mhz: float | None
    genislik: float | None
    grup: int
    ilk: float
    son: float
    dakika: int = 0
    guc_dakika: int = 0
    ort: float | None = None
    en_guclu: float | None = None
    aralik: float = 0.0  # olağan sessizlik süresi
    ogrenildi: int = 0
    bildirildi: int = 0
    tanidik: int = 0
    kayip: int = 0
    # Yalnızca bellekte
    takip: bool = False
    anlik: bool = False
    guclu: bool = False
    son_gucler: deque = field(default_factory=lambda: deque(maxlen=5))
    son_dakikalar: deque = field(default_factory=lambda: deque(maxlen=TAKIP_DAKIKA))
    takip_olayi: float = 0.0


class Nobet:
    def __init__(self, klasor: Path) -> None:
        self.yol = klasor / "nobet.sqlite"
        self._b: sqlite3.Connection | None = None
        self._sifirla()
        if self.yol.exists():
            try:
                self._ac()
                if self._ayar_al("acik") != "1":
                    self.kapat()
            except sqlite3.Error:  # bozuk günlük programın açılmasını engellemesin
                gunluk.exception("Nöbet günlüğü açılamadı")

    def _sifirla(self) -> None:
        self._y: dict[tuple[str, str], _Yayin] = {}
        self._dk: dict[int, dict[str, Any]] = {}  # süren dakika: yayın no -> okumalar
        self._kapsam: dict[str, tuple[int, float]] = {}  # kaynak -> (aralık satırı, başlangıç)
        self._ogrenme: dict[str, float] = {}
        self._adaylar: list[list[float]] = []
        self._ag: dict[str, Any] = {}
        self._program: dict[str, tuple] = {}
        self._son_tik, self._dk_no, self._son_temizlik = 0.0, 0, 0.0

    @property
    def acik(self) -> bool:
        return self._b is not None

    # -- açma ve kapama
    def _ac(self) -> None:
        self.yol.parent.mkdir(parents=True, exist_ok=True)
        # Kuran ve kullanan iş parçacığı ayrı olabilir (pencereli exe); aynı anda yalnızca sunucu döngüsü kullanır
        b = sqlite3.connect(self.yol, check_same_thread=False)
        try:
            b.execute("pragma journal_mode=wal")
            b.execute("pragma synchronous=normal")
            self._tasi(b)
            b.executescript(SEMA)
            self._sifirla()
            for s in b.execute(f"select {', '.join(ALANLAR)} from bilinen"):
                y = _Yayin(**dict(zip(ALANLAR, s)))
                self._y[y.kaynak, y.kimlik] = y
            self._ogrenme = {a[8:]: float(d) for a, d in b.execute("select ad, deger from ayar where ad like 'ogrenme:%'")}
        except sqlite3.Error:
            b.close()
            raise
        self._b = b

    @staticmethod
    def _tasi(b: sqlite3.Connection) -> None:
        """Eski sürümün günlüğünü yeni sütunlara taşır."""
        alan = {t: {x[1] for x in b.execute(f"pragma table_info({t})")} for t in ("hedef", "dakika")}
        if alan["hedef"] and "protokol" not in alan["hedef"]:
            b.execute("begin")
            b.execute("alter table hedef rename to hedef_eski")
            b.execute(SEMA[SEMA.index("create table if not exists hedef"):].split(";")[0])
            b.execute("insert into hedef select no, ip, port, 'tcp', 'giden', ad, hizmet, ilk, son, dakika, 0, 0, null from hedef_eski")
            b.execute("drop table hedef_eski")
            b.commit()
        if alan["dakika"] and "giden" not in alan["dakika"]:
            b.execute("alter table dakika add column giden integer not null default 0")
            b.execute("alter table dakika add column gelen integer not null default 0")

    def _ayar_al(self, ad: str) -> str | None:
        s = self._b.execute("select deger from ayar where ad = ?", (ad,)).fetchone()
        return s[0] if s else None

    def _ayar_yaz(self, ad: str, deger: Any) -> None:
        self._b.execute("insert or replace into ayar values(?, ?)", (ad, str(deger)))

    def baslat(self, simdi: float) -> None:
        if self._b:
            return
        self._ac()
        self._ayar_yaz("acik", 1)
        self._ayar_yaz("baslangic", simdi)
        self._b.commit()

    def bitir(self, simdi: float) -> None:
        if self._b:
            self._dakikayi_kapat(simdi)
            self._ayar_yaz("acik", 0)
            self.kapat()

    def kapat(self) -> None:
        """Dosyayı kapatır. Nöbet "bitir" denmediyse program yeniden açılınca sürer."""
        if self._b:
            if self._son_tik:
                self._dakikayi_kapat(self._son_tik, ag=False)
            self._b.commit()
            self._b.close()
        self._b = None
        self._sifirla()

    def sil(self) -> None:
        if self._b:
            raise ValueError("Günlüğü silmek için önce nöbeti bitir.")
        for ek in ("", "-wal", "-shm"):
            Path(f"{self.yol}{ek}").unlink(missing_ok=True)

    def yeniden_ogren(self, simdi: float) -> None:
        for k in list(self._ogrenme):
            self._ogrenme[k] = simdi + OGRENME
            self._ayar_yaz(f"ogrenme:{k}", simdi + OGRENME)

    def tani(self, no: Any, deger: bool) -> None:
        y = next((y for y in self._y.values() if y.no == no), None)
        if not self._b or y is None:
            raise ValueError("Bu yayın bulunamadı. Nöbet açık olmalı.")
        y.tanidik = int(deger)
        self._b.execute("update bilinen set tanidik = ? where no = ?", (y.tanidik, no))
        self._b.commit()

    def radyo_ayari(self, anahtar: str) -> None:
        """Kazanç veya frekans düzeltmesi değişince eski güçlerle karşılaştırma yapılamaz."""
        if self._b and self._ayar_al("radyo") != anahtar:
            for y in self._y.values():
                if y.kaynak in ("radyo", "telefon"):
                    y.ort, y.guc_dakika, y.guclu = None, 0, False
                    y.son_gucler.clear()
            self._ayar_yaz("radyo", anahtar)

    # -- veri girişi
    def _bul(self, kaynak: str, kimlik: str, zaman: float, *, ad=None, tanim=None, mhz=None, genislik=None, grup=False) -> _Yayin:
        y = self._y.get((kaynak, kimlik))
        if y is None:
            ogrenildi = zaman < self._ogrenme.get(kaynak, zaman + 1)
            no = self._b.execute(
                "insert into bilinen(kaynak, kimlik, grup, ilk, son, dakika, guc_dakika, aralik, ogrenildi, bildirildi, tanidik, kayip) values(?,?,?,?,?,0,0,0,?,0,0,0)",
                (kaynak, kimlik, int(grup), zaman, zaman, int(ogrenildi))).lastrowid
            y = self._y[kaynak, kimlik] = _Yayin(no, kaynak, kimlik, ad, tanim, mhz, genislik, int(grup), zaman, zaman, ogrenildi=int(ogrenildi))
        y.ad, y.tanim, y.mhz = ad or y.ad, tanim or y.tanim, y.mhz if y.mhz is not None and kaynak == "radyo" else mhz
        return y

    def _oku(self, y: _Yayin, guc: float | None, uye: str | None = None) -> None:
        d = self._dk.setdefault(y.no, {"y": y, "n": 0, "guc": [], "uyeler": set()})
        d["n"] += 1
        if guc is not None:
            d["guc"].append(guc)
        if uye:
            d["uyeler"].add(uye)

    def duy(self, g: Gozlem) -> None:
        """WiFi veya Bluetooth gözlemi."""
        if not self._b or g.kaynak not in ("wifi", "ble"):
            return
        zaman = self._son_tik or g.zaman
        uretici, takip = g.ek.get("uretici"), bool(g.ek.get("takip"))
        bul_agi = g.ek.get("tur") == BUL_AGI
        if g.kaynak == "ble" and (g.ek.get("rastgele_adres") or bul_agi):
            kim = "Apple Bul ağı" if bul_agi else uretici or "Üreticisi bilinmeyen"
            y = self._bul("ble", f"degisen{'-takip' if takip else ''}:{kim}", zaman, grup=True, mhz=g.mhz,
                          ad=f"{'Olası takip etiketleri' if takip else 'Adresini değiştiren cihazlar'} ({kim})")
        else:
            y = self._bul(g.kaynak, g.kimlik, zaman, ad=g.ad, tanim=g.ek.get("tur") or uretici or g.ek.get("guvenlik"), mhz=g.mhz)
        y.takip = y.takip or takip
        self._oku(y, g.dbm, g.kimlik if y.grup else None)

    def radyo(self, yayinlar: list[dict[str, Any]], simdi: float) -> None:
        """Bir tarama geçişinde bulunan radyo yayınları. Güç, gürültüden farktır (dB)."""
        if not self._b:
            return
        toplu: dict[int, list[float]] = {}
        for r in sorted(yayinlar, key=lambda r: -r["genislik"]):
            i = next((i for i, (a, b, *_) in enumerate(TOPLU) if a <= r["mhz"] <= b), None)
            if i is not None:
                toplu.setdefault(i, []).append(r["fark"])
                continue
            blok = next((b for b in BLOKLAR if b[0] <= r["mhz"] <= b[1]), None)
            if blok and blok[2] > 1 and r["genislik"] < 1:
                # Dar yayın ancak daha önce geniş TV yayını duyulmuş kanalda onun parçası sayılır; boş kanaldaki telsiz mikrofon olabilir
                f = blok[0] + int((r["mhz"] - blok[0]) // blok[2]) * blok[2]
                if ("radyo", f"{f}-{f + blok[2]}") not in self._y:
                    blok = None
            if blok:
                a, b, en, ad = blok
                alt, ust = max(a, r["mhz"] - r["genislik"] / 2), min(b, r["mhz"] + r["genislik"] / 2)
                for n in range(int((alt - a) // en), int(math.ceil((ust - a) / en)) or 1):
                    f = a + n * en
                    self._oku(self._bul("radyo", f"{f}-{f + en}", simdi, ad=f"{ad}, {f}–{f + en} MHz", tanim=r["bant"], mhz=f + en / 2, genislik=en, grup=True), r["fark"])
                continue
            y = self._radyo_esle(r)
            if y is None:
                if not self._aday_dogrula(r, simdi):
                    continue
                parazit = abs(r["mhz"] / KRISTAL - round(r["mhz"] / KRISTAL)) * KRISTAL < .012 and r["genislik"] < .03
                y = self._bul("radyo", f"{r['mhz']:.3f}", simdi, mhz=r["mhz"], tanim="Alıcının kendi paraziti olabilir" if parazit else r["bant"] or "Tanımlı bantların dışında")
                y.genislik = r["genislik"]
                y.anlik = r["anlik"]
            self._oku(y, r["fark"])
        for i, farklar in toplu.items():
            a, b, kaynak, ad = TOPLU[i]
            self._oku(self._bul(kaynak, f"{a}-{b}", simdi, ad=ad, tanim=f"{a}–{b} MHz", mhz=(a + b) / 2, genislik=b - a, grup=True), max(farklar))

    def _radyo_esle(self, r: dict[str, Any]) -> _Yayin | None:
        yakin = [(abs(y.mhz - r["mhz"]), y) for y in self._y.values()
                 if y.kaynak == "radyo" and not y.grup and abs(y.mhz - r["mhz"]) <= .02 + ((y.genislik or 0) + r["genislik"]) / 4]
        return min(yakin, key=lambda x: x[0])[1] if yakin else None

    def _aday_dogrula(self, r: dict[str, Any], simdi: float) -> bool:
        """Gürültü sıçramaları günlüğe girmesin: zayıf yayın ikinci kez de duyulmalı."""
        if r["fark"] >= RADYO_KESIN_DB:
            return True
        self._adaylar = [a for a in self._adaylar if simdi - a[1] < GUN][-3000:]
        for a in self._adaylar:
            if abs(a[0] - r["mhz"]) <= .02 + r["genislik"] / 2:
                self._adaylar.remove(a)
                return True
        self._adaylar.append([r["mhz"], simdi])
        return False

    def ag(self, goruntu: dict[str, Any]) -> None:
        """Bağlantı bekleyen programlar ve yerel cihazlar dakika sonunda, kısa ömürlü bağlantılar hemen işlenir."""
        if not self._b or goruntu is self._ag:
            return
        self._ag = goruntu
        if not self._son_tik:
            return
        self._programlari_yaz(goruntu.get("programlar", {}))
        for b in goruntu.get("baglantilar", ()):
            if b.get("protokol", "tcp") == "tcp" and not b.get("kisa"):  # ötekiler trafik() ile gelir
                self._baglanti(b)

    def trafik(self, baglantilar: list[dict[str, Any]], siteler: list[tuple[str, str]], simdi: float) -> None:
        """Tam izlemenin bir saniyelik özeti: UDP ve kısa bağlantılar dahil, bayt sayılarıyla."""
        if not self._b or not self._son_tik:
            return
        for b in baglantilar:
            self._baglanti(b, b["giden"], b["gelen"])
        self._b.executemany("insert into site values(?,?,?,?,1) on conflict(program, ad) do update set son = excluded.son, adet = adet + 1", [(p, ad, simdi, simdi) for p, ad in siteler])

    def _programlari_yaz(self, programlar: dict[str, dict[str, Any]]) -> None:
        for ad, k in programlar.items():
            d = (k["yol"], k["aciklama"], k["imza"], k["imzalayan"], k["ust"], ", ".join(k["isaretler"]))
            if k["imza"] != "bekliyor" and self._program.get(ad) != d:
                self._program[ad] = d
                self._b.execute("insert or replace into program values(?,?,?,?,?,?,?)", (ad, *d))

    def adlari_sil(self) -> None:
        """Gezilen sitelerin adlarını günlükten kalıcı olarak siler; adresler ve süreler kalır."""
        for d in self._dk.values():
            for h in d.get("hedefler", {}).values():
                h["ad"] = None
        if not self.yol.exists():
            return
        b = self._b or sqlite3.connect(self.yol)
        try:
            b.commit()
            b.execute("pragma secure_delete=on")
            self._tasi(b)
            b.executescript(SEMA)
            b.execute("delete from site")
            b.execute("update hedef set ad = null")
            b.commit()
            b.execute("pragma wal_checkpoint(truncate)")
        finally:
            if b is not self._b:
                b.close()

    def _baglanti(self, b: dict[str, Any], giden: int = 0, gelen: int = 0) -> None:
        if b["kapsam"] == "internet":
            # Büyük şirketlerin adresleri sürekli değişir; şirket biliniyorsa tek satırda toplanır, adresler hedef tablosunda durur
            kim = b["isletmeci"] or b["ip"]
            yon = b.get("yon", "giden")
            program = b["program"] + (GELEN if yon == "gelen" else "")
            y = self._bul("baglanti", f"{program}|{kim}", self._son_tik, ad=f"{program}: {kim}")
            self._oku(y, None)
            d = self._dk[y.no]
            h = d.setdefault("hedefler", {}).setdefault((b["ip"], b["port"], b.get("protokol", "tcp"), yon), {"ad": None, "giden": 0, "gelen": 0})
            h.update(ad=b["ad"] or h["ad"], hizmet=b["hizmet"], ulke=b.get("ulke"), giden=h["giden"] + giden, gelen=h["gelen"] + gelen)
            d["uyeler"].add(b["ip"])

    def _agi_isle(self, zaman: float) -> None:
        for d in self._ag.get("dinleyenler", ()):
            port = str(d["port"]) if d["port"] < 49152 else "değişken port"  # Windows yüksek portları her açılışta yeniden dağıtır
            self._oku(self._bul("port", f"{d['program']}:{port}", zaman, ad=d["program"], tanim=f"Bağlantı bekliyor: {port}"), None)
        for k in self._ag.get("komsular", ()):
            self._oku(self._bul("komsu", k["mac"], zaman, ad=k["ip"], tanim="Yerel ağdaki cihaz" + (", rastgele adres" if k.get("rastgele_adres") else "")), None)

    # -- zaman
    def tik(self, simdi: float, haller: dict[str, bool]) -> None:
        """Saniyede bir çağrılır. haller: hangi kaynak şu an gerçekten dinliyor."""
        if not self._b:
            return
        if self._son_tik and not -5 <= simdi - self._son_tik <= BOSLUK:  # uyku veya saat değişimi
            self._dakikayi_kapat(self._son_tik, ag=False)
            self._kapsam.clear()
            self._dk_no = 0
        self._son_tik = simdi
        onceki = set(self._kapsam)
        for k, dinliyor in {**haller, "port": True, "komsu": True, "baglanti": True}.items():
            if dinliyor and k not in self._kapsam:
                no = self._b.execute("insert into dinleme(kaynak, bas, bit) values(?, ?, ?)", (k, simdi, simdi)).lastrowid
                self._kapsam[k] = (no, simdi)
                if k not in self._ogrenme:
                    self._ogrenme[k] = simdi + OGRENME
                    self._ayar_yaz(f"ogrenme:{k}", self._ogrenme[k])
                    if k == "tam":  # ilk kez açılan tam izleme, eskiden görülemeyen programları da görür; bunlar yeni sayılmasın
                        self._ogrenme["baglanti"] = simdi + OGRENME
                        self._ayar_yaz("ogrenme:baglanti", simdi + OGRENME)
            elif not dinliyor and k in self._kapsam:
                self._b.execute("update dinleme set bit = ? where id = ?", (simdi, self._kapsam.pop(k)[0]))
        if set(self._kapsam) != onceki:
            self._b.commit()  # dinlemenin başlayıp bittiği an hemen diske yazılsın
        dk = int(simdi // 60)
        if self._dk_no and dk != self._dk_no:
            self._dakikayi_kapat(simdi)
        self._dk_no = dk

    def _olay(self, tur: str, y: _Yayin, zaman: float, metin: str, guc: float | None = None) -> None:
        if not y.tanidik:
            self._b.execute("insert into olay(zaman, tur, no, kaynak, kimlik, ad, metin, mhz, guc) values(?,?,?,?,?,?,?,?,?)",
                            (zaman, tur, y.no, y.kaynak, y.kimlik, y.ad, metin, y.mhz, guc))

    def _sessizlik(self, y: _Yayin, simdi: float) -> float:
        """Kaynak gerçekten dinlerken geçen sessiz süre."""
        k = self._kapsam.get(y.kaynak)
        return max(0.0, simdi - max(y.son, k[1])) if k else 0.0

    def _dakikayi_kapat(self, simdi: float, ag: bool = True) -> None:
        if not self._b:
            return
        dk = (self._dk_no or int(simdi // 60)) * 60
        if ag:  # uykudan sonra okunan ağ tablosu uykudan önceki dakikaya yazılmasın
            self._agi_isle(dk)
        for d in self._dk.values():
            self._dakika_isle(d, dk, simdi)
        self._dk = {}
        for y in self._y.values():
            if not y.kayip and not y.grup and y.dakika >= OLGUN and self._sessizlik(y, simdi) > max(KAYIP_EN_AZ, 3 * y.aralik):
                y.kayip = 1
                self._b.execute("update bilinen set kayip = 1 where no = ?", (y.no,))
                if y.kaynak not in DEGISKEN:
                    self._olay("kayboldu", y, y.son, "Düzenli duyuluyordu, artık duyulmuyor.")
        self._b.executemany("update dinleme set bit = ? where id = ?", [(simdi, no) for no, _ in self._kapsam.values()])
        if abs(simdi - self._son_temizlik) > GUN / 4:
            self._temizle(simdi)
        self._b.commit()

    def _dakika_isle(self, d: dict[str, Any], dk: float, simdi: float) -> None:
        y: _Yayin = d["y"]
        gucler = d["guc"]
        ort = sum(gucler) / len(gucler) if gucler else None
        tepe = max(gucler) if gucler else None
        self._b.execute("insert or replace into dakika values(?,?,?,?,?,?,?,?)", (int(dk), y.no, d["n"], ort, tepe, len(d["uyeler"]) or 1,
                                                                                *(sum(h[k] for h in d.get("hedefler", {}).values()) for k in ("giden", "gelen"))))
        self._b.executemany(
            "insert into hedef values(?,?,?,?,?,?,?,?,?,1,?,?,?) on conflict(no, ip, port, protokol, yon) do update set ad = coalesce(excluded.ad, ad), hizmet = excluded.hizmet, "
            "son = excluded.son, dakika = dakika + 1, giden = giden + excluded.giden, gelen = gelen + excluded.gelen, ulke = excluded.ulke",
            [(y.no, *a, h["ad"], h["hizmet"], dk, dk, h["giden"], h["gelen"], h["ulke"]) for a, h in d.get("hedefler", {}).items()])
        if y.kayip:
            y.kayip = 0
            if y.kaynak not in DEGISKEN:
                self._olay("dondu", y, dk, "Bir süredir duyulmuyordu, yeniden duyuldu.", tepe)
        elif y.dakika:
            y.aralik = min(ARALIK_UST, max(y.aralik * .995, self._sessizlik(y, dk)))
        y.son = max(dk, y.ilk)
        y.dakika += 1
        y.son_dakikalar.append(dk)
        if tepe is not None:
            y.en_guclu = tepe if y.en_guclu is None else max(y.en_guclu, tepe)
            self._guc_isle(y, ort, dk)
        self._yeni_mi(y, tepe, dk)
        if y.takip and len(y.son_dakikalar) == TAKIP_DAKIKA and dk - y.son_dakikalar[0] <= TAKIP_DAKIKA * 90 and dk - y.takip_olayi > GUN:
            y.takip_olayi = dk
            self._olay("takip", y, dk, "Olası takip etiketi yaklaşık yarım saattir yakında. Senin veya bir yakınının olabilir.", tepe)
        self._b.execute(
            "update bilinen set ad=?, tanim=?, mhz=?, genislik=?, son=?, dakika=?, guc_dakika=?, ort=?, en_guclu=?, aralik=?, bildirildi=?, kayip=0 where no=?",
            (y.ad, y.tanim, y.mhz, y.genislik, y.son, y.dakika, y.guc_dakika, y.ort, y.en_guclu, y.aralik, y.bildirildi, y.no))

    def _guc_isle(self, y: _Yayin, ort: float, dk: float) -> None:
        y.son_gucler.append(ort)
        if y.ort is not None and y.guc_dakika >= OLGUN and not y.grup and len(y.son_gucler) == 5:
            if not y.guclu and min(y.son_gucler) >= y.ort + ARTIS:
                y.guclu = True
                self._olay("guclendi", y, dk, f"Olağan gücünün {round(ort - y.ort)} dB üstünde. Yaklaşmış veya gücü artmış olabilir.", ort)
            elif y.guclu and max(y.son_gucler) < y.ort + ARTIS / 2:
                y.guclu = False
        y.guc_dakika += 1
        y.ort = ort if y.ort is None else y.ort + (ort - y.ort) * max(1 / y.guc_dakika, .01)

    def _yeni_mi(self, y: _Yayin, tepe: float | None, dk: float) -> None:
        if y.bildirildi or y.ogrenildi:
            return
        yakin = y.kaynak in YENI_ESIK and tepe is not None and tepe >= YAKIN_DBM
        if y.dakika < YENI_ESIK.get(y.kaynak, 1) and not yakin:
            return
        y.bildirildi = 1
        if y.kaynak == "baglanti":  # programlar sürekli yeni adreslere gider; olay olan, programın kendisinin yeni olmasıdır
            program = y.kimlik.rpartition("|")[0] + "|"
            if any(x is not y and x.kaynak == "baglanti" and x.kimlik.startswith(program) and (x.ogrenildi or x.bildirildi) for x in self._y.values()):
                return
        if y.kaynak == "radyo" and (y.tanim or "").startswith("Alıcının"):
            return
        metin = {"radyo": "Bu frekansta daha önce yayın duyulmamıştı." + (" Kısa süreli bir yayın." if y.anlik else ""), "port": "Bu program ilk kez dışarıdan bağlantı bekliyor.", "baglanti": "Bu program ilk kez internete bağlandı.",
                 "komsu": "Yerel ağında ilk kez görülen cihaz.", "telefon": "Bu telefon bandında ilk kez yayın duyuldu."}.get(y.kaynak, "Bu yayın daha önce duyulmamıştı.")
        if y.kaynak == "baglanti":
            program = y.kimlik.rpartition("|")[0]
            if program.endswith(GELEN):
                program, metin = program.removesuffix(GELEN), "İnternetten bu programa ilk kez bağlanıldı."
            if isaret := self._program.get(program, (None,) * 6)[5]:
                metin += f" {isaret}."
        self._olay("yeni", y, y.ilk, metin, tepe)

    def _temizle(self, simdi: float) -> None:
        self._son_temizlik = simdi
        self._b.execute("delete from dakika where zaman < ?", (simdi - SAKLAMA,))
        self._b.execute("delete from dinleme where bit < ?", (simdi - SAKLAMA,))
        self._b.execute("delete from hedef where son < ?", (simdi - SAKLAMA,))
        self._b.execute("delete from site where son < ?", (simdi - SAKLAMA,))
        for k, y in list(self._y.items()):  # yalnızca gelip geçmiş, işaretlenmemiş yayınlar unutulur
            if y.dakika < 5 and not y.tanidik and simdi - y.son > 30 * GUN:
                del self._y[k]
                self._b.execute("delete from bilinen where no = ?", (y.no,))
                self._b.execute("delete from dakika where no = ?", (y.no,))
                self._b.execute("delete from hedef where no = ?", (y.no,))

    # -- okuma (ayrı bağlantıyla, başka iş parçacığından çağrılabilir)
    def _salt_okunur(self) -> sqlite3.Connection:
        return sqlite3.connect(self.yol.resolve().as_uri() + "?mode=ro", uri=True, check_same_thread=False)

    def ozet(self) -> dict[str, Any]:
        return {"acik": self.acik}

    def oku(self, simdi: float, saat: float) -> dict[str, Any]:
        bas, dilim = simdi - saat * 3600, saat * 3600 / DILIM
        s: dict[str, Any] = {"acik": self.acik, "bas": bas, "bit": simdi, "dilim": dilim, "ogrenme": {}, "baslangic": None, "dinleme": {}, "cihazlar": [],
                             "olaylar": [], "gizlenen": 0, "boyut": 0, "var": self.yol.exists()}
        if not s["var"]:
            return s
        with closing(self._salt_okunur()) as b:
            for ad, deger in b.execute("select ad, deger from ayar"):
                if ad == "baslangic":
                    s["baslangic"] = float(deger)
                elif ad.startswith("ogrenme:"):
                    s["ogrenme"][ad[8:]] = float(deger)
            for kaynak, a, c in b.execute("select kaynak, bas, bit from dinleme where bit >= ? order by bas", (bas,)):
                s["dinleme"].setdefault(kaynak, []).append([max(a, bas), c])
            noktalar: dict[int, list] = {}
            bayt = {no: x for no, *x in b.execute("select no, sum(giden), sum(gelen) from dakika where zaman >= ? group by no having sum(giden) + sum(gelen) > 0", (bas,))} if "giden" in {
                x[1] for x in b.execute("pragma table_info(dakika)")} else {}
            tablolar = {x[0] for x in b.execute("select name from sqlite_master where type = 'table'")}
            programlar = {x[0]: dict(zip(("yol", "aciklama", "imza", "imzalayan", "ust", "isaret"), x[1:])) for x in b.execute("select * from program")} if "program" in tablolar else {}
            s["site_sayisi"] = b.execute("select count(*) from site").fetchone()[0] if "site" in tablolar else 0
            # Kısa bir yayın uzun dilimde kaybolmasın diye dilimin en güçlüsü gösterilir
            for no, d, guc, adet in b.execute(
                    "select no, cast((zaman - ?) / ? as integer) d, max(en_guclu), max(adet) from dakika where zaman >= ? group by no, d order by d", (bas, dilim, bas)):
                noktalar.setdefault(no, []).append([d, None if guc is None else round(guc, 1), adet])
            alan = [a for a in ALANLAR if a not in ("guc_dakika", "aralik", "bildirildi")]
            hepsi = [dict(zip(alan, x)) for x in b.execute(f"select {', '.join(alan)} from bilinen")]
            hepsi = sorted((c for c in hepsi if c["no"] in noktalar), key=lambda c: (c["tanidik"], -len(noktalar[c["no"]]), -(c["en_guclu"] or -200)))
            sayac: dict[str, int] = {}
            for c in hepsi:
                sira = sayac[c["kaynak"]] = sayac.get(c["kaynak"], 0) + 1
                if sira <= EN_COK_CIHAZ:
                    s["cihazlar"].append({**c, "noktalar": noktalar[c["no"]]})
            s["gizlenen"] = len(hepsi) - len(s["cihazlar"])
            for c in s["cihazlar"]:
                if c["kaynak"] == "baglanti":
                    if "program" not in tablolar:  # eski sürümün, nöbeti kapalı günlüğü
                        c["hedefler"], c["tanim"], c["program"], c["trafik"] = [], c["tanim"], None, None
                        continue
                    c["hedefler"] = [dict(zip(("ip", "port", "protokol", "ad", "ulke"), x)) for x in b.execute(
                        "select ip, port, protokol, ad, ulke from hedef where no = ? order by son desc, giden + gelen desc, dakika desc limit 3", (c["no"],))]
                    # Açıklama okurken üretilir; site adları silinince ondan çıkan açıklama da kalmasın
                    c["tanim"] = ", ".join(dict.fromkeys(tanimla(h["ad"], h["port"], h["protokol"])[0] for h in c["hedefler"])) or None
                    c["program"] = programlar.get(c["kimlik"].rpartition("|")[0].removesuffix(GELEN))
                    c["trafik"] = bayt.get(c["no"])
            alan = ("id", "zaman", "tur", "no", "kaynak", "kimlik", "ad", "metin", "mhz", "guc")
            s["olaylar"] = [dict(zip(alan, x)) for x in b.execute(
                f"select {', '.join(alan)} from olay where zaman >= ? order by zaman desc, id desc limit {EN_COK_OLAY}", (bas,))]
        s["boyut"] = self.yol.stat().st_size
        return s

    def csv(self, tur: str) -> Iterator[bytes]:
        def zaman(z: float) -> str:
            return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(z))

        def ondalik(v: float | None) -> str | None:
            return None if v is None else f"{v:.6g}".replace(".", ",")

        def birim(kaynak: str) -> str:
            return {"wifi": "dBm", "ble": "dBm", "radyo": "dB (gürültüden fark)", "telefon": "dB (gürültüden fark)"}.get(kaynak, "")

        if tur == "olaylar":
            baslik = ["Zaman", "Olay", "Tür", "Ad", "Adres veya frekans", "Açıklama", "Frekans (MHz)", "Güç", "Birim"]
            sorgu = "select zaman, tur, kaynak, ad, kimlik, metin, mhz, guc from olay order by zaman"

            def satir(x) -> list:
                z, t, k, ad, kimlik, metin, mhz, guc = x
                return [zaman(z), OLAY_ADLARI.get(t, t), TURLER.get(k, k), _duz(ad), _duz(kimlik), metin, ondalik(mhz), ondalik(guc), birim(k)]
        elif tur == "dakikalar":
            baslik = ["Zaman", "Tür", "Ad", "Tanım", "Adres veya frekans", "Frekans (MHz)", "Ortalama güç", "En yüksek güç", "Birim", "Okuma", "Farklı adres", "Tanıdık"]
            sorgu = ("select d.zaman, kaynak, ad, tanim, kimlik, mhz, d.ort, d.en_guclu, d.okuma, d.adet, tanidik from dakika d join bilinen b on b.no = d.no order by d.zaman, d.no")

            def satir(x) -> list:
                z, k, ad, tanim, kimlik, mhz, ort, guc, okuma, adet, tanidik = x
                return [zaman(z), TURLER.get(k, k), _duz(ad), _duz(tanim), _duz(kimlik), ondalik(mhz), ondalik(ort), ondalik(guc), birim(k), okuma, adet, "evet" if tanidik else "hayır"]
        elif tur == "baglantilar":
            baslik = ["Program", "Şirket veya ağ", "Ağın ülkesi", "Site adı", "IP adresi", "Port", "Protokol", "Yön", "Tanım", "Tanımın dayanağı", "İlk", "Son", "Bağlı olduğu dakika",
                      "Giden bayt", "Gelen bayt", "Dosya", "İmza", "İmzalayan", "Başlatan program"]
            sorgu = ("select kimlik, ulke, h.ad, ip, port, protokol, yon, h.ilk, h.son, h.dakika, giden, gelen, yol, imza, imzalayan, ust from hedef h join bilinen b on b.no = h.no "
                     f"left join program p on p.program = replace(substr(kimlik, 1, length(kimlik) - instr_son(kimlik)), '{GELEN}', '') order by h.ilk, kimlik, ip")

            def satir(x) -> list:
                kimlik, ulke, ad, ip, port, protokol, yon, ilk, son, dakika, giden, gelen, yol, imza, imzalayan, ust = x
                program, _, kim = kimlik.rpartition("|")
                return [_duz(program.removesuffix(GELEN)), None if kim == ip else _duz(kim), ulke, _duz(ad), ip, port, protokol.upper(), yon, *tanimla(ad, port, protokol), zaman(ilk), zaman(son), dakika,
                        giden, gelen, _duz(yol), IMZA_ADLARI.get(imza), _duz(imzalayan), _duz(ust)]
        elif tur == "siteler":
            baslik = ["Program", "Site adı", "Tanım", "İlk", "Son", "Kaç kez soruldu"]
            sorgu = "select program, ad, ilk, son, adet from site order by ilk, program, ad"

            def satir(x) -> list:
                program, ad, ilk, son, adet = x
                return [_duz(program), _duz(ad), (t[0] if (t := tanimla(ad, 0))[1] == "site adından" else None), zaman(ilk), zaman(son), adet]
        else:
            raise ValueError("Bu dosya yok.")
        tampon = io.StringIO()
        yaz = csv.writer(tampon, delimiter=";", lineterminator="\r\n")
        yaz.writerow(baslik)
        yield b"\xef\xbb\xbf"
        with closing(self._salt_okunur()) as b:
            b.create_function("instr_son", 1, lambda k: len(k) - k.rfind("|"), deterministic=True)
            imlec = b.execute(sorgu)
            while satirlar := imlec.fetchmany(2000):
                yaz.writerows(satir(x) for x in satirlar)
                yield tampon.getvalue().encode()
                tampon.seek(0)
                tampon.truncate()
            yield tampon.getvalue().encode()
