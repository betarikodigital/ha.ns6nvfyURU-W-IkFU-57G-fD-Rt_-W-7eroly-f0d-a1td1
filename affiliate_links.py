#!/usr/bin/env python3
"""
affiliate_links.py — link afiliasi Shopee otomatis tanpa copas per produk.

Latar belakang: Shopee Affiliate untuk akun personal tidak menyediakan API
publik (info dari CS Shopee). Link komisi dihasilkan lewat konstruksi
resmi an_redir yang didokumentasikan Shopee Affiliate Help Center:

  https://s.shopee.co.id/an_redir?origin_link={url_produk_encoded}
      &affiliate_id={id_afiliatmu}&sub_id={penanda_sumber}

Cara pakai (sekali saja oleh pemilik situs):
1. Login Shopee Affiliate (app/web), salin affiliate_id numerik milikmu
   dari dashboard/link afiliasi yang sudah kamu buat.
2. Tulis affiliate_id itu ke affiliate.json ("affiliate_id").
   Affiliate ID adalah pengenal publik yang selalu muncul di link
   afiliasi — bukan password/secret. Jangan pernah membagikan password,
   OTP, atau cookie sesi akunmu ke siapa pun, termasuk script ini.
3. Sistem (step workflow "Link afiliasi Shopee", jalan tiap run) akan:
   - melewati shortlink s.shopee.co.id yang sudah ada di halaman
     (diperlakukan sebagai link afiliasi hasil salinan pemilik situs);
   - mengganti href URL produk shopee.co.id polos (hasil update list
     harian) dengan link an_redir ber-tracking milikmu;
   - menambah rel="sponsored nofollow noopener" dan disclosure afiliasi.
   Produk baru di halaman otomatis ikut terkonversi pada run berikutnya.

Override manual (opsional): isi peta "links" di affiliate.json dengan
"{url_produk_bersih_atau_shortlink}": "{link_afiliatmu}". Entri manual
selalu didahulukan daripada konstruksi an_redir.

Tanpa affiliate_id dan tanpa entri manual, script tidak mengubah apa pun.
"""

import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG_FILE = ROOT / "affiliate.json"
PAGES = ["produk-terlaris-shopee/index.html"]
AN_REDIR = "https://s.shopee.co.id/an_redir"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"

HREF_RE = re.compile(r'<a\b[^>]*href="([^"]+)"[^>]*>', re.I)
SHOPEE_HOSTS = {"shopee.co.id", "www.shopee.co.id"}
SHORT_HOSTS = {"s.shopee.co.id", "shope.ee", "id.shp.ee", "s.shopee.com"}
DISCLOSURE = (
    '<p class="note" data-affiliate-disclosure>Beberapa tautan di halaman ini adalah tautan afiliasi. '
    "Jika Anda membeli lewat tautan tersebut, kami dapat menerima komisi tanpa biaya tambahan untuk Anda.</p>"
)


def clean_origin(url: str) -> str:
    p = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, "", ""))


def load_config() -> dict:
    cfg = {"affiliate_id": "", "sub_prefix": "tarifharga", "links": {}, "resolved": {}}
    if CONFIG_FILE.exists():
        try:
            raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg.update({k: raw[k] for k in ("affiliate_id", "sub_prefix", "links", "resolved") if k in raw})
        except (json.JSONDecodeError, OSError) as exc:
            print(f"[WARN] affiliate.json tidak terbaca ({exc}); memakai konfigurasi kosong", file=sys.stderr)
    if not isinstance(cfg.get("links"), dict):
        cfg["links"] = {}
    if not isinstance(cfg.get("resolved"), dict):
        cfg["resolved"] = {}
    return cfg


