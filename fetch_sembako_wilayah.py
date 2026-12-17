#!/usr/bin/env python3
"""
fetch_sembako_wilayah.py
Ambil harga sembako PER PROVINSI dari PIHPS Bank Indonesia
(via API agregator publik yang sama dengan fetch_sembako.py),
lalu simpan ke data-wilayah.json.

Aman diulang tiap hari: kalau API gagal / data aneh, file lama dipertahankan.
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
DATA_FILE = Path("data-wilayah.json")
TODAY = datetime.now().strftime("%Y-%m-%d")
API_URL = "https://harga-pangan.fly.dev/harga/terbaru"
API_SUMBER = "PIHPS Bank Indonesia (via harga-pangan.fly.dev)"
API_SUMBER_URL = "https://www.bi.go.id/hargapangan"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

# Harus konsisten dengan fetch_sembako.py (key internal)
COMMODITIES = {
    "com_5": "beras_premium",
    "com_3": "beras_medium",
    "com_1": "beras_bawah",
    "com_16": "cabai_rawit_merah",
    "com_14": "cabai_merah_keriting",
    "com_13": "cabai_merah_besar",
    "com_15": "cabai_rawit_hijau",
    "com_11": "bawang_merah",
    "com_12": "bawang_putih",
    "com_10": "telur_ayam",
    "com_7": "daging_ayam",
    "com_8": "daging_sapi",
    "com_17": "minyak_goreng_curah",
    "com_18": "minyak_goreng_kemasan",
    "com_20": "gula_premium",
    "com_21": "gula_lokal",
}

# Komoditas kunci yang wajib tersedia (validasi)
REQUIRED = {"beras_premium", "cabai_rawit_merah", "bawang_merah", "telur_ayam"}

# Minimal provinsi yang harus punya data valid
MIN_PROVINSI = 20


def download_json(url: str, timeout: int = 45) -> dict | None:
    try:
        req = Request(url, headers={"User-Agent": USER_AGENT})
        with urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"[GAGAL] {url} -> {e}")
        return None


def main() -> None:
    print("=" * 55)
    print(f"Fetch Sembako PER PROVINSI (PIHPS) - {TODAY}")
    print("=" * 55)

    payload = download_json(API_URL)
    if not payload or "data" not in payload:
        print("[GAGAL] Respons API kosong — data-wilayah.json tidak diubah.")
        sys.exit(1)

    tanggal = payload.get("tanggal") or TODAY
    print(f"Tanggal data sumber: {tanggal}")

    provinsi: dict[str, dict[str, int]] = {}

    for item in payload["data"]:
        kom = item.get("komoditas") or {}
        key = COMMODITIES.get(kom.get("id"))
        if not key:
            continue
        for h in item.get("harga") or []:
            w = h.get("wilayah") or {}
            if w.get("level") != "provinsi":
                continue
            nama = (w.get("nama") or "").strip()
            harga = h.get("harga")
            if not nama or not isinstance(harga, (int, float)) or harga <= 0:
                continue
            provinsi.setdefault(nama, {})[key] = round(harga)

    # --- Validasi ---
    if len(provinsi) < MIN_PROVINSI:
        print(f"[GAGAL] Hanya {len(provinsi)} provinsi (< {MIN_PROVINSI}) — batal.")
        sys.exit(1)

    kurang = [p for p in provinsi if not REQUIRED.issubset(provinsi[p])]
    if len(kurang) > len(provinsi) * 0.2:
        print(f"[GAGAL] Terlalu banyak provinsi tanpa komoditas kunci: {kurang}")
        sys.exit(1)
    for p in kurang:  # buang provinsi yang datanya timpang
        print(f"  [LEWATI] {p}: komoditas kunci kurang")
        provinsi.pop(p, None)

    # --- Simpan ---
    out = {
        "sumber": API_SUMBER,
        "sumber_url": API_SUMBER_URL,
        "tanggal": tanggal,
        "diperbarui": TODAY,
        "jumlah_provinsi": len(provinsi),
        "provinsi": dict(sorted(provinsi.items())),
    }
    DATA_FILE.write_text(
        json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    # Ringkasan
    sampel = sorted(provinsi.items())[:3]
    print(f"\n[SUKSES] {len(provinsi)} provinsi x {len(COMMODITIES)} komoditas "
          f"-> {DATA_FILE}")
    for nama, harga in sampel:
        print(f"  {nama}: beras premium Rp{harga.get('beras_premium', 0):,}"
              f" / cabai rawit Rp{harga.get('cabai_rawit_merah', 0):,}")


if __name__ == "__main__":
    main()
