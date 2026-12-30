// Halaman depan: apa yang menunggu keputusan pemilik, dan apa yang sedang dikerjakan agent.
import { angka, api, copyDari, dasar, h, tampilkan, tunda } from "./inti.js";

const waktu = (t) => new Date(t).toLocaleString("id-ID", { weekday: "long", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Jakarta" });
const TAHAP = { antre: "Menunggu giliran ditulis", menulis: "Menulis naskah", siap: "Menunggu giliran render", membuat: "Membuat video" };
const gabung = (d) => (d.length < 2 ? d.join("") : `${d.slice(0, -1).join(", ")} dan ${d.at(-1)}`);

const kepala = (judul, n, href, teks) => h("div", { class: "kepala" }, h("h2", {}, judul, h("span", { class: "hitung" }, angka(n))), h("a", { href }, teks));

export async function halamanBeranda() {
  const d = await api("studio/beranda"), m = d.menunggu, total = Object.values(m).reduce((a, n) => a + n, 0);
  const isiMenunggu = gabung([m.hasil && `${angka(m.hasil)} video`, m.naskah && `${angka(m.naskah)} naskah`, m.animasi && `${angka(m.animasi)} naskah animasi`, m.gambar && `${angka(m.gambar)} gambar`, m.jadwal && `${angka(m.jadwal)} jadwal`].filter(Boolean));
  const jalan = [d.jalan.video && [`${angka(d.jalan.video)} video dirender`, "#/hasil/proses"], d.jalan.naskah && [`${angka(d.jalan.naskah)} naskah diperiksa atau direvisi`, "#/naskah/proses"], d.jalan.ide && [`${angka(d.jalan.ide)} ide menunggu Copywriter`, "#/naskah/proses"],
    d.jalan.gambar && [`${angka(d.jalan.gambar)} permintaan gambar`, "#/gambar"], d.jalan.bahan && [`${angka(d.jalan.bahan)} footage dipilah`, "#/bahan"]].filter(Boolean);
  const animasiJalan = d.animasi.filter((a) => a.status !== "tinjau"), animasiTinjau = d.animasi.filter((a) => a.status === "tinjau");
  if (jalan.length || animasiJalan.length) tunda.id = setTimeout(tampilkan, 15000);

  const [utama, ...lain] = d.video;
  const kartu = (v, besar) => h("a", { class: besar ? "film besar" : "film", href: `#/hasil/jadi/${v.id}` }, h("img", { src: `/api/studio/video/${v.id}/sampul`, alt: "", width: "270", height: "480", loading: besar ? "eager" : "lazy", fetchpriority: besar ? "high" : null }), h("span", { class: "film-teks" }, copyDari(v.isi)));
  return [
    h("header", { class: "sapaan" }, h("div", {}, h("h1", {}, total ? `${angka(total)} hal menunggu keputusanmu` : "Tidak ada yang menunggu"), h("p", { class: "pengantar" }, total ? `${isiMenunggu[0].toUpperCase()}${isiMenunggu.slice(1)}.` : "Semua hasil agent sudah kamu putuskan. Minta konten baru kapan saja.")),
      h("div", { class: "aksi" }, m.hasil > 0 && h("a", { class: "tombol putus", href: "#/hasil/jadi" }, `Periksa ${angka(m.hasil)} video`), h("a", { class: "tombol garis", href: "#/animasi" }, "Buat animasi"), h("a", { class: "tombol garis", href: "#/buat" }, "Buat dari footage"))),
    h("div", { class: "depan" }, h("div", { class: "depan-utama" },
      m.hasil > 0 && h("section", {}, kepala("Video", m.hasil, "#/hasil/jadi", "Lihat semua"), h("div", { class: "pita" }, kartu(utama, true), lain.map((v) => kartu(v)))),
      animasiTinjau.length > 0 && h("section", {}, kepala("Naskah animasi", m.animasi, "#/animasi", "Tinjau"), h("ul", { class: "hook" }, animasiTinjau.map((a) => h("li", {}, h("a", { href: "#/animasi" }, h("strong", {}, a.judul ?? a.topik), h("span", { class: "redup" }, a.topik)))))),
      m.naskah > 0 && h("section", {}, kepala("Naskah", m.naskah, "#/naskah/menunggu", "Lihat semua"), h("ul", { class: "hook" }, d.naskah.map((n) => h("li", {}, h("a", { href: `#/naskah/menunggu/${n.id}` }, h("strong", {}, n.hook), h("span", { class: "redup" }, `${n.produk}, ${n.durasi} detik`)))))),
      m.gambar > 0 && h("section", {}, kepala("Gambar", m.gambar, "#/gambar", "Lihat semua"), h("div", { class: "pita gambar-pita" }, d.gambar.map((g) => h("a", { href: "#/gambar", "aria-label": g.judul }, h("img", { src: `/api/studio/gambar/${g.id}/file`, alt: g.judul, height: "240", width: { feed: "192", kotak: "240", story: "135", banner: "480" }[g.ukuran], loading: "lazy" }))))),
      m.jadwal > 0 && h("section", {}, kepala("Jadwal", m.jadwal, "#/jadwal", "Buka jadwal"), h("p", {}, "Ada posting yang menunggu persetujuan atau link setelah tayang."))),
    h("aside", { class: "panel", "aria-label": "Yang sedang berjalan" },
      h("section", {}, h("h2", {}, "Dikerjakan agent"), animasiJalan.map((a) => h("div", { class: "kerja" }, h("p", {}, h("a", { href: "#/animasi" }, a.judul ?? a.topik)), h("p", { class: "redup kecil" }, `${a.tahap || TAHAP[a.status]}${a.persen ? `, ${a.persen}%` : ""}`), a.status === "membuat" && h("progress", { max: 100, value: a.persen || null, "aria-label": `Kemajuan ${a.judul ?? a.topik}` }))),
        jalan.length > 0 && h("ul", { class: "jalan" }, jalan.map(([t, l]) => h("li", {}, h("a", { href: l }, t)))), !jalan.length && !animasiJalan.length && h("p", { class: "redup" }, "Tidak ada yang sedang dikerjakan.")),
      h("section", {}, h("h2", {}, "Akan tayang"), d.posting.length ? h("ul", { class: "jalan" }, d.posting.map((p) => h("li", {}, h("a", { href: "#/jadwal" }, waktu(p.jadwal)), h("p", { class: "redup kecil" }, `@${p.akun}, ${p.isi.copy || p.isi.judul || "tanpa teks"}`)))) :
        h("p", { class: "redup" }, d.akun ? "Belum ada posting terjadwal." : "Belum ada akun. Tambahkan akun TikTok atau Instagram supaya agent bisa menyusun jadwal."), !d.akun && h("a", { class: "tombol garis", href: "#/jadwal" }, "Tambah akun")),
      dasar.awal.produk.length > 0 && h("section", {}, h("h2", {}, "Stok footage"), h("ul", { class: "jalan" }, dasar.awal.produk.map((p) => h("li", {}, h("a", { href: "#/bahan" }, p.produk), h("p", { class: "redup kecil" }, `${angka(p.pembuka + p.isi + p.penutup)} potongan, sudah jadi ${angka(p.video)} video`)))))))];
}
