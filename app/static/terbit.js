/* Halaman Gambar, Jadwal, dan Evaluasi: semua yang terjadi setelah konten jadi. */
import { angka, api, bagian as bagianAlamat, ganti, gagal, h, isian, kabari, keadaan, kapan, kirim, opsi, pilih, segarkanNanti, tab, tampilkan } from "./inti.js";

const BRAND = ["B Erl", "Wonderish", "Detcha"];
const TEMPAT = { tiktok: "TikTok", instagram: "Instagram" };
const UKURAN = { feed: "Feed 4:5", kotak: "Kotak 1:1", story: "Story 9:16", banner: "Banner lebar 2:1" };
const RASIO = { feed: [1080, 1350], kotak: [1080, 1080], story: [1080, 1920], banner: [1600, 800] };
const waktu = (t) => new Date(t).toLocaleString("id-ID", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Jakarta" });
const hari = (t) => new Date(t).toLocaleDateString("id-ID", { weekday: "long", day: "numeric", month: "long", timeZone: "Asia/Jakarta" });
const jam = (t) => new Date(t).toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Jakarta" });
const untukInput = (t) => new Date(new Date(t).getTime() + 7 * 3600e3).toISOString().slice(0, 16);
const dariInput = (v) => `${v}:00+07:00`;
const pesan = () => h("p", { role: "status" });
const daftarBrand = (ada = []) => [...new Set([...BRAND, ...ada])];

/** Menjalankan satu aksi, menampilkan hasilnya, lalu memuat ulang halaman. */
async function lakukan(tempat, fungsi, teks) {
  tempat.className = "";
  tempat.textContent = "Sebentar…";
  try {
    const r = await fungsi();
    kabari([typeof teks === "function" ? teks(r) : teks, ...(r?.masalah ?? [])].filter(Boolean).join(" "), r?.masalah?.length > 0);
    await tampilkan();
  } catch (e) { tempat.className = "salah"; gagal(e, tempat); }
}
/** Formulir di laci samping, supaya halamannya tetap berisi hasil. */
function laci(id, judul, teksTombol, kelas, isiLaci) {
  const d = h("dialog", { class: "laci", "aria-labelledby": `${id}-judul`, onclick: (e) => { if (e.target === d) d.close(); } }, h("div", { class: "laci-isi" }, h("header", {}, h("h2", { id: `${id}-judul` }, judul), h("button", { type: "button", class: "sunyi", onclick: () => d.close() }, "Tutup")), isiLaci));
  return [h("button", { type: "button", class: kelas, onclick: () => d.showModal() }, teksTombol), d];
}

/** Tombol yang membuka kolom alasan, karena agent belajar dari alasan itu. */
function denganAlasan(id, label, tanya, tombol, jalankan, wajib = true) {
  const teks = h("textarea", { rows: 2, maxlength: 400, required: wajib });
  const wadah = h("form", { class: "alasan", hidden: true, onsubmit: (e) => { e.preventDefault(); jalankan(teks.value.trim()); } },
    isian(id, tanya, teks), h("div", { class: "aksi" }, h("button", { type: "submit" }, tombol), h("button", { type: "button", class: "sunyi", onclick: () => { wadah.hidden = true; buka.hidden = false; buka.focus(); } }, "Batal")));
  const buka = h("button", { type: "button", class: "garis", onclick: () => { wadah.hidden = false; buka.hidden = true; teks.focus(); } }, label);
  return [buka, wadah];
}

/* Gambar */

const gambarState = { brand: "B Erl", ukuran: "feed" };
const sedangMengetik = () => ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName) || [...document.querySelectorAll("#tampil textarea")].some((t) => t.value !== t.defaultValue) || document.querySelector("dialog[open]");

function kartuGambar(g) {
  const info = pesan(), putus = (keputusan, alasan = "") => lakukan(info, () => kirim(`studio/gambar/${g.id}/keputusan`, { keputusan, alasan }), { disetujui: "Gambar disetujui. Sekarang bisa dijadwalkan.", ditolak: "Gambar ditolak, dan alasannya dibaca agent.", revisi: "Permintaan perubahan dikirim ke agent." }[keputusan]);
  const [w, t] = RASIO[g.ukuran];
  return h("article", { class: `poster ${g.ukuran}` },
    h("a", { href: `/api/studio/gambar/${g.id}/file`, target: "_blank", rel: "noopener", "aria-label": `Buka ${g.judul} ukuran penuh` }, h("img", { src: `/api/studio/gambar/${g.id}/file`, alt: g.judul, width: String(w), height: String(t), loading: "lazy" })),
    h("h2", {}, g.judul), h("p", { class: "redup kecil" }, [g.brand, g.produk, UKURAN[g.ukuran]].filter(Boolean).join(", ")), h("p", { class: "redup kecil" }, kapan(g.dibuat, "Dibuat ")),
    g.alasan && h("p", {}, `Alasanmu: ${g.alasan}`),
    h("details", {}, h("summary", {}, "Caption dan asal klaim"), h("p", { class: "prosa" }, g.caption), h("p", { class: "prosa redup kecil" }, g.klaim ? `Asal klaim: ${g.klaim}` : "Tidak ada klaim atau angka di gambar ini.")),
    h("div", { class: "aksi" }, g.status !== "disetujui" && h("button", { type: "button", class: "putus", onclick: () => putus("disetujui") }, "Setujui"),
      g.status === "disetujui" && h("a", { class: "tombol garis", href: `/api/studio/gambar/${g.id}/file?unduh=true`, download: "" }, "Unduh"),
      denganAlasan(`rev-${g.id}`, "Minta perubahan", "Apa yang perlu diubah?", "Kirim ke agent", (a) => putus("revisi", a)),
      g.status !== "ditolak" && denganAlasan(`tolak-${g.id}`, "Tolak", "Kenapa ditolak?", "Tolak gambar", (a) => putus("ditolak", a))), info);
}

