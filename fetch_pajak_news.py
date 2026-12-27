#!/usr/bin/env python3
"""
fetch_pajak_news.py — Berita pajak harian untuk hub /pajak/.

Mengambil headline pajak dari Google News RSS (filter 7 hari terakhir),
menyimpannya per hari ke data-pajak-news.json (history), lalu:
- memperbarui blok bertanda PAJAK-NEWS di pajak/index.html;
- membuat ulang halaman arsip pajak/berita/index.html.

Konteks/dampak per topik adalah penjelasan mekanisme kebijakan umum,
bukan klaim penyebab dari isi artikel tertentu. Tautan selalu menuju
sumber asli artikelnya.

Dijalankan di GitHub Actions setelah briefing.py (lihat update.yml).
"""

import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WIB = timezone(timedelta(hours=7))
HUB = ROOT / "pajak" / "index.html"
ARCHIVE = ROOT / "pajak" / "berita" / "index.html"
STORE = ROOT / "data-pajak-news.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
MONTHS_ID = ["Januari", "Februari", "Maret", "April", "Mei", "Juni",
             "Juli", "Agustus", "September", "Oktober", "November", "Desember"]

QUERIES = [
    ("Umum", "pajak terbaru Indonesia"),
    ("PPh 21", "PPh 21 TER pajak karyawan"),
    ("PPN", "PPN tarif pajak terbaru"),
    ("PKB", "PKB opsen pajak kendaraan bermotor"),
    ("Daerah", "PBB BPHTB pajak daerah terbaru"),
]

# Konteks kebijakan umum per topik (bukan penyebab spesifik tiap artikel).
KONTEKS = {
    "PPh 21": (
        "Pemotongan PPh 21 berubah bila pemerintah mengubah ketentuan resmi: "
        "tarif efektif rata-rata (TER) per PP 58/2023 untuk potongan bulanan, dan tarif "
        "progresif tahunan UU HPP yang direkonsiliasi tiap akhir tahun."
    ),
    "PPN": (
        "Tarif PPN berubah lewat undang-undang atau peraturan pemerintah/PMK. Sejak 2025, "
        "tarif umum tetap 11% dan tarif 12% hanya untuk barang mewah tertentu melalui "
        "mekanisme DPP nilai lain (PMK 131/2024)."
    ),
    "PKB": (
        "PKB berlaku tahunan-Samsat; yang berubah biasanya NJKB (tabel nilai jual), tarif "
        "Perda provinsi, atau pemberlakuan opsen. Perubahan besaran umumnya mengikuti "
        "peninjauan tabel NJKB paling lama tiga tahunan dan kebijakan fiskal daerah."
    ),
    "Daerah": (
        "Pajak daerah (PBB-P2, BPHTB, PBJT) ditetapkan lewat Perda provinsi/kabupaten/kota "
        "berdasarkan UU HKPD, sehingga perubahannya berlaku lokal dan mengikuti jadwal "
        "pembahasan APBD/Perda di daerah masing-masing."
    ),
    "Umum": (
        "Perubahan pajak nasional umumnya lahir dari undang-undang, peraturan pemerintah, "
        "atau PMK terbaru. Pengumuman resmi DJP/Kemenkeu menjadi penentu tanggal berlakunya."
    ),
}
DAMPAK = {
    "PPh 21": "Karyawan merasakan langsung pada gaji bersih bulanan; pemberi kerja menyesuaikan payroll dan TER yang dipakai mulai masa pajak berikutnya.",
    "PPN": "Harga barang/jasa yang ditawarkan PKP bisa berubah selisih PPN-nya; konsumen menanggung PPN yang dipungut penjual.",
    "PKB": "Pemilik kendaraan membayar lebih atau kurang pada pengesahan STNK tahunan berikutnya; penjual kendaraan bekas ikut terpengaruh saat balik nama (BBNKB).",
    "Daerah": "Warga dan pelaku usaha di daerah terkait membayar sesuai Perda setempat; transaksi tanah/bangunan ikut terpengaruh bila menyangkut BPHTB.",
    "Umum": "Wajib pajak terkait perlu memeriksa tanggal berlaku dan ketentuan peralihan resmi sebelum bertransaksi atau melapor.",
}

