"""IP adresinin hangi büyük işletmeciye ait olduğunu yerel listeden bulur. Ağa sorgu göndermez.

Liste sağlayıcıların yayımladığı aralıklardan derlenir: duman/isletmeci_guncelle.py
"""

from __future__ import annotations

import ipaddress
import json
from bisect import bisect_right
from functools import lru_cache
from pathlib import Path

from .ipsahibi import ag_bul

KISA = ("Akamai", "Amazon", "Anthropic", "Apple", "Cloudflare", "Fastly", "GitHub", "Google", "Meta", "Microsoft", "Telegram")


@lru_cache(maxsize=1)
def _aralar() -> dict[int, tuple[list[int], list[tuple[int, str]]]]:
    ham: dict[int, list[tuple[int, int, str]]] = {4: [], 6: []}
    for ad, aglar in json.loads((Path(__file__).parent / "isletmeciler.json").read_text(encoding="utf-8")).items():
        for a in map(ipaddress.ip_network, aglar):
            ham[a.version].append((int(a.network_address), int(a.broadcast_address), ad))
    return {s: ([x[0] for x in sorted(l)], [x[1:] for x in sorted(l)]) for s, l in ham.items()}


def kim_bul(ip: str) -> tuple[str | None, str | None]:
    """(şirket veya ağ adı, ağın ülkesi). Büyük şirketlerin ağ adları kısa adlarında birleşir."""
    ag, ulke = ag_bul(ip)
    if sirket := isletmeci_bul(ip):
        return sirket, ulke
    kisa = next((s for s in KISA if ag and ag.lower().startswith(s.lower())), None)
    return kisa or ag, ulke


@lru_cache(maxsize=4096)
def isletmeci_bul(ip: str) -> str | None:
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return None
    a = getattr(a, "ipv4_mapped", None) or a
    baslar, uclar = _aralar()[a.version]
    i = bisect_right(baslar, int(a)) - 1
    return uclar[i][1] if i >= 0 and int(a) <= uclar[i][0] else None
