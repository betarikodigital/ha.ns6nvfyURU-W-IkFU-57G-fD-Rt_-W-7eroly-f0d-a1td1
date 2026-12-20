#!/usr/bin/env python3
"""Update halaman Harga Buah (index.html) dari data-buah.json.

ALUR PEMBARUAN HARGA BUAH
=========================
1. Edit data-buah.json:
   - Ubah harga item  -> harga_min / harga_max (angka murni, mis. 25000)
   - Ganti tanggal     -> meta.tanggal, meta.bulan, meta.date_modified
   - Tambah item baru -> tambah objek di kategori[].items[]
   - Edit FAQ         -> faq[] (boleh pakai placeholder {tanggal} {bulan} {n} {k})
2. Jalankan:  python update_buah.py
   (harus di folder yang sama dengan data-buah.json dan index.html)
3. index.html dibuat ulang otomatis. Gaya, header, nav, dan script diambil
   dari index.html yang sekarang, jadi perubahan manual pada bagian itu
   tetap terjaga. Upload/commit hasilnya seperti biasa.

STRUKTUR ITEM data-buah.json
---------------------------
{"id": "jeruk-santang",            # slug unik, a-z 0-9 dan -
 "nama": "Jeruk santang/mandarin", # nama lengkap di daftar
 "singkat": "Jeruk santang",       # OPSIONAL, utk ringkasan & ItemList
 "sub": "Musim panen raya",        # subjudul kecil
 "harga_min": 25000,               # angka murni tanpa titik
 "harga_max": 40000,
 "satuan": "per kg",              # per kg / per buah / per sisir / ...
 "jenis": "Kisaran indikatif",     # OPSIONAL, default meta.jenis_default
 "desc": "Kisaran harga ..."}      # deskripsi 2-4 kalimat

CATATAN OTOMASI
---------------
PIHPS/Bank Indonesia belum memantau komoditas buah, jadi harga dikompilasi
dari pasar & ritel online (lihat meta.sumber). Bila nanti ada skrip scraper
marketplace/berita, cukup ia menulis data-buah.json lalu menjalankan skrip
ini -- halaman ikut ter-update tanpa menyentuh HTML.
"""
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / "data-buah.json"
OUT = BASE / "index.html"
SITE = "Tarifharga"
CANON = "https://tarifharga.com/harga-buah/"

# ---------------- muat & validasi data ----------------
try:
    data = json.loads(DATA.read_text(encoding="utf-8"))
except FileNotFoundError:
    sys.exit(f"ERROR: {DATA} tidak ditemukan. Letakkan skrip ini satu folder dengan data-buah.json.")
except json.JSONDecodeError as e:
    sys.exit(f"ERROR: data-buah.json bukan JSON valid: {e}")

M = data.get("meta") or sys.exit("ERROR: meta hilang.")
kategori = data.get("kategori") or sys.exit("ERROR: kategori hilang.")
faqs = data.get("faq") or sys.exit("ERROR: faq hilang.")

for f in ("tanggal", "bulan", "date_modified"):
    if not M.get(f):
        sys.exit(f"ERROR: meta.{f} kosong.")
if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", M["date_modified"]):
    sys.exit("ERROR: meta.date_modified harus format YYYY-MM-DD, mis. 2026-12-20.")

TANGGAL, BULAN = M["tanggal"], M["bulan"]
JENIS = M.get("jenis_default", "Kisaran harga pasar & ritel")
NOTE = f"Dicek {TANGGAL} · Sumber: {M.get('sumber', 'pasar & ritel online')}"

ALL, ids = [], []
for g in kategori:
    if not g.get("judul") or not g.get("items"):
        sys.exit(f"ERROR: kategori butuh 'judul' dan 'items' (bermasalah: {g.get('judul','?')}).")
    for it in g["items"]:
        for f in ("id", "nama", "sub", "harga_min", "harga_max", "satuan", "desc"):
            if not it.get(f):
                sys.exit(f"ERROR: item tanpa '{f}': {it}")
        if not re.fullmatch(r"[a-z0-9-]+", it["id"]):
            sys.exit(f"ERROR: id hanya boleh a-z 0-9 dan -: {it['id']}")
        if not isinstance(it["harga_min"], int) or not isinstance(it["harga_max"], int):
            sys.exit(f"ERROR: harga_min/harga_max harus angka murni tanpa titik (mis. 25000): {it['id']}")
        if it["harga_min"] > it["harga_max"]:
            sys.exit(f"ERROR: harga_min > harga_max untuk {it['id']}.")
        it["_s"] = it.get("singkat") or it["nama"]
        it["_h"] = "Rp" + f"{it['harga_min']:,}".replace(",", ".") + "–" + f"{it['harga_max']:,}".replace(",", ".")
        ALL.append(it)
        ids.append(it["id"])

