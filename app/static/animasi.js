import { angka, api, dasar, gagal, ganti, h, isian, kabari, kapan, kirim, opsi, pilih, tampilkan, tunda } from "./inti.js";

/* Animasi: isi topik, tinjau naskah, lalu tunggu videonya */

const animasiState = { topik: "", mode: "edukasi", arahan: "", akun: "", langsung: false, produk: "", tokoh: [], sunting: {}, tema: "", bukaIde: false, pilihan: new Map(), buka: new Map() };
const MODE = { edukasi: ["Full edukasi", "Tanpa merek sama sekali, termasuk di caption."], tapin: ["Edukasi + tap in produk", "Produk pilihanmu disebut sekali di akhir, dengan kemasan aslinya."] };
const TOKOH = { narator: "Narator", flek: "Si Flek", jerawat: "Si Jerawat", minyak: "Si Minyak", kuman: "Si Kuman", debu: "Si Debu", air: "Si Air", kulit: "Si Kulit", vitaminc: "Si Vitamin C", niacinamide: "Si Niacinamide", matahari: "Si Matahari", awan: "Si Awan", sunscreen: "Si Sunscreen", wash: "Si Sabun Muka", toner: "Si Toner", krim: "Si Krim" };
/** Pilihan produk untuk video tap in. Fotonya ikut tampil supaya tidak salah pilih. */
export function pilihProduk(id, daftar, nilai, ubah) {
  const foto = h("img", { class: "foto-produk", alt: "", width: "64", height: "64" }), lihat = (v) => { foto.hidden = !v; if (v) foto.src = `/api/studio/foto/${v}`; };
  const wadah = pilih(id, "Produk yang dijual", nilai, [opsi("", "Pilih produk"), daftar.map((p) => opsi(p.id, p.brand === "B Erl" ? p.nama : `${p.nama}, ${p.brand}`))], (v) => { lihat(v); ubah(v); });
  lihat(nilai);
  return h("div", { class: "pilih-produk" }, foto, wadah);
}
const wajah = (n, ukuran = 44) => h("img", { class: "wajah", src: `/static/tokoh/${n}.webp`, alt: "", width: String(ukuran), height: String(ukuran), loading: "lazy" });
const lamanya = (d) => (d < 60 ? `${angka(Math.round(d))} detik` : `${angka(Math.floor(d / 60))} menit${Math.round(d % 60) ? ` ${Math.round(d % 60)} detik` : ""}`);
const kataIni = (daftar) => daftar.flat().reduce((n, x) => n + x.replace(/<[^>]*>/g, " ").trim().split(/\s+/).filter(Boolean).length, 0);

function rekapWaktu(w) {
  if (!w?.length) return null;
  return h("details", {}, h("summary", {}, `Lama pengerjaan, total ${lamanya(w.reduce((a, x) => a + x.detik, 0))}`),
    h("ul", { class: "rekap" }, w.map((x) => h("li", {}, h("span", {}, x.tahap), h("span", { class: "redup" }, x.oleh), h("span", {}, lamanya(x.detik))))));
}

// Nilai dari Agent Pengamat, yang menonton video jadi sampai habis. Bentuknya dari model, jadi tiap bagian diperiksa dulu.
function catatanPengamat(p) {
  if (!p || typeof p !== "object") return null;
  const nilai = [["hook", "pembuka"], ["visual", "gambar"], ["suara", "suara"], ["lucu", "lucu"], ["jelas", "jelas"]].filter(([k]) => Number.isFinite(p[k])).map(([k, l]) => `${l} ${p[k]}/10`);
  const masalah = Array.isArray(p.masalah) ? p.masalah : [], saran = Array.isArray(p.saran) ? p.saran : [];
  return h("details", {}, h("summary", {}, `Agent Pengamat: ${nilai.slice(0, 3).join(", ") || "sudah menonton"}`), h("div", { class: "pengamat" }, h("p", { class: "redup" }, nilai.join(", ")),
    p.terbaik && h("p", {}, `Paling berhasil: ${p.terbaik}`), masalah.length > 0 && h("ul", {}, masalah.map((m) => h("li", {}, `${m.detik ?? ""} ${m.apa ?? ""} (${m.berat ?? "ringan"})`))), saran.length > 0 && h("p", {}, `Saran: ${saran.join(" ")}`)));
}

