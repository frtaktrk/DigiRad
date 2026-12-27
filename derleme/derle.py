"""Tek dosyalık dist/DigiRad.exe üretir. Kullanım: uv run --group derleme python derleme/derle.py"""

import importlib.metadata as im
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

KOK = Path(__file__).resolve().parents[1]
BURASI = KOK / "derleme"
sys.path.insert(0, str(KOK))
from digirad import SURUM  # noqa: E402


def simge() -> None:
    """web/simge.svg ile aynı çizim: beyaz nirengi üçgeni, macenta kenar ve nokta."""
    o = 32
    g = Image.new("RGBA", (32 * o, 32 * o))
    c = ImageDraw.Draw(g)
    u = [(16 * o, 5 * o), (28 * o, 26 * o), (4 * o, 26 * o)]
    c.polygon(u, fill="#f4f8f7")
    c.line([*u, *u[:2]], fill="#a8186e", width=round(2.6 * o), joint="curve")
    c.ellipse([13.4 * o, 16.4 * o, 18.6 * o, 21.6 * o], fill="#a8186e")
    g.resize((256, 256), Image.LANCZOS).save(BURASI / "digirad.ico", sizes=[(b, b) for b in (16, 24, 32, 48, 64, 128, 256)])


def paketler() -> list[str]:
    """Çalışırken gereken bütün paketler (geliştirme araçları hariç)."""
    metin = subprocess.run(["uv", "export", "--no-dev", "--no-hashes", "--no-header", "--frozen"], cwd=KOK, capture_output=True, text=True, check=True).stdout
    adlar = []
    for satir in metin.splitlines():
        ad = re.split(r"[=<>;\[ #]", satir)[0]
        try:
            im.distribution(ad)
            adlar.append(ad)
        except (im.PackageNotFoundError, ValueError):
            pass  # başka işletim sistemine ait
    return adlar


def lisanslar() -> None:
    parcalar = ["DigiRad aşağıdaki açık kaynaklı bileşenleri içerir. Her biri kendi lisansına tabidir.\n"]

    def ekle(ad: str, metinler: list[str]) -> None:
        parcalar.append("=" * 78 + f"\n{ad}\n" + "=" * 78 + "\n" + "\n\n".join(m.strip() for m in metinler) + "\n")

    ekle(f"Python {sys.version.split()[0]} (Tcl/Tk ile)", [(Path(sys.base_prefix) / "LICENSE.txt").read_text(encoding="utf-8", errors="replace")])
    ekle("three.js", [(KOK / "web/vendor/three/LICENSE").read_text(encoding="utf-8")])
    ekle("iptoasn.com IP ağ listesi", ["Public Domain Dedication and License (PDDL) 1.0, https://opendatacommons.org/licenses/pddl/1.0/"])
    eksik = []
    for ad in [*paketler(), "pyinstaller"]:
        d = im.distribution(ad)
        dosyalar = [f for f in d.files or [] if re.search(r"licen[sc]e|copying|notice", f.name, re.I) and f.suffix not in (".py", ".pyc")]
        metinler = [f.locate().read_text(encoding="utf-8", errors="replace") for f in dosyalar]
        if ad == "pyserial":  # pakette metin yok; proje sayfasındaki BSD-3-Clause bildirimi
            metinler = [(BURASI / "pyserial_LICENSE.txt").read_text(encoding="utf-8")]
        if not metinler:
            eksik.append(ad)
        ekle(f"{d.name} {d.version}", metinler)
    if eksik:
        raise SystemExit("Lisans metni bulunamadı: " + ", ".join(eksik))
    (KOK / "UCUNCU_TARAF_LISANSLARI.txt").write_text("\n".join(parcalar), encoding="utf-8")


def surum() -> None:
    n = (*map(int, SURUM.split(".")), 0)
    alanlar = {"CompanyName": "Fırat AKTÜRK", "FileDescription": "DigiRad", "FileVersion": SURUM, "InternalName": "DigiRad",
               "LegalCopyright": "© 2026 Fırat AKTÜRK. Tüm hakları saklıdır.", "OriginalFilename": "DigiRad.exe", "ProductName": "DigiRad", "ProductVersion": SURUM}
    satir = ", ".join(f"StringStruct({a!r}, {d!r})" for a, d in alanlar.items())
    (BURASI / "surum.txt").write_text(
        f"VSVersionInfo(ffi=FixedFileInfo(filevers={n}, prodvers={n}, mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)), "
        f"kids=[StringFileInfo([StringTable('041F04B0', [{satir}])]), VarFileInfo([VarStruct('Translation', [0x041F, 1200])])])", encoding="utf-8")


def main() -> None:
    simge()
    lisanslar()
    surum()
    veri = {"web": "web", "LISANS.txt": ".", "UCUNCU_TARAF_LISANSLARI.txt": ".", "araclar/BENIOKU.txt": "araclar",
            "derleme/digirad.ico": "derleme", "digirad/isletmeciler.json": "digirad", "digirad/ipsahibi.npz": "digirad"}
    subprocess.run([
        sys.executable, "-m", "PyInstaller", str(BURASI / "baslat.py"), "--name", "DigiRad", "--onefile", "--windowed", "--noconfirm", "--clean",
        "--log-level", "WARN", "--paths", str(KOK), "--specpath", str(KOK / "build"), "--workpath", str(KOK / "build"), "--distpath", str(KOK / "dist"),
        "--icon", str(BURASI / "digirad.ico"), "--version-file", str(BURASI / "surum.txt"), "--collect-all", "winrt", "--collect-submodules", "bleak",
        "--collect-submodules", "digirad",
        *(x for k, h in veri.items() for x in ("--add-data", f"{KOK / k};{h}")),
        *(x for m in ("pytest", "httpx", "PIL", "pygments", "watchfiles") for x in ("--exclude-module", m)),
    ], check=True, cwd=KOK)
    shutil.copyfile(KOK / "LISANS.txt", KOK / "dist" / "LISANS.txt")
    exe = KOK / "dist" / "DigiRad.exe"
    print(f"{exe} ({exe.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
