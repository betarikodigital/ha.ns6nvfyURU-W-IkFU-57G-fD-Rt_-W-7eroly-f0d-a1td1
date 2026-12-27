#!/usr/bin/env python3
"""
update.py — sinkronkan semua HTML + sitemap dari data.json (tetap 1 template).

"""

import json
import re
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# ----------------------------- Konfigurasi ---------------------------------
# Folder yang TIDAK boleh disentuh swap harga otomatis.
# harga-kartu-pokemon: harga di sana adalah kisaran pasar koleksi (statis per
# edisi riset), bukan data.json — token Rp di sana tidak boleh ikut di-swap.
SKIP = {"harga-kartu-pokemon"}

# Tanggal sejauh ini dari target masih dianggap basi dan ikut dibersihkan.
# Tanggal lebih tua dari ini dianggap tanggal historis (dibiarkan).
STALE_WINDOW_DAYS = 120

# Koreksi tampilan harga yang sudah mentok di HTML — terjadi kalau nilai di
# halaman berbeda dari nilai lama di data.last.json, sehingga chain-replace
# biasa tidak pernah menangkapnya (kasus nyata: kurs USD mentok di Rp18.421
# padahal data.json sudah 18.432,53, karena baseline lama belum punya kunci
# "usd").
# Format: {"Rp<nilai lama yang tampil di halaman>": "<kunci di harga>"}
# Nilai barunya dihitung otomatis dari data.json saat dijalankan.
# Setelah tampilan beres, dict ini boleh dikosongkan.
DISPLAY_FIXES = {
    "Rp18.421": "usd",  # kurs USD — halaman telat, data sudah 18.432,53
}

IDS = {"antam": "antam1", "ubs": "ubs1", "galeri24": "g24"}
LABELS = {"antam": "Antam", "ubs": "UBS", "galeri24": "Galeri24"}

MONTHS = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]
SHORTS = [m[:3] for m in MONTHS]  # Jan Feb ... Agu ... Des

# Halaman kategori -> nama tanggalnya di data.json (lihat category_dates)
PAGE_CATEGORY = {
    "harga-bbm": "bbm",
    "harga-emas": "emas",
    "kurs-dolar": "kurs",
    "harga-sembako": "sembako",
    "tarif-listrik": "listrik",
    "harga-lpg": "lpg",
    "tarif-tol": "tol",
    "harga-iphone-second": "iphone",
    "umr": "umr",
}
# Halaman lain (index.html, kontak, tentang, privasi) -> tanggal terbaru.

SEMBAKO_KEYS = (
    "beras_premium",
    "cabai_rawit_merah",
    "bawang_merah",
    "beras_medium",
    "beras_bawah",
    "cabai_merah_keriting",
    "cabai_merah_besar",
    "cabai_rawit_hijau",
    "bawang_putih",
    "telur_ayam",
    "daging_ayam",
    "daging_sapi",
    "minyak_goreng_curah",
    "minyak_goreng_kemasan",
    "gula_premium",
    "gula_lokal",
)

# --------------------------- Helper harga (lama) ----------------------------


def rupiah(n) -> str:
    return "Rp" + f"{int(round(float(n))):,}".replace(",", ".")


def percent(part, whole) -> str:
    return f"{part / whole * 100:.1f}".replace(".", ",") + "%"


def swap(text: str, pairs: dict) -> str:
    """Safe whole-token replace (longest keys first)."""
    pairs = {a: b for a, b in pairs.items() if a and b and a != b}
    if not pairs:
        return text
    keys = "|".join(re.escape(a) for a in sorted(pairs, key=len, reverse=True))
    pattern = re.compile(r"(?<![\d.,])(?:" + keys + r")(?!\d|[.,]\d)")
    return pattern.sub(lambda m: pairs[m.group(0)], text)


def gold_pairs(old: dict, new: dict) -> dict:
    result = {}
    values = []
    for g in (old, new):
        jual, back = g["jual"], g["buyback"]
        values.append([
            rupiah(jual),
            rupiah(back),
            rupiah(jual - back),
            percent(jual - back, jual),
            percent(back, jual),
            str(jual),
            str(back),
            f"width:{back / jual * 100:.1f}%",
        ])
    for a, b in zip(*values):
        result[a] = b
    return result


def scalar_price(value):
    if isinstance(value, dict):
        for k in ("harga", "jual", "tengah", "p"):
            if k in value and isinstance(value[k], (int, float)):
                return int(round(float(value[k])))
        return None
    if isinstance(value, (int, float)):
        return int(round(float(value)))
    return None


