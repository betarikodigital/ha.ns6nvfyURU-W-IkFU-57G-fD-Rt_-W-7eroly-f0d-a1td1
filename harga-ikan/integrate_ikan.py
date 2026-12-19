#!/usr/bin/env python3
"""
integrate_ikan.py — integrasi idempoten halaman /harga-ikan/ ke situs:
1. sitemap.xml : tambah/hapus URL harga-ikan (jika belum ada).
2. index.html  : tambah link "Harga Ikan" ke daftar kategori + blok kartu
                 ringkas di beranda (pola blok #pangan).
3. harga-sembako/index.html : link silang "Kategori lain".

Aman dijalankan berulang (idempotent). Jalankan dari root repo
setelah fetch_ikan.py. Tidak menyentuh halaman lain.
"""

from __future__ import annotations

import json
import re
from html import escape
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parent
SITE = "https://tarifharga.com"
PAGE_URL = f"{SITE}/harga-ikan/"

MONTHS = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
          "Agustus", "September", "Oktober", "November", "Desember"]
TODAY_ISO = datetime.now().strftime("%Y-%m-%d")


def rupiah(n) -> str:
    return "Rp" + f"{int(round(float(n))):,}".replace(",", ".")


def fmt_tanggal(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        y, m, d = (int(x) for x in iso.split("-"))
        return f"{d} {MONTHS[m - 1]} {y}"
    except Exception:
        return iso


# ----------------------------- sitemap -----------------------------
def patch_sitemap() -> None:
    sm = ROOT / "sitemap.xml"
    if not sm.exists():
        print("[sitemap] tidak ada — lewati")
        return
    text = sm.read_text(encoding="utf-8")
    if f"<loc>{PAGE_URL}</loc>" in text:
        # perbarui lastmod saja
        text = re.sub(
            r"(<loc>" + re.escape(PAGE_URL) + r"</loc>\s*<lastmod>)[^<]*(</lastmod>)",
            r"\g<1>" + TODAY_ISO + r"\g<2>", text)
        sm.write_text(text, encoding="utf-8")
        print("[sitemap] sudah ada, lastmod diperbarui")
        return
    entry = (
        f"  <url>\n    <loc>{PAGE_URL}</loc>\n"
        f"    <lastmod>{TODAY_ISO}</lastmod>\n"
        f"    <changefreq>daily</changefreq>\n"
        f"    <priority>0.9</priority>\n  </url>\n"
    )
    # sisip setelah url pertama (beranda) agar rapi
    m = re.search(r"(  <url>.*?</url>\n)", text, re.S)
    if m:
        text = text[:m.end()] + entry + text[m.end():]
    else:
        text = text.replace("</urlset>", entry + "</urlset>")
    sm.write_text(text, encoding="utf-8")
    print("[sitemap] URL harga-ikan ditambahkan")


# ----------------------------- beranda -----------------------------
def beranda_block(ikan: dict) -> str:
    """Blok kartu ringkas 5 komoditas untuk beranda (pola blok #pangan)."""
    nas = ikan.get("nasional") or {}
    order = ["kembung", "bandeng", "tongkol", "teri", "udang_basah"]
    t_disp = fmt_tanggal(ikan.get("tanggal"))
    dicek = fmt_tanggal(ikan.get("diperbarui") or TODAY_ISO)
    cards = []
    for key in order:
        k = nas.get(key)
        if not k:
            continue
        label = escape(k["label"])
        cards.append(
            f'<details class="it" id="ik-{key}" data-cat="ikan" '
            f'data-sat="per kg (rata-rata nasional)" '
            f'data-kw="ikan laut lele nila gurame bandeng kembung tongkol teri udang">'
            f'<summary class="rw"><span class="n"><b class="nm">{label}</b></span>'
            f'<span class="p num"><span class="pr">{rupiah(k["harga"])}</span></span>'
            f'<svg class="chev" aria-hidden="true"><use href="#ic-chev"/></svg></summary>'
            f'<div class="dt"><p>Harga {label.lower()} rata-rata nasional '
            f'(tingkat konsumen, SP2KP Kemendag).</p>'
            f'<p class="note">Dicek {dicek} · Sumber: SP2KP Kemendag</p></div></details>')
    if not cards:
        return ""
    return (
        f'<div class="gw" id="ikan" data-g="ikan" style="--c:#0FA3A3">'
        f'<h3 class="gh"><i></i>Harga Ikan Hari Ini (Konsumen)</h3>'
        f'<p class="gm">Sumber: <b>SP2KP Kemendag</b> · per kg, rata-rata nasional. '
        f'Harga per provinsi (38 provinsi) dan harga pelabuhan PIPP KKP ada di '
        f'halaman ikan. <a class="more" href="/harga-ikan/">Lihat selengkapnya'
        f'<svg aria-hidden="true"><use href="#ic-chev"/></svg></a></p>'
        f'<div class="grp">{"".join(cards)}</div></div>'
    )


def patch_beranda() -> None:
    idx = ROOT / "index.html"
    if not idx.exists():
        print("[beranda] index.html tidak ada — lewati")
        return
    text = idx.read_text(encoding="utf-8")
    data = {}
    dj = ROOT / "data.json"
    if dj.exists():
        data = json.loads(dj.read_text(encoding="utf-8"))
    ikan = data.get("ikan") or {}
    block = beranda_block(ikan)
    changed = False

    # 1. blok kartu: sisip sebelum blok #tol (atau #iphone) — setelah #pangan
    marker = '<div class="gw" id="tol"'
    new_block = block + "\n"
    if block:
        if 'id="ikan"' in text:
            # ganti blok lama (regenerasi)
            text = re.sub(
                r'<div class="gw" id="ikan".*?</div></div>',
                lambda m: block, text, count=1, flags=re.S)
            changed = True
        elif marker in text:
            text = text.replace(marker, new_block + marker, 1)
            changed = True
        else:
            print("[beranda] marker #tol tidak ditemukan — blok kartu dilewati")

    # 2. link kategori "Harga Ikan"
    cat_marker = '<a href="/harga-sembako/">Harga Sembako</a>'
    cat_link = '<a href="/harga-ikan/">Harga Ikan</a>'
    if cat_link not in text and cat_marker in text:
        text = text.replace(cat_marker, cat_marker + cat_link, 1)
        changed = True

    if changed:
        idx.write_text(text, encoding="utf-8")
        print("[beranda] blok ikan + link kategori ditambahkan")
    else:
        print("[beranda] tidak ada perubahan")


# ------------------- link silang halaman sembako -------------------
def patch_sembako() -> None:
    sm = ROOT / "harga-sembako" / "index.html"
    if not sm.exists():
        print("[sembako] halaman tidak ada — lewati")
        return
    text = sm.read_text(encoding="utf-8")
    link = '<a href="/harga-ikan/">Harga Ikan</a>'
    marker = '<a href="/harga-bbm/">Harga BBM</a>'
    if link in text:
        print("[sembako] link sudah ada")
        return
    if marker in text:
        text = text.replace(marker, link + marker, 1)
        sm.write_text(text, encoding="utf-8")
        print("[sembako] link harga-ikan ditambahkan")
    else:
        print("[sembako] marker tidak ditemukan — lewati")


def main() -> None:
    patch_sitemap()
    patch_beranda()
    patch_sembako()


if __name__ == "__main__":
    main()
