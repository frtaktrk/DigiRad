"""Programın dosyaları nerede: kaynak koddan çalışırken proje klasörü, derlenmiş exe'de exe'nin yanı."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

DERLENMIS = bool(getattr(sys, "frozen", False))
# Programla gelen, değişmeyen dosyalar (web, lisans)
KAYNAK = Path(getattr(sys, "_MEIPASS", "")) if DERLENMIS else Path(__file__).resolve().parents[1]


def yazilabilir(klasor: Path) -> bool:
    try:
        with tempfile.TemporaryFile(dir=klasor):
            return True
    except OSError:
        return False


def ev_bul(exe_klasoru: Path, yedek: Path) -> Path:
    """Veriler exe'nin yanında durur; orası salt okunursa (Program Files gibi) kullanıcı klasöründe."""
    return exe_klasoru if yazilabilir(exe_klasoru) else yedek


# Kullanıcının dosyaları (veri, araclar)
EV = ev_bul(Path(sys.executable).resolve().parent, Path(os.environ.get("LOCALAPPDATA", Path.home())) / "DigiRad") if DERLENMIS else KAYNAK