export async function halamanGambar() {
  const LABEL = { menunggu: "Menunggu", disetujui: "Disetujui", ditolak: "Ditolak" }, status = LABEL[bagianAlamat(1)] ? bagianAlamat(1) : "menunggu";
  const d = await api(`studio/gambar?status=${status}`), info = pesan(), infoFoto = pesan();
  const arahan = h("textarea", { rows: 3, maxlength: 600, placeholder: "Contoh: tonjolkan tekstur krimnya, suasana pagi" }), jumlah = h("input", { type: "number", min: 1, max: 6, value: 2, inputmode: "numeric" });
  const produk = h("select"), isiProduk = () => ganti(produk, opsi("", "Agent yang pilih"), d.foto.filter((f) => f.brand === gambarState.brand).map((f) => opsi(f.nama, f.nama)));
  isiProduk();
  const minta = (e) => { e.preventDefault(); lakukan(info, () => kirim("studio/gambar", { brand: gambarState.brand, produk: produk.value, ukuran: gambarState.ukuran, jumlah: Number(jumlah.value), arahan: arahan.value }), "Permintaan masuk. Agent Desainer mulai dalam satu menit."); };
  const file = h("input", { type: "file", accept: "image/png,image/jpeg,image/webp", required: true }), namaFoto = h("input", { type: "text", minlength: 3, maxlength: 120, required: true });
  let brandFoto = gambarState.brand;
  const unggah = (e) => { e.preventDefault(); const b = new FormData(); b.append("file", file.files[0]); b.append("brand", brandFoto); b.append("nama", namaFoto.value); lakukan(infoFoto, () => api("studio/foto", { method: "POST", body: b }), "Foto tersimpan dan sudah bisa dipakai agent."); };
  if (d.antre.some((a) => a.status === "antre")) segarkanNanti(() => sedangMengetik());
  const [tombolMinta, laciMinta] = laci("laci-minta", "Minta gambar baru", "Minta gambar", null,
      h("form", { class: "formulir", onsubmit: minta },
        h("div", { class: "baris" }, pilih("g-brand", "Brand", gambarState.brand, daftarBrand(d.foto.map((f) => f.brand)).map((b) => opsi(b, b)), (v) => { gambarState.brand = v; isiProduk(); }), pilih("g-ukuran", "Ukuran", gambarState.ukuran, Object.entries(UKURAN).map(([k, l]) => opsi(k, l)), (v) => { gambarState.ukuran = v; }), isian("g-jumlah", "Jumlah", jumlah)),
        isian("g-produk", "Produk", produk), isian("g-arahan", "Arahan, boleh kosong", arahan), h("button", { type: "submit" }, "Kirim ke Agent Desainer"), info));
  const [tombolFoto, laciFoto] = laci("laci-foto", "Tambah foto produk", "Tambah foto produk", "garis",
      h("form", { class: "formulir", onsubmit: unggah }, h("p", { class: "redup" }, "Agent hanya memakai foto asli dari sini. Paling bagus PNG yang latarnya sudah bening."),
        pilih("f-brand", "Brand", brandFoto, daftarBrand(d.foto.map((f) => f.brand)).map((b) => opsi(b, b)), (v) => { brandFoto = v; }), isian("f-nama", "Nama produk", namaFoto), isian("f-file", "Foto PNG, JPG, atau WEBP", file), h("button", { type: "submit", class: "garis" }, "Simpan foto"), infoFoto));
  return [h("header", { class: "kepala-halaman" }, h("h1", {}, "Gambar dan banner"), h("div", { class: "aksi" }, tombolMinta, tombolFoto)), laciMinta, laciFoto,
    d.antre.length > 0 && h("section", { class: "blok" }, h("h2", {}, "Sedang dikerjakan agent"), h("ul", { class: "antrean" }, d.antre.map((a) => h("li", {}, h("h3", {}, `${a.brand}${a.produk ? `, ${a.produk}` : ""}`),
      h("p", { class: a.status === "macet" ? "salah" : "redup" }, a.status === "macet" ? "Agent gagal tiga kali. Coba minta lagi dengan arahan yang lebih sederhana." : `${UKURAN[a.ukuran]}, ${a.dari_gambar ? "perbaikan" : `${angka(a.selesai)} dari ${angka(a.jumlah)} selesai`}. ${a.dicoba ? `${angka(a.dicoba)} rancangan sudah dicoba.` : "Menunggu giliran."}`))))),
    h("section", {}, h("div", { class: "alat-halaman" }, tab("Status gambar", "gambar", status, Object.entries(LABEL).map(([k, l]) => [k, l, d.jumlah[k]]))),
      d.rows.length ? h("div", { class: "poster-daftar" }, d.rows.map(kartuGambar)) : keadaan({ menunggu: "Tidak ada gambar yang menunggu", disetujui: "Belum ada gambar yang disetujui", ditolak: "Belum ada gambar yang ditolak" }[status], status === "menunggu" ? "Klik Minta gambar. Hasilnya muncul di sini setelah agent memeriksanya sendiri." : "Gambar yang kamu putuskan pindah ke sini."))];
}

