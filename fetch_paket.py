#!/usr/bin/env python3
"""
fetch_paket.py
Paket Internet (tarifharga.com) — dijalankan workflow "Update harga" tiap hari.

Tugas script ini:
1. Perbarui "tanggal_dicek" di data-paket.json setiap hari
   (sinyal freshness: dateModified, <time>, teks "Dicek ...").
2. Patch tanggal di paket-internet/index.html (semua format tanggal:
   ISO, "20 Desember 2026", "20 Des 2026", meta description, JSON-LD).
3. Hook API opsional: jika kelak ada API publik harga paket internet,
   isi bagian "api" di data-paket.json (aktif + url + pemetaan), script
   akan mem-fetch, memvalidasi (range + perubahan), lalu meng-update
   harga di data-paket.json DAN di HTML (Rp170.000-an -> Rp175.000-an).

Status API (diuji 20 Desember 2026):
  Tidak ada API publik resmi untuk harga paket internet.
  Endpoint yang diuji: api.indihome.co.id, api.xl.co.id,
  orbit.telkomsel.com, firstmedia.com — tidak dapat diakses / bukan JSON.
  Karena itu harga paket dikelola semi-manual (mode aman),
  sama seperti modul iPhone. Tanggal dicek tetap diperbarui harian.
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen

# ====================== KONFIGURASI ======================
ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "data-paket.json"
HTML_FILE = ROOT / "paket-internet" / "index.html"
TODAY = datetime.now().strftime("%Y-%m-%d")

# Validasi harga (jika API aktif)
MIN_HARGA = 5000          # paket termurah wajar
MAX_HARGA = 2_000_000     # paket termahal wajar
MAX_CHANGE_PCT = 25.0     # perubahan maksimal dibanding data lama (%)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

MONTHS = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]

# ====================== HELPER ======================
def rupiah(n) -> str:
    return "Rp" + f"{int(round(float(n))):,}".replace(",", ".")


def dates(iso: str) -> list[str]:
    """[ISO, '20 Desember 2026', '20 Des 2026']"""
    y, m, d = iso.split("-")
    name = MONTHS[int(m) - 1]
    short = "Agu" if name == "Agustus" else name[:3]
    return [iso, f"{int(d)} {name} {y}", f"{int(d)} {short} {y}"]


def swap(text: str, pairs: dict) -> str:
    """Replace aman seluruh-token (kunci terpanjang dulu)."""
    pairs = {a: b for a, b in pairs.items() if a and b and a != b}
    if not pairs:
        return text
    keys = "|".join(re.escape(a) for a in sorted(pairs, key=len, reverse=True))
    pattern = re.compile(r"(?<![\w.,])(" + keys + r')(?![\d])')
    return pattern.sub(lambda m: pairs[m.group(0)], text)


def download_json(url: str, timeout: int = 12) -> dict | None:
    try:
        req = Request(url, headers={"User-Agent": USER_AGENT})
        with urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception as e:
        print(f"  [GAGAL] {url} -> {e}")
        return None


def dot_path(obj, path: str):
    """Ambil nilai dari path bertitik: 'data.paket.20mbps'."""
    cur = obj
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None
    return cur


# ====================== 1) HOOK API OPSIONAL ======================
def coba_api_paket(data: dict) -> dict | None:
    """Coba fetch API bila dikonfigurasi di data-paket.json:
    "api": { "aktif": true, "url": "...",
             "pemetaan": { "paket_rumah.indihome_20.harga": "path.json" } }
    Return: dict pemetaan lokal -> harga baru, atau None.
    """
    api = data.get("api") or {}
    if not api.get("aktif") or not api.get("url"):
        return None
    print("-> Mencoba API harga paket ...")
    payload = download_json(api["url"])
    if payload is None:
        print("  API tidak dapat diambil; pakai data lama.")
        return None
    hasil = {}
    for lokal, jalan in (api.get("pemetaan") or {}).items():
        nilai = dot_path(payload, jalan)
        try:
            nilai = float(nilai)
        except (TypeError, ValueError):
            print(f"  [LEWATI] {lokal}: nilai bukan angka")
            continue
        if not (MIN_HARGA <= nilai <= MAX_HARGA):
            print(f"  [LEWATI] {lokal}: di luar rentang wajar ({nilai})")
            continue
        hasil[lokal] = round(nilai)
    return hasil or None


def terapkan_harga(data: dict, html: str, hasil: dict) -> str:
    """Update data-paket.json + ganti harga lama->baru di HTML."""
    changed = False
    for path, baru in hasil.items():
        cur = data
        bagian = path.split(".")
        for p in bagian[:-1]:
            cur = cur.get(p) if isinstance(cur, dict) else None
            if cur is None:
                break
        if not isinstance(cur, dict) or bagian[-1] not in cur:
            print(f"  [LEWATI] {path}: tidak ada di data-paket.json")
            continue
        lama = cur[bagian[-1]]
        if not isinstance(lama, (int, float)) or lama == 0:
            print(f"  [LEWATI] {path}: harga lama bukan angka")
            continue
        # Validasi perubahan ekstrem
        pct = abs(baru - lama) / lama * 100 if lama else 999
        if pct > MAX_CHANGE_PCT:
            print(f"  [LEWATI] {path}: perubahan {pct:.1f}% > {MAX_CHANGE_PCT}%")
            continue
        cur[bagian[-1]] = baru
        changed = True
        # Ganti semua varian rupiah di HTML
        for suf in ("", "-an", ",00"):
            html = html.replace(rupiah(lama) + suf, rupiah(baru) + suf)
        print(f"  [OK] {path}: {rupiah(lama)} -> {rupiah(baru)}")
    return html if changed else html


# ====================== 2) PATCH TANGGAL ======================
def patch_tanggal(data: dict, html: str) -> str:
    old_iso = data.get("tanggal_dicek") or TODAY
    if old_iso == TODAY:
        return html
    pairs = {}
    for a, b in zip(dates(old_iso), dates(TODAY)):
        pairs[a] = b
    # Varian label
    oy, om, od = old_iso.split("-")
    ny, nm, nd = TODAY.split("-")
    old_short3 = f"{int(od)} {MONTHS[int(om) - 1][:3]} {oy}"
    new_short3 = f"{int(nd)} {MONTHS[int(nm) - 1][:3]} {ny}"
    pairs[old_short3] = new_short3
    for a, b in list(pairs.items()):
        pairs[f"Dicek {a}"] = f"Dicek {b}"
        pairs[f"dicek {a}"] = f"dicek {b}"
        pairs[f"per {a}"] = f"per {b}"
        pairs[f"Per {a}"] = f"Per {b}"
    html = swap(html, pairs)
    # Atribut datetime & JSON-LD langsung
    html = html.replace(f'datetime="{old_iso}"', f'datetime="{TODAY}"')
    html = re.sub(
        r'("dateModified"\s*:\s*")' + re.escape(old_iso) + r'(")',
        r"\g<1>" + TODAY + r"\2",
        html,
    )
    # teks panjang di catatan data
    data["catatan_harga"] = data.get("catatan_harga", "").replace(old_iso, TODAY)
    return html


# ====================== 3) JAGA KEAMANAN HTML ======================
MARKERS = ["Paket Internet", "FAQPage", "paket-internet/", "Internet Rakyat"]


def html_aman(html: str) -> bool:
    return all(m in html for m in MARKERS) and html.count("<!doctype html>") == 1


# ====================== MAIN ======================
def main():
    print("=" * 55)
    print(f"Fetch Paket Internet - {TODAY}")
    print("=" * 55)
    if not DATA_FILE.exists():
        print("data-paket.json tidak ditemukan!")
        sys.exit(1)
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    if not HTML_FILE.exists():
        print(f"{HTML_FILE} tidak ditemukan!")
        sys.exit(1)
    html = HTML_FILE.read_text(encoding="utf-8")

    # 1) API opsional
    hasil_api = coba_api_paket(data)
    if hasil_api:
        html = terapkan_harga(data, html, hasil_api)

    # 2) Tanggal dicek
    html = patch_tanggal(data, html)
    data["tanggal_dicek"] = TODAY

    # 3) Tulis hasil
    if not html_aman(html):
        print("[GAGAL] HTML rusak setelah patch; tidak ditulis.")
        sys.exit(1)
    HTML_FILE.write_text(html, encoding="utf-8")
    DATA_FILE.write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"[SUKSES] Tanggal dicek -> {TODAY}")
    if hasil_api:
        print(f"         {len(hasil_api)} harga diperbarui dari API")
    else:
        print("         API tidak aktif (mode aman) - harga manual")


if __name__ == "__main__":
    main()
