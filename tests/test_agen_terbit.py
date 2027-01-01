"""Alat Desainer, Uploader, dan Evaluator lewat MCP, dengan mesin gambar yang sebenarnya."""
import json
import os
import urllib.request
from datetime import datetime, timedelta

import psycopg

import tests.test_konten as k

k.T |= {a: {"Authorization": f"Bearer {os.environ[a.upper() + '_TOKEN']}"} for a in ("desainer", "uploader", "evaluator")}
ADMIN = os.environ["ADMIN_DATABASE_URL"]


def sql(q, *a):
    with psycopg.connect(ADMIN, autocommit=True) as c:
        r = c.execute(q, a)
        return r.fetchall() if r.description else None


def test_designer_renders_sees_problems_and_submits():
    p = sql("insert into permintaan_gambar (brand, ukuran, jumlah) values ('UJI', 'kotak', 1) returning id")[0][0]
    assert k.tugas("desainer")["permintaan_id"] == p
    coba = lambda html: k.call("desainer", "coba_desain", permintaan_id=p, html=html)
    for buruk in ("<script>fetch('/')</script>", "<img src='https://contoh.com/a.png'>", "<div onclick=\"x()\">a</div>", "<style>@import 'x'</style>"):
        assert coba(buruk + " " * 80)[1]
    names, err, out = coba("<style>h1{position:absolute;left:900px;top:20px;font-size:60px;white-space:nowrap}</style><h1>Teks ini keluar dari layar</h1><img src=\"foto/999\">")
    assert names == ["lihat_foto", "coba_desain", "kirim_desain", "cek_area_aman"] and not err
    r = json.loads(out)
    assert any("keluar" in m for m in r["masalah"]) and any("tidak ditemukan" in m for m in r["masalah"])
    assert k.call("desainer", "kirim_desain", gambar_id=r["gambar_id"], judul="Uji", caption="Isi")[1]
    bungkus = "<style>div{position:absolute;overflow:hidden}i{position:absolute;left:900px;width:900px;height:90px}h1{font-size:90px;white-space:nowrap}</style><div style='left:0;top:0;width:1080px;height:1080px'><i></i><div style='left:100px;top:200px;width:%spx;height:200px'><h1>Pagi yang cerah</h1></div></div>"
    assert json.loads(coba(bungkus % 900)[2])["masalah"].startswith("Tidak ada"), "hiasan yang keluar bingkai bukan masalah"
    assert "terpotong" in json.loads(coba(bungkus % 200)[2])["masalah"][0]
    r = json.loads(coba("<style>h1{position:absolute;left:100px;top:300px;font-size:90px}</style><h1>Diskon 90 persen</h1><p style='display:none'>x</p>")[2])
    assert r["masalah"].startswith("Tidak ada")
    assert k.call("desainer", "kirim_desain", gambar_id=r["gambar_id"], judul="Uji", caption="Isi")[1], "angka tanpa asal harus ditolak"
    assert json.loads(k.call("desainer", "kirim_desain", gambar_id=r["gambar_id"], judul="Uji", caption="Isi", klaim="Arahan pemilik")[2])["terkirim"] == 1
    assert k.tugas("desainer") is None