TAX_KEYWORDS = (
    "pajak", "pph", "ppn", "pkb", "bphtb", "pbb", "pbjt", "bea materai",
    "opsen", "spt", "npwp", "cukai", "retribusi", "wajib pajak",
)

TOPIC_KEYWORDS = [
    ("PKB", ("pkb", "pajak kendaraan", "opsen", "stnk", "samsat", "balik nama kendaraan")),
    ("PPN", ("ppn", "pertambahan nilai", "faktur pajak")),
    ("PPh 21", ("pph 21", "pph21", "tarif efektif", "ter pp 58", "gaji bersih")),
    ("Daerah", ("bphtb", "pbb", "pbjt", "pajak daerah", "pajak restoran", "pajak hotel")),
]


def long_date(iso: str) -> str:
    try:
        d = datetime.strptime(iso, "%Y-%m-%d").date()
        return f"{d.day} {MONTHS_ID[d.month - 1]} {d.year}"
    except ValueError:
        return iso


def fetch_rss(query: str) -> str | None:
    url = (
        "https://news.google.com/rss/search?"
        + urllib.parse.urlencode({"q": query + " when:7d", "hl": "id", "gl": "ID", "ceid": "ID:id"})
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read().decode("utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        print(f"  [GAGAL] RSS {query!r}: {exc}", file=sys.stderr)
        return None


def classify(title: str, fallback: str) -> str:
    t = title.lower()
    for topic, keys in TOPIC_KEYWORDS:
        if any(k in t for k in keys):
            return topic
    return fallback


def clean_desc(raw: str) -> str:
    if not raw:
        return ""
    txt = re.sub(r"<[^>]+>", " ", html.unescape(raw))
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt[:240]


def fetch_all(today_iso: str) -> list:
    items = []
    seen = set()
    today = datetime.strptime(today_iso, "%Y-%m-%d").date()
    for fallback_topic, query in QUERIES:
        xml_text = fetch_rss(query)
        time.sleep(0.4)
        if not xml_text:
            continue
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            continue
        accepted_q = 0
        for item in root.iter("item"):
            if accepted_q >= 4:
                break
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub = (item.findtext("pubDate") or "").strip()
            if not title or not link:
                continue
            src_el = item.find("source")
            src = (src_el.text or "").strip() if src_el is not None else ""
            if src and title.endswith(" - " + src):
                title = title[: -(len(src) + 3)].strip()
            try:
                dt = datetime.strptime(pub, "%a, %d %b %Y %H:%M:%S %Z")
                pub_date = dt.date().isoformat()
                age = (today - dt.date()).days
            except ValueError:
                pub_date, age = today_iso, 0
            if age < -1 or age > 7:
                continue
            norm = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
            if norm in seen:
                continue
            if not any(k in title.lower() for k in TAX_KEYWORDS):
                continue
            seen.add(norm)
            accepted_q += 1
            desc = clean_desc(item.findtext("description") or "")
            if desc and (title.lower() in desc.lower() or desc.lower() in title.lower()):
                desc = ""
            items.append({
                "judul": title[:200],
                "tautan": link,
                "sumber": src,
                "tanggal_terbit": pub_date,
                "topik": classify(title, fallback_topic),
                "ringkasan": desc,
            })
    items.sort(key=lambda x: x["tanggal_terbit"], reverse=True)
    return items[:12]


def item_html(it: dict, today_iso: str, open_first: bool = False) -> str:
    topic = it.get("topik") or "Umum"
    konteks = KONTEKS.get(topic, KONTEKS["Umum"])
    dampak = DAMPAK.get(topic, DAMPAK["Umum"])
    attrs = " open" if open_first else ""
    ringkasan = f"<p>{html.escape(it['ringkasan'])}</p>" if it.get("ringkasan") else ""
    sumber = html.escape(it.get("sumber") or "Sumber berita")
    return (
        f'<details class="it"{attrs}><summary class="rw"><span class="n">'
        f'<b class="nm">{html.escape(it["judul"])}</b>'
        f'<small>{sumber} · {html.escape(long_date(it.get("tanggal_terbit") or today_iso))} · {html.escape(topic)}</small></span>'
        f'<svg class="chev" aria-hidden="true"><use href="#ic-chev"/></svg></summary>'
        f'<div class="dt">{ringkasan}'
        f"<p><b>Konteks kebijakan:</b> {html.escape(konteks)}</p>"
        f"<p><b>Dampak yang mungkin timbul:</b> {html.escape(dampak)}</p>"
        f'<p><a href="{html.escape(it["tautan"], quote=True)}" target="_blank" rel="noopener">Baca sumber asli ({sumber})</a></p>'
        f'<p class="note">Disimpan {html.escape(long_date(today_iso))} · Topik: {html.escape(topic)}</p>'
        f"</div></details>"
    )


def render_block(items: list, today_iso: str, history: dict) -> str:
    dates = sorted(history.keys())
    arsip = f"Arsip tersimpan {len(dates)} hari ({long_date(dates[0])} s/d {long_date(dates[-1])})" if dates else "Arsip mulai tersimpan hari ini"
    if items:
        body = "\n".join(item_html(it, today_iso, i == 0) for i, it in enumerate(items))
    else:
        body = "<p>Belum ada berita pajak yang berhasil diambil hari ini. Daftar ini diperbarui otomatis setiap hari dari sumber berita; coba lagi besok.</p>"
    return (
        "<!-- PAJAK-NEWS:START -->\n"
        '<div class="txt">\n'
        "    <h2>Berita Pajak Terkini</h2>\n"
        f'    <p class="sub">Diperbarui {html.escape(long_date(today_iso))} · {len(items)} berita terbaru. '
        f'{html.escape(arsip)} — <a href="/pajak/berita/">lihat arsip harian</a></p>\n'
        '    <div class="grp">\n'
        + body
        + "\n    </div>\n"
        "  </div>\n"
        "<!-- PAJAK-NEWS:END -->"
    )


def patch_hub(block: str) -> bool:
    if not HUB.exists():
        print("[WARN] pajak/index.html tidak ditemukan", file=sys.stderr)
        return False
    text = HUB.read_text(encoding="utf-8")
    if "<!-- PAJAK-NEWS:START -->" in text and "<!-- PAJAK-NEWS:END -->" in text:
        new, n = re.subn(
            r"<!-- PAJAK-NEWS:START -->.*?<!-- PAJAK-NEWS:END -->",
            block, text, count=1, flags=re.S,
        )
        if n == 0:
            return False
        text = new
    else:
        anchor = '<h2 class="gh" style="margin-top:16px"><i style="--c:#FF4D2E"></i>Pajak yang paling sering dicari</h2>'
        if anchor not in text:
            print("[WARN] jangkar hub tidak ditemukan", file=sys.stderr)
            return False
        text = text.replace(anchor, block + "\n\n  " + anchor, 1)
    HUB.write_text(text, encoding="utf-8")
    return True


def render_archive(history: dict, latest: list, today_iso: str) -> bool:
    if not HUB.exists():
        return False
    hub_text = HUB.read_text(encoding="utf-8")
    head = hub_text[: hub_text.index("<main>")]
    tail = hub_text[hub_text.index('<nav class="nav"'):]
    title = "Arsip Berita Pajak Harian | Tarifharga"
    desc = "Arsip harian berita pajak Indonesia: PPh 21, PPN, PKB, dan pajak daerah dari sumber berita, tersimpan tiap hari."
    url = "https://tarifharga.com/pajak/berita/"
    head = re.sub(r'<script type="application/ld\+json">.*?</script>\s*', "", head, flags=re.S)
    head = re.sub(r"<title>.*?</title>", f"<title>{html.escape(title)}</title>", head, count=1, flags=re.S)
    head = re.sub(r'(<meta name="description" content=")[^"]*(")', rf"\g<1>{html.escape(desc, quote=True)}\g<2>", head, count=1)
    head = re.sub(r'(<link rel="canonical" href=")[^"]*(")', rf"\g<1>{url}\g<2>", head, count=1)
    head = re.sub(r'(<meta property="og:title" content=")[^"]*(")', rf"\g<1>{html.escape(title, quote=True)}\g<2>", head, count=1)
    head = re.sub(r'(<meta property="og:description" content=")[^"]*(")', rf"\g<1>{html.escape(desc, quote=True)}\g<2>", head, count=1)
    head = re.sub(r'(<meta property="og:url" content=")[^"]*(")', rf"\g<1>{url}\g<2>", head, count=1)
    head = re.sub(r'(<meta name="twitter:title" content=")[^"]*(")', rf"\g<1>{html.escape(title, quote=True)}\g<2>", head, count=1)
    head = re.sub(r'(<meta name="twitter:description" content=")[^"]*(")', rf"\g<1>{html.escape(desc, quote=True)}\g<2>", head, count=1)
    ld = {
        "@context": "https://schema.org", "@type": "WebPage",
        "name": "Arsip Berita Pajak Harian", "description": desc, "url": url,
        "inLanguage": "id-ID", "dateModified": today_iso,
        "isPartOf": {"@type": "WebSite", "name": "Tarifharga", "url": "https://tarifharga.com/"},
    }
    crumb_ld = {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Beranda", "item": "https://tarifharga.com/"},
            {"@type": "ListItem", "position": 2, "name": "Pajak", "item": "https://tarifharga.com/pajak/"},
            {"@type": "ListItem", "position": 3, "name": "Arsip Berita Pajak", "item": url},
        ],
    }
    lds = "\n".join(
        '<script type="application/ld+json">' + json.dumps(o, ensure_ascii=False) + "</script>"
        for o in (ld, crumb_ld)
    )
    head = head.replace("</head>", lds + "\n</head>", 1)

    dates = sorted(history.keys(), reverse=True)
    sections = []
    for d in dates:
        day_items = history.get(d) or []
        items_html = "\n".join(item_html(it, d, i == 0) for i, it in enumerate(day_items))
        sections.append(
            f'  <h2 class="gh" style="margin-top:20px"><i style="--c:#FF4D2E"></i>{html.escape(long_date(d))}</h2>\n'
            f'  <div class="grp">\n{items_html}\n  </div>'
        )
    body = (
        "<main>\n<section>\n"
        '  <p class="crumb"><a href="/">Beranda</a> › <a href="/pajak/">Pajak</a> › Arsip Berita</p>\n'
        "  <h1>Arsip Berita <span>Pajak Harian</span></h1>\n"
        '  <div class="answer"><b>Jawaban singkat:</b> halaman ini menyimpan headline berita pajak Indonesia per hari '
        "dari sumber berita daring, diperbarui otomatis setiap hari. Konteks dan dampak pada tiap berita adalah "
        "penjelasan mekanisme kebijakan umum per topik — penyebab spesifik selalu ada di artikel sumbernya.</div>\n"
        + "\n".join(sections)
        + '\n  <div class="hub"><h3>Kategori lain</h3><div class="links">'
        '<a href="/">Beranda</a><a href="/pajak/">Pajak</a><a href="/harga-bbm/">Harga BBM</a>'
        '<a href="/harga-emas/">Harga Emas</a><a href="/tarif-listrik/">Tarif Listrik</a>'
        '<a href="/harga-sembako/">Harga Sembako</a><a href="/kurs-dolar/">Kurs Dolar</a></div>'
        '<p class="legal">Tarifharga.com adalah situs informasi independen. Berita diringkas dari sumbernya masing-masing; '
        "selalu cek artikel asli dan aturan resmi sebelum mengambil keputusan.</p></div>\n"
        "</section>\n</main>\n"
    )
    ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
    ARCHIVE.write_text(head + body + tail, encoding="utf-8")
    return True


def main():
    now = datetime.now(WIB)
    today_iso = now.date().isoformat()

    if STORE.exists():
        try:
            store = json.loads(STORE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            store = {"version": 1, "history": {}, "latest": []}
    else:
        store = {"version": 1, "history": {}, "latest": []}
    history = store.setdefault("history", {})

    items = fetch_all(today_iso)
    if items:
        history[today_iso] = items
        store["latest"] = items
    else:
        items = store.get("latest") or []
        print("[WARN] tidak ada berita baru hari ini; memakai daftar terakhir", file=sys.stderr)

    store["diperbarui_pada"] = now.isoformat(timespec="seconds")
    STORE.write_text(json.dumps(store, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")

    patched = patch_hub(render_block(items, today_iso, history))
    archived = render_archive(history, items, today_iso)
    print(f"Berita pajak {today_iso}: {len(items)} item | hari arsip: {len(history)} | hub={'OK' if patched else 'GAGAL'} | arsip={'OK' if archived else 'GAGAL'}")


if __name__ == "__main__":
    main()