N, K = len(ALL), len(kategori)
if len(ids) != len(set(ids)):
    dup = sorted({i for i in ids if ids.count(i) > 1})
    sys.exit(f"ERROR: id item duplikat: {dup}")
BYID = {it["id"]: it for it in ALL}

def need(ids_, label):
    for i in ids_:
        if i not in BYID:
            sys.exit(f"ERROR: meta.{label} merujuk id tak dikenal: {i}")

sorot_ids = M.get("sorot", [])
top_ids = M.get("top") or sorot_ids
need(sorot_ids, "sorot")
need(top_ids, "top")
if not 1 <= len(sorot_ids) <= 4:
    sys.exit("ERROR: meta.sorot berisi 1-4 id item.")
if not 1 <= len(top_ids) <= 20:
    sys.exit("ERROR: meta.top berisi 1-20 id item (daftar ItemList JSON-LD).")

for f in faqs:
    if not f.get("q") or not f.get("a") or '"' in f["q"] or '"' in f["a"]:
        sys.exit(f"ERROR: entri FAQ tidak lengkap / mengandung tanda kutip: {f.get('q','?')[:40]}")

# ---------------- fragmen teks ringkasan ----------------
sorot = [BYID[i] for i in sorot_ids]
all_kg = all(it["satuan"] == "per kg" for it in sorot)
kg = " per kg" if all_kg else ""

def _satuan(it):
    return "" if all_kg or it["satuan"] == "per kg" else " " + it["satuan"]

low_f = lambda it: f"{it['_s'].lower()} {it['_h']}{_satuan(it)}"
cap_f = lambda it: f"{it['_s']} {it['_h']}{_satuan(it)}"

if len(sorot) == 1:
    desc_str = cap_f(sorot[0])
else:
    desc_str = ", ".join([cap_f(sorot[0])] + [low_f(it) for it in sorot[1:]])
if len(sorot) == 1:
    ans_str = f"<b>{low_f(sorot[0])}</b>"
else:
    ans_str = ", ".join(f"<b>{low_f(it)}</b>" for it in sorot[:-1]) + f", dan <b>{low_f(sorot[-1])}</b>"

title = f"Harga Buah Hari Ini {TANGGAL}: {N} Jenis Buah | {SITE}"
desc = f"Harga buah hari ini {TANGGAL}: {N} jenis buah dalam {K} kategori. {desc_str}{kg} (kisaran pasar & ritel)."
og_title = f"Harga Buah Hari Ini {TANGGAL}: {N} Jenis Buah"
og_desc = f"{desc_str}{kg}. {N} jenis buah dalam {K} kategori (kisaran pasar & ritel)."
tw_title = f"Harga Buah Hari Ini {TANGGAL}"
tw_desc = f"{desc_str}{kg} (kisaran pasar & ritel)."
ld_name = f"Harga Buah Hari Ini {TANGGAL}: {N} Jenis Buah, Jeruk hingga Durian"
ld_desc = (f"Kisaran harga {N} jenis buah per {TANGGAL} dalam {K} kategori: "
           f"{', '.join(low_f(it) for it in sorot)}{kg} berdasarkan pemantauan pasar dan ritel online.")
answer = (f"Per {TANGGAL}, kisaran harga {ans_str}{kg} di pasar & ritel. "
         f"Tersedia <b>{N} komoditas dalam {K} kategori</b>. Harga berbeda-beda antar daerah dan toko.")

# ---------------- template dari index.html sekarang ----------------
if not OUT.exists():
    sys.exit(f"ERROR: {OUT} tidak ada. Skrip ini butuh index.html lama sebagai sumber template.")
src = OUT.read_text(encoding="utf-8")
try:
    style = src[src.index("<style>"): src.index("</style>") + len("</style>")]
    svg_defs = src[src.index('<svg width="0"'): src.index("</defs></svg>") + len("</defs></svg>")]
    header = src[src.index('<header class="top">'): src.index("</header>") + len("</header>")]
    nav = src[src.index('<nav class="nav"'): src.index("</nav>") + len("</nav>")]
    t0 = src.index("<script>")
    theme_js = src[t0: src.index("</script>", t0) + len("</script>")]
    script = src[src.rindex("<script>"): src.rindex("</script>") + len("</script>")]
