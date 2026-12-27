"""digirad/ipsahibi.npz dosyasını iptoasn.com listesinden (PDDL 1.0, kamu malı) yeniler; yalnızca geliştirme sırasında.

Kullanım: uv run python -m duman.ipsahibi_guncelle [indirilmiş ip2asn-combined.tsv.gz]
"""

import gzip
import io
import ipaddress
import re
import sys
import urllib.request
from pathlib import Path

import numpy as np

ADRES = "https://iptoasn.com/data/ip2asn-combined.tsv.gz"


def ad_duzelt(d: str) -> str:
    """'AKAMAI-ASN1 Akamai International B.V.' ve 'BBIL-AP - BHARTI Airtel Ltd.' -> yalnızca okunur ad."""
    kod, _, kalan = d.partition(" ")
    kalan = kalan.removeprefix("- ").strip()
    kodlu = re.fullmatch(r"[A-Z0-9_.\-]+", kod) and (re.search(r"[-_0-9]", kod) or len(kod) > 3)
    return re.sub(r"\s+", " ", kalan if kalan and kodlu else d).strip()[:60]


def main() -> None:
    ham = Path(sys.argv[1]).read_bytes() if len(sys.argv) > 1 else urllib.request.urlopen(
        urllib.request.Request(ADRES, headers={"User-Agent": "python"}), timeout=90).read()
    adlar, no = [""], {}
    satirlar: dict[int, list] = {4: [], 6: []}
    for s in gzip.open(io.BytesIO(ham), "rt", encoding="utf-8", errors="replace"):
        bas, son, asn, ulke, d = s.rstrip("\n").split("\t", 4)
        if asn == "0":
            continue
        kim = f"{ulke if re.fullmatch('[A-Z]{2}', ulke) else ''}\t{ad_duzelt(d)}"
        if kim not in no:
            no[kim] = len(adlar)
            adlar.append(kim)
        a, b = ipaddress.ip_address(bas), ipaddress.ip_address(son)
        l, kay = satirlar[a.version], 0 if a.version == 4 else 64  # genel yönlendirmede IPv6 blokları /64'ten küçük olmaz
        x, y = int(a) >> kay, int(b) >> kay
        if l and l[-1][2] == no[kim] and l[-1][1] + 1 == x:
            l[-1][1] = y
        elif not l or x > l[-1][1]:
            l.append([x, y, no[kim]])
    cikti = {"adlar": np.frombuffer("\n".join(adlar).encode(), np.uint8)}
    for s, tur in ((4, np.uint32), (6, np.uint64)):
        cikti[f"bas{s}"] = np.array([x[0] for x in satirlar[s]], tur)
        cikti[f"son{s}"] = np.array([x[1] for x in satirlar[s]], tur)
        cikti[f"no{s}"] = np.array([x[2] for x in satirlar[s]], np.uint32)
    yol = Path(__file__).resolve().parents[1] / "digirad" / "ipsahibi.npz"
    np.savez_compressed(yol, **cikti)
    print({s: len(l) for s, l in satirlar.items()}, len(adlar), "ağ", yol.stat().st_size, "bayt")


if __name__ == "__main__":
    main()