function tinjauAnimasi(a) {
  const s = (animasiState.sunting[a.id] ??= { judul: a.naskah.judul, caption: a.naskah.caption ?? "", kotak: a.naskah.adegan.map((x) => x.kotak ?? ""), ucapan: a.naskah.adegan.map((x) => x.ucapan.map((u) => u.teks)) });
  const info = h("p", { class: "salah", role: "alert" }), jumlah = h("p", { class: "redup", role: "status" }), c = a.naskah.checker;
  const hitung = () => { const n = kataIni(s.ucapan); jumlah.textContent = `${angka(n)} kata, videonya kira-kira ${angka(Math.round(n / 2.25))} detik.`; };
  const teks = (id, label, nilai, ubah, baris = 2) => isian(id, label, h("textarea", { value: nilai, rows: baris, oninput: (e) => { ubah(e.target.value); hitung(); } }));
  const kirimkan = async (path, data, kabar, tombol) => { tombol.disabled = true; try { await kirim(`studio/animasi/${a.id}/${path}`, data); delete animasiState.sunting[a.id]; kabari(kabar); await tampilkan(); } catch (e) { tombol.disabled = false; gagal(e, info); } };
  const alasan = h("input", { placeholder: "misalnya: pembukanya kurang nendang" });
  const buang = h("div", { class: "aksi" }), tawar = () => ganti(buang, h("button", { type: "button", class: "sunyi", onclick: () => { ganti(buang, h("p", {}, "Hapus naskah ini? Tidak bisa dikembalikan."), h("button", { type: "button", onclick: async (e) => { e.target.disabled = true; try { await kirim(`studio/animasi/${a.id}`, {}, "DELETE"); delete animasiState.sunting[a.id]; kabari("Naskah dihapus."); await tampilkan(); } catch (x) { e.target.disabled = false; gagal(x, info); } } }, "Hapus naskah"), h("button", { type: "button", class: "garis", onclick: tawar }, "Batal")); } }, "Hapus naskah ini"));
  tawar();
  hitung();
  return h("article", { class: "naskah" }, h("p", { class: "redup" }, `${MODE[a.mode][0]}${a.produk ? `, ${a.produk}` : ""}, untuk @${a.akun}`), h("h2", {}, a.topik),
    c && h("p", { class: "redup" }, `Nilai Agent Checker: pembuka ${c.nilai_hook}/10, bahasa ${c.nilai_bahasa}/10.`),
    h("div", { class: "naskah-animasi" }, teks(`j-${a.id}`, "Teks pembuka di layar", s.judul, (v) => { s.judul = v; }, 1),
      h("ol", {}, a.naskah.adegan.map((x, i) => h("li", {}, h("div", {}, h("h3", {}, `Adegan ${i + 1}`), h("p", { class: "redup kecil" }, x.kejadian)),
        h("div", { class: "ucapan" }, x.ucapan.map((u, j) => h("div", { class: "dialog" }, TOKOH[u.siapa] && u.siapa !== "narator" ? wajah(u.siapa) : h("span", { class: "wajah narator", "aria-hidden": "true" }, "N"), teks(`u-${a.id}-${i}-${j}`, `${TOKOH[u.siapa] ?? u.siapa}${u.gaya ? `, ${u.gaya}` : ""}`, s.ucapan[i][j], (v) => { s.ucapan[i][j] = v; }))),
          i > 0 && isian(`k-${a.id}-${i}`, "Teks kotak putih (boleh kosong)", h("input", { value: s.kotak[i], maxlength: "60", oninput: (e) => { s.kotak[i] = e.target.value; } })))))),
      teks(`c-${a.id}`, "Caption", s.caption, (v) => { s.caption = v; }, 4)),
    h("div", { class: "putuskan" }, jumlah, h("p", { class: "redup kecil" }, "Tanda seperti <chuckle> adalah suara spontan, tidak ikut tampil di teks. Setelah diklik, videonya biasanya jadi dalam 5 menit. Kalau mesin T4 sedang penuh, dibuat di VPS sekitar 15 sampai 30 menit."),
      h("div", { class: "aksi" }, h("button", { type: "button", class: "putus", onclick: (e) => kirimkan("buat", s, "Naskah masuk antrean render.", e.target) }, "Buat videonya")),
      h("div", { class: "baris" }, isian(`a-${a.id}`, "Kalau belum cocok, tulis sebabnya", alasan), h("button", { type: "button", class: "garis", onclick: (e) => { if (alasan.value.trim().length < 3) { info.textContent = "Tulis dulu sebabnya, supaya agent tahu apa yang diperbaiki."; return alasan.focus(); } kirimkan("ulang", { alasan: alasan.value }, "Naskah ditulis ulang.", e.target); } }, "Tulis ulang naskah")), buang, info));
}

