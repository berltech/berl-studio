// Ruang periksa video: satu video besar, keputusan di sampingnya, lalu otomatis pindah ke video berikutnya.
import { pilihProduk } from "./animasi.js";
import { muatUlangDraf } from "./buat.js";
import { angka, api, bagian, copyDari, dasar, gagal, ganti, gantiAlamat, h, isian, kabari, kapan, keadaan, kirim, opsi, pilih, rute, segarkanMenu, tab, tampilkan, tunda } from "./inti.js";

const LABEL = { jadi: "Menunggu", proses: "Sedang dibuat", disetujui: "Disetujui", ditolak: "Ditolak", gagal: "Gagal" };
const KOSONG = { jadi: ["Tidak ada video yang menunggu", "Buat video baru, dan hasilnya muncul di sini."], proses: ["Tidak ada video yang sedang dibuat", "Video yang selesai pindah ke daftar yang menunggu keputusanmu."], disetujui: ["Belum ada video yang disetujui", "Video yang disetujui bisa diunduh sekaligus per akun dari sini."],
  ditolak: ["Belum ada video yang ditolak", "Video yang kamu tolak pindah ke sini."], gagal: ["Tidak ada video yang gagal", "Kalau ada yang bermasalah, sebabnya tertulis di sini."] };
const NILAI = [["hook", "Pembuka"], ["visual", "Gambar"], ["suara", "Suara"], ["lucu", "Lucu"], ["jelas", "Jelas"]];
const st = { akun: "", grid: false };
const asal = (v) => (v.isi.potongan ? `Campuran ${v.footage.slice(7)}` : v.nama ?? v.footage.replace(/^Animasi: /, "Animasi, "));
const lama = (d) => (d ? `${angka(Math.round(d))} detik` : null);
// Video hasil revisi memakai nomor yang sama, jadi alamatnya diberi versi supaya browser tidak menampilkan yang lama.
const versi = (v) => Date.parse(v.dibuat), sampul = (v) => `/api/studio/video/${v.id}/sampul?v=${versi(v)}`;
const video = (v, attrs) => h("video", { src: `/api/studio/video/${v.id}?v=${versi(v)}`, poster: sampul(v), controls: true, preload: "none", playsinline: "", loop: true, width: "1080", height: "1920", "aria-label": copyDari(v.isi), ...attrs });
const hasilPutusan = (n, keputusan, r) => [`${n > 1 ? `${angka(n)} video` : "Video"} ${keputusan}.`, r.dijadwalkan > 0 && `${angka(r.dijadwalkan)} langsung dikirim ke Agent Uploader.`, ...(r.masalah ?? [])].filter(Boolean).join(" ");

function skor(t) {
  const ada = NILAI.filter(([k]) => Number.isFinite(t?.[k]));
  if (!ada.length) return null;
  const masalah = Array.isArray(t.masalah) ? t.masalah : [], saran = Array.isArray(t.saran) ? t.saran : [];
  return h("section", { class: "skor" }, h("h3", {}, "Penilaian Agent Pengamat"), h("ul", {}, ada.map(([k, l]) => h("li", {}, h("span", {}, l), h("meter", { min: 0, max: 10, value: t[k], "aria-label": l }), h("span", { class: "nilai-angka" }, String(t[k]))))),
    masalah.length > 0 && h("ul", { class: "temuan" }, masalah.map((m) => h("li", {}, `${m.detik ?? ""} ${m.apa ?? ""}`.trim()))), saran.length > 0 && h("details", {}, h("summary", {}, "Saran perbaikan"), saran.map((x) => h("p", {}, x))));
}

