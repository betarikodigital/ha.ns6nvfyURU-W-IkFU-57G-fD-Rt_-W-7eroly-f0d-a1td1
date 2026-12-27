#!/usr/bin/env python3
"""
briefing.py — history harian + Briefing Pagi untuk beranda Tarifharga.

Jalankan SETELAH update.py:
    python briefing.py

Yang dilakukan:
1. Simpan snapshot harga hari ini (WIB) ke data-history.json.
   Menjalankan ulang di hari yang sama memperbarui snapshot hari itu,
   bukan membuat tanggal ganda.
2. Bandingkan dengan snapshot sehari sebelumnya -> perubahan.
3. Tulis briefing.json (data terstruktur) dan kartu "Briefing Pagi"
   di index.html antara penanda <!-- BRIEFING-PAGI:START/END -->.

Berita penyebab bersifat opsional. Jika ada file berita.json dengan
format {"events": [{"tanggal": "2026-12-27", "judul": "...",
"sumber": "...", "url": "https://...", "item_ids": ["sembako.cabai_merah_besar"]}]},
judul itu dipakai sebagai berita. Tanpa itu, briefing hanya melaporkan
perubahan harga yang teramati dan menyebutkannya apa adanya.
"""

import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from update import nested_harga, rupiah

ROOT = Path(__file__).resolve().parent
WIB = timezone(timedelta(hours=7))  # Asia/Jakarta tidak mengenal DST
HISTORY_FILE = ROOT / "data-history.json"
BRIEFING_FILE = ROOT / "briefing.json"
NEWS_FILE = ROOT / "berita.json"
INDEX_FILE = ROOT / "index.html"
START = "<!-- BRIEFING-PAGI:START -->"
END = "<!-- BRIEFING-PAGI:END -->"

MONTHS_ID = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]

MANUAL_LABELS = {
    "harga.pertalite": "Pertalite per liter",
    "harga.pertamax": "Pertamax per liter",
    "harga.pertamax_turbo": "Pertamax Turbo per liter",
    "harga.dexlite": "Dexlite per liter",
    "harga.pertamina_dex": "Pertamina Dex per liter",
    "harga.solar": "Solar subsidi per liter",
    "harga.solar_subsidi": "Solar subsidi per liter",
    "harga.usd": "Kurs USD terhadap rupiah",
    "emas.antam_jual": "Emas Antam 1 gram (jual)",
    "emas.antam_buyback": "Emas Antam 1 gram (buyback)",
    "emas.ubs_jual": "Emas UBS 1 gram (jual)",
    "emas.ubs_buyback": "Emas UBS 1 gram (buyback)",
    "emas.galeri24_jual": "Emas Galeri24 1 gram (jual)",
    "emas.galeri24_buyback": "Emas Galeri24 1 gram (buyback)",
}

# Kunci top-level "harga" yang sudah tercakup oleh section nested.
LISTRIK_TOP_TO_NESTED = {
    "listrik_900": "listrik.r1_900_rtm",
    "listrik_1300": "listrik.r1_1300",
    "listrik_2200": "listrik.r1_2200",
}

CATEGORY_URLS = {
    "Sembako": "/harga-sembako/",
    "Emas": "/harga-emas/",
    "Listrik": "/tarif-listrik/",
    "LPG": "/harga-lpg/",
    "Tol": "/tarif-tol/",
    "Kurs": "/kurs-dolar/",
    "BBM": "/harga-bbm/",
}

THRESHOLDS = {  # perubahan minimum (%) agar masuk daftar signifikan
    "Sembako": 2.0,
    "Emas": 0.5,
    "Kurs": 0.3,
    "BBM": 0.0,
    "Listrik": 0.0,
    "LPG": 0.0,
    "Tol": 0.0,
}


def clean_number(v):
    f = float(v)
    return int(f) if f.is_integer() else round(f, 2)


def flatten_prices(data: dict) -> dict:
    """Satu item = satu harga di snapshot. Duplikat top-level dilewati."""
    values = {k: clean_number(v) for k, v in nested_harga(data).items()}

    def suffixes(section: str) -> set:
        prefix = section + "."
        return {k[len(prefix):] for k in values if k.startswith(prefix)}

    sembako_keys = suffixes("sembako")
    lpg_keys = suffixes("lpg")

    for key, val in (data.get("harga") or {}).items():
        if isinstance(val, dict):  # emas: jual + buyback
            for field in ("jual", "buyback"):
                if isinstance(val.get(field), (int, float)):
                    values[f"emas.{key}_{field}"] = clean_number(val[field])
            continue
        if not isinstance(val, (int, float)):
            continue
        if key in sembako_keys or key in lpg_keys:
            continue
        if key == "tol_jakarta_cikampek" and "tol.jakarta_cikampek" in values:
            continue
        nested_id = LISTRIK_TOP_TO_NESTED.get(key)
        if nested_id and nested_id in values:
            continue
        values[f"harga.{key}"] = clean_number(val)
    return values


