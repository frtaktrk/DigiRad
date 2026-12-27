"""Lisans anlaşmasının metni ve bu bilgisayardaki onayı."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from .yollar import KAYNAK

DOSYA = "lisans_onayi.json"


def metin() -> str:
    return (KAYNAK / "LISANS.txt").read_text(encoding="utf-8")


def _ozet(m: str) -> str:
    return hashlib.sha256(m.replace("\r\n", "\n").encode()).hexdigest()


def onayli(veri: Path, m: str) -> bool:
    """Yalnızca aynı metin onaylandıysa doğrudur; anlaşma değişirse yeniden sorulur."""
    try:
        return json.loads((veri / DOSYA).read_text(encoding="utf-8")).get("ozet") == _ozet(m)
    except (OSError, ValueError, AttributeError):
        return False


def onayla(veri: Path, m: str) -> None:
    veri.mkdir(parents=True, exist_ok=True)
    (veri / DOSYA).write_text(json.dumps({"ozet": _ozet(m), "zaman": time.strftime("%Y-%m-%d %H:%M:%S")}), encoding="utf-8")
