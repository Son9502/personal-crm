"""Rebuild src/crm/data/cities.tsv.gz, the city list behind "type a city" time zones.

From GeoNames (https://www.geonames.org, CC BY 4.0): every place with a population over
15,000, with its region and country names. Download into one folder, then run:

    curl -LO https://download.geonames.org/export/dump/cities15000.zip && unzip cities15000.zip
    curl -LO https://download.geonames.org/export/dump/admin1CodesASCII.txt
    curl -LO https://download.geonames.org/export/dump/countryInfo.txt
    python ops/build-cities.py <that folder>

Output, one city per line, biggest first: name, ASCII name, region, region code, country,
country code, population, time zone. Carmen reads it on this Mac; nothing is looked up online.
"""

from __future__ import annotations

import csv
import gzip
import sys
from pathlib import Path

SHORT = {"United States": "US", "United Kingdom": "UK"}
OUT = Path(__file__).resolve().parent.parent / "src" / "crm" / "data" / "cities.tsv.gz"


def main(folder: str) -> None:
    src = Path(folder)
    countries = {}
    for line in (src / "countryInfo.txt").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            f = line.split("\t")
            countries[f[0]] = SHORT.get(f[4], f[4])
    regions = {}
    for line in (src / "admin1CodesASCII.txt").read_text(encoding="utf-8").splitlines():
        f = line.split("\t")
        if len(f) >= 2:
            regions[f[0]] = f[1]
    rows = []
    with open(src / "cities15000.txt", encoding="utf-8") as fh:
        for f in csv.reader(fh, delimiter="\t", quoting=csv.QUOTE_NONE):
            name, ascii_name, cc, admin1, population, zone = f[1], f[2], f[8], f[10], f[14], f[17]
            if not zone or cc not in countries:
                continue
            rows.append((name, ascii_name, regions.get(f"{cc}.{admin1}", ""), admin1, countries[cc], cc,
                         int(population or 0), zone))
    rows.sort(key=lambda r: (-r[6], r[0]))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    text = "".join("\t".join(map(str, r)) + "\n" for r in rows)
    with gzip.GzipFile(OUT, "wb", mtime=0) as gz:   # mtime 0: the same input gives the same file
        gz.write(text.encode("utf-8"))
    print(f"{len(rows)} cities -> {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python ops/build-cities.py <folder with the GeoNames files>")
    main(sys.argv[1])
