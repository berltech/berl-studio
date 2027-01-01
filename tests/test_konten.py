import asyncio
import json
import os
import urllib.error
import urllib.request

import psycopg
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

B = "http://konten:8000"
T = {a: {"Authorization": f"Bearer {os.environ[a.upper() + '_TOKEN']}"} for a in ("riset", "copywriter", "checker")}
SQL = os.environ["KONTEN_DATABASE_URL"]


def call(agent, name, token=None, **args):
    async def go():
        async with streamablehttp_client(f"{B}/{agent}/mcp", headers=T[token or agent]) as (r, w, _), ClientSession(r, w) as s:
            await s.initialize()
            return [t.name for t in (await s.list_tools()).tools], await s.call_tool(name, args)
    names, out = asyncio.run(go())
    return names, out.isError, out.content[0].text if out.content else ""


def tugas(agent):
    return json.load(urllib.request.urlopen(urllib.request.Request(f"{B}/{agent}/tugas", b"", T[agent])))["tugas"]


def naskah(**k):
    return {"produk": "UJI serum", "topik": "uji", "platform": "tiktok", "format": "footage", "kerkun": True, "hook": "UJI hook satu",
            "adegan": [{"detik": "0-3", "visual": "wajah", "suara": "Halo"}, {"detik": "3-15", "visual": "produk"}], "caption": "UJI caption",
            "hashtag": ["berl"], "varian": [{"hook": "UJI hook dua", "caption": "a"}, {"hook": "UJI hook tiga", "caption": "b"}], **k}


IDE = dict(brand="UJI", judul="UJI ide pertama untuk tes", sudut="Sudut yang cukup panjang untuk tes", sumber="umum", bukti="Bukti yang cukup panjang untuk tes")


def test_each_agent_sees_only_its_tools():
    assert set(call("riset", "daftar_ide_terakhir")[0]) == {"tren_google_indonesia", "hasil_konten_sebelumnya", "daftar_ide_terakhir", "simpan_ide", "video_menonjol", "nilai_hook"}
    with pytest.raises(BaseException):
        call("checker", "beri_hasil", token="copywriter", naskah_id=1, hasil="lolos", temuan="xxxxx")
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(f"{B}/copywriter/tugas", b"")


def test_trends():
    _, err, text = call("riset", "tren_google_indonesia")
    assert not err and "trafik" in text


def test_full_flow_with_limits():
    assert call("riset", "simpan_ide", **{**IDE, "sumber": "viral"})[1]
    assert not call("riset", "simpan_ide", **IDE)[1]
    assert call("riset", "simpan_ide", **{**IDE, "judul": "UJI ide pertama untuk tes!"})[1]
    t = tugas("copywriter")
    assert t["jenis"] == "baru" and t["ide"]["brand"] == "UJI"
    i = t["ide"]["id"]
    for bad in (naskah(caption="ada \u2014 pisah"), naskah(adegan=[{"detik": "0-3", "visual": "x"}]), naskah(adegan=[{"detik": "0-3", "visual": "x"}, {"detik": "5-20", "visual": "x"}]),
                naskah(varian=[{"hook": "UJI hook satu", "caption": "a"}, {"hook": "b", "caption": "b"}])):
        assert call("copywriter", "simpan_naskah", ide_id=i, naskah=bad)[1]
    _, err, text = call("copywriter", "simpan_naskah", ide_id=i, naskah=naskah())
    assert not err, text
    n = json.loads(text)["naskah"]
    for putaran in range(2):
        c = tugas("checker")
        assert c["naskah"]["id"] == n and c["putaran_revisi"] == putaran
        assert '"revisi"' in call("checker", "beri_hasil", naskah_id=n, hasil="revisi", temuan="UJI perbaiki hook")[2]
        r = tugas("copywriter")
        assert r["jenis"] == "revisi" and r["naskah_id"] == n
        assert not call("copywriter", "kirim_revisi", naskah_id=n, naskah=naskah(hook=f"UJI hook baru {putaran}"))[1]
    assert tugas("checker")
    assert '"menunggu"' in call("checker", "beri_hasil", naskah_id=n, hasil="revisi", temuan="UJI masih kurang")[2]
    assert tugas("checker") is None


def test_stuck_work_stops():
    assert not call("riset", "simpan_ide", **{**IDE, "judul": "UJI judul lain sama sekali"})[1]
    assert [bool(tugas("copywriter")) for _ in range(4)] == [True, True, True, False]


@pytest.mark.parametrize("sql", ["select * from video", "update naskah set alasan = 'x'", "delete from naskah", "update ide set judul = 'x'", "update naskah set diputuskan = now()"])
def test_database_account_is_limited(sql):
    with psycopg.connect(SQL) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
        c.execute(sql)
