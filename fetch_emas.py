import json
import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
URL = "https://galeri24.co.id/harga-emas"
API = "https://logam-mulia-api.iamutaki.workers.dev/api/prices/"
SECTIONS = {"antam": "ANTAM", "ubs": "UBS", "galeri24": "GALERI 24"}
MONTHS = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.parts.append(data.strip())


def parse(html):
    parser = Text()
    parser.feed(html)
    text = re.sub(r"\s+", " ", " ".join(parser.parts))
    prices, found = {}, []
    for key, name in SECTIONS.items():
        head = re.search(rf"Harga {name} Berat Harga Jual Harga Buyback", text)
        if not head:
            raise SystemExit(f"Section not found: {name}")
        body = text[head.end():].split("Diperbarui")[0]
        row = re.search(r"(?<![\d.])1 Rp ?([\d.]+) Rp ?([\d.]+)", body)
        if not row:
            raise SystemExit(f"1 gram row not found: {name}")
        jual, back = (int(x.replace(".", "")) for x in row.groups())
        if not (500000 < back <= jual < 20000000):
            raise SystemExit(f"Unreasonable price: {name} {jual} {back}")
        prices[key] = {"jual": jual, "buyback": back}
        stamps = re.findall(r"Diperbarui \w+, (\d{1,2}) (\w+) (\d{4})", text[:head.start()])
        if not stamps:
            raise SystemExit(f"Update date not found: {name}")
        day, month, year = stamps[-1]
        found.append(f"{year}-{MONTHS.index(month) + 1:02d}-{int(day):02d}")
    return prices, min(found)


def download(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8")


def parse_api(body):
    rows = json.loads(body)["data"]
    prices, found = {}, []
    for key, name in SECTIONS.items():
        matches = [
            r for r in rows
            if str(r.get("materialType", "")).upper().replace(" ", "") == name.replace(" ", "")
            and float(r.get("weight", 0)) == 1
            and r.get("material", "gold") == "gold"
        ]
        if not matches:
            raise ValueError(f"Brand not found: {name}")
        row = max(matches, key=lambda r: r["recordedDate"])
        jual, back = int(row["sellPrice"]), int(row["buybackPrice"])
        if not (500000 < back <= jual < 20000000):
            raise ValueError(f"Unreasonable price: {name} {jual} {back}")
        prices[key] = {"jual": jual, "buyback": back}
        found.append(row["recordedDate"][:10])
    return prices, min(found)


SOURCES = [
    ("galeri24.co.id", URL, parse),
    ("logam-mulia-api galeri24", API + "galeri24", parse_api),
    ("logam-mulia-api pegadaian", API + "pegadaian", parse_api),
]


def main():
    path = ROOT / "data.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    last_date = data.get("tanggal_emas", data["tanggal"])
    for name, url, reader in SOURCES:
        try:
            prices, date = reader(download(url))
            if date < last_date:
                raise ValueError(f"Stale data: {date}")
            for key, new in prices.items():
                old = data["harga"][key]["jual"]
                if abs(new["jual"] - old) / old > 0.15:
                    raise ValueError(f"Price jump too large: {key}")
        except (Exception, SystemExit) as error:
            print(f"FAILED {name}: {error}")
            continue
        data["harga"].update(prices)
        data["tanggal_emas"] = date
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(f"OK {name} {date} {prices}")
        return
    raise SystemExit("All sources failed, keeping previous prices")


if __name__ == "__main__":
    main()