def build_common(old_harga: dict, new_harga: dict) -> dict:
    """Map old display strings -> new display strings for every price key."""
    common = {}
    for key, value in new_harga.items():
        if key not in old_harga:
            continue
        prev = old_harga[key]
        if key in IDS:
            if not isinstance(prev, dict) or not isinstance(value, dict):
                continue
            if "jual" not in prev or "jual" not in value:
                continue
            common[rupiah(prev["jual"])] = rupiah(value["jual"])
            if "buyback" in prev and "buyback" in value:
                common[rupiah(prev["buyback"])] = rupiah(value["buyback"])
        else:
            op = scalar_price(prev)
            np_ = scalar_price(value)
            if op is None or np_ is None:
                continue
            common[rupiah(op)] = rupiah(np_)
            common[str(op)] = str(np_)
            # Also without thousand-separator for raw numbers in schema
            common[f"{op:,}".replace(",", ".")] = f"{np_:,}".replace(",", ".")
    return common


def nested_harga(d: dict) -> dict:
    """Kumpulkan harga dari struktur nested data.json:
    listrik.harga (R-2/R-3), tol.harga (semua rute), lpg.harga, sembako.harga.
    Kunci diberi prefiks agar tidak tabrakan dengan harga top-level."""
    out = {}
    if not isinstance(d, dict):
        return out
    for section in ("listrik", "tol", "lpg", "sembako"):
        sec = d.get(section)
        if not isinstance(sec, dict):
            continue
        sh = sec.get("harga")
        if not isinstance(sh, dict):
            continue
        for k, v in sh.items():
            if isinstance(v, (int, float)):
                out[f"{section}.{k}"] = v
    return out


def fmt_jt(v) -> str:
    """Format tampilan juta di beranda: 5.5 -> 'Rp5,5 jt' (selalu 1 desimal)."""
    return "Rp" + f"{float(v):.1f}".replace(".", ",") + " jt"


def iphone_pairs(old_iphone, new_iphone) -> dict:
    """Pasangan tampilan harga iPhone bekas untuk chain-replace beranda.
    Format yang dipasangkan: 'RpX,Y jt' dan rupiah penuh (Rp5.500.000)
    untuk low/mid/high tiap model+storage."""
    def index(ip):
        out = {}
        if not isinstance(ip, dict):
            return out
        for m in ip.get("models") or []:
            for var in m.get("variants") or []:
                vals = {k: var[k] for k in ("low", "mid", "high")
                        if isinstance(var.get(k), (int, float))}
                if vals:
                    out[(m.get("name"), var.get("storage"))] = vals
        return out

    pairs = {}
    for key, old_vals in index(old_iphone).items():
        new_vals = index(new_iphone).get(key)
        if not new_vals:
            continue
        for kind in ("low", "mid", "high"):
            a, b = old_vals.get(kind), new_vals.get(kind)
            if a is None or b is None or a == b:
                continue
            for x, y in ((fmt_jt(a), fmt_jt(b)),
                         (rupiah(a * 1_000_000), rupiah(b * 1_000_000))):
                if x in pairs and pairs[x] != y:
                    print(f"[WARN] pasangan iPhone konflik {x!r}: "
                          f"{pairs[x]!r} vs {y!r} — pakai yang pertama")
                    continue
                pairs[x] = y
    return pairs


def patch_iphone_page(text: str, new_iphone: dict) -> str:
    """Regenerasi blok data `var G = [...]` di halaman iPhone dari data.json
    supaya 'edit data.json -> jalankan update.py' benar-benar menyegarkan halaman."""
    def num(v):
        f = float(v)
        return int(f) if f == int(f) else f

    rows = []
    for m in (new_iphone or {}).get("models") or []:
        vars_ = []
        for v in m.get("variants") or []:
            if not all(isinstance(v.get(k), (int, float)) for k in ("low", "mid", "high")):
                continue
            vars_.append(f'[{json.dumps(v["storage"])},{num(v["low"])},'
                         f'{num(v["mid"])},{num(v["high"])}]')
        if vars_:
            rows.append(f'  [{json.dumps(m["gen"])},{json.dumps(m["name"])},'
                        f'[{",".join(vars_)}]]')
    if not rows:
        return text
    block = "var G = [\n" + ",\n".join(rows) + "\n];"
    rx = re.compile(r"var G = \[.*?\n\];", re.S)
    if not rx.search(text):
        print("[WARN] blok 'var G' tidak ditemukan di halaman iPhone — dilewati")
        return text
    return rx.sub(lambda m: block, text, count=1)


# --------------------- UMR / UMP / UMK (baru) -------------------------------


def umr_pct(harga, lampau):
    """Persentase kenaikan; None jika tidak bisa dihitung."""
    try:
        if not lampau or float(lampau) <= 0 or float(harga) == float(lampau):
            return None
        return (float(harga) - float(lampau)) / float(lampau) * 100.0
    except (TypeError, ValueError):
        return None


