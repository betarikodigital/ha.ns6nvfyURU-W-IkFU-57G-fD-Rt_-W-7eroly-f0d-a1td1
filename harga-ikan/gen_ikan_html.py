#!/usr/bin/env python3
"""
gen_ikan_html.py — bangun harga-ikan/index.html dari data.json (blok "ikan").

Halaman mengikuti gaya Tarifharga (mobile-first, max-width 420px, tema
terang/gelap) dengan peningkatan:
- SEO: title/description dinamis, canonical, OG/Twitter, sitemap-ready
- AEO: blok "Jawaban singkat", FAQ schema, tabel harga terstruktur
- GEO: tab harga per provinsi (data SP2KP), breadcrumb, inLanguage id-ID
- Berita: daftar berita harga ikan terbaru (Google News)
"""

from __future__ import annotations

import json
import re
from html import escape
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "data.json"
PAGE_DIR = ROOT / "harga-ikan"
PAGE_FILE = PAGE_DIR / "index.html"

SITE = "https://tarifharga.com"
PAGE_URL = f"{SITE}/harga-ikan/"
TODAY_ISO = datetime.now().strftime("%Y-%m-%d")

MONTHS = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli",
          "Agustus", "September", "Oktober", "November", "Desember"]


def fmt_tanggal(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        y, m, d = (int(x) for x in iso.split("-"))
        return f"{d} {MONTHS[m - 1]} {y}"
    except Exception:
        return iso


def rupiah(n) -> str:
    return "Rp" + f"{int(round(float(n))):,}".replace(",", ".")


def delta_html(pct) -> str:
    """Badge naik/turun dari disparitas_pct."""
    if not isinstance(pct, (int, float)) or pct == 0:
        return '<span class="d">tetap</span>'
    arrow = "▲" if pct > 0 else "▼"
    cls = "up" if pct > 0 else "dn"
    return f'<span class="d num {cls}">{arrow} {abs(pct):.1f}%</span>'


# ====================== blok halaman ======================

def card_item(k: dict) -> str:
    """Kartu harga <details> utama (pola .it)."""
    harga = k["harga"]
    label = escape(k["label"])
    dl = delta_html(k.get("delta_pct"))
    small = "Rata-rata nasional · konsumen"
    note = f"Dicek {fmt_tanggal(k.get('_dicek') or TODAY_ISO)} · Sumber: SP2KP Kemendag"
    return f'''    <details class="it" id="{k['key']}">
      <summary class="rw">
        <span class="n">
          <b class="nm">{label}</b>
          <small>{small}</small>
        </span>
        <span class="p num"><span class="pr">{rupiah(harga)}</span>{dl}</span>
        <svg class="chev" aria-hidden="true"><use href="#ic-chev"/></svg>
      </summary>
      <div class="dt">
        <dl>
          <dt>Satuan</dt><dd>per kg</dd>
          <dt>Jenis data</dt><dd>Rata-rata nasional (konsumen)</dd>
          <dt>Provinsi terpantau</dt><dd class="num">{k.get('n_prov', '–')}</dd>
          <dt>Berlaku</dt><dd>{fmt_tanggal(k.get('_tanggal'))}</dd>
        </dl>
        <p>Harga rata-rata nasional tingkat konsumen dari pemantauan pasar SP2KP Kemendag. Harga di pasar dan daerah Anda bisa berbeda.</p>
        <p class="note">{note}</p>
      </div>
    </details>'''


def pipp_card(k: dict, tanggal: str) -> str:
    """Kartu harga PIPP (level pelabuhan/nelayan)."""
    label = escape(k["label"])
    latin = escape(k.get("latin") or "")
    latin_html = f" <i>({latin})</i>" if latin else ""
    return f'''    <details class="it" id="pipp-{k['key']}">
      <summary class="rw">
        <span class="n">
          <b class="nm">{label}</b>
          <small>Level pelabuhan · nelayan</small>
        </span>
        <span class="p num"><span class="pr">{rupiah(k['harga'])}</span></span>
        <svg class="chev" aria-hidden="true"><use href="#ic-chev"/></svg>
      </summary>
      <div class="dt">
        <dl>
          <dt>Satuan</dt><dd>per kg</dd>
          <dt>Jenis data</dt><dd>Rata-rata hasil tangkapan didaratkan</dd>
          <dt>Sumber</dt><dd>PIPP KKP</dd>
        </dl>
        <p>Harga rata-rata di pelabuhan perikanan (tingkat nelayan), bukan harga konsumen. {latin_html}</p>
        <p class="note">Dicek {fmt_tanggal(tanggal)} · Sumber: PIPP KKP</p>
      </div>
    </details>'''


def prov_tabs(prov_detail: dict, komoditas: dict) -> str:
    """Tab GEO: dropdown provinsi → tabel harga per komoditas."""
    if not prov_detail:
        return ""
    provs = sorted(prov_detail.keys())
    # Urutkan: Jawa dulu (populasi terbesar)
    prioritas = ["DKI Jakarta", "Jawa Barat", "Jawa Tengah", "Jawa Timur",
                 "Banten", "DI Yogyakarta"]
    provs.sort(key=lambda p: (0, prioritas.index(p)) if p in prioritas else (1, p))
    opts = "\n".join(f'      <option value="{escape(p)}">{escape(p)}</option>'
                     for p in provs)
    kom_keys = [(k, escape(v["label"])) for k, v in komoditas.items()]

    # Data JS ringkas: {prov: {key: [harga, delta]}}
    jdata = {}
    for p, kv in prov_detail.items():
        jdata[p] = {k: [v["harga"], v.get("delta_pct")] for k, v in kv.items()}
    jdata_json = json.dumps(jdata, ensure_ascii=False, separators=(",", ":"))

    kom_label_map = ",".join(f'"{k}":"{l}"' for k, l in kom_keys)

    return f'''
  <h2 class="gh" style="margin-top:16px"><i style="--c:#0FA3A3"></i>Harga ikan per provinsi</h2>
  <p class="gm">SP2KP Kemendag · tingkat konsumen · per kg</p>
  <div class="grp">
    <div class="pv">
      <label class="lb" for="pilih-prov">Pilih provinsi</label>
      <select id="pilih-prov" class="sel">
      {opts}
      </select>
    </div>
    <div id="prov-body"></div>
  </div>
  <p class="note" style="margin:8px 4px 0">Perubahan dibanding bulan sebelumnya (disparitas SP2KP). Sumber: SP2KP Kemendag.</p>
  <script>
  (function(){{
    var D = {jdata_json};
    var L = {{{kom_label_map}}};
    var sel = document.getElementById('pilih-prov');
    var body = document.getElementById('prov-body');
    function fmt(n) {{ return 'Rp' + Number(n).toLocaleString('id-ID'); }}
    function delta(p) {{
      if (p === null || p === undefined || p === 0) return '<span class="d">tetap</span>';
      var a = p > 0 ? '▲' : '▼', c = p > 0 ? 'up' : 'dn';
      return '<span class="d num ' + c + '">' + a + ' ' + Math.abs(p).toFixed(1).replace('.', ',') + '%</span>';
    }}
    function render() {{
      var p = sel.value, kv = D[p] || {{}}, h = '';
      var keys = {json.dumps([k for k, _ in kom_keys])};
      for (var i = 0; i < keys.length; i++) {{
        var k = keys[i], v = kv[k];
        if (!v) continue;
        h += '<div class="prow"><span class="pn">' + (L[k] || k) + '</span>'
           + '<span class="pv2"><b class="num">' + fmt(v[0]) + '</b> ' + delta(v[1]) + '</span></div>';
      }}
      body.innerHTML = h || '<p class="dt" style="padding:12px">Data belum tersedia.</p>';
    }}
    sel.addEventListener('change', render);
    render();
  }})();
  </script>'''


def news_block(news: list[dict]) -> str:
    if not news:
        return ""
    items = []
    for n in news[:6]:
        tgl = fmt_tanggal(n.get("tanggal"))
        src = escape(n.get("sumber") or "")
        t = escape(n["title"])
        items.append(
            f'      <a class="nw" href="{escape(n["link"])}" target="_blank" rel="noopener">'
            f'<span class="nt">{t}</span><span class="nm2">{src} · {tgl}</span></a>')
    return f'''
  <h2 class="gh" style="margin-top:16px"><i style="--c:#6B5BD6"></i>Berita harga ikan terbaru</h2>
  <p class="gm">Google News · diperbarui harian</p>
  <div class="grp nws">
{chr(10).join(items)}
  </div>'''


def faq_items(nas: dict, tanggal: str) -> list[tuple[str, str]]:
    """Pertanyaan AEO dari data aktual."""
    faqs = []
    t = fmt_tanggal(tanggal)
    for k in list(nas.values())[:3]:
        faqs.append((
            f"Berapa harga {k['label'].lower()} hari ini?",
            f"Rata-rata harga {k['label'].lower()} nasional per {t} adalah "
            f"<b>{rupiah(k['harga'])}</b> per kg berdasarkan pemantauan pasar "
            f"SP2KP Kemendag. Harga di pasar setempat bisa berbeda."
        ))
    faqs.append((
        "Dari mana data harga ikan Tarifharga berasal?",
        f"Data utama berasal dari SP2KP Kemendag (harga konsumen per provinsi), "
        f"PIPP KKP (harga pelabuhan), dan MI KKP. Halaman diperbarui otomatis "
        f"setiap hari. Pembaruan terakhir: {t}."
    ))
    faqs.append((
        "Kenapa harga ikan di pasar bisa berbeda dengan di halaman ini?",
        "Angka di halaman ini adalah rata-rata nasional dan per provinsi. Harga "
        "riil di pasar tradisional dipengaruhi kesegaran, ukuran ikan, lokasi, "
        "dan ongkos distribusi setempat."
    ))
    faqs.append((
        "Kapan waktu terbaik membeli ikan agar murah?",
        "Harga ikan biasanya paling murah pagi hari setelah nelayan mendaratkan "
        "hasil tangkapan, dan di daerah pesisir dekat pelabuhan perikanan. "
        "Harga naik menjelang hari raya dan saat cuaca buruk karena pasokan berkurang."
    ))
    return faqs


def build(data: dict) -> str:
    ikan = data.get("ikan") or {}
    nas = ikan.get("nasional") or {}
    prov = ikan.get("provinsi") or {}
    pipp = ikan.get("pipp") or {}
    pipp_note = ikan.get("pipp_note")
    mi = ikan.get("mi") or {}
    news = ikan.get("berita") or []
    tanggal = ikan.get("tanggal") or TODAY_ISO
    t_disp = fmt_tanggal(tanggal)

    if not nas:
        raise SystemExit("[gen] blok ikan kosong — tidak bisa render")

    # Susun urutan tampilan: kembung, bandeng, tongkol, teri, udang
    order = ["kembung", "bandeng", "tongkol", "teri", "udang_basah"]
    kom_list = []
    for key in order:
        if key in nas:
            k = dict(nas[key])
            k["key"] = key
            k["_tanggal"] = tanggal
            k["_dicek"] = ikan.get("diperbarui")
            kom_list.append(k)

    top3 = kom_list[:3]
    jawaban = ", ".join(
        f"<b>{escape(k['label']).lower()} {rupiah(k['harga'])}</b>" for k in top3)
    judul_harga = " · ".join(f"{k['label']} {rupiah(k['harga'])}" for k in top3)

    cards = "\n\n".join(card_item(k) for k in kom_list)

    pipp_list = [dict(v, key=k) for k, v in pipp.items()]
    pipp_list.sort(key=lambda x: x["harga"], reverse=True)
    pipp_cards = "\n\n".join(
        pipp_card(k, ikan.get("diperbarui") or tanggal) for k in pipp_list[:8])
    pipp_label = "Harga pelabuhan (PIPP KKP)"
    pipp_stale = (' <span class="stale">data cache</span>' if pipp_note == "cached" else "")

    prov_section = prov_tabs(prov, {k: nas[k] for k in order if k in nas})
    news_section = news_block(news)
    faqs = faq_items(nas, tanggal)
    faq_html = "\n\n".join(
        f'    <details class="q">\n      <summary>{q}</summary>\n      <p>{a}</p>\n    </details>'
        for q, a in faqs)

    # harga per provinsi top: untuk artikel GEO
    prov_peek = ""
    if "DKI Jakarta" in prov and "kembung" in prov.get("DKI Jakarta", {}):
        jkt = prov["DKI Jakarta"]["kembung"]["harga"]
        prov_peek = f" Sebagai contoh, harga ikan kembung di DKI Jakarta {rupiah(jkt)} per kg."

    mi_periode = mi.get("periode") or ""
    mi_count = len(mi.get("provinsi") or {})

    # Daftar ikan PIPP semua (untuk penjelajahan)
    pipp_semua = ikan.get("pipp_semua") or []

    title = f"Harga Ikan Hari Ini {t_disp}: Kembung, Bandeng, Tongkol, Udang | Tarifharga"
    desc = (f"Harga ikan hari ini {t_disp}: ikan kembung {rupiah(nas['kembung']['harga']) if 'kembung' in nas else '—'}, "
            f"bandeng {rupiah(nas['bandeng']['harga']) if 'bandeng' in nas else '—'}, "
            f"tongkol {rupiah(nas['tongkol']['harga']) if 'tongkol' in nas else '—'} per kg "
            f"(rata-rata nasional SP2KP Kemendag). Lengkap per provinsi + harga pelabuhan PIPP KKP.")

    # FAQ schema
    faq_schema = [{"@type": "Question", "name": q,
                   "acceptedAnswer": {"@type": "Answer",
                                      "text": re.sub(r"<[^>]+>", "", a)}}
                  for q, a in faqs]

    # ItemList schema (AEO)
    item_list = [{"@type": "ListItem", "position": i + 1,
                  "name": f"{k['label']}: {rupiah(k['harga'])} per kg (rata-rata nasional)",
                  "url": f"{PAGE_URL}#{k['key']}"}
                 for i, k in enumerate(kom_list)]

    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebPage", "@id": f"{PAGE_URL}#webpage",
             "name": title.replace(" | Tarifharga", ""),
             "url": PAGE_URL, "inLanguage": "id-ID",
             "dateModified": ikan.get("diperbarui") or TODAY_ISO,
             "datePublished": "2026-12-19",
             "description": re.sub(r"<[^>]+>", "", desc),
             "isPartOf": {"@id": f"{SITE}/#website"},
             "primaryImageOfPage": {"@type": "ImageObject",
                                    "url": f"{SITE}/img/og-tarifharga.png"}},
            {"@type": "BreadcrumbList",
             "itemListElement": [
                 {"@type": "ListItem", "position": 1, "name": "Beranda",
                  "item": f"{SITE}/"},
                 {"@type": "ListItem", "position": 2, "name": "Harga Ikan",
                  "item": PAGE_URL}]},
            {"@type": "ItemList", "name": "Harga Ikan Hari Ini",
             "itemListElement": item_list},
            {"@type": "FAQPage", "mainEntity": faq_schema},
            {"@type": "Dataset",
             "name": "Harga ikan harian Indonesia",
             "description": "Harga konsumen ikan kembung, bandeng, tongkol, teri, "
                            "dan udang basah per provinsi (SP2KP Kemendag) serta "
                            "harga pelabuhan PIPP KKP.",
             "url": PAGE_URL,
             "creator": {"@type": "Organization", "name": "Tarifharga"},
             "temporalCoverage": tanggal,
             "license": "https://sp2kp.kemendag.go.id/",
             "distribution": [
                 {"@type": "DataDownload",
                  "encodingFormat": "application/json",
                  "contentUrl": f"{SITE}/data.json"}]},
        ],
    }
    schema_json = json.dumps(schema, indent=2, ensure_ascii=False)

    n_pipp_all = len(pipp_semua)

    html = f'''<!doctype html>
<html lang="id">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#F5F6FA">
<script>(function(){{var t;try{{t=localStorage.getItem("th-theme");}}catch(e){{}}if(t!=="light"&&t!=="dark"){{t="light";}}document.documentElement.setAttribute("data-theme",t);document.documentElement.classList.add("js");}})();</script>

<title>{escape(title)}</title>
<meta name="description" content="{escape(desc)}">
<meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1">
<meta name="author" content="Tarifharga">
<meta name="geo.region" content="ID">
<link rel="canonical" href="{PAGE_URL}">
<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="apple-touch-icon" href="/img/apple-touch-icon.png">
<link rel="manifest" href="/manifest.webmanifest">

<meta property="og:type" content="website">
<meta property="og:locale" content="id_ID">
<meta property="og:site_name" content="Tarifharga">
<meta property="og:title" content="{escape(title.replace(' | Tarifharga', ''))}">
<meta property="og:description" content="{escape(judul_harga)} per kg. Rata-rata nasional SP2KP Kemendag.">
<meta property="og:url" content="{PAGE_URL}">
<meta property="og:image" content="{SITE}/img/og-tarifharga.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="Harga Ikan Hari Ini {t_disp}">
<meta name="twitter:description" content="{escape(judul_harga)} per kg (rata-rata nasional).">
<meta name="twitter:image" content="{SITE}/img/og-tarifharga.png">

<script type="application/ld+json">
{schema_json}
</script>

<style>
:root{{--w:420px;--sh:0 1px 2px rgba(31,34,51,.06),0 4px 14px -8px rgba(31,34,51,.2);--ink:#1F2233;--leaf:#FF4D2E;--paper:#F5F6FA;--surf:#fff;--soft:#EEF0F6;--line:#E3E6EF;--mute:#585D76;--steel:#464B63;--up:#D23B2A;--down:#13875B;--on:#fff;color-scheme:light}}
:root[data-theme="dark"]{{--sh:none;--ink:#EEF0F8;--paper:#12131C;--surf:#1B1D2A;--soft:#252838;--line:#2F3347;--mute:#A9AFCA;--steel:#C3C8DE;--up:#FF8F80;--down:#6FD6A0;--on:#12131C;color-scheme:dark}}
*{{box-sizing:border-box;margin:0;padding:0}}
html{{scroll-behavior:smooth}}
body{{font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--ink);background:var(--paper);line-height:1.45;-webkit-tap-highlight-color:transparent}}
button{{font:inherit;color:inherit;cursor:pointer;border:0;background:none;text-align:left}}
a{{text-decoration:none;color:inherit}}
svg{{display:block;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}}
:focus-visible{{outline:3px solid #FFB020;outline-offset:2px}}
.num{{font-variant-numeric:tabular-nums}}
.top{{position:sticky;top:0;z-index:20;background:var(--paper);display:flex;align-items:center;gap:8px;max-width:var(--w);margin:0 auto;padding:calc(8px + env(safe-area-inset-top)) 16px 8px}}
.brand{{display:flex;align-items:center;gap:8px;font-size:18px;font-weight:800;letter-spacing:-.045em;flex:1}}
.logo{{width:26px;height:26px}}.logo rect{{fill:var(--leaf);stroke:none}}.logo .lb{{fill:#fff}}
:root[data-theme="dark"] .logo .lb{{fill:#12131C}}
.date{{font-size:12px;font-weight:700;color:var(--mute);background:var(--soft);padding:5px 10px;border-radius:99px}}
.sq{{width:34px;height:34px;border-radius:11px;background:var(--soft);display:grid;place-items:center}}.sq svg{{width:18px;height:18px}}
.i-sun{{display:none}}:root[data-theme="dark"] .i-sun{{display:block}}:root[data-theme="dark"] .i-moon{{display:none}}
main{{max-width:var(--w);margin:0 auto;padding:4px 16px calc(96px + env(safe-area-inset-bottom))}}
h1{{font-size:22px;line-height:1.3;letter-spacing:-.02em;margin:8px 0 12px;text-wrap:balance}}h1 span{{color:var(--leaf)}}
h2{{font-size:18px;letter-spacing:-.01em;margin-bottom:4px}}
.gh{{display:flex;align-items:center;gap:8px;font-size:12.5px;font-weight:800;letter-spacing:.05em;text-transform:uppercase;color:var(--mute);margin:24px 4px 4px}}
.gh i{{width:9px;height:9px;border-radius:3px;background:var(--c)}}
.gm{{font-size:12.5px;color:var(--mute);margin:0 4px 12px}}
.grp{{background:var(--surf);box-shadow:var(--sh);border-radius:16px;overflow:hidden}}
.it{{scroll-margin-top:64px}}.it:not([hidden])~.it:not([hidden]){{border-top:1px solid var(--line)}}
.rw{{list-style:none;cursor:pointer;display:grid;grid-template-columns:1fr auto 16px;align-items:center;gap:12px;padding:12px 14px;min-height:56px}}
.rw::-webkit-details-marker{{display:none}}
.chev{{width:16px;height:16px;color:var(--mute);transition:transform .2s}}details[open]>summary .chev{{transform:rotate(90deg)}}
.rw .n{{min-width:0}}.rw .n b{{display:block;font-size:15px;font-weight:600;line-height:1.3}}.rw .n small{{display:block;font-size:12.5px;color:var(--mute);margin-top:2px}}
.rw .p{{text-align:right;font-size:17px;font-weight:800;white-space:nowrap}}
.rw .p .d{{display:block;font-size:11.5px;font-weight:700;margin-top:1px}}
.up{{color:var(--up)}}.dn{{color:var(--down)}}
.dt{{padding:0 14px 14px;font-size:13px}}
.dt dl{{display:grid;grid-template-columns:auto 1fr;gap:4px 12px;margin:8px 0}}.dt dt{{color:var(--mute)}}.dt dd{{font-weight:700;text-align:right}}
.dt p{{color:var(--steel);font-size:13px}}.dt dd a{{color:var(--leaf)}}
.note{{font-size:12.5px;color:var(--mute);margin-top:8px}}
.crumb{{font-size:12.5px;color:var(--mute);margin:8px 0 0}}.crumb a{{color:var(--leaf);font-weight:700}}
.lead{{font-size:13.5px;line-height:1.6;color:var(--steel);margin:0 4px 8px}}
.answer{{background:var(--soft);border-radius:14px;padding:14px;margin:0 0 16px;font-size:14px;line-height:1.55}}
.answer b{{color:var(--ink)}}
.txt{{margin-top:24px}}
.txt h2{{font-size:16px;margin:0 4px 8px}}
.txt p{{font-size:13.5px;line-height:1.6;color:var(--steel);margin:0 4px 10px}}
details.q{{background:var(--surf);box-shadow:var(--sh);border-radius:12px;margin-bottom:6px}}
.q summary{{list-style:none;cursor:pointer;padding:12px;font-size:14px;font-weight:700;display:flex;justify-content:space-between;gap:10px}}
.q summary::-webkit-details-marker{{display:none}}.q summary::after{{content:"+";color:var(--leaf);font-size:18px;line-height:1}}
.q[open] summary::after{{content:"\\2212"}}.q p{{padding:0 12px 12px;font-size:13.5px;color:var(--steel)}}
.hub{{margin-top:24px}}.hub h3{{font-size:12.5px;font-weight:800;letter-spacing:.05em;text-transform:uppercase;color:var(--mute);margin:0 4px 8px}}
.links{{display:flex;flex-wrap:wrap;gap:6px}}
.links a{{padding:7px 13px;border-radius:99px;background:var(--surf);box-shadow:var(--sh);font-size:13.5px;font-weight:700}}
.legal{{font-size:12.5px;line-height:1.5;color:var(--mute);text-align:center;margin:14px 4px 0}}
.nav{{position:fixed;left:50%;transform:translateX(-50%);bottom:max(10px,env(safe-area-inset-bottom));z-index:30;width:calc(100% - 28px);max-width:392px;background:var(--surf);border-radius:22px;box-shadow:0 10px 28px -10px rgba(31,34,51,.4);padding:6px}}
.nav ul{{list-style:none;display:grid;grid-template-columns:repeat(5,1fr);gap:2px}}
.tab{{display:flex;flex-direction:column;align-items:center;gap:2px;padding:6px 0;border-radius:11px;color:var(--mute);font-size:11.5px;font-weight:700}}
.tab svg{{width:22px;height:22px}}.tab[aria-current=true]{{color:var(--leaf);background:var(--soft)}}
/* --- khusus halaman ikan --- */
.pv{{padding:12px 14px;border-bottom:1px solid var(--line)}}
.lb{{display:block;font-size:12px;font-weight:700;color:var(--mute);margin-bottom:6px;text-transform:uppercase;letter-spacing:.05em}}
.sel{{width:100%;padding:10px 12px;border-radius:12px;border:1px solid var(--line);background:var(--surf);color:var(--ink);font:inherit;font-weight:700;font-size:14px;appearance:none;background-image:url('data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" width="12" height="8" viewBox="0 0 12 8"><path d="M1 1l5 5 5-5" stroke="%23585D76" stroke-width="2" fill="none" stroke-linecap="round"/></svg>');background-repeat:no-repeat;background-position:right 12px center}}
.sel:focus{{outline:3px solid #FFB020;outline-offset:1px}}
.prow{{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:11px 14px}}
.prow + .prow{{border-top:1px solid var(--line)}}
.pn{{font-size:14px;font-weight:600}}
.pv2{{white-space:nowrap;font-size:12.5px;color:var(--mute)}}.pv2 b{{font-size:15px;color:var(--ink)}}
.nws{{padding:4px 0}}
.nw{{display:block;padding:10px 14px}}
.nw + .nw{{border-top:1px solid var(--line)}}
.nt{{display:block;font-size:13.5px;font-weight:600;line-height:1.4}}
.nm2{{display:block;font-size:11.5px;color:var(--mute);margin-top:3px}}
.stale{{display:inline-block;font-size:10.5px;font-weight:800;background:var(--soft);color:var(--mute);padding:2px 7px;border-radius:99px;vertical-align:middle;margin-left:6px}}
@media(prefers-reduced-motion:reduce){{html{{scroll-behavior:auto}}}}
</style>
</head>
<body>
<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs><symbol id="ic-list" viewBox="0 0 24 24"><path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/></symbol><symbol id="ic-calc" viewBox="0 0 24 24"><rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 7h8M8 12h.01M12 12h.01M16 12h.01M8 16h.01M12 16h.01M16 16h.01"/></symbol><symbol id="ic-tag" viewBox="0 0 24 24"><path d="M20.6 13.4l-7.2 7.2a2 2 0 01-2.8 0L3 13V3h10l7.6 7.6a2 2 0 010 2.8zM7.5 7.5h.01"/></symbol><symbol id="ic-info" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/></symbol><symbol id="ic-chev" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></symbol><symbol id="ic-help" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 115 0c0 1.7-2.5 2-2.5 3.5M12 17h.01"/></symbol><symbol id="ic-moon" viewBox="0 0 24 24"><path d="M21 12.8A9 9 0 1111.2 3a7 7 0 009.8 9.8z"/></symbol><symbol id="ic-sun" viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></symbol></defs></svg>

<header class="top">
  <a class="brand" href="/" aria-label="Tarifharga">
    <svg class="logo" viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" rx="16"/><rect class="lb" x="15" y="32" width="7" height="16"/><rect class="lb" x="28.5" y="24" width="7" height="24"/><rect class="lb" x="42" y="16" width="7" height="32"/></svg>
    <span class="wm">tarifharga</span>
  </a>
  <time class="date num" datetime="{tanggal}">{t_disp}</time>
  <button class="sq" id="theme" type="button" aria-label="Ganti tema">
    <svg class="i-moon"><use href="#ic-moon"/></svg>
    <svg class="i-sun"><use href="#ic-sun"/></svg>
  </button>
</header>

<main>
<section>
  <p class="crumb"><a href="/">Beranda</a> › Harga Ikan</p>

  <h1>Harga Ikan <span>Hari Ini</span></h1>

  <div class="answer">
    <b>Jawaban singkat:</b> Per {t_disp}, rata-rata nasional {jawaban} per kg (tingkat konsumen, SP2KP Kemendag). Harga per provinsi dan harga pelabuhan tersedia di bawah.{prov_peek}
  </div>

  <p class="lead">Harga ikan konsumen dari pemantauan pasar SP2KP Kemendag, harga pelabuhan dari PIPP KKP, diperbarui otomatis setiap hari. Angka adalah acuan rata-rata, bukan harga di pasar Anda.</p>

  <h2 class="gh" style="margin-top:16px"><i style="--c:#0FA3A3"></i>Konsumen · per {t_disp}</h2>
  <p class="gm">SP2KP Kemendag · rata-rata nasional · per kg</p>

  <div class="grp">
{cards}
  </div>

  <h2 class="gh" style="margin-top:16px"><i style="--c:#2FA463"></i>{pipp_label}{pipp_stale}</h2>
  <p class="gm">PIPP KKP · harga rata-rata ikan didaratkan · per kg</p>

  <div class="grp">
{pipp_cards}
  </div>
{prov_section}
{news_section}

  <div class="txt">
    <h2>Rata-rata nasional vs harga pasar Anda</h2>
    <p>Angka di halaman ini adalah rata-rata nasional dan per provinsi. Harga ikan di pasar tradisional sangat dipengaruhi kesegaran (ikan hidup vs mati vs beku), ukuran, dan jarak dari lokasi pendaratan. Di daerah pesisir dekat pelabuhan, harga bisa jauh lebih murah daripada rata-rata nasional.</p>

    <h2>Kenapa harga ikan naik turun?</h2>
    <p>Faktor utama: cuaca dan musim (angin kencang membuat nelayan tidak melaut), pasokan hasil tangkapan, harga pakan untuk ikan budidaya, distribusi es dan transportasi, serta permintaan musiman (Lebaran, Imlek, hari raya). Ikan kembung dan tongkol biasanya paling fluktuatif karena bergantung hasil laut.</p>

    <h2>Ikan air tawar: lele, nila, gurame</h2>
    <p>Kementerian Perdagangan memantau lima komoditas ikan konsumsi utama (kembung, bandeng, teri, tongkol, udang). Untuk ikan air tawar seperti lele, nila, dan gurame, harga ditentukan di tingkat pembudidaya dan biasanya jauh lebih murah di sentra budidaya. Sebagai gambaran akhir 2026: lele Rp25.000–30.000/kg, nila sekitar Rp25.000/kg, dan gurame sekitar Rp45.000/kg di tingkat peternak (sumber: pemberitaan Antara dan laporan pembudidaya) — harga pasar konsumen biasanya lebih tinggi 20–40%.</p>
  </div>

  <div class="txt">
    <h2>Pertanyaan yang sering dicari</h2>

{faq_html}
  </div>

  <div class="hub">
    <h3>Kategori lain</h3>
    <div class="links">
      <a href="/">Beranda</a>
      <a href="/harga-sembako/">Harga Sembako</a>
      <a href="/harga-bbm/">Harga BBM</a>
      <a href="/harga-emas/">Harga Emas</a>
      <a href="/harga-lpg/">Harga LPG</a>
      <a href="/kurs-dolar/">Kurs Dolar</a>
      <a href="/tarif-listrik/">Tarif Listrik</a>
      <a href="/tarif-tol/">Tarif Tol</a>
    </div>
    <p class="legal">Tarifharga.com adalah situs informasi independen. Harga ikan dapat berubah sewaktu-waktu tergantung pasar dan daerah. Selalu cek harga terkini di pasar setempat sebelum berbelanja.</p>
  </div>
</section>
</main>

<nav class="nav" aria-label="Menu utama">
  <ul>
    <li><a class="tab" href="/" data-s="harga"><svg aria-hidden="true"><use href="#ic-list"/></svg>Harga</a></li>
    <li><a class="tab" href="/#hitung" data-s="hitung"><svg aria-hidden="true"><use href="#ic-calc"/></svg>Hitung</a></li>
    <li><a class="tab" href="/#promo" data-s="promo"><svg aria-hidden="true"><use href="#ic-tag"/></svg>Promo</a></li>
    <li><a class="tab" href="/#faq" data-s="faq"><svg aria-hidden="true"><use href="#ic-help"/></svg>FAQ</a></li>
    <li><a class="tab" href="/#info" data-s="info"><svg aria-hidden="true"><use href="#ic-info"/></svg>Info</a></li>
  </ul>
</nav>

<script>
(function(){{
  var d=document.querySelector('.top .date');
  if(d){{
    try{{
      var now=new Date();
      d.textContent=now.toLocaleDateString('id-ID',{{day:'numeric',month:'long',year:'numeric',timeZone:'Asia/Jakarta'}});
      d.setAttribute('datetime',now.toLocaleDateString('en-CA',{{timeZone:'Asia/Jakarta'}}));
    }}catch(e){{}}
  }}
  var b=document.getElementById('theme');
  if(!b)return;
  b.onclick=function(){{
    var t=document.documentElement.getAttribute('data-theme')==='dark'?'light':'dark';
    document.documentElement.setAttribute('data-theme',t);
    try{{localStorage.setItem('th-theme',t);}}catch(e){{}}
  }};
}})();
</script>
</body>
</html>'''
    PAGE_DIR.mkdir(parents=True, exist_ok=True)
    PAGE_FILE.write_text(html, encoding="utf-8")
    print(f"[gen] {PAGE_FILE} ({len(html):,} bytes)")
    return html


if __name__ == "__main__":
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    build(data)
