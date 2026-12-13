#!/bin/sh
# Entorno de calidad (base grupoe_test, datos reiniciados). Se apaga al terminar las pruebas.
set -e
cd "$(dirname "$0")/.."
T=$(grep '^TEST_DATABASE_URL=' .env | cut -d= -f2-)
docker rm -f grupoe-qa 2>/dev/null || true
docker run --rm --env-file .env -e DATABASE_URL="$T" grupoe-app python -c 'from backend import db
with db.pool().connection() as c: c.execute("DROP TABLE IF EXISTS encuesta,recibo,recomendacion,preferencia,alerta,meta_consumo,tarifa,lectura,medidor,hogar,sesion,usuario CASCADE")'
docker run -d --name grupoe-qa --env-file .env -e DATABASE_URL="$T" --memory 384m --cpus 0.7 -p 127.0.0.1:8031:8000 grupoe-app >/dev/null
for i in $(seq 1 30); do curl -sf http://127.0.0.1:8031/api/salud >/dev/null && exit 0; sleep 1; done; exit 1
