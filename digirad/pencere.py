"""Derlenmiş programın pencereleri: ilk açılıştaki lisans onayı ve küçük denetim penceresi."""

from __future__ import annotations

import ctypes
import threading
import tkinter as tk
import webbrowser
from collections.abc import Callable
from tkinter import messagebox

import uvicorn

from . import GELISTIRICI, SURUM
from .yollar import KAYNAK

KAGIT, DENIZ, MUREKKEP, SOLUK, MACENTA = "#f6faf9", "#d3e3ea", "#14242c", "#4a5f6a", "#a8186e"
YAZI = "Bahnschrift"


_kok: tk.Tk | None = None


def _pencere(baslik: str) -> tk.Tk:
    """Program boyunca tek kök pencere kullanılır; Tcl aynı süreçte ikinci kez her zaman başlatılamıyor."""
    global _kok
    if _kok is None:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # yazılar bulanık görünmesin
        except (AttributeError, OSError):
            pass
        _kok = tk.Tk()
    p = _kok
    for c in p.winfo_children():
        c.destroy()
    p.unbind("<Escape>")
    p.geometry("")
    p.title(baslik)
    p.configure(bg=KAGIT)
    simge = KAYNAK / "derleme" / "digirad.ico"
    if simge.is_file():
        p.iconbitmap(default=str(simge))
    return p


def _dugme(kap: tk.Misc, metin: str, komut: Callable[[], None], ana: bool = False) -> tk.Button:
    zemin, yazi = (MACENTA, "white") if ana else (KAGIT, MUREKKEP)
    return tk.Button(kap, text=metin, command=komut, font=(YAZI, 11), bg=zemin, fg=yazi, activebackground=DENIZ, activeforeground=MUREKKEP,
                     disabledforeground="#8fa0a8", relief="solid" if not ana else "flat", bd=1, padx=16, pady=5, cursor="hand2")


def _ortala(p: tk.Tk) -> None:
    p.update_idletasks()
    g, y = p.winfo_reqwidth(), p.winfo_reqheight()
    p.deiconify()
    p.geometry(f"+{(p.winfo_screenwidth() - g) // 2}+{max(0, (p.winfo_screenheight() - y) // 2 - 30)}")


def lisans_sor(metin: str) -> bool:
    p, sonuc = _pencere("DigiRad lisans anlaşması"), {"kabul": False}

    def bitir(kabul: bool) -> None:
        sonuc["kabul"] = kabul
        p.withdraw()
        p.quit()

    baslik, _, govde = metin.partition("\n")
    tk.Label(p, text=baslik, font=(YAZI, 16, "bold"), bg=KAGIT, fg=MUREKKEP, anchor="w").pack(fill="x", padx=22, pady=(18, 8))
    alt = tk.Frame(p, bg=KAGIT)
    alt.pack(side="bottom", fill="x", padx=22, pady=(10, 18))
    kutu = tk.Frame(p, bg=DENIZ, padx=1, pady=1)
    kutu.pack(fill="both", expand=True, padx=22)
    kaydir = tk.Scrollbar(kutu)
    kaydir.pack(side="right", fill="y")
    t = tk.Text(kutu, width=74, height=22, wrap="word", font=("Segoe UI", 10), bg="white", fg=MUREKKEP, relief="flat", padx=16, pady=12,
                spacing1=2, spacing3=2, yscrollcommand=kaydir.set)
    t.insert("1.0", govde.strip())
    t.configure(state="disabled")
    t.pack(side="left", fill="both", expand=True)
    kaydir.configure(command=t.yview)
    okudum = tk.BooleanVar(p, False)
    kabul = _dugme(alt, "Kabul et ve aç", lambda: bitir(True), ana=True)
    kabul.configure(state="disabled", bg=DENIZ)
    tk.Checkbutton(alt, text="Anlaşmayı okudum ve kabul ediyorum", variable=okudum, font=(YAZI, 11), bg=KAGIT, fg=MUREKKEP, activebackground=KAGIT,
                   command=lambda: kabul.configure(state="normal" if okudum.get() else "disabled", bg=MACENTA if okudum.get() else DENIZ)).pack(side="left")
    kabul.pack(side="right")
    _dugme(alt, "Vazgeç", lambda: bitir(False)).pack(side="right", padx=(0, 8))
    p.protocol("WM_DELETE_WINDOW", lambda: bitir(False))
    p.bind("<Escape>", lambda _: bitir(False))
    _ortala(p)
    p.mainloop()
    return sonuc["kabul"]