def umr_pct_label(pct) -> str:
    """7.1 -> '+7,1%' ; 8.01 -> '+8,01%' (koma desimal, nol berlebih dibuang)."""
    s = f"{abs(pct):.2f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"+{s}%"


def _umr_delta(e: dict) -> str:
    """Label kenaikan untuk baris ringkasan (span .d)."""
    if e.get("pending"):
        return '<span class="d">—</span>'
    pct = e.get("naik_pct")
    if pct is None and e.get("lampau"):
        pct = umr_pct(e.get("harga"), e.get("lampau"))
    if pct is None and not e.get("lampau"):
        return ""
    if pct is None:  # lampau == harga
        return '<span class="d">tetap</span>'
    return f'<span class="d dn">{umr_pct_label(pct)}</span>'


def _umr_delta_long(e: dict) -> str:
    """Label kenaikan lengkap untuk blok detail (dl dd)."""
    if e.get("pending"):
        return "Belum ditetapkan"
    pct = e.get("naik_pct")
    lampau = e.get("lampau")
    harga = e.get("harga")
    if pct is None and lampau:
        pct = umr_pct(harga, lampau)
    if pct is None:
        return "—"
    if not lampau:
        return umr_pct_label(pct)
    if float(harga) == float(lampau):
        return "Tetap (0%)"
    return f"+{rupiah(float(harga) - float(lampau))} ({umr_pct_label(pct)})"


def render_umr_row(kind: str, e: dict, dicek: str) -> str:
    """Satu baris <details> UMP atau UMK dari entri data.json (umr.ump/umr.umk)."""
    eid = f"{kind}-{e['id']}"
    nama = e.get("nama") or e["id"].replace("-", " ").title()
    harga = int(round(float(e["harga"])))
    lampau = e.get("lampau")
    small_bits = []
    if kind == "umk":
        if e.get("prov"):
            small_bits.append(e["prov"])
        if lampau:
            small_bits.append(f"UMK 2026: {rupiah(lampau)}")
    else:
        if lampau:
            small_bits.append(f"UMP 2026: {rupiah(lampau)}")
        if e.get("pending"):
            small_bits = ["UMP 2026 — SK 2027 belum terbit"]
    small = (" · ".join(small_bits)) if small_bits else "per bulan"
    dl_rows = []
    dl_rows.append(("UMP 2027" if kind == "ump" else "UMK 2027",
                    f'<dd class="num">{rupiah(harga)}</dd>'))
    if kind == "umk" and e.get("prov"):
        dl_rows.append(("Provinsi", f"<dd>{e['prov']}</dd>"))
    if lampau:
        dl_rows.append(("UMP 2026" if kind == "ump" else "UMK 2026",
                        f'<dd class="num">{rupiah(lampau)}</dd>'))
    dl_rows.append(("Kenaikan", f'<dd class="num">{_umr_delta_long(e)}</dd>'))
    dl_rows.append(("Berlaku", "<dd>1 Januari 2027</dd>"))
    dl_html = "".join(f"<dt>{k}</dt>{v}" for k, v in dl_rows)
    catatan = f"<p>{e['catatan']}</p>" if e.get("catatan") else ""
    return (
        f'<details class="it" id="{eid}">\n'
        f'  <summary class="rw">\n'
        f'    <span class="n">\n'
        f'      <b class="nm">{nama}</b>\n'
        f'      <small>{small}</small>\n'
        f'    </span>\n'
        f'    <span class="p num"><span class="pr">{rupiah(harga)}</span>{_umr_delta(e)}</span>\n'
        f'    <svg class="chev" aria-hidden="true"><use href="#ic-chev"/></svg>\n'
        f'  </summary>\n'
        f'  <div class="dt">\n'
        f'    <dl>{dl_html}</dl>\n'
        f'    {catatan}\n'
        f'    <p class="note">Dicek {dicek} · Sumber: SK Gubernur (Kemnaker)</p>\n'
        f'  </div>\n'
        f'</details>'
    )


