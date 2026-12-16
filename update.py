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


def dates(iso):
    y, m, d = iso.split("-")
    name = MONTHS[int(m) - 1]
    short = "Agu" if name == "Agustus" else name[:3]
    return [iso, f"{int(d)} {name} {y}", f"{int(d)} {short} {y}"]


def rupiah(n):
    return "Rp" + f"{int(n):,}".replace(",", ".")


def percent(part, whole):
    return f"{part / whole * 100:.1f}".replace(".", ",") + "%"


def swap(text, pairs):
    pairs = {a: b for a, b in pairs.items() if a != b}
    if not pairs:
        return text
    keys = "|".join(re.escape(a) for a in sorted(pairs, key=len, reverse=True))
    pattern = re.compile(r"(?<![\d.,])(?:" + keys + r")(?!\d|[.,]\d)")
    return pattern.sub(lambda m: pairs[m.group(0)], text)


def gold_pairs(old, new):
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
                return int(value[k])
        return None
    if isinstance(value, (int, float)):
        return int(value)
    return None


def build_common(old_harga, new_harga):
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
        else:
            op, np_ = scalar_price(prev), scalar_price(value)
            if op is None or np_ is None:
                continue
            common[rupiah(op)] = rupiah(np_)
            common[str(op)] = str(np_)
    return common


def patch_time_tags(text, iso):
    label = dates(iso)[1]

    def repl(m):
        return m.group(1) + iso + m.group(2) + label + m.group(3)

    return re.sub(
        r'(<time class="(?:date )?num" datetime=")[\d-]+(">)[^<]*(</time>)',
        repl,
        text,
    )


def patch_sembako_page(text, old, new):
    old_date = old.get("tanggal_sembako") or old.get("tanggal")
    new_date = new.get("tanggal_sembako") or new.get("tanggal")
    if not new_date:
        return text

    date_pairs = dict(zip(dates(old_date), dates(new_date))) if old_date else {}
    if old_date and new_date:
        oy, om, od = old_date.split("-")
        ny, nm, nd = new_date.split("-")
        old_short = f"{int(od)} {MONTHS[int(om) - 1][:3]} {oy}"
        new_short = f"{int(nd)} {MONTHS[int(nm) - 1][:3]} {ny}"
        date_pairs[old_short] = new_short
        date_pairs[f"Per {old_short}"] = f"Per {new_short}"
        date_pairs[f"per {dates(old_date)[1]}"] = f"per {dates(new_date)[1]}"
        date_pairs[f"Per {dates(old_date)[1]}"] = f"Per {dates(new_date)[1]}"
        date_pairs[f"Dicek {dates(old_date)[1]}"] = f"Dicek {dates(new_date)[1]}"

    result = swap(text, date_pairs)
    result = patch_time_tags(result, new_date)
    result = re.sub(
        r'("dateModified":")[\d-]+(")',
        rf'\g<1>{new_date}\2',
        result,
    )

    result = result.replace(
        "Kementerian Perdagangan (SP2KP)",
        "PIHPS Bank Indonesia",
    )
    result = result.replace(
        "SP2KP Kementerian Perdagangan",
        "PIHPS Bank Indonesia",
    )
    result = result.replace(
        "data Kementerian Perdagangan",
        "data PIHPS Bank Indonesia",
    )

    return result


def main():
    new = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    state = ROOT / "data.last.json"
    if not state.exists():
        state.write_text(json.dumps(new, indent=2), encoding="utf-8")
        print("Baseline saved")
        return

    old = json.loads(state.read_text(encoding="utf-8"))
    old_harga = old.get("harga") or {}
    new_harga = new.get("harga") or {}

    date_pairs = dict(zip(dates(old["tanggal"]), dates(new["tanggal"])))
    old_gold = old.get("tanggal_emas", old["tanggal"])
    new_gold = new.get("tanggal_emas", new["tanggal"])
    gold_dates = dict(zip(dates(old_gold), dates(new_gold)))

    common = build_common(old_harga, new_harga)

    for path in list(ROOT.rglob("*.html")) + [ROOT / "sitemap.xml"]:
        if path.parent.name in SKIP:
            continue
        text = path.read_text(encoding="utf-8")
        result = text
        page = path.parent.name
        gold_page = page == "harga-emas"
        sembako_page = page == "harga-sembako"

        if gold_page:
            result = swap(result, gold_dates)

        if sembako_page:
            result = patch_sembako_page(result, old, new)

        for key, brand in IDS.items():
            if key not in old_harga or key not in new_harga:
                continue
            prev, value = old_harga[key], new_harga[key]
            if not isinstance(prev, dict) or not isinstance(value, dict):
                continue
            pairs = {**gold_pairs(prev, value), **gold_dates}
            regions = [
                rf'<details class="it" id="{brand}".*?</details>',
                rf'"id":"{brand}"[^}}]*\}}',
                rf"[Hh]arga emas {LABELS[key]} 1 gram Rp[\d.]+[^<\"]*?buyback Rp[\d.]+",
            ]
            for region in regions:
                result = re.sub(
                    region,
                    lambda m, p=pairs: swap(m.group(0), p),
                    result,
                    flags=re.S,
                )

        for key, value in new_harga.items():
            if key in IDS:
                continue
            if key not in old_harga:
                continue
            prev_n = scalar_price(old_harga[key])
            new_n = scalar_price(value)
            if prev_n is None or new_n is None:
                continue
            result = result.replace(f'"p":{prev_n},', f'"p":{new_n},')
            result = result.replace(f'"p": {prev_n},', f'"p": {new_n},')

        if gold_page:
            result = swap(result, common)
        elif sembako_page:
            result = swap(result, common)
        else:
            result = swap(result, {**common, **date_pairs})

        if path.name == "index.html" and path.parent == ROOT:
            candidates = [new["tanggal"], new_gold]
            if new.get("tanggal_sembako"):
                candidates.append(new["tanggal_sembako"])
            latest = max(candidates)
            result = patch_time_tags(result, latest)

        if result != text:
            path.write_text(result, encoding="utf-8")
            print("Updated", path.relative_to(ROOT))

    state.write_text(json.dumps(new, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