/* Jadwal */

const jadwalState = { akun: "", video: new Set(), gambar: new Set() };
const copyDari = (i) => i.judul || i.copy || "Tanpa teks";
const contohGambar = (x) => {
  const [src, buka] = x.video ? [`/api/studio/video/${x.video}/sampul`, `/api/studio/video/${x.video}`] : x.gambar ? [`/api/studio/gambar/${x.gambar}/file`, `/api/studio/gambar/${x.gambar}/file`] : [];
  return src ? h("a", { href: buka, target: "_blank", rel: "noopener", "aria-label": `Buka ${x.video ? "video" : "gambar"} ini` }, h("img", { src, alt: "", width: "54", height: "96", loading: "lazy" })) : h("span", { class: "kosong-gambar" });
};

function formAkun(a, info) {
  const id = a ? `akun-${a.id}` : "akun-baru", v = a ?? { nama: "", platform: "tiktok", brand: "B Erl", kerkun: false, jam: ["12:00", "19:00"], per_hari: 2, gaya: "", aktif: true, otomatis: false }, data = { ...v };
  const el = (attrs) => h("input", { type: "text", ...attrs });
  const nama = el({ value: v.nama, required: true, maxlength: 41, pattern: "@?[A-Za-z0-9_.]{2,40}", autocapitalize: "none", spellcheck: "false", readonly: !!a }), jamEl = el({ value: v.jam.join(", "), required: true, pattern: "\\s*([01]\\d|2[0-3]):[0-5]\\d(\\s*,\\s*([01]\\d|2[0-3]):[0-5]\\d)*\\s*", title: "Contoh: 12:00, 19:00" });
  const perHari = h("input", { type: "number", min: 1, max: 20, value: v.per_hari }), gaya = h("textarea", { rows: 2, maxlength: 400, value: v.gaya, placeholder: "Contoh: santai, ala anak kos, jarang jualan langsung" }), kerkun = h("input", { type: "checkbox", checked: v.kerkun }), aktif = h("input", { type: "checkbox", checked: v.aktif }), otomatis = h("input", { type: "checkbox", checked: v.otomatis });
  const barisKerkun = h("label", { class: "centang", hidden: data.platform !== "tiktok" }, kerkun, "Videonya biasa pakai keranjang kuning");
  return h("form", { class: "formulir", onsubmit: (e) => { e.preventDefault(); lakukan(info, () => kirim("studio/akun", { nama: nama.value, platform: data.platform, brand: data.brand, kerkun: kerkun.checked, jam: jamEl.value.split(",").map((j) => j.trim()), per_hari: Number(perHari.value), gaya: gaya.value, aktif: aktif.checked, otomatis: otomatis.checked }), `Akun @${nama.value.replace(/^@/, "")} tersimpan.`); } },
    h("div", { class: "baris" }, isian(`${id}-nama`, "Nama akun", nama), !a && pilih(`${id}-tempat`, "Tempat", v.platform, Object.entries(TEMPAT).map(([k, l]) => opsi(k, l)), (x) => { data.platform = x; barisKerkun.hidden = x !== "tiktok"; }), pilih(`${id}-brand`, "Brand", v.brand, daftarBrand([v.brand]).map((b) => opsi(b, b)), (x) => { data.brand = x; })),
    h("div", { class: "baris" }, isian(`${id}-jam`, "Jam posting, pisahkan dengan koma", jamEl), isian(`${id}-hari`, "Maksimal per hari", perHari)), isian(`${id}-gaya`, "Gaya akun, boleh kosong", gaya), barisKerkun, h("label", { class: "centang" }, otomatis, "Sekali setuju: konten yang disetujui langsung dijadwalkan, tanpa persetujuan kedua"), a && h("label", { class: "centang" }, aktif, "Akun masih dipakai"), h("button", { type: "submit", class: a ? "garis" : null }, a ? "Simpan perubahan" : "Tambah akun"));
}

