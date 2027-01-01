#!/bin/bash
# Semua tes berjalan di project Docker sementara "berl-studio-uji" dengan database sendiri, lalu dihapus. Layanan asli tidak tersentuh.
cd "$(dirname "$0")/.." || exit 1
DC="sudo --preserve-env=ADMIN_DATABASE_URL docker compose -p berl-studio-uji"; L=$(mktemp -d)
trap '$DC down -v --remove-orphans >/dev/null 2>&1; rm -r "$L"' EXIT
$DC build -q studio siapkan konten video desain && $DC up -d --wait db >/dev/null 2>&1 && $DC run --rm -T siapkan || exit 1
# Tes Studio mengosongkan tabel, jadi memakai salinan sendiri.
$DC exec -T db createdb -U berl -T studio studio_uji || exit 1; $DC exec -T db createdb -U berl -T studio studio_uji2 || exit 1; $DC exec -T db createdb -U berl -T studio studio_uji3 || exit 1; $DC exec -T db createdb -U berl -T studio studio_uji4 || exit 1
u() { $DC run --rm --no-deps -T -u root -e TELEGRAM_BOT_TOKEN= -e PRODUKSI=/tmp/produksi -v "$PWD/tests:/srv/tests:ro" "$@"; }
P="pip install -q pytest httpx 2>/dev/null; mkdir -p /tmp/produksi; python -m pytest -q -p no:cacheprovider -W ignore"
# Tanpa argumen semua kelompok jalan. Dengan nama kelompok, hanya itu: tests/jalankan.sh terbit agen
PILIH=${*:-video cerita skill konten studio animasi terbit otomatis agen}
j() { n=$1; shift; case " $PILIH " in *" $n "*) ;; *) return;; esac; u "$@" > "$L/$n" 2>&1; echo $? > "$L/$n.kode"; }
j video video sh -c "$P tests/test_video.py" &
j cerita video sh -c "$P tests/test_cerita.py" &
j skill konten sh -c "$P tests/test_tiktok_skill.py" &
j konten konten sh -c "echo '127.0.0.1 konten' > /etc/hosts; python -m app.konten > /tmp/log 2>&1 & sleep 4; $P tests/test_konten.py" &
A=$(sed -n 's/^DB_PASSWORD=//p' .env)
ADMIN_DATABASE_URL="postgresql://berl:$A@db/studio_uji" j studio -e ADMIN_DATABASE_URL studio sh -c "export DATABASE_URL=\$(echo \$DATABASE_URL | sed 's#/studio\$#/studio_uji#'); $P tests/test_studio.py" &
ADMIN_DATABASE_URL="postgresql://berl:$A@db/studio_uji2" j animasi -e ADMIN_DATABASE_URL studio sh -c "export DATABASE_URL=\$(echo \$DATABASE_URL | sed 's#/studio\$#/studio_uji2#'); $P tests/test_animasi.py" &
# Terbit memakai studio_uji3. Agennya memakai database utama project uji, dengan mesin gambar sungguhan yang menulis ke folder sementara.
ADMIN_DATABASE_URL="postgresql://berl:$A@db/studio_uji3" j terbit -e ADMIN_DATABASE_URL studio sh -c "export DATABASE_URL=\$(echo \$DATABASE_URL | sed 's#/studio\$#/studio_uji3#'); $P tests/test_terbit.py" &
ADMIN_DATABASE_URL="postgresql://berl:$A@db/studio_uji4" j otomatis -e ADMIN_DATABASE_URL studio sh -c "export DATABASE_URL=\$(echo \$DATABASE_URL | sed 's#/studio\$#/studio_uji4#'); $P tests/test_otomatis.py" &
mkdir -p "$L/gambar-jadi" "$L/foto"; chmod 777 "$L" "$L/gambar-jadi"
( $DC run -d --rm --no-deps --name uji-desain -v "$L/gambar-jadi:/produksi/gambar-jadi" desain >/dev/null 2>&1
ADMIN_DATABASE_URL="postgresql://berl:$A@db/studio" j agen -e ADMIN_DATABASE_URL -e PRODUKSI=/uji -v "$L/gambar-jadi:/uji/gambar-jadi" konten sh -c "echo '127.0.0.1 konten' > /etc/hosts; python -m app.konten > /tmp/log 2>&1 & sleep 5; $P tests/test_agen_terbit.py || { tail -20 /tmp/log; exit 1; }"
sudo docker rm -f uji-desain >/dev/null 2>&1 ) &
wait; gagal=0
for n in $PILIH; do echo "$n: $(grep -E "passed|failed|error" "$L/$n" | tail -1)"; [ "$(cat "$L/$n.kode")" = 0 ] || { gagal=1; tail -${BARIS:-40} "$L/$n"; }; done
exit $gagal
