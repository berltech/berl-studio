create extension if not exists pg_trgm;
create table if not exists ide (
  id serial primary key,
  dibuat timestamptz not null default now(),
  brand text not null,
  produk text,
  judul text not null,
  sudut text not null,
  sumber text not null check (sumber in ('umum','viral','hasil')),
  bukti text not null,
  link text,
  status text not null default 'baru' check (status in ('baru','dipakai','macet')),
  percobaan int not null default 0
);
create table if not exists naskah (
  id serial primary key,
  ide_id int not null references ide,
  dibuat timestamptz not null default now(),
  brand text not null,
  produk text not null,
  topik text not null,
  platform text not null,
  format text not null,
  durasi int,
  kerkun boolean not null,
  hook text not null,
  adegan jsonb not null,
  caption text not null,
  hashtag text[] not null,
  varian jsonb not null,
  putaran int not null default 0,
  percobaan int not null default 0,
  status text not null default 'diperiksa' check (status in ('diperiksa','revisi','menunggu','disetujui','ditolak','macet')),
  catatan_checker text,
  lolos_checker boolean,
  alasan text,
  diputuskan timestamptz
);
create table if not exists pemeriksaan (
  id serial primary key,
  naskah_id int not null references naskah,
  dibuat timestamptz not null default now(),
  hasil text not null,
  temuan text not null,
  isi jsonb not null
);
create table if not exists footage_akun (
  footage text primary key,
  akun text not null
);
create table if not exists video (
  id serial primary key,
  dibuat timestamptz not null default now(),
  batch text not null,
  baris int not null,
  footage text not null,
  akun text not null,
  template text not null,
  isi jsonb not null,
  caption text not null default '',
  status text not null default 'antre' check (status in ('antre','proses','jadi','gagal','disetujui','ditolak')),
  pesan text,
  file text,
  durasi real,
  sidik text not null unique
);
create table if not exists potongan (
  id serial primary key,
  produk text not null,
  footage text not null,
  mulai real not null,
  durasi real not null,
  file text not null unique,
  peran text not null default 'isi' check (peran in ('pembuka','isi','penutup')),
  isi_gambar text not null default '',
  aktif boolean not null default true
);
create index if not exists potongan_produk on potongan (produk) where aktif;
create table if not exists pustaka (
  id serial primary key,
  kunci text not null unique,
  nama text not null,
  folder text not null,
  mb real,
  dibuat timestamptz not null default now()
);
create index if not exists pustaka_folder on pustaka (folder);
create table if not exists sinkron (
  id serial primary key,
  link text not null,
  status text not null default 'antre' check (status in ('antre','proses','jadi','gagal')),
  pesan text,
  dibuat timestamptz not null default now()
);
create table if not exists kurasi (
  id serial primary key,
  produk text not null,
  pustaka_id int not null references pustaka,
  dibuat timestamptz not null default now(),
  status text not null default 'antre' check (status in ('antre','tunda','lihat','manual','potong','jadi','buang','gagal')),
  pesan text,
  lagi timestamptz,
  percobaan int not null default 0,
  peran text check (peran in ('pembuka','isi','penutup')),
  jenis text check (jenis in ('produk','orang','tekstur')),
  barang text,
  gambar text,
  putar text not null default 'tidak' check (putar in ('tidak','kiri','kanan','balik')),
  tengah real not null default 0.5,
  warna text not null default 'olah' check (warna in ('olah','asli')),
  unique (produk, pustaka_id)
);
create table if not exists permintaan_copy (
  id serial primary key,
  produk text not null,
  template text not null,
  jumlah int not null,
  arahan text not null default '',
  dibuat timestamptz not null default now(),
  status text not null default 'antre' check (status in ('antre','jadi','macet')),
  percobaan int not null default 0
);
create table if not exists copy_layar (
  id serial primary key,
  permintaan_id int not null references permintaan_copy,
  produk text not null,
  template text not null,
  isi jsonb not null,
  sudut text not null default '',
  dibuat timestamptz not null default now(),
  status text not null default 'baru' check (status in ('baru','dipakai','dibuang')),
  alasan text
);
-- Video animasi 3D. Pekerjanya ada di luar Docker ini (~/apps/studio-karakter) dan mengambil tugas lewat /api/pabrik.
create table if not exists animasi (
  id serial primary key,
  dibuat timestamptz not null default now(),
  topik text not null,
  mode text not null check (mode in ('edukasi','tapin')),
  arahan text not null default '',
  akun text not null,
  langsung boolean not null default false,
  status text not null default 'antre' check (status in ('antre','menulis','tinjau','siap','membuat','jadi','gagal')),
  tahap text not null default '',
  persen int not null default 0,
  naskah jsonb,
  pesan text,
  gagal_di text,
  waktu jsonb not null default '[]',
  mulai timestamptz,
  denyut timestamptz,
  video_id int
);
alter table animasi add column if not exists tinjauan jsonb;
-- Apa yang benar-benar terlihat di tiap potongan. Copy per adegan dan pilihan klip memakai kode ini, jadi teks dan gambar selalu cocok.
create table if not exists adegan (
  produk text not null,
  kode text not null check (kode ~ '^[a-z0-9-]{3,40}$'),
  keterangan text not null,
  primary key (produk, kode)
);
alter table potongan add column if not exists adegan text;
-- Teks pindah ke bawah kalau di bagian atas adegan itu ada muka.
alter table adegan add column if not exists letak text not null default 'atas' check (letak in ('atas','bawah'));

