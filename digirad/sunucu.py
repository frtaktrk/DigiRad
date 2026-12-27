"""Yerel web sunucusu. Yalnızca bu bilgisayardaki DigiRad sayfasına veri verir."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hashlib
import json
import logging
import math
import mimetypes
import re
import sqlite3
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import SURUM
from .ag import AgIzleyici
from .izleyici import TamIzleme
from .depo import Depo
from .eslesmis import eslesmis_cihazlar
from .farkindalik import bulgular, kanal_onerisi
from .gozlem import Gozlem
from .kayit import Kayit, TaninanAglar
from .kayitlar import Kayitlar
from .nobet import Nobet
from .radyo.yonetici import BANTLAR, RadyoYonetici
from .uyku import uykuyu_engelle

gunluk = logging.getLogger(__name__)
WEB = Path(__file__).resolve().parents[1] / "web"
mimetypes.add_type("text/javascript", ".js")  # Windows kayıt defterindeki yanlış türlere karşı


def _csp(port: int) -> str:
    """Satır içi tek betik olan import map'e özetiyle izin verir."""
    sayfa = (WEB / "index.html").read_text("utf-8")
    ozetler = " ".join(
        f"'sha256-{base64.b64encode(hashlib.sha256(m.encode()).digest()).decode()}'"
        for m in re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", sayfa, re.S))
    return (f"default-src 'self'; script-src 'self' {ozetler}; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            f"connect-src 'self' ws://127.0.0.1:{port} ws://localhost:{port}; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")


class YerelKoruma:
    """Host başlığını denetler (DNS rebinding'e karşı) ve güvenlik başlıklarını ekler."""

    def __init__(self, app, port: int) -> None:
        self.app, self.hostlar, self.csp = app, {f"127.0.0.1:{port}".encode(), f"localhost:{port}".encode()}, _csp(port)

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        if dict(scope["headers"]).get(b"host") not in self.hostlar:
            if scope["type"] == "websocket":
                return await send({"type": "websocket.close", "code": 1008})
            await send({"type": "http.response.start", "status": 403, "headers": [(b"content-type", b"text/plain")]})
            return await send({"type": "http.response.body", "body": b"Forbidden"})

        async def gonder(m) -> None:
            if m["type"] == "http.response.start":
                m["headers"] = [*m["headers"], (b"content-security-policy", self.csp.encode()), (b"x-content-type-options", b"nosniff"),
                                (b"referrer-policy", b"no-referrer"), (b"cache-control", b"no-cache")]
            await send(m)

        await self.app(scope, receive, gonder)


class Merkez:
    def __init__(self, kaynaklar: list, veri: Path, eslesmis, ag, demo: bool, aralik: float, radyo_ayar: dict) -> None:
        self.kaynaklar, self.veri, self._eslesmis, self.ag, self.demo, self.aralik = kaynaklar, veri, eslesmis, ag, demo, aralik
        self.depo, self.kayit, self.kayitlar = Depo(), Kayit(veri), Kayitlar(veri)
        self.taninan = None if demo else TaninanAglar(veri / "taninan_aglar.json")
        self.durumlar = {k.ad: {"ad": k.ad, "hal": "basliyor", "mesaj": "Başlıyor"} for k in kaynaklar}
        self.durumlar["radyo"] = {"ad": "radyo", "hal": "kapali", "mesaj": "Radyo kapalı"}
        self.eslesmis: list[dict] = []
        self.istemciler: set[asyncio.Queue] = set()
        self.duraklatildi, self.donuk = False, None
        self._gorevler: list[asyncio.Task] = []
        self._ayar_yolu = veri / "ayarlar.json"
        self.elle_konum = self._konum_oku()
        self._dongu: asyncio.AbstractEventLoop | None = None
        self.izleme = TamIzleme(self._izleme_iletisi)
        self.radyo = RadyoYonetici(benzetim=demo, konum=self.konum, **radyo_ayar)
        self.nobet, self.nobet_hatasi = Nobet(veri), False
        self._nobete_uy()

    # -- konum
    def _konum_oku(self) -> tuple[float, float, float] | None:
        try:
            k = json.loads(self._ayar_yolu.read_text("utf-8"))["konum"]
            return float(k[0]), float(k[1]), float(k[2])
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            return None

    def konum(self) -> tuple[float, float, float] | None:
        return next((k.konum for k in self.kaynaklar if getattr(k, "konum", None)), None) or self.elle_konum

    def konum_yaz(self, i: dict[str, Any]) -> None:
        if i.get("enlem") is None:
            self.elle_konum = None
        else:
            d = [i.get("enlem"), i.get("boylam"), i.get("yukseklik", 0)]
            if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) for x in d) or not (
                    -90 <= d[0] <= 90 and -180 <= d[1] <= 180 and -500 <= d[2] <= 9000):
                raise ValueError("Konum geçersiz. Enlem −90…90, boylam −180…180 olmalı.")
            self.elle_konum = (float(d[0]), float(d[1]), float(d[2]))
        self._ayar_yaz(konum=self.elle_konum)

    def _ayarlar(self) -> dict[str, Any]:
        try:
            a = json.loads(self._ayar_yolu.read_text("utf-8"))
            return a if isinstance(a, dict) else {}
        except (OSError, ValueError):
            return {}

    def _ayar_yaz(self, **yeni: Any) -> None:
        self.veri.mkdir(parents=True, exist_ok=True)
        self._ayar_yolu.write_text(json.dumps({**self._ayarlar(), **yeni}), "utf-8")

    # -- tam izleme
    def izleme_ayarla(self, acik: bool) -> None:
        if self.demo:
            raise ValueError("Tam izleme demoda kullanılamaz.")
        self._ayar_yaz(tam_izleme=acik)
        self.izleme.baslat() if acik else self.izleme.durdur()

    def _izleme_iletisi(self, m: dict[str, Any]) -> None:
        """Yardımcıyı okuyan iş parçacığından çağrılır; günlüğe yalnızca sunucu döngüsü yazar."""
        baglantilar, siteler = self.ag.ileti(m, time.time())
        if self._dongu:
            self._dongu.call_soon_threadsafe(self._trafik_yaz, baglantilar, siteler)

    def _trafik_yaz(self, baglantilar: list, siteler: list) -> None:
        with contextlib.suppress(sqlite3.Error):  # tik aynı hatayı görüp bildirir
            self.nobet.trafik(baglantilar, siteler, time.time())

    # -- nöbet
    def _nobete_uy(self) -> None:
        """Radyoyu nöbetin açık veya kapalı oluşuna uydurur."""
        self.radyo.nobette = self.nobet.acik
        if self.nobet.acik:
            self.nobet.radyo_ayari(self.radyo.nobet_ayari)
        if self.radyo.simdiki["mod"] == ("kapali" if self.nobet.acik else "nobet"):
            self.radyo.istek({"mod": "kapali"})

    def _dinleyenler(self) -> dict[str, bool]:
        calisan = {k["ad"] for k in self.durumlar.values() if k["hal"] == "calisiyor"}
        s = {k: not self.duraklatildi and (k in calisan or "demo" in calisan) for k in ("wifi", "ble")}
        radyo = "radyo" in calisan and self.radyo.simdiki["mod"] == "nobet"
        return {**s, "radyo": radyo, "telefon": radyo, "tam": self.izleme.calisiyor}

    def _nobet_tik(self) -> None:
        if not self.nobet.acik:
            return
        try:
            self.nobet.tik(time.time(), self._dinleyenler())
            self.nobet.ag(self.ag.goruntu)  # tik'ten sonra: uykudan uyanınca eski dakikaya yazılmasın
            self.nobet_hatasi = False
        except sqlite3.Error:
            if not self.nobet_hatasi:
                gunluk.exception("Nöbet günlüğüne yazılamadı")
            self.nobet_hatasi = True

    # -- veri akışı
    def yayinla(self, g: Gozlem) -> None:
        if g.kaynak == "wifi" and self.taninan and self.taninan.yeni_mi(g.kimlik, time.time()):
            g.ek["yeni"] = True
        if self.depo.ekle(g, time.time()) and (self.demo or not g.ek.get("benzetim")):
            self.kayit.yaz(g)
            with contextlib.suppress(sqlite3.Error):  # tik aynı hatayı görüp bildirir
                self.nobet.duy(g)

    def _durum_yaz(self, ad: str) -> Callable[[str, str], None]:
        def f(hal: str, mesaj: str) -> None:
            self.durumlar[ad] = {"ad": ad, "hal": hal, "mesaj": mesaj}
        return f

    def dagit(self, m: dict | bytes) -> None:
        for q in self.istemciler:
            if q.full():  # yavaş istemci en eski kareyi kaybeder, sunucu beklemez
                q.get_nowait()
            q.put_nowait(m)

    def radyo_kare(self, k: dict) -> None:
        if k["tip"] == "yayinlar":
            if self.demo or not k["benzetim"]:
                with contextlib.suppress(sqlite3.Error):
                    self.nobet.radyo(k["liste"], time.time())
            return
        self.dagit(k["pcm"] if k["tip"] == "ses" else k)

    async def _kaynak(self, k) -> None:
        durum = self._durum_yaz(k.ad)
        while True:
            try:
                await k.calistir(self.yayinla, durum)
            except Exception:
                gunluk.exception("%s kaynağı durdu", k.ad)
            durum("hata", "Bu kaynak beklenmedik biçimde durdu. 10 saniye sonra yeniden denenecek.")
            await asyncio.sleep(10)

    def goruntu(self) -> dict[str, Any]:
        if self.duraklatildi and self.donuk:
            g = self.donuk
        else:
            simdi = time.time()
            cihazlar = self.depo.goruntu(simdi)
            g = {"zaman": simdi, "cihazlar": cihazlar, "olaylar": list(self.depo.olaylar)[-40:],
                 "bulgular": bulgular(cihazlar, self.ag.goruntu, simdi), "kanal": kanal_onerisi(cihazlar)}
            if self.duraklatildi:
                self.donuk = g
        k = self.konum()
        return {"tip": "durum", **g, "demo": self.demo, "duraklatildi": self.duraklatildi,
                "kayit": str(self.kayit.yol) if self.kayit.yol else None, "kaynaklar": list(self.durumlar.values()),
                "eslesmis": self.eslesmis, "ag": self.ag.goruntu, "radyo": self.radyo.simdiki,
                "nobet": {"acik": self.nobet.acik, "hata": self.nobet_hatasi}, "izleme": self.izleme.durum,
                "konum": {"enlem": k[0], "boylam": k[1], "yukseklik": k[2], "elle": k == self.elle_konum} if k else None}

    async def _yayin(self) -> None:
        n = 0
        while True:
            self._nobet_tik()
            self.dagit(self.goruntu())
            n += 1
            if self.taninan and n % 30 == 0:
                with contextlib.suppress(OSError):
                    self.taninan.kaydet()
            await asyncio.sleep(self.aralik)

    async def _eslesmis_dongu(self) -> None:
        while True:
            self.eslesmis = await self._eslesmis()
            await asyncio.sleep(30)

    def kaynaklari_baslat(self) -> None:
        self._gorevler = [asyncio.create_task(self._kaynak(k)) for k in self.kaynaklar]

    async def kaynaklari_durdur(self) -> None:
        for g in self._gorevler:
            g.cancel()
        await asyncio.gather(*self._gorevler, return_exceptions=True)
        self._gorevler = []

    async def _kayit_listesi(self) -> dict:
        return {"tip": "kayitlar", "liste": await asyncio.to_thread(self.kayitlar.liste, self.kayit.yol)}

    async def _nobet_goruntusu(self, saat: Any = 24) -> dict:
        saat = saat if saat in (1, 24, 168, 720) else 24
        return {"tip": "nobet", "saat": saat, **await asyncio.to_thread(self.nobet.oku, time.time(), saat)}

    async def komut(self, i: Any) -> dict | None:
        """İstemci iletisini uygular; varsa yalnızca o istemciye verilecek yanıtı döndürür."""
        if not isinstance(i, dict):
            return None
        try:
            match i.get("tip"):
                case "duraklat" if not self.duraklatildi:
                    self.duraklatildi, self.donuk = True, None
                    self.goruntu()
                    await self.kaynaklari_durdur()
                case "devam" if self.duraklatildi:
                    self.duraklatildi, self.donuk = False, None
                    self.kaynaklari_baslat()
                case "kayit_baslat":
                    self.kayit.baslat(time.time())
                case "kayit_durdur" if self.kayit.yol:
                    self.kayit.durdur()
                    return {"tip": "bildirim", "mesaj": "Kayıt tamamlandı. Kayıtlar ekranından açabilirsin."}
                case "kayitlar":
                    return await self._kayit_listesi()
                case "kayit_ac":
                    yol = self.kayitlar.yol(i.get("ad"), self.kayit.yol)
                    return {"tip": "kayit_ici", **await asyncio.to_thread(self.kayitlar.oku, yol)}
                case "kayit_sil":
                    self.kayitlar.yol(i.get("ad"), self.kayit.yol).unlink()
                    return await self._kayit_listesi()
                case "nobet":
                    return await self._nobet_goruntusu(i.get("saat"))
                case "nobet_baslat":
                    self.nobet.baslat(time.time())
                    self._nobete_uy()
                    uykuyu_engelle(True)
                    return await self._nobet_goruntusu(i.get("saat"))
                case "nobet_bitir":
                    self.nobet.bitir(time.time())
                    self._nobete_uy()
                    uykuyu_engelle(False)
                    return await self._nobet_goruntusu(i.get("saat"))
                case "nobet_tani":
                    self.nobet.tani(i.get("no"), i.get("deger") is True)
                    return await self._nobet_goruntusu(i.get("saat"))
                case "nobet_ogren" if self.nobet.acik:
                    self.nobet.yeniden_ogren(time.time())
                    return await self._nobet_goruntusu(i.get("saat"))
                case "nobet_sil":
                    self.nobet.sil()
                    return await self._nobet_goruntusu(i.get("saat"))
                case "gecmis" if isinstance(i.get("anahtar"), str):
                    return {"tip": "gecmis", "anahtar": i["anahtar"], "noktalar": self.depo.gecmis(i["anahtar"])}
                case "radyo":
                    self.radyo.istek(i)
                    self.depo.benzetimi_sil()
                case "tam_izleme":
                    self.izleme_ayarla(bool(i.get("acik")))
                case "site_sil":
                    self.nobet.adlari_sil()
                    if hasattr(self.ag, "adlari_unut"):
                        self.ag.adlari_unut()
                    return {"tip": "bildirim", "mesaj": "Site adları silindi."}
                case "konum":
                    self.konum_yaz(i)
        except ValueError as h:
            return {"tip": "bildirim", "mesaj": str(h)}
        except (OSError, sqlite3.Error):
            gunluk.exception("Komut uygulanamadı")
            return {"tip": "bildirim", "mesaj": "Dosya yazılamadı. DigiRad klasörünün yazılabilir olduğunu denetle."}
        return None

    @contextlib.asynccontextmanager
    async def yasam(self, _app):
        self._dongu = asyncio.get_running_loop()
        self.kaynaklari_baslat()
        if self._ayarlar().get("tam_izleme") and not self.demo:
            self.izleme.baslat()
        uykuyu_engelle(self.nobet.acik)
        arka = [asyncio.create_task(x) for x in (
            self._yayin(), self._eslesmis_dongu(), self.ag.calistir(),
            self.radyo.calistir(self.yayinla, self.radyo_kare, self._durum_yaz("radyo")))]
        try:
            yield
        finally:
            self.izleme.durdur()
            await self.kaynaklari_durdur()
            for g in arka:
                g.cancel()
            await asyncio.gather(*arka, return_exceptions=True)
            self.kayit.durdur()
            uykuyu_engelle(False)
            with contextlib.suppress(sqlite3.Error):
                self.nobet.kapat()
            if self.taninan:
                with contextlib.suppress(OSError):
                    self.taninan.kaydet()


