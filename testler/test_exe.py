import pytest

from digirad import lisans, pencere
from digirad.yollar import ev_bul


def test_veri_klasoru_yazilamazsa_kullanici_klasorune_gecer(tmp_path):
    assert ev_bul(tmp_path, tmp_path / "yedek") == tmp_path
    assert ev_bul(tmp_path / "olmayan", tmp_path / "yedek") == tmp_path / "yedek"


def test_lisans_onayi_metne_baglidir(tmp_path):
    veri = tmp_path / "veri"
    assert not lisans.onayli(veri, "metin")
    lisans.onayla(veri, "metin\n")
    assert lisans.onayli(veri, "metin\r\n") and not lisans.onayli(veri, "değişmiş metin")
    (veri / lisans.DOSYA).write_text("[]", encoding="utf-8")
    assert not lisans.onayli(veri, "metin\n")


def test_lisans_metni_okunur():
    assert lisans.metin().startswith("DigiRad Son Kullanıcı Lisans Anlaşması\n")


def _dugmeler(w):
    for c in w.winfo_children():
        if c.winfo_class() in ("Button", "Checkbutton"):
            yield c.cget("text"), c
        yield from _dugmeler(c)


@pytest.mark.parametrize("adimlar,beklenen", [
    (["Kabul et ve aç", "Vazgeç"], False),  # kutu işaretlenmeden kabul düğmesi hiçbir şey yapmaz
    (["Anlaşmayı okudum ve kabul ediyorum", "Kabul et ve aç"], True),
    (["Anlaşmayı okudum ve kabul ediyorum"] * 2 + ["Kabul et ve aç", "Vazgeç"], False)])
def test_lisans_kutu_isaretlenmeden_kabul_edilmez(monkeypatch, adimlar, beklenen):
    def dongu(p):
        d = dict(_dugmeler(p))
        for ad in adimlar:
            p.update()
            assert p.state() == "normal", "pencere erken kapandı"
            d[ad].invoke()

    monkeypatch.setattr(pencere.tk.Tk, "mainloop", dongu)
    assert pencere.lisans_sor("Başlık\nmetin") is beklenen
