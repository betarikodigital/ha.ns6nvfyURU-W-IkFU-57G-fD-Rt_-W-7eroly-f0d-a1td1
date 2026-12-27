#!/usr/bin/env python3
"""
backfill_history.py — isi data-history.json dengan riwayat 1 tahun.

Sumber (semua tanpa API key):
- Kurs USD/IDR: Frankfurter provider Bank Indonesia (sumber utama fetch_kurs.py),
  dihitung sebagai IDR-per-EUR / USD-per-EUR pada tanggal yang sama.
- Sembako: endpoint resmi PIHPS GetGridDataKomoditas, province_id=0
  (baris nasional "Semua Provinsi"), per komoditas per bulan.
- Emas Galeri24 & UBS: logam-mulia-api /api/prices/{source}/history.
- Emas Antam (jual): dataset grafik historis Antam di Hugging Face
  (kompilasi dari grafik resmi logammulia.com), fallback logam-mulia-api.

Prinsip: hanya titik observasi nyata yang ditulis. Tanggal tanpa laporan
dibiarkan kosong — tidak ada interpolasi dan tidak ada angka tebakan.
Nilai yang sudah ada di snapshot tidak pernah ditimpa.

Hasil: data-history.json diperbarui + history-coverage.json (ringkasan
cakupan per item/kategori). Jalankan briefing.py setelahnya untuk
memperbarui kartu Briefing Pagi beranda.
"""

import csv
import io
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from briefing import WIB, category_of, clean_number

ROOT = Path(__file__).resolve().parent
HISTORY_FILE = ROOT / "data-history.json"
COVERAGE_FILE = ROOT / "history-coverage.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
DAYS = 365

from fetch_sembako import COMMODITIES as SEMBAKO_COMMODITIES  # noqa: E402


def fetch_json(url: str, retries: int = 3):
    last = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read().decode("utf-8", errors="ignore"))
        except Exception as exc:  # noqa: BLE001 - dicoba lagi lalu dilaporkan
            last = exc
            time.sleep(2 * attempt)
    print(f"[WARN] gagal JSON {url}: {last}", file=sys.stderr)
    return None


def fetch_text(url: str, referer: str | None = None, retries: int = 3) -> str:
    """BI (bi.go.id) lebih andal lewat curl; fallback urllib."""
    curl_bin = shutil.which("curl.exe") or shutil.which("curl")
    last = "tidak ada curl/urllib"
    for attempt in range(1, retries + 1):
        if curl_bin:
            args = [curl_bin, "-s", "-m", "60", "-A", UA]
            if referer:
                args += ["-e", referer]
            args.append(url)
            try:
                p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=75)
                if p.returncode == 0 and p.stdout.strip():
                    return p.stdout
                last = f"curl rc={p.returncode}"
            except Exception as exc:  # noqa: BLE001
                last = str(exc)
        else:
            try:
                headers = {"User-Agent": UA}
                if referer:
                    headers["Referer"] = referer
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=60) as r:
                    return r.read().decode("utf-8", errors="ignore")
            except Exception as exc:  # noqa: BLE001
                last = str(exc)
        time.sleep(attempt * 2)
    raise RuntimeError(f"gagal mengambil {url}: {last}")


class History:
    def __init__(self):
        if HISTORY_FILE.exists():
            try:
                self.data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                self.data = {"version": 1, "snapshots": {}}
        else:
            self.data = {"version": 1, "snapshots": {}}
        self.snapshots = self.data.setdefault("snapshots", {})
        persisted = self.data.get("sumber_item") or {}
        self.sources = defaultdict(set, {k: set(v) for k, v in persisted.items() if isinstance(v, list)})
        self.added = 0
        self.conflicts = 0

    def upsert(self, date: str, item: str, value, source: str):
        self.sources[item].add(source)
        snap = self.snapshots.setdefault(date, {"values": {}})
        values = snap.setdefault("values", {})
        if item in values:
            if float(values[item]) != float(value):
                self.conflicts += 1
            return
        values[item] = clean_number(value)
        self.added += 1