def collect_labels(data: dict, values: dict) -> dict:
    labels = {}
    for section in ("sembako", "listrik", "lpg", "tol"):
        detail = ((data.get(section) or {}).get("detail") or {})
        if isinstance(detail, dict):
            for key, info in detail.items():
                if isinstance(info, dict) and isinstance(info.get("label"), str):
                    labels[f"{section}.{key}"] = info["label"]
    labels.update({k: v for k, v in MANUAL_LABELS.items() if k in values})
    for item in values:
        if item not in labels:
            raw = item.split(".", 1)[-1]
            labels[item] = raw.replace("_", " ").strip().title()
    return labels


def category_of(item: str) -> str:
    if item.startswith("sembako."):
        return "Sembako"
    if item.startswith("emas."):
        return "Emas"
    if item.startswith("listrik.") or item.startswith("harga.listrik_"):
        return "Listrik"
    if item.startswith("lpg.") or item.startswith("harga.lpg_"):
        return "LPG"
    if item.startswith("tol."):
        return "Tol"
    if item == "harga.usd":
        return "Kurs"
    return "BBM"


def item_url(item: str, category: str) -> str:
    base = CATEGORY_URLS.get(category, "/")
    if category == "Sembako":
        return base + "#" + item.split(".", 1)[-1]
    if category == "Emas":
        brand = item.split(".", 1)[-1].rsplit("_", 1)[0]
        return base + "#" + brand
    if category == "BBM":
        return base + "#" + item.split(".", 1)[-1]
    if category == "Kurs":
        return base + "#usd"
    return base


def impact_action(category: str, direction: str):
    """(dampak, aksi) generik per kategori. Bukan nasihat keuangan."""
    up = direction == "naik"
    texts = {
        "Sembako": (
            "Biaya belanja rumah tangga dan harga pokok pedagang makanan untuk komoditas ini ikut tertekan naik."
            if up else
            "Tekanan biaya belanja untuk komoditas ini sedikit mereda dibanding snapshot sebelumnya."
        ),
        "Emas": (
            "Nilai keping emas cenderung naik; buyback biasanya mengikuti tetapi selisih/spread tetap menjadi biaya."
            if up else
            "Nilai jual keping emas cenderung turun; buyback perlu dicek ulang karena spread bisa ikut berubah."
        ),
        "Kurs": (
            "Rupiah melemah terhadap dolar AS, sehingga barang/jasa berdenominasi USD menjadi lebih mahal dalam rupiah."
            if up else
            "Rupiah menguat terhadap dolar AS, sehingga kebutuhan berdenominasi USD menjadi relatif lebih murah."
        ),
        "BBM": (
            "Biaya perjalanan dan logistik berpotensi naik bertahap; dampak lanjutan ke harga barang biasanya tidak langsung serentak."
            if up else
            "Biaya perjalanan berbasis BBM ini sedikit menurun dibanding sebelumnya."
        ),
        "Listrik": (
            "Tagihan per kWh untuk golongan ini naik; token/pascabayar terasa lebih berat untuk pemakaian yang sama."
            if up else
            "Tagihan per kWh untuk golongan ini turun untuk pemakaian yang sama."
        ),
        "LPG": (
            "Biaya memasak rumah tangga dan UMKM pengguna LPG naik untuk produk ini."
            if up else
            "Biaya memasak untuk produk LPG ini sedikit menurun."
        ),
        "Tol": (
            "Biaya perjalanan pada ruas tol ini naik untuk golongan kendaraan terkait."
            if up else
            "Biaya perjalanan pada ruas tol ini menurun untuk golongan kendaraan terkait."
        ),
    }
    actions = {
        "Sembako": (
            "Cek harga di wilayahmu sebelum belanja dan bandingkan antar pasar; pedagang sebaiknya menghitung ulang HPP sebelum mengubah harga jual."
            if up else
            "Manfaatkan harga yang lebih rendah untuk belanja kebutuhan sesuai daya simpan; hindari stok berlebihan untuk produk segar."
        ),
        "Emas": (
            "Bila berencana membeli/menjual, cek harga jual dan buyback hari ini di halaman emas. Ini informasi harga, bukan ajakan investasi."
            if up else
            "Bila berencana menjual, cek buyback terbaru dan perhitungkan spread sebelum memutuskan. Ini informasi harga, bukan ajakan investasi."
        ),
        "Kurs": (
            "Kurs di sini adalah acuan, bukan kurs transaksi. Bila perlu menukar uang, bandingkan kurs di bank/money changer resmi."
            if up else
            "Kurs di sini adalah acuan, bukan kurs transaksi. Bandingkan kurs bank/money changer resmi bila perlu menukar uang."
        ),
        "BBM": (
            "Cek tanggal berlaku dan jenis BBM di halaman terkait, lalu rencanakan perjalanan yang efisien; jangan menimbun BBM."
            if up else
            "Pantau halaman BBM untuk memastikan harga baru sudah berlaku di wilayahmu sebelum mengandalkan selisihnya."
        ),
        "Listrik": (
            "Cek golongan/daya pada tagihan atau PLN Mobile dan hitung estimasi pemakaian sebelum membeli token berikutnya."
            if up else
            "Cek golongan/daya pada tagihanmu; selisih tagihan tetap dipengaruhi PPJ/PBJT dan biaya admin kanal."
        ),
        "LPG": (
            "Cek HET di wilayahmu dan beli di pangkalan/agen resmi; LPG 3 kg bersubsidi harus dipakai sesuai peruntukan."
            if up else
            "Cek HET wilayah dan ketersediaan di pangkalan/agen resmi sebelum berbelanja."
        ),
        "Tol": (
            "Cek golongan kendaraan dan pastikan saldo uang elektronik cukup sebelum masuk ruas ini."
            if up else
            "Cek golongan kendaraan dan saldo uang elektronik sebelum perjalanan."
        ),
    }
    fallback = ("Ada perubahan harga pada kategori ini.", "Cek detail dan sumbernya di halaman terkait.")
    return texts.get(category, fallback[0]), actions.get(category, fallback[1])


