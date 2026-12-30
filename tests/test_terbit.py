"""Gambar, jadwal, dan evaluasi lewat API Studio dengan akun database aslinya."""
import io
from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image

from app import performa, posting, studio
from tests.test_studio import c, masuk, sql  # noqa: F401

HTML = '<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__" type="application/json">%s</script>'


@pytest.fixture
def t(c):  # noqa: F811
    for d in ("foto", "gambar-jadi"):
        (studio.DASAR / d).mkdir(exist_ok=True)
    sql("truncate posting, pengukuran, akun_sosmed, gambar, permintaan_gambar, foto_produk cascade")
    return c


def akun(t, nama="uji.satu", platform="tiktok", **k):
    return t.post("/api/studio/akun", json=dict(nama=nama, platform=platform, brand="B Erl", **k)).json()["id"]


def video(footage="produk:LSP", n=0):
    f = studio.DASAR / "hasil" / f"v{n}.mp4"
    f.write_bytes(b"x" * 1000)
    return sql("""insert into video (batch, baris, footage, akun, template, isi, caption, status, file, durasi, sidik) values ('b', 1, %s, 'contoh', '1', '{"copy_1": "Halo"}', 'cap', 'disetujui', %s, 9, %s) returning id""",
               footage, f"v{n}.mp4", f"s{n}")[0][0]


def tayang(aid, views, hari=5, **k):
    p = sql("insert into posting (akun_id, status, tayang, views_h3, video_id) values (%s, 'tayang', now() - make_interval(days => %s), %s, %s) returning id", aid, hari, views, k.get("video"))[0][0]
    return p


def test_photo_upload_and_image_request(t):
    assert t.post("/api/studio/gambar", json={"brand": "Detcha"}).status_code == 409
    b = io.BytesIO()
    Image.new("RGB", (400, 600), "pink").save(b, "JPEG")
    f = t.post("/api/studio/foto", files={"file": ("a.jpg", b.getvalue())}, data={"brand": "Detcha", "nama": "Serum uji"})
    assert f.status_code == 201 and t.get(f"/api/studio/foto/{f.json()['id']}").status_code == 200
    assert t.post("/api/studio/foto", files={"file": ("a.png", b"bukan gambar")}, data={"brand": "Detcha", "nama": "Rusak"}).status_code == 422
    p = t.post("/api/studio/gambar", json={"brand": "Detcha", "jumlah": 1}).json()["id"]
    g = sql("insert into gambar (permintaan_id, html, status, judul) values (%s, 'x', 'menunggu', 'Uji') returning id", p)[0][0]
    assert t.get("/api/studio/gambar").json()["rows"][0]["id"] == g
    assert t.post(f"/api/studio/gambar/{g}/keputusan", json={"keputusan": "revisi"}).status_code == 422
    assert t.post(f"/api/studio/gambar/{g}/keputusan", json={"keputusan": "revisi", "alasan": "Produknya kurang besar"}).status_code == 200
    assert sql("select dari_gambar, jumlah, arahan from permintaan_gambar order by id desc limit 1")[0] == (g, 1, "Produknya kurang besar")


def test_one_footage_belongs_to_one_account(t):
    a, b = akun(t), akun(t, "uji.dua")
    satu, lain, campur = video("drive:abc", 1), video("drive:abc", 2), video("produk:LSP", 3)
    assert t.post("/api/studio/jadwal", json={"akun_id": a, "video": [satu, campur]}).json()["antre"] == 2
    r = t.post("/api/studio/jadwal", json={"akun_id": b, "video": [lain, campur]}).json()
    assert r["antre"] == 1 and "@uji.satu" in r["masalah"][0]
    assert t.post("/api/studio/jadwal", json={"akun_id": a, "video": [satu]}).json()["antre"] == 0


def test_approval_then_delivery_once(t, monkeypatch):
    a = akun(t, kerkun=True)
    t.post("/api/studio/jadwal", json={"akun_id": a, "video": [video()]})
    p = sql("update posting set status = 'menunggu', jadwal = now() - interval '1 hour', caption = 'Isi' returning id")[0][0]
    assert "lewat" in t.post("/api/studio/jadwal/keputusan", json={"ids": [p], "keputusan": "setuju"}).json()["masalah"][0]
    besok = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    assert t.patch(f"/api/studio/jadwal/{p}", json={"jadwal": besok, "caption": "Isi baru", "kerkun": True}).status_code == 200
    assert t.post("/api/studio/jadwal/keputusan", json={"ids": [p], "keputusan": "setuju"}).json()["diubah"] == 1
    kiriman = []
    monkeypatch.setattr(posting, "telegram", lambda m, i, f=None: kiriman.append((m, i, f)))
    from psycopg.rows import dict_row
    import os, psycopg
    with psycopg.connect(os.environ["ADMIN_DATABASE_URL"], autocommit=True, row_factory=dict_row) as conn:
        assert not posting.kirim(conn)
        conn.execute("update posting set jadwal = now()")
        assert posting.kirim(conn) and not posting.kirim(conn)
    assert [k[0] for k in kiriman] == ["sendVideo", "sendMessage"] and "Keranjang kuning: pasang" in kiriman[0][1]["caption"]
    assert sql("select status from posting")[0][0] == "terkirim"


