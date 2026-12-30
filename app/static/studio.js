// Kerangka Studio: menu, tema, dan pintu masuk. Isi tiap halaman ada di berkasnya sendiri.
import { angka, dasar, h, ikon, isian, kirim, masuk, mulai, tampilkan } from "./inti.js";
import { halamanAnimasi } from "./animasi.js";
import { halamanBahan } from "./bahan.js";
import { halamanBeranda } from "./beranda.js";
import { halamanBuat } from "./buat.js";
import { halamanNaskah } from "./naskah.js";
import { halamanHasil } from "./periksa.js";
import { halamanEvaluasi, halamanGambar, halamanJadwal } from "./terbit.js";

const HALAMAN = {
  beranda: { judul: "Beranda", buka: halamanBeranda }, buat: { judul: "Video footage", buka: halamanBuat }, animasi: { judul: "Video animasi", buka: halamanAnimasi }, gambar: { judul: "Gambar", buka: halamanGambar },
  hasil: { judul: "Periksa video", buka: halamanHasil }, naskah: { judul: "Periksa naskah", buka: halamanNaskah }, jadwal: { judul: "Jadwal", buka: halamanJadwal }, evaluasi: { judul: "Evaluasi", buka: halamanEvaluasi }, bahan: { judul: "Bahan footage", buka: halamanBahan },
};
const GRUP = [["", "beranda", ["beranda"]], ["Buat", "footage", ["buat", "animasi", "gambar"]], ["Periksa", "hasil", ["hasil", "naskah"]], ["Terbit", "jadwal", ["jadwal", "evaluasi"]], ["Stok", "bahan", ["bahan"]]];
const NAMA = { beranda: "Beranda", buat: "Footage", animasi: "Animasi", gambar: "Gambar", hasil: "Video", naskah: "Naskah", jadwal: "Jadwal", evaluasi: "Evaluasi", bahan: "Bahan footage" }, GAMBAR_IKON = { buat: "footage" };
const menu = document.getElementById("menu"), bawah = document.getElementById("menu-bawah"), sub = document.getElementById("menu-sub"), isi = document.getElementById("isi");

const jumlah = (k) => dasar.awal?.menunggu?.[k] ?? 0;
const tanda = (n) => n > 0 && h("span", { class: "tanda" }, angka(n), h("span", { class: "sembunyi" }, " menunggu keputusanmu"));
function pindah(kini) {
  menu.replaceChildren(...GRUP.map(([judul, , daftar]) => h("div", { class: "grup" }, judul && h("p", {}, judul),
    daftar.map((k) => h("a", { href: `#/${k}`, "aria-current": k === kini ? "page" : null }, ikon(GAMBAR_IKON[k] ?? k), h("span", {}, NAMA[k]), tanda(jumlah(k)))))));
  bawah.replaceChildren(...GRUP.map(([judul, gambar, daftar]) => h("a", { href: `#/${daftar[0]}`, "aria-current": daftar.includes(kini) ? "page" : null }, ikon(gambar), h("span", {}, judul || "Beranda"), judul && tanda(daftar.reduce((a, k) => a + jumlah(k), 0)))));
  const grup = GRUP.find(([, , d]) => d.includes(kini))[2];
  sub.hidden = grup.length < 2;
  sub.replaceChildren(...(grup.length < 2 ? [] : grup.map((k) => h("a", { href: `#/${k}`, "aria-current": k === kini ? "page" : null }, NAMA[k], tanda(jumlah(k))))));
}

function pintu() {
  document.querySelectorAll("dialog").forEach((d) => d.close());
  document.body.classList.remove("sudah-masuk");
  document.title = "Masuk, Studio Konten";
  const galat = h("p", { class: "salah", role: "alert" }), sandi = h("input", { type: "password", name: "password", autocomplete: "current-password", required: true });
  isi.replaceChildren(h("div", { class: "pintu" }, h("div", { class: "pintu-strip" }, h("img", { src: "/static/logo-emas.webp", alt: "B Erl Cosmetics", width: "195", height: "93" })), h("form", { class: "formulir", onsubmit: async (e) => {
    e.preventDefault();
    galat.textContent = "";
    try { await kirim("login", { password: sandi.value }); await tampilkan(); } catch (x) { galat.textContent = x.message; sandi.select(); }
  } }, h("h1", {}, "Masuk ke Studio Konten"), isian("sandi", "Password", sandi), h("button", {}, "Masuk"), galat, h("p", { class: "redup kecil" }, "Kamu tetap masuk selama 7 hari di browser ini."))));
  sandi.focus();
}

const akar = document.documentElement;
function namaiTema() {
  const gelap = akar.dataset.theme === "dark";
  document.querySelector('meta[name="theme-color"]').content = gelap ? "#181115" : "#ffffff";
  document.querySelectorAll(".tema").forEach((b) => b.replaceChildren(ikon(gelap ? "terang" : "gelap"), h("span", {}, gelap ? "Mode terang" : "Mode gelap")));
}
document.querySelectorAll(".tema").forEach((b) => b.addEventListener("click", () => { akar.dataset.theme = akar.dataset.theme === "dark" ? "light" : "dark"; localStorage.setItem("theme", akar.dataset.theme); namaiTema(); }));
document.querySelectorAll(".keluar").forEach((b) => { b.replaceChildren(ikon("keluar"), h("span", {}, "Keluar")); b.addEventListener("click", async () => { await kirim("logout", {}).catch(() => {}); masuk(); }); });
namaiTema();
mulai(HALAMAN, { masuk: pintu, pindah });