def compute_changes(prev: dict, curr: dict) -> list:
    changes = []
    for item in sorted(set(prev) & set(curr)):
        old, new = float(prev[item]), float(curr[item])
        if old == 0 or new == old:
            continue
        delta = new - old
        changes.append({
            "item": item,
            "sebelumnya": clean_number(old),
            "sekarang": clean_number(new),
            "selisih": clean_number(delta),
            "persen": round(delta / old * 100, 2),
            "arah": "naik" if delta > 0 else "turun",
        })
    changes.sort(key=lambda c: abs(c["persen"]), reverse=True)
    return changes


def load_events() -> list:
    if not NEWS_FILE.exists():
        return []
    try:
        data = json.loads(NEWS_FILE.read_text(encoding="utf-8"))
        events = data.get("events") if isinstance(data, dict) else None
        return events if isinstance(events, list) else []
    except (json.JSONDecodeError, OSError) as exc:
        print(f"[WARN] berita.json tidak terbaca ({exc}); briefing tanpa berita penyebab.", file=sys.stderr)
        return []


def source_dates(data: dict) -> dict:
    def get(*path):
        cur = data
        for key in path:
            if not isinstance(cur, dict) or key not in cur:
                return None
            cur = cur[key]
        return cur

    paths = {
        "data": ("tanggal",),
        "emas": ("tanggal_emas",),
        "bbm": ("bbm_update",),
        "kurs": ("kurs", "diperbarui"),
        "sembako": ("sembako", "tanggal"),
        "listrik": ("tanggal_listrik",),
        "lpg": ("tanggal_lpg",),
        "tol": ("tol", "tanggal"),
    }
    return {label: get(*path) for label, path in paths.items() if get(*path)}


