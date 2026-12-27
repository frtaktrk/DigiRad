"""Gerçek Bluetooth donanımıyla 15 saniyelik deneme. Ad ve adres yazdırmaz."""

import asyncio
from collections import Counter

from digirad.ble import BleKaynagi
from digirad.eslesmis import eslesmis_cihazlar


async def ana() -> None:
    liste, haller = [], []
    gorev = asyncio.create_task(BleKaynagi().calistir(liste.append, lambda h, m: haller.append(h)))
    await asyncio.sleep(15)
    gorev.cancel()
    es = await eslesmis_cihazlar()
    guc = [g.dbm for g in liste if g.dbm]
    print(f"{len(liste)} paket, {len({g.kimlik for g in liste})} adres, {min(guc)}..{max(guc)} dBm, durum {haller}")
    print("Türler:", Counter(g.ek.get("tur") for g in {g.kimlik: g for g in liste}.values()))
    print("Üreticiler:", Counter(g.ek.get("uretici") for g in {g.kimlik: g for g in liste}.values()))
    print(f"Eşleşmiş: {len(es)}, bağlı: {sum(e['bagli'] for e in es)}")
    assert liste


asyncio.run(ana())
