"""Upload otomatis ke TikTok Shop dengan TikTok tiruan. Tidak ada permintaan yang keluar."""
import os
import time
from urllib.parse import parse_qs, urlparse

import psycopg
import pytest
from psycopg.rows import dict_row

from app import otomatis, performa, posting, tiktokshop
from tests.test_studio import c, masuk, sql  # noqa: F401
from tests.test_terbit import akun, t, video  # noqa: F401

TOKEN = dict(access_token="AKSES", refresh_token="SEGAR", access_token_expire_in=time.time() + 6e5, refresh_token_expire_in=time.time() + 6e6, user_type=1, granted_scopes=[tiktokshop.SCOPE])


class Tiruan:
    def __init__(self):
        self.terbit, self.unggah, self.periksa, self.status, self.nama = [], 0, {"result": "SUCCESS"}, {"post_status": "SUCCESS", "post_time": time.time()}, "uji.satu"


@pytest.fixture
def tt(t, monkeypatch):  # noqa: F811
    sql("truncate cari_musik, musik cascade")
    monkeypatch.setenv("TTS_APP_KEY", "kunci")
    monkeypatch.setenv("TTS_APP_SECRET", "rahasia")
    x = Tiruan()
    x.pesan, x.t = [], t
    x.conn = psycopg.connect(os.environ["ADMIN_DATABASE_URL"], autocommit=True, row_factory=dict_row)

    def buka(*a, **k):
        raise AssertionError("tes tidak boleh menghubungi TikTok")

    def terbitkan(*a):
        x.terbit.append(a)
        if isinstance(x.jawab, Exception):
            raise x.jawab
        return x.jawab
    x.jawab = {"id": "7548431509997292816"}

    def unggah(*a):
        x.unggah += 1
        return "file"
    for n, f in dict(_buka=buka, token=lambda *a: TOKEN, profil=lambda a: dict(username=x.nama, user_type="TIKTOK_MARKETING_ACCOUNT"), unggah=unggah, periksa=lambda *a: "tugas", hasil_periksa=lambda *a: x.periksa,
                     terbitkan=terbitkan, status=lambda *a: x.status, produk=lambda *a: [dict(id=11, title="Toner: LSP, 100ml!", added_status="ADDED\n"), dict(id=12, title="Lain", added_status="ADDABLE")],
                     cari_musik=lambda a, k: [dict(id="77", judul="Santai", penyanyi="A", durasi=30, url=None)]).items():
        monkeypatch.setattr(tiktokshop, n, f)
    monkeypatch.setattr(posting, "telegram", lambda m, i, f=None: x.pesan.append((m, i, f)))
    monkeypatch.setattr(performa, "baca_tiktok", lambda link: dict(link=link, akun="uji.satu", views=5, tayang=time.time(), caption=""))
    yield x
    x.conn.close()


def putar(x, n=1):
    for _ in range(n):
        x.conn.execute("update posting set dicoba = null where status = 'terkirim'")
        posting.kirim(x.conn)
        otomatis.putaran(x.conn, posting.file_konten, posting.lewat_telegram, posting.kabari)


def hubungkan(x, aid):
    link = x.t.post(f"/api/studio/akun/{aid}/tiktok").json()["link"]
    state = parse_qs(urlparse(link).query)["state"][0]
    r = x.t.post(f"/api/studio/akun/{aid}/tiktok/selesai", json={"alamat": f"https://contoh.id/?code=TTP_abc&state={state}"})
    assert r.status_code == 202
    putar(x)
    return state


def siap(x, isi=None):
    aid = akun(x.t, kerkun=True)
    hubungkan(x, aid)
    assert x.t.post("/api/studio/jadwal", json={"akun_id": aid, "video": [video()]}).json()["antre"] == 1
    sql("insert into musik (id, judul) values ('77', 'Santai') on conflict do nothing")
    pid = sql("update posting set status = 'terjadwal', jadwal = now() - interval '1 minute', caption = 'Isi', hashtag = '{#a}', produk_id = '11', judul_produk = 'Toner LSP', musik_id = '77' returning id")[0][0]
    return aid, pid


def test_signature_and_chunks():
    a = tiktokshop.tanda_tangan("/p", {"b": 2, "a": 1, "sign": "x"}, '{"z":1}', "r")
    import hashlib, hmac
    assert a == hmac.new(b"r", b'r/pa1b2{"z":1}r', hashlib.sha256).hexdigest()
    mb = 1024 * 1024
    assert tiktokshop.pecah(18 * mb) == [[0, 18 * mb]]
    assert tiktokshop.pecah(22 * mb) == [[0, 22 * mb]]
    assert tiktokshop.pecah(47 * mb) == [[0, 20 * mb], [20 * mb, 40 * mb], [40 * mb, 47 * mb]]


def test_connect_checks_state_account_and_hides_tokens(tt):
    aid = akun(tt.t)
    state = hubungkan(tt, aid)
    a = tt.t.get("/api/studio/akun").json()[0]
    assert a["sambungan"] == "aktif" and a["jumlah_produk"] == 1 and "AKSES" not in str(tt.t.get("/api/studio/jadwal").json())
    assert tt.t.post(f"/api/studio/akun/{aid}/tiktok/selesai", json={"alamat": f"https://contoh.id/?code=x&state={state}"}).status_code == 422
    with psycopg.connect(os.environ["DATABASE_URL"]) as s, pytest.raises(psycopg.errors.InsufficientPrivilege):
        s.execute("select akses from sambungan_tiktok")
    tt.nama = "orang.lain"
    hubungkan(tt, aid)
    a = tt.t.get("/api/studio/akun").json()[0]
    assert a["sambungan"] == "putus" and "@orang.lain" in a["pesan_sambungan"]
    assert sql("select akses, segar, kode from sambungan_tiktok")[0] == (None, None, None)


