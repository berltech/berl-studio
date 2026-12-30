"""Upload otomatis ke TikTok lewat TikTok Shop: sambungan akun, daftar produk, pencarian musik, dan tahap tiap video.

Tahap: unggah, periksa (pelanggaran), siap, terbit, tayang. Sebelum meminta TikTok menerbitkan, tahapnya disimpan dulu.
Kalau jawabannya tidak pasti, video tidak dikirim ulang supaya tidak tayang dua kali.
"""
import logging
from datetime import datetime, timedelta, timezone

from . import performa, tiktokshop
from .tiktokshop import Ditolak, Putus

log = logging.getLogger("otomatis")
MILIK_TOKO = ("TIKTOK_SHOP_OFFICIAL_ACCOUNT", "TIKTOK_MARKETING_ACCOUNT")
KADALUWARSA = (105001, 105002, 36009005)


def waktu(detik):
    return datetime.fromtimestamp(int(detik), timezone.utc)


def simpan_token(conn, akun_id, d):
    conn.execute("update sambungan_tiktok set akses = %s, akses_sampai = %s, segar = %s, segar_sampai = %s, scope = %s, diubah = now() where akun_id = %s",
                 (d["access_token"], waktu(d["access_token_expire_in"]), d["refresh_token"], waktu(d["refresh_token_expire_in"]), d.get("granted_scopes") or [], akun_id))


def putuskan(conn, akun_id, pesan):
    conn.execute("update sambungan_tiktok set status = 'putus', pesan = %s, kode = null, akses = null, segar = null, diubah = now() where akun_id = %s", (pesan, akun_id))


def sambungkan(conn):
    """Menukar kode izin dengan token, lalu memastikan izinnya lengkap dan akunnya memang yang dimaksud."""
    x = conn.execute("select s.*, a.nama from sambungan_tiktok s join akun_sosmed a on a.id = s.akun_id where s.status = 'proses' and s.kode is not null limit 1").fetchone()
    if not x:
        return False
    # Kodenya sekali pakai, jadi dihapus sebelum dicoba.
    conn.execute("update sambungan_tiktok set kode = null where akun_id = %s", (x["akun_id"],))
    try:
        d = tiktokshop.token("get", x["kode"])
        scope = d.get("granted_scopes") or []
        if tiktokshop.SCOPE not in scope:
            raise Ditolak(105005, "")
        p = tiktokshop.profil(d["access_token"])
        if str(p.get("username", "")).lower() != x["nama"].lower():
            putuskan(conn, x["akun_id"], f"Yang login @{p.get('username')}, bukan @{x['nama']}. Ganti akun di browser, lalu hubungkan lagi.")
            return True
        simpan_token(conn, x["akun_id"], d)
        conn.execute("update sambungan_tiktok set status = 'aktif', pesan = null, jenis = %s, produk_dibaca = null where akun_id = %s", (p.get("user_type"), x["akun_id"]))
    except (Ditolak, Putus) as e:
        putuskan(conn, x["akun_id"], f"{e} Hubungkan lagi.".replace("Hubungkan ulang. Hubungkan lagi.", "Hubungkan ulang."))
    except (KeyError, TypeError, ValueError) as e:
        putuskan(conn, x["akun_id"], f"Jawaban TikTok tidak lengkap ({type(e).__name__}). Hubungkan lagi.")
    return True


def segarkan(conn, kabari):
    x = conn.execute("""select s.*, a.nama from sambungan_tiktok s join akun_sosmed a on a.id = s.akun_id where s.status = 'aktif' and s.akses_sampai < now() + interval '1 day'
        and (s.pesan is null or s.diubah < now() - interval '10 minutes') limit 1""").fetchone()
    if not x:
        return False
    try:
        simpan_token(conn, x["akun_id"], tiktokshop.token("refresh", x["segar"]))
        conn.execute("update sambungan_tiktok set pesan = null where akun_id = %s", (x["akun_id"],))
    except Putus as e:
        conn.execute("update sambungan_tiktok set pesan = %s, diubah = now() where akun_id = %s", (str(e), x["akun_id"]))
    except Ditolak as e:
        putuskan(conn, x["akun_id"], "Izinnya sudah habis. Hubungkan ulang.")
        log.warning("izin akun %s ditolak: %s", x["akun_id"], e)
        kabari(f"Izin TikTok @{x['nama']} sudah habis. Hubungkan ulang di halaman Jadwal.")
    return True