def save_config(cfg: dict):
    CONFIG_FILE.write_text(json.dumps(cfg, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def resolve_shortlink(url: str) -> str | None:
    """Ikuti redirect shortlink Shopee, kembalikan URL produk bersih."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=25) as r:
            final = r.geturl()
    except Exception as exc:  # noqa: BLE001
        print(f"[WARN] gagal resolve {url[:80]}: {exc}", file=sys.stderr)
        return None
    p = urllib.parse.urlsplit(final)
    if p.netloc not in SHOPEE_HOSTS:
        return None
    return clean_origin(final)


def build_anredir(origin: str, affiliate_id: str, sub_prefix: str) -> str:
    parts = [s for s in urllib.parse.urlsplit(origin).path.split("/") if s]
    sub = sub_prefix
    if parts:
        sub = f"{sub_prefix}-{parts[-1]}"
    qs = urllib.parse.urlencode(
        {
            "origin_link": origin,
            "affiliate_id": affiliate_id,
            "sub_id": sub[:255],
        },
        quote_via=urllib.parse.quote,
    )
    return f"{AN_REDIR}?{qs}"


def main():
    cfg = load_config()
    affiliate_id = str(cfg.get("affiliate_id") or "").strip()
    sub_prefix = str(cfg.get("sub_prefix") or "tarifharga").strip() or "tarifharga"
    links: dict = cfg["links"]
    resolved: dict = cfg["resolved"]

    if affiliate_id and not affiliate_id.isdigit():
        print(f"[WARN] affiliate_id tidak numerik ({affiliate_id!r}); konstruksi an_redir dilewati", file=sys.stderr)
        affiliate_id = ""
    have_anredir = bool(affiliate_id)
    if not have_anredir and not links:
        print("affiliate_id/link manual belum diisi di affiliate.json — tidak ada perubahan link.")

    replaced_manual = 0
    replaced_anredir = 0
    resolved_new = 0

    for rel in PAGES:
        page = ROOT / rel
        if not page.exists():
            print(f"[WARN] halaman tidak ada: {rel}", file=sys.stderr)
            continue
        text = page.read_text(encoding="utf-8")
        orig = text

        def repl_tag(tag: str, url: str) -> str:
            nonlocal replaced_manual, replaced_anredir, resolved_new
            try:
                parsed = urllib.parse.urlsplit(url)
            except ValueError:
                return tag
            host = parsed.netloc
            if host not in SHOPEE_HOSTS and host not in SHORT_HOSTS:
                return tag
            clean = clean_origin(url)

            target = None
            manual = links.get(clean) or links.get(url)
            if manual and str(manual).startswith("https://"):
                target = str(manual)
                replaced_manual += 1
            elif have_anredir and host in SHOPEE_HOSTS:
                # Shortlink s.shopee.co.id yang sudah ada dibiarkan apa
                # adanya: itu link hasil salinan pemilik dari dashboard
                # afiliatnya sendiri. Hanya URL produk polos yang
                # dikonversi agar produk baru dari update list ikut
                # ter-tracking tanpa copas link per produk.
                target = build_anredir(clean, affiliate_id, sub_prefix)
                replaced_anredir += 1
            if not target:
                return tag

            new_tag = tag.replace(f'href="{url}"', f'href="{target}"', 1)
            if "rel=" in new_tag:
                new_tag = re.sub(
                    r'(rel=)"([^"]*)"',
                    lambda rm: rm.group(1) + '"' + " ".join(sorted(set(rm.group(2).split()) | {"sponsored", "nofollow", "noopener"})) + '"',
                    new_tag,
                    count=1,
                )
            else:
                new_tag = new_tag.replace("<a", '<a rel="sponsored nofollow noopener"', 1)
            return new_tag

        text = HREF_RE.sub(lambda m: repl_tag(m.group(0), m.group(1)), text)

        if (replaced_manual or replaced_anredir or re.search(r'rel="[^"]*\bsponsored\b', text)) \
                and "data-affiliate-disclosure" not in text and "</h1>" in text:
            text = text.replace("</h1>", "</h1>\n" + DISCLOSURE, 1)

        if text != orig:
            page.write_text(text, encoding="utf-8")
            print(f"{rel}: diperbarui")
        else:
            print(f"{rel}: tidak berubah")

    cfg["links"] = links
    cfg["resolved"] = resolved
    save_config(cfg)
    print(
        f"Selesai. Manual: {replaced_manual} | an_redir: {replaced_anredir} | "
        f"resolve baru: {resolved_new} | total resolved tersimpan: {len(resolved)}"
    )


if __name__ == "__main__":
    main()
