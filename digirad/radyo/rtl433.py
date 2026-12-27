"""rtl_433 programının JSON çıktısını gözleme çevirir (433/868 MHz kablosuz sensörler)."""

from __future__ import annotations

import json
import shutil

from ..gozlem import Gozlem
from .cihaz import ARACLAR

OLCUMLER = {
    "temperature_C": ("Sıcaklık", "{} °C"), "temperature_F": ("Sıcaklık", "{} °F"), "humidity": ("Nem", "{} %"),
    "pressure_hPa": ("Basınç", "{} hPa"), "pressure_kPa": ("Lastik basıncı", "{} kPa"),
    "wind_avg_km_h": ("Rüzgâr", "{} km/sa"), "rain_mm": ("Yağış", "{} mm"), "power_W": ("Güç", "{} W"),
}


def program_bul() -> str | None:
    yerel = ARACLAR / "rtl_433.exe"
    return str(yerel) if yerel.is_file() else shutil.which("rtl_433")


def komut(program: str) -> list[str]:
    return [program, "-f", "433.92M", "-F", "json", "-M", "level", "-M", "utc"]


def satir_coz(satir: str, simdi: float) -> Gozlem | None:
    try:
        v = json.loads(satir)
    except json.JSONDecodeError:
        return None
    if not isinstance(v, dict) or not v.get("model"):
        return None
    olcum = {ad: bicim.format(v[k]) for k, (ad, bicim) in OLCUMLER.items() if k in v}
    if "battery_ok" in v:
        olcum["Pil"] = "iyi" if v["battery_ok"] else "zayıf"
    ek = {"tur": "Kablosuz sensör", "olcumler": olcum}
    if isinstance(v.get("rssi"), (int, float)):
        ek["goreli_db"] = v["rssi"]
    mhz = v.get("freq") if isinstance(v.get("freq"), (int, float)) else 433.92
    return Gozlem(kaynak="sensor", kimlik="/".join(str(v[k]) for k in ("model", "id", "channel") if k in v),
                  zaman=simdi, ad=str(v["model"]), mhz=mhz, bant="433", ek=ek)
