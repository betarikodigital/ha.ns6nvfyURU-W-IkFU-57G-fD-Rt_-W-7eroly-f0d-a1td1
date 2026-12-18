#!/usr/bin/env python3
"""
gen_wilayah.py — generator halaman harga per wilayah untuk tarifharga.com
=========================================================================
Menghasilkan (idempotent, aman dijalankan berulang):
  1. /harga-sembako/<provinsi>/index.html   — harga sembako per provinsi
  2. /harga/<provinsi>/index.html           — hub ringkasan harga per provinsi
  3. /tarif-tol/<rute>/index.html           — tarif tol per rute
  4. sitemap.xml diperbarui otomatis (URL baru ditambah, lama tak disentuh)

Sumber data:
  - data-wilayah.json  (hasil fetch_sembako_wilayah.py — harga per provinsi)
  - data.json          (harga nasional: BBM, emas, kurs, listrik, LPG, tol)
  - CSS diambil otomatis dari harga-sembako/index.html supaya desain
    halaman wilayah SELALU sama dengan situs.

Urutan di GitHub Actions (PENTING):
    fetchers -> update.py -> gen_wilayah.py
  gen harus JALAN SETELAH update.py agar hasilnya tidak tertimpa
  penyapuan tanggal update.py.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE = "https://tarifharga.com"

# ----------------------------- Konfigurasi ---------------------------------

MONTHS = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
          "Agustus", "September", "Oktober", "November", "Desember"]
SHORTS = [m[:3] for m in MONTHS]

# Urutan + label + satuan komoditas sembako (harus konsisten dgn fetcher)
KOMODITAS = [
    ("beras_premium", "Beras premium", "kg",
     "Harga beras kualitas super, rata-rata provinsi."),
    ("beras_medium", "Beras medium", "kg",
     "Harga beras kualitas medium, rata-rata provinsi."),
    ("beras_bawah", "Beras kualitas bawah", "kg",
     "Harga beras kualitas bawah, rata-rata provinsi."),
    ("cabai_rawit_merah", "Cabai rawit merah", "kg",
     "Harga cabai rawit merah sangat fluktuatif; cuaca dan panen sangat "
     "memengaruhi harga di tingkat konsumen."),
    ("cabai_merah_keriting", "Cabai merah keriting", "kg",
     "Cenderung bergerak cepat mengikuti cuaca dan pasokan."),
    ("cabai_merah_besar", "Cabai merah besar", "kg",
     "Harga cabai merah besar rata-rata provinsi."),
    ("cabai_rawit_hijau", "Cabai rawit hijau", "kg",
     "Harga cabai rawit hijau rata-rata provinsi."),
    ("bawang_merah", "Bawang merah", "kg",
     "Dipengaruhi musim panen pusat produksi dan biaya angkut."),
    ("bawang_putih", "Bawang putih", "kg",
     "Sebagian pasokan berasal dari impor, jadi dipengaruhi kurs."),
    ("telur_ayam", "Telur ayam ras", "kg",
     "Harga telur ayam ras rata-rata provinsi."),
    ("daging_ayam", "Daging ayam ras", "kg",
     "Harga daging ayam ras rata-rata provinsi."),
    ("daging_sapi", "Daging sapi kualitas 1", "kg",
     "Harga daging sapi kualitas 1 rata-rata provinsi."),
    ("minyak_goreng_curah", "Minyak goreng curah", "liter",
     "Harga minyak goreng curah rata-rata provinsi."),
    ("minyak_goreng_kemasan", "Minyak goreng kemasan", "liter",
     "Harga minyak goreng kemasan sederhana rata-rata provinsi."),
    ("gula_premium", "Gula pasir premium", "kg",
     "Harga gula pasir premium rata-rata provinsi."),
    ("gula_lokal", "Gula pasir lokal", "kg",
     "Harga gula pasir lokal rata-rata provinsi."),
]

# 3 komoditas andalan untuk "jawaban singkat" + FAQ
HIGHLIGHT = ["beras_premium", "cabai_rawit_merah", "bawang_merah"]

# Rute tol: id di halaman tarif-tol -> slug folder + deskripsi faktual
TOL_INFO = {
    "japek": ("jakarta-cikampek",
              "Tarif total Jakarta–Cikampek termasuk jalan layang MBZ, "
              "Golongan I. Tarif berbeda per gerbang asal-tujuan."),
    "jagorawi": ("jagorawi",
                 "Rute Jagorawi menghubungkan Jakarta dan Bogor, "
                 "Golongan I untuk perjalanan penuh (full trip)."),
    "jorbi": ("jorr",
              "Ruas JORR (Jakarta Outer Ring Road) mengelilingi Jakarta, "
              "tarif per gerbang, Golongan I."),
    "dalam-kota": ("tol-dalam-kota-jakarta",
                   "Ruas tol dalam kota Jakarta, tarif per gerbang, "
                   "Golongan I."),
    "cipularang": ("cipularang",
                   "Ruas Cipularang menghubungkan Padalarang dan Purwakarta, "
                   "Golongan I."),
    "padaleunyi": ("padaleunyi",
                   "Ruas Padaleunyi (Padalarang–Cileunyi), lingkar selatan "
                   "Bandung, Golongan I."),
    "transjawa-east": ("surabaya-mojokerto",
                       "Ruas Trans Jawa sisi timur: Surabaya–Mojokerto, "
                       "Golongan I."),
    "bali-mandara": ("bali-mandara",
                     "Ruas Bali Mandara (Nusa Dua–Ngurah Rai–Benoa), "
                     "Golongan I."),
}

# Provinsi -> rute tol yang lewat/terkait (slug folder rute)
PROV_TOL = {
    "dki-jakarta": ["tol-dalam-kota-jakarta", "jorr", "jagorawi",
                    "jakarta-cikampek"],
    "jawa-barat": ["jakarta-cikampek", "jagorawi", "cipularang",
                   "padaleunyi"],
    "jawa-timur": ["surabaya-mojokerto"],
    "bali": ["bali-mandara"],
}

# Ibu kota/kota utama (untuk teks pengantar, murni informatif)
PROV_KOTA = {
    "Aceh": "Banda Aceh", "Sumatera Utara": "Medan",
    "Sumatera Barat": "Padang", "Riau": "Pekanbaru", "Jambi": "Jambi",
    "Sumatera Selatan": "Palembang", "Bengkulu": "Bengkulu",
    "Lampung": "Bandar Lampung",
    "Kep. Bangka Belitung": "Pangkalpinang", "Kep. Riau": "Tanjungpinang",
    "DKI Jakarta": "Jakarta", "Jawa Barat": "Bandung",
    "Jawa Tengah": "Semarang", "DI Yogyakarta": "Yogyakarta",
    "Jawa Timur": "Surabaya", "Banten": "Serang",
    "Bali": "Denpasar", "NTB": "Mataram", "NTT": "Kupang",
    "Kalimantan Barat": "Pontianak", "Kalimantan Tengah": "Palangkaraya",
    "Kalimantan Selatan": "Banjarmasin", "Kalimantan Timur": "Samarinda",
    "Kalimantan Utara": "Tanjung Selor",
    "Sulawesi Utara": "Manado", "Gorontalo": "Gorontalo",
    "Sulawesi Tengah": "Palu", "Sulawesi Barat": "Mamuju",
    "Sulawesi Selatan": "Makassar", "Sulawesi Tenggara": "Kendari",
    "Maluku": "Ambon", "Maluku Utara": "Ternate",
    "Papua": "Jayapura", "Papua Barat": "Manokwari",
}

TOL_ROUTES: dict = {}

GOLONGAN = [
    ("Golongan I", "Sedan, jip, pikap, bus kecil"),
    ("Golongan II", "Truk dua gandar"),
    ("Golongan III", "Truk tiga gandar"),
    ("Golongan IV", "Truk empat gandar"),
    ("Golongan V", "Truk lima gandar atau lebih"),
]

# ------------------------------- Helper ------------------------------------


def rupiah(n) -> str:
    return "Rp" + f"{int(round(float(n))):,}".replace(",", ".")


def pct_id(x: float) -> str:
    return f"{abs(x):.1f}".replace(".", ",")


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return re.sub(r"-{2,}", "-", s)


def long_date(iso: str) -> str:
    y, m, d = (int(p) for p in iso.split("-"))
    return f"{d} {MONTHS[m - 1]} {y}"


def diff_vs_nasional(prov, nass) -> str | None:
    if not nass:
        return None
    pct = (prov - nass) / nass * 100
    if abs(pct) < 0.5:
        return "setara rata-rata nasional"
    arah = "di atas" if pct > 0 else "di bawah"
    return f"{pct_id(pct)}% {arah} rata-rata nasional"


# ------------------------------- Loader ------------------------------------


def load_css() -> str:
    # ambil dari halaman sembako agar selalu sinkron dgn desain situs
    src = ROOT / "harga-sembako" / "index.html"
    if src.exists():
        m = re.search(r"<style>(.*?)</style>", src.read_text(encoding="utf-8"),
                      re.S)
        if m:
            return m.group(1)
    raise SystemExit("[GAGAL] harga-sembako/index.html tidak ditemukan — "
                     "CSS desain tidak bisa diambil.")


SVG_DEFS = ('<svg width="0" height="0" style="position:absolute" '
            'aria-hidden="true"><defs>'
            '<symbol id="ic-list" viewBox="0 0 24 24"><path d="M8 6h13M8 12h13'
            'M8 18h13M3 6h.01M3 12h.01M3 18h.01"/></symbol>'
            '<symbol id="ic-calc" viewBox="0 0 24 24"><rect x="5" y="3" '
            'width="14" height="18" rx="2"/><path d="M8 7h8M8 12h.01M12 12h.01'
            'M16 12h.01M8 16h.01M12 16h.01M16 16h.01"/></symbol>'
            '<symbol id="ic-tag" viewBox="0 0 24 24"><path d="M20.6 13.4l-7.2 '
            '7.2a2 2 0 01-2.8 0L3 13V3h10l7.6 7.6a2 2 0 010 2.8zM7.5 7.5h.01"/>'
            '</symbol>'
            '<symbol id="ic-info" viewBox="0 0 24 24"><circle cx="12" cy="12" '
            'r="9"/><path d="M12 11v5M12 8h.01"/></symbol>'
            '<symbol id="ic-chev" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/>'
            '</symbol>'
            '<symbol id="ic-help" viewBox="0 0 24 24"><circle cx="12" cy="12" '
            'r="9"/><path d="M9.5 9.5a2.5 2.5 0 115 0c0 1.7-2.5 2-2.5 3.5'
            'M12 17h.01"/></symbol>'
            '<symbol id="ic-moon" viewBox="0 0 24 24"><path d="M21 12.8A9 9 0 '
            '1111.2 3a7 7 0 009.8 9.8z"/></symbol>'
            '<symbol id="ic-sun" viewBox="0 0 24 24"><circle cx="12" cy="12" '
            'r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4'
            'M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></symbol>'
            '</defs></svg>')

NAV = ('<nav class="nav" aria-label="Menu utama"><ul>'
       '<li><a class="tab" href="/" data-s="harga"><svg aria-hidden="true">'
       '<use href="#ic-list"/></svg>Harga</a></li>'
       '<li><a class="tab" href="/#hitung" data-s="hitung"><svg aria-hidden='
       '"true"><use href="#ic-calc"/></svg>Hitung</a></li>'
       '<li><a class="tab" href="/#promo" data-s="promo"><svg aria-hidden='
       '"true"><use href="#ic-tag"/></svg>Promo</a></li>'
       '<li><a class="tab" href="/#faq" data-s="faq"><svg aria-hidden="true">'
       '<use href="#ic-help"/></svg>FAQ</a></li>'
       '<li><a class="tab" href="/#info" data-s="info"><svg aria-hidden="true">'
       '<use href="#ic-info"/></svg>Info</a></li>'
       '</ul></nav>')

HEADER = ('<header class="top"><a class="brand" href="/" aria-label='
          '"Tarifharga"><svg class="logo" viewBox="0 0 64 64" aria-hidden='
          '"true"><rect width="64" height="64" rx="16"/><rect class="lb" x="15" '
          'y="32" width="7" height="16"/><rect class="lb" x="28.5" y="24" '
          'width="7" height="24"/><rect class="lb" x="42" y="16" width="7" '
          'height="32"/></svg><span class="wm">tarifharga</span></a>'
          '<time class="date num" datetime="{iso}">{tanggal}</time>'
          '<button class="sq" id="theme" type="button" aria-label="Ganti tema">'
          '<svg class="i-moon"><use href="#ic-moon"/></svg>'
          '<svg class="i-sun"><use href="#ic-sun"/></svg></button></header>')

THEME_JS = ('<script>(function(){var d=document.querySelector(\'.top .date\');'
            'if(d){try{var now=new Date();d.textContent=now.toLocaleDateString('
            '\'id-ID\',{day:\'numeric\',month:\'long\',year:\'numeric\','
            'timeZone:\'Asia/Jakarta\'});d.setAttribute(\'datetime\','
            'now.toLocaleDateString(\'en-CA\',{timeZone:\'Asia/Jakarta\'}));'
            '}catch(e){}}'
            'var b=document.getElementById(\'theme\');if(!b)return;'
            'b.onclick=function(){var t=document.documentElement.'
            'getAttribute(\'data-theme\')===\'dark\'?\'light\':\'dark\';'
            'document.documentElement.setAttribute(\'data-theme\',t);'
            'try{localStorage.setItem(\'th-theme\',t);}catch(e){}};})();'
            '</script>')


def clamp_desc(s: str, limit: int = 160) -> str:
    """Jaga meta description <= limit karakter, potong di batas kata
    supaya token harga (Rp...) tidak terbelah."""
    s = " ".join(str(s).split())
    if len(s) <= limit:
        return s
    cut = s[:limit].rsplit(" ", 1)[0].rstrip(" \u00b7,;-")
    return cut + "\u2026"


def page(title, desc, canonical, jsonld_list, body, tanggal_iso):
    """Cangkang HTML lengkap — desain meniru halaman kategori situs."""
    desc = clamp_desc(desc)
    tgl = long_date(tanggal_iso)
    jsonld = "\n".join(
        f'<script type="application/ld+json">{j}</script>'
        for j in jsonld_list)
    return f"""<!doctype html>
