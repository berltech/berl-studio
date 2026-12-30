"""TikTok Shop Partner API sebagai creator: otorisasi, produk toko, musik, dan video dengan keranjang kuning.

Hanya layanan posting yang memegang App Secret dan token. Dokumen: partner.tiktokshop.com, Shoppable video Integration Solutions.
"""
import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.request
import uuid
from urllib.parse import urlencode, urlparse

API = "https://open-api.tiktokglobalshop.com"
AUTH = "https://auth.tiktok-shops.com/api/v2/token"
SCOPE = "creator.video.write"
LANGSUNG = 10_000_000
BAGIAN, BAGIAN_MIN = 20 * 1024 * 1024, 5 * 1024 * 1024
MAKS = 500_000_000
SEBAB = {
    105001: "Izin akunnya sudah dicabut. Hubungkan ulang.", 105002: "Izin akunnya kedaluwarsa. Hubungkan ulang.", 105005: "Aplikasi belum punya izin untuk ini. Cek scope-nya, lalu hubungkan ulang.",
    16011007: "Judul produk lebih dari 30 huruf.", 16011009: "Judul produk memuat kata yang ditolak TikTok.", 16011069: "Judul produk tidak boleh memuat tanda baca atau emoji.",
    170001002: "Akun ini belum punya izin TikTok Shop.", 170001003: "Izin TikTok Shop akun ini sedang ditangguhkan.", 170001004: "Izin TikTok Shop akun ini dicabut permanen.",
    170001005: "Akun ini belum menyetujui ketentuan creator TikTok Shop. Buka aplikasi TikTok untuk menyetujuinya.", 170001008: "Akun ini belum lolos verifikasi umur.",
    170001009: "Kategori produknya tidak didukung.", 170001011: "Produknya tidak ada.", 170001012: "Produknya sedang tidak tersedia.", 170001014: "Ditahan oleh pemeriksaan spam TikTok.", 170001015: "Ditahan oleh pemeriksaan risiko TikTok Shop.",
    170001018: "Rekening pembayaran akun ini belum diverifikasi.", 170001019: "Jatah pemeriksaan video akun ini habis untuk hari ini.", 170001020: "Akun ini terlalu sering memposting. Beri jeda dulu.",
    170001030: "Akun ini diblokir TikTok.", 170001031: "Akun ini tidak boleh memposting.", 170001060: "Batas posting akun ini sedang dikurangi karena pelanggaran.",
    170001061: "Batas posting tercapai karena akunnya masih baru di TikTok Shop.", 170001062: "Batas posting TikTok sudah tercapai.", 16015006: "Akun ini belum punya wilayah jualan TikTok Shop.", 16015007: "Akun ini belum punya wilayah jualan TikTok Shop.",
}


class Ditolak(Exception):
    """TikTok menjawab dengan jelas bahwa permintaannya ditolak."""

    def __init__(self, kode, pesan):
        super().__init__(SEBAB.get(kode) or f"TikTok menolak: {pesan or 'tanpa keterangan'} (kode {kode})")
        self.kode = kode


class Putus(Exception):
    """Tidak ada jawaban yang bisa dipastikan. Permintaannya mungkin sudah sampai."""


def aktif():
    return bool(os.environ.get("TTS_APP_KEY") and os.environ.get("TTS_APP_SECRET"))


def _buka(req, batas=60):
    try:
        with urllib.request.urlopen(req, timeout=batas) as r:
            isi = json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            isi = json.loads(e.read())
        except ValueError:
            raise Putus(f"TikTok sedang bermasalah (HTTP {e.code}).") from None
        if not isi.get("code"):
            raise Putus(f"TikTok sedang bermasalah (HTTP {e.code}).") from None
    except (OSError, ValueError) as e:
        # Alamatnya bisa memuat rahasia, jadi hanya jenis kesalahannya yang diteruskan.
        raise Putus(f"Koneksi ke TikTok terputus ({type(e).__name__}).") from None
    if isi.get("code") != 0:
        raise Ditolak(isi.get("code"), str(isi.get("message"))[:200])
    # Search Music di dokumennya tidak dibungkus data.
    return isi.get("data") or {k: v for k, v in isi.items() if k not in ("code", "message", "request_id")}


def tanda_tangan(path, param, badan, rahasia):
    teks = path + "".join(k + str(param[k]) for k in sorted(param) if k not in ("sign", "access_token")) + badan
    return hmac.new(rahasia.encode(), (rahasia + teks + rahasia).encode(), hashlib.sha256).hexdigest()


def panggil(metode, path, akses, param=None, isi=None, file=None):
    rahasia = os.environ["TTS_APP_SECRET"]
    param = {**{k: str(v) for k, v in (param or {}).items()}, "app_key": os.environ["TTS_APP_KEY"], "timestamp": str(int(time.time()))}
    badan = json.dumps(isi, ensure_ascii=False, separators=(",", ":")) if isi is not None else ""
    param["sign"] = tanda_tangan(path, param, badan, rahasia)
    kepala, data = {"content-type": "application/json"}, badan.encode() or None
    if file:
        batas = uuid.uuid4().hex
        kepala["content-type"] = f"multipart/form-data; boundary={batas}"
        data = f'--{batas}\r\nContent-Disposition: form-data; name="data"; filename="video.mp4"\r\nContent-Type: video/mp4\r\n\r\n'.encode() + file.read_bytes() + f"\r\n--{batas}--\r\n".encode()
    return _buka(urllib.request.Request(f"{API}{path}?{urlencode(param)}", data, {**kepala, "x-tts-access-token": akses}, method=metode), 180 if file else 60)


