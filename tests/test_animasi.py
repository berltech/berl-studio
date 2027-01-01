"""Antrean animasi dari layar sampai pekerja melaporkan hasilnya. Dijalankan lewat tests/jalankan.sh."""
import os

import pytest
from fastapi.testclient import TestClient

from app import animasi
from app.studio_app import app
from tests.test_studio import masuk, sql  # noqa: F401

KUNCI = {"x-pabrik": os.environ["PABRIK_TOKEN"]}
NASKAH = dict(judul="Kok balik lagi?!", caption="Isi caption", hashtag=["#kulit"], adegan=[dict(kotak="", ucapan=[dict(siapa="flek", teks="Aku betah", gaya="jahil")]), dict(kotak="Tiap pagi", ucapan=[dict(siapa="narator", teks="Pakai sunscreen")])])


@pytest.fixture
def c(masuk):  # noqa: F811
    (animasi.DASAR / "hasil/satu").mkdir(parents=True, exist_ok=True)
    sql("truncate animasi, video restart identity cascade")
    return masuk


def pabrik(c, jalur, **data):
    return c.post(f"/api/pabrik/{jalur}", json=data, headers=KUNCI)


def foto(nama="Manjacare Feminine Wash"):
    return sql("insert into foto_produk (brand, nama, file, lebar, tinggi) values ('B Erl', %s, %s, 10, 20) on conflict (file) do update set nama = excluded.nama returning id", nama, 'pk-1.png' if nama.startswith('Manja') else 'pk-2.png')[0][0]


def minta(c, **k):
    return c.post("/api/studio/animasi", json=dict(topik="Kenapa flek muncul", mode="edukasi", akun="@Satu") | k)


def sampai_tinjau(c, **k):
    i = minta(c, **k).json()["id"]
    assert pabrik(c, "ambil?jenis=naskah").json()["id"] == i
    pabrik(c, "naskah", id=i, naskah=NASKAH, waktu=[dict(tahap="Riset", oleh="Agent Riset", detik=60)])
    return i


def status(i):
    return sql("select status from animasi where id = %s", i)[0][0]


def test_worker_needs_its_own_token(c):
    assert c.post("/api/pabrik/ambil?jenis=naskah").status_code == 401
    assert c.post("/api/pabrik/ambil?jenis=naskah", headers={"x-pabrik": "salah"}).status_code == 401
    assert TestClient(app).get("/api/studio/animasi", headers=KUNCI).status_code == 401


def test_topic_to_finished_video(c):
    i = sampai_tinjau(c)
    assert status(i) == "tinjau" and pabrik(c, "ambil?jenis=video").json() is None
    r = c.post(f"/api/studio/animasi/{i}/buat", json=dict(judul="Judul baru", ucapan=[["Aku betah banget"], ["Pakai sunscreen — ya"]], kotak=["", "Pagi"], caption="Caption baru #kulit"))
    assert r.status_code == 202
    t = pabrik(c, "ambil?jenis=video").json()
    assert t["naskah"]["judul"] == "Judul baru" and t["naskah"]["adegan"][1]["ucapan"][0]["teks"] == "Pakai sunscreen ,  ya"
    assert pabrik(c, "lapor", id=i, tahap="Render gambar", persen=40).json()["lanjut"]
    assert pabrik(c, "video", id=i, file=f"satu/animasi-{i}.mp4", durasi=40).status_code == 422
    (animasi.DASAR / f"hasil/satu/animasi-{i}.mp4").write_bytes(b"x")
    v = pabrik(c, "video", id=i, file=f"satu/animasi-{i}.mp4", durasi=40, waktu=[]).json()["id"]
    assert status(i) == "jadi" and sql("select akun, status, caption, isi->>'copy_1' from video where id = %s", v) == [("satu", "jadi", "Caption baru #kulit", "Judul baru")]
    assert c.get("/api/studio/hasil").json()["rows"][0]["id"] == v


def test_straight_through_skips_review(c):
    i = sampai_tinjau(c, langsung=True)
    assert status(i) == "siap" and pabrik(c, "ambil?jenis=video").json()["id"] == i


