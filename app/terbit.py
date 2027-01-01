"""API halaman Gambar, Jadwal, dan Evaluasi."""
import os
import re
import secrets
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import parse_qs, urlencode, urlparse

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from PIL import Image
from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints

from . import performa
from .studio import DASAR

Isian = lambda n, m=0: Annotated[str, StringConstraints(strip_whitespace=True, min_length=m, max_length=n)]
Ids = Annotated[list[int], Field(min_length=1, max_length=200)]
Jam = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


class MintaGambar(BaseModel):
    brand: Isian(60, 2)
    produk: Isian(160) = ""
    ukuran: Literal["feed", "kotak", "story", "banner"] = "feed"
    jumlah: Annotated[int, Field(ge=1, le=6)] = 2
    arahan: Isian(600) = ""


class PutusanGambar(BaseModel):
    keputusan: Literal["disetujui", "ditolak", "revisi"]
    alasan: Isian(600) = ""


class AkunBaru(BaseModel):
    nama: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^@?[\w.]{2,40}$")]
    platform: Literal["tiktok", "instagram"]
    brand: Isian(60, 2)
    kerkun: bool = False
    jam: Annotated[list[Jam], Field(min_length=1, max_length=8)] = ["12:00", "19:00"]
    per_hari: Annotated[int, Field(ge=1, le=20)] = 2
    gaya: Isian(400) = ""
    aktif: bool = True
    otomatis: bool = False


class AlamatIzin(BaseModel):
    alamat: Isian(4000, 10)


class Susun(BaseModel):
    akun_id: int
    video: Annotated[list[int], Field(max_length=100)] = []
    gambar: Annotated[list[int], Field(max_length=100)] = []


class PutusanJadwal(BaseModel):
    ids: Ids
    keputusan: Literal["setuju", "ulang", "batal"]
    alasan: Isian(400) = ""


class UbahJadwal(BaseModel):
    jadwal: AwareDatetime
    caption: Isian(1500, 1)
    kerkun: bool = False
    # Kosong berarti tidak diubah.
    produk_id: Isian(40) = ""


class Link(BaseModel):
    link: Isian(400, 15)


class LinkLama(BaseModel):
    akun_id: int
    link: Annotated[list[Isian(400, 15)], Field(min_length=1, max_length=10)]
    kerkun: bool = False


class Views(BaseModel):
    views: Annotated[int, Field(ge=0, le=5_000_000_000)]
    suka: Annotated[int, Field(ge=0, le=5_000_000_000)] | None = None


class Tayang(BaseModel):
    kerkun: bool


def isi_video(v):
    i = v["isi"]
    copy = [a["teks"] for a in i.get("alur", [])] or [i[k] for k in ("copy_1", "copy_2", "copy_3") if i.get(k)]
    f = v["footage"]
    return dict(jenis="animasi" if f.startswith("animasi") or v["batch"].startswith("animasi") else "footage campuran" if f.startswith("produk:") else "satu footage", copy=" / ".join(copy),
                produk=f[7:] if f.startswith("produk:") else None, gaya=i.get("gaya"), adegan=[a["adegan"] for a in i.get("alur", [])] or None, template=v["template"], durasi=v["durasi"])


def masukkan_video(conn, a, ids):
    """Memasukkan video yang sudah disetujui ke antrean Agent Uploader untuk satu akun."""
    masuk, masalah = 0, []
    for v in conn.execute("select * from video where id = any(%s) and status = 'disetujui' and file is not null order by id", (ids,)).fetchall():
        # Satu footage milik satu akun. Video campuran dan animasi boleh, karena susunannya berbeda-beda.
        if isi_video(v)["jenis"] == "satu footage":
            lain = conn.execute("""select s.nama from posting p join video w on w.id = p.video_id join akun_sosmed s on s.id = p.akun_id
                where w.footage = %s and s.id <> %s and p.status not in ('ditolak', 'batal') limit 1""", (v["footage"], a["id"])).fetchone()
            if lain:
                masalah.append(f"Footage video {v['id']} sudah dipakai @{lain['nama']}. Satu footage hanya untuk satu akun.")
                continue
        masuk += conn.execute("""insert into posting (akun_id, video_id, isi, kerkun, caption) values (%s, %s, %s, %s, %s) on conflict do nothing""",
                              (a["id"], v["id"], Jsonb(isi_video(v)), a["kerkun"], v["caption"])).rowcount
    return masuk, masalah