-- Terbit: akun media sosial, gambar, jadwal posting, dan hasil setelah tayang.
create table if not exists akun_sosmed (
  id serial primary key,
  nama text not null,
  platform text not null check (platform in ('tiktok','instagram')),
  brand text not null,
  kerkun boolean not null default false,
  jam text[] not null default '{12:00,19:00}',
  per_hari int not null default 2 check (per_hari between 1 and 20),
  gaya text not null default '',
  aktif boolean not null default true,
  unique (platform, nama)
);
create table if not exists foto_produk (
  id serial primary key,
  brand text not null,
  nama text not null,
  file text not null unique,
  lebar int not null,
  tinggi int not null,
  aktif boolean not null default true
);
create table if not exists permintaan_gambar (
  id serial primary key,
  dibuat timestamptz not null default now(),
  brand text not null,
  produk text not null default '',
  ukuran text not null check (ukuran in ('feed','kotak','story','banner')),
  jumlah int not null,
  arahan text not null default '',
  dari_gambar int,
  status text not null default 'antre' check (status in ('antre','jadi','macet')),
  percobaan int not null default 0
);
create table if not exists gambar (
  id serial primary key,
  permintaan_id int not null references permintaan_gambar,
  dibuat timestamptz not null default now(),
  html text not null,
  status text not null default 'render' check (status in ('render','coba','gagal','menunggu','disetujui','ditolak')),
  masalah jsonb not null default '[]',
  teks text not null default '',
  file text,
  judul text not null default '',
  caption text not null default '',
  klaim text not null default '',
  alasan text
);
create table if not exists posting (
  id serial primary key,
  dibuat timestamptz not null default now(),
  akun_id int not null references akun_sosmed,
  video_id int references video on delete set null,
  gambar_id int references gambar on delete set null,
  -- Salinan isi konten, supaya tetap bisa dipelajari setelah filenya dihapus.
  isi jsonb not null default '{}',
  kerkun boolean not null default false,
  status text not null default 'antre' check (status in ('antre','menunggu','terjadwal','terkirim','tayang','ditolak','batal','macet')),
  percobaan int not null default 0,
  caption text not null default '',
  hashtag text[] not null default '{}',
  sound text not null default '',
  alasan_agent text not null default '',
  catatan text not null default '',
  jadwal timestamptz,
  pesan text,
  link text,
  tayang timestamptz,
  lama boolean not null default false,
  views_h3 bigint,
  median bigint,
  hasil text check (hasil in ('winning','tidak','kurang')),
  evaluasi text,
  dievaluasi timestamptz,
  coba_evaluasi int not null default 0,
  diingatkan boolean not null default false,
  dicoba timestamptz
);
create unique index if not exists posting_sekali on posting (akun_id, coalesce(video_id, 0), coalesce(gambar_id, 0)) where status not in ('ditolak','batal') and (video_id is not null or gambar_id is not null);
create unique index if not exists posting_link on posting (link) where link is not null;
create table if not exists pengukuran (
  id serial primary key,
  posting_id int not null references posting on delete cascade,
  waktu timestamptz not null default now(),
  views bigint not null,
  suka bigint,
  komentar bigint,
  bagi bigint,
  simpan bigint,
  sumber text not null check (sumber in ('otomatis','manual'))
);
create index if not exists pengukuran_posting on pengukuran (posting_id, waktu);

