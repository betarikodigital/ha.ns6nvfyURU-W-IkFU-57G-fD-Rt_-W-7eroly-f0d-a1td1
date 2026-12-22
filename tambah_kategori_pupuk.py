#!/usr/bin/env python3
"""tambah_kategori_pupuk.py — integrasi kategori "Harga Pupuk" ke tarifharga.com.

MASALAH
=======
Halaman baru /harga-pupuk/ (plus fetch_pupuk.py + data_pupuk.json) sudah ada,
tapi belum terhubung dengan situs: belum ada blok di daftar utama beranda,
belum ada di "Jelajahi kategori", llms.txt, sitemap.xml, dan workflow.

YANG DILAKUKAN SKRIP INI (sekali jalan, hasilnya permanen, idempotent):
1. Sisipkan blok <details class="gw" id="pupuk"> ke index.html
   (setelah blok Ikan, sebelum blok Tarif tol) — 6 kartu harga pupuk.
2. Perbarui kamus JS tfPv() di index.html: satuan judul (U) + contoh harga (H).
3. Tambahkan tautan "Harga Pupuk" di bagian "Jelajahi kategori" beranda.
4. Daftarkan halaman di llms.txt (untuk mesin jawaban/AI — GEO).
5. Tambahkan URL https://tarifharga.com/harga-pupuk/ ke sitemap.xml
   (changefreq daily — halaman dicek otomatis 2x sehari).
6. Tambahkan "harga-pupuk" ke SKIP update.py supaya halaman tidak ikut
   chain-replace harga (fetch_pupuk.py yang mengelolanya sendiri,
   termasuk sapuan tanggal "Dicek").

Jalankan dari root repo:  python tambah_kategori_pupuk.py
"""

import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IDX = ROOT / "index.html"
LLMS = ROOT / "llms.txt"
SITEMAP = ROOT / "sitemap.xml"
UPDATE_PY = ROOT / "update.py"
TGL = f"{date.today():%d} {['','Januari','Februari','Maret','April','Mei','Juni','Juli','Agustus','September','Oktober','November','Desember'][date.today().month]} {date.today().year}"
TGL_ISO = date.today().strftime("%Y-%m-%d")

# ---------------------------------------------------------------------------
# Pembuat markup (meniru persis struktur blok & item beranda yang ada)
# ---------------------------------------------------------------------------

def item(iid, cat, sat, kw, nm, small, price, desc, note, dspan="", mid=""):
    ds = f'<span class="d">{dspan}</span>' if dspan else ""
    return (
        f'<details class="it" id="{iid}" data-cat="{cat}" data-sat="{sat}" data-kw="{kw}">'
        f'<summary class="rw"><span class="n"><b class="nm">{nm}</b><small>{small}</small></span>'
        f'<span class="p num"><span class="pr">{price}</span>{ds}</span>'
        f'<svg class="chev" aria-hidden="true"><use href="#ic-chev"/></svg></summary>'
        f'<div class="dt"><p>{desc}</p>{mid}<p class="note">{note}</p></div></details>'
    )


def block(gid, color, icon, title, h3, gm, items):
    return (
        f'<details class="gw" id="{gid}" data-g="{gid}" style="--c:{color}">'
        f'<summary class="gs"><i class="ico" style="--ic:var(--c)"><svg aria-hidden="true">'
        f'<use href="#{icon}"/></svg></i>'
        f'<span class="gt"><span class="gtt">{title}</span><span class="pv"></span></span>'
        f'<span class="pp"></span></summary>'
        f'<h3 class="gh vh"><i></i>{h3}</h3>'
        f'<p class="gm">{gm}</p>'
        f'<div class="grp">{"".join(items)}</div></details>'
    )


def link_more(href):
    return (f'<a class="more" href="{href}">Lihat selengkapnya'
            f'<svg aria-hidden="true"><use href="#ic-chev"/></svg></a>')


