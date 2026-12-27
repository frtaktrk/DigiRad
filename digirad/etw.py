"""Windows'un ağ olaylarını (ETW) canlı dinler. Yönetici yetkisi ister. Yalnızca adres, bayt sayısı ve sorulan ad görülür, içerik görülmez."""

from __future__ import annotations

import ctypes
import uuid
from collections.abc import Callable
from ctypes import wintypes as w
from struct import Struct

SUREC = "22fb2cd6-0e7b-422b-a0c7-2fad1fd0e716"
KERNEL_AG, DNS = "7dd42a49-5329-4832-8dfd-43d979153a88", "1c95126e-7eea-49a9-a3fe-a378b03ddb4d"
OTURUM = "DigiRad ag izleme"
_BASLIK = Struct("<HHHHIIq16sHBBBBHQ")  # EVENT_HEADER'ın ilk 56 baytı
_GERCEK_ZAMAN, _OLAY_KAYDI, _DURDUR = 0x100, 0x10000000, 1


class _Ozellik(ctypes.Structure):  # EVENT_TRACE_PROPERTIES
    _fields_ = [("BufferSize", w.ULONG), ("ProviderId", w.ULONG), ("HistoricalContext", ctypes.c_uint64), ("TimeStamp", ctypes.c_int64), ("Guid", ctypes.c_byte * 16),
                ("ClientContext", w.ULONG), ("Flags", w.ULONG), ("TamponKB", w.ULONG), ("EnAzTampon", w.ULONG), ("EnCokTampon", w.ULONG), ("MaximumFileSize", w.ULONG),
                ("LogFileMode", w.ULONG), ("FlushTimer", w.ULONG), ("EnableFlags", w.ULONG), ("AgeLimit", w.LONG), ("NumberOfBuffers", w.ULONG), ("FreeBuffers", w.ULONG),
                ("EventsLost", w.ULONG), ("BuffersWritten", w.ULONG), ("LogBuffersLost", w.ULONG), ("RealTimeBuffersLost", w.ULONG), ("LoggerThreadId", w.HANDLE),
                ("LogFileNameOffset", w.ULONG), ("LoggerNameOffset", w.ULONG), ("ad", w.WCHAR * 128)]


class _Kayit(ctypes.Structure):  # EVENT_RECORD
    _fields_ = [("baslik", ctypes.c_byte * 80), ("tampon", w.ULONG), ("ek_sayi", w.USHORT), ("boy", w.USHORT), ("ek", ctypes.c_void_p), ("veri", ctypes.c_void_p), ("baglam", ctypes.c_void_p)]


_GERI = ctypes.WINFUNCTYPE(None, ctypes.POINTER(_Kayit))


class _Dosya(ctypes.Structure):  # EVENT_TRACE_LOGFILEW
    _fields_ = [("LogFileName", w.LPWSTR), ("LoggerName", w.LPWSTR), ("CurrentTime", ctypes.c_int64), ("BuffersRead", w.ULONG), ("Mod", w.ULONG),
                ("CurrentEvent", ctypes.c_uint64 * 11), ("LogfileHeader", ctypes.c_uint64 * 35), ("BufferCallback", ctypes.c_void_p), ("BufferSize", w.ULONG),
                ("Filled", w.ULONG), ("EventsLost", w.ULONG), ("Geri", _GERI), ("IsKernelTrace", w.ULONG), ("Context", ctypes.c_void_p)]


_a = ctypes.WinDLL("advapi32")
_a.StartTraceW.argtypes = [ctypes.POINTER(ctypes.c_uint64), w.LPCWSTR, ctypes.POINTER(_Ozellik)]
_a.ControlTraceW.argtypes = [ctypes.c_uint64, w.LPCWSTR, ctypes.POINTER(_Ozellik), w.ULONG]
_a.EnableTraceEx2.argtypes = [ctypes.c_uint64, ctypes.c_char_p, w.ULONG, ctypes.c_ubyte, ctypes.c_uint64, ctypes.c_uint64, w.ULONG, ctypes.c_void_p]
_a.OpenTraceW.argtypes, _a.OpenTraceW.restype = [ctypes.POINTER(_Dosya)], ctypes.c_uint64
_a.ProcessTrace.argtypes = [ctypes.POINTER(ctypes.c_uint64), w.ULONG, ctypes.c_void_p, ctypes.c_void_p]
_a.CloseTrace.argtypes = [ctypes.c_uint64]


def _ozellik() -> _Ozellik:
    o = _Ozellik()
    o.BufferSize, o.LoggerNameOffset = ctypes.sizeof(o), _Ozellik.ad.offset
    o.Flags, o.ClientContext = 0x20000, 1  # WNODE_FLAG_TRACED_GUID
    o.TamponKB, o.EnAzTampon, o.EnCokTampon, o.FlushTimer, o.LogFileMode = 64, 16, 128, 1, _GERCEK_ZAMAN
    return o


class Oturum:
    """isle(saglayici, olay_no, surum, baslik_pid, veri) her olayda çağrılır; calistir() oturum durana kadar dönmez."""

    def __init__(self, isle: Callable[[bytes, int, int, int, bytes], None]) -> None:
        self._isle, self._tutamac = isle, ctypes.c_uint64()
        self.hata: BaseException | None = None

    def baslat(self) -> None:
        _a.ControlTraceW(0, OTURUM, _ozellik(), _DURDUR)  # zorla kapanan eski yardımcıdan kalmış olabilir
        h = _a.StartTraceW(self._tutamac, OTURUM, _ozellik())
        if h:
            raise OSError(None, "Windows ağ olayları başlatılamadı", None, h)
        for guid, anahtar in ((KERNEL_AG, 0x30), (DNS, 0), (SUREC, 0x10)):
            h = _a.EnableTraceEx2(self._tutamac, uuid.UUID(guid).bytes_le, 1, 4, anahtar, 0, 0, None)
            if h:
                self.durdur()
                raise OSError(None, "Windows ağ olayları açılamadı", None, h)

    def calistir(self) -> None:
        def geri(p) -> None:
            try:
                k = p.contents
                b = _BASLIK.unpack_from(k.baslik)
                self._isle(b[7], b[8], b[9], b[5], ctypes.string_at(k.veri, k.boy) if k.boy else b"")
            except Exception as h:  # geri çağrıdan hata sızamaz
                self.hata = h

        d = _Dosya()
        d.LoggerName, d.Mod, d.Geri = OTURUM, _GERCEK_ZAMAN | _OLAY_KAYDI, _GERI(geri)
        t = ctypes.c_uint64(_a.OpenTraceW(d))
        if t.value in (0xFFFFFFFFFFFFFFFF, 0xFFFFFFFF):
            raise ctypes.WinError()
        _a.ProcessTrace(t, 1, None, None)
        _a.CloseTrace(t)

    def kayip(self) -> int:
        o = _ozellik()
        return o.EventsLost + o.RealTimeBuffersLost if not _a.ControlTraceW(self._tutamac, None, o, 0) else 0

    def durdur(self) -> None:
        _a.ControlTraceW(self._tutamac, None, _ozellik(), _DURDUR)
