import ctypes as C
import asyncio
import socket
import struct
import threading

import numpy as np
import pytest

from digirad.radyo import dsp
from digirad.radyo.cihaz import Benzetim, CihazYok, RadyoHatasi, RtlTcp, RtlUsb, baytlari_iq
from digirad.radyo.rtl433 import satir_coz
from digirad.radyo.yonetici import RadyoYonetici, istek_dogrula


def ton(f, hiz, n, genlik=0.5):
    return (genlik * np.exp(2j * np.pi * f * np.arange(n) / hiz)).astype(np.complex64)


def test_spektrum_tepesi_dogru_yerde():
    hiz = 2_048_000
    db = dsp.spektrum(ton(500_000, hiz, 1024 * 16), 1024)
    f = (int(np.argmax(db)) - 512) * hiz / 1024
    assert abs(f - 500_000) <= hiz / 1024 and db.max() == pytest.approx(-6, abs=1.5)


def test_tepeler():
    db = np.full(1000, -60.0)
    db[200:204] = -20
    db[700] = -30
    t = dsp.tepeler(db, 100.0, 110.0)
    assert [round(x["mhz"], 1) for x in t] == [102.0, 107.0] and t[0]["fark"] == pytest.approx(40)


def test_fm_cozucu_tonu_geri_verir():
    hiz, sn = 240_000, 1.0
    t = np.arange(int(hiz * sn)) / hiz
    faz = 2 * np.pi * np.cumsum(50_000 * np.sin(2 * np.pi * 1000 * t)) / hiz
    iq = np.exp(1j * faz).astype(np.complex64)
    c = dsp.FmCozucu()
    ses = np.concatenate([c.coz(p) for p in np.array_split(iq, 10)])
    assert len(ses) == pytest.approx(48_000, abs=100)
    guc = np.abs(np.fft.rfft(ses[4800:] * np.hanning(len(ses) - 4800)))
    assert np.argmax(guc) * 48_000 / (len(ses) - 4800) == pytest.approx(1000, abs=3)


def test_bayt_donusumu():
    iq = baytlari_iq(bytes([255, 0, 127, 128]))
    assert iq[0] == pytest.approx(1 - 1j, abs=0.01) and abs(iq[1]) < 0.01


@pytest.fixture
def tcp_sunucu():
    komutlar, s = [], socket.create_server(("127.0.0.1", 0))

    def calis():
        b, _ = s.accept()
        with b:
            b.sendall(b"RTL0" + struct.pack(">II", 5, 29))
            gelen = b.makefile("rb")
            while len(komutlar) < 4:
                komutlar.append(struct.unpack(">BI", gelen.read(5)))
            b.sendall(bytes([255, 127]) * 4096)

    threading.Thread(target=calis, daemon=True).start()
    yield s.getsockname()[1], komutlar
    s.close()


def test_rtl_tcp(tcp_sunucu):
    port, komutlar = tcp_sunucu
    c = RtlTcp("127.0.0.1", port)
    c.ac()
    c.ayarla(100_000_000, 2_048_000)
    c.kazanc(None)
    iq = c.oku(4096)
    c.kapat()
    assert (2, 2_048_000) in komutlar and (1, 100_000_000) in komutlar and (3, 0) in komutlar
    assert len(iq) == 4096 and iq.real.mean() == pytest.approx(1, abs=0.01)


