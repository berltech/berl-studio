"""Video animasi 3D: permintaan dan tinjauan naskah dari layar, serta antrean untuk pekerja render."""
import os
import re
from pathlib import Path
from difflib import SequenceMatcher
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, StringConstraints

from .studio import Akun

DASAR = Path(os.environ.get("PRODUKSI", "/produksi"))
Teks = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class Minta(BaseModel):
    topik: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=300)]
    mode: Literal["edukasi", "tapin"] = "edukasi"
    arahan: Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)] = ""
    akun: Akun
    langsung: bool = False
    produk_id: int | None = None


class Topik(BaseModel):
    topik: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=300)]
    arahan: Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)] = ""


class MintaBanyak(BaseModel):
    daftar: Annotated[list[Topik], Field(min_length=1, max_length=20)]
    mode: Literal["edukasi", "tapin"] = "edukasi"
    akun: Akun
    langsung: bool = False
    produk_id: int | None = None


class Revisi(BaseModel):
    video_id: int
    bagian: Literal["gambar", "naskah"]
    catatan: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=600)]
    produk_id: int | None = None


class Mesin(BaseModel):
    saldo: float | None = None
    menyala: bool = False
    hari_ini: float = 0
    per_video: float = 0.1


class Retensi(BaseModel):
    item_id: Annotated[str, StringConstraints(pattern=r"^\d{6,30}$")]
    akun: Annotated[str, StringConstraints(max_length=60)]
    caption: str = ""
    link: str = ""
    tayang: int
    durasi: float = 0
    views: int = 0
    kurva: dict[str, float] = {}
    model_config = {"extra": "allow"}


class KirimRetensi(BaseModel):
    video: Annotated[list[Retensi], Field(max_length=3000)]


def cocokkan(v, calon):
    """Caption sering disunting sebelum diposting, jadi dicari yang paling mirip. Durasi yang jauh berbeda berarti bukan videonya."""
    rapi = lambda t: " ".join(w for w in t.lower().split() if not w.startswith("#"))[:400]
    nilai = [(SequenceMatcher(None, rapi(v.caption), rapi(c["caption"] or ""), autojunk=False).ratio(), c) for c in calon if c["caption"] and abs((c["durasi"] or 0) - v.durasi) <= 4]
    n, c = max(nilai, key=lambda x: x[0], default=(0, None))
    return c if n >= 0.6 else None


class MintaIde(BaseModel):
    tema: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
    mode: Literal["edukasi", "tapin"] = "edukasi"
    produk_id: int | None = None


class SatuIde(BaseModel):
    topik: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=300)]
    alasan: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    tokoh: Annotated[list[Annotated[str, StringConstraints(pattern=r"^[a-z]{2,20}$")]], Field(max_length=2)] = []


class SelesaiIde(BaseModel):
    id: int
    hasil: Annotated[list[SatuIde], Field(min_length=1, max_length=12)]


class Suntingan(BaseModel):
    judul: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    ucapan: Annotated[list[Annotated[list[Teks], Field(min_length=1, max_length=4)]], Field(min_length=1, max_length=10)]
    kotak: Annotated[list[Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]], Field(max_length=10)]
    caption: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1500)] = ""


class Ulang(BaseModel):
    alasan: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=600)]


class Lapor(BaseModel):
    id: int
    tahap: Annotated[str, StringConstraints(max_length=80)] = ""
    persen: Annotated[int, Field(ge=0, le=100)] = 0
    waktu: Annotated[list[dict], Field(max_length=40)] | None = None


class SelesaiNaskah(BaseModel):
    id: int
    naskah: dict
    waktu: Annotated[list[dict], Field(max_length=40)] = []


class SelesaiVideo(BaseModel):
    id: int
    file: Annotated[str, StringConstraints(pattern=r"^[\w.]+/animasi-\d+(-\d+)?\.mp4$")]
    durasi: Annotated[float, Field(gt=0, le=300)]
    tinjauan: dict | None = None
    waktu: Annotated[list[dict], Field(max_length=40)] = []


class Gagal(BaseModel):
    id: int
    pesan: Annotated[str, StringConstraints(max_length=500)]


def caption(n):
    return " ".join([n.get("caption", "").strip(), *n.get("hashtag", [])]).strip()


BATAS_ANTREAN = 20


def sisa_antrean(conn):
    # Dikunci supaya dua kiriman bersamaan tidak melewati batas.
    conn.execute("select pg_advisory_xact_lock(4021)")
    return BATAS_ANTREAN - conn.execute("select count(*) n from animasi where status in ('antre','menulis','siap','membuat')").fetchone()["n"]