def render_umr_blocks(umr: dict) -> dict:
    """Seluruh blok dinamis halaman /umr/ dari data.json.
    Mengembalikan dict kosong bila data tidak layak."""
    ump = [e for e in (umr or {}).get("ump") or [] if isinstance(e, dict) and "harga" in e]
    umk = [e for e in (umr or {}).get("umk") or [] if isinstance(e, dict) and "harga" in e]
    if not ump:
        return {}
    tgl = valid_iso(umr.get("tanggal")) or "2026-12-17"
    dicek = long_label(tgl)
    short = short_label(tgl)
    tahun = umr.get("tahun") or 2027

    ump_aktif = [e for e in ump if not e.get("pending")]
    ump_pending = [e for e in ump if e.get("pending")]
    top_ump = ump_aktif[0] if ump_aktif else None
    top_umk = umk[0] if umk else None
    lonjakan = None
    for e in ump_aktif:
        p = umr_pct(e.get("harga"), e.get("lampau"))
        if p and (lonjakan is None or p > lonjakan[1]):
            lonjakan = (e, p)

    # --- Jawaban singkat ---
    parts = []
    if top_ump:
        parts.append(f"UMP {top_ump['nama']} {tahun} <b>{rupiah(top_ump['harga'])}</b>")
    if top_umk:
        parts.append(f"UMK tertinggi: {top_umk['nama']} <b>{rupiah(top_umk['harga'])}</b>")
    if lonjakan:
        parts.append(f"kenaikan terbesar: {lonjakan[0]['nama']} {umr_pct_label(lonjakan[1])}")
    answer = (
        '<div class="answer">\n'
        '  <b>Jawaban singkat:</b> ' + ", ".join(parts) +
        f". UMR adalah istilah lama — sekarang resminya UMP (provinsi) dan "
        "UMK (kabupaten/kota). Semua berlaku 1 Januari 2027.\n"
        '</div>'
    )

    ump_rows = "\n\n".join(render_umr_row("ump", e, dicek) for e in ump)
    umk_rows = "\n\n".join(render_umr_row("umk", e, dicek) for e in umk)

    # --- ItemList JSON-LD ---
    items = []
    pos = 0
    for kind, rows in (("ump", ump), ("umk", umk)):
        label = "UMP" if kind == "ump" else "UMK"
        for e in rows:
            pos += 1
            items.append(
                '{"@type":"ListItem","position":%d,"name":"%s %s %s: %s per bulan",'
                '"url":"https://tarifharga.com/umr/#%s-%s"}' % (
                    pos, label, e.get("nama"), tahun, rupiah(int(round(float(e["harga"])))),
                    kind, e["id"]))
    itemlist = ('{"@context":"https://schema.org","@type":"ItemList",'
                '"itemListElement":[' + ",".join(items) + "]}")

    # --- Kartu cepat beranda ---
    # Dihapus dari beranda: UMP/UMK adalah upah tahunan, bukan harga harian,
    # jadi tidak ditempatkan di area harga utama. Datanya tetap tampil di
    # kelompok UMR pada daftar beranda dan di halaman /umr/.
    card = ""

    # --- Meta description ---
    desc_bits = []
    if top_ump:
        pct = umr_pct(top_ump.get("harga"), top_ump.get("lampau"))
        naik = f" naik {umr_pct_label(pct)}" if pct else ""
        desc_bits.append(f"UMP {top_ump['nama']} {tahun} {rupiah(top_ump['harga'])}{naik}")
    if top_umk:
        desc_bits.append(f"UMK tertinggi {top_umk['nama']} {rupiah(top_umk['harga'])}")
    desc = (f"Per {short}: " + ", ".join(desc_bits) +
            f". Daftar UMP 38 provinsi & UMK kota besar {tahun}.")

    return {
        "answer": answer,
        "ump_rows": ump_rows,
        "umk_rows": umk_rows,
        "itemlist": ('<script type="application/ld+json">' + itemlist + "</script>"),
        "card": card,
        "meta": desc,
        "dicek": dicek,
    }


def _umr_between(text: str, start: str, end: str, content: str):
    pat = re.compile(re.escape(start) + r"\s*.*?\s*" + re.escape(end), re.S)
    if not pat.search(text):
        return text
    return pat.sub(start + "\n" + content + "\n" + end, text, count=1)


def umr_pairs(old_umr, new_umr) -> dict:
    """Pasangan harga UMR/UMP/UMK lama -> baru untuk chain-replace teks
    statis di luar blok regenerasi (mis. FAQ halaman /umr/)."""
    def index(umr):
        out = {}
        for kind in ("ump", "umk"):
            for e in (umr or {}).get(kind) or []:
                if isinstance(e, dict) and e.get("id"):
                    out[(kind, e["id"])] = e.get("harga")
        return out

    pairs = {}
    for key, old_v in index(old_umr).items():
        new_v = index(new_umr).get(key)
        if old_v is None or new_v is None or old_v == new_v:
            continue
        pairs[rupiah(old_v)] = rupiah(new_v)
    return pairs


