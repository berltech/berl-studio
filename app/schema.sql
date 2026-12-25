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
