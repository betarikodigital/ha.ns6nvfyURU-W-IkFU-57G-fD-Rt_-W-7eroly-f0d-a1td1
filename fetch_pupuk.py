#!/usr/bin/env python3
"""
fetch_pupuk.py — pembaru harian halaman harga-pupuk tarifharga.com.

Dijalankan oleh GitHub Actions (workflow "Update harga") 2x sehari.
Tugasnya:
  1. Ambil benchmark harga pupuk dunia dari IndexMundi (data World Bank
     Pink Sheet): urea, KCL, DAP, TSP, rock phosphate — validasi + fallback.
  2. Ambil kurs USD/IDR dari data.json (hasil fetch_kurs.py).
  3. Hitung konversi rupiah per kg.
  4. Perbarui data_pupuk.json (dengan backup data_pupuk.last.json).
  5. Tambal halaman harga-pupuk/index.html lewat penanda id (pp-*/gb-*)
     + sapuan tanggal "Dicek" -> hari ini.
  6. Mirror ringkas ke data.json -> key "pupuk" (untuk verifikasi workflow).

Prinsip aman (mengikuti fetch_iphone.py):
  - Sumber gagal / lonjakan tak wajar -> pakai data lama, JANGAN gagal total.
  - data_pupuk.json adalah sumber kebenaran: edit harga di situ (misal HET
    baru lewat SK baru), jalankan ulang skrip ini, halaman ikut terbarui.

Jalankan dari root repo:  python fetch_pupuk.py
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_PUPUK = ROOT / "data_pupuk.json"
DATA_PUPUK_LAST = ROOT / "data_pupuk.last.json"
DATA_JSON = ROOT / "data.json"
PAGE = ROOT / "harga-pupuk" / "index.html"

TODAY = date.today()
TODAY_ISO = TODAY.strftime("%Y-%m-%d")
BULAN_ID = {1: "Januari", 2: "Februari", 3: "Maret", 4: "April", 5: "Mei",
            6: "Juni", 7: "Juli", 8: "Agustus", 9: "September",
            10: "Oktober", 11: "November", 12: "Desember"}
TODAY_LONG = f"{TODAY.day} {BULAN_ID[TODAY.month]} {TODAY.year}"

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
              "AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/120.0.0.0 Safari/537.36")

# Komoditas World Bank -> slug IndexMundi + rentang valid (USD/ton)
# + perubahan maksimum yang wajar dibanding data tersimpan
KOMODITAS = {
    "gb-urea": {"slug": "urea", "label": "Urea (Black Sea, FOB)",
                "lo": 100, "hi": 1600, "maks_perubahan": 1.00},
    "gb-kcl": {"slug": "potassium-chloride", "label": "KCL / MOP",
               "lo": 80, "hi": 1200, "maks_perubahan": 0.60},
    "gb-dap": {"slug": "dap-fertilizer", "label": "DAP",
               "lo": 150, "hi": 1600, "maks_perubahan": 0.60},
    "gb-tsp": {"slug": "triple-superphosphate", "label": "TSP",
               "lo": 120, "hi": 1200, "maks_perubahan": 0.60},
    "gb-rp": {"slug": "rock-phosphate", "label": "Rock phosphate",
              "lo": 40, "hi": 600, "maks_perubahan": 0.50},
}

# ---------------------------------------------------------------------------
# Util
# ---------------------------------------------------------------------------
def fmt_id(n: float) -> str:
    return f"{n:,.0f}".replace(",", ".")

def fmt_usd(n: float) -> str:
    return f"{n:,.2f}".replace(",", "@").replace(".", ",").replace("@", ".")

def download(url: str, timeout: int = 25) -> str | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"  [GAGAL] {url} -> {e}")
        return None

# ---------------------------------------------------------------------------
# 1) Benchmark dunia dari IndexMundi
# ---------------------------------------------------------------------------
def ambil_indexmundi(slug: str) -> dict | None:
    """Ambil baris harga bulanan terakhir dari halaman komoditas IndexMundi."""
    for bulan_param in ("12", "24", "60"):
        url = f"https://www.indexmundi.com/commodities/?commodity={slug}&months={bulan_param}"
        html = download(url)
        if not html:
            time.sleep(3)
            continue
        baris = []
        for tabel in re.findall(r"<table[^>]*>.*?</table>", html, re.S):
            for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", tabel, re.S):
                sel = [re.sub(r"<[^>]+>", "", c).strip()
                       for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
                if len(sel) >= 2 and re.match(r"[A-Z][a-z]{2} \d{4}", sel[0]):
                    try:
                        ub = sel[2] if len(sel) >= 3 else "-"
                        baris.append((sel[0], float(sel[1]), ub))
                    except ValueError:
                        pass
        if baris:
            bulan_txt, harga, ub = baris[-1]
            m = re.match(r"([A-Z][a-z]{2}) (\d{4})", bulan_txt)
            EN2ID = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
                     "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12}
            if m and m.group(1) in EN2ID:
                return {"per": f"{m.group(2)}-{EN2ID[m.group(1)]:02d}",
                        "usd": harga, "perubahan_sumber": ub}
        time.sleep(3)
    return None

def format_perubahan(ub_sumber: str, lama_usd: float | None, baru_usd: float) -> str:
    """Utamakan % perubahan bulan-ke-bulan dari sumber (IndexMundi/World Bank).
    Fallback: hitung dari data tersimpan jika sumber tidak menyediakan."""
    m = re.match(r"^([+-]?\d+(?:\.\d+)?)%$", ub_sumber.strip())
    if m:
        val = float(m.group(1))
        tanda = "+" if val >= 0 else "-"
        return tanda + f"{abs(val):.1f}".replace(".", ",") + "%"
    if lama_usd:
        delta = (baru_usd - lama_usd) / lama_usd * 100
        return ("+" if delta >= 0 else "-") + f"{abs(delta):.1f}".replace(".", ",") + "%"
    return "-"

def fetch_global(lama: dict) -> dict:
    items_lama = {g["id"]: g for g in lama.get("items", [])}
    hasil, gagal = [], []
    for cid, cfg in KOMODITAS.items():
        raw = ambil_indexmundi(cfg["slug"])
        time.sleep(2)
        if raw is None:
            gagal.append(cid)
            lama_it = items_lama.get(cid)
            if lama_it:
                hasil.append(dict(lama_it))
                print(f"  [FALLBACK] {cid}: sumber gagal, pakai data lama "
                      f"(US${fmt_usd(lama_it['usd'])}/t, per {lama_it['per']})")
            continue
        usd_baru, per_baru = raw["usd"], raw["per"]
        if not (cfg["lo"] <= usd_baru <= cfg["hi"]):
            print(f"  [TOLAK] {cid}: US${fmt_usd(usd_baru)} di luar rentang "
                  f"wajar {cfg['lo']}-{cfg['hi']}")
            lama_it = items_lama.get(cid)
            if lama_it:
                hasil.append(dict(lama_it))
            continue
        it = {"id": cid, "nama": items_lama.get(cid, {}).get("nama", cfg["label"]),
              "usd": usd_baru, "per": per_baru}
        lama_it = items_lama.get(cid)
        lama_usd = lama_it.get("usd") if lama_it else None
        it["per_bulan"] = format_perubahan(raw.get("perubahan_sumber", "-"),
                                            lama_usd, usd_baru)
        if lama_usd:
            delta = (usd_baru - lama_usd) / lama_usd
            if abs(delta) > cfg["maks_perubahan"]:
                print(f"  [PERINGATAN] {cid}: perubahan {delta*100:.1f}% "
                      f"(US${fmt_usd(lama_usd)} -> {fmt_usd(usd_baru)})")
        hasil.append(it)
        print(f"  [OK] {cid}: US${fmt_usd(usd_baru)}/ton per {per_baru} "
              f"({it['per_bulan']} bulan-ke-bulan)")
    return {"items": hasil, "gagal": gagal}

# ---------------------------------------------------------------------------
# 2) Kurs dari data.json
# ---------------------------------------------------------------------------
def ambil_kurs(lama: float) -> tuple[float, str]:
    if DATA_JSON.exists():
        try:
            d = json.loads(DATA_JSON.read_text(encoding="utf-8"))
            k = d.get("kurs") or {}
            usd = k.get("usd") or (d.get("harga") or {}).get("usd")
            if isinstance(usd, dict):          # bentuk {"tengah": 18406.25}
                usd = usd.get("tengah") or usd.get("jual")
            if isinstance(usd, (int, float)) and 10000 < usd < 25000:
                tgl = str(k.get("diperbarui", ""))[:10]
                try:
                    usia = (datetime.strptime(tgl, "%Y-%m-%d").date() - TODAY).days
                    segar = abs(usia) <= 4
                except ValueError:
                    segar = False
                print(f"  [KURS] Rp{fmt_id(usd)}/USD dari data.json "
                      f"(diperbarui {tgl}){' — SEGAR' if segar else ' — pakai saja'}")
                return float(usd), tgl
        except Exception as e:
            print(f"  [KURS] data.json tak terbaca: {e}")
    print(f"  [KURS-FALLBACK] pakai kurs lama Rp{fmt_id(lama)}/USD")
    return lama, TODAY_ISO

# ---------------------------------------------------------------------------
# 3) Tambal HTML
# ---------------------------------------------------------------------------
def patch_span(html: str, marker: str, nilai: str) -> tuple[str, bool]:
    """Ganti isi elemen bertanda id=... / class=... (penanda unik)."""
    if marker.startswith("#"):
        pat = re.compile(r'(id="' + re.escape(marker[1:]) + r'">)([^<]*)(<)')
    else:
        pat = re.compile(r'(class="' + re.escape(marker[1:]) + r'">)([^<]*)(<)')
    baru, n = pat.subn(lambda m: m.group(1) + nilai + m.group(3), html, count=0)
    return baru, n > 0

def sweep_tanggal(html: str) -> str:
    """Segarkan tanggal 'hari ini' (jendela 45 hari) -> hari ini.
    Tanggal historis (HET Okt 2025, data dunia Mar 2026, dll.) dibiarkan."""
    bulan_alt = "|".join(BULAN_ID.values())
    pat = re.compile(rf"\b(\d{{1,2}}) ({bulan_alt}) (\d{{4}})\b")

    def ganti(m):
        try:
            t = datetime(int(m.group(3)),
                         list(BULAN_ID.values()).index(m.group(2)) + 1,
                         int(m.group(1))).date()
        except ValueError:
            return m.group(0)
        if abs((TODAY - t).days) <= 45:
            return TODAY_LONG
        return m.group(0)

    html = pat.sub(ganti, html)
    # header <time> + schema dateModified + format ISO
    html = re.sub(r'(<time class="date num" datetime=")[^"]+(">)\d{1,2} [A-Za-z]+ \d{4}(</time>)',
                  r"\g<1>" + TODAY_ISO + r"\g<2>" + TODAY_LONG + r"\g<3>", html)
    html = re.sub(r'("dateModified": ")[^"]+(")', r"\g<1>" + TODAY_ISO + r"\g<2>", html)
    return html

def bulan_dari_per(per: str) -> str:
    """'2026-03' -> 'Maret 2026'."""
    return f"{BULAN_ID[int(per[5:7])]} {per[:4]}"

def patch_html(data: dict, bulan_lama: str, bulan_baru: str) -> None:
    if not PAGE.exists():
        print(f"  [SKIP] {PAGE} tidak ditemukan — lewati patch HTML")
        return
    html = PAGE.read_text(encoding="utf-8")
    n_ok, n_skip = 0, []

    # 3a. Kartu harga: span pp-*-pr dari field "tampil"
    semua_item = list(data["het"]["items"])
    for grup in data["kategori"].values():
        semua_item += grup
    for it in semua_item:
        html, ok = patch_span(html, f"#{it['id']}-pr", it["tampil"])
        if ok:
            n_ok += 1
        else:
            n_skip.append(it["id"] + "-pr")
    # HET: harga per sak
    for it in data["het"]["items"]:
        html, ok = patch_span(html, f"#{it['id']}-sak", "Rp" + fmt_id(it["harga_sak"]))
        if not ok:
            n_skip.append(it["id"] + "-sak")

    # 3b. Global: usd, idr, bulan, kurs
    for g in data["global"]["items"]:
        html, ok = patch_span(html, f"#{g['id']}-usd", "US$" + fmt_usd(g["usd"]))
        if not ok:
            n_skip.append(g["id"] + "-usd")
        html, ok = patch_span(html, f"#{g['id']}-idr", "Rp" + fmt_id(g["idr_kg"]) + "/kg")
        if not ok:
            n_skip.append(g["id"] + "-idr")
        # perubahan bulanan (dl di dalam blok details kartu)
        pat = re.compile(r'(id="' + re.escape(g["id"]) +
                         r'"[\s\S]{0,900}?Perubahan bulanan</dt><dd>)([^<]*)(</dd>)')
        html = pat.sub(lambda m: m.group(1) + g.get("per_bulan", "-") + m.group(3), html, count=1)

    # teks "per <bulan data>" di kartu & dl Berlaku (ikuti bulan data terbaru)
    if bulan_lama and bulan_lama != bulan_baru:
        html = html.replace(f"per {bulan_lama}", f"per {bulan_baru}")
        print(f"  [HTML] bulan data {bulan_lama} -> {bulan_baru}")

    html, ok = patch_span(html, "#gb-bulan", bulan_baru)
    if not ok:
        n_skip.append("gb-bulan")
    html, _ = patch_span(html, "#gb-kurs", fmt_usd(data["global"]["kurs_usd"]))
    # 5x tanggal kurs (class, semua kemunculan)
    html, _ = patch_span(html, ".gb-kurs-tgl", TODAY_LONG)

    # 3c. Sapuan tanggal
    html = sweep_tanggal(html)

    PAGE.write_text(html, encoding="utf-8")
    print(f"  [HTML] {n_ok} kartu harga ditambal; penanda hilang: "
          f"{n_skip if n_skip else 'tidak ada'}")

# ---------------------------------------------------------------------------
# 4) Mirror ke data.json (untuk verifikasi workflow)
# ---------------------------------------------------------------------------
def mirror_datajson(data: dict) -> None:
    if not DATA_JSON.exists():
        print("  [SKIP] data.json tidak ada — mirror dilewati")
        return
    d = json.loads(DATA_JSON.read_text(encoding="utf-8"))
    d["pupuk"] = {
        "tanggal": data["tanggal"],
        "diperbarui": TODAY_ISO,
        "global_per": data["global"]["data_per"],
        "kurs_usd": data["global"]["kurs_usd"],
        "usd_ton": {g["id"]: g["usd"] for g in data["global"]["items"]},
        "het": {it["id"]: it["harga_kg"] for it in data["het"]["items"]},
        "sumber": "Kepmentan 1117/2025 + World Bank Pink Sheet (IndexMundi)",
        "sumber_url": "https://tarifharga.com/harga-pupuk/",
    }
    DATA_JSON.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
    print("  [data.json] key 'pupuk' diperbarui (untuk cek kesegaran workflow)")

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    print("=" * 58)
    print(f"Fetch Pupuk — {TODAY_ISO}")
    print("=" * 58)

    if not DATA_PUPUK.exists():
        print("[FATAL] data_pupuk.json tidak ditemukan!")
        sys.exit(1)
    data = json.loads(DATA_PUPUK.read_text(encoding="utf-8"))
    if DATA_PUPUK_LAST.exists():
        shutil.copy(DATA_PUPUK, DATA_PUPUK_LAST)

    # --- global ---
    print("\n[1/4] Benchmark dunia (World Bank via IndexMundi):")
    global_lama = data.get("global") or {"items": [], "data_per": "2026-03"}
    per_lama = str(global_lama.get("data_per", ""))
    hasil = fetch_global(global_lama)
    if hasil["items"]:
        data["global"]["items"] = hasil["items"]
        # bulan data = bulan terbaru yang ditemukan
        per_baru = max(g["per"] for g in hasil["items"])
        data["global"]["data_per"] = per_baru
        if hasil["gagal"]:
            print(f"  [INFO] sumber gagal untuk: {', '.join(hasil['gagal'])} (pakai fallback)")
    else:
        print("  [FALLBACK] semua sumber gagal — pakai data global lama")
    bulan_lama_tampil = bulan_dari_per(per_lama) if per_lama else ""
    bulan_baru_tampil = bulan_dari_per(data["global"]["data_per"])

    # --- kurs ---
    print("\n[2/4] Kurs USD:")
    kurs, kurs_tgl = ambil_kurs(float(data["global"].get("kurs_usd") or 18400))
    data["global"]["kurs_usd"] = kurs
    for g in data["global"]["items"]:
        g["idr_kg"] = round(g["usd"] * kurs / 1000)

    # --- tulis data_pupuk.json ---
    print("\n[3/4] Tulis data_pupuk.json:")
    data["diperbarui"] = TODAY_ISO
    data["tanggal"] = TODAY_ISO if data.get("tanggal", "") < TODAY_ISO else data["tanggal"]
    DATA_PUPUK.write_text(json.dumps(data, indent=1, ensure_ascii=False),
                          encoding="utf-8")
    print(f"  [OK] data_per={data['global']['data_per']} "
          f"kurs=Rp{fmt_id(kurs)} ({kurs_tgl})")

    # --- patch html ---
    print("\n[4/4] Tambal halaman harga-pupuk/index.html:")
    patch_html(data, bulan_lama_tampil, bulan_baru_tampil)

    # --- mirror ---
    mirror_datajson(data)

    print("\n[SUKSES] fetch_pupuk selesai.")

if __name__ == "__main__":
    main()
