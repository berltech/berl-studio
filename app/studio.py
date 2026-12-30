"""API Studio Konten: naskah, bahan, copy, pratinjau, render, dan hasil."""
import csv
import hashlib
import io
import os
import re
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, StringConstraints

from . import cerita, daftar, render

DASAR = Path(os.environ.get("PRODUKSI", "/produksi"))
MAKS_UNGGAH = 2 * 1024**3
Pendek = Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]
Panjang = Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)]
Akun = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=40, pattern=r"^@?[\w.]+$")]


Gaya = Literal[tuple(render.GAYA)]


class Adegan(BaseModel):
    adegan: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]
    teks: Annotated[str, StringConstraints(strip_whitespace=True, max_length=110)]


class Isi(BaseModel):
    alur: Annotated[list[Adegan], Field(max_length=cerita.MAKS)] = []
    copy_1: Panjang = ""
    copy_2: Panjang = ""
    copy_3: Panjang = ""
    produk_1: Panjang = ""
    produk_2: Panjang = ""
    posisi_produk: Literal["", "tengah", "bawah"] = ""
    gaya: Gaya = "putih"
    letak: Literal["atas", "bawah"] = "atas"


class Lapisan(BaseModel):
    template: Literal["1", "2", "3"]
    isi: Isi
    bagian: Literal[1, 2, 3] = 1


class Bahan(BaseModel):
    footage: int
    akun: Akun


class Pesanan(BaseModel):
    mode: Literal["satu", "campur"]
    template: Literal["1", "2", "3"]
    copy_: Annotated[list[Isi], Field(alias="copy", min_length=1, max_length=60)]
    bahan: Annotated[list[Bahan], Field(max_length=40)] = []
    produk: Pendek = ""
    akun: Annotated[list[Akun], Field(max_length=30)] = []
    jumlah: Annotated[int, Field(ge=1, le=60)] = 1
    warna: Literal["olah", "asli"] = "olah"
    gaya: Annotated[list[Gaya], Field(min_length=1, max_length=len(render.GAYA))] = ["putih"]
    caption: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1500)] = ""
    copy_id: Annotated[list[int], Field(max_length=60)] = []


class MintaCopy(BaseModel):
    produk: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]
    template: Literal["1", "2", "3"]
    jumlah: Annotated[int, Field(ge=3, le=30)] = 12
    arahan: Panjang = ""


class PutusanCopy(BaseModel):
    status: Literal["baru", "dibuang"]
    alasan: Panjang = ""


class PutusanVideo(BaseModel):
    ids: Annotated[list[int], Field(min_length=1, max_length=300)]
    keputusan: Literal["disetujui", "ditolak"]
    alasan: Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)] = ""


class HapusVideo(BaseModel):
    ids: Annotated[list[int], Field(min_length=1, max_length=300)]


class PutusanNaskah(BaseModel):
    keputusan: Literal["disetujui", "ditolak"]
    alasan: Panjang = ""


class Siapkan(BaseModel):
    produk: Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9]{2,8}$")]
    footage: Annotated[list[int], Field(min_length=1, max_length=80)]
    warna: Literal["olah", "asli"] = "olah"


class Label(BaseModel):
    peran: Literal["pembuka", "isi", "penutup", "buang"]
    barang: Pendek = ""


class Folder(BaseModel):
    link: Annotated[str, StringConstraints(strip_whitespace=True, min_length=20, max_length=300)]


def gambar_drive(fid, tujuan):
    """Gambar kecil dari Drive disimpan di server, supaya browser tidak perlu terhubung ke Google."""
    with urllib.request.urlopen(f"https://drive.google.com/thumbnail?id={fid}&sz=w480", timeout=20) as r:
        data = r.read(3_000_000) if r.headers.get("Content-Type", "").startswith("image/") else b""
    if len(data) < 500:
        raise OSError("bukan gambar")
    with tempfile.NamedTemporaryFile(dir=tujuan.parent, delete=False) as t:
        t.write(data)
    os.chmod(t.name, 0o644)
    os.replace(t.name, tujuan)


def menunggu(conn):
    """Jumlah yang menunggu keputusan pemilik, dipakai di menu dan halaman depan."""
    return conn.execute("""select (select count(*) from video where status = 'jadi') hasil, (select count(*) from naskah where status = 'menunggu') naskah,
        (select count(*) from gambar where status = 'menunggu') gambar, (select count(*) from animasi where status = 'tinjau') animasi,
        (select count(*) from posting where status = 'menunggu' or (status = 'terkirim' and tahap is null and link is null)) jadwal""").fetchone()


