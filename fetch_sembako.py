#!/usr/bin/env python3
"""
fetch_sembako.py
Mengambil rata-rata nasional harga sembako (PIHPS Bank Indonesia)
via API agregator publik, validasi range + lonjakan, lalu update data.json.
"""

from __future__ import annotations

import json
import statistics
import sys
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

# ====================== KONFIGURASI ======================
DATA_FILE = Path("data.json")
TODAY = datetime.now().strftime("%Y-%m-%d")
API_URL = "https://harga-pangan.fly.dev/harga/terbaru"
API_SUMBER = "PIHPS Bank Indonesia (via harga-pangan.fly.dev)"
API_SUMBER_URL = "https://www.bi.go.id/hargapangan"

# Maksimal perubahan vs data lama tanpa review manual (%)
MAX_CHANGE_PCT = 25

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

# Mapping id PIHPS → key internal + label + rentang wajar (Rp)
# Rentang longgar supaya lonjakan musiman (cabai, bawang) tetap lolos.
COMMODITIES = {
    "com_5": {  # Beras Kualitas Super I → dipakai sebagai "beras premium"
        "key": "beras_premium",
        "label": "Beras premium",
        "satuan": "kg",
        "range": (10_000, 30_000),
    },
    "com_3": {
        "key": "beras_medium",
        "label": "Beras medium",
        "satuan": "kg",
        "range": (9_000, 28_000),
    },
    "com_1": {
        "key": "beras_bawah",
        "label": "Beras kualitas bawah",
        "satuan": "kg",
        "range": (8_000, 25_000),
    },
    "com_16": {
        "key": "cabai_rawit_merah",
        "label": "Cabai rawit merah",
        "satuan": "kg",
        "range": (20_000, 250_000),
    },
    "com_14": {
        "key": "cabai_merah_keriting",
        "label": "Cabai merah keriting",
        "satuan": "kg",
        "range": (15_000, 200_000),
    },
    "com_13": {
        "key": "cabai_merah_besar",
        "label": "Cabai merah besar",
        "satuan": "kg",
        "range": (15_000, 180_000),
    },
    "com_15": {
        "key": "cabai_rawit_hijau",
        "label": "Cabai rawit hijau",
        "satuan": "kg",
        "range": (15_000, 200_000),
    },
    "com_11": {
        "key": "bawang_merah",
        "label": "Bawang merah",
        "satuan": "kg",
        "range": (15_000, 120_000),
    },
    "com_12": {
        "key": "bawang_putih",
        "label": "Bawang putih",
        "satuan": "kg",
        "range": (15_000, 100_000),
    },
    "com_10": {
        "key": "telur_ayam",
        "label": "Telur ayam ras",
        "satuan": "kg",
        "range": (15_000, 50_000),
    },
    "com_7": {
        "key": "daging_ayam",
        "label": "Daging ayam ras",
        "satuan": "kg",
        "range": (20_000, 70_000),
    },
    "com_8": {
        "key": "daging_sapi",
        "label": "Daging sapi kualitas 1",
        "satuan": "kg",
        "range": (100_000, 250_000),
    },
    "com_17": {
        "key": "minyak_goreng_curah",
        "label": "Minyak goreng curah",
        "satuan": "liter",
        "range": (12_000, 35_000),
    },
    "com_18": {
        "key": "minyak_goreng_kemasan",
        "label": "Minyak goreng kemasan",
        "satuan": "liter",
        "range": (15_000, 40_000),
    },
    "com_20": {
        "key": "gula_premium",
        "label": "Gula pasir premium",
        "satuan": "kg",
        "range": (12_000, 35_000),
    },
    "com_21": {
        "key": "gula_lokal",
        "label": "Gula pasir lokal",
        "satuan": "kg",
        "range": (10_000, 30_000),
    },
}

# Komoditas yang wajib ada agar update dianggap sukses
REQUIRED_KEYS = {
    "beras_premium",
    "cabai_rawit_merah",
    "bawang_merah",
    "telur_ayam",
}


# ====================== HELPER ======================
def download_json(url: str, timeout: int = 30) -> dict | None:
    try:
        req = Request(url, headers={"User-Agent": USER_AGENT})
        with urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (URLError, HTTPError, TimeoutError, json.JSONDecodeError, Exception) as e:
        print(f"  [GAGAL] {url} → {e}")
        return None


def national_avg(harga_list: list) -> int | None:
    """Rata-rata harga tingkat provinsi (abaikan kab/kota)."""
    values = [
        h["harga"]
        for h in harga_list
        if h.get("wilayah", {}).get("level") == "provinsi"
        and isinstance(h.get("harga"), (int, float))
        and h["harga"] > 0
    ]
    if len(values) < 5:
        return None
    return round(statistics.mean(values))


