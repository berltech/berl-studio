"""Jalur konten: Riset menyimpan ide, Copywriter menulis naskah, Checker memeriksa, pemilik memutuskan di dashboard.

Tiap agent punya alamat dan token sendiri dan hanya melihat alat untuk tugasnya. Batas dan aturan dipaksa di sini.
"""
import hmac
import html
import io
import json
import logging
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

import uvicorn
from mcp.server.fastmcp import FastMCP, Image as GambarMcp
from mcp.server.transport_security import TransportSecuritySettings
from PIL import Image, ImageDraw
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field, StringConstraints
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from . import cerita, konten_terbit, konten_tiktok, performa, render

log = logging.getLogger("uvicorn.error")
pool = ConnectionPool(os.environ["KONTEN_DATABASE_URL"], min_size=1, max_size=4, open=False, kwargs={"row_factory": dict_row})
MAKS_IDE, MAKS_NASKAH = int(os.environ.get("MAKS_IDE", 8)), int(os.environ.get("MAKS_NASKAH", 8))
MAKS_PUTARAN = 2
DASHBOARD = os.environ.get("DASHBOARD_URL", "http://100.74.58.107:8090")

Teks = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def layanan(nama):
    return FastMCP(nama, stateless_http=True, json_response=True,
                   transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))


riset, copywriter, checker = layanan("konten-riset"), layanan("konten-copywriter"), layanan("konten-checker")
copy_layar, kurator = layanan("copy-layar"), layanan("kurator")
PRODUKSI = Path(os.environ.get("PRODUKSI", "/produksi"))


def tanpa_pisah_panjang(*texts):
    if any("\u2014" in (t or "") for t in texts):
        raise ValueError("Jangan pakai tanda pisah panjang. Ganti dengan koma atau titik.")


def keputusan_terakhir(conn, brand=None, n=12):
    return conn.execute("""select brand, produk, format, hook, status keputusan, alasan from naskah
                           where status in ('disetujui', 'ditolak') and (%(b)s::text is null or brand = %(b)s)
                           order by diputuskan desc limit %(n)s""", {"b": brand, "n": n}).fetchall()


# Riset