def build_briefing(today: str, prev_date, prev_values, curr_values, labels, events, src_dates, prev_dates_by_item=None) -> dict:
    if prev_date is None:
        ringkasan = ("Snapshot pertama tersimpan hari ini. Mulai besok, Briefing Pagi akan "
                     "membandingkan harga dengan snapshot sebelumnya dan menyorot perubahan terpenting.")
        selected, mode = [], "snapshot_pertama"
        all_changes = []
    else:
        all_changes = compute_changes(prev_values, curr_values)
        significant = [
            c for c in all_changes
            if abs(c["persen"]) >= THRESHOLDS.get(category_of(c["item"]), 1.0)
        ]
        # Buyback emas jangan menduplikasi merek yang jualnya sudah masuk daftar.
        significant_brands = {
            c["item"].rsplit("_", 1)[0] for c in significant if c["item"].endswith("_jual")
        }
        significant = [
            c for c in significant
            if not (c["item"].endswith("_buyback") and c["item"].rsplit("_", 1)[0] in significant_brands)
        ]
        if significant:
            selected, mode = significant[:5], "perubahan_signifikan"
            ringkasan = (f"{len(significant)} perubahan signifikan terdeteksi dibanding snapshot terakhir tiap item. "
                         "Ini yang perlu Anda tahu pagi ini:")
        elif all_changes:
            selected, mode = all_changes[:3], "pantauan_kecil"
            ringkasan = ("Tidak ada perubahan signifikan dibanding snapshot terakhir tiap item. "
                         "Perubahan terbesar berikut tetap layak dipantau:")
        else:
            selected, mode = [], "stabil"
            ringkasan = "Harga utama tidak berubah dibanding snapshot terakhir tiap item."

    items = []
    for change in selected:
        item = change["item"]
        category = category_of(item)
        label = labels.get(item, item)
        matched = next(
            (e for e in events
             if isinstance(e, dict) and str(e.get("tanggal")) == today
             and item in (e.get("item_ids") or [])),
            None,
        )
        if matched and matched.get("judul"):
            berita = str(matched["judul"])
            if matched.get("sumber"):
                berita += f" — {matched['sumber']}"
            berita_url = matched.get("url") if str(matched.get("url", "")).startswith(("http://", "https://")) else None
        else:
            berita_url = None
            prev_ref = (
                long_date(prev_dates_by_item[item])
                if prev_dates_by_item and prev_dates_by_item.get(item)
                else "snapshot sebelumnya"
            )
            berita = (f"{label} {change['arah']} {rupiah(abs(change['selisih']))} "
                      f"({str(change['persen']).replace('.', ',')}%) dibanding {prev_ref}. "
                      "Ini perubahan harga teramati; belum ada berita penyebab terverifikasi yang tercatat.")
        dampak, aksi = impact_action(category, change["arah"])
        items.append({
            **change,
            "snapshot_sebelumnya": (prev_dates_by_item or {}).get(item),
            "label": label,
            "kategori": category,
            "url": item_url(item, category),
            "berita": berita,
            "berita_url": berita_url,
            "dampak": dampak,
            "aksi": aksi,
        })

    return {
        "tanggal": today,
        "snapshot_sebelumnya": prev_date,
        "tanggal_sumber": src_dates,
        "ringkasan": ringkasan,
        "mode": mode,
        "perubahan": items,
        "total_item_terpantau": len(curr_values),
        "catatan": ("Aksi pada briefing bersifat informasi umum berdasarkan perubahan harga, "
                    "bukan nasihat keuangan atau rekomendasi transaksi. Selalu cek sumber resmi."),
    }


def long_date(iso: str) -> str:
    try:
        d = datetime.strptime(iso, "%Y-%m-%d").date()
        return f"{d.day} {MONTHS_ID[d.month - 1]} {d.year}"
    except ValueError:
        return iso


def render_block(brief: dict) -> str:
    if brief["perubahan"]:
        paras = []
        for it in brief["perubahan"]:
            pct = str(it["persen"]).replace(".", ",")
            arrow = "▲" if it["arah"] == "naik" else "▼"
            berita = html.escape(it["berita"])
            if it.get("berita_url"):
                berita += f' <a href="{html.escape(it["berita_url"], quote=True)}" target="_blank" rel="noopener">Sumber berita</a>'
            paras.append(
                f'<p class="sub"><b>{html.escape(it["label"])}</b> '
                f'<span class="num">{arrow} {rupiah(abs(it["selisih"]))} ({pct}%)</span> '
                f'— <a href="{html.escape(it["url"], quote=True)}">detail</a>'
                f'<br><strong>Berita:</strong> {berita}'
                f'<br><strong>Dampak:</strong> {html.escape(it["dampak"])}'
                f'<br><strong>Aksi:</strong> {html.escape(it["aksi"])}</p>'
            )
        body = "".join(paras)
    else:
        body = '<p class="sub">Belum ada perbandingan dengan kemarin.</p>'
    return (
        f'\n{START}\n<section class="card" aria-labelledby="t-briefing">'
        f'<h2 id="t-briefing">Briefing Pagi</h2>'
        f'<p class="sub">{html.escape(long_date(brief["tanggal"]))} — {html.escape(brief["ringkasan"])}</p>'
        f'{body}'
        f'<p class="note">Dibandingkan dengan snapshot history sebelumnya. '
        f'{brief["total_item_terpantau"]} item terpantau.</p></section>\n{END}\n'
    )