def patch_umr_page(text: str, umr: dict) -> str:
    """Segarkan semua blok bertanda UMR di sebuah halaman (aman dipanggil
    untuk halaman mana pun: tanpa penanda -> tidak ada perubahan).
    Meta description hanya disentuh di halaman /umr/ (ada penanda ANSWER)."""
    blocks = render_umr_blocks(umr)
    if not blocks:
        if (umr or {}).get("ump"):
            print("[WARN] data umr tidak valid — halaman UMR dilewati")
        return text
    is_umr_page = "<!-- UMR:ANSWER:START -->" in text
    text = _umr_between(text, "<!-- UMR:ANSWER:START -->", "<!-- UMR:ANSWER:END -->",
                        blocks["answer"])
    text = _umr_between(text, "<!-- UMR:UMP:START -->", "<!-- UMR:UMP:END -->",
                        blocks["ump_rows"])
    text = _umr_between(text, "<!-- UMR:UMK:START -->", "<!-- UMR:UMK:END -->",
                        blocks["umk_rows"])
    text = _umr_between(text, "<!-- UMR:LD:START -->", "<!-- UMR:LD:END -->",
                        blocks["itemlist"])
    text = _umr_between(text, "<!-- UMR:CARD:START -->", "<!-- UMR:CARD:END -->",
                        blocks["card"])
    if is_umr_page:
        for pat in (r'(<meta\s+name="description"\s+content=")[^"]*(")',
                    r'(<meta\s+property="og:description"\s+content=")[^"]*(")',
                    r'(<meta\s+name="twitter:description"\s+content=")[^"]*(")'):
            text = re.sub(pat, lambda m: m.group(1) + blocks["meta"] + m.group(2),
                          text, flags=re.I)
    return text


# --------------------------- Helper tanggal (baru) ---------------------------


def valid_iso(x) -> str:
    """Kembalikan string tanggal ISO valid, atau '' jika rusak/kosong."""
    s = str(x or "").strip()[:10]
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        try:
            date.fromisoformat(s)
            return s
        except ValueError:
            return ""
    return ""


def long_label(iso: str) -> str:
    y, m, d = (int(p) for p in iso.split("-"))
    return f"{d} {MONTHS[m - 1]} {y}"


def short_label(iso: str) -> str:
    y, m, d = (int(p) for p in iso.split("-"))
    return f"{d} {SHORTS[m - 1]} {y}"


M2N_LONG = {name: i + 1 for i, name in enumerate(MONTHS)}
M2N_SHORT = {name: i + 1 for i, name in enumerate(SHORTS)}

# Pola tanggal: panjang, pendek, ISO. Lookaround mencegah salah sambung
# (mis. "2026-12-16" di dalam URL tidak tersentuh).
RE_DATE_LONG = re.compile(
    r"\b(\d{1,2}) (" + "|".join(MONTHS) + r") (\d{4})\b")
RE_DATE_SHORT = re.compile(
    r"\b(\d{1,2}) (" + "|".join(SHORTS) + r") (\d{4})\b")
RE_DATE_ISO = re.compile(
    r"(?<![\w/-])(\d{4})-(\d{2})-(\d{2})(?![\w/-])")


def _sweep_kind(target: date, lo: date, hi: date, kind: str, counter: list):
    """Buat fungsi pengganti untuk satu format tanggal."""
    t_long = f"{target.day} {MONTHS[target.month - 1]} {target.year}"
    t_short = f"{target.day} {SHORTS[target.month - 1]} {target.year}"
    t_iso = target.isoformat()

    def repl(m):
        if kind == "iso":
            y, mo, dd = int(m.group(1)), int(m.group(2)), int(m.group(3))
        else:
            dd, mo, y = int(m.group(1)), M2N_LONG.get(m.group(2)) or M2N_SHORT[m.group(2)], int(m.group(3))
        try:
            d0 = date(y, mo, dd)
        except ValueError:
            return m.group(0)  # tanggal tidak valid (mis. "32 Desember") -> biarkan
        if lo <= d0 <= hi and d0 != target:
            counter[0] += 1
            if kind == "long":
                return t_long
            if kind == "short":
                return t_short
            return t_iso
        return m.group(0)  # di luar jendela (tanggal historis) -> biarkan

    return repl


def sweep_dates(text: str, target_iso: str, window_days: int = STALE_WINDOW_DAYS):
    """Ganti SEMUA tanggal basi (dalam jendela) menjadi target,
    dengan format yang sama. Mengembalikan (teks_baru, jumlah_bersih)."""
    y, m, d = (int(p) for p in target_iso.split("-"))
    target = date(y, m, d)
    lo = target - timedelta(days=window_days)
    hi = target + timedelta(days=2)
    counter = [0]
    text = RE_DATE_LONG.sub(_sweep_kind(target, lo, hi, "long", counter), text)
    text = RE_DATE_SHORT.sub(_sweep_kind(target, lo, hi, "short", counter), text)
    text = RE_DATE_ISO.sub(_sweep_kind(target, lo, hi, "iso", counter), text)
    return text, counter[0]