def setelah_putusan_video(conn, ids, disetujui):
    """Akun dengan mode otomatis langsung menjadwalkan video miliknya. Video yang batal disetujui tidak boleh ikut tayang."""
    if not disetujui:
        conn.execute("update posting set status = 'batal', pesan = 'Videonya tidak jadi disetujui' where video_id = any(%s) and status in ('antre', 'menunggu', 'terjadwal', 'macet')", (ids,))
        return 0, []
    conn.execute("select pg_advisory_xact_lock(74)")
    total, masalah = 0, []
    for a in conn.execute("select distinct a.* from akun_sosmed a join video v on lower(v.akun) = lower(a.nama) where a.aktif and a.otomatis and v.id = any(%s) order by a.id", (ids,)).fetchall():
        milik = [x["id"] for x in conn.execute("select id from video where id = any(%s) and lower(akun) = lower(%s)", (ids, a["nama"]))]
        n, m = masukkan_video(conn, a, milik)
        total, masalah = total + n, masalah + m
    return total, masalah


def buat_router(db):
    r = APIRouter(prefix="/api/studio")
    Db = Annotated[object, Depends(db)]

    def berkas(path, nama=None, tipe="image/png"):
        if not path or not path.is_file():
            raise HTTPException(404, "File tidak ada.")
        return FileResponse(path, media_type=tipe, filename=nama, headers={"Cache-Control": "private, max-age=86400"})

    # Gambar

    @r.get("/gambar")
    def daftar_gambar(conn: Db, status: Literal["menunggu", "disetujui", "ditolak"] = "menunggu"):
        jumlah = {k: 0 for k in ("menunggu", "disetujui", "ditolak")}
        for x in conn.execute("select status, count(*) n from gambar where status = any(%s) group by 1", (list(jumlah),)):
            jumlah[x["status"]] = x["n"]
        return dict(rows=conn.execute("""select g.id, g.dibuat, g.judul, g.caption, g.klaim, g.alasan, g.status, p.brand, p.produk, p.ukuran from gambar g join permintaan_gambar p on p.id = g.permintaan_id
                        where g.status = %s order by g.id desc limit 60""", (status,)).fetchall(), jumlah=jumlah,
                    antre=conn.execute("""select p.id, p.brand, p.produk, p.ukuran, p.jumlah, p.dari_gambar, p.status, (select count(*) from gambar g where g.permintaan_id = p.id and g.status = 'menunggu') selesai,
                        (select count(*) from gambar g where g.permintaan_id = p.id) dicoba from permintaan_gambar p
                        where p.status = 'antre' or (p.status = 'macet' and p.dibuat > now() - interval '1 day') order by p.id""").fetchall(),
                    foto=conn.execute("select id, brand, nama from foto_produk where aktif order by brand, nama").fetchall())

    @r.post("/gambar", status_code=202)
    def minta_gambar(body: MintaGambar, conn: Db):
        if not conn.execute("select 1 from foto_produk where brand = %s and aktif limit 1", (body.brand,)).fetchone():
            raise HTTPException(409, f"{body.brand} belum punya foto produk. Unggah dulu minimal satu foto.")
        if conn.execute("select count(*) n from permintaan_gambar where status = 'antre'").fetchone()["n"] >= 5:
            raise HTTPException(409, "Sudah ada 5 permintaan yang antre. Tunggu sebentar.")
        return conn.execute("insert into permintaan_gambar (brand, produk, ukuran, jumlah, arahan) values (%s, %s, %s, %s, %s) returning id",
                            (body.brand, body.produk, body.ukuran, body.jumlah, body.arahan)).fetchone()

    @r.post("/gambar/{item}/keputusan")
    def putuskan_gambar(item: int, body: PutusanGambar, conn: Db):
        if body.keputusan != "disetujui" and not body.alasan:
            raise HTTPException(422, "Tulis alasannya, supaya agent tahu apa yang harus diubah.")
        status = "disetujui" if body.keputusan == "disetujui" else "ditolak"
        g = conn.execute("""update gambar set status = %s, alasan = nullif(%s, '') where id = %s and status in ('menunggu', 'disetujui', 'ditolak') returning permintaan_id""",
                         (status, body.alasan, item)).fetchone()
        if not g:
            raise HTTPException(409, "Gambar ini belum siap diputuskan.")
        if body.keputusan == "revisi":
            conn.execute("""insert into permintaan_gambar (brand, produk, ukuran, jumlah, arahan, dari_gambar) select brand, produk, ukuran, 1, %s, %s from permintaan_gambar where id = %s""",
                         (body.alasan, item, g["permintaan_id"]))
        return dict(ok=True)

    @r.get("/gambar/{item}/file")
    def file_gambar(item: int, conn: Db, unduh: bool = False):
        g = conn.execute("select file, status from gambar where id = %s", (item,)).fetchone()
        return berkas(g and g["file"] and DASAR / "gambar-jadi" / g["file"], f"gambar-{item}.png" if unduh else None)

    @r.get("/foto/{item}")
    def file_foto(item: int, conn: Db):
        f = conn.execute("select file from foto_produk where id = %s", (item,)).fetchone()
        return berkas(f and DASAR / "foto" / f["file"])

    @r.post("/foto", status_code=201)
    def unggah_foto(conn: Db, file: UploadFile, brand: Annotated[str, Form(min_length=2, max_length=60)], nama: Annotated[str, Form(min_length=3, max_length=120)]):
        try:
            if (file.size or 0) > 30_000_000:
                raise HTTPException(413, "Foto lebih dari 30 MB.")
            g = Image.open(file.file)
            if g.format not in ("PNG", "JPEG", "WEBP") or g.width * g.height > 60_000_000:
                raise ValueError
            g = g.convert("RGBA")
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(422, "File harus foto PNG, JPG, atau WEBP yang utuh.") from None
        g.thumbnail((1500, 1500))
        with tempfile.NamedTemporaryFile(dir=DASAR / "foto", prefix="unggah-", suffix=".png", delete=False) as t:
            g.save(t, "PNG")
        Path(t.name).chmod(0o644)
        return conn.execute("insert into foto_produk (brand, nama, file, lebar, tinggi) values (%s, %s, %s, %s, %s) returning id, brand, nama",
                            (brand.strip(), nama.strip(), Path(t.name).name, g.width, g.height)).fetchone()

    # Akun dan jadwal

    @r.get("/akun")
    def daftar_akun(conn: Db):
        return conn.execute("""select a.*, s.status sambungan, s.pesan pesan_sambungan, s.segar_sampai, (select count(*) from produk_shop p where p.akun_id = a.id and p.aktif) jumlah_produk
            from akun_sosmed a left join sambungan_tiktok s on s.akun_id = a.id order by a.aktif desc, a.brand, a.platform, a.nama""").fetchall()

    @r.post("/akun", status_code=201)
    def tambah_akun(body: AkunBaru, conn: Db):
        v = body.model_dump() | {"nama": body.nama.lstrip("@"), "jam": sorted(set(body.jam)), "kerkun": body.kerkun and body.platform == "tiktok"}
        return conn.execute("""insert into akun_sosmed (nama, platform, brand, kerkun, jam, per_hari, gaya, aktif, otomatis) values (%(nama)s, %(platform)s, %(brand)s, %(kerkun)s, %(jam)s, %(per_hari)s, %(gaya)s, %(aktif)s, %(otomatis)s)
            on conflict (platform, nama) do update set brand = excluded.brand, kerkun = excluded.kerkun, jam = excluded.jam, per_hari = excluded.per_hari, gaya = excluded.gaya, aktif = excluded.aktif, otomatis = excluded.otomatis returning id""", v).fetchone()

    @r.post("/akun/{item}/tiktok")
    def mulai_sambung(item: int, conn: Db):
        """Link izin TikTok Shop. Kode balasannya ditempel di Studio, jadi tidak perlu alamat publik."""
        if not (kunci := os.environ.get("TTS_APP_KEY")):
            raise HTTPException(503, "App Key TikTok Shop belum diisi di server.")
        if not conn.execute("select 1 from akun_sosmed where id = %s and platform = 'tiktok'", (item,)).fetchone():
            raise HTTPException(404, "Akun TikTok tidak ada.")
        state = secrets.token_urlsafe(24)
        conn.execute("insert into sambungan_tiktok (akun_id, state) values (%s, %s) on conflict (akun_id) do update set state = excluded.state", (item, state))
        return dict(link="https://shop.tiktok.com/alliance/creator/auth?" + urlencode(dict(app_key=kunci, state=state)))

    @r.post("/akun/{item}/tiktok/selesai", status_code=202)
    def selesai_sambung(item: int, body: AlamatIzin, conn: Db):
        q = parse_qs(urlparse(body.alamat).query)
        kode, state = q.get("code", [""])[0], q.get("state", [""])[0]
        s = conn.execute("select state from sambungan_tiktok where akun_id = %s for update", (item,)).fetchone()
        if not s or not state or not secrets.compare_digest(state.encode(), s["state"].encode()):
            raise HTTPException(422, "Alamat ini bukan dari link terakhir untuk akun ini. Klik Hubungkan TikTok lagi, lalu salin alamat yang baru.")
        if not kode or kode == "null":
            raise HTTPException(422, "Izinnya belum diberikan di halaman TikTok. Klik Hubungkan TikTok lagi.")
        # State diganti supaya alamat yang sama tidak bisa dipakai dua kali.
        conn.execute("update sambungan_tiktok set kode = %s, status = 'proses', pesan = null, state = %s where akun_id = %s", (kode, secrets.token_urlsafe(24), item))
        return dict(ok=True)

    @r.delete("/akun/{item}/tiktok")
    def putus_sambungan(item: int, conn: Db):
        conn.execute("update sambungan_tiktok set status = 'putus', pesan = 'Diputus dari Studio', kode = null, akses = null, segar = null where akun_id = %s", (item,))
        return dict(ok=True)

    @r.get("/jadwal")
    def jadwal(conn: Db):
        rows = conn.execute("""select p.id, p.status, p.isi, p.kerkun, p.caption, p.hashtag, p.sound, p.alasan_agent, p.jadwal, p.pesan, p.link, p.tayang, p.tahap, p.produk_id, p.judul_produk, m.judul musik, m.penyanyi, m.url musik_url, a.id akun_id, a.nama akun, a.platform, a.brand,
            coalesce(s.status = 'aktif' and p.kerkun and p.produk_id is not null and p.video_id is not null, false) upload_otomatis,
            v.id video, g.id gambar from posting p join akun_sosmed a on a.id = p.akun_id left join video v on v.id = p.video_id and v.file is not null left join gambar g on g.id = p.gambar_id
            left join musik m on m.id = p.musik_id left join sambungan_tiktok s on s.akun_id = a.id
            where p.status in ('antre', 'menunggu', 'terjadwal', 'terkirim', 'macet') order by p.jadwal nulls first, p.id limit 200""").fetchall()
        # Yang belum pernah dijadwalkan ke akun mana pun.
        bebas = "not exists (select 1 from posting p where p.{} = x.id and p.status not in ('ditolak', 'batal'))"
        return dict(rows=rows, akun=daftar_akun(conn), siap_sambung=bool(os.environ.get("TTS_APP_KEY")),
                    produk=conn.execute("select akun_id, produk_id, nama from produk_shop where aktif order by nama limit 3000").fetchall(),
                    video=[dict(id=v["id"], dibuat=v["dibuat"], akun=v["akun"], **isi_video(v)) for v in conn.execute(f"select x.* from video x where x.status = 'disetujui' and x.file is not null and {bebas.format('video_id')} order by x.id desc limit 200")],
                    gambar=conn.execute(f"select x.id, x.dibuat, x.judul, q.brand, q.ukuran from gambar x join permintaan_gambar q on q.id = x.permintaan_id where x.status = 'disetujui' and {bebas.format('gambar_id')} order by x.id desc limit 100").fetchall())

    @r.post("/jadwal", status_code=202)
    def susun(body: Susun, conn: Db):
        conn.execute("select pg_advisory_xact_lock(74)")
        a = conn.execute("select * from akun_sosmed where id = %s and aktif", (body.akun_id,)).fetchone()
        if not a:
            raise HTTPException(404, "Akun tidak ada atau sedang dimatikan.")
        if not body.video and not body.gambar:
            raise HTTPException(422, "Pilih konten dulu.")
        masuk, masalah = masukkan_video(conn, a, body.video)
        for g in conn.execute("""select g.*, p.produk, p.ukuran, p.brand from gambar g join permintaan_gambar p on p.id = g.permintaan_id where g.id = any(%s) and g.status = 'disetujui' order by g.id""", (body.gambar,)).fetchall():
            if g["brand"] != a["brand"]:
                masalah.append(f"Gambar \"{g['judul']}\" milik {g['brand']}, sedangkan @{a['nama']} akun {a['brand']}.")
                continue
            masuk += conn.execute("""insert into posting (akun_id, gambar_id, isi, caption) values (%s, %s, %s, %s) on conflict do nothing""",
                                  (a["id"], g["id"], Jsonb(dict(jenis="gambar", produk=g["produk"] or None, copy=g["teks"][:300], judul=g["judul"], ukuran=g["ukuran"])), g["caption"])).rowcount
        return dict(antre=masuk, masalah=masalah)

    @r.post("/jadwal/keputusan")
    def putuskan_jadwal(body: PutusanJadwal, conn: Db):
        if body.keputusan == "setuju":
            lewat = conn.execute("select count(*) n from posting where id = any(%s) and status = 'menunggu' and jadwal < now()", (body.ids,)).fetchone()["n"]
            n = conn.execute("update posting set status = 'terjadwal' where id = any(%s) and status = 'menunggu' and jadwal >= now()", (body.ids,)).rowcount
            return dict(diubah=n, masalah=[f"{lewat} jadwal sudah lewat waktunya. Ubah jamnya dulu."] if lewat else [])
        if body.keputusan == "ulang":
            if not body.alasan:
                raise HTTPException(422, "Tulis yang perlu diubah, supaya agent tidak mengulang hal yang sama.")
            n = conn.execute("""update posting set status = 'antre', percobaan = 0, catatan = %s, pesan = null, jadwal = null, produk_id = null, judul_produk = '', musik_id = null where id = any(%s) and status in ('menunggu', 'terjadwal', 'macet')""", (body.alasan, body.ids)).rowcount
        else:
            n = conn.execute("""update posting set status = case when %s = '' then 'batal' else 'ditolak' end, pesan = nullif(%s, '') where id = any(%s) and status in ('antre', 'menunggu', 'terjadwal', 'terkirim', 'macet')
                                and tahap is distinct from 'terbit' and tahap is distinct from 'tayang'""",
                             (body.alasan, body.alasan, body.ids)).rowcount
        return dict(diubah=n, masalah=[] if n == len(set(body.ids)) else ["Sebagian sudah telanjur diproses, jadi tidak bisa diubah."])

    @r.patch("/jadwal/{item}")
    def ubah_jadwal(item: int, body: UbahJadwal, conn: Db):
        if body.jadwal < datetime.now(timezone.utc):
            raise HTTPException(422, "Jamnya sudah lewat.")
        if body.produk_id:
            q = conn.execute("select s.nama, p.produk_id from produk_shop s join posting p on p.akun_id = s.akun_id where p.id = %s and s.produk_id = %s and s.aktif", (item, body.produk_id)).fetchone()
            if not q:
                raise HTTPException(422, "Produk itu tidak ada di etalase akun ini.")
            if q["produk_id"] != body.produk_id:
                # Judul di keranjang ikut produk yang baru. TikTok hanya menerima huruf, angka, dan spasi, di bawah 30.
                judul = " ".join(re.sub(r"[^A-Za-z0-9 ]", " ", q["nama"]).split())[:29].strip()
                conn.execute("update posting set produk_id = %s, judul_produk = %s where id = %s and status in ('menunggu', 'terjadwal', 'macet')", (body.produk_id, judul or "Produk ini", item))
        x = conn.execute("""update posting p set jadwal = %s, caption = %s, kerkun = %s and a.platform = 'tiktok', status = case when p.status = 'macet' then 'menunggu' else p.status end, pesan = null
            from akun_sosmed a where a.id = p.akun_id and p.id = %s and p.status in ('menunggu', 'terjadwal', 'macet') returning p.id""", (body.jadwal, body.caption, body.kerkun, item)).fetchone()
        if not x:
            raise HTTPException(409, "Jadwal ini tidak bisa diubah lagi.")
        return x

    def pasang_link(conn, akun, link):
        """Membaca link, memastikan akunnya cocok, dan mengembalikan angkanya. Instagram tidak membuka angka ke publik."""
        try:
            platform, link = performa.rapikan_link(link)
            if platform != akun["platform"]:
                raise performa.TidakTerbaca(f"Link itu bukan dari {'TikTok' if akun['platform'] == 'tiktok' else 'Instagram'}.")
            if platform == "instagram":
                return dict(link=link)
            d = performa.baca_tiktok(link)
        except performa.TidakTerbaca as e:
            raise HTTPException(422, str(e)) from None
        if d["akun"] != akun["nama"].lower():
            raise HTTPException(422, f"Link itu milik @{d['akun']}, bukan @{akun['nama']}.")
        return d

    @r.post("/jadwal/{item}/link")
    def tempel_link(item: int, body: Link, conn: Db):
        x = conn.execute("""select p.*, a.nama, a.platform from posting p join akun_sosmed a on a.id = p.akun_id where p.id = %s and p.status in ('menunggu', 'terjadwal', 'terkirim') for update of p""", (item,)).fetchone()
        if not x:
            raise HTTPException(409, "Posting ini tidak sedang menunggu link.")
        d = pasang_link(conn, x, body.link)
        waktu = datetime.fromtimestamp(d["tayang"], timezone.utc) if "tayang" in d else datetime.now(timezone.utc)
        try:
            conn.execute("update posting set status = 'tayang', link = %s, tayang = %s, pesan = null, lama = %s where id = %s", (d["link"], waktu, datetime.now(timezone.utc) - waktu > timedelta(hours=96), item))
        except UniqueViolation:
            raise HTTPException(409, "Link itu sudah dipasang di posting lain.") from None
        if "views" in d:
            performa.catat(conn, item, d, "otomatis")
        return dict(ok=True)

    # Evaluasi

    @r.get("/evaluasi")
    def evaluasi(conn: Db, hasil: Literal["semua", "winning", "tidak", "kurang", "menunggu", "lama"] = "semua", akun: int = 0):
        syarat = {"semua": "true", "menunggu": "p.hasil is null and not p.lama", "lama": "p.lama"}.get(hasil, "p.hasil = %(h)s")
        rows = conn.execute(f"""select p.id, p.isi, p.caption, p.link, p.tayang, p.views_h3, p.median, p.hasil, p.evaluasi, p.lama, p.pesan, p.kerkun, a.nama akun, a.platform, {performa.KELOMPOK} kelompok,
            u.views, u.waktu diukur, v.id video, g.id gambar, now() - p.tayang between interval '71 hours' and interval '96 hours' and p.views_h3 is null and not p.lama perlu_isi
            from posting p join akun_sosmed a on a.id = p.akun_id left join lateral (select views, waktu from pengukuran where posting_id = p.id order by waktu desc limit 1) u on true
            left join video v on v.id = p.video_id and v.file is not null left join gambar g on g.id = p.gambar_id
            where p.status = 'tayang' and {syarat} and (%(a)s = 0 or a.id = %(a)s) order by p.tayang desc limit 150""", dict(h=hasil, a=akun)).fetchall()
        ringkas = conn.execute(f"""select {performa.KELOMPOK} kelompok, count(*) filter (where p.hasil = 'winning') winning, count(*) filter (where p.hasil in ('winning', 'tidak')) dinilai,
            count(*) filter (where p.hasil = 'kurang') kurang, count(*) filter (where p.hasil is null and not p.lama) menunggu from posting p join akun_sosmed a on a.id = p.akun_id where p.status = 'tayang' group by 1 order by 1""").fetchall()
        tonton = conn.execute("""select r.item_id, r.akun, r.video_id, r.tayang, r.diukur, r.views, r.isi->'kurva' kurva, r.isi->>'link' link, (r.isi->>'rata')::float rata, (r.isi->>'durasi')::float durasi,
            coalesce(a.naskah->>'judul', left(r.isi->>'caption', 70)) judul, a.naskah->'uji'->>'yang_diuji' uji, v.file is not null ada_file from retensi r left join animasi a on a.id = r.animasi_id left join video v on v.id = r.video_id order by r.tayang desc limit 60""").fetchall()
        resep = conn.execute("select isi from status_mesin where kunci = 'resep'").fetchone()
        return dict(rows=rows, tonton=tonton, resep=resep and resep["isi"], ringkas=ringkas, akun=daftar_akun(conn), batas=performa.BATAS, minimal=performa.MINIMAL, buang=len(buangan(conn)[0]), buang_mb=round(buangan(conn)[1] / 1e6, 1))

    def buangan(conn):
        """File video yang tidak winning di semua akun tempatnya tayang, dan tidak sedang dijadwalkan lagi."""
        rows = conn.execute("""select v.id, v.file from video v where v.file is not null and exists (select 1 from posting p where p.video_id = v.id and p.hasil = 'tidak' and p.dievaluasi is not null)
            and not exists (select 1 from posting p where p.video_id = v.id and p.status not in ('ditolak', 'batal') and (p.hasil is distinct from 'tidak' or p.dievaluasi is null))""").fetchall()
        return rows, sum(f.stat().st_size for x in rows if (f := DASAR / "hasil" / x["file"]).is_file())

    @r.post("/evaluasi/bersihkan")
    def bersihkan(conn: Db):
        """Menghapus file videonya saja. Postingan, angka, dan evaluasinya tetap ada."""
        rows, _ = buangan(conn)
        for x in rows:
            f = DASAR / "hasil" / x["file"]
            f.unlink(missing_ok=True)
        conn.execute("update video set file = null where id = any(%s)", ([x["id"] for x in rows],))
        return dict(dihapus=len(rows))

    @r.post("/evaluasi/{item}/views")
    def isi_views(item: int, body: Views, conn: Db):
        if not conn.execute("select 1 from posting where id = %s and status = 'tayang' for update", (item,)).fetchone():
            raise HTTPException(404, "Posting belum tayang.")
        performa.catat(conn, item, body.model_dump(), "manual")
        conn.execute("update posting set pesan = null where id = %s", (item,))
        performa.nilai(conn)
        return dict(ok=True)

    @r.post("/evaluasi/lama", status_code=201)
    def catat_lama(body: LinkLama, conn: Db):
        """Mencatat postingan yang tayang di luar Studio. Yang masih di bawah 3 hari tetap ikut dinilai."""
        a = conn.execute("select * from akun_sosmed where id = %s", (body.akun_id,)).fetchone()
        if not a:
            raise HTTPException(404, "Akun tidak ada.")
        if a["platform"] != "tiktok":
            raise HTTPException(422, "Baru bisa untuk TikTok, karena Instagram tidak membuka angka views ke publik.")
        masuk, masalah = 0, []
        for link in dict.fromkeys(body.link):
            try:
                d = pasang_link(conn, a, link)
            except HTTPException as e:
                masalah.append(f"{link[:70]}: {e.detail}")
                continue
            waktu = datetime.fromtimestamp(d["tayang"], timezone.utc)
            x = conn.execute("""insert into posting (akun_id, status, kerkun, link, tayang, caption, isi, lama) values (%s, 'tayang', %s, %s, %s, %s, %s, %s) on conflict do nothing returning id""",
                             (a["id"], body.kerkun, d["link"], waktu, d["caption"], Jsonb(dict(jenis="dari luar Studio")), datetime.now(timezone.utc) - waktu > timedelta(hours=96))).fetchone()
            if x:
                performa.catat(conn, x["id"], d, "otomatis")
                masuk += 1
            else:
                masalah.append(f"{d['link']}: sudah pernah dicatat.")
        performa.nilai(conn)
        return dict(masuk=masuk, masalah=masalah)

    return r
