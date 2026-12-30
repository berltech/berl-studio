"""Menjalankan jadwal yang sudah disetujui dan mengukur hasilnya.

Video TikTok dengan keranjang kuning di akun yang terhubung diupload otomatis (otomatis.py). Sisanya lewat Telegram: file dan caption
datang tepat waktu, orangnya memilih sound lalu menempel link di Studio.
"""
import json
import logging
import os
import time
import urllib.request
import uuid
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from . import otomatis, performa

log = logging.getLogger("posting")
DASAR = Path(os.environ.get("PRODUKSI", "/produksi"))
STUDIO = os.environ.get("STUDIO_URL", "http://100.74.58.107:8090")
MAKS_TELEGRAM = 49_000_000


def telegram(metode, isian, file=None):
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    isian = {"chat_id": os.environ["TELEGRAM_CHAT_ID"], **isian}
    if file:
        batas = uuid.uuid4().hex
        badan = b"".join(f'--{batas}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in isian.items())
        kolom = "video" if metode == "sendVideo" else "document"
        badan += f'--{batas}\r\nContent-Disposition: form-data; name="{kolom}"; filename="{file.name}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode() + file.read_bytes() + f"\r\n--{batas}--\r\n".encode()
        kepala = {"content-type": f"multipart/form-data; boundary={batas}"}
    else:
        badan, kepala = json.dumps(isian).encode(), {"content-type": "application/json"}
    try:
        urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{token}/{metode}", badan, kepala), timeout=120).close()
    except OSError as e:
        # Alamatnya memuat token, jadi hanya jenis kesalahannya yang diteruskan.
        raise performa.TidakTerbaca(f"Telegram gagal menerima kiriman ({type(e).__name__}).") from None


def file_konten(x):
    if x["file_video"]:
        return DASAR / "hasil" / x["file_video"]
    return x["file_gambar"] and DASAR / "gambar-jadi" / x["file_gambar"]


def kirim(conn):
    """Satu kiriman per putaran. Statusnya diubah lebih dulu, supaya gangguan di tengah jalan tidak mengirim dua kali."""
    x = conn.execute("""select p.*, a.nama akun, a.platform, v.file file_video, g.file file_gambar from posting p join akun_sosmed a on a.id = p.akun_id
        left join video v on v.id = p.video_id left join gambar g on g.id = p.gambar_id
        where p.status = 'terjadwal' and p.jadwal <= now() order by p.jadwal limit 1""").fetchone()
    if not x:
        return False
    if not otomatis.bisa(conn, x):
        conn.execute("update posting set status = 'terkirim', pesan = null, tahap = 'unggah', tahap_sejak = now(), tahap_coba = 0, dicoba = null, rujukan = null, file_tiktok = null where id = %s", (x["id"],))
        return True
    conn.execute("update posting set status = 'terkirim', pesan = null, tahap = null where id = %s", (x["id"],))
    lewat_telegram(conn, x)
    return True


def lewat_telegram(conn, x, sebab=None):
    try:
        f = file_konten(x)
        if not f or not f.is_file():
            raise performa.TidakTerbaca("File kontennya sudah tidak ada.")
        tempat = {"tiktok": "TikTok", "instagram": "Instagram"}[x["platform"]]
        pesan = "\n".join(filter(None, [sebab and f"Tidak bisa diupload otomatis: {sebab}", f"Waktunya posting ke @{x['akun']} ({tempat})", x["platform"] == "tiktok" and f"Keranjang kuning: {'pasang' if x['kerkun'] else 'tidak perlu'}",
                                        x["sound"] and f"Sound: {x['sound']}", f"Setelah tayang, tempel link-nya: {STUDIO}/#/jadwal"]))
        if f.stat().st_size > MAKS_TELEGRAM:
            telegram("sendMessage", {"text": f"{pesan}\n\nFilenya terlalu besar untuk Telegram. Unduh dari Studio."})
        else:
            telegram("sendVideo" if f.suffix == ".mp4" else "sendDocument", {"caption": pesan}, f)
        # Caption dikirim sendiri supaya tinggal ditahan dan disalin.
        telegram("sendMessage", {"text": f"{x['caption']}\n\n{' '.join(x['hashtag'])}"})
    except performa.TidakTerbaca as e:
        log.warning("posting %s: %s", x["id"], e)
        conn.execute("update posting set pesan = %s where id = %s", (f"{e} Ambil file dan caption-nya dari halaman ini.", x["id"]))


def kabari(teks):
    try:
        telegram("sendMessage", {"text": f"{teks}\n\n{STUDIO}/#/jadwal"})
    except performa.TidakTerbaca as e:
        log.warning("%s", e)


def ukur(conn):
    """TikTok dibaca sekitar sehari sekali sampai hari ketiga. Instagram diingatkan untuk diisi manual."""
    x = conn.execute("""select p.id, p.link from posting p join akun_sosmed a on a.id = p.akun_id
        where p.status = 'tayang' and a.platform = 'tiktok' and p.link is not null and not p.lama and p.views_h3 is null and now() - p.tayang < interval '96 hours'
        and not exists (select 1 from pengukuran u where u.posting_id = p.id and u.sumber = 'otomatis' and u.waktu > now() - case when now() - p.tayang > interval '72 hours' then interval '20 minutes' else interval '20 hours' end)
        and (p.dicoba is null or p.dicoba < now() - interval '2 hours')
        order by p.tayang limit 1""").fetchone()
    if x:
        try:
            performa.catat(conn, x["id"], performa.baca_tiktok(x["link"]), "otomatis")
            conn.execute("update posting set pesan = null, dicoba = null where id = %s", (x["id"],))
        except performa.TidakTerbaca as e:
            conn.execute("update posting set dicoba = now(), pesan = %s where id = %s", (str(e), x["id"]))
    performa.nilai(conn)
    perlu = conn.execute("""update posting p set diingatkan = true from akun_sosmed a where a.id = p.akun_id and p.status = 'tayang' and not p.lama and not p.diingatkan and p.views_h3 is null
        and now() - p.tayang between interval '72 hours' and interval '96 hours' and (a.platform = 'instagram' or p.pesan is not null) returning a.nama""").fetchall()
    if perlu:
        try:
            telegram("sendMessage", {"text": f"{len(perlu)} posting sudah tayang 3 hari dan views-nya perlu diisi hari ini: {', '.join(sorted({'@' + p['nama'] for p in perlu}))}\n\n{STUDIO}/#/evaluasi"})
        except performa.TidakTerbaca as e:
            log.warning("%s", e)
    return bool(x)


def main():
    logging.basicConfig(level=logging.INFO)
    with psycopg.connect(os.environ["POSTING_DATABASE_URL"], autocommit=True, row_factory=dict_row) as conn:
        log.info("siap")
        ukur_lagi = 0
        while True:
            sibuk = kirim(conn)
            sibuk = otomatis.putaran(conn, file_konten, lewat_telegram, kabari) or sibuk
            # Permintaan musik dari agent ditunggu jawabannya, jadi jedanya pendek.
            if time.monotonic() >= ukur_lagi:
                ukur_lagi = time.monotonic() + (4 if ukur(conn) else 20)
            time.sleep(1 if sibuk else 4)


if __name__ == "__main__":
    main()