def month_chunks(start, end):
    cur = start.replace(day=1)
    while cur <= end:
        nxt = (cur + timedelta(days=32)).replace(day=1)
        yield cur, min(end, nxt - timedelta(days=1))
        cur = nxt


def backfill_kurs(hist: History, start, end):
    qs = urllib.parse.urlencode({
        "from": start.isoformat(), "to": end.isoformat(), "quotes": "USD,IDR",
    })
    data = fetch_json(f"https://api.frankfurter.dev/v2/providers/bi/rates?{qs}")
    if not isinstance(data, list):
        print("[WARN] kurs: respons Frankfurter BI tidak terbaca")
        return
    by_date = {}
    for row in data:
        d, quote, rate = row.get("date"), row.get("quote"), row.get("rate")
        if d and quote in ("USD", "IDR") and isinstance(rate, (int, float)) and rate > 0:
            by_date.setdefault((d, row.get("base")), {})[quote] = float(rate)
    n = 0
    for (d, _base), quotes in sorted(by_date.items()):
        if not (start.isoformat() <= d <= end.isoformat()):
            continue
        if quotes.get("USD") and quotes.get("IDR"):
            value = quotes["IDR"] / quotes["USD"]
            if 10_000 <= value <= 25_000:
                hist.upsert(d, "harga.usd", round(value, 2), "Frankfurter (Bank Indonesia)")
                n += 1
    print(f"kurs: {n} titik")


def parse_id_price(v):
    if v is None:
        return None
    s = str(v).strip()
    if not s or s in ("-", "–", "—"):
        return None
    if re.fullmatch(r"\d{1,3}(,\d{3})+", s):
        return int(s.replace(",", ""))
    if re.fullmatch(r"\d+", s):
        return int(s)
    try:
        return round(float(s.replace(".", "").replace(",", ".")))
    except ValueError:
        return None


def backfill_sembako(hist: History, start, end):
    referer = "https://www.bi.go.id/hargapangan/TabelHarga/PasarTradisionalKomoditas"
    base = "https://www.bi.go.id/hargapangan/WebSite/TabelHarga/GetGridDataKomoditas"
    total = 0
    for com_id, meta in SEMBAKO_COMMODITIES.items():
        key, low, high = meta["key"], meta["range"][0], meta["range"][1]
        got = 0
        for c_start, c_end in month_chunks(start, end):
            params = {
                "price_type_id": "1", "comcat_id": com_id, "province_id": "0",
                "showKota": "false", "showPasar": "false", "tipe_laporan": "1",
                "start_date": c_start.isoformat(), "end_date": c_end.isoformat(),
            }
            url = base + "?" + urllib.parse.urlencode(params)
            try:
                text = fetch_text(url, referer=referer, retries=3)
                payload = json.loads(text)
            except Exception as exc:  # noqa: BLE001
                print(f"[WARN] PIHPS {com_id} {c_start}: {exc}", file=sys.stderr)
                time.sleep(0.3)
                continue
            for row in payload.get("data") or []:
                if row.get("level") not in (0, "0"):
                    continue
                for k, v in row.items():
                    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", str(k))
                    if not m:
                        continue
                    price = parse_id_price(v)
                    if price is None or not (low <= price <= high):
                        continue
                    iso = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
                    if start.isoformat() <= iso <= end.isoformat():
                        hist.upsert(iso, f"sembako.{key}", price, "PIHPS BI (nasional)")
                        got += 1
            time.sleep(0.25)
        print(f"sembako {key}: {got} titik")
        total += got
    return total


def fetch_emas_history(source: str, material_type: str):
    qs = urllib.parse.urlencode({
        "materialType": material_type, "weight": "1", "length": "500", "page": "1",
    })
    url = f"https://logam-mulia-api.iamutaki.workers.dev/api/prices/{source}/history?{qs}"
    data = fetch_json(url)
    if not isinstance(data, dict):
        return []
    return data.get("data") or []


