"""Tam izleme: Windows'un ağ olaylarını yönetici yetkisiyle okuyan küçük yardımcı ve onu açan taraf.

Yardımcı ayrı süreçtir (--izleyici). Komut almaz, dosya yazmaz; saniyede bir özetini boruya yollar. DigiRad'ın kendisi yetkisiz kalır.
"""

from __future__ import annotations

import ctypes
import json
import logging
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Callable
from ctypes import wintypes as w
from multiprocessing.connection import Client, Connection, Listener
from struct import unpack_from
from typing import Any

import psutil

from .ag import dns_onbellegi, kapsam_bul
from .yollar import DERLENMIS, KAYNAK

gunluk = logging.getLogger(__name__)
AG = uuid.UUID("7dd42a49-5329-4832-8dfd-43d979153a88").bytes_le
DNS = uuid.UUID("1c95126e-7eea-49a9-a3fe-a378b03ddb4d").bytes_le
SUREC = uuid.UUID("22fb2cd6-0e7b-422b-a0c7-2fad1fd0e716").bytes_le
# olay no -> (protokol, ne, IPv6 mı)
OLAYLAR = {10: ("tcp", "giden", 0), 11: ("tcp", "gelen", 0), 12: ("tcp", "baglan", 0), 15: ("tcp", "kabul", 0), 42: ("udp", "giden", 0), 43: ("udp", "gelen", 0),
           26: ("tcp", "giden", 1), 27: ("tcp", "gelen", 1), 28: ("tcp", "baglan", 1), 31: ("tcp", "kabul", 1), 58: ("udp", "giden", 1), 59: ("udp", "gelen", 1)}
SESSIZ = 15.0  # yardımcı bu kadar susarsa kopmuş sayılır


def _metin(v: bytes, i: int) -> tuple[str, int]:
    """i konumundaki, çift sıfırla biten UTF-16 metin ve bitişi."""
    for j in range(i, len(v) - 1, 2):
        if v[j] == 0 and v[j + 1] == 0:
            return v[i:j].decode("utf-16-le", "replace"), j + 2
    return v[i:].decode("utf-16-le", "replace"), len(v)


def surec_coz(v: bytes, surum: int) -> tuple[int, int, str]:
    """Kernel-Process başlangıç olayı: (süreç, başlatan, dosya yolu)."""
    if surum >= 3:
        pid, ust = unpack_from("<I", v)[0], unpack_from("<I", v, 20)[0]
        sid = 48
        return pid, ust, _metin(v, sid + 8 + 4 * v[sid + 1])[0]
    return unpack_from("<I", v)[0], unpack_from("<I", v, 12)[0], _metin(v, 24 if surum else 20)[0]


def dns_coz(v: bytes, no: int, surum: int, pid: int) -> tuple[int, str, list[str]] | None:
    """(soran süreç, ad, adresler). Başarısız veya adres getirmeyen sorgularda None."""
    ad, i = _metin(v, 0)
    if unpack_from("<I", v, i + 12)[0]:
        return None
    yanit, j = _metin(v, i + 16)
    if no == 3020:
        if surum < 1:
            return None
        pid = unpack_from("<I", v, j)[0]
    ipler = [x.strip().removeprefix("::ffff:") for x in yanit.split(";")]
    ipler = [x for x in ipler if x and kapsam_bul(x) != "bilinmiyor"]
    ad = ad.lower().rstrip(".")
    return (pid, ad, ipler) if ipler and "." in ad and not ad.endswith((".arpa", ".local")) else None