def baca_produk(conn):
    x = conn.execute("select * from sambungan_tiktok where status = 'aktif' and (produk_dibaca is null or produk_dibaca < now() - interval '6 hours') limit 1").fetchone()
    if not x:
        return False
    conn.execute("update sambungan_tiktok set produk_dibaca = now() where akun_id = %s", (x["akun_id"],))
    try:
        # Hanya produk yang sudah ada di etalase akun yang bisa dipasang ke video.
        rows = [(str(p["id"]), str(p.get("title") or p.get("name") or p["id"])) for p in tiktokshop.produk(x["akses"], x["jenis"] in MILIK_TOKO) if str(p.get("added_status") or "ADDED").strip() == "ADDED"]
    except (Ditolak, Putus, KeyError) as e:
        conn.execute("update sambungan_tiktok set pesan = %s where akun_id = %s", (f"Daftar produknya belum terbaca. {e}", x["akun_id"]))
        return True
    with conn.transaction():
        conn.execute("update produk_shop set aktif = false where akun_id = %s", (x["akun_id"],))
        for i, nama in rows:
            conn.execute("insert into produk_shop (akun_id, produk_id, nama) values (%s, %s, %s) on conflict (akun_id, produk_id) do update set nama = excluded.nama, aktif = true", (x["akun_id"], i, nama))
        conn.execute("update sambungan_tiktok set pesan = %s where akun_id = %s", (None if rows else "Belum ada produk di etalase akun ini. Tambahkan dulu lewat aplikasi TikTok.", x["akun_id"]))
    return True


def layani_musik(conn):
    c = conn.execute("select * from cari_musik where selesai is null and dibuat > now() - interval '2 minutes' order by id limit 1").fetchone()
    if not c:
        return False
    s = conn.execute("select akses from sambungan_tiktok where status = 'aktif' order by diubah desc limit 1").fetchone()
    hasil, pesan = [], None
    try:
        if not s:
            raise Ditolak("sambungan", "belum ada akun TikTok yang terhubung")
        for m in tiktokshop.cari_musik(s["akses"], c["kata"]):
            conn.execute("""insert into musik (id, judul, penyanyi, durasi, url) values (%(id)s, %(judul)s, %(penyanyi)s, %(durasi)s, %(url)s)
                on conflict (id) do update set judul = excluded.judul, penyanyi = excluded.penyanyi, durasi = excluded.durasi, url = excluded.url, dilihat = now()""", m)
            hasil.append(m["id"])
    except (Ditolak, Putus, KeyError, ValueError) as e:
        pesan = str(e)
    conn.execute("update cari_musik set selesai = now(), hasil = %s, pesan = %s where id = %s", (hasil, pesan, c["id"]))
    return True


def bisa(conn, x):
    """Alasan kenapa posting ini belum bisa otomatis, atau None kalau bisa."""
    if x["platform"] != "tiktok" or not x["file_video"]:
        return "Upload otomatis baru untuk video TikTok."
    if not conn.execute("select 1 from sambungan_tiktok where akun_id = %s and status = 'aktif'", (x["akun_id"],)).fetchone():
        return "Akunnya belum terhubung ke TikTok Shop."
    if not x["kerkun"] or not x["produk_id"]:
        return "Tanpa keranjang kuning belum bisa otomatis."
    return None


