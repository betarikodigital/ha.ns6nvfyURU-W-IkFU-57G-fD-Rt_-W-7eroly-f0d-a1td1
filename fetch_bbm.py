#!/usr/bin/env python3
"""
fetch_bbm.py
Mengambil harga BBM Pertamina (zona Jakarta/Jawa) secara otomatis
dengan validasi sumber dan menyimpan informasi sumber.
"""

import json
import re
import sys
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

# ====================== KONFIGURASI ======================
DATA_FILE = Path("data.json")
TODAY = datetime.now().strftime("%Y-%m-%d")

# Rentang harga wajar (zona Jakarta) - update manual jika ada lonjakan besar
PRICE_RANGE = {
    "pertalite": (9000, 12000),
    "pertamax": (14000, 18000),
    "pertamax_turbo": (17000, 23000),
    "dexlite": (20000, 28000),
    "pertamina_dex": (22000, 30000),
}

# Maksimal perubahan yang diizinkan tanpa review manual (%)
MAX_CHANGE_PCT = 20

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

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


def download(url: str, timeout: int = 15) -> str | None:
    try:
        req = Request(url, headers={"User-Agent": USER_AGENT})
        with urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    except (URLError, HTTPError, TimeoutError, Exception) as e:
        print(f"  [GAGAL] {url} → {e}")
        return None


def clean_price(text: str) -> int | None:
    """Ambil angka harga dari teks seperti 'Rp 15.950' atau '15950'"""
    if not text:
        return None
    # Hapus 'Rp', spasi, titik ribuan
    cleaned = re.sub(r"[^\d]", "", text.replace(".", "").replace(",", ""))
    try:
        val = int(cleaned)
        return val if 5000 < val < 50000 else None
    except ValueError:
        return None


def extract_prices_from_text(text: str) -> dict:
    """Ekstrak harga BBM dari teks artikel"""
    text = text.lower()
    prices = {}

    patterns = {
        "pertalite": [
            r"pertalite[:\s]*rp[.\s]*([\d.]+)",
            r"pertalite.*?([\d]{2}\.?\d{3})",
        ],
        "pertamax": [
            r"pertamax[:\s]*(?:ron\s*92)?[:\s]*rp[.\s]*([\d.]+)",
            r"pertamax\s*\(ron\s*92\)[:\s]*rp[.\s]*([\d.]+)",
            r"pertamax[:\s]*rp[.\s]*([\d.]+)",
        ],
        "pertamax_turbo": [
            r"pertamax\s*turbo[:\s]*rp[.\s]*([\d.]+)",
            r"turbo[:\s]*rp[.\s]*([\d.]+)",
        ],
        "dexlite": [
            r"dexlite[:\s]*rp[.\s]*([\d.]+)",
        ],
        "pertamina_dex": [
            r"pertamina\s*dex[:\s]*rp[.\s]*([\d.]+)",
            r"pertamina\s*dex\s*\(cn\s*53\)[:\s]*rp[.\s]*([\d.]+)",
        ],
    }

    for key, pats in patterns.items():
        for pat in pats:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                price = clean_price(m.group(1))
                if price:
                    prices[key] = price
                    break

    return prices


# ====================== SUMBER ======================
SOURCES = [
    {
        "name": "Kompas",
        "url": "https://otomotif.kompas.com/read/2026/12/16/071200015/daftar-harga-bbm-pertamina-16-desember-2026",
        "priority": 1,
    },
    {
        "name": "CNBC Indonesia",
        "url": "https://www.cnbcindonesia.com/news/20261214082218-4-793808/resmi-daftar-harga-bbm-di-seluruh-spbu-ri-berlaku-14-desember-2026",
        "priority": 2,
    },
    {
        "name": "Bisnis.com",
        "url": "https://ekonomi.bisnis.com/read/20261215/44/2029603/update-harga-bbm-di-seluruh-spbu-berlaku-per-15-desember-2026",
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

    prices = extract_prices_from_text(text)
    if len(prices) >= 3:  # minimal 3 harga valid
        return {
            "prices": prices,
            "source_name": source["name"],
            "source_url": source["url"],
        }
    print(f"  [INFO] Hanya menemukan {len(prices)} harga, dilewati")
    return None


# ====================== VALIDASI ======================
def validate_prices(new_prices: dict, old_prices: dict | None = None) -> tuple[bool, list[str]]:
    """Validasi range + perubahan harga"""
    errors = []

    # 1. Range check
    for key, (low, high) in PRICE_RANGE.items():
        if key not in new_prices:
            continue
        val = new_prices[key]
        if not (low <= val <= high):
            errors.append(f"{key}: {val} di luar rentang wajar ({low}-{high})")

    # 2. Change detection
    if old_prices:
        for key, new_val in new_prices.items():
            old_val = old_prices.get(key)
            if old_val and old_val > 0:
                change = abs(new_val - old_val) / old_val * 100
                if change > MAX_CHANGE_PCT:
                    errors.append(
                        f"{key}: perubahan {change:.1f}% (dari {old_val} → {new_val}) terlalu besar"
                    )

    return len(errors) == 0, errors


# ====================== MAIN ======================
def main():
    print("=" * 50)
    print(f"Fetch BBM - {TODAY}")
    print("=" * 50)

    # Baca data lama
    if not DATA_FILE.exists():
        print("data.json tidak ditemukan!")
        sys.exit(1)

    with open(DATA_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    old_prices = data.get("harga", {})

    # Coba ambil dari beberapa sumber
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
    print("Harga yang didapat:")
    for k, v in new_prices.items():
        print(f"  {k}: Rp {v:,}")

    # Validasi
    is_valid, errors = validate_prices(new_prices, old_prices)
    if not is_valid:
        print("\n[PERINGATAN] Validasi gagal:")
        for e in errors:
            print(f"  - {e}")
        print("Data TIDAK diupdate. Periksa manual.")
        sys.exit(1)

    # Update data
    if "harga" not in data:
        data["harga"] = {}

    data["harga"].update(new_prices)

    # Simpan informasi sumber
    data["bbm_sumber"] = result["source_name"]
    data["bbm_sumber_url"] = result["source_url"]
    data["bbm_update"] = TODAY
    data["bbm_validated"] = True

    # Tulis kembali
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print("\n[SUKSES] data.json berhasil diupdate.")
    print(f"Sumber : {result['source_name']}")
    print(f"URL    : {result['source_url']}")


if __name__ == "__main__":
    main()
