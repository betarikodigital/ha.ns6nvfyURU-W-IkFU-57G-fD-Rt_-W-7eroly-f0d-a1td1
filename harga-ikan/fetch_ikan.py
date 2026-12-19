#!/usr/bin/env python3
"""
fetch_ikan.py
Mengambil harga ikan harian dari 3 sumber resmi + berita, lalu regenerate
halaman /harga-ikan/ secara penuh (pola generate_wilayah.py, bukan swap update.py):

1. SP2KP Kemendag (api-sp2kp.kemendag.go.id) — harga konsumen harian per provinsi
   untuk 5 komoditas: Ikan Kembung, Bandeng, Teri, Tongkol, Udang Basah.
   Terverifikasi publik tanpa autentikasi (Des 2026).
2. PIPP KKP (pipp.kkp.go.id) — harga rata-rata ikan hasil tangkapan di pelabuhan
   (level nelayan), Harian, ± 200 jenis. Lambat (bisa >60 s) → retry panjang.
3. MI KKP (mi.kkp.go.id) — harga bulanan per provinsi per pulau (cadangan MI).
4. Google News RSS — berita harga ikan terbaru (segar harian, rich result News).

Output:
- data.json  : blok "ikan" (harga provinsi, nasional, PIPP, berita, meta)
- harga-ikan/index.html : halaman penuh diregenerasi dari data terbaru

Jalankan dari root repo (sama seperti fetch_sembako.py).
"""

from __future__ import annotations

import json
import math
import re
import statistics
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from html import escape
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

# ====================== KONFIGURASI ======================
ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "data.json"
PAGE_FILE = ROOT / "harga-ikan" / "index.html"

TODAY = datetime.now()
TODAY_ISO = TODAY.strftime("%Y-%m-%d")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

# --- Sumber 1: SP2KP Kemendag (harian, per provinsi) ---
SP2KP_VARIANTS = {
    30: {"key": "kembung", "label": "Ikan Kembung", "satuan": "kg",
         "range": (15_000, 120_000), "tipe": "laut"},
    24: {"key": "bandeng", "label": "Ikan Bandeng", "satuan": "kg",
         "range": (20_000, 90_000), "tipe": "budidaya"},
    23: {"key": "teri", "label": "Ikan Teri", "satuan": "kg",
         "range": (15_000, 250_000), "tipe": "laut"},
    20: {"key": "tongkol", "label": "Ikan Tongkol", "satuan": "kg",
         "range": (12_000, 60_000), "tipe": "laut"},
    40: {"key": "udang_basah", "label": "Udang Basah", "satuan": "kg",
         "range": (40_000, 200_000), "tipe": "laut"},
}

# --- Sumber 2: PIPP KKP (harian, level pelabuhan/nelayan) ---
PIPP_DAILY_URL = (
    "https://pipp.kkp.go.id/beranda/"
    "dt-harga-rata-rata-ikan-yang-didaratkan?showDataBy=Harian&jenisIkanSelected="
)
# Hanya ikan laut populer yang dicari pengguna (dari riset keyword) dipakai
# untuk kartu; daftar lengkap tetap disimpan di data.json.
PIPP_PICKS = {
    "Cakalang": "cakalang",
    "Kakap merah": "kakap_merah",
    "Kakap Merah": "kakap_merah",
    "Tenggiri": "tenggiri",
    "Cumi-cumi": "cumi_cumi",
    "Kerapu sunu": "kerapu_sunu",
    "Kerapu karang": "kerapu_karang",
    "Rajungan": "rajungan",
    "Kepiting bakau": "kepiting_bakau",
    "Bawal putih": "bawal_putih",
    "Bawal hitam": "bawal_hitam",
    "Baronang": "baronang",
    "Teri": "teri_pipp",
    "Tongkol abu-abu": "tongkol_abu",
    "Tongkol banyar": "tongkol_banyar",
    "Kembung lelaki": "kembung_lelaki",
    "Kembung perempuan": "kembung_perempuan",
    "Bandeng": "bandeng_pipp",
}

# --- Sumber 3: MI KKP (bulanan, per provinsi) ---
MI_ISLANDS = ["JAWA", "SUMATERA", "SULAWESI", "KALIMANTAN", "BALI-NT", "MALUKU-PAPUA"]
MI_URL = "https://mi.kkp.go.id/api_harga_detail.php?pulau="