def langkah(conn, file_konten, lewat_telegram, kabari):
    """Satu langkah untuk satu video."""
    x = conn.execute("""select p.*, a.nama akun, a.platform, v.file file_video, null::text file_gambar, s.akses, s.status sambungan from posting p join akun_sosmed a on a.id = p.akun_id
        left join video v on v.id = p.video_id left join sambungan_tiktok s on s.akun_id = a.id
        where p.status = 'terkirim' and p.tahap in ('unggah', 'periksa', 'siap', 'terbit', 'tayang') and (p.dicoba is null or p.dicoba <= now()) order by p.dicoba nulls first, p.id limit 1""").fetchone()
    if not x:
        return False

    def ubah(tahap, jeda=0, **k):
        k = {"tahap": tahap, "dicoba": datetime.now(timezone.utc) + timedelta(seconds=jeda), **({"tahap_sejak": datetime.now(timezone.utc), "tahap_coba": 0} if tahap != x["tahap"] else {}), **k}
        return conn.execute(f"update posting set {', '.join(f'{n} = %({n})s' for n in k)} where id = %(id)s and status = 'terkirim' and tahap = %(dari)s", {**k, "id": x["id"], "dari": x["tahap"]}).rowcount

    def berhenti(pesan, telegram):
        """telegram hanya boleh True kalau pasti belum tayang dan tidak melanggar aturan."""
        if not ubah("gagal", dicoba=None, pesan=f"{pesan} File-nya dikirim ke Telegram untuk diupload manual." if telegram else pesan):
            return  # Sudah dibatalkan atau link-nya sudah ditempel.
        if telegram:
            lewat_telegram(conn, x, pesan)
        else:
            kabari(f"Upload otomatis @{x['akun']} berhenti. {pesan}")

    lama = datetime.now(timezone.utc) - (x["tahap_sejak"] or datetime.now(timezone.utc))
    if x["tahap"] == "terbit" and not x["rujukan"]:
        # Layanan sempat mati tepat saat menerbitkan.
        berhenti("Tidak pasti apakah videonya sudah tayang. Cek akunnya dulu. Kalau sudah ada, tempel link-nya. Kalau belum, unduh dan upload manual.", False)
        return True
    if x["tahap"] != "tayang" and x["sambungan"] != "aktif":
        berhenti("Sambungan akunnya terputus." if x["tahap"] != "terbit" else "Sambungan akunnya terputus saat videonya diproses. Cek akunnya, lalu tempel link-nya.", x["tahap"] != "terbit")
        return True
    try:
        if x["tahap"] == "unggah":
            f = file_konten(x)
            if not f or not f.is_file():
                berhenti("File kontennya sudah tidak ada.", False)
                return True
            fid = x["file_tiktok"]
            if not fid:
                fid = tiktokshop.unggah(x["akses"], f)
                conn.execute("update posting set file_tiktok = %s where id = %s", (fid, x["id"]))
            ubah("periksa", 15, rujukan=tiktokshop.periksa(x["akses"], fid, x["produk_id"], x["judul_produk"]))
        elif x["tahap"] == "periksa":
            h = tiktokshop.hasil_periksa(x["akses"], x["rujukan"])
            if h["result"] in ("SUCCESS", "PASS"):
                ubah("siap", rujukan=None)
            elif h["result"] == "FAIL":
                isu = h.get("issues") or []
                isu = [isu] if isinstance(isu, dict) else isu
                berhenti("TikTok menemukan pelanggaran, jadi tidak diposting: " + ("; ".join(f"{i.get('risk')}. {i.get('suggestions') or i.get('suggestion') or ''}".strip() for i in isu if isinstance(i, dict)) or "tanpa keterangan")[:600], False)
            elif lama > timedelta(minutes=40):
                berhenti("Pemeriksaan TikTok tidak selesai dalam 40 menit.", True)
            else:
                ubah("periksa", 20)
        elif x["tahap"] == "siap":
            if not ubah("terbit", rujukan=None):
                return True
            x["tahap"] = "terbit"
            ai = x["isi"].get("jenis") == "animasi"
            try:
                v = tiktokshop.terbitkan(x["akses"], x["file_tiktok"], f"{x['caption']}\n\n{' '.join(x['hashtag'])}".strip(), x["produk_id"], x["judul_produk"], None if ai else x["musik_id"], ai)
                ubah("terbit", 20, rujukan=str(v["id"]))
            except (Putus, KeyError, TypeError):
                berhenti("Jawaban TikTok terputus saat menerbitkan, jadi tidak pasti sudah tayang atau belum. Cek akunnya dulu. Kalau sudah ada, tempel link-nya. Kalau belum, unduh dan upload manual.", False)
        elif x["tahap"] == "terbit":
            s = tiktokshop.status(x["akses"], x["rujukan"])
            if s["post_status"] == "SUCCESS":
                ubah("tayang", tayang=waktu(s["post_time"]) if s.get("post_time") else datetime.now(timezone.utc))
            elif s["post_status"] == "FAIL":
                berhenti("TikTok gagal menerbitkan videonya.", True)
            elif lama > timedelta(hours=2):
                berhenti("Sudah 2 jam TikTok masih memproses videonya. Cek akunnya, lalu tempel link-nya setelah tayang.", False)
            else:
                ubah("terbit", 30)
        else:
            d = performa.baca_tiktok(f"https://www.tiktok.com/@{x['akun']}/video/{x['rujukan']}")
            if d["akun"] != x["akun"].lower():
                raise performa.TidakTerbaca("Link-nya milik akun lain.")
            conn.execute("update posting set status = 'tayang', link = %s, pesan = null, dicoba = null where id = %s and status = 'terkirim'", (d["link"], x["id"]))
            performa.catat(conn, x["id"], d, "otomatis")
            kabari(f"Sudah tayang di @{x['akun']}: {d['link']}")
    except performa.TidakTerbaca:
        if x["tahap_coba"] >= 9:
            ubah("gagal", dicoba=None, pesan="Videonya sudah tayang, tapi link-nya belum terbaca. Tempel link-nya di sini supaya views-nya dipantau.")
            kabari(f"Video @{x['akun']} sudah tayang, tapi link-nya perlu ditempel di halaman Jadwal.")
        else:
            ubah("tayang", 60 * (x["tahap_coba"] + 1), tahap_coba=x["tahap_coba"] + 1)
    except Ditolak as e:
        if e.kode in KADALUWARSA:
            putuskan(conn, x["akun_id"], str(e))
        # Penolakan saat menerbitkan berarti pasti belum tayang. Saat memantau, videonya sudah diterima TikTok.
        pantau = x["tahap"] == "terbit" and x["rujukan"]
        berhenti(f"{e} Cek akunnya, lalu tempel link-nya setelah tayang." if pantau else str(e), not pantau)
    except (Putus, KeyError, TypeError) as e:
        if x["tahap_coba"] >= 4:
            pasti = x["tahap"] in ("unggah", "periksa")
            berhenti(str(e) if isinstance(e, Putus) else "Jawaban TikTok tidak lengkap.", pasti)
        else:
            ubah(x["tahap"], 60 * (x["tahap_coba"] + 1), tahap_coba=x["tahap_coba"] + 1)
    return True


def putaran(conn, file_konten, lewat_telegram, kabari):
    if not tiktokshop.aktif():
        return False
    return any([sambungkan(conn), segarkan(conn, kabari), baca_produk(conn), layani_musik(conn), langkah(conn, file_konten, lewat_telegram, kabari)])