def buat_router(db, expand):
    r = APIRouter(prefix="/api/studio")
    Db = Annotated[object, Depends(db)]

    @r.get("/awal")
    def awal(conn: Db):
        produk = conn.execute("""select produk, count(*) filter (where peran = 'pembuka') pembuka, count(*) filter (where peran = 'isi') isi,
            count(*) filter (where peran = 'penutup') penutup, count(distinct footage) footage,
            (select count(*) from video v where v.footage = 'produk:' || p.produk) video
            from potongan p where aktif group by produk order by produk""").fetchall()
        return dict(
            folder=conn.execute("select folder, count(*) n from pustaka group by 1 order by 1").fetchall(),
            produk=produk, akun=[a["akun"] for a in conn.execute("select akun from (select akun from video union select akun from footage_akun) x where akun !~ '^contoh' group by 1 order by 1")],
            kode=kode_produk(), sinkron=conn.execute("select status, pesan, dibuat from sinkron order by id desc limit 1").fetchone(),
            template={k: dict(nama=t["nama"], wajib=t["wajib"]) for k, t in render.TEMPLATE.items()},
            gaya={k: g["nama"] for k, g in render.GAYA.items()}, menunggu=menunggu(conn))

    @r.get("/beranda")
    def beranda(conn: Db):
        """Semua yang menunggu keputusan pemilik dan yang sedang dikerjakan agent, untuk halaman depan."""
        satu = lambda q: conn.execute(q).fetchone()["n"]
        return dict(
            menunggu=menunggu(conn),
            video=conn.execute("select id, akun, isi, durasi from video where status = 'jadi' order by id desc limit 12").fetchall(),
            naskah=conn.execute("select id, hook, brand, produk, durasi from naskah where status = 'menunggu' order by id desc limit 4").fetchall(),
            gambar=conn.execute("""select g.id, g.judul, p.brand, p.ukuran from gambar g join permintaan_gambar p on p.id = g.permintaan_id
                where g.status = 'menunggu' order by g.id desc limit 6""").fetchall(),
            animasi=conn.execute("select id, topik, status, tahap, persen, naskah->>'judul' judul from animasi where status in ('antre','menulis','tinjau','siap','membuat') order by id limit 8").fetchall(),
            posting=conn.execute("""select p.id, p.jadwal, a.nama akun, a.platform, p.isi from posting p join akun_sosmed a on a.id = p.akun_id
                where p.status = 'terjadwal' and p.jadwal > now() - interval '1 hour' order by p.jadwal limit 5""").fetchall(),
            jalan=dict(video=satu("select count(*) n from video where status in ('antre','proses')"), naskah=satu("select count(*) n from naskah where status in ('diperiksa','revisi')"),
                       ide=satu("select count(*) n from ide where status = 'baru'"), gambar=satu("select count(*) n from permintaan_gambar where status = 'antre'"),
                       bahan=satu("select count(*) n from kurasi where status in ('antre','lihat','potong')")),
            akun=satu("select count(*) n from akun_sosmed where aktif"))

    @r.get("/footage")
    def footage(conn: Db, folder: Annotated[str, Query(max_length=300)] = "", q: Annotated[str, Query(max_length=100)] = "",
                hal: Annotated[int, Query(ge=0, le=500)] = 0):
        kata = "%" + re.sub(r"([\\%_])", r"\\\1", q) + "%"
        syarat = "(%(f)s = '' or folder = %(f)s or folder like %(sub)s) and (nama ilike %(q)s or folder ilike %(q)s)"
        arg = dict(f=folder, sub=re.sub(r"([\\%_])", r"\\\1", folder) + "/%", q=kata, o=hal * 48)
        rows = conn.execute(f"""select p.id, p.nama, p.folder, p.mb, a.akun, (select array_agg(produk) from kurasi k where k.pustaka_id = p.id) produk
            from pustaka p left join footage_akun a on a.footage = p.kunci where {syarat}
            order by p.dibuat desc, p.folder, p.nama limit 48 offset %(o)s""", arg).fetchall()
        return dict(rows=rows, total=conn.execute(f"select count(*) n from pustaka where {syarat}", arg).fetchone()["n"])

    @r.get("/footage/{item}/gambar")
    def gambar(item: int, conn: Db):
        p = conn.execute("select kunci from pustaka where id = %s", (item,)).fetchone()
        if not p:
            raise HTTPException(404, "Footage tidak ada.")
        file = DASAR / "gambar" / f"p{item}.jpg"
        if not file.is_file():
            if not p["kunci"].startswith("drive:"):
                raise HTTPException(404, "Gambarnya sedang dibuat.")
            try:
                gambar_drive(p["kunci"][6:], file)
            except OSError:
                raise HTTPException(404, "Gambar tidak tersedia di Drive.") from None
        return FileResponse(file, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})

    @r.post("/footage", status_code=201)
    def unggah(conn: Db, file: UploadFile, folder: Annotated[str, Form(max_length=60)] = "Unggahan"):
        nama = Path(file.filename or "video.mp4").name[:120]
        if not re.search(r"\.(mp4|mov|m4v|webm)$", nama, re.I):
            raise HTTPException(422, "File harus video .mp4, .mov, .m4v, atau .webm.")
        if file.size and file.size > MAKS_UNGGAH:
            raise HTTPException(413, "Video lebih dari 2 GB.")
        sidik = hashlib.sha256()
        with tempfile.NamedTemporaryFile(dir=DASAR / "footage", delete=False) as t:
            while potong := file.file.read(1 << 20):
                sidik.update(potong)
                t.write(potong)
        kunci = f"unggah-{sidik.hexdigest()[:20]}{Path(nama).suffix.lower()}"
        os.chmod(t.name, 0o644)
        os.replace(t.name, DASAR / "footage" / kunci)
        bersih = re.sub(r"[^\w .-]", "", folder).strip() or "Unggahan"
        row = conn.execute("""insert into pustaka (kunci, nama, folder, mb) values (%s, %s, %s, %s)
            on conflict (kunci) do update set nama = excluded.nama returning id, nama, folder, mb""",
                           (kunci, nama, f"Unggahan/{bersih}" if bersih != "Unggahan" else bersih, round((file.size or 0) / 1e6, 1))).fetchone()
        return row

    @r.post("/sinkron", status_code=202)
    def sinkron(body: Folder, conn: Db):
        if not re.match(r"https://drive\.google\.com/drive/(?:u/\d+/)?folders/[\w-]{15,}", body.link):
            raise HTTPException(422, "Link harus berupa folder Google Drive.")
        if conn.execute("select 1 from sinkron where status in ('antre', 'proses')").fetchone():
            raise HTTPException(409, "Folder sebelumnya masih dibaca. Tunggu sampai selesai.")
        return conn.execute("insert into sinkron (link) values (%s) returning id", (body.link,)).fetchone()

    @r.get("/produk/{kode}/cuplikan")
    def cuplikan(kode: str, conn: Db):
        """Satu contoh susunan untuk pratinjau: pembuka, tiga isi, penutup."""
        baris = conn.execute("""select id, peran, split_part(isi_gambar, ' ', 1) barang from potongan where produk = %s and aktif
                                order by random()""", (kode.upper(),)).fetchall()
        ambil = lambda peran, n: [b for b in baris if b["peran"] == peran][:n]
        isi, lihat = [], set()
        for b in ambil("isi", 99):
            if b["barang"] not in lihat and len(isi) < 3:
                lihat.add(b["barang"])
                isi.append(b)
        return [b["id"] for b in ambil("pembuka", 1) + isi + ambil("penutup", 1)]

    @r.get("/produk/{kode}/adegan")
    def daftar_adegan(kode: str, conn: Db):
        return [dict(kode=k, keterangan=a["keterangan"], letak=a["letak"], jumlah=len(a["klip"]), contoh=a["klip"][0]["id"]) for k, a in cerita.baca_adegan(conn, kode.upper()).items()]

    @r.get("/potongan/{item}/gambar")
    def gambar_potongan(item: int):
        file = DASAR / "gambar" / f"{item}.jpg"
        if not file.is_file():
            raise HTTPException(404, "Gambar tidak ada.")
        return FileResponse(file, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})

    @r.post("/lapisan")
    def pratinjau(body: Lapisan):
        """Lapisan copy yang sama persis dengan hasil render. Foto dari link Drive baru tampil di video jadinya."""
        isi = {k: v for k, v in body.isi.model_dump().items() if v}
        for k in render.TEMPLATE[body.template]["wajib"]:
            isi.setdefault(k, f"Copy {k[-1]} di sini" if body.template == "3" else "Copy di sini" if k.startswith("copy") else "Nama produk")
        try:
            png = render.lapisan(body.template, isi, DASAR / "produk", bagian=body.bagian)
        except render.TidakBisa as e:
            raise HTTPException(422, str(e)) from None
        out = io.BytesIO()
        png.resize((render.W // 2, render.H // 2)).save(out, "PNG")
        return Response(out.getvalue(), media_type="image/png")

    def susun_cerita(conn, p: Pesanan):
        if not p.produk or not p.akun:
            raise HTTPException(422, "Pilih produk dan isi minimal satu akun.")
        akun = list(dict.fromkeys(a.lstrip("@").lower() for a in p.akun))
        try:
            siap, masalah = cerita.susun(conn, p.produk.upper(), [[a.model_dump() for a in c.alur] for c in p.copy_ if c.alur], akun, p.jumlah, DASAR / "produk")
        except render.TidakBisa as e:
            raise HTTPException(422, str(e)) from None
        for i, x in enumerate(siap):
            x["isi"]["gaya"], x["caption"] = p.gaya[i % len(p.gaya)], p.caption
        return siap, masalah, 0

    def susun(conn, p: Pesanan):
        """Pesanan dari layar diubah ke bentuk tabel yang sama dengan spreadsheet, supaya aturannya hanya ada di satu tempat."""
        if p.mode == "campur" and any(c.alur for c in p.copy_):
            return susun_cerita(conn, p)
        kolom = ["footage", "akun", "jumlah", *(k for k in Isi.model_fields if k not in ("alur", "letak")), "template", "warna", "caption"]
        out = io.StringIO()
        w = csv.DictWriter(out, kolom)
        w.writeheader()
        tetap = dict(template=p.template, warna="asli" if p.warna == "asli" else "", caption=p.caption)
        if p.mode == "satu":
            if not p.bahan:
                raise HTTPException(422, "Pilih footage dulu.")
            kunci = {x["id"]: x["kunci"] for x in conn.execute("select id, kunci from pustaka where id = any(%s)", ([b.footage for b in p.bahan],))}
            for b in p.bahan:
                k = kunci.get(b.footage)
                if not k:
                    raise HTTPException(404, "Footage tidak ada di pustaka.")
                link = f"https://drive.google.com/file/d/{k[6:]}/view" if k.startswith("drive:") else k
                for c in p.copy_:
                    w.writerow(dict(footage=link, akun=b.akun, **c.model_dump(exclude={"alur", "letak"}), **tetap))
        else:
            if not p.produk or not p.akun:
                raise HTTPException(422, "Pilih produk dan isi minimal satu akun.")
            for a in p.akun:
                for c in p.copy_:
                    w.writerow(dict(footage=p.produk, akun=a, jumlah=p.jumlah, **c.model_dump(exclude={"alur", "letak"}), **tetap))
        pemilik = [(x["footage"], x["akun"]) for x in conn.execute("select footage, akun from footage_akun")]
        kode = {x["produk"] for x in conn.execute("select distinct produk from potongan where aktif")}
        try:
            baris, masalah = daftar.baca(out.getvalue(), pemilik, DASAR / "produk", kode)
        except render.TidakBisa as e:
            raise HTTPException(422, str(e)) from None
        siap, masalah, ada = expand(conn, baris, masalah)
        # Beberapa gaya digilir antar video, supaya satu akun tidak berisi tampilan yang sama terus.
        for i, x in enumerate(siap):
            x["isi"] = {**x["isi"], "gaya": p.gaya[i % len(p.gaya)]}
        return siap, list(dict.fromkeys(m["pesan"] for m in masalah)), ada

    @r.post("/periksa")
    def periksa(body: Pesanan, conn: Db):
        siap, masalah, ada = susun(conn, body)
        return dict(siap=len(siap), masalah=masalah, sudah_ada=ada)

    @r.post("/buat", status_code=202)
    def buat(body: Pesanan, conn: Db):
        conn.execute("select pg_advisory_xact_lock(73)")
        siap, masalah, ada = susun(conn, body)
        batch = time.strftime("%Y%m%d-%H%M%S")
        for x in siap:
            if not x["jumlah"]:
                conn.execute("insert into footage_akun (footage, akun) values (%s, %s) on conflict do nothing", (x["footage"], x["akun"]))
            conn.execute("""insert into video (batch, baris, footage, akun, template, isi, caption, sidik)
                            values (%s, %s, %s, %s, %s, %s, %s, %s) on conflict (sidik) do nothing""",
                         (batch, x["baris"], x["footage"], x["akun"], x["template"], Jsonb(x["isi"]), x["caption"], x["sidik"]))
        if siap and body.copy_id:
            conn.execute("update copy_layar set status = 'dipakai' where id = any(%s)", (body.copy_id,))
        return dict(antre=len(siap), masalah=masalah, sudah_ada=ada)

    @r.post("/copy", status_code=202)
    def minta_copy(body: MintaCopy, conn: Db):
        if body.template == "3" and not cerita.baca_adegan(conn, body.produk.upper()):
            raise HTTPException(409, f"Klip {body.produk.upper()} belum punya kode adegan, jadi agent belum bisa menulis copy yang cocok dengan gambarnya.")
        if conn.execute("select count(*) n from permintaan_copy where status = 'antre'").fetchone()["n"] >= 5:
            raise HTTPException(409, "Sudah ada 5 permintaan yang antre. Tunggu sebentar.")
        return conn.execute("insert into permintaan_copy (produk, template, jumlah, arahan) values (%s, %s, %s, %s) returning id",
                            (body.produk, body.template, body.jumlah, body.arahan)).fetchone()

    @r.get("/copy")
    def daftar_copy(conn: Db, produk: Annotated[str, Query(max_length=60)], template: Literal["1", "2", "3"] = "1"):
        return dict(
            copy=conn.execute("""select id, isi, sudut, status from copy_layar where produk = %s and template = %s and status <> 'dibuang'
                                 order by status = 'dipakai', id desc limit 90""", (produk, template)).fetchall(),
            antre=conn.execute("""select id, jumlah, extract(epoch from now() - dibuat)::int detik from permintaan_copy
                                  where status = 'antre' and produk = %s and template = %s order by id""", (produk, template)).fetchall(),
            macet=conn.execute("""select count(*) n from permintaan_copy where status = 'macet' and produk = %s and template = %s
                                  and dibuat > now() - interval '1 hour'""", (produk, template)).fetchone()["n"])

    @r.patch("/copy/{item}")
    def nilai_copy(item: int, body: PutusanCopy, conn: Db):
        row = conn.execute("update copy_layar set status = %s, alasan = nullif(%s, '') where id = %s returning id", (body.status, body.alasan, item)).fetchone()
        if not row:
            raise HTTPException(404, "Copy tidak ada.")
        return row

    @r.get("/hasil")
    def hasil(conn: Db, status: Literal["jadi", "disetujui", "ditolak", "proses", "gagal"] = "jadi", akun: Annotated[str, Query(max_length=40)] = ""):
        daftar_status = ["antre", "proses"] if status == "proses" else [status]
        rows = conn.execute("""select v.id, v.dibuat, v.batch, v.akun, v.template, v.isi, v.caption, v.status, v.pesan, v.durasi, v.footage, p.nama,
            a.tinjauan, a.mode, a.produk_id, p.id pustaka_id, p.folder
            from video v left join lateral (select tinjauan, mode, produk_id from animasi where video_id = v.id order by id desc limit 1) a on true left join pustaka p on p.kunci = v.footage where v.status = any(%s) and (v.status <> 'disetujui' or v.file is not null) and (%s = '' or v.akun = %s)
            order by v.id desc limit 120""", (daftar_status, akun, akun)).fetchall()
        jumlah = {k: 0 for k in ("jadi", "disetujui", "ditolak", "proses", "gagal")}
        for x in conn.execute("select status, count(*) n from video where (status <> 'disetujui' or file is not null) and (%s = '' or akun = %s) group by 1", (akun, akun)):
            jumlah["proses" if x["status"] == "antre" else x["status"]] += x["n"]
        return dict(rows=rows, jumlah=jumlah, akun=[x["akun"] for x in conn.execute("select distinct akun from video order by 1")])

    @r.post("/hasil/keputusan")
    def putuskan(body: PutusanVideo, conn: Db):
        n = conn.execute("""update video set status = %s where id = any(%s) and status in ('jadi', 'disetujui', 'ditolak')
            and not exists (select 1 from animasi a where a.video_id = video.id and a.status <> 'jadi')""", (body.keputusan, body.ids)).rowcount
        if body.keputusan == "ditolak" and body.alasan:
            for i in body.ids:
                conn.execute("insert into masukan_video (video_id, animasi, jenis, catatan, produk) select v.id, batch like 'animasi-%%', 'tolak', %s, coalesce((select f.nama from animasi a join foto_produk f on f.id = a.produk_id where a.video_id = v.id limit 1), case when footage like 'produk:%%' then substr(footage, 8) else '' end) from video v where v.id = %s", (body.alasan, i))
        # terbit.py memakai DASAR dari sini, jadi impornya ditunda.
        from .terbit import setelah_putusan_video
        dijadwalkan, masalah = setelah_putusan_video(conn, body.ids, body.keputusan == "disetujui")
        return dict(diubah=n, dijadwalkan=dijadwalkan, masalah=masalah)

    @r.post("/hasil/hapus")
    def hapus(body: HapusVideo, conn: Db):
        """Menghapus video beserta filenya. Footage dan potongan tidak ikut terhapus."""
        rows = conn.execute("delete from video where id = any(%s) and status not in ('antre', 'proses') returning file, footage, akun", (body.ids,)).fetchall()
        for x in rows:
            if x["file"]:
                f = DASAR / "hasil" / x["file"]
                f.unlink(missing_ok=True)
                f.with_suffix(".jpg").unlink(missing_ok=True)
        conn.execute("delete from footage_akun a where a.footage = any(%s) and not exists (select 1 from video v where v.footage = a.footage)", ([x["footage"] for x in rows],))
        return dict(dihapus=len(rows))

    @r.get("/unduh")
    def unduh(conn: Db, akun: Annotated[str, Query(min_length=1, max_length=40)]):
        rows = conn.execute("select id, file, isi, caption from video where akun = %s and status = 'disetujui' and file is not null order by id limit 100", (akun,)).fetchall()
        files = [(x, DASAR / "hasil" / x["file"]) for x in rows]
        files = [(x, f) for x, f in files if f.is_file()]
        if not files:
            raise HTTPException(404, "Belum ada video yang disetujui untuk akun ini.")
        tmp = tempfile.TemporaryFile(dir=DASAR / "olahan")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:
            for x, f in files:
                z.write(f, f"{akun}-{x['id']}.mp4")
            catatan = "\n\n".join(f"{akun}-{x['id']}.mp4\nCopy: {x['isi'].get('copy_1', '')}\nCaption: {x['caption'] or '-'}" for x, _ in files)
            z.writestr("caption.txt", catatan)
        ukuran = tmp.tell()
        tmp.seek(0)
        return StreamingResponse(iter(lambda: tmp.read(1 << 20), b""), media_type="application/zip",
                                 headers={"Content-Disposition": f'attachment; filename="{re.sub(r"[^\w.-]", "", akun)}.zip"', "Content-Length": str(ukuran)})

    @r.get("/bahan")
    def bahan(conn: Db, produk: Annotated[str, Query(max_length=8)] = ""):
        rows = conn.execute("""select k.id, k.produk, k.status, k.pesan, k.peran, k.jenis, k.barang, k.gambar, p.nama, p.folder,
            (select count(*) from potongan t where t.footage = p.kunci and t.produk = k.produk and t.aktif) potongan
            from kurasi k join pustaka p on p.id = k.pustaka_id where %s = '' or k.produk = %s order by k.id desc limit 200""", (produk, produk)).fetchall()
        ringkas = conn.execute("""select x.produk, coalesce(p.pembuka, 0) pembuka, coalesce(p.isi, 0) isi, coalesce(p.penutup, 0) penutup, coalesce(p.barang, 0) barang,
            coalesce(k.jalan, 0) jalan, coalesce(k.manual, 0) manual, coalesce(k.tunda, 0) tunda
            from (select produk from potongan union select produk from kurasi) x
            left join (select produk, count(*) filter (where peran = 'pembuka') pembuka, count(distinct footage) filter (where peran = 'isi') isi,
                count(*) filter (where peran = 'penutup') penutup, count(distinct split_part(isi_gambar, ' ', 1)) filter (where peran = 'isi') barang
                from potongan where aktif group by 1) p using (produk)
            left join (select produk, count(*) filter (where status in ('antre', 'lihat', 'potong')) jalan, count(*) filter (where status = 'manual') manual,
                count(*) filter (where status = 'tunda') tunda from kurasi group by 1) k using (produk) order by 1""").fetchall()
        return dict(rows=rows, produk=ringkas)

    @r.post("/bahan", status_code=202)
    def siapkan(body: Siapkan, conn: Db):
        n = conn.execute("""insert into kurasi (produk, pustaka_id, warna) select %s, id, %s from pustaka where id = any(%s)
                            on conflict (produk, pustaka_id) do nothing""", (body.produk, body.warna, body.footage)).rowcount
        return dict(antre=n, sudah_ada=len(set(body.footage)) - n)

    @r.get("/bahan/{item}/lembar")
    def lembar(item: int):
        file = DASAR / "lembar" / f"{item}.jpg"
        if not file.is_file():
            raise HTTPException(404, "Gambarnya belum siap.")
        return FileResponse(file, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})

    @r.patch("/bahan/{item}")
    def ubah_label(item: int, body: Label, conn: Db):
        k = conn.execute("select k.*, p.kunci from kurasi k join pustaka p on p.id = k.pustaka_id where k.id = %s for update of k", (item,)).fetchone()
        if not k:
            raise HTTPException(404, "Bahan tidak ada.")
        barang = body.barang or k["barang"] or "produk"
        punya = conn.execute("select count(*) n from potongan where footage = %s and produk = %s", (k["kunci"], k["produk"])).fetchone()["n"]
        if body.peran == "buang":
            conn.execute("update potongan set aktif = false where footage = %s and produk = %s", (k["kunci"], k["produk"]))
            conn.execute("update kurasi set status = 'buang', pesan = 'Tidak dipakai' where id = %s", (item,))
        elif punya:
            conn.execute("update potongan set aktif = true, peran = %s, isi_gambar = %s where footage = %s and produk = %s",
                         (body.peran, f"{barang} {k['gambar'] or ''}".strip(), k["kunci"], k["produk"]))
            conn.execute("update kurasi set status = 'jadi', peran = %s, barang = %s, pesan = %s where id = %s", (body.peran, barang, f"{punya} potongan", item))
        elif k["status"] in ("lihat", "manual", "buang", "gagal"):
            conn.execute("update kurasi set status = 'potong', peran = %s, barang = %s, jenis = coalesce(jenis, 'produk'), pesan = null where id = %s", (body.peran, barang, item))
        else:
            raise HTTPException(409, "Footage ini masih diunduh.")
        return dict(ok=True)

    @r.get("/naskah")
    def naskah(conn: Db, status: Literal["menunggu", "disetujui", "ditolak", "proses"] = "menunggu"):
        daftar_status = ["diperiksa", "revisi", "macet"] if status == "proses" else [status]
        rows = conn.execute("""select n.*, i.judul ide, i.sudut, i.sumber, i.bukti, i.link from naskah n join ide i on i.id = n.ide_id
                               where n.status = any(%s) order by coalesce(n.diputuskan, n.dibuat) desc limit 60""", (daftar_status,)).fetchall()
        jumlah = conn.execute("""select count(*) filter (where status = 'menunggu') menunggu, count(*) filter (where status = 'disetujui') disetujui,
            count(*) filter (where status = 'ditolak') ditolak, count(*) filter (where status in ('diperiksa', 'revisi', 'macet')) proses,
            (select count(*) from ide where status = 'baru') ide from naskah""").fetchone()
        return dict(rows=rows, jumlah=jumlah)

    @r.post("/naskah/{item}/keputusan")
    def putuskan_naskah(item: int, body: PutusanNaskah, conn: Db):
        if body.keputusan == "ditolak" and not body.alasan:
            raise HTTPException(422, "Tulis alasannya, supaya agent tahu apa yang harus diubah.")
        row = conn.execute("""update naskah set status = %s, alasan = nullif(%s, ''), diputuskan = now()
                              where id = %s and status in ('menunggu', 'disetujui', 'ditolak') returning id""", (body.keputusan, body.alasan, item)).fetchone()
        if not row:
            raise HTTPException(409, "Naskah ini belum siap diputuskan.")
        return row

    return r


def kode_produk():
    """Kode dan nama produk dari vault, supaya daftarnya sama dengan yang dibaca agent."""
    try:
        teks = (DASAR / "referensi" / "kode-produk.csv").read_text()
    except OSError:
        return []
    return [dict(kode=k, nama=n) for k, n in csv.reader(io.StringIO(teks))]
