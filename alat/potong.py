#!/usr/bin/env python3
"""Memotong footage mentah menjadi potongan 2,4 detik siap campur, berdasarkan daftar kurasi JSON.

Tiap entri: {"file", "peran", "gambar", "maks", "putar", "tengah", "dari", "sampai"}. Bagian yang paling tajam dan stabil dipilih otomatis.
"""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

DUR, FPS, LANGKAH = 2.4, 30, 6
PUTAR = {"kiri": "transpose=2,", "kanan": "transpose=1,"}


def skor(file):
    """Ketajaman dan gerakan pada enam bingkai per detik, dihitung dari gambar kecil."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(file), "-an", "-vf", f"fps={LANGKAH},scale=192:108,format=gray", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, 108, 192).astype(np.float32)
    lap = np.abs(4 * f[:, 1:-1, 1:-1] - f[:, :-2, 1:-1] - f[:, 2:, 1:-1] - f[:, 1:-1, :-2] - f[:, 1:-1, 2:]).mean((1, 2))
    gerak = np.concatenate([[0], np.abs(np.diff(f, axis=0)).mean((1, 2))])
    return lap, gerak


def jendela(file, dari, sampai, maks):
    tajam, gerak = skor(file)
    n = round(DUR * LANGKAH)
    a, b = round(dari * LANGKAH), min(len(tajam), round((sampai or 1e9) * LANGKAH))
    calon = []
    for i in range(a, b - n + 1):
        t, g = tajam[i:i + n], gerak[i:i + n]
        # Gerakan pelan disukai. Lonjakan berarti kamera tersenggol atau tangan lewat.
        calon.append((t.min() / (tajam.max() + 1e-6) + min(g.mean(), 3) * 0.05 - max(0, g.max() - 8) * 0.05, i))
    hasil = []
    for s, i in sorted(calon, reverse=True):
        if all(abs(i - j) >= n + 2 for j in hasil):
            hasil.append(i)
        if len(hasil) == maks:
            break
    return sorted(i / LANGKAH for i in hasil)


def kerjakan(e, sumber, tujuan, produk):
    file, out = sumber / e["file"], []
    for k, mulai in enumerate(jendela(file, e.get("dari", 0.3), e.get("sampai"), e.get("maks", 1))):
        nama = f"{e['file']}-{k}.mp4"
        tengah = e.get("tengah", 0.5)
        vf = (f"{PUTAR.get(e.get('putar'), '')}scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,"
              f"crop=1080:1920:'max(0,min(iw-1080,iw*{tengah}-540))':(ih-1920)/2,fps={FPS},setsar=1,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709,format=yuv420p")
        subprocess.run(["nice", "ffmpeg", "-v", "error", "-y", "-ss", f"{mulai:.3f}", "-i", str(file), "-an", "-vf", vf, "-frames:v", str(round(DUR * FPS)),
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-g", "30", "-threads", "3", str(tujuan / nama)], check=True)
        out.append(dict(produk=produk, footage=e["file"], mulai=round(mulai, 2), durasi=DUR, file=f"{tujuan.name}/{nama}", peran=e["peran"], isi_gambar=e["gambar"]))
    return out


if __name__ == "__main__":
    daftar = json.loads(Path(sys.argv[1]).read_text())
    dasar = Path(os.environ.get("PRODUKSI", Path.home() / "produksi"))
    tujuan = dasar / "potongan" / daftar["produk"].lower()
    tujuan.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as p:
        semua = [x for r in p.map(lambda e: kerjakan(e, dasar / daftar["sumber"], tujuan, daftar["produk"]), daftar["klip"]) for x in r]
    json.dump(semua, sys.stdout)
