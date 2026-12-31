// Alat yang dipakai semua halaman: membuat elemen, memanggil server, berpindah halaman, dan memberi kabar.
import { IKON } from "./ikon.js";

const isi = document.getElementById("isi");
export const dasar = { awal: null }, tunda = { id: 0 };
let giliran = 0, HALAMAN = {}, saatMasuk, saatPindah;
export class Berakhir extends Error {}

export function h(tag, attrs, ...anak) {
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
export function ikon(nama) {
  const NS = "http://www.w3.org/2000/svg", s = document.createElementNS(NS, "svg"), p = document.createElementNS(NS, "path");
  s.setAttribute("viewBox", "0 0 256 256"); s.setAttribute("aria-hidden", "true"); s.setAttribute("class", "ikon"); p.setAttribute("d", IKON[nama]); s.append(p);
  return s;
}
export const angka = (n) => new Intl.NumberFormat("id-ID").format(n);
const TANGGAL = new Intl.DateTimeFormat("id-ID", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Jakarta" });
/** Tanggal dan jam Jakarta, misalnya 31 Des 2026, 19.02 WIB. */
export const kapan = (t, awalan = "") => h("time", { datetime: t }, `${awalan}${TANGGAL.format(new Date(t))} WIB`);
export const ganti = (el, ...anak) => el.replaceChildren(...anak.flat(4).filter((c) => c != null && c !== false));

export async function api(path, opsi) {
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
export const kirim = (path, data, method = "POST") => api(path, { method, headers: { "content-type": "application/json" }, body: JSON.stringify(data) });
export const gagal = (e, tempat) => { if (e instanceof Berakhir) masuk(); else if (tempat) tempat.textContent = e.message; };

export const isian = (id, label, el) => { el.id = id; return h("div", { class: "isian" }, h("label", { for: id }, label), el); };
export const opsi = (nilai, label) => h("option", { value: String(nilai) }, label);
export function pilih(id, label, nilai, daftar, onchange) {
  const el = h("select", { onchange: (e) => onchange?.(e.target.value) }, daftar);
  el.value = nilai;
  return isian(id, label, el);
}
export const keadaan = (judul, teks, ...aksi) => h("div", { class: "keadaan" }, h("h2", {}, judul), h("p", {}, teks), aksi);
/** Tab status. Tiap tab punya alamat sendiri, jadi tombol kembali di browser tetap bekerja. */
export const tab = (label, halaman, aktif, daftar) => h("nav", { class: "tab", "aria-label": label }, daftar.map(([k, nama, n]) => h("a", { href: `#/${halaman}/${k}`, "aria-current": k === aktif ? "true" : null }, nama, n != null && h("span", { class: "hitung" }, angka(n)))));
export const gambar = (src, folder = "") => {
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
export const namaFolder = (f) => f.replace(/^ASET /, "");
export const copyDari = (i) => (i.alur?.map((a) => a.teks) ?? [i.copy_1, i.copy_2, i.copy_3]).filter(Boolean).join(" / ") || i.judul || i.copy || "Tanpa teks";

/** Kabar singkat di pojok layar. Wadahnya tetap ada supaya pembaca layar ikut mendengar. */
let tundaKabar;
export function kabari(teks, salah = false) {
  const el = document.getElementById("kabar");
  clearTimeout(tundaKabar);
  el.className = salah ? "tampak salah" : "tampak";
  el.textContent = teks;
  tundaKabar = setTimeout(() => { el.className = ""; }, Math.min(9000, 3200 + teks.length * 45));
}

/* Alamat halaman: #/nama/bagian/nomor */
const potong = () => location.hash.slice(2).split("/").map(decodeURIComponent);
export const rute = () => (HALAMAN[potong()[0]] ? potong()[0] : "beranda");
export const bagian = (n) => potong()[n] ?? "";
export const gantiAlamat = (alamat) => history.replaceState(null, "", `#/${alamat}`);

export async function tampilkan() {
  const ini = ++giliran, halaman = rute();
  clearTimeout(tunda.id);
  document.title = `${HALAMAN[halaman].judul}, Studio Konten`;
  saatPindah(halaman);
  document.getElementById("tampil")?.setAttribute("aria-busy", "true");
  if (!document.getElementById("tampil")) isi.replaceChildren(h("p", { class: "keadaan redup", role: "status" }, "Membuka studio…"));
  try {
    dasar.awal = await api("studio/awal");
    const konten = await HALAMAN[halaman].buka();
    if (ini !== giliran) return;
    document.body.classList.add("sudah-masuk");
    saatPindah(halaman);
    const fokus = document.activeElement?.id;
    isi.replaceChildren(h("div", { id: "tampil", class: `hal-${halaman}` }, konten));
    if (fokus) document.getElementById(fokus)?.focus({ preventScroll: true });
  } catch (e) {
    if (ini !== giliran) return;
    if (e instanceof Berakhir) return masuk();
    isi.replaceChildren(h("div", { role: "alert" }, keadaan("Halaman gagal dimuat", e.message, h("button", { type: "button", onclick: tampilkan }, "Muat ulang"))));
  }
}
export const segarkanMenu = () => saatPindah(rute());

/** Memuat ulang sendiri selama agent bekerja, kecuali orangnya sedang mengisi sesuatu. */
export function segarkanNanti(sibuk) {
  clearTimeout(tunda.id);
  tunda.id = setTimeout(function ulang() { if (sibuk()) tunda.id = setTimeout(ulang, 5000); else tampilkan(); }, 8000);
}
export function masuk() { giliran++; clearTimeout(tunda.id); saatMasuk(); }
export function mulai(halaman, { masuk: m, pindah }) {
  HALAMAN = halaman; saatMasuk = m; saatPindah = pindah;
  addEventListener("hashchange", async () => { await tampilkan(); scrollTo(0, 0); });
  tampilkan();
}