def uygulama(kaynaklar: list, veri: Path, eslesmis: Callable[[], Awaitable[list[dict]]] = eslesmis_cihazlar, ag=None,
             demo: bool = False, port: int = 8770, aralik: float = 1.0, radyo_ayar: dict | None = None) -> FastAPI:
    m = Merkez(kaynaklar, veri, eslesmis, ag or AgIzleyici(), demo, aralik, radyo_ayar or {})
    app = FastAPI(lifespan=m.yasam, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(YerelKoruma, port=port)
    izinli = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

    @app.get("/saglik")
    async def saglik() -> dict:
        return {"uygulama": "DigiRad", "surum": SURUM, "demo": demo}

    @app.get("/kayit/{ad}.csv")
    def kayit_csv(ad: str) -> StreamingResponse:
        try:
            yol = m.kayitlar.yol(f"{ad}.sqlite", m.kayit.yol)
        except ValueError as h:
            raise HTTPException(404, str(h)) from h
        return StreamingResponse(m.kayitlar.csv(yol), media_type="text/csv; charset=utf-8",
                                 headers={"content-disposition": f'attachment; filename="{ad}.csv"'})

    @app.get("/nobet/{tur}.csv")
    def nobet_csv(tur: str) -> StreamingResponse:
        if tur not in ("olaylar", "dakikalar", "baglantilar", "siteler") or not m.nobet.yol.exists():
            raise HTTPException(404, "Nöbet günlüğü yok.")
        return StreamingResponse(m.nobet.csv(tur), media_type="text/csv; charset=utf-8",
                                 headers={"content-disposition": f'attachment; filename="nobet-{tur}.csv"'})

    @app.websocket("/ws")
    async def ws(s: WebSocket) -> None:
        if s.headers.get("origin") not in izinli:
            await s.close(1008)
            return
        await s.accept()
        q: asyncio.Queue = asyncio.Queue(40)
        q.put_nowait({"tip": "merhaba", "surum": SURUM, "bantlar": [{"bas": a, "bit": b, "ad": ad} for a, b, ad in BANTLAR]})
        q.put_nowait(m.goruntu())
        m.istemciler.add(q)

        async def gonder() -> None:
            while True:
                k = await q.get()
                await (s.send_bytes(k) if isinstance(k, bytes) else s.send_text(json.dumps(k, ensure_ascii=False)))

        gorev = asyncio.create_task(gonder())
        try:
            while True:
                metin = await s.receive_text()
                try:
                    yanit = await m.komut(json.loads(metin))
                except json.JSONDecodeError:
                    continue
                if yanit:
                    q.put_nowait(yanit) if not q.full() else None
        except (WebSocketDisconnect, KeyError, RuntimeError):
            pass
        finally:
            m.istemciler.discard(q)
            gorev.cancel()
            await asyncio.gather(gorev, return_exceptions=True)
            if not m.istemciler and (m.radyo.simdiki["mod"] == "fm" or m.nobet.acik and m.radyo.simdiki["mod"] != "nobet"):
                m.radyo.istek({"mod": "kapali"})  # izleyen kalmadı: sesi çözmeyi bırak, nöbet açıksa ona dön

    app.mount("/", StaticFiles(directory=WEB, html=True))
    return app
