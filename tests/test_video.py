import subprocess

import numpy as np
import pytest

from app import daftar, render

HEAD = "Footage,Akun,Template,copy_1,copy_2,produk_1,produk_2,posisi_produk,caption\n"
A, B = "https://drive.google.com/file/d/" + "a" * 28 + "/view?usp=sharing", "https://drive.google.com/open?id=" + "b" * 28


def baca(*rows, pemilik=()):
    return daftar.baca(HEAD + "\n".join(rows), pemilik, "/tidak-ada")


def test_valid_rows():
    siap, masalah = baca(f"{A},@Satu,1,Halo semua,,,,,cap", f"{B},dua,Template 2,Kiri,Kanan,A; B,C,Bawah,", ",,,,,,,,")
    assert not masalah and [r["akun"] for r in siap] == ["satu", "dua"]
    assert siap[0]["footage"] == "drive:" + "a" * 28 and siap[1]["isi"]["posisi_produk"] == "bawah"


def test_one_footage_one_account():
    siap, masalah = baca(f"{A},satu,1,Halo,,,,,", f"{A},satu,1,Hai,,,,,", f"{A},dua,1,Hei,,,,,")
    assert len(siap) == 2 and "sudah dipakai akun @satu" in masalah[0]["pesan"] and masalah[0]["baris"] == 4
    assert baca(f"{A},baru,1,Halo,,,,,", pemilik=[("drive:" + "a" * 28, "lama")])[1]


@pytest.mark.parametrize("row,pesan", [
    (f"{A},satu,1,{'kata ' * 70},,,,,", "terlalu panjang"), (f"{A},satu,2,Kiri,,A,B,,", "copy_2 kosong"), (f"{A},satu,9,Halo,,,,,", "tidak ada"),
    ("https://drive.google.com/drive/folders/" + "c" * 28 + ",satu,1,Halo,,,,,", "bukan folder"), ("../../etc/passwd,satu,1,Halo,,,,,", "Google Drive"),
    (f"{A},satu,1,Halo \U0001F600,,,,,", "emoji"), (f"{A},,1,Halo,,,,,", "wajib"), (f"{A},satu,2,Kiri,Kanan,A,B,atas,", "tengah atau bawah")])
def test_problem_rows(row, pesan):
    siap, masalah = baca(row)
    assert not siap and pesan in masalah[0]["pesan"]


def test_duplicates_and_missing_columns():
    assert "Sama persis" in baca(f"{A},satu,1,Halo semua,,,,,", f"{A},satu,1,halo  SEMUA!,,,,,")[1][0]["pesan"]
    with pytest.raises(render.TidakBisa, match="copy_1"):
        daftar.baca("footage,akun,template\n", (), "/x")


@pytest.mark.parametrize("link", ["http://169.254.169.254/latest", "https://evil.id/spreadsheets/d/" + "a" * 30, "file:///etc/passwd", "https://docs.google.com.evil.id/spreadsheets/d/" + "a" * 30])
def test_only_google_sheets(link):
    with pytest.raises(render.TidakBisa, match="Google Sheets"):
        daftar.unduh_sheet(link)


def test_reads_a_public_sheet():
    assert "Student Name" in daftar.unduh_sheet("https://docs.google.com/spreadsheets/d/1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgvE2upms/edit#gid=0")


def lsp(*rows):
    return daftar.baca(HEAD.replace("Akun,", "Akun,jumlah,") + "\n".join(rows), (), "/x", {"LSP"})


def test_product_code_rows():
    siap, masalah = lsp("lsp,satu,12,1,Halo,,,,,", "LSP,dua,,1,Halo,,,,,", f"{A},satu,,1,Halo,,,,,")
    assert not masalah and [r["jumlah"] for r in siap] == [12, 1, 0] and siap[0]["footage"] == "produk:LSP"
    assert siap[0]["sidik"] != siap[1]["sidik"]


@pytest.mark.parametrize("row,pesan", [("TWC,satu,5,1,Halo,,,,,", "belum punya potongan"), ("LSP,satu,900,1,Halo,,,,,", "angka 1 sampai"),
                                       (f"{A},satu,5,1,Halo,,,,,", "hanya untuk kode produk")])
def test_product_code_problems(row, pesan):
    siap, masalah = lsp(row)
    assert not siap and pesan in masalah[0]["pesan"]


def test_photo_links():
    foto = "https://drive.google.com/file/d/" + "p" * 28 + "/view"
    siap, masalah = baca(f"{A},satu,2,Kiri,Kanan,{foto}; {foto},Madecera,,", f"{B},dua,2,Kiri,Kanan,https://contoh.id/a.png,X,,")
    assert len(siap) == 1 and "link Google Drive" in masalah[0]["pesan"]


def test_photos_are_drawn(tmp_path):
    from PIL import Image
    Image.new("RGB", (800, 800), "red").save(tmp_path / "a.jpg")
    foto = "https://drive.google.com/file/d/" + "p" * 28 + "/view"
    k = render.lapisan("2", dict(copy_1="A", copy_2="B", produk_1=foto, produk_2="; ".join([foto] * 3)), tmp_path, lambda _: tmp_path / "a.jpg")
    x0, y0 = int(0.26 * render.W), int(0.47 * render.H)
    assert k.getpixel((x0, y0))[0] > 200 and k.getpixel((x0, y0))[1] < 30
    (tmp_path / "a.jpg").write_text("bukan gambar")
    with pytest.raises(render.TidakBisa, match="tidak bisa dibaca"):
        render.lapisan("2", dict(copy_1="A", copy_2="B", produk_1=foto, produk_2="C"), tmp_path, lambda _: tmp_path / "a.jpg")


