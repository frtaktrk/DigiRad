"""Windows'la eşleşmiş Bluetooth cihazlarını listeler."""

from __future__ import annotations

import logging

gunluk = logging.getLogger(__name__)


async def eslesmis_cihazlar() -> list[dict]:
    try:
        from winrt.windows.devices.bluetooth import (
            BluetoothConnectionStatus, BluetoothDevice, BluetoothLEDevice)
        from winrt.windows.devices.enumeration import DeviceInformation

        bulunan: dict[str, bool] = {}
        for tur in (BluetoothDevice, BluetoothLEDevice):
            secici = tur.get_device_selector_from_pairing_state(True)
            for bilgi in await DeviceInformation.find_all_async_aqs_filter(secici):
                cihaz = await tur.from_id_async(bilgi.id)
                bagli = bool(cihaz) and cihaz.connection_status == BluetoothConnectionStatus.CONNECTED
                ad = bilgi.name or "Adsız cihaz"
                bulunan[ad] = bulunan.get(ad, False) or bagli
        return [{"ad": ad, "bagli": bulunan[ad]} for ad in sorted(bulunan, key=str.casefold)]
    except Exception:
        gunluk.warning("Eşleşmiş Bluetooth cihazları okunamadı", exc_info=True)
        return []
