"""Many to many: memilih potongan footage untuk tiap video supaya hasilnya benar-benar berbeda.

Aturannya: satu pembuka, tiga isi yang menampilkan barang berbeda, satu penutup, dan tidak ada dua video yang terlalu mirip.
"""
import random
from collections import Counter

from .render import TidakBisa

ISI = 3
# Jumlah potongan yang boleh sama antara dua video.
SAMA_AKUN, BEDA_AKUN = 2, 1
BATAS_PEMBUKA = 5


def barang(p):
    """Kata pertama keterangan gambar menandai barangnya, misalnya facial wash, toner, atau krim."""
    return (p["isi_gambar"].split() or [""])[0]


def susun(potongan, lama, akun, jumlah, acak=None):
    """potongan: baris tabel. lama: daftar (akun, id potongan) dari video produk ini. Mengembalikan daftar susunan id."""
    acak = acak or random.Random()
    menurut = {p: [x for x in potongan if x["peran"] == p] for p in ("pembuka", "isi", "penutup")}
    if not menurut["pembuka"] or not menurut["penutup"] or len({x["footage"] for x in menurut["isi"]}) < ISI:
        raise TidakBisa("Potongan footage untuk produk ini belum cukup.")
    jenis = sorted({barang(x) for x in menurut["isi"]})
    beragam = len(jenis) >= ISI
    pakai = Counter(i for _, ids in lama for i in ids)
    pembuka = Counter(ids[0] for _, ids in lama if ids)
    ada = [(a, set(ids)) for a, ids in lama]
    hasil = []

    def pilih(calon, kecuali):
        calon = [c for c in calon if c["footage"] not in kecuali]
        if not calon:
            return None
        # Yang jarang dipakai didahulukan, dengan sedikit acak supaya urutannya tidak berpola.
        return min(calon, key=lambda c: pakai[c["id"]] + acak.random() * 1.5)

    for _ in range(jumlah):
        for _ in range(300):
            awal = pilih([p for p in menurut["pembuka"] if pembuka[p["id"]] < BATAS_PEMBUKA], ())
            if not awal:
                break
            susunan, footage = [awal], {awal["footage"]}
            terlihat = set()
            for bagian in ["isi"] * ISI + ["penutup"]:
                calon = [c for c in menurut[bagian] if bagian == "penutup" or not beragam or barang(c) not in terlihat]
                p = pilih(calon, footage)
                if not p:
                    break
                terlihat.add(barang(p))
                susunan.append(p)
                footage.add(p["footage"])
            ids = [p["id"] for p in susunan]
            if len(ids) == ISI + 2 and all(len(s & set(ids)) <= (SAMA_AKUN if a == akun else BEDA_AKUN) for a, s in ada):
                hasil.append(ids)
                ada.append((akun, set(ids)))
                pakai.update(ids)
                pembuka[ids[0]] += 1
                break
            # Calon yang gagal digeser ke belakang supaya percobaan berikutnya tidak mengulang susunan yang sama.
            for i in ids:
                pakai[i] += 0.05
        else:
            break
    return hasil
