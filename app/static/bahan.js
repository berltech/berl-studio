import { angka, api, dasar, gagal, h, isian, kirim, opsi, pilih, tampilkan, tunda } from "./inti.js";
import { draf, simpanDraf } from "./buat.js";
import { pustaka, pustakaState } from "./pustaka.js";

/* Bahan */

const bahanState = { produk: "", lihat: "" };
function barisBahan(k, STATUS) {
  const catat = h("p", { class: "salah", role: "alert" }), belum = ["antre", "tunda", "lihat", "manual", "gagal"].includes(k.status);
  const peran = pilih(`peran-${k.id}`, "Dipakai sebagai", k.status === "buang" ? "buang" : belum ? "" : k.peran, [belum && opsi("", "Belum dipilih"), opsi("pembuka", "Pembuka"), opsi("isi", "Isi"), opsi("penutup", "Penutup"), opsi("buang", "Tidak dipakai")].filter(Boolean), async (v) => {
    if (!v) return;
    try { await kirim(`studio/bahan/${k.id}`, { peran: v }, "PATCH"); await tampilkan(); } catch (e) { gagal(e, catat); }
  });
  peran.querySelector("select").disabled = ["antre", "tunda", "potong"].includes(k.status);
  return h("li", {}, ["antre", "tunda"].includes(k.status) ? h("p", { class: "redup" }, "Gambar muncul setelah footage diunduh.") : h("img", { src: `/api/studio/bahan/${k.id}/lembar`, alt: `Awal, tengah, dan akhir ${k.nama}`, loading: "lazy", width: "540", height: "300" }),
    h("div", {}, h("p", { class: "nama" }, k.nama), h("p", { class: "redup kecil" }, [k.produk, k.barang, k.gambar].filter(Boolean).join(", ")),
      h("p", { class: k.status === "gagal" ? "salah" : null }, `${STATUS[k.status]}${k.status === "jadi" ? `, ${angka(k.potongan)} potongan` : k.pesan ? `. ${k.pesan}` : ""}`), catat), peran);
}
const kurangApa = (p) => [p.pembuka < 1 && "pembuka", p.isi < 3 && `${3 - p.isi} footage isi lagi`, p.penutup < 1 && "penutup"].filter(Boolean);
export async function halamanBahan() {
  const d = await api(`studio/bahan?${new URLSearchParams({ produk: bahanState.lihat })}`), info = h("p", { class: "salah", role: "alert" });
  const kode = h("input", { value: bahanState.produk, list: "kode-produk", placeholder: "misalnya BSP", autocomplete: "off", oninput: (e) => { bahanState.produk = e.target.value; } });
  const asli = h("input", { type: "checkbox" });
  const mulai = h("button", { type: "button", onclick: async () => {
    const produk = kode.value.trim().toUpperCase();
    if (!/^[A-Z0-9]{2,8}$/.test(produk)) { info.textContent = "Isi kode produk, 2 sampai 8 huruf atau angka."; return kode.focus(); }
    const cocok = dasar.awal.folder.find((f) => f.folder.split("/").at(-1).toUpperCase() === produk);
    if (cocok) pustakaState.folder = cocok.folder;
    const r = await pustaka({ judul: `Pilih footage untuk ${produk}`, tombol: "Siapkan" });
    if (!r) return;
    try { await kirim("studio/bahan", { produk, footage: r.map((f) => f.id), warna: asli.checked ? "asli" : "olah" }); bahanState.lihat = produk; bahanState.produk = ""; await tampilkan(); } catch (e) { gagal(e, info); }
  } }, "Pilih footage");
  const link = h("input", { type: "url", required: true, placeholder: "https://drive.google.com/drive/folders/..." }), infoSinkron = h("p", { class: "salah", role: "alert" }), s = dasar.awal.sinkron;
  const sinkron = h("form", { class: "formulir", onsubmit: async (e) => { e.preventDefault(); try { await kirim("studio/sinkron", { link: link.value }); await tampilkan(); } catch (x) { gagal(x, infoSinkron); } } },
    h("h2", {}, "Tambah folder Google Drive"), h("p", { class: "redup" }, "Hanya daftar filenya yang dibaca. Folder harus bisa dibuka siapa saja yang punya link."), isian("s-link", "Link folder", link), h("button", { class: "garis", disabled: ["antre", "proses"].includes(s?.status) }, "Baca folder"), infoSinkron,
    s && h("p", { class: s.status === "gagal" ? "salah" : "redup", role: "status" }, { antre: "Folder menunggu dibaca...", proses: "Sedang membaca folder...", jadi: s.pesan, gagal: s.pesan }[s.status]));
  const STATUS = { antre: "Menunggu diunduh", tunda: "Ditunda", lihat: "Sedang dilihat Agent Kurator", manual: "Pilih perannya", potong: "Sedang dipotong dan diwarnai", jadi: "Siap dipakai", buang: "Tidak dipakai", gagal: "Gagal" };
  const daftar = d.rows.map((k) => barisBahan(k, STATUS));
  const jalan = d.produk.some((p) => p.jalan) || ["antre", "proses"].includes(s?.status);
  if (jalan) tunda.id = setTimeout(function ulang() { if (document.querySelector("dialog") || document.activeElement?.matches?.("input, select")) tunda.id = setTimeout(ulang, 5000); else tampilkan(); }, 8000);
  return [h("h1", {}, "Bahan footage"), h("p", { class: "redup", style: { marginTop: ".25rem", maxWidth: "44rem" } }, "Produk harus punya pembuka, minimal tiga footage isi, dan penutup sebelum bisa dicampur."),
    h("datalist", { id: "kode-produk" }, dasar.awal.kode.map((k) => h("option", { value: k.kode }, k.nama))),
    h("ul", { class: "siap-daftar" }, d.produk.map((p) => { const kurang = kurangApa(p); return h("li", {}, h("strong", {}, p.produk), h("p", {}, kurang.length ? `Belum siap, kurang ${kurang.join(", ")}.` : `Siap dicampur: ${angka(p.pembuka)} pembuka, ${angka(p.isi)} footage isi, ${angka(p.penutup)} penutup.`,
      (p.jalan > 0 || p.manual > 0 || p.tunda > 0) && h("span", { class: "redup", style: { display: "block" } }, [p.jalan && `${angka(p.jalan)} sedang diproses`, p.manual && `${angka(p.manual)} perlu kamu pilih`, p.tunda && `${angka(p.tunda)} menunggu batas unduhan Google`].filter(Boolean).join(", "))),
      !kurang.length ? h("button", { type: "button", class: "garis", onclick: () => { draf.mode = "campur"; draf.produk = p.produk; simpanDraf(); location.hash = "#/buat"; } }, "Buat video") : h("span", {})); })),
    h("section", { class: "blok dua-kolom" }, h("div", { class: "formulir" }, h("h2", {}, "Siapkan produk"), h("p", { class: "redup" }, "Agent Kurator melihat tiap footage, memilih bagian terbaik, lalu memotong dan mengolah warnanya. Pilih 15 sampai 40 footage."), isian("b-produk", "Kode produk", kode),
      h("label", { class: "centang" }, asli, "Footage sudah hasil editan, jangan ubah warnanya"), mulai, info), sinkron),
    d.rows.length > 0 && h("section", { class: "blok" }, h("h2", {}, "Footage yang disiapkan"), h("div", { class: "saringan", style: { margin: "0" } }, pilih("b-lihat", "Produk", bahanState.lihat, [opsi("", "Semua produk"), d.produk.map((p) => opsi(p.produk, p.produk))], (v) => { bahanState.lihat = v; tampilkan(); })), h("ul", { class: "bahan-daftar" }, daftar))];
}
