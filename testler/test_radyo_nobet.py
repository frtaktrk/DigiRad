import asyncio

import numpy as np
import pytest

from digirad.nobet import Nobet
from digirad.radyo import nobet as rn
from digirad.radyo.cihaz import Benzetim, CihazYok
from digirad.radyo.yonetici import RadyoYonetici, bant_adi


class Ortam:
    """Gürültü ve seçilen yayınlar. yayinlar: (MHz, genlik, 'ton' | 'darbe' | genişlik MHz)"""

    benzetim, ad = False, "Sahte"

    def __init__(self, *yayinlar):
        self.yayinlar, self.r, self.f, self.dinlenen = list(yayinlar), np.random.default_rng(1), 0, []

    def ayarla(self, f, hiz):
        self.f, self.hiz = f, hiz
        self.dinlenen.append(f / 1e6)

    def oku(self, n):
        t = np.arange(n) / self.hiz
        iq = self.r.normal(0, .003, n) + 1j * self.r.normal(0, .003, n)
        for mhz, g, tur in self.yayinlar:
            if isinstance(tur, float):  # düz dolu geniş yayın
                F = np.fft.fftfreq(n, 1 / self.hiz) / 1e6 + self.f / 1e6
                s = np.fft.fft(self.r.normal(0, g, n) + 1j * self.r.normal(0, g, n))
                iq += np.fft.ifft(np.where(abs(F - mhz) <= tur / 2, s, 0))
            elif abs(mhz * 1e6 - self.f) < self.hiz / 2:
                zarf = 1 if tur == "ton" else (np.arange(n) // 1024 == 20)
                iq += g * zarf * np.exp(2j * np.pi * (mhz * 1e6 - self.f) * t)
        return iq.astype(np.complex64)


def gez(c, bas, bit, tur=1):
    t, listeler = rn.NobetTaramasi(bas, bit, bant_adi), []
    for _ in range(tur):
        toplam = []
        while True:
            y = next((k for k in t.adim(c) if k["tip"] == "yayinlar"), None)
            if y:
                toplam += y["liste"]
                if y["tur_bitti"]:
                    break
        listeler.append(toplam)
    return listeler


def bul(liste, mhz, pay=.01):
    return [y for y in liste if abs(y["mhz"] - mhz) <= pay]


def test_gurultude_yayin_bulunmaz():
    assert gez(Ortam(), 300, 360, 3) == [[], [], []]


def test_dar_yayin_dogru_frekansta():
    (l,) = gez(Ortam((315.234, .003, "ton"), (340.5, .05, "ton")), 300, 350)
    assert len(l) == 2 and bul(l, 315.234, .004) and bul(l, 340.5, .004) and not l[0]["anlik"] and l[1]["fark"] > l[0]["fark"]


def test_kisa_darbe_kaybolmaz():
    (l,) = gez(Ortam((315.3, .003, "darbe")), 310, 320)  # 32 ms içinde yarım milisaniye
    (y,) = bul(l, 315.3)
    assert y["anlik"] and y["fark"] > rn.ESIK_TEPE


def test_pencere_ortasindaki_dar_yayin_ikinci_turda_bulunur():
    orta = 300 + rn.ADIM_MHZ * 2.5
    ilk, ikinci = gez(Ortam((orta, .01, "ton")), 300, 310, 2)
    assert not bul(ilk, orta) and bul(ikinci, orta)


def test_genis_yayin_tek_parca_ve_taban_bozulmaz():
    (l,) = gez(Ortam((520.0, .03, 8.0), (540.1, .004, "ton")), 480, 580)
    genis = [y for y in l if y["genislik"] > 1]
    assert len(genis) == 1 and genis[0]["genislik"] == pytest.approx(8, abs=.3) and genis[0]["mhz"] == pytest.approx(520, abs=.1)
    assert genis[0]["bant"] == "Karasal TV" and bul(l, 540.1)


def test_telefon_ve_433_daha_sik_dinlenir():
    c = Ortam()
    gez(c, 400, 1000)
    say = lambda a, b: sum(a <= f <= b for f in c.dinlenen)  # noqa: E731
    assert say(433, 435) >= 5 and say(880, 915) >= 5 * 20 and say(600, 610) <= 8


def test_yonetici_nobeti_yayin_listesi_verir():
    kareler, haller = [], []

    async def calis():
        y = RadyoYonetici(benzetim=True)
        y._cihaz = lambda i: Benzetim(gercek_zaman=False)
        y.nobette, y.nobet_araligi = True, (96, 101)
        y.istek({"mod": "kapali"})
        g = asyncio.create_task(y.calistir(lambda g: None, kareler.append, lambda h, m: haller.append((h, m))))
        await asyncio.sleep(.8)
        y.istek({"mod": "spektrum", "mhz": 98})
        await asyncio.sleep(.3)
        ara = y.simdiki["mod"]
        y.istek({"mod": "kapali"})
        son = y.simdiki["mod"]
        g.cancel()
        return ara, son

    assert asyncio.run(calis()) == ("spektrum", "nobet")
    listeler = [k for k in kareler if k["tip"] == "yayinlar"]
    assert listeler and all(k["benzetim"] and k["mod"] == "nobet" for k in listeler)
    assert any(abs(y["mhz"] - 98.4) < .1 for k in listeler for y in k["liste"])


def test_nobet_alici_takilinca_kendisi_baslar():
    haller, denemeler = [], []

    async def calis():
        y = RadyoYonetici()
        y.YENIDEN_DENEME, y.nobet_araligi, y.nobette = .05, (96, 101), True

        class Yok:
            benzetim = False

            def ac(self):
                raise CihazYok("RTL-SDR takılı değil.")

            def kapat(self):
                pass

        def cihaz(i):
            denemeler.append(1)
            return Yok() if len(denemeler) < 4 else Benzetim(gercek_zaman=False)

        y._cihaz = cihaz
        y.istek({"mod": "kapali"})
        g = asyncio.create_task(y.calistir(lambda g: None, lambda k: None, lambda h, m: haller.append((h, m))))
        await asyncio.sleep(.8)
        g.cancel()

    asyncio.run(calis())
    assert len(denemeler) == 4 and haller[0][0] == "yok" and "sürdürüyor" in haller[0][1] and haller[-1][0] == "calisiyor"


def test_tarama_ciktisi_gunlukte_sahte_yeni_yayin_uretmez(tmp_path):
    n, t0 = Nobet(tmp_path), 1798156800.0
    n.baslat(t0)
    haller = {"radyo": True, "telefon": True}
    ortam = Ortam((482.0, .02, 7.6), (806.0, .02, 9.0), (944.2, .02, .2), (937.4, .01, 1.2))
    araliklar = [(470, 510), (795, 815), (930, 950)]
    t = t0
    for tur in range(5):
        if tur == 2:
            t += 86400
        if tur == 3:
            ortam.yayinlar.append((502.3, .01, "ton"))
        n.tik(t, haller)
        for a, b in araliklar:
            for liste in gez(ortam, a, b):
                n.radyo(liste, t)
        t += 60
        n.tik(t, haller)
    s = n.oku(t, 48)
    n.kapat()
    assert [round(o["mhz"], 1) for o in s["olaylar"] if o["tur"] == "yeni"] == [502.3]
    assert {c["kimlik"] for c in s["cihazlar"] if c["kaynak"] == "radyo" and c["mhz"] < 600 and c["grup"]} == {"478-486"}
