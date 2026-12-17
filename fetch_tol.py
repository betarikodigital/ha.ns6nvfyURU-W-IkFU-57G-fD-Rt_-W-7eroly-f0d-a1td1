#!/usr/bin/env python3
"""
fetch_tol.py
Mengambil tarif tol populer (Golongan I) dari sumber yang merujuk data BPJT.
Update data.json dengan validasi.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from html.parser import HTMLParser

# ====================== KONFIGURASI ======================
DATA_FILE = Path("data.json")
TODAY = datetime.now().strftime("%Y-%m-%d")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

# Tarif populer yang ingin dilacak (key internal → label + rentang wajar)
# Harga dalam Rupiah untuk Golongan I
ROUTES = {
    "jakarta_cikampek": {
        "label": "Jakarta – Cikampek (Gol. I)",
        "range": (20_000, 40_000),
        "aliases": ["cikampek – jakarta", "jakarta – cikampek", "cikampek-jakarta"],
    },
    "bogor_jakarta": {
        "label": "Bogor – Jakarta (Gol. I)",
        "range": (5_000, 15_000),
        "aliases": ["bogor – jakarta", "jakarta – bogor", "bogor-jakarta"],
    },
    "bekasi_jakarta": {
        "label": "Bekasi – Jakarta (Gol. I)",
        "range": (6_000, 18_000),
        "aliases": ["bekasi – jakarta", "jakarta – bekasi"],
    },
    "bekasi_bogor": {
        "label": "Bekasi – Bogor (Gol. I)",
        "range": (12_000, 25_000),
        "aliases": ["bekasi – bogor", "bogor – bekasi"],
    },
    "cikampek_purwakarta": {
        "label": "Cikampek – Purwakarta (Gol. I)",
        "range": (5_000, 15_000),
        "aliases": ["cikampek – purwakarta", "purwakarta – cikampek"],
    },
    "semarang_solo": {
        "label": "Semarang – Solo (Gol. I)",
        "range": (70_000, 120_000),
        "aliases": ["semarang – solo", "solo – semarang", "semarang-solo"],
    },
    "bandung_jakarta": {
        "label": "Bandung – Jakarta (Gol. I)",
        "range": (60_000, 100_000),
        "aliases": ["bandung – jakarta", "jakarta – bandung"],
    },
    "cikampek_cirebon": {
        "label": "Cikampek – Cirebon / Cipali (Gol. I)",
        "range": (100_000, 160_000),
        "aliases": ["cikampek – cirebon", "cirebon – cikampek", "cipali"],
    },
}

MAX_CHANGE_PCT = 25  # toleransi perubahan vs data lama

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


def download(url: str, timeout: int = 20) -> str | None:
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
    cleaned = re.sub(r"[^\d]", "", text.replace(".", "").replace(",", ""))
    try:
        val = int(cleaned)
        return val if 1000 < val < 1_000_000 else None
    except ValueError:
        return None


def extract_from_tariftol(html: str) -> dict[str, int]:
    """Ekstrak tarif dari halaman utama tariftol.com (daftar rute populer)."""
    parser = TextExtractor()
    parser.feed(html)
    text = re.sub(r"\s+", " ", parser.get_text()).lower()

    found: dict[str, int] = {}

    # Pola: "tarif tol X – Y Rp 27.000" atau "tarif tol X - Y Rp27.000"
    # PERBAIKAN: kelas karakter kini ikut menerima en-dash/em-dash (– —)
    # serta tanda kurung (mis. "Semarang – Solo (Surakarta)") — sebelumnya
    # pola ini gagal karena situs memakai en-dash, sehingga data tol kosong.
    pattern = re.compile(
        r"tarif tol\s+([a-z0-9\s\-–—/()]+?)\s+rp\s*([\d.]+)",
        re.IGNORECASE,
    )

    for m in pattern.finditer(text):
        route_raw = m.group(1).strip()
        price = clean_price(m.group(2))
        if not price:
            continue

        for key, meta in ROUTES.items():
            for alias in meta["aliases"]:
                if alias in route_raw or route_raw in alias:
                    if key not in found:  # ambil yang pertama
                        found[key] = price
                    break

    return found


# ====================== SUMBER ======================
def fetch_tariftol() -> dict | None:
    print("→ Mencoba sumber: TarifTol.com")
    html = download("https://tariftol.com/")
    if not html:
        return None

    prices = extract_from_tariftol(html)
    if len(prices) < 3:
        print(f"  [INFO] Hanya menemukan {len(prices)} tarif, dilewati")
        return None

    return {
        "prices": prices,
        "source_name": "TarifTol.com (data BPJT)",
        "source_url": "https://tariftol.com/",
        "updated": TODAY,
    }


SOURCES = [fetch_tariftol]


# ====================== VALIDASI ======================
def validate(new_prices: dict[str, int], old_prices: dict | None) -> tuple[bool, list[str]]:
    errors = []

    for key, val in new_prices.items():
        meta = ROUTES.get(key)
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
    print(f"Fetch Tarif Tol (Golongan I) - {TODAY}")
    print("=" * 55)

    if not DATA_FILE.exists():
        print("data.json tidak ditemukan!")
        sys.exit(1)

    with open(DATA_FILE, encoding="utf-8") as f:
        data = json.load(f)

    old_block = data.get("tol") or {}
    old_prices = old_block.get("harga") if isinstance(old_block, dict) else {}

    result = None
    for fetcher in SOURCES:
        result = fetcher()
        if result:
            break

    if not result:
        print("\n[GAGAL] Tidak ada sumber yang berhasil diambil.")
        sys.exit(1)

    new_prices = result["prices"]
    print(f"\nBerhasil dari: {result['source_name']}")
    for k, v in sorted(new_prices.items()):
        label = ROUTES.get(k, {}).get("label", k)
        print(f"  {label}: Rp {v:,}")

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
        meta = ROUTES.get(key, {})
        detail[key] = {
            "harga": harga,
            "label": meta.get("label", key),
            "golongan": "I",
            "satuan": "per perjalanan",
        }

    # Highlight untuk meta description
    highlight = {
        "jakarta_cikampek": new_prices.get("jakarta_cikampek"),
        "bogor_jakarta": new_prices.get("bogor_jakarta"),
        "semarang_solo": new_prices.get("semarang_solo"),
    }

    data["tol"] = {
        "harga": {k: detail[k]["harga"] for k in sorted(new_prices)},
        "detail": detail,
        "highlight": {k: v for k, v in highlight.items() if v},
        "tanggal": result.get("updated", TODAY),
        "diperbarui": TODAY,
        "sumber": result["source_name"],
        "sumber_url": result["source_url"],
        "validated": True,
        "jumlah_rute": len(new_prices),
        "catatan": "Tarif Golongan I (sedan/jip/pikap/bus kecil). Tarif sebenarnya tergantung gerbang asal-tujuan.",
    }

    # Kompatibilitas lama (jika update.py masih pakai)
    if "harga" not in data:
        data["harga"] = {}
    if "jakarta_cikampek" in new_prices:
        data["harga"]["tol_jakarta_cikampek"] = new_prices["jakarta_cikampek"]

    data["tanggal_tol"] = result.get("updated", TODAY)

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print("\n[SUKSES] data.json berhasil diupdate.")
    print(f"Rute    : {len(new_prices)}")
    print(f"Sumber  : {result['source_name']}")


if __name__ == "__main__":
    main()