/** Sambungan ke TikTok Shop. Alamat setelah login ditempel di sini karena Studio tidak punya alamat publik. */
function sambungan(a, siap, info) {
  const status = { aktif: `Terhubung, ${angka(a.jumlah_produk)} produk di etalase. Video dengan keranjang kuning diupload otomatis.`, proses: "Sedang diperiksa ke TikTok.", putus: "Tidak terhubung.", menunggu: "Menunggu alamat dari halaman TikTok." }[a.sambungan] ?? "Belum terhubung, jadi video dikirim lewat Telegram untuk diupload sendiri.";
  const alamat = h("input", { type: "url", required: true, maxlength: 4000, autocomplete: "off", spellcheck: "false" }), langkah = h("div", { hidden: true });
  const buka = async () => {
    info.className = ""; info.textContent = "";
    try {
      const { link } = await kirim(`studio/akun/${a.id}/tiktok`, {});
      langkah.hidden = false;
      ganti(langkah, h("ol", {}, h("li", {}, h("a", { href: link, target: "_blank", rel: "noopener noreferrer" }, "Buka halaman izin TikTok"), `, login sebagai @${a.nama}, lalu setujui semua izinnya.`), h("li", {}, "Setelah itu browser pindah ke halaman lain. Halamannya boleh kosong atau error."), h("li", {}, "Salin seluruh alamat di bagian atas browser, lalu tempel di sini dalam 30 menit.")),
        h("form", { class: "baris tempel", onsubmit: (e) => { e.preventDefault(); lakukan(info, () => kirim(`studio/akun/${a.id}/tiktok/selesai`, { alamat: alamat.value }), `Alamat diterima. @${a.nama} sedang diperiksa ke TikTok.`); } }, isian(`izin-${a.id}`, "Alamat setelah login", alamat), h("button", { type: "submit" }, "Selesaikan sambungan")));
    } catch (e) { info.className = "salah"; gagal(e, info); }
  };
  return h("div", { class: "sambungan" }, h("h4", {}, "TikTok Shop"), h("p", {}, status), a.pesan_sambungan && h("p", { class: "salah" }, a.pesan_sambungan), siap && a.sambungan !== "proses" && h("div", { class: "aksi" }, h("button", { type: "button", class: "garis", onclick: buka }, a.sambungan === "aktif" ? "Hubungkan ulang" : "Hubungkan TikTok"), a.sambungan === "aktif" && h("button", { type: "button", class: "sunyi", onclick: () => lakukan(info, () => kirim(`studio/akun/${a.id}/tiktok`, undefined, "DELETE"), `Sambungan @${a.nama} diputus.`) }, "Putuskan")), langkah);
}

const TAHAP = { unggah: "Sedang diupload ke TikTok.", periksa: "TikTok sedang memeriksa videonya.", siap: "Lolos pemeriksaan, segera diterbitkan.", terbit: "Sedang diterbitkan TikTok.", tayang: "Sudah tayang. Link-nya sedang dibaca." };

