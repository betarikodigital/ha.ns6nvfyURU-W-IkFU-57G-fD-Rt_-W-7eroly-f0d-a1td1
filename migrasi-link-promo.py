#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Migrasi tautan nav "Promo" di semua halaman lama tarifharga.com.

Tab "Promo" di navigasi bawah halaman kategori & wilayah semula menunjuk
ke beranda/#promo. Setelah halaman /promo/ ada, arahkan langsung ke sana.

Pemakaian (jalankan SEKALI dari root repo, lalu commit):
    python3 migrasi-link-promo.py

Script ini idempoten: aman dijalankan berulang.
Hanya mengubah pola tab nav: <a class="tab" href="/#promo" ...>
Halaman beranda (index.html root) TIDAK diubah karena memakai #promo
untuk routing section internal.
"""
import os
import re

PATTERN = re.compile(
    r'(<a class="tab" href=")/#promo(" data-s="promo")'
)
SKIP = {os.path.join("promo", "index.html"), "index.html"}
TOTAL_FILES = 0
TOTAL_PATCHED = 0


def main():
    global TOTAL_FILES, TOTAL_PATCHED
    for root, _, files in os.walk("."):
        if ".git" in root or "node_modules" in root:
            continue
        for name in files:
            if not name.endswith(".html"):
                continue
            rel = os.path.join(root, name)
            rel_posix = os.path.relpath(rel).replace(os.sep, "/")
            if rel_posix in SKIP:
                continue
            TOTAL_FILES += 1
            with open(rel, encoding="utf-8") as f:
                src = f.read()
            new, n = PATTERN.subn(r"\1/promo/\2", src)
            if n:
                with open(rel, "w", encoding="utf-8") as f:
                    f.write(new)
                TOTAL_PATCHED += 1
                print(f"  diubah ({n}x): {rel_posix}")
    print(f"\nSelesai: {TOTAL_PATCHED} dari {TOTAL_FILES} file HTML diubah.")
    if not TOTAL_PATCHED:
        print("Tidak ada yang perlu diubah (mungkin sudah dimigrasi).")


if __name__ == "__main__":
    main()
