#!/usr/bin/env python3
"""Hubungkan kategori baru ke beranda + sitemap.

MASALAH
=======
Halaman kategori baru (/harga-buah/, /harga-ikan/, /paket-internet/,
/produk-terlaris-shopee/) sudah ada di repo, tapi:
1. Tidak ada link-nya di "Jelajahi kategori" pada index.html — update.py
   hanya chain-replace angka harga/tanggal yang sudah ada, tidak pernah
   menambah elemen baru, jadi kategori baru tidak akan pernah muncul
   sendiri di halaman utama.
2. Tidak ada URL-nya di sitemap.xml — patch_sitemap() di update.py hanya
   mengubah <lastmod> URL yang sudah terdaftar; update_sitemap() di
   generate_wilayah.py hanya dipanggil untuk halaman wilayah
   (sembako/bbm/lpg/tol per provinsi). /kurs-rupiah/ dan
   /harga-kartu-pokemon/ juga belum terdaftar.

SKRIP INI
=========
1. Menambahkan link kategori yang belum ada ke div "Jelajahi kategori"
   di index.html (sisip setelah link anchor yang ditentukan).
2. Menambahkan entri <url> kategori yang belum terdaftar ke sitemap.xml.

Idempotent: aman dijalankan berulang — link/URL yang sudah ada dilewati.
Setelah URL masuk sitemap, lastmod-nya otomatis dijaga tetap segar oleh
patch_sitemap() di update.py pada setiap run.

Jalankan dari root repo: python fix_kategori_baru.py
"""

from datetime import date
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
BASE = "https://tarifharga.com"
TODAY = date.today().isoformat()

# (href, label, href_anchor) — link disisip tepat setelah anchor </a>.
# Hanya dipakai bila href belum ada di index.html DAN foldernya ada.
NEW_LINKS = [
    ("/harga-buah/", "Harga Buah", "/harga-sembako/"),
    ("/harga-ikan/", "Harga Ikan", "/harga-buah/"),
    ("/paket-internet/", "Paket Internet", "/biaya-kuliah/"),
    ("/produk-terlaris-shopee/", "Produk Terlaris Shopee", "/paket-internet/"),
]

# Kategori yang harus terdaftar di sitemap: 4 kategori orphan di atas
# + 2 yang sudah di-link dari beranda tapi belum masuk sitemap.
# (folder, prioritas) — changefreq mengikuti gaya kategori lain: daily.
SITEMAP_NEW = [
    ("harga-buah", "0.8"),
    ("harga-ikan", "0.8"),
    ("paket-internet", "0.8"),
    ("produk-terlaris-shopee", "0.7"),
    ("kurs-rupiah", "0.9"),
    ("harga-kartu-pokemon", "0.8"),
]


def fix_homepage_links() -> None:
    idx = ROOT / "index.html"
    text = idx.read_text(encoding="utf-8")
    changed = False
    for href, label, anchor_href in NEW_LINKS:
        if f'href="{href}"' in text:
            print(f"[LEWATI] beranda sudah punya link {href}")
            continue
        folder = ROOT / href.strip("/")
        if not (folder / "index.html").exists():
            print(f"[LEWATI] folder {href} tidak ditemukan — link tidak ditambah")
            continue
        anchor = f'<a href="{anchor_href}">'
        pos = text.find(anchor)
        if pos == -1:
            print(f"[GAGAL] anchor {anchor_href!r} tidak ada di index.html — {href} dilewati")
            continue
        end = text.index("</a>", pos) + len("</a>")
        link = f'<a href="{href}">{label}</a>'
        text = text[:end] + link + text[end:]
        changed = True
        print(f"[OK] beranda: tambah link {label} ({href}) setelah {anchor_href}")
    if changed:
        idx.write_text(text, encoding="utf-8")


def fix_sitemap() -> None:
    smp = ROOT / "sitemap.xml"
    text = smp.read_text(encoding="utf-8")
    changed = False
    for folder, prio in SITEMAP_NEW:
        loc = f"{BASE}/{folder}/"
        if loc in text:
            print(f"[LEWATI] sitemap sudah punya {loc}")
            continue
        if not (ROOT / folder / "index.html").exists():
            print(f"[LEWATI] folder /{folder}/ tidak ditemukan — URL tidak ditambah")
            continue
        block = (
            f"  <url>\n"
            f"    <loc>{loc}</loc>\n"
            f"    <lastmod>{TODAY}</lastmod>\n"
            f"    <changefreq>daily</changefreq>\n"
            f"    <priority>{prio}</priority>\n"
            f"  </url>\n"
        )
        text = text.replace("</urlset>", block + "</urlset>")
        changed = True
        print(f"[OK] sitemap: tambah {loc}")
    if changed:
        smp.write_text(text, encoding="utf-8")
        # pastikan XML tetap valid sebelum disimpan — parse dari string akhir
        ET.fromstring(text)
        print("[OK] sitemap.xml masih well-formed")


def main() -> None:
    fix_homepage_links()
    print()
    fix_sitemap()
    print("\nSelesai. Commit + push hasilnya; update.py berikutnya akan "
          "menjaga lastmod URL baru tetap segar.")


if __name__ == "__main__":
    main()
