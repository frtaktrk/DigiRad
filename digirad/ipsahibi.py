"""IP adresini internete duyuran ağ ve o ağın ülkesi. Yerel listeden bulunur, ağa sorgu gönderilmez.

Bu, adresin kayıtlı sahibi veya sunucunun yeri olmayabilir: örneğin bir operatörün içine kurulmuş içerik sunucusu o operatörün ağında görünür.
Liste: iptoasn.com (PDDL 1.0), duman/ipsahibi_guncelle.py ile yenilenir.
"""

from __future__ import annotations

import ipaddress
from functools import lru_cache
from pathlib import Path

import numpy as np


@lru_cache(maxsize=1)
def _liste() -> tuple[list[str], dict[int, tuple]]:
    with np.load(Path(__file__).parent / "ipsahibi.npz") as d:
        return d["adlar"].tobytes().decode().split("\n"), {s: (d[f"bas{s}"], d[f"son{s}"], d[f"no{s}"]) for s in (4, 6)}


@lru_cache(maxsize=8192)
def ag_bul(ip: str) -> tuple[str | None, str | None]:
    """(ağın adı, ülke kodu); bilinmiyorsa (None, None)."""
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return None, None
    a = getattr(a, "ipv4_mapped", None) or a
    adlar, aralar = _liste()
    bas, son, no = aralar[a.version]
    n = bas.dtype.type(int(a) >> (0 if a.version == 4 else 64))
    i = int(np.searchsorted(bas, n, "right")) - 1
    if i < 0 or n > son[i]:
        return None, None
    ulke, _, ad = adlar[no[i]].partition("\t")
    return ad or None, ulke or None
