#!/usr/bin/env python3
"""Mengolah warna potongan footage supaya siap posting: keseimbangan putih, terang, kontras, dan warna emas.

Satu rekaman mendapat satu LUT, supaya semua potongannya senada. Hasil ditulis ke folder baru, potongan asli tidak diubah.
"""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

N = 33
# netral: seberapa kuat warna dominan dihilangkan. tengah: kecerahan sasaran. kontras, warna, emas: kekuatan penguatan.
RESEP = {
    "putih":   dict(netral=0.0, tengah=None, hitam=0.35, kontras=0.12, warna=1.06, emas=1.04, hangat=0.004, angkat=0.10),
    "mutiara": dict(netral=0.40, tengah=0.62, hitam=0.60, kontras=0.32, warna=1.10, emas=1.05, hangat=0.004, angkat=0.10),
    "biru":    dict(netral=0.62, tengah=0.76, hitam=0.25, kontras=0.18, warna=1.08, emas=1.04, hangat=0.0, angkat=0.13),
    "terang":  dict(netral=0.62, tengah=0.80, hitam=0.15, kontras=0.12, warna=1.04, emas=1.04, hangat=0.0, angkat=0.12),
    "rotan":   dict(netral=0.55, tengah=0.60, hitam=0.60, kontras=0.28, warna=1.02, emas=1.04, hangat=0.0, angkat=0.05),
    "krem":    dict(netral=0.0, tengah=0.76, hitam=0.40, kontras=0.18, warna=0.80, emas=1.0, hangat=-0.006),
    "krimputih": dict(netral=0.92, tengah=0.88, hitam=0.60, kontras=0.25, warna=0.85, emas=1.0, hangat=0.008),
    # Resep umum untuk footage baru yang dipilah Agent Kurator.
    "produk":  dict(netral=0.40, tengah=0.66, hitam=0.45, kontras=0.22, warna=1.08, emas=1.04, hangat=0.004, angkat=0.09),
    "tekstur": dict(netral=0.30, tengah=0.78, hitam=0.45, kontras=0.18, warna=0.92, emas=1.0, hangat=0.0),
    # Untuk orang: kulit tidak boleh jadi lebih gelap, jadi kontrasnya kecil dan nada kulit sedikit diangkat.
    "orang":   dict(netral=0.20, tengah=None, hitam=0.25, kontras=0.05, warna=1.04, emas=1.0, hangat=0.003, angkat=0.045),
}
BOBOT = np.array([0.2126, 0.7152, 0.0722])


def bingkai(files):
    out = []
    for f in files:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-vf", "fps=2,scale=108:192,format=rgb24", "-f", "rawvideo", "-"],
                             capture_output=True, check=True).stdout
        out.append(np.frombuffer(raw, np.uint8).reshape(-1, 3))
    return np.concatenate(out) / 255


def ukur(px, r):
    y = px @ BOBOT
    terang = px[(y > np.percentile(y, 75)) & (y < 0.985)]
    rata = terang.mean(0) if len(terang) > 200 else np.ones(3)
    gain = (rata @ BOBOT / rata) ** r["netral"] if r["netral"] else np.ones(3)
    gain = gain * np.array([1 + r["hangat"], 1, 1 - r["hangat"]])
    y = np.clip(px * gain, 0, 1) @ BOBOT
    hitam, putih = np.percentile(y, 0.7) * r["hitam"], max(np.percentile(y, 99.3), 0.75)
    med = np.clip((np.median(y) - hitam) / (putih - hitam), 0.05, 0.98)
    gamma = float(np.clip(np.log(r["tengah"]) / np.log(med), 0.62, 1.25)) if r["tengah"] else 1.0
    return gain, hitam, putih, gamma


def olah(x, r, u):
    gain, hitam, putih, gamma = u
    x = np.clip((x * gain - hitam) / (putih - hitam), 0, 1.15)
    # Bahu lembut di bagian terang supaya kilau kemasan tidak langsung putih rata.
    x = np.where(x > 0.88, 0.88 + 0.12 * np.tanh((x - 0.88) / 0.12), x) ** gamma
    x = x + r["kontras"] * (x * x * (3 - 2 * x) - x)
    y = (x @ BOBOT)[..., None]
    maks, mins = x.max(-1, keepdims=True), x.min(-1, keepdims=True)
    jenuh = (maks - mins) / (maks + 1e-6)
    rr, g, b = x[..., :1], x[..., 1:2], x[..., 2:]
    # Emas dan kuning kecokelatan: merah di atas hijau di atas biru. Warna kulit ikut, jadi kekuatannya dibatasi per resep.
    emas = np.clip((rr - g) * 6, 0, 1) * np.clip((g - b) * 7, 0, 1) * np.clip(jenuh * 2.5, 0, 1)
    kuat = 1 + (r["warna"] - 1) * (1 - 0.55 * jenuh) + (r["emas"] - 1) * emas
    x = y + (x - y) * kuat
    x = x + emas * (r["emas"] - 1) * np.array([0.09, 0.055, -0.03])
    # Kemasan emas diangkat di nada tengah dan digeser sedikit ke kuning, karena kontras membuatnya cenderung cokelat.
    x = x + emas * r.get("angkat", 0) * 4 * y * np.clip(1 - y, 0, 1) * np.array([1.0, 0.98, 0.42])
    return np.clip(x, 0, 1)


def tulis_lut(file, r, u):
    s = np.linspace(0, 1, N)
    b, g, m = np.meshgrid(s, s, s, indexing="ij")
    hasil = olah(np.stack([m, g, b], -1).reshape(-1, 3), r, u)
    file.write_text(f"LUT_3D_SIZE {N}\n" + "\n".join("%.5f %.5f %.5f" % tuple(v) for v in hasil) + "\n")


def saringan(sumber, resep, lut, awalan=""):
    """Filter FFmpeg untuk satu video yang belum dipotong. awalan adalah filter yang harus jalan lebih dulu, misalnya HDR ke SDR."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(sumber), "-t", "60", "-an", "-vf", f"fps=1,{awalan}scale=108:192,format=rgb24", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    px = np.frombuffer(raw, np.uint8).reshape(-1, 3) / 255
    tulis_lut(lut, RESEP[resep], ukur(px, RESEP[resep]))
    return f"format=gbrp16le,lut3d=file='{lut}':interp=tetrahedral,unsharp=5:5:0.35:5:5:0,"


def rekaman(footage, files, nama_resep, tujuan):
    r = RESEP[nama_resep]
    lut = tujuan / f".{footage}.cube"
    tulis_lut(lut, r, ukur(bingkai(files), r))
    def warnai(f):
        subprocess.run(["nice", "ffmpeg", "-v", "error", "-y", "-i", str(f), "-an", "-vf",
                        f"format=gbrp16le,lut3d=file='{lut}':interp=tetrahedral,unsharp=5:5:0.45:5:5:0,format=yuv420p,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-g", "30", "-threads", "3", str(tujuan / f.name)], check=True)
    # Filter warnanya memakai satu inti per potongan, jadi tiga potongan dikerjakan bersamaan.
    with ThreadPoolExecutor(3) as p:
        list(p.map(warnai, files))
    lut.unlink()


if __name__ == "__main__":
    # Argumen: folder asal, folder hasil, JSON {nama rekaman: resep}
    asal, tujuan, peta = Path(sys.argv[1]), Path(sys.argv[2]), json.loads(Path(sys.argv[3]).read_text())
    tujuan.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as p:
        list(p.map(lambda k: rekaman(k, sorted(asal.glob(f"{k}-?.mp4")), peta[k], tujuan), peta))