/** Catatan untuk agent dan tombol revisi. Animasi dikerjakan ulang otomatis, video footage dibuka lagi di halaman Buat. */
function revisi(v, catatan, info, keluarkan) {
  const kolom = isian(`catatan-${v.id}`, "Catatan untuk agent, dibaca juga untuk video berikutnya", catatan);
  if (!v.mode && !v.pustaka_id && !v.footage.startsWith("produk:")) return h("div", { class: "revisi" }, kolom);
  if (!v.mode) return h("div", { class: "revisi" }, kolom, h("button", { type: "button", class: "garis", onclick: () => { if (muatUlangDraf(v)) location.hash = "#/buat"; else info.textContent = "Bahan video ini sudah tidak ada, jadi tidak bisa dibuka lagi."; } }, "Ubah di halaman Buat"));
  let bagianUbah = "gambar", produk = v.produk_id ? String(v.produk_id) : "";
  const wadah = h("form", { class: "revisi-isi", hidden: true, onsubmit: async (e) => {
    e.preventDefault();
    if (catatan.value.trim().length < 5) { info.textContent = "Tulis dulu apa yang harus diubah."; return catatan.focus(); }
    if (v.mode === "tapin" && !produk) { info.textContent = "Pilih dulu produk yang benar."; return document.getElementById(`rp-${v.id}`)?.focus(); }
    e.submitter.disabled = true;
    try { await kirim("studio/animasi/revisi", { video_id: v.id, bagian: bagianUbah, catatan: catatan.value.trim(), produk_id: produk ? Number(produk) : null }); kabari(bagianUbah === "gambar" ? "Revisi masuk antrean. Hasilnya kembali ke sini sekitar 5 menit setelah gilirannya." : "Naskah sedang direvisi. Tinjau dulu di halaman Animasi sebelum videonya dibuat."); await keluarkan("ditolak"); } catch (x) { e.submitter.disabled = false; gagal(x, info); }
  } }, h("fieldset", { class: "pilihan-grup" }, h("legend", {}, "Yang diubah"), [["gambar", "Gambar dan adegan", "Suaranya tetap, jadi tidak memakai kuota."], ["naskah", "Naskah dan suara", "Ditulis ulang, lalu kamu tinjau lagi."]].map(([k, nama, ket]) => h("label", { class: "pilihan" }, h("input", { type: "radio", name: `bagian-${v.id}`, value: k, checked: k === bagianUbah, onchange: () => { bagianUbah = k; } }), h("span", {}, h("strong", {}, nama), h("span", { class: "redup" }, ket))))));
  const buka = h("button", { type: "button", class: "garis", onclick: async () => {
    if (v.mode === "tapin" && !wadah.querySelector(".pilih-produk")) try { wadah.append(pilihProduk(`rp-${v.id}`, (await api("studio/animasi")).produk, produk, (x) => { produk = x; })); } catch (x) { return gagal(x, info); }
    if (!wadah.querySelector("[type=submit]")) wadah.append(h("div", { class: "aksi" }, h("button", { type: "submit" }, "Kirim revisi"), h("button", { type: "button", class: "sunyi", onclick: () => { wadah.hidden = true; buka.hidden = false; } }, "Batal")));
    wadah.hidden = false; buka.hidden = true; catatan.focus();
  } }, "Minta revisi");
  return h("div", { class: "revisi" }, kolom, buka, wadah);
}