def produk_untuk(conn, mode, produk_id):
    """Video tap in wajib punya produk yang fotonya ada, karena kemasannya dibuat dari foto itu."""
    if mode != "tapin":
        return None
    if not produk_id or not conn.execute("select 1 from foto_produk where id = %s and aktif", (produk_id,)).fetchone():
        raise HTTPException(422, "Pilih dulu produk yang dijual di video ini.")
    return produk_id


def buat_router(db):
    r = APIRouter(prefix="/api/studio/animasi")
    Db = Annotated[object, Depends(db)]

    def ambil(conn, item, *status):
        a = conn.execute("select * from animasi where id = %s for update", (item,)).fetchone()
        if not a:
            raise HTTPException(404, "Animasi tidak ada.")
        if status and a["status"] not in status:
            raise HTTPException(409, "Statusnya sudah berubah. Muat ulang halaman.")
        return a

    @r.get("")
    def daftar(conn: Db):
        return dict(rows=conn.execute("""select id, dibuat, topik, mode, arahan, akun, langsung, status, tahap, persen, naskah, pesan, waktu, video_id, tinjauan, revisi, produk_id, (select f.nama from foto_produk f where f.id = produk_id) produk, (select v.status from video v where v.id = video_id) video_status, (select v.dibuat from video v where v.id = video_id) video_dibuat,
            extract(epoch from now() - mulai)::int berjalan, (denyut is null or denyut < now() - interval '4 minutes') diam from animasi
            order by status in ('jadi','gagal'), status <> 'tinjau', id desc limit 60""").fetchall(),
            mesin=conn.execute("select isi, extract(epoch from now() - diubah)::int umur from status_mesin where kunci = 'colab'").fetchone(),
            produk=conn.execute("select id, brand, nama from foto_produk where aktif order by brand, nama").fetchall(),
            ide=conn.execute("select id, tema, mode, status, hasil, produk_id from ide_animasi where status <> 'tutup' order by id desc limit 1").fetchone(), sisa=max(0, sisa_antrean(conn)))

    @r.post("", status_code=202)
    def minta(body: Minta, conn: Db):
        if sisa_antrean(conn) < 1:
            raise HTTPException(409, f"Antrean sudah penuh, {BATAS_ANTREAN} video. Tunggu beberapa selesai dulu.")
        produk = produk_untuk(conn, body.mode, body.produk_id)
        return conn.execute("insert into animasi (topik, mode, arahan, akun, langsung, produk_id) values (%s, %s, %s, %s, %s, %s) returning id",
                            (body.topik, body.mode, body.arahan, body.akun.lstrip("@").lower(), body.langsung, produk)).fetchone()

    @r.post("/banyak", status_code=202)
    def minta_banyak(body: MintaBanyak, conn: Db):
        """Beberapa topik sekaligus. Topik yang sama persis hanya dibuat satu kali."""
        daftar = list({re.sub(r"\s+", " ", t.topik).lower(): t for t in reversed(body.daftar)}.values())[::-1]
        if (sisa := sisa_antrean(conn)) < len(daftar):
            raise HTTPException(409, f"Antrean hanya muat {max(0, sisa)} video lagi, sedangkan ini {len(daftar)}. Kurangi dulu topiknya.")
        produk = produk_untuk(conn, body.mode, body.produk_id)
        for t in daftar:
            conn.execute("insert into animasi (topik, mode, arahan, akun, langsung, produk_id) values (%s, %s, %s, %s, %s, %s)", (t.topik, body.mode, t.arahan, body.akun.lstrip("@").lower(), body.langsung, produk))
        return dict(masuk=len(daftar))

    @r.post("/ide", status_code=202)
    def minta_ide(body: MintaIde, conn: Db):
        if conn.execute("select 1 from ide_animasi where status in ('antre','proses') limit 1").fetchone():
            raise HTTPException(409, "Agent masih mencari ide sebelumnya. Tunggu sebentar.")
        conn.execute("update ide_animasi set status = 'tutup' where status <> 'tutup'")
        return conn.execute("insert into ide_animasi (tema, mode, produk_id) values (%s, %s, %s) returning id", (body.tema, body.mode, produk_untuk(conn, body.mode, body.produk_id))).fetchone()

    @r.post("/revisi", status_code=202)
    def revisi(body: Revisi, conn: Db):
        """Video yang sudah jadi dikerjakan ulang. Revisi gambar memakai suara lama, revisi naskah kembali ke tinjauan."""
        a = conn.execute("select * from animasi where video_id = %s order by id desc limit 1 for update", (body.video_id,)).fetchone()
        if not a or not a["naskah"]:
            raise HTTPException(409, "Video ini tidak punya naskah animasi, jadi tidak bisa direvisi dari sini.")
        if a["status"] != "jadi":
            raise HTTPException(409, "Video ini sedang dikerjakan ulang.")
        if conn.execute("select 1 from posting where video_id = %s and status not in ('ditolak','batal','macet')", (body.video_id,)).fetchone():
            raise HTTPException(409, "Video ini sudah masuk jadwal posting. Batalkan jadwalnya dulu.")
        if sisa_antrean(conn) < 1:
            raise HTTPException(409, f"Antrean sudah penuh, {BATAS_ANTREAN} video. Tunggu beberapa selesai dulu.")
        produk = produk_untuk(conn, a["mode"], body.produk_id or a["produk_id"])
        conn.execute("""update animasi set status = %s, revisi = %s, produk_id = %s, tahap = '', persen = 0, pesan = null, gagal_di = null, langsung = case when %s then false else langsung end where id = %s""",
                     ("siap" if body.bagian == "gambar" else "antre", Jsonb(dict(bagian=body.bagian, catatan=body.catatan)), produk, body.bagian == "naskah", a["id"]))
        conn.execute("update video set status = 'ditolak', pesan = 'Sedang direvisi. Hasil barunya kembali ke daftar Menunggu.' where id = %s", (body.video_id,))
        conn.execute("insert into masukan_video (video_id, animasi, jenis, catatan, produk) values (%s, true, 'revisi', %s, coalesce((select nama from foto_produk where id = %s), ''))", (body.video_id, body.catatan, produk))
        return {"ok": True}

    @r.delete("/ide/{item}")
    def tutup_ide(item: int, conn: Db):
        conn.execute("update ide_animasi set status = 'tutup' where id = %s", (item,))
        return {"ok": True}

    @r.post("/{item}/buat", status_code=202)
    def buat(item: int, body: Suntingan, conn: Db):
        n = ambil(conn, item, "tinjau")["naskah"]
        if len(body.ucapan) != len(n["adegan"]) or any(len(u) != len(a["ucapan"]) for u, a in zip(body.ucapan, n["adegan"])):
            raise HTTPException(422, "Jumlah adegan berubah. Muat ulang halaman.")
        n["judul"], n["caption"] = body.judul, body.caption
        n["hashtag"] = []  # Hashtag sudah menyatu di caption yang disunting.
        for i, (a, u) in enumerate(zip(n["adegan"], body.ucapan)):
            a["kotak"] = body.kotak[i] if i < len(body.kotak) else ""
            for lama, baru in zip(a["ucapan"], u):
                lama["teks"] = re.sub(r"[—–]", ", ", baru)
        conn.execute("update animasi set status = 'siap', naskah = %s, tahap = '', persen = 0, pesan = null where id = %s", (Jsonb(n), item))
        return {"ok": True}

    @r.post("/{item}/ulang", status_code=202)
    def ulang(item: int, body: Ulang, conn: Db):
        a = ambil(conn, item, "tinjau", "gagal")
        conn.execute("insert into masukan_video (animasi, jenis, catatan, produk) values (true, 'revisi', %s, coalesce((select nama from foto_produk where id = %s), ''))", (body.alasan, a["produk_id"]))
        arahan = f"{a['arahan']}\nNaskah sebelumnya ditolak pemilik: {body.alasan}".strip()[-1500:]
        conn.execute("update animasi set status = 'antre', arahan = %s, naskah = null, revisi = null, tahap = '', persen = 0, pesan = null, waktu = '[]' where id = %s", (arahan, item))
        return {"ok": True}

    @r.post("/{item}/coba", status_code=202)
    def coba(item: int, conn: Db):
        a = ambil(conn, item, "gagal")
        conn.execute("update animasi set status = %s, tahap = '', persen = 0, pesan = null where id = %s", ("siap" if a["gagal_di"] == "membuat" and a["naskah"] else "antre", item))
        return {"ok": True}

    @r.delete("/{item}")
    def hapus(item: int, conn: Db):
        ambil(conn, item, "antre", "tinjau", "siap", "gagal", "jadi")
        conn.execute("delete from animasi where id = %s", (item,))
        return {"ok": True}

    return r


