#!/usr/bin/env python3
"""
fix_urls.py — Perbaiki bug canonical/URL slash-ganda di situs tarifharga.com.

Bug: sebagian template menulis URL sebagai "https://tarifharga.com//harga-bbm/"
     (slash ganda setelah domain). Ini merusak sinyal canonical ke Google.

Perbaikan: "https://tarifharga.com//path" -> "https://tarifharga.com/path"
           (juga menangani varian www dan triple-slash)

AMAN:
  - Tidak menyentuh URL protocol-relative yang sah (//fonts.googleapis.com dll.)
    karena pola hanya menempel pada nama domain tarifharga.com.
  - Idempotent: dijalankan berulang pun hasilnya sama (tidak ada perubahan kedua).
  - Hanya memproses file teks: .html .xml .json .txt .md .webmanifest

Pemakaian:
    python3 fix_urls.py            # perbaiki semua file di folder ini ke bawah
    python3 fix_urls.py --check    # hanya laporan, tanpa menulis apa pun

Untuk jaring pengaman permanen, tambahkan di .github/workflows/update.yml
sebelum langkah "git add -A":
    - run: python fix_urls.py || true
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# Pola: domain tarifharga.com (dengan/tau www, http/https) diikuti 2+ slash.
# Menempel pada domain -> URL protocol-relative sah tidak mungkin ikut kena.
DOMAIN_MULTI_SLASH = re.compile(
    r"(https?://(?:www\.)?tarifharga\.com)/{2,}"
)

TEXT_EXT = {".html", ".xml", ".json", ".txt", ".md", ".webmanifest"}


def fix_text(text: str) -> tuple[str, int]:
    """Kembalikan (teks_baru, jumlah_kemunculan_yang_diperbaiki)."""
    count = 0

    def repl(m: re.Match) -> str:
        nonlocal count
        count += 1
        return m.group(1) + "/"

    return DOMAIN_MULTI_SLASH.sub(repl, text), count


def main() -> int:
    ap = argparse.ArgumentParser(description="Perbaiki URL slash-ganda tarifharga.com")
    ap.add_argument("--check", action="store_true",
                    help="hanya laporan, jangan tulis file")
    ap.add_argument("root", nargs="?", default=".",
                    help="folder root repo (default: folder sekarang)")
    args = ap.parse_args()

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"ERROR: folder tidak ditemukan: {root}", file=sys.stderr)
        return 2

    files_changed = 0
    total_fixes = 0

    for path in sorted(root.rglob("*")):
        # lewati .git dan non-file
        if ".git" in path.parts or not path.is_file():
            continue
        if path.suffix.lower() not in TEXT_EXT:
            continue
        try:
            original = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # file biner / tidak terbaca -> lewati

        fixed, n = fix_text(original)
        if n == 0:
            continue

        files_changed += 1
        total_fixes += n
        rel = path.relative_to(root)
        if args.check:
            print(f"  [CEK] {rel}: {n} kemunculan")
        else:
            path.write_text(fixed, encoding="utf-8")
            print(f"  [FIX] {rel}: {n} kemunculan diperbaiki")

    mode = "Pemeriksaan" if args.check else "Perbaikan"
    print(f"\n{mode} selesai: {files_changed} file, {total_fixes} kemunculan "
          f"{'ditemukan' if args.check else 'diperbaiki'}.")

    if total_fixes == 0:
        print("Sudah bersih — tidak ada URL slash-ganda tersisa.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
