#!/usr/bin/env python3
"""Tampilkan kategori baru di DAFTAR UTAMA beranda tarifharga.com.

MASALAH
=======
Link "Jelajahi kategori" dan sitemap sudah menyertakan halaman baru, tapi di
daftar utama beranda (deretan blok harga yang bisa dibuka-tutup: BBM, Emas,
Sembako, Tarif tol, ... Kartu Pokemon) kategori baru belum tampil:
  - Harga Buah, Harga Ikan, Paket Internet, Produk Terlaris Shopee.
Blok daftar itu statis — update.py hanya mengganti angka/tanggal yang sudah
ada (chain-replace), tidak pernah menambah elemen baru.

YANG DILAKUKAN SKRIP INI (sekali jalan, hasilnya permanen):
1. Sisipkan 4 blok <details class="gw"> baru ke index.html:
   - "Buah" + "Ikan"           -> setelah blok Sembako (sebelum Tarif tol)
   - "Paket internet" + "Terlaris Shopee" -> setelah blok Biaya kuliah
     (sebelum blok Kurs rupiah)
   Isinya 6 item per kategori (nama, harga, keterangan), disalin dari
   halaman kategorinya per 21 Desember 2026.
2. Perbarui kamus JS tfPv() di index.html — peta satuan (U) dan peta contoh
   harga (H) — supaya judul blok otomatis menampilkan "6 jenis", "6 paket",
   dan contoh harganya, persis seperti blok yang lain.
3. Daftarkan 4 kategori itu di llms.txt (kalau belum ada).

KEAMANAN TERHADAP update.py
==========================
- Semua harga contoh sengaja TIDAK sama dengan nilai yang dilacak data.json,
  jadi tidak ikut ketiban chain-replace harga.
- "Dicek <tanggal>" akan otomatis dijaga tetap segar oleh sweep tanggal
  update.py pada setiap run, seperti bagian halaman lain.

Idempotent: aman dijalankan berulang — bagian yang sudah ada dilewati.
Jalankan dari root repo:  python tambah_kategori_beranda.py
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent
IDX = ROOT / "index.html"
LLMS = ROOT / "llms.txt"
TGL = "21 Desember 2026"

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


# ---------------------------------------------------------------------------
# Data item (disalin dari halaman kategori masing-masing, 21 Desember 2026)
# ---------------------------------------------------------------------------

BUAH_ITEMS = [
    item("jeruk-santang", "buah", "per kg", "jeruk santang mandarin sitrus buah",
         "Jeruk santang/mandarin", "Musim panen raya &middot; akhir tahun",
         "Rp25.000–40.000",
         "Kisaran jeruk santang/mandarin di pasar dan toko buah; harga biasanya naik menjelang Natal dan tahun baru.",
         f"Dicek {TGL} &middot; Sumber: pasar &amp; ritel online"),
    item("apel-fuji", "buah", "per kg", "apel fuji impor buah",
         "Apel fuji", "Impor &middot; ukuran menentukan harga",
         "Rp30.000–50.000",
         "Kisaran ritel apel fuji impor; promo toko buah bisa lebih murah, ukuran dan grade menentukan harga.",
         f"Dicek {TGL} &middot; Sumber: pasar &amp; ritel online"),
    item("buah-naga", "buah", "per kg", "buah naga merah dragon fruit",
         "Buah naga merah", "Lokal &middot; tersedia sepanjang tahun",
         "Rp15.000–25.000",
         "Buah naga merah lokal, tersedia sepanjang tahun; varian kuning biasanya lebih mahal.",
         f"Dicek {TGL} &middot; Sumber: pasar &amp; ritel online"),
    item("durian-montong", "buah", "per kg", "durian montong premium buah",
         "Durian montong", "Buah premium &middot; bergerak cepat",
         "Rp75.000–90.000",
         "Harga durian montong per kg di penjual buah; durian lokal biasanya lebih murah saat musim panen.",
         f"Dicek {TGL} &middot; Sumber: pasar &amp; ritel online"),
    item("kurma-sukari", "buah", "per kg", "kurma sukari arab ramadan",
         "Kurma sukari", "Arab Saudi &middot; paling populer",
         "Rp45.000–120.000",
         "Kurma sukari yang paling populer; grade premium jauh lebih mahal dari grade biasa.",
         f"Dicek {TGL} &middot; Sumber: pasar &amp; ritel online"),
    item("pisang-ambon", "buah", "per kg", "pisang ambon lokal buah",
         "Pisang ambon", "Lokal &middot; grade A",
         "Rp25.000–35.000",
         "Kisaran pisang ambon grade A di pasar dan ritel; pisang kepok biasanya lebih murah.",
         f"Dicek {TGL} &middot; Sumber: pasar &amp; ritel online"),
]

IKAN_KONSUMEN = ("Harga rata-rata nasional tingkat konsumen dari pemantauan pasar "
                 "SP2KP Kemendag. Harga di pasar dan daerah Anda bisa berbeda.")
IKAN_PELABUHAN = ("Harga level pelabuhan (nelayan) dari PIPP KKP; harga di pasar "
                  "tingkat konsumen lebih tinggi.")
IKAN_ITEMS = [
    item("kembung", "ikan", "per kg", "ikan kembung laut segar",
         "Ikan Kembung", "Rata-rata nasional &middot; konsumen", "Rp44.857",
         IKAN_KONSUMEN, f"Dicek {TGL} &middot; Sumber: SP2KP Kemendag"),
    item("bandeng", "ikan", "per kg", "ikan bandeng segar",
         "Ikan Bandeng", "Rata-rata nasional &middot; konsumen", "Rp41.750",
         IKAN_KONSUMEN, f"Dicek {TGL} &middot; Sumber: SP2KP Kemendag"),
    item("tongkol", "ikan", "per kg", "ikan tongkol segar",
         "Ikan Tongkol", "Rata-rata nasional &middot; konsumen", "Rp38.476",
         IKAN_KONSUMEN, f"Dicek {TGL} &middot; Sumber: SP2KP Kemendag"),
    item("teri", "ikan", "per kg", "ikan teri medan kering",
         "Ikan Teri", "Rata-rata nasional &middot; konsumen", "Rp92.448",
         IKAN_KONSUMEN, f"Dicek {TGL} &middot; Sumber: SP2KP Kemendag"),
    item("udang_basah", "ikan", "per kg", "udang basah segar",
         "Udang Basah", "Rata-rata nasional &middot; konsumen", "Rp82.211",
         IKAN_KONSUMEN, f"Dicek {TGL} &middot; Sumber: SP2KP Kemendag"),
    item("pipp-rajungan", "ikan", "per kg", "rajungan kepiting laut",
         "Rajungan", "Level pelabuhan &middot; nelayan", "Rp94.500",
         IKAN_PELABUHAN, f"Dicek {TGL} &middot; Sumber: PIPP KKP"),
]

PAKET_NOTE = f"Sumber: kanal resmi &middot; Dicek {TGL}"
PAKET_ITEMS = [
    item("internet-rakyat", "paket", "per bulan", "internet rakyat wifi rumah unlimited",
         "Internet Rakyat", "Unlimited &middot; hingga 100 Mbps", "Rp100.000",
         "WiFi rumah unlimited termurah, gratis modem dan pemasangan; area layanan masih terbatas di kota besar.",
         PAKET_NOTE, dspan="/bln"),
    item("indihome", "paket", "per bulan", "indihome telkom wifi rumah",
         "IndiHome", "Telkom &middot; 20/30/50/75/100 Mbps", "Rp170.000-an",
         "Harga bervariasi per wilayah; promo internet-only bisa lebih murah.",
         PAKET_NOTE, dspan="/bln"),
    item("orbit", "paket", "per bulan", "orbit telkomsel modem 4g 5g",
         "Orbit Telkomsel", "Internet rumah 4G/5G tanpa kabel", "Rp65.000",
         "Internet rumah tanpa kabel dari Telkomsel, cocok untuk area yang belum terjangkau fiber.",
         PAKET_NOTE, dspan="/bln"),
    item("biznet", "paket", "per bulan", "biznet home fiber internet",
         "Biznet Home", "Fiber &middot; 25-150 Mbps", "±Rp250.000",
         "Fiber rumahan dengan harga perkiraan pasar; cek ketersediaan di gedung Anda.",
         PAKET_NOTE, dspan="/bln"),
    item("telkomsel", "paket", "per bulan", "telkomsel paket hp bulanan by.u",
         "Telkomsel", "Combo SAKTI &middot; OMG! &middot; by.U", "Rp62.000",
         "Paket HP bulanan Telkomsel dan by.U; harga tergantung kuota dan masa aktif.",
         PAKET_NOTE, dspan="/bln"),
    item("tri", "paket", "per bulan", "tri paket internet hp murah",
         "Tri", "Bulanan &middot; AON &middot; Unlimited", "Rp32.500",
         "Paket bulanan paling murah di kelasnya; harga promo bisa berubah.",
         PAKET_NOTE, dspan="/bln"),
]


def shopee_item(iid, kw, nm, small, price, desc, slug):
    mid = (f'<a class="more" href="https://s.shopee.co.id/{slug}" target="_blank" '
           f'rel="nofollow sponsored noopener">Lihat produk di Shopee'
           f'<svg aria-hidden="true"><use href="#ic-chev"/></svg></a>')
    note = "Harga dan stok terbaru selalu tampil di halaman produk Shopee."
    return item(iid, "shopee", "per pcs", kw, nm, small, price, desc, note, mid=mid)


SHOPEE_ITEMS = [
    shopee_item("p44203101679", "jas hujan setelan pria wanita anti rembes",
                "Jas Hujan Setelan Pria Wanita Anti Rembes", "MERUS STORE &middot; Terjual 10rb+",
                "Rp74.700",
                "Jas hujan setelan bahan tebal anti rembes — salah satu produk paling laris di Shopee bulan ini.",
                "A00C2oPUdU"),
    shopee_item("p29764046925", "jas hujan pvc setelan pria wanita",
                "Jas Hujan Setelan PVC Pria Wanita", "Forre indonesia &middot; Terjual 9rb+",
                "Rp52.000",
                "Jas hujan setelan celana pria/wanita bahan PVC kuat anti rembes.",
                "4qI5tJjA80"),
    shopee_item("p41759609032", "payung lipat anti sinar uv korea",
                "Payung Lipat Anti Sinar UV Model Korea", "AdiEm88 &middot; Terjual 7rb+",
                "Rp33.800",
                "Payung lipat pelindung UV model Korea yang laris di musim hujan dan panas.",
                "1Cq8R1YvU"),
    shopee_item("p15999681630", "jas hujan wanita senwil pvc tebal",
                "Jas Hujan Wanita Senwil PVC Tebal", "mask kain &middot; Terjual 10rb+",
                "Rp65.300",
                "Jas hujan wanita model senwil bahan PVC tebal.",
                "60U3HSeil6"),
    shopee_item("p57808263463", "jas hujan ava hoodie kanguru",
                "Jas Hujan AVA Model Hoodie Kanguru", "AVAJashujan &middot; Terjual 557",
                "Rp97.500",
                "Jas hujan model hoodie dengan kantong kanguru dari AVAJashujan.",
                "6fjk4gcBPA"),
    shopee_item("p20966391553", "payung lipat otomatis anti uv",
                "Payung Lipat Otomatis Anti UV 50++", "MIXUU &middot; Terjual 10rb+",
                "Rp45.000",
                "Payung lipat otomatis dengan pelindung UV 50++.",
                "5LEMUEhG72"),
]

# ---------------------------------------------------------------------------
# Blok kategori utama
# ---------------------------------------------------------------------------

BLOK_BUAH = block(
    "buah", "#EA580C", "ic-tag", "Buah",
    "Harga Buah Hari Ini (Terpopuler)",
    "Sumber: <b>pemantauan pasar &amp; ritel online</b> &middot; kisaran per kg yang "
    "naik-turun sesuai musim. 91 jenis buah lengkap ada di halaman harga buah. "
    + link_more("/harga-buah/"),
    BUAH_ITEMS,
)

BLOK_IKAN = block(
    "ikan", "#0E7490", "ic-list", "Ikan",
    "Harga Ikan Hari Ini (Konsumen &amp; Pelabuhan)",
    "Sumber: <b>SP2KP Kemendag &amp; PIPP KKP</b> &middot; rata-rata nasional per kg; "
    "harga pelabuhan adalah level nelayan. 13 jenis ikan lengkap ada di halaman harga ikan. "
    + link_more("/harga-ikan/"),
    IKAN_ITEMS,
)

BLOK_PAKET = block(
    "paket", "#7C3AED", "ic-calc", "Paket internet",
    "Paket Internet Rumah &amp; HP (Terpopuler)",
    "Sumber: <b>kanal resmi operator</b> &middot; harga per bulan, bervariasi per wilayah "
    "dan promo. 17 paket lengkap ada di halaman paket internet. "
    + link_more("/paket-internet/"),
    PAKET_ITEMS,
)

BLOK_SHOPEE = block(
    "shopee", "#E11D48", "ic-find", "Terlaris Shopee",
    "Produk Terlaris di Shopee (Desember 2026)",
    "Kurasi lintas kategori &middot; data penjualan per "
    f"{TGL}. 100 produk lengkap ada di halaman produk terlaris. "
    + link_more("/produk-terlaris-shopee/"),
    SHOPEE_ITEMS,
)

# Kamus JS tfPv(): satuan judul (U) + contoh harga (H)
U_OLD = 'pokemon:"produk"},H={'
U_NEW = 'pokemon:"produk",buah:"jenis",ikan:"jenis",paket:"paket",shopee:"produk"},H={'
H_OLD = 'pokemon:[["Booster box","booster-box"]]}'
H_NEW = (
    'pokemon:[["Booster box","booster-box"]],'
    'buah:[["Apel fuji","apel-fuji"],["Jeruk santang","jeruk-santang"]],'
    'ikan:[["Kembung","kembung"],["Bandeng","bandeng"]],'
    'paket:[["Internet Rakyat","internet-rakyat"],["IndiHome","indihome"]],'
    'shopee:[["Jas hujan setelan","p44203101679"],["Payung lipat UV","p41759609032"]]}'
)

LLMS_TAMBAHAN = (
    "- [Harga Buah](https://tarifharga.com/harga-buah/): Kisaran harga 91 jenis buah "
    "per kg (jeruk, apel, alpukat, durian, kurma, mangga, pisang) hasil pemantauan pasar dan ritel online.\n"
    "- [Harga Ikan](https://tarifharga.com/harga-ikan/): Harga ikan kembung, bandeng, "
    "tongkol, teri, dan udang (rata-rata nasional SP2KP Kemendag) plus harga pelabuhan PIPP KKP.\n"
    "- [Paket Internet](https://tarifharga.com/paket-internet/): Paket internet rumah dan "
    "HP murah per bulan: Internet Rakyat, IndiHome, Orbit, Biznet, First Media, XL, Tri, dan Smartfren.\n"
    "- [Produk Terlaris Shopee](https://tarifharga.com/produk-terlaris-shopee/): Kurasi "
    "produk terlaris di Shopee beserta harga dan tautan tokonya.\n"
)

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    text = IDX.read_text(encoding="utf-8")
    changed = False

    # 1) Blok Buah + Ikan -> setelah Sembako (sebelum blok Tarif tol)
    if 'id="buah"' in text or 'id="ikan"' in text:
        print("[LEWATI] blok Buah/Ikan sudah ada di beranda")
    else:
        anchor = '<details class="gw" id="tol"'
        if anchor not in text:
            raise SystemExit("[GAGAL] anchor blok Tarif tol tidak ditemukan di index.html")
        text = text.replace(anchor, BLOK_BUAH + BLOK_IKAN + anchor, 1)
        changed = True
        print("[OK] beranda: blok Buah + Ikan ditambah setelah Sembako")

    # 2) Blok Paket internet + Terlaris Shopee -> setelah Biaya kuliah
    if 'id="paket"' in text or 'id="shopee"' in text:
        print("[LEWATI] blok Paket internet/Terlaris Shopee sudah ada")
    else:
        anchor = '<details class="gw" id="kursrupiah"'
        if anchor not in text:
            raise SystemExit("[GAGAL] anchor blok Kurs rupiah tidak ditemukan di index.html")
        text = text.replace(anchor, BLOK_PAKET + BLOK_SHOPEE + anchor, 1)
        changed = True
        print("[OK] beranda: blok Paket internet + Terlaris Shopee ditambah setelah Biaya kuliah")

    # 3) Kamus JS tfPv(): satuan judul (U)
    if 'buah:"jenis"' in text:
        print("[LEWATI] kamus satuan JS sudah berisi kategori baru")
    elif U_OLD in text:
        text = text.replace(U_OLD, U_NEW, 1)
        changed = True
        print("[OK] JS: satuan judul blok (buah/ikan/paket/shopee)")
    else:
        print("[GAGAL] kamus satuan U tidak ditemukan — judul blok tanpa satuan")

    # 4) Kamus JS tfPv(): contoh harga (H)
    if 'shopee:[["Jas hujan' in text:
        print("[LEWATI] kamus contoh harga JS sudah berisi kategori baru")
    elif H_OLD in text:
        text = text.replace(H_OLD, H_NEW, 1)
        changed = True
        print("[OK] JS: contoh harga judul blok")
    else:
        print("[GAGAL] kamus contoh harga H tidak ditemukan — judul blok tanpa contoh")

    if changed:
        IDX.write_text(text, encoding="utf-8")

    # Verifikasi cepat struktur
    n_gw = text.count('<details class="gw"')
    n_open = text.count("<details")
    n_close = text.count("</details>")
    print(f"[CEK] blok kategori: {n_gw} | <details>: {n_open} vs </details>: {n_close}")
    for gid in ("buah", "ikan", "paket", "shopee"):
        ada = f'<details class="gw" id="{gid}"' in text
        print(f"[CEK] blok {gid}: {'ADA' if ada else 'TIDAK ADA'}")

    # 5) llms.txt
    if LLMS.exists():
        llm = LLMS.read_text(encoding="utf-8")
        if "/harga-buah/" in llm:
            print("[LEWATI] llms.txt sudah punya kategori baru")
        else:
            anchor = "- [Promo Minimarket]"
            if anchor in llm:
                llm = llm.replace(anchor, LLMS_TAMBAHAN + anchor, 1)
            else:
                llm = llm.rstrip("\n") + "\n\n## Halaman harga (baru)\n\n" + LLMS_TAMBAHAN
            LLMS.write_text(llm, encoding="utf-8")
            print("[OK] llms.txt: 4 kategori baru didaftarkan")

    print("\nSelesai. Commit + push hasilnya (index.html, llms.txt); "
          "update.py berikutnya akan menjaga tanggalnya tetap segar.")


if __name__ == "__main__":
    main()