<html lang="id">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#F5F6FA">
<script>(function(){{var t;try{{t=localStorage.getItem("th-theme");}}catch(e){{}}if(t!=="light"&&t!=="dark"){{t="light";}}document.documentElement.setAttribute("data-theme",t);document.documentElement.classList.add("js");}})();</script>
<title>{title}</title>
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
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="https://tarifharga.com/img/og-tarifharga.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{desc}">
<meta name="twitter:image" content="https://tarifharga.com/img/og-tarifharga.png">
{jsonld}
<style>{CSS}</style>
</head>
<body>
{SVG_DEFS}
{HEADER.format(iso=tanggal_iso, tanggal=tgl)}
<main>
{body}
</main>
{NAV}
{THEME_JS}
</body>
</html>"""


# --------------------------- JSON-LD helper --------------------------------


def ld_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def ld_webpage(path, name, desc, iso, about=None):
    o = {"@type": "WebPage", "@id": f"{BASE}{path}#webpage", "name": name,
         "url": f"{BASE}{path}", "inLanguage": "id-ID",
         "dateModified": iso,
         "isPartOf": {"@id": f"{BASE}/#website"},
         "description": desc}
    if about:
        o["about"] = about
    return {"@context": "https://schema.org", **o}


def ld_breadcrumb(items):
    """items = [(nama, url), ...]"""
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": n, "item": u}
            for i, (n, u) in enumerate(items)
        ],
    }


def ld_itemlist(items, path):
    """items = [(nama, harga_str), ...]"""
    return {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1,
             "name": f"{n}: {h}",
             "url": f"{BASE}{path}#{slugify(n)}"}
            for i, (n, h) in enumerate(items)
        ],
    }


def ld_faq(pairs):
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": q,
             "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in pairs
        ],
    }


# ------------------------- Halaman sembako prov ----------------------------


def rows_sembako(prices, nass, prov, iso):
    out = []
    for key, label, satuan, note in KOMODITAS:
        if key not in prices:
            continue
        harga = rupiah(prices[key])
        small = f"Rata-rata {prov}"
        if key in nass and nass[key]:
            d = diff_vs_nasional(prices[key], nass[key])
            if d:
                small += f" · {d}"
        out.append(f"""<details class="it" id="{slugify(label)}">