def patch_index(block: str) -> bool:
    text = INDEX_FILE.read_text(encoding="utf-8")
    if START in text and END in text:
        new_text, n = re.subn(
            rf"{re.escape(START)}.*?{re.escape(END)}",
            block.strip(),
            text,
            count=1,
            flags=re.S,
        )
        if n == 0:
            return False
    else:
        m = re.search(r'<p class="sub vh">.*?</p>', text, flags=re.S)
        if not m:
            print("[WARN] Jangkar sub vh tidak ditemukan di index.html; kartu briefing tidak disisipkan.", file=sys.stderr)
            return False
        new_text = text[:m.end()] + "\n" + block + text[m.end():]
    INDEX_FILE.write_text(new_text, encoding="utf-8")
    return True


def sparkline_paths(series):
    if len(series) < 2:
        return None
    lo, hi = min(series), max(series)
    pts = []
    for i, v in enumerate(series):
        x = 2 + i * (396 / (len(series) - 1))
        y = 30.0 if hi == lo else 58 - (v - lo) / (hi - lo) * 56
        pts.append(f"{x:.1f} {y:.1f}")
    line = "M" + pts[0] + "".join("L" + p for p in pts[1:])
    return line, line + "L398 60L2 60Z"


def patch_usd_delta(snapshots, values, prev_values, prev_dates_by_item=None) -> bool:
    """Perbarui delta + sparkline USD di beranda dari history.

    Elemen lama bersifat teks statis di HTML (mis. "▼ Rp2") yang tidak
    pernah dihitung ulang update.py, sehingga selalu tampil basi.
    """
    if "harga.usd" not in values or "harga.usd" not in prev_values:
        return False
    delta = float(values["harga.usd"]) - float(prev_values["harga.usd"])
    if delta > 0:
        cls, text = "up", f"▲ {rupiah(delta)}"
    elif delta < 0:
        cls, text = "dn", f"▼ {rupiah(abs(delta))}"
    else:
        cls, text = "", "Tetap"

    text_html = INDEX_FILE.read_text(encoding="utf-8")
    orig = text_html
    prev_usd_date = (prev_dates_by_item or {}).get("harga.usd")
    delta_title = f' title="dibanding {long_date(prev_usd_date)}"' if prev_usd_date else ""
    text_html, _n1 = re.subn(
        r'(<small>Kurs USD · BI</small><b class="num">Rp[\d.]+</b><em class=")(?:dn|up)?(">)[^<]*(</em>)',
        lambda m: f"{m.group(1)}{cls}{delta_title}{m.group(2)}{text}{m.group(3)}",
        text_html,
        count=1,
    )
    text_html, _n2 = re.subn(
        r'(<span class="p num"><span class="pr">Rp[\d.]+</span><span class="d num )(?:dn|up)?(">)[^<]*(</span>)',
        lambda m: f"{m.group(1)}{cls}{delta_title}{m.group(2)}{text}{m.group(3)}",
        text_html,
        count=1,
    )
    if delta > 0:
        sr_text = f"naik {rupiah(delta)} dari hari kerja sebelumnya"
    elif delta < 0:
        sr_text = f"turun {rupiah(abs(delta))} dari hari kerja sebelumnya"
    else:
        sr_text = "tetap dari hari kerja sebelumnya"
    text_html, _n3 = re.subn(
        r'(USD <span>Rp[\d.]+</span>, )(?:naik|turun) Rp[\d.]+ dari hari kerja sebelumnya',
        lambda m: m.group(1) + sr_text,
        text_html,
        count=1,
    )

    series = [
        float(snapshots[d]["values"]["harga.usd"])
        for d in sorted(snapshots)
        if "harga.usd" in (snapshots[d].get("values") or {})
    ][-14:]
    paths = sparkline_paths(series)
    if paths:
        line_d, area_d = paths
        hero_seg = re.search(r"<small>Kurs USD · BI</small>.*?</svg>", text_html, flags=re.S)
        if hero_seg:
            ds = re.findall(r'<path class="[al]" d="([^"]+)"', hero_seg.group(0))
            if len(ds) == 2:
                text_html = text_html.replace(ds[0], area_d).replace(ds[1], line_d)

    # Sparkline emas di kartu hero agar konsisten dengan kurs.
    emas_series = [
        float(snapshots[d]["values"]["emas.antam_jual"])
        for d in sorted(snapshots)
        if "emas.antam_jual" in (snapshots[d].get("values") or {})
    ][-14:]
    emas_paths = sparkline_paths(emas_series)
    if emas_paths:
        e_line, e_area = emas_paths
        hero_emas_re = re.compile(
            r'(<small>Emas Antam 1 g</small><b class="num">Rp[\d.]+</b><em>Buyback Rp[\d.]+</em>)'
            r'(<svg class="spark hs"[^>]*>.*?</svg>)?(</a>)',
            re.S,
        )

        def _emas_repl(m):
            if m.group(2):
                ds = re.findall(r'<path class="[al]" d="([^"]+)"', m.group(2))
                svg = m.group(2)
                if len(ds) == 2:
                    svg = svg.replace(ds[0], e_area).replace(ds[1], e_line)
                return m.group(1) + svg + m.group(3)
            svg = (
                f'<svg class="spark hs" viewBox="0 0 400 60" preserveAspectRatio="none" '
                f'style="color:#E8A100" aria-hidden="true"><path class="a" d="{e_area}"/>'
                f'<path class="l" d="{e_line}"/></svg>'
            )
            return m.group(1) + svg + m.group(3)

        text_html, _ne = hero_emas_re.subn(_emas_repl, text_html, count=1)

    if text_html != orig:
        INDEX_FILE.write_text(text_html, encoding="utf-8")
        return True
    return False