function barisAnimasi(a) {
  const info = h("p", { class: "salah", role: "alert" }), jalan = ["menulis", "membuat"].includes(a.status);
  const aksi = async (path, method) => { try { await kirim(`studio/animasi/${a.id}${path}`, {}, method); await tampilkan(); } catch (e) { gagal(e, info); } };
  const hapus = h("button", { type: "button", class: "sunyi", onclick: () => ganti(alat, h("p", {}, a.status === "jadi" ? "Hapus dari daftar ini? Videonya tetap ada di Hasil." : "Hapus permintaan ini?"), h("button", { type: "button", onclick: () => aksi("", "DELETE") }, "Hapus"), h("button", { type: "button", class: "garis", onclick: tampilkan }, "Batal")) }, "Hapus");
  const alat = h("div", { class: "aksi" }, a.video_status && h("a", { class: "tombol garis", href: `#/hasil/${a.video_status}/${a.video_id}` }, "Lihat videonya"), a.status === "gagal" && h("button", { type: "button", onclick: () => aksi("/coba", "POST") }, "Coba lagi"), !jalan && hapus);
  const keterangan = { antre: "Menunggu giliran ditulis", siap: "Menunggu giliran render", menulis: a.tahap || "Menulis naskah", membuat: a.tahap || "Menyiapkan video", jadi: "Selesai", gagal: "Gagal" }[a.status];
  return h("li", {}, a.video_status ? h("a", { class: "sampul", href: `#/hasil/${a.video_status}/${a.video_id}`, "aria-label": `Buka video ${a.naskah?.judul ?? a.topik}` }, h("img", { src: `/api/studio/video/${a.video_id}/sampul`, alt: "", width: "72", height: "128", loading: "lazy" })) : h("span", { class: "sampul kosong" }), h("div", {}, h("h3", {}, a.naskah?.judul ?? a.topik), h("p", { class: "redup kecil" }, `${MODE[a.mode][0]}${a.produk ? `, ${a.produk}` : ""}, @${a.akun}`), a.revisi && h("p", { class: "kecil" }, `Revisi: ${a.revisi.catatan}`),
    h("p", { class: "redup kecil" }, a.status === "jadi" && a.video_dibuat ? kapan(a.video_dibuat, "Dibuat ") : kapan(a.dibuat, "Diminta ")),
    h("p", { class: a.status === "gagal" ? "salah" : null, role: jalan ? "status" : null }, `${keterangan}${a.persen && jalan ? `, ${a.persen}%` : ""}${jalan && a.diam ? ". Pekerjanya belum memberi kabar, tugas ini akan diambil ulang otomatis." : ""}`),
    a.status === "membuat" && h("progress", { max: 100, value: a.persen || null, "aria-label": "Kemajuan render" }), a.pesan && h("p", { class: a.status === "gagal" ? "salah" : "redup" }, a.pesan), catatanPengamat(a.tinjauan), rekapWaktu(a.waktu), info, alat));
}

