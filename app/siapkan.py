"""Menyiapkan database: tabel dan akun tiap layanan. Berjalan sekali setiap kali aplikasi dinyalakan, sebelum layanan lain."""
import os
from pathlib import Path

import psycopg
from psycopg import sql

GRANTS = {
    "konten": ("KONTEN_DB_PASSWORD", """grant select, insert on ide, naskah, pemeriksaan, copy_layar to konten;
        grant select on kurasi, permintaan_copy, adegan, potongan to konten; grant usage on sequence copy_layar_id_seq to konten;
        grant update (status, percobaan) on permintaan_copy to konten;
        grant update (status, percobaan, pesan, peran, jenis, barang, gambar, putar, tengah) on kurasi to konten;
        grant update (status, percobaan) on ide to konten;
        grant update (produk, topik, platform, format, durasi, kerkun, hook, adegan, caption, hashtag, varian, putaran, percobaan,
            status, catatan_checker, lolos_checker) on naskah to konten;
        grant usage on sequence ide_id_seq, naskah_id_seq, pemeriksaan_id_seq to konten;
        grant select on akun_sosmed, foto_produk, pengukuran to konten; grant select, insert, update on gambar to konten; grant usage on sequence gambar_id_seq to konten;
        grant select, update on permintaan_gambar to konten;
        grant select, update (status, percobaan, pesan, jadwal, caption, hashtag, kerkun, sound, alasan_agent, evaluasi, dievaluasi, coba_evaluasi, produk_id, judul_produk, musik_id) on posting to konten;
        grant select (akun_id, status) on sambungan_tiktok to konten; grant select on produk_shop, musik to konten; grant select, insert on cari_musik to konten; grant usage on sequence cari_musik_id_seq to konten"""),
    # Layar Studio: hanya tabel konten dan video.
    "studio": ("STUDIO_DB_PASSWORD", """grant select, insert, update, delete on video, footage_akun, animasi, ide_animasi, masukan_video, status_mesin, retensi to studio;
        grant select on potongan, adegan, pustaka, kurasi, sinkron, permintaan_copy, copy_layar, naskah, ide to studio;
        grant insert, update on pustaka to studio; grant insert on kurasi, sinkron, permintaan_copy to studio;
        grant update (status, alasan) on copy_layar to studio; grant update (aktif, peran, isi_gambar) on potongan to studio;
        grant update (status, peran, barang, jenis, pesan) on kurasi to studio;
        grant update (status, alasan, diputuskan) on naskah to studio;
        grant usage on sequence video_id_seq, pustaka_id_seq, kurasi_id_seq, sinkron_id_seq, permintaan_copy_id_seq, animasi_id_seq, ide_animasi_id_seq, masukan_video_id_seq to studio;
        grant select, insert, update, delete on akun_sosmed, foto_produk to studio; grant select, insert, update on posting, pengukuran, permintaan_gambar to studio;
        grant select, update on gambar to studio;
        grant usage on sequence akun_sosmed_id_seq, foto_produk_id_seq, posting_id_seq, pengukuran_id_seq, permintaan_gambar_id_seq to studio;
        grant select on produk_shop, musik to studio; grant select (akun_id, state, status, pesan, jenis, segar_sampai) on sambungan_tiktok to studio;
        grant insert (akun_id, state) on sambungan_tiktok to studio; grant update (state, kode, status, pesan, akses, segar) on sambungan_tiktok to studio"""),
    # Mesin gambar menjalankan HTML buatan agent, jadi hanya bisa membaca foto dan mengisi hasilnya.
    "desain": ("DESAIN_DB_PASSWORD", """grant select on foto_produk, permintaan_gambar, gambar to desain; grant update (status, file, masalah, teks) on gambar to desain"""),
    "posting": ("POSTING_DB_PASSWORD", """grant select on posting, akun_sosmed, video, gambar, pengukuran to posting; grant insert on pengukuran to posting;
        grant update (status, pesan, dicoba, views_h3, median, hasil, diingatkan, tahap, tahap_sejak, tahap_coba, rujukan, file_tiktok, link, tayang) on posting to posting;
        grant select, update on sambungan_tiktok, cari_musik to posting; grant select, insert, update on produk_shop, musik to posting; grant usage on sequence pengukuran_id_seq to posting"""),
    "video": ("VIDEO_DB_PASSWORD", """grant select on video, potongan, pustaka, kurasi, sinkron to video;
        grant insert, update on potongan, pustaka to video; grant update on kurasi, sinkron to video;
        grant usage on sequence potongan_id_seq, pustaka_id_seq to video;
        grant update (status, pesan, file, durasi) on video to video"""),
}


def grant_agents(conn):
    for role, (secret, grants) in GRANTS.items():
        exists = conn.execute("select 1 from pg_roles where rolname = %s", (role,)).fetchone()
        conn.execute(sql.SQL("{} role {} login password {}").format(
            sql.SQL("alter" if exists else "create"), sql.Identifier(role), sql.Literal(os.environ[secret])))
        conn.execute(sql.SQL("revoke all on all tables in schema public from {}").format(sql.Identifier(role)))
        conn.execute(grants)


if __name__ == "__main__":
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        conn.execute((Path(__file__).parent / "schema.sql").read_text())
        grant_agents(conn)