def test_rtl_tcp_yoksa_anlasilir_hata():
    s = socket.create_server(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    with pytest.raises(RadyoHatasi, match="rtl_tcp"):
        RtlTcp("127.0.0.1", port, zaman_asimi=1).ac()


@pytest.mark.parametrize("istek", [
    {"mod": "yok"}, {"mod": "spektrum", "mhz": 5000}, {"mod": "spektrum", "mhz": "x"}, {"mod": "fm", "mhz": 120},
    {"mod": "tarama", "bas": 200, "bit": 100}, {"mod": "tarama", "bas": 30, "bit": 1700}, {"mod": "spektrum", "mhz": float("nan")}])
def test_gecersiz_istek(istek):
    with pytest.raises(ValueError):
        istek_dogrula(istek)


def test_gecerli_istek():
    assert istek_dogrula({"mod": "fm", "mhz": 98.4})["mhz"] == 98.4
    assert istek_dogrula({"mod": "kapali"})["mod"] == "kapali"


def _yonetici_calistir(istek, sure=1.2, **k):
    kareler, gozlem, haller = [], [], []

    async def calis():
        y = RadyoYonetici(benzetim=True, **k)
        y.istek(istek)
        g = asyncio.create_task(y.calistir(gozlem.append, kareler.append, lambda h, m: haller.append((h, m))))
        await asyncio.sleep(sure)
        y.istek({"mod": "kapali"})
        await asyncio.sleep(0.5)
        n = len(kareler)
        await asyncio.sleep(0.2)
        g.cancel()
        assert len(kareler) == n  # kapatınca kare gelmez

    asyncio.run(calis())
    return kareler, gozlem, haller


def test_benzetim_spektrum():
    kareler, _, haller = _yonetici_calistir({"mod": "spektrum", "mhz": 98.0})
    k = [x for x in kareler if x["tip"] == "spektrum"]
    assert len(k) >= 3 and k[0]["benzetim"] is True and len(k[0]["db"]) == 1024
    assert k[0]["bas"] < 98 < k[0]["bit"] and any("benzetim" in m.lower() for _, m in haller)


def test_benzetim_tarama_yayinlari_bulur():
    kareler, _, _ = _yonetici_calistir({"mod": "tarama", "bas": 87.5, "bit": 108}, sure=2.5)
    tam = [k for k in kareler if k.get("tamam")]
    assert tam and {round(t["mhz"]) for t in tam[-1]["tepeler"]} >= {round(m) for m in (91.2, 98.4, 103.0)}


def test_benzetim_ucak():
    _, gozlem, _ = _yonetici_calistir({"mod": "ucak"}, sure=3.0, konum=lambda: (39.9, 32.8, 900.0))
    konumlu = [g for g in gozlem if g.azimut is not None]
    assert konumlu and konumlu[-1].kaynak == "ucak" and konumlu[-1].mesafe_m > 1000


def test_benzetim_fm_ses():
    kareler, _, _ = _yonetici_calistir({"mod": "fm", "mhz": 98.4})
    ses = [k for k in kareler if k["tip"] == "ses"]
    assert ses and np.frombuffer(ses[-1]["pcm"], "<i2").std() > 500


def test_rtl433_satiri():
    g = satir_coz('{"time":"2026-12-25 10:00:00","model":"Acurite-Tower","id":123,"channel":"A","temperature_C":21.5,'
                  '"humidity":40,"battery_ok":1,"freq":433.92,"rssi":-12.1}', 5.0)
    assert (g.kaynak, g.kimlik, g.ad, g.mhz, g.dbm) == ("sensor", "Acurite-Tower/123/A", "Acurite-Tower", 433.92, None)
    assert g.ek["olcumler"] == {"Sıcaklık": "21.5 °C", "Nem": "40 %", "Pil": "iyi"} and g.ek["goreli_db"] == -12.1
    assert satir_coz("bozuk", 1) is None and satir_coz("[1]", 1) is None and satir_coz('{"time":"x"}', 1) is None


def test_benzetim_deterministik():
    a, b = Benzetim(gercek_zaman=False), Benzetim(gercek_zaman=False)
    for c in (a, b):
        c.ac()
        c.ayarla(98_400_000, 240_000)
    assert np.array_equal(a.oku(4096), b.oku(4096))


class SahteDll:
    """librtlsdr'nin C arayüzünü taklit eder."""

    def __init__(self, adet=1, ac=0, okunan=None):
        self.cagri = []

        def kur(ad, deger):
            def f(*a):
                self.cagri.append((ad, *a[1:]))
                return deger
            setattr(self, f"rtlsdr_{ad}", f)

        for ad, deger in {"get_device_count": adet, "get_device_name": b"Sahte V4", "open": ac, "close": 0, "reset_buffer": 0,
                          "set_center_freq": 0, "set_sample_rate": 0, "set_tuner_gain_mode": 0, "set_tuner_gain": 0,
                          "set_agc_mode": 0, "set_freq_correction": 0}.items():
            kur(ad, deger)

        def kazanclar(_, liste):
            if liste is not None:
                liste[:] = [0, 144, 280, 496]
            return 4

        def oku(_, tampon, boy, n):
            self.cagri.append(("read_sync", boy))
            n._obj.value = boy if okunan is None else okunan
            tampon[:boy] = bytes([255, 0]) * (boy // 2)
            return 0

        self.iptal = threading.Event()

        def surekli(_, geri, baglam, adet, boy):
            i = 0
            while not self.iptal.wait(.001) and i != self.parca:
                geri((C.c_ubyte * boy)(*([i % 256] * boy)), boy, None)
                i += 1
            return 0

        def durdur(_):
            self.cagri.append(("cancel_async",))
            self.iptal.set()
            return 0

        self.parca = -1
        def acan(d_, _sira):
            self.cagri.append(("open",))
            if not ac:
                d_._obj.value = 1
            return ac

        self.rtlsdr_open = acan
        self.rtlsdr_get_tuner_gains, self.rtlsdr_read_sync = kazanclar, oku
        self.rtlsdr_read_async, self.rtlsdr_cancel_async = surekli, durdur


def test_usb_alici():
    d = SahteDll()
    c = RtlUsb(dll=d)
    c.ac()
    c.ayarla(1_090_000_000, 2_000_000)
    c.kazanc(30)
    iq = c.oku(10_000)
    assert c.ad == "Sahte V4" and ("set_tuner_gain", 280) in d.cagri and ("set_center_freq", 1_090_000_000) in d.cagri
    assert ("read_sync", 32768) in d.cagri and len(iq) == 10_000 and iq[0] == pytest.approx(1 - 1j)


def test_usb_akisi_kesintisizdir_ve_sirayla_kapanir():
    d = SahteDll()
    c = RtlUsb(dll=d)
    c.ac()
    c.akis()
    # Parça sınırlarına denk gelmeyen okumalar: her 8192 örnekte değer bir artmalı, hiç atlamamalı
    iq = np.concatenate([c.oku(5000) for _ in range(8)])
    beklenen = (np.arange(len(iq)) // 8192 - 127.5) / 127.5
    assert np.allclose(iq.real, beklenen, atol=1e-6)
    c.kapat()
    adlar = [x[0] for x in d.cagri]
    assert adlar.index("cancel_async") < adlar.index("close")


def test_usb_akisi_kesilince_hata_verir():
    d = SahteDll()
    d.parca = 1
    c = RtlUsb(dll=d)
    c.ac()
    c.akis()
    with pytest.raises(RadyoHatasi, match="kesildi"):
        c.oku(20_000)
    c.kapat()


def test_dll_hatasinin_nedeni_yazilir(monkeypatch, tmp_path):
    from digirad.radyo import cihaz

    (tmp_path / "rtlsdr.dll").write_bytes(b"MZ bozuk")
    monkeypatch.setattr(cihaz, "ARACLAR", tmp_path)
    with pytest.raises(CihazYok, match="bulundu ama açılamadı"):
        RtlUsb().ac()

    def eksik(yol):
        h = OSError("modül yok")
        h.winerror = 126
        raise h
    monkeypatch.setattr(cihaz.C, "CDLL", eksik)
    with pytest.raises(CihazYok, match="bütün .dll"):
        RtlUsb().ac()


def test_usb_hatalari():
    with pytest.raises(CihazYok, match="takılı değil"):
        RtlUsb(dll=SahteDll(adet=0)).ac()
    with pytest.raises(RadyoHatasi, match="Zadig"):
        RtlUsb(dll=SahteDll(ac=-3)).ac()
    c = RtlUsb(dll=SahteDll(okunan=10))
    c.ac()
    with pytest.raises(RadyoHatasi, match="kesildi"):
        c.oku(1000)