/** Usulan topik dari Agent Riset. Yang dicentang ikut dibuat bersama topik yang ditulis sendiri. */
function panelIde(ide, rows, berubah, cekProduk) {
  const st = animasiState, info = h("p", { class: "salah", role: "alert" }), jalan = ["antre", "proses"].includes(ide?.status), sudah = new Set(rows.map((a) => a.topik.toLowerCase()));
  const tema = h("input", { value: st.tema, maxlength: "200", autocomplete: "off", placeholder: "misalnya: sunscreen", oninput: (e) => { st.tema = e.target.value; } });
  const minta = async (e) => {
    e.preventDefault();
    if (st.tema.trim().length < 3) { info.textContent = "Tulis temanya dulu, minimal 3 huruf."; return tema.focus(); }
    if (!cekProduk(info)) return;
    try { await kirim("studio/animasi/ide", { tema: st.tema, mode: st.mode, produk_id: st.mode === "tapin" ? Number(st.produk) : null }); st.pilihan.clear(); st.tema = ""; kabari("Agent Riset mulai mencari ide."); await tampilkan(); } catch (x) { gagal(x, info); }
  };
  const baris = (x) => h("li", {}, h("label", {}, h("input", { type: "checkbox", checked: st.pilihan.has(x.topik), disabled: sudah.has(x.topik.toLowerCase()), onchange: (e) => { e.target.checked ? st.pilihan.set(x.topik, x) : st.pilihan.delete(x.topik); berubah(); } }),
    h("span", { class: "ide-tokoh" }, x.tokoh.filter((t) => TOKOH[t]).map((t) => wajah(t, 36))), h("span", {}, h("strong", {}, x.topik), h("span", { class: "redup kecil" }, sudah.has(x.topik.toLowerCase()) ? "Sudah pernah diminta" : x.alasan))));
  return h("details", { class: "ide", open: st.bukaIde || Boolean(ide), ontoggle: (e) => { st.bukaIde = e.target.open; } }, h("summary", {}, "Belum punya topik? Minta ide ke agent"),
    h("form", { class: "baris", onsubmit: minta }, isian("an-tema", "Tema", tema), h("button", { class: "garis", disabled: jalan }, jalan ? "Sedang dicari…" : "Cari ide")), info,
    jalan && h("p", { class: "redup", role: "status" }, `Agent Riset mencari ide soal ${ide.tema}. Biasanya 1 sampai 3 menit.`), ide?.status === "gagal" && h("p", { class: "salah" }, "Agent belum berhasil menemukan ide. Coba tema yang lebih spesifik."),
    ide?.status === "jadi" && [h("div", { class: "kepala-ide" }, h("p", {}, `Ide soal ${ide.tema}`), h("button", { type: "button", class: "sunyi", onclick: async () => { st.pilihan.clear(); st.bukaIde = false; try { await kirim(`studio/animasi/ide/${ide.id}`, {}, "DELETE"); await tampilkan(); } catch (x) { gagal(x, info); } } }, "Bersihkan")), h("ul", { class: "ide-daftar" }, ide.hasil.map(baris))]);
}

/** Sisa unit Colab. Angkanya dikirim pekerja animasi, jadi umurnya ikut ditulis kalau sudah lama. */
function mesinColab(m) {
  if (!m) return h("p", { class: "mesin redup" }, "Sisa unit Colab belum terbaca.");
  const s = m.isi, n = (x) => x.toLocaleString("id-ID", { maximumFractionDigits: 1 });
  if (s.saldo == null) return h("p", { class: "mesin salah" }, "Akun Colab tidak terhubung. Video tetap dibuat di VPS, hanya lebih lama.");
  return h("dl", { class: "mesin" }, [["Sisa unit Colab", n(s.saldo), `cukup untuk sekitar ${angka(Math.floor(s.saldo / s.per_video))} video`], ["Terpakai hari ini", `${n(s.hari_ini)} dari ${n(s.batas_hari)}`, "batas harian Studio"], ["Mesin T4", s.menyala ? "Menyala" : "Mati", m.umur > 900 ? `dibaca ${angka(Math.round(m.umur / 60))} menit lalu` : s.menyala ? "sedang dipakai" : "menyala sendiri saat dibutuhkan"]].map(([k, v, ket]) => h("div", { class: k === "Sisa unit Colab" && s.saldo < 20 ? "tipis" : null }, h("dt", {}, k), h("dd", {}, h("strong", {}, v), h("span", { class: "redup kecil" }, ket)))));
}

