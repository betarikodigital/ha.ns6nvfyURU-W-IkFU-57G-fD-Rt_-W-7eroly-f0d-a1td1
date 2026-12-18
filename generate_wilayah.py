#!/usr/bin/env python3
"""
generate_wilayah.py — generate halaman harga per wilayah untuk tarifharga.com

Kategori & sumber data:
  1. Sembako per provinsi (32 provinsi)
     → API PIHPS (harga-pangan.fly.dev), sama dengan fetch_sembako.py,
       diambil langsung per provinsi. Update harian.
  2. BBM per provinsi/FTZ (40 wilayah)
     → Daftar resmi Pertamina Patra Niaga (TABEL_BBM di bawah).
       Kalau Pertamina mengubah harga: edit TABEL_BBM + tanggal efektif.
       Script otomatis memberi peringatan kalau harga Jawa di data.json
       tidak cocok lagi dengan tabel (tanda tabel harus di-update).
  3. LPG per provinsi (31 wilayah, Bright Gas 5,5 & 12 kg)
     → Daftar resmi Pertamina Patra Niaga (TABEL_LPG di bawah).
       LPG 3 kg memakai HET nasional dari data.json (di-update fetch_lpg.py).
  4. Tol per rute populer (±24 rute)
     → Diparse dari tariftol.com (data resmi BPJT), rute populer.

Halaman hasil ada di sub-folder: harga-sembako/<prov>/, harga-bbm/<prov>/,
harga-lpg/<prov>/, tarif-tol/<rute>/. Sitemap.xml dan 4 halaman kategori
nasional (blok link provinsi) ikut di-update. Script idempotent: aman
dijalankan berulang.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
SITE = "https://tarifharga.com"

WIB = timezone(timedelta(hours=7))
NOW = datetime.now(WIB)
TODAY = NOW.strftime("%Y-%m-%d")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

PANGAN_API = "https://harga-pangan.fly.dev/harga/terbaru"
TOL_URL = "https://tariftol.com/"

MONTHS = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]
SHORTS = [m[:3] for m in MONTHS]


def long_date(iso: str) -> str:
    y, m, d = (int(p) for p in iso.split("-"))
    return f"{d} {MONTHS[m - 1]} {y}"


def short_date(iso: str) -> str:
    y, m, d = (int(p) for p in iso.split("-"))
    return f"{d} {SHORTS[m - 1]} {y}"


def rp(n) -> str:
    return "Rp" + f"{int(round(float(n))):,}".replace(",", ".")


def download(url: str, timeout: int = 30, tries: int = 3) -> str | None:
    """Unduh URL dengan percobaan ulang (jeda 3s, 6s).
    Sumber data eksternal (API PIHPS, tariftol.com) sering gagal sesaat —
    retry menyelamatkan sebagian besar kegagalan harian."""
    for attempt in range(1, tries + 1):
        try:
            req = Request(url, headers={"User-Agent": USER_AGENT})
            with urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="ignore")
        except (URLError, HTTPError, TimeoutError, Exception) as e:
            print(f"  [GAGAL {attempt}/{tries}] {url} -> {e}")
            if attempt < tries:
                time.sleep(3 * attempt)
    return None


# ====================== PROVINSI: nama API/slug ======================

# slug URL yang dipakai semua kategori (konsisten biar enak di-link)
SLUG_OVERRIDES = {
    "DI Yogyakarta": "yogyakarta",
    "DKI Jakarta": "jakarta",
    "Kepulauan Bangka Belitung": "bangka-belitung",
}


def prov_slug(nama: str) -> str:
    if nama in SLUG_OVERRIDES:
        return SLUG_OVERRIDES[nama]
    s = nama.lower()
    for bad in ("di ", "provinsi ", "propinsi "):
        if s.startswith(bad):
            s = s[len(bad):]
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s


# Pulau untuk pengelompokan link (nama tampil rapi)
PULAU = {
    "Sumatera": ["Aceh", "Sumatera Utara", "Sumatera Barat", "Riau",
                 "Kepulauan Riau", "Jambi", "Bengkulu", "Sumatera Selatan",
                 "Kepulauan Bangka Belitung", "Lampung"],
    "Jawa & Bali": ["DKI Jakarta", "Banten", "Jawa Barat", "Jawa Tengah",
                    "DI Yogyakarta", "Jawa Timur", "Bali"],
    "Kalimantan & Sulawesi": ["Kalimantan Barat", "Kalimantan Tengah",
                              "Kalimantan Selatan", "Kalimantan Timur",
                              "Kalimantan Utara", "Sulawesi Utara", "Gorontalo",
                              "Sulawesi Tengah", "Sulawesi Tenggara",
                              "Sulawesi Selatan", "Sulawesi Barat"],
    "Indonesia Timur": ["Nusa Tenggara Barat", "Nusa Tenggara Timur",
                        "Maluku", "Maluku Utara", "Papua", "Papua Barat",
                        "Papua Selatan", "Papua Tengah", "Papua Pegunungan",
                        "Papua Barat Daya"],
}


def tampil(nama: str) -> str:
    """Nama provinsi tampilan: tanpa 'Provinsi', FTZ tetap jelas."""
    return nama


# ====================== TABEL BBM (resmi Patra Niaga) ======================
# Harga SPBU Pertamina per liter (Rp). Berlaku sejak tanggal di BBM_EFEKTIF.
# Kalau Pertamina mengubah harga: ganti angka + tanggal efektif di sini.
# None = produk tidak dijual/didaftar di wilayah itu.
BBM_EFEKTIF = "2026-09-02"      # penetapan terakhir (dicek 15 Des 2026: belum berubah)
BBM_SUMBER = "Pertamina Patra Niaga (pertaminapatraniaga.com)"

J = (10000, 15950, 19600, 19150, 25200, 23700, 6800)   # Jawa & sekitarnya
A = (10000, 16300, 20000, None, 25750, 24200, 6800)   # zona umum luar Jawa
B = (10000, 16650, 20450, None, 26300, 24750, 6800)   # Sumbar/Riau/Kepri/Kaltara
# urutan tuple: pertalite, pertamax, turbo, green95, dex, dexlite, biosolar

TABEL_BBM = {
    "Aceh": A, "FTZ Sabang": (10000, 14950, None, None, None, 22150, 6800),
    "Sumatera Utara": A,
    "Sumatera Barat": B, "Riau": B, "Kepulauan Riau": B,
    "FTZ Batam": (10000, 15150, 18550, None, 23950, 22500, 6800),
    "Jambi": A, "Bengkulu": A, "Sumatera Selatan": A,
    "Kepulauan Bangka Belitung": A, "Lampung": A,
    "DKI Jakarta": J, "Banten": J, "Jawa Barat": J, "Jawa Tengah": J,
    "DI Yogyakarta": J, "Jawa Timur": J,
    "Bali": (10000, 15950, 19600, None, 25200, 23700, 6800),
    "Nusa Tenggara Barat": (10000, 15950, 19600, None, 25200, 23700, 6800),
    "Nusa Tenggara Timur": (10000, 15950, 19600, None, 25200, 23700, 6800),
    "Kalimantan Barat": A, "Kalimantan Tengah": A, "Kalimantan Selatan": A,
    "Kalimantan Timur": A, "Kalimantan Utara": B,
    "Sulawesi Utara": A, "Gorontalo": A, "Sulawesi Tengah": A,
    "Sulawesi Tenggara": A, "Sulawesi Selatan": A, "Sulawesi Barat": A,
    "Maluku": (10000, 16300, None, None, None, 24200, 6800),
    "Maluku Utara": (10000, 16300, None, None, None, 24200, 6800),
    "Papua": (10000, 16300, 20000, None, None, 24200, 6800),
    "Papua Barat": (10000, 16300, None, None, 25750, 24200, 6800),
    "Papua Selatan": (10000, 16300, None, None, None, 24200, 6800),
    "Papua Tengah": (10000, 16300, None, None, None, 24200, 6800),
    "Papua Pegunungan": (10000, 16300, None, None, None, 24200, 6800),
    "Papua Barat Daya": (10000, 16300, None, None, 25750, 24200, 6800),
}
BBM_NAMES = {
    "pertalite": ("Pertalite (RON 90)", "subsidi khusus · per liter"),
    "pertamax": ("Pertamax (RON 92)", "per liter"),
    "pertamax_turbo": ("Pertamax Turbo (RON 95)", "per liter"),
    "pertamax_green": ("Pertamax Green 95", "per liter"),
    "pertamina_dex": ("Pertamina Dex (CN 53)", "per liter"),
    "dexlite": ("Dexlite (CN 51)", "per liter"),
    "biosolar": ("Biosolar", "subsidi · per liter"),
}
BBM_ORDER = ["pertamax", "pertamax_turbo", "pertamax_green", "pertamina_dex",
             "dexlite", "pertalite", "biosolar"]

# ====================== TABEL LPG (resmi Patra Niaga) ======================
# Harga jual ex-agen (Rp/tabung) untuk Bright Gas refill 5,5 & 12 kg.
LPG_EFEKTIF = "2026-09-16"
LPG_SUMBER = "Pertamina Patra Niaga (pertaminapatraniaga.com)"

TABEL_LPG = {
    "Aceh": (111000, 232000), "Sumatera Utara": (111000, 232000),
    "Sumatera Barat": (111000, 232000), "Riau": (111000, 232000),
    "Kepulauan Riau": (111000, 232000), "FTZ Batam": (100000, 209000),
    "Jambi": (111000, 232000), "Bengkulu": (111000, 232000),
    "Sumatera Selatan": (111000, 232000), "Lampung": (111000, 232000),
    "Sulawesi Tengah": (111000, 232000), "Sulawesi Selatan": (111000, 232000),
    "Kepulauan Bangka Belitung": (114000, 240000),
    "Kalimantan Barat": (114000, 240000), "Kalimantan Tengah": (114000, 240000),
    "Kalimantan Selatan": (114000, 240000), "Kalimantan Timur": (114000, 240000),
    "Sulawesi Utara": (114000, 240000), "Gorontalo": (114000, 240000),
    "Sulawesi Tenggara": (114000, 240000),
    "Banten": (107000, 230000), "DKI Jakarta": (107000, 230000),
    "Jawa Barat": (107000, 230000), "Jawa Tengah": (107000, 230000),
    "DI Yogyakarta": (107000, 230000), "Jawa Timur": (107000, 230000),
    "Bali": (107000, 230000),
    "Nusa Tenggara Barat": (102000, 218000),
    "Kalimantan Utara": (124000, 267000),
    "Maluku": (134000, 287000), "Papua": (134000, 287000),
}
# Wilayah yang tidak tercantum di daftar agen resmi (belum ada SPBE):
LPG_TANPA_DATA = ["Nusa Tenggara Timur", "Sulawesi Barat", "Maluku Utara",
                  "Papua Barat", "Papua Selatan", "Papua Tengah",
                  "Papua Pegunungan", "Papua Barat Daya"]

# ====================== KOMODITAS SEMBAKO ======================
# key internal -> (label, satuan, anchor, id sumber PIHPS)
KOMODITAS = [
    ("beras_premium", "Beras premium", "kg", "beras", "com_5"),
    ("beras_medium", "Beras medium", "kg", "beras-medium", "com_3"),
    ("beras_bawah", "Beras kualitas bawah", "kg", "beras-bawah", "com_1"),
    ("cabai_rawit_merah", "Cabai rawit merah", "kg", "cabai", "com_16"),
    ("cabai_merah_keriting", "Cabai merah keriting", "kg", "cabai-keriting", "com_14"),
    ("cabai_merah_besar", "Cabai merah besar", "kg", "cabai-besar", "com_13"),
    ("cabai_rawit_hijau", "Cabai rawit hijau", "kg", "cabai-hijau", "com_15"),
    ("bawang_merah", "Bawang merah", "kg", "bawang", "com_11"),
    ("bawang_putih", "Bawang putih", "kg", "bawang-putih", "com_12"),
    ("telur_ayam", "Telur ayam ras", "kg", "telur", "com_10"),
    ("daging_ayam", "Daging ayam ras", "kg", "ayam", "com_7"),
    ("daging_sapi", "Daging sapi kualitas 1", "kg", "sapi", "com_8"),
    ("minyak_goreng_curah", "Minyak goreng curah", "liter", "minyak-curah", "com_17"),
    ("minyak_goreng_kemasan", "Minyak goreng kemasan", "liter", "minyak-kemasan", "com_18"),
    ("gula_premium", "Gula pasir premium", "kg", "gula-premium", "com_20"),
    ("gula_lokal", "Gula pasir lokal", "kg", "gula-lokal", "com_21"),
]
SEGAR = {"cabai_rawit_merah", "cabai_merah_keriting", "cabai_merah_besar",
         "cabai_rawit_hijau", "bawang_merah", "bawang_putih"}

# ====================== TEMPLATE HTML ======================
# CSS & kerangka sama persis dengan halaman kategori tarifharga.com.

PAGE_CSS = """:root{--w:420px;--sh:0 1px 2px rgba(31,34,51,.06),0 4px 14px -8px rgba(31,34,51,.2);--ink:#1F2233;--leaf:#FF4D2E;--paper:#F5F6FA;--surf:#fff;--soft:#EEF0F6;--line:#E3E6EF;--mute:#585D76;--steel:#464B63;--up:#D23B2A;--down:#13875B;--on:#fff;color-scheme:light}
:root[data-theme="dark"]{--sh:none;--ink:#EEF0F8;--paper:#12131C;--surf:#1B1D2A;--soft:#252838;--line:#2F3347;--mute:#A9AFCA;--steel:#C3C8DE;--up:#FF8F80;--down:#6FD6A0;--on:#12131C;color-scheme:dark}
*{box-sizing:border-box;margin:0;padding:0}
html{scroll-behavior:smooth}
body{font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--ink);background:var(--paper);line-height:1.45;-webkit-tap-highlight-color:transparent}
button{font:inherit;color:inherit;cursor:pointer;border:0;background:none;text-align:left}
a{text-decoration:none;color:inherit}
svg{display:block;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
:focus-visible{outline:3px solid #FFB020;outline-offset:2px}
.num{font-variant-numeric:tabular-nums}
.top{position:sticky;top:0;z-index:20;background:var(--paper);display:flex;align-items:center;gap:8px;max-width:var(--w);margin:0 auto;padding:calc(8px + env(safe-area-inset-top)) 16px 8px}
.brand{display:flex;align-items:center;gap:8px;font-size:18px;font-weight:800;letter-spacing:-.045em;flex:1}
.logo{width:26px;height:26px}.logo rect{fill:var(--leaf);stroke:none}.logo .lb{fill:#fff}
:root[data-theme="dark"] .logo .lb{fill:#12131C}
.date{font-size:12px;font-weight:700;color:var(--mute);background:var(--soft);padding:5px 10px;border-radius:99px}
.sq{width:34px;height:34px;border-radius:11px;background:var(--soft);display:grid;place-items:center}.sq svg{width:18px;height:18px}
.i-sun{display:none}:root[data-theme="dark"] .i-sun{display:block}:root[data-theme="dark"] .i-moon{display:none}
main{max-width:var(--w);margin:0 auto;padding:4px 16px calc(96px + env(safe-area-inset-bottom))}
h1{font-size:22px;line-height:1.3;letter-spacing:-.02em;margin:8px 0 12px;text-wrap:balance}h1 span{color:var(--leaf)}
h2{font-size:18px;letter-spacing:-.01em;margin-bottom:4px}
.gh{display:flex;align-items:center;gap:8px;font-size:12.5px;font-weight:800;letter-spacing:.05em;text-transform:uppercase;color:var(--mute);margin:24px 4px 4px}
.gh i{width:9px;height:9px;border-radius:3px;background:var(--c)}
.gm{font-size:12.5px;color:var(--mute);margin:0 4px 12px}
.grp{background:var(--surf);box-shadow:var(--sh);border-radius:16px;overflow:hidden}
.it{scroll-margin-top:64px}.it:not([hidden])~.it:not([hidden]){border-top:1px solid var(--line)}
.rw{list-style:none;cursor:pointer;display:grid;grid-template-columns:1fr auto 16px;align-items:center;gap:12px;padding:12px 14px;min-height:56px}
.rw::-webkit-details-marker{display:none}
.chev{width:16px;height:16px;color:var(--mute);transition:transform .2s}details[open]>summary .chev{transform:rotate(90deg)}
.rw .n{min-width:0}.rw .n b{display:block;font-size:15px;font-weight:600;line-height:1.3}.rw .n small{display:block;font-size:12.5px;color:var(--mute);margin-top:2px}
.rw .p{text-align:right;font-size:17px;font-weight:800;white-space:nowrap}
.dt{padding:0 14px 14px;font-size:13px}
.dt dl{display:grid;grid-template-columns:auto 1fr;gap:4px 12px;margin:8px 0}.dt dt{color:var(--mute)}.dt dd{font-weight:700;text-align:right}
.dt p{color:var(--steel);font-size:13px}.dt dd a{color:var(--leaf)}
.note{font-size:12.5px;color:var(--mute);margin-top:8px}
.crumb{font-size:12.5px;color:var(--mute);margin:8px 0 0}.crumb a{color:var(--leaf);font-weight:700}
.lead{font-size:13.5px;line-height:1.6;color:var(--steel);margin:0 4px 8px}
.answer{background:var(--soft);border-radius:14px;padding:14px;margin:0 0 16px;font-size:14px;line-height:1.55}
.answer b{color:var(--ink)}
.txt{margin-top:24px}
.txt h2{font-size:16px;margin:0 4px 8px}
.txt p{font-size:13.5px;line-height:1.6;color:var(--steel);margin:0 4px 10px}
details.q{background:var(--surf);box-shadow:var(--sh);border-radius:12px;margin-bottom:6px}
.q summary{list-style:none;cursor:pointer;padding:12px;font-size:14px;font-weight:700;display:flex;justify-content:space-between;gap:10px}
.q summary::-webkit-details-marker{display:none}.q summary::after{content:"+";color:var(--leaf);font-size:18px;line-height:1}
.q[open] summary::after{content:"\\2212"}.q p{padding:0 12px 12px;font-size:13.5px;color:var(--steel)}
.hub{margin-top:24px}.hub h3{font-size:12.5px;font-weight:800;letter-spacing:.05em;text-transform:uppercase;color:var(--mute);margin:0 4px 8px}
.links{display:flex;flex-wrap:wrap;gap:6px}
.links a{padding:7px 13px;border-radius:99px;background:var(--surf);box-shadow:var(--sh);font-size:13.5px;font-weight:700}
.legal{font-size:12.5px;line-height:1.5;color:var(--mute);text-align:center;margin:14px 4px 0}
.nav{position:fixed;left:50%;transform:translateX(-50%);bottom:max(10px,env(safe-area-inset-bottom));z-index:30;width:calc(100% - 28px);max-width:392px;background:var(--surf);border-radius:22px;box-shadow:0 10px 28px -10px rgba(31,34,51,.4);padding:6px}
.nav ul{list-style:none;display:grid;grid-template-columns:repeat(5,1fr);gap:2px}
.tab{display:flex;flex-direction:column;align-items:center;gap:2px;padding:6px 0;border-radius:11px;color:var(--mute);font-size:11.5px;font-weight:700}
.tab svg{width:22px;height:22px}.tab[aria-current=true]{color:var(--leaf);background:var(--soft)}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}"""

THEME_JS = """(function(){var t;try{t=localStorage.getItem("th-theme");}catch(e){}if(t!=="light"&&t!=="dark"){t="light";}document.documentElement.setAttribute("data-theme",t);document.documentElement.classList.add("js");})();"""

ICONS = """<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs><symbol id="ic-list" viewBox="0 0 24 24"><path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/></symbol><symbol id="ic-calc" viewBox="0 0 24 24"><rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 7h8M8 12h.01M12 12h.01M16 12h.01M8 16h.01M12 16h.01M16 16h.01"/></symbol><symbol id="ic-tag" viewBox="0 0 24 24"><path d="M20.6 13.4l-7.2 7.2a2 2 0 01-2.8 0L3 13V3h10l7.6 7.6a2 2 0 010 2.8zM7.5 7.5h.01"/></symbol><symbol id="ic-info" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/></symbol><symbol id="ic-chev" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></symbol><symbol id="ic-help" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 115 0c0 1.7-2.5 2-2.5 3.5M12 17h.01"/></symbol><symbol id="ic-moon" viewBox="0 0 24 24"><path d="M21 12.8A9 9 0 1111.2 3a7 7 0 009.8 9.8z"/></symbol><symbol id="ic-sun" viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></symbol></defs></svg>"""

HEADER = """<header class="top">
  <a class="brand" href="/" aria-label="Tarifharga">
    <svg class="logo" viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" rx="16"/><rect class="lb" x="15" y="32" width="7" height="16"/><rect class="lb" x="28.5" y="24" width="7" height="24"/><rect class="lb" x="42" y="16" width="7" height="32"/></svg>
    <span class="wm">tarifharga</span>
  </a>
  <time class="date num" datetime="{date_iso}">{date_long}</time>
  <button class="sq" id="theme" type="button" aria-label="Ganti tema">
    <svg class="i-moon"><use href="#ic-moon"/></svg>
    <svg class="i-sun"><use href="#ic-sun"/></svg>
  </button>
</header>"""

NAV = """<nav class="nav" aria-label="Menu utama">
  <ul>
    <li><a class="tab" href="/" data-s="harga"><svg aria-hidden="true"><use href="#ic-list"/></svg>Harga</a></li>
    <li><a class="tab" href="/#hitung" data-s="hitung"><svg aria-hidden="true"><use href="#ic-calc"/></svg>Hitung</a></li>
    <li><a class="tab" href="/#promo" data-s="promo"><svg aria-hidden="true"><use href="#ic-tag"/></svg>Promo</a></li>
    <li><a class="tab" href="/#faq" data-s="faq"><svg aria-hidden="true"><use href="#ic-help"/></svg>FAQ</a></li>
    <li><a class="tab" href="/#info" data-s="info"><svg aria-hidden="true"><use href="#ic-info"/></svg>Info</a></li>
  </ul>
</nav>"""

FOOTER_JS = """(function(){
  var b=document.getElementById('theme');
  if(!b)return;
  b.onclick=function(){
    var t=document.documentElement.getAttribute('data-theme')==='dark'?'light':'dark';
    document.documentElement.setAttribute('data-theme',t);
    try{localStorage.setItem('th-theme',t);}catch(e){}
  };
})();"""


def clamp_desc(s: str, limit: int = 160) -> str:
    """Jaga meta description <= limit karakter, potong di batas kata
    supaya token harga (Rp...) tidak terbelah."""
    s = " ".join(str(s).split())
    if len(s) <= limit:
        return s
    cut = s[:limit].rsplit(" ", 1)[0].rstrip(" \u00b7,;-")
    return cut + "\u2026"


def build_page(*, title, desc, canonical, date_iso, jsonld, crumb, h1,
               body, og_title=None, og_desc=None):
    """Rakit satu halaman lengkap, gaya sama dengan halaman kategori."""
    desc = clamp_desc(desc)
    d_long = long_date(date_iso)
    return f"""<!doctype html>
<html lang="id">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#F5F6FA">
<script>{THEME_JS}</script>

<title>{title} | Tarifharga</title>
<meta name="description" content="{desc}">
<meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1">
<meta name="author" content="Tarifharga">
<meta name="geo.region" content="ID">
<link rel="canonical" href="{canonical}">
<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="apple-touch-icon" href="/img/apple-touch-icon.png">
<link rel="manifest" href="/manifest.webmanifest">

<meta property="og:type" content="website">
<meta property="og:locale" content="id_ID">
<meta property="og:site_name" content="Tarifharga">
<meta property="og:title" content="{og_title or title}">
<meta property="og:description" content="{og_desc or desc}">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="{SITE}/img/og-tarifharga.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{og_title or title}">
<meta name="twitter:description" content="{og_desc or desc}">
<meta name="twitter:image" content="{SITE}/img/og-tarifharga.png">

<script type="application/ld+json">
{json.dumps(jsonld, ensure_ascii=False, indent=2)}
</script>

<style>
{PAGE_CSS}
</style>
</head>
<body>
{ICONS}

{HEADER.format(date_iso=date_iso, date_long=d_long)}

<main>
<section>
  <p class="crumb">{crumb}</p>

  <h1>{h1}</h1>

{body}
</section>
</main>

{NAV}

<script>
{FOOTER_JS}
</script>
</body>
</html>
"""


def breadcrumb(items: list[tuple[str, str]]) -> dict:
    """items: [(nama, url), ...] termasuk Beranda."""
    return {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": n, "item": u}
            for i, (n, u) in enumerate(items)
        ],
    }


def item_list(items: list[tuple[str, str]]) -> dict:
    return {
        "@type": "ItemList",
        "name": "Daftar harga",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": n, "url": u}
            for i, (n, u) in enumerate(items)
        ],
    }


def faq_page(qa: list[tuple[str, str]]) -> dict:
    return {
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": q,
                "acceptedAnswer": {"@type": "Answer", "text": a},
            }
            for q, a in qa
        ],
    }


def detail_row(anchor: str, name: str, sub: str, price: str, dl_rows: list,
               desc: str, note: str, open_row: bool = False) -> str:
    dls = "\n".join(f"          <dt>{k}</dt><dd>{v}</dd>" for k, v in dl_rows)
    return f"""    <details class="it" id="{anchor}"{' open' if open_row else ''}>
      <summary class="rw">
        <span class="n">
          <b class="nm">{name}</b>
          <small>{sub}</small>
        </span>
        <span class="p num"><span class="pr">{price}</span></span>
        <svg class="chev" aria-hidden="true"><use href="#ic-chev"/></svg>
      </summary>
      <div class="dt">
        <dl>
          {dls}
        </dl>
        <p>{desc}</p>
        <p class="note">{note}</p>
      </div>
    </details>"""


def prov_links_html(cat_folder: str, provs: list[str], current: str = "",
                    ftszs: list[str] = None) -> str:
    """Blok link provinsi lain, dikelompokkan per pulau."""
    ftszs = ftszs or []
    out = ['    <div class="hub">', '    <h3>Wilayah lain</h3>']
    for pulau, anggota in PULAU.items():
        ada = [p for p in anggota if p in provs and p != current]
        if not ada:
            continue
        out.append(f'    <p class="gm" style="margin:10px 4px 4px">{pulau}</p>')
        out.append('    <div class="links">')
        for p in ada:
            out.append(f'      <a href="/{cat_folder}/{prov_slug(p)}/">{tampil(p)}</a>')
        out.append('    </div>')
    if ftszs:
        out.append('    <p class="gm" style="margin:10px 4px 4px">Kawasan khusus</p>')
        out.append('    <div class="links">')
        for p in ftszs:
            if p != current:
                out.append(f'      <a href="/{cat_folder}/{prov_slug(p)}/">{p}</a>')
        out.append('    </div>')
    out.append('    </div>')
    return "\n".join(out)


KATEGORI_LINKS = """  <div class="hub">
    <h3>Kategori lain</h3>
    <div class="links">
      <a href="/">Beranda</a>
      <a href="/harga-bbm/">Harga BBM</a>
      <a href="/harga-emas/">Harga Emas</a>
      <a href="/harga-lpg/">Harga LPG</a>
      <a href="/kurs-dolar/">Kurs Dolar</a>
      <a href="/tarif-listrik/">Tarif Listrik</a>
      <a href="/tarif-tol/">Tarif Tol</a>
      <a href="/harga-kartu-pokemon/">Harga Kartu Pokemon</a>
    </div>
    <p class="legal">Tarifharga.com adalah situs informasi independen. Harga dapat berubah sewaktu-waktu. Selalu cek harga resmi terbaru sebelum membeli.</p>
  </div>"""

# slug khusus kawasan FTZ biar ramah pencarian
SLUG_OVERRIDES["FTZ Batam"] = "batam"
SLUG_OVERRIDES["FTZ Sabang"] = "sabang"


def valid_iso(x) -> str:
    s = str(x or "").strip()[:10]
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return s
    return ""


def write_page(path: Path, html: str) -> bool:
    """Tulis halaman kalau isinya berubah. Return True kalau berubah."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == html:
        return False
    path.write_text(html, encoding="utf-8")
    return True


# ====================== 1. SEMBAKO PER PROVINSI ======================

def load_wilayah_cache() -> tuple[str, dict[str, dict[str, int]]] | None:
    """Cache data terakhir dari fetch_sembako_wilayah.py (data-wilayah.json).
    File itu hanya ditimpa saat fetch sukses, jadi selalu berisi data
    "terakhir yang valid". Dipakai sebagai sumber cadangan."""
    path = ROOT / "data-wilayah.json"
    if not path.exists():
        return None
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        tanggal = valid_iso(d.get("tanggal")) or TODAY
        provinsi = d.get("provinsi") or {}
        out: dict[str, dict[str, int]] = {}
        for nama, kom in provinsi.items():
            if isinstance(kom, dict):
                bersih = {k: int(v) for k, v in kom.items()
                          if isinstance(v, (int, float)) and v > 0}
                if bersih:
                    out[nama] = bersih
        if out:
            return tanggal, out
    except (json.JSONDecodeError, OSError, ValueError):
        pass
    return None


def fetch_sembako_prov() -> tuple[str, dict[str, dict[str, int]]]:
    """Ambil harga per provinsi dari API PIHPS (sama dengan fetch_sembako.py).
    Kalau API gagal / tidak mengandung data provinsi, jatuh ke cache
    data-wilayah.json supaya halaman tetap terisi data terakhir yang valid."""
    raw = download(PANGAN_API)
    if raw:
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {}
        tanggal = valid_iso(payload.get("tanggal")) or TODAY
        id2key = {cid: key for key, _l, _s, _a, cid in KOMODITAS}
        prov_data: dict[str, dict[str, int]] = {}
        for item in payload.get("data", []):
            key = id2key.get((item.get("komoditas") or {}).get("id"))
            if not key:
                continue
            for h in item.get("harga", []):
                w = h.get("wilayah") or {}
                if w.get("level") == "provinsi" and w.get("nama"):
                    if isinstance(h.get("harga"), (int, float)) and h["harga"] > 0:
                        prov_data.setdefault(w["nama"], {})[key] = int(h["harga"])
        if prov_data:
            return tanggal, prov_data
    cache = load_wilayah_cache()
    if cache:
        print(f"  [FALLBACK] API PIHPS gagal — pakai cache data-wilayah.json "
              f"(data {cache[0]})")
        return cache
    raise RuntimeError("API PIHPS gagal & cache data-wilayah.json kosong")


def gen_sembako(data: dict) -> None:
    print("\n[1] Sembako per provinsi")
    tanggal, prov_data = fetch_sembako_prov()
    print(f"  Tanggal data: {tanggal} · {len(prov_data)} provinsi")

    nas = {}
    sem = data.get("sembako") or {}
    if isinstance(sem, dict):
        nas = sem.get("harga") or {}
    if not nas:
        nas = data.get("harga") or {}

    # --- Fallback: lengkapi provinsi yang TIDAK dilaporkan API hari ini dengan
    # data terakhir dari cache data-wilayah.json. Halaman tetap dibuat dengan
    # tanggal masing-masing (jujur), dan tidak pernah dihapus.
    merged: dict[str, tuple[str, dict[str, int]]] = {
        p: (tanggal, harga) for p, harga in prov_data.items()}
    cache = load_wilayah_cache()
    if cache:
        cache_tanggal, cache_prov = cache
        for p, kom in cache_prov.items():
            if p not in merged:
                merged[p] = (cache_tanggal, kom)
        if len(merged) > len(prov_data):
            print(f"  [FALLBACK] +{len(merged) - len(prov_data)} provinsi "
                  f"dilengkapi dari cache data-wilayah.json ({cache_tanggal})")

    provs = sorted(merged.keys())
    written = 0

    for prov in provs:
        tanggal_p, harga = merged[prov]
        dlong, dshort = long_date(tanggal_p), short_date(tanggal_p)
        slug = prov_slug(prov)
        url = f"{SITE}/harga-sembako/{slug}/"
        path = ROOT / "harga-sembako" / slug / "index.html"

        def harga_of(*keys):
            for k in keys:
                if k in harga:
                    return k
            return None

        k_beras = harga_of("beras_premium", "beras_medium", "beras_bawah")
        k_cabai = harga_of("cabai_rawit_merah", "cabai_merah_keriting",
                           "cabai_merah_besar")
        k_telur = harga_of("telur_ayam", "daging_ayam")

        judul_prov = tampil(prov)
        title = f"Harga Sembako Hari Ini di {judul_prov} ({dshort})"
        if len(title) <= 48:
            title = f"Harga Sembako Hari Ini di {judul_prov} ({dshort}): Beras & Cabai"

        top = [k for k in (k_beras, k_cabai, k_telur) if k]
        label = {k: lbl for k, lbl, _s, _a, _c in KOMODITAS}
        satuan = {k: s for k, _l, s, _a, _c in KOMODITAS}
        anchor = {k: a for k, _l, _s, a, _c in KOMODITAS}

        ans = " · ".join(f"{label[k]} {rp(harga[k])}/{satuan[k]}" for k in top)
        desc = (f"Harga sembako di {judul_prov} per {dlong}: {ans} "
                f"(rata-rata provinsi, data PIHPS).")
        crumb = (f'<a href="/">Beranda</a> › <a href="/harga-sembako/">Harga Sembako</a> '
                 f'› {judul_prov}')
        h1 = f"Harga Sembako di {judul_prov} <span>Hari Ini</span>"

        rows = []
        n_open = True
        for key, lbl, sat, anc, _cid in KOMODITAS:
            if key not in harga:
                continue
            dl = [("Satuan", f"per {sat}"),
                  ("Jenis data", f"Rata-rata provinsi {judul_prov}"),
                  ("Berlaku", dlong)]
            n = nas.get(key)
            if isinstance(n, (int, float)) and n > 0 and int(n) != harga[key]:
                lebih = "lebih tinggi" if harga[key] > n else "lebih rendah"
                dl.append(("Rata-rata nasional",
                           f'{rp(n)} ({abs(harga[key] - int(n)):,} {lebih})'
                           .replace(",", ".")))
            sub = "Komoditas segar · bergerak cepat" if key in SEGAR else "Rata-rata provinsi"
            p_desc = f"Harga {lbl.lower()} di {judul_prov}, rata-rata provinsi dari data PIHPS Bank Indonesia."
            if key in ("cabai_rawit_merah", "cabai_merah_keriting", "cabai_merah_besar",
                       "cabai_rawit_hijau"):
                p_desc += " Harga cabai sangat fluktuatif mengikuti cuaca dan pasokan."
            elif key in ("bawang_merah", "bawang_putih"):
                p_desc += " Harga bawang bergerak mengikuti musim panen dan distribusi."
            rows.append(detail_row(anc, lbl, sub, rp(harga[key]), dl,
                                   p_desc, f"Dicek {dlong} · Sumber: PIHPS",
                                   open_row=n_open))
            n_open = False

        faq = []
        if k_beras:
            faq.append((f"Berapa harga beras di {judul_prov} hari ini?",
                        f"Rata-rata harga {label[k_beras].lower()} di {judul_prov} "
                        f"per {dlong} adalah {rp(harga[k_beras])} per {satuan[k_beras]} "
                        f"berdasarkan data PIHPS Bank Indonesia. Harga di pasar "
                        f"setempat bisa berbeda."))
        if k_cabai:
            faq.append((f"Berapa harga cabai di {judul_prov} hari ini?",
                        f"Rata-rata harga {label[k_cabai].lower()} di {judul_prov} "
                        f"per {dlong} adalah {rp(harga[k_cabai])} per kg. Harga cabai "
                        f"sangat fluktuatif dan berbeda antar pasar."))
        if k_telur:
            faq.append((f"Berapa harga {label[k_telur].lower()} di {judul_prov}?",
                        f"Rata-rata harga {label[k_telur].lower()} di {judul_prov} "
                        f"per {dlong} adalah {rp(harga[k_telur])} per "
                        f"{satuan[k_telur]} berdasarkan data PIHPS."))
        faq.append((f"Dari mana data harga sembako {judul_prov}?",
                    f"Data diambil dari Panel Harga Pangan Strategis (PIHPS) "
                    f"Bank Indonesia, rata-rata tingkat provinsi. Pembaruan "
                    f"terakhir: {dlong}."))

        il_items = [(f"{label[k]}: {rp(harga[k])} per {satuan[k]} (rata-rata {judul_prov})",
                     f"{url}#{anchor[k]}") for k in top[:3]]

        jsonld = {
            "@context": "https://schema.org",
            "@graph": [
                {"@type": "WebPage", "@id": f"{url}#webpage", "name": title,
                 "url": url, "inLanguage": "id-ID", "dateModified": tanggal_p,
                 "description": desc,
                 "isPartOf": {"@id": f"{SITE}/#website"}},
                breadcrumb([("Beranda", f"{SITE}/"),
                            ("Harga Sembako", f"{SITE}/harga-sembako/"),
                            (judul_prov, url)]),
                item_list(il_items),
                faq_page(faq),
            ],
        }

        # paragraf pembanding nasional (angka real)
        cmp_bits = []
        for k in top[:2]:
            if isinstance(nas.get(k), (int, float)) and nas[k] > 0:
                cmp_bits.append(f"{label[k].lower()} {rp(harga[k])} vs rata-rata nasional {rp(nas[k])}")
        cmp_txt = (f"Contohnya, {' dan '.join(cmp_bits)} per {satuan[top[0]]}."
                   if cmp_bits else "")

        faq_html = "\n".join(
            f'    <details class="q">\n      <summary>{q}</summary>\n      <p>{a}</p>\n    </details>'
            for q, a in faq)

        body = f"""  <div class="answer">
    <b>Jawaban singkat:</b> Per {dlong}, rata-rata harga di {judul_prov}: <b>{ans}</b>. Tersedia {len(rows)} komoditas. Harga di pasar setempat bisa berbeda.
  </div>

  <p class="lead">Rata-rata harga bahan pokok tingkat provinsi {judul_prov} dari data PIHPS Bank Indonesia, diperbarui otomatis setiap hari.</p>

  <h2 class="gh" style="margin-top:16px"><i style="--c:#FF4D2E"></i>Per {dlong}</h2>
  <p class="gm">PIHPS Bank Indonesia · rata-rata provinsi {judul_prov}</p>

  <div class="grp">
{chr(10).join(rows)}
  </div>

  <div class="txt">
    <h2>Harga {judul_prov} vs rata-rata nasional</h2>
    <p>Angka di halaman ini adalah rata-rata provinsi {judul_prov}, bukan rata-rata nasional. {cmp_txt} Selisih antar daerah wajar terjadi karena ongkos distribusi, musim panen, dan pasar lokal masing-masing.</p>

    <h2>Kenapa harga pangan di {judul_prov} berbeda antar daerah?</h2>
    <p>Harga pangan dipengaruhi jarak distribusi dari daerah produsen, cuaca, musim tanam, dan permintaan lokal. Komoditas segar seperti cabai dan bawang paling cepat bergerak harganya.</p>
  </div>

  <div class="txt">
    <h2>Pertanyaan yang sering dicari</h2>
{faq_html}
  </div>

{prov_links_html('harga-sembako', provs, current=prov)}

{KATEGORI_LINKS}"""

        html = build_page(title=title, desc=desc, canonical=url,
                          date_iso=tanggal_p, jsonld=jsonld, crumb=crumb,
                          h1=h1, body=body,
                          og_title=f"Harga Sembako Hari Ini di {judul_prov}")
        if write_page(path, html):
            written += 1

    print(f"  {len(provs)} halaman provinsi · {written} file diperbarui")

    cleanup_cat("harga-sembako", {prov_slug(p) for p in provs})

    # blok link di halaman nasional
    links = "\n".join(
        f'      <a href="/harga-sembako/{prov_slug(p)}/">{tampil(p)}</a>'
        for p in provs)
    block = f"""<!-- WILAYAH:START -->
  <div class="hub" id="provinsi">
    <h3>Harga sembako per provinsi</h3>
    <div class="links">
{links}
    </div>
    <p class="gm" style="margin:8px 4px 0">Rata-rata provinsi PIHPS, update harian. Data DKI Jakarta belum tersedia di PIHPS.</p>
  </div>
<!-- WILAYAH:END -->"""
    patch_national("harga-sembako", block)

    smap = {f"/harga-sembako/{prov_slug(p)}/": merged[p][0] for p in provs}
    update_sitemap(smap)


# ====================== 2. BBM PER PROVINSI ======================

def gen_bbm(data: dict) -> None:
    print("\n[2] BBM per provinsi/FTZ")
    # cek silang dengan data.json (harga Jawa dari fetch_bbm.py)
    harga_nasional = data.get("harga") or {}
    cek = harga_nasional.get("pertamax")
    javab = TABEL_BBM["Jawa Barat"][1]
    if isinstance(cek, (int, float)) and int(cek) != javab:
        print(f"  [PERINGATAN] pertamax di data.json = Rp{int(cek):,} tapi TABEL_BBM "
              f"Jawa Barat = Rp{javab:,}. Jika Pertamina sudah mengubah harga, "
              f"perbarui TABEL_BBM + BBM_EFEKTIF di generate_wilayah.py!")

    dlong, dshort = long_date(TODAY), short_date(TODAY)
    efektif = long_date(BBM_EFEKTIF)
    written = 0

    for wilayah, row in TABEL_BBM.items():
        slug = prov_slug(wilayah)
        url = f"{SITE}/harga-bbm/{slug}/"
        path = ROOT / "harga-bbm" / slug / "index.html"
        harga = dict(zip(
            ["pertalite", "pertamax", "pertamax_turbo", "pertamax_green",
             "pertamina_dex", "dexlite", "biosolar"], row))

        is_ftz = wilayah.startswith("FTZ")
        judul = wilayah
        if is_ftz:
            judul = f"FTZ {'Batam' if 'Batam' in wilayah else 'Sabang'}"

        pm = harga.get("pertamax")
        title = f"Harga BBM di {judul} Hari Ini: Pertamax {rp(pm)}"

        items = [(k, harga[k]) for k in BBM_ORDER if harga.get(k)]
        ans_pm = f"Pertamax {rp(pm)}/liter"
        ans_2 = f"Pertamax Turbo {rp(harga['pertamax_turbo'])}/liter" if harga.get("pertamax_turbo") \
            else f"Dexlite {rp(harga['dexlite'])}/liter"
        desc = (f"Harga BBM di {judul} per {dlong}: {ans_pm}, {ans_2}. "
                f"Daftar resmi Pertamina Patra Niaga, berlaku sejak {efektif}.")

        crumb = (f'<a href="/">Beranda</a> › <a href="/harga-bbm/">Harga BBM</a> '
                 f'› {judul}')
        h1 = f"Harga BBM di {judul} <span>Hari Ini</span>"

        rows = []
        n_open = True
        for key, val in items:
            nama, sub = BBM_NAMES[key]
            dl = [("Satuan", "per liter"),
                  ("Jenis data", "Harga SPBU resmi"),
                  ("Berlaku", f"sejak {efektif}")]
            if key == "biosolar":
                sub = "BBM subsidi · per liter"
            p_desc = {
                "pertamax": "Harga Pertamax (RON 92) nonsubsidi di SPBU Pertamina sesuai daftar resmi Patra Niaga.",
                "pertamax_turbo": "Harga Pertamax Turbo (RON 95) nonsubsidi di SPBU Pertamina.",
                "pertamax_green": "Harga Pertamax Green 95, varian ramah lingkungan (ketersediaan terbatas di sebagian wilayah).",
                "pertamina_dex": "Harga Pertamina Dex (CN 53), solar nonsubsidi kualitas terbaik Pertamina.",
                "dexlite": "Harga Dexlite (CN 51), solar nonsubsidi Pertamina.",
                "pertalite": "Harga Pertalite (RON 90), BBM khusus penugasan. Harga sama di seluruh Indonesia sesuai daftar yang berlaku.",
                "biosolar": "Harga Biosolar (B35) bersubsidi. Penjualan terbatas dengan kuota, prioritas sektor tertentu.",
            }.get(key, "")
            rows.append(detail_row(key.replace("_", "-"), nama, sub, rp(val), dl,
                                   p_desc,
                                   f"Dicek {dlong} · Sumber: {BBM_SUMBER}",
                                   open_row=n_open))
            n_open = False

        # catatan FTZ di halaman provinsi induk
        ftfz = ""
        if wilayah == "Aceh":
            ftfz = f"""  <div class="txt">
    <h2>Kawasan FTZ Sabang</h2>
    <p>Di kawasan Free Trade Zone (FTZ) Sabang harga BBM lebih murah: Pertamax {rp(TABEL_BBM['FTZ Sabang'][1])}, Dexlite {rp(TABEL_BBM['FTZ Sabang'][5])} per liter. Lihat <a href="/harga-bbm/sabang/" style="color:var(--leaf);font-weight:700">harga BBM FTZ Sabang</a>.</p>
  </div>"""
        elif wilayah == "Kepulauan Riau":
            ftfz = f"""  <div class="txt">
    <h2>Kawasan FTZ Batam</h2>
    <p>Di kawasan Free Trade Zone (FTZ) Batam harga BBM lebih murah: Pertamax {rp(TABEL_BBM['FTZ Batam'][1])}, Pertamax Turbo {rp(TABEL_BBM['FTZ Batam'][2])} per liter. Lihat <a href="/harga-bbm/batam/" style="color:var(--leaf);font-weight:700">harga BBM FTZ Batam</a>.</p>
  </div>"""

        faq = [
            (f"Berapa harga Pertamax di {judul} hari ini?",
             f"Harga Pertamax di {judul} adalah {rp(pm)} per liter menurut daftar resmi "
             f"Pertamina Patra Niaga yang berlaku sejak {efektif}, dicek ulang {dlong}."),
            (f"Berapa harga Pertalite di {judul}?",
             f"Pertalite dijual {rp(harga.get('pertalite'))} per liter di {judul}, sama "
             f"dengan harga nasional sesuai daftar resmi yang berlaku."),
            ("Kenapa harga BBM tiap provinsi berbeda?",
             "Harga BBM nonsubsidi ditetapkan per wilayah pemasaran sesuai biaya "
             "distribusi, transportasi, dan struktur pasar daerah. Provinsi di luar "
             "Jawa umumnya lebih mahal, sedangkan kawasan FTZ seperti Batam dan "
             "Sabang lebih murah."),
        ]
        if is_ftz:
            faq.insert(2, (f"Kenapa BBM di {judul} lebih murah?",
                           f"{judul} adalah kawasan Free Trade Zone sehingga tidak "
                           f"kena pungutan yang berlaku di wilayah pabean lainnya. "
                           f"Harganya ditetapkan khusus oleh Pertamina."))

        faq_html = "\n".join(
            f'    <details class="q">\n      <summary>{q}</summary>\n      <p>{a}</p>\n    </details>'
            for q, a in faq)
        il_items = [(f"{BBM_NAMES[k][0]}: {rp(v)} per liter di {judul}", f"{url}#{k.replace('_', '-')}")
                    for k, v in items[:3]]

        jsonld = {
            "@context": "https://schema.org",
            "@graph": [
                {"@type": "WebPage", "@id": f"{url}#webpage", "name": title,
                 "url": url, "inLanguage": "id-ID", "dateModified": TODAY,
                 "description": desc,
                 "isPartOf": {"@id": f"{SITE}/#website"}},
                breadcrumb([("Beranda", f"{SITE}/"),
                            ("Harga BBM", f"{SITE}/harga-bbm/"),
                            (judul, url)]),
                item_list(il_items),
                faq_page(faq),
            ],
        }

        provs = [w for w in TABEL_BBM if not w.startswith("FTZ")]
        ftszs = [w for w in TABEL_BBM if w.startswith("FTZ")]

        body = f"""  <div class="answer">
    <b>Jawaban singkat:</b> Per {dlong}, harga di SPBU {judul}: <b>{ans_pm}</b> dan <b>{ans_2}</b> (daftar resmi Patra Niaga, berlaku sejak {efektif}).
  </div>

  <p class="lead">Daftar harga BBM Pertamina untuk wilayah {judul}, mengikuti penetapan resmi Pertamina Patra Niaga. Harga di SPBU tertentu tidak bisa lebih tinggi dari daftar ini.</p>

  <h2 class="gh" style="margin-top:16px"><i style="--c:#FF4D2E"></i>Berlaku sejak {efektif}</h2>
  <p class="gm">Pertamina Patra Niaga · dicek ulang {dlong}</p>

  <div class="grp">
{chr(10).join(rows)}
  </div>
{ftfz}
  <div class="txt">
    <h2>Info harga BBM {judul}</h2>
    <p>Harga BBM nonsubsidi (Pertamax, Turbo, Dex, Dexlite) dapat berubah berkala mengikuti harga minyak mentah dunia dan kurs rupiah, ditetapkan per wilayah pemasaran. BBM subsidi/khusus seperti Pertalite dan Biosolar harganya ditanggung pemerintah dan penjualannya tunduk pada kuota.</p>
  </div>

  <div class="txt">
    <h2>Pertanyaan yang sering dicari</h2>
{faq_html}
  </div>

{prov_links_html('harga-bbm', provs, current=wilayah, ftszs=ftszs)}

{KATEGORI_LINKS}"""

        html = build_page(title=title, desc=desc, canonical=url,
                          date_iso=TODAY, jsonld=jsonld, crumb=crumb,
                          h1=h1, body=body,
                          og_title=f"Harga BBM di {judul} Hari Ini")
        if write_page(path, html):
            written += 1

    print(f"  {len(TABEL_BBM)} halaman wilayah · {written} file diperbarui")

    cleanup_cat("harga-bbm", {prov_slug(w) for w in TABEL_BBM})

    provs = [w for w in TABEL_BBM if not w.startswith("FTZ")]
    ftszs = [w for w in TABEL_BBM if w.startswith("FTZ")]
    links = "\n".join(
        f'      <a href="/harga-bbm/{prov_slug(p)}/">{tampil(p)}</a>'
        for p in provs)
    ftz_links = "\n".join(
        f'      <a href="/harga-bbm/{prov_slug(p)}/">{p}</a>'
        for p in ftszs)
    block = f"""<!-- WILAYAH:START -->
  <div class="hub" id="provinsi">
    <h3>Harga BBM per wilayah</h3>
    <div class="links">
{links}
    </div>
    <h3 style="margin-top:14px">Kawasan FTZ</h3>
    <div class="links">
{ftz_links}
    </div>
    <p class="gm" style="margin:8px 4px 0">Daftar resmi Pertamina Patra Niaga; tanggal berlaku tercantum di tiap halaman wilayah.</p>
  </div>
<!-- WILAYAH:END -->"""
    patch_national("harga-bbm", block)
    update_sitemap({f"/harga-bbm/{prov_slug(w)}/": TODAY for w in TABEL_BBM})

# ====================== 3. LPG PER PROVINSI ======================

def gen_lpg(data: dict) -> None:
    print("\n[3] LPG per provinsi")
    # LPG 3 kg: HET pangkalan nasional dari data.json (update fetch_lpg.py)
    lpg_nas = (data.get("lpg") or {}).get("harga") or {}
    h3 = lpg_nas.get("lpg_3kg") or (data.get("harga") or {}).get("lpg_3kg") or 19000
    # cek silang Bright Gas 12 kg Jawa
    cek12 = lpg_nas.get("lpg_12kg") or (data.get("harga") or {}).get("lpg_12kg")
    if isinstance(cek12, (int, float)) and int(cek12) != TABEL_LPG["Jawa Barat"][1]:
        print(f"  [PERINGATAN] lpg_12kg di data.json = Rp{int(cek12):,} tapi "
              f"TABEL_LPG Jawa Barat = Rp{TABEL_LPG['Jawa Barat'][1]:,}. Jika "
              f"Pertamina sudah mengubah harga, perbarui TABEL_LPG + "
              f"LPG_EFEKTIF di generate_wilayah.py!")

    dlong = long_date(TODAY)
    efektif = long_date(LPG_EFEKTIF)
    written = 0

    for wilayah, (h55, h12) in TABEL_LPG.items():
        slug = prov_slug(wilayah)
        url = f"{SITE}/harga-lpg/{slug}/"
        path = ROOT / "harga-lpg" / slug / "index.html"
        is_ftz = wilayah.startswith("FTZ")
        judul = "FTZ Batam" if is_ftz else wilayah

        title = f"Harga LPG di {judul}: Gas 3 Kg & Bright Gas 12 Kg"

        rows = []
        dl3 = [("Satuan", "per tabung (isi 3 kg)"),
               ("Jenis data", "HET pangkalan (acuan nasional)"),
               ("Berlaku", dlong)]
        rows.append(detail_row(
            "lpg-3kg", "LPG 3 kg (gas melon)", "HET pangkalan · subsidi", rp(h3),
            dl3,
            f"Harga Eceran Tertinggi (HET) LPG 3 kg di tingkat pangkalan. Harga "
            f"pengecer/eeceran bisa lebih tinggi sesuai ongkos kirim daerah.",
            f"Dicek {dlong} · Sumber: data nasional agen LPG resmi"))
        dl55 = [("Satuan", "per tabung (isi 5,5 kg)"),
                ("Jenis data", "Harga jual ex-agen resmi"),
                ("Berlaku", f"sejak {efektif}")]
        rows.append(detail_row(
            "lpg-55kg", "Bright Gas 5,5 kg", "nonsubsidi · ex-agen", rp(h55),
            dl55,
            "Harga LPG nonsubsidi Bright Gas 5,5 kg di agen resmi "
            f"{judul} (refill).",
            f"Dicek {dlong} · Sumber: {LPG_SUMBER}"))
        dl12 = [("Satuan", "per tabung (isi 12 kg)"),
                ("Jenis data", "Harga jual ex-agen resmi"),
                ("Berlaku", f"sejak {efektif}")]
        rows.append(detail_row(
            "lpg-12kg", "Bright Gas 12 kg", "nonsubsidi · ex-agen", rp(h12),
            dl12,
            "Harga LPG nonsubsidi Bright Gas 12 kg di agen resmi "
            f"{judul} (refill).",
            f"Dicek {dlong} · Sumber: {LPG_SUMBER}"))

        desc = (f"Harga LPG di {judul} per {dlong}: gas 3 kg HET pangkalan "
                f"{rp(h3)}, Bright Gas 5,5 kg {rp(h55)}, Bright Gas 12 kg "
                f"{rp(h12)} per tabung di agen resmi.")
        crumb = (f'<a href="/">Beranda</a> › <a href="/harga-lpg/">Harga LPG</a> '
                 f'› {judul}')
        h1 = f"Harga LPG di {judul} <span>Hari Ini</span>"

        faq = [
            (f"Berapa harga gas melon 3 kg di {judul}?",
             f"Acuan HET LPG 3 kg di tingkat pangkalan adalah {rp(h3)} per tabung. "
             f"Di tingkat pengecer, harga bisa lebih tinggi menyesuaikan ongkos "
             f"kirim ke daerah. Untuk keluhan harga di atas patokan, laporkan ke "
             f"agen resmi atau pengawasan harga setempat."),
            (f"Berapa harga Bright Gas 12 kg di {judul}?",
             f"Bright Gas 12 kg dijual {rp(h12)} per tabung (refill) di agen resmi "
             f"{judul}, sesuai daftar Pertamina Patra Niaga yang berlaku sejak "
             f"{efektif}."),
            ("Kenapa harga LPG antar daerah berbeda?",
             "Harga LPG nonsubsidi (Bright Gas) ditetapkan per wilayah "
             "distribusi sesuai biaya angkut dan penyimpanan. Wilayah timur "
             "Indonesia umumnya lebih mahal, sedangkan kawasan FTZ seperti "
             "Batam lebih murah."),
        ]
        faq_html = "\n".join(
            f'    <details class="q">\n      <summary>{q}</summary>\n      <p>{a}</p>\n    </details>'
            for q, a in faq)
        il_items = [
            (f"LPG 3 kg (HET pangkalan): {rp(h3)} per tabung", f"{url}#lpg-3kg"),
            (f"Bright Gas 5,5 kg: {rp(h55)} per tabung di {judul}", f"{url}#lpg-55kg"),
            (f"Bright Gas 12 kg: {rp(h12)} per tabung di {judul}", f"{url}#lpg-12kg"),
        ]

        jsonld = {
            "@context": "https://schema.org",
            "@graph": [
                {"@type": "WebPage", "@id": f"{url}#webpage", "name": title,
                 "url": url, "inLanguage": "id-ID", "dateModified": TODAY,
                 "description": desc,
                 "isPartOf": {"@id": f"{SITE}/#website"}},
                breadcrumb([("Beranda", f"{SITE}/"),
                            ("Harga LPG", f"{SITE}/harga-lpg/"),
                            (judul, url)]),
                item_list(il_items),
                faq_page(faq),
            ],
        }

        provs = [w for w in TABEL_LPG if not w.startswith("FTZ")]
        ftszs = [w for w in TABEL_LPG if w.startswith("FTZ")]

        body = f"""  <div class="answer">
    <b>Jawaban singkat:</b> Per {dlong} di {judul}: gas 3 kg HET pangkalan <b>{rp(h3)}</b>, Bright Gas 5,5 kg <b>{rp(h55)}</b>, Bright Gas 12 kg <b>{rp(h12)}</b> per tabung di agen resmi.
  </div>

  <p class="lead">Harga LPG untuk wilayah {judul}: patokan gas 3 kg bersubsidi dan harga Bright Gas nonsubsidi di agen resmi sesuai daftar Pertamina Patra Niaga.</p>

  <h2 class="gh" style="margin-top:16px"><i style="--c:#FF4D2E"></i>Per {dlong}</h2>
  <p class="gm">Agen LPG resmi Pertamina · dicek ulang {dlong}</p>

  <div class="grp">
{chr(10).join(rows)}
  </div>

  <div class="txt">
    <h2>Gas 3 kg vs Bright Gas</h2>
    <p>LPG 3 kg adalah produk bersubsidi dengan penjualan terbatas (kuota dan DTKon). HET pangkalan adalah batas atas harga di pangkalan; pengecer boleh menambah ongkos kirim yang wajar. Bright Gas 5,5 kg dan 12 kg adalah produk nonsubsidi yang bisa dibeli bebas di agen resmi, harganya berbeda antar wilayah.</p>
  </div>

  <div class="txt">
    <h2>Pertanyaan yang sering dicari</h2>
{faq_html}
  </div>

{prov_links_html('harga-lpg', provs, current=wilayah, ftszs=ftszs)}

{KATEGORI_LINKS}"""

        html = build_page(title=title, desc=desc, canonical=url,
                          date_iso=TODAY, jsonld=jsonld, crumb=crumb,
                          h1=h1, body=body,
                          og_title=f"Harga LPG di {judul} Hari Ini")
        if write_page(path, html):
            written += 1

    print(f"  {len(TABEL_LPG)} halaman wilayah · {written} file diperbarui")

    cleanup_cat("harga-lpg", {prov_slug(w) for w in TABEL_LPG})

    provs = [w for w in TABEL_LPG if not w.startswith("FTZ")]
    ftszs = [w for w in TABEL_LPG if w.startswith("FTZ")]
    links = "\n".join(
        f'      <a href="/harga-lpg/{prov_slug(p)}/">{tampil(p)}</a>'
        for p in provs)
    ftz_links = "\n".join(
        f'      <a href="/harga-lpg/{prov_slug(p)}/">{p}</a>'
        for p in ftszs) if ftszs else ""
    ftz_html = (f'    <h3 style="margin-top:14px">Kawasan FTZ</h3>\n    <div class="links">\n{ftz_links}\n    </div>'
                if ftszs else "")
    block = f"""<!-- WILAYAH:START -->
  <div class="hub" id="provinsi">
    <h3>Harga LPG per wilayah</h3>
    <div class="links">
{links}
    </div>
{ftz_html}
    <p class="gm" style="margin:8px 4px 0">Harga Bright Gas di agen resmi. NTT, Sulbar, Malut, dan provinsi Papua (kecuali Papua) belum tercantum di daftar agen resmi.</p>
  </div>
<!-- WILAYAH:END -->"""
    patch_national("harga-lpg", block)
    update_sitemap({f"/harga-lpg/{prov_slug(w)}/": TODAY for w in TABEL_LPG})


# ====================== 4. TOL PER RUTE ======================

def fetch_tol_routes() -> list[tuple[str, str, int]]:
    """Parse rute populer tariftol.com -> [(label, slug, harga gol I)]."""
    html = download(TOL_URL)
    if not html:
        raise RuntimeError("tariftol.com tidak bisa diakses")
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    m = re.search(r"Rute yang paling sering dicari(.+?)(?:Daftar ruas tol|$)",
                  text, re.S)
    if not m:
        raise RuntimeError("bagian rute populer tidak ditemukan")
    bagian = m.group(1)
    hasil = []
    # tiap rute diawali kata 'Tarif tol', mis. 'Tarif tol Bogor – Jakarta Rp 7.500'
    for seg in re.split(r"Tarif tol ", bagian)[1:]:
        mm = re.match(
            r"([A-Za-z][A-Za-z ]*?)\s*[–—-]\s*([A-Za-z][A-Za-z ]*?(?:\s*\([^)]+\))?)"
            r"\s+Rp\s*([\d.]+)", seg)
        if not mm:
            continue
        a, b, harga = mm.group(1).strip(), mm.group(2).strip(), mm.group(3)
        val = int(harga.replace(".", ""))
        if not (1000 < val < 1_000_000):
            continue
        label = f"{a} – {b}"
        slug = re.sub(r"\s*\([^)]+\)", "", label).lower()
        slug = re.sub(r"[^a-z0-9]+", "-", slug).strip("-")
        if slug not in [s for _l, s, _h in hasil]:
            hasil.append((label, slug, val))
    if len(hasil) < 5:
        raise RuntimeError(f"hanya {len(hasil)} rute terbaca")
    return hasil


def gen_tol() -> None:
    print("\n[4] Tol per rute populer")
    routes = fetch_tol_routes()
    print(f"  {len(routes)} rute terbaca dari tariftol.com")

    dlong = long_date(TODAY)
    written = 0

    for label, slug, harga in routes:
        url = f"{SITE}/tarif-tol/{slug}/"
        path = ROOT / "tarif-tol" / slug / "index.html"
        kota_a = label.split(" – ")[0].strip()
        kota_b = label.split(" – ")[-1].split(" (")[0].strip()

        title = f"Tarif Tol {label} 2026 (Gol I): {rp(harga)}"
        desc = (f"Tarif tol {label} hari ini untuk Golongan I (sedan/jip/pikap) "
                f"adalah {rp(harga)} sekali perjalanan, sesuai tabel tarif resmi "
                f"BPJT Kementerian PU. Dicek {dlong}.")

        terkait = [(l2, s2, h2) for (l2, s2, h2) in routes
                   if s2 != slug and (kota_a in l2 or kota_b in l2)]
        terkait_lain = [(l2, s2, h2) for (l2, s2, h2) in routes
                        if s2 != slug][:8] if len(terkait) < 3 else terkait

        dl = [("Golongan", "I (sedan/jip/pikap/bus kecil)"),
              ("Satuan", "per perjalanan (sekali gerbang masuk-keluar)"),
              ("Sumber", "BPJT Kementerian PU via TarifTol.com")]
        rows = [detail_row(
            "tarif", f"{label} (Gol. I)", "tarif perjalanan", rp(harga), dl,
            f"Tarif tol {label} untuk kendaraan Golongan I sesuai tabel tarif "
            f"resmi BPJT. Tarif mengikuti gerbang asal-tujuan; kombinasi "
            f"gerbang lain bisa berbeda.",
            f"Dicek {dlong} · Sumber: TarifTol.com (data BPJT)", open_row=True)]

        faq = [
            (f"Berapa tarif tol {label}?",
             f"Tarif tol {label} untuk Golongan I adalah {rp(harga)} sekali "
             f"perjalanan sesuai tabel tarif resmi BPJT Kementerian PU, dicek "
             f"per {dlong}."),
            ("Apakah tarifnya sama untuk semua golongan?",
             "Tidak. Tarif di halaman ini khusus Golongan I (sedan, jip, pikap, "
             "bus kecil). Golongan II-V dikenai tarif lebih tinggi sesuai "
             "tabel resmi BPJT untuk ruas yang sama."),
            ("Apakah tarif termasuk pulang-pergi?",
             f"Tidak. {rp(harga)} adalah tarif sekali jalan ({kota_a} ke "
             f"{kota_b}) melalui gerbang tol; perjalanan balik dikenai tarif "
             "terpisah saat keluar gerbang."),
        ]
        faq_html = "\n".join(
            f'    <details class="q">\n      <summary>{q}</summary>\n      <p>{a}</p>\n    </details>'
            for q, a in faq)

        terkait_links = "\n".join(
            f'      <a href="/tarif-tol/{s2}/">{l2} · {rp(h2)}</a>'
            for l2, s2, h2 in terkait_lain)

        jsonld = {
            "@context": "https://schema.org",
            "@graph": [
                {"@type": "WebPage", "@id": f"{url}#webpage", "name": title,
                 "url": url, "inLanguage": "id-ID", "dateModified": TODAY,
                 "description": desc,
                 "isPartOf": {"@id": f"{SITE}/#website"}},
                breadcrumb([("Beranda", f"{SITE}/"),
                            ("Tarif Tol", f"{SITE}/tarif-tol/"),
                            (label, url)]),
                item_list([(f"Tarif tol {label} Gol I: {rp(harga)} per perjalanan",
                            f"{url}#tarif")]),
                faq_page(faq),
            ],
        }

        body = f"""  <div class="answer">
    <b>Jawaban singkat:</b> Tarif tol {label} untuk Golongan I (sedan/jip/pikap) adalah <b>{rp(harga)}</b> sekali perjalanan, sesuai tabel tarif resmi BPJT Kementerian PU. Dicek {dlong}.
  </div>

  <p class="lead">Tarif resmi ruas {label} untuk perjalanan {kota_a} – {kota_b}. Tarif mengikuti gerbang asal-tujuan pada tabel tarif resmi BPJT, bukan estimasi per kilometer.</p>

  <h2 class="gh" style="margin-top:16px"><i style="--c:#FF4D2E"></i>Tarif Golongan I</h2>
  <p class="gm">BPJT Kementerian PU · dicek {dlong}</p>

  <div class="grp">
{chr(10).join(rows)}
  </div>

  <div class="txt">
    <h2>Rute terkait</h2>
    <p>Rute lain yang sering dicari dan berbagi gerbang/ruas dengan {label}:</p>
    <div class="links">
{terkait_links}
    </div>
  </div>

  <div class="txt">
    <h2>Tips perjalanan {label}</h2>
    <p>Pastikan saldo e-toll cukup sebelum masuk gerbang, terutama di jam padat mudik. Tarif dihitung otomatis dari kombinasi gerbang masuk dan keluar Anda; rute yang sama bisa melewati beberapa ruas berbeda dengan total tarif berbeda.</p>
  </div>

  <div class="txt">
    <h2>Pertanyaan yang sering dicari</h2>
{faq_html}
  </div>

{KATEGORI_LINKS}"""

        crumb = (f'<a href="/">Beranda</a> › <a href="/tarif-tol/">Tarif Tol</a> '
                 f'› {label}')
        h1 = f"Tarif Tol {label} <span>Golongan I</span>"

        html = build_page(title=title, desc=desc, canonical=url,
                          date_iso=TODAY, jsonld=jsonld, crumb=crumb,
                          h1=h1, body=body,
                          og_title=f"Tarif Tol {label} Hari Ini")
        if write_page(path, html):
            written += 1

    print(f"  {len(routes)} halaman rute · {written} file diperbarui")

    cleanup_cat("tarif-tol", {s for _l, s, _h in routes})

    links = "\n".join(
        f'      <a href="/tarif-tol/{s2}/">{l2} · {rp(h2)}</a>'
        for l2, s2, h2 in routes)
    block = f"""<!-- WILAYAH:START -->
  <div class="hub" id="rute">
    <h3>Tarif tol per rute populer</h3>
    <div class="links">
{links}
    </div>
    <p class="gm" style="margin:8px 4px 0">Tarif Golongan I sesuai tabel resmi BPJT Kementerian PU.</p>
  </div>
<!-- WILAYAH:END -->"""
    patch_national("tarif-tol", block)
    update_sitemap({f"/tarif-tol/{s2}/": TODAY for _l, s2, _h in routes})


# ====================== PATCH HALAMAN NASIONAL ======================

def patch_national(cat_folder: str, block: str) -> None:
    """Sisip/ganti blok <!-- WILAYAH:START -->...<!-- WILAYAH:END -->
    di halaman kategori nasional, sebelum blok 'Kategori lain'."""
    path = ROOT / cat_folder / "index.html"
    if not path.exists():
        print(f"  [LEWATI] {path} tidak ditemukan")
        return
    text = path.read_text(encoding="utf-8")
    pat = re.compile(r"<!-- WILAYAH:START -->.*?<!-- WILAYAH:END -->\n?", re.S)
    if pat.search(text):
        text = pat.sub(lambda _: block + "\n", text)
    elif '<div class="hub">' in text:
        text = text.replace('<div class="hub">', block + "\n\n  <div class=\"hub\">", 1)
    else:
        text = text.replace("</section>", block + "\n</section>", 1)
    if pat.search(text) is None and block not in text:
        print(f"  [GAGAL] tidak bisa menyisipkan blok di {path}")
        return
    path.write_text(text, encoding="utf-8")
    print(f"  Blok wilayah di-update: {cat_folder}/index.html")


# ====================== SITEMAP ======================

def dedupe_sitemap(text: str) -> tuple[str, int]:
    """Buang blok <url> yang <loc>-nya sama (pertahanankan yang pertama).

    Duplikat tercipta bila lastmod lama memakai format ISO datetime
    (mis. 2026-11-20T05:30:00+00:00) sehingga pola pencarian entri gagal
    dan entri dianggap belum ada lalu ditambah lagi."""
    head_end = text.find("  <url>")
    if head_end < 0:
        return text, 0
    blocks = re.findall(r"  <url>.*?</url>\n?", text, flags=re.S)
    seen: set[str] = set()
    kept: list[str] = []
    dupes = 0
    for b in blocks:
        m = re.search(r"<loc>([^<]+)</loc>", b)
        if m:
            if m.group(1) in seen:
                dupes += 1
                continue
            seen.add(m.group(1))
        kept.append(b)
    if not dupes:
        return text, 0
    rebuilt = text[:head_end] + "".join(kept) + "</urlset>\n"
    return rebuilt, dupes


def update_sitemap(entries: dict[str, str]) -> None:
    """entries: path ('/harga-bbm/aceh/') -> tanggal ISO.
    Tambah URL baru + segarkan lastmod. Entri lain tidak disentuh.
    Setiap kali dijalankan juga membuang entri duplikat (loc sama)."""
    path = ROOT / "sitemap.xml"
    if not path.exists():
        print("  [LEWATI] sitemap.xml tidak ditemukan")
        return
    text = path.read_text(encoding="utf-8")
    added = 0
    for p, iso in entries.items():
        loc = SITE + p
        # [^<]+ (bukan [\d-]+) supaya tetap cocok walau lastmod lama
        # memakai format ISO datetime — mencegah duplikat.
        pat = re.compile(
            r"(<loc>" + re.escape(loc) + r"</loc>\s*<lastmod>)([^<]+)(</lastmod>)")
        if pat.search(text):
            text = pat.sub(lambda m: m.group(1) + iso + m.group(3), text)
        else:
            blok = (f"  <url>\n    <loc>{loc}</loc>\n    <lastmod>{iso}"
                    f"</lastmod>\n    <changefreq>daily</changefreq>\n"
                    f"    <priority>0.6</priority>\n  </url>\n")
            text = text.replace("</urlset>", blok + "</urlset>")
            added += 1
    text, dupes = dedupe_sitemap(text)
    path.write_text(text, encoding="utf-8")
    extra = f" · {dupes} duplikat dibuang" if dupes else ""
    print(f"  sitemap.xml: {len(entries)} URL wilayah · {added} baru ditambahkan{extra}")


def cleanup_cat(cat_folder: str, valid_slugs: set) -> None:
    """KEBIJAKAN BARU: halaman TIDAK PERNAH dihapus.

    Sumber data (API PIHPS / tariftol.com) sering hanya melaporkan sebagian
    wilayah pada hari tertentu. Versi lama fungsi ini menghapus sub-halaman +
    entri sitemap untuk wilayah yang tidak terdata, sehingga jumlah URL
    sitemap naik-turun dan Google mendapati 404 — mengganggu pengindeksan.

    Sekarang: halaman yang tidak ter-update hari ini TETAP dipertahankan
    dengan data terakhirnya. Fungsi ini hanya melaporkan, tanpa menghapus."""
    base = ROOT / cat_folder
    if not base.is_dir():
        return
    stale = [child.name for child in sorted(base.iterdir())
             if child.is_dir() and child.name not in valid_slugs]
    if stale:
        daftar = ", ".join(stale[:8]) + (" …" if len(stale) > 8 else "")
        print(f"  [JAGA] {len(stale)} halaman {cat_folder}/ tidak ter-update "
              f"hari ini (data tidak tersedia) — TETAP dipertahankan: {daftar}")


# ====================== MAIN ======================

def main() -> None:
    print("=" * 55)
    print(f"Generate Halaman Per Wilayah - {long_date(TODAY)}")
    print("=" * 55)

    data = {}
    data_path = ROOT / "data.json"
    if data_path.exists():
        try:
            data = json.loads(data_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}

    hasil = []
    for nama, fn in [("sembako", lambda: gen_sembako(data)),
                      ("bbm", lambda: gen_bbm(data)),
                      ("lpg", lambda: gen_lpg(data)),
                      ("tol", gen_tol)]:
        try:
            fn()
            hasil.append(f"OK      {nama}")
        except Exception as e:
            hasil.append(f"GAGAL   {nama}: {e}")
            print(f"  [GAGAL] {nama}: {e}")

    print("\n" + "-" * 55)
    for h in hasil:
        print(h)
    print("Selesai.")


if __name__ == "__main__":
    main()