def test_missing_scope_is_refused(tt, monkeypatch):
    monkeypatch.setattr(tiktokshop, "token", lambda *a: TOKEN | {"granted_scopes": ["creator.showcase.read"]})
    hubungkan(tt, akun(tt.t))
    a = tt.t.get("/api/studio/akun").json()[0]
    assert a["sambungan"] == "putus" and "scope" in a["pesan_sambungan"]


def test_full_automatic_post(tt):
    aid, pid = siap(tt)
    putar(tt, 6)
    assert sql("select status, link from posting where id = %s", pid)[0] == ("tayang", "https://www.tiktok.com/@uji.satu/video/7548431509997292816")
    assert tt.unggah == 1 and len(tt.terbit) == 1
    assert tt.terbit[0][1:] == ("file", "Isi\n\n#a", "11", "Toner LSP", "77", False)
    assert [m for m, *_ in tt.pesan] == ["sendMessage"] and sql("select views from pengukuran")[0][0] == 5


def test_animation_keeps_its_own_voice(tt):
    siap(tt)
    sql("""update posting set isi = '{"jenis": "animasi"}'""")
    putar(tt, 4)
    assert tt.terbit[0][-2:] == (None, True)


def test_lost_answer_never_posts_twice(tt):
    _, pid = siap(tt)
    tt.jawab = tiktokshop.Putus("putus")
    putar(tt, 8)
    assert len(tt.terbit) == 1 and sql("select status, tahap from posting where id = %s", pid)[0] == ("terkirim", "gagal")
    assert not any(m == "sendVideo" for m, *_ in tt.pesan)


def test_crash_while_publishing_is_not_retried(tt):
    siap(tt)
    putar(tt, 1)
    sql("update posting set tahap = 'terbit', rujukan = null, tahap_sejak = now()")
    putar(tt, 4)
    assert not tt.terbit and sql("select tahap from posting")[0][0] == "gagal"


def test_violation_blocks_and_rejection_falls_back(tt):
    siap(tt)
    tt.periksa = {"result": "FAIL", "issues": [{"risk": "Klaim", "suggestions": "Hapus"}]}
    putar(tt, 6)
    assert not tt.terbit and "Klaim" in sql("select pesan from posting")[0][0] and not any(m == "sendVideo" for m, *_ in tt.pesan)
    sql("truncate posting cascade")
    tt.periksa, tt.jawab = {"result": "SUCCESS"}, tiktokshop.Ditolak(170001061, "")
    tt.t.post("/api/studio/jadwal", json={"akun_id": sql("select id from akun_sosmed")[0][0], "video": [video(n=9)]})
    sql("update posting set status = 'terjadwal', jadwal = now(), caption = 'x', produk_id = '11', judul_produk = 'Toner'")
    putar(tt, 6)
    assert len(tt.terbit) == 1 and sum(m == "sendVideo" for m, *_ in tt.pesan) == 1


def test_cancel_before_publish_stops_it(tt):
    _, pid = siap(tt)
    putar(tt, 1)
    assert tt.t.post("/api/studio/jadwal/keputusan", json={"ids": [pid], "keputusan": "batal"}).json()["diubah"] == 1
    putar(tt, 4)
    assert not tt.terbit
    sql("update posting set status = 'terkirim', tahap = 'terbit', rujukan = '1'")
    assert tt.t.post("/api/studio/jadwal/keputusan", json={"ids": [pid], "keputusan": "batal"}).json()["diubah"] == 0


def test_unconnected_account_still_uses_telegram(tt):
    aid, _ = siap(tt)
    tt.t.delete(f"/api/studio/akun/{aid}/tiktok")
    putar(tt, 3)
    assert not tt.terbit and any(m == "sendVideo" for m, *_ in tt.pesan)


def test_one_approval_mode(tt):
    akun(tt.t, "contoh", otomatis=True)
    v = video()
    sql("update video set status = 'jadi'")
    assert tt.t.post("/api/studio/hasil/keputusan", json={"ids": [v], "keputusan": "disetujui"}).json()["dijadwalkan"] == 1
    sql("update posting set status = 'terjadwal', jadwal = now() + interval '1 day'")
    tt.t.post("/api/studio/hasil/keputusan", json={"ids": [v], "keputusan": "ditolak"})
    assert sql("select status from posting")[0][0] == "batal"


def test_changing_product_changes_its_title(tt):
    _, pid = siap(tt)
    sql("update posting set produk_id = null, judul_produk = '', status = 'menunggu'")
    isi = {"jadwal": "2099-01-01T10:00:00+07:00", "caption": "a", "kerkun": True}
    assert tt.t.patch(f"/api/studio/jadwal/{pid}", json=isi | {"produk_id": "12"}).status_code == 422
    assert tt.t.patch(f"/api/studio/jadwal/{pid}", json=isi | {"produk_id": "11"}).status_code == 200
    assert sql("select produk_id, judul_produk from posting")[0] == ("11", "Toner LSP 100ml")


def test_music_requests_are_served(tt):
    hubungkan(tt, akun(tt.t))
    sql("insert into cari_musik (kata) values ('santai')")
    putar(tt)
    assert sql("select hasil, pesan from cari_musik")[0] == (["77"], None)
