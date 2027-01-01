"""Alur Studio dengan akun database aslinya. Dijalankan lewat tests/jalankan.sh, di database sementara."""
import io
import os
import zipfile

import psycopg
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import studio
from app.studio_app import app

ADMIN = os.environ["ADMIN_DATABASE_URL"]
if ADMIN.rsplit("/", 1)[-1] not in ("studio_uji", "studio_uji2", "studio_uji3", "studio_uji4"):
    # Tidak memakai assert, karena pesannya ikut mencetak password database.
    raise SystemExit("Tes ini mengosongkan tabel, jadi hanya boleh di database uji.")


def sql(q, *a):
    with psycopg.connect(ADMIN, autocommit=True) as c:
        r = c.execute(q, a)
        return r.fetchall() if r.description else None


@pytest.fixture(scope="module")
def masuk():
    with TestClient(app) as c:
        assert c.post("/api/login", json={"password": os.environ["APP_PASSWORD"]}).status_code == 200
        yield c


@pytest.fixture
def c(masuk):
    for d in ("footage", "gambar", "lembar", "hasil", "produk", "olahan"):
        (studio.DASAR / d).mkdir(parents=True, exist_ok=True)
    sql("truncate video, footage_akun, potongan, kurasi, pustaka, sinkron, permintaan_copy, copy_layar, ide cascade")
    return masuk


def footage(n=1):
    return [sql("insert into pustaka (kunci, nama, folder) values (%s, %s, 'ASET VINY/BSP') returning id", f"drive:{'x' * 20}{i}", f"IMG_{i}.MOV")[0][0] for i in range(n)]


def test_needs_login():
    c = TestClient(app)
    assert c.get("/api/studio/awal").status_code == 401
    assert c.post("/api/login", json={"password": "salah"}).status_code == 401


def test_studio_account_is_limited():
    with psycopg.connect(os.environ["DATABASE_URL"]) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
        c.execute("delete from potongan")


def test_one_footage_many_copies_and_styles(c):
    a, b = footage(2)
    p = dict(mode="satu", template="1", copy=[{"copy_1": f"Copy nomor {i}"} for i in range(3)], bahan=[dict(footage=a, akun="@Satu"), dict(footage=b, akun="dua")], gaya=["putih", "polos"])
    assert c.post("/api/studio/periksa", json=p).json()["siap"] == 6 and not sql("select 1 from video")
    assert c.post("/api/studio/buat", json=p).json()["antre"] == 6
    assert sorted(x[0] for x in sql("select isi->>'gaya' from video")) == ["polos"] * 3 + ["putih"] * 3
    assert c.post("/api/studio/buat", json=p).json() | {"masalah": []} == {"antre": 0, "masalah": [], "sudah_ada": 6}
    p["bahan"] = [dict(footage=a, akun="tiga")]
    assert c.post("/api/studio/periksa", json=p).json()["siap"] == 0
    assert c.post("/api/studio/periksa", json={**p, "gaya": ["neon"]}).status_code == 422


def test_mix_makes_different_videos(c):
    for peran, barang, n in (("pembuka", "krim", 8), ("isi", "toner", 8), ("isi", "serum", 8), ("isi", "krim", 8), ("penutup", "pouch", 8)):
        for i in range(n):
            sql("insert into potongan (produk, footage, mulai, durasi, file, peran, isi_gambar) values ('BSP', %s, 0, 2.4, %s, %s, %s)", f"f-{peran}-{barang}-{i}", f"bsp/{peran}-{barang}-{i}.mp4", peran, barang)
    p = dict(mode="campur", template="1", copy=[{"copy_1": "Halo"}, {"copy_1": "Apa kabar"}], produk="BSP", akun=["satu", "dua"], jumlah=2)
    assert c.post("/api/studio/buat", json=p).json()["antre"] == 8
    susunan = [tuple(x[0]) for x in sql("select array(select jsonb_array_elements_text(isi->'potongan')) from video")]
    assert len(set(susunan)) == 8
    assert len(c.get("/api/studio/produk/bsp/cuplikan").json()) == 5


def test_review_download_delete(c):
    f = studio.DASAR / "hasil" / "satu"
    f.mkdir(exist_ok=True)
    ids = []
    for i in range(2):
        (f / f"{i}.mp4").write_bytes(b"video")
        ids += [sql("""insert into video (batch, baris, footage, akun, template, isi, caption, sidik, status, file, durasi)
                       values ('u', 1, 'k', 'satu', '1', '{"copy_1": "Halo"}', 'cap', %s, 'jadi', %s, 5) returning id""", f"s{i}", f"satu/{i}.mp4")[0][0]]
    assert c.get("/api/studio/unduh?akun=satu").status_code == 404
    assert c.post("/api/studio/hasil/keputusan", json=dict(ids=ids[:1], keputusan="disetujui")).json()["diubah"] == 1
    isi = zipfile.ZipFile(io.BytesIO(c.get("/api/studio/unduh?akun=satu").content))
    assert sorted(isi.namelist()) == ["caption.txt", f"satu-{ids[0]}.mp4"]
    assert c.get("/api/studio/hasil").json()["jumlah"] == dict(jadi=1, disetujui=1, ditolak=0, proses=0, gagal=0)
    assert c.post("/api/studio/hasil/hapus", json=dict(ids=ids)).json() == {"dihapus": 2} and not (f / "0.mp4").exists()


