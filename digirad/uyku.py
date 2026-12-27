"""Nöbet sürerken Windows'un kendiliğinden uyumasını engeller. Ekran yine kapanabilir."""

from __future__ import annotations

import ctypes
import logging

gunluk = logging.getLogger(__name__)
SUREKLI, SISTEM_GEREKLI = 0x80000000, 0x00000001


def uykuyu_engelle(engelle: bool) -> bool:
    """İsteği yapan iş parçacığı yaşadıkça geçerlidir; bu yüzden hep sunucunun döngüsünden çağrılır."""
    try:
        f = ctypes.windll.kernel32.SetThreadExecutionState
        f.argtypes, f.restype = [ctypes.c_uint32], ctypes.c_uint32
        return bool(f(SUREKLI | (SISTEM_GEREKLI if engelle else 0)))
    except (AttributeError, OSError):
        gunluk.warning("Uyku ayarı değiştirilemedi", exc_info=True)
        return False
