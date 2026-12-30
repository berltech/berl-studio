import { angka, api, Berakhir, dasar, gagal, gambar, h, isian, namaFolder, opsi, pilih } from "./inti.js";

/* Pustaka footage: dipakai di Buat dan Bahan */

export const pustakaState = { folder: "", q: "" };

export function pustaka({ judul, tombol, terpilih = [], akunTerkunci = false }) {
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
    dasar.awal.folder.forEach(({ folder, n }) => folder.split("/").reduce((a, b) => { const p = a ? `${a}/${b}` : b; induk.set(p, (induk.get(p) ?? 0) + n); return p; }, ""));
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
