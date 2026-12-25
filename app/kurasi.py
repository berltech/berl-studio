"""Pekerja bahan: membaca folder Drive, mengunduh footage, membuat lembar gambar untuk Agent Kurator, lalu memotong dan mewarnai."""
import html
import io
import logging
import os
import re
import subprocess
import threading
import time
import urllib.request

import psycopg
from PIL import Image
from psycopg.rows import dict_row

from . import potong, render, video, warna

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("kurasi")
MENTAH, LEMBAR, POTONGAN, GAMBAR = (video.DASAR / n for n in ("footage", "lembar", "potongan", "gambar"))
RESEP = {"produk": "produk", "orang": "orang", "tekstur": "tekstur"}
VIDEO = re.compile(r"\.(mp4|mov|m4v|webm)$", re.I)


def isi_folder(fid):
    with urllib.request.urlopen(f"https://drive.google.com/embeddedfolderview?id={fid}#list", timeout=30) as r:
        s = r.read(20_000_000).decode(errors="replace")
    return [(html.unescape(m[2]).strip(), m[1]) for m in re.finditer(r'<a href="([^"]+)".*?flip-entry-title">(.*?)</div>', s, re.S)]


def telusuri(nama, fid, dalam=0):
    """Hanya daftar isi yang dibaca, tidak ada file yang diunduh, supaya batas Google tidak kena."""
    for judul, url in isi_folder(fid):
        sub, file = re.search(r"/folders/([\w-]+)", url), re.search(r"/d/([\w-]+)", url)
        if sub and dalam < 5:
            time.sleep(0.4)
            yield from telusuri(f"{nama}/{judul}" if nama else judul, sub[1], dalam + 1)
        elif file and VIDEO.search(judul):
            yield judul, nama or "Tanpa folder", f"drive:{file[1]}"


def sinkronkan(conn, s):
    fid = re.search(r"/folders/([\w-]{15,})", s["link"])
    if not fid:
        raise render.TidakBisa("Link harus berupa folder Google Drive.")
    baru = total = 0
    for judul, folder, kunci in telusuri("", fid[1]):
        total += 1
        baru += conn.execute("insert into pustaka (kunci, nama, folder) values (%s, %s, %s) on conflict (kunci) do nothing", (kunci, judul, folder)).rowcount
    if not total:
        raise render.TidakBisa("Tidak ada video yang terbaca. Pastikan foldernya bisa dibuka siapa saja yang punya link.")
    return f"{total} video terbaca, {baru} di antaranya baru."


def lembar(file, tujuan):
    """Tiga bingkai berdampingan, tanpa dipotong, supaya arah dan posisi barang terlihat."""
    durasi, _ = render.info(file)
    gambar = []
    for k in (0.15, 0.5, 0.85):
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(durasi * k), "-i", str(file), "-frames:v", "1", "-vf", "scale=-2:300", "-f", "image2pipe",
                            "-c:v", "mjpeg", "-"], capture_output=True, timeout=120).stdout
        if r:
            gambar.append(Image.open(io.BytesIO(r)).convert("RGB"))
    if not gambar:
        raise render.TidakBisa("Gambar footage tidak terbaca.")
    o = Image.new("RGB", (sum(g.width + 4 for g in gambar), 300), "white")
    x = 0
    for g in gambar:
        o.paste(g, (x, 0))
        x += g.width + 4
    o.save(tujuan, quality=85)


def ambil(conn, k):
    mentah = video.ambil_footage(k["kunci"])
    lembar(mentah, LEMBAR / f"{k['id']}.jpg")
    conn.execute("update kurasi set status = 'lihat', pesan = null, percobaan = 0 where id = %s", (k["id"],))