def valid_gold(sell, buy):
    sell = float(sell) if isinstance(sell, (int, float)) else 0
    buy = float(buy) if isinstance(buy, (int, float)) else 0
    return 300_000 < sell < 20_000_000 and 0 < buy <= sell


def backfill_emas_api(hist: History, start, end):
    mapping = [
        ("galeri24", "GALERI 24", "galeri24"),
        ("galeri24", "UBS", "ubs"),
    ]
    for source, mtype, brand in mapping:
        rows = fetch_emas_history(source, mtype)
        n = 0
        for r in rows:
            d = str(r.get("recordedDate", ""))[:10]
            if not (start.isoformat() <= d <= end.isoformat()):
                continue
            if r.get("material") not in (None, "gold"):
                continue
            if valid_gold(r.get("sellPrice"), r.get("buybackPrice")):
                hist.upsert(d, f"emas.{brand}_jual", r["sellPrice"], "logam-mulia-api")
                hist.upsert(d, f"emas.{brand}_buyback", r["buybackPrice"], "logam-mulia-api")
                n += 1
        print(f"emas {brand}: {n} hari dari logam-mulia-api")


def backfill_antam(hist: History, start, end):
    n = 0
    url = ("https://huggingface.co/datasets/theonegareth/antam_historical_gold_prices"
           "/resolve/main/Antam_historical_gold_prices.csv")
    try:
        text = fetch_text(url, retries=2)
        latest = {}
        for row in csv.DictReader(io.StringIO(text)):
            try:
                ts = int(float(row.get("Time (ms)", "")))
                price = float(row.get("Gold Price", ""))
            except (TypeError, ValueError):
                continue
            dt_wib = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).astimezone(WIB)
            d = dt_wib.date().isoformat()
            if not (start.isoformat() <= d <= end.isoformat()):
                continue
            if not (300_000 < price < 20_000_000):
                continue
            if d not in latest or ts > latest[d][0]:
                latest[d] = (ts, price)
        for d, (_ts, price) in sorted(latest.items()):
            hist.upsert(d, "emas.antam_jual", price, "Grafik historis Antam (kompilasi HF)")
            n += 1
        print(f"emas antam_jual: {n} hari dari dataset grafik Antam/HF")
    except Exception as exc:  # noqa: BLE001
        print(f"[WARN] dataset Antam/HF gagal ({exc}); fallback logam-mulia-api", file=sys.stderr)

    if n < 10:
        rows = fetch_emas_history("logammulia", "Emas Batangan")
        fb = 0
        for r in rows:
            d = str(r.get("recordedDate", ""))[:10]
            sell, buy = r.get("sellPrice"), r.get("buybackPrice")
            if not (start.isoformat() <= d <= end.isoformat()):
                continue
            if isinstance(sell, (int, float)) and 300_000 < float(sell) < 20_000_000:
                hist.upsert(d, "emas.antam_jual", sell, "logam-mulia-api (fallback)")
                fb += 1
            if valid_gold(sell, buy):
                hist.upsert(d, "emas.antam_buyback", buy, "logam-mulia-api (fallback)")
        print(f"emas antam fallback: {fb} hari dari logam-mulia-api")

    # Baris ANTAM pada sumber galeri24: hanya sedikit titik valid (sell>0,
    # sisanya placeholder 0), tetapi memberi titik buyback historis dan
    # memperpanjang seri jual melewati titik terakhir sumber logammulia.
    rows = fetch_emas_history("galeri24", "ANTAM")
    added_g = 0
    for r in rows:
        d = str(r.get("recordedDate", ""))[:10]
        if not (start.isoformat() <= d <= end.isoformat()):
            continue
        if valid_gold(r.get("sellPrice"), r.get("buybackPrice")):
            hist.upsert(d, "emas.antam_jual", r["sellPrice"], "logam-mulia-api galeri24 (ANTAM)")
            hist.upsert(d, "emas.antam_buyback", r["buybackPrice"], "logam-mulia-api galeri24 (ANTAM)")
            added_g += 1
    print(f"emas antam galeri24 valid: {added_g} hari")


