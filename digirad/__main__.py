"""Komut satırı: python -m digirad [--demo]"""

from __future__ import annotations

import argparse
import contextlib
import json
import logging
import socket
import shutil
import threading
import urllib.request
import webbrowser
from logging.handlers import RotatingFileHandler

import uvicorn

from . import SURUM
from .yollar import DERLENMIS, EV, KAYNAK


def _aralik(v: str) -> float:
    s = float(v)
    if not 5 <= s <= 60:
        raise argparse.ArgumentTypeError("tarama aralığı 5 ile 60 saniye arasında olmalı")
    return s


def _calisiyor_mu(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/saglik", timeout=2) as y:
            return json.load(y).get("uygulama") == "DigiRad"
    except (OSError, ValueError):
        return False


def main() -> int:
    p = argparse.ArgumentParser(prog="digirad", description="Çevredeki sinyalleri dinleyen yerel farkındalık haritası")
    p.add_argument("--demo", action="store_true", help="donanım kullanmadan uydurma cihazlarla aç")
    p.add_argument("--aralik", type=_aralik, default=12.0, metavar="SN", help="WiFi tarama aralığı (5-60, varsayılan 12)")
    p.add_argument("--gnss", metavar="PORT", help="USB GNSS alıcısının seri portu, örneğin COM7")
    p.add_argument("--rtl-tcp", metavar="ADRES[:PORT]", help="RTL-SDR yerine bir rtl_tcp sunucusu kullan")
    p.add_argument("--ppm", type=int, default=0, help="RTL-SDR frekans düzeltmesi")
    p.add_argument("--port", type=int, default=8770)
    p.add_argument("--tarayici-acma", action="store_true", help="tarayıcıyı kendiliğinden açma")
    p.add_argument("--pencere", action="store_true", default=DERLENMIS, help="siyah pencere yerine denetim penceresiyle çalış")
    p.add_argument("--izleyici", metavar="BORU", help=argparse.SUPPRESS)  # tam izlemenin yönetici yetkili yardımcısı
    a = p.parse_args()
    if a.izleyici:
        from .izleyici import yardimci

        return yardimci(a.izleyici)

    veri = EV / "veri"
    if a.pencere:
        from . import lisans, pencere

        metin = lisans.metin()
        if not lisans.onayli(veri, metin):
            if not pencere.lisans_sor(metin):
                return 0
            lisans.onayla(veri, metin)

    adres = f"http://127.0.0.1:{a.port}"
    if _calisiyor_mu(a.port):
        print(f"DigiRad zaten çalışıyor: {adres}")
        if not a.tarayici_acma:
            webbrowser.open(adres)
        return 0
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", a.port))
        except OSError:
            mesaj = f"{a.port} portunu başka bir program kullanıyor. --port ile başka bir numara ver."
            pencere.hata_goster(mesaj) if a.pencere else print(mesaj)
            return 1

    veri.mkdir(parents=True, exist_ok=True)
    if DERLENMIS:  # sürücü dosyalarının konacağı klasör ve açıklaması hazır dursun
        (EV / "araclar").mkdir(exist_ok=True)
        shutil.copyfile(KAYNAK / "araclar" / "BENIOKU.txt", EV / "araclar" / "BENIOKU.txt")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[RotatingFileHandler(veri / "digirad.log", maxBytes=1_000_000, backupCount=1, encoding="utf-8")])

    from .sunucu import uygulama

    if a.demo:
        from .demo import DemoAg, DemoKaynagi, demo_eslesmis

        app = uygulama([DemoKaynagi()], veri / "demo", eslesmis=demo_eslesmis, ag=DemoAg(), demo=True, port=a.port)
    else:
        from .ble import BleKaynagi
        from .gnss import GnssKaynagi
        from .wifi import WifiKaynagi

        app = uygulama([WifiKaynagi(a.aralik), BleKaynagi(), GnssKaynagi(a.gnss)], veri, port=a.port,
                       radyo_ayar={"tcp": a.rtl_tcp, "ppm": a.ppm})
    # Pencereli exe'nin konsolu yoktur; uvicorn'un konsol günlüğü yerine dosyadaki günlük kullanılır
    ayar = uvicorn.Config(app, host="127.0.0.1", port=a.port, log_config=None, log_level="warning", access_log=False, timeout_graceful_shutdown=3)
    if a.pencere:
        return pencere.calistir(ayar, adres, not a.tarayici_acma, metin, a.demo)
    print(f"DigiRad {SURUM} çalışıyor: {adres}\nKapatmak için bu pencereyi kapat veya Ctrl+C'ye bas.")
    if not a.tarayici_acma:
        threading.Timer(1.5, webbrowser.open, [adres]).start()
    with contextlib.suppress(KeyboardInterrupt):
        uvicorn.Server(ayar).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
