"""Mesin one to many: satu footage ditambah copy menjadi satu video 1080x1920 tanpa suara."""
import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import warna

W, H, FPS = 1080, 1920, 30
FONT = Path(__file__).parent / "outfit.ttf"
INK, KERTAS = (24, 16, 20, 255), (255, 255, 255, 255)
# Tepi abu tipis supaya kotaknya tetap terlihat di latar putih.
TEPI = (214, 208, 211, 255)
# kotak: warna latar, atau None untuk tulisan polos bergaris luar. baris: latar mengikuti panjang tiap baris, seperti gaya tulisan TikTok.
GAYA = {
    "putih": dict(nama="Kotak putih", kotak=KERTAS, tepi=TEPI, huruf=INK),
    "hitam": dict(nama="Kotak hitam", kotak=(20, 16, 18, 255), huruf=KERTAS),
    "pink": dict(nama="Kotak pink", kotak=(196, 52, 118, 255), huruf=KERTAS),
    "emas": dict(nama="Kotak emas", kotak=(246, 214, 140, 255), huruf=INK),
    "baris": dict(nama="Putih per baris", kotak=KERTAS, tepi=TEPI, huruf=INK, baris=True),
    "polos": dict(nama="Tanpa kotak, tulisan putih", kotak=None, huruf=KERTAS, garis=(16, 12, 14, 255)),
    "polos-gelap": dict(nama="Tanpa kotak, tulisan hitam", kotak=None, huruf=INK, garis=KERTAS),
}

# Kotak ditulis sebagai pecahan layar (kiri, atas, kanan, bawah), diukur dari gambar template pemilik.
TEMPLATE = {
    "1": {"nama": "Satu copy di atas", "wajib": ["copy_1"],
          "elemen": [("copy_1", (0.09, 0.19, 0.91, 0.34), 76, 40, 4)]},
    "2": {"nama": "Perbandingan kiri dan kanan", "wajib": ["copy_1", "copy_2", "produk_1", "produk_2"],
          "elemen": [("copy_1", (0.04, 0.19, 0.485, 0.34), 60, 34, 4), ("copy_2", (0.515, 0.19, 0.96, 0.34), 60, 34, 4),
                     ("produk_1", (0.04, 0.42, 0.485, 0.66), 42, 28, 9), ("produk_2", (0.515, 0.42, 0.96, 0.66), 42, 28, 9)]},
    # Tiga copy di tempat yang sama, tampil bergantian. Orang menonton lebih lama karena menunggu lanjutannya.
    "3": {"nama": "Copy bertahap: pembuka, lanjutan, penutup", "wajib": ["copy_1", "copy_2", "copy_3"], "bertahap": True,
          "elemen": [(f"copy_{i}", (0.09, 0.19, 0.91, 0.34), 76, 40, 4) for i in (1, 2, 3)]},
}


# Sketsa menaruh produk di tengah. Pada footage orang berdiri dekat, posisi itu menutup wajah, jadi ada pilihan lebih bawah.
POSISI_PRODUK = {"tengah": 0.0, "bawah": 0.14}


class TidakBisa(Exception):
    """Pesan yang aman dan berguna untuk ditampilkan ke tim."""


@lru_cache(maxsize=64)
def huruf(ukuran):
    f = ImageFont.truetype(str(FONT), ukuran)
    f.set_variation_by_axes([600])
    return f


class Butir(str):
    """Baris pertama dari satu paragraf."""


def pecah(teks, font, lebar):
    baris = []
    for paragraf in teks.split("\n"):
        awal = len(baris)
        isi = ""
        for kata in paragraf.split():
            coba = f"{isi} {kata}".strip()
            if font.getlength(coba) <= lebar:
                isi = coba
            elif font.getlength(kata) > lebar:
                return None
            else:
                baris.append(isi)
                isi = kata
        baris.append(isi)
        # Penanda awal butir dipakai untuk memberi jarak antar produk.
        if len(baris) > awal:
            baris[awal] = Butir(baris[awal])
    return [b for b in baris if b]


def seimbang(teks, font, lebar, jumlah):
    """Memperkecil lebar baris selama jumlah barisnya tetap, supaya tidak ada satu kata tertinggal di baris terakhir."""
    hasil = pecah(teks, font, lebar)
    for persen in range(95, 45, -5):
        coba = pecah(teks, font, lebar * persen / 100)
        if not coba or len(coba) > jumlah:
            break
        hasil = coba
    return hasil


