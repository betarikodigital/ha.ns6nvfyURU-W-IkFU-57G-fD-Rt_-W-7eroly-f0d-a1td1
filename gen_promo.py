#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generator halaman /promo/ untuk tarifharga.com.

Membaca data_promo.json lalu menulis promo/index.html dengan desain
template yang sama persis dengan halaman kategori (harga-bbm, dst).

Pemakaian:
    python3 gen_promo.py

Perbarui data_promo.json (jadwal, kanal, FAQ, tanggal dicek) lalu
jalankan ulang script ini, commit, dan push.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data_promo.json")
OUT = os.path.join(HERE, "promo", "index.html")

BASE = "https://tarifharga.com/promo/"

# CSS template situs (identik dengan halaman kategori; sinkronkan manual
# bila ke depannya desain situs berubah).
CSS = r"""
:root{--w:420px;--sh:0 1px 2px rgba(31,34,51,.06),0 4px 14px -8px rgba(31,34,51,.2);--ink:#1F2233;--leaf:#FF4D2E;--paper:#F5F6FA;--surf:#fff;--soft:#EEF0F6;--line:#E3E6EF;--mute:#585D76;--steel:#464B63;--up:#D23B2A;--down:#13875B;--on:#fff;color-scheme:light}
:root[data-theme="dark"]{--sh:none;--ink:#EEF0F8;--paper:#12131C;--surf:#1B1D2A;--soft:#252838;--line:#2F3347;--mute:#A9AFCA;--steel:#C3C8DE;--up:#FF8F80;--down:#6FD6A0;--on:#12131C;color-scheme:dark}
*{box-sizing:border-box;margin:0;padding:0}
html{scroll-behavior:smooth}
body{font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--ink);background:var(--paper);line-height:1.45;-webkit-tap-highlight-color:transparent}
button{font:inherit;color:inherit;cursor:pointer;border:0;background:none;text-align:left}
a{text-decoration:none;color:inherit}
svg{display:block;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
:focus-visible{outline:3px solid #FFB020;outline-offset:2px}
.num{font-variant-numeric:tabular-nums}
.top{position:sticky;top:0;z-index:20;background:var(--paper);display:flex;align-items:center;gap:8px;max-width:var(--w);margin:0 auto;padding:calc(8px + env(safe-area-inset-top)) 14px 8px}
.brand{display:flex;align-items:center;gap:8px;font-size:18px;font-weight:600;letter-spacing:-.045em}
.logo{width:26px;height:26px}.logo rect{fill:var(--leaf);stroke:none}.logo .lb{fill:#fff}
:root[data-theme="dark"] .logo .lb{fill:#12131C}
.date{font-size:12px;font-weight:700;color:var(--mute);background:var(--soft);padding:5px 10px;border-radius:99px}
.sq{width:34px;height:34px;border-radius:11px;background:var(--soft);display:grid;place-items:center}.sq svg{width:18px;height:18px}
.i-sun{display:none}:root[data-theme="dark"] .i-sun{display:block}:root[data-theme="dark"] .i-moon{display:none}
main{max-width:var(--w);margin:0 auto;padding:6px 14px calc(96px + env(safe-area-inset-bottom))}
h1{font-size:19px;font-weight:600;line-height:1.25;margin:4px 0 8px}h1 span{color:var(--leaf)}
h2{font-size:19px;font-weight:600;margin-bottom:4px}
.sub{font-size:13.5px;color:var(--steel);margin-bottom:12px}
html.js .v{display:none}html.js .v.on{display:block}
section{margin-bottom:16px}
.brand{flex:1}body.sc .brand{flex:none}
.find{min-height:60px;padding:2px 0 8px}
body.sc .wm,body.sc .date{display:none}
.top .sb{flex:1;min-width:0}
.top .sb .input{min-height:42px;padding:9px 40px 9px 36px}.top .sb svg{top:12px}.top .clr{width:34px;height:34px}

.sb{position:relative}.sb svg{position:absolute;left:12px;top:16px;width:18px;height:18px;color:var(--mute)}
.input{width:100%;border:0;box-shadow:var(--sh);border-radius:12px;padding:10px 12px;font:inherit;font-size:16px;background:var(--surf);color:var(--ink);outline:none}
.sb .input{min-height:50px;padding:13px 46px 13px 40px;box-shadow:0 2px 12px -4px rgba(31,34,51,.28)}.input:focus{box-shadow:0 0 0 2px var(--leaf)}
.sb input::-webkit-search-cancel-button{display:none}
.clr{position:absolute;right:6px;top:50%;transform:translateY(-50%);width:38px;height:38px;display:grid;place-items:center;border-radius:11px;color:var(--mute)}
.clr[hidden]{display:none}.clr svg{position:static;width:18px;height:18px}
.chips{display:flex;gap:6px;overflow-x:auto;scrollbar-width:none;margin:2px -14px 8px;padding:2px 14px}
.chips::-webkit-scrollbar{display:none}
.chips button{flex:none;min-height:40px;display:inline-flex;align-items:center;padding:0 15px;border-radius:99px;background:var(--surf);box-shadow:var(--sh);font-size:13.5px;font-weight:700}
.chips button[aria-pressed=true]{background:var(--leaf);color:var(--on)}
#chips{-webkit-mask-image:linear-gradient(to right,#000 calc(100% - 34px),transparent);mask-image:linear-gradient(to right,#000 calc(100% - 34px),transparent)}
#chips.end{-webkit-mask-image:none;mask-image:none}
.sug{display:flex;align-items:center;gap:6px;overflow-x:auto;scrollbar-width:none;margin:0 -14px 8px;padding:0 14px;font-size:13px;color:var(--mute)}
.sug::-webkit-scrollbar{display:none}.sug>*{flex:none}.sug[hidden],.rc[hidden]{display:none}
.sug button,.empty button{padding:6px 12px;border-radius:99px;background:var(--surf);box-shadow:var(--sh);font-size:13px;font-weight:700;color:var(--ink)}
.rc{font-size:13px;color:var(--mute);margin:4px 2px}
.keys{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:2px 0 4px}
.keys[hidden]{display:none}
.kc{display:flex;flex-direction:column;gap:1px;background:var(--soft);border-radius:14px;padding:12px}
.kc small{font-size:12.5px;font-weight:600;color:var(--mute)}.kc b{font-size:18px;font-weight:600}.kc em{font-size:12px;margin-left:4px}
.kc em{font-style:normal;font-weight:600}.dn{color:var(--down)}.up{color:var(--up)}
.sum{font-size:13.5px;line-height:1.55;color:var(--steel);margin-bottom:6px}.sum span{font-weight:700;color:var(--ink)}
.trust{font-size:12.5px;color:var(--mute);margin-bottom:6px}
.gw{scroll-margin-top:64px}
.gh{display:flex;align-items:center;gap:8px;font-size:12.5px;font-weight:600;letter-spacing:.02em;text-transform:none;color:var(--mute);margin:24px 2px 2px}
.gh i{width:9px;height:9px;border-radius:3px;background:var(--c)}
.pg{margin-left:auto;font-size:12.5px;font-weight:700;letter-spacing:0;text-transform:none;color:var(--leaf)}
.gm{font-size:12.5px;color:var(--mute);margin:0 2px 8px}
.grp{background:var(--surf);box-shadow:var(--sh);border-radius:16px;overflow:hidden}
.it{scroll-margin-top:64px}.it:not([hidden])~.it:not([hidden]){border-top:1px solid var(--line)}
.it[hidden],.gw[hidden],#list[hidden]{display:none}
.rw{list-style:none;cursor:pointer;display:grid;grid-template-columns:1fr auto 16px;align-items:center;gap:10px;padding:9px 12px;min-height:48px}
.rw::-webkit-details-marker{display:none}
.chev{width:16px;height:16px;color:var(--mute);transition:transform .2s}details[open]>summary .chev{transform:rotate(90deg)}
.rw .n{min-width:0}.rw .n b{display:block;font-size:15px;font-weight:600;line-height:1.3}.rw .n small{font-size:12.5px;color:var(--mute)}
.rw .p{text-align:right;font-size:17px;font-weight:600;white-space:nowrap}
.d{display:block;font-size:12px;font-weight:600}
.dt{padding:0 12px 12px;font-size:13px}
.dt dl{display:grid;grid-template-columns:auto 1fr;gap:4px 12px;margin:8px 0}.dt dt{color:var(--mute)}.dt dd{font-weight:700;text-align:right}
.dt p{color:var(--steel);font-size:13px}.dt dd a{color:var(--leaf)}
.spark{width:100%;height:60px;margin-top:6px}
.spark .l{fill:none;stroke:currentColor;stroke-width:2.2;vector-effect:non-scaling-stroke}.spark .a{fill:currentColor;opacity:.14;stroke:none}
.spread{display:flex;height:10px;border-radius:5px;overflow:hidden;background:var(--up);margin-top:8px}.spread b{display:block;height:100%}
.empty{padding:26px;text-align:center;color:var(--mute);font-size:14px}.empty[hidden]{display:none}
.empty p{margin-bottom:10px}.empty .sg{display:flex;flex-wrap:wrap;gap:6px;justify-content:center}
.card{background:var(--surf);box-shadow:var(--sh);border-radius:18px;padding:16px;margin-bottom:10px}
.lbl{display:block;font-size:13px;font-weight:700;margin:0 0 5px}.field{margin-bottom:11px}
.res{border-radius:12px;padding:12px;background:var(--soft);font-size:14px;margin-bottom:14px}
.res dl{display:grid;grid-template-columns:1fr auto;gap:6px 12px}.res dd{font-weight:600;font-size:16px;text-align:right}
.note{font-size:12.5px;color:var(--mute);margin-top:8px}
.pl{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:12px;background:var(--surf);border:1px solid var(--line);border-radius:12px}
.pl b{font-size:14px;font-weight:600;display:block}.pl small{font-size:12.5px;color:var(--mute)}.pl span{font-size:12.5px;font-weight:600;color:var(--leaf);flex:none}
.ph{font-size:14px;font-weight:600;margin:16px 2px 6px}.pgrid{display:grid;grid-template-columns:1fr 1fr;gap:8px}
#info .pl{margin-bottom:8px}
details.q{background:var(--surf);box-shadow:var(--sh);border-radius:12px;margin-bottom:6px}
.q[hidden]{display:none}
.q summary{list-style:none;cursor:pointer;padding:12px;font-size:14px;font-weight:700;display:flex;justify-content:space-between;gap:10px}
.q summary::-webkit-details-marker{display:none}.q summary::after{content:"+";color:var(--leaf);font-size:18px;line-height:1}
.q[open] summary::after{content:"\2212"}.q p{padding:0 12px 12px;font-size:13.5px;color:var(--steel)}
.btn{display:block;width:100%;text-align:center;margin-top:10px;padding:12px;border-radius:12px;background:var(--soft);font-weight:700;font-size:14px}
.nav{position:fixed;left:50%;transform:translateX(-50%);bottom:max(10px,env(safe-area-inset-bottom));z-index:30;width:calc(100% - 28px);max-width:392px;background:var(--surf);border-radius:22px;box-shadow:0 10px 28px -10px rgba(31,34,51,.4);padding:6px}
.nav ul{list-style:none;display:grid;grid-template-columns:repeat(5,1fr);gap:2px}
.tab{display:flex;flex-direction:column;align-items:center;gap:2px;padding:6px 0;border-radius:11px;color:var(--mute);font-size:11.5px;font-weight:700}
.tab svg{width:22px;height:22px}.tab[aria-current=true]{color:var(--leaf);background:var(--soft)}
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.foot{font-size:12.5px;color:var(--mute);text-align:center}
.hub{margin-top:22px}.hub h3{font-size:15px;margin:0 2px 8px}
.links,.catlinks{display:flex;flex-wrap:wrap;gap:6px}
.links a,.catlinks a{padding:7px 13px;border-radius:99px;background:var(--surf);box-shadow:var(--sh);font-size:13.5px;font-weight:700}
.legal{font-size:12.5px;line-height:1.5;color:var(--mute);text-align:center;margin:14px 4px 0}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
/* skala jarak: 4 / 8 / 12 / 16 / 24 */
main{padding:4px 16px calc(96px + env(safe-area-inset-bottom))}
.top{padding-left:16px;padding-right:16px}
h1{margin:8px 0 12px;line-height:1.3}
.find{min-height:60px;padding:0 0 8px}
.chips{margin:0 -16px 12px;padding:2px 16px}
.keys{gap:8px;margin:0 0 8px}
.kc{padding:12px 14px;gap:2px}
.gh{margin:24px 4px 4px}
.gm{margin:0 4px 12px}
.rw{padding:12px 14px;min-height:56px;gap:12px}
.rw .n small{display:block;margin-top:2px}
.dt{padding:0 14px 14px}
.hub{margin-top:24px}.hub h3{margin:0 4px 8px}
.sum{margin-bottom:8px}.trust{margin-bottom:16px}
/* hierarki ukuran */
h1{font-size:22px;text-wrap:balance}
h2{font-size:18px}
.kc b{font-size:20px}
.rw .p{display:flex;align-items:baseline;justify-content:flex-end;gap:6px}.rw .p .d{display:inline}
.hub h3{font-size:12.5px;font-weight:600;letter-spacing:.05em;text-transform:uppercase;color:var(--mute)}
/* blok teks beranda */
.txt{margin-top:24px}
.txt h2{font-size:16px;font-weight:600;margin:0 4px 8px}
.txt p{font-size:13.5px;line-height:1.6;color:var(--steel);margin:0 4px 10px}
.txt ul{margin:0 4px 10px 22px;font-size:13.5px;line-height:1.6;color:var(--steel)}
.txt li{margin-bottom:4px}
.txt a{color:var(--leaf);font-weight:700}
/* rapikan tepi kiri: semua teks di 4px, bullet sejajar paragraf */
.hub .sum,.hub .trust{margin-left:4px;margin-right:4px}
.txt ul{list-style:none;margin:0 4px 10px}
.txt li{position:relative;padding-left:16px}
.txt li::before{content:"•";position:absolute;left:0;color:var(--leaf)}
/* beranda bersih: heading turun sedikit dari header, tetap rata kiri */
body.idle #harga h1{margin-top:15vh;margin-bottom:16px;font-size:26px}

.crumb{font-size:12.5px;color:var(--mute);margin:8px 4px 0}.crumb a{color:var(--leaf);font-weight:700}
.lead{font-size:13.5px;line-height:1.6;color:var(--steel);margin:0 4px 8px}
.pg2{margin-top:24px}
"""

