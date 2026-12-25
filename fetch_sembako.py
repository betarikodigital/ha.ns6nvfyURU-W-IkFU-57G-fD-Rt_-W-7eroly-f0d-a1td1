#!/usr/bin/env python3
"""
fetch_sembako.py
Mengambil rata-rata nasional harga sembako (PIHPS Bank Indonesia)
via API agregator publik, validasi range + lonjakan.

PRINSIP: data HARUS tampil apapun yang terjadi.
- Validasi gagal  -> data tetap diupdate, ditandai validated=false + daftar peringatan.
- Komoditas hilang dari API -> pakai harga lama (fallback), situs tidak kehilangan item.
- API mati total  -> data lama dipertahankan, exit 0 (penjaga usia data di workflow
  yang akan menandai kalau data basi > 5 hari).
Exit 1 hanya jika data.json sendiri tidak ada/rusak (tidak ada yang bisa ditampilkan).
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
# Ambang perubahan vs data lama (%) -> sekarang hanya jadi PERINGATAN, bukan pemblokir
MAX_CHANGE_PCT = 25
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

# Mapping id PIHPS -> key internal + label + rentang wajar (Rp)
COMMODITIES = {
    "com_5": {  # Beras Kualitas Super I -> dipakai sebagai "beras premium"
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

# Komoditas yang sebaiknya ada (jika hilang -> peringatan + fallback data lama)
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
        print(f"  [GAGAL] {url} -> {e}")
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
    """Validasi range + lonjakan. Hasilnya PERINGATAN saja, bukan pemblokir."""
    errors: list[str] = []
    for key, meta in COMMODITIES.items():
        k = meta["key"]
        if k not in new_prices:
            continue
        val = new_prices[k]
        low, high = meta["range"]
        if not (low <= val <= high):
            errors.append(f"{k}: {val:,} di luar rentang wajar ({low:,}-{high:,})")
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
                    f"(dari {old_val:,.0f} ke {new_val:,}) di atas ambang {MAX_CHANGE_PCT}%"
                )
    return len(errors) == 0, errors


# ====================== MAIN ======================
def main() -> None:
    print("=" * 55)
    print(f"Fetch Sembako (PIHPS) - {TODAY}")
    print("=" * 55)

    if not DATA_FILE.exists():
        # Kasus ekstrem: tidak ada data.json sama sekali -> tidak ada yang bisa
        # ditampilkan, biarkan job merah supaya ada notifikasi.
        print("[GAGAL TOTAL] data.json tidak ditemukan!")
        sys.exit(1)

    with open(DATA_FILE, encoding="utf-8") as f:
        data = json.load(f)

    old_block = data.get("sembako") or {}
    old_prices = old_block.get("harga") if isinstance(old_block, dict) else {}
    old_detail = old_block.get("detail") if isinstance(old_block, dict) else {}
    if not isinstance(old_prices, dict):
        old_prices = {}
    if not isinstance(old_detail, dict):
        old_detail = {}

    print(f"-> Mengambil data dari {API_URL}")
    payload = download_json(API_URL)

    # ---- KASUS 1: API mati / respons tidak valid ----
    # Data lama DIPERTAHANKAN, exit 0. Penjaga "usia data" di workflow
    # (sembako.tanggal > 5 hari) yang akan menandai kalau ini berlarut-larut.
    if not payload or "data" not in payload:
        print("::warning::API sembako tidak merespons; data lama dipertahankan")
        print("\n[PERINGATAN] Respons API kosong / tidak valid. "
              "Data lama dipertahankan supaya situs tetap menampilkan harga.")
        if isinstance(old_block, dict) and old_block.get("harga"):
            old_block["diperbarui"] = old_block.get("diperbarui") or TODAY
            data["sembako"] = old_block
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            print(f"[OK] Data lama tetap tampil (per {old_block.get('tanggal')}).")
        else:
            print("[OK] Tidak ada data lama; data.json tidak diubah.")
        return

    tanggal = payload.get("tanggal") or TODAY
    print(f"  Tanggal data sumber: {tanggal}")

    new_prices: dict[str, int] = {}
    detail: dict[str, dict] = {}
    peringatan: list[str] = []

    for item in payload["data"]:
        kom = item.get("komoditas") or {}
        cid = kom.get("id")
        if cid not in COMMODITIES:
            continue
        meta = COMMODITIES[cid]
        avg = national_avg(item.get("harga") or [])
        if avg is None:
            print(f"  [!] {meta['label']}: data provinsi kurang")
            peringatan.append(f"{meta['key']}: data provinsi kurang di API")
            continue
        new_prices[meta["key"]] = avg
        detail[meta["key"]] = {
            "harga": avg,
            "label": meta["label"],
            "satuan": meta["satuan"],
            "sumber_id": cid,
            "nama_sumber": kom.get("nama"),
        }
        print(f"  [v] {meta['label']}: Rp {avg:,}/{meta['satuan']}")

    # ---- KASUS 2: komoditas hilang dari API -> fallback harga lama ----
    # Supaya item tidak lenyap dari situs hanya karena API bocor satu-dua item.
    for meta in COMMODITIES.values():
        k = meta["key"]
        if k in new_prices:
            continue
        old_val = old_prices.get(k)
        if isinstance(old_val, int) and old_val > 0:
            new_prices[k] = old_val
            detail[k] = old_detail.get(k) or {
                "harga": old_val,
                "label": meta["label"],
                "satuan": meta["satuan"],
                "sumber_id": None,
                "nama_sumber": "data hari sebelumnya",
            }
            peringatan.append(f"{k}: tidak ada di API, memakai data lama ({old_val:,})")
            print(f"  [~] {meta['label']}: pakai data lama Rp {old_val:,}")
        elif k in REQUIRED_KEYS:
            peringatan.append(f"{k}: hilang dari API dan tidak ada data lama")

    # ---- KASUS 3: API hidup tapi 0 komoditas dikenali (skema berubah?) ----
    if not new_prices:
        print("::warning::API sembako hidup tetapi tidak ada komoditas yang dikenali")
        print("\n[PERINGATAN] Tidak ada komoditas dikenali (skema API berubah?). "
              "Data lama dipertahankan.")
        if isinstance(old_block, dict) and old_block.get("harga"):
            data["sembako"] = old_block
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        return

    # ---- Validasi: hasilnya catat sebagai peringatan, TIDAK memblokir ----
    ok, errors = validate(new_prices, old_prices if isinstance(old_prices, dict) else None)
    peringatan.extend(errors)
    if not ok:
        print("\n[PERINGATAN] Validasi terflag:")
        for e in errors:
            print(f"  - {e}")
            print(f"::warning::{e}")
        print("Data TETAP diupdate (validated=false) supaya situs selalu menampilkan harga terbaru.")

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
        "validated": ok,
        "peringatan": peringatan,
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

    print(f"\n[SUKSES] data.json diupdate (validated={'ya' if ok else 'TIDAK - lihat peringatan'}).")
    print(f"Tanggal  : {tanggal}")
    print(f"Komoditas: {len(new_prices)}")
    if highlight.get("beras_premium") and highlight.get("cabai_rawit_merah") and highlight.get("bawang_merah"):
        print(
            f"Highlight : beras premium Rp{highlight['beras_premium']:,}, "
            f"cabai rawit merah Rp{highlight['cabai_rawit_merah']:,}, "
            f"bawang merah Rp{highlight['bawang_merah']:,}"
        )
    if peringatan:
        print(f"Peringatan: {len(peringatan)} (tersimpan di data.json -> sembako.peringatan)")


if __name__ == "__main__":
    main()
