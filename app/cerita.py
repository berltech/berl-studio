"""Copy per adegan: tiap kalimat terikat ke satu adegan yang benar-benar ada di footage, lalu klipnya dipilih dari adegan itu.

Variasi dibuat dengan menukar klip yang adegannya sama, jadi teks dan gambar tetap cocok di semua video.
"""
import hashlib
import json
import random
import re
from collections import Counter

from .render import TidakBisa, lapisan

MIN, MAKS = 3, 6
KATA = 8


def lama(teks):
    """Cukup untuk dibaca sekali tanpa buru-buru. Potongan footage panjangnya 2,4 detik, jadi itu batas atasnya."""
    return round(min(2.35, max(1.5, 0.6 + 0.3 * len(teks.split()))), 2)


def baca_adegan(conn, produk):
    """{kode: keterangan dan klipnya} untuk satu produk. Adegan yang klipnya tidak aktif semua tidak ikut."""
    hasil = {}
    for r in conn.execute("""select a.kode, a.keterangan, a.letak, p.id, p.footage from adegan a join potongan p on p.produk = a.produk and p.adegan = a.kode
                             where a.produk = %s and p.aktif order by a.kode, p.id""", (produk,)):
        hasil.setdefault(r["kode"], dict(keterangan=r["keterangan"], letak=r["letak"], klip=[]))["klip"].append(dict(id=r["id"], footage=r["footage"]))
    return hasil


def periksa(alur, ada, folder_produk):
    if not MIN <= len(alur) <= MAKS:
        raise TidakBisa(f"Satu cerita berisi {MIN} sampai {MAKS} adegan.")
    perlu = Counter(a["adegan"] for a in alur)
    for a in alur:
        if a["adegan"] not in ada:
            raise TidakBisa(f"Adegan {a['adegan'] or 'kosong'} tidak ada di footage produk ini.")
        if not a["teks"].strip():
            raise TidakBisa("Ada adegan yang teksnya kosong.")
        if len(a["teks"].split()) > KATA:
            raise TidakBisa(f"Teks \"{a['teks'][:40]}\" lebih dari {KATA} kata, tidak sempat dibaca.")
        if perlu[a["adegan"]] > len(ada[a["adegan"]]["klip"]):
            raise TidakBisa(f"Adegan {a['adegan']} dipakai {perlu[a['adegan']]} kali, padahal klipnya hanya {len(ada[a['adegan']]['klip'])}.")
        lapisan("1", {"copy_1": a["teks"]}, folder_produk)


def pilih(alur, ada, lalu, jumlah, acak=None):
    """lalu: susunan klip yang sudah pernah dibuat untuk cerita dan akun ini, ditambah semua pemakaian klip. Mengembalikan daftar susunan baru."""
    acak = acak or random.Random()
    sudah, pakai, hasil = {tuple(x) for x in lalu["susunan"]}, Counter(lalu["pakai"]), []
    for _ in range(jumlah):
        for _ in range(120):
            susunan, orang = [], None
            for a in alur:
                calon = [k for k in ada[a["adegan"]]["klip"] if k["id"] not in {x["id"] for x in susunan}]
                # Orang yang sama dipertahankan sepanjang cerita sejauh klipnya ada, supaya terasa satu kejadian.
                ikut = a["adegan"].startswith("orang-")
                k = min(calon, key=lambda c: pakai[c["id"]] * 0.6 + acak.random() * 2 - (1.6 if ikut and orang == c["footage"] else 0))
                orang = k["footage"] if ikut else orang
                susunan.append(k)
            ids = tuple(k["id"] for k in susunan)
            if ids not in sudah:
                sudah.add(ids)
                pakai.update(ids)
                hasil.append(list(ids))
                break
        else:
            break
    return hasil


def susun(conn, produk, cerita, akun, jumlah, folder_produk):
    """Mengembalikan (video siap antre, masalah). cerita: daftar alur."""
    ada, siap, masalah = baca_adegan(conn, produk), [], []
    if not ada:
        raise TidakBisa(f"Klip {produk} belum punya kode adegan, jadi copy per adegan belum bisa dipakai. Pakai template lain dulu.")
    lama_ = conn.execute("select akun, isi from video where footage = %s and isi ? 'potongan'", (f"produk:{produk}",)).fetchall()
    pakai = Counter(i for v in lama_ for i in v["isi"]["potongan"])
    for no, alur in enumerate(cerita, 1):
        try:
            periksa(alur, ada, folder_produk)
        except TidakBisa as e:
            masalah.append(f"Cerita {no}: {e}")
            continue
        for a in akun:
            susunan = pilih(alur, ada, dict(susunan=[v["isi"]["potongan"] for v in lama_ if v["isi"].get("alur") == alur], pakai=pakai), jumlah)
            if len(susunan) < jumlah:
                masalah.append(f"Cerita {no}: hanya {len(susunan)} dari {jumlah} video yang bisa berbeda untuk @{a}.")
            for ids in susunan:
                pakai.update(ids)
                lama_.append(dict(akun=a, isi=dict(alur=alur, potongan=ids)))
                sidik = hashlib.sha256(json.dumps([produk, a, [(x["adegan"], re.sub(r"\W+", " ", x["teks"]).lower().strip()) for x in alur], ids]).encode()).hexdigest()
                siap.append(dict(baris=no, footage=f"produk:{produk}", akun=a, template="3", jumlah=1, sidik=sidik, caption="",
                                 isi=dict(copy_1=alur[0]["teks"], copy_2=alur[1]["teks"], copy_3=alur[-1]["teks"], alur=alur, potongan=ids, letak=[ada[x["adegan"]]["letak"] for x in alur])))
    return siap, masalah


def tahapan(alur, letak=None):
    """(detik tiap klip, daftar [teks, mulai, selesai, letak]). Teks yang sama di adegan bersebelahan disatukan."""
    detik, teks, t = [lama(a["teks"]) for a in alur], [], 0.0
    for a, d, di in zip(alur, detik, letak or ["atas"] * len(alur)):
        if teks and teks[-1][0] == a["teks"] and teks[-1][3] == di:
            teks[-1][2] = round(t + d, 3)
        else:
            teks.append([a["teks"], round(t, 3), round(t + d, 3), di])
        t += d
    return detik, teks
