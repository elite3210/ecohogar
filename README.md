# EcoHogar (Grupo E, Taller de Proyectos 2) — proyecto temporal

Web: FastAPI + PostgreSQL (bases `grupoe_db` y `grupoe_test`) + HTML/JS con Chart.js. Credenciales en `.env`.

| Tarea | Comando |
|---|---|
| Desplegar producción (127.0.0.1:8030, nginx) | `sh deploy/desplegar.sh` |
| Levantar calidad (127.0.0.1:8031, reinicia datos de prueba) | `sh deploy/calidad.sh` |
| Cargar cuenta demo desde los recibos (requiere pymupdf, httpx) | `python scripts/cargar_demo.py` |
| Pruebas | `tests/test_*.py` (pytest, base `_test`), `tests/e2e.py` (Playwright), `tests/carga.py` (Locust) |
| Informe y diapositivas (python-docx, python-pptx, pymupdf) | `python scripts/generar_pa3.py` (sobrescribe `../entregables/`) |
| Páginas del índice | convertir el .docx a PDF, `python scripts/paginas_indice.py <pdf>` y volver a generar |
| Guion de la exposición | `python scripts/generar_guion.py` (sobrescribe `../entregables/Guion_Exposicion_GrupoE.docx`) |

HTTPS, una vez creado el DNS: `certbot --nginx -d grupoe.heinzsport.com`

## Retiro al terminar el curso
1. `rm /etc/nginx/sites-enabled/grupoe.heinzsport.com.conf /etc/nginx/sites-available/grupoe.heinzsport.com.conf && nginx -t && systemctl reload nginx`
2. `certbot delete --cert-name grupoe.heinzsport.com` (si se emitió)
3. `docker rm -f grupoe-app && docker rmi grupoe-app`
4. En PostgreSQL: borrar `grupoe_db`, `grupoe_test` y el rol `grupoe_app`. Borrar el registro DNS.
