"""Copy per adegan: teks selalu menempel ke klip yang adegannya cocok. Tidak butuh database."""
import subprocess

import numpy as np
import pytest

from app import cerita, render

ADA = {"cuci": dict(letak="atas", keterangan="", klip=[dict(id=i, footage=f"f{i % 2}") for i in (1, 2, 3)]), "pouch": dict(keterangan="", klip=[dict(id=i, footage="g") for i in (4, 5)]), "orang-toner": dict(keterangan="", klip=[dict(id=6, footage="h")])}
ALUR = [dict(adegan="cuci", teks="Busanya lembut"), dict(adegan="cuci", teks="Diusap pelan"), dict(adegan="pouch", teks="Semua muat di sini")]


def test_every_clip_matches_its_scene():
    for ids in cerita.pilih(ALUR, ADA, dict(susunan=[], pakai={}), 12):
        assert {ids[0], ids[1]} <= {1, 2, 3} and ids[0] != ids[1] and ids[2] in (4, 5)


def test_never_repeats_and_stops_when_exhausted():
    semua = cerita.pilih(ALUR, ADA, dict(susunan=[[1, 2, 4]], pakai={}), 50)
    assert len({tuple(x) for x in semua}) == len(semua) == 11 and [1, 2, 4] not in semua


@pytest.mark.parametrize("ubah,pesan", [(dict(adegan="tidak-ada"), "tidak ada"), (dict(teks=" "), "kosong"), (dict(teks="satu dua tiga empat lima enam tujuh delapan sembilan"), "kata")])
def test_rejects_scenes_that_cannot_work(tmp_path, ubah, pesan):
    with pytest.raises(render.TidakBisa, match=pesan):
        cerita.periksa([*ALUR[:2], {**ALUR[2], **ubah}], ADA, tmp_path)


def test_rejects_more_uses_than_clips(tmp_path):
    with pytest.raises(render.TidakBisa, match="klipnya hanya 1"):
        cerita.periksa([dict(adegan="orang-toner", teks="a"), dict(adegan="orang-toner", teks="b"), ALUR[0]], ADA, tmp_path)


def test_same_text_stays_on_screen_across_scenes():
    detik, teks = cerita.tahapan([dict(adegan="a", teks="Halo"), dict(adegan="b", teks="Halo"), dict(adegan="c", teks="Dadah semua")])
    assert [t[0] for t in teks] == ["Halo", "Dadah semua"] and teks[0][2] == teks[1][1] == round(detik[0] + detik[1], 3)


def test_text_changes_exactly_with_the_picture(tmp_path):
    klip = []
    for i, w in enumerate(("202020", "606060", "a0a0a0")):
        klip.append(tmp_path / f"{i}.mp4")
        render.jalankan("ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=c=0x{w}:s=1080x1920:r=30:d=2.4", "-pix_fmt", "yuv420p", str(klip[-1]))
    alur = [dict(adegan="a", teks="Satu"), dict(adegan="b", teks="Kalimat yang jauh lebih panjang"), dict(adegan="c", teks="Tiga")]
    detik, teks = cerita.tahapan(alur)
    png = []
    for i, (t, _, _, _) in enumerate(teks):
        png.append(tmp_path / f"{i}.png")
        render.lapisan("1", {"copy_1": t}, tmp_path).save(png[-1])
    durasi = render.buat(list(zip(klip, detik)), png, tmp_path / "v.mp4", [(a, b) for _, a, b, _ in teks])
    assert durasi == pytest.approx(sum(detik), abs=0.12)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(tmp_path / "v.mp4"), "-vf", "crop=1080:120:0:400,format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, 120, 1080)
    latar, lebar = f[:, 60, 5].astype(int), (f.max(1) > 235).sum(1)
    ganti_gambar, ganti_teks = [np.nonzero(np.abs(np.diff(x.astype(int))) > n)[0].tolist() for x, n in ((latar, 30), (lebar, 60))]
    assert len(ganti_gambar) == 2 and all(abs(a - b) <= 1 for a, b in zip(ganti_gambar, ganti_teks))


def test_text_moves_down_when_the_face_is_on_top(tmp_path):
    atas, bawah = [np.nonzero(np.asarray(render.lapisan("1", {"copy_1": "Busanya banyak", "letak": x}, tmp_path))[..., 3].max(1))[0] for x in ("atas", "bawah")]
    assert atas[-1] < 1920 * 0.36 and bawah[0] > 1920 * 0.58 and bawah[-1] < 1920 * 0.76
    _, teks = cerita.tahapan([dict(adegan="a", teks="Sama"), dict(adegan="b", teks="Sama")], ["atas", "bawah"])
    assert [t[3] for t in teks] == ["atas", "bawah"]