def test_uploader_limits():
    a = sql("insert into akun_sosmed (nama, platform, brand, per_hari) values ('uji', 'instagram', 'UJI', 2) returning id")[0][0]
    ids = [sql("insert into posting (akun_id, isi) values (%s, '{\"copy\": \"Halo\"}') returning id", a)[0][0] for _ in range(4)]
    assert [x["posting_id"] for x in k.tugas("uploader")["konten"]] == ids
    besok = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d")
    r = lambda i, jam, caption, **x: dict(posting_id=ids[i], waktu=f"{besok} {jam}", caption=caption, hashtag=["berl cosmetics"], alasan="Jam biasa", kerkun=True, **x)
    out = json.loads(k.call("uploader", "simpan_jadwal", rencana=[r(0, "09:00", "Pagi ini cuci muka pakai apa"), r(1, "10:00", "Handuk basah di kasur lagi"), r(1, "13:00", "Pagi ini cuci muka pakai apa ya")])[2])
    assert out["tersimpan"] == ids[:1] and "2 jam" in out["ditolak"][0]["alasan"] and "mirip" in out["ditolak"][1]["alasan"]
    out = json.loads(k.call("uploader", "simpan_jadwal", rencana=[r(1, "13:00", "Handuk basah di kasur lagi"), r(2, "20:00", "Sunscreen ketinggalan di mobil"), r(3, "21:00", "cek https://a.com")])[2])
    assert out["tersimpan"] == ids[1:2] and "penuh" in out["ditolak"][0]["alasan"] and "link" in out["ditolak"][1]["alasan"]
    assert sql("select status, kerkun, hashtag from posting where id = %s", ids[0])[0] == ("menunggu", False, ["#berlcosmetics"])


def test_evaluator_only_sees_judged_posts():
    a = sql("insert into akun_sosmed (nama, platform, brand) values ('uji2', 'tiktok', 'UJI') returning id")[0][0]
    p = [sql("insert into posting (akun_id, status, tayang, views_h3, median, hasil, isi) values (%s, 'tayang', now() - interval '4 days', %s, 100, %s, '{\"gaya\": \"pink\"}') returning id", a, v, h)[0][0]
         for v, h in ((300, "winning"), (50, "tidak"), (70, "kurang"))]
    assert {x["posting"] for x in k.tugas("evaluator")["posting"]} == set(p[:2])
    b = json.loads(k.call("evaluator", "bandingkan", menurut="gaya", kelompok="TikTok non-kerkun")[2])
    assert b["kekuatan"] == 1.75 and b["winning"] == 1
    e = [dict(posting_id=i, sebab="Teks pembukanya langsung soal gambar", berikutnya="Ulangi pembuka sejenis") for i in p]
    assert json.loads(k.call("evaluator", "simpan_evaluasi", evaluasi=e)[2])["dievaluasi"] == 2
    assert k.tugas("evaluator") is None
    assert "Ulangi" in k.call("riset", "hasil_konten_sebelumnya")[2]


def test_connected_account_needs_product_and_music():
    sql("update posting set status = 'batal' where status = 'antre'")
    a = sql("insert into akun_sosmed (nama, platform, brand, kerkun, otomatis) values ('uji.shop', 'tiktok', 'UJI', true, true) returning id")[0][0]
    sql("insert into sambungan_tiktok (akun_id, state, status) values (%s, 'x', 'aktif')", a)
    sql("insert into produk_shop (akun_id, produk_id, nama) values (%s, '11', 'Toner')", a)
    sql("insert into musik (id, judul) values ('77', 'Santai') on conflict do nothing")
    v = sql("insert into video (batch, baris, footage, akun, template, isi, status, sidik) values ('shop', 1, 'produk:LSP', 'u', '1', '{}', 'disetujui', 'shop1') returning id")[0][0]
    p = sql("insert into posting (akun_id, video_id, isi, kerkun) values (%s, %s, '{\"jenis\": \"footage campuran\"}', true) returning id", a, v)[0][0]
    assert k.tugas("uploader")["konten"][0]["posting_id"] == p
    besok = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d 11:00")
    r = lambda **x: json.loads(k.call("uploader", "simpan_jadwal", rencana=[dict(posting_id=p, waktu=besok, caption="Tonernya nyempil di laci kantor", hashtag=["toner"], kerkun=True, alasan="uji") | x])[2])
    assert "produk_id" in r()["ditolak"][0]["alasan"]
    assert "judul_produk" in r(produk_id="11", judul_produk="Toner!")["ditolak"][0]["alasan"]
    assert "tanpa suara" in r(produk_id="11", judul_produk="Toner LSP")["ditolak"][0]["alasan"]
    assert r(produk_id="11", judul_produk="Toner LSP", musik_id="77")["tersimpan"] == [p]
    assert sql("select status, musik_id from posting where id = %s", p)[0] == ("terjadwal", "77")
