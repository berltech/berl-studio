"""Alat tiga agent setelah konten jadi: Desainer membuat gambar, Uploader menyusun jadwal, Evaluator membaca hasil tayang."""
import io
import json
import re
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from mcp.server.fastmcp import Image as GambarMcp
from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel, Field, StringConstraints

from . import performa

WIB = ZoneInfo("Asia/Jakarta")
HURUF = ("Outfit", "Fraunces", "Plus Jakarta Sans", "Bricolage Grotesque", "Caveat", "Italiana", "Young Serif")
UKURAN = {"feed": (1080, 1350), "kotak": (1080, 1080), "story": (1080, 1920), "banner": (1600, 800)}
JEDA = timedelta(hours=2)
JUDUL_PRODUK = re.compile(r"[A-Za-z0-9 ]{3,29}")
EMOJI = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]")
Teks = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
TERLARANG = re.compile(r"<\s*/?\s*(script|iframe|object|embed|form|input|link|meta|base|video|audio|html|head|body)\b|\son\w+\s*=|javascript:|@import|https?://|data:", re.I)


def jpeg(im, sisi=1100):
    im = im.convert("RGB")
    im.thumbnail((sisi, sisi))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=84)
    return GambarMcp(data=out.getvalue(), format="jpeg")


def pasang(pool, layanan, tanpa_pisah_panjang, ambil, kabari, dasar: Path, alamat: str):
    desainer, uploader, evaluator = layanan("desainer"), layanan("uploader"), layanan("evaluator")

    # Desainer

    def tugas_desainer(conn):
        p = ambil(conn, "permintaan_gambar", "status = 'antre'")
        if not p:
            return None
        w, h = UKURAN[p["ukuran"]]
        lama = conn.execute("select id, html, judul, caption, alasan from gambar where id = %s", (p["dari_gambar"],)).fetchone() if p["dari_gambar"] else None
        nilai = lambda status, n: [{"judul": x["judul"], "teks": x["teks"][:200], "alasan": x["alasan"]} for x in conn.execute(
            "select judul, teks, alasan from gambar where status = %s order by id desc limit %s", (status, n))]
        return {"permintaan_id": p["id"], "brand": p["brand"], "produk": p["produk"] or "Pilih sendiri yang cocok dengan arahan", "ukuran": f"{p['ukuran']}, {w} x {h} piksel",
                "jumlah": p["jumlah"], "arahan_pemilik": p["arahan"] or "Tidak ada arahan khusus.",
                **({"revisi_dari": {**lama, "catatan_pemilik": lama["alasan"]}} if lama else {}),
                "foto_brand_ini": conn.execute("select id nomor, nama, lebar, tinggi from foto_produk where brand = %s and aktif order by nama", (p["brand"],)).fetchall(),
                "aset": sorted(f.stem for f in (dasar / "foto" / "aset").glob("*.png")), "huruf": HURUF,
                "disetujui_pemilik": nilai("disetujui", 12), "ditolak_pemilik": nilai("ditolak", 20)}

    @desainer.tool()
    def lihat_foto(nomor: Annotated[list[int], Field(min_length=1, max_length=6)]) -> GambarMcp:
        """Melihat foto produk asli berlatar bening. Nomornya tertulis di atas tiap foto."""
        with pool.connection() as conn:
            rows = conn.execute("select id, nama, file from foto_produk where id = any(%s) order by id", (nomor,)).fetchall()
        if not rows:
            raise ValueError("Foto tidak ada.")
        o = Image.new("RGB", (400 * min(3, len(rows)), 440 * ((len(rows) + 2) // 3)), (205, 212, 216))
        d, f = ImageDraw.Draw(o), ImageFont.truetype(str(Path(__file__).parent / "outfit.ttf"), 20)
        for i, x in enumerate(rows):
            g, (a, b) = Image.open(dasar / "foto" / x["file"]).convert("RGBA"), (i % 3 * 400, i // 3 * 440)
            g.thumbnail((380, 390))
            o.paste(g, (a + 10, b + 40), g)
            d.text((a + 10, b + 8), f"{x['id']}: {x['nama']}"[:38], fill="black", font=f)
        return jpeg(o, 1200)

    @desainer.tool()
    def coba_desain(permintaan_id: int, html: Annotated[str, Field(min_length=80, max_length=30000, description="Isi body saja: satu tag style lalu elemennya. Foto: <img src=\"foto/12\">, aset: <img src=\"aset/logo-emas\">")]) -> list:
        """Menggambar rancangan dan mengembalikan hasilnya sebagai gambar beserta masalah yang ditemukan. Lihat gambarnya, perbaiki, lalu coba lagi."""
        if m := TERLARANG.search(html):
            raise ValueError(f"Tidak boleh memakai {m[0].strip()!r}. Hanya HTML, CSS, dan SVG di dalam halaman.")
        tanpa_pisah_panjang(html)
        if EMOJI.search(html):
            raise ValueError("Jangan pakai emoji.")
        with pool.connection() as conn:
            p = conn.execute("select * from permintaan_gambar where id = %s for update", (permintaan_id,)).fetchone()
            if not p or p["status"] != "antre":
                raise ValueError(f"Permintaan {permintaan_id} tidak sedang dikerjakan.")
            if conn.execute("select count(*) n from gambar where permintaan_id = %s", (permintaan_id,)).fetchone()["n"] >= p["jumlah"] * 5 + 3:
                raise ValueError("Batas percobaan habis. Kirim rancangan terbaik yang sudah ada.")
            gid = conn.execute("insert into gambar (permintaan_id, html) values (%s, %s) returning id", (permintaan_id, html)).fetchone()["id"]
        for _ in range(100):
            time.sleep(0.5)
            with pool.connection() as conn:
                g = conn.execute("select status, masalah, file from gambar where id = %s", (gid,)).fetchone()
            if g["status"] != "render":
                break
        else:
            raise ValueError("Mesin gambar sedang sibuk. Coba lagi.")
        catatan = json.dumps({"gambar_id": gid, "masalah": g["masalah"] or "Tidak ada masalah teknis. Nilai sendiri tampilannya."}, ensure_ascii=False)
        return [catatan] if g["status"] == "gagal" else [catatan, jpeg(Image.open(dasar / "gambar-jadi" / g["file"]))]

    @desainer.tool()
    def kirim_desain(gambar_id: int, judul: Annotated[Teks, Field(max_length=80, description="Nama pendek untuk pemilik")],
                     caption: Annotated[Teks, Field(max_length=1500)], klaim: Annotated[str, Field(max_length=600, description="Tiap klaim atau angka di gambar beserta catatan vault asalnya. Kosongkan bila tidak ada")] = "") -> dict:
        """Mengirim rancangan yang sudah dicoba ke pemilik. Hanya yang tidak punya masalah teknis yang diterima."""
        tanpa_pisah_panjang(judul, caption, klaim)
        with pool.connection() as conn:
            g = conn.execute("""select g.*, p.jumlah, p.brand, p.status minta from gambar g join permintaan_gambar p on p.id = g.permintaan_id
                                where g.id = %s for update of p""", (gambar_id,)).fetchone()
            if not g or g["status"] != "coba" or g["minta"] != "antre":
                raise ValueError(f"Gambar {gambar_id} tidak bisa dikirim.")
            if g["masalah"]:
                raise ValueError("Masih ada masalah: " + "; ".join(g["masalah"]))
            if re.search(r"\d", g["teks"]) and not klaim:
                raise ValueError("Ada angka di gambar. Tulis asalnya di klaim, atau hapus angkanya.")
            conn.execute("update gambar set status = 'menunggu', judul = %s, caption = %s, klaim = %s where id = %s", (judul, caption, klaim, gambar_id))
            n = conn.execute("select count(*) n from gambar where permintaan_id = %s and status = 'menunggu'", (g["permintaan_id"],)).fetchone()["n"]
            if selesai := n >= g["jumlah"]:
                conn.execute("update permintaan_gambar set status = 'jadi' where id = %s", (g["permintaan_id"],))
        if selesai and g["brand"] != "UJI":
            kabari(f"{n} gambar {g['brand']} siap ditinjau.\n\n{alamat}/#/gambar")
        return {"terkirim": n, "diminta": g["jumlah"]}

    # Uploader

    def tugas_uploader(conn):
        conn.execute("update posting set status = 'macet', pesan = 'Agent belum berhasil menyusun jadwalnya' where status = 'antre' and percobaan >= 3")
        rows = conn.execute("""update posting set percobaan = percobaan + 1 where id in (select id from posting where status = 'antre'
            and akun_id = (select akun_id from posting where status = 'antre' order by id limit 1) order by id limit 10 for update skip locked) returning *""").fetchall()
        if not rows:
            return None
        a = conn.execute("select * from akun_sosmed where id = %s", (rows[0]["akun_id"],)).fetchone()
        return {"sekarang": datetime.now(WIB).strftime("%Y-%m-%d %H:%M %A"),
                "akun": {k: a[k] for k in ("nama", "platform", "brand", "gaya", "jam", "per_hari")} | {"biasanya_kerkun": a["kerkun"]},
                "konten": [{"posting_id": x["id"], "isi": x["isi"], "caption_bawaan": x["caption"], "catatan_pemilik": x["catatan"]} for x in sorted(rows, key=lambda x: x["id"])],
                "jadwal_terisi": [x["jadwal"].astimezone(WIB).strftime("%Y-%m-%d %H:%M") for x in conn.execute(
                    "select jadwal from posting where akun_id = %s and jadwal > now() - interval '1 day' and status in ('menunggu', 'terjadwal', 'terkirim', 'tayang') order by jadwal", (a["id"],))],
                "caption_terakhir_brand_ini": [x["caption"] for x in conn.execute("""select p.caption from posting p join akun_sosmed s on s.id = p.akun_id
                    where s.brand = %s and p.caption <> '' order by p.id desc limit 30""", (a["brand"],))],
                "ditolak_pemilik": conn.execute("select caption, pesan alasan from posting where status = 'ditolak' and pesan is not null order by id desc limit 15").fetchall(),
                "hasil_tayang": performa.contoh(conn, a["brand"], 6),
                "upload_otomatis": {"produk": [{"produk_id": x["produk_id"], "nama": x["nama"]} for x in conn.execute("select produk_id, nama from produk_shop where akun_id = %s and aktif order by nama limit 300", (a["id"],))]}
                if a["platform"] == "tiktok" and terhubung(conn, a["id"]) else "Akun ini belum terhubung. Pemilik mengupload sendiri lewat Telegram."}

    def terhubung(conn, akun_id):
        return bool(conn.execute("select 1 from sambungan_tiktok where akun_id = %s and status = 'aktif'", (akun_id,)).fetchone())

    @uploader.tool()
    def cari_musik(kata: Annotated[Teks, Field(max_length=60, description="Kata kunci bahasa Inggris atau Indonesia, misalnya chill acoustic atau ceria")]) -> list[dict]:
        """Mencari musik TikTok yang boleh dipakai untuk jualan. Hanya untuk akun yang terhubung. Menyertakan berapa kali musik itu dipakai 30 hari terakhir."""
        with pool.connection() as conn:
            if conn.execute("select count(*) n from cari_musik where dibuat > now() - interval '1 hour'").fetchone()["n"] >= 60:
                raise ValueError("Pencarian musik terlalu sering. Pakai hasil yang sudah ada.")
            cid = conn.execute("insert into cari_musik (kata) values (%s) returning id", (kata,)).fetchone()["id"]
        for _ in range(80):
            time.sleep(0.5)
            with pool.connection() as conn:
                c = conn.execute("select * from cari_musik where id = %s", (cid,)).fetchone()
                if c["selesai"]:
                    if c["pesan"]:
                        raise ValueError(c["pesan"])
                    return conn.execute("""select m.id musik_id, m.judul, m.penyanyi, m.durasi detik, (select count(*) from posting p where p.musik_id = m.id and p.dibuat > now() - interval '30 days' and p.status not in ('ditolak', 'batal')) dipakai
                        from musik m where m.id = any(%s) order by array_position(%s::text[], m.id)""", (c["hasil"], c["hasil"])).fetchall()
        raise ValueError("Pencarian musik sedang lambat. Coba lagi.")

    def cek_otomatis(conn, x, r):
        """Syarat tambahan untuk video kerkun di akun yang terhubung, karena diupload tanpa disentuh orang."""
        if not (x["platform"] == "tiktok" and x["video_id"] and r.kerkun and terhubung(conn, x["akun_id"])):
            return None, "", None
        if not r.produk_id or not conn.execute("select 1 from produk_shop where akun_id = %s and produk_id = %s and aktif", (x["akun_id"], r.produk_id)).fetchone():
            raise ValueError("Isi produk_id dari daftar upload_otomatis. Kalau produknya tidak ada di sana, simpan dengan kerkun false.")
        if not JUDUL_PRODUK.fullmatch(r.judul_produk):
            raise ValueError("judul_produk 3 sampai 29 huruf, hanya huruf, angka, dan spasi.")
        if x["isi"].get("jenis") == "animasi":
            if r.musik_id:
                raise ValueError("Video animasi sudah punya suara. Musik akan menimpa naratornya, jadi kosongkan musik_id.")
        elif r.musik_id and not conn.execute("select 1 from musik where id = %s", (r.musik_id,)).fetchone():
            raise ValueError("musik_id harus dari hasil cari_musik.")
        elif not r.musik_id:
            # Kalau pencarian musiknya sendiri yang gagal, videonya tetap boleh jalan tanpa musik.
            c = conn.execute("select count(*) n, count(*) filter (where hasil <> '{}') ada from cari_musik where selesai > now() - interval '1 hour'").fetchone()
            if not c["n"] or c["ada"]:
                raise ValueError("Video ini tanpa suara. Isi musik_id dari hasil cari_musik.")
        return r.produk_id, r.judul_produk, r.musik_id or None

    class Rencana(BaseModel):
        posting_id: int
        waktu: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$", description="Waktu Jakarta, contoh 2026-12-29 19:00")]
        caption: Annotated[Teks, Field(max_length=1500)]
        hashtag: Annotated[list[Annotated[Teks, Field(max_length=40)]], Field(min_length=1, max_length=5)]
        kerkun: Annotated[bool, Field(description="TikTok saja: video dipasangi keranjang kuning")] = False
        sound: Annotated[str, Field(max_length=160, description="Jenis musik yang cocok untuk dipilih saat upload. Jangan menyebut judul lagu yang belum dicek")] = ""
        produk_id: Annotated[str, Field(max_length=40, description="Akun terhubung dan kerkun: produk dari upload_otomatis")] = ""
        judul_produk: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] = Field("", description="Nama pendek di keranjang, 3 sampai 29 huruf, tanpa tanda baca")
        musik_id: Annotated[str, Field(max_length=40, description="Akun terhubung dan kerkun: dari cari_musik. Kosongkan untuk video animasi")] = ""
        alasan: Annotated[Teks, Field(max_length=300, description="Kenapa jam dan caption ini, satu kalimat")]

    @uploader.tool()
    def simpan_jadwal(rencana: Annotated[list[Rencana], Field(min_length=1, max_length=10)]) -> dict:
        """Mengajukan jadwal dan caption ke pemilik. Yang melanggar aturan akun dikembalikan beserta alasannya."""
        tersimpan, ditolak = [], []
        with pool.connection() as conn:
            conn.execute("select pg_advisory_xact_lock(74)")
            for r in rencana:
                try:
                    x = conn.execute("""select p.*, a.platform, a.per_hari, a.brand, a.otomatis from posting p join akun_sosmed a on a.id = p.akun_id where p.id = %s for update of p""", (r.posting_id,)).fetchone()
                    if not x or x["status"] != "antre":
                        raise ValueError("Posting ini tidak sedang menunggu jadwal.")
                    tanpa_pisah_panjang(r.caption, r.sound, r.alasan)
                    if re.search(r"https?://|www\.", r.caption):
                        raise ValueError("Caption tidak boleh berisi link.")
                    if "#" in r.caption:
                        raise ValueError("Taruh hashtag di kolom hashtag, bukan di caption.")
                    try:
                        waktu = datetime.strptime(r.waktu, "%Y-%m-%d %H:%M").replace(tzinfo=WIB)
                    except ValueError:
                        raise ValueError("Tanggal atau jamnya tidak ada.") from None
                    kini = datetime.now(WIB)
                    if not kini + timedelta(minutes=15) <= waktu <= kini + timedelta(days=21):
                        raise ValueError("Waktu harus antara 15 menit sampai 21 hari dari sekarang.")
                    hari = conn.execute("""select jadwal from posting where akun_id = %s and id <> %s and status in ('menunggu', 'terjadwal', 'terkirim', 'tayang')
                        and jadwal between %s and %s""", (x["akun_id"], x["id"], waktu - timedelta(days=1), waktu + timedelta(days=1))).fetchall()
                    if any(abs(j["jadwal"] - waktu) < JEDA for j in hari):
                        raise ValueError("Terlalu dekat dengan posting lain di akun ini. Jaraknya minimal 2 jam.")
                    if sum(j["jadwal"].astimezone(WIB).date() == waktu.date() for j in hari) >= x["per_hari"]:
                        raise ValueError(f"Hari itu sudah penuh. Akun ini maksimal {x['per_hari']} posting per hari.")
                    mirip = conn.execute("""select caption from posting where id <> %s and caption <> '' and dibuat > now() - interval '60 days' and status not in ('antre', 'ditolak', 'batal', 'macet')
                        and similarity(caption, %s) > 0.6 limit 1""", (x["id"], r.caption)).fetchone()
                    if mirip:
                        raise ValueError(f"Caption terlalu mirip dengan yang sudah ada: {mirip['caption'][:80]}")
                    produk_id, judul_produk, musik_id = cek_otomatis(conn, x, r)
                except ValueError as e:
                    ditolak.append({"posting_id": r.posting_id, "alasan": str(e)})
                    continue
                conn.execute("""update posting set status = %s, percobaan = 0, jadwal = %s, caption = %s, hashtag = %s, kerkun = %s, sound = %s, alasan_agent = %s, produk_id = %s, judul_produk = %s, musik_id = %s where id = %s""",
                             ("terjadwal" if x["otomatis"] else "menunggu", waktu, r.caption, ["#" + re.sub(r"[^\w]", "", h) for h in r.hashtag], r.kerkun and x["platform"] == "tiktok", r.sound, r.alasan, produk_id, judul_produk, musik_id, x["id"]))
                tersimpan.append((x["id"], x["brand"], x["otomatis"]))
            sisa = conn.execute("select count(*) n from posting where status = 'antre'").fetchone()["n"]
        if tersimpan and not sisa and tersimpan[0][1] != "UJI":
            kabari((f"{len(tersimpan)} konten dijadwalkan otomatis. Kalau ada yang tidak cocok, batalkan sebelum jamnya." if all(o for *_, o in tersimpan) else "Jadwal posting siap kamu setujui.") + f"\n\n{alamat}/#/jadwal")
        return {"tersimpan": [i for i, *_ in tersimpan], "ditolak": ditolak}

    # Evaluator

    SIAP = "p.hasil in ('winning', 'tidak') and p.dievaluasi is null and p.coba_evaluasi < 3"

    def tugas_evaluator(conn):
        rows = conn.execute(f"""update posting set coba_evaluasi = coba_evaluasi + 1 where id in (select id from posting p where {SIAP} order by p.tayang limit 12 for update skip locked) returning id""").fetchall()
        if not rows:
            return None
        q = f"""select p.*, a.nama akun, a.brand, {performa.KELOMPOK} kelompok from posting p join akun_sosmed a on a.id = p.akun_id where p.id = any(%s) order by p.id"""
        isi = conn.execute(q, ([x["id"] for x in rows],)).fetchall()
        harian = conn.execute("select posting_id, waktu, views, suka, komentar, bagi, simpan from pengukuran where posting_id = any(%s) order by waktu", ([x["id"] for x in rows],)).fetchall()
        return {"batas_winning": f"{performa.BATAS} kali median akun itu sendiri di kelompok yang sama", "posting": [performa.ringkas(x) | {"perkembangan": [
            {k: v for k, v in dict(jam_setelah_tayang=round((h["waktu"] - x["tayang"]).total_seconds() / 3600), views=h["views"], suka=h["suka"], komentar=h["komentar"], bagi=h["bagi"], simpan=h["simpan"]).items() if v is not None}
            for h in harian if h["posting_id"] == x["id"]]} for x in isi], "pembanding": performa.contoh(conn, None, 8)}

    @evaluator.tool()
    def bandingkan(menurut: Literal["produk", "gaya", "jenis", "jam", "akun"], kelompok: Literal["Instagram", "TikTok kerkun", "TikTok non-kerkun"], hari: Annotated[int, Field(ge=7, le=365)] = 90) -> list[dict]:
        """Rata-rata kekuatan konten (views hari ketiga dibagi median akunnya) menurut satu pembeda, dihitung sistem. 1 berarti sama dengan biasanya."""
        kolom = {"produk": "coalesce(p.isi->>'produk', 'tanpa produk')", "gaya": "coalesce(p.isi->>'gaya', 'tidak ada')", "jenis": "coalesce(p.isi->>'jenis', 'lain')",
                 "jam": "to_char(p.tayang at time zone 'Asia/Jakarta', 'HH24')", "akun": "a.nama"}[menurut]
        with pool.connection() as conn:
            return conn.execute(f"""select {kolom} nilai, count(*) jumlah_posting, count(*) filter (where p.hasil = 'winning') winning, round(avg(p.views_h3::numeric / greatest(p.median, 1)), 2)::float kekuatan
                from posting p join akun_sosmed a on a.id = p.akun_id where p.hasil in ('winning', 'tidak') and {performa.KELOMPOK} = %s and p.tayang > now() - make_interval(days => %s)
                group by 1 order by 4 desc limit 30""", (kelompok, hari)).fetchall()

    class Evaluasi(BaseModel):
        posting_id: int
        sebab: Annotated[Teks, Field(min_length=20, max_length=500, description="Dugaan paling kuat kenapa hasilnya begini, berdasar data yang terlihat")]
        berikutnya: Annotated[Teks, Field(min_length=10, max_length=300, description="Satu hal yang bisa diulang atau diuji di konten berikutnya")]

    @evaluator.tool()
    def simpan_evaluasi(evaluasi: Annotated[list[Evaluasi], Field(min_length=1, max_length=12)]) -> dict:
        """Menyimpan evaluasi tiap posting. Tampil ke pemilik dan dibaca agent Riset, Copywriter, Copy, dan Uploader."""
        n = 0
        with pool.connection() as conn:
            for e in evaluasi:
                tanpa_pisah_panjang(e.sebab, e.berikutnya)
                n += conn.execute("update posting set evaluasi = %s, dievaluasi = now() where id = %s and hasil in ('winning', 'tidak')", (f"{e.sebab}\nBerikutnya: {e.berikutnya}", e.posting_id)).rowcount
            uji = conn.execute("select bool_and(a.brand = 'UJI') u from posting p join akun_sosmed a on a.id = p.akun_id where p.id = any(%s)", ([e.posting_id for e in evaluasi],)).fetchone()["u"]
        if not n:
            raise ValueError("Tidak ada posting yang cocok.")
        if not uji:
            kabari(f"{n} konten selesai dievaluasi.\n\n{alamat}/#/evaluasi")
        return {"dievaluasi": n}

    return {"desainer": (desainer, tugas_desainer), "uploader": (uploader, tugas_uploader), "evaluator": (evaluator, tugas_evaluator)}