class Toplayici:
    """Ham olayları saniyelik özete çevirir. isle() olay iş parçacığından, al() başka iş parçacığından çağrılır."""

    def __init__(self, surec_bul: Callable[[int], dict[str, Any] | None]) -> None:
        self._surec_bul, self._kilit = surec_bul, threading.Lock()
        self._bilinen: set[int] = set()
        self._ip: dict[bytes, str | None] = {}
        self._kabul: dict[tuple, int] = {}  # bize gelen TCP bağlantıları: (uzak ip, uzak port) -> yerel port
        self._bosalt()

    def _bosalt(self) -> None:
        self._trafik: dict[tuple, list[int]] = {}
        self._adlar: dict[tuple[int, str], set[str]] = {}
        self._surecler: dict[int, dict[str, Any]] = {}

    def al(self) -> dict[str, Any]:
        with self._kilit:
            m = {"surecler": self._surecler, "adlar": [[p, ad, sorted(ip)] for (p, ad), ip in self._adlar.items()], "trafik": [[*k, *v] for k, v in self._trafik.items()]}
            self._bosalt()
        return m

    def isle(self, saglayici: bytes, no: int, surum: int, pid: int, v: bytes) -> None:
        with self._kilit:
            if saglayici == AG:
                if o := OLAYLAR.get(no):
                    self._paket(*o, v)
            elif saglayici == DNS:
                if no in (3008, 3020) and (s := dns_coz(v, no, surum, pid)):
                    self._tani(s[0])
                    self._adlar.setdefault(s[:2], set()).update(s[2])
            elif saglayici == SUREC and no == 1:
                p, ust, yol = surec_coz(v, surum)
                u = self._surec_bul(ust)
                self._bilinen.add(p)
                self._surecler[p] = {"ad": yol.rpartition("\\")[2], "yol": dos_yolu(yol), "ust": u and u["ad"]}

    def _tani(self, pid: int) -> None:
        if pid not in self._bilinen and pid not in (0, 4):
            if len(self._bilinen) > 50_000:
                self._bilinen.clear()
            self._bilinen.add(pid)
            if k := self._surec_bul(pid):
                self._surecler[pid] = k

    def _adres(self, b: bytes) -> str | None:
        """Bu bilgisayarın içi ve çoklu yayın dışındaki adresler; ötekiler None."""
        if b not in self._ip:
            if len(self._ip) > 20_000:
                self._ip.clear()
            ip = socket.inet_ntop(socket.AF_INET6 if len(b) == 16 else socket.AF_INET, b).removeprefix("::ffff:")
            coklu = b[0] == 0xFF if len(b) == 16 else b[0] >= 224
            self._ip[b] = None if coklu or not any(b) or kapsam_bul(ip) == "bu bilgisayar" else ip
        return self._ip[b]

    def _paket(self, protokol: str, ne: str, alti: int, v: bytes) -> None:
        n = 16 if alti else 4
        pid, boy = unpack_from("<II", v)
        uzak, kaynak = v[8:8 + n], v[8 + n:8 + 2 * n]
        uport, yport = unpack_from(">HH", v, 8 + 2 * n)
        if uzak == kaynak:  # kendi adresine bağlanan yerel program
            return
        if protokol == "udp" and ne == "gelen":  # yalnızca burada gönderen taraf uzak uçtur
            uzak, uport, yport = kaynak, yport, uport
        ip = self._adres(uzak)
        if ip is None:
            return
        yon = "giden"
        if protokol == "tcp":
            if ne == "kabul":
                if len(self._kabul) > 20_000:
                    self._kabul.clear()
                self._kabul[ip, uport] = yport
            elif ne == "baglan":
                self._kabul.pop((ip, uport), None)
            if self._kabul.get((ip, uport)) == yport:
                uport, yon = yport, "gelen"
        self._tani(pid)
        t = self._trafik.setdefault((pid, protokol, ip, uport, yon), [0, 0])
        if ne in ("giden", "gelen"):
            t[ne == "gelen"] += boy


def _surucu_harfleri() -> dict[str, str]:
    sonuc, t = {}, ctypes.create_unicode_buffer(1024)
    for h in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        if ctypes.windll.kernel32.QueryDosDeviceW(f"{h}:", t, 1024):
            sonuc[t.value] = f"{h}:"
    return sonuc


_harfler: dict[str, str] = {}


