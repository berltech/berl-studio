const isi = document.getElementById("isi"), menu = document.getElementById("menu");
const tombolKeluar = document.getElementById("keluar"), tombolTema = document.getElementById("tema");
const HALAMAN = { buat: ["Buat", halamanBuat], hasil: ["Hasil", halamanHasil], bahan: ["Bahan", halamanBahan], naskah: ["Naskah", halamanNaskah] };
let awal, giliran = 0, jadwal;

class Berakhir extends Error {}

function h(tag, attrs, ...anak) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs ?? {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "style") Object.assign(el.style, v);
    else if (k === "value" || (k in el && typeof v !== "string")) el[k] = v; // Isi textarea hanya bisa diatur lewat properti.
    else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...anak.flat(4).filter((c) => c != null && c !== false));
  return el;
}
const angka = (n) => new Intl.NumberFormat("id-ID").format(n);
const ganti = (el, ...anak) => el.replaceChildren(...anak.flat(4).filter((c) => c != null && c !== false));

async function api(path, opsi) {
  let res;
  try {
    res = await fetch(`/api/${path}`, opsi);
  } catch {
    throw new Error("Tidak bisa terhubung ke server. Cek koneksi Tailscale, lalu coba lagi.");
  }
  if (res.status === 401 && path !== "login") throw new Berakhir();
  if (res.ok && res.headers.get("content-type")?.startsWith("image/")) return res.blob();
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : "Permintaan tidak bisa diproses. Cek lagi isiannya.");
  return body;
}
const kirim = (path, data, method = "POST") => api(path, { method, headers: { "content-type": "application/json" }, body: JSON.stringify(data) });
const gagal = (e, tempat) => { if (e instanceof Berakhir) masuk(); else if (tempat) tempat.textContent = e.message; };

const isian = (id, label, el) => { el.id = id; return h("div", { class: "isian" }, h("label", { for: id }, label), el); };
const opsi = (nilai, label) => h("option", { value: String(nilai) }, label);
function pilih(id, label, nilai, daftar, onchange) {
  const el = h("select", { onchange: (e) => onchange?.(e.target.value) }, daftar);
  el.value = nilai;
  return isian(id, label, el);
}
const keadaan = (judul, teks, ...aksi) => h("div", { class: "keadaan" }, h("h2", {}, judul), h("p", {}, teks), aksi);
const gambar = (src, folder = "") => {
  const el = h("img", { src, alt: "", loading: "lazy", width: "120", height: "160" });
  // Gambar footage yang baru diunggah dibuat di server beberapa detik kemudian, jadi dicoba lagi sebentar.
  let coba = 0;
  const kosong = h("span", { class: "kosong-gambar" });
  el.addEventListener("error", () => {
    el.replaceWith(kosong);
    if (folder.startsWith("Unggahan") && coba++ < 5) setTimeout(() => { if (kosong.isConnected) { kosong.replaceWith(el); el.src = `${src}?${coba}`; } }, 3000);
  });
  return el;
};
const namaFolder = (f) => f.replace(/^ASET /, "");

const rute = () => (HALAMAN[location.hash.slice(2)] ? location.hash.slice(2) : "buat");

async function tampilkan() {
  const ini = ++giliran, halaman = rute();
  clearTimeout(jadwal);
  document.title = `${HALAMAN[halaman][0]}, Studio Konten`;
  menu.replaceChildren(...Object.entries(HALAMAN).map(([k, [label]]) => h("a", { href: `#/${k}`, "aria-current": k === halaman ? "page" : null }, label)));
  document.getElementById("tampil")?.setAttribute("aria-busy", "true");
  if (!document.getElementById("tampil")) isi.replaceChildren(h("p", { class: "keadaan redup", role: "status" }, "Membuka studio..."));
  try {
    awal = await api("studio/awal");
    const konten = await HALAMAN[halaman][1]();
    if (ini !== giliran) return;
    menu.hidden = tombolKeluar.hidden = false;
    const fokus = document.activeElement?.id;
    isi.replaceChildren(h("div", { id: "tampil" }, konten));
    if (fokus) document.getElementById(fokus)?.focus({ preventScroll: true });
  } catch (e) {
    if (ini !== giliran) return;
    if (e instanceof Berakhir) return masuk();
    isi.replaceChildren(h("div", { role: "alert" }, keadaan("Halaman gagal dimuat", e.message, h("button", { type: "button", onclick: tampilkan }, "Muat ulang"))));
  }
}

/* Pustaka footage: dipakai di Buat dan Bahan */

const pustakaState = { folder: "", q: "" };

