"""Pekerja video: membaca antrean, mengambil footage dari Google Drive, lalu merender satu per satu."""
import hashlib
import logging
import os
import re
import shutil
import time
import urllib.request
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from . import cerita, render

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("video")
DASAR = Path(os.environ.get("PRODUKSI", "/produksi"))
FOOTAGE, OLAHAN, HASIL, PRODUK = (DASAR / n for n in ("footage", "olahan", "hasil", "produk"))
MAKS_FILE = 3 * 1024**3
SISA_DISK = 15 * 1024**3


def unduh_drive(fid, file, maks, apa):
    if file.is_file():
        return file
    if shutil.disk_usage(DASAR).free < SISA_DISK:
        raise render.TidakBisa("Penyimpanan server hampir penuh. Hapus video lama dulu.")
    part = file.with_name(file.name + ".part")
    try:
        with urllib.request.urlopen(f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t", timeout=60) as r:
            if "text/html" in r.headers.get("Content-Type", ""):
                isi = r.read(20000).decode(errors="replace")
                if "Too many users" in isi:
                    raise render.TidakBisa(f"{apa} sedang dibatasi Google karena terlalu sering diunduh. Coba lagi besok, atau salin filenya ke folder lain.")
                raise render.TidakBisa(f"{apa} tidak bisa diunduh. Pastikan link Drive-nya bisa dibuka siapa saja yang punya link.")
            total = 0
            with open(part, "wb") as out:
                while potong := r.read(1 << 20):
                    total += len(potong)
                    if total > maks:
                        raise render.TidakBisa(f"{apa} terlalu besar.")
                    out.write(potong)
        part.replace(file)
    except OSError as e:
        raise render.TidakBisa(f"{apa} gagal diunduh dari Google Drive. Coba lagi nanti.") from e
    finally:
        part.unlink(missing_ok=True)
    return file


def ambil_foto(fid):
    return unduh_drive(fid, PRODUK / f"drive-{fid}", 30 * 1024**2, "Foto produk")


def ambil_footage(kunci):
    """Kunci adalah nama file di folder footage, atau drive:ID."""
    if not kunci.startswith("drive:"):
        file = FOOTAGE / Path(kunci).name
        if not file.is_file():
            raise render.TidakBisa(f"Footage {kunci} tidak ada di server. Pakai link Google Drive.")
        return file
    return unduh_drive(kunci[6:], FOOTAGE / f"drive-{kunci[6:]}", MAKS_FILE, "Footage")


def kerjakan(v, conn):
    kunci = hashlib.sha256(v["footage"].encode()).hexdigest()[:16]
    asli = v["isi"].get("warna") == "asli"
    olahan = OLAHAN / f"{kunci}{'-asli' if asli else ''}.mp4"
    alur = v["isi"].get("alur")
    lama_klip, teks = cerita.tahapan(alur, v["isi"].get("letak")) if alur else ([], [])
    bagian = range(1, len(teks) + 1) if alur else (1, 2, 3) if render.TEMPLATE.get(v["template"], {}).get("bertahap") else (1,)
    if alur:
        lapisan = [render.lapisan("1", {"copy_1": t, "gaya": v["isi"].get("gaya", "putih"), "letak": di}, PRODUK) for t, _, _, di in teks]
    else:
        lapisan = [render.lapisan(v["template"], v["isi"], PRODUK, ambil_foto, i) for i in bagian]
    if ids := v["isi"].get("potongan"):
        baris = {r["id"]: r for r in conn.execute("select id, file, peran from potongan where id = any(%s)", (ids,))}
        lama = lama_klip or [baris[i]["peran"] if i in baris else "isi" for i in ids]
        bahan = [(DASAR / "potongan" / baris[i]["file"], d) for i, d in zip(ids, lama) if i in baris]
        if len(bahan) < len(ids) or not all(f.is_file() for f, _ in bahan):
            raise render.TidakBisa("Sebagian potongan footage sudah tidak ada.")
    else:
        if not olahan.exists():
            render.siapkan(ambil_footage(v["footage"]), olahan, olah_warna=not asli)
        bahan = olahan
    akun = re.sub(r"[^\w.-]", "", v["akun"]) or "akun"
    tujuan = HASIL / akun / f"{v['id']:05d}-t{v['template']}.mp4"
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    png = [OLAHAN / f"{v['id']}-{i}.png" for i in bagian]
    try:
        for gambar, file in zip(lapisan, png):
            gambar.save(file)
        durasi = render.buat(bahan, png, tujuan, [(a, b) for _, a, b, _ in teks] or None)
    finally:
        for file in png:
            file.unlink(missing_ok=True)
    return str(tujuan.relative_to(HASIL)), durasi


def main():
    for d in (FOOTAGE, OLAHAN, HASIL, PRODUK):
        d.mkdir(parents=True, exist_ok=True)
    while True:
        try:
            with psycopg.connect(os.environ["VIDEO_DATABASE_URL"], row_factory=dict_row, autocommit=True) as conn:
                conn.execute("update video set status = 'antre' where status = 'proses'")
                while True:
                    v = conn.execute("""update video set status = 'proses' where id = (select id from video where status = 'antre'
                                        order by id limit 1 for update skip locked) returning *""").fetchone()
                    if not v:
                        time.sleep(3)
                        continue
                    try:
                        file, durasi = kerjakan(v, conn)
                        conn.execute("update video set status = 'jadi', file = %s, durasi = %s, pesan = null where id = %s", (file, durasi, v["id"]))
                    except render.TidakBisa as e:
                        conn.execute("update video set status = 'gagal', pesan = %s where id = %s", (str(e), v["id"]))
                    except psycopg.Error:
                        raise
                    except Exception:
                        log.exception("video %s gagal", v["id"])
                        conn.execute("update video set status = 'gagal', pesan = 'Render gagal karena kesalahan server.' where id = %s", (v["id"],))
        except psycopg.Error as e:
            log.warning("database belum siap: %s", type(e).__name__)
            time.sleep(3)


if __name__ == "__main__":
    main()