export async function halamanAnimasi() {
  const d = await api("studio/animasi"), info = h("p", { class: "salah", role: "alert" }), st = animasiState;
  st.akun ||= dasar.awal.akun[0] ?? "";
  for (const t of [...st.pilihan.keys()]) if (!d.ide?.hasil?.some((x) => x.topik === t)) st.pilihan.delete(t);
  const topikDitulis = () => [...new Set(st.topik.split("\n").map((t) => t.trim()).filter(Boolean))];
  const topik = h("textarea", { value: st.topik, rows: 3, maxlength: "6000", placeholder: "kenapa kulit berminyak tetap butuh pelembap\nsunscreen perlu diulang atau nggak", oninput: (e) => { st.topik = e.target.value; berubah(); } });
  const akun = h("input", { value: st.akun, required: true, list: "akun-ada", autocomplete: "off", placeholder: "nama akun tanpa spasi", oninput: (e) => { st.akun = e.target.value; } });
  const tombol = h("button", {}), hitungan = h("p", { class: "redup kecil", role: "status" });
  if (!d.produk.some((p) => String(p.id) === st.produk)) st.produk = "";
  const produk = pilihProduk("an-produk", d.produk, st.produk, (v) => { st.produk = v; });
  produk.hidden = st.mode !== "tapin";
  const cekProduk = (tempat) => { if (st.mode !== "tapin" || st.produk) return true; tempat.textContent = "Pilih dulu produk yang dijual di video ini."; document.getElementById("an-produk").focus(); return false; };
  const berubah = () => {
    const n = topikDitulis().length + st.pilihan.size;
    tombol.textContent = n > 1 ? `Tulis ${angka(n)} naskah` : "Tulis naskahnya";
    hitungan.textContent = n > d.sisa ? `Antrean hanya muat ${angka(d.sisa)} video lagi.` : n > 5 ? `${angka(n)} video. Kuota suara gratis biasanya cukup untuk 5 sampai 10 video per hari, sisanya otomatis dilanjutkan besok.` : "";
  };
  const form = h("form", { class: "formulir", onsubmit: async (e) => {
    e.preventDefault();
    const ditulis = topikDitulis(), pendek = ditulis.find((t) => t.length < 8), bersama = st.tokoh.length > 0 && `Tokoh utama: ${st.tokoh.map((t) => TOKOH[t]).join(" dan ")}.`;
    if (!ditulis.length && !st.pilihan.size) { info.textContent = "Tulis minimal satu topik, atau centang ide dari agent."; return topik.focus(); }
    if (pendek) { info.textContent = `Topik "${pendek}" terlalu pendek. Tulis minimal 8 huruf.`; return topik.focus(); }
    if (!cekProduk(info)) return;
    const arahan = (tokoh) => [tokoh, st.arahan].filter(Boolean).join(" ").slice(0, 600);
    const daftar = [...ditulis.map((t) => ({ topik: t, arahan: arahan(bersama) })), ...[...st.pilihan.values()].map((x) => ({ topik: x.topik, arahan: arahan(bersama || (x.tokoh.length > 0 && `Tokoh utama: ${x.tokoh.map((t) => TOKOH[t] ?? t).join(" dan ")}.`)) }))];
    tombol.disabled = true;
    try { const r = await kirim("studio/animasi/banyak", { daftar, mode: st.mode, akun: st.akun, langsung: st.langsung, produk_id: st.mode === "tapin" ? Number(st.produk) : null }); st.topik = st.arahan = ""; st.tokoh = []; st.pilihan.clear(); kabari(r.masuk > 1 ? `${angka(r.masuk)} topik masuk antrean. Naskah pertama siap dalam 3 sampai 5 menit.` : "Masuk antrean. Naskahnya biasanya siap dalam 3 sampai 5 menit."); await tampilkan(); } catch (x) { tombol.disabled = false; gagal(x, info); }
  } },
    isian("an-topik", "Topik, satu baris untuk satu video", topik),
    h("fieldset", { class: "pilihan-grup" }, h("legend", { class: "redup kecil" }, "Jenis video"), Object.entries(MODE).map(([k, [nama, ket]]) => h("label", { class: "pilihan" }, h("input", { type: "radio", name: "an-mode", value: k, checked: st.mode === k, onchange: () => { st.mode = k; produk.hidden = k !== "tapin"; } }), h("span", {}, h("strong", {}, nama), ket)))), produk,
    h("fieldset", { class: "tokoh-grup" }, h("legend", {}, "Tokoh utama, paling banyak dua. Kosongkan kalau mau dipilihkan agent"), Object.keys(TOKOH).filter((t) => t !== "narator").map((t) => h("label", { class: "tokoh" }, h("input", { type: "checkbox", checked: st.tokoh.includes(t), onchange: (e) => {
      st.tokoh = e.target.checked ? [...st.tokoh, t].slice(-2) : st.tokoh.filter((x) => x !== t);
      form.querySelectorAll(".tokoh input").forEach((c) => { c.checked = st.tokoh.includes(c.value); });
    }, value: t }), wajah(t, 56), h("span", {}, TOKOH[t].replace(/^Si /, ""))))),
    isian("an-akun", "Untuk akun", akun), h("datalist", { id: "akun-ada" }, dasar.awal.akun.map((a) => h("option", { value: a }))),
    isian("an-arahan", "Arahan tambahan (boleh kosong)", h("textarea", { value: st.arahan, rows: 2, maxlength: "600", placeholder: "misalnya: gayanya sok akrab, jangan sebut harga", oninput: (e) => { st.arahan = e.target.value; } })),
    h("label", { class: "centang" }, h("input", { type: "checkbox", id: "an-langsung", checked: st.langsung, onchange: (e) => { st.langsung = e.target.checked; } }), "Langsung buat videonya tanpa saya tinjau naskahnya"), tombol, hitungan, info);
  berubah();
  const tinjau = d.rows.filter((a) => a.status === "tinjau"), lain = d.rows.filter((a) => a.status !== "tinjau");
  // Halaman tidak dimuat ulang saat ada isian yang sedang dipakai, supaya ketikan tidak hilang.
  if (lain.some((a) => ["antre", "menulis", "siap", "membuat"].includes(a.status)) || ["antre", "proses"].includes(d.ide?.status)) tunda.id = setTimeout(function ulang() { if (document.activeElement?.matches?.("input:not([type=checkbox], [type=radio]), textarea")) tunda.id = setTimeout(ulang, 5000); else tampilkan(); }, 8000);
  // Beberapa naskah sekaligus dilipat, supaya yang dibuka cukup satu.
  const lipat = (a, i) => h("details", { class: "lipat", open: st.buka.has(a.id) ? st.buka.get(a.id) : i === 0, ontoggle: (e) => { st.buka.set(a.id, e.target.open); } }, h("summary", {}, a.naskah.judul), tinjauAnimasi(a));
  return [h("h1", {}, "Video animasi"), h("p", { class: "pengantar" }, "Tulis topiknya, boleh beberapa sekaligus. Agent meriset dan menulis naskah, kamu tinjau, lalu videonya dibuat lengkap dengan suara, musik, dan teks."), mesinColab(d.mesin),
    tinjau.length > 1 ? h("section", { class: "tinjau-banyak" }, h("h2", {}, `${angka(tinjau.length)} naskah menunggu kamu tinjau`), tinjau.map(lipat)) : tinjau.map(tinjauAnimasi),
    h("div", { class: "bikin" }, h("section", { class: "panel" }, h("h2", {}, "Buat baru"), panelIde(d.ide, d.rows, berubah, cekProduk), form),
      h("section", {}, h("h2", {}, "Antrean dan riwayat"), lain.length ? h("ul", { class: "antrean" }, lain.map(barisAnimasi)) : h("p", { class: "redup" }, "Belum ada video animasi. Isi topik di formulir untuk mulai.")))];
}