SVG_DEFS = r"""
<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs><symbol id="ic-list" viewBox="0 0 24 24"><path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/></symbol><symbol id="ic-calc" viewBox="0 0 24 24"><rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 7h8M8 12h.01M12 12h.01M16 12h.01M8 16h.01M12 16h.01M16 16h.01"/></symbol><symbol id="ic-tag" viewBox="0 0 24 24"><path d="M20.6 13.4l-7.2 7.2a2 2 0 01-2.8 0L3 13V3h10l7.6 7.6a2 2 0 010 2.8zM7.5 7.5h.01"/></symbol><symbol id="ic-info" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/></symbol><symbol id="ic-chev" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></symbol><symbol id="ic-find" viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></symbol><symbol id="ic-help" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 115 0c0 1.7-2.5 2-2.5 3.5M12 17h.01"/></symbol><symbol id="ic-x" viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></symbol><symbol id="ic-moon" viewBox="0 0 24 24"><path d="M21 12.8A9 9 0 1111.2 3a7 7 0 009.8 9.8z"/></symbol><symbol id="ic-sun" viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></symbol></defs></svg>
"""

HEADER_TOP = r"""
<header class="top"><a class="brand" href="/" aria-label="Tarifharga"><svg class="logo" viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" rx="16"/><rect class="lb" x="15" y="32" width="7" height="16"/><rect class="lb" x="28.5" y="24" width="7" height="24"/><rect class="lb" x="42" y="16" width="7" height="32"/></svg><span class="wm">tarifharga</span></a><time class="date num" datetime="__DATE_ISO__">__DATE_TEKS__</time><button class="sq" id="theme" type="button" aria-label="Ganti tema"><svg class="i-moon"><use href="#ic-moon"/></svg><svg class="i-sun"><use href="#ic-sun"/></svg></button></header>
"""

