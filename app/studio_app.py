"""Studio Konten sebagai aplikasi sendiri: login, halaman, dan API-nya."""
import hmac
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel
from starlette.middleware.sessions import SessionMiddleware

from .animasi import buat_pabrik, buat_router as router_animasi
from .pecah import expand
from .studio import buat_router
from .terbit import buat_router as router_terbit

STATIS = Path(__file__).parent / "static"
pool = ConnectionPool(os.environ["DATABASE_URL"], min_size=1, max_size=8, open=False, kwargs={"row_factory": dict_row})


@asynccontextmanager
async def lifespan(_):
    pool.open(wait=True, timeout=60)
    yield
    pool.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def jaga(request: Request, call_next):
    path = request.url.path
    # Pekerja animasi memakai token sendiri dan hanya bisa membuka alamat pabrik.
    if path.startswith("/api/pabrik/"):
        if not hmac.compare_digest(request.headers.get("x-pabrik", "").encode(), os.environ["PABRIK_TOKEN"].encode()):
            return JSONResponse({"detail": "Ditolak."}, 401)
        return await call_next(request)
    if path.startswith("/api/") and path != "/api/login" and not request.session.get("studio"):
        return JSONResponse({"detail": "Sesi berakhir. Masuk lagi."}, 401)
    if request.method != "GET":
        origin = request.headers.get("origin")
        if origin and origin.split("://", 1)[-1] != request.headers.get("host"):
            return JSONResponse({"detail": "Permintaan ditolak."}, 403)
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data: blob:; frame-ancestors 'none'; base-uri 'none'"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers.setdefault("Cache-Control", "no-store" if path.startswith("/api/") else "no-cache")
    return response


# Nama cookie berbeda dari dashboard performa, karena browser membagi cookie antar port di alamat yang sama.
app.add_middleware(SessionMiddleware, secret_key=os.environ["SESSION_SECRET"], session_cookie="studio", same_site="strict", max_age=7 * 86400)


def db():
    with pool.connection() as conn:
        yield conn


class Masuk(BaseModel):
    password: str


gagal: list[float] = []


@app.post("/api/login")
def masuk(body: Masuk, request: Request):
    now = time.monotonic()
    gagal[:] = [t for t in gagal if now - t < 300]
    if len(gagal) >= 10:
        raise HTTPException(429, "Terlalu banyak percobaan. Coba lagi 5 menit lagi.")
    if not hmac.compare_digest(body.password.encode(), os.environ["APP_PASSWORD"].encode()):
        gagal.append(now)
        raise HTTPException(401, "Password salah.")
    request.session["studio"] = True
    return {"ok": True}


@app.post("/api/logout")
def keluar(request: Request):
    request.session.clear()
    return {"ok": True}


app.include_router(buat_router(db, expand))
app.include_router(router_animasi(db))
app.include_router(buat_pabrik(db))
app.include_router(router_terbit(db))


@app.get("/api/studio/video/{item}")
def video(item: int, unduh: bool = False):
    with pool.connection() as conn:
        row = conn.execute("select file, akun from video where id = %s and file is not null", (item,)).fetchone()
    path = row and Path(os.environ.get("PRODUKSI", "/produksi")) / "hasil" / row["file"]
    if not path or not path.is_file():
        raise HTTPException(404, "File video tidak ada.")
    return FileResponse(path, media_type="video/mp4", filename=f"{row['akun']}-{item}.mp4", content_disposition_type="attachment" if unduh else "inline")


@app.get("/api/studio/video/{item}/sampul")
def sampul(item: int):
    with pool.connection() as conn:
        row = conn.execute("select file from video where id = %s and file is not null", (item,)).fetchone()
    path = row and (Path(os.environ.get("PRODUKSI", "/produksi")) / "hasil" / row["file"]).with_suffix(".jpg")
    if not path or not path.is_file():
        raise HTTPException(404, "Sampul tidak ada.")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@app.get("/")
def halaman():
    return FileResponse(STATIS / "studio.html")


app.mount("/static", StaticFiles(directory=STATIS))