def tulis(kanvas, nama, teks, kotak, besar, kecil, maks_baris, gaya="putih"):
    if re.search(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]", teks):
        raise TidakBisa(f"{nama} berisi emoji. Hapus emojinya, tambahkan saat upload di TikTok kalau perlu.")
    x0, y0, x1, y1 = kotak[0] * W, kotak[1] * H, kotak[2] * W, kotak[3] * H
    daftar = nama.startswith("produk")
    for ukuran in range(besar, kecil - 1, -2):
        font, px, py = huruf(ukuran), int(ukuran * 0.55), int(ukuran * 0.42)
        baris = pecah(teks, font, x1 - x0 - 2 * px)
        tinggi = round(ukuran * 1.18)
        jeda = round(ukuran * 0.35) if daftar else 0
        ruang = len(baris) * tinggi + jeda * (sum(isinstance(b, Butir) for b in baris) - 1) + 2 * py if baris else 0
        if baris and len(baris) <= maks_baris and ruang <= y1 - y0:
            break
    else:
        raise TidakBisa(f"{nama} terlalu panjang untuk template ini. Pendekkan jadi sekitar {maks_baris * 12} huruf.")
    if not daftar:
        baris = seimbang(teks, font, x1 - x0 - 2 * px, len(baris))
    lebar = max(font.getlength(b) for b in baris) + 2 * px
    tengah, atas, bawah = (x0 + x1) / 2, y0, y0 + ruang
    d = ImageDraw.Draw(kanvas)
    g, sudut = GAYA[gaya], round(ukuran * 0.4)
    garis = round(ukuran * 0.085) if g["kotak"] is None else 0
    if g["kotak"] and not g.get("baris"):
        d.rounded_rectangle((tengah - lebar / 2, atas, tengah + lebar / 2, bawah), radius=sudut, fill=g["kotak"], outline=g.get("tepi"), width=3)
    y = atas + py
    for i, b in enumerate(baris):
        y += jeda if i and isinstance(b, Butir) else 0
        if g.get("baris"):
            # Tumpang tindih sedikit supaya antar baris tidak ada celah.
            w = font.getlength(b) + 2 * px
            d.rounded_rectangle((tengah - w / 2, y - py * 0.35, tengah + w / 2, y + tinggi + py * 0.35), radius=round(ukuran * 0.3), fill=g["kotak"])
        d.text((tengah, y + tinggi / 2), b, font=font, fill=g["huruf"], anchor="mm", stroke_width=garis, stroke_fill=g.get("garis"))
        y += tinggi