function barisJadwal(p, produk, dipilih, segarkan) {
  const info = pesan(), putus = (keputusan, alasan = "") => lakukan(info, () => kirim("studio/jadwal/keputusan", { ids: [p.id], keputusan, alasan }), { setuju: "Jadwal disetujui.", ulang: "Agent akan menyusun ulang.", batal: "Posting dibatalkan." }[keputusan]);
  const bisaUbah = ["menunggu", "terjadwal", "macet"].includes(p.status);
  const waktuEl = h("input", { type: "datetime-local", value: p.jadwal ? untukInput(p.jadwal) : "", required: true }), capt = h("textarea", { rows: 4, maxlength: 1500, required: true, value: p.caption }), kerkun = h("input", { type: "checkbox", checked: p.kerkun }), jalan = p.status === "terkirim" && TAHAP[p.tahap];
  let produkId = p.produk_id ?? "";
  const link = h("input", { type: "url", required: true, placeholder: p.platform === "tiktok" ? "https://www.tiktok.com/@akun/video/..." : "https://www.instagram.com/reel/...", maxlength: 400 });
  return h("li", { class: "posting" }, h("div", { class: "posting-kiri" }, p.status === "menunggu" && h("input", { type: "checkbox", "aria-label": `Pilih posting @${p.akun} ${p.jadwal ? jam(p.jadwal) : ""}`, onchange: (e) => { e.target.checked ? dipilih.add(p.id) : dipilih.delete(p.id); segarkan(); } }), contohGambar(p)),
    h("div", { class: "posting-isi" }, h("h3", {}, p.jadwal ? `${jam(p.jadwal)}, @${p.akun}` : `@${p.akun}`), h("p", { class: "redup kecil" }, [TEMPAT[p.platform], p.kerkun && "pakai keranjang kuning", copyDari(p.isi)].filter(Boolean).join(", ")),
      p.status === "antre" ? h("p", { class: "redup" }, "Agent Uploader sedang menulis caption dan memilih jam.") : p.caption && h("p", { class: "prosa" }, `${p.caption}\n${p.hashtag.join(" ")}`), jalan && h("p", {}, jalan), p.pesan && h("p", { class: "salah" }, p.pesan), p.judul_produk && h("p", { class: "kecil" }, `Produk di keranjang: ${p.judul_produk}`), p.musik ? h("p", { class: "kecil" }, `Sound: ${p.musik}${p.penyanyi ? `, ${p.penyanyi}` : ""}. `, p.musik_url && h("a", { href: p.musik_url, target: "_blank", rel: "noopener noreferrer" }, "Dengarkan")) : p.sound && h("p", { class: "kecil" }, `Sound: ${p.sound}`), ["menunggu", "terjadwal"].includes(p.status) && h("p", { class: "kecil" }, p.upload_otomatis ? "Diupload otomatis ke TikTok." : "Dikirim ke Telegram untuk diupload sendiri."), p.alasan_agent && h("p", { class: "redup kecil" }, `Alasan agent: ${p.alasan_agent}`),
      p.status === "terkirim" && !jalan && h("form", { class: "baris tempel", onsubmit: (e) => { e.preventDefault(); lakukan(info, () => kirim(`studio/jadwal/${p.id}/link`, { link: link.value }), "Link tersimpan. Views mulai dipantau."); } }, isian(`link-${p.id}`, "Link setelah tayang", link), h("button", { type: "submit" }, "Simpan link")),
      bisaUbah && h("details", {}, h("summary", {}, "Ubah jam atau caption"), h("form", { class: "formulir", onsubmit: (e) => { e.preventDefault(); lakukan(info, () => kirim(`studio/jadwal/${p.id}`, { jadwal: dariInput(waktuEl.value), caption: capt.value, kerkun: kerkun.checked, produk_id: produkId }, "PATCH"), "Perubahan tersimpan."); } },
        isian(`waktu-${p.id}`, "Waktu Jakarta", waktuEl), isian(`capt-${p.id}`, "Caption", capt), p.platform === "tiktok" && h("label", { class: "centang" }, kerkun, "Pakai keranjang kuning"), produk.length > 0 && p.video && pilih(`produk-${p.id}`, "Produk di keranjang", produkId, [!produkId && opsi("", "Belum dipilih"), produk.map((x) => opsi(x.produk_id, x.nama))], (v) => { produkId = v; }), h("button", { type: "submit", class: "garis" }, "Simpan perubahan"))),
      h("div", { class: "aksi" }, p.status === "menunggu" && h("button", { type: "button", class: "putus", onclick: () => putus("setuju") }, "Setujui"), p.video && ["terkirim", "terjadwal"].includes(p.status) && h("a", { class: "tombol garis", href: `/api/studio/video/${p.video}?unduh=true`, download: "" }, "Unduh video"), p.gambar && ["terkirim", "terjadwal"].includes(p.status) && h("a", { class: "tombol garis", href: `/api/studio/gambar/${p.gambar}/file?unduh=true`, download: "" }, "Unduh gambar"),
        bisaUbah && denganAlasan(`ulang-${p.id}`, "Susun ulang", "Apa yang perlu diubah?", "Kirim ke agent", (a) => putus("ulang", a)), !["terbit", "tayang"].includes(p.tahap) && denganAlasan(`batal-${p.id}`, "Batalkan", "Kenapa dibatalkan? Boleh kosong", "Batalkan posting", (a) => putus("batal", a), false)), info));
}