-- Sambungan TikTok Shop. Token hanya bisa dibaca layanan posting (lihat siapkan.py).
alter table akun_sosmed add column if not exists otomatis boolean not null default false;
create table if not exists sambungan_tiktok (
  akun_id int primary key references akun_sosmed on delete cascade,
  state text not null,
  kode text,
  status text not null default 'menunggu' check (status in ('menunggu','proses','aktif','putus')),
  pesan text,
  jenis text,
  scope text[] not null default '{}',
  akses text,
  akses_sampai timestamptz,
  segar text,
  segar_sampai timestamptz,
  produk_dibaca timestamptz,
  diubah timestamptz not null default now()
);
create table if not exists produk_shop (
  akun_id int not null references akun_sosmed on delete cascade,
  produk_id text not null,
  nama text not null,
  aktif boolean not null default true,
  primary key (akun_id, produk_id)
);
create table if not exists musik (
  id text primary key,
  judul text not null,
  penyanyi text not null default '',
  durasi int not null default 0,
  url text,
  dilihat timestamptz not null default now()
);
create table if not exists cari_musik (
  id serial primary key,
  kata text not null,
  dibuat timestamptz not null default now(),
  selesai timestamptz,
  hasil text[] not null default '{}',
  pesan text
);
alter table posting add column if not exists produk_id text;
alter table posting add column if not exists judul_produk text not null default '';
alter table posting add column if not exists musik_id text references musik;
-- Tahap upload otomatis. Kosong berarti dikirim lewat Telegram.
alter table posting add column if not exists tahap text check (tahap in ('unggah','periksa','siap','terbit','tayang','gagal'));
alter table posting add column if not exists rujukan text;
alter table posting add column if not exists file_tiktok text;
alter table posting add column if not exists tahap_sejak timestamptz;
alter table posting add column if not exists tahap_coba int not null default 0;

-- Usulan topik animasi dari Agent Riset. Pemilik mencentang mana yang dibuat.
create table if not exists ide_animasi (
  id serial primary key,
  dibuat timestamptz not null default now(),
  tema text not null,
  mode text not null check (mode in ('edukasi','tapin')),
  status text not null default 'antre' check (status in ('antre','proses','jadi','gagal','tutup')),
  percobaan int not null default 0,
  denyut timestamptz,
  hasil jsonb not null default '[]'
);

-- Produk yang dijual di video tap in, dan permintaan revisi untuk video yang sudah jadi.
alter table animasi add column if not exists produk_id int references foto_produk (id) on delete set null;
alter table animasi add column if not exists revisi jsonb;
alter table ide_animasi add column if not exists produk_id int references foto_produk (id) on delete set null;
-- Catatan pemilik saat menolak atau meminta revisi. Dibaca agent sebelum menulis naskah berikutnya.
create table if not exists masukan_video (
  id serial primary key,
  dibuat timestamptz not null default now(),
  video_id int,
  animasi boolean not null default false,
  jenis text not null check (jenis in ('tolak','revisi')),
  catatan text not null
);
-- Keadaan mesin Colab, dikirim pekerja animasi tiap beberapa menit.
create table if not exists status_mesin (kunci text primary key, isi jsonb not null, diubah timestamptz not null default now());
alter table masukan_video add column if not exists produk text not null default '';

-- Retensi video TikTok dari MCP resmi. Dicocokkan dengan video Studio lewat caption dan durasi.
create table if not exists retensi (
  item_id text primary key,
  akun text not null,
  animasi_id int references animasi (id) on delete set null,
  video_id int,
  tayang timestamptz not null,
  diukur timestamptz not null default now(),
  views int not null,
  isi jsonb not null
);