except ValueError as e:
    sys.exit(f"ERROR: bagian template tidak ditemukan di index.html lama ({e}). "
             "Pastikan index.html masih halaman harga-buah yang utuh.")

# ---------------- render item & grup ----------------
def build_item(it, first_open=False):
    jenis = it.get("jenis", JENIS)
    return f"""    <details class="it" id="{it['id']}{'" open' if first_open else '"'}>
      <summary class="rw">
        <span class="n">
          <b class="nm">{it['nama']}</b>
          <small>{it['sub']}</small>
        </span>
        <span class="p num"><span class="pr">{it['_h']}</span></span>
        <svg class="chev" aria-hidden="true"><use href="#ic-chev"/></svg>
      </summary>
      <div class="dt">
        <dl>
          <dt>Satuan</dt><dd>{it['satuan']}</dd>
          <dt>Jenis data</dt><dd>{jenis}</dd>
          <dt>Berlaku</dt><dd>{BULAN}</dd>
        </dl>
        <p>{it['desc']}</p>
        <p class="note">{NOTE}</p>
      </div>
    </details>"""

groups_html, first = [], True
for g in kategori:
    items = "\n\n".join(build_item(it, first and i == 0) for i, it in enumerate(g["items"]))
    first = False
    gm = f"\n  <p class=\"gm\">{g['catatan']}</p>" if g.get("catatan") else ""
    groups_html.append(f"""  <h2 class="gh"><i style="--c:{g.get('warna', '#F5A524')}"></i>{g['judul']}</h2>{gm}

  <div class="grp">
{items}
  </div>""")
sections_html = "\n\n".join(groups_html)

def sub(s):
    return (s.replace("{tanggal}", TANGGAL).replace("{bulan}", BULAN)
             .replace("{n}", str(N)).replace("{k}", str(K)))

faq_html = "\n\n".join(
    f"""    <details class="q">
      <summary>{sub(q)}</summary>
      <p>{sub(a)}</p>
    </details>""" for q, a in ((f["q"], f["a"]) for f in faqs))

itemlist_json = ",\n".join(
    f"""        {{
          "@type": "ListItem",
          "position": {pos},
          "name": "{BYID[i]['_s']}: {BYID[i]['_h']} {BYID[i]['satuan']}",
          "url": "{CANON}#{i}"
        }}""" for pos, i in enumerate(top_ids, 1))

faq_json = ",\n".join(
    f"""        {{
          "@type": "Question",
          "name": "{sub(q).replace('<b>', '').replace('</b>', '')}",
          "acceptedAnswer": {{
            "@type": "Answer",
            "text": "{sub(a).replace('<b>', '').replace('</b>', '')}"
          }}
        }}""" for q, a in ((f["q"], f["a"]) for f in faqs))

ld = f"""{{
  "@context": "https://schema.org",
  "@graph": [
    {{
      "@type": "WebPage",
      "@id": "{CANON}#webpage",
      "name": "{ld_name}",
      "url": "{CANON}",
      "inLanguage": "id-ID",
      "dateModified": "{M['date_modified']}",
      "description": "{ld_desc}",
      "isPartOf": {{ "@id": "https://tarifharga.com/#website" }},
      "primaryImageOfPage": {{
        "@type": "ImageObject",
        "url": "https://tarifharga.com/img/og-tarifharga.png"
      }}
    }},
    {{
      "@type": "BreadcrumbList",
      "itemListElement": [
        {{ "@type": "ListItem", "position": 1, "name": "Beranda", "item": "https://tarifharga.com/" }},
        {{ "@type": "ListItem", "position": 2, "name": "Harga Buah", "item": "{CANON}" }}
      ]
    }},
    {{
      "@type": "ItemList",
      "name": "Harga Buah Hari Ini",
      "itemListElement": [
{itemlist_json}
      ]
    }},
    {{
      "@type": "FAQPage",
      "mainEntity": [
{faq_json}
      ]
    }}
  ]
}}"""

