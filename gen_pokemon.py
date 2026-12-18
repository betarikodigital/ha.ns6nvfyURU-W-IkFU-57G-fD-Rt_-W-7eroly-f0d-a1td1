#!/usr/bin/env python3
"""
gen_pokemon.py — Generate halaman harga kartu Pokemon untuk Tarifharga.

8 halaman (1 hub + 7 sub) yang menargetkan cluster kata kunci:
  harga kartu pokemon, harga 1 pack, harga di indomaret, charizard,
  pikachu, termahal, cara cek harga, beli & jual.

Optimasi:
  - SEO: title/desc/canonical/OG/Twitter lengkap, JSON-LD
    (WebPage, BreadcrumbList, ItemList, FAQPage), internal link menyilang.
  - AEO: kotak "Jawaban singkat" di atas + FAQ terstruktur.
  - GEO: llms.txt dirender terpisah; data harga bersumber nyata dan
    diberi catatan tanggal + sumber supaya enak dikutip mesin jawaban.

Data harga = hasil riset pasar Desember 2026 (ritel resmi, TCGplayer,
PriceCharting, Tokopedia/Blibli, lelang Goldin & Heritage).
Harga kartu koleksi bergerak cepat — semua angka adalah KISARAN.

Pemakaian:
    python3 gen_pokemon.py           # tulis halaman + update sitemap
    python3 gen_pokemon.py --check   # hanya laporan
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from generate_wilayah import (
    SITE, TODAY, build_page, breadcrumb, faq_page, item_list,
    detail_row, rp, long_date, short_date, update_sitemap, write_page,
)

ROOT = Path(__file__).resolve().parent
BASE = "/harga-kartu-pokemon"

# Kurs referensi per Desember 2026 (data kurs situs sendiri)
KURS = 18_456

# Tanggal riset harga (bukan tanggal eksekusi!). Rerun script ini tidak akan
# menggeser tanggal — naikkan tanggal ini hanya saat data riset diperbarui.
RESEARCH_DATE = "2026-12-18"


def idr(usd: float) -> str:
    """Konversi USD -> rupiah, bulatkan 3 digit signifikan yang enak dibaca."""
    v = usd * KURS
    if v >= 1_000_000_000:
        return f"≈Rp{v/1_000_000_000:.1f} miliar".replace(".", ",")
    if v >= 1_000_000:
        return f"≈Rp{v/1_000_000:.1f} juta".replace(".", ",")
    if v >= 1_000:
        return f"≈Rp{round(v/1000)} ribu"
    return f"≈Rp{round(v)}"


DLONG = long_date(RESEARCH_DATE)
DSHORT = short_date(RESEARCH_DATE)

# ------------------------- blok HTML -------------------------


def answer(text: str) -> str:
    return f'  <div class="answer">\n    <b>Jawaban singkat:</b> {text}\n  </div>'


def lead(text: str) -> str:
    return f'  <p class="lead">{text}</p>'


def sec(title: str, sub: str) -> str:
    return (f'  <h2 class="gh" style="margin-top:16px"><i style="--c:#FF4D2E"></i>'
            f'{title}</h2>\n  <p class="gm">{sub}</p>')


def grp(rows: list[str]) -> str:
    return '  <div class="grp">\n' + "\n".join(rows) + '\n  </div>'


def card(anchor, name, sub, price, dl_rows, desc, note, open_row=False):
    return detail_row(anchor, name, sub, price, dl_rows, desc, note, open_row)


def txt(title: str, *paras: str) -> str:
    body = "\n".join(f"    <p>{p}</p>" for p in paras)
    return f'  <div class="txt">\n    <h2>{title}</h2>\n{body}\n  </div>'


def faq_block(faq: list[tuple[str, str]]) -> str:
    rows = "\n".join(
        f'    <details class="q">\n      <summary>{q}</summary>\n      <p>{a}</p>\n    </details>'
        for q, a in faq)
    return f'  <div class="txt">\n    <h2>Pertanyaan yang sering dicari</h2>\n{rows}\n  </div>'


# --------------------- navigasi antar halaman ---------------------

PK_PAGES = [
    ("", "Harga Kartu Pokemon"),
    ("pack", "Harga Pack & Box"),
    ("di-indomaret", "Harga di Indomaret"),
    ("charizard", "Harga Kartu Charizard"),
    ("pikachu", "Harga Kartu Pikachu"),
    ("termahal", "Kartu Termahal"),
    ("cek-harga", "Cara Cek Harga"),
    ("beli-jual", "Beli &amp; Jual"),
]


def pokemon_links(current: str = "") -> str:
    items = []
    for slug, label in PK_PAGES:
        url = f"{BASE}/{slug}/" if slug else f"{BASE}/"
        if slug == current:
            continue
        items.append(f'      <a href="{url}">{label}</a>')
    items += [
        '      <a href="/harga-iphone-second/">Harga iPhone Bekas</a>',
        '      <a href="/harga-emas/">Harga Emas</a>',
        '      <a href="/kurs-dolar/">Kurs Dolar</a>',
    ]
    return ('  <div class="hub">\n    <h3>Halaman kartu Pokemon lain</h3>\n'
            '    <div class="links">\n' + "\n".join(items) +
            '\n    </div>\n  </div>')


KATEGORI = ('  <div class="hub">\n    <h3>Kategori lain</h3>\n    <div class="links">\n'
            '      <a href="/">Beranda</a>\n      <a href="/harga-bbm/">Harga BBM</a>\n'
            '      <a href="/harga-emas/">Harga Emas</a>\n      <a href="/harga-lpg/">Harga LPG</a>\n'
            '      <a href="/kurs-dolar/">Kurs Dolar</a>\n      <a href="/tarif-listrik/">Tarif Listrik</a>\n'
            '      <a href="/tarif-tol/">Tarif Tol</a>\n    </div>\n'
            '    <p class="legal">Tarifharga.com adalah situs informasi independen. '
            'Harga kartu koleksi berubah mengikuti pasar — selalu verifikasi ke '
            'marketplace sebelum transaksi.</p>\n  </div>')


def crumbs(current: str = ""):
    if not current:
        return '<a href="/">Beranda</a> › Harga Kartu Pokemon'
    label = dict(PK_PAGES).get(current, "Kartu Pokemon")
    return (f'<a href="/">Beranda</a> › <a href="{BASE}/">Harga Kartu Pokemon</a>'
            f' › {label}')


def build(*, slug: str, title: str, desc: str, h1: str, body: str,
          faq: list, og_title: str = "", og_desc: str = "") -> None:
    """Rakit + tulis satu halaman Pokemon."""
    url = f"{SITE}{BASE}/{slug}/" if slug else f"{SITE}{BASE}/"
    name = dict(PK_PAGES).get(slug, "Harga Kartu Pokemon")
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebPage", "@id": f"{url}#webpage", "name": title,
             "url": url, "inLanguage": "id-ID", "dateModified": RESEARCH_DATE,
             "description": desc,
             "isPartOf": {"@id": f"{SITE}/#website"}},
            breadcrumb([("Beranda", f"{SITE}/"),
                        ("Harga Kartu Pokemon", f"{SITE}{BASE}/")] +
                       ([(name, url)] if slug else [])),
            item_list([(n, f"{SITE}{BASE}/{s}/" if s else f"{SITE}{BASE}/")
                       for s, n in PK_PAGES if s != slug]),
            faq_page(faq),
        ],
    }
    html = build_page(title=title, desc=desc, canonical=url,
                      date_iso=RESEARCH_DATE,
                      jsonld=jsonld, crumb=crumbs(slug), h1=h1, body=body,
                      og_title=og_title or title, og_desc=og_desc or desc)
    out = ROOT / "harga-kartu-pokemon" / slug / "index.html" if slug \
        else ROOT / "harga-kartu-pokemon" / "index.html"
    written = write_page(out, html)
    status = "BARU/DIUBAH" if written else "sama (tidak berubah)"
    print(f"  [{'OK' if written else 'SKIP'}] {out.relative_to(ROOT)} — {status}")


# Sumber data global untuk catatan kaki halaman
SUMBER_NOTE = (f"Kisaran harga pasar per {DSHORT} dari ritel resmi Indonesia, "
               "TCGplayer, PriceCharting, lelang Goldin/Heritage, serta listing "
               "Tokopedia dan Blibli. Harga kartu koleksi bergerak cepat dan "
               "dipengaruhi kondisi fisik — verifikasi ulang sebelum transaksi.")

# ============================================================================
# HALAMAN 1 — HUB: /harga-kartu-pokemon/
# ============================================================================


def page_hub() -> None:
    faq = [
        ("Berapa harga kartu Pokemon sekarang?",
         f"Harga kartu Pokemon sangat beragam per {DSHORT}: booster pack resmi "
         f"Rp20.000–Rp40.000 per pack di ritel, kartu common di bawah Rp1.000, "
         f"kartu V/VMAX/ex langka ratusan ribu hingga jutaan rupiah, dan kartu "
         f"graded langka bisa ratusan juta. Kartu termahal sepanjang masa, "
         f"Pikachu Illustrator, terjual US$16,49 juta (≈Rp304 miliar) di lelang "
         f"Goldin, Februari 2026."),
        ("Berapa harga kartu Pokemon emas (gold)?",
         "Ada dua jenis: (1) kartu Gold resmi Pokemon TCG seperti Charizard V "
         "Gold atau Rayquaza VMAX Gold yang harganya puluhan ribu hingga ratusan "
         "ribu rupiah tergantung set dan kondisi, dan (2) kartu metal emas-emasan "
         "yang dijual Rp30.000–Rp90.000 di marketplace — ini bukan produk resmi "
         "The Pokemon Company, melainkan replika koleksi."),
        ("Berapa harga 1 pack kartu Pokemon?",
         f"Per {DSHORT}, booster pack resmi di ritel Indonesia (Indomaret, "
         f"Alfamart) di kisaran Rp20.000–Rp40.000 per pack isi 5–10 kartu. "
         f"Booster box 20 pack sekitar Rp600.000–Rp740.000, dan High Class "
         f"Box edisi premium Rp1,5–Rp3,3 juta."),
        ("Kenapa harga kartu Pokemon bisa mahal sekali?",
         "Nilai kartu ditentukan oleh kelangkaan (rarity), kondisi fisik, tahun "
         "rilis, status graded (PSA/BGS), dan permintaan kolektor. Kartu lama "
         "cetak pertama dalam kondisi sempurna yang sudah disertifikasi bisa "
         "mencapai miliaran rupiah di lelang internasional."),
        ("Kartu Pokemon langka yang murah apa saja yang layak dikoleksi?",
         "Kartu SAR/SIR dari set baru seperti Umbreon ex Special Illustration "
         "Rare (Prismatic Evolutions) yang pasarnya di atas Rp20 juta, Mega "
         "Charizard X ex, dan Rayquaza VMAX CSR adalah contoh kartu modern yang "
         "pasarnya kuat. Untuk pemula, koleksi pack dari set terbaru lebih aman "
         "dari membeli kartu satuan."),
        ("Di mana beli kartu Pokemon yang aman?",
         "Beli di ritel resmi (Indomaret, Alfamart, KlikIndomaret) untuk pack, "
         "marketplace besar dengan penilaian penjual (Tokopedia, Shopee, Blibli) "
         "untuk kartu satuan, dan komunitas TCG Indonesia untuk transaksi "
         "kolektor. Selalu minta foto asli kartu dan cek harga pembanding dulu."),
    ]
    cards = grp([
        card("pack-retail", "Booster pack ritel resmi",
             "Isi 5–10 kartu per pack", "Rp20–40 rb",
             [("Termurah", "Rp20.000"), ("Umumnya", "Rp25.000–Rp40.000"),
              ("Catatan", "Pre-order KlikIndomaret / ritel minimarket")],
             "Harga resmi per pack di ritel Indonesia. Setiap pack berisi kartu "
             "acak dengan kombinasi common, uncommon, dan rare.",
             "Sumber: listing ritel & marketplace resmi, Des 2026."),
        card("booster-box", "Booster box (1 box isi 20 pack)",
             "Set 20 pack reguler", "Rp600–740 rb",
             [("Set Futuristik (20 pack)", "≈Rp740.000"),
              ("Box reguler", "Rp600.000–Rp650.000"),
              ("Set 10 pak + promo", "≈Rp230.000")],
             "Membeli per box lebih murah per pack-nya dan cocok untuk hunting "
             "kartu langka dari set yang sama.",
             "Sumber: pre-order resmi distributor, Des 2026."),
        card("high-class", "High Class Box premium",
             "Evolusi Mega Impian ex, Festival Terastal", "Rp1,5–3,3 jt",
             [("Evolusi Mega Impian ex", "≈Rp1.500.000"),
              ("Festival Terastal ex", "≈Rp3.285.000"),
              ("Isi", "10 pack + kartu promo")],
             "Box premium dengan rasio kartu bagus lebih tinggi. Harganya naik "
             "setelah set-nya discontinued.",
             "Sumber: Blibli & Tokopedia, Des 2026."),
        card("common", "Kartu common/uncommon satuan",
             "Kartu biasa lepasan pack", "< Rp1.000",
             [("Common", "di bawah Rp1.000"),
              ("Uncommon", "Rp1.000–Rp5.000"),
              ("Holo rare reguler", "Rp5.000–Rp50.000")],
             "Kartu biasa dari set baru nilainya sangat rendah karena jumlahnya "
             "banyak di pasaran.",
             "Kisaran pasar kolektor Indonesia."),
        card("vvmax", "Kartu V, VMAX, ex, SAR/SIR",
             "Kartu langka modern", "Rp50 rb–20 jt+",
             [("Charizard VMAX (raw)", f"US$22–37 ({idr(37)})"),
              ("Mega Charizard X ex SAR", f"US$588 ({idr(588)})"),
              ("Umbreon ex SIR", f"US$1.119 ({idr(1119)})")],
             "Kartu langka modern harganya mengikuti hype set dan meta game. "
             "Contoh angka pasar per Desember 2026 dari TCGplayer.",
             "Harga raw (belum graded); PSA 10 bisa 3–5× lebih tinggi."),
        card("graded", "Kartu graded (PSA/BGS slab)",
             "Kartu bersertifikat kondisi", "Rp5 jt–195 jt",
             [("Charizard VMAX PSA 10", f"US$122 ({idr(122)})"),
              ("Charizard PSA termahal (RI)", "≈Rp195.000.000"),
              ("Biaya grading lokal", "≈Rp200.000/kartu")],
             "Kartu yang sudah dinilai lembaga grading (PSA, BGS, CGC) "
             "mendapat premi harga besar karena kondisinya terjamin.",
             "Sumber: PriceCharting, komunitas grading Indonesia, Des 2026."),
    ])
    body = "\n".join([
        answer(
            f"Per {DSHORT}: booster pack resmi di ritel Rp20.000–Rp40.000 per "
            f"pack, booster box 20 pack Rp600.000–Rp740.000, kartu satuan mulai "
            f"di bawah Rp1.000 untuk common hingga Rp20 juta+ untuk kartu langka "
            f"modern, dan kartu graded langka ratusan juta rupiah. Kartu termahal "
            f"sepanjang masa — Pikachu Illustrator — terjual US$16,49 juta "
            f"(≈Rp304 miliar) di lelang Goldin, Februari 2026."),
        lead(
            "Kisaran harga kartu Pokemon di Indonesia: pack ritel, booster box, "
            "kartu langka modern, kartu graded, sampai kartu termahal di dunia. "
            f"Data pasar per {DSHORT} dari ritel resmi, TCGplayer, PriceCharting, "
            "dan lelang internasional."),
        sec("Harga kartu Pokemon per kategori",
            f"Kisaran pasar {DSHORT} · dari kartu biasa sampai slab graded"),
        cards,
        sec("Halaman harga kartu Pokemon",
            "Masuk ke halaman detail sesuai kebutuhanmu"),
        ('  <div class="hub">\n    <h3>Halaman detail</h3>\n    <div class="links">\n'
         f'      <a href="{BASE}/pack/">Harga Pack &amp; Box</a>\n'
         f'      <a href="{BASE}/di-indomaret/">Harga di Indomaret</a>\n'
         f'      <a href="{BASE}/charizard/">Harga Kartu Charizard</a>\n'
         f'      <a href="{BASE}/pikachu/">Harga Kartu Pikachu</a>\n'
         f'      <a href="{BASE}/termahal/">Kartu Termahal di Dunia</a>\n'
         f'      <a href="{BASE}/cek-harga/">Cara Cek Harga Kartu</a>\n'
         f'      <a href="{BASE}/beli-jual/">Beli &amp; Jual</a>\n'
         '    </div>\n  </div>'),
        txt("Kartu asli vs kartu palsu",
            "Kartu Pokemon resmi punya tekstur hologram yang berubah warna "
            "dibalik cahaya, font yang tajam, dan kertas dengan lapisan biru "
            "tertipis di antara lapisan depan-belakang. Kartu palsu biasanya "
            "warnanya terlalu terang, hologramnya datar, dan ukuran/proporsinya "
            "meleset. Kalau ragu, bandingkan dengan foto kartu asli di situs "
            "resmi Pokemon atau database TCGplayer.",
            "Kartu metal 'emas' yang dijual Rp30.000–Rp90.000 di marketplace "
            "adalah replika koleksi, bukan kartu resmi Pokemon TCG — harganya "
            "tidak akan naik seperti kartu resmi karena bukan produk The Pokemon "
            "Company."),
        txt("Kenapa harga kartu Pokemon naik-turun?",
            "Harga kartu koleksi mengikuti hukum pasokan-permintaan: set yang "
            "sudah tidak dicetak lagi (out of print) harganya naik, hype dari "
            "influencer atau turnamen bisa menaikkan harga tertentu dalam hitungan "
            "hari, dan kondisi ekonomi ikut memengaruhi daya beli kolektor. "
            "Per Desember 2026 pasar TCG sedang panas — beberapa kartu seperti "
            "Rayquaza VMAX CSR naik 22% dalam sebulan di pasar Jepang."),
        faq_block(faq),
        pokemon_links(""),
        KATEGORI,
    ])
    build(
        slug="",
        title="Harga Kartu Pokemon: Pack, Charizard, Termahal (Des 2026)",
        desc=("Harga kartu Pokemon per Des 2026: pack resmi Rp20-40 ribu, box "
              "Rp600-740 ribu, kartu langka Rp50 ribu-20 juta, kartu termahal "
              "Rp304 miliar. Lengkap charizard, pikachu, emas, cara cek harga."),
        h1="Harga Kartu Pokemon <span>Desember 2026</span>",
        body=body, faq=faq,
        og_title="Harga Kartu Pokemon Hari Ini: Pack, Box, Kartu Langka",
    )


# ============================================================================
# HALAMAN 2 — /harga-kartu-pokemon/pack/
# ============================================================================


def page_pack() -> None:
    faq = [
        ("Berapa harga 1 pack kartu Pokemon?",
         f"Per {DSHORT}: Rp20.000–Rp40.000 per pack di ritel resmi Indonesia "
         f"(isi 5–10 kartu tergantung produknya). Pack edisi promo koleksi di "
         f"marketplace berkisar Rp20.000–Rp23.000."),
        ("Berapa harga 1 box kartu Pokemon?",
         f"Booster box isi 20 pack sekitar Rp600.000–Rp740.000; box premium "
         f"(High Class Box) seperti Evolusi Mega Impian ex ≈Rp1.500.000 dan "
         f"Festival Terastal ex ≈Rp3.285.000 per Desember 2026."),
        ("Pack Pokemon mana yang paling bagus untuk hunting kartu bagus?",
         "High Class Box (misalnya Evolusi Mega Impian ex) memberi rasio kartu "
         "bagus terbaik per rupiah, tapi modalnya besar. Untuk pemula, booster "
         "pack set reguler terbaru sudah cukup — pilih set yang chase card-nya "
         "kamu suka (misalnya set dengan Charizard atau Umbreon)."),
        ("Kenapa harga pack Pokemon naik?",
         "Set yang sudah discontinued (tidak dicetak lagi) harganya naik karena "
         "pasokan terbatas sementara permintaan kolektor tetap tinggi. Kenaikan "
         "juga dipicu hype — per Desember 2026 pasar TCG sedang panas, beberapa "
         "kartu naik 20-50% dalam sebulan."),
        ("Booster pack di Indomaret asli atau palsu?",
         "Produk yang dijual lewat kanal resmi Indomaret (toko fisik dan "
         "KlikIndomaret) adalah produk resmi distributor. Hati-hati membeli pack "
         "dari penjual pribadi dengan harga jauh di bawah pasaran — bisa jadi "
         "repack (pack yang sudah dibuka lalu disegel ulang)."),
        ("Booster pack Jepang dan Internasional beda harga?",
         f"Ya. MSRP resmi di Jepang naik dari ¥200 ke ¥230 per pack untuk set "
         f"2026, jauh lebih murah dari versi internasional. Banyak kolektor "
         f"Indonesia membeli box Jepang lewat importir — harga per pack-nya "
         f"bisa Rp25.000–Rp35.000 all-in."),
    ]
    cards = grp([
        card("pack-5", "Booster pack isi 5 kartu",
             "Produk ritel koleksi", "Rp20.000",
             [("Kanal", "Pre-order KlikIndomaret"),
              ("Isi", "5 kartu per pack"),
              ("Booster box (opsi)", "≈Rp600.000")],
             "Paket entry-level yang dijual ritel: cocok untuk pemula yang "
             "ingin mulai koleksi tanpa modal besar.",
             "Sumber: promo pre-order resmi KlikIndomaret, Des 2026.", True),
        card("pack-10", "Booster pack isi 10 kartu",
             "Produk ritel koleksi", "Rp40.000",
             [("Kanal", "Pre-order KlikIndomaret"),
              ("Isi", "10 kartu per pack"),
              ("Rata-rata per kartu", "Rp4.000")],
             "Pack lebih besar dengan rasio kartu rare yang lebih baik untuk "
             "hunting kelengkapan set.",
             "Sumber: promo pre-order resmi KlikIndomaret, Des 2026."),
        card("promo-pack", "Promo card pack minimarket",
             "Alfamart / AlfaMidi / Indomaret", "Rp20–23 rb",
             [("Marketplace (resale)", "Rp20.000–Rp23.000"),
              ("Isi", "Kartu promo koleksi"),
              ("Contoh isi", "Pikachu, Growlithe, Spheal, Weedle")],
             "Pack promo edisi minimarket yang dijual kolektor di marketplace "
             "setelah stok ritel habis.",
             "Sumber: listing Tokopedia, Des 2026."),
        card("aura-badai", "Aura Badai MA7 — bundle 5 booster",
             "Set Mega Evolution 2026", "Rp100.000",
             [("Bundle 5 pack", "Rp100.000 (MSRP)"),
              ("Paket 1 box MA7", "Rp650.000"),
              ("Paket + 1 box Deck Taktik", "Rp840.000")],
             "Set terbaru line Mega Evolution dengan Mega Rayquaza ex, Mega "
             "Gengar ex, dan Pikachu ex sebagai incaran kolektor.",
             "Sumber: distributor & komunitas TCG Indonesia, Des 2026."),
        card("box-reguler", "Booster box 20 pack",
             "1 box = 20 booster", "Rp600–740 rb",
             [("Box set reguler", "Rp600.000–Rp650.000"),
              ("Set Futuristik (20 pack)", "≈Rp740.000"),
              ("Per pack", "Rp30.000–Rp37.000")],
             "Pilihan utama kolektor yang mau hunting kartu dari set tertentu — "
             "lebih ekonomis daripada beli pack satuan.",
             "Sumber: harga perilisan resmi, Des 2026."),
        card("high-class", "High Class Box premium",
             "Evolusi Mega Impian ex / Festival Terastal", "Rp1,5–3,3 jt",
             [("Evolusi Mega Impian ex", "≈Rp1.500.000"),
              ("Festival Terastal ex", "≈Rp3.285.000"),
              ("Set 10 pak + promo", "≈Rp230.000")],
             "Box premium rasio bagus: 10 pack dengan kartu SAR/ART lebih "
             "sering keluar. Harga naik cepat setelah pre-order ditutup.",
             "Sumber: Blibli & Tokopedia, Des 2026."),
        card("pack-jepang", "Booster pack edisi Jepang",
             "MSRP resmi naik 2026", "¥230",
             [("MSRP baru (2026)", "¥230 per pack"),
              ("MSRP lama", "¥200 per pack"),
              ("Box 30 pack", "¥6.900")],
             "The Pokemon Company menaikkan harga resmi pack Jepang per 2026. "
             "Kolektor Indonesia biasanya membeli via importir atau group buy.",
             "Sumber: pengumuman resmi The Pokemon Company."),
    ])
    body = "\n".join([
        answer(
            f"Per {DSHORT}: 1 pack kartu Pokemon resmi di ritel Indonesia "
            f"Rp20.000–Rp40.000 tergantung isi (5 atau 10 kartu). Booster box "
            f"20 pack Rp600.000–Rp740.000. High Class Box premium seperti "
            f"Evolusi Mega Impian ex ≈Rp1.500.000 dan Festival Terastal ex "
            f"≈Rp3.285.000."),
        lead(
            "Harga 1 pack kartu Pokemon, booster box, dan box premium di "
            f"Indonesia per {DSHORT} — lengkap dengan produk terbaru dan tips "
            "memilih pack yang tepat."),
        sec("Daftar harga pack & box",
            f"Kisaran harga ritel resmi & marketplace · {DSHORT}"),
        cards,
        txt("Cara memilih pack sesuai budget",
            "Budget di bawah Rp50 ribu: mulai dari booster pack ritel isi 5-10 "
            "kartu — cukup untuk merasakan serunya buka pack. Budget ratusan "
            "ribu: booster box set reguler memberi 20 pack dengan harga per "
            "pack lebih murah. Budget jutaan: High Class Box untuk rasio kartu "
            "premium terbaik.",
            "Aturan praktis kolektor: beli box dari set yang chase card-nya "
            "kamu banget suka — kalau tidak dapat kartu incaran, isinya tetap "
            "berguna untuk deck atau koleksi."),
        txt("Tips agar tidak tertipu pack rekondisi",
            "Beli dari kanal resmi (ritel minimarket, toko resmi, marketplace "
            "dengan rating penjual tinggi). Periksa segel pack: pack asli "
            "dijahit/sealed pabrik dengan lipatan rapi, bukan segelan panas "
            "yang terlihat bekas dibuka. Bandingkan harga — pack yang jauh di "
            "bawah pasaran patut dicurigai repack."),
        faq_block(faq),
        pokemon_links("pack"),
        KATEGORI,
    ])
    build(
        slug="pack",
        title="Harga 1 Pack & Box Kartu Pokemon Terbaru (Des 2026)",
        desc=("Harga 1 pack kartu Pokemon Rp20.000-40.000 di ritel, booster box "
              "20 pack Rp600-740 ribu, High Class Box Rp1,5-3,3 juta. Produk "
              "terbaru 2026: Aura Badai, Evolusi Mega Impian ex. Tips anti-repack."),
        h1="Harga Pack &amp; Box Kartu Pokemon <span>Desember 2026</span>",
        body=body, faq=faq,
        og_title="Harga 1 Pack Kartu Pokemon & Booster Box",
    )


# ============================================================================
# HALAMAN 3 — /harga-kartu-pokemon/di-indomaret/
# ============================================================================


def page_indomaret() -> None:
    faq = [
        ("Ada kartu Pokemon di Indomaret?",
         "Ya. Per 2026 Indomaret menjual produk Pokemon TCG lewat toko fisik "
         "dan pre-order KlikIndomaret — booster pack koleksi Rp20.000 (isi 5 "
         "kartu) dan Rp40.000 (isi 10 kartu), serta booster box ≈Rp600.000."),
        ("Berapa harga kartu Pokemon di Alfamart?",
         "Alfamart dan AlfaMidi juga menjual produk Pokemon TCG dan berulang "
         "kali mengadakan kolaborasi Pokemon (merchandise dan snack edisi "
         "koleksi). Harga booster pack-nya sekelas dengan Indomaret: mulai "
         "Rp20.000-an per pack."),
        ("Kapan restock kartu Pokemon di Indomaret?",
         "Stok datang bergelombang mengikuti jadwal rilis resmi distributor, "
         "biasanya berdekatan dengan tanggal perilisan set baru. Pre-order di "
         "KlikIndomaret biasanya dibuka beberapa minggu sebelum rilis dan stok "
         "cepat habis — pantau aplikasi/akun resmi KlikIndomaret."),
        ("Kenapa kartu Pokemon di minimarket cepat habis?",
         "Karena diborong pemburu kartu (kolektor dan spekulan) lalu dijual "
         "ulang di marketplace dengan harga lebih tinggi. Pack promo minimarket "
         "yang stoknya habis bisa dijual ulang Rp20.000–Rp23.000 — masih dekat "
         "dari harga aslinya, tapi produk yang lebih dicari bisa berlipat."),
        ("Beli di Indomaret lebih murah dari toko kartu?",
         "Ya, umumnya ritel menjual di harga MSRP resmi (Rp20.000-an per pack) "
         "sedangkan toko kartu dan importir menambah margin. Komprominya: "
         "stok ritel terbatas dan pilihannya cuma set yang sedang dirilis "
         "resmi di Indonesia."),
        ("Cara pre-order kartu Pokemon di KlikIndomaret?",
         "Pantau pengumuman pre-order di aplikasi KlikIndomaret atau akun "
         "media sosialnya, pesan dan bayar sesuai ketentuan, lalu ambil di "
         "toko pilihan saat tanggal rilis. Siapkan alternatif toko karena "
         "kuota per toko terbatas."),
    ]
    cards = grp([
        card("pack-5-indo", "Booster pack 5 kartu",
             "Pre-order KlikIndomaret", "Rp20.000",
             [("Harga resmi", "Rp20.000"),
              ("Isi", "5 kartu"),
              ("Status", "Pre-order bergelombang")],
             "Produk entry yang paling cepat habis saat pre-order dibuka. "
             "Isinya kartu acak dari set yang sedang rilis resmi.",
             "Sumber: promo resmi KlikIndomaret, Des 2026.", True),
        card("pack-10-indo", "Booster pack 10 kartu",
             "Pre-order KlikIndomaret", "Rp40.000",
             [("Harga resmi", "Rp40.000"),
              ("Isi", "10 kartu"),
              ("Rata-rata", "Rp4.000/kartu")],
             "Pack lebih besar untuk yang mau hunting lebih banyak kartu "
             "sekaligus dari satu pembelian.",
             "Sumber: promo resmi KlikIndomaret, Des 2026."),
        card("box-indo", "Booster box di ritel",
             "Pre-order KlikIndomaret", "≈Rp600.000",
             [("Harga box", "≈Rp600.000"),
              ("Isi", "20 booster pack"),
              ("Untuk", "Kolektor serius")],
             "Opsi paling ekonomis per pack-nya, dan yang paling cepat habis "
             "karena diborong kolektor.",
             "Sumber: promo resmi KlikIndomaret, Des 2026."),
        card("resale", "Harga jual ulang di marketplace",
             "Stok ritel habis", "Rp20–23 rb",
             [("Promo card pack", "Rp20.000–Rp23.000"),
              ("Isi contoh", "Pikachu, Growlithe, Spheal, Weedle"),
              ("Platform", "Tokopedia, Shopee")],
             "Setelah stok ritel habis, pack promo minimarket berpindah ke "
             "marketplace dengan sedikit markup.",
             "Sumber: listing Tokopedia, Des 2026."),
    ])
    body = "\n".join([
        answer(
            f"Ya, ada. Per {DSHORT} Indomaret menjual booster pack Pokemon "
            f"Rp20.000 (isi 5 kartu) dan Rp40.000 (isi 10 kartu) lewat toko "
            f"fisik dan pre-order KlikIndomaret; booster box ≈Rp600.000. "
            f"Alfamart/AlfaMidi juga rutin menjual produk dan kolaborasi "
            f"Pokemon dengan harga sekelas."),
        lead(
            "Produk Pokemon TCG di minimarket Indonesia: apa saja yang "
            "dijual, berapa harganya, dan cara pre-order di KlikIndomaret "
            f"sebelum stok diborong. Data per {DSHORT}."),
        sec("Harga produk Pokemon di minimarket",
            f"Ritel resmi &amp; harga jual ulang · {DSHORT}"),
        cards,
        txt("Kenapa minimarket jadi arena buruan kartu Pokemon?",
            "Minimarket menjual di harga resmi (MSRP) tanpa markup koleksi, "
            "jadi selalu ada selisih dengan harga pasar kolektor. Saat set "
            "yang dicari sedang hype, pemburu memborong stok ritel dalam hitungan "
            "jam setelah restock — makanya pack populer cepat menghilang dari "
            "rak.",
            "Strategi yang masuk akal: ikuti jadwal pre-order resmi dan beli "
            "sejak awal, jangan menunggu stok rak. Pre-order menjamin harga "
            "resmi dan keaslian produk."),
        txt("Alfamart dan kolaborasi Pokemon",
            "Alfamart juga bermain di segmen ini lewat merchandise dan snack "
            "edisi koleksi Pokemon — contohnya kolaborasi snack TARO x Pokemon "
            "yang hadir di Alfamart pada 2026. Produk kolaborasi seperti ini "
            "biasanya menyertakan kartu atau merchandise edisi terbatas yang "
            "jadi incaran kolektor."),
        faq_block(faq),
        pokemon_links("di-indomaret"),
        KATEGORI,
    ])
    build(
        slug="di-indomaret",
        title="Harga Kartu Pokemon di Indomaret & Alfamart (Des 2026)",
        desc=("Harga kartu Pokemon di Indomaret: pack Rp20.000 (5 kartu), "
              "Rp40.000 (10 kartu), booster box Rp600.000 via KlikIndomaret. "
              "Alfamart juga jual produk Pokemon. Jadwal pre-order & tips."),
        h1="Harga Kartu Pokemon di Indomaret <span>&amp; Alfamart</span>",
        body=body, faq=faq,
        og_title="Harga Kartu Pokemon di Indomaret & Alfamart",
    )


# ============================================================================
# HALAMAN 4 — /harga-kartu-pokemon/charizard/
# ============================================================================


def page_charizard() -> None:
    faq = [
        ("Berapa harga kartu Pokemon Charizard?",
         f"Per {DSHORT}: Charizard VMAX (Darkness Ablaze 20/189) kondisi raw "
         f"US$22–37 ({idr(37)}), PSA 10 US$122 ({idr(122)}). Charizard Base "
         f"Set edisi pertama PSA 10 tercatat terjual US$420.000–550.000 "
         f"({idr(550000)}) di lelang. Mega Charizard X ex SAR pasarnya "
         f"US$588 ({idr(588)})."),
        ("Charizard termahal yang mana?",
         f"Charizard Base Set Holo Shadowless edisi pertama (1999) graded "
         f"PSA 10 — terjual sekitar US$420.000–550.000 ({idr(550000)}). Di "
         f"Indonesia sendiri koleksi Charizard PSA tercatat dijual sampai "
         f"≈Rp195 juta."),
        ("Berapa harga Charizard VMAX?",
         f"US$22–37 raw ({idr(37)}) per Desember 2026, dan US$122 "
         f"({idr(122)}) untuk kondisi PSA 10. Harganya sempat jauh lebih "
         f"tinggi saat rilis 2020 lalu turun dan stabil di angka ini."),
        ("Berapa harga Charizard VSTAR dan ex modern?",
         "Charizard VSTAR dari set Brilliant Stars pasarnya Rp300–800 ribu "
         "tergantung kondisi. Charizard ex dari Obsidian Flames dan Mega "
         "Charizard X ex SAR dari set 2026 (Phantasmal Flames) jauh lebih "
         "mahal — SAR-nya US$588 karena jadi chase card."),
        ("Kartu Charizard gold (emas) itu asli apa tidak?",
         "Ada dua jenis: (1) Charizard V Gold resmi dari set Crown Zenith "
         "dst. — kartu resmi dengan efek gold, harganya ratusan ribu rupiah; "
         "dan (2) kartu metal emas-emasan yang dijual Rp30.000–Rp60.000 di "
         "marketplace — itu REPLIKA koleksi, bukan produk resmi The Pokemon "
         "Company."),
        ("Kenapa Charizard selalu mahal?",
         "Charizard adalah Pokemon paling ikonik sejak 1999 dan hampir semua "
         "set Charizard-nya jadi chase card. Permintaan lintas generasi "
         "(nostalgia pemain lama + kolektor baru) membuat harganya selalu "
         "bertengger di atas kartu Pokemon lain di set yang sama."),
        ("Di mana jual Charizard dengan harga bagus?",
         "Kartu bernilai tinggi sebaiknya dijual ke kolektor via komunitas "
         "TCG Indonesia atau marketplace dengan reputasi, dengan foto detail "
         "kondisi kartu. Kartu graded (slab) lebih mudah dijual mahal karena "
         "kondisinya sudah tersertifikasi."),
    ]
    cards = grp([
        card("chz-base", "Charizard Base Set 1st Edition",
             "1999 · Shadowless Holo · PSA 10", idr(550000).replace("≈", ""),
             [("Lelang tertinggi", f"US$550.000 ({idr(550000)})"),
              ("Referensi lain", f"US$420.000 ({idr(420000)})"),
              ("Versi Indonesia (slab)", "≈Rp195.000.000")],
             "Charizard legendaris dari set pertama 1999, edisi pertama tanpa "
             "bayangan (shadowless) dalam kondisi sempurna PSA 10 — salah "
             "satu kartu paling dicari sepanjang masa.",
             "Sumber: lelang internasional & Tokopedia, 2025-2026.", True),
        card("chz-vmax", "Charizard VMAX 20/189",
             "Darkness Ablaze (2020)", f"US$22–37",
             [("Raw (ungraded)", f"US$22–37 ({idr(37)})"),
              ("PSA 10", f"US$122 ({idr(122)})"),
              ("TCGplayer market", "US$22,17")],
             "Chase card set Darkness Ablaze yang dulu sempat menyentuh "
             "ratusan dolar saat hype Genggamax era. Kini stabil — salah satu "
             "VMAX paling likuid di pasar.",
             "Sumber: TCGplayer, PriceCharting, doubleholo — Des 2026."),
        card("chz-mega-x", "Mega Charizard X ex SAR",
             "Set 2026 (Phantasmal Flames)", f"US$588",
             [("Market price", f"US$588 ({idr(588)})"),
              ("Referensi Eropa", "≈€565"),
              ("Slab PSA di Indonesia", "Rp5–10 juta")],
             "Mega Charizard X ex Special Illustration Rare — chase card "
             "utama set Mega Evolution 2026 yang pasarnya sangat kuat.",
             "Sumber: TCGplayer & komunitas TCG Indonesia, Des 2026."),
        card("chz-gold", "Charizard Gold resmi",
             "Crown Zenith / promo", "Rp300–800 rb",
             [("Charizard V Gold", "Rp300.000–Rp800.000"),
              ("Metal replika (bukan resmi)", "Rp30.000–Rp60.000"),
              ("Ciri", "Efek gold di kartu resmi")],
             "Charizard Gold RESMI adalah kartu TCG asli dengan efek emas "
             "(misalnya dari Crown Zenith). Bedakan dengan kartu metal "
             "emas-emasan yang dijual murah di marketplace — itu replika.",
             "Cek kode set dan nomor kartu di database resmi."),
        card("chz-sir", "Charizard SIR modern",
             "Obsidian Flames & sesudahnya", "US$50–100+",
             [("Charizard ex SIR", "Rp800.000–Rp2.000.000"),
              ("Charizard promo Jepang", "menyesuaikan kondisi"),
              ("Tren", "mengikuti hype set")],
             "Charizard ex Special Illustration Rare dari Obsidian Flames "
             "menjadi standar chase card era Scarlet &amp; Violet, pasarnya "
             "konsisten di atas kartu lain di set yang sama.",
             "Sumber: TCGplayer, Des 2026."),
    ])
    body = "\n".join([
        answer(
            f"Per {DSHORT}: Charizard VMAX raw US$22–37 ({idr(37)}), PSA 10 "
            f"US$122 ({idr(122)}). Charizard Base Set edisi pertama PSA 10 — "
            f"yang termahal — terjual US$420.000–550.000 ({idr(550000)}) di "
            f"lelang. Mega Charizard X ex SAR (set 2026) US$588 ({idr(588)})."),
        lead(
            "Harga semua varian kartu Charizard — Base Set 1999, VMAX, VSTAR, "
            f"ex, dan Gold — per {DSHORT}, dari kisaran ratusan ribu rupiah "
            "sampai miliaran."),
        sec("Daftar harga kartu Charizard",
            f"Pasar internasional &amp; Indonesia · {DSHORT}"),
        cards,
        txt("Sejarah singkat: kenapa Charizard jadi kartu paling diburu",
            "Sejak Base Set 1999, Charizard selalu jadi kartu paling mahal di "
            "set-nya — kombinasi naga api ikonik, ilustrasi holo yang "
            "mencolok, dan nostalgia pemain generasi pertama. Kartu edisi "
            "pertama yang selamat dalam kondisi sempurna 25+ tahun otomatis "
            "jadi barang museum.",
            "Di pasar modern, setiap set dengan Charizard (VMAX, VSTAR, ex, "
            "SIR) hampir pasti menjadikannya chase card — inilah sebabnya "
            "harga Charizard selalu premium dibanding Pokemon lain."),
        txt("Tips membeli Charizard",
            "Untuk kartu mentah (raw): minta foto sudut, permukaan, dan "
            "centering (posisi gambar di tengah) sebelum beli. Untuk investasi: "
            "kartu graded PSA/BGS lebih aman karena kondisi tersertifikasi dan "
            "pasarnya likuid. Hindari 'Charizard gold' metal yang dijual murah "
            "— itu replika, bukan kartu TCG resmi."),
        faq_block(faq),
        pokemon_links("charizard"),
        KATEGORI,
    ])
    build(
        slug="charizard",
        title="Harga Kartu Pokemon Charizard: Base Set, VMAX, Gold (2026)",
        desc=("Harga kartu Charizard per Des 2026: VMAX US$22-37 (PSA 10 $122), "
              "Base Set 1st edisi PSA 10 US$420-550 ribu (Rp10 miliar), Mega "
              "Charizard X ex $588, Gold resmi. Pasar Indonesia & tips beli."),
        h1="Harga Kartu Pokemon Charizard <span>2026</span>",
        body=body, faq=faq,
        og_title="Harga Kartu Pokemon Charizard: Semua Varian",
    )


# ============================================================================
# HALAMAN 5 — /harga-kartu-pokemon/pikachu/
# ============================================================================


def page_pikachu() -> None:
    faq = [
        ("Berapa harga kartu Pikachu Illustrator?",
         f"US$16,49 juta ({idr(16492000)}) — rekor kartu trading termahal "
         f"sepanjang sejarah versi Guinness World Records. Salinan milik Logan "
         f"Paul dilelang di Goldin pada Februari 2026; dia membelinya US$5,275 "
         f"juta pada 2022. Satu salinan lain ber-grade PSA 8 terjual US$1,69 "
         f"juta ({idr(1687500)}) di Heritage Auctions, Desember 2026."),
        ("Kenapa Pikachu Illustrator begitu mahal?",
         "Hanya sekitar 40-an salinan yang pernah beredar — hadiah sayembara "
         "ilustrasi CoroCoro Comic Jepang tahun 1997-1998, tidak pernah dijual "
         "umum. Ditambah status pop culture (dibeli Logan Paul, dipakai kalung "
         "boxing), kartu ini menjadi artefak langka sekaligus selebritas."),
        ("Berapa harga kartu Pikachu biasa?",
         "Kartu Pikachu common/uncommon dari set baru nilainya Rp1.000–Rp10.000 "
         "saja. Kartu Pikachu holo rare atau karakter langka seperti Pikachu "
         "VMAX (Vivid Voltage) pasarnya Rp100.000–Rp800.000 tergantung kondisi "
         "dan set."),
        ("Berapa harga kartu Pikachu emas?",
         "Kartu metal 'Pikachu emas' yang dijual Rp79.000–Rp90.000 di "
         "marketplace adalah replika koleksi, bukan kartu resmi Pokemon TCG — "
         "harganya tidak akan naik. Kartu Gold Pikachu RESMI (misalnya dari "
         "set promo resmi) harganya puluhan hingga ratusan ribu rupiah sesuai "
         "rarity dan kondisi."),
        ("Kartu Pokemon kedua termahal juga Pikachu?",
         f"Ya — Pokemon Art Academy Pikachu terjual US$8,4 juta ({idr(8400000)}), "
         f"salah satu kartu termahal kedua sepanjang masa. Dua kartu termahal "
         f"dunia sama-sama bergambar Pikachu."),
        ("Pikachu VMAX atau VSTAR lebih mahal?",
         "Pikachu VMAX dari set Vivid Voltage pasarnya lebih tinggi karena "
         "jadi chase card pertama era VMAX dan dikenal luas. VSTAR keluar lebih "
         "banyak sehingga harganya lebih terjangkau. Keduanya Rp100–800 ribuan "
         "dalam kondisi raw."),
    ]
    cards = grp([
        card("pika-illustrator", "Pikachu Illustrator (1998)",
             "Kartu termahal sepanjang masa", idr(16492000).replace("≈", ""),
             [("Rekor lelang (Goldin, 2026)", f"US$16.492.000 ({idr(16492000)})"),
              ("Harga beli Logan Paul (2022)", "US$5.275.000"),
              ("Status", "Rekor Guinness — kartu termahal dunia")],
             "Hadiah sayembara ilustrasi CoroCoro Comic 1997-1998, hanya "
             "±40-an salinan pernah beredar. Versi PSA 10 milik Logan Paul "
             "dilelang dengan rekor dunia per Februari 2026.",
             "Sumber: CNN, SI Collectibles, Goldin — Feb 2026.", True),
        card("pika-art-academy", "Pokemon Art Academy Pikachu",
             "Termahal kedua sepanjang masa", idr(8400000).replace("≈", ""),
             [("Lelang", f"US$8,4 juta ({idr(8400000)})"),
              ("Tahun rilis", "2014"),
              ("Kelangkaan", "1 dari sedikit salinan")],
             "Kartu hadiah unik dari Nintendo DS game Pokemon Art Academy — "
             "salah satu kartu paling eksklusif yang pernah dilelang.",
             "Sumber: Polygon."),
        card("pika-psa8", "Pikachu Illustrator PSA 8",
             "Salinan grade lebih rendah", idr(1687500).replace("≈", ""),
             [("Terjual (Heritage, Des 2026)", f"US$1.687.500 ({idr(1687500)})"),
              ("Grade", "PSA NM-MT 8"),
              ("Lelang", "Heritage Auctions TCG")],
             "Bukti bahwa bahkan grade 'di bawah sempurna' tetap bernilai "
             "miliaran rupiah karena kelangkaannya ekstrem.",
             "Sumber: Heritage Auctions, Des 2026."),
        card("pika-vmax", "Pikachu VMAX",
             "Vivid Voltage (2020)", "Rp100–800 rb",
             [("Raw", "Rp100.000–Rp400.000"),
              ("PSA 10", "Rp700.000–Rp1.500.000"),
              ("Faktor", "Chase card era VMAX")],
             "Pikachu VMAX adalah salah satu kartu paling ikonik era Sword & "
             "Shield — incaran pemula dan kolektor.",
             "Sumber: TCGplayer & marketplace Indonesia, Des 2026."),
        card("pika-emas", "Kartu Pikachu 'emas' di marketplace",
             "Hati-hati: sebagian besar replika", "Rp79–90 rb",
             [("Metal gold/silver/rainbow", "Rp79.200–Rp90.000"),
              ("Gold 1 pack holo", "≈Rp66.000"),
              ("Status", "Replika, bukan TCG resmi")],
             "Kartu metal emas yang dijual murah di marketplace adalah barang "
             "dekorasi/koleksi ringan, BUKAN kartu Pokemon TCG resmi — jangan "
             "harap nilainya naik.",
             "Sumber: listing Tokopedia, Des 2026."),
    ])
    body = "\n".join([
        answer(
            f"Kartu Pokemon termahal sepanjang masa adalah Pikachu Illustrator: "
            f"US$16,49 juta ({idr(16492000)}) di lelang Goldin Februari 2026 — "
            f"rekor dunia. Kartu Pikachu biasa dari set baru cuma Rp1.000–"
            f"Rp10.000, Pikachu VMAX Rp100–800 ribuan. Kartu 'Pikachu emas' "
            f"metal Rp79–90 ribu adalah replika, bukan kartu resmi."),
        lead(
            "Harga kartu Pikachu dari termahal sedunia sampai kartu biasa — "
            f"plus peringatan penting soal 'kartu emas' palsu. Data pasar per "
            f"{DSHORT}."),
        sec("Daftar harga kartu Pikachu",
            f"Dari rekor dunia sampai kartu biasa · {DSHORT}"),
        cards,
        txt("Pikachu Illustrator: kartu termahal sedunia, singkat cerita",
            "Kartu ini adalah hadiah untuk pemenang sayembara ilustrasi majalah "
            "CoroCoro Comic Jepang 1997-1998 — tidak pernah dijual di toko, "
            "hanya ±40-an salinan diperkirakan ada. Pada 2022 Logan Paul "
            "membelinya US$5,275 juta, lalu melelangnya lagi pada Februari 2026 "
            "dengan hasil US$16,49 juta — disertifikasi Guinness World Records "
            "sebagai kartu trading termahal yang pernah terjual.",
            "Menariknya, kartu termahal kedua pun bergambar Pikachu (Pokemon "
            "Art Academy, US$8,4 juta). Keduanya menegaskan status Pikachu "
            "sebagai maskot paling berharga di dunia TCG."),
        txt("Hati-hati 'kartu emas' murah meriah",
            "Banyak penjualan 'kartu Pokemon emas' Rp30.000–Rp90.000 di "
            "marketplace. Sebagian besar adalah kartu metal replika (tiruan) "
            "— boleh dibeli sebagai barang lucu, tapi jangan dianggap "
            "investasi. Kartu TCG resmi dengan efek gold (misalnya Pikachu V "
            "Gold) selalu punya kode set, nomor kartu, dan teks resmi yang "
            "bisa diverifikasi di database Pokemon resmi."),
        faq_block(faq),
        pokemon_links("pikachu"),
        KATEGORI,
    ])
    build(
        slug="pikachu",
        title="Harga Kartu Pokemon Pikachu: Illustrator, VMAX, Emas (2026)",
        desc=("Harga kartu Pikachu per Des 2026: Illustrator termahal US$16,49 "
              "juta (Rp304 miliar, rekor dunia), VMAX Rp100-800 ribu, kartu "
              "biasa Rp1-10 ribu. Peringatan kartu emas replika."),
        h1="Harga Kartu Pokemon Pikachu <span>2026</span>",
        body=body, faq=faq,
        og_title="Harga Kartu Pokemon Pikachu: Termahal sampai Termurah",
    )


# ============================================================================
# HALAMAN 6 — /harga-kartu-pokemon/termahal/
# ============================================================================


def page_termahal() -> None:
    faq = [
        ("Kartu Pokemon termahal di dunia berapa?",
         f"Pikachu Illustrator — US$16,49 juta ({idr(16492000)}) di lelang "
         f"Goldin, Februari 2026. Rekor dunia versi Guinness World Records "
         f"untuk kategori kartu trading."),
        ("Kartu Pokemon termahal kedua?",
         f"Pokemon Art Academy Pikachu, terjual US$8,4 juta ({idr(8400000)})."),
        ("Berapa harga Charizard Base Set termahal?",
         f"Charizard Base Set edisi pertama (1st Edition, Shadowless) PSA 10 "
         f"terjual US$420.000–550.000 ({idr(550000)}) — kartu Pokemon "
         f"'reguler' termahal yang bukan hadiah sayembara."),
        ("Kartu Pokemon modern (2025-2026) termahal apa?",
         f"Umbreon ex Special Illustration Rare dari Prismatic Evolutions — "
         f"pasarnya sekitar US$1.119 ({idr(1119)}), salah satu kartu modern "
         f"termahal. Menyusul Mega Charizard X ex (US$588) dan Zekrom ex "
         f"(US$350–565)."),
        ("Kartu langka di Indonesia termahal sampai berapa?",
         "Koleksi Charizard bersertifikat PSA di Indonesia tercatat dijual "
         "sekitar Rp195 juta. Kartu modern seperti Rayquaza VMAX CSR pasarnya "
         "Rp2,4 juta per Desember 2026, naik 22% dalam sebulan."),
        ("Apa yang membuat kartu Pokemon jadi sangat mahal?",
         "Empat faktor utama: kelangkaan cetakan (populasi terbatas/graded "
         "tinggi), kondisi fisik (PSA 10 vs raw), usia dan sejarah (set "
         "awal/1st edition), serta permintaan kolektor. Kartu hadiah "
         "sayembara seperti Illustrator adalah puncaknya karena jumlahnya "
         "unit-digit sampai puluhan saja."),
        ("Kartu Pokemon termurah yang layak dikoleksi?",
         "Kartu holo rare dari set yang sudah discontinued (misalnya era "
         "Sun &amp; Moon) sering bisa didapat Rp10.000–Rp50.000 — pintu masuk "
         "koleksi yang murah dengan potensi naik."),
    ]
    cards = grp([
        card("no1", "1. Pikachu Illustrator (1998)",
             "Rekor dunia — Guinness", f"US$16,49 jt",
             [("Terjual", f"US$16.492.000 ({idr(16492000)})"),
              ("Lelang", "Goldin, Februari 2026"),
              ("Populasi", "±40-an salinan")],
             "Hadiah sayembara CoroCoro Comic 1997-1998, PSA 10. Dibeli Logan "
             "Paul US$5,275 juta (2022), lalu dijual US$16,49 juta (2026).",
             "Sumber: CNN, Guinness World Records, Goldin.", True),
        card("no2", "2. Pokemon Art Academy Pikachu",
             "Termahal kedua sedunia", f"US$8,4 jt",
             [("Terjual", f"US$8.400.000 ({idr(8400000)})"),
              ("Tahun", "2014"),
              ("Jenis", "Kartu unik hadiah game")],
             "Kartu eksklusif dari Nintendo DS Pokemon Art Academy — "
             "sangat sedikit salinannya sehingga jadi primadona lelang.",
             "Sumber: Polygon."),
        card("no3", "3. Charizard Base Set 1st Edition",
             "Kartu 'reguler' termahal", f"US$420–550 rb",
             [("Lelang", f"US$420.000–550.000 ({idr(550000)})"),
              ("Set", "Base Set 1999, Shadowless"),
              ("Di Indonesia", "≈Rp195 juta (slab koleksi)")],
             "Ikon TCG sepanjang masa. Edisi pertama PSA 10 adalah puncak "
             "koleksi Pokemon untuk kartu yang pernah dijual massal.",
             "Sumber: lelang internasional & Tokopedia."),
        card("modern-1", "4. Umbreon ex SIR (2025)",
             "Prismatic Evolutions 161/131", f"US$1.119",
             [("Market", f"US$1.119 ({idr(1119)})"),
              ("Referensi Eropa", "≈€910"),
              ("Set", "Prismatic Evolutions")],
             "Kartu modern termahal — harga Special Illustration Rare "
             "Umbreon melebihi banyak kartu lama.",
             "Sumber: TCGplayer & pcc-grading, Des 2025-2026."),
        card("modern-2", "5. Mega Charizard X ex SAR",
             "Set 2026", f"US$588",
             [("Market", f"US$588 ({idr(588)})"),
              ("Referensi Eropa", "≈€565"),
              ("Set", "Phantasmal Flames")],
             "Chase card utama era Mega Evolution 2026.",
             "Sumber: TCGplayer, Des 2026."),
        card("indo", "Kartu termahal di pasar Indonesia",
             "Rayquaza VMAX CSR & koleksi PSA", "Rp2,4–195 jt",
             [("Rayquaza VMAX CSR", "≈Rp2.430.000 (+22% / bulan)"),
              ("Gengar SIR (set kolektor)", "≈Rp1.017.000"),
              ("Koleksi Charizard PSA", "≈Rp195.000.000")],
             "Pasar kolektor Indonesia aktif mengikuti harga Jepang dan "
             "internasional — kartu CSR/SIR modern bergerak cepat.",
             "Sumber: komunitas TCG Indonesia, Blibli, Tokopedia — Des 2026."),
    ])
    body = "\n".join([
        answer(
            f"Kartu Pokemon termahal di dunia per Februari 2026: Pikachu "
            f"Illustrator, terjual US$16,49 juta ({idr(16492000)}) di lelang "
            f"Goldin — rekor Guinness. Nomor dua: Pokemon Art Academy Pikachu "
            f"US$8,4 juta ({idr(8400000)}). Kartu reguler termahal: Charizard "
            f"Base Set edisi pertama US$420–550 ribu ({idr(550000)}). Kartu "
            f"modern termahal: Umbreon ex SIR US$1.119 ({idr(1119)})."),
        lead(
            "Daftar kartu Pokemon termahal di dunia dan di Indonesia — dari "
            f"kartu hadiah langka 1998 sampai chase card 2026. Data per "
            f"{DSHORT}."),
        sec("Daftar kartu termahal",
            f"Lelang internasional &amp; pasar Indonesia · {DSHORT}"),
        cards,
        txt("Apa yang membedakan kartu termahal dari kartu biasa?",
            "Kelangkaan nyata (bukan sekadar 'rare' di kemasan): kartu "
            "termahal sepanjang masa adalah hadiah sayembara yang jumlahnya "
            "unit-digit hingga puluhan. Setelah itu, kombinasi grade tinggi "
            "(PSA 10), set ikonik (Base Set 1999), dan karakter favorit "
            "(Charizard, Umbreon) adalah pendorong utama harga.",
            "Catatan penting: harga lelang ekstrem bukan harga pasar harian. "
            "Kartu yang sama bisa terjual jauh lebih rendah di penjualan "
            "reguler. Angka di halaman ini adalah patokan, bukan jaminan "
            "harga jual."),
        txt("Kartu termahal yang realistis dikoleksi orang biasa",
            "Tidak semua kartu bernilai miliaran. Rayquaza VMAX CSR di pasar "
            "Indonesia (Rp2,4 juta) dan Gengar SIR (Rp1 juta) adalah contoh "
            "kartu premium yang masih terjangkau — dan cenderung naik karena "
            "set-nya sudah berhenti dicetak.",
            "Untuk pemula: fokus pada kartu holo rare set lama yang murah "
            "(Rp10-50 ribu) atau pack set terbaru. Keduanya memberi peluang "
            "kenaikan nilai tanpa modal besar."),
        faq_block(faq),
        pokemon_links("termahal"),
        KATEGORI,
    ])
    build(
        slug="termahal",
        title="Kartu Pokemon Termahal di Dunia 2026: Daftar & Harganya",
        desc=("Kartu Pokemon termahal 2026: Pikachu Illustrator US$16,49 juta "
              "(Rp304 miliar, rekor dunia), Art Academy $8,4 juta, Charizard "
              "Base Set Rp10 miliar, Umbreon ex Rp20 juta. Daftar lengkap."),
        h1="Kartu Pokemon Termahal di Dunia <span>2026</span>",
        body=body, faq=faq,
        og_title="Kartu Pokemon Termahal di Dunia (Daftar Lengkap)",
    )


# ============================================================================
# HALAMAN 7 — /harga-kartu-pokemon/cek-harga/
# ============================================================================


def page_cek() -> None:
    faq = [
        ("Bagaimana cara cek harga kartu Pokemon?",
         "Tiga langkah: (1) identifikasi kartu — baca nama Pokemon, nama set, "
         "nomor kartu (misal 20/189), dan simbol rarity; (2) cari kartu itu di "
         "database harga seperti TCGplayer atau PriceCharting untuk pasar "
         "internasional, atau Tokopedia/Shopee untuk pasar Indonesia; (3) "
         "sesuaikan dengan kondisi — kartu raw di bawah harga tampilan, kartu "
         "graded PSA 10 bisa 3-5 kali lebih tinggi."),
        ("Situs cek harga kartu Pokemon yang bagus apa saja?",
         "Internasional: TCGplayer (market price), PriceCharting (riwayat "
         "lelang per grade), eBay (harga terjual nyata). Untuk pasar Indonesia: "
         "pencarian Tokopedia dan Shopee dengan filter 'terjual', serta "
         "komunitas TCG Indonesia di Facebook/Discord untuk penilaian "
         "kolektor."),
        ("Bagaimana melihat nomor dan set kartu?",
         "Lihat kiri-bawah kartu: format 'X/Y' (misalnya 20/189) adalah nomor "
         "kartu dan jumlah kartu di set. Nama set ada di bawah gambar atau di "
         "sisi kanan bawah kartu. Dua info ini cukup untuk mencari kartu di "
         "semua database harga."),
        ("Apa arti simbol rarity di kartu Pokemon?",
         "Lingkaran = common, belah ketupat = uncommon, bintang = rare, bintang "
         "emas/H = ultra rare (V, VMAX, ex), tiga bintang = SAR/SIR "
         "(illustration rare). Semakin tinggi rarity, semakin besar peluang kartu "
         "bernilai tinggi — tapi populeritas karakter tetap penentu utama."),
        ("Perlu grading untuk tahu harga pasti?",
         "Untuk kartu bernilai di atas Rp500 ribu, grading (PSA/BGS/CGC) "
         "memberi harga pasti karena kondisi tersertifikasi. Biaya grading "
         "lokal Indonesia sekitar Rp200 ribu per kartu (plus ongkos kirim ke "
         "lembaga bila lewat luar negeri) — hitung dulu apakah nilai kartu "
         "sebanding."),
        ("Kenapa harga kartu saya di marketplace beda dengan TCGplayer?",
         "Harga TCGplayer adalah pasar internasional dalam dolar. Di "
         "Indonesia, harga dipengaruhi ongkos import, kelangkaan lokal, dan "
         "permintaan komunitas — kartu yang mudah didapat di luar bisa lebih "
         "mahal di dalam negeri, dan sebaliknya. Gunakan keduanya sebagai "
         "kisaran atas dan bawah."),
    ]
    cards = grp([
        card("step-1", "Langkah 1 — Identifikasi kartu",
             "Nama, set, nomor, rarity", "Gratis",
             [("Nama set", "Tertulis di bawah gambar"),
              ("Nomor kartu", "Format X/Y (mis. 20/189)"),
              ("Simbol rarity", "Lingkaran/diamond/bintang")],
             "Semua informasi identifikasi ada di kartu itu sendiri. Dua info "
             "terpenting: nama set dan nomor kartu.",
             "Contoh: 'Charizard VMAX — Darkness Ablaze — 20/189'.", True),
        card("tcgplayer", "Langkah 2 — Cek harga pasar (internasional)",
             "TCGplayer & PriceCharting", "Gratis",
             [("TCGplayer", "Market price real-time"),
              ("PriceCharting", "Riwayat harga per grade"),
              ("eBay", "Filter 'terjual' untuk harga nyata")],
             "Cari nama kartu + set di TCGplayer untuk harga pasar, lalu "
             "bandingkan dengan riwayat lelang di PriceCharting untuk melihat "
             "kecenderungan harganya.",
             "Harga internasional dalam USD — konversi dengan kurs terkini."),
        card("lokal", "Langkah 3 — Cek harga pasar (Indonesia)",
             "Tokopedia, Shopee, komunitas", "Gratis",
             [("Marketplace", "Filter 'terjual', bukan hanya listing"),
              ("Komunitas TCG", "Grup FB & Discord TCG Indonesia"),
              ("Toko kartu lokal", "Harga jual eceran")],
             "Pasar Indonesia punya dinamika sendiri. Listing aktif di "
             "marketplace sering kemahalan — harga 'terjual' adalah acuan "
             "lebih jujur.",
             "Toko kartu fisik berguna untuk jual cepat (harga di bawah "
             "pasar)."),
        card("kondisi", "Langkah 4 — Sesuaikan dengan kondisi",
             "Raw vs graded", "±10–500%",
             [("Kondisi bermain (played)", "20–50% harga NM"),
              ("Near Mint (raw)", "Harga acuan TCGplayer"),
              ("PSA/BGS 10 (graded)", "3–5× harga raw")],
             "Kondisi fisik (whitening di sudut, goresan permukaan, "
             "centering) sangat menentukan harga. Kartu bermain bernilai "
             "jauh lebih rendah dari kartu mulus.",
             "Untuk kartu bernilai tinggi, grading mengunci nilai kondisi."),
        card("grading", "Langkah 5 — Grading (opsional)",
             "PSA, BGS, CGC", "≈Rp200 rb+/kartu",
             [("Grading lokal Indonesia", "≈Rp200.000/kartu"),
              ("PSA/BGS/CGC (AS)", "US$20–100+/kartu"),
              ("Waktu proses", "Berminggu-minggu")],
             "Layak dipertimbangkan untuk kartu bernilai di atas Rp500 ribu "
             "dalam kondisi prima. Grade 10 mengubah kartu menjadi aset "
             "likuid premium.",
             "Hitung ulang biaya vs nilai kartu sebelum grading."),
    ])
    body = "\n".join([
        answer(
            f"Cara cek harga kartu Pokemon: (1) catat nama kartu, nama set, "
            f"dan nomornya (contoh: Charizard VMAX 20/189); (2) cari di "
            f"TCGplayer/PriceCharting untuk pasar internasional atau "
            f"Tokopedia/Shopee (filter 'terjual') untuk pasar Indonesia; "
            f"(3) kalikan ekspektasi: raw lebih murah dari harga tampilan, "
            f"PSA 10 bisa 3-5× lebih mahal. Panduan lengkap 5 langkah di "
            f"halaman ini."),
        lead(
            "Panduan cek harga kartu Pokemon dari nol: mengenali kartu, situs "
            "pengecekan harga terbaik, menilai kondisi, dan kapan perlu "
            "grading — plus contoh nyata per Desember 2026."),
        sec("5 langkah cek harga kartu Pokemon",
            "Dari kartu di tangan sampai angka yang bisa dipercaya"),
        cards,
        txt("Contoh nyata: menghitung harga Charizard VMAX",
            "Di TCGplayer, Charizard VMAX 20/189 (Darkness Ablaze) tampil "
            "dengan market price US$22 dan harga terjual terbaru US$24. "
            "PriceCharting mencatat raw sekitar US$30 dan PSA 10 US$122. "
            "Artinya: kartu raw dalam kondisi bagus nilainya sekitar "
            "Rp400-600 ribu, sementara versi PSA 10 menembus Rp2,2 juta — "
            "grade menggandakan nilai hampir 4 kali."),
        txt("Tanda kartu berpotensi bernilai tinggi",
            "Kartu lama (2000-an ke bawah) dalam kondisi mulus, kartu bintang "
            "tiga (SAR/SIR) dari set berhenti cetak, kartu promo resmi dari "
            "event, dan kartu bernomor rendah dari jumlah cetakan (misal "
            "161/131 berarti overprint khusus). Bila menemukan salah satunya, "
            "cek populasinya di situs grading — semakin sedikit yang pernah "
            "di-grade, semakin potensial."),
        faq_block(faq),
        pokemon_links("cek-harga"),
        KATEGORI,
    ])
    build(
        slug="cek-harga",
        title="Cara Cek Harga Kartu Pokemon: 5 Langkah + Situsnya (2026)",
        desc=("Cara cek harga kartu Pokemon: baca nama set & nomor kartu, lalu "
              "cek di TCGplayer, PriceCharting, atau Tokopedia. Panduan 5 "
              "langkah lengkap dengan contoh Charizard VMAX dan biaya grading."),
        h1="Cara Cek Harga Kartu Pokemon <span>2026</span>",
        body=body, faq=faq,
        og_title="Cara Cek Harga Kartu Pokemon (Panduan 5 Langkah)",
    )


# ============================================================================
# HALAMAN 8 — /harga-kartu-pokemon/beli-jual/
# ============================================================================


def page_beli_jual() -> None:
    faq = [
        ("Di mana beli kartu Pokemon yang terdekat dan aman?",
         "Urutan praktis: (1) minimarket resmi (Indomaret/Alfamart) untuk pack "
         "harga resmi; (2) marketplace besar dengan rating penjual tinggi "
         "(Tokopedia, Shopee, Blibli); (3) toko kartu / TCG shop lokal untuk "
         "kartu satuan; (4) komunitas TCG Indonesia (Facebook, Discord) untuk "
         "transaksi kolektor ke kolektor."),
        ("Di mana jual kartu Pokemon dengan harga bagus?",
         "Komunitas kolektor memberi harga terbaik karena tanpa perantara. "
         "Marketplace memberi jangkauan luas tapi potong biaya + persaingan. "
         "Toko kartu paling cepat cair tapi harga paling rendah (biasanya "
         "60-80% pasar). Kartu graded sebaiknya dijual ke kolektor atau "
         "dilelang."),
        ("Berapa harga wajar jual kartu Pokemon?",
         "Patokan 80-90% dari harga pasar (TCGplayer/marketplace 'terjual') "
         "untuk penjualan cepat yang wajar. Kartu raw dikurangi lagi untuk "
         "kondisi kurang sempurna. Kartu premium/graded bisa minta harga "
         "penuh karena kondisinya tersertifikasi."),
        ("Pelindung kartu Pokemon apa yang wajib dibeli?",
         "Sleeve (kantong plastik lunak) Rp5.000-Rp15.000 untuk isi 100 pcs, "
         "toploader (hard plastic) Rp10.000-Rp25.000 untuk kartu bernilai, "
         "dan binder kantong samping Rp50.000-Rp150.000 untuk koleksi. Kartu "
         "bernilai tinggi sebaiknya 'one-touch' magnetic case Rp75.000-"
         "Rp150.000."),
        ("Bagaimana packing kartu saat kirim?",
         "Sleeve → toploader → karton tebal di kedua sisi ('sandwich') → "
         "bubble wrap → kardus. Tulis 'JANGAN DITEKUK' di paket. Kartu "
         "premium: gunakan satu toploader per kartu, jangan ditumpuk."),
        ("Cara terhindar dari kartu palsu saat beli second?",
         "Minta video/foto kartu dari berbagai sudut dengan cahaya — "
         "periksa hologram yang bergerak, ketajaman font, dan lapisan kertas "
         "(kartu asli berlapis; bagian dalamnya terlihat gelap bila disobek "
         "— jangan diuji dengan menyobek kartu bagus!). Beli dari penjual "
         "berreputasi dan gunakan sistem rekening bersama untuk transaksi "
         "besar."),
    ]
    cards = grp([
        card("beli-ritel", "Beli pack: ritel resmi",
             "Indomaret, Alfamart, KlikIndomaret", "Rp20–40 rb",
             [("Harga", "MSRP resmi tanpa markup"),
              ("Keaslian", "Dijamin distributor"),
              ("Kelemahan", "Stok cepat habis")],
             "Kanal termurah dan paling aman untuk booster pack — pantau "
             "jadwal pre-order dan datang pagi saat restock.",
             "Detail harga: halaman Indomaret.", True),
        card("beli-marketplace", "Beli kartu satuan: marketplace",
             "Tokopedia, Shopee, Blibli", "Sesuai pasar",
             [("Acuan", "Harga 'terjual', bukan listing"),
              ("Keamanan", "Rating penjual + rekening bersama"),
              ("Rentang", "Rp1.000 (common) — jutaan")],
             "Pilihan terlengkap untuk kartu satuan dan koleksi. Bandingkan "
             "beberapa penjual dan hindari harga yang terlalu jauh dari "
             "pasar.",
             "Blibli juga menjual box sealed resmi Rp1-3 jutaan."),
        card("beli-komunitas", "Beli/jual via komunitas",
             "Grup FB & Discord TCG Indonesia", "Harga kolektor",
             [("Biaya", "Tanpa potongan marketplace"),
              ("Nilai", "Kolektor ke kolektor"),
              ("Risiko", "Wajib rekening bersama")],
             "Harga terbaik untuk penjual dan pembeli karena tanpa perantara "
             "— tapi mesti hati-hati: selalu gunakan jasa penampung (rekber) "
             "untuk nominal besar.",
             "Grup aktif: Pokémon TCG Indonesia (FB) dan server Discord TCG."),
        card("jual-harga", "Patokan harga jual",
             "Berapa yang layak diminta", "80–90% pasar",
             [("Jual cepat", "70–80% harga pasar"),
              ("Harga wajar", "80–90% harga pasar"),
              ("Graded premium", "Bisa 100%+ untuk slab populer")],
             "Harga pasar = rata-rata 'terjual' di marketplace + acuan "
             "TCGplayer. Toko kartu biasanya membeli di 60-80% karena perlu "
             "margin.",
             "Contoh: kartu pasar Rp1 juta → jual wajar Rp800-900 ribu."),
        card("pelindung", "Pelindung kartu (aksesoris wajib)",
             "Sleeve, toploader, binder", "Rp5–150 rb",
             [("Sleeve 100 pcs", "Rp5.000–Rp15.000"),
              ("Toploader per pcs", "Rp10.000–Rp25.000"),
              ("Binder / one-touch", "Rp50.000–Rp150.000")],
             "Lindungi kartu sejak menang — kondisi adalah 50-80% dari nilai "
             "kartu. Sleeve murah sudah cukup untuk kartu reguler; toploader "
             "wajib untuk kartu bernilai.",
             "Beli borongan lebih hemat di marketplace."),
        card("grading-lokal", "Biaya grading",
             "Lokal & internasional", "Rp200 rb+",
             [("Grading lokal", "≈Rp200.000/kartu"),
              ("PSA/BGS/CGC (AS)", "US$20–100+ /kartu"),
              ("Untuk", "Kartu bernilai > Rp500 ribu")],
             "Grading mengubah kartu mentah menjadi aset bersertifikat — "
             "nilai PSA 10 biasanya 3-5× harga raw.",
             "Hitung total biaya (grading + ongkos + risiko) sebelum kirim."),
    ])
    body = "\n".join([
        answer(
            "Beli paling aman & murah: ritel resmi (Rp20.000-40.000/pack) "
            "untuk pack, marketplace ber-rating untuk kartu satuan. Jual "
            "paling menguntungkan: komunitas kolektor dengan harga 80-90% "
            "pasar. Selalu pakai pelindung kartu (sleeve Rp5-15 ribu) dan "
            "rekening bersama untuk transaksi besar."),
        lead(
            "Panduan lengkap membeli dan menjual kartu Pokemon di Indonesia: "
            "tempat terbaik, patokan harga wajar, aksesoris pelindung, dan "
            "cara aman bertransaksi."),
        sec("Tempat beli, tempat jual, dan biaya terkait",
            f"Panduan praktis · per {DSHORT}"),
        cards,
        txt("Checklist transaksi aman",
            "Minta foto/video kartu asli dari berbagai sudut dan cahaya; "
            "gunakan rekening bersama (rekber) untuk nominal di atas Rp1 juta; "
            "cek reputasi penjual (rating, riwayat, ulasan); simpan bukti "
            "komunikasi; dan kirim kartu dengan packing sandwich (sleeve + "
            "toploader + karton).",
            "Untuk kartu bernilai tinggi, mempertimbangkan escrow resmi "
            "marketplace lebih aman daripada transaksi langsung — biayanya "
            "kecil dibanding risiko kehilangan kartu ratusan ribu rupiah."),
        txt("Strategi membangun koleksi yang sehat",
            "Mulai dari set yang kamu sukai (bukan yang paling hyped) — "
            "koleksi yang dinikmati tidak akan terasa rugi walau harga turun. "
            "Belanja di harga resmi (ritel/pre-order), lindungi kartu sejak "
            "hari pertama, dan catat pembelian untuk memantau nilai "
            "koleksi.",
            "Ingat aturan emas kolektor: beli karena suka, anggap kenaikan "
            "nilai sebagai bonus. Pasar TCG bisa turun secepat ia naik — "
            "per Desember 2026 sedang panas, tapi siklus selalu berputar."),
        faq_block(faq),
        pokemon_links("beli-jual"),
        KATEGORI,
    ])
    build(
        slug="beli-jual",
        title="Beli & Jual Kartu Pokemon: Tempat, Harga, Tips Aman (2026)",
        desc=("Tempat beli kartu Pokemon: ritel resmi Rp20-40 ribu/pack, "
              "marketplace, komunitas. Patokan harga jual 80-90% pasar, "
              "pelindung kartu mulai Rp5 ribu, tips anti palsu & packing."),
        h1="Beli &amp; Jual Kartu Pokemon <span>2026</span>",
        body=body, faq=faq,
        og_title="Beli & Jual Kartu Pokemon: Panduan Lengkap",
    )


# ============================================================================


def main() -> None:
    print("=" * 55)
    print(f"Generate Halaman Harga Kartu Pokemon — riset {long_date(RESEARCH_DATE)}")
    print("=" * 55)
    page_hub()
    page_pack()
    page_indomaret()
    page_charizard()
    page_pikachu()
    page_termahal()
    page_cek()
    page_beli_jual()

    # sitemap
    entries = {f"{BASE}/{slug}/": TODAY for slug, _ in PK_PAGES if slug}
    entries[f"{BASE}/"] = TODAY
    print("\n[Sitemap]")
    update_sitemap(entries)
    print("\nSelesai.")


if __name__ == "__main__":
    main()
