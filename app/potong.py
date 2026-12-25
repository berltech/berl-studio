"""Memotong satu footage menjadi beberapa potongan 2,4 detik. Bagian yang paling tajam dan stabil dipilih otomatis."""
import subprocess

import numpy as np

DUR, FPS, LANGKAH = 2.4, 30, 5
PUTAR = {"kiri": "transpose=2,", "kanan": "transpose=1,", "balik": "hflip,"}
HDR = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,"
       "format=yuv420p,")


def jalankan(*args, **k):
    return subprocess.run(["nice", "-n", "15", *args], capture_output=True, check=True, timeout=1800, **k).stdout


def skor(file):
    raw = jalankan("ffmpeg", "-v", "error", "-i", str(file), "-an", "-vf", f"fps={LANGKAH},scale=192:108,format=gray", "-f", "rawvideo", "-")
    f = np.frombuffer(raw, np.uint8).reshape(-1, 108, 192).astype(np.float32)
    lap = np.abs(4 * f[:, 1:-1, 1:-1] - f[:, :-2, 1:-1] - f[:, 2:, 1:-1] - f[:, 1:-1, :-2] - f[:, 1:-1, 2:]).mean((1, 2))
    return lap, np.concatenate([[0], np.abs(np.diff(f, axis=0)).mean((1, 2))])


def jendela(tajam, gerak, maks):
    """Waktu mulai tiap potongan. Gerakan pelan disukai, sedangkan lonjakan berarti kamera tersenggol atau ada yang lewat."""
    n, calon, hasil = round(DUR * LANGKAH), [], []
    puncak = np.percentile(tajam, 98) + 1e-6
    for i in range(1, len(tajam) - n + 1):
        t, g = tajam[i:i + n], gerak[i:i + n]
        diam = 0.12 if g.mean() < 0.25 else 0
        calon.append((min(t.min() / puncak, 1) + min(g.mean(), 4) * 0.06 - max(0, g.max() - 9) * 0.05 - diam, i))
    for _, i in sorted(calon, reverse=True):
        if all(abs(i - j) >= n + 2 for j in hasil):
            hasil.append(i)
        if len(hasil) == maks:
            break
    return sorted(i / LANGKAH for i in hasil)


def potong(file, tujuan, nama, putar="tidak", tengah=0.5, hdr=False):
    """Mengembalikan daftar (waktu mulai, file)."""
    tajam, gerak = skor(file)
    detik, hasil = len(tajam) / LANGKAH, []
    for k, mulai in enumerate(jendela(tajam, gerak, max(1, min(6, round(detik / 5))))):
        out = tujuan / f"{nama}-{k}.mp4"
        vf = (f"{HDR if hdr else ''}{PUTAR.get(putar, '')}scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,"
              f"crop=1080:1920:'max(0,min(iw-1080,iw*{float(tengah):.3f}-540))':(ih-1920)/2,fps={FPS},setsar=1,"
              "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709,format=yuv420p")
        jalankan("ffmpeg", "-v", "error", "-y", "-ss", f"{mulai:.3f}", "-i", str(file), "-an", "-vf", vf, "-frames:v", str(round(DUR * FPS)),
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-g", "30", "-threads", "4", str(out))
        hasil.append((mulai, out))
    return hasil


def sampul(file, tujuan, detik=1.2, tinggi=640):
    jalankan("ffmpeg", "-v", "error", "-y", "-ss", str(detik), "-i", str(file), "-frames:v", "1", "-vf", f"scale=-2:{tinggi}", "-q:v", "4", str(tujuan))