NOTE_HET = ("HET resmi Kepmentan 1117/Kpts./SR.310/M/10/2025 (efektif 22 Oktober 2025) "
            "&middot; berlaku nasional di kios resmi ber-RDKK.")
NOTE_PASAR = f"Sumber: kios &amp; marketplace (Tokopedia/Shopee/Lazada/Blibli) &middot; Dicek {TGL}"

PUPUK_ITEMS = [
    item("pp-urea-subsidi-beranda", "pupuk", "per kg", "harga pupuk urea subsidi 50 kg urea",
         "Pupuk Urea subsidi", "HET nasional &middot; N 46% &middot; sak 50 kg",
         "Rp1.800",
         "Turun dari Rp2.250/kg lewat Kepmentan 1117/2025; setara Rp90.000 per sak 50 kg. "
         "Paling dicari petani padi dan jagung (alokasi 2026: 4,42 juta ton).",
         NOTE_HET + f" &middot; Dicek {TGL}", dspan="/kg"),
    item("pp-npk-subsidi-beranda", "pupuk", "per kg", "harga pupuk npk phonska subsidi",
         "Pupuk NPK (Phonska) subsidi", "HET nasional &middot; 15-15-15 &middot; sak 50 kg",
         "Rp1.840",
         "HET turun dari Rp2.300/kg; setara Rp92.000 per sak 50 kg. Pupuk majemuk utama "
         "untuk padi-jagung (alokasi 2026: 4,47 juta ton).",
         NOTE_HET + f" &middot; Dicek {TGL}", dspan="/kg"),
    item("pp-organik-subsidi-beranda", "pupuk", "per kg", "harga pupuk organik petroganik",
         "Pupuk organik subsidi", "Petroganik &amp; sejenis &middot; karung 50 kg",
         "Rp640",
         "HET organik turun dari Rp800/kg; setara Rp32.000 per karung 50 kg. Untuk "
         "perbaikan tanah bersama pupuk kimia.",
         NOTE_HET + f" &middot; Dicek {TGL}", dspan="/kg"),
    item("pp-dolomit-50-beranda", "pupuk", "per sak 50 kg", "harga kapur dolomit 50 kg dolomit",
         "Kapur dolomit 50 kg", "Penetral pH tanah &middot; kemasan pabrik",
         "Rp44.000–135.000",
         "Kisaran karungan 50 kg di kios dan marketplace; repack 1 kg Rp3.500-9.899. "
         "Wajib untuk lahan masam setelah panen.",
         NOTE_PASAR),
    item("pp-mutiara-16-50-beranda", "pupuk", "per sak 50 kg", "harga pupuk npk mutiara 16 16 16 50 kg",
         "NPK Mutiara 16-16-16 (50 kg)", "Meroke &middot; kemasan pabrik",
         "Rp1,04–1,57 juta",
         "Naik signifikan mengikuti harga NPK dunia (setahun lalu masih Rp700-900 ribu). "
         "Alternatif murah: Phonska non-subsidi repack atau kuota subsidi.",
         NOTE_PASAR),
    item("pp-kcl-mahkota-50-beranda", "pupuk", "per sak 50 kg", "harga pupuk kcl mahkota 50 kg kcl",
         "KCL Mahkota 50 kg", "Kalium klorida &middot; sawit, kopi, buah",
         "Rp485.000–900.000",
         "Kisaran marketplace; kios umumnya Rp550-650 ribu. Sumber kalium utama untuk "
         "tanaman kebun.",
         NOTE_PASAR),
]

BLOK_PUPUK = block(
    "pupuk", "#16A34A", "ic-tag", "Pupuk",
    "Harga Pupuk Hari Ini (Subsidi &amp; Non-Subsidi)",
    "Sumber: <b>HET resmi Kepmentan 1117/2025</b> untuk pupuk subsidi + kios &amp; "
    "marketplace untuk non-subsidi. 37 harga lengkap (urea, NPK, KCL, dolomit, SP-36, "
    "EM4, pillow sawit, harga dunia World Bank) ada di halaman harga pupuk. "
    + link_more("/harga-pupuk/"),
    PUPUK_ITEMS,
)