<summary class="rw">
<span class="n"><b class="nm">{label}</b><small>{small}</small></span>
<span class="p num"><span class="pr">{harga}</span></span>
<svg class="chev" aria-hidden="true"><use href="#ic-chev"/></svg>
</summary>
<div class="dt">
<dl><dt>Satuan</dt><dd>per {satuan}</dd>
<dt>Jenis data</dt><dd>Rata-rata provinsi</dd>
<dt>Berlaku</dt><dd>{long_date(iso)}</dd></dl>
<p>{note}</p>
<p class="note">Dicek {long_date(iso)} · Sumber: PIHPS Bank Indonesia</p>
</div>
</details>""")
    return "\n".join(out)


def faq_sembako(prov, prices, iso, nass):
    tgl = long_date(iso)
    q = []
    if "beras_premium" in prices:
        q.append((f"Berapa harga beras premium di {prov} hari ini?",
                  f"Beras premium di {prov} rata-rata "
                  f"{rupiah(prices['beras_premium'])} per kg per {tgl}, "
                  f"berdasarkan data PIHPS Bank Indonesia. Harga di pasar "
                  f"setempat bisa berbeda dari rata-rata provinsi."))
    if "cabai_rawit_merah" in prices:
        q.append((f"Berapa harga cabai rawit merah di {prov}?",
                  f"Cabai rawit merah di {prov} rata-rata "
                  f"{rupiah(prices['cabai_rawit_merah'])} per kg per {tgl}. "
                  f"Harga cabai bergerak cepat dan bisa berubah "
                  f"dalam hitungan harian."))
    if "bawang_merah" in prices and "bawang_merah" in nass and nass["bawang_merah"]:
        d = diff_vs_nasional(prices["bawang_merah"], nass["bawang_merah"])
        q.append((f"Kenapa harga bawang merah di {prov} berbeda dari "
                  f"rata-rata nasional?",
                  f"Harga bawang merah di {prov} "
                  f"{rupiah(prices['bawang_merah'])} per kg per {tgl}, "
                  f"{d or 'dekat rata-rata nasional'} "
                  f"({rupiah(nass['bawang_merah'])}). Selisih terjadi karena "
                  f"jarak dari pusat produksi, biaya angkut, dan pasokan "
                  f"lokal."))
    q.append((f"Apakah harga di {prov} sama dengan harga di semua kota "
              f"se-{prov}?",
              f"Tidak. Angka di halaman ini adalah rata-rata provinsi dari "
              f"pasar-pasar pantauan PIHPS. Harga di satu kota atau pasar "
              f"bisa lebih tinggi atau lebih rendah. Gunakan angka ini "
              f"sebagai acuan, lalu cocokkan dengan harga setempat."))
    return q


def faq_hub(prov, prices, nass, iso, harga_nasional):
    """Q&A untuk halaman hub /harga/<prov>/. 

    Returns list of (q, a_plain, a_html). Teks JSON-LD (a_plain) harus sama
    dengan teks yang tampil di halaman (a_html) — aturan Google untuk FAQ
    rich result; a_html hanya menambah <a> pada teks yang sudah disebut.
    """
    tgl = long_date(iso)
    slug = slugify(prov)
    q = []

    if "beras_premium" in prices:
        q.append((f"Berapa harga beras premium di {prov} hari ini?",
                  f"Per {tgl}, harga beras premium di {prov} rata-rata "
                  f"{rupiah(prices['beras_premium'])} per kg berdasarkan "
                  f"data PIHPS Bank Indonesia. Ini rata-rata tingkat "
                  f"provinsi; harga di pasar dan kota setempat bisa "
                  f"berbeda.", None))

    if "cabai_rawit_merah" in prices:
        q.append((f"Berapa harga cabai rawit merah di {prov}?",
                  f"Per {tgl}, harga cabai rawit merah di {prov} rata-rata "
                  f"{rupiah(prices['cabai_rawit_merah'])} per kg. Harga "
                  f"cabai sangat fluktuatif mengikuti panen dan cuaca, "
                  f"jadi angka ini bisa berubah dalam hitungan hari.", None))

    ant = (harga_nasional.get("antam") or {})
    if ant.get("jual"):
        q.append((f"Berapa harga emas Antam hari ini di {prov}?",
                  f"Harga emas batangan Antam sama di seluruh Indonesia. "
                  f"Per {tgl}, harga jual emas Antam 1 gram "
                  f"{rupiah(ant['jual'])} dengan buyback "
                  f"{rupiah(ant.get('buyback', 0))}.", None))

    # BBM: subsidi sama nasional, nonsubsidi per wilayah pemasaran.
    # Tautkan halaman BBM provinsi hanya jika foldernya benar-benar ada.
    bbm_path = None
    for cand in (slug, slug.replace("di-yogyakarta", "yogyakarta")):
        if (ROOT / "harga-bbm" / cand).is_dir():
            bbm_path = f"/harga-bbm/{cand}/"
            break
    if bbm_path:
        q.append((f"Apakah harga BBM di {prov} sama dengan provinsi lain?",
                  f"Harga BBM subsidi seperti Pertalite dan Solar ditetapkan "
                  f"sama secara nasional. Harga BBM nonsubsidi (Pertamax, "
                  f"Dex) ditetapkan per wilayah pemasaran sehingga bisa "
                  f"berbeda antar wilayah; daftar resmi wilayah {prov} ada "
                  f"di halaman Harga BBM {prov}.",
                  f"Harga BBM subsidi seperti Pertalite dan Solar ditetapkan "
                  f"sama secara nasional. Harga BBM nonsubsidi (Pertamax, "
                  f"Dex) ditetapkan per wilayah pemasaran sehingga bisa "
                  f"berbeda antar wilayah; daftar resmi wilayah {prov} ada "
                  f"di <a href=\"{bbm_path}\">halaman Harga BBM {prov}</a>."))

    if "beras_premium" in prices and nass.get("beras_premium"):
        d = diff_vs_nasional(prices["beras_premium"], nass["beras_premium"])
        if d and "setara" not in d:
            q.append((f"Bagaimana harga beras di {prov} dibanding rata-rata "
                      f"nasional?",
                      f"Per {tgl}, harga beras premium di {prov} "
                      f"{rupiah(prices['beras_premium'])} per kg, "
                      f"{d} ({rupiah(nass['beras_premium'])} per kg). "
                      f"Selisih antar wilayah umumnya berasal dari biaya "
                      f"angkut dan jarak dari pusat produksi.", None))

    q.append((f"Dari mana sumber data harga di halaman ini?",
              f"Harga sembako memakai rata-rata provinsi dari PIHPS Bank "
              f"Indonesia; BBM dan LPG dari penetapan resmi Pertamina "
              f"Patra Niaga; emas dari Antam, UBS, dan Galeri24; kurs dari "
              f"acuan Bank Indonesia; tarif listrik dari PLN; dan tarif "
              f"tol dari data resmi BPJT.", None))

    q.append((f"Seberapa sering harga di halaman ini diperbarui?",
              f"Harga diperbarui otomatis setiap hari mengikuti jadwal "
              f"sumber masing-masing. Tanggal pembaruan terbaru tercantum "
              f"di bagian atas halaman dan di setiap kartu harga.", None))

    return q


def build_sembako_prov(prov, prices, nass, iso):
    slug = slugify(prov)
    path = f"/harga-sembako/{slug}/"
    tgl = long_date(iso)
    hl = [k for k in HIGHLIGHT if k in prices]
    hl_label = {"beras_premium": "beras premium",
                "cabai_rawit_merah": "cabai rawit merah",
                "bawang_merah": "bawang merah"}
    bagian = ", ".join(
        f"<b>{hl_label[k]} {rupiah(prices[k])}</b>" for k in hl)
    nkom = sum(1 for k, _, _, _ in KOMODITAS if k in prices)

    banding = ""
    if hl and all(nass.get(k) for k in hl):
        d = diff_vs_nasional(prices[hl[0]], nass[hl[0]])
        if d and "setara" not in d:
            arah = "lebih tinggi" if "di atas" in d else "lebih rendah"
            banding = (f" Harga {hl_label[hl[0]]} di provinsi ini {arah} "
                       f"dari rata-rata nasional.")

    kota = PROV_KOTA.get(prov)
    teks_kota = (f" seperti di {kota}" if kota else "")

    title = (f"Harga Sembako di {prov} Hari Ini {tgl}: "
             f"Beras, Cabai, Bawang | Tarifharga")
    desc = (f"Harga sembako di {prov} per {tgl}: "
            f"beras premium {rupiah(prices.get('beras_premium', 0))}, "
            f"cabai rawit merah {rupiah(prices.get('cabai_rawit_merah', 0))}, "
            f"bawang merah {rupiah(prices.get('bawang_merah', 0))} per kg "
            f"(rata-rata provinsi). Data PIHPS.")

    faq = faq_sembako(prov, prices, iso, nass)
    itemlist = [(lbl, f"{rupiah(prices[k])} per {sat}")
                for k, lbl, sat, _ in KOMODITAS if k in prices][:10]

    body = f"""<section>