function pustaka({ judul, tombol, terpilih = [], akunTerkunci = false }) {
  return new Promise((selesai) => {
    const dipilih = new Map(terpilih.map((f) => [f.id, f]));
    const daftar = h("div", { class: "ubin" }), info = h("p", { class: "redup", role: "status" }), hitung = h("p", { role: "status" });
    const lagi = h("button", { type: "button", class: "garis", hidden: true, onclick: () => muat(hal + 1) }, "Tampilkan footage berikutnya");
    const simpan = h("button", { type: "button", onclick: () => { hasil = [...dipilih.values()]; d.close(); } });
    let hal = 0, urutan = 0, tunggu, hasil = null;
    const segarkan = () => { hitung.textContent = `${angka(dipilih.size)} footage dipilih`; simpan.textContent = `${tombol} ${dipilih.size || ""}`.trim(); simpan.disabled = !dipilih.size; };
    const ubin = (f) => h("label", {},
      h("input", { type: "checkbox", checked: dipilih.has(f.id), onchange: (e) => { e.target.checked ? dipilih.set(f.id, f) : dipilih.delete(f.id); segarkan(); } }),
      gambar(`/api/studio/footage/${f.id}/gambar`, f.folder), h("span", { class: "nama" }, f.nama),
      h("span", { class: "redup" }, [akunTerkunci && f.akun && `Dipakai @${f.akun}`, f.mb && `${angka(Math.round(f.mb))} MB`].filter(Boolean).join(", ")));
    async function muat(ke = 0) {
      const ini = ++urutan;
      info.textContent = "Memuat footage...";
      try {
        const r = await api(`studio/footage?${new URLSearchParams({ folder: pustakaState.folder, q: pustakaState.q, hal: ke })}`);
        if (ini !== urutan) return;
        hal = ke;
        if (!ke) daftar.replaceChildren();
        daftar.append(...r.rows.map(ubin));
        info.textContent = r.total ? `${angka(daftar.children.length)} dari ${angka(r.total)} footage` : "Tidak ada footage yang cocok. Coba folder atau kata lain.";
        lagi.hidden = daftar.children.length >= r.total;
      } catch (e) {
        if (e instanceof Berakhir) d.close();
        gagal(e, info);
      }
    }
    const cari = h("input", { type: "search", value: pustakaState.q, placeholder: "nama file atau folder", oninput: (e) => { pustakaState.q = e.target.value; clearTimeout(tunggu); tunggu = setTimeout(muat, 250); } });
    const induk = new Map();
    awal.folder.forEach(({ folder, n }) => folder.split("/").reduce((a, b) => { const p = a ? `${a}/${b}` : b; induk.set(p, (induk.get(p) ?? 0) + n); return p; }, ""));
    const folder = pilih("p-folder", "Folder", pustakaState.folder, [opsi("", "Semua folder"), [...induk].sort(([a], [b]) => a.localeCompare(b)).map(([p, n]) =>
      opsi(p, `${"\u2003".repeat(p.split("/").length - 1)}${namaFolder(p.split("/").at(-1))} (${angka(n)})`))], (v) => { pustakaState.folder = v; muat(); });
    const berkas = h("input", { type: "file", accept: "video/mp4,video/quicktime,video/webm,.mov,.m4v", multiple: true, onchange: async () => {
      for (const [i, f] of [...berkas.files].entries()) {
        info.textContent = `Mengunggah ${i + 1} dari ${berkas.files.length}: ${f.name}`;
        const data = new FormData();
        data.append("file", f);
        try {
          const baru = await api("studio/footage", { method: "POST", body: data });
          dipilih.set(baru.id, baru);
        } catch (e) {
          return gagal(e, info);
        }
      }
      berkas.value = "";
      pustakaState.folder = pustakaState.q = cari.value = folder.querySelector("select").value = "";
      segarkan();
      muat();
    } });
    const d = h("dialog", { "aria-labelledby": "p-judul", onclose: () => { d.remove(); selesai(hasil); } }, h("div", { class: "pustaka" },
      h("header", {}, h("h2", { id: "p-judul" }, judul), h("div", { class: "baris" }, folder, isian("p-cari", "Cari", cari), isian("p-unggah", "Unggah dari komputer atau HP", berkas))),
      h("div", { class: "badan" }, info, daftar, h("p", { style: { marginTop: "1.5rem" } }, lagi)),
      h("footer", {}, hitung, h("div", { class: "aksi" }, h("button", { type: "button", class: "garis", onclick: () => d.close() }, "Batal"), simpan))));
    document.body.append(d);
    segarkan();
    d.showModal();
    muat();
  });
}

/* Buat */

const KUNCI = "studio-draf-1";
const drafKosong = () => ({ mode: "satu", bahan: [], produk: "", akun: "", jumlah: 1, template: "1", posisi: "bawah", copy: [{ copy_1: "" }], gaya: ["putih"], asli: false, caption: "", minta: "", arahan: "" });
let draf = (() => { try { return { ...drafKosong(), ...JSON.parse(localStorage.getItem(KUNCI)) }; } catch { return drafKosong(); } })();
const simpanDraf = () => { try { localStorage.setItem(KUNCI, JSON.stringify(draf)); } catch { /* Penyimpanan browser penuh atau diblokir. Draf hanya tidak bertahan setelah halaman ditutup. */ } };
const FIELD = { 1: [["copy_1", "Copy"]], 2: [["copy_1", "Copy kiri"], ["copy_2", "Copy kanan"], ["produk_1", "Produk kiri"], ["produk_2", "Produk kanan"]] };
const terisi = (c) => FIELD[draf.template].every(([k]) => (c[k] ?? "").trim());
const akunDari = (teks) => [...new Set(teks.split(/[\s,]+/).map((a) => a.replace(/^@/, "").toLowerCase()).filter(Boolean))];
const isiCopy = (c) => ({ ...Object.fromEntries(FIELD[draf.template].map(([k]) => [k, (c[k] ?? "").trim()])), ...(draf.template === "2" && { posisi_produk: draf.posisi }) });