def test_link_must_match_account(t, monkeypatch):
    a = akun(t)
    t.post("/api/studio/jadwal", json={"akun_id": a, "video": [video()]})
    p = sql("update posting set status = 'terkirim' returning id")[0][0]
    d = dict(link="https://www.tiktok.com/@orang/video/7715336343198371093", akun="orang", tayang=int(datetime.now().timestamp()) - 60, caption="", views=5, suka=0, komentar=0, bagi=0, simpan=0)
    monkeypatch.setattr(performa, "baca_tiktok", lambda link: d)
    pasang = lambda link=d["link"]: t.post(f"/api/studio/jadwal/{p}/link", json={"link": link})
    assert "milik @orang" in pasang().json()["detail"]
    for buruk in ("https://www.instagram.com/reel/DgfBKd-yETS/", "http://127.0.0.1:8000/@a/video/7715336343198371093", "https://tiktok.com.jahat.id/@a/video/7715336343198371093"):
        assert pasang(buruk).status_code == 422
    d["akun"] = "uji.satu"
    assert pasang().status_code == 200 and sql("select status, views_h3 from posting")[0] == ("tayang", None)
    assert sql("select views from pengukuran")[0][0] == 5


def test_winning_compares_with_own_account_and_group(t):
    a, b = akun(t), akun(t, "besar")
    for v in (100, 110, 90, 105):
        tayang(a, v)
    ini = tayang(a, 200)
    for v in (9000, 9000):
        tayang(b, v)
    r = t.get("/api/studio/evaluasi").json()
    assert t.post(f"/api/studio/evaluasi/{ini}/views", json={"views": 999999}).status_code == 200
    assert sql("select hasil, views_h3 from posting where id = %s", ini)[0] == ("kurang", 200), "angka hari kelima tidak boleh mengganti hari ketiga"
    tayang(a, 95)
    baru = tayang(a, 100, hari=3)
    t.post(f"/api/studio/evaluasi/{baru}/views", json={"views": 100})
    assert sql("select hasil, median from posting where id = %s", ini)[0] == ("winning", 100)
    assert sql("select hasil from posting where id = %s", baru)[0][0] == "tidak"
    assert {x[0] for x in sql("select hasil from posting where akun_id = %s", b)} == {"kurang"}
    assert r["ringkas"][0]["kelompok"] == "TikTok non-kerkun"


def test_cleanup_only_deletes_evaluated_losers(t):
    a, b = akun(t), akun(t, "uji.dua")
    kalah, belum, menang_di_lain = video(n=1), video(n=2), video(n=3)
    for v, h, e, x in ((kalah, "tidak", True, a), (belum, "tidak", False, a), (menang_di_lain, "tidak", True, a), (menang_di_lain, "winning", True, b)):
        p = tayang(x, 1, video=v)
        sql("update posting set hasil = %s, dievaluasi = case when %s then now() end where id = %s", h, e, p)
    assert t.get("/api/studio/evaluasi").json()["buang"] == 1
    assert t.post("/api/studio/evaluasi/bersihkan").json() == {"dihapus": 1}
    assert not (studio.DASAR / "hasil/v1.mp4").exists() and (studio.DASAR / "hasil/v2.mp4").exists() and (studio.DASAR / "hasil/v3.mp4").exists()
    assert sql("select count(*) from posting where video_id = %s", kalah)[0][0] == 1


def test_tiktok_page_parsing():
    import json
    item = dict(id="77", createTime="1766000000", desc="Halo", author=dict(uniqueId="Akun.Uji"), statsV2=dict(playCount="1082", diggCount="3"))
    d = performa.urai_tiktok(HTML % json.dumps({"__DEFAULT_SCOPE__": {"webapp.video-detail": {"itemInfo": {"itemStruct": item}}}}), "")
    assert (d["views"], d["suka"], d["akun"], d["simpan"]) == (1082, 3, "akun.uji", 0)
    with pytest.raises(performa.TidakTerbaca):
        performa.urai_tiktok("<html>captcha</html>", "")