<p class="crumb"><a href="/">Beranda</a> › <a href="/harga-sembako/">Harga Sembako</a> › {prov}</p>
<h1>Harga Sembako di {prov} <span>Hari Ini</span></h1>
<div class="answer"><b>Jawaban singkat:</b> Per {tgl}, rata-rata harga di provinsi {prov}: {bagian} per kg.{banding} Tersedia {nkom} komoditas.</div>
<p class="lead">Harga bahan pokok di {prov} dirata-ratakan dari pasar-pasar pantauan PIHPS Bank Indonesia di provinsi ini, termasuk pasar{teks_kota}. Harga antar pasar dan kota di {prov} bisa berbeda; angka ini acuan tingkat provinsi.</p>
<h2 class="gh" style="margin-top:16px"><i style="--c:#FF4D2E"></i>Per {tgl}</h2>
<p class="gm">PIHPS Bank Indonesia · rata-rata provinsi {prov}</p>
<div class="grp">
{rows_sembako(prices, nass, prov, iso)}
</div>
<div class="txt" style="margin-top:24px">
<h2>Pertanyaan tentang harga sembako di {prov}</h2>
{chr(10).join(f'<details class="q"><summary>{q}</summary><p>{a}</p></details>' for q, a in faq)}
</div>
<div class="hub">
<h3>Harga {prov} lainnya</h3>
<div class="links"><a href="/harga/{slug}/">Ringkasan semua harga di {prov}</a><a href="/harga-sembako/">Sembako nasional</a><a href="/harga-bbm/">Harga BBM</a><a href="/harga-lpg/">Harga LPG</a><a href="/tarif-tol/">Tarif Tol</a></div>
<h3 style="margin-top:14px">Provinsi lain</h3>
<div class="links">{prov_links(slug)}</div>
<p class="legal">Tarifharga.com adalah situs informasi independen. Harga dapat berubah sewaktu-waktu. Selalu cek harga di pasar setempat sebelum berbelanja.</p>
</div>
</section>"""

    jsonld = [
        ld_json(ld_webpage(
            path, f"Harga Sembako di {prov} Hari Ini", desc, iso,
            about=["Harga sembako", f"Harga pangan {prov}",
                   "PIHPS Bank Indonesia"])),
        ld_json(ld_breadcrumb([
            ("Beranda", f"{BASE}/"),
            ("Harga Sembako", f"{BASE}/harga-sembako/"),
            (prov, f"{BASE}{path}"),
        ])),
        ld_json(ld_itemlist(itemlist, path)),
        ld_json(ld_faq(faq)),
    ]
    return page(title, desc, f"{BASE}{path}", jsonld, body, iso)


def prov_links(exclude: str) -> str:
    out = []
    for p in PROVINSI:
        s = slugify(p)
        if s == exclude:
            continue
        out.append(f'<a href="/harga-sembako/{s}/">{p}</a>')
    return "".join(out)


# ----------------------------- Hub provinsi --------------------------------


def nat_rows(harga, tanggal_iso):
    """Baris harga nasional utk hub (BBM, emas, kurs, listrik, LPG)."""
    items = []
    if harga.get("pertamax"):
        items.append(("Pertamax", rupiah(harga["pertamax"]),
                      "per liter · nasional", "/harga-bbm/"))
    antam = harga.get("antam") or {}
    if antam.get("jual"):
        items.append(("Emas Antam 1 gram", rupiah(antam["jual"]),
                      "per keping · nasional", "/harga-emas/"))
    if harga.get("usd"):
        items.append(("Kurs USD (acuan BI)", rupiah(harga["usd"]),
                      "per 1 USD · nasional", "/kurs-dolar/"))
    if harga.get("listrik_900"):
        items.append(("Listrik R-1M/900 VA", rupiah(harga["listrik_900"]),
                      "per kWh · nasional", "/tarif-listrik/"))
    if harga.get("lpg_3kg"):
        items.append(("LPG 3 kg (acuan)", rupiah(harga["lpg_3kg"]),
                      "per tabung · nasional", "/harga-lpg/"))
    out = []
    for nama, harga_str, small, href in items:
        out.append(f"""<a class="it" id="{slugify(nama)}" href="{href}" style="display:block;text-decoration:none">