def test_edit_must_keep_the_scenes(c):
    i = sampai_tinjau(c)
    assert c.post(f"/api/studio/animasi/{i}/buat", json=dict(judul="J", ucapan=[["satu"]], kotak=[])).status_code == 422 and status(i) == "tinjau"


def test_rewrite_passes_the_reason_on(c):
    i = sampai_tinjau(c)
    assert c.post(f"/api/studio/animasi/{i}/ulang", json=dict(alasan="kurang lucu")).status_code == 202
    assert "kurang lucu" in pabrik(c, "ambil?jenis=naskah").json()["arahan"]


def test_failure_and_retry_resume_at_the_right_step(c):
    i = sampai_tinjau(c, langsung=True)
    pabrik(c, "ambil?jenis=video")
    pabrik(c, "gagal", id=i, pesan="Kuota habis")
    assert c.get("/api/studio/animasi").json()["rows"][0]["pesan"] == "Kuota habis"
    assert c.post(f"/api/studio/animasi/{i}/coba").status_code == 202 and status(i) == "siap"


def test_dead_worker_job_is_taken_again(c):
    i = minta(c).json()["id"]
    pabrik(c, "ambil?jenis=naskah")
    assert pabrik(c, "ambil?jenis=naskah").json() is None
    sql("update animasi set denyut = now() - interval '5 minutes'")
    assert pabrik(c, "ambil?jenis=naskah").json()["id"] == i


@pytest.mark.parametrize("file", ["../rahasia.mp4", "satu/lain.mp4", "/etc/passwd", "satu/../../animasi-1.mp4"])
def test_worker_cannot_point_outside_results(c, file):
    i = sampai_tinjau(c, langsung=True)
    pabrik(c, "ambil?jenis=video")
    assert pabrik(c, "video", id=i, file=file, durasi=5).status_code == 422


def test_running_job_cannot_be_deleted(c):
    i = minta(c).json()["id"]
    pabrik(c, "ambil?jenis=naskah")
    assert c.delete(f"/api/studio/animasi/{i}").status_code == 409


@pytest.mark.parametrize("salah", [dict(topik="pendek"), dict(mode="iklan"), dict(akun="../x"), dict(topik="x" * 400)])
def test_rejects_bad_requests(c, salah):
    assert minta(c, **salah).status_code == 422


def test_many_topics_at_once(c):
    r = c.post("/api/studio/animasi/banyak", json=dict(daftar=[dict(topik="Kenapa flek muncul"), dict(topik="kenapa  FLEK muncul"), dict(topik="Sunscreen diulang kapan", arahan="Tokoh utama: Si Matahari.")], akun="@Satu", langsung=True))
    assert r.status_code == 202 and r.json()["masuk"] == 2
    assert sql("select topik, arahan, akun, langsung from animasi order by id") == [("Kenapa flek muncul", "", "satu", True), ("Sunscreen diulang kapan", "Tokoh utama: Si Matahari.", "satu", True)]
    a, b = (pabrik(c, "ambil?jenis=naskah").json()["id"] for _ in range(2))
    assert a != b and pabrik(c, "ambil?jenis=naskah").json() is None


def test_many_topics_respect_the_queue_limit(c):
    assert c.post("/api/studio/animasi/banyak", json=dict(daftar=[dict(topik=f"Topik nomor {i}") for i in range(15)], akun="satu")).status_code == 202
    r = c.post("/api/studio/animasi/banyak", json=dict(daftar=[dict(topik=f"Topik lain {i}") for i in range(6)], akun="satu"))
    assert r.status_code == 409 and "5 video lagi" in r.json()["detail"] and sql("select count(*) from animasi")[0][0] == 15
    assert c.get("/api/studio/animasi").json()["sisa"] == 5
    assert c.post("/api/studio/animasi/banyak", json=dict(daftar=[], akun="satu")).status_code == 422