# Kamus JS tfPv(): satuan judul (U) + contoh harga (H)
U_OLD = 'shopee:"produk"}'
U_NEW = 'shopee:"produk",pupuk:"harga"}'
H_OLD = 'shopee:[["Jas hujan setelan","p44203101679"],["Payung lipat UV","p41759609032"]]}'
H_NEW = (H_OLD[:-1] + ',pupuk:[["Urea subsidi","pp-urea-subsidi-beranda"],'
         '["Mutiara 50 kg","pp-mutiara-16-50-beranda"]]}')

HUB_LINK = '<a href="/harga-pupuk/">Harga Pupuk</a>'

LLMS_TAMBAHAN = (
    "- [Harga Pupuk](https://tarifharga.com/harga-pupuk/): Harga pupuk subsidi resmi "
    "(HET Kepmentan 1117/2025: urea Rp1.800/kg, NPK Rp1.840/kg, organik Rp640/kg) plus "
    "harga non-subsidi (Mutiara 16-16-16, Phonska Plus, KCL Mahkota, dolomit, SP-36, "
    "EM4, Eco Farming, pupuk sawit pillow slow release) dan benchmark harga pupuk dunia "
    "World Bank (urea, KCL, DAP, TSP, rock phosphate) per Maret 2026.\n"
)

SITEMAP_TAMBAHAN = (
    f"  <url>\n"
    f"    <loc>https://tarifharga.com/harga-pupuk/</loc>\n"
    f"    <lastmod>{TGL_ISO}</lastmod>\n"
    f"    <changefreq>daily</changefreq>\n"
    f"    <priority>0.9</priority>\n"
    f"  </url>\n"
)

SKIP_LAMA = 'SKIP = {"harga-kartu-pokemon"}'
SKIP_BARU = 'SKIP = {"harga-kartu-pokemon", "harga-pupuk"}'


