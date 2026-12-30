# DESIGN.md: Studio Konten

Arah dipilih pemilik pada 30 Des 2026: "Emas dan pink B Erl", rombak total.

**Design Read:** ruang kerja internal untuk satu orang yang menilai puluhan video, gambar, dan naskah buatan agent tiap hari lewat laptop dan HP, bergaya konter kosmetik B Erl yang terang dan rapi.
**Dial:** ENERGY 2 / RHYTHM 2 / MOTION 1

## Motif: strip kemasan
Tube facial wash B Erl punya strip hitam dengan logo emas. Strip itu menjadi menu samping di laptop. Hanya di sini warna gelap dipakai sebagai bidang.

## Warna
| Token | Terang | Gelap | Tugas |
|---|---|---|---|
| kertas | #ffffff | #181115 | latar halaman |
| bedak | #fbf2f6 | #241a20 | bidang kedua: panel, baris terpilih |
| garis | #eddfe6 | #3e2f37 | pemisah |
| tepi | #92788a | #967f8b | tepi kontrol isian |
| tinta | #2a1620 | #f7edf1 | teks |
| redup | #6b5560 | #bba6b0 | teks kedua |
| pink | #c42c74 | #f07fb1 | keputusan pemilik: tombol utama dan jumlah yang menunggu |
| emas | #8a5f1c / #ca9d51 | #dcb36c | kemajuan, nilai agent, winning |
| strip | #1d1218 | #0f0a0d | menu samping |

Pink hanya untuk memutuskan: setujui, periksa, dan buat videonya. Tombol kerja lain memakai tinta, dan tolak memakai garis tepi.

## Huruf
Plus Jakarta Sans, satu keluarga. Dirancang untuk kota Jakarta, terbaca baik di ukuran kecil, dan bentuk bulatnya dekat dengan logo "erl". Skala: 13, 14, 16, 20, 26, 34.

## Tata letak
- Halaman depan menjawab satu pertanyaan: apa yang menunggu keputusanku?
- Video selalu ditampilkan besar dan berbentuk layar HP, karena di sanalah pembeli menontonnya.
- Daftar di kiri, isi di tengah, keputusan di kanan. Di HP keputusan menempel di bawah, dalam jangkauan jempol.
- Sudut: 8px untuk kontrol, 14px untuk video dan panel. Tidak ada bentuk pil.
- Pengelompokan memakai jarak dan bidang bedak, bukan kotak di dalam kotak.

## Gerak
Tekan tombol, ganti video, dan kabar singkat. 120 sampai 220 ms. Mati kalau pengguna meminta gerak dikurangi. Aksi lewat keyboard tidak dianimasikan.

## Ikon dan gambar
Phosphor Icons (MIT), hanya di navigasi. Wajah tokoh diambil dari model 3D sendiri dan menandai siapa yang bicara.

## Bahasa
Bahasa Indonesia sehari-hari, kalimat biasa, tanpa huruf kapital semua.

## Acuan
Impeccable (mode Operate), emil-design-eng, Vercel Web Interface Guidelines, UI UX Pro Max, dan antislop.