def test_mixes_are_different_enough():
    import random
    from app import campur
    jenis = ["facial", "toner", "krim"]
    clips = [dict(id=i, footage=f"f{i // 2}", peran="pembuka" if i < 20 else "penutup" if i < 40 else "isi", isi_gambar=jenis[i % 3]) for i in range(100)]
    lama = []
    for akun in ("a", "b", "c"):
        lama += [(akun, s) for s in campur.susun(clips, lama, akun, 15, random.Random(2))]
    assert len(lama) == 45
    for i, (a, x) in enumerate(lama):
        assert len({n // 2 for n in x}) == 5 and {jenis[n % 3] for n in x[1:4]} == set(jenis)
        assert all(len(set(x) & set(y)) <= (2 if a == b else 1) for b, y in lama[:i])
    with pytest.raises(render.TidakBisa, match="belum cukup"):
        campur.susun(clips[:30], [], "a", 1)


def test_grading_keeps_skin_and_neutrals():
    import numpy as np
    from app import warna
    r = warna.RESEP["orang"]
    px = np.random.default_rng(1).uniform(0.05, 0.95, (4000, 1)) * np.array([1.0, 0.99, 0.97])
    u = warna.ukur(px, r)
    kulit = warna.olah(np.array([[0.80, 0.62, 0.52]]), r, u)[0]
    abu = warna.olah(np.array([[0.5, 0.5, 0.5]]), r, u)[0]
    assert kulit[0] > kulit[1] > kulit[2] and np.abs(kulit - [0.80, 0.62, 0.52]).max() < 0.1
    assert np.ptp(abu) < 0.04
    assert kulit @ warna.BOBOT >= np.array([0.80, 0.62, 0.52]) @ warna.BOBOT - 0.005
    for resep in warna.RESEP.values():
        naik = warna.olah(np.linspace(0, 1, 50)[:, None] * np.ones(3), resep, warna.ukur(px, resep)) @ warna.BOBOT
        assert (np.diff(naik) > -1e-6).all()


def test_finished_footage_keeps_its_colour():
    head = HEAD.replace("caption", "warna,caption")
    siap, masalah = daftar.baca(head + f"{A},satu,1,Halo,,,,,Asli,\n{A},satu,1,Hai,,,,,,\n{A},satu,1,Hei,,,,,terang,", (), "/x")
    assert siap[0]["isi"]["warna"] == "asli" and "warna" not in siap[1]["isi"] and "asli" in masalah[0]["pesan"]


@pytest.mark.parametrize("gaya", list(render.GAYA))
def test_every_style_draws_readable_text(gaya):
    import numpy as np
    a = np.asarray(render.lapisan("1", {"copy_1": "Copy panjang supaya jadi dua baris di layar", "gaya": gaya}, "/x"))
    isi = a[a[..., 3] > 250][:, :3].astype(int).sum(1)
    assert len(isi) > 5000 and np.percentile(isi, 98) - np.percentile(isi, 2) > 350


def test_style_does_not_make_a_new_video():
    head = HEAD.replace("caption", "gaya,caption")
    siap, masalah = daftar.baca(head + f"{A},satu,1,Halo,,,,,hitam,\n{B},dua,1,Halo,,,,,neon,\n{A},satu,1,Halo,,,,,polos,", (), "/x")
    assert siap[0]["isi"]["gaya"] == "hitam" and "neon" in masalah[0]["pesan"] and "Sama persis" in masalah[1]["pesan"]


def test_staged_copy_swaps_with_the_pictures(tmp_path):
    klip = [tmp_path / f"{i}.mp4" for i in range(5)]
    for i, k in enumerate(klip):
        render.jalankan("ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=c=0x{40 * i:02x}4040:s=1080x1920:r=30:d=2.5", "-pix_fmt", "yuv420p", str(k))
    isi = dict(copy_1="Pembuka", copy_2="Lanjutan yang agak panjang", copy_3="Penutup")
    png = []
    for b in (1, 2, 3):
        png.append(tmp_path / f"{b}.png")
        render.lapisan("3", isi, tmp_path, bagian=b).save(png[-1])
    footage = list(zip(klip, ["pembuka", "isi", "isi", "isi", "penutup"]))
    render.buat(footage, png, tmp_path / "v.mp4")
    a, b = render.pergantian(footage)
    assert (a, b) == (2.2, 7.0)

    def lebar(detik):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(detik), "-i", str(tmp_path / "v.mp4"), "-frames:v", "1", "-vf", "crop=1080:120:0:400,format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
        return int((np.frombuffer(raw, np.uint8).reshape(-1, 1080).max(0) > 235).sum())
    p, l, t = lebar(a - 0.2), lebar(a + 0.2), lebar(b + 0.2)
    assert l > p + 100 and l > t + 100 and lebar(b - 0.2) == pytest.approx(l, abs=6)


def test_staged_copy_needs_all_three_parts(tmp_path):
    with pytest.raises(render.TidakBisa, match="copy_3"):
        render.lapisan("3", dict(copy_1="A", copy_2="B"), tmp_path)