<span class="rw" style="cursor:pointer">
<span class="n"><b class="nm">{nama}</b><small>{small}</small></span>
<span class="p num"><span class="pr">{harga_str}</span></span>
<svg class="chev" aria-hidden="true"><use href="#ic-chev"/></svg>
</span></a>""")
    return "\n".join(out)


def build_hub(prov, prices, nass, iso, harga_nasional, tol_routes):
    slug = slugify(prov)
    path = f"/harga/{slug}/"
    tgl = long_date(iso)
    hl_label = {"beras_premium": "beras premium",
                "cabai_rawit_merah": "cabai rawit merah",
                "bawang_merah": "bawang merah"}
    hl = [k for k in ["beras_premium", "cabai_rawit_merah", "bawang_merah"]
          if k in prices]
    bagian = ", ".join(f"<b>{hl_label[k]} {rupiah(prices[k])}</b>"
                       for k in hl)

    # baris sembako ringkas (5 komoditas utama)
    utama = ["beras_premium", "cabai_rawit_merah", "bawang_merah",
             "telur_ayam", "daging_ayam"]
    label_map = {k: l for k, l, _, _ in KOMODITAS}
    sat_map = {k: s for k, _, s, _ in KOMODITAS}
    sem_rows = []
    for k in utama:
        if k not in prices:
            continue
        small = f"Rata-rata {prov}"
        if nass.get(k):
            d = diff_vs_nasional(prices[k], nass[k])
            if d:
                small += f" · {d}"
        sem_rows.append(f"""<details class="it" id="{slugify(label_map[k])}">
