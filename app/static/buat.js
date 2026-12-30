import { angka, api, dasar, gagal, gambar, ganti, h, isian, kabari, kirim, namaFolder, opsi, pilih, rute, tunda } from "./inti.js";
import { pustaka } from "./pustaka.js";

/* Buat */

const KUNCI = "studio-draf-1";
const drafKosong = () => ({ mode: "satu", bahan: [], produk: "", akun: "", jumlah: 1, template: "1", posisi: "bawah", copy: [{ copy_1: "" }], gaya: ["putih"], asli: false, caption: "", minta: "", arahan: "" });
export let draf = (() => { try { return { ...drafKosong(), ...JSON.parse(localStorage.getItem(KUNCI)) }; } catch { return drafKosong(); } })();
export const simpanDraf = () => { try { localStorage.setItem(KUNCI, JSON.stringify(draf)); } catch { /* Penyimpanan browser penuh atau diblokir. Draf hanya tidak bertahan setelah halaman ditutup. */ } };
const FIELD = { 1: [["copy_1", "Copy"]], 2: [["copy_1", "Copy kiri"], ["copy_2", "Copy kanan"], ["produk_1", "Produk kiri"], ["produk_2", "Produk kanan"]], 3: [["copy_1", "Pembuka"], ["copy_2", "Lanjutan"], ["copy_3", "Penutup"]] };
// Campuran produk dengan copy bertahap memakai cerita: tiap kalimat terikat ke satu adegan di footage.
const bercerita = () => draf.mode === "campur" && draf.template === "3";
const ceritaKosong = () => ({ alur: [1, 2, 3].map(() => ({ adegan: "", teks: "" })) });
const terisi = (c) => bercerita() ? c.alur?.length >= 3 && c.alur.every((a) => a.adegan && a.teks.trim()) : FIELD[draf.template].every(([k]) => (c[k] ?? "").trim());
const akunDari = (teks) => [...new Set(teks.split(/[\s,]+/).map((a) => a.replace(/^@/, "").toLowerCase()).filter(Boolean))];
const isiCopy = (c) => bercerita() ? { copy_1: c.alur?.[0]?.teks.trim() ?? "", alur: (c.alur ?? []).map((a) => ({ adegan: a.adegan, teks: a.teks.trim() })) } : ({ ...Object.fromEntries(FIELD[draf.template].map(([k]) => [k, (c[k] ?? "").trim()])), ...(draf.template === "2" && { posisi_produk: draf.posisi }) });

/** Membuka lagi video footage yang sudah jadi, supaya copy atau gayanya bisa diubah. */
export function muatUlangDraf(v) {
  const campuran = v.footage.startsWith("produk:"), i = v.isi;
  if (campuran ? !dasar.awal.produk.some((p) => p.produk === v.footage.slice(7)) : !v.pustaka_id) return false;
  draf = { ...drafKosong(), mode: campuran ? "campur" : "satu", template: i.alur ? "3" : v.template, gaya: dasar.awal.gaya[i.gaya] ? [i.gaya] : ["putih"], posisi: i.posisi_produk ?? "bawah", caption: v.caption ?? "",
    copy: [i.alur ? { copy_1: i.copy_1, alur: i.alur.map((a) => ({ adegan: a.adegan ?? "", teks: a.teks })) } : Object.fromEntries(["copy_1", "copy_2", "copy_3", "produk_1", "produk_2"].filter((k) => i[k]).map((k) => [k, i[k]]))],
    ...(campuran ? { produk: v.footage.slice(7), akun: v.akun } : { bahan: [{ id: v.pustaka_id, nama: v.nama, folder: v.folder, akun: v.akun, akunTujuan: v.akun }] }) };
  simpanDraf();
  return true;
}

