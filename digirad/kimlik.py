"""Bağlanan programın kimliği: dosya yolu, açıklaması, dijital imzası, onu başlatan program ve svchost'un arkasındaki hizmetler.

İşaretler (imzasız, geçici klasör) suç kanıtı değildir; bakılacak yeri gösterir.
"""

from __future__ import annotations

import ctypes
import json
import logging
import os
import subprocess
import tempfile
import time
from ctypes import wintypes as w
from pathlib import Path
from typing import Any

import psutil

gunluk = logging.getLogger(__name__)
PENCERESIZ = getattr(subprocess, "CREATE_NO_WINDOW", 0)
IMZA = {"Valid": "gecerli", "NotSigned": "yok", "HashMismatch": "bozuk", "NotTrusted": "guvenilmez"}
_KOMUT = (
    "$ErrorActionPreference='SilentlyContinue'; [Console]::OutputEncoding=[Text.Encoding]::UTF8; "
    "$g=(New-Object IO.StreamReader([Console]::OpenStandardInput(),[Text.Encoding]::UTF8)).ReadToEnd() | ConvertFrom-Json; "
    "$c=foreach($y in $g.yollar){ $s=Get-AuthenticodeSignature -LiteralPath $y; $d=Get-Item -LiteralPath $y -Force; "
    "[pscustomobject]@{yol=$y; durum=[string]$s.Status; kim=$(if($s.SignerCertificate){$s.SignerCertificate.GetNameInfo('SimpleName',$false)}); aciklama=$d.VersionInfo.FileDescription} }; "
    "ConvertTo-Json -Compress -InputObject @($c)")


def imzalari_oku(yollar: list[str]) -> dict[str, dict[str, Any]]:
    """Yollar komut metnine değil standart girişe yazılır; dosya adındaki işaretler komut olarak çalışamaz."""
    c = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _KOMUT], input=json.dumps({"yollar": yollar}).encode(),
                       capture_output=True, timeout=60, creationflags=PENCERESIZ).stdout.decode("utf-8", "replace")
    return {k["yol"]: {"imza": IMZA.get(k["durum"], "okunamadi"), "imzalayan": k["kim"] or None, "aciklama": (k["aciklama"] or "").strip() or None}
            for k in json.loads(c or "[]") if k.get("yol")}


class _Durum(ctypes.Structure):  # ENUM_SERVICE_STATUS_PROCESSW
    _fields_ = [("ad", w.LPWSTR), ("gorunen", w.LPWSTR), *((a, w.DWORD) for a in ("tur", "hal", "kabul", "cikis", "ozel", "nokta", "bekle", "pid", "bayrak"))]


def hizmetler() -> dict[int, list[str]]:
    """Çalışan Windows hizmetleri: süreç numarası -> görünen adlar. Yönetici yetkisi gerekmez."""
    a = ctypes.WinDLL("advapi32", use_last_error=True)
    a.OpenSCManagerW.restype, a.OpenSCManagerW.argtypes = w.HANDLE, [w.LPCWSTR, w.LPCWSTR, w.DWORD]
    a.EnumServicesStatusExW.argtypes = [w.HANDLE, ctypes.c_int, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.POINTER(w.DWORD), ctypes.POINTER(w.DWORD), w.LPCWSTR]
    a.CloseServiceHandle.argtypes = [w.HANDLE]
    s = a.OpenSCManagerW(None, None, 4)  # SC_MANAGER_ENUMERATE_SERVICE
    if not s:
        return {}
    try:
        gerek, sayi, surdur, sonuc = w.DWORD(), w.DWORD(), w.DWORD(), {}
        a.EnumServicesStatusExW(s, 0, 0x30, 1, None, 0, gerek, sayi, surdur, None)
        surdur.value = 0
        tampon = ctypes.create_string_buffer(gerek.value + 8192)
        if a.EnumServicesStatusExW(s, 0, 0x30, 1, tampon, len(tampon), gerek, sayi, surdur, None):
            for d in (_Durum * sayi.value).from_buffer(tampon):
                sonuc.setdefault(d.pid, []).append(d.gorunen or d.ad)
        return sonuc
    finally:
        a.CloseServiceHandle(s)