def buat_pabrik(db):
    r = APIRouter(prefix="/api/pabrik")
    Db = Annotated[object, Depends(db)]

    def produk(conn, item):
        return item and conn.execute("select nama, file from foto_produk where id = %s", (item,)).fetchone()

    def masukan(conn):
        return [x["catatan"] for x in conn.execute("select catatan from masukan_video where animasi order by id desc limit 8")]

    @r.get("/masukan")
    def semua_masukan(conn: Db):
        """Semua alasan yang pernah ditulis pemilik di Studio, untuk catatan otak di Obsidian."""
        return conn.execute("""select * from (
            select m.dibuat waktu, case when not m.animasi then 'Video footage' when m.video_id is null then 'Naskah animasi' else 'Video animasi' end bagian, m.jenis, m.produk, coalesce(v.isi->>'copy_1', '') konteks, m.catatan
                from masukan_video m left join video v on v.id = m.video_id
            union all select coalesce(diputuskan, dibuat), 'Naskah', 'tolak', produk, hook, alasan from naskah where status = 'ditolak' and coalesce(alasan, '') <> ''
            union all select dibuat, 'Copy di layar', 'tolak', produk, coalesce(isi->>'copy_1', ''), alasan from copy_layar where status = 'dibuang' and coalesce(alasan, '') <> ''
            union all select g.dibuat, 'Gambar', case g.status when 'ditolak' then 'tolak' else 'revisi' end, p.produk, g.judul, g.alasan from gambar g join permintaan_gambar p on p.id = g.permintaan_id where coalesce(g.alasan, '') <> ''
            union all select dibuat, 'Jadwal posting', 'revisi', coalesce(judul_produk, ''), coalesce(caption, ''), catatan from posting where coalesce(catatan, '') <> '') x
            order by waktu desc limit 200""").fetchall()

    @r.post("/retensi")
    def retensi(body: KirimRetensi, conn: Db):
        calon = conn.execute("select a.id animasi_id, v.id video_id, v.caption, v.durasi from animasi a join video v on v.id = a.video_id").fetchall()
        for v in body.video:
            c = cocokkan(v, calon) or {}
            conn.execute("""insert into retensi (item_id, akun, animasi_id, video_id, tayang, views, isi) values (%s, %s, %s, %s, to_timestamp(%s), %s, %s)
                on conflict (item_id) do update set diukur = now(), views = excluded.views, isi = excluded.isi, animasi_id = coalesce(excluded.animasi_id, retensi.animasi_id), video_id = coalesce(excluded.video_id, retensi.video_id)""",
                         (v.item_id, v.akun, c.get("animasi_id"), c.get("video_id"), v.tayang, v.views, Jsonb(v.model_dump())))
        rows = conn.execute("select r.isi, r.animasi_id, r.video_id, a.naskah->>'judul' judul, a.naskah->'uji' uji from retensi r left join animasi a on a.id = r.animasi_id order by r.tayang desc limit 200").fetchall()
        return {"rows": [{**x["isi"], "animasi_id": x["animasi_id"], "video_id": x["video_id"], "judul": x["judul"], "uji": x["uji"]} for x in rows]}

    @r.post("/resep")
    def resep(body: dict, conn: Db):
        conn.execute("insert into status_mesin (kunci, isi) values ('resep', %s) on conflict (kunci) do update set isi = excluded.isi, diubah = now()", (Jsonb(body),))
        return {"ok": True}

    @r.post("/mesin")
    def mesin(body: Mesin, conn: Db):
        conn.execute("insert into status_mesin (kunci, isi) values ('colab', %s) on conflict (kunci) do update set isi = excluded.isi, diubah = now()", (Jsonb(body.model_dump()),))
        return {"ok": True}

    @r.post("/ambil")
    def ambil(conn: Db, jenis: Literal["naskah", "video"]):
        dari, ke = ("antre", "menulis") if jenis == "naskah" else ("siap", "membuat")
        # Tugas yang pekerjanya mati di tengah jalan diambil lagi setelah empat menit tanpa kabar.
        x = conn.execute("""update animasi set status = %s, pesan = null, denyut = now(), mulai = case when status = %s then now() else mulai end where id = (select id from animasi
            where status = %s or (status = %s and denyut < now() - interval '4 minutes') order by id limit 1 for update skip locked)
            returning id, topik, mode, arahan, akun, langsung, naskah, revisi, produk_id""", (ke, dari, dari, ke)).fetchone()
        return x and {**x, "produk": produk(conn, x["produk_id"]), "masukan": masukan(conn)}

    @r.post("/ide/ambil")
    def ambil_ide(conn: Db):
        # Setelah tiga kali gagal, permintaannya berhenti supaya tidak berputar terus.
        conn.execute("update ide_animasi set status = 'gagal' where status in ('antre','proses') and percobaan >= 3 and (denyut is null or denyut < now() - interval '1 minute')")
        x = conn.execute("""update ide_animasi set status = 'proses', denyut = now(), percobaan = percobaan + 1 where id = (select id from ide_animasi
            where status = 'antre' or (status = 'proses' and denyut < now() - interval '9 minutes') order by id limit 1 for update skip locked) returning id, tema, mode, produk_id""").fetchone()
        return x and {**x, "produk": produk(conn, x["produk_id"]), "sudah": [a["topik"] for a in conn.execute("select topik from animasi order by id desc limit 40")]}

    @r.post("/ide/selesai")
    def selesai_ide(body: SelesaiIde, conn: Db):
        conn.execute("update ide_animasi set status = 'jadi', hasil = %s where id = %s and status = 'proses'", (Jsonb([x.model_dump() for x in body.hasil]), body.id))
        return {"ok": True}

    @r.post("/ide/gagal")
    def gagal_ide(body: Gagal, conn: Db):
        conn.execute("update ide_animasi set status = 'antre' where id = %s and status = 'proses'", (body.id,))
        return {"ok": True}

    @r.post("/tunda")
    def tunda(body: Gagal, conn: Db):
        """Bukan gagal: videonya kembali ke antrean dan dilanjutkan sendiri nanti."""
        conn.execute("update animasi set status = case status when 'membuat' then 'siap' else 'antre' end, tahap = '', persen = 0, pesan = %s where id = %s and status in ('menulis', 'membuat')", (body.pesan, body.id))
        return {"ok": True}

    @r.post("/lapor")
    def lapor(body: Lapor, conn: Db):
        x = conn.execute("""update animasi set denyut = now(), tahap = coalesce(nullif(%s, ''), tahap), persen = %s, waktu = coalesce(%s, waktu)
            where id = %s and status in ('menulis','membuat') returning id""", (body.tahap, body.persen, Jsonb(body.waktu) if body.waktu is not None else None, body.id)).fetchone()
        return {"lanjut": bool(x)}

    @r.post("/naskah")
    def naskah(body: SelesaiNaskah, conn: Db):
        conn.execute("""update animasi set status = case when langsung then 'siap' else 'tinjau' end, naskah = %s, waktu = %s, tahap = '', persen = 0, revisi = null
            where id = %s and status = 'menulis'""", (Jsonb(body.naskah), Jsonb(body.waktu), body.id))
        return {"ok": True}

    @r.post("/video")
    def video(body: SelesaiVideo, conn: Db):
        a = conn.execute("select * from animasi where id = %s and status = 'membuat' for update", (body.id,)).fetchone()
        if not a:
            raise HTTPException(409, "Tugas ini tidak sedang dibuat.")
        if not (DASAR / "hasil" / body.file).is_file():
            raise HTTPException(422, "File video tidak ada.")
        n = a["naskah"]
        v = conn.execute("""insert into video (batch, baris, footage, akun, template, isi, caption, sidik, status, file, durasi) values (%s, 1, %s, %s, '1', %s, %s, %s, 'jadi', %s, %s)
            on conflict (sidik) do update set file = excluded.file, durasi = excluded.durasi, isi = excluded.isi, caption = excluded.caption, pesan = null, dibuat = now(), status = 'jadi' returning id""",
                         (f"animasi-{a['id']}", f"Animasi: {a['topik'][:80]}", a["akun"], Jsonb({"copy_1": n["judul"]}), caption(n), f"animasi-{body.file}", body.file, body.durasi)).fetchone()
        conn.execute("update animasi set status = 'jadi', video_id = %s, waktu = %s, tinjauan = %s, revisi = null, tahap = '', persen = 100 where id = %s",
                     (v["id"], Jsonb(body.waktu), Jsonb(body.tinjauan) if body.tinjauan else None, body.id))
        return v

    @r.post("/gagal")
    def gagal(body: Gagal, conn: Db):
        conn.execute("update animasi set gagal_di = status, status = 'gagal', pesan = %s where id = %s and status in ('menulis','membuat')", (body.pesan, body.id))
        return {"ok": True}

    return r