BBM_PRODUCTS = {
    "pertalite": "harga.pertalite",
    "pertamax": "harga.pertamax",
    "pertamax-turbo": "harga.pertamax_turbo",
    "dexlite": "harga.dexlite",
    "pertamina-dex": "harga.pertamina_dex",
    "bio-solar": "harga.solar",
}


def backfill_bbm(hist: History, start, end):
    """Riwayat BBM DKI Jakarta dari CSV hargabbmhariini.com.

    Berkas itu menyalin daftar harga Pertamina Patra Niaga (label
    sumber per baris: situs resmi / pemberitaan media). Dipakai ulang
    dengan menyebut sumbernya.
    """
    url = "https://hargabbmhariini.com/data/harga-bbm-2026.csv"
    try:
        text = fetch_text(url, retries=3)
    except Exception as exc:  # noqa: BLE001
        print(f"[WARN] CSV BBM gagal diambil: {exc}", file=sys.stderr)
        return
    n = 0
    for row in csv.DictReader(io.StringIO(text)):
        if row.get("region_id") != "dki-jakarta":
            continue
        item = BBM_PRODUCTS.get(row.get("product_id") or "")
        d = (row.get("berlaku_sejak") or "")[:10]
        if not item or not (start.isoformat() <= d <= end.isoformat()):
            continue
        try:
            price = int(float(row.get("price_idr_per_litre") or 0))
        except ValueError:
            continue
        if not (5_000 <= price <= 40_000):
            continue
        kind = row.get("source_kind") or "pemberitaan"
        hist.upsert(d, item, price, f"Pertamina via hargabbmhariini.com ({kind})")
        n += 1
    print(f"bbm: {n} titik dari CSV hargabbmhariini.com")


# Penetapan resmi ESDM/PLN: tarif nonsubsidi tidak berubah di
# Triwulan I, II, III, dan IV 2026 (1352 / 1445 / 1700 per kWh).
LISTRIK_QUARTERLY = {
    "listrik.r1_900_rtm": 1352,
    "listrik.r1_1300": 1445,
    "listrik.r1_2200": 1445,
    "listrik.r2_3500": 1700,
    "listrik.r3_6600": 1700,
}


def backfill_listrik(hist: History, start, end):
    for d in ("2026-01-01", "2026-04-01", "2026-07-01", "2026-10-01"):
        if not (start.isoformat() <= d <= end.isoformat()):
            continue
        for item, price in LISTRIK_QUARTERLY.items():
            hist.upsert(d, item, price, "ESDM/PLN (penetapan triwulanan 2026)")
    print("listrik: 4 titik triwulanan dari penetapan ESDM/PLN")


def backfill_tol(hist: History, start, end):
    """Rute yang tarifnya terverifikasi BPJT Nov 2025 dan masih berlaku
    Nov 2026 (Jakarta–Cikampek Kepmen 250/2024; Cikampek–Palimanan).
    Nilai ditulis pada tanggal mulai rentang sebagai harga yang berlaku
    pada tanggal itu. Rute lain belum terverifikasi — tidak diisi."""
    d = start.isoformat()
    if start.isoformat() <= d <= end.isoformat():
        hist.upsert(d, "tol.jakarta_cikampek", 27000, "BPJT via hargabbmhariini.com")
        hist.upsert(d, "tol.cikampek_cirebon", 132000, "BPJT via hargabbmhariini.com")
    print("tol: 2 rute terverifikasi BPJT pada titik awal rentang")