@riset.tool()
def tren_google_indonesia() -> list[dict]:
    """Pencarian yang sedang naik di Google Indonesia hari ini, beserta perkiraan trafik dan beritanya."""
    req = urllib.request.Request("https://trends.google.com/trending/rss?geo=ID", headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        root = ET.fromstring(r.read(2_000_000))
    ht = "{https://trends.google.com/trending/rss}"
    return [{"pencarian": i.findtext("title"), "trafik": i.findtext(f"{ht}approx_traffic"), "waktu": i.findtext("pubDate"),
             "berita": [{"judul": html.unescape(n.findtext(f"{ht}news_item_title") or ""), "link": n.findtext(f"{ht}news_item_url")}
                        for n in i.findall(f"{ht}news_item")[:2]]} for i in root.iter("item")][:25]


@riset.tool()
def hasil_konten_sebelumnya() -> dict:
    """Keputusan pemilik atas naskah terakhir, dan performa konten yang sudah tayang bila ada."""
    with pool.connection() as conn:
        return {"keputusan_pemilik": keputusan_terakhir(conn, n=25), "performa_tayang": performa.contoh(conn, n=15)}


@riset.tool()
def daftar_ide_terakhir() -> list[dict]:
    """Ide 14 hari terakhir. Baca dulu supaya tidak mengulang."""
    with pool.connection() as conn:
        return conn.execute("""select id, brand, produk, judul, sumber, status from ide where dibuat > now() - interval '14 days'
                               order by id desc limit 80""").fetchall()


@riset.tool()
def simpan_ide(brand: Annotated[Teks, Field(max_length=60)], judul: Annotated[Teks, Field(min_length=8, max_length=140)],
               sudut: Annotated[Teks, Field(min_length=20, max_length=600, description="Sudut pandang dan alasan orang berhenti scroll")],
               sumber: Literal["umum", "viral", "hasil"],
               bukti: Annotated[Teks, Field(min_length=20, max_length=800, description="Apa yang ditemukan, angka bila ada, dan tanggalnya")],
               link: Annotated[str, Field(max_length=500)] = "", produk: Annotated[str, Field(max_length=120)] = "") -> dict:
    """Menyimpan satu ide untuk Copywriter. Ide viral wajib punya link yang benar-benar dibuka."""
    tanpa_pisah_panjang(judul, sudut)
    if sumber == "viral" and not re.match(r"https?://\S+\.\S+", link):
        raise ValueError("Ide viral wajib menyertakan link sumbernya.")
    with pool.connection() as conn:
        conn.execute("select pg_advisory_xact_lock(72)")
        if conn.execute("select count(*) n from ide where dibuat > now() - interval '20 hours'").fetchone()["n"] >= MAKS_IDE:
            raise ValueError(f"Batas {MAKS_IDE} ide per hari sudah tercapai. Berhenti di sini.")
        mirip = conn.execute("""select id, judul, similarity(judul, %s) s from ide where dibuat > now() - interval '60 days'
                                order by 3 desc limit 1""", (judul,)).fetchone()
        if mirip and mirip["s"] > 0.6:
            raise ValueError(f"Terlalu mirip dengan ide {mirip['id']}: {mirip['judul']}")
        r = conn.execute("""insert into ide (brand, judul, sudut, sumber, bukti, link, produk)
                            values (%s, %s, %s, %s, %s, nullif(%s, ''), nullif(%s, '')) returning id""",
                         (brand, judul, sudut, sumber, bukti, link, produk)).fetchone()
    return {"ide": r["id"]}


# Copywriter

class Adegan(BaseModel):
    detik: Annotated[str, Field(pattern=r"^\d{1,3}-\d{1,3}$", description="Contoh 0-3")]
    visual: Annotated[Teks, Field(max_length=300, description="Gambar atau footage yang dibutuhkan")]
    teks_layar: Annotated[str, Field(max_length=120)] = ""
    suara: Annotated[str, Field(max_length=500, description="Kalimat yang diucapkan")] = ""


class Varian(BaseModel):
    hook: Annotated[Teks, Field(max_length=120)]
    caption: Annotated[Teks, Field(max_length=1500)]


class Naskah(BaseModel):
    produk: Annotated[Teks, Field(max_length=120)]
    topik: Annotated[Teks, Field(max_length=80)]
    platform: Literal["tiktok", "instagram", "keduanya"]
    format: Literal["footage", "edukasi", "banner", "carousel"]
    kerkun: Annotated[bool, Field(description="Video TikTok memakai keranjang kuning atau tidak")]
    hook: Annotated[Teks, Field(max_length=120)]
    adegan: Annotated[list[Adegan], Field(min_length=1, max_length=12)]
    caption: Annotated[Teks, Field(max_length=1500)]
    hashtag: Annotated[list[Annotated[Teks, Field(max_length=40)]], Field(max_length=6)]
    varian: Annotated[list[Varian], Field(min_length=2, max_length=4, description="Versi berbeda untuk akun lain")]

    def periksa(self):
        tanpa_pisah_panjang(self.model_dump_json())
        akhir = 0
        for a in self.adegan:
            mulai, selesai = map(int, a.detik.split("-"))
            if mulai != akhir or selesai <= mulai:
                raise ValueError(f"Waktu adegan {a.detik} tidak menyambung dari detik {akhir}.")
            akhir = selesai
        if self.format in ("footage", "edukasi") and not 8 <= akhir <= 90:
            raise ValueError(f"Durasi video {akhir} detik. Harus 8 sampai 90 detik.")
        hooks = [self.hook.lower(), *(v.hook.lower() for v in self.varian)]
        if len(set(hooks)) < len(hooks):
            raise ValueError("Hook utama dan hook varian harus berbeda semua.")
        return akhir


def tulis_naskah(conn, n: Naskah, naskah_id=None, ide=None):
    durasi = n.periksa()
    nilai = dict(produk=n.produk, topik=n.topik, platform=n.platform, format=n.format, durasi=durasi, kerkun=n.kerkun, hook=n.hook,
                 adegan=Jsonb([a.model_dump() for a in n.adegan]), caption=n.caption,
                 hashtag=["#" + h.lstrip("#").replace(" ", "") for h in n.hashtag], varian=Jsonb([v.model_dump() for v in n.varian]))
    if naskah_id:
        conn.execute(f"""update naskah set {', '.join(f'{k} = %({k})s' for k in nilai)}, status = 'diperiksa', putaran = putaran + 1,
                         percobaan = 0 where id = %(id)s""", {**nilai, "id": naskah_id})
        return naskah_id
    nilai |= {"ide_id": ide["id"], "brand": ide["brand"]}
    return conn.execute(f"insert into naskah ({', '.join(nilai)}) values ({', '.join(f'%({k})s' for k in nilai)}) returning id",
                        nilai).fetchone()["id"]


@copywriter.tool()
def simpan_naskah(ide_id: int, naskah: Naskah) -> dict:
    """Menyimpan naskah baru untuk ide yang sedang dikerjakan."""
    with pool.connection() as conn:
        ide = conn.execute("select * from ide where id = %s for update", (ide_id,)).fetchone()
        if not ide or ide["status"] != "baru":
            raise ValueError(f"Ide {ide_id} tidak tersedia.")
        nid = tulis_naskah(conn, naskah, ide=ide)
        conn.execute("update ide set status = 'dipakai' where id = %s", (ide_id,))
    return {"naskah": nid, "status": "dikirim ke Checker"}


@copywriter.tool()
def kirim_revisi(naskah_id: int, naskah: Naskah) -> dict:
    """Mengirim versi perbaikan setelah Checker meminta revisi."""
    with pool.connection() as conn:
        lama = conn.execute("select status from naskah where id = %s for update", (naskah_id,)).fetchone()
        if not lama or lama["status"] != "revisi":
            raise ValueError(f"Naskah {naskah_id} tidak sedang menunggu revisi.")
        tulis_naskah(conn, naskah, naskah_id=naskah_id)
    return {"naskah": naskah_id, "status": "dikirim ulang ke Checker"}


def isi_naskah(n):
    return {k: n[k] for k in ("id", "brand", "produk", "topik", "platform", "format", "durasi", "kerkun", "hook", "adegan", "caption",
                              "hashtag", "varian")}


def ambil(conn, tabel, syarat):
    """Mengambil satu tugas. Tugas yang gagal tiga kali ditandai macet supaya tidak menghabiskan biaya AI tanpa henti."""
    conn.execute(f"update {tabel} set status = 'macet' where {syarat} and percobaan >= 3")
    return conn.execute(f"""update {tabel} set percobaan = percobaan + 1 where id = (
        select id from {tabel} where {syarat} order by id limit 1 for update skip locked) returning *""").fetchone()


def tugas_copywriter(conn):
    n = ambil(conn, "naskah", "status = 'revisi'")
    if n:
        ide = conn.execute("select * from ide where id = %s", (n["ide_id"],)).fetchone()
        return {"jenis": "revisi", "naskah_id": n["id"], "catatan_checker": n["catatan_checker"], "naskah_lama": isi_naskah(n),
                "ide": {k: ide[k] for k in ("judul", "sudut", "bukti", "link")}, "keputusan_pemilik": keputusan_terakhir(conn, n["brand"])}
    if conn.execute("select count(*) n from naskah where dibuat > now() - interval '20 hours'").fetchone()["n"] >= MAKS_NASKAH:
        return None
    ide = ambil(conn, "ide", "status = 'baru'")
    return ide and {"jenis": "baru", "ide": {k: ide[k] for k in ("id", "brand", "produk", "judul", "sudut", "sumber", "bukti", "link")},
                    "performa_tayang": performa.contoh(conn, ide["brand"], 6),
                    "hook_yang_sudah_dipakai": [r["hook"] for r in conn.execute(
                        "select hook from naskah where brand = %s order by id desc limit 25", (ide["brand"],))],
                    "keputusan_pemilik": keputusan_terakhir(conn, ide["brand"])}


# Checker

def tugas_checker(conn):
    n = ambil(conn, "naskah", "status = 'diperiksa'")
    if not n:
        return None
    ide = conn.execute("select * from ide where id = %s", (n["ide_id"],)).fetchone()
    mirip = conn.execute("""select id, hook, round(greatest(similarity(hook, %s), similarity(caption, %s))::numeric, 2)::float kemiripan
                            from naskah where id <> %s and status <> 'macet' order by 3 desc limit 3""", (n["hook"], n["caption"], n["id"])).fetchall()
    sebelumnya = conn.execute("select temuan from pemeriksaan where naskah_id = %s order by id", (n["id"],)).fetchall()
    return {"naskah": isi_naskah(n), "putaran_revisi": n["putaran"], "temuan_sebelumnya": [t["temuan"] for t in sebelumnya],
            "ide": {k: ide[k] for k in ("judul", "sudut", "sumber", "bukti", "link")}, "naskah_paling_mirip": mirip,
            "keputusan_pemilik": keputusan_terakhir(conn, n["brand"])}


@checker.tool()
def beri_hasil(naskah_id: int, hasil: Literal["lolos", "revisi"],
               temuan: Annotated[Teks, Field(min_length=5, max_length=1500, description="Masalah dan cara memperbaikinya, atau alasan lolos")]) -> dict:
    """Mencatat hasil pemeriksaan. Naskah yang sudah dua kali direvisi diteruskan ke pemilik beserta temuannya."""
    with pool.connection() as conn:
        n = conn.execute("select * from naskah where id = %s for update", (naskah_id,)).fetchone()
        if not n or n["status"] != "diperiksa":
            raise ValueError(f"Naskah {naskah_id} tidak sedang diperiksa.")
        conn.execute("insert into pemeriksaan (naskah_id, hasil, temuan, isi) values (%s, %s, %s, %s)",
                     (naskah_id, hasil, temuan, Jsonb(isi_naskah(n))))
        status = "revisi" if hasil == "revisi" and n["putaran"] < MAKS_PUTARAN else "menunggu"
        conn.execute("update naskah set status = %s, percobaan = 0, catatan_checker = %s, lolos_checker = %s where id = %s",
                     (status, temuan, hasil == "lolos", naskah_id))
    if status == "menunggu" and n["brand"] != "UJI":
        kabari(f"Naskah {naskah_id} siap ditinjau ({n['brand']}, {n['format']}).\n\n{n['hook']}\n\n{DASHBOARD}/#/naskah")
    return {"naskah": naskah_id, "status": status}


# Copy layar: kalimat pendek yang ditempel di video

class AdeganCopy(BaseModel):
    adegan: Annotated[str, Field(max_length=40, description="Kode persis dari adegan_tersedia")]
    teks: Annotated[Teks, Field(max_length=110, description="Kalimat tentang gambar di adegan itu, paling banyak 8 kata")]


class CopyVideo(BaseModel):
    alur: Annotated[list[AdeganCopy], Field(max_length=6, description="Hanya template 3: 3 sampai 6 adegan berurutan, masing-masing dengan teksnya")] = []
    copy_1: Annotated[str, Field(max_length=110, description="Template 1: satu-satunya copy. Template 2: copy sisi kiri. Template 3: kosongkan, pakai alur")] = ""
    copy_2: Annotated[str, Field(max_length=90, description="Hanya template 2: copy sisi kanan")] = ""
    produk_1: Annotated[str, Field(max_length=120, description="Hanya template 2: nama produk sisi kiri, dipisah titik koma")] = ""
    produk_2: Annotated[str, Field(max_length=120, description="Hanya template 2: nama produk sisi kanan, dipisah titik koma")] = ""
    sudut: Annotated[Teks, Field(max_length=120, description="Kenapa orang berhenti scroll, satu kalimat")]


def tugas_copy_layar(conn):
    p = ambil(conn, "permintaan_copy", "status = 'antre'")
    if not p:
        return None
    contoh = lambda syarat, n: conn.execute(f"select isi, sudut, alasan from copy_layar where {syarat} order by id desc limit %s", (n,)).fetchall()
    ada = cerita.baca_adegan(conn, p["produk"].upper()) if p["template"] == "3" else {}
    return {**({"adegan_tersedia": [{"adegan": k, "gambarnya": a["keterangan"], "jumlah_klip": len(a["klip"])} for k, a in ada.items()]} if ada else {}),
            "permintaan_id": p["id"], "produk": p["produk"], "template": f"{p['template']}: {render.TEMPLATE[p['template']]['nama']}", "jumlah": p["jumlah"],
            "arahan_pemilik": p["arahan"] or "Tidak ada arahan khusus.", "performa_tayang": performa.contoh(conn, n=8),
            "pernah_dipakai_pemilik": [x["isi"] for x in contoh("status = 'dipakai'", 30)],
            "dibuang_pemilik": [{"copy": x["isi"], "alasan": x["alasan"]} for x in contoh("status = 'dibuang'", 40)],
            "sudah_ada_untuk_produk_ini": [x["copy_1"] for x in conn.execute(
                "select isi->>'copy_1' copy_1 from copy_layar where produk = %s and template = %s order by id desc limit 60", (p["produk"], p["template"]))],
            "naskah_yang_ditolak_pemilik": [{"hook": k["hook"], "alasan": k["alasan"]} for k in keputusan_terakhir(conn, n=20) if k["keputusan"] == "ditolak"]}


@copy_layar.tool()
def simpan_copy(permintaan_id: int, copy: Annotated[list[CopyVideo], Field(min_length=1, max_length=30)]) -> dict:
    """Menyimpan semua copy untuk satu permintaan sekaligus. Yang bermasalah dikembalikan beserta alasannya, dan boleh diperbaiki lalu dikirim lagi."""
    ditolak, tersimpan = [], 0
    with pool.connection() as conn:
        p = conn.execute("select * from permintaan_copy where id = %s for update", (permintaan_id,)).fetchone()
        if not p or p["status"] == "macet":
            raise ValueError(f"Permintaan {permintaan_id} tidak tersedia.")
        sudah = conn.execute("select count(*) n from copy_layar where permintaan_id = %s", (permintaan_id,)).fetchone()["n"]
        ada = cerita.baca_adegan(conn, p["produk"].upper()) if p["template"] == "3" else {}
        for c in copy:
            if sudah + tersimpan >= p["jumlah"]:
                break
            isi = {k: v.strip() for k, v in c.model_dump(exclude={"sudut", "alur"}).items() if v.strip()}
            isi = {k: v for k, v in isi.items() if k in render.TEMPLATE[p["template"]]["wajib"]}
            alur = [{"adegan": a.adegan.strip(), "teks": a.teks.strip()} for a in c.alur]
            if ada:
                isi = {"alur": alur, "copy_1": alur[0]["teks"] if alur else "", "copy_2": " / ".join(a["teks"] for a in alur[1:])}
            try:
                tanpa_pisah_panjang(*(a["teks"] for a in alur), *(v for v in isi.values() if isinstance(v, str)))
                if ada:
                    cerita.periksa(alur, ada, PRODUKSI / "produk")
                else:
                    render.lapisan(p["template"], isi, PRODUKSI / "produk")
                mirip = conn.execute("""select isi->>'copy_1' t from copy_layar where produk = %s and template = %s
                    and similarity(coalesce(isi->>'copy_1', '') || ' ' || coalesce(isi->>'copy_2', ''), %s) > 0.6 limit 1""",
                                     (p["produk"], p["template"], f"{isi.get('copy_1', '')} {isi.get('copy_2', '')}")).fetchone()
                if mirip:
                    raise ValueError(f"Terlalu mirip dengan: {mirip['t']}")
            except (ValueError, render.TidakBisa) as e:
                ditolak.append({"copy": isi.get("copy_1", ""), "alasan": str(e)})
                continue
            conn.execute("insert into copy_layar (permintaan_id, produk, template, isi, sudut) values (%s, %s, %s, %s, %s)",
                         (permintaan_id, p["produk"], p["template"], Jsonb(isi), c.sudut))
            tersimpan += 1
        if sudah + tersimpan >= max(1, p["jumlah"] * 2 // 3):
            conn.execute("update permintaan_copy set status = 'jadi' where id = %s", (permintaan_id,))
    return {"tersimpan": sudah + tersimpan, "diminta": p["jumlah"], "ditolak": ditolak}


# Kurator: melihat footage lalu menentukan perannya

SEKALI = 6


def tugas_kurator(conn):
    conn.execute("update kurasi set status = 'manual', pesan = 'Perlu kamu pilih sendiri perannya' where status = 'lihat' and percobaan >= 3")
    rows = conn.execute("""update kurasi set percobaan = percobaan + 1 where id in (select id from kurasi where status = 'lihat'
        and produk = (select produk from kurasi where status = 'lihat' order by id limit 1) order by id limit %s) returning id, produk, pustaka_id""", (SEKALI,)).fetchall()
    if not rows:
        return None
    return {"produk": rows[0]["produk"], "nomor_footage": sorted(r["id"] for r in rows)}


@kurator.tool()
def lihat_footage(nomor: Annotated[list[int], Field(min_length=1, max_length=SEKALI)]) -> GambarMcp:
    """Satu lembar gambar. Tiap baris adalah satu footage dengan tiga bingkai: awal, tengah, akhir. Nomornya tertulis di atas tiap baris."""
    with pool.connection() as conn:
        ada = {r["id"] for r in conn.execute("select id from kurasi where id = any(%s)", (nomor,))}
    baris = []
    for n in nomor:
        file = PRODUKSI / "lembar" / f"{n}.jpg"
        if n in ada and file.is_file():
            baris.append((n, Image.open(file).convert("RGB")))
    if not baris:
        raise ValueError("Gambar footage belum tersedia.")
    lebar = max(g.width for _, g in baris)
    o = Image.new("RGB", (lebar, len(baris) * 330), "white")
    d = ImageDraw.Draw(o)
    for i, (n, g) in enumerate(baris):
        d.text((6, i * 330 + 4), f"FOOTAGE {n}", fill="black", font=render.huruf(22))
        o.paste(g, (0, i * 330 + 30))
    out = io.BytesIO()
    o.save(out, "JPEG", quality=82)
    return GambarMcp(data=out.getvalue(), format="jpeg")


class LabelFootage(BaseModel):
    nomor: int
    layak: Annotated[bool, Field(description="Salah kalau buram, gelap, kosong, ada kru atau benda asing, atau bukan produk yang diminta")]
    alasan: Annotated[Teks, Field(max_length=200)]
    peran: Annotated[Literal["pembuka", "isi", "penutup"], Field(description="pembuka: menarik dan bergerak, seperti tekstur, tangan, atau orang memakai. isi: satu barang jelas. penutup: rangkaian lengkap atau kemasan utuh")]
    jenis: Literal["produk", "orang", "tekstur"]
    barang: Annotated[Teks, Field(max_length=40, description="Barang utama dengan kata pertama yang konsisten, misalnya facial wash, toner, krim, serum, cushion")]
    gambar: Annotated[Teks, Field(max_length=120, description="Apa yang terlihat, singkat")]
    putar: Annotated[Literal["tidak", "kiri", "kanan", "balik"], Field(description="Supaya produk tegak dan tulisan terbaca. kiri: sisi kiri gambar menjadi bawah. kanan: sisi kanan menjadi bawah. balik: tulisan kemasan terbalik seperti cermin")] = "tidak"
    tengah: Annotated[float, Field(ge=0, le=1, description="Posisi mendatar barang utama pada gambar mendatar, 0 kiri sampai 1 kanan")] = 0.5


@kurator.tool()
def label_footage(label: Annotated[list[LabelFootage], Field(min_length=1, max_length=SEKALI)]) -> dict:
    """Menyimpan label. Footage yang layak langsung dipotong, yang tidak layak disisihkan. Pemilik bisa mengubahnya kapan saja."""
    n = 0
    with pool.connection() as conn:
        for x in label:
            n += conn.execute("""update kurasi set status = %s, pesan = %s, peran = %s, jenis = %s, barang = %s, gambar = %s, putar = %s, tengah = %s
                where id = %s and status = 'lihat'""", ("potong" if x.layak else "buang", None if x.layak else x.alasan, x.peran, x.jenis, x.barang.lower(),
                                                        x.gambar, x.putar, x.tengah, x.nomor)).rowcount
    if not n:
        raise ValueError("Tidak ada footage yang sedang menunggu label dengan nomor itu.")
    return {"dilabeli": n}


def kabari(text):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return
    try:
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", json.dumps({"chat_id": chat, "text": text}).encode(),
                                     {"content-type": "application/json"})
        urllib.request.urlopen(req, timeout=15).close()
    except OSError as e:
        # Alamatnya memuat token, jadi hanya jenis kesalahannya yang dicatat.
        log.warning("notifikasi Telegram gagal: %s", type(e).__name__)


def tugas(fungsi):
    def handler(request):
        with pool.connection() as conn:
            return JSONResponse({"tugas": fungsi(conn)})
    return handler


class Token:
    def __init__(self, app, token):
        self.app, self.want = app, f"Bearer {token}".encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and not hmac.compare_digest(dict(scope["headers"]).get(b"authorization", b""), self.want):
            return await JSONResponse({"error": "unauthorized"}, 401)(scope, receive, send)
        await self.app(scope, receive, send)


LAYANAN = {"riset": (riset, None), "copywriter": (copywriter, tugas_copywriter), "checker": (checker, tugas_checker),
           "copy": (copy_layar, tugas_copy_layar), "kurator": (kurator, tugas_kurator),
           **konten_terbit.pasang(pool, layanan, tanpa_pisah_panjang, ambil, kabari, PRODUKSI, DASHBOARD)}
mounts, apps = [], []
for nama, (server, ambil_tugas) in LAYANAN.items():
    for alat in konten_tiktok.PAKAI.get(nama, []):
        server.tool()(alat)
    web = server.streamable_http_app()
    if ambil_tugas:
        web.router.routes.append(Route("/tugas", tugas(ambil_tugas), methods=["POST"]))
    apps.append(web)
    mounts.append(Mount(f"/{nama}", Token(web, os.environ[f"{nama.upper()}_TOKEN"])))


@asynccontextmanager
async def lifespan(_):
    pool.open(wait=True)
    async with AsyncExitStack() as stack:
        for web in apps:
            await stack.enter_async_context(web.router.lifespan_context(web))
        yield
    pool.close()


app = Starlette(routes=mounts, lifespan=lifespan)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000, server_header=False)