def validate(
    new_prices: dict[str, int],
    old_prices: dict | None,
) -> tuple[bool, list[str]]:
    errors: list[str] = []

    for key, meta in COMMODITIES.items():
        k = meta["key"]
        if k not in new_prices:
            continue
        val = new_prices[k]
        low, high = meta["range"]
        if not (low <= val <= high):
            errors.append(f"{k}: {val:,} di luar rentang wajar ({low:,}–{high:,})")

    if old_prices:
        for k, new_val in new_prices.items():
            old_val = old_prices.get(k)
            if isinstance(old_val, dict):
                old_val = old_val.get("harga")
            if not isinstance(old_val, (int, float)) or old_val <= 0:
                continue
            change = abs(new_val - old_val) / old_val * 100
            if change > MAX_CHANGE_PCT:
                errors.append(
                    f"{k}: perubahan {change:.1f}% "
                    f"(dari {old_val:,.0f} → {new_val:,}) terlalu besar"
                )

    return len(errors) == 0, errors


# ====================== MAIN ======================
def main() -> None:
    print("=" * 55)
    print(f"Fetch Sembako (PIHPS) - {TODAY}")
    print("=" * 55)

    if not DATA_FILE.exists():
        print("data.json tidak ditemukan!")
        sys.exit(1)

    with open(DATA_FILE, encoding="utf-8") as f:
        data = json.load(f)

    old_block = data.get("sembako") or {}
    old_prices = old_block.get("harga") if isinstance(old_block, dict) else {}

    print(f"→ Mengambil data dari {API_URL}")
    payload = download_json(API_URL)
    if not payload or "data" not in payload:
        print("\n[GAGAL] Respons API kosong / tidak valid.")
        sys.exit(1)

    tanggal = payload.get("tanggal") or TODAY
    print(f"  Tanggal data sumber: {tanggal}")

    new_prices: dict[str, int] = {}
    detail: dict[str, dict] = {}

    for item in payload["data"]:
        kom = item.get("komoditas") or {}
        cid = kom.get("id")
        if cid not in COMMODITIES:
            continue
        meta = COMMODITIES[cid]
        avg = national_avg(item.get("harga") or [])
        if avg is None:
            print(f"  ✗ {meta['label']}: data provinsi kurang")
            continue
        new_prices[meta["key"]] = avg
        detail[meta["key"]] = {
            "harga": avg,
            "label": meta["label"],
            "satuan": meta["satuan"],
            "sumber_id": cid,
            "nama_sumber": kom.get("nama"),
        }
        print(f"  ✓ {meta['label']}: Rp {avg:,}/{meta['satuan']}")

    missing = REQUIRED_KEYS - set(new_prices)
    if missing:
        print(f"\n[GAGAL] Komoditas wajib hilang: {', '.join(sorted(missing))}")
        sys.exit(1)

    ok, errors = validate(new_prices, old_prices if isinstance(old_prices, dict) else None)
    if not ok:
        print("\n[PERINGATAN] Validasi gagal:")
        for e in errors:
            print(f"  - {e}")
        print("Data TIDAK diupdate. Periksa manual.")
        sys.exit(1)

    # Ringkasan highlight (untuk meta/deskripsi halaman)
    highlight = {
        "beras_premium": new_prices.get("beras_premium"),
        "cabai_rawit_merah": new_prices.get("cabai_rawit_merah"),
        "bawang_merah": new_prices.get("bawang_merah"),
    }

    data["sembako"] = {
        "harga": {k: detail[k]["harga"] for k in sorted(new_prices)},
        "detail": detail,
        "highlight": highlight,
        "tanggal": tanggal,
        "diperbarui": TODAY,
        "sumber": API_SUMBER,
        "sumber_url": API_SUMBER_URL,
        "validated": True,
        "jumlah_komoditas": len(new_prices),
    }

    # Kompatibilitas: taruh juga di harga.* untuk update.py yang generik
    if "harga" not in data:
        data["harga"] = {}
    for k, v in new_prices.items():
        data["harga"][k] = v
    data["tanggal_sembako"] = tanggal

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print("\n[SUKSES] data.json berhasil diupdate.")
    print(f"Tanggal  : {tanggal}")
    print(f"Komoditas: {len(new_prices)}")
    print(
        f"Highlight : beras premium Rp{highlight['beras_premium']:,}, "
        f"cabai rawit merah Rp{highlight['cabai_rawit_merah']:,}, "
        f"bawang merah Rp{highlight['bawang_merah']:,}"
    )


if __name__ == "__main__":
    main()