def test_preview_upload_and_copy_requests(c):
    r = c.post("/api/studio/lapisan", json=dict(template="1", isi=dict(copy_1="Halo", gaya="polos")))
    assert Image.open(io.BytesIO(r.content)).size == (540, 960)
    assert c.post("/api/studio/lapisan", json=dict(template="1", isi=dict(copy_1="kata " * 100))).status_code == 422
    assert c.post("/api/studio/footage", files={"file": ("x.exe", b"1")}).status_code == 422
    baru = c.post("/api/studio/footage", files={"file": ("a.mp4", b"isi video")}).json()
    assert c.get("/api/studio/footage?q=a.mp4").json()["rows"][0]["id"] == baru["id"]
    assert c.post("/api/studio/sinkron", json=dict(link="https://contoh.com/drive/folders/abcdefghijklmnop")).status_code == 422
    assert c.post("/api/studio/copy", json=dict(produk="BSP", template="1")).status_code == 202
    assert len(c.get("/api/studio/copy?produk=BSP").json()["antre"]) == 1
    n = sql("insert into copy_layar (permintaan_id, produk, template, isi, sudut) select id, 'BSP', '1', '{\"copy_1\": \"Halo\"}', 's' from permintaan_copy returning id")[0][0]
    assert c.patch(f"/api/studio/copy/{n}", json=dict(status="dibuang", alasan="kaku")).status_code == 200
    assert c.get("/api/studio/copy?produk=BSP").json()["copy"] == []


def test_material_labels(c):
    ids = footage(2)
    assert c.post("/api/studio/bahan", json=dict(produk="bsp", footage=ids)).json() == dict(antre=2, sudah_ada=0)
    assert c.post("/api/studio/bahan", json=dict(produk="BSP", footage=ids)).json() == dict(antre=0, sudah_ada=2)
    k = sql("select id from kurasi order by id")[0][0]
    assert c.patch(f"/api/studio/bahan/{k}", json=dict(peran="isi")).status_code == 409
    sql("update kurasi set status = 'manual' where id = %s", k)
    assert c.patch(f"/api/studio/bahan/{k}", json=dict(peran="isi", barang="toner")).status_code == 200
    assert sql("select status, peran, barang from kurasi where id = %s", k) == [("potong", "isi", "toner")]
    assert c.get("/api/studio/bahan?produk=BSP").json()["produk"][0]["jalan"] == 2


def test_script_rejection_needs_reason(c):
    i = sql("insert into ide (brand, judul, sudut, sumber, bukti) values ('B Erl', 'j', 's', 'umum', 'b') returning id")[0][0]
    n = sql("""insert into naskah (ide_id, brand, produk, topik, platform, format, durasi, kerkun, hook, adegan, caption, hashtag, varian, status)
               values (%s, 'B Erl', 'p', 't', 'tiktok', 'footage', 15, false, 'h', '[]', 'c', '{}', '[]', 'menunggu') returning id""", i)[0][0]
    u = f"/api/studio/naskah/{n}/keputusan"
    assert c.post(u, json=dict(keputusan="ditolak")).status_code == 422
    assert c.post(u, json=dict(keputusan="ditolak", alasan="kaku")).status_code == 200
    assert c.get("/api/studio/naskah?status=ditolak").json()["rows"][0]["alasan"] == "kaku"


def test_demo_account_can_only_look(c, monkeypatch):
    luar = {"x-forwarded-for": "203.0.113.9"}
    d = TestClient(app)
    assert d.post("/api/login", json={"password": "coba-demo"}).status_code == 401
    monkeypatch.setenv("DEMO_PASSWORD", "coba-demo")
    assert d.post("/api/login", json={"password": "coba-demo"}, headers=luar).status_code == 200
    assert d.get("/api/studio/hasil", headers=luar).status_code == 200
    for metode, alamat in (("POST", "studio/hasil/keputusan"), ("POST", "studio/animasi"), ("DELETE", "studio/animasi/1"), ("POST", "studio/hasil/hapus")):
        assert d.request(metode, f"/api/{alamat}", json={}, headers=luar).status_code == 403, alamat
    monkeypatch.setenv("DEMO_PASSWORD", "")
    assert d.get("/api/studio/hasil", headers=luar).status_code == 401


def test_public_link_refuses_owner_and_worker(c):
    luar = {"x-forwarded-for": "203.0.113.9"}
    d = TestClient(app)
    assert d.post("/api/login", json={"password": os.environ["APP_PASSWORD"]}, headers=luar).status_code == 401
    assert d.get("/api/pabrik/masukan", headers={**luar, "x-pabrik": os.environ["PABRIK_TOKEN"]}).status_code == 404
    for _ in range(12):
        r = d.post("/api/login", json={"password": "salah"}, headers=luar)
    assert r.status_code == 429
    assert d.post("/api/login", json={"password": os.environ["APP_PASSWORD"]}).status_code == 200
