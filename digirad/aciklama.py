"""Bağlantının ne işe yaradığını kısa tanıma çevirir ve tanımın neye dayandığını söyler."""

from __future__ import annotations

# Alan adı sonu -> tanım. Daha uzun eşleşme önce gelir.
ALANLAR = {
    "windowsupdate.com": "Windows güncellemesi", "update.microsoft.com": "Windows güncellemesi", "delivery.mp.microsoft.com": "Windows güncellemesi",
    "events.data.microsoft.com": "Windows kullanım verisi", "telemetry.microsoft.com": "Windows kullanım verisi", "vortex.data.microsoft.com": "Windows kullanım verisi",
    "wns.windows.com": "Windows bildirimleri", "msftconnecttest.com": "İnternet var mı denetimi", "msftncsi.com": "İnternet var mı denetimi",
    "smartscreen.microsoft.com": "Güvenlik denetimi", "wdcp.microsoft.com": "Virüs koruması", "wd.microsoft.com": "Virüs koruması", "login.microsoftonline.com": "Hesap girişi",
    "login.live.com": "Hesap girişi", "accounts.google.com": "Hesap girişi", "onedrive.com": "Bulut dosya eşitleme", "sharepoint.com": "Bulut dosya eşitleme", "dropbox.com": "Bulut dosya eşitleme",
    "dropboxapi.com": "Bulut dosya eşitleme", "drive.google.com": "Bulut dosya eşitleme", "icloud.com": "Apple iCloud", "office.com": "Microsoft Office", "office.net": "Microsoft Office",
    "office365.com": "Microsoft Office", "safebrowsing.googleapis.com": "Güvenlik denetimi", "safebrowsing.google.com": "Güvenlik denetimi", "mtalk.google.com": "Google bildirimleri",
    "googlevideo.com": "Video", "youtube.com": "Video", "nflxvideo.net": "Video", "netflix.com": "Video", "spotify.com": "Müzik", "scdn.co": "Müzik",
    "doubleclick.net": "Reklam ve ölçüm", "googlesyndication.com": "Reklam ve ölçüm", "google-analytics.com": "Reklam ve ölçüm", "googletagmanager.com": "Reklam ve ölçüm",
    "adnxs.com": "Reklam ve ölçüm", "criteo.com": "Reklam ve ölçüm", "scorecardresearch.com": "Reklam ve ölçüm", "app-measurement.com": "Reklam ve ölçüm",
    "whatsapp.net": "Anlık ileti", "whatsapp.com": "Anlık ileti", "telegram.org": "Anlık ileti", "discord.com": "Anlık ileti", "discord.gg": "Anlık ileti", "slack.com": "Anlık ileti",
    "github.com": "Yazılım geliştirme", "githubusercontent.com": "Yazılım geliştirme", "pypi.org": "Yazılım geliştirme", "npmjs.org": "Yazılım geliştirme",
    "anthropic.com": "Yapay zekâ", "claude.ai": "Yapay zekâ", "openai.com": "Yapay zekâ", "chatgpt.com": "Yapay zekâ",
    "anydesk.com": "Uzaktan erişim", "teamviewer.com": "Uzaktan erişim", "rustdesk.com": "Uzaktan erişim", "ngrok.io": "Uzaktan erişim tüneli", "ngrok-free.app": "Uzaktan erişim tüneli",
    "trycloudflare.com": "Uzaktan erişim tüneli", "duckdns.org": "Ev bağlantısına verilen değişken ad", "no-ip.org": "Ev bağlantısına verilen değişken ad", "ddns.net": "Ev bağlantısına verilen değişken ad",
    "digicert.com": "Sertifika denetimi", "lencr.org": "Sertifika denetimi", "pki.goog": "Sertifika denetimi", "sectigo.com": "Sertifika denetimi", "globalsign.com": "Sertifika denetimi",
    "pool.ntp.org": "Saat ayarı", "time.windows.com": "Saat ayarı",
}
KAPILAR = {
    ("tcp", 21): "Dosya aktarımı (FTP)", ("tcp", 22): "Uzak komut satırı (SSH)", ("tcp", 23): "Şifresiz uzak komut satırı (Telnet)", ("tcp", 25): "E-posta", ("tcp", 80): "Şifresiz web", ("tcp", 110): "E-posta",
    ("tcp", 143): "E-posta", ("tcp", 443): "Şifreli web", ("udp", 443): "Şifreli web (QUIC)", ("tcp", 445): "Dosya paylaşımı", ("tcp", 465): "E-posta", ("tcp", 587): "E-posta", ("tcp", 853): "Şifreli ad sorgusu",
    ("tcp", 53): "Ad sorgusu (DNS)", ("udp", 53): "Ad sorgusu (DNS)", ("udp", 123): "Saat ayarı", ("tcp", 993): "E-posta", ("tcp", 995): "E-posta", ("tcp", 1883): "Akıllı cihaz iletisi (MQTT)",
    ("tcp", 8883): "Akıllı cihaz iletisi (MQTT)", ("tcp", 3389): "Uzak masaüstü", ("udp", 3389): "Uzak masaüstü", ("tcp", 5222): "Anlık ileti", ("tcp", 5228): "Google bildirimleri", ("udp", 3478): "Sesli veya görüntülü görüşme",
    ("udp", 19302): "Sesli veya görüntülü görüşme", ("udp", 500): "VPN", ("udp", 4500): "VPN", ("udp", 1194): "VPN", ("udp", 51820): "VPN", ("tcp", 554): "Kamera görüntüsü (RTSP)", ("tcp", 8080): "Şifresiz web", ("tcp", 5900): "Uzak masaüstü (VNC)",
}


def tanimla(ad: str | None, port: int, protokol: str = "tcp") -> tuple[str, str]:
    """(tanım, dayanak). Dayanak yalnızca port ise tanım bir tahmindir."""
    parcalar = (ad or "").lower().rstrip(".").split(".")
    for i in range(len(parcalar) - 1):
        if t := ALANLAR.get(".".join(parcalar[i:])):
            return t, "site adından"
    if t := KAPILAR.get((protokol, port)):
        return t, "porttan, tahmin"
    return f"{protokol.upper()} {port}", "bilinmiyor"