def default_sources(item: str):
    """Label sumber cadangan per item (run parsial tidak membawa provenance run lain)."""
    if item == "harga.usd":
        return ["Frankfurter (Bank Indonesia)"]
    if item.startswith("sembako."):
        return ["PIHPS BI (nasional)"]
    if item.startswith(("emas.galeri24", "emas.ubs")):
        return ["logam-mulia-api"]
    if item == "emas.antam_jual":
        return ["logam-mulia-api (fallback)"]
    if item in ("harga.pertalite", "harga.pertamax", "harga.pertamax_turbo",
                "harga.dexlite", "harga.pertamina_dex", "harga.solar"):
        return ["Pertamina via hargabbmhariini.com (pemberitaan)",
                "Pertamina via hargabbmhariini.com (situs resmi)"]
    if item.startswith("listrik."):
        return ["ESDM/PLN (penetapan triwulanan 2026)"]
    if item in ("tol.jakarta_cikampek", "tol.cikampek_cirebon"):
        return ["BPJT via hargabbmhariini.com"]
    return []


def write_coverage(hist: History, start, end, now):
    items = {}
    all_items = set()
    for snap in hist.snapshots.values():
        all_items.update((snap.get("values") or {}).keys())
    for item in sorted(all_items):
        dates = sorted(
            d for d, s in hist.snapshots.items() if item in (s.get("values") or {})
        )
        items[item] = {
            "kategori": category_of(item),
            "titik": len(dates),
            "pertama": dates[0] if dates else None,
            "terakhir": dates[-1] if dates else None,
            "sumber_backfill": sorted(hist.sources.get(item, [])) or default_sources(item),
        }
    categories = {}
    for item, info in items.items():
        cat = categories.setdefault(info["kategori"], {"item": 0, "titik": 0})
        cat["item"] += 1
        cat["titik"] += info["titik"]
    doc = {
        "dibuat_pada": now.isoformat(timespec="seconds"),
        "rentang": {"dari": start.isoformat(), "sampai": end.isoformat()},
        "total_titik_baru": hist.added,
        "total_titik": sum(info["titik"] for info in items.values()),
        "konflik_dilewati": hist.conflicts,
        "kategori": categories,
        "item": items,
        "catatan": [
            "Hanya observasi nyata yang ditulis; tanggal tanpa laporan dibiarkan kosong.",
            "LPG dan sebagian rute tol (Bogor–Jakarta, Bandung–Jakarta, Semarang–Solo) belum ter-backfill dari sumber bertanggal; riwayatnya terisi dari snapshot berjalan mulai hari ini.",
            "Antam: jual dari logam-mulia-api (fallback) ditambah baris ANTAM galeri24 yang valid; sesudah titik valid terakhir tiap sumber, gap tidak diisi.",
        ],
    }
    COVERAGE_FILE.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return doc


def main():
    now = datetime.now(WIB)
    end = now.date()
    start = end - timedelta(days=DAYS - 1)
    print(f"Backfill history {start} s/d {end} ({DAYS} hari)")

    sections = {a.lower() for a in sys.argv[1:]}

    def want(name):
        return not sections or name in sections

    hist = History()
    if want("kurs"):
        backfill_kurs(hist, start, end)
    if want("sembako"):
        backfill_sembako(hist, start, end)
    if want("emas"):
        backfill_emas_api(hist, start, end)
        backfill_antam(hist, start, end)
    if want("bbm"):
        backfill_bbm(hist, start, end)
    if want("listrik"):
        backfill_listrik(hist, start, end)
    if want("tol"):
        backfill_tol(hist, start, end)

    for snap in hist.snapshots.values():
        snap.setdefault("backfill_pada", now.isoformat(timespec="seconds"))
    hist.data["sumber_item"] = {k: sorted(v) for k, v in hist.sources.items() if v}
    HISTORY_FILE.write_text(
        json.dumps(hist.data, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8"
    )
    cov = write_coverage(hist, start, end, now)
    print(f"\nTotal titik baru: {hist.added} | konflik dilewati: {hist.conflicts}")
    for cat, info in sorted(cov["kategori"].items()):
        print(f" {cat:<10} item={info['item']:<3} titik={info['titik']}")
    print(f"Coverage ditulis: {COVERAGE_FILE.name}")


if __name__ == "__main__":
    main()