export async function halamanJadwal() {
  const d = await api("studio/jadwal"), info = pesan(), infoAkun = pesan(), aktif = d.akun.filter((a) => a.aktif);
  if (!aktif.some((a) => String(a.id) === jadwalState.akun)) jadwalState.akun = String(aktif[0]?.id ?? "");
  for (const [k, ada] of [["video", d.video], ["gambar", d.gambar]]) jadwalState[k] = new Set([...jadwalState[k]].filter((i) => ada.some((x) => x.id === i)));
  if (d.rows.some((p) => p.status === "antre" || (p.status === "terkirim" && TAHAP[p.tahap])) || d.akun.some((a) => a.sambungan === "proses")) segarkanNanti(() => sedangMengetik() || document.querySelector("#tampil input[type=checkbox]:checked"));
  const menurut = (s) => d.rows.filter((p) => s.includes(p.status)), menunggu = menurut(["menunggu"]), dipilih = new Set();
  const massal = h("div", { class: "aksi aksi-massal", hidden: true });
  const segarkan = () => { massal.hidden = !dipilih.size; ganti(massal, h("p", {}, `${angka(dipilih.size)} dipilih`), h("button", { type: "button", class: "putus", onclick: () => lakukan(info, () => kirim("studio/jadwal/keputusan", { ids: [...dipilih], keputusan: "setuju" }), (r) => `${angka(r.diubah)} jadwal disetujui.`) }, "Setujui yang dipilih")); };
  const susun = h("button", { type: "button", onclick: () => lakukan(info, async () => { const r = await kirim("studio/jadwal", { akun_id: Number(jadwalState.akun), video: [...jadwalState.video], gambar: [...jadwalState.gambar] }); jadwalState.video.clear(); jadwalState.gambar.clear(); return r; }, (r) => `${angka(r.antre)} konten dikirim ke Agent Uploader.`) });
  const hitung = () => { const n = jadwalState.video.size + jadwalState.gambar.size; susun.textContent = n ? `Susun jadwal ${angka(n)} konten` : "Pilih konten dulu"; susun.disabled = !n; };
  hitung();
  const ubin = (jenis, x, src, teks) => h("label", {}, h("input", { type: "checkbox", checked: jadwalState[jenis].has(x.id), onchange: (e) => { e.target.checked ? jadwalState[jenis].add(x.id) : jadwalState[jenis].delete(x.id); hitung(); } }), h("img", { src, alt: "", width: "120", height: "160", loading: "lazy" }), h("span", { class: "nama" }, teks, h("span", { class: "redup kecil kapan" }, kapan(x.dibuat))));
  const perHari = (rows, tampil) => { const m = new Map(); for (const p of rows) { const k = p.jadwal ? hari(p.jadwal) : "Belum ada waktu"; m.set(k, [...(m.get(k) ?? []), p]); } return [...m].map(([k, r]) => h("div", { class: "hari" }, h("h3", { class: "judul-hari" }, k), h("ul", {}, r.map(tampil)))); };
  const bagian = (judul, teks, rows) => rows.length > 0 && h("section", { class: "blok" }, h("h2", {}, `${judul} (${angka(rows.length)})`), teks && h("p", { class: "redup" }, teks), perHari(rows, (p) => barisJadwal(p, d.produk.filter((x) => x.akun_id === p.akun_id), dipilih, segarkan)));
  const ada = d.video.length + d.gambar.length;
  return [h("h1", {}, "Jadwal posting"), info,
    bagian("Tunggu link", "Setelah tayang, tempel link-nya supaya views bisa dipantau. Kalau ada pesan merah, baca dulu sebelum upload.", menurut(["terkirim"]).filter((p) => !TAHAP[p.tahap])), bagian("Sedang diupload otomatis", "", menurut(["terkirim"]).filter((p) => TAHAP[p.tahap])),
    menunggu.length > 0 && h("div", {}, bagian("Menunggu persetujuanmu", menunggu.length > 1 && "Centang beberapa untuk menyetujui sekaligus.", menunggu), massal),
    bagian("Perlu dicek", "", menurut(["macet"])), bagian("Sedang disusun agent", "", menurut(["antre"])), bagian("Sudah dijadwalkan", "", menurut(["terjadwal"])),
    aktif.length > 0 && h("section", { class: "blok" }, h("h2", {}, "Susun jadwal baru"), !ada ? h("p", { class: "redup" }, "Tidak ada konten yang menunggu jadwal. Setujui video di halaman Hasil atau gambar di halaman Gambar.") : [
      h("div", { class: "baris" }, pilih("j-akun", "Untuk akun", jadwalState.akun, aktif.map((a) => opsi(a.id, `@${a.nama}, ${TEMPAT[a.platform]}`)), (v) => { jadwalState.akun = v; }), susun),
      h("p", { class: "redup" }, "Agent menulis caption, memilih jam, dan memilih sound. Jadwalnya menunggu persetujuanmu, kecuali di akun yang memakai mode sekali setuju."),
      h("div", { class: "ubin" }, d.gambar.map((g) => ubin("gambar", g, `/api/studio/gambar/${g.id}/file`, `${g.judul}, ${g.brand}`)), d.video.map((v) => ubin("video", v, `/api/studio/video/${v.id}/sampul`, v.copy)))]),
    h("section", { class: "blok" }, h("h2", {}, "Akun"), !d.akun.length && h("p", {}, "Belum ada akun. Tambahkan minimal satu, supaya agent bisa menyusun jadwal."), infoAkun,
      h("div", { class: "akun-daftar" }, d.akun.map((a) => h("details", {}, h("summary", {}, `@${a.nama}, ${TEMPAT[a.platform]}, ${a.brand}${a.aktif ? "" : " (tidak dipakai)"}`), formAkun(a, infoAkun), a.platform === "tiktok" && sambungan(a, d.siap_sambung, infoAkun)))),
      h("details", { open: !d.akun.length }, h("summary", {}, "Tambah akun"), formAkun(null, infoAkun)))];
}

/* Evaluasi */

const evaluasiState = { hasil: "semua", akun: "0" };
const HASIL = { winning: "Winning", tidak: "Tidak winning", kurang: "Data akun belum cukup" };

