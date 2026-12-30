"""Performa setelah tayang: membaca views TikTok dari halaman publik, dan menentukan winning.

Winning diukur dari views hari ketiga, dibandingkan median akun itu sendiri. Instagram, TikTok kerkun, dan TikTok non-kerkun dinilai terpisah.
"""
import json
import os
import re
import statistics
import urllib.request
from urllib.parse import urlparse

BATAS = float(os.environ.get("BATAS_WINNING", 1.5))
MINIMAL = 5
AGEN = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0 Safari/537.36"
KELOMPOK = "case when a.platform = 'instagram' then 'Instagram' when p.kerkun then 'TikTok kerkun' else 'TikTok non-kerkun' end"


class TidakTerbaca(Exception):
    """Pesan yang aman untuk ditampilkan ke tim."""


def rapikan_link(link):
    """Mengembalikan (platform, link baku). Hanya alamat TikTok dan Instagram yang diterima."""
    u = urlparse(link.strip())
    host = (u.hostname or "").lower()
    if u.scheme == "https" and (host == "tiktok.com" or host.endswith(".tiktok.com")):
        if m := re.match(r"/@([\w.]+)/(video|photo)/(\d{10,25})", u.path):
            return "tiktok", f"https://www.tiktok.com/@{m[1]}/{m[2]}/{m[3]}"
        if host in ("vt.tiktok.com", "vm.tiktok.com") or u.path.startswith("/t/"):
            return "tiktok", f"https://{host}{u.path}"
    if u.scheme == "https" and host in ("instagram.com", "www.instagram.com"):
        if m := re.match(r"/(?:[\w.]+/)?(reels?|p)/([\w-]{5,40})", u.path):
            return "instagram", f"https://www.instagram.com/{'p' if m[1] == 'p' else 'reel'}/{m[2]}/"
    raise TidakTerbaca("Link harus berupa link video TikTok atau Reel dan post Instagram.")


class HanyaTiktok(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urlparse(newurl)
        if u.scheme != "https" or not ((u.hostname or "") == "tiktok.com" or (u.hostname or "").endswith(".tiktok.com")):
            raise TidakTerbaca("Link itu mengarah ke luar TikTok.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def baca_tiktok(link):
    """Angka dari halaman video publik. TikTok bisa menolak sewaktu-waktu, dan saat itu angkanya diisi manual."""
    try:
        buka = urllib.request.build_opener(HanyaTiktok)
        with buka.open(urllib.request.Request(link, headers={"User-Agent": AGEN, "Accept-Language": "id"}), timeout=20) as r:
            akhir, isi = r.geturl(), r.read(4_000_000).decode("utf-8", "replace")
    except OSError:
        raise TidakTerbaca("TikTok tidak menjawab. Coba lagi nanti, atau isi angkanya manual.") from None
    return urai_tiktok(isi, akhir)


def urai_tiktok(isi, akhir):
    m = re.search(r'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>', isi, re.S)
    try:
        item = json.loads(m[1])["__DEFAULT_SCOPE__"]["webapp.video-detail"]["itemInfo"]["itemStruct"]
        s = item.get("statsV2") or item["stats"]
        n = lambda k: int(s.get(k) or 0)
        akun = item["author"]["uniqueId"]
        return dict(link=f"https://www.tiktok.com/@{akun}/{'photo' if item.get('imagePost') else 'video'}/{item['id']}", akun=akun.lower(), tayang=int(item["createTime"]),
                    caption=item.get("desc", "")[:1500], views=n("playCount"), suka=n("diggCount"), komentar=n("commentCount"), bagi=n("shareCount"), simpan=n("collectCount"))
    except (TypeError, KeyError, ValueError):
        raise TidakTerbaca("Angkanya tidak terbaca dari TikTok. Cek videonya publik, atau isi angkanya manual.") from None


def catat(conn, posting_id, angka, sumber):
    conn.execute("insert into pengukuran (posting_id, views, suka, komentar, bagi, simpan, sumber) values (%s, %s, %s, %s, %s, %s, %s)",
                 (posting_id, angka["views"], angka.get("suka"), angka.get("komentar"), angka.get("bagi"), angka.get("simpan"), sumber))
    # Hari ketiga dibaca sekali. Setelah lewat 4 hari angkanya tidak lagi sebanding, jadi tidak dipakai menilai.
    conn.execute("""update posting set views_h3 = %s where id = %s and views_h3 is null and not lama
                    and now() - tayang between interval '71 hours' and interval '96 hours'""", (angka["views"], posting_id))


def nilai(conn):
    """Menilai semua posting yang sudah punya angka hari ketiga. Yang datanya belum cukup dinilai lagi saat datanya bertambah."""
    rows = conn.execute(f"""select p.id, p.akun_id, {KELOMPOK} kelompok, p.views_h3, p.hasil from posting p join akun_sosmed a on a.id = p.akun_id
                            where p.views_h3 is not null order by p.tayang desc""").fetchall()
    n = 0
    for x in rows:
        if x["hasil"] in ("winning", "tidak"):
            continue
        lain = [y["views_h3"] for y in rows if y["id"] != x["id"] and y["akun_id"] == x["akun_id"] and y["kelompok"] == x["kelompok"]][:30]
        if len(lain) < MINIMAL:
            conn.execute("update posting set hasil = 'kurang' where id = %s and hasil is null", (x["id"],))
            continue
        tengah = int(statistics.median(lain))
        conn.execute("update posting set hasil = %s, median = %s where id = %s", ("winning" if x["views_h3"] >= max(1, tengah) * BATAS else "tidak", tengah, x["id"]))
        n += 1
    return n


def ringkas(x):
    i = x["isi"]
    return {k: v for k, v in dict(posting=x["id"], akun=x["akun"], brand=x["brand"], kelompok=x["kelompok"], hasil=x["hasil"], views_hari_ketiga=x["views_h3"], median_akun=x["median"],
            tayang=x["tayang"].strftime("%a %d %b %H:%M"), jenis=i.get("jenis"), produk=i.get("produk"), copy=i.get("copy"), gaya_tulisan=i.get("gaya"),
            adegan=i.get("adegan"), caption=(x["caption"] or "")[:200], evaluasi=x["evaluasi"]).items() if v not in (None, "", [])}


def contoh(conn, brand=None, n=8):
    """Bahan belajar untuk agent penulis dan riset: yang paling menang dan yang paling kalah."""
    q = f"""select p.*, a.nama akun, a.brand, {KELOMPOK} kelompok from posting p join akun_sosmed a on a.id = p.akun_id
            where p.hasil = %s and (%s::text is null or a.brand = %s) and p.tayang > now() - interval '90 days'
            order by p.views_h3::float / greatest(p.median, 1) {{}} limit %s"""
    menang = conn.execute(q.format("desc"), ("winning", brand, brand, n)).fetchall()
    kalah = conn.execute(q.format("asc"), ("tidak", brand, brand, n)).fetchall()
    if not menang and not kalah:
        return "Belum ada konten yang sudah dinilai."
    return {"winning": [ringkas(x) for x in menang], "tidak_winning": [ringkas(x) for x in kalah]}