KATEGORI_LAIN = [
    ("/", "Beranda"),
    ("/harga-sembako/", "Harga Sembako"),
    ("/harga-bbm/", "Harga BBM"),
    ("/tarif-listrik/", "Tarif Listrik"),
    ("/harga-lpg/", "Harga LPG"),
    ("/kurs-dolar/", "Kurs Dolar"),
    ("/tarif-tol/", "Tarif Tol"),
    ("/harga-emas/", "Harga Emas"),
    ("/umr/", "UMR Terbaru"),
    ("/gaji/", "Gaji"),
    ("/biaya-kuliah/", "Biaya Kuliah"),
    ("/harga-iphone-second/", "Harga iPhone Bekas"),
]


def render_program(p, dicek_teks):
    """Satu baris <details class="it"> untuk daftar program promo."""
    return f"""  <details class="it" id="{slug(p['brand'] + '-' + p['nama'])}">
    <summary class="rw">
      <span class="n"><b class="nm">{p['brand']} &ndash; {p['nama']}</b><small>{p['baris']}</small></span>
      <span class="p num"><span class="pr">{p['badge']}</span></span>
      <svg class="chev" aria-hidden="true"><use href="#ic-chev"/></svg>
    </summary>
    <div class="dt">
      <dl>
        <dt>Jadwal</dt><dd>{p['jadwal']}</dd>
        <dt>Jenis</dt><dd>{p['jenis']}</dd>
        <dt>Kanal cek</dt><dd>{p['kanal']}</dd>
        <dt>Detail</dt><dd><a href="{p['url']}" target="_blank" rel="noopener nofollow">{p['url_label']}</a></dd>
      </dl>
      <p>{p['catatan']}</p>
      <p class="note">Sumber: kanal resmi {p['brand']} &middot; Dicek {dicek_teks}</p>
    </div>
  </details>"""