# id elemen <details class="it"> di beranda -> id item di history.
ELEMENT_TO_HISTORY = {
    "pertalite": "harga.pertalite",
    "pertamax": "harga.pertamax",
    "turbo": "harga.pertamax_turbo",
    "dexlite": "harga.dexlite",
    "dex": "harga.pertamina_dex",
    "solar": "harga.solar",
    "antam1": "emas.antam_jual",
    "ubs1": "emas.ubs_jual",
    "g24": "emas.galeri24_jual",
    "usd": "harga.usd",
    "l900": "listrik.r1_900_rtm",
    "l1300": "listrik.r1_1300",
    "l2200": "listrik.r1_2200",
    "l3500": "listrik.r2_3500",
    "l6600": "listrik.r3_6600",
    "lpg3": "lpg.lpg_3kg",
    "lpg55": "lpg.lpg_5_5kg",
    "lpg12": "lpg.lpg_12kg",
    "beras": "sembako.beras_premium",
    "berasmed": "sembako.beras_medium",
    "cabai": "sembako.cabai_rawit_merah",
    "bawang": "sembako.bawang_merah",
    "bawangptih": "sembako.bawang_putih",
    "telur": "sembako.telur_ayam",
    "ayam": "sembako.daging_ayam",
    "migokem": "sembako.minyak_goreng_kemasan",
    "tol1": "tol.jakarta_cikampek",
    "tol2": "tol.bogor_jakarta",
    "tol6": "tol.bandung_jakarta",
    "tol7": "tol.semarang_solo",
    "tol8": "tol.cikampek_cirebon",
}


def spark_block(eid: str, label: str, series: list) -> str | None:
    start = f"<!-- SPARK:{eid} -->"
    end = f"<!-- /SPARK:{eid} -->"
    if len(series) >= 2:
        pts = series[-60:]
        line, area = sparkline_paths([v for _d, v in pts])
        svg = (
            '<svg class="spark" viewBox="0 0 400 60" preserveAspectRatio="none" '
            'style="color:var(--c)" role="img" '
            f'aria-label="Grafik {html.escape(label, quote=True)}: {pts[0][0]} s/d {pts[-1][0]} ({len(pts)} titik)">'
            f'<path class="a" d="{area}"/><path class="l" d="{line}"/></svg>'
        )
    elif len(series) == 1:
        d = series[0][0]
        svg = (
            '<svg class="spark" viewBox="0 0 400 60" preserveAspectRatio="none" '
            'style="color:var(--c)" role="img" '
            f'aria-label="Grafik {html.escape(label, quote=True)}: baru 1 titik data {d}">'
            '<circle cx="200" cy="30" r="4" fill="currentColor"/></svg>'
            f'<p class="note">Baru 1 titik data ({long_date(d)}) — grafik tren terbentuk setelah data harian berikutnya.</p>'
        )
    else:
        return None
    return start + svg + end


