"""Gerçek WiFi donanımıyla kısa deneme. Ağ adlarını yazdırmaz."""

from digirad.wifi import gozleme_cevir, tara_ve_oku

liste = sorted((gozleme_cevir(b) for b in tara_ve_oku()), key=lambda g: -(g.dbm or -999))
print(f"{len(liste)} yayın")
for g in liste:
    e = {k: v for k, v in g.ek.items() if k not in ("uretici", "model", "cihaz_adi")}
    print(f"{g.dbm} dBm  kanal {g.kanal}  {g.mhz:.0f} MHz  {'adlı' if g.ad else 'gizli'}  {e}")
assert liste, "Hiç yayın duyulmadı"