def tempel_foto(kanvas, file, kotak):
    foto = Image.open(file).convert("RGBA")
    x0, y0, x1, y1 = (round(v * s) for v, s in zip(kotak, (W, H, W, H)))
    foto.thumbnail((x1 - x0, y1 - y0), Image.LANCZOS)
    kanvas.alpha_composite(foto, ((x0 + x1 - foto.width) // 2, y0))


def link_foto(teks):
    """ID Google Drive bila kolom produk berisi link foto, dipisah titik koma. Kosong bila isinya nama produk biasa."""
    bagian = [b.strip() for b in teks.split(";") if b.strip()]
    if not any(b.startswith("http") for b in bagian):
        return []
    ids = [m[1] for b in bagian if "drive.google.com" in b and "/folders/" not in b and (m := re.search(r"(?:/d/|[?&]id=)([\w-]{20,})", b))]
    if len(ids) != len(bagian):
        raise TidakBisa("Foto produk harus link Google Drive ke satu file gambar, dipisah titik koma.")
    if len(ids) > 4:
        raise TidakBisa("Maksimal 4 foto produk di satu sisi.")
    return ids


def susun_foto(kanvas, files, kotak):
    """Satu foto memenuhi kotak. Dua sampai empat foto dibagi dalam dua kolom."""
    kolom = 1 if len(files) == 1 else 2
    baris = (len(files) + kolom - 1) // kolom
    x0, y0, x1, y1 = (round(v * s) for v, s in zip(kotak, (W, H, W, H)))
    jarak = 14
    lebar, tinggi = (x1 - x0 - jarak * (kolom - 1)) // kolom, (y1 - y0 - jarak * (baris - 1)) // baris
    for i, file in enumerate(files):
        try:
            foto = ImageOps.exif_transpose(Image.open(file)).convert("RGBA")
        except Exception:
            raise TidakBisa("Foto produk tidak bisa dibaca. Pakai JPG, PNG, atau WebP.") from None
        foto.thumbnail((lebar, tinggi), Image.LANCZOS)
        if foto.getextrema()[3][0] == 255:
            sudut = Image.new("L", foto.size)
            ImageDraw.Draw(sudut).rounded_rectangle((0, 0, foto.width - 1, foto.height - 1), radius=28, fill=255)
            foto.putalpha(sudut)
        r, k = divmod(i, kolom)
        di_baris = min(kolom, len(files) - r * kolom)
        geser = (kolom - di_baris) * (lebar + jarak) // 2
        kanvas.alpha_composite(foto, (x0 + geser + k * (lebar + jarak) + (lebar - foto.width) // 2, y0 + r * (tinggi + jarak)))


def lapisan(template, isi, folder_produk, ambil_foto=None, bagian=1):
    """Template bertahap hanya menggambar satu bagian, tapi semua bagiannya tetap diperiksa. ambil_foto mengubah ID Drive menjadi file. Tanpa itu, link hanya diperiksa bentuknya."""
    t = TEMPLATE.get(template)
    if not t:
        raise TidakBisa(f"Template {template} tidak ada. Pilih {' atau '.join(TEMPLATE)}.")
    posisi = (isi.get("posisi_produk") or "tengah").lower()
    if posisi not in POSISI_PRODUK:
        raise TidakBisa("Kolom posisi_produk diisi tengah atau bawah.")
    gaya = isi.get("gaya") or "putih"
    if gaya not in GAYA:
        raise TidakBisa(f"Gaya {gaya} tidak ada. Pilih {', '.join(GAYA)}.")
    kanvas = utama = Image.new("RGBA", (W, H))
    for nama, kotak, besar, kecil, maks in t["elemen"]:
        if isi.get("letak") == "bawah" and nama.startswith("copy"):
            kotak = (kotak[0], kotak[1] + 0.41, kotak[2], kotak[3] + 0.41)
        if t.get("bertahap"):
            kanvas = utama if nama == f"copy_{bagian}" else Image.new("RGBA", (W, H))
        if nama.startswith("produk"):
            geser = POSISI_PRODUK[posisi]
            kotak = (kotak[0], kotak[1] + geser, kotak[2], kotak[3] + geser)
        teks = (isi.get(nama) or "").strip()
        if not teks:
            raise TidakBisa(f"Kolom {nama} kosong, padahal wajib untuk template {template}.")
        ids = link_foto(teks) if nama.startswith("produk") else []
        if ids:
            if ambil_foto:
                susun_foto(kanvas, [ambil_foto(i) for i in ids], kotak)
            continue
        foto = next((f for f in Path(folder_produk).glob("*.png") if f.stem.lower() == teks.lower()), None) if nama.startswith("produk") else None
        if foto:
            tempel_foto(kanvas, foto, kotak)
        else:
            tulis(kanvas, nama, re.sub(r"\s*;\s*", "\n", teks) if nama.startswith("produk") else teks, kotak, besar, kecil, maks, gaya)
    return utama


def jalankan(*args):
    r = subprocess.run(["nice", "-n", "10", *args], capture_output=True, text=True, timeout=900)
    if r.returncode:
        raise RuntimeError(r.stderr[-600:])
    return r.stdout


def info(file):
    try:
        d = json.loads(jalankan("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(file)))
        v = next(s for s in d["streams"] if s["codec_type"] == "video")
        return float(d["format"]["duration"]), v.get("color_transfer", "")
    except (RuntimeError, StopIteration, KeyError, ValueError):
        raise TidakBisa("File footage bukan video yang bisa dibaca.") from None


def siapkan(sumber, tujuan, maks_detik=90, olah_warna=True):
    """Menyeragamkan footage sekali saja. Hasilnya dipakai ulang untuk semua copy."""
    durasi, transfer = info(sumber)
    if durasi < 2:
        raise TidakBisa("Footage kurang dari 2 detik.")
    hdr = "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv," \
        if transfer in ("arib-std-b67", "smpte2084") else ""
    sementara, lut = tujuan.with_suffix(".part.mp4"), tujuan.with_suffix(".cube")
    # Resep "orang" paling ringan, supaya warna kulit tetap wajar.
    olah = warna.saringan(sumber, "orang", lut, hdr) if olah_warna else ""
    jalankan("ffmpeg", "-v", "error", "-y", "-i", str(sumber), "-t", str(maks_detik), "-an", "-vf",
             f"{hdr}scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},fps={FPS},setsar=1,{olah}format=yuv420p",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-threads", "6", str(sementara))
    lut.unlink(missing_ok=True)
    sementara.replace(tujuan)


PANJANG = {"pembuka": 2.2, "isi": 1.6, "penutup": 2.4}


def detik(p):
    """Lama satu potongan: dari perannya, atau langsung angka detik."""
    return PANJANG[p] if isinstance(p, str) else p


ZOOM = 0.05


def gerak(nomor, detik):
    """Zoom halus bergantian maju dan mundur. Filter perspective dipakai karena geserannya bisa kurang dari satu piksel, jadi tidak bergetar."""
    n = round(detik * FPS)
    z = f"{ZOOM / 2}*(on/{n})" if nomor % 2 == 0 else f"{ZOOM / 2}*(1-on/{n})"
    return (f"perspective=x0='W*{z}':y0='H*{z}':x1='W-W*{z}':y1='H*{z}':x2='W*{z}':y2='H-H*{z}':x3='W-W*{z}':y3='H-H*{z}'"
            ":interpolation=cubic:sense=source:eval=frame")


def pergantian(footage):
    """Detik saat copy kedua dan ketiga muncul. Pada video campuran, pas dengan pergantian gambarnya."""
    if isinstance(footage, list):
        lama = [detik(p) for _, p in footage]
        return round(lama[0], 3), round(sum(lama[:-1]), 3)
    durasi = info(footage)[0]
    return round(min(3.0, durasi * 0.34), 3), round(durasi * 0.7, 3)


def buat(footage, png, tujuan, tampil=None):
    """footage: satu file, atau daftar (file, peran) untuk video campuran. png: satu lapisan, atau beberapa lapisan yang tampil bergantian.
    tampil: (mulai, selesai) tiap lapisan. Kalau kosong, pergantiannya mengikuti template bertahap."""
    lapis = png if isinstance(png, list) else [png]
    if tampil:
        waktu = [f":enable='gte(t,{a})*lt(t,{b + (1 if i == len(tampil) - 1 else 0)})'" for i, (a, b) in enumerate(tampil)]
    elif len(lapis) == 1:
        waktu = [""]
    else:
        a, b = pergantian(footage)
        waktu = [f":enable='lt(t,{a})'", f":enable='gte(t,{a})*lt(t,{b})'", f":enable='gte(t,{b})'"]

    def tempel(dari, awal):
        rantai = ""
        for i, w in enumerate(waktu):
            rantai += f"[{dari if i == 0 else f'o{i}'}][{awal + i}:v]overlay=0:0:format=auto{w}" + (f"[o{i + 1}];" if i < len(waktu) - 1 else "")
        return rantai + ",format=yuv420p"
    sementara = tujuan.with_suffix(".part.mp4")
    if isinstance(footage, list):
        masukan = [x for f, _ in footage for x in ("-i", str(f))]
        n = len(footage)
        potong = "".join(f"[{i}:v]trim=duration={detik(p)},setpts=PTS-STARTPTS,{gerak(i, detik(p))}[v{i}];" for i, (_, p) in enumerate(footage))
        saring = potong + "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[g];" + tempel("g", n)
    else:
        masukan, saring = ["-i", str(footage)], tempel("0:v", 1)
    jalankan("ffmpeg", "-v", "error", "-y", *masukan, *(x for p in lapis for x in ("-i", str(p))), "-filter_complex", saring,
             "-an", "-map_metadata", "-1", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-maxrate", "12M", "-bufsize", "24M",
             "-threads", "6", "-movflags", "+faststart", str(sementara))
    sementara.replace(tujuan)
    durasi = info(tujuan)[0]
    jalankan("ffmpeg", "-v", "error", "-y", "-ss", str(durasi / 3), "-i", str(tujuan), "-frames:v", "1", "-vf", "scale=540:-2", "-q:v", "4",
             str(tujuan.with_suffix(".jpg")))
    return durasi
