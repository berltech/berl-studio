// Naskah dari agent: daftar pembuka di kiri, naskah lengkap dan keputusannya di kanan.
import { api, bagian, gagal, gantiAlamat, h, isian, kabari, keadaan, kirim, tab, tampilkan } from "./inti.js";
import { draf, simpanDraf } from "./buat.js";

const LABEL = { menunggu: "Menunggu", disetujui: "Disetujui", ditolak: "Ditolak", proses: "Dikerjakan" };
const ASAL = { umum: "topik umum", viral: "sedang viral", hasil: "hasil konten sebelumnya" };
const FORMAT = { footage: "Video dari footage", edukasi: "Video edukasi", banner: "Banner", carousel: "Carousel" };

function baca(n, status, berikutnya) {
  const galat = h("p", { class: "salah", role: "alert" }), alasan = h("textarea", { rows: "2", maxlength: "600" });
  const putus = (keputusan) => async (e) => {
    if (keputusan === "ditolak" && !alasan.value.trim()) { galat.textContent = "Tulis alasannya, supaya agent tahu apa yang harus diubah."; return alasan.focus(); }
    e.target.disabled = true;
    try { await kirim(`studio/naskah/${n.id}/keputusan`, { keputusan, alasan: alasan.value }); kabari(`Naskah ${keputusan}.`); gantiAlamat(`naskah/${status}${berikutnya ? `/${berikutnya}` : ""}`); await tampilkan(); scrollTo(0, 0); } catch (x) { e.target.disabled = false; gagal(x, galat); }
  };
  const keadaanNaskah = { diperiksa: "sedang diperiksa Checker", revisi: "sedang direvisi Copywriter", macet: "berhenti karena gagal tiga kali" }[n.status];
  return h("article", { class: "naskah" }, h("a", { class: "kembali", href: `#/naskah/${status}` }, "Kembali ke daftar"), h("h2", {}, n.hook), h("p", { class: "redup" }, [n.produk, FORMAT[n.format], `${n.durasi} detik`, n.kerkun ? "pakai kerkun" : "tanpa kerkun", keadaanNaskah].filter(Boolean).join(", ")),
    n.lolos_checker === false && n.status === "menunggu" && h("p", { class: "catatan" }, `Checker belum puas setelah dua revisi: ${n.catatan_checker}`),
    h("ol", { class: "papan" }, n.adegan.map((a) => h("li", {}, h("p", { class: "detik" }, `${a.detik} dtk`), h("div", {}, h("p", { class: "suara" }, a.suara || "Tanpa suara"), h("p", { class: "redup" }, a.visual)), a.teks_layar ? h("p", { class: "teks-layar" }, h("span", { class: "sembunyi" }, "Teks di layar: "), a.teks_layar) : h("span", {})))),
    h("section", {}, h("h3", {}, "Caption"), h("p", { class: "prosa" }, n.caption), h("p", { class: "redup" }, n.hashtag.join(" "))),
    h("details", {}, h("summary", {}, `${n.varian.length} versi untuk akun lain`), n.varian.map((v) => h("div", { class: "varian" }, h("h3", {}, v.hook), h("p", { class: "prosa" }, v.caption)))),
    h("details", {}, h("summary", {}, "Asal ide dan catatan Checker"), h("p", { class: "prosa" }, `${n.ide}. ${n.sudut}`), h("p", { class: "prosa" }, `Sumber: ${ASAL[n.sumber]}. ${n.bukti} `, /^https?:\/\//.test(n.link ?? "") && h("a", { href: n.link, target: "_blank", rel: "noopener noreferrer" }, "Buka sumber")), n.catatan_checker && h("p", { class: "prosa" }, `Checker: ${n.catatan_checker}`)),
    n.alasan && h("p", { class: "catatan" }, `Alasanmu: ${n.alasan}`),
    h("p", {}, h("button", { type: "button", class: "garis", onclick: () => { draf.template = "1"; draf.copy = [n.hook, ...n.varian.map((v) => v.hook)].map((t) => ({ copy_1: t })); draf.caption = `${n.caption}\n${n.hashtag.join(" ")}`; simpanDraf(); location.hash = "#/buat"; } }, `Pakai ${n.varian.length + 1} hook ini untuk video footage`)),
    ["menunggu", "disetujui", "ditolak"].includes(n.status) && h("div", { class: "keputusan" }, isian(`alasan-${n.id}`, "Alasan atau catatan, wajib kalau ditolak", alasan), h("div", { class: "aksi" }, n.status !== "disetujui" && h("button", { type: "button", class: "putus", onclick: putus("disetujui") }, "Setujui naskah"), n.status !== "ditolak" && h("button", { type: "button", class: "garis", onclick: putus("ditolak") }, "Tolak naskah")), galat));
}

export async function halamanNaskah() {
  const status = LABEL[bagian(1)] ? bagian(1) : "menunggu", d = await api(`studio/naskah?status=${status}`), j = d.jumlah;
  const KOSONG = { menunggu: ["Tidak ada naskah yang menunggu", `${j.ide} ide antre di Copywriter dan ${j.proses} naskah sedang dikerjakan. Kamu dikabari lewat Telegram kalau ada yang siap.`], disetujui: ["Belum ada naskah yang disetujui", "Naskah yang kamu setujui muncul di sini."], ditolak: ["Belum ada naskah yang ditolak", "Alasan penolakan dibaca semua agent untuk naskah berikutnya."], proses: ["Tidak ada naskah yang sedang dikerjakan", `${j.ide} ide masih antre di Copywriter.`] }[status];
  const dibuka = d.rows.some((n) => String(n.id) === bagian(2)), i = dibuka ? d.rows.findIndex((n) => String(n.id) === bagian(2)) : 0, n = d.rows[i];
  return [h("h1", {}, "Periksa naskah"), h("div", { class: "alat-halaman" }, tab("Status naskah", "naskah", status, Object.entries(LABEL).map(([k, l]) => [k, l, j[k]]))),
    n ? h("div", { class: dibuka ? "dua-panel dibuka" : "dua-panel" }, h("ol", { class: "daftar-naskah" }, d.rows.map((x, k) => h("li", {}, h("a", { href: `#/naskah/${status}/${x.id}`, "aria-current": k === i ? "true" : null }, h("strong", {}, x.hook), h("span", { class: "redup kecil" }, `${x.produk}, ${x.durasi} detik`))))), baca(n, status, (d.rows[i + 1] ?? d.rows[i - 1])?.id)) : keadaan(...KOSONG)];
}