def test_ideas_from_theme_to_choice(c):
    sql("truncate ide_animasi restart identity"); minta(c, topik="Sudah pernah dibuat")
    assert c.post("/api/studio/animasi/ide", json=dict(tema="sunscreen")).status_code == 202
    assert c.post("/api/studio/animasi/ide", json=dict(tema="toner")).status_code == 409
    x = pabrik(c, "ide/ambil").json()
    assert x["tema"] == "sunscreen" and x["sudah"] == ["Sudah pernah dibuat"] and pabrik(c, "ide/ambil").json() is None
    assert pabrik(c, "ide/selesai", id=x["id"], hasil=[dict(topik="Sunscreen di dalam rumah", alasan="Sering ditanya", tokoh=["matahari", "kulit"])]).status_code == 200
    ide = c.get("/api/studio/animasi").json()["ide"]
    assert ide["status"] == "jadi" and ide["hasil"][0]["tokoh"] == ["matahari", "kulit"]
    assert c.delete(f"/api/studio/animasi/ide/{x['id']}").status_code == 200 and c.get("/api/studio/animasi").json()["ide"] is None


def test_ideas_stop_after_three_failures(c):
    sql("truncate ide_animasi restart identity"); c.post("/api/studio/animasi/ide", json=dict(tema="toner"))
    for _ in range(3):
        pabrik(c, "ide/gagal", id=pabrik(c, "ide/ambil").json()["id"], pesan="x")
    sql("update ide_animasi set denyut = now() - interval '2 minutes'")
    assert pabrik(c, "ide/ambil").json() is None and c.get("/api/studio/animasi").json()["ide"]["status"] == "gagal"


def test_quota_pause_is_not_a_failure(c):
    i = sampai_tinjau(c, langsung=True)
    assert pabrik(c, "ambil?jenis=video").json()["id"] == i
    pabrik(c, "tunda", id=i, pesan="Menunggu kuota")
    assert status(i) == "siap" and sql("select pesan from animasi")[0][0] == "Menunggu kuota"
    assert pabrik(c, "ambil?jenis=video").json()["id"] == i and sql("select pesan from animasi")[0][0] is None


def test_tap_in_needs_a_product_and_sends_it_to_the_worker(c):
    sql("truncate masukan_video")
    assert minta(c, mode="tapin").status_code == 422 and minta(c, mode="tapin", produk_id=99999).status_code == 422
    p = foto(); i = minta(c, mode="tapin", produk_id=p).json()["id"]
    x = pabrik(c, "ambil?jenis=naskah").json()
    assert x["id"] == i and x["produk"] == dict(nama="Manjacare Feminine Wash", file="pk-1.png") and x["masukan"] == []
    assert minta(c, produk_id=p).status_code == 202 and sql("select produk_id from animasi order by id desc limit 1")[0][0] is None


def jadikan(c, **k):
    i = sampai_tinjau(c, langsung=True, **k); pabrik(c, "ambil?jenis=video"); (animasi.DASAR / f"hasil/satu/animasi-{i}.mp4").write_bytes(b"x")
    return i, pabrik(c, "video", id=i, file=f"satu/animasi-{i}.mp4", durasi=30).json()["id"]


def test_picture_revision_keeps_the_video_number(c):
    sql("truncate masukan_video"); p = foto("Toner"); i, v = jadikan(c, mode="tapin", produk_id=foto())
    r = c.post("/api/studio/animasi/revisi", json=dict(video_id=v, bagian="gambar", catatan="Produknya salah", produk_id=p)); assert r.status_code == 202, r.text
    assert status(i) == "siap" and sql("select status from video where id = %s", v)[0][0] == "ditolak"
    assert c.post("/api/studio/animasi/revisi", json=dict(video_id=v, bagian="gambar", catatan="Lagi dong")).status_code == 409
    assert c.post("/api/studio/hasil/keputusan", json=dict(ids=[v], keputusan="disetujui")).json()["diubah"] == 0
    x = pabrik(c, "ambil?jenis=video").json(); assert x["revisi"] == dict(bagian="gambar", catatan="Produknya salah") and x["produk"]["nama"] == "Toner" and x["masukan"] == ["Produknya salah"]
    assert pabrik(c, "video", id=i, file=f"satu/animasi-{i}.mp4", durasi=31).json()["id"] == v
    assert sql("select status, pesan from video where id = %s", v)[0] == ("jadi", None) and sql("select revisi from animasi where id = %s", i)[0][0] is None