<summary class="rw"><span class="n"><b class="nm">{label_map[k]}</b><small>{small}</small></span>
<span class="p num"><span class="pr">{rupiah(prices[k])}</span></span>
<svg class="chev" aria-hidden="true"><use href="#ic-chev"/></svg></summary>
<div class="dt"><dl><dt>Satuan</dt><dd>per {sat_map[k]}</dd><dt>Jenis data</dt><dd>Rata-rata provinsi</dd><dt>Berlaku</dt><dd>{tgl}</dd></dl>
<p><a href="/harga-sembako/{slug}/#{slugify(label_map[k])}">Lihat detail harga {label_map[k].lower()} di {prov} ›</a></p>
<p class="note">Dicek {tgl} · Sumber: PIHPS Bank Indonesia</p></div>
</details>""")

    # tol utk provinsi ini
    tol_rows = []
    for rslug in PROV_TOL.get(slug, []):
        r = tol_routes.get(rslug)
        if r:
            tol_rows.append(
                f'<a href="/tarif-tol/{rslug}/" style="display:block;'
                f'text-decoration:none"><span class="rw" style="cursor:'
                f'pointer"><span class="n"><b class="nm">{r["label"]}</b>'
                f'<small>Golongan I · per perjalanan</small></span>'
                f'<span class="p num"><span class="pr">{r["harga"]}</span>'
                f'</span><svg class="chev" aria-hidden="true">'
                f'<use href="#ic-chev"/></svg></span></a>')

    title = f"Harga Hari Ini di {prov} ({tgl}) | Tarifharga"
    desc = (f"Ringkasan harga di {prov} per {tgl}: "
            f"beras premium {rupiah(prices.get('beras_premium', 0))}, "
            f"cabai {rupiah(prices.get('cabai_rawit_merah', 0))} per kg "
            f"(rata-rata provinsi), plus BBM, emas, kurs, listrik, dan LPG "
            f"terbaru.")

    tol_sect = ""
    if tol_rows:
        tol_sect = f"""<h2 class="gh" style="--c:#6B5BD6"><i></i>Tarif tol terkait {prov}</h2>
<p class="gm">Golongan I · per perjalanan</p>
<div class="grp">{"".join(tol_rows)}</div>"""

    faq = faq_hub(prov, prices, nass, iso, harga_nasional)
    faq_html = "\n".join(
        f'<details class="q"><summary>{q}</summary><p>{a_html or a}</p></details>'
        for q, a, a_html in faq)
    faq_sect = ""
    if faq:
        faq_sect = f"""<div class="txt" style="margin-top:24px">
<h2>Pertanyaan umum harga di {prov}</h2>
{faq_html}
</div>"""

    nkom = sum(1 for k, _, _, _ in KOMODITAS if k in prices)
    body = f"""<section>
