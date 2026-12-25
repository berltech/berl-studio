#!/bin/bash
# Semua tes berjalan di project Docker sementara "berl-studio-uji" dengan database sendiri, lalu dihapus. Layanan asli tidak tersentuh.
cd "$(dirname "$0")/.." || exit 1
DC="sudo --preserve-env=ADMIN_DATABASE_URL docker compose -p berl-studio-uji"; L=$(mktemp -d)
trap '$DC down -v --remove-orphans >/dev/null 2>&1; rm -r "$L"' EXIT
$DC build -q studio siapkan konten video && $DC up -d --wait db >/dev/null 2>&1 && $DC run --rm -T siapkan || exit 1
# Tes Studio mengosongkan tabel, jadi memakai salinan sendiri.
$DC exec -T db createdb -U berl -T studio studio_uji || exit 1
u() { $DC run --rm --no-deps -T -u root -e TELEGRAM_BOT_TOKEN= -e PRODUKSI=/tmp/produksi -v "$PWD/tests:/srv/tests:ro" "$@"; }
P="pip install -q pytest httpx 2>/dev/null; mkdir -p /tmp/produksi; python -m pytest -q -p no:cacheprovider -W ignore"
j() { n=$1; shift; u "$@" > "$L/$n" 2>&1; echo $? > "$L/$n.kode"; }
j video video sh -c "$P tests/test_video.py" &
j konten konten sh -c "echo '127.0.0.1 konten' > /etc/hosts; python -m app.konten > /tmp/log 2>&1 & sleep 4; $P tests/test_konten.py" &
A=$(sed -n 's/^DB_PASSWORD=//p' .env)
ADMIN_DATABASE_URL="postgresql://berl:$A@db/studio_uji" j studio -e ADMIN_DATABASE_URL studio sh -c "export DATABASE_URL=\$(echo \$DATABASE_URL | sed 's#/studio\$#/studio_uji#'); $P tests/test_studio.py" &
wait; gagal=0
for n in video konten studio; do echo "$n: $(tail -1 "$L/$n")"; [ "$(cat "$L/$n.kode")" = 0 ] || { gagal=1; tail -40 "$L/$n"; }; done
exit $gagal