def dos_yolu(yol: str) -> str:
    r"""\Device\HarddiskVolume3\a.exe -> C:\a.exe"""
    if yol.startswith("\\Device\\"):
        if not _harfler:
            _harfler.update(_surucu_harfleri())
        for aygit, harf in _harfler.items():
            if yol.startswith(aygit + "\\"):
                return harf + yol[len(aygit):]
    return yol


def surec_bul(pid: int) -> dict[str, Any] | None:
    try:
        p = psutil.Process(pid)
        ad, yol, ust = p.name(), None, None
        try:
            yol = p.exe() or None
            u = p.parent()
            ust = u.name() if u else None
        except (psutil.Error, OSError):
            pass
        return {"ad": ad, "yol": yol, "ust": ust}
    except (psutil.Error, OSError):
        return None


# -- yardımcı süreç
def yardimci(boru: str) -> int:
    from . import etw

    t = Toplayici(surec_bul)
    with Client(boru, family="AF_PIPE") as b:
        try:
            o = etw.Oturum(t.isle)
            o.baslat()
        except OSError as h:
            b.send_bytes(json.dumps({"hata": f"{h.strerror} ({h.winerror})"}).encode())
            return 1
        try:
            threading.Thread(target=o.calistir, daemon=True).start()
            onbellek: list[dict[str, str]] = []
            threading.Thread(target=lambda: onbellek.append(dns_onbellegi()), daemon=True).start()  # izleme başlamadan sorulmuş adlar
            n = 0
            while True:
                m = {**t.al(), "kayip": o.kayip() if n % 10 == 0 else None, "olay_hatasi": repr(o.hata) if o.hata else None}
                o.hata = None
                if onbellek:
                    m["onbellek"] = onbellek.pop()
                b.send_bytes(json.dumps(m).encode())  # trafik yokken de yollanır; boru kapanmışsa hata verir ve yardımcı kapanır
                n += 1
                time.sleep(1)
        except OSError:
            return 0
        finally:
            o.durdur()


# -- DigiRad tarafı
class _Calistir(ctypes.Structure):  # SHELLEXECUTEINFOW
    _fields_ = [("cbSize", w.DWORD), ("fMask", w.ULONG), ("hwnd", w.HWND), ("lpVerb", w.LPCWSTR), ("lpFile", w.LPCWSTR), ("lpParameters", w.LPCWSTR), ("lpDirectory", w.LPCWSTR),
                ("nShow", ctypes.c_int), ("hInstApp", w.HINSTANCE), ("lpIDList", ctypes.c_void_p), ("lpClass", w.LPCWSTR), ("hkeyClass", w.HKEY), ("dwHotKey", w.DWORD),
                ("hIcon", w.HANDLE), ("hProcess", w.HANDLE)]


class IzinVerilmedi(Exception):
    pass


def yetkili_ac(boru: str) -> int:
    """Yardımcıyı Windows'un izin penceresiyle açar, süreç numarasını döndürür. Pencere yanıtlanana kadar bekler."""
    parametre = ["--izleyici", boru] if DERLENMIS else ["-m", "digirad", "--izleyici", boru]
    c = _Calistir(cbSize=ctypes.sizeof(_Calistir), fMask=0x40 | 0x100, lpVerb="runas", lpFile=sys.executable, lpParameters=subprocess.list2cmdline(parametre),
                  lpDirectory=str(KAYNAK if not DERLENMIS else os.path.dirname(sys.executable)), nShow=0)
    k = ctypes.WinDLL("kernel32")
    k.GetProcessId.argtypes, k.CloseHandle.argtypes = [w.HANDLE], [w.HANDLE]
    if not ctypes.WinDLL("shell32", use_last_error=True).ShellExecuteExW(ctypes.byref(c)):
        h = ctypes.get_last_error()
        raise IzinVerilmedi if h == 1223 else ctypes.WinError(h)
    pid = k.GetProcessId(c.hProcess)
    k.CloseHandle(c.hProcess)
    return pid


