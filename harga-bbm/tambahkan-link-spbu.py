#!/usr/bin/env python3
"""
tambahkan-link-spbu.py — Sisipkan tautan "Cari SPBU terdekat" & "Kalkulator BBM"
ke semua halaman provinsi harga-bbm (39 wilayah). Idempoten: file yang sudah
berisi tautan dilewati.

Cara pakai (jalankan dari root repo):
    python3 tambahkan-link-spbu.py
    python3 tambahkan-link-spbu.py --root /path/ke/repo
"""
import argparse, glob, os, re, sys

LINK_BLOCK = (
    '<p>Siap mengisi bensin? '
    '<a href="/harga-bbm/spbu/">Cari SPBU terdekat</a> dari lokasi Anda, '
    'atau <a href="/harga-bbm/kalkulator/">hitung biaya isi tangki</a>.</p>'
)

def insert(html):
    """Sisipkan tautan di bagian 'Info harga BBM <wilayah>' (paragraf terakhir
    seksi .txt itu). Bila pola tidak ketemu, coba sebelum komentar WILAYAH atau
    hub pertama."""
    if "/harga-bbm/spbu/" in html:
        return None  # sudah ada -> lewati
    # 1) setelah paragraf terakhir seksi "Info harga BBM ..."
    pat = re.compile(r'(<div class="txt">\s*<h2>Info harga[^<]*</h2>.*?</p>)', re.S)
    m = pat.search(html)
    if m:
        return html[:m.end()] + "\n  " + LINK_BLOCK + html[m.end():]
    # 2) sebelum komentar WILAYAH:START
    if "<!-- WILAYAH:START -->" in html:
        i = html.index("<!-- WILAYAH:START -->")
        return html[:i] + '  <div class="txt">\n  ' + LINK_BLOCK + "\n  </div>\n  " + html[i:]
    # 3) sebelum div.hub pertama
    m = re.search(r'<div class="hub">', html)
    if m:
        i = m.start()
        return html[:i] + '  <div class="txt">\n  ' + LINK_BLOCK + "\n  </div>\n  " + html[i:]
    return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".", help="root repo (default: .)")
    args = ap.parse_args()
    files = sorted(glob.glob(os.path.join(args.root, "harga-bbm", "*", "index.html")))
    if not files:
        print("Tidak ada harga-bbm/*/index.html di", args.root); sys.exit(1)
    changed = skipped = 0
    for path in files:
        html = open(path, encoding="utf-8").read()
        out = insert(html)
        if out is None:
            if "/harga-bbm/spbu/" in html:
                skipped += 1; print("  lewati (sudah ada):", path)
            else:
                print("  GAGAL (titik sisip tak ketemu):", path)
            continue
        open(path, "w", encoding="utf-8").write(out)
        changed += 1; print("  diperbarui:", path)
    print(f"\nSelesai: {changed} diperbarui, {skipped} dilewati, dari {len(files)} halaman provinsi.")

if __name__ == "__main__":
    main()