function barisEvaluasi(p) {
  const info = pesan(), views = h("input", { type: "number", min: 0, required: true, inputmode: "numeric" });
  const kali = p.views_h3 != null && p.median != null ? p.views_h3 / Math.max(1, p.median) : null;
  const status = p.hasil ? HASIL[p.hasil] : p.lama ? "Hanya dicatat, tayang sebelum dipantau" : p.perlu_isi && (p.platform === "instagram" || p.pesan) ? "Isi views hari ini" : p.views_h3 == null && Date.now() - new Date(p.tayang) > 96 * 3600e3 ? "Hari ketiga terlewat, jadi tidak dinilai" : "Belum hari ketiga";
  return h("li", { class: "nilai" }, contohGambar(p), h("div", { class: "posting-isi" }, h("h3", {}, p.isi.copy || p.isi.judul || p.caption || "Tanpa teks"), h("p", { class: "redup kecil" }, `@${p.akun}, ${p.kelompok}, tayang ${waktu(p.tayang)}`), p.evaluasi && h("p", { class: "prosa" }, p.evaluasi), p.hasil && p.hasil !== "kurang" && !p.evaluasi && h("p", { class: "redup" }, "Agent Evaluasi belum membahas konten ini."), p.pesan && h("p", { class: "salah" }, p.pesan),
    !p.lama && p.views_h3 == null && (p.platform === "instagram" || p.pesan) && Date.now() - new Date(p.tayang) < 96 * 3600e3 && h("form", { class: "baris tempel", onsubmit: (e) => { e.preventDefault(); lakukan(info, () => kirim(`studio/evaluasi/${p.id}/views`, { views: Number(views.value) }), "Views tersimpan."); } }, isian(`views-${p.id}`, "Views saat ini", views), h("button", { type: "submit", class: "garis" }, "Simpan views")),
    h("p", {}, h("a", { href: p.link, target: "_blank", rel: "noopener" }, "Buka postingan")), info),
    h("div", { class: "angka" }, h("strong", { class: p.hasil === "winning" ? "menang" : null }, status), h("p", { class: "views" }, p.views_h3 ?? p.views ? angka(p.views_h3 ?? p.views) : "Belum ada"), h("p", { class: "redup kecil" }, p.views_h3 != null ? "views di hari ketiga" : p.views != null ? `views, dibaca ${waktu(p.diukur)}` : "views"), kali != null && h("p", { class: "kecil" }, `${kali.toLocaleString("id-ID", { maximumFractionDigits: 1 })} kali median akunnya (${angka(p.median)})`)));
}