def patch_sparklines(snapshots, labels) -> int:
    """Sisipkan/perbarui sparkline di detail tiap item beranda dari history."""
    text = INDEX_FILE.read_text(encoding="utf-8")
    orig = text
    patched = 0
    for eid, item in ELEMENT_TO_HISTORY.items():
        series = [
            (d, float(snapshots[d]["values"][item]))
            for d in sorted(snapshots)
            if item in (snapshots[d].get("values") or {})
        ]
        block = spark_block(eid, labels.get(item, item), series)
        if block is None:
            continue
        m = re.search(rf'<details class="it" id="{re.escape(eid)}"', text)
        if not m:
            continue
        dt = re.search(r'<div class="dt">', text[m.end():])
        if not dt:
            continue
        dt_end = m.end() + dt.end()

        if eid == "usd":
            seg_end = text.find("</details>", dt_end)
            old = re.search(r'<svg class="spark"[^>]*>.*?</svg>', text[dt_end:seg_end], flags=re.S)
            if old:
                text = text[:dt_end + old.start()] + text[dt_end + old.end():]

        start_marker = f"<!-- SPARK:{eid} -->"
        end_marker = f"<!-- /SPARK:{eid} -->"
        sidx = text.find(start_marker, dt_end)
        if sidx != -1:
            eidx = text.find(end_marker, sidx)
            if eidx != -1:
                eidx += len(end_marker)
                text = text[:sidx] + block + text[eidx:]
                patched += 1
                continue
        text = text[:dt_end] + block + text[dt_end:]
        patched += 1

    if text != orig:
        INDEX_FILE.write_text(text, encoding="utf-8")
    return patched


def remove_index_block() -> bool:
    """Hapus kartu Briefing Pagi dari beranda bila masih ada.

    Kartu visualnya dihapus atas permintaan pemilik situs; snapshot
    history dan briefing.json tetap dihasilkan.
    """
    text = INDEX_FILE.read_text(encoding="utf-8")
    new_text, n = re.subn(
        rf"\n?{re.escape(START)}.*?{re.escape(END)}\n?",
        "",
        text,
        count=1,
        flags=re.S,
    )
    if n and new_text != text:
        INDEX_FILE.write_text(new_text, encoding="utf-8")
        return True
    return False


def prev_different(snapshots, item, today_val, today):
    """Snapshot terakhir (< hari ini) yang nilainya berbeda dari hari ini.

    Sembako hanya dibandingkan dengan snapshot non-backfill (beda metode:
    agregat nasional resmi vs rata-rata provinsi harian situs). Item harian
    (sembako/kurs/emas) maksimal berjarak 7 hari; item tarif bertahap
    (BBM/listrik/LPG/tol) maksimal 92 hari.
    """
    cat = category_of(item)
    max_gap = 7 if cat in ("Sembako", "Kurs", "Emas") else 92
    today_date = datetime.strptime(today, "%Y-%m-%d").date()
    for d in sorted(snapshots, reverse=True):
        if d >= today:
            continue
        snap = snapshots[d]
        vals = snap.get("values") or {}
        if item not in vals:
            continue
        if cat == "Sembako" and "backfill_pada" in snap:
            continue
        if float(vals[item]) == float(today_val):
            continue
        gap = (today_date - datetime.strptime(d, "%Y-%m-%d").date()).days
        if gap > max_gap:
            return None
        return d, float(vals[item])
    return None


def patch_item_deltas(snapshots, values, today) -> int:
    """Tampilkan ▲/▼ selisih harga di ringkasan semua item (kecuali USD,
    yang sudah ditangani patch_usd_delta). Delta dihapus lagi bila sudah
    tidak ada perubahan berbeda yang valid."""
    text = INDEX_FILE.read_text(encoding="utf-8")
    orig = text
    patched = 0
    for eid, item in ELEMENT_TO_HISTORY.items():
        if eid == "usd" or item not in values:
            continue
        m = re.search(rf'<details class="it" id="{re.escape(eid)}"', text)
        if not m:
            continue
        dt = re.search(r'<div class="dt">', text[m.end():])
        if not dt:
            continue
        seg_end = m.end() + dt.end()
        seg = text[m.start():seg_end]
        seg_new = re.sub(
            r'<span class="d num (?:dn|up)" title="dibanding [^"]*">[^<]*</span>', "", seg
        )
        found = prev_different(snapshots, item, values[item], today)
        if found:
            pdate, pval = found
            delta = float(values[item]) - pval
            cls = "up" if delta > 0 else "dn"
            arrow = "▲" if delta > 0 else "▼"
            span = (
                f'<span class="d num {cls}" title="dibanding {long_date(pdate)}">'
                f"{arrow} {rupiah(abs(delta))}</span>"
            )
            seg_new, n = re.subn(r'(<span class="pr">[^<]+</span>)', r"\1" + span, seg_new, count=1)
            if n:
                patched += 1
        if seg_new != seg:
            text = text[:m.start()] + seg_new + text[seg_end:]
    if text != orig:
        INDEX_FILE.write_text(text, encoding="utf-8")
    return patched