<p class="crumb"><a href="/">Beranda</a> › Harga di {prov}</p>
<h1>Harga Hari Ini <span>di {prov}</span></h1>
<div class="answer"><b>Jawaban singkat:</b> Per {tgl}, rata-rata provinsi {prov}: {bagian} per kg. BBM, emas, dan kurs berlaku sama di seluruh Indonesia.</div>
<p class="lead">Halaman ringkas semua harga untuk wilayah {prov}: sembako tingkat provinsi dari PIHPS, ditambah harga nasional BBM, emas, kurs, listrik, dan LPG. Harga antar pasar dan kota bisa berbeda.</p>
<h2 class="gh" style="--c:#2FA463"><i></i>Sembako di {prov}</h2>
<p class="gm">PIHPS Bank Indonesia · rata-rata provinsi</p>
<div class="grp">
{"".join(sem_rows)}
</div>
<p class="lead" style="margin-top:10px"><a href="/harga-sembako/{slug}/" style="color:var(--leaf);font-weight:700">Lihat semua {nkom} komoditas sembako di {prov} ›</a></p>
<h2 class="gh" style="--c:#FF4D2E"><i></i>Harga nasional hari ini</h2>
<p class="gm">Berlaku sama di seluruh Indonesia</p>
<div class="grp">
{nat_rows(harga_nasional, iso)}
</div>
{tol_sect}
{faq_sect}
<div class="hub">
<h3>Provinsi lain</h3>
<div class="links">{prov_links(slug)}</div>
<p class="legal">Tarifharga.com adalah situs informasi independen. Harga dapat berubah sewaktu-waktu. Selalu cek harga di pasar setempat sebelum berbelanja.</p>
</div>
</section>"""

    jsonld = [
        ld_json(ld_webpage(
            path, f"Harga Hari Ini di {prov}", desc, iso,
            about=[f"Harga pangan {prov}", "Harga BBM", "Kurs USD",
                   "Tarif listrik", "Harga LPG"])),
        ld_json(ld_breadcrumb([
            ("Beranda", f"{BASE}/"),
            (f"Harga di {prov}", f"{BASE}{path}"),
        ])),
        ld_json(ld_itemlist(
            [(label_map[k], f"{rupiah(prices[k])} per {sat_map[k]}")
             for k in utama if k in prices], path)),
        ld_json(ld_faq([(q, a) for q, a, _a in faq])),
    ]
    return page(title, desc, f"{BASE}{path}", jsonld, body, iso)


# ------------------------------- Tol rute ----------------------------------


def parse_tol_routes():
    """Ambil rute tol dari data.json; fallback: parsing halaman tarif-tol."""
    routes = {}  # slug -> {"label":..., "harga_str":..., "id":...}
    data = {}
    try:
        data = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    except Exception:
        data = {}
    tol_block = data.get("tol") or {}
    tol_harga = tol_block.get("harga") or {}

    # label map dari halaman tol (sumber label & harga tampilan)
    page_html = (ROOT / "tarif-tol" / "index.html").read_text(
        encoding="utf-8")
    page_rows = re.findall(
        r'<details class="it" id="([^"]+)"[^>]*>.*?'
        r'<b class="nm">([^<]+)</b>.*?<span class="pr">([^<]+)</span>',
        page_html, re.S)

    label_by_id = {}
    harga_by_id = {}
    for rid, label, harga in page_rows:
        label_by_id[rid] = label.strip()
        harga_by_id[rid] = harga.strip()

    for rid, (slug, _desc) in TOL_INFO.items():
        label = label_by_id.get(rid)
        if not label:
            continue
        routes[slug] = {
            "id": rid,
            "label": label,
            "harga": harga_by_id.get(rid, ""),
            "desc": _desc,
        }
    return routes


def build_tol(rslug, r, iso):
    path = f"/tarif-tol/{rslug}/"
    tgl = long_date(iso)
    label = r["label"]
    harga = r["harga"]

    title = f"Tarif Tol {label} Golongan 1 ({tgl}) | Tarifharga"
    desc = (f"Tarif tol {label} Golongan I {harga} per perjalanan per {tgl}. "
            f"Lengkap dengan pembagian golongan kendaraan dan cara cek "
            f"tarif resmi.")

    gol_rows = "\n".join(
        f'<dt>{g}</dt><dd>{ket}</dd>' for g, ket in GOLONGAN)

    faq = [
        (f"Berapa tarif tol {label} hari ini?",
         f"Tarif {label} untuk Golongan I adalah {harga} per perjalanan "
         f"per {tgl}. Tarif berbeda tergantung gerbang asal-tujuan; "
         f"angka ini adalah tarif total atau ruas populer."),
        ("Berapa tarif untuk truk dan bus?",
         "Golongan II sampai V dikenai tarif lebih tinggi dari Golongan I. "
         "Rinciannya: Golongan II truk dua gandar, III tiga gandar, "
         "IV empat gandar, dan V lima gandar atau lebih. Cek angka pasti "
         "di kalkulator tarif resmi Jasa Marga."),
        ("Apakah tarif tol bisa berubah?",
         "Bisa. Tarif tol ditetapkan pemerintah dan bisa disesuaikan "
         "secara berkala. Halaman ini diperbarui otomatis mengikuti "
         "data terbaru."),
    ]

    links_rute = "".join(
        f'<a href="/tarif-tol/{s}/">{rr["label"]}</a>'
        for s, rr in TOL_ROUTES.items() if s != rslug)

    body = f"""<section>