/** Garis retensi satu video sampai detik 20. Detik 10 diberi tanda, karena itu yang dikejar. */
function garisRetensi(v) {
  const X = 20, w = 200, t = 64, x = (s) => (s / X) * w, y = (n) => 4 + (1 - n / 100) * (t - 8), titik = Object.entries(v.kurva).map(([s, n]) => [Number(s), n]).filter(([s]) => s <= X).sort((a, b) => a[0] - b[0]);
  const el = (tag, attrs) => { const e = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const [k, n] of Object.entries(attrs)) e.setAttribute(k, n); return e; };
  const g = el("svg", { viewBox: `0 0 ${w} ${t}`, width: w, height: t, class: "garis-retensi", role: "img", "aria-label": `Bertahan ${v.kurva[1] ?? 0}% di detik 1, ${v.kurva[3] ?? 0}% di detik 3, ${v.kurva[10] ?? 0}% di detik 10` });
  g.append(el("line", { x1: x(10), x2: x(10), y1: 0, y2: t, class: "tanda-10" }), el("polyline", { points: titik.map(([s, n]) => `${x(s).toFixed(1)},${y(n).toFixed(1)}`).join(" ") }), el("circle", { cx: x(10), cy: y(v.kurva[10] ?? 0), r: 4 }));
  return g;
}
function bagianRetensi(d) {
  const r = d.resep, persen = (n) => `${Number(n ?? 0).toLocaleString("id-ID", { maximumFractionDigits: 1 })}%`, n = d.tonton.reduce((a, v) => a + v.views, 0), kini = n ? d.tonton.reduce((a, v) => a + v.views * (v.kurva[10] ?? 0), 0) / n : 0;
  if (!d.tonton.length) return null;
  return h("section", { class: "blok retensi" }, h("h2", {}, "Bertahan sampai detik 10"),
    h("div", { class: "target" }, h("p", {}, h("strong", {}, persen(kini)), ` dari target ${persen(r?.target ?? 30)}`), h("meter", { min: 0, max: 100, value: kini, "aria-label": "Rata-rata bertahan di detik 10" }), h("p", { class: "redup kecil" }, `Rata-rata ${angka(d.tonton.length)} video, ditimbang dengan views. `, kapan(d.tonton[0].diukur, "Dibaca "))),
    r?.resep?.length > 0 && h("div", {}, h("h3", {}, "Yang dipelajari agent"), h("ul", { class: "resep" }, r.resep.map((x) => h("li", {}, x.aturan, h("span", { class: "redup kecil" }, x.status === "terbukti" ? " Terbukti" : " Masih dugaan"))))),
    r?.uji && h("div", {}, h("h3", {}, "Sedang diuji"), h("p", {}, h("strong", {}, r.uji.yang_diuji), `. ${r.uji.cara}`)),
    h("ul", { class: "tonton" }, d.tonton.map((v) => h("li", {}, garisRetensi(v), h("div", {}, h("h3", {}, v.link ? h("a", { href: v.link, target: "_blank", rel: "noopener" }, v.judul) : v.judul), h("p", { class: "redup kecil" }, `@${v.akun}, ${angka(v.views)} views, rata-rata ${Number(v.rata).toLocaleString("id-ID", { maximumFractionDigits: 1 })} dari ${angka(Math.round(v.durasi))} detik`), h("p", {}, `Detik 1: ${persen(v.kurva[1])}, detik 3: ${persen(v.kurva[3])}, detik 10: `, h("strong", {}, persen(v.kurva[10]))), v.uji && h("p", { class: "redup kecil" }, `Menguji: ${v.uji}`))))));
}
export async function halamanEvaluasi() {
  const d = await api(`studio/evaluasi?${new URLSearchParams(evaluasiState)}`), info = pesan(), infoLama = pesan(), tiktok = d.akun.filter((a) => a.platform === "tiktok");
  let akunLama = String(tiktok[0]?.id ?? "");
  const link = h("textarea", { rows: 4, required: true, placeholder: "Satu link per baris, maksimal 10" }), kerkun = h("input", { type: "checkbox" });
  const buang = h("div", { class: "aksi" });
  const tawar = () => ganti(buang, h("button", { type: "button", class: "garis", onclick: () => { ganti(buang, h("p", {}, `Hapus ${angka(d.buang)} file video dari server? Postingan, angka, dan evaluasinya tetap ada.`), h("button", { type: "button", onclick: () => lakukan(info, () => kirim("studio/evaluasi/bersihkan", {}), (r) => `${angka(r.dihapus)} file video dihapus.`) }, "Hapus file"), h("button", { type: "button", class: "sunyi", onclick: tawar }, "Batal")); } }, `Hapus ${angka(d.buang)} file yang tidak winning (${d.buang_mb.toLocaleString("id-ID")} MB)`));
  tawar();
  return [h("h1", {}, "Evaluasi konten"), info, bagianRetensi(d),
    h("p", { class: "pengantar" }, `Winning berarti views hari ketiga minimal ${d.batas.toLocaleString("id-ID")} kali median akun itu sendiri. Satu akun mulai dinilai setelah punya ${angka(d.minimal + 1)} posting yang terukur di jenis yang sama.`),
    d.ringkas.length > 0 && h("table", { class: "ringkas" }, h("caption", {}, "Hasil per jenis"), h("thead", {}, h("tr", {}, ["Jenis", "Winning", "Dinilai", "Data kurang", "Belum hari ketiga"].map((t) => h("th", { scope: "col" }, t)))), h("tbody", {}, d.ringkas.map((r) => h("tr", {}, h("th", { scope: "row" }, r.kelompok), [r.winning, r.dinilai, r.kurang, r.menunggu].map((n) => h("td", {}, angka(n))))))),
    d.buang > 0 && buang,
    h("div", { class: "saringan" }, pilih("e-hasil", "Tampilkan", evaluasiState.hasil, Object.entries({ semua: "Semua posting", winning: "Winning", tidak: "Tidak winning", kurang: "Data akun belum cukup", menunggu: "Belum hari ketiga", lama: "Hanya dicatat" }).map(([k, l]) => opsi(k, l)), (v) => { evaluasiState.hasil = v; tampilkan(); }), pilih("e-akun", "Akun", evaluasiState.akun, [opsi("0", "Semua akun"), d.akun.map((a) => opsi(a.id, `@${a.nama}, ${TEMPAT[a.platform]}`))], (v) => { evaluasiState.akun = v; tampilkan(); })),
    d.rows.length ? h("ul", { class: "nilai-daftar" }, d.rows.map(barisEvaluasi)) : keadaan("Belum ada posting di sini", "Posting muncul setelah link-nya ditempel di halaman Jadwal, atau dicatat lewat formulir di bawah.", h("a", { class: "tombol", href: "#/jadwal" }, "Buka Jadwal")),
    h("section", { class: "blok" }, h("h2", {}, "Catat posting dari luar Studio"), !tiktok.length ? h("p", {}, "Tambahkan akun TikTok di halaman Jadwal dulu.") : h("form", { class: "formulir sempit", onsubmit: (e) => { e.preventDefault(); lakukan(infoLama, () => kirim("studio/evaluasi/lama", { akun_id: Number(akunLama), link: link.value.split(/\s+/).filter(Boolean), kerkun: kerkun.checked }), (r) => `${angka(r.masuk)} posting dicatat.`); } },
      h("p", { class: "redup" }, "Untuk video TikTok yang sudah kamu upload sendiri. Yang umurnya di bawah 4 hari ikut dinilai."), pilih("l-akun", "Akun", akunLama, tiktok.map((a) => opsi(a.id, `@${a.nama}`)), (v) => { akunLama = v; }), isian("l-link", "Link video", link), h("label", { class: "centang" }, kerkun, "Semua link ini pakai keranjang kuning"), h("button", { type: "submit", class: "garis" }, "Catat posting"), infoLama))];
}
