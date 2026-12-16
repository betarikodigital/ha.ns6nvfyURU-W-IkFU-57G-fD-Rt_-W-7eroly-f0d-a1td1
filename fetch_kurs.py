#!/usr/bin/env python3
"""
fetch_kurs.py
Mengambil kurs valuta asing (fokus USD) dengan Validasi Multi-Sumber.
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
import statistics

# ====================== KONFIGURASI ======================
DATA_FILE = Path("data.json")
TODAY = datetime.now().strftime("%Y-%m-%d")

# Batas toleransi
MAX_DIFF_PCT = 0.8          # Selisih maksimal antar sumber (%)
MAX_CHANGE_PCT = 2.5        # Perubahan maksimal dibanding data lama (%)
USD_RANGE = (15000, 20000)  # Rentang wajar USD/IDR

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

# ====================== HELPER ======================
def download(url: str, timeout: int = 12) -> str | None:
    try:
        req = Request(url, headers={"User-Agent": USER_AGENT})
        with urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"  [GAGAL] {url} → {e}")
        return None


def download_json(url: str, timeout: int = 12) -> dict | None:
    text = download(url, timeout)
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        return None


def clean_number(text) -> float | None:
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    cleaned = re.sub(r"[^\d.]", "", str(text).replace(",", "."))
    try:
        return float(cleaned)
    except ValueError:
        return None


# ====================== SUMBER ======================
def fetch_frankfurter_bi() -> dict | None:
    """Frankfurter - provider Bank Indonesia (gratis & stabil)"""
    print("→ Mencoba sumber: Frankfurter (BI)")
    url = "https://api.frankfurter.dev/v2/providers/bi/rates"
    data = download_json(url)
    if not data or "rates" not in data:
        return None

    # Frankfurter biasanya return base EUR, kita butuh USD/IDR
    # Coba ambil dari rates
    rates = data.get("rates", {})
    usd = rates.get("USD")
    idr = rates.get("IDR")

    if usd and idr:
        # Konversi ke USD/IDR
        kurs = idr / usd
    elif idr and data.get("base") == "USD":
        kurs = idr
    else:
        # Fallback: ambil langsung jika ada
        return None

    return {
        "usd_tengah": round(kurs, 2),
        "source_name": "Frankfurter (Bank Indonesia)",
        "source_url": url,
        "jenis": "Kurs Referensi BI via Frankfurter",
        "tanggal_kurs": data.get("date", TODAY),
    }


def fetch_frankfurter_ecb() -> dict | None:
    """Frankfurter default (ECB) sebagai fallback"""
    print("→ Mencoba sumber: Frankfurter (ECB)")
    url = "https://api.frankfurter.dev/v2/rates?base=USD&quotes=IDR"
    data = download_json(url)
    if not data or "rates" not in data:
        return None

    idr = data["rates"].get("IDR")
    if not idr:
        return None

    return {
        "usd_tengah": round(float(idr), 2),
        "source_name": "Frankfurter (ECB)",
        "source_url": url,
        "jenis": "Kurs Referensi ECB",
        "tanggal_kurs": data.get("date", TODAY),
    }


def fetch_exchangerate_api() -> dict | None:
    """ExchangeRate-API (gratis, tanpa key untuk basic)"""
    print("→ Mencoba sumber: ExchangeRate-API")
    url = "https://open.er-api.com/v6/latest/USD"
    data = download_json(url)
    if not data or data.get("result") != "success":
        return None

    idr = data.get("rates", {}).get("IDR")
    if not idr:
        return None

    return {
        "usd_tengah": round(float(idr), 2),
        "source_name": "ExchangeRate-API",
        "source_url": url,
        "jenis": "Mid-market rate",
        "tanggal_kurs": data.get("time_last_update_utc", TODAY)[:10],
    }


# Daftar sumber berurutan prioritas
SOURCES = [
    fetch_frankfurter_bi,
    fetch_frankfurter_ecb,
    fetch_exchangerate_api,
]


# ====================== VALIDASI MULTI-SUMBER ======================
def collect_sources(max_sources: int = 3) -> list[dict]:
    """Ambil data dari beberapa sumber"""
    results = []
    for fetcher in SOURCES:
        if len(results) >= max_sources:
            break
        try:
            res = fetcher()
            if res and res.get("usd_tengah"):
                # Range check individu
                if USD_RANGE[0] <= res["usd_tengah"] <= USD_RANGE[1]:
                    results.append(res)
                    print(f"  ✓ {res['source_name']}: Rp {res['usd_tengah']:,.2f}")
                else:
                    print(f"  ✗ {res['source_name']}: di luar rentang wajar")
        except Exception as e:
            print(f"  ✗ Error: {e}")
    return results


def validate_consensus(sources: list[dict]) -> tuple[bool, float, list[str]]:
    """
    Validasi konsensus antar sumber.
    Return: (is_valid, final_kurs, messages)
    """
    messages = []
    if not sources:
        return False, 0, ["Tidak ada sumber yang berhasil"]

    values = [s["usd_tengah"] for s in sources]
    avg = statistics.mean(values)

    # Cek selisih antar sumber
    max_val = max(values)
    min_val = min(values)
    diff_pct = ((max_val - min_val) / avg) * 100 if avg else 0

    if diff_pct > MAX_DIFF_PCT:
        messages.append(
            f"Selisih antar sumber terlalu besar: {diff_pct:.2f}% "
            f"(maks {MAX_DIFF_PCT}%)"
        )
        return False, avg, messages

    # Ambil sumber prioritas tertinggi yang valid
    final = sources[0]["usd_tengah"]
    messages.append(f"Konsensus tercapai (selisih {diff_pct:.2f}%)")
    return True, final, messages


def validate_change(new_kurs: float, old_kurs: float | None) -> tuple[bool, list[str]]:
    """Deteksi perubahan ekstrem dibanding data sebelumnya"""
    messages = []
    if not old_kurs or old_kurs <= 0:
        return True, messages

    change_pct = abs(new_kurs - old_kurs) / old_kurs * 100
    if change_pct > MAX_CHANGE_PCT:
        messages.append(
            f"Perubahan terlalu besar: {change_pct:.2f}% "
            f"(dari {old_kurs:,.2f} → {new_kurs:,.2f})"
        )
        return False, messages

    return True, messages


# ====================== MAIN ======================
def main():
    print("=" * 55)
    print(f"Fetch Kurs (Validasi Multi-Sumber) - {TODAY}")
    print("=" * 55)

    if not DATA_FILE.exists():
        print("data.json tidak ditemukan!")
        sys.exit(1)

    with open(DATA_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Ambil kurs lama
    old_kurs = None
    if "kurs" in data and "usd" in data["kurs"]:
        old = data["kurs"]["usd"]
        if isinstance(old, dict):
            old_kurs = old.get("tengah") or old.get("jual") or old.get("beli")
        else:
            old_kurs = old
    elif "harga" in data and "usd" in data["harga"]:
        old_kurs = data["harga"]["usd"]

    # 1. Kumpulkan dari beberapa sumber
    sources = collect_sources(max_sources=3)

    if not sources:
        print("\n[GAGAL] Tidak ada sumber yang berhasil diambil.")
        sys.exit(1)

    # 2. Validasi konsensus
    is_consensus, final_kurs, msg_consensus = validate_consensus(sources)
    for m in msg_consensus:
        print(f"  {m}")

    if not is_consensus:
        print("\n[PERINGATAN] Konsensus gagal. Data TIDAK diupdate.")
        sys.exit(1)

    # 3. Validasi perubahan
    is_change_ok, msg_change = validate_change(final_kurs, old_kurs)
    for m in msg_change:
        print(f"  {m}")

    if not is_change_ok:
        print("\n[PERINGATAN] Perubahan ekstrem terdeteksi. Data TIDAK diupdate.")
        print("Periksa manual jika memang ada pergerakan besar.")
        sys.exit(1)

    # 4. Update data.json
    primary = sources[0]

    # Struktur yang rapi
    data["kurs"] = {
        "usd": {
            "tengah": round(final_kurs, 2),
            # Jika nanti ada jual-beli bisa ditambah
        },
        "sumber": primary["source_name"],
        "sumber_url": primary["source_url"],
        "jenis_kurs": primary.get("jenis", "Referensi"),
        "tanggal_kurs": primary.get("tanggal_kurs", TODAY),
        "diperbarui": TODAY,
        "validated": True,
        "sumber_lain": [
            {
                "nama": s["source_name"],
                "kurs": s["usd_tengah"],
                "url": s["source_url"]
            } for s in sources[1:]
        ],
    }

    # Kompatibilitas dengan struktur lama (jika masih dipakai)
    if "harga" not in data:
        data["harga"] = {}
    data["harga"]["usd"] = round(final_kurs, 2)

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print("\n[SUKSES] Kurs berhasil diupdate.")
    print(f"USD/IDR : Rp {final_kurs:,.2f}")
    print(f"Sumber  : {primary['source_name']}")
    print(f"Tanggal : {primary.get('tanggal_kurs', TODAY)}")
    print(f"Jumlah sumber tervalidasi: {len(sources)}")


if __name__ == "__main__":
    main()
