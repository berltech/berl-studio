# Studio Konten B Erl Group

Membuat video pendek dari footage: ide dan naskah dari agent, copy layar, kurasi footage, render, sampai persetujuan. Dipisah dari `berl-dashboard`, dengan database sendiri.

- Alamat: `http://100.74.58.107:8090`, hanya lewat Tailscale. Password: `grep STUDIO_PASSWORD .env`
- Siapkan `.env` dari `.env.example`. Token agent harus sama dengan `KONTEN_TOKEN` di `~/agents/*/data/.env`.
- Jalankan atau perbarui: `sudo docker compose up -d --build`
- Tes: `tests/jalankan.sh`, di project Docker sementara.

| Layanan | Tugas |
|---|---|
| `siapkan` | Membuat tabel dan akun database, lalu selesai |
| `studio` | Halaman dan API (`app/studio_app.py`, `app/studio.py`) |
| `konten` | Antrean dan alat agent Riset, Copywriter, Checker, Copy, dan Kurator |
| `kurasi` | Mengunduh, memotong, dan mewarnai footage |
| `video` | Render |

- Copy ditulis Agent Copy berdasarkan `~/vault/Konten/Gaya copy.md`. Gaya tulisan ada di `GAYA` di `app/render.py`.
- Footage dan hasil ada di `~/produksi`, tidak ikut repo.
- Kalau Google membatasi unduhan, footage berstatus `tunda` dan dicoba lagi tiap 3 jam.