def patch_citations() -> int:
    """Tempatkan tombol 'Salin sitasi' di akhir detail tiap item beranda.

    Tombol diletakkan sesudah catatan 'Dicek ...' (bukan di bawah grafik),
    supaya tidak menumpuk dengan sparkline dan elemen detail lain.
    """
    text = INDEX_FILE.read_text(encoding="utf-8")
    orig = text
    patched = 0
    for eid in ELEMENT_TO_HISTORY:
        block = (
            f'<!-- CITE:{eid} --><p><button type="button" class="cite-btn" '
            f'data-eid="{eid}">Salin sitasi</button></p><!-- /CITE:{eid} -->'
        )
        # Hapus blok sitasi lama di mana pun posisinya di dalam item ini.
        text, n = re.subn(
            rf"<!-- CITE:{re.escape(eid)} -->.*?<!-- /CITE:{re.escape(eid)} -->",
            "",
            text,
            count=1,
            flags=re.S,
        )
        m = re.search(rf'<details class="it" id="{re.escape(eid)}"', text)
        if not m:
            continue
        seg_close = text.find("</details>", m.start())
        if seg_close == -1:
            continue
        dt_close = text.rfind("</div>", m.end(), seg_close)
        if dt_close == -1:
            continue
        text = text[:dt_close] + block + text[dt_close:]
        patched += 1
    if text != orig:
        INDEX_FILE.write_text(text, encoding="utf-8")
    return patched


def main():
    data = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    now = datetime.now(WIB)
    today = now.date().isoformat()

    values = flatten_prices(data)
    labels = collect_labels(data, values)

    if HISTORY_FILE.exists():
        try:
            history = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            history = {"version": 1, "snapshots": {}}
    else:
        history = {"version": 1, "snapshots": {}}
    snapshots = history.setdefault("snapshots", {})

    prev_dates = sorted(d for d in snapshots if d < today)
    prev_date = prev_dates[-1] if prev_dates else None
    # Snapshot per item bisa berjarak beda (hasil backfill bersifat sparse):
    # ambil nilai historis terakhir untuk tiap item secara terpisah, tetapi:
    # - hanya bila tidak lebih tua dari 7 hari (jangan jadikan titik berbulan
    #   lalu sebagai "berita pagi ini");
    # - sembako hanya dibandingkan dengan snapshot non-backfill, karena
    #   backfill memakai agregat nasional resmi PIHPS sedangkan snapshot
    #   harian situs memakai rata-rata provinsi — mencampur keduanya
    #   menghasilkan perubahan semu. Perbandingan sembako yang valid
    #   dimulai dari snapshot harian pertama setelah backfill.
    today_date = now.date()
    prev_values = {}
    prev_dates_by_item = {}
    for item in values:
        for d in reversed(prev_dates):
            vals = (snapshots.get(d) or {}).get("values", {})
            if item not in vals:
                continue
            gap = (today_date - datetime.strptime(d, "%Y-%m-%d").date()).days
            if gap > 7:
                break
            if item.startswith("sembako.") and "backfill_pada" in (snapshots.get(d) or {}):
                continue
            prev_values[item] = vals[item]
            prev_dates_by_item[item] = d
            break

    snapshots[today] = {
        "diperbarui_pada": now.isoformat(timespec="seconds"),
        "tanggal_sumber": source_dates(data),
        "values": values,
    }
    HISTORY_FILE.write_text(
        json.dumps(history, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8"
    )

    brief = build_briefing(today, prev_date, prev_values, values, labels, load_events(), source_dates(data), prev_dates_by_item)
    BRIEFING_FILE.write_text(json.dumps(brief, indent=2, ensure_ascii=False), encoding="utf-8")
    patched = remove_index_block()
    patched_usd = patch_usd_delta(snapshots, values, prev_values, prev_dates_by_item)
    patched_sparks = patch_sparklines(snapshots, labels)
    patched_deltas = patch_item_deltas(snapshots, values, today)
    patched_cites = patch_citations()

    print(f"Snapshot {today}: {len(values)} item | sebelumnya: {prev_date or '-'}")
    print(f"Briefing: mode={brief['mode']} | sorotan={len(brief['perubahan'])} | kartu briefing dihapus={'OK' if patched else '-'} | delta USD={'OK' if patched_usd else '-'} | sparkline={patched_sparks} | delta item={patched_deltas} | sitasi={patched_cites}" )


if __name__ == "__main__":
    main()