def test_script_revision_goes_back_to_review(c):
    i, v = jadikan(c); c.post("/api/studio/animasi/revisi", json=dict(video_id=v, bagian="naskah", catatan="Jangan sebut nama itu"))
    x = pabrik(c, "ambil?jenis=naskah").json(); assert x["id"] == i and x["naskah"]["judul"] and x["revisi"]["bagian"] == "naskah"
    pabrik(c, "naskah", id=i, naskah=NASKAH, waktu=[]); assert status(i) == "tinjau" and sql("select revisi from animasi where id = %s", i)[0][0] is None


def test_rejection_note_reaches_the_next_script(c):
    sql("truncate masukan_video"); _, v = jadikan(c)
    c.post("/api/studio/hasil/keputusan", json=dict(ids=[v], keputusan="ditolak", alasan="Terlalu cepat bicaranya"))
    minta(c, topik="Topik berikutnya"); assert pabrik(c, "ambil?jenis=naskah").json()["masukan"] == ["Terlalu cepat bicaranya"]


def test_machine_status_is_shown(c):
    pabrik(c, "mesin", saldo=199.9, menyala=True, hari_ini=0.4)
    m = c.get("/api/studio/animasi").json()["mesin"]; assert m["isi"]["saldo"] == 199.9 and m["isi"]["menyala"] and m["umur"] < 5


def test_every_reason_reaches_the_brain(c):
    sql("truncate masukan_video"); sql("delete from copy_layar"); p = foto(); i, v = jadikan(c, mode="tapin", produk_id=p)
    c.post("/api/studio/hasil/keputusan", json=dict(ids=[v], keputusan="ditolak", alasan="Produknya kekecilan"))
    q = sql("insert into permintaan_copy (produk, template, jumlah) values ('LSP', '1', 1) returning id")[0][0]
    sql("insert into copy_layar (permintaan_id, produk, template, isi, status, alasan) values (%s, 'LSP', '1', '{\"copy_1\": \"Kulit cerah\"}', 'dibuang', 'Kaku banget')", q)
    j = sampai_tinjau(c); c.post(f"/api/studio/animasi/{j}/ulang", json=dict(alasan="Pembukanya garing"))
    m = {x["catatan"]: x for x in c.get("/api/pabrik/masukan", headers=KUNCI).json()}
    assert m["Produknya kekecilan"]["produk"] == "Manjacare Feminine Wash" and m["Produknya kekecilan"]["bagian"] == "Video animasi"
    assert m["Kaku banget"]["konteks"] == "Kulit cerah" and m["Pembukanya garing"]["bagian"] == "Naskah animasi" and c.get("/api/pabrik/masukan").status_code == 401


def test_a_paused_script_waits_in_line(c):
    i = minta(c).json()["id"]; pabrik(c, "ambil?jenis=naskah"); assert status(i) == "menulis"
    pabrik(c, "tunda", id=i, pesan="Menunggu"); assert status(i) == "antre"
    assert pabrik(c, "ambil?jenis=naskah").json()["id"] == i


def test_retention_is_matched_to_the_studio_video(c):
    sql("truncate retensi"); i, v = jadikan(c); sql("update video set caption = 'Flek betah karena matahari terus, pakai sunscreen ya. #flek' where id = %s", v)
    satu = dict(item_id="7725107554761739540", akun="satu", caption="Flek betah karena matahari terus, pakai sunscreen ya. #berl #lain", tayang=1798764300, durasi=30.4, views=120, rata=8, kurva={"1": 70, "3": 50, "10": 20})
    lain = {**satu, "item_id": "7725107554761739541", "caption": "Video orang lain sama sekali"}
    r = {x["item_id"]: x for x in pabrik(c, "retensi", video=[satu, lain]).json()["rows"]}
    assert r[satu["item_id"]]["video_id"] == v and r[satu["item_id"]]["animasi_id"] == i and r[lain["item_id"]]["video_id"] is None
    pabrik(c, "retensi", video=[{**satu, "views": 300}]); assert sql("select views from retensi where item_id = %s", satu["item_id"])[0][0] == 300
    pabrik(c, "resep", target=30, resep=[dict(aturan="Mulai dari kejadian", status="dugaan")]); d = c.get("/api/studio/evaluasi").json()
    assert len(d["tonton"]) == 2 and d["resep"]["target"] == 30