def slug(text):
    import re
    s = text.lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s


def build(data):
    dicek_teks = data["dicek_teks"]
    dicek_iso = data["dicek"]
    lead = data["lead"].replace("{dicek_teks}", dicek_teks)
    title = f"{data['judul']} {data['judul_span']}: JSM, PTW, dan Katalog Mingguan | Tarifharga"

    istilah = "\n".join(
        f'  <div class="kc"><small>{i["arti"]}</small><b>{i["kode"]}</b><em>{i["detail"]}</em></div>'
        for i in data["istilah"]
    )

    program = "\n".join(render_program(p, dicek_teks) for p in data["program"])

    teks = "\n".join(
        f'<h2>{t["h2"]}</h2>\n' + "\n".join(f"<p>{p}</p>" for p in t["p"])
        for t in data["teks"]
    )

    kanal = "\n".join(
        f'<a class="pl" href="{k["url"]}" target="_blank" rel="noopener nofollow"><div><b>{k["nama"]}</b><small>{k["ket"]}</small></div></a>'
        for k in data["kanal_resmi"]
    )

    faq_vis = "\n".join(
        f'<details class="q"><summary>{f["q"]}</summary><p>{f["a"]}</p></details>'
        for f in data["faq"]
    )

    faq_ld = ",\n".join(
        f'{{ "@type": "Question", "name": {json.dumps(f["q"], ensure_ascii=False)}, '
        f'"acceptedAnswer": {{ "@type": "Answer", "text": {json.dumps(f["a"], ensure_ascii=False)} }} }}'
        for f in data["faq"]
    )

    item_ld = ",\n".join(
        f'{{ "@type": "ListItem", "position": {n}, "name": {json.dumps(p["brand"] + " " + p["nama"] + " (" + p["badge"] + ")", ensure_ascii=False)}, "url": "{BASE}#{slug(p["brand"] + "-" + p["nama"])}" }}'
        for n, p in enumerate(data["program"], 1)
    )

    kategori = "\n".join(f'    <a href="{u}">{t}</a>' for u, t in KATEGORI_LAIN)

    header = (
        HEADER_TOP.replace("__DATE_ISO__", dicek_iso)
        .replace("__DATE_TEKS__", dicek_teks)
        .strip()
    )

    return f"""<!doctype html>
<html lang="id">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#F5F6FA">
<script>(function(){{var t;try{{t=localStorage.getItem("th-theme");}}catch(e){{}}if(t!=="light"&&t!=="dark"){{t="light";}}document.documentElement.setAttribute("data-theme",t);document.documentElement.classList.add("js");}})();</script>
<title>{title}</title>
<meta name="description" content="{data['deskripsi_meta']}">
<meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1">
<meta name="author" content="Tarifharga">
<meta name="geo.region" content="ID">
<link rel="canonical" href="{BASE}">
<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="apple-touch-icon" href="/img/apple-touch-icon.png">
<link rel="manifest" href="/manifest.webmanifest">
<meta property="og:type" content="website"><meta property="og:locale" content="id_ID"><meta property="og:site_name" content="Tarifharga">
<meta property="og:title" content="{title}"><meta property="og:description" content="{data['deskripsi_meta']}"><meta property="og:url" content="{BASE}">
<meta property="og:image" content="https://tarifharga.com/img/og-tarifharga.png"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{title}"><meta name="twitter:description" content="{data['deskripsi_meta']}"><meta name="twitter:image" content="https://tarifharga.com/img/og-tarifharga.png">
<script type="application/ld+json">{{"@context":"https://schema.org","@type":"WebPage","@id":"{BASE}#webpage","name":{json.dumps(data['judul'] + ' ' + data['judul_span'], ensure_ascii=False)},"url":"{BASE}","inLanguage":"id-ID","dateModified":"{dicek_iso}","description":{json.dumps(data['deskripsi_meta'], ensure_ascii=False)},"isPartOf":{{"@id":"https://tarifharga.com/#website"}}}}</script><script type="application/ld+json">{{"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[{{"@type":"ListItem","position":1,"name":"Beranda","item":"https://tarifharga.com/"}},{{"@type":"ListItem","position":2,"name":"Promo","item":"{BASE}"}}]}}</script>
<style>{CSS.strip()}
.pg2{{margin-top:24px}}
</style>
<script type="application/ld+json">
{{
  "@context": "https://schema.org",
  "@graph": [
    {{
      "@type": "ItemList",
      "name": "Jadwal promo minimarket mingguan",
      "itemListElement": [
        {item_ld}
      ]
    }},
    {{
      "@type": "FAQPage",
      "mainEntity": [
        {faq_ld}
      ]
    }}
  ]
}}
</script>
</head>
<body>
{SVG_DEFS.strip()}
{header}
<main>
<section>
<p class="crumb"><a href="/">Beranda</a> &rsaquo; Promo</p>

<h1>{data['judul']} <span>{data['judul_span']}</span></h1>
<p class="lead">{lead}</p>

<!-- Jawaban cepat untuk AEO/GEO -->
<div class="keys" aria-label="Istilah promo utama">
{istilah}
</div>

<h2 class="gh" style="margin-top:16px"><i style="--c:#FF4D2E"></i>Jadwal promo mingguan</h2>
<p class="gm">Sumber: kanal resmi tiap jaringan &middot; dicek {dicek_teks}</p>

<div class="grp">
{program}
</div>

<div class="txt">
{teks}
</div>

<h3 class="ph">Kanal promo resmi</h3>
<div class="pgrid">
{kanal}
</div>

<div class="txt">
  <h2>Pertanyaan yang sering dicari</h2>
{faq_vis}
</div>

<div class="hub">
  <h3>Kategori lain</h3>
  <div class="links">
{kategori}
  </div>
  <p class="legal">{data['legal']}</p>
</div>
</section>
</main>
<nav class="nav" aria-label="Menu utama"><ul><li><a class="tab" href="/" data-s="harga"><svg aria-hidden="true"><use href="#ic-list"/></svg>Harga</a></li><li><a class="tab" href="/#hitung" data-s="hitung"><svg aria-hidden="true"><use href="#ic-calc"/></svg>Hitung</a></li><li><a class="tab" href="/promo/" data-s="promo" aria-current="true"><svg aria-hidden="true"><use href="#ic-tag"/></svg>Promo</a></li><li><a class="tab" href="/#faq" data-s="faq"><svg aria-hidden="true"><use href="#ic-help"/></svg>FAQ</a></li><li><a class="tab" href="/#info" data-s="info"><svg aria-hidden="true"><use href="#ic-info"/></svg>Info</a></li></ul></nav>
<script>(function(){{var b=document.getElementById('theme');if(!b)return;b.onclick=function(){{var t=document.documentElement.getAttribute('data-theme')==='dark'?'light':'dark';document.documentElement.setAttribute('data-theme',t);try{{localStorage.setItem('th-theme',t);}}catch(e){{}}}};}})();</script>
</body>
</html>
"""


def main():
    with open(DATA, encoding="utf-8") as f:
        data = json.load(f)
    out = build(data)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(out)
    print("OK ditulis:", OUT, f"({len(out):,} karakter)")


if __name__ == "__main__":
    main()