def program_adi(ad: str, hizmet: list[str]) -> str:
    if ad.lower() != "svchost.exe":
        return ad
    if not hizmet:
        return "svchost.exe (hizmeti bilinmiyor)"
    h = sorted(hizmet)
    return f"svchost.exe ({', '.join(h[:2])}{f' ve {len(h) - 2} hizmet daha' if len(h) > 2 else ''})"


def gecici_mi(yol: str) -> bool:
    y = os.path.normcase(yol)
    return any(y.startswith(os.path.normcase(str(k)) + os.sep) for k in {tempfile.gettempdir(), Path(os.environ.get("SystemRoot", "C:/Windows")) / "Temp"})


class Kimlikler:
    """Yalnızca ağ iş parçacığından kullanılır."""

    def __init__(self) -> None:
        self._surec: dict[int, tuple[float, dict[str, Any]]] = {}  # pid -> (başlangıç, kimlik)
        self._dosya: dict[tuple, dict[str, Any]] = {}  # (yol, boyut, değişme) -> imza bilgisi
        self._hizmet: dict[int, list[str]] = {}
        self._hizmet_zamani = 0.0
        self._son_deneme = -1e9

    def surec(self, pid: int | None) -> dict[str, Any]:
        """{program, yol, ust}; süreç okunamıyorsa program None."""
        if not pid or pid == 4:
            return {"program": "Windows sistemi", "yol": None, "ust": None}
        try:
            p = psutil.Process(pid)
            bas = p.create_time()
            if (e := self._surec.get(pid)) and e[0] == bas:
                return e[1]
            ad, yol, ust = p.name(), None, None
            try:
                yol = p.exe() or None
            except (psutil.Error, OSError):
                pass
            try:
                u = p.parent()
                ust = u.name() if u else None
            except psutil.Error:
                pass
        except psutil.Error:
            return {"program": None, "yol": None, "ust": None}
        k = {"program": self.adlandir(pid, ad), "yol": yol, "ust": ust}
        if not k["program"].endswith("bilinmiyor)"):
            self._surec[pid] = (bas, k)
        if len(self._surec) > 2000:
            self._surec = {x: e for x, e in self._surec.items() if psutil.pid_exists(x)}
        return k

    def adlandir(self, pid: int, ad: str) -> str:
        if ad.lower() == "svchost.exe" and pid not in self._hizmet and time.monotonic() - self._hizmet_zamani > 1:
            self._hizmet, self._hizmet_zamani = hizmetler(), time.monotonic()
        return program_adi(ad, self._hizmet.get(pid, []))

    @staticmethod
    def _anahtar(yol: str) -> tuple | None:
        try:
            s = os.stat(yol)
        except OSError:
            return None
        return yol, s.st_size, s.st_mtime_ns

    def dosya(self, yol: str | None) -> dict[str, Any]:
        """İmza ve açıklama; henüz okunmadıysa imza "bekliyor"."""
        bos = {"imza": "okunamadi", "imzalayan": None, "aciklama": None, "gecici": False}
        if not yol:
            return bos
        a = self._anahtar(yol)
        return {**bos, "gecici": gecici_mi(yol), **(self._dosya.get(a, {"imza": "bekliyor"}) if a else {})}

    def tazele(self, yollar: set[str]) -> None:
        """Yeni dosyaların imzasını okur (yavaş, en çok 10 saniyede bir)."""
        eksik = {a[0]: a for y in yollar if (a := self._anahtar(y)) and a not in self._dosya}
        if not eksik or time.monotonic() - self._son_deneme < 10:
            return
        self._son_deneme = time.monotonic()
        try:
            sonuc = imzalari_oku(sorted(eksik)[:40])
        except (OSError, ValueError, subprocess.SubprocessError):
            gunluk.warning("Program imzaları okunamadı", exc_info=True)
            sonuc = {}
        for y in sorted(eksik)[:40]:
            self._dosya[eksik[y]] = sonuc.get(y, {"imza": "okunamadi", "imzalayan": None, "aciklama": None})


def isaretler(k: dict[str, Any]) -> list[str]:
    i = {"yok": "İmzasız", "bozuk": "İmzası bozuk, dosya değiştirilmiş olabilir", "guvenilmez": "İmzasına güvenilmiyor"}.get(k.get("imza"))
    return [x for x in (i, "Geçici klasörden çalışıyor" if k.get("gecici") else None) if x]