def metin_goster(ust: tk.Tk, baslik: str, metin: str) -> None:
    p = tk.Toplevel(ust, bg=KAGIT)
    p.title(baslik)
    kaydir = tk.Scrollbar(p)
    kaydir.pack(side="right", fill="y")
    t = tk.Text(p, width=82, height=28, wrap="word", font=("Segoe UI", 10), bg="white", fg=MUREKKEP, relief="flat", padx=16, pady=12, yscrollcommand=kaydir.set)
    t.insert("1.0", metin)
    t.configure(state="disabled")
    t.pack(fill="both", expand=True)
    kaydir.configure(command=t.yview)


def hata_goster(mesaj: str) -> None:
    p = _pencere("DigiRad")
    p.withdraw()
    messagebox.showerror("DigiRad", mesaj, parent=p)


def calistir(ayar: uvicorn.Config, adres: str, tarayici: bool, lisans: str, demo: bool) -> int:
    """Sunucuyu arka planda çalıştırır; pencere kapanınca düzgünce durdurur."""
    sunucu = uvicorn.Server(ayar)
    is_ = threading.Thread(target=sunucu.run, daemon=True)
    is_.start()

    p = _pencere("DigiRad")
    p.resizable(False, False)
    kap = tk.Frame(p, bg=KAGIT, padx=24, pady=18)
    kap.pack()
    tk.Label(kap, text="DigiRad", font=(YAZI, 20, "bold"), bg=KAGIT, fg=MUREKKEP).pack(anchor="w")
    hal = tk.Label(kap, text="Başlıyor", font=(YAZI, 12), bg=KAGIT, fg=MUREKKEP)
    hal.pack(anchor="w", pady=(4, 0))
    tk.Label(kap, text="Bu pencereyi kapatınca dinleme durur.", font=("Segoe UI", 10), bg=KAGIT, fg=SOLUK).pack(anchor="w", pady=(2, 14))
    sira = tk.Frame(kap, bg=KAGIT)
    sira.pack(anchor="w")
    ac = _dugme(sira, "Haritayı aç", lambda: webbrowser.open(adres), ana=True)
    ac.configure(state="disabled")
    ac.pack(side="left")

    def kapat() -> None:
        hal.configure(text="Kapanıyor")
        sunucu.should_exit = True
        p.update_idletasks()
        is_.join(8)
        p.withdraw()
        p.quit()

    _dugme(sira, "Kapat", kapat).pack(side="left", padx=8)
    alt = tk.Frame(kap, bg=KAGIT)
    alt.pack(anchor="w", pady=(16, 0))
    for ad, dosya in (("Lisans anlaşması", None), ("Üçüncü taraf lisansları", KAYNAK / "UCUNCU_TARAF_LISANSLARI.txt")):
        if dosya and not dosya.is_file():
            continue
        b = tk.Button(alt, text=ad, font=("Segoe UI", 9, "underline"), bg=KAGIT, fg=SOLUK, bd=0, padx=0, cursor="hand2", activebackground=KAGIT,
                      command=lambda a=ad, d=dosya: metin_goster(p, a, d.read_text(encoding="utf-8") if d else lisans))
        b.pack(side="left", padx=(0, 14))
    tk.Label(alt, text=f"Sürüm {SURUM}, geliştirici {GELISTIRICI}", font=("Segoe UI", 9), bg=KAGIT, fg=SOLUK).pack(side="left")

    def izle(acildi: bool = False) -> None:
        if not is_.is_alive():
            hal.configure(text="DigiRad durdu. Ayrıntı veri klasöründeki digirad.log dosyasında.", fg=MACENTA)
            ac.configure(state="disabled")
            return
        if sunucu.started and not acildi:
            acildi = True
            hal.configure(text="Demo açık, cihazlar uydurma" if demo else "Çevre dinleniyor")
            ac.configure(state="normal")
            if tarayici:
                webbrowser.open(adres)
        p.after(500, izle, acildi)

    p.protocol("WM_DELETE_WINDOW", kapat)
    _ortala(p)
    izle()
    p.mainloop()
    return 0