def token(jenis, nilai):
    """jenis: 'get' dengan kode dari halaman izin, atau 'refresh' dengan refresh token."""
    kolom, grant = ("auth_code", "authorized_code") if jenis == "get" else ("refresh_token", "refresh_token")
    d = _buka(urllib.request.Request(f"{AUTH}/{jenis}?" + urlencode({"app_key": os.environ["TTS_APP_KEY"], "app_secret": os.environ["TTS_APP_SECRET"], kolom: nilai, "grant_type": grant})))
    if d.get("user_type") != 1:
        raise Ditolak("user_type", "yang login bukan akun creator. Pakai link dari Studio, bukan link otorisasi toko")
    return d


def profil(akses):
    return panggil("GET", "/affiliate_creator/202508/profiles", akses)


def produk(akses, milik_toko):
    """Akun resmi dan akun marketing memakai produk toko. Affiliate memakai produk di etalasenya."""
    path = "/affiliate_creator/202509/shop_products" if milik_toko else "/affiliate_creator/202405/showcases/products"
    out, lanjut = [], ""
    for _ in range(25):
        d = panggil("GET", path, akses, {"page_size": 20, **({} if milik_toko else {"origin": "SHOWCASE"}), **({"page_token": lanjut} if lanjut else {})})
        out += d.get("products") or []
        lanjut = d.get("next_page_token")
        if not lanjut:
            break
    return out


def cari_musik(akses, kata):
    d = panggil("GET", "/affiliate_creator/202602/music/search", akses, {"keyword": kata, "page_size": 20, "region": "ID", "language": "id-ID"})
    alamat = lambda x: next((u for u in (x or {}).get("url_list") or [] if urlparse(u).scheme == "https"), None)
    return [dict(id=str(m["id"]), judul=m.get("title") or "", penyanyi=m.get("author") or "", durasi=int(float(m.get("duration") or 0)), url=alamat(m.get("play_url"))) for m in d.get("music") or [] if m.get("id")]


def pecah(ukuran):
    """Batas tiap bagian. Bagian terakhir yang terlalu kecil digabung ke sebelumnya."""
    b = [[a, min(a + BAGIAN, ukuran)] for a in range(0, ukuran, BAGIAN)]
    if len(b) > 1 and b[-1][1] - b[-1][0] < BAGIAN_MIN:
        akhir = b.pop()[1]
        b[-1][1] = akhir
    return b


def unggah(akses, f):
    ukuran = f.stat().st_size
    if ukuran > MAKS:
        raise Ditolak("ukuran", "file lebih dari 500 MB")
    if ukuran <= LANGSUNG:
        return panggil("POST", "/affiliate_creator/202505/videos/video_files", akses, file=f)["video_file"]["id"]
    bagian = pecah(ukuran)
    d = panggil("POST", "/open/202512/file/init", akses, isi=dict(file_size=ukuran, file_name="video.mp4", total_chunk_count=len(bagian), file_type="video", target_path="[POST]/affiliate_creator/202607/videos"))
    u = urlparse(d["upload_url"])
    if u.scheme != "https" or not (u.hostname or "").endswith((".tiktokglobalshop.com", ".tiktok-shops.com")):
        raise Ditolak("alamat", "alamat unggahnya tidak dikenal")
    with f.open("rb") as b:
        for i, (a, z) in enumerate(bagian, 1):
            b.seek(a)
            alamat = d["upload_url"] + ("&" if u.query else "?") + urlencode(dict(upload_token=d["upload_token"], chunk_num=i, app_key=os.environ["TTS_APP_KEY"]))
            r = _buka(urllib.request.Request(alamat, b.read(z - a), {"content-type": "video/mp4", "x-tts-access-token": akses}, method="PUT"), 180)
    return r["resource_id"]


def periksa(akses, file_id, produk_id, judul):
    return panggil("POST", "/affiliate_creator/202511/videos/precheck_task", akses, isi=dict(video_info=dict(file_id=file_id), product_link_info=dict(product_id=produk_id, title=judul)))["precheck"]["task_id"]


def hasil_periksa(akses, tugas):
    return panggil("GET", f"/affiliate_creator/202511/videos/precheck_tasks/{tugas}", akses)["precheck_task"]


def terbitkan(akses, file_id, caption, produk_id, judul, musik=None, ai=False):
    v = dict(file_id=file_id, title=caption, is_ai_generated=ai, **({"music_id": musik} if musik else {}))
    return panggil("POST", "/affiliate_creator/202607/videos", akses, isi=dict(video_info=v, product_link_info=dict(product_id=produk_id, title=judul)))["video"]


def status(akses, video):
    return panggil("GET", f"/affiliate_creator/202509/videos/{video}/status", akses)["video"]