# --- Sumber 4: Berita ---
NEWS_RSS = (
    "https://news.google.com/rss/search?"
    "q=harga+ikan+OR+lele+OR+udang+OR+nelayan+Indonesia&hl=id&gl=ID&ceid=ID:id"
)

MONTHS = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
          "Agustus", "September", "Oktober", "November", "Desember"]


def fmt_tanggal(iso: str) -> str:
    """'2026-12-18' -> '18 Desember 2026'"""
    try:
        y, m, d = (int(x) for x in iso.split("-"))
        return f"{d} {MONTHS[m - 1]} {y}"
    except Exception:
        return iso


def rupiah(n) -> str:
    return "Rp" + f"{int(round(float(n))):,}".replace(",", ".")


def get_json(url: str, timeout: int = 30, headers: dict | None = None) -> dict | None:
    h = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        h.update(headers)
    try:
        req = Request(url, headers=h)
        with urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except (URLError, HTTPError, TimeoutError, json.JSONDecodeError) as e:
        print(f"  [GAGAL] {url[:80]}... → {e}")
        return None


def get_text(url: str, timeout: int = 30, headers: dict | None = None) -> str | None:
    h = {"User-Agent": USER_AGENT}
    if headers:
        h.update(headers)
    try:
        req = Request(url, headers=h)
        with urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except (URLError, HTTPError, TimeoutError) as e:
        print(f"  [GAGAL] {url[:80]}... → {e}")
        return None


# ====================== SUMBER 1: SP2KP ======================
def fetch_sp2kp() -> tuple[dict, dict, str | None]:
    """Harga konsumen harian per provinsi untuk 5 komoditas Kemendag.

    Return: (nasional, provinsi_detail)
      nasional: {key: {'harga','label','delta_pct','n_prov'}}
      provinsi_detail: {provinsi: {key: {'harga','delta_pct'}}}
    """
    print("→ [1/4] SP2KP Kemendag (harian, per provinsi)")
    # Coba sampai 3 hari ke belakang (Minggu/layanan gangguan → data kosong)
    nasional: dict = {}
    prov_detail: dict[str, dict] = {}
    used_date = None
    for back in range(3):
        tgl = (TODAY - timedelta(days=back)).strftime("%Y-%m-%d")
        print(f"  tanggal {tgl}...")
        ok_count = 0
        nasional_try: dict = {}
        prov_try: dict[str, dict] = {}
        for vid, meta in SP2KP_VARIANTS.items():
            d = get_json(
                "https://api-sp2kp.kemendag.go.id/report/api/"
                f"average-price/province-comparison?variant_id={vid}&tanggal={tgl}",
                timeout=30,
                headers={"Referer": "https://sp2kp.kemendag.go.id/",
                         "Origin": "https://sp2kp.kemendag.go.id"},
            )
            if not d or d.get("status") != "success":
                continue
            data = d.get("data") or {}
            items = data.get("items") or []
            vals = [i["harga"] for i in items
                    if isinstance(i.get("harga"), (int, float)) and i["harga"] > 0]
            if len(vals) < 20:
                print(f"    ✗ {meta['label']}: hanya {len(vals)} provinsi")
                continue
            avg = statistics.mean(vals)
            low, high = meta["range"]
            if not (low <= avg <= high):
                print(f"    ✗ {meta['label']}: rata-rata {avg:,.0f} di luar rentang wajar")
                continue
            prev_vals = [i["harga_sebelumnya"] for i in items
                         if isinstance(i.get("harga_sebelumnya"), (int, float))
                         and i["harga_sebelumnya"] > 0]
            prev_avg = statistics.mean(prev_vals) if len(prev_vals) >= 20 else None
            nasional_try[meta["key"]] = {
                "harga": round(avg),
                "label": meta["label"],
                "satuan": meta["satuan"],
                "delta_pct": (round((avg - prev_avg) / prev_avg * 100, 1)
                              if prev_avg else None),
                "n_prov": len(vals),
                "variant_id": vid,
            }
            for i in items:
                if isinstance(i.get("harga"), (int, float)) and i["harga"] > 0:
                    prov = (i.get("nama_provinsi") or "").strip()
                    if prov:
                        prov_try.setdefault(prov, {})[meta["key"]] = {
                            "harga": round(i["harga"]),
                            "delta_pct": i.get("disparitas_pct"),
                        }
            ok_count += 1
            print(f"    ✓ {meta['label']}: Rp{avg:,.0f} ({len(vals)} prov)")
        if ok_count >= 4:
            used_date = tgl
            nasional, prov_detail = nasional_try, prov_try
            break
    if used_date is None:
        print("  [SP2KP GAGAL SEMUA] — pakai data lama bila ada")
    else:
        print(f"  SP2KP OK, data tanggal {used_date}")
    return nasional, prov_detail, used_date


