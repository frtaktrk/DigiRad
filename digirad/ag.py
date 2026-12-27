"""Bu bilgisayarın kendi ağ bağlantılarını işletim sistemi tablolarından okur. Ağa paket göndermez."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import re
import subprocess
import threading
import time
from collections import Counter
from typing import Any

import psutil

from .aciklama import tanimla
from .isletmeci import kim_bul
from .kimlik import Kimlikler, isaretler

gunluk = logging.getLogger(__name__)

HIZMETLER = {
    22: "SSH", 25: "E-posta", 53: "DNS", 80: "HTTP (şifresiz)", 110: "E-posta", 143: "E-posta", 443: "HTTPS",
    445: "Dosya paylaşımı", 465: "E-posta", 587: "E-posta", 853: "Şifreli DNS", 993: "E-posta", 1883: "MQTT",
    3389: "Uzak masaüstü", 5222: "Anlık ileti", 5228: "Google bildirimleri", 8080: "HTTP (şifresiz)", 8883: "MQTT (şifreli)",
}
PENCERESIZ = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def kapsam_bul(ip: str) -> str:
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return "bilinmiyor"
    a = getattr(a, "ipv4_mapped", None) or a
    if a.is_loopback:
        return "bu bilgisayar"
    return "yerel ağ" if a.is_private or a.is_link_local or a.is_multicast else "internet"


def arp_coz(metin: str) -> list[dict[str, Any]]:
    sonuc = {}
    for ip, mac in re.findall(r"(\d+\.\d+\.\d+\.\d+)\s+((?:[0-9a-fA-F]{2}-){5}[0-9a-fA-F]{2})", metin):
        ilk = int(mac[:2], 16)
        if ilk & 1 or ipaddress.ip_address(ip).is_multicast or mac == "00-00-00-00-00-00":
            continue
        sonuc[ip] = {"ip": ip, "mac": mac.replace("-", ":").upper(), "rastgele_adres": bool(ilk & 2)}
    return sorted(sonuc.values(), key=lambda k: ipaddress.ip_address(k["ip"]))


def baglanti(program: str, ip: str, port: int, protokol: str, ad: str | None, adet: int = 1) -> dict[str, Any]:
    kapsam = kapsam_bul(ip)
    kim, ulke = kim_bul(ip) if kapsam == "internet" else (None, None)
    tanim, dayanak = tanimla(ad, port, protokol)
    return {"program": program, "ip": ip, "ad": ad, "isletmeci": kim, "ulke": ulke, "port": port, "protokol": protokol, "hizmet": HIZMETLER.get(port) if protokol == "tcp" else None,
            "tanim": tanim, "dayanak": dayanak, "kapsam": kapsam, "adet": adet}


def baglantilari_ozetle(ham: list, programlar: dict[int, str], adlar: dict[str, str]) -> dict[str, list]:
    sayac: Counter = Counter()
    dinleyen = set()
    kapilar = {(b.pid, b.laddr.port) for b in ham if b.status == "LISTEN"}
    for b in ham:
        program = programlar.get(b.pid) or "Windows sistemi"
        if b.status == "LISTEN" and kapsam_bul(b.laddr.ip) != "bu bilgisayar":
            dinleyen.add((program, b.laddr.port))
        elif b.status == "ESTABLISHED" and b.raddr and kapsam_bul(b.raddr.ip) != "bu bilgisayar":
            gelen = (b.pid, b.laddr.port) in kapilar  # bekleyen kapıdan kurulmuşsa karşı taraf bağlanmıştır
            sayac[(program, b.raddr.ip, b.laddr.port if gelen else b.raddr.port, "gelen" if gelen else "giden")] += 1
    return {
        "baglantilar": [
            {**baglanti(p, ip, port, "tcp", adlar.get(ip), n), "yon": yon} for (p, ip, port, yon), n in sorted(sayac.items(), key=lambda x: (x[0][0].casefold(), -x[1], x[0]))],
        "dinleyenler": [{"program": p, "port": port} for p, port in sorted(dinleyen, key=lambda x: (x[0].casefold(), x[1]))],
    }


def programlari_tanit(surecler, kimlikler: Kimlikler) -> dict[str, dict[str, Any]]:
    """Program adı -> kimlik. Aynı adla birden çok dosya çalışıyorsa işaretli olanı gösterilir."""
    sonuc: dict[str, dict[str, Any]] = {}
    for k in surecler:
        d = {"yol": k["yol"], "ust": k["ust"], **kimlikler.dosya(k["yol"])}
        d["isaretler"] = isaretler(d)
        if k["program"] not in sonuc or len(d["isaretler"]) > len(sonuc[k["program"]]["isaretler"]):
            sonuc[k["program"]] = d
    return sonuc


class TrafikOlcer:
    def __init__(self) -> None:
        self._onceki: tuple[float, dict[str, tuple[int, int]]] | None = None

    def olc(self, sayaclar: dict[str, tuple[int, int]], simdi: float) -> list[dict[str, Any]]:
        onceki, self._onceki = self._onceki, (simdi, sayaclar)
        if onceki is None or simdi <= onceki[0]:
            return []
        sure = simdi - onceki[0]
        return [
            {"ad": ad, "gelen": max(0, g - onceki[1][ad][0]) / sure, "giden": max(0, c - onceki[1][ad][1]) / sure}
            for ad, (g, c) in sayaclar.items() if ad in onceki[1]]


def _komut(*args: str) -> str:
    return subprocess.run(args, capture_output=True, timeout=15, creationflags=PENCERESIZ).stdout.decode("utf-8", "replace")


def dns_onbellegi() -> dict[str, str]:
    """Windows'un kendi DNS önbelleğinden IP -> ad eşlemesi. Yeni sorgu göndermez.

    Windows önbelleği yalnızca yöneticiye gösterir; DigiRad yönetici değilse sonuç boştur.
    """
    cikti = _komut("powershell", "-NoProfile", "-Command",
                   "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                   "@(Get-DnsClientCache -Type A,AAAA -ErrorAction SilentlyContinue | "
                   "Select-Object Entry,Data) | ConvertTo-Json -Compress")
    try:
        kayitlar = json.loads(cikti or "[]")
    except json.JSONDecodeError:
        return {}
    kayitlar = kayitlar if isinstance(kayitlar, list) else [kayitlar]
    return {k["Data"]: k["Entry"] for k in kayitlar if k.get("Data") and k.get("Entry")}


CANLI_SURE = 60.0  # kısa ömürlü bir bağlantı ekranda bu kadar kalır


class AgIzleyici:
    """Bağlantı, komşu ve trafik görüntüsünü arka planda tazeler."""

    def __init__(self) -> None:
        self.goruntu: dict[str, Any] = {"baglantilar": [], "dinleyenler": [], "komsular": [], "trafik": [], "programlar": {}}
        self.kimlikler = Kimlikler()
        self._trafik = TrafikOlcer()
        self._adlar: dict[str, str] = {}  # ip -> ad (hangi programın sorduğu bilinmiyor)
        self._sorulan: dict[tuple[str, str], str] = {}  # (program, ip) -> o programın sorduğu ad
        self._pid: dict[int, dict[str, Any]] = {}  # tam izlemenin gördüğü programlar
        self._canli: dict[tuple, dict[str, Any]] = {}
        self._kilit = threading.Lock()

    # -- tam izleme (yardımcının iletileri)
    def ad_bul(self, program: str, ip: str) -> tuple[str | None, bool]:
        """(site adı, bu programın sorduğu kesin mi)."""
        if ad := self._sorulan.get((program, ip)):
            return ad, True
        return self._adlar.get(ip), False

    def _program(self, pid: int) -> str:
        if pid in self._pid:
            return self.kimlikler.adlandir(pid, self._pid[pid]["ad"])
        return self.kimlikler.surec(pid)["program"] or "Kapanmış program"

    def ileti(self, m: dict[str, Any], simdi: float) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
        """Bir saniyelik özet -> (bağlantılar, sorulan adlar)."""
        with self._kilit:
            if len(self._pid) > 5000:
                self._pid = dict(list(self._pid.items())[2500:])
            self._pid.update({int(p): k for p, k in m["surecler"].items()})
            for s in (self._adlar, self._sorulan):
                if len(s) > 30_000:
                    s.clear()
            for ip, ad in m.get("onbellek", {}).items():
                self._adlar.setdefault(ip, ad)
            siteler = []
            for pid, ad, ipler in m["adlar"]:
                program = self._program(pid)
                siteler.append((program, ad))
                for ip in ipler:
                    self._adlar[ip] = self._sorulan[program, ip] = ad
            sonuc = []
            for pid, protokol, ip, port, yon, giden, gelen in m["trafik"]:
                program = self._program(pid)
                ad, kesin = self.ad_bul(program, ip)
                b = {**baglanti(program, ip, port, protokol, ad), "ad_kesin": kesin, "yon": yon, "giden": giden, "gelen": gelen}
                sonuc.append(b)
                e = self._canli.get(a := (program, protokol, ip, port, yon), {"giden": 0, "gelen": 0})
                self._canli[a] = {**b, "adet": 1, "giden": e["giden"] + giden, "gelen": e["gelen"] + gelen, "son": simdi}
            self._canli = {a: b for a, b in self._canli.items() if simdi - b["son"] < CANLI_SURE or b["protokol"] == "tcp" and simdi - b["son"] < 6 * 3600}
            return sonuc, siteler

    def adlari_unut(self) -> None:
        with self._kilit:
            self._adlar.clear()
            self._sorulan.clear()
            self._canli = {a: {**b, "ad": None} for a, b in self._canli.items()}

    def _birlestir(self, tablo: list[dict[str, Any]], simdi: float) -> list[dict[str, Any]]:
        """Windows tablosuna adları, bayt sayılarını ve tabloda görünmeyen (UDP, kısa ömürlü) bağlantıları ekler."""
        sonuc, gorulen = [], set()
        for b in tablo:
            ad, kesin = self.ad_bul(b["program"], b["ip"])
            c = self._canli.get((b["program"], "tcp", b["ip"], b["port"], b["yon"]))
            sonuc.append({**baglanti(b["program"], b["ip"], b["port"], "tcp", ad, b["adet"]), "ad_kesin": kesin, "yon": b["yon"], "giden": c and c["giden"], "gelen": c and c["gelen"]})
            gorulen.add((b["program"], "tcp", b["ip"], b["port"], b["yon"]))
        ek = [{**b, "kisa": b["protokol"] == "tcp"} for a, b in self._canli.items() if a not in gorulen and simdi - b["son"] < CANLI_SURE]
        return sorted(sonuc + ek, key=lambda b: (b["program"].casefold(), -b["adet"], -(b["giden"] or 0) - (b["gelen"] or 0)))

    def _oku(self, yavas: bool) -> None:
        g = dict(self.goruntu)
        ham = psutil.net_connections("tcp")
        simdi = time.time()
        with self._kilit:
            surecler = {pid: k for pid in {b.pid for b in ham if b.pid} if (k := self.kimlikler.surec(pid))["program"]}
            canli = {a[0] for a, b in self._canli.items() if simdi - b["son"] < CANLI_SURE * 5}
            ek = [{"program": p, "yol": k["yol"], "ust": k["ust"]} for pid, k in self._pid.items() if (p := self.kimlikler.adlandir(pid, k["ad"])) in canli]
        programlar = {pid: k["program"] for pid, k in surecler.items()}
        hepsi = [*surecler.values(), *ek]
        self.kimlikler.tazele({k["yol"] for k in hepsi if k["yol"]})
        g["programlar"] = programlari_tanit(hepsi, self.kimlikler)
        if yavas:
            try:
                onbellek = dns_onbellegi()
                with self._kilit:
                    self._adlar.update({ip: ad for ip, ad in onbellek.items() if ip not in self._adlar})
                g["komsular"] = arp_coz(_komut("arp", "-a"))
            except (OSError, subprocess.SubprocessError):
                gunluk.warning("Ağ komşuları okunamadı", exc_info=True)
        g.update(baglantilari_ozetle(ham, programlar, {}))
        with self._kilit:
            g["baglantilar"] = self._birlestir(g["baglantilar"], simdi)
        acik = {ad for ad, s in psutil.net_if_stats().items() if s.isup}
        sayaclar = {ad: (s.bytes_recv, s.bytes_sent) for ad, s in psutil.net_io_counters(pernic=True).items()
                    if ad in acik and "Loopback" not in ad}
        g["trafik"] = self._trafik.olc(sayaclar, time.monotonic())
        self.goruntu = g

    async def calistir(self) -> None:
        tur = 0
        while True:
            try:
                await asyncio.to_thread(self._oku, tur % 30 == 0)
            except Exception:  # tek bir bozuk kayıt izlemeyi durdurmamalı
                gunluk.warning("Ağ tabloları okunamadı", exc_info=True)
            tur += 1
            await asyncio.sleep(2)
