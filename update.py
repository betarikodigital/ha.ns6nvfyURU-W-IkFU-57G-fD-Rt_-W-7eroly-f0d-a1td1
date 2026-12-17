#!/usr/bin/env python3
"""
update.py — sinkronkan semua HTML dari data.json (tetap 1 template).

Perbaikan utama vs versi lama:
- Ganti SEMUA format tanggal (ISO, panjang, pendek, "Per ...", "Dicek ...", meta, schema)
- Ganti harga di cards, detail, FAQ, meta description, schema JSON-LD
- Handle kurs (Rp18.421 vs 18432.53) + sembako highlight
- Patch time tags + dateModified + meta description lebih agresif
- Tetap single-template: hanya string/regex replace, tidak generate HTML baru
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IDS = {"antam": "antam1", "ubs": "ubs1", "galeri24": "g24"}
LABELS = {"antam": "Antam", "ubs": "UBS", "galeri24": "Galeri24"}
SKIP = {"privasi", "tentang", "kontak"}
MONTHS = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]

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


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def dates(iso: str) -> list[str]:
    """Return [ISO, '15 Desember 2026', '15 Des 2026']"""
    y, m, d = iso.split("-")
    name = MONTHS[int(m) - 1]
    short = "Agu" if name == "Agustus" else name[:3]
    return [iso, f"{int(d)} {name} {y}", f"{int(d)} {short} {y}"]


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
    """Map old display strings → new display strings for every price key."""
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


def build_date_pairs(old_iso: str | None, new_iso: str | None) -> dict:
    """All common date string variants old → new."""
    if not old_iso or not new_iso or old_iso == new_iso:
        return {}
    pairs = dict(zip(dates(old_iso), dates(new_iso)))

    oy, om, od = old_iso.split("-")
    ny, nm, nd = new_iso.split("-")
    old_short3 = f"{int(od)} {MONTHS[int(om) - 1][:3]} {oy}"
    new_short3 = f"{int(nd)} {MONTHS[int(nm) - 1][:3]} {ny}"
    pairs[old_short3] = new_short3

    # Prefix variants
    for old_d, new_d in list(pairs.items()):
        pairs[f"Per {old_d}"] = f"Per {new_d}"
        pairs[f"per {old_d}"] = f"per {new_d}"
        pairs[f"Dicek {old_d}"] = f"Dicek {new_d}"
        pairs[f"Update {old_d}"] = f"Update {new_d}"
        pairs[f"Pembaruan terakhir: {old_d}"] = f"Pembaruan terakhir: {new_d}"
        pairs[f"berlaku {old_d}"] = f"berlaku {new_d}"
        pairs[f"Berlaku {old_d}"] = f"Berlaku {new_d}"

    return pairs


def patch_time_tags(text: str, iso: str) -> str:
    """Update <time datetime="...">...</time>."""
    label = dates(iso)[1]

    def repl(m):
        return m.group(1) + iso + m.group(2) + label + m.group(3)

    text = re.sub(
        r'(<time class="(?:date )?num" datetime=")[\d-]+(">)[^<]*(</time>)',
        repl,
        text,
    )
    # Broader <time datetime="YYYY-MM-DD">
    text = re.sub(
        r'(<time[^>]*datetime=")[\d-]+("[^>]*>)[^<]*(</time>)',
        repl,
        text,
    )
    return text


def patch_meta_and_schema(text: str, new: dict, latest_iso: str) -> str:
    """Force-update meta description, og tags, and key schema date fields."""
    label = dates(latest_iso)[1]
    short = dates(latest_iso)[2]

    # dateModified in JSON-LD
    text = re.sub(
        r'("dateModified"\s*:\s*")[\d-]+(")',
        rf'\g<1>{latest_iso}\2',
        text,
    )
    text = re.sub(
        r'("temporalCoverage"\s*:\s*")[\d-]+(")',
        rf'\g<1>{latest_iso}\2',
        text,
    )

    # Build a fresh short summary for meta (used in several places)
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

    if summary:
        # meta description (name + property)
        new_desc = f"Per {short}: {summary}. Data dari sumber resmi."
        text = re.sub(
            r'(<meta\s+name="description"\s+content=")[^"]*(")',
            rf'\g<1>{new_desc}\2',
            text,
            flags=re.I,
        )
        text = re.sub(
            r'(<meta\s+property="og:description"\s+content=")[^"]*(")',
            rf'\g<1>{new_desc}\2',
            text,
            flags=re.I,
        )
        text = re.sub(
            r'(<meta\s+name="twitter:description"\s+content=")[^"]*(")',
            rf'\g<1>{new_desc}\2',
            text,
            flags=re.I,
        )

    # Status bar "Update DD Mon YYYY"
    text = re.sub(
        r'(<span class="sb-upd">)Update [^<]*(</span>)',
        rf'\g<1>Update {short}\g<2>',
        text,
    )

    return text


def patch_faq_dates_and_prices(text: str, date_pairs: dict, common: dict) -> str:
    """Extra pass for FAQ answers that embed dates + prices."""
    result = swap(text, date_pairs)
    result = swap(result, common)
    return result


def patch_sembako_page(text: str, old: dict, new: dict, common: dict) -> str:
    old_date = old.get("tanggal_sembako") or old.get("tanggal")
    new_date = new.get("tanggal_sembako") or new.get("tanggal")
    if not new_date:
        return text

    date_pairs = build_date_pairs(old_date, new_date)
    result = swap(text, date_pairs)
    result = patch_time_tags(result, new_date)
    result = re.sub(
        r'("dateModified"\s*:\s*")[\d-]+(")',
        rf'\g<1>{new_date}\2',
        result,
    )

    # Sumber text
    for old_src, new_src in [
        ("Kementerian Perdagangan (SP2KP)", "PIHPS Bank Indonesia"),
        ("SP2KP Kementerian Perdagangan", "PIHPS Bank Indonesia"),
        ("data Kementerian Perdagangan", "data PIHPS Bank Indonesia"),
        ("berdasarkan data Kementerian Perdagangan (SP2KP)", "berdasarkan data PIHPS Bank Indonesia"),
    ]:
        result = result.replace(old_src, new_src)

    result = swap(result, common)
    return result


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    new = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    state = ROOT / "data.last.json"

    if not state.exists():
        state.write_text(json.dumps(new, indent=2, ensure_ascii=False), encoding="utf-8")
        print("Baseline saved → data.last.json")
        return

    old = json.loads(state.read_text(encoding="utf-8"))
    old_harga = old.get("harga") or {}
    new_harga = new.get("harga") or {}

    # --- Date pairs ---
    date_pairs = build_date_pairs(old.get("tanggal"), new.get("tanggal"))
    old_gold = old.get("tanggal_emas") or old.get("tanggal")
    new_gold = new.get("tanggal_emas") or new.get("tanggal")
    gold_dates = build_date_pairs(old_gold, new_gold)
    old_sembako = old.get("tanggal_sembako") or old.get("tanggal")
    new_sembako = new.get("tanggal_sembako") or new.get("tanggal")
    sembako_dates = build_date_pairs(old_sembako, new_sembako)

    # Merge all useful date pairs (latest wins for overlapping keys)
    all_date_pairs = {**date_pairs, **sembako_dates, **gold_dates}

    common = build_common(old_harga, new_harga)

    # Also pull sembako prices into common if they live under new["sembako"]
    old_sembako_h = (old.get("sembako") or {}).get("harga") or {}
    new_sembako_h = (new.get("sembako") or {}).get("harga") or {}
    for k in SEMBAKO_KEYS:
        op = scalar_price(old_sembako_h.get(k) or old_harga.get(k))
        np_ = scalar_price(new_sembako_h.get(k) or new_harga.get(k))
        if op is not None and np_ is not None and op != np_:
            common[rupiah(op)] = rupiah(np_)
            common[str(op)] = str(np_)

    # Kurs special: HTML often shows integer Rp18.421 while data has float
    old_usd = scalar_price(old_harga.get("usd") or (old.get("kurs") or {}).get("usd"))
    new_usd = scalar_price(new_harga.get("usd") or (new.get("kurs") or {}).get("usd"))
    if old_usd is not None and new_usd is not None and old_usd != new_usd:
        common[rupiah(old_usd)] = rupiah(new_usd)
        common[str(old_usd)] = str(new_usd)

    # Latest date for homepage header / meta
    candidates = [new.get("tanggal") or "1970-01-01", new_gold or "1970-01-01"]
    if new_sembako:
        candidates.append(new_sembako)
    latest = max(candidates)

    updated_files = []

    for path in list(ROOT.rglob("*.html")) + [ROOT / "sitemap.xml"]:
        if path.parent.name in SKIP:
            continue
        if not path.exists():
            continue

        text = path.read_text(encoding="utf-8")
        result = text
        page = path.parent.name
        gold_page = page == "harga-emas"
        sembako_page = page == "harga-sembako"
        is_index = path.name == "index.html" and path.parent == ROOT

        # 1) Gold-specific regions first (details blocks)
        for key, brand in IDS.items():
            if key not in old_harga or key not in new_harga:
                continue
            prev, value = old_harga[key], new_harga[key]
            if not isinstance(prev, dict) or not isinstance(value, dict):
                continue
            if "jual" not in prev or "jual" not in value:
                continue
            pairs = {**gold_pairs(prev, value), **gold_dates}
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

        # 2) Raw "p": number in embedded JSON
        for key, value in new_harga.items():
            if key in IDS:
                continue
            if key not in old_harga:
                continue
            prev_n = scalar_price(old_harga[key])
            new_n = scalar_price(value)
            if prev_n is None or new_n is None or prev_n == new_n:
                continue
            result = result.replace(f'"p":{prev_n},', f'"p":{new_n},')
            result = result.replace(f'"p": {prev_n},', f'"p": {new_n},')
            result = result.replace(f'"p":{prev_n}}', f'"p":{new_n}}')
            result = result.replace(f'"p": {prev_n}}}', f'"p": {new_n}}}')

        # 3) Page-type specific date + price swap
        if gold_page:
            result = swap(result, gold_dates)
            result = swap(result, common)
            result = patch_time_tags(result, new_gold)
        elif sembako_page:
            result = patch_sembako_page(result, old, new, common)
        else:
            result = swap(result, all_date_pairs)
            result = swap(result, common)

        # 4) FAQ / long text (extra pass)
        result = patch_faq_dates_and_prices(result, all_date_pairs, common)

        # 5) Homepage: force latest date on time tags + meta/schema
        if is_index:
            result = patch_time_tags(result, latest)
            result = patch_meta_and_schema(result, new, latest)
            # Also force common date pairs one more time for residual "15 Des 2026"
            result = swap(result, all_date_pairs)

        # 6) Any page: light meta/schema date touch
        result = re.sub(
            r'("dateModified"\s*:\s*")[\d-]+(")',
            rf'\g<1>{latest if is_index else (new_gold if gold_page else new_sembako or new.get("tanggal") or latest)}\2',
            result,
        )

        if result != text:
            path.write_text(result, encoding="utf-8")
            updated_files.append(str(path.relative_to(ROOT)))
            print("Updated", path.relative_to(ROOT))

    # Save new baseline
    state.write_text(json.dumps(new, indent=2, ensure_ascii=False), encoding="utf-8")

    if not updated_files:
        print("No HTML changes (data identical or already in sync)")
    else:
        print(f"Done — {len(updated_files)} file(s) updated")


if __name__ == "__main__":
    main()
