"""Merender rancangan HTML dari Agent Desainer menjadi PNG. Halamannya tidak bisa membuka internet dan tidak menjalankan skrip."""
import logging
import os
import re
import time
from pathlib import Path

import psycopg
from playwright.sync_api import Error, sync_playwright
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

log = logging.getLogger("desain")
DASAR = Path(os.environ.get("PRODUKSI", "/produksi"))
HURUF = Path(__file__).parent / "huruf"
UKURAN = {"feed": (1080, 1350), "kotak": (1080, 1080), "story": (1080, 1920), "banner": (1600, 800)}
FONT = {"Outfit": "outfit", "Fraunces": "fraunces", "Plus Jakarta Sans": "jakarta", "Bricolage Grotesque": "bricolage", "Caveat": "caveat", "Italiana": "italiana", "Young Serif": "youngserif"}
ALAMAT = "http://desain.lokal/"
KEPALA = ('<!doctype html><html lang="id"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="script-src \'none\'">'
          "<style>{font}*{{box-sizing:border-box;margin:0;padding:0}}html,body{{width:{w}px;height:{h}px;overflow:hidden}}body{{position:relative;font-family:Outfit}}</style></head><body>")
PERIKSA = r"""([W, H]) => {
  const salah = [], baris = [], teks = [];
  for (const img of document.images) {
    if (!img.naturalWidth) { salah.push('Gambar tidak ditemukan: ' + img.getAttribute('src')); continue; }
    const r = [img.clientWidth, img.clientHeight], fit = getComputedStyle(img).objectFit;
    if (r[0] && r[1] && fit === 'fill' && Math.abs(r[0] / r[1] / (img.naturalWidth / img.naturalHeight) - 1) > 0.03) salah.push('Foto jadi gepeng: ' + img.getAttribute('src') + '. Isi lebar atau tingginya saja, atau pakai object-fit: contain');
  }
  const jalan = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (jalan.nextNode()) {
    const n = jalan.currentNode, isi = n.textContent.trim();
    if (!isi || ['STYLE', 'SCRIPT', 'TITLE'].includes(n.parentElement.tagName)) continue;
    const s = getComputedStyle(n.parentElement);
    if (s.visibility === 'hidden' || s.display === 'none' || +s.opacity === 0) continue;
    teks.push(isi);
    const pendek = '"' + isi.slice(0, 40) + '"';
    if (parseFloat(s.fontSize) < W / 54) salah.push('Huruf terlalu kecil untuk layar HP: ' + pendek + ' (' + Math.round(parseFloat(s.fontSize)) + 'px, minimal ' + Math.ceil(W / 54) + 'px)');
    const r = document.createRange(); r.selectNodeContents(n);
    for (const k of r.getClientRects()) {
      if (k.width < 2) continue;
      if (k.left < W * 0.025 || k.top < H * 0.015 || k.right > W * 0.975 || k.bottom > H * 0.985) { salah.push('Teks keluar atau terlalu mepet tepi: ' + pendek); break; }
      baris.push([k, n.parentElement, pendek]);
    }
    // Yang dihitung hanya teksnya sendiri. Hiasan yang sengaja keluar dari bingkai tidak dianggap salah.
    const batas = r.getBoundingClientRect();
    for (let p = n.parentElement; p && p !== document.body; p = p.parentElement) {
      if (getComputedStyle(p).overflow === 'visible' || getComputedStyle(p).display === 'inline') continue;
      const k = p.getBoundingClientRect(), longgar = parseFloat(s.fontSize) * 0.2;
      if (batas.left < k.left - 3 || batas.right > k.right + 3 || batas.top < k.top - longgar || batas.bottom > k.bottom + longgar) { salah.push('Teks terpotong kotaknya: ' + pendek); break; }
    }
  }
  for (let i = 0; i < baris.length; i++) for (let j = i + 1; j < baris.length; j++) {
    const [a, x, s] = baris[i], [b, y, t] = baris[j];
    if (x === y || x.contains(y) || y.contains(x)) continue;
    const lebar = Math.min(a.right, b.right) - Math.max(a.left, b.left), tinggi = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
    if (lebar > 6 && tinggi > 0.35 * Math.min(a.height, b.height)) salah.push('Teks bertumpuk: ' + s + ' dengan ' + t);
  }
  return { salah: [...new Set(salah)].slice(0, 12), teks: teks.join(' | ').slice(0, 3000) };
}"""


def sumber(conn, path):
    """File yang boleh dibuka rancangan: foto/<nomor>, aset/<nama>, dan huruf/<nama>."""
    if m := re.fullmatch(r"foto/(\d{1,8})", path):
        x = conn.execute("select file from foto_produk where id = %s", (int(m[1]),)).fetchone()
        return x and DASAR / "foto" / x["file"]
    if m := re.fullmatch(r"aset/([\w-]{1,40})", path):
        return DASAR / "foto" / "aset" / f"{m[1]}.png"
    if m := re.fullmatch(r"huruf/([a-z]{1,20})", path):
        return HURUF / f"{m[1]}.ttf"


def render(browser, conn, html, ukuran, tujuan):
    w, h = UKURAN[ukuran]
    font = "".join(f"@font-face{{font-family:'{n}';src:url({ALAMAT}huruf/{f});font-weight:100 900}}" for n, f in FONT.items())
    ctx = browser.new_context(viewport={"width": w, "height": h}, service_workers="block")
    try:
        page = ctx.new_page()

        def layani(route):
            url = route.request.url
            if url == ALAMAT:
                return route.fulfill(content_type="text/html", body=KEPALA.format(font=font, w=w, h=h) + html + "</body></html>")
            file = sumber(conn, url[len(ALAMAT):]) if url.startswith(ALAMAT) else None
            return route.fulfill(path=file) if file and file.is_file() else route.abort()

        ctx.route("**/*", layani)
        page.goto(ALAMAT, wait_until="load", timeout=25000)
        page.evaluate("document.fonts.ready.then(() => true)")
        hasil = page.evaluate(PERIKSA, [w, h])
        page.screenshot(path=str(tujuan), timeout=25000)
        return hasil
    finally:
        ctx.close()


def kerjakan(conn, browser):
    x = conn.execute("""select g.id, g.html, p.ukuran from gambar g join permintaan_gambar p on p.id = g.permintaan_id
                        where g.status = 'render' order by g.id limit 1""").fetchone()
    if not x:
        return False
    nama = f"{x['id']}.png"
    try:
        r = render(browser, conn, x["html"], x["ukuran"], DASAR / "gambar-jadi" / nama)
        conn.execute("update gambar set status = 'coba', file = %s, masalah = %s, teks = %s where id = %s", (nama, Jsonb(r["salah"]), r["teks"], x["id"]))
    except Error as e:
        log.warning("gambar %s gagal: %s", x["id"], str(e)[:200])
        conn.execute("update gambar set status = 'gagal', masalah = %s where id = %s", (Jsonb(["Rancangan tidak bisa digambar. Sederhanakan CSS-nya."]), x["id"]))
        if not browser.is_connected():
            raise SystemExit("Browser berhenti, layanan dinyalakan ulang oleh Docker.") from None
    return True


def main():
    logging.basicConfig(level=logging.INFO)
    (DASAR / "gambar-jadi").mkdir(exist_ok=True)
    with sync_playwright() as p, psycopg.connect(os.environ["DESAIN_DATABASE_URL"], autocommit=True, row_factory=dict_row) as conn:
        browser = p.chromium.launch()
        log.info("siap")
        while True:
            if not kerjakan(conn, browser):
                time.sleep(0.7)


if __name__ == "__main__":
    main()