def olah(conn, k):
    mentah = video.ambil_footage(k["kunci"])
    folder = POTONGAN / re.sub(r"\W", "", k["produk"]).lower()
    folder.mkdir(parents=True, exist_ok=True)
    nama = f"k{k['id']}"
    _, transfer = render.info(mentah)
    hasil = potong.potong(mentah, folder, nama, k["putar"], k["tengah"], transfer in ("arib-std-b67", "smpte2084"))
    if not hasil:
        raise render.TidakBisa("Footage terlalu pendek untuk dipotong.")
    if k["warna"] == "olah":
        diolah = folder / "olah"
        diolah.mkdir(exist_ok=True)
        warna.rekaman(nama, [f for _, f in hasil], RESEP.get(k["jenis"], "produk"), diolah)
        for _, f in hasil:
            (diolah / f.name).replace(f)
    with conn.transaction():
        for mulai, f in hasil:
            r = conn.execute("""insert into potongan (produk, footage, mulai, durasi, file, peran, isi_gambar, aktif) values (%s, %s, %s, %s, %s, %s, %s, true)
                on conflict (file) do update set peran = excluded.peran, isi_gambar = excluded.isi_gambar, mulai = excluded.mulai, aktif = true returning id""",
                             (k["produk"], k["kunci"], mulai, potong.DUR, str(f.relative_to(POTONGAN)), k["peran"], f"{k['barang'] or 'produk'} {k['gambar'] or ''}".strip())).fetchone()
            potong.sampul(f, GAMBAR / f"{r['id']}.jpg")
        conn.execute("update kurasi set status = 'jadi', pesan = %s where id = %s", (f"{len(hasil)} potongan", k["id"]))
    if k["kunci"].startswith("drive:"):
        mentah.unlink(missing_ok=True)


AMBIL = """select k.*, p.kunci from kurasi k join pustaka p on p.id = k.pustaka_id
           where k.status = 'potong' or k.status = 'antre' or (k.status = 'tunda' and k.lagi < now())
           order by k.status <> 'potong', k.id limit 1"""


def putaran(conn):
    s = conn.execute("update sinkron set status = 'proses' where id = (select id from sinkron where status = 'antre' order by id limit 1) returning *").fetchone()
    if s:
        try:
            conn.execute("update sinkron set status = 'jadi', pesan = %s where id = %s", (sinkronkan(conn, s), s["id"]))
        except (render.TidakBisa, OSError) as e:
            pesan = str(e) if isinstance(e, render.TidakBisa) else "Folder Drive tidak bisa dibaca. Coba lagi nanti."
            conn.execute("update sinkron set status = 'gagal', pesan = %s where id = %s", (pesan, s["id"]))
        return True
    k = conn.execute(AMBIL).fetchone()
    if not k:
        return False
    try:
        (olah if k["status"] == "potong" else ambil)(conn, k)
        time.sleep(2)
    except render.TidakBisa as e:
        if "dibatasi Google" in str(e):
            # Semua ikut ditunda. Mencoba file lain sekarang hanya memperpanjang pembatasan.
            conn.execute("update kurasi set status = 'tunda', lagi = now() + interval '3 hours', pesan = %s where status in ('antre', 'tunda')",
                         ("Google sedang membatasi unduhan folder ini. Dicoba lagi otomatis tiap 3 jam.",))
        else:
            conn.execute("update kurasi set status = 'gagal', pesan = %s where id = %s", (str(e), k["id"]))
    except psycopg.Error:
        raise
    except Exception:
        log.exception("kurasi %s gagal", k["id"])
        conn.execute("update kurasi set status = 'gagal', pesan = 'Gagal diproses karena kesalahan server.' where id = %s", (k["id"],))
    return True


def gambar_unggahan():
    """Jalan di utas sendiri: footage yang baru diunggah harus segera terlihat, walau pekerja sedang memotong bahan lain."""
    gagal = set()
    while True:
        try:
            with psycopg.connect(os.environ["VIDEO_DATABASE_URL"], row_factory=dict_row, autocommit=True) as conn:
                while True:
                    for p in conn.execute("select id, kunci from pustaka where kunci like 'unggah-%' order by id desc limit 100").fetchall():
                        tujuan = GAMBAR / f"p{p['id']}.jpg"
                        if p["id"] in gagal or tujuan.exists():
                            continue
                        try:
                            potong.sampul(MENTAH / p["kunci"], tujuan, 0.5)
                        except subprocess.SubprocessError:
                            log.warning("gambar unggahan %s gagal", p["id"])
                        if not tujuan.exists():
                            gagal.add(p["id"])
                    time.sleep(2)
        except psycopg.Error:
            time.sleep(5)


def main():
    for d in (MENTAH, LEMBAR, POTONGAN, GAMBAR):
        d.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=gambar_unggahan, daemon=True).start()
    while True:
        try:
            with psycopg.connect(os.environ["VIDEO_DATABASE_URL"], row_factory=dict_row, autocommit=True) as conn:
                conn.execute("update sinkron set status = 'antre' where status = 'proses'")
                while True:
                    if not putaran(conn):
                        time.sleep(4)
        except psycopg.Error as e:
            log.warning("database belum siap: %s", type(e).__name__)
            time.sleep(3)


if __name__ == "__main__":
    main()
