"""Alat tiktok-agent-skill: dipanggil seperti agent memanggilnya, tanpa internet."""
import pytest
from pydantic import ValidationError

from app import konten_tiktok as t


def test_hook_and_caption():
    assert "VERDICT" in t.nilai_hook("Pantyliner dari pagi belum diganti?", "Pantyliner seharian", "pantyliner")
    assert "FRONT" in t.cek_caption("pantyliner", "Pantyliner dari pagi belum diganti? #berl #manjacare #pantyliner")
    assert "VERDICT" in t.nilai_hook("--json bukan pilihan")


def test_safe_zone_retention_analytics_shop():
    assert "harga" in t.cek_area_aman([t.Kotak(nama="harga", x=950, y=900, lebar=100, tinggi=100)])
    r = t.baca_retensi([t.Titik(detik=a, persen=b) for a, b in ((0, 100), (1, 70), (3, 50), (6, 45), (8, 20), (20, 15))], [t.Ucapan(mulai=6, selesai=8, teks="kalimat yang bikin pergi")])
    assert "kalimat yang bikin pergi" in r
    assert "video" in t.ringkas_analitik([t.BarisAnalitik(judul=f"Video {i}", views=100 * i, suka=i, durasi=40, rata_tonton=i) for i in range(1, 13)]).lower()
    assert "GPM" in t.hitung_toko(1000, 5, 500000)


def test_bad_input_is_refused():
    with pytest.raises(ValidationError): t.Kotak(nama="a:1;rm", x=1, y=1, lebar=1, tinggi=1)