# ====================== SUMBER 2: PIPP ======================
def fetch_pipp() -> tuple[dict, list]:
    """Harga ikan laut di pelabuhan (PIPP Harian). Return (picks, semua)."""
    print("→ [2/4] PIPP KKP (harga pelabuhan, harian)")
    payload = None
    for attempt in range(3):
        d = get_json(
            PIPP_DAILY_URL, timeout=90,
            headers={"X-Requested-With": "XMLHttpRequest",
                     "Referer": "https://pipp.kkp.go.id/"},
        )
        if d and isinstance(d.get("data"), list) and d["data"]:
            payload = d
            break
        print(f"  percobaan {attempt + 1}/3 gagal/timeout, tunggu 5 s...")
        import time as _t
        _t.sleep(5)
    if not payload:
        print("  [PIPP GAGAL] — dilewati (best-effort)")
        return {}, []
    rows = payload["data"]
    picks: dict = {}
    for r in rows:
        nm = (r.get("nama_jenis_ikan") or "").strip()
        if nm in PIPP_PICKS and r.get("harga_rata_rata"):
            key = PIPP_PICKS[nm]
            if key not in picks:  # nama ganda → ambil kemunculan pertama
                picks[key] = {
                    "harga": int(round(float(r["harga_rata_rata"]))),
                    "label": nm,
                    "latin": (r.get("nama_latin") or "").strip(),
                }
    # simpan seluruh tabel (dipangkas: hanya kolom penting, urut abjad)
    semua = sorted(
        (
            {"nama": (r.get("nama_jenis_ikan") or "").strip(),
             "latin": (r.get("nama_latin") or "").strip(),
             "harga": int(round(float(r["harga_rata_rata"] or 0)))}
            for r in rows if r.get("harga_rata_rata")
        ),
        key=lambda x: x["nama"].lower(),
    )
    print(f"  ✓ PIPP: {len(picks)} pilihan + {len(semua)} jenis total")
    return picks, semua


# ====================== SUMBER 3: MI KKP ======================
def fetch_mi() -> dict:
    """Harga bulanan per provinsi (MI KKP). Return {provinsi: {komoditas: harga}}."""
    print("→ [3/4] MI KKP (bulanan, per provinsi — cadangan)")
    out: dict[str, dict] = {}
    periode = None
    for island in MI_ISLANDS:
        d = get_json(MI_URL + island, timeout=60,
                     headers={"Referer": "https://mi.kkp.go.id/"})
        if not d or not isinstance(d.get("data"), list):
            continue
        periode = (d.get("periods") or [None])[-1]
        for row in d["data"]:
            prov = (row.get("provinsi") or "").strip()
            kom = (row.get("komoditas") or "").strip()
            prices = row.get("prices") or []
            if prov and kom and prices and isinstance(prices[-1], (int, float)):
                out.setdefault(prov, {})[kom] = round(prices[-1])
    print(f"  ✓ MI KKP: {len(out)} provinsi, periode {periode}")
    return {"provinsi": out, "periode": periode}


# ====================== SUMBER 4: BERITA ======================
def fetch_news() -> list[dict]:
    """Berita harga ikan dari Google News RSS (max 8, umur < 3 hari)."""
    print("→ [4/4] Google News RSS (berita)")
    xml_text = get_text(NEWS_RSS, timeout=30)
    if not xml_text:
        return []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    cutoff = TODAY - timedelta(days=3)
    items: list[dict] = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        src = ""
        # <source url="...">Nama Media</source>
        src_el = item.find("source")
        if src_el is not None:
            src = (src_el.text or "").strip()
        if not title or not link:
            continue
        try:
            dt = datetime.strptime(pub, "%a, %d %b %Y %H:%M:%S %Z")
        except ValueError:
            dt = TODAY
        if dt < cutoff:
            continue
        # buang " - Media" di akhir judul Google News
        title_clean = re.sub(r"\s+-\s+[^-]+$", "", title)
        items.append({
            "title": title_clean[:160],
            "link": link,
            "sumber": src,
            "tanggal": dt.strftime("%Y-%m-%d"),
        })
        if len(items) >= 8:
            break
    print(f"  ✓ Berita: {len(items)} item")
    return items


