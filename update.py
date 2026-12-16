import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IDS = {"antam": "antam1", "ubs": "ubs1", "galeri24": "g24"}
LABELS = {"antam": "Antam", "ubs": "UBS", "galeri24": "Galeri24"}
SKIP = {"privasi", "tentang", "kontak"}
MONTHS = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]


def dates(iso):
    y, m, d = iso.split("-")
    name = MONTHS[int(m) - 1]
    return [iso, f"{int(d)} {name} {y}", f"{int(d)} {name[:3] if name != 'Agustus' else 'Agu'} {y}"]


def rupiah(n):
    return "Rp" + f"{n:,}".replace(",", ".")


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
        values.append([rupiah(jual), rupiah(back), rupiah(jual - back), percent(jual - back, jual), percent(back, jual), str(jual), str(back), f"width:{back / jual * 100:.1f}%"])
    for a, b in zip(*values):
        result[a] = b
    return result


def main():
    new = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    state = ROOT / "data.last.json"
    if not state.exists():
        state.write_text(json.dumps(new, indent=2), encoding="utf-8")
        print("Baseline saved")
        return
    old = json.loads(state.read_text(encoding="utf-8"))
    date_pairs = dict(zip(dates(old["tanggal"]), dates(new["tanggal"])))
    old_gold = old.get("tanggal_emas", old["tanggal"])
    new_gold = new.get("tanggal_emas", new["tanggal"])
    gold_dates = dict(zip(dates(old_gold), dates(new_gold)))
    common = {}
    for key, value in new["harga"].items():
        prev = old["harga"][key]
        if key in IDS:
            common[rupiah(prev["jual"])] = rupiah(value["jual"])
        else:
            common[rupiah(prev)] = rupiah(value)
    for path in list(ROOT.rglob("*.html")) + [ROOT / "sitemap.xml"]:
        if path.parent.name in SKIP:
            continue
        text = path.read_text(encoding="utf-8")
        result = text
        gold_page = path.parent.name == "harga-emas"
        if gold_page:
            result = swap(result, gold_dates)
        for key, brand in IDS.items():
            prev, value = old["harga"][key], new["harga"][key]
            pairs = {**gold_pairs(prev, value), **gold_dates}
            regions = [
                rf'<details class="it" id="{brand}".*?</details>',
                rf'"id":"{brand}"[^}}]*\}}',
                rf"[Hh]arga emas {LABELS[key]} 1 gram Rp[\d.]+[^<\"]*?buyback Rp[\d.]+",
            ]
            for region in regions:
                result = re.sub(region, lambda m: swap(m.group(0), pairs), result, flags=re.S)
        for key, value in new["harga"].items():
            if key not in IDS:
                prev = old["harga"][key]
                result = result.replace(f'"p":{prev},', f'"p":{value},')
        result = swap(result, common if gold_page else {**common, **date_pairs})
        if path.name == "index.html" and path.parent == ROOT:
            latest = max(new["tanggal"], new_gold)
            result = re.sub(r'(<time class="(?:date )?num" datetime=")[\d-]+(">)[^<]*(</time>)', lambda m: m[1] + latest + m[2] + dates(latest)[1] + m[3], result)
        if result != text:
            path.write_text(result, encoding="utf-8")
            print("Updated", path.relative_to(ROOT))
    state.write_text(json.dumps(new, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