function halamanBuat() {
  if (draf.mode === "campur" && !awal.produk.some((p) => p.produk === draf.produk)) draf.produk = awal.produk[0]?.produk ?? "";
  let gayaLihat = draf.gaya[0], aktif = 0, cuplikan = [], adegan = 0, urutanLapis = 0, tundaLapis;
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
        const blob = await kirim("studio/lapisan", { template: draf.template, isi: { ...isiCopy(c), gaya: gayaLihat } });
        if (ini !== urutanLapis) return;
        if (urlLapis) URL.revokeObjectURL(urlLapis);
        urlLapis = URL.createObjectURL(blob);
        layar.querySelector(".lapis")?.remove();
        layar.append(h("img", { class: "lapis", src: urlLapis, alt: `Contoh copy: ${c.copy_1 || "belum diisi"}` }));
        galatCopy.textContent = "";
      } catch (e) {
        if (ini === urutanLapis) gagal(e, galatCopy);
      }
    }, 300);
  }
  async function muatCuplikan() {
    if (draf.mode !== "campur" || !draf.produk) { cuplikan = []; ganti(urutan); return gambarLatar(); }
    try { cuplikan = await api(`studio/produk/${draf.produk}/cuplikan`); } catch (e) { return gagal(e, galatCopy); }
    adegan = 0;
    const nama = ["Pembuka", "Isi 1", "Isi 2", "Isi 3", "Penutup"];
    ganti(urutan, cuplikan.map((_, i) => h("button", { type: "button", title: nama[i], "aria-label": nama[i], "aria-pressed": String(i === adegan), onclick: (e) => {
      adegan = i;
      urutan.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === e.currentTarget)));
      gambarLatar();
    } })));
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
      hasilState.status = "proses";
      hasilState.kabar = `${angka(r.antre)} video masuk antrean. Tiap video butuh sekitar 10 sampai 20 detik.`;
      location.hash = "#/hasil";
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
    } else if (!awal.produk.length) {
      ganti(wadahBahan, h("p", {}, "Belum ada produk yang siap dicampur. ", h("a", { href: "#/bahan" }, "Siapkan bahan produk")));
    } else {
      ganti(wadahBahan, h("div", { class: "baris" },
        pilih("produk", "Produk", draf.produk, awal.produk.map((p) => opsi(p.produk, `${p.produk}, ${angka(p.pembuka + p.isi + p.penutup)} potongan`)), (v) => { draf.produk = v; muatCuplikan(); berubah(); }),
        isian("jumlah", "Susunan footage per copy", h("input", { type: "number", min: "1", max: "60", value: String(draf.jumlah), oninput: (e) => { draf.jumlah = Math.min(60, Math.max(1, +e.target.value || 1)); berubah(); } }))),
        isian("akun-banyak", "Akun tujuan, pisahkan dengan koma", h("input", { value: draf.akun, placeholder: "akun_satu, akun_dua", autocomplete: "off", oninput: (e) => { draf.akun = e.target.value; berubah(); } })),
        h("p", { class: "redup" }, "Tiap video memakai pembuka, tiga isi, dan penutup yang berbeda. Produk lain? ", h("a", { href: "#/bahan" }, "Siapkan bahannya dulu")));
    }
  }

  function isiCopyDaftar() {
    const daftar = h("ol", { class: "copy-daftar" }, draf.copy.map((c, i) => {
      const li = h("li", { class: i === aktif ? "aktif" : null }, h("div", { class: draf.template === "2" ? "dua" : null }, FIELD[draf.template].map(([k, label]) =>
        isian(`c-${i}-${k}`, `${label}${k.startsWith("copy") && draf.copy.length > 1 ? ` ${i + 1}` : ""}`, h("textarea", { rows: k.startsWith("copy") ? "2" : "1", maxlength: "600", value: c[k] ?? "",
          placeholder: k.startsWith("produk") ? "nama produk; produk lain, atau link foto Drive" : null,
          onfocus: () => { if (aktif !== i) { aktif = i; daftar.querySelectorAll("li").forEach((x, j) => x.classList.toggle("aktif", j === i)); lapis(); } },
          oninput: (e) => { c[k] = e.target.value; delete c.id; aktif = i; lapis(); berubah(); } })))),
        h("button", { type: "button", class: "sunyi", "aria-label": `Hapus copy ${i + 1}`, disabled: draf.copy.length === 1 && !terisi(c), onclick: () => { draf.copy.splice(i, 1); if (!draf.copy.length) draf.copy.push({}); aktif = 0; isiCopyDaftar(); lapis(); berubah(); } }, "Hapus"));
      return li;
    }));
    const tempel = h("textarea", { rows: "5", placeholder: draf.template === "1" ? "Satu copy per baris" : "Copy kiri | Copy kanan | Produk kiri | Produk kanan" });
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
          isiCopyDaftar(); lapis(); berubah();
        } });
        const teks = [c.isi.copy_1, c.isi.copy_2].filter(Boolean).join("  /  "), bagianProduk = [c.isi.produk_1, c.isi.produk_2].filter(Boolean).join("  /  ");
        const li = h("li", {}, cek, h("label", { for: cek.id }, teks, h("span", { class: "redup kecil", style: { display: "block" } }, [bagianProduk, c.sudut, c.status === "dipakai" && "Sudah pernah dipakai"].filter(Boolean).join(". "))),
          h("button", { type: "button", class: "sunyi", "aria-label": `Buang copy: ${teks}`, onclick: () => {
            const alasan = h("input", { placeholder: "misalnya: bahasanya kaku", autocomplete: "off" }), buang = async () => { try { await kirim(`studio/copy/${c.id}`, { status: "dibuang", alasan: alasan.value }, "PATCH"); li.remove(); } catch (e) { gagal(e, info); } };
            ganti(li, h("form", { class: "baris", style: { gridColumn: "1 / -1" }, onsubmit: (e) => { e.preventDefault(); buang(); } }, isian(`b-${c.id}`, `Kenapa "${teks}" dibuang? Agent belajar dari sini`, alasan), h("button", {}, "Buang")));
            alasan.focus();
          } }, "Buang"));
        return li;
      }))));
    clearTimeout(jadwal);
    if (menunggu) jadwal = setTimeout(() => { if (rute() === "buat" && !["u-produk", "u-arahan"].includes(document.activeElement?.id)) muatUsulan(); else jadwal = setTimeout(muatUsulan, 4000); }, 5000);
  }

  const mode = (nilai, judul, teks) => h("label", { class: "pilihan" }, h("input", { type: "radio", name: "mode", value: nilai, checked: draf.mode === nilai, onchange: () => { draf.mode = nilai; if (nilai === "campur" && !draf.produk) draf.produk = awal.produk[0]?.produk ?? ""; isiBahan(); muatCuplikan(); berubah(); muatUsulan(); } }), h("span", {}, h("strong", {}, judul), h("span", { class: "redup" }, teks)));
  const kotak = (l, t, w) => h("i", { style: { left: `${l}%`, top: `${t}%`, width: `${w}%` } });
  const posisi = pilih("posisi", "Letak produk", draf.posisi, [opsi("bawah", "Bawah, tidak menutup wajah"), opsi("tengah", "Tengah, seperti sketsa")], (v) => { draf.posisi = v; lapis(); berubah(); });
  posisi.hidden = draf.template !== "2";
  const template = (nilai, judul, teks, ...i) => h("label", { class: "pilihan" }, h("input", { type: "radio", name: "template", value: nilai, checked: draf.template === nilai, onchange: () => { draf.template = nilai; posisi.hidden = nilai !== "2"; aktif = 0; isiCopyDaftar(); lapis(); berubah(); muatUsulan(); } }), h("span", {}, h("strong", {}, judul), h("span", { class: "redup" }, teks)), h("span", { class: "sketsa", "aria-hidden": "true" }, i));

  const gaya = h("fieldset", { class: "gaya-grup" }, h("legend", {}, "Gaya tulisan"), Object.entries(awal.gaya).map(([k, nama]) => h("label", { class: "gaya", "data-gaya": k },
    h("input", { type: "checkbox", checked: draf.gaya.includes(k), onchange: (e) => {
      if (!e.target.checked && draf.gaya.length === 1) { e.target.checked = true; return; }
      draf.gaya = e.target.checked ? [...draf.gaya, k] : draf.gaya.filter((x) => x !== k);
      gayaLihat = e.target.checked ? k : draf.gaya[0];
      ketGaya(); lapis(); berubah();
    } }), h("span", { class: "contoh-gaya", "aria-hidden": "true" }, h("b", {}, "Copy")), h("span", {}, nama))));
  const infoGaya = h("p", { class: "redup" });
  const ketGaya = () => { infoGaya.textContent = draf.gaya.length > 1 ? `${draf.gaya.length} gaya digilir antar video. Pratinjau menampilkan: ${awal.gaya[gayaLihat].toLowerCase()}.` : "Pilih lebih dari satu kalau mau digilir antar video."; };
  ketGaya();

  isiBahan(); isiCopyDaftar(); hitung(); lapis(); muatCuplikan(); muatUsulan();
  return [h("h1", {}, "Buat video"), h("datalist", { id: "akun-ada" }, awal.akun.map((a) => h("option", { value: a }))), h("datalist", { id: "kode-produk" }, awal.kode.map((k) => h("option", { value: k.kode }, k.nama))),
    h("div", { class: "meja" }, h("div", {},
      h("section", { class: "langkah" }, h("h2", {}, "1. Bahan"), h("fieldset", { class: "pilihan-grup" }, mode("satu", "Satu footage", "Satu footage jadi banyak video, copy-nya yang berganti."), mode("campur", "Campuran produk", "Banyak potongan footage disusun ulang jadi video berbeda.")), wadahBahan),
      h("section", { class: "langkah" }, h("h2", {}, "2. Template"), h("fieldset", { class: "pilihan-grup" }, template("1", "Satu copy", "Satu kalimat di bagian atas.", kotak(18, 21, 64)), template("2", "Perbandingan", "Kiri dan kanan, dengan produk di bawahnya.", kotak(8, 21, 38), kotak(54, 21, 38), kotak(8, 48, 38), kotak(54, 48, 38))), posisi, gaya, infoGaya),
      h("section", { class: "langkah" }, h("h2", {}, "3. Copy"), wadahCopy, wadahUsulan),
      h("section", { class: "langkah" }, h("h2", {}, "4. Caption"), isian("caption", "Caption TikTok, boleh dikosongkan", h("textarea", { rows: "3", maxlength: "1500", value: draf.caption, oninput: (e) => { draf.caption = e.target.value; berubah(); } })))),
      h("aside", { class: "pratinjau", "aria-label": "Pratinjau dan pembuatan video" }, layar, urutan, h("div", {}, jumlah, rumus), buat, pesan, h("p", { class: "redup kecil" }, "Video dibuat tanpa suara. Sound dipilih di TikTok saat upload.")))];
}