export function halamanBuat() {
  if (draf.mode === "campur" && !dasar.awal.produk.some((p) => p.produk === draf.produk)) draf.produk = dasar.awal.produk[0]?.produk ?? "";
  let gayaLihat = draf.gaya[0], aktif = 0, bagian = 1, cuplikan = [], adegan = 0, adeganAda = [], urutanLapis = 0, tundaLapis;
  const layar = h("div", { class: "layar" }), urutan = h("div", { class: "urutan", role: "group", "aria-label": "Adegan contoh" });
  const jumlah = h("p", { class: "jumlah" }), rumus = h("p", { class: "redup" }), pesan = h("div", { class: "masalah", role: "status" });
  const galatCopy = h("p", { class: "salah", role: "alert" });
  const buat = h("button", { type: "button", class: "utama", onclick: proses }, "Buat video");
  const wadahBahan = h("div", { class: "terpilih-wadah" }), wadahCopy = h("div", {}), wadahUsulan = h("div", {});

  const latar = () => (draf.mode === "campur" ? cuplikan[adegan] && `/api/studio/potongan/${cuplikan[adegan]}/gambar` : draf.bahan[0] && `/api/studio/footage/${draf.bahan[0].id}/gambar`);
  let urlLapis;
  function gambarLatar() {
    const src = latar(), lama = layar.querySelector(".lapis");
    ganti(layar, src ? gambar(src, draf.mode === "satu" ? draf.bahan[0].folder : "") : h("p", { class: "redup" }, draf.mode === "campur" ? "Pilih produk untuk melihat contohnya." : "Pilih footage untuk melihat contohnya."), lama);
  }
  function lapis() {
    clearTimeout(tundaLapis);
    tundaLapis = setTimeout(async () => {
      const ini = ++urutanLapis, c = draf.copy[aktif] ?? {};
      try {
        const teksCerita = c.alur?.[adegan]?.teks.trim();
        const blob = await kirim("studio/lapisan", bercerita() ? { template: "1", isi: { copy_1: teksCerita || "Teks adegan ini", gaya: gayaLihat, letak: adeganAda.find((x) => x.kode === c.alur?.[adegan]?.adegan)?.letak ?? "atas" } } : { template: draf.template, isi: { ...isiCopy(c), gaya: gayaLihat }, bagian });
        if (ini !== urutanLapis) return;
        if (urlLapis) URL.revokeObjectURL(urlLapis);
        urlLapis = URL.createObjectURL(blob);
        layar.querySelector(".lapis")?.remove();
        layar.append(h("img", { class: "lapis", src: urlLapis, alt: bercerita() ? `Contoh teks: ${teksCerita || "belum diisi"}` : `Contoh copy: ${c[`copy_${draf.template === "3" ? bagian : 1}`] || "belum diisi"}` }));
        galatCopy.textContent = "";
      } catch (e) {
        if (ini === urutanLapis) gagal(e, galatCopy);
      }
    }, 300);
  }
  async function muatCuplikan() {
    if (draf.mode !== "campur" || !draf.produk) { cuplikan = []; ganti(urutan); return gambarLatar(); }
    if (bercerita()) {
      try { adeganAda = await api(`studio/produk/${draf.produk}/adegan`); } catch (e) { return gagal(e, galatCopy); }
      isiCopyDaftar();
      return stripCerita();
    }
    try { cuplikan = await api(`studio/produk/${draf.produk}/cuplikan`); } catch (e) { return gagal(e, galatCopy); }
    adegan = 0;
    const nama = ["Pembuka", "Isi 1", "Isi 2", "Isi 3", "Penutup"];
    ganti(urutan, cuplikan.map((_, i) => h("button", { type: "button", title: nama[i], "aria-label": nama[i], "aria-pressed": String(i === adegan), onclick: (e) => {
      adegan = i;
      urutan.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === e.currentTarget)));
      gambarLatar();
      if (draf.template === "3") { bagian = i === 0 ? 1 : i === cuplikan.length - 1 ? 3 : 2; lapis(); }
    } })));
    gambarLatar();
  }

  // Pratinjau cerita: satu garis per adegan, gambarnya dari klip yang memang dipakai adegan itu.
  function stripCerita() {
    const alur = draf.copy[aktif]?.alur ?? [];
    adegan = Math.min(adegan, Math.max(0, alur.length - 1));
    cuplikan = alur.map((a) => adeganAda.find((x) => x.kode === a.adegan)?.contoh);
    ganti(urutan, alur.map((a, i) => h("button", { type: "button", "aria-label": `Adegan ${i + 1}`, "aria-pressed": String(i === adegan), onclick: () => { adegan = i; stripCerita(); lapis(); } })));
    gambarLatar();
  }

  function hitung() {
    simpanDraf();
    const n = draf.copy.filter(terisi).length, a = akunDari(draf.akun).length;
    const total = draf.mode === "campur" ? n * a * draf.jumlah : n * draf.bahan.length;
    jumlah.textContent = total ? `${angka(total)} video` : "Belum ada video";
    rumus.textContent = draf.mode === "campur" ? `${n} copy, ${draf.jumlah} susunan per copy, ${a} akun` : `${n} copy, ${draf.bahan.length} footage`;
    buat.textContent = total ? `Buat ${angka(total)} video` : "Buat video";
    const kurang = draf.mode === "campur" ? (!draf.produk && "Pilih produk.") || (!a && "Isi minimal satu akun.") : (!draf.bahan.length && "Pilih footage.") || (draf.bahan.some((b) => !b.akunTujuan?.trim()) && "Isi akun untuk tiap footage.");
    buat.disabled = !total || Boolean(kurang);
    if (!pesan.dataset.tahan) ganti(pesan, (kurang || (!n && "Isi minimal satu copy.")) && h("p", { class: "redup" }, kurang || "Isi minimal satu copy."));
  }
  const berubah = () => { delete pesan.dataset.tahan; hitung(); };

  const pesanan = () => ({
    mode: draf.mode, template: draf.template, copy: draf.copy.filter(terisi).map(isiCopy), warna: draf.asli ? "asli" : "olah", gaya: draf.gaya, caption: draf.caption, jumlah: draf.jumlah,
    ...(draf.mode === "campur" ? { produk: draf.produk, akun: akunDari(draf.akun) } : { bahan: draf.bahan.map((b) => ({ footage: b.id, akun: b.akunTujuan.trim() })) }),
    copy_id: draf.copy.filter(terisi).map((c) => c.id).filter(Boolean),
  });
  async function proses() {
    buat.disabled = true;
    pesan.dataset.tahan = "1";
    ganti(pesan, h("p", { class: "redup" }, "Memeriksa copy dan bahan..."));
    try {
      const cek = await kirim("studio/periksa", pesanan());
      if (cek.masalah.length && !buat.dataset.lanjut) {
        ganti(pesan, cek.masalah.map((m) => h("p", { class: "salah" }, m)), cek.siap > 0 && h("p", {}, `${angka(cek.siap)} video lainnya bisa dibuat. Tekan sekali lagi untuk melanjutkan.`));
        if (cek.siap) { buat.dataset.lanjut = "1"; buat.textContent = `Buat ${angka(cek.siap)} video`; buat.disabled = false; }
        return;
      }
      if (!cek.siap) return void ganti(pesan, h("p", { class: "salah" }, "Semua video ini sudah pernah dibuat. Ubah copy atau footage-nya."));
      const r = await kirim("studio/buat", pesanan());
      delete buat.dataset.lanjut;
      draf = { ...drafKosong(), mode: draf.mode, produk: draf.produk, template: draf.template, akun: draf.akun, posisi: draf.posisi, gaya: draf.gaya };
      simpanDraf();
      kabari(`${angka(r.antre)} video masuk antrean. Tiap video butuh sekitar 10 sampai 20 detik.`);
      location.hash = "#/hasil/proses";
    } catch (e) {
      const p = h("p", { class: "salah" });
      ganti(pesan, p);
      gagal(e, p);
      buat.disabled = false;
    }
  }

  function isiBahan() {
    if (draf.mode === "satu") {
      const pilihFootage = h("button", { type: "button", class: draf.bahan.length ? "garis" : null, onclick: async () => {
        const r = await pustaka({ judul: "Pilih footage", tombol: "Pakai", terpilih: draf.bahan, akunTerkunci: true });
        if (!r) return;
        const lama = new Map(draf.bahan.map((b) => [b.id, b]));
        draf.bahan = r.map((f) => lama.get(f.id) ?? { id: f.id, nama: f.nama, folder: f.folder, akun: f.akun, akunTujuan: f.akun ?? "" });
        isiBahan(); gambarLatar(); berubah();
      } }, draf.bahan.length ? "Ubah pilihan footage" : "Pilih footage");
      ganti(wadahBahan, draf.bahan.length > 0 && h("ul", { class: "terpilih" }, draf.bahan.map((b, i) => h("li", {}, gambar(`/api/studio/footage/${b.id}/gambar`, b.folder),
        h("p", { class: "nama" }, b.nama, h("span", { class: "redup kecil", style: { display: "block" } }, namaFolder(b.folder))),
        isian(`akun-${i}`, "Akun tujuan", h("input", { value: b.akunTujuan ?? "", list: "akun-ada", placeholder: "nama akun TikTok", autocomplete: "off", disabled: Boolean(b.akun), title: b.akun ? "Footage ini sudah dipakai akun itu" : null,
          oninput: (e) => { b.akunTujuan = e.target.value; berubah(); } })),
        h("button", { type: "button", class: "sunyi", "aria-label": `Lepas ${b.nama}`, onclick: () => { draf.bahan.splice(i, 1); isiBahan(); gambarLatar(); berubah(); } }, "Lepas")))),
        h("div", { class: "aksi" }, pilihFootage), draf.bahan.length > 0 && [h("p", { class: "redup" }, "Satu footage hanya untuk satu akun."),
          h("label", { class: "centang" }, h("input", { type: "checkbox", checked: draf.asli, onchange: (e) => { draf.asli = e.target.checked; berubah(); } }), "Footage ini sudah hasil editan, jangan ubah warnanya")]);
    } else if (!dasar.awal.produk.length) {
      ganti(wadahBahan, h("p", {}, "Belum ada produk yang siap dicampur. ", h("a", { href: "#/bahan" }, "Siapkan bahan produk")));
    } else {
      ganti(wadahBahan, h("div", { class: "baris" },
        pilih("produk", "Produk", draf.produk, dasar.awal.produk.map((p) => opsi(p.produk, `${p.produk}, ${angka(p.pembuka + p.isi + p.penutup)} potongan`)), (v) => { draf.produk = v; muatCuplikan(); berubah(); }),
        isian("jumlah", "Susunan footage per copy", h("input", { type: "number", min: "1", max: "60", value: String(draf.jumlah), oninput: (e) => { draf.jumlah = Math.min(60, Math.max(1, +e.target.value || 1)); berubah(); } }))),
        isian("akun-banyak", "Akun tujuan, pisahkan dengan koma", h("input", { value: draf.akun, placeholder: "akun_satu, akun_dua", autocomplete: "off", oninput: (e) => { draf.akun = e.target.value; berubah(); } })),
        h("p", { class: "redup" }, "Tiap video memakai pembuka, tiga isi, dan penutup yang berbeda. Produk lain? ", h("a", { href: "#/bahan" }, "Siapkan bahannya dulu")));
    }
  }

  function daftarCerita() {
    draf.copy = draf.copy.map((c) => (c.alur?.length ? c : ceritaKosong()));
    if (!adeganAda.length) return ganti(wadahCopy, h("p", {}, `Klip ${draf.produk || "produk ini"} belum diberi kode adegan. Pakai template lain dulu.`), galatCopy);
    const kartu = (c, i) => h("li", { class: i === aktif ? "aktif" : null }, h("div", { class: "cerita" }, h("h3", {}, `Cerita ${i + 1}`),
      c.alur.map((a, j) => {
        const pilihan = adeganAda.find((x) => x.kode === a.adegan), lihat = () => { if (aktif !== i) daftar.querySelectorAll(":scope > li").forEach((x, n) => x.classList.toggle("aktif", n === i)); aktif = i; adegan = j; stripCerita(); lapis(); };
        return h("div", { class: "baris-cerita" }, pilihan ? h("img", { src: `/api/studio/potongan/${pilihan.contoh}/gambar`, alt: "", loading: "lazy", width: "48", height: "64" }) : h("span", { class: "kosong-gambar" }),
          pilih(`g-${i}-${j}`, `Gambar ${j + 1}`, a.adegan, [opsi("", "Pilih gambarnya"), adeganAda.map((x) => opsi(x.kode, `${x.keterangan} (${angka(x.jumlah)} klip)`))], (v) => { a.adegan = v; delete c.id; aktif = i; adegan = j; daftarCerita(); stripCerita(); lapis(); berubah(); document.getElementById(`g-${i}-${j}`)?.focus(); }),
          isian(`t-${i}-${j}`, "Teks saat gambar itu tampil", h("input", { value: a.teks, maxlength: "110", autocomplete: "off", onfocus: lihat, oninput: (e) => { a.teks = e.target.value; delete c.id; lapis(); berubah(); } })),
          h("button", { type: "button", class: "sunyi", disabled: c.alur.length <= 3, "aria-label": `Hapus adegan ${j + 1} dari cerita ${i + 1}`, onclick: () => { c.alur.splice(j, 1); delete c.id; adegan = 0; daftarCerita(); stripCerita(); lapis(); berubah(); } }, "Hapus"));
      }),
      h("div", { class: "aksi" }, c.alur.length < 6 && h("button", { type: "button", class: "sunyi", onclick: () => { c.alur.push({ adegan: "", teks: "" }); delete c.id; aktif = i; daftarCerita(); stripCerita(); berubah(); document.getElementById(`g-${i}-${c.alur.length - 1}`).focus(); } }, "Tambah adegan"),
        draf.copy.length > 1 && h("button", { type: "button", class: "sunyi", onclick: () => { draf.copy.splice(i, 1); aktif = adegan = 0; daftarCerita(); stripCerita(); lapis(); berubah(); } }, "Hapus cerita"))));
    const daftar = h("ol", { class: "copy-daftar daftar-cerita" }, draf.copy.map(kartu));
    ganti(wadahCopy, h("p", { class: "redup" }, "Tiap kalimat harus soal gambar di sebelahnya. Variasi video dibuat dengan menukar klip yang gambarnya sejenis."), daftar, galatCopy,
      h("div", { class: "aksi", style: { marginTop: ".75rem" } }, h("button", { type: "button", class: "garis", onclick: () => { draf.copy.push(ceritaKosong()); aktif = draf.copy.length - 1; adegan = 0; daftarCerita(); stripCerita(); document.getElementById(`g-${aktif}-0`).focus(); berubah(); } }, "Tambah cerita")));
  }

  function isiCopyDaftar() {
    if (bercerita()) return daftarCerita();
    const daftar = h("ol", { class: "copy-daftar" }, draf.copy.map((c, i) => {
      const li = h("li", { class: i === aktif ? "aktif" : null }, h("div", { class: { 2: "dua", 3: "tiga" }[draf.template] }, FIELD[draf.template].map(([k, label]) =>
        isian(`c-${i}-${k}`, `${label}${k.startsWith("copy") && draf.copy.length > 1 ? ` ${i + 1}` : ""}`, h("textarea", { rows: k.startsWith("copy") ? "2" : "1", maxlength: "600", value: c[k] ?? "",
          placeholder: k.startsWith("produk") ? "nama produk; produk lain, atau link foto Drive" : null,
          onfocus: () => { const b = k.startsWith("copy") ? +k.at(-1) : 1; if (aktif !== i || (draf.template === "3" && b !== bagian)) { aktif = i; bagian = b; daftar.querySelectorAll("li").forEach((x, j) => x.classList.toggle("aktif", j === i)); lapis(); } },
          oninput: (e) => { c[k] = e.target.value; delete c.id; aktif = i; lapis(); berubah(); } })))),
        h("button", { type: "button", class: "sunyi", "aria-label": `Hapus copy ${i + 1}`, disabled: draf.copy.length === 1 && !terisi(c), onclick: () => { draf.copy.splice(i, 1); if (!draf.copy.length) draf.copy.push({}); aktif = 0; isiCopyDaftar(); lapis(); berubah(); } }, "Hapus"));
      return li;
    }));
    const tempel = h("textarea", { rows: "5", placeholder: { 1: "Satu copy per baris", 2: "Copy kiri | Copy kanan | Produk kiri | Produk kanan", 3: "Pembuka | Lanjutan | Penutup" }[draf.template] });
    ganti(wadahCopy, daftar, galatCopy, h("div", { class: "aksi", style: { marginTop: ".75rem" } }, h("button", { type: "button", class: "garis", onclick: () => { draf.copy.push({}); aktif = draf.copy.length - 1; isiCopyDaftar(); document.getElementById(`c-${aktif}-copy_1`).focus(); berubah(); } }, "Tambah copy")),
      h("details", {}, h("summary", {}, "Tempel banyak copy sekaligus"), h("div", { class: "formulir" }, isian("tempel", draf.template === "1" ? "Satu baris jadi satu copy" : "Satu baris jadi satu copy, bagiannya dipisah tanda |", tempel),
        h("button", { type: "button", class: "garis", onclick: () => {
          const baru = tempel.value.split("\n").map((b) => b.trim()).filter(Boolean).map((b) => { const p = draf.template === "1" ? [b] : b.split("|").map((x) => x.trim()); return Object.fromEntries(FIELD[draf.template].map(([k], i) => [k, p[i] ?? ""])); });
          if (!baru.length) return tempel.focus();
          draf.copy = [...draf.copy.filter(terisi), ...baru].slice(0, 60);
          aktif = 0; isiCopyDaftar(); lapis(); berubah();
        } }, "Masukkan ke daftar"))));
  }

  /* Usulan dari Agent Copy */
  const produkCopy = () => draf.minta || (draf.mode === "campur" ? draf.produk : "");
  let sudahAntre = 0;
  async function muatUsulan() {
    const produk = produkCopy(), info = h("p", { class: "salah", role: "alert" });
    const kode = h("input", { value: produk, list: "kode-produk", placeholder: "misalnya LSP", autocomplete: "off", onchange: (e) => { draf.minta = e.target.value.trim(); simpanDraf(); muatUsulan(); } });
    const arahan = h("input", { value: draf.arahan, placeholder: "boleh dikosongkan, misalnya: buat yang relate ke ibu muda", oninput: (e) => { draf.arahan = e.target.value; simpanDraf(); } });
    let data = { copy: [], antre: [], macet: 0 };
    if (produk) try { data = await api(`studio/copy?${new URLSearchParams({ produk, template: draf.template })}`); } catch (e) { return gagal(e, info); }
    if (!wadahUsulan.isConnected && sudahAntre) return;
    const menunggu = data.antre.length > 0;
    const minta = h("button", { type: "button", class: "garis", disabled: menunggu, onclick: async () => {
      if (!kode.value.trim()) { info.textContent = "Isi produknya dulu."; return kode.focus(); }
      draf.minta = kode.value.trim();
      minta.disabled = true;
      try { await kirim("studio/copy", { produk: draf.minta, template: draf.template, jumlah: 12, arahan: draf.arahan }); sudahAntre = 1; muatUsulan(); } catch (e) { minta.disabled = false; gagal(e, info); }
    } }, menunggu ? "Sedang ditulis..." : "Minta 12 copy");
    const sudah = new Set(draf.copy.map((c) => c.id).filter(Boolean));
    ganti(wadahUsulan, h("div", { class: "usulan" }, h("h3", {}, "Minta agent menulis copy"), h("div", { class: "baris" }, isian("u-produk", "Produk", kode), isian("u-arahan", "Arahan", arahan), minta), info,
      menunggu && h("p", { class: "redup", role: "status" }, "Agent sedang menulis. Biasanya 1 sampai 3 menit, dan kamu bisa lanjut mengerjakan yang lain."),
      data.macet > 0 && !menunggu && h("p", { class: "salah" }, "Permintaan terakhir gagal setelah tiga kali coba. Coba lagi, atau cek model di 9router."),
      data.copy.length > 0 && h("ul", {}, data.copy.map((c) => {
        const cek = h("input", { type: "checkbox", id: `u-${c.id}`, checked: sudah.has(c.id), onchange: (e) => {
          if (e.target.checked) { draf.copy = [...draf.copy.filter(terisi), { ...c.isi, id: c.id }]; aktif = draf.copy.length - 1; } else { draf.copy = draf.copy.filter((x) => x.id !== c.id); if (!draf.copy.length) draf.copy.push({}); aktif = 0; }
          isiCopyDaftar(); if (bercerita()) { adegan = 0; stripCerita(); } lapis(); berubah();
        } });
        const teks = (c.isi.alur?.map((a) => a.teks) ?? [c.isi.copy_1, c.isi.copy_2, c.isi.copy_3]).filter(Boolean).join("  /  "), bagianProduk = [c.isi.produk_1, c.isi.produk_2].filter(Boolean).join("  /  ");
        const li = h("li", {}, cek, h("label", { for: cek.id }, teks, h("span", { class: "redup kecil", style: { display: "block" } }, [bagianProduk, c.sudut, c.status === "dipakai" && "Sudah pernah dipakai"].filter(Boolean).join(". "))),
          h("button", { type: "button", class: "sunyi", "aria-label": `Buang copy: ${teks}`, onclick: () => {
            const alasan = h("input", { placeholder: "misalnya: bahasanya kaku", autocomplete: "off" }), buang = async () => { try { await kirim(`studio/copy/${c.id}`, { status: "dibuang", alasan: alasan.value }, "PATCH"); li.remove(); } catch (e) { gagal(e, info); } };
            ganti(li, h("form", { class: "baris", style: { gridColumn: "1 / -1" }, onsubmit: (e) => { e.preventDefault(); buang(); } }, isian(`b-${c.id}`, `Kenapa "${teks}" dibuang? Agent belajar dari sini`, alasan), h("button", {}, "Buang")));
            alasan.focus();
          } }, "Buang"));
        return li;
      }))));
    clearTimeout(tunda.id);
    if (menunggu) tunda.id = setTimeout(() => { if (rute() === "buat" && !["u-produk", "u-arahan"].includes(document.activeElement?.id)) muatUsulan(); else tunda.id = setTimeout(muatUsulan, 4000); }, 5000);
  }

  const mode = (nilai, judul, teks) => h("label", { class: "pilihan" }, h("input", { type: "radio", name: "mode", value: nilai, checked: draf.mode === nilai, onchange: () => { draf.mode = nilai; if (nilai === "campur" && !draf.produk) draf.produk = dasar.awal.produk[0]?.produk ?? ""; aktif = 0; isiBahan(); if (!bercerita()) isiCopyDaftar(); muatCuplikan(); lapis(); berubah(); muatUsulan(); } }), h("span", {}, h("strong", {}, judul), h("span", { class: "redup" }, teks)));
  const kotak = (l, t, w) => h("i", { style: { left: `${l}%`, top: `${t}%`, width: `${w}%` } });
  const posisi = pilih("posisi", "Letak produk", draf.posisi, [opsi("bawah", "Bawah, tidak menutup wajah"), opsi("tengah", "Tengah, seperti sketsa")], (v) => { draf.posisi = v; lapis(); berubah(); });
  posisi.hidden = draf.template !== "2";
  const template = (nilai, judul, teks, ...i) => h("label", { class: "pilihan" }, h("input", { type: "radio", name: "template", value: nilai, checked: draf.template === nilai, onchange: () => { draf.template = nilai; posisi.hidden = nilai !== "2"; aktif = adegan = 0; bagian = 1; if (!bercerita()) isiCopyDaftar(); muatCuplikan(); lapis(); berubah(); muatUsulan(); } }), h("span", {}, h("strong", {}, judul), h("span", { class: "redup" }, teks)), h("span", { class: "sketsa", "aria-hidden": "true" }, i));

  const gaya = h("fieldset", { class: "gaya-grup" }, h("legend", {}, "Gaya tulisan"), Object.entries(dasar.awal.gaya).map(([k, nama]) => h("label", { class: "gaya", "data-gaya": k },
    h("input", { type: "checkbox", checked: draf.gaya.includes(k), onchange: (e) => {
      if (!e.target.checked && draf.gaya.length === 1) { e.target.checked = true; return; }
      draf.gaya = e.target.checked ? [...draf.gaya, k] : draf.gaya.filter((x) => x !== k);
      gayaLihat = e.target.checked ? k : draf.gaya[0];
      ketGaya(); lapis(); berubah();
    } }), h("span", { class: "contoh-gaya", "aria-hidden": "true" }, h("b", {}, "Copy")), h("span", {}, nama))));
  const infoGaya = h("p", { class: "redup" });
  const ketGaya = () => { infoGaya.textContent = draf.gaya.length > 1 ? `${draf.gaya.length} gaya digilir antar video. Pratinjau menampilkan: ${dasar.awal.gaya[gayaLihat].toLowerCase()}.` : "Pilih lebih dari satu kalau mau digilir antar video."; };
  ketGaya();

  isiBahan(); isiCopyDaftar(); hitung(); lapis(); muatCuplikan(); muatUsulan();
  return [h("h1", {}, "Video dari footage"), h("datalist", { id: "akun-ada" }, dasar.awal.akun.map((a) => h("option", { value: a }))), h("datalist", { id: "kode-produk" }, dasar.awal.kode.map((k) => h("option", { value: k.kode }, k.nama))),
    h("div", { class: "meja" }, h("div", {},
      h("section", { class: "langkah" }, h("h2", {}, h("span", { class: "nomor", "aria-hidden": "true" }, "1"), "Bahan"), h("fieldset", { class: "pilihan-grup" }, mode("satu", "Satu footage", "Satu footage jadi banyak video, copy-nya yang berganti."), mode("campur", "Campuran produk", "Banyak potongan footage disusun ulang jadi video berbeda.")), wadahBahan),
      h("section", { class: "langkah" }, h("h2", {}, h("span", { class: "nomor", "aria-hidden": "true" }, "2"), "Template"), h("fieldset", { class: "pilihan-grup" }, template("1", "Satu copy", "Satu kalimat di bagian atas.", kotak(18, 21, 64)), template("2", "Perbandingan", "Kiri dan kanan, dengan produk di bawahnya.", kotak(8, 21, 38), kotak(54, 21, 38), kotak(8, 48, 38), kotak(54, 48, 38)), template("3", "Copy per adegan", "Teksnya berganti dan selalu membahas gambar yang sedang tampil.", kotak(18, 21, 64), kotak(18, 42, 64), kotak(18, 63, 64))), posisi, gaya, infoGaya),
      h("section", { class: "langkah" }, h("h2", {}, h("span", { class: "nomor", "aria-hidden": "true" }, "3"), "Copy"), wadahCopy, wadahUsulan),
      h("section", { class: "langkah" }, h("h2", {}, h("span", { class: "nomor", "aria-hidden": "true" }, "4"), "Caption"), isian("caption", "Caption TikTok, boleh dikosongkan", h("textarea", { rows: "3", maxlength: "1500", value: draf.caption, oninput: (e) => { draf.caption = e.target.value; berubah(); } })))),
      h("aside", { class: "pratinjau", "aria-label": "Pratinjau dan pembuatan video" }, layar, urutan, h("div", { class: "pesanan" }, h("div", {}, jumlah, rumus), buat, pesan), h("p", { class: "redup kecil" }, "Video dibuat tanpa suara. Sound dipilih di TikTok saat upload.")))];
}
