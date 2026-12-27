"""Bütün kaynakların ürettiği ortak gözlem biçimi."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class Gozlem:
    kaynak: str  # "wifi" | "ble" | "ucak" | "uydu" | "sensor"
    kimlik: str
    zaman: float  # Unix saniyesi: paketin alındığı an
    ad: str | None = None
    dbm: int | None = None
    mhz: float | None = None
    kanal: int | None = None
    bant: str | None = None
    verici_dbm: int | None = None
    azimut: float | None = None  # yalnızca gerçek ölçüm varsa
    yukseklik: float | None = None
    mesafe_m: float | None = None  # yalnızca gerçek konumdan hesaplanmışsa
    ek: dict[str, Any] = field(default_factory=dict)

    @property
    def anahtar(self) -> str:
        return f"{self.kaynak}:{self.kimlik}"


Yayinla = Callable[[Gozlem], None]
Durum = Callable[[str, str], None]


class Kaynak(Protocol):
    ad: str

    async def calistir(self, yayinla: Yayinla, durum: Durum) -> None:
        """İptal edilene kadar çalışır. durum(hal, mesaj): "calisiyor" | "hata" | "yok"."""
