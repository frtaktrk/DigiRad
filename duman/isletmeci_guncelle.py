"""digirad/isletmeciler.json dosyasını sağlayıcıların yayımladığı aralıklardan yeniler (yalnızca geliştirme sırasında).

Kullanım: uv run python -m duman.isletmeci_guncelle
Yalnızca genel aralık listelerini ve aşağıdaki sabit adreslerin kayıt sahibini sorar; bu bilgisayarın bağlantılarını göndermez.
"""

import ipaddress
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ARIN, RIPE = "https://rdap.arin.net/registry/ip/", "https://rdap.db.ripe.net/ip/"
# Kayıt sahibi -> (kayıt kurumu, bloğun içindeki bir adres, kayıtta geçmesi gereken söz)
KAYITLAR = [
    *(("Microsoft", ARIN, ip, "microsoft") for ip in (
        "13.64.0.0", "20.33.0.0", "40.64.0.0", "40.74.0.0", "52.96.0.0", "52.112.0.0", "52.120.0.0", "52.145.0.0", "52.224.0.0",
        "104.40.0.0", "150.171.0.0", "204.79.195.0", "2603:1000::", "2620:1ec::")),
    *(("Microsoft", RIPE, ip, "microsoft") for ip in ("51.104.0.0", "51.124.0.0", "51.136.0.0")),
    ("Anthropic", ARIN, "160.79.104.0", "anthropic"),
    ("Apple", ARIN, "17.0.0.0", "apple"),
    ("Meta", ARIN, "157.240.0.0", "facebook"), ("Meta", RIPE, "31.13.24.0", "facebook"), ("Meta", ARIN, "2a03:2880::", "facebook"),
    ("Fastly", ARIN, "151.101.0.0", "fastly"), ("Fastly", ARIN, "199.232.0.0", "fastly"),
    ("GitHub", ARIN, "140.82.112.0", "github"), ("GitHub", RIPE, "185.199.108.0", "github"),
    *(("Akamai", ARIN, ip, "akamai") for ip in ("23.32.0.0", "23.192.0.0", "104.64.0.0", "184.24.0.0", "96.16.0.0")),
    *(("Akamai", RIPE, ip, "akamai") for ip in ("2.16.0.0", "95.100.0.0")),
    ("Telegram", RIPE, "149.154.160.0", "telegram"),
]


def al(adres: str) -> str:
    istek = urllib.request.Request(adres, headers={"User-Agent": "python", "Accept": "*/*"})
    with urllib.request.urlopen(istek, timeout=12) as y:
        return y.read().decode()


def kayit(k):
    ad, kurum, ip, soz = k
    try:
        for deneme in range(4):
            try:
                metin = al(kurum + ip)
                break
            except OSError:  # kurumlar sık sorguda bağlantıyı kesiyor
                if deneme == 3:
                    raise
                time.sleep(1 + deneme)
        d = json.loads(metin)
        if soz not in metin.lower():
            return ad, ip, [], "sahibi farklı: " + str(d.get("name"))
        aglar = ipaddress.summarize_address_range(*(ipaddress.ip_address(d[a].split("/")[0]) for a in ("startAddress", "endAddress")))
        return ad, ip, list(aglar), None
    except (OSError, ValueError, KeyError) as h:
        return ad, ip, [], f"alınamadı: {type(h).__name__}"


def main() -> None:
    aglar: dict[str, list] = {}
    for u in ("ips-v4", "ips-v6"):
        aglar.setdefault("Cloudflare", []).extend(map(ipaddress.ip_network, al(f"https://www.cloudflare.com/{u}").split()))
    for k in json.loads(al("https://www.gstatic.com/ipranges/goog.json"))["prefixes"]:
        aglar.setdefault("Google", []).append(ipaddress.ip_network(k.get("ipv4Prefix") or k["ipv6Prefix"]))
    aws = json.loads(al("https://ip-ranges.amazonaws.com/ip-ranges.json"))
    aglar["Amazon"] = [ipaddress.ip_network(k["ip_prefix"]) for k in aws["prefixes"]] + [
        ipaddress.ip_network(k["ipv6_prefix"]) for k in aws["ipv6_prefixes"]]
    with ThreadPoolExecutor(2) as h:
        for ad, ip, liste, hata in h.map(kayit, KAYITLAR):
            print(f"{ad:10} {ip:16} {hata or ', '.join(map(str, liste))}")
            aglar.setdefault(ad, []).extend(liste)
    cikti = {ad: [str(a) for s in (4, 6) for a in ipaddress.collapse_addresses(x for x in liste if x.version == s)]
             for ad, liste in sorted(aglar.items())}
    yol = Path(__file__).resolve().parents[1] / "digirad" / "isletmeciler.json"
    yol.write_text(json.dumps(cikti, separators=(",", ":")), encoding="utf-8")
    print({ad: len(l) for ad, l in cikti.items()}, yol.stat().st_size, "bayt")


if __name__ == "__main__":
    main()