def category_dates(d: dict) -> dict:
    """Tanggal per kategori dari data.json (dengan fallback berjenjang)."""
    def first(*vals):
        for v in vals:
            v = valid_iso(v)
            if v:
                return v
        return ""

    kurs = d.get("kurs") or {}
    sem = d.get("sembako") or {}
    lis = d.get("listrik") or {}
    lpg = d.get("lpg") or {}
    tol = d.get("tol") or {}
    ip = d.get("iphone") or {}
    um = d.get("umr") or {}
    umum = valid_iso(d.get("tanggal"))

    return {
        "umum": umum,
        "bbm": first(d.get("bbm_update")),
        "emas": first(d.get("tanggal_emas")),
        "kurs": first(kurs.get("diperbarui"), kurs.get("tanggal_kurs"),
                      d.get("tanggal_kurs")),
        "sembako": first(d.get("tanggal_sembako"), sem.get("tanggal"),
                         sem.get("diperbarui")),
        "listrik": first(d.get("tanggal_listrik"), lis.get("tanggal"),
                         lis.get("diperbarui")),
        "lpg": first(d.get("tanggal_lpg"), lpg.get("tanggal"),
                     lpg.get("diperbarui")),
        "tol": first(d.get("tanggal_tol"), tol.get("tanggal"),
                    tol.get("diperbarui"), tol.get("updated")),
        "iphone": first(ip.get("tanggal")),
        "umr": first(d.get("tanggal_umr"), um.get("tanggal"),
                     um.get("diperbarui")),
    }


def page_target(cdates: dict, page: str, latest: str) -> str:
    """Tanggal target sebuah halaman (folder)."""
    if page in PAGE_CATEGORY:
        return cdates.get(PAGE_CATEGORY[page]) or latest
    return latest  # index.html, kontak, tentang, privasi


# ------------------------- Patch meta homepage (lama) ------------------------


def patch_meta_description(text: str, new: dict, latest_iso: str) -> str:
    """Bangun ulang meta description homepage dari harga terbaru."""
    short = short_label(latest_iso)
    h = new.get("harga") or {}
    antam = h.get("antam") or {}
    usd = scalar_price(h.get("usd") or (new.get("kurs") or {}).get("usd"))
    pertalite = scalar_price(h.get("pertalite"))
    pertamax = scalar_price(h.get("pertamax"))
    antam_jual = scalar_price(antam.get("jual")) if isinstance(antam, dict) else None

    parts = []
    if pertalite:
        parts.append(f"Pertalite {rupiah(pertalite)}")
    if pertamax:
        parts.append(f"Pertamax {rupiah(pertamax)}")
    if antam_jual:
        parts.append(f"emas Antam 1 gram {rupiah(antam_jual)}")
    if usd:
        parts.append(f"USD {rupiah(usd)}")
    summary = ", ".join(parts) if parts else ""
    if not summary:
        return text
    new_desc = f"Per {short}: {summary}. Data dari sumber resmi."
    text = re.sub(
        r'(<meta\s+name="description"\s+content=")[^"]*(")',
        rf'\g<1>{new_desc}\2', text, flags=re.I)
    text = re.sub(
        r'(<meta\s+property="og:description"\s+content=")[^"]*(")',
        rf'\g<1>{new_desc}\2', text, flags=re.I)
    text = re.sub(
        r'(<meta\s+name="twitter:description"\s+content=")[^"]*(")',
        rf'\g<1>{new_desc}\2', text, flags=re.I)
    return text


def patch_sembako_sources(text: str) -> str:
    for old_src, new_src in [
        ("Kementerian Perdagangan (SP2KP)", "PIHPS Bank Indonesia"),
        ("SP2KP Kementerian Perdagangan", "PIHPS Bank Indonesia"),
        ("data Kementerian Perdagangan", "data PIHPS Bank Indonesia"),
        ("berdasarkan data Kementerian Perdagangan (SP2KP)",
         "berdasarkan data PIHPS Bank Indonesia"),
    ]:
        text = text.replace(old_src, new_src)
    return text