# ====================== VALIDASI ======================
def validate_block(old: dict | None, new: dict) -> bool:
    """Cek lonjakan tak wajar antar-update (pola fetch_sembako)."""
    if not old:
        return True
    old_h = old.get("nasional") or {}
    for k, v in (new.get("nasional") or {}).items():
        ov = old_h.get(k)
        if not isinstance(ov, dict):
            continue
        oh = ov.get("harga")
        nh = v.get("harga")
        if not isinstance(oh, (int, float)) or not isinstance(nh, (int, float)):
            continue
        if oh > 0 and abs(nh - oh) / oh * 100 > 40:
            print(f"  [VALIDASI] {k}: lonjakan {abs(nh - oh) / oh * 100:.0f}% "
                  f"({oh:,.0f} → {nh:,.0f})")
            return False
    return True


def main() -> None:
    print("=" * 55)
    print(f"Fetch Ikan — {TODAY_ISO}")
    print("=" * 55)

    # ---------- muat data lama ----------
    data = {}
    if DATA_FILE.exists():
        try:
            data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            print("[PERINGATAN] data.json rusak — mulai dari objek kosong")
    old_ikan = data.get("ikan")

    # ---------- fetch semua sumber ----------
    sp2kp_nas, sp2kp_prov, sp2kp_date = fetch_sp2kp()
    pipp_picks, pipp_all = fetch_pipp()
    mi = fetch_mi()
    news = fetch_news()

    # ---------- gabung & putuskan data yang dipakai ----------
    if sp2kp_nas:
        block_ok = validate_block(old_ikan, {"nasional": sp2kp_nas})
        if not block_ok:
            print("[PERINGATAN] Validasi gagal — halaman tetap dibuat, "
                  "data SP2KP baru TIDAK dipakai; data lama dipertahankan")
            if old_ikan and old_ikan.get("nasional"):
                sp2kp_nas = old_ikan["nasional"]
                sp2kp_prov = old_ikan.get("provinsi") or sp2kp_prov
                sp2kp_date = old_ikan.get("tanggal") or sp2kp_date
    if not sp2kp_nas and old_ikan and old_ikan.get("nasional"):
        print("[INFO] SP2KP gagal → pakai data lama")
        sp2kp_nas = old_ikan["nasional"]
        sp2kp_prov = old_ikan.get("provinsi") or {}
        sp2kp_date = old_ikan.get("tanggal")

    pipp_stale_note = None
    if not pipp_picks and old_ikan:
        pipp_picks = old_ikan.get("pipp") or {}
        pipp_all = old_ikan.get("pipp_semua") or []
        pipp_stale_note = "cached"

    if sp2kp_nas:
        data["ikan"] = {
            "nasional": sp2kp_nas,
            "provinsi": sp2kp_prov,
            "tanggal": sp2kp_date,
            "pipp": pipp_picks,
            "pipp_semua": pipp_all,
            "pipp_note": pipp_stale_note,
            "mi": mi,
            "berita": news,
            "diperbarui": TODAY_ISO,
            "sumber": "SP2KP Kemendag, PIPP KKP, MI KKP",
            "sumber_url": "https://sp2kp.kemendag.go.id/",
        }
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"\n[SUKSES] data.json → blok 'ikan' ({len(sp2kp_nas)} komoditas, "
              f"{len(sp2kp_prov)} provinsi, {len(pipp_picks)} pilihan PIPP, "
              f"{len(news)} berita)")
    else:
        print("\n[GAGAL] SP2KP kosong & tidak ada data lama — halaman tidak dibuat")
        sys.exit(1)

    # ---------- regenerate halaman ----------
    try:
        import gen_ikan_html
        gen_ikan_html.build(data)
        print("[SUKSES] harga-ikan/index.html diregenerasi")
    except ImportError:
        print("[INFO] gen_ikan_html.py tidak ditemukan — lewati render (hanya data)")
    except Exception as e:
        print(f"[ERROR] render gagal: {e}")
        raise


if __name__ == "__main__":
    main()