# ---------------- rakit halaman ----------------
html = f"""<!doctype html>
<html lang="id">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#F5F6FA">
{theme_js}

<title>{title}</title>
<meta name="description" content="{desc}">
<meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1">
<meta name="author" content="{SITE}">
<meta name="geo.region" content="ID">
<link rel="canonical" href="{CANON}">
<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="apple-touch-icon" href="/img/apple-touch-icon.png">
<link rel="manifest" href="/manifest.webmanifest">

<meta property="og:type" content="website">
<meta property="og:locale" content="id_ID">
<meta property="og:site_name" content="{SITE}">
<meta property="og:title" content="{og_title}">
<meta property="og:description" content="{og_desc}">
<meta property="og:url" content="{CANON}">
<meta property="og:image" content="https://tarifharga.com/img/og-tarifharga.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{tw_title}">
<meta name="twitter:description" content="{tw_desc}">
<meta name="twitter:image" content="https://tarifharga.com/img/og-tarifharga.png">

<script type="application/ld+json">
{ld}
</script>

{style}
</head>
<body>
{svg_defs}

{header}

<main>
<section>
  <p class="crumb"><a href="/">Beranda</a> › Harga Buah</p>

  <h1>Harga Buah <span>Hari Ini</span></h1>

  <div class="answer">
    <b>Jawaban singkat:</b> {answer}
  </div>

  <p class="lead">Kisaran harga buah segar di pasar tradisional, toko buah, dan ritel online Indonesia — dari jeruk, apel, alpukat, durian, kurma, mangga, pisang sampai buah langka seperti matoa, black sapote, dan zuriat. Buah adalah komoditas segar: harga bergantung musim panen, daerah, dan grade.</p>

{sections_html}

  <div class="txt">
    <h2>Kisaran harga vs harga toko Anda</h2>
    <p>Angka di halaman ini adalah kisaran harga hasil pemantauan pasar dan ritel online pada {BULAN}, bukan rata-rata resmi. Harga di pasar tradisional, toko buah, atau minimarket di daerah Anda bisa berbeda, terutama untuk buah impor yang dipengaruhi kurs dan biaya distribusi. Beberapa komoditas langka ditandai sebagai kisaran indikatif karena perdagangannya terbatas.</p>

    <h2>Kenapa harga buah naik turun?</h2>
    <p>Faktor utama: musim panen (panen raya menekan harga), cuaca, biaya distribusi antar daerah, kurs untuk buah impor, dan permintaan musiman — jeruk dan anggur naik jelang Imlek, kurma naik jelang Ramadan, durian dan mangga paling murah saat musimnya.</p>
  </div>

  <div class="txt">
    <h2>Pertanyaan yang sering dicari</h2>

{faq_html}
  </div>

  <div class="hub">
    <h3>Kategori lain</h3>
    <div class="links">
      <a href="/">Beranda</a>
      <a href="/harga-bbm/">Harga BBM</a>
      <a href="/harga-emas/">Harga Emas</a>
      <a href="/harga-lpg/">Harga LPG</a>
      <a href="/harga-sembako/">Harga Sembako</a>
      <a href="/kurs-dolar/">Kurs Dolar</a>
      <a href="/tarif-listrik/">Tarif Listrik</a>
      <a href="/tarif-tol/">Tarif Tol</a>
    </div>
    <p class="legal">Tarifharga.com adalah situs informasi independen. Harga dapat berubah sewaktu-waktu. Selalu cek harga di pasar setempat sebelum berbelanja.</p>
  </div>
</section>
</main>

{nav}

{script}
</body>
</html>
"""

# ---------------- validasi sebelum tulis ----------------
assert html.count('<details class="it"') == N, "jumlah item di HTML != data"
assert html.count('<details class="q"') == len(faqs)
assert html.count('<div class="grp">') == K == html.count('class="gh"')
for i in ids:
    assert f'id="{i}"' in html
assert html.count("<details") == html.count("</details>")
assert html.count("<summary") == html.count("</summary>")
for tok in ("{tanggal}", "{bulan}", "{n}", "{k}", "TODO", "XXX", "undefined", "NaN"):
    assert tok not in html, f"placeholder sisa: {tok}"
json.loads(html[html.index('<script type="application/ld+json">') + len('<script type="application/ld+json">'):
           html.index("</script>", html.index('<script type="application/ld+json">'))])

OUT.write_text(html, encoding="utf-8")
print(f"OK -> {OUT}")
print(f"   {len(html):,} bytes | {N} komoditas | {K} kategori | {len(faqs)} FAQ | dicek {TANGGAL}")