def main() -> None:
    changed = []

    # --- 1) Blok Pupuk -> setelah Ikan (sebelum blok Tarif tol) ---
    text = IDX.read_text(encoding="utf-8")
    if '<details class="gw" id="pupuk"' in text:
        print("[LEWATI] blok Pupuk sudah ada di beranda")
    else:
        anchor = '<details class="gw" id="tol"'
        if anchor not in text:
            raise SystemExit("[GAGAL] anchor blok Tarif tol tidak ditemukan di index.html")
        text = text.replace(anchor, BLOK_PUPUK + anchor, 1)
        IDX.write_text(text, encoding="utf-8")
        changed.append("blok beranda")
        print("[OK] beranda: blok Pupuk ditambah setelah Ikan")

    # --- 2) Kamus JS tfPv(): satuan (U) ---
    text = IDX.read_text(encoding="utf-8")
    if 'pupuk:"harga"' in text:
        print("[LEWATI] kamus satuan JS sudah berisi pupuk")
    elif U_OLD in text:
        text = text.replace(U_OLD, U_NEW, 1)
        IDX.write_text(text, encoding="utf-8")
        changed.append("kamus U")
        print("[OK] JS: satuan judul blok Pupuk")
    else:
        print("[GAGAL] kamus satuan U tidak ditemukan — judul blok tanpa satuan")

    # --- 3) Kamus JS tfPv(): contoh harga (H) ---
    text = IDX.read_text(encoding="utf-8")
    if 'pupuk:[["Urea subsidi"' in text:
        print("[LEWATI] kamus contoh harga JS sudah berisi pupuk")
    elif H_OLD in text:
        text = text.replace(H_OLD, H_NEW, 1)
        IDX.write_text(text, encoding="utf-8")
        changed.append("kamus H")
        print("[OK] JS: contoh harga judul blok Pupuk")
    else:
        print("[GAGAL] kamus contoh harga H tidak ditemukan — judul blok tanpa contoh")

    # --- 4) Tautan "Jelajahi kategori" ---
    text = IDX.read_text(encoding="utf-8")
    if f'<a href="/harga-pupuk/">Harga Pupuk</a>' in text:
        print("[LEWATI] tautan Jelajahi kategori sudah ada")
    else:
        anchor = '<a href="/harga-ikan/">Harga Ikan</a>'
        if anchor not in text:
            print("[GAGAL] anchor tautan Ikan tidak ditemukan — tambahkan manual")
        else:
            text = text.replace(anchor, anchor + HUB_LINK, 1)
            IDX.write_text(text, encoding="utf-8")
            changed.append("tautan kategori")
            print("[OK] beranda: tautan Harga Pupuk di Jelajahi kategori")

    # --- 5) llms.txt ---
    if LLMS.exists():
        llm = LLMS.read_text(encoding="utf-8")
        if "/harga-pupuk/" in llm:
            print("[LEWATI] llms.txt sudah punya harga pupuk")
        else:
            anchor = "- [Promo Minimarket]"
            if anchor in llm:
                llm = llm.replace(anchor, LLMS_TAMBAHAN + anchor, 1)
            else:
                llm = llm.rstrip("\n") + "\n\n## Halaman harga (baru)\n\n" + LLMS_TAMBAHAN
            LLMS.write_text(llm, encoding="utf-8")
            changed.append("llms.txt")
            print("[OK] llms.txt: harga pupuk didaftarkan")

    # --- 6) sitemap.xml ---
    if SITEMAP.exists():
        sm = SITEMAP.read_text(encoding="utf-8")
        if "/harga-pupuk/" in sm:
            print("[LEWATI] sitemap.xml sudah berisi harga pupuk")
        else:
            anchor = "https://tarifharga.com/harga-buah/"
            pos = sm.find(anchor)
            if pos == -1:
                # fallback: sisip sebelum penutup urlset
                pos = sm.rfind("</urlset>")
                sm = sm[:pos] + SITEMAP_TAMBAHAN + sm[pos:]
            else:
                pos = sm.rfind("  <url>", 0, pos)
                sm = sm[:pos] + SITEMAP_TAMBAHAN + sm[pos:]
            SITEMAP.write_text(sm, encoding="utf-8")
            changed.append("sitemap.xml")
            print("[OK] sitemap.xml: /harga-pupuk/ ditambahkan (daily, 0.9)")

    # --- 7) update.py -> SKIP ---
    if UPDATE_PY.exists():
        up = UPDATE_PY.read_text(encoding="utf-8")
        if '"harga-pupuk"' in up:
            print("[LEWATI] update.py SKIP sudah berisi harga-pupuk")
        elif SKIP_LAMA in up:
            up = up.replace(SKIP_LAMA, SKIP_BARU, 1)
            UPDATE_PY.write_text(up, encoding="utf-8")
            changed.append("update.py SKIP")
            print("[OK] update.py: harga-pupuk masuk SKIP (dikelola fetch_pupuk.py)")
        else:
            print("[GAGAL] SKIP update.py tidak ditemukan — edit manual: "
                  'SKIP = {"harga-kartu-pokemon", "harga-pupuk"}')

    # --- Verifikasi cepat ---
    text = IDX.read_text(encoding="utf-8") if IDX.exists() else ""
    n_gw = text.count('<details class="gw"')
    n_open = text.count("<details")
    n_close = text.count("</details>")
    print(f"\n[CEK] blok kategori beranda: {n_gw} | <details>: {n_open} vs </details>: {n_close}")
    print(f"[CEK] blok pupuk: {'ADA' if '<details class=\"gw\" id=\"pupuk\"' in text else 'TIDAK ADA'}")
    print(f"\nSelesai. Perubahan: {', '.join(changed) if changed else 'tidak ada'}.")
    print("Commit + push hasilnya; fetch_pupuk.py berikutnya akan menjaga halamannya.")


if __name__ == "__main__":
    main()
