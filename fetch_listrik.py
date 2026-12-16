#!/usr/bin/env python3
"""
fetch_listrik.py
Mengambil tarif listrik PLN (rumah tangga nonsubsidi) secara otomatis
dari sumber berita yang merujuk data resmi PLN / ESDM.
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

# Tarif rumah tangga yang dilacak (Rp/kWh)
# Range longgar karena tarif biasanya stabil per triwulan
GOLONGAN = {
    "r1_900_rtm": {
        "label": "R-1 / 900 VA (RTM nonsubsidi)",
        "aliases": [
            r"900\s*va[-\s]*(?:rtm|non.?subsidi)?",
            r"r-?1.*?900\s*va",
            r"900\s*va.*?1[.,]?352",
        ],
        "range": (1200, 1600),
        "expected": 1352,
    },
    "r1_1300": {
        "label": "R-1 / 1.300 VA",
        "aliases": [
            r"1[.,]?300\s*va",
            r"r-?1.*?1[.,]?300",
            r"1300\s*va",
        ],
        "range": (1300, 1600),
        "expected": 1445,
    },
    "r1_2200": {
        "label": "R-1 / 2.200 VA",
        "aliases": [
            r"2[.,]?200\s*va",
            r"r-?1.*?2[.,]?200",
            r"2200\s*va",
        ],
        "range": (1300, 1600),
        "expected": 1445,
    },
    "r2_3500": {
        "label": "R-2 / 3.500–5.500 VA",
        "aliases": [
            r"3[.,]?500\s*(?:–|-|s\.?d\.?|sampai)?\s*5[.,]?500",
            r"r-?2.*?3[.,]?500",
            r"3500.*?5500",
        ],
        "range": (1500, 1900),
        "expected": 1700,
    },
    "r3_6600": {
        "label": "R-3 / 6.600 VA ke atas",
        "aliases": [
            r"6[.,]?600\s*va\s*(?:ke atas|keatas|>)",
            r"r-?3.*?6[.,]?600",
            r"6600\s*va",
        ],
        "range": (1500, 1900),
        "expected": 1700,
    },
}

# Golongan wajib agar update dianggap sukses
REQUIRED = {"r1_900_rtm", "r1_1300", "r1_2200"}

MAX_CHANGE_PCT = 15  # toleransi perubahan vs data lama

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
    """Ambil angka dari 'Rp 1.352' / '1.444,70' / '1444.70' → integer (dibulatkan)."""
    if not text:
        return None
    # Ganti koma desimal jadi titik, hapus titik ribuan
    t = text.strip().replace("Rp", "").replace("rp", "").strip()
    t = t.replace(".", "").replace(",", ".")  # 1.444,70 → 1444.70
    try:
        val = float(re.sub(r"[^\d.]", "", t))
        if 300 < val < 3000:
            return round(val)
    except ValueError:
        pass
    return None


def extract_prices(text: str) -> dict[str, int]:
    """Cari tarif per golongan dari teks artikel."""
    text = re.sub(r"\s+", " ", text.lower())
    found: dict[str, int] = {}

    for key, meta in GOLONGAN.items():
        for alias in meta["aliases"]:
            # Cari pola: ...900 VA... Rp 1.352... atau sebaliknya
            patterns = [
                rf"{alias}[^0-9]{{0,40}}rp?\s*([\d.,]+)",
                rf"rp?\s*([\d.,]+)[^0-9]{{0,30}}{alias}",
                rf"{alias}[^0-9]{{0,20}}([\d]{{1,2}}[.,]\d{{3}}(?:[.,]\d{{1,2}})?)",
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
        "name": "CNBC Indonesia",
        "url": "https://www.cnbcindonesia.com/news/20261214085312-4-793818/tarif-listrik-resmi-pelanggan-pln-per-kwh-berlaku-14-desember-2026",
        "priority": 1,
    },
    {
        "name": "Kompas",
        "url": "https://money.kompas.com/read/2026/12/14/070200126/tarif-listrik-per-kwh-14-20-desember-2026-untuk-semua-golongan-pelanggan-pln",
        "priority": 2,
    },
    {
        "name": "CNN Indonesia",
        "url": "https://www.cnnindonesia.com/ekonomi/20261103120651-85-1422703/daftar-tarif-listrik-pln-terbaru-berlaku-hingga-desember-2026",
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
    print(f"  [INFO] Hanya menemukan {len(prices)} tarif, dilewati")
    return None


# ====================== VALIDASI ======================
def validate(
    new_prices: dict[str, int],
    old_prices: dict | None,
) -> tuple[bool, list[str]]:
    errors: list[str] = []

    for key, val in new_prices.items():
        meta = GOLONGAN.get(key)
        if not meta:
            continue
        low, high = meta["range"]
        if not (low <= val <= high):
            errors.append(f"{key}: {val} di luar rentang wajar ({low}–{high})")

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
                    f"(dari {old_val} → {new_val}) terlalu besar"
                )

    return len(errors) == 0, errors


# ====================== MAIN ======================
def main() -> None:
    print("=" * 55)
    print(f"Fetch Tarif Listrik PLN - {TODAY}")
    print("=" * 55)

    if not DATA_FILE.exists():
        print("data.json tidak ditemukan!")
        sys.exit(1)

    with open(DATA_FILE, encoding="utf-8") as f:
        data = json.load(f)

    old_block = data.get("listrik") or {}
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
        label = GOLONGAN.get(k, {}).get("label", k)
        print(f"  {label}: Rp {v:,} / kWh")

    missing = REQUIRED - set(new_prices)
    if missing:
        print(f"\n[GAGAL] Golongan wajib hilang: {', '.join(sorted(missing))}")
        sys.exit(1)

    ok, errors = validate(new_prices, old_prices if isinstance(old_prices, dict) else None)
    if not ok:
        print("\n[PERINGATAN] Validasi gagal:")
        for e in errors:
            print(f"  - {e}")
        print("Data TIDAK diupdate. Periksa manual.")
        sys.exit(1)

    # Susun detail
    detail = {}
    for key, harga in new_prices.items():
        meta = GOLONGAN.get(key, {})
        detail[key] = {
            "harga": harga,
            "label": meta.get("label", key),
            "satuan": "per kWh",
            "golongan": key,
        }

    highlight = {
        "r1_900_rtm": new_prices.get("r1_900_rtm"),
        "r1_1300": new_prices.get("r1_1300"),
        "r1_2200": new_prices.get("r1_2200"),
    }

    data["listrik"] = {
        "harga": {k: detail[k]["harga"] for k in sorted(new_prices)},
        "detail": detail,
        "highlight": {k: v for k, v in highlight.items() if v},
        "tanggal": TODAY,
        "diperbarui": TODAY,
        "sumber": result["source_name"],
        "sumber_url": result["source_url"],
        "validated": True,
        "jumlah_golongan": len(new_prices),
        "catatan": "Tarif nonsubsidi Triwulan IV 2026. Belum termasuk PPJ/PBJT dan biaya admin token.",
    }

    # Kompatibilitas dengan struktur lama
    if "harga" not in data:
        data["harga"] = {}
    data["harga"]["listrik_900"] = new_prices.get("r1_900_rtm")
    data["harga"]["listrik_1300"] = new_prices.get("r1_1300")
    data["harga"]["listrik_2200"] = new_prices.get("r1_2200")

    data["tanggal_listrik"] = TODAY

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print("\n[SUKSES] data.json berhasil diupdate.")
    print(f"Sumber  : {result['source_name']}")
    print(f"Golongan: {len(new_prices)}")


if __name__ == "__main__":
    main()