def _istemci_pid(b: Connection) -> int:
    pid, k = w.ULONG(), ctypes.WinDLL("kernel32")
    k.GetNamedPipeClientProcessId.argtypes = [w.HANDLE, ctypes.POINTER(w.ULONG)]
    return pid.value if k.GetNamedPipeClientProcessId(b.fileno(), pid) else 0


def _bizden_mi(pid: int, acilan: int) -> bool:
    """Tek dosyalık exe ve sanal ortamdaki python asıl işi bir alt süreçte yapar."""
    if not pid or not acilan:
        return False
    if pid == acilan:
        return True
    try:
        return psutil.Process(pid).ppid() == acilan
    except psutil.Error:
        return False


class TamIzleme:
    """ileti(m) ve hal değişimleri okuyan iş parçacığından gelir."""

    def __init__(self, ileti: Callable[[dict[str, Any]], None], ac: Callable[[str], int] = yetkili_ac) -> None:
        self._ileti, self._ac = ileti, ac
        self._is: threading.Thread | None = None
        self._istenen = False
        self.durum: dict[str, Any] = {"hal": "kapali", "mesaj": "", "kayip": 0}

    @property
    def calisiyor(self) -> bool:
        return self.durum["hal"] == "calisiyor"

    def baslat(self) -> None:
        if self._is and self._is.is_alive():
            if self._istenen:
                return
            self._is.join(3)  # az önce kapatıldı, bitmesini bekle
        self._istenen = True
        self._yaz("izin", "Windows'un izin penceresini onayla.")
        self._is = threading.Thread(target=self._calistir, daemon=True)
        self._is.start()

    def durdur(self) -> None:
        self._istenen = False
        if not self._is or not self._is.is_alive():
            self._yaz("kapali", "")

    def _yaz(self, hal: str, mesaj: str) -> None:
        self.durum = {"hal": hal, "mesaj": mesaj, "kayip": self.durum["kayip"] if hal == "calisiyor" else 0}

    def _calistir(self) -> None:
        try:
            self._oturum()
        except IzinVerilmedi:
            self._yaz("kapali", "Windows izni verilmedi. Tam izleme kapalı, bağlantılar iki saniyede bir okunmayı sürdürüyor.")
        except (EOFError, OSError, ValueError, TypeError):
            if self._istenen:
                gunluk.warning("Tam izleme durdu", exc_info=True)
                self._yaz("hata", "Tam izleme durdu. Yeniden açabilirsin; bağlantılar iki saniyede bir okunmayı sürdürüyor.")
        finally:
            if not self._istenen:
                self._yaz("kapali", "")

    def _oturum(self) -> None:
        boru = rf"\\.\pipe\digirad-{secrets.token_hex(16)}"
        with Listener(boru, family="AF_PIPE") as d:
            acilan = self._ac(boru)
            bitti = threading.Event()

            def bekci() -> None:  # yardımcı hiç bağlanmazsa kabul sonsuza kadar beklemesin
                if not bitti.wait(45):
                    try:
                        Client(boru, family="AF_PIPE").close()
                    except OSError:
                        pass

            threading.Thread(target=bekci, daemon=True).start()
            b = d.accept()
            bitti.set()
        if not _bizden_mi(_istemci_pid(b), acilan):
            b.close()
            raise OSError("Yardımcı bağlanmadı")
        son = time.monotonic()
        with b:
            while self._istenen:
                if not b.poll(.5):
                    if time.monotonic() - son > SESSIZ:
                        raise OSError("Yardımcı yanıt vermiyor")
                    continue
                son = time.monotonic()
                m = json.loads(b.recv_bytes(32_000_000))
                if m.get("hata"):
                    raise OSError(m["hata"])
                if m.get("olay_hatasi"):
                    gunluk.warning("Bir ağ olayı çözülemedi: %s", m["olay_hatasi"])
                if m.get("kayip") is not None:
                    self.durum = {**self.durum, "kayip": m["kayip"]}
                if not self.calisiyor:
                    self._yaz("calisiyor", "")
                self._ileti(m)
