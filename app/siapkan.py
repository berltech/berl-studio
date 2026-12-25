"""Menyiapkan database: tabel dan akun tiap layanan. Berjalan sekali setiap kali aplikasi dinyalakan, sebelum layanan lain."""
import os
from pathlib import Path

import psycopg
from psycopg import sql

GRANTS = {
    "konten": ("KONTEN_DB_PASSWORD", """grant select, insert on ide, naskah, pemeriksaan, copy_layar to konten;
        grant select on kurasi, permintaan_copy to konten; grant usage on sequence copy_layar_id_seq to konten;
        grant update (status, percobaan) on permintaan_copy to konten;
        grant update (status, percobaan, pesan, peran, jenis, barang, gambar, putar, tengah) on kurasi to konten;
        grant update (status, percobaan) on ide to konten;
        grant update (produk, topik, platform, format, durasi, kerkun, hook, adegan, caption, hashtag, varian, putaran, percobaan,
            status, catatan_checker, lolos_checker) on naskah to konten;
        grant usage on sequence ide_id_seq, naskah_id_seq, pemeriksaan_id_seq to konten"""),
    # Layar Studio: hanya tabel konten dan video.
    "studio": ("STUDIO_DB_PASSWORD", """grant select, insert, update, delete on video, footage_akun to studio;
        grant select on potongan, pustaka, kurasi, sinkron, permintaan_copy, copy_layar, naskah, ide to studio;
        grant insert, update on pustaka to studio; grant insert on kurasi, sinkron, permintaan_copy to studio;
        grant update (status, alasan) on copy_layar to studio; grant update (aktif, peran, isi_gambar) on potongan to studio;
        grant update (status, peran, barang, jenis, pesan) on kurasi to studio;
        grant update (status, alasan, diputuskan) on naskah to studio;
        grant usage on sequence video_id_seq, pustaka_id_seq, kurasi_id_seq, sinkron_id_seq, permintaan_copy_id_seq to studio"""),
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
