#!/usr/bin/env python3
"""
fetch_lpg.py
Mengambil harga LPG (3 kg subsidi + Bright Gas 5,5 kg & 12 kg nonsubsidi)
dari sumber berita yang merujuk data Pertamina / ESDM.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

# ====================== KONFIGURASI ======================
DATA_FILE = Path("data.json")
TODAY = datetime.now().strftime("%Y-%m-%d")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

# Produk yang dilacak (harga acuan wilayah Jawa / nasional)
PRODUCTS = {
    "lpg_3kg": {
        "label": "LPG 3 kg (HET pangkalan)",
        "aliases": [
            r"lpg\s*3\s*kg",
            r"elpiji\s*3\s*kg",
            r"tabung\s*3\s*kg",
            r"3\s*kg.*?het",
            r"het.*?3\s*kg",
        ],
        "range": (15_000, 25_000),
        "expected": 19_000,
    },
    "lpg_5_5kg": {
        "label": "Bright Gas 5,5 kg (agen Jawa)",
        "aliases": [
            r"bright\s*gas\s*5[.,]?5\s*kg",
            r"5[.,]?5\s*kg",
            r"lpg\s*5[.,]?5\s*kg",
            r"elpiji\s*5[.,]?5",
        ],
        "range": (90_000, 130_000),
        "expected": 107_000,
    },
    "lpg_12kg": {
        "label": "Bright Gas 12 kg (agen Jawa)",
        "aliases": [
            r"bright\s*gas\s*12\s*kg",
            r"lpg\s*12\s*kg",
            r"elpiji\s*12\s*kg",
            r"12\s*kg.*?non.?subsidi",
            r"non.?subsidi.*?12\s*kg",
        ],
        "range": (200_000, 280_000),
        "expected": 230_000,
    },
}

REQUIRED = {"lpg_3kg", "lpg_12kg"}
MAX_CHANGE_PCT = 20

# ====================== HELPER ======================
class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text = []
        self._skip = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self._skip = True

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self._skip = False

    def handle_data(self, data):
        if not self._skip:
            self.text.append(data)

    def get_text(self):
        return " ".join(self.text)


def download(url: str, timeout: int = 18) -> str | None:
    try:
        req = Request(url, headers={"User-Agent": USER_AGENT})
        with urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    except (URLError, HTTPError, TimeoutError, Exception) as e:
        print(f"  [GAGAL] {url} → {e}")
        return None


def clean_price(text: str) -> int | None:
    if not text:
        return None
    t = text.strip().replace("Rp", "").replace("rp", "").strip()
    # 230.000 → 230000 | 19.000 → 19000
    t = t.replace(".", "").replace(",", "")
    try:
        val = int(re.sub(r"[^\d]", "", t))
        if 10_000 < val < 500_000:
            return val
    except ValueError:
        pass
    return None


def extract_prices(text: str) -> dict[str, int]:
    text = re.sub(r"\s+", " ", text.lower())
    found: dict[str, int] = {}

    for key, meta in PRODUCTS.items():
        for alias in meta["aliases"]:
            patterns = [
                # alias ... Rp 230.000
                rf"{alias}[^0-9]{{0,50}}rp?\s*([\d.]+)",
                # Rp 230.000 ... alias
                rf"rp?\s*([\d.]+)[^0-9]{{0,40}}{alias}",
                # alias ... 230.000
                rf"{alias}[^0-9]{{0,30}}([\d]{{2,3}}[.,]\d{{3}})",
            ]
            for pat in patterns:
                m = re.search(pat, text, re.IGNORECASE)
                if m:
                    price = clean_price(m.group(1))
                    if price and meta["range"][0] <= price <= meta["range"][1]:
                        found[key] = price
                        break
            if key in found:
                break

    return found


# ====================== SUMBER ======================
SOURCES = [
    {
        "name": "Industry.co.id",
        "url": "https://www.industry.co.id/read/160822/harga-lpg-dan-gas-alam-dunia-hari-ini-16-desember-2026-lpg-3-kg-tetap-rp19000",
        "priority": 1,
    },
    {
        "name": "CNBC Indonesia",
        "url": "https://www.cnbcindonesia.com/news/20261207085632-4-791562/daftar-harga-lpg-3-kg-55-kg-12-kg-di-agen-resmi-per-7-desember-2026",
        "priority": 2,
    },
    {
        "name": "Kompas",
        "url": "https://www.kompas.com/tren/read/2026/12/01/110000865/berlaku-per-1-desember-2026-ini-daftar-harga-lpg-5-5-kg-dan-12-kg",
        "priority": 3,
    },
]


def fetch_from_source(source: dict) -> dict | None:
    print(f"→ Mencoba sumber: {source['name']}")
    html = download(source["url"])
    if not html:
        return None

    parser = TextExtractor()
    parser.feed(html)
    text = parser.get_text()

    prices = extract_prices(text)
    if len(prices) >= 2:
        return {
            "prices": prices,
            "source_name": source["name"],
            "source_url": source["url"],
        }
    print(f"  [INFO] Hanya menemukan {len(prices)} harga, dilewati")
    return None


# ====================== VALIDASI ======================
def validate(
    new_prices: dict[str, int],
    old_prices: dict | None,
) -> tuple[bool, list[str]]:
    errors: list[str] = []

    for key, val in new_prices.items():
        meta = PRODUCTS.get(key)
        if not meta:
            continue
        low, high = meta["range"]
        if not (low <= val <= high):
            errors.append(f"{key}: {val:,} di luar rentang wajar ({low:,}–{high:,})")

    if old_prices:
        for key, new_val in new_prices.items():
            old_val = old_prices.get(key)
            if isinstance(old_val, dict):
                old_val = old_val.get("harga")
            if not isinstance(old_val, (int, float)) or old_val <= 0:
                continue
            change = abs(new_val - old_val) / old_val * 100
            if change > MAX_CHANGE_PCT:
                errors.append(
                    f"{key}: perubahan {change:.1f}% "
                    f"(dari {old_val:,.0f} → {new_val:,}) terlalu besar"
                )

    return len(errors) == 0, errors


# ====================== MAIN ======================
def main() -> None:
    print("=" * 55)
    print(f"Fetch Harga LPG - {TODAY}")
    print("=" * 55)

    if not DATA_FILE.exists():
        print("data.json tidak ditemukan!")
        sys.exit(1)

    with open(DATA_FILE, encoding="utf-8") as f:
        data = json.load(f)

    old_block = data.get("lpg") or {}
    old_prices = old_block.get("harga") if isinstance(old_block, dict) else {}

    result = None
    for source in sorted(SOURCES, key=lambda x: x["priority"]):
        result = fetch_from_source(source)
        if result:
            break

    if not result:
        print("\n[GAGAL] Tidak ada sumber yang berhasil diambil.")
        sys.exit(1)

    new_prices = result["prices"]
    print(f"\nBerhasil dari: {result['source_name']}")
    for k, v in sorted(new_prices.items()):
        label = PRODUCTS.get(k, {}).get("label", k)
        print(f"  {label}: Rp {v:,}")

    missing = REQUIRED - set(new_prices)
    if missing:
        print(f"\n[GAGAL] Produk wajib hilang: {', '.join(sorted(missing))}")
        sys.exit(1)

    ok, errors = validate(new_prices, old_prices if isinstance(old_prices, dict) else None)
    if not ok:
        print("\n[PERINGATAN] Validasi gagal:")
        for e in errors:
            print(f"  - {e}")
        print("Data TIDAK diupdate. Periksa manual.")
        sys.exit(1)

    detail = {}
    for key, harga in new_prices.items():
        meta = PRODUCTS.get(key, {})
        detail[key] = {
            "harga": harga,
            "label": meta.get("label", key),
            "satuan": "per tabung",
        }

    highlight = {
        "lpg_3kg": new_prices.get("lpg_3kg"),
        "lpg_12kg": new_prices.get("lpg_12kg"),
    }

    data["lpg"] = {
        "harga": {k: detail[k]["harga"] for k in sorted(new_prices)},
        "detail": detail,
        "highlight": {k: v for k, v in highlight.items() if v},
        "tanggal": TODAY,
        "diperbarui": TODAY,
        "sumber": result["source_name"],
        "sumber_url": result["source_url"],
        "validated": True,
        "jumlah_produk": len(new_prices),
        "catatan": (
            "LPG 3 kg = HET pangkalan (harga pengecer bisa lebih tinggi). "
            "Bright Gas 5,5 kg & 12 kg = harga agen wilayah Jawa/Bali/NTB."
        ),
    }

    # Kompatibilitas struktur lama
    if "harga" not in data:
        data["harga"] = {}
    data["harga"]["lpg_3kg"] = new_prices.get("lpg_3kg")
    data["harga"]["lpg_12kg"] = new_prices.get("lpg_12kg")
    if "lpg_5_5kg" in new_prices:
        data["harga"]["lpg_5_5kg"] = new_prices["lpg_5_5kg"]

    data["tanggal_lpg"] = TODAY

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print("\n[SUKSES] data.json berhasil diupdate.")
    print(f"Sumber  : {result['source_name']}")
    print(f"Produk  : {len(new_prices)}")


if __name__ == "__main__":
    main()