/** Satu per satu, dengan daftar di kiri. Tombol S menyetujui, T menolak, panah berpindah. */
function ruang(d, status) {
  let rows = d.rows, i = Math.max(0, rows.findIndex((v) => String(v.id) === bagian(2))), sibuk = false;
  const panggung = h("div", { class: "panggung" }), detail = h("div", { class: "detail" }), daftar = h("ol", { class: "antrean-video" }), wadah = h("div", { class: "ruang" }, daftar, panggung, detail);
  const ubin = (v, n) => h("li", {}, h("button", { type: "button", "aria-current": n === i ? "true" : null, "aria-label": `Video ${n + 1} dari ${rows.length}: ${copyDari(v.isi)}`, onclick: () => ke(n) }, h("img", { src: sampul(v), alt: "", width: "54", height: "96", loading: "lazy" }), h("span", {}, copyDari(v.isi), h("span", { class: "redup kecil kapan" }, kapan(v.dibuat)))));
  function ke(n, putar = true) {
    i = Math.max(0, Math.min(rows.length - 1, n));
    const v = rows[i];
    gantiAlamat(`hasil/${status}/${v.id}`);
    ganti(daftar, rows.map(ubin));
    const kini = daftar.children[i];
    kini?.scrollIntoView({ block: "nearest", inline: "center" });
    const layar = video(v);
    ganti(panggung, layar);
    if (putar) layar.play().catch(() => {}); // Browser boleh menolak putar otomatis. Tombol putarnya tetap ada.
    const info = h("p", { class: "salah", role: "alert" }), catatan = h("textarea", { rows: "2", maxlength: "600", placeholder: "misalnya: produknya kurang besar, senyumnya kurang jahil" });
    const keluarkan = async (dari) => {
      rows = rows.filter((x) => x.id !== v.id); d.jumlah[status]--;
      if (dari) d.jumlah[dari]++;
      if (status === "jadi") dasar.awal.menunggu.hasil--;
      segarkanMenu(); wadah.dispatchEvent(new Event("berubah"));
      if (rows.length) ke(Math.min(i, rows.length - 1)); else { gantiAlamat(`hasil/${status}`); await tampilkan(); }
    };
    const putus = async (keputusan) => {
      if (sibuk) return;
      sibuk = true;
      try {
        const r = await kirim("studio/hasil/keputusan", { ids: [v.id], keputusan, alasan: catatan.value.trim() });
        kabari(hasilPutusan(1, keputusan, r), r.masalah?.length > 0);
        await keluarkan(keputusan);
      } catch (e) { gagal(e, info); }
      sibuk = false;
    };
    wadah.putus = putus;
    ganti(detail, h("p", { class: "redup" }, `Video ${angka(i + 1)} dari ${angka(rows.length)}`), h("h2", {}, copyDari(v.isi)),
      h("div", { class: "keputusan" }, h("div", { class: "aksi" }, v.status !== "disetujui" && h("button", { type: "button", class: "putus", onclick: () => putus("disetujui") }, "Setujui"), v.status !== "ditolak" && h("button", { type: "button", class: "garis", onclick: () => putus("ditolak") }, "Tolak")),
        revisi(v, catatan, info, keluarkan), v.pesan && h("p", { class: "redup" }, v.pesan),
        h("div", { class: "aksi pindah" }, h("button", { type: "button", class: "sunyi", disabled: i === 0, onclick: () => ke(i - 1) }, "Sebelumnya"), h("button", { type: "button", class: "sunyi", disabled: i === rows.length - 1, onclick: () => ke(i + 1) }, "Berikutnya")), info),
      h("dl", { class: "fakta" }, [["Akun", `@${v.akun}`], ["Bahan", asal(v)], ["Durasi", lama(v.durasi)], ["Dibuat", kapan(v.dibuat)]].filter(([, x]) => x).map(([k, x]) => h("div", {}, h("dt", {}, k), h("dd", {}, x)))),
      v.caption && h("section", { class: "caption" }, h("h3", {}, "Caption"), h("p", { class: "prosa" }, v.caption), h("button", { type: "button", class: "sunyi", onclick: async () => { try { await navigator.clipboard.writeText(v.caption); kabari("Caption disalin."); } catch { kabari("Browser tidak mengizinkan salin otomatis. Blok teksnya, lalu salin sendiri.", true); } } }, "Salin caption")),
      skor(v.tinjauan), h("a", { class: "unduh", href: `/api/studio/video/${v.id}?unduh=true`, download: "" }, "Unduh video"), h("p", { class: "pintasan redup kecil" }, "Di keyboard: ", h("kbd", {}, "S"), " setujui, ", h("kbd", {}, "T"), " tolak, ", h("kbd", {}, "↑"), " ", h("kbd", {}, "↓"), " pindah video."));
  }
  document.addEventListener("keydown", function tombol(e) {
    if (!wadah.isConnected && wadah.dataset.pernah) return document.removeEventListener("keydown", tombol);
    if (!wadah.isConnected || e.ctrlKey || e.metaKey || e.altKey || e.repeat || document.querySelector("dialog[open]") || e.target.closest?.("input, textarea, select, video")) return;
    const aksi = { s: () => wadah.putus("disetujui"), t: () => wadah.putus("ditolak"), arrowdown: () => ke(i + 1), arrowup: () => ke(i - 1) }[e.key.toLowerCase()];
    if (aksi) { e.preventDefault(); aksi(); }
  });
  queueMicrotask(() => requestAnimationFrame(() => { wadah.dataset.pernah = "1"; }));
  ke(i, false);
  return wadah;
}