/* Hasil */

const hasilState = { status: "jadi", akun: "", kabar: "" };
async function halamanHasil() {
  const d = await api(`studio/hasil?${new URLSearchParams({ status: hasilState.status, akun: hasilState.akun })}`), j = d.jumlah;
  const dipilih = new Set(), info = h("p", { role: "status" }, hasilState.kabar), bisa = d.rows.filter((v) => !["antre", "proses"].includes(v.status));
  hasilState.kabar = "";
  const massal = h("div", { class: "aksi aksi-massal", hidden: true });
  const jalankan = async (path, data, kabar) => { try { await kirim(path, data); hasilState.kabar = kabar; await tampilkan(); } catch (e) { info.className = "salah"; gagal(e, info); } };
  const putuskan = (ids, keputusan) => jalankan("studio/hasil/keputusan", { ids, keputusan }, `${angka(ids.length)} video ${keputusan}.`);
  const segarkan = () => {
    const ids = [...dipilih];
    massal.hidden = !ids.length;
    const hapus = h("button", { type: "button", class: "sunyi", onclick: () => ganti(massal, h("p", {}, `Hapus ${angka(ids.length)} video beserta filenya? Ini tidak bisa dibatalkan.`),
      h("button", { type: "button", onclick: () => jalankan("studio/hasil/hapus", { ids }, `${angka(ids.length)} video dihapus.`) }, "Hapus video"), h("button", { type: "button", class: "garis", onclick: segarkan }, "Batal")) }, "Hapus");
    ganti(massal, h("p", {}, `${angka(ids.length)} dipilih`), h("button", { type: "button", onclick: () => putuskan(ids, "disetujui") }, "Setujui"), h("button", { type: "button", class: "garis", onclick: () => putuskan(ids, "ditolak") }, "Tolak"), hapus);
  };
  const klip = (v) => {
    const copy = [v.isi.copy_1, v.isi.copy_2].filter(Boolean).join(" / "), siap = v.durasi && bisa.includes(v);
    return h("article", { class: "klip" },
      siap ? h("video", { src: `/api/studio/video/${v.id}`, poster: `/api/studio/video/${v.id}/sampul`, controls: true, preload: "none", playsinline: "", loop: true, muted: true, width: "1080", height: "1920", "aria-label": copy })
        : h("div", { class: "menunggu" }, { antre: "Menunggu giliran", proses: "Sedang dirender" }[v.status] ?? "Tidak jadi"),
      h("h2", {}, copy), h("p", { class: "redup kecil nama" }, `@${v.akun}, ${v.isi.potongan ? `campuran ${v.footage.slice(7)}` : v.nama ?? v.footage}`), v.pesan && h("p", { class: "salah" }, v.pesan),
      bisa.includes(v) && h("label", { class: "centang" }, h("input", { type: "checkbox", onchange: (e) => { e.target.checked ? dipilih.add(v.id) : dipilih.delete(v.id); segarkan(); } }), "Pilih"),
      siap && h("div", { class: "aksi" }, v.status !== "disetujui" && h("button", { type: "button", onclick: () => putuskan([v.id], "disetujui") }, "Setujui"), v.status !== "ditolak" && h("button", { type: "button", class: "garis", onclick: () => putuskan([v.id], "ditolak") }, "Tolak"),
        v.status === "disetujui" && h("a", { class: "tombol garis", href: `/api/studio/video/${v.id}?unduh=true`, download: "" }, "Unduh")));
  };
  const LABEL = { jadi: "Menunggu keputusanmu", proses: "Sedang dibuat", disetujui: "Disetujui", ditolak: "Ditolak", gagal: "Gagal" };
  const KOSONG = { jadi: ["Tidak ada video yang menunggu", "Buat video baru, dan hasilnya muncul di sini."], proses: ["Tidak ada video yang sedang dibuat", "Video yang selesai pindah ke daftar yang menunggu keputusanmu."], disetujui: ["Belum ada video yang disetujui", "Video yang disetujui bisa diunduh sekaligus per akun dari sini."],
    ditolak: ["Belum ada video yang ditolak", "Video yang kamu tolak pindah ke sini."], gagal: ["Tidak ada video yang gagal", "Kalau ada yang bermasalah, sebabnya tertulis di sini."] }[hasilState.status];
  if (j.proses && !dipilih.size) jadwal = setTimeout(function ulang() { if (dipilih.size || document.activeElement?.closest?.("select") || [...document.querySelectorAll("video")].some((v) => !v.paused)) jadwal = setTimeout(ulang, 5000); else tampilkan(); }, 6000);
  return [h("h1", {}, "Hasil video"), h("div", { class: "saringan" },
    pilih("h-status", "Tampilkan", hasilState.status, Object.entries(LABEL).map(([k, l]) => opsi(k, `${l} (${angka(j[k])})`)), (v) => { hasilState.status = v; tampilkan(); }),
    pilih("h-akun", "Akun", hasilState.akun, [opsi("", "Semua akun"), d.akun.map((a) => opsi(a, `@${a}`))], (v) => { hasilState.akun = v; tampilkan(); }),
    hasilState.status === "disetujui" && j.disetujui > 0 && (hasilState.akun ? h("a", { class: "tombol", href: `/api/studio/unduh?${new URLSearchParams({ akun: hasilState.akun })}`, download: "" }, `Unduh semua untuk @${hasilState.akun}`) : h("p", { class: "redup" }, "Pilih satu akun untuk mengunduh semuanya sekaligus.")),
    bisa.length > 1 && h("button", { type: "button", class: "garis", onclick: () => { document.querySelectorAll(".klip input[type=checkbox]").forEach((c) => { if (!c.checked) c.click(); }); } }, "Pilih semua")), info, massal,
    d.rows.length ? h("div", { class: "klip-daftar" }, d.rows.map(klip)) : keadaan(...KOSONG, ["jadi", "proses"].includes(hasilState.status) && h("a", { class: "tombol", href: "#/buat" }, "Buat video"))];
}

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
async function halamanBahan() {
  const d = await api(`studio/bahan?${new URLSearchParams({ produk: bahanState.lihat })}`), info = h("p", { class: "salah", role: "alert" });
  const kode = h("input", { value: bahanState.produk, list: "kode-produk", placeholder: "misalnya BSP", autocomplete: "off", oninput: (e) => { bahanState.produk = e.target.value; } });
  const asli = h("input", { type: "checkbox" });
  const mulai = h("button", { type: "button", onclick: async () => {
    const produk = kode.value.trim().toUpperCase();
    if (!/^[A-Z0-9]{2,8}$/.test(produk)) { info.textContent = "Isi kode produk, 2 sampai 8 huruf atau angka."; return kode.focus(); }
    const cocok = awal.folder.find((f) => f.folder.split("/").at(-1).toUpperCase() === produk);
    if (cocok) pustakaState.folder = cocok.folder;
    const r = await pustaka({ judul: `Pilih footage untuk ${produk}`, tombol: "Siapkan" });
    if (!r) return;
    try { await kirim("studio/bahan", { produk, footage: r.map((f) => f.id), warna: asli.checked ? "asli" : "olah" }); bahanState.lihat = produk; bahanState.produk = ""; await tampilkan(); } catch (e) { gagal(e, info); }
  } }, "Pilih footage");
  const link = h("input", { type: "url", required: true, placeholder: "https://drive.google.com/drive/folders/..." }), infoSinkron = h("p", { class: "salah", role: "alert" }), s = awal.sinkron;
  const sinkron = h("form", { class: "formulir", onsubmit: async (e) => { e.preventDefault(); try { await kirim("studio/sinkron", { link: link.value }); await tampilkan(); } catch (x) { gagal(x, infoSinkron); } } },
    h("h2", {}, "Tambah folder Google Drive"), h("p", { class: "redup" }, "Hanya daftar filenya yang dibaca. Folder harus bisa dibuka siapa saja yang punya link."), isian("s-link", "Link folder", link), h("button", { class: "garis", disabled: ["antre", "proses"].includes(s?.status) }, "Baca folder"), infoSinkron,
    s && h("p", { class: s.status === "gagal" ? "salah" : "redup", role: "status" }, { antre: "Folder menunggu dibaca...", proses: "Sedang membaca folder...", jadi: s.pesan, gagal: s.pesan }[s.status]));
  const STATUS = { antre: "Menunggu diunduh", tunda: "Ditunda", lihat: "Sedang dilihat Agent Kurator", manual: "Pilih perannya", potong: "Sedang dipotong dan diwarnai", jadi: "Siap dipakai", buang: "Tidak dipakai", gagal: "Gagal" };
  const daftar = d.rows.map((k) => barisBahan(k, STATUS));
  const jalan = d.produk.some((p) => p.jalan) || ["antre", "proses"].includes(s?.status);
  if (jalan) jadwal = setTimeout(function ulang() { if (document.querySelector("dialog") || document.activeElement?.matches?.("input, select")) jadwal = setTimeout(ulang, 5000); else tampilkan(); }, 8000);
  return [h("h1", {}, "Bahan campuran"), h("p", { class: "redup", style: { marginTop: ".25rem", maxWidth: "44rem" } }, "Produk harus punya pembuka, minimal tiga footage isi, dan penutup sebelum bisa dicampur."),
    h("datalist", { id: "kode-produk" }, awal.kode.map((k) => h("option", { value: k.kode }, k.nama))),
    h("ul", { class: "siap-daftar" }, d.produk.map((p) => { const kurang = kurangApa(p); return h("li", {}, h("strong", {}, p.produk), h("p", {}, kurang.length ? `Belum siap, kurang ${kurang.join(", ")}.` : `Siap dicampur: ${angka(p.pembuka)} pembuka, ${angka(p.isi)} footage isi, ${angka(p.penutup)} penutup.`,
      (p.jalan > 0 || p.manual > 0 || p.tunda > 0) && h("span", { class: "redup", style: { display: "block" } }, [p.jalan && `${angka(p.jalan)} sedang diproses`, p.manual && `${angka(p.manual)} perlu kamu pilih`, p.tunda && `${angka(p.tunda)} menunggu batas unduhan Google`].filter(Boolean).join(", "))),
      !kurang.length ? h("button", { type: "button", class: "garis", onclick: () => { draf.mode = "campur"; draf.produk = p.produk; simpanDraf(); location.hash = "#/buat"; } }, "Buat video") : h("span", {})); })),
    h("section", { class: "blok dua-kolom" }, h("div", { class: "formulir" }, h("h2", {}, "Siapkan produk"), h("p", { class: "redup" }, "Agent Kurator melihat tiap footage, memilih bagian terbaik, lalu memotong dan mengolah warnanya. Pilih 15 sampai 40 footage."), isian("b-produk", "Kode produk", kode),
      h("label", { class: "centang" }, asli, "Footage sudah hasil editan, jangan ubah warnanya"), mulai, info), sinkron),
    d.rows.length > 0 && h("section", { class: "blok" }, h("h2", {}, "Footage yang disiapkan"), h("div", { class: "saringan", style: { margin: "0" } }, pilih("b-lihat", "Produk", bahanState.lihat, [opsi("", "Semua produk"), d.produk.map((p) => opsi(p.produk, p.produk))], (v) => { bahanState.lihat = v; tampilkan(); })), h("ul", { class: "bahan-daftar" }, daftar))];
}

