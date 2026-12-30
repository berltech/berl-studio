"""Membaca daftar video dari spreadsheet dan memeriksa tiap baris sebelum masuk antrean."""
import csv
import hashlib
import io
import json
import re
import urllib.error
import urllib.request

from .render import TEMPLATE, TidakBisa, lapisan

KOLOM = ["footage", "akun", "jumlah", "template", "copy_1", "copy_2", "copy_3", "produk_1", "produk_2", "posisi_produk", "warna", "gaya", "caption"]
MAKS_BARIS = 300
MAKS_JUMLAH = 60


def id_sheet(link):
    """Hanya Google Sheets yang diterima, dan alamatnya disusun ulang dari ID supaya server tidak bisa diarahkan ke tempat lain."""
    m = re.match(r"https://docs\.google\.com/spreadsheets/d/([\w-]{20,})", link.strip())
    if not m:
        raise TidakBisa("Link harus berupa Google Sheets.")
    return m[1]


def unduh_sheet(link):
    gid = re.search(r"[#?&]gid=(\d+)", link)
    url = f"https://docs.google.com/spreadsheets/d/{id_sheet(link)}/export?format=csv" + (f"&gid={gid[1]}" if gid else "")
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            if "text/csv" not in r.headers.get("Content-Type", ""):
                raise TidakBisa("Spreadsheet belum bisa dibaca. Ubah aksesnya jadi siapa saja yang punya link.")
            return r.read(5_000_000).decode("utf-8-sig")
    except (urllib.error.URLError, TimeoutError):
        raise TidakBisa("Spreadsheet belum bisa dibaca. Ubah aksesnya jadi siapa saja yang punya link.") from None


def kunci_footage(nilai):
    m = re.search(r"(?:/d/|[?&]id=)([\w-]{20,})", nilai)
    if "drive.google.com" in nilai or "docs.google.com" in nilai:
        if "/folders/" in nilai or not m:
            raise TidakBisa("Link footage harus menuju satu file, bukan folder.")
        return f"drive:{m[1]}"
    if "/" in nilai or nilai.startswith("."):
        raise TidakBisa("Footage harus link Google Drive atau nama file di server.")
    return nilai


def baca(teks, pemilik, folder_produk, produk=()):
    """pemilik adalah pasangan footage dan akun yang sudah tercatat. produk adalah kode yang punya potongan footage.
    Baris berisi kode produk menghasilkan video campuran sebanyak kolom jumlah. Mengembalikan (baris siap, baris bermasalah)."""
    rows = csv.DictReader(io.StringIO(teks))
    judul = [(c or "").strip().lower() for c in rows.fieldnames or []]
    kurang = [k for k in ("footage", "akun", "template", "copy_1") if k not in judul]
    if kurang:
        raise TidakBisa(f"Kolom belum ada: {', '.join(kurang)}.")
    rows.fieldnames = judul
    siap, masalah, pemilik, sidik_ada = [], [], dict(pemilik), set()
    for nomor, r in enumerate(rows, 2):
        r = {k: (r.get(k) or "").strip() for k in KOLOM}
        if not any(r.values()):
            continue
        if len(siap) + len(masalah) >= MAKS_BARIS:
            raise TidakBisa(f"Maksimal {MAKS_BARIS} baris sekali proses.")
        try:
            akun = r["akun"].lstrip("@").lower()
            if not r["footage"] or not akun:
                raise TidakBisa("Kolom footage dan akun wajib diisi.")
            campuran = r["footage"].upper() in produk
            if not campuran and re.fullmatch(r"[A-Za-z0-9]{2,8}", r["footage"]):
                raise TidakBisa(f"Produk {r['footage'].upper()} belum punya potongan footage. Yang tersedia: {', '.join(sorted(produk)) or 'belum ada'}.")
            if r["jumlah"] and not (r["jumlah"].isdigit() and 1 <= int(r["jumlah"]) <= MAKS_JUMLAH):
                raise TidakBisa(f"Kolom jumlah diisi angka 1 sampai {MAKS_JUMLAH}.")
            jumlah = int(r["jumlah"] or 1)
            if jumlah > 1 and not campuran:
                raise TidakBisa("Kolom jumlah hanya untuk kode produk. Untuk satu footage, tulis satu baris per copy.")
            kunci = f"produk:{r['footage'].upper()}" if campuran else kunci_footage(r["footage"])
            template = r["template"].lower().removeprefix("template").strip()
            if not campuran and pemilik.setdefault(kunci, akun) != akun:
                raise TidakBisa(f"Footage ini sudah dipakai akun @{pemilik[kunci]}. Satu footage hanya untuk satu akun.")
            isi = {k: r[k] for k in ("copy_1", "copy_2", "copy_3", "produk_1", "produk_2") if k in TEMPLATE.get(template, {}).get("wajib", ["copy_1"])}
            if template == "2" and r["posisi_produk"]:
                isi["posisi_produk"] = r["posisi_produk"].lower()
            if r["warna"].lower() not in ("", "olah", "asli"):
                raise TidakBisa("Kolom warna diisi asli untuk footage yang sudah jadi, atau dikosongkan supaya diolah.")
            if r["warna"].lower() == "asli" and not campuran:
                isi["warna"] = "asli"
            lapisan(template, isi, folder_produk)
            # Gaya diperiksa di sini tetapi tidak ikut sidik: footage dan copy yang sama dengan gaya lain tetap dianggap video yang sama.
            gaya = {"gaya": r["gaya"].lower()} if r["gaya"] else {}
            if gaya:
                lapisan(template, {**isi, **gaya}, folder_produk)
            sidik = hashlib.sha256(json.dumps([kunci, *([akun] if campuran else []), template, {k: re.sub(r"\W+", " ", v).lower().strip() for k, v in isi.items()}], sort_keys=True).encode()).hexdigest()
            if sidik in sidik_ada:
                raise TidakBisa("Sama persis dengan baris lain di atasnya.")
            sidik_ada.add(sidik)
            siap.append(dict(baris=nomor, footage=kunci, akun=akun, template=template, isi={**isi, **gaya}, caption=r["caption"], sidik=sidik, jumlah=jumlah if campuran else 0))
        except TidakBisa as e:
            masalah.append(dict(baris=nomor, pesan=str(e)))
    return siap, masalah