<p class="crumb"><a href="/">Beranda</a> › <a href="/tarif-tol/">Tarif Tol</a> › {label.split(" (")[0]}</p>
<h1>Tarif Tol {label} <span>Golongan I</span></h1>
<div class="answer"><b>Jawaban singkat:</b> Tarif {label} untuk Golongan I <b>{harga}</b> per perjalanan per {tgl}. {r["desc"]}</div>
<p class="lead">{r["desc"]} Harga di halaman ini diperbarui otomatis mengikuti data terbaru. Untuk tarif pasti per gerbang asal-tujuan, gunakan kalkulator resmi di situs Jasa Marga.</p>
<h2 class="gh" style="margin-top:16px"><i style="--c:#6B5BD6"></i>Per {tgl}</h2>
<p class="gm">Golongan I · per perjalanan</p>
<div class="grp">
<details class="it" id="{rslug}" open>
<summary class="rw"><span class="n"><b class="nm">{label}</b><small>Golongan I</small></span><span class="p num"><span class="pr">{harga}</span></span>
<svg class="chev" aria-hidden="true"><use href="#ic-chev"/></svg></summary>
<div class="dt"><dl><dt>Golongan</dt><dd>I</dd><dt>Satuan</dt><dd>per perjalanan</dd><dt>Berlaku</dt><dd>{tgl}</dd></dl>
<p>{r["desc"]}</p>
<p class="note">Dicek {tgl} · Cek kalkulator resmi jasamarga.com untuk gerbang spesifik</p></div>
</details>
</div>
<div class="txt" style="margin-top:24px">
<h2>Pembagian golongan kendaraan</h2>
<dl style="display:grid;grid-template-columns:auto 1fr;gap:6px 14px;margin:8px 4px;font-size:13.5px;color:var(--steel)">
{gol_rows}
</dl>
</div>
<div class="txt">
<h2>Pertanyaan seputar tarif tol {label.split(" (")[0]}</h2>
{chr(10).join(f'<details class="q"><summary>{q}</summary><p>{a}</p></details>' for q, a in faq)}
</div>
<div class="hub">
<h3>Rute tol lain</h3>
<div class="links">{links_rute}<a href="/tarif-tol/">Semua tarif tol</a></div>
<p class="legal">Tarifharga.com adalah situs informasi independen. Tarif dapat berubah sewaktu-waktu. Selalu cek kanal resmi sebelum bertransaksi.</p>
</div>
</section>"""

    jsonld = [
        ld_json(ld_webpage(
            path, f"Tarif Tol {label} Golongan 1", desc, iso,
            about=["Tarif tol", "Golongan kendaraan"])),
        ld_json(ld_breadcrumb([
            ("Beranda", f"{BASE}/"),
            ("Tarif Tol", f"{BASE}/tarif-tol/"),
            (label.split(" (")[0], f"{BASE}{path}"),
        ])),
        ld_json(ld_itemlist([(label, f"{harga} Golongan I")], path)),
        ld_json(ld_faq(faq)),
    ]
    return page(title, desc, f"{BASE}{path}", jsonld, body, iso)


# ------------------------------- Sitemap -----------------------------------


def update_sitemap(new_entries: dict, root: Path):
    """Tambah URL baru ke sitemap.xml tanpa mengubah entri lama."""
    sm = root / "sitemap.xml"
    if not sm.exists():
        print("[LEWATI] sitemap.xml tidak ada")
        return
    text = sm.read_text(encoding="utf-8")
    entries = re.findall(r"<url>.*?</url>", text, re.S)
    existing = set()
    for e in entries:
        m = re.search(r"<loc>([^<]+)</loc>", e)
        if m:
            existing.add(m.group(1).strip())
    tambah = []
    for url, (iso, prio, freq) in sorted(new_entries.items()):
        if url in existing:
            continue
        tambah.append(
            "  <url>\n"
            f"    <loc>{url}</loc>\n"
            f"    <lastmod>{iso}</lastmod>\n"
            f"    <changefreq>{freq}</changefreq>\n"
            f"    <priority>{prio}</priority>\n"
            "  </url>")
    if tambah:
        text = text.replace("</urlset>", "\n".join(tambah) + "\n</urlset>")
        sm.write_text(text, encoding="utf-8")
    print(f"[sitemap] {len(existing)} URL lama, {len(tambah)} URL baru "
          f"ditambahkan")


# -------------------------------- Main -------------------------------------

CSS = ""
PROVINSI: list[str] = []


def main() -> None:
    global CSS, PROVINSI

    # --hub-only: hanya regenerasi halaman hub /harga/<prov>/ (+ sitemap).
    # Mode ini untuk CI: halaman sembako/BBM/LPG/tol dimiliki
    # generate_wilayah.py, jadi jangan ditimpa template lain.
    hub_only = "--hub-only" in sys.argv

    CSS = load_css()

    # --- data ---
    data = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    harga_nasional = data.get("harga") or {}
    nass = (data.get("sembako") or {}).get("harga") or {}

    wil_file = ROOT / "data-wilayah.json"
    if not wil_file.exists():
        print("[GAGAL] data-wilayah.json belum ada — jalankan "
              "fetch_sembako_wilayah.py dulu.")
        return
    wil = json.loads(wil_file.read_text(encoding="utf-8"))
    iso = wil.get("tanggal") or data.get("tanggal") or "2026-12-17"
    provinsi_data = wil.get("provinsi") or {}
    if not provinsi_data:
        print("[GAGAL] data-wilayah.json kosong.")
        return
    PROVINSI = sorted(provinsi_data.keys())

    # tanggal tol
    iso_tol = (data.get("tanggal_tol")
               or data.get("tanggal") or iso)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(iso_tol)):
        iso_tol = iso

    TOL_ROUTES.update(parse_tol_routes())

    sitemap_new: dict = {}
    count = {"sembako": 0, "hub": 0, "tol": 0}

    # --- halaman sembako per provinsi + hub ---
    for prov in PROVINSI:
        prices = provinsi_data[prov]
        slug = slugify(prov)

        if not hub_only:
            d = ROOT / "harga-sembako" / slug
            d.mkdir(parents=True, exist_ok=True)
            (d / "index.html").write_text(
                build_sembako_prov(prov, prices, nass, iso), encoding="utf-8")
            sitemap_new[f"{BASE}/harga-sembako/{slug}/"] = (iso, "0.8", "daily")
            count["sembako"] += 1

        h = ROOT / "harga" / slug
        h.mkdir(parents=True, exist_ok=True)
        (h / "index.html").write_text(
            build_hub(prov, prices, nass, iso, harga_nasional, TOL_ROUTES),
            encoding="utf-8")
        sitemap_new[f"{BASE}/harga/{slug}/"] = (iso, "0.7", "daily")
        count["hub"] += 1

    # --- halaman tol per rute ---
    if not hub_only:
        for rslug, r in TOL_ROUTES.items():
            if not r["harga"]:
                continue
            d = ROOT / "tarif-tol" / rslug
            d.mkdir(parents=True, exist_ok=True)
            (d / "index.html").write_text(
                build_tol(rslug, r, iso_tol), encoding="utf-8")
            sitemap_new[f"{BASE}/tarif-tol/{rslug}/"] = (iso_tol, "0.8", "weekly")
            count["tol"] += 1

    # --- sitemap ---
    update_sitemap(sitemap_new, ROOT)

    mode = " (hub-only)" if hub_only else ""
    print(f"\n[SELESAI{mode}] {count['sembako']} halaman sembako provinsi, "
          f"{count['hub']} hub provinsi, {count['tol']} halaman tol rute.")


if __name__ == "__main__":
    main()


