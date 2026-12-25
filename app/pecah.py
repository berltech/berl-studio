"""Memecah pesanan video menjadi video satuan, dan membuang yang sudah pernah dibuat."""
from . import campur, render


def expand(conn, rows, problems):
    """Baris kode produk dipecah menjadi beberapa video. Nomor urut di sidik membuat sheet yang sama aman diproses ulang."""
    ready, skipped = [r for r in rows if not r["jumlah"]], 0
    clips, made = {}, {}
    for r in (r for r in rows if r["jumlah"]):
        code = r["footage"].removeprefix("produk:")
        if code not in clips:
            clips[code] = conn.execute("select id, footage, peran, isi_gambar from potongan where produk = %s and aktif order by id", (code,)).fetchall()
            made[code] = [(v["akun"], v["isi"]["potongan"]) for v in conn.execute(
                "select akun, isi from video where footage = %s and isi ? 'potongan'", (r["footage"],))]
        marks = [f"{r['sidik']}:{n}" for n in range(1, r["jumlah"] + 1)]
        done = {v["sidik"] for v in conn.execute("select sidik from video where sidik = any(%s)", (marks,))}
        todo = [m for m in marks if m not in done]
        skipped += len(done)
        try:
            sets = campur.susun(clips[code], made[code], r["akun"], len(todo))
        except render.TidakBisa as e:
            problems.append(dict(baris=r["baris"], pesan=str(e)))
            continue
        if len(sets) < len(todo):
            problems.append(dict(baris=r["baris"], pesan=f"Hanya {len(sets)} dari {len(todo)} video yang bisa dibuat tanpa terlalu mirip dengan video {code} lain. Tambah footage {code} supaya bisa lebih banyak."))
        made[code] += [(r["akun"], ids) for ids in sets]
        ready += [{**r, "sidik": m, "isi": {**r["isi"], "potongan": ids}} for m, ids in zip(todo, sets)]
    return drop_known(conn, ready, problems, skipped)


def drop_known(conn, ready, problems, skipped):
    known = {r["sidik"] for r in conn.execute("select sidik from video where sidik = any(%s)", ([r["sidik"] for r in ready],))}
    return [r for r in ready if r["sidik"] not in known], problems, len(known) + skipped