def patch_sitemap(text: str, page_dates: dict, latest: str) -> str:
    """Set <lastmod> tiap URL sitemap sesuai tanggal halamannya."""
    re_url = re.compile(
        r"(<loc>)([^<]+)(</loc>\s*<lastmod>)([\d-]+)(</lastmod>)", re.S)

    def repl(m):
        path = m.group(2).rstrip("/")
        iso = ""
        if path:
            # BARU: cocokkan SEMUA segmen URL (harga-sembako/jawa-timur ->
            # pakai tanggal kategori sembako), bukan cuma segmen terakhir.
            for seg in path.split("/"):
                if seg in page_dates:
                    iso = page_dates[seg]
                    break
        if not iso:
            iso = latest
        return m.group(1) + m.group(2) + m.group(3) + iso + m.group(5)

    return re_url.sub(repl, text)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main():
    new = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    state = ROOT / "data.last.json"

    old = None
    if state.exists():
        try:
            old = json.loads(state.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            old = None

    old_harga = (old or {}).get("harga") or {}
    new_harga = new.get("harga") or {}

    # --- Tanggal target per kategori ---
    cdates = category_dates(new)
    all_dates = [v for v in cdates.values() if v]
    if not all_dates:
        print("[GAGAL] Tidak ada tanggal valid di data.json — tidak ada yang diubah.")
        return
    latest = max(all_dates)

    # --- Pasangan harga lama -> baru (chain-replace, perilaku lama) ---
    common = build_common(old_harga, new_harga)

    # Koreksi tampilan yang mentok (nilai di halaman != nilai lama di data)
    for stale_display, key in DISPLAY_FIXES.items():
        target_price = scalar_price(new_harga.get(key))
        if target_price is None:
            continue
        fresh = rupiah(target_price)
        if stale_display != fresh:
            common[stale_display] = fresh
            print(f"[INFO] Koreksi tampilan {key}: {stale_display} -> {fresh}")

    old_sembako_h = (old or {}).get("sembako") or {}
    new_sembako_h = new.get("sembako") or {}
    old_sem_h = (old_sembako_h.get("harga") or {}) if isinstance(old_sembako_h, dict) else {}
    new_sem_h = (new_sembako_h.get("harga") or {}) if isinstance(new_sembako_h, dict) else {}
    for k in SEMBAKO_KEYS:
        op = scalar_price(old_sem_h.get(k) or old_harga.get(k))
        np_ = scalar_price(new_sem_h.get(k) or new_harga.get(k))
        if op is not None and np_ is not None and op != np_:
            common[rupiah(op)] = rupiah(np_)
            common[str(op)] = str(np_)

    # Kurs: HTML sering menampilkan bilangan bulat, data berupa desimal
    old_usd = scalar_price(old_harga.get("usd") or ((old or {}).get("kurs") or {}).get("usd"))
    new_usd = scalar_price(new_harga.get("usd") or (new.get("kurs") or {}).get("usd"))
    if old_usd is not None and new_usd is not None and old_usd != new_usd:
        common[rupiah(old_usd)] = rupiah(new_usd)
        common[str(old_usd)] = str(new_usd)

    # --- BARU: harga nested (listrik R-2/R-3, semua rute tol, LPG, sembako) ---
    nested_old = nested_harga(old or {})
    nested_new = nested_harga(new)
    for key, val in nested_new.items():
        if key not in nested_old:
            continue
        op = scalar_price(nested_old[key])
        np_ = scalar_price(val)
        if op is None or np_ is None or op == np_:
            continue
        for a, b in ((rupiah(op), rupiah(np_)), (str(op), str(np_)),
                     (f"{op:,}".replace(",", "."), f"{np_:,}".replace(",", "."))):
            if a in common and common[a] != b:
                print(f"[WARN] pasangan konflik {a!r}: {common[a]!r} vs {b!r} — pakai yang pertama")
                continue
            common[a] = b

    # --- BARU: harga iPhone bekas (format tampilan beranda) ---
    for a, b in iphone_pairs((old or {}).get("iphone"), new.get("iphone")).items():
        if a in common and common[a] != b:
            print(f"[WARN] pasangan iPhone konflik {a!r}: {common[a]!r} vs {b!r} — pakai yang pertama")
            continue
        common[a] = b

    # --- BARU: harga UMR/UMP/UMK (teks statis FAQ di luar blok regenerasi) ---
    for a, b in umr_pairs((old or {}).get("umr"), new.get("umr")).items():
        if a in common and common[a] != b:
            print(f"[WARN] pasangan UMR konflik {a!r}: {common[a]!r} vs {b!r} — pakai yang pertama")
            continue
        common[a] = b

    # Gabungan harga untuk penggantian angka "p" mentah di JSON tersemat
    merged_harga = dict(new_harga)
    merged_harga.update(nested_new)

    # --- Proses semua halaman ---
    report = []
    html_paths = [p for p in ROOT.rglob("*.html") if p.parent.name not in SKIP]

    for path in html_paths:
        page = "" if path.parent == ROOT else path.parent.name
        # BARU: halaman sub-kategori per wilayah (mis. harga-sembako/jawa-
        # timur/, harga-bbm/batam/) dimiliki generate_wilayah.py — dilewati
        # supaya tanggal & harganya tidak diutak-atik chain-replace/sweep.
        if path.parent != ROOT and path.parent.parent != ROOT:
            continue
        is_index = path.name == "index.html" and path.parent == ROOT
        target = page_target(cdates, page, latest)
        if not target:
            continue

        text = path.read_text(encoding="utf-8")
        result = text

        # 1) Blok khusus emas (details, JSON-LD per merek) — harga + spread
        for key, brand in IDS.items():
            if key not in old_harga or key not in new_harga:
                continue
            prev, value = old_harga[key], new_harga[key]
            if not isinstance(prev, dict) or not isinstance(value, dict):
                continue
            if "jual" not in prev or "jual" not in value:
                continue
            pairs = gold_pairs(prev, value)
            if not pairs:
                continue
            regions = [
                rf'<details class="it" id="{brand}".*?</details>',
                rf'"id"\s*:\s*"{brand}"[^}}]*\}}',
                rf"[Hh]arga emas {LABELS[key]} 1 gram Rp[\d.]+[^<\"]*?buyback Rp[\d.]+",
            ]
            for region in regions:
                result = re.sub(
                    region,
                    lambda m, p=pairs: swap(m.group(0), p),
                    result,
                    flags=re.S,
                )

        # 2) Angka "p" mentah di JSON tersemat (harga top-level + nested)
        for key, value in merged_harga.items():
            if key in IDS:
                continue
            prev_raw = old_harga.get(key)
            if prev_raw is None:
                prev_raw = nested_old.get(key)
            if prev_raw is None:
                continue
            prev_n = scalar_price(prev_raw)
            new_n = scalar_price(value)
            if prev_n is None or new_n is None or prev_n == new_n:
                continue
            result = result.replace(f'"p":{prev_n},', f'"p":{new_n},')
            result = result.replace(f'"p": {prev_n},', f'"p": {new_n},')
            result = result.replace(f'"p":{prev_n}}}', f'"p":{new_n}}}')
            result = result.replace(f'"p": {prev_n}}}', f'"p": {new_n}}}')

        # 3) Harga umum (cards, detail, FAQ, meta, schema)
        result = swap(result, common)

        # 4) Halaman sembako + beranda: perbaiki teks sumber
        if page in ("harga-sembako", ""):  # "" = index.html (beranda)
            result = patch_sembako_sources(result)

        # 4b) BARU: halaman iPhone — regenerasi blok data var G dari data.json
        if page == "harga-iphone-second":
            result = patch_iphone_page(result, new.get("iphone") or {})

        # 4c) BARU: halaman UMR + kartu cepat beranda — regenerasi dari data.json
        if page in ("umr", ""):
            result = patch_umr_page(result, new.get("umr") or {})

        # 5) Homepage: meta description dari harga terbaru
        if is_index:
            result = patch_meta_description(result, new, latest)

        # 6) SWEEP TANGGAL: paksa semua tanggal -> tanggal target halaman
        result, n_fixed = sweep_dates(result, target)
        n_total = (len(RE_DATE_LONG.findall(result))
                   + len(RE_DATE_SHORT.findall(result))
                   + len(RE_DATE_ISO.findall(result)))

        if result != text:
            path.write_text(result, encoding="utf-8")
            report.append((str(path.relative_to(ROOT)), target, n_fixed, n_total))
        else:
            report.append((str(path.relative_to(ROOT)), target, 0, n_total))

    # --- Sitemap: lastmod per halaman ---
    sitemap = ROOT / "sitemap.xml"
    if sitemap.exists():
        text = sitemap.read_text(encoding="utf-8")
        page_dates = {"": latest}
        for folder, cat in PAGE_CATEGORY.items():
            page_dates[folder] = cdates.get(cat) or latest
        result = patch_sitemap(text, page_dates, latest)
        if result != text:
            sitemap.write_text(result, encoding="utf-8")
            print(f"Updated sitemap.xml (lastmod per halaman)")
        else:
            print("sitemap.xml sudah sinkron")

    # --- Simpan baseline + hidupkan lagi field `tanggal` yang beku ---
    new["tanggal"] = latest
    (ROOT / "data.json").write_text(
        json.dumps(new, indent=2, ensure_ascii=False), encoding="utf-8")
    state.write_text(
        json.dumps(new, indent=2, ensure_ascii=False), encoding="utf-8")

    # --- Laporan ---
    print(f"\nTanggal terbaru (latest): {latest} — {long_label(latest)}")
    print(f"{'halaman':<34} {'target':<12} {'dibersihkan':<12} total_tanggal")
    changed = 0
    for name, target, n_fixed, n_total in report:
        flag = "OK " if n_fixed == 0 else "FIX"
        print(f"{flag} {name:<31} {target:<12} {n_fixed:<12} {n_total}")
        changed += n_fixed
    if changed:
        print(f"\nDone — {changed} tanggal basi dibersihkan.")
    else:
        print("\nSemua tanggal sudah sinkron — tidak ada yang perlu diubah.")


if __name__ == "__main__":
    main()