/* Naskah */

const naskahState = { status: "menunggu" };
const ASAL = { umum: "topik umum", viral: "sedang viral", hasil: "hasil konten sebelumnya" };
const FORMAT = { footage: "Video dari footage", edukasi: "Video edukasi", banner: "Banner", carousel: "Carousel" };
function kartuNaskah(n) {
  const galat = h("p", { class: "salah", role: "alert" }), alasan = h("textarea", { rows: "2", maxlength: "600" });
  const putus = (keputusan) => async (e) => {
    if (keputusan === "ditolak" && !alasan.value.trim()) { galat.textContent = "Tulis alasannya, supaya agent tahu apa yang harus diubah."; return alasan.focus(); }
    e.target.disabled = true;
    try { await kirim(`studio/naskah/${n.id}/keputusan`, { keputusan, alasan: alasan.value }); await tampilkan(); } catch (x) { e.target.disabled = false; gagal(x, galat); }
  };
  const keadaanNaskah = { diperiksa: "sedang diperiksa Checker", revisi: "sedang direvisi Copywriter", macet: "berhenti karena gagal tiga kali" }[n.status];
  return h("article", { class: "naskah" }, h("p", { class: "redup" }, `Naskah ${n.id}, ${n.brand}, ${n.produk}`), h("h2", {}, n.hook),
    h("p", { class: "redup" }, [FORMAT[n.format], `${n.durasi} detik`, n.kerkun ? "pakai kerkun" : "tanpa kerkun", keadaanNaskah].filter(Boolean).join(", ")),
    n.lolos_checker === false && n.status === "menunggu" && h("p", { class: "catatan" }, `Checker belum puas setelah dua revisi: ${n.catatan_checker}`),
    h("ol", { class: "adegan" }, n.adegan.map((a) => h("li", {}, h("p", { class: "redup" }, `${a.detik} dtk`), h("p", {}, a.suara || "Tanpa suara"), h("p", { class: "redup" }, a.visual), h("p", {}, a.teks_layar)))),
    h("h3", {}, "Caption"), h("p", { class: "prosa" }, n.caption), h("p", { class: "redup" }, n.hashtag.join(" ")),
    h("details", {}, h("summary", {}, `${n.varian.length} versi untuk akun lain`), n.varian.map((v) => h("div", {}, h("h3", {}, v.hook), h("p", { class: "prosa" }, v.caption)))),
    h("details", {}, h("summary", {}, "Asal ide dan catatan Checker"), h("p", { class: "prosa" }, `${n.ide}. ${n.sudut}`), h("p", { class: "prosa" }, `Sumber: ${ASAL[n.sumber]}. ${n.bukti} `, /^https?:\/\//.test(n.link ?? "") && h("a", { href: n.link, target: "_blank", rel: "noopener noreferrer" }, "Buka sumber")), n.catatan_checker && h("p", { class: "prosa" }, `Checker: ${n.catatan_checker}`)),
    n.alasan && h("p", { class: "prosa" }, `Alasanmu: ${n.alasan}`),
    h("div", { class: "aksi", style: { marginTop: "1rem" } }, h("button", { type: "button", class: "garis", onclick: () => { draf.template = "1"; draf.copy = [n.hook, ...n.varian.map((v) => v.hook)].map((t) => ({ copy_1: t })); draf.caption = `${n.caption}\n${n.hashtag.join(" ")}`; simpanDraf(); location.hash = "#/buat"; } }, `Pakai ${n.varian.length + 1} hook ini untuk video`)),
    ["menunggu", "disetujui", "ditolak"].includes(n.status) && h("div", { class: "putuskan" }, isian(`alasan-${n.id}`, "Alasan atau catatan (wajib kalau ditolak)", alasan), h("div", { class: "aksi" }, n.status !== "disetujui" && h("button", { type: "button", onclick: putus("disetujui") }, "Setujui naskah"), n.status !== "ditolak" && h("button", { type: "button", class: "garis", onclick: putus("ditolak") }, "Tolak naskah")), galat));
}
async function halamanNaskah() {
  const d = await api(`studio/naskah?status=${naskahState.status}`), j = d.jumlah;
  const KOSONG = { menunggu: ["Tidak ada naskah yang menunggu", `${j.ide} ide antre di Copywriter dan ${j.proses} naskah sedang dikerjakan. Kamu dikabari lewat Telegram kalau ada yang siap.`], disetujui: ["Belum ada naskah yang disetujui", "Naskah yang kamu setujui muncul di sini."], ditolak: ["Belum ada naskah yang ditolak", "Alasan penolakan dibaca semua agent untuk naskah berikutnya."], proses: ["Tidak ada naskah yang sedang dikerjakan", `${j.ide} ide masih antre di Copywriter.`] }[naskahState.status];
  return [h("h1", {}, "Naskah dari agent"), h("div", { class: "saringan" }, pilih("n-status", "Tampilkan", naskahState.status, [opsi("menunggu", `Menunggu keputusanmu (${j.menunggu})`), opsi("disetujui", `Disetujui (${j.disetujui})`), opsi("ditolak", `Ditolak (${j.ditolak})`), opsi("proses", `Sedang dikerjakan (${j.proses})`)], (v) => { naskahState.status = v; tampilkan(); })),
    d.rows.length ? d.rows.map(kartuNaskah) : keadaan(...KOSONG)];
}

function masuk() {
  giliran++;
  clearTimeout(jadwal);
  document.querySelector("dialog")?.close();
  menu.hidden = tombolKeluar.hidden = true;
  document.title = "Masuk, Studio Konten";
  const galat = h("p", { class: "salah", role: "alert" }), sandi = h("input", { type: "password", autocomplete: "current-password", required: true });
  isi.replaceChildren(h("div", { class: "masuk" }, h("h1", {}, "Masuk ke Studio Konten"), h("form", { class: "formulir", onsubmit: async (e) => {
    e.preventDefault();
    galat.textContent = "";
    try { await kirim("login", { password: sandi.value }); await tampilkan(); } catch (x) { galat.textContent = x.message; sandi.select(); }
  } }, isian("sandi", "Password", sandi), h("button", {}, "Masuk"), galat, h("p", { class: "redup kecil" }, "Kamu tetap masuk selama 7 hari di browser ini."))));
  sandi.focus();
}

const akar = document.documentElement;
const namaiTema = () => { tombolTema.textContent = akar.dataset.theme === "dark" ? "Mode terang" : "Mode gelap"; };
tombolTema.addEventListener("click", () => { akar.dataset.theme = akar.dataset.theme === "dark" ? "light" : "dark"; localStorage.setItem("theme", akar.dataset.theme); namaiTema(); });
namaiTema();
tombolKeluar.addEventListener("click", async () => { await kirim("logout", {}).catch(() => {}); masuk(); });
addEventListener("hashchange", async () => { await tampilkan(); scrollTo(0, 0); });
tampilkan();