/** Semua sekaligus, untuk memutuskan atau menghapus banyak video. */
function kisi(d) {
  const dipilih = new Set(), info = h("p", { class: "salah", role: "alert" }), bisa = d.rows.filter((v) => !["antre", "proses"].includes(v.status)), massal = h("div", { class: "aksi aksi-massal", hidden: true });
  const jalankan = async (path, data, teks) => { try { const r = await kirim(path, data); kabari(typeof teks === "function" ? teks(r) : teks); await tampilkan(); } catch (e) { gagal(e, info); } };
  const putuskan = (ids, keputusan) => jalankan("studio/hasil/keputusan", { ids, keputusan }, (r) => hasilPutusan(ids.length, keputusan, r));
  const semua = bisa.length > 1 && h("button", { type: "button", class: "sunyi", onclick: () => { const penuh = dipilih.size === bisa.length; daftar.querySelectorAll("input").forEach((c) => { if (c.checked === penuh) c.click(); }); } });
  const segarkan = () => {
    const ids = [...dipilih];
    massal.hidden = !ids.length;
    if (semua) semua.textContent = ids.length === bisa.length ? "Batal pilih semua" : "Pilih semua";
    const hapus = h("button", { type: "button", class: "sunyi", onclick: () => ganti(massal, h("p", {}, `Hapus ${angka(ids.length)} video beserta filenya? Ini tidak bisa dibatalkan.`),
      h("button", { type: "button", onclick: () => jalankan("studio/hasil/hapus", { ids }, `${angka(ids.length)} video dihapus.`) }, "Hapus video"), h("button", { type: "button", class: "garis", onclick: segarkan }, "Batal")) }, "Hapus");
    ganti(massal, h("p", {}, `${angka(ids.length)} dipilih`), h("button", { type: "button", class: "putus", onclick: () => putuskan(ids, "disetujui") }, "Setujui"), h("button", { type: "button", class: "garis", onclick: () => putuskan(ids, "ditolak") }, "Tolak"), hapus);
  };
  const daftar = h("div", { class: "klip-daftar" }, d.rows.map((v) => {
    const siap = v.durasi && bisa.includes(v), teks = copyDari(v.isi);
    return h("article", { class: "klip" }, siap ? video(v, { muted: true }) : h("div", { class: "menunggu" }, { antre: "Menunggu giliran", proses: "Sedang dirender" }[v.status] ?? "Tidak jadi"),
      bisa.includes(v) ? h("label", { class: "centang" }, h("input", { type: "checkbox", onchange: (e) => { e.target.checked ? dipilih.add(v.id) : dipilih.delete(v.id); segarkan(); } }), h("span", { class: "judul-klip" }, teks)) : h("p", { class: "judul-klip" }, teks),
      h("p", { class: "redup kecil nama" }, `@${v.akun}, ${asal(v)}`), h("p", { class: "redup kecil" }, kapan(v.dibuat, "Dibuat ")), v.pesan && h("p", { class: "salah" }, v.pesan));
  }));
  segarkan();
  return h("div", {}, semua, info, massal, daftar);
}

export async function halamanHasil() {
  const status = LABEL[bagian(1)] ? bagian(1) : "jadi", d = await api(`studio/hasil?${new URLSearchParams({ status, akun: st.akun })}`), bisaRuang = !["proses", "gagal"].includes(status);
  const sampaiSelesai = () => { if (document.querySelector(".klip input:checked, .ruang") || document.activeElement?.closest?.("select") || [...document.querySelectorAll("video")].some((v) => !v.paused)) tunda.id = setTimeout(sampaiSelesai, 5000); else if (rute() === "hasil") tampilkan(); };
  if (d.jumlah.proses) tunda.id = setTimeout(sampaiSelesai, 6000);
  const kepala = () => tab("Status video", "hasil", status, Object.entries(LABEL).map(([k, l]) => [k, l, d.jumlah[k]]));
  let tabKini = kepala();
  const isi = !d.rows.length ? keadaan(...KOSONG[status], ["jadi", "proses"].includes(status) && h("div", { class: "aksi" }, h("a", { class: "tombol", href: "#/animasi" }, "Buat animasi"), h("a", { class: "tombol garis", href: "#/buat" }, "Buat dari footage"))) : bisaRuang && !st.grid ? ruang(d, status) : kisi(d);
  isi.addEventListener("berubah", () => { const baru = kepala(); tabKini.replaceWith(baru); tabKini = baru; });
  return [h("h1", {}, "Periksa video"), h("div", { class: "alat-halaman" }, tabKini, h("div", { class: "aksi" },
    pilih("h-akun", "Akun", st.akun, [opsi("", "Semua akun"), d.akun.map((a) => opsi(a, `@${a}`))], (v) => { st.akun = v; gantiAlamat(`hasil/${status}`); tampilkan(); }),
    bisaRuang && d.rows.length > 0 && h("div", { class: "saklar", role: "group", "aria-label": "Cara menampilkan" }, [[false, "Satu per satu"], [true, "Semua"]].map(([k, l]) => h("button", { type: "button", "aria-pressed": String(st.grid === k), onclick: () => { st.grid = k; tampilkan(); } }, l))),
    status === "disetujui" && d.jumlah.disetujui > 0 && st.akun && h("a", { class: "tombol garis", href: `/api/studio/unduh?${new URLSearchParams({ akun: st.akun })}`, download: "" }, `Unduh semua @${st.akun}`))),
    status === "disetujui" && d.jumlah.disetujui > 0 && !st.akun && h("p", { class: "redup" }, "Pilih satu akun untuk mengunduh semuanya sekaligus."), isi];
}
