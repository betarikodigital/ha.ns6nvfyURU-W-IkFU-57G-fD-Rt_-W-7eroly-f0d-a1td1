#!/usr/bin/env python3
"""
fetch_iphone.py
Update harga iPhone bekas dengan pendekatan paling aman.
- Tidak scrape Shopee/Tokopedia
- Validasi range + lonjakan harga
- Fallback ke data lama jika sumber gagal / mencurigakan
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

DATA_FILE = Path("data.json")
TODAY = datetime.now().strftime("%Y-%m-%d")

# Batas keamanan
MAX_CHANGE_PCT = 12          # lonjakan > 12% ditolak
MIN_PRICE = 0.5              # jutaan
MAX_PRICE = 80               # jutaan

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

def download(url: str, timeout: int = 15) -> str | None:
    try:
        req = Request(url, headers={"User-Agent": USER_AGENT})
        with urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"  [GAGAL] {url} → {e}")
        return None

def clean_number(text) -> float | None:
    if text is None:
        return None
    cleaned = re.sub(r"[^\d.,]", "", str(text)).replace(".", "").replace(",", ".")
    try:
        val = float(cleaned)
        # Normalisasi: jika > 1000 anggap sudah dalam Rupiah penuh → bagi 1e6
        if val > 1000:
            val = val / 1_000_000
        return round(val, 2)
    except ValueError:
        return None

def validate_models(new_models: list, old_models: list | None) -> tuple[bool, list[str]]:
    errors = []
    old_map = {}
    if old_models:
        for m in old_models:
            for v in m.get("variants", []):
                key = (m["name"], v["storage"])
                old_map[key] = v

    for m in new_models:
        for v in m.get("variants", []):
            low, mid, high = v["low"], v["mid"], v["high"]
            if not (MIN_PRICE <= low <= mid <= high <= MAX_PRICE):
                errors.append(f"{m['name']} {v['storage']}: range tidak valid ({low}-{mid}-{high})")
                continue
            key = (m["name"], v["storage"])
            if key in old_map:
                old_mid = old_map[key]["mid"]
                if old_mid > 0:
                    change = abs(mid - old_mid) / old_mid * 100
                    if change > MAX_CHANGE_PCT:
                        errors.append(
                            f"{m['name']} {v['storage']}: lonjakan {change:.1f}% "
                            f"({old_mid} → {mid}) terlalu besar"
                        )
    return len(errors) == 0, errors

def models_from_current_g(data: dict) -> list:
    """Ambil model dari data.json jika sudah ada, atau bangun dari struktur lama."""
    iphone = data.get("iphone")
    if iphone and "models" in iphone:
        return iphone["models"]
    return []

def main():
    print("=" * 55)
    print(f"Fetch iPhone Bekas (Mode Aman) - {TODAY}")
    print("=" * 55)

    if not DATA_FILE.exists():
        print("data.json tidak ditemukan!")
        sys.exit(1)

    with open(DATA_FILE, encoding="utf-8") as f:
        data = json.load(f)

    old_iphone = data.get("iphone") or {}
    old_models = old_iphone.get("models") or []

    # === Mode paling aman: untuk saat ini kita tidak scrape otomatis ===
    # Cukup pastikan struktur ada dan tanggal diperbarui hanya jika ada perubahan manual.
    # Jika nanti ada sumber stabil, tinggal tambahkan di bawah.

    if not old_models:
        print("[INFO] Belum ada data iphone di data.json.")
        print("       Isi dulu struktur 'iphone.models' secara manual, lalu jalankan lagi.")
        sys.exit(0)

    # Validasi data yang sudah ada (self-check)
    ok, errors = validate_models(old_models, None)
    if not ok:
        print("[PERINGATAN] Data yang ada tidak lolos validasi dasar:")
        for e in errors:
            print(f"  - {e}")
        print("Data TIDAK diubah.")
        sys.exit(1)

    # Tidak ada sumber eksternal yang cukup aman & stabil saat ini.
    # Jadi kita hanya memperbarui metadata tanggal jika diinginkan.
    data["iphone"] = {
        "tanggal": old_iphone.get("tanggal", TODAY),
        "sumber": old_iphone.get("sumber", "Manual / pricelist toko + pantauan pasar"),
        "sumber_url": old_iphone.get("sumber_url", ""),
        "validated": True,
        "models": old_models,
        "diperbarui": TODAY,
        "note": "Update otomatis nonaktif (mode aman). Ubah models secara manual bila ada perubahan harga.",
    }

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print("\n[SUKSES] Struktur iphone tetap aman (tidak diubah harga).")
    print(f"Jumlah model : {len(old_models)}")
    print("Catatan     : Untuk update harga, edit data.json → iphone.models secara manual,")
    print("              lalu jalankan update.py. Ini cara paling aman.")

if __name__ == "__main__":
    main()
