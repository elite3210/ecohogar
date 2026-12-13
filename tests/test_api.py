"""Pruebas de integración (API + PostgreSQL): dos escenarios por historia. Solo contra una base *_test."""
import io
import os

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader, PdfWriter

URL = os.environ.get("TEST_DATABASE_URL", "")
if not URL.endswith("_test"):
    raise SystemExit("TEST_DATABASE_URL debe apuntar a una base terminada en _test")
os.environ.update(DATABASE_URL=URL, ADMIN_EMAIL="admin@prueba.pe", ADMIN_PASSWORD="ClaveAdmin1")

from backend import db  # noqa: E402
from backend.main import app  # noqa: E402

TABLAS = "encuesta,recibo,recomendacion,preferencia,alerta,meta_consumo,tarifa,lectura,medidor,hogar,sesion,usuario"


@pytest.fixture(scope="module", autouse=True)
def base_limpia():
    with db.pool().connection() as c:
        c.execute(f"DROP TABLE IF EXISTS {TABLAS} CASCADE")
    with TestClient(app):
        yield


def cliente():
    return TestClient(app, headers={"X-Requested-With": "app"})


@pytest.fixture(scope="module")
def ana():
    c = cliente()
    assert c.post("/api/registro", json={"nombre": "Ana Prueba", "correo": "ana@prueba.pe", "clave": "ClaveAna123"}).status_code == 201
    return c


@pytest.fixture(scope="module")
def beto():
    c = cliente()
    assert c.post("/api/registro", json={"nombre": "Beto Prueba", "correo": "beto@prueba.pe", "clave": "ClaveBeto123"}).status_code == 201
    return c


@pytest.fixture(scope="module")
def admin():
    c = cliente()
    assert c.post("/api/ingreso", json={"correo": "admin@prueba.pe", "clave": "ClaveAdmin1"}).status_code == 200
    return c


def lectura(c, fecha, valor, servicio="electricidad"):
    return c.post("/api/lecturas", json={"servicio": servicio, "fecha": fecha, "valor": valor})


def test_hu01_e1_registro_e_ingreso(ana):
    c = cliente()
    assert c.post("/api/ingreso", json={"correo": "ana@prueba.pe", "clave": "ClaveAna123"}).status_code == 200
    assert c.get("/api/yo").json()["rol"] == "usuario"
    c.post("/api/salir")
    assert c.get("/api/panel").status_code == 401


def test_hu01_e2_credenciales_incorrectas(ana):
    c = cliente()
    assert c.post("/api/ingreso", json={"correo": "ana@prueba.pe", "clave": "mala12345"}).status_code == 401
    assert c.post("/api/ingreso", json={"correo": "ana@prueba.pe", "clave": ""}).json()["campo"] == "clave"
    assert c.get("/api/panel").status_code == 401


def test_hu02_e1_agua_valida(ana):
    r = lectura(ana, "2026-09-01", 100, "agua")
    assert r.status_code == 201 and r.json()["unidad"] == "m³"
    assert len(ana.get("/api/lecturas?servicio=agua").json()["lecturas"]) == 1


@pytest.mark.parametrize("fecha,valor", [("2026-09-02", -5), ("2026-09-02", "abc"), ("", 10), ("2026-09-02", "")])
def test_hu02_e2_agua_invalida(ana, fecha, valor):
    r = lectura(ana, fecha, valor, "agua")
    assert r.status_code == 422 and r.json()["campo"] in ("fecha", "valor")


def test_hu03_e1_electricidad_valida(ana):
    for f, v in (("2026-08-01", 1000), ("2026-09-01", 1100), ("2026-10-01", 1250)):
        assert lectura(ana, f, v).status_code == 201
    assert ana.get("/api/lecturas?servicio=electricidad").json()["unidad"] == "kWh"


def test_hu03_e2_electricidad_invalida(ana):
    assert lectura(ana, "", 1300).status_code == 422
    assert lectura(ana, "2026-11-15", 1200).json()["campo"] == "valor"   # menor que la anterior
    assert lectura(ana, "2026-10-01", 1300).json()["campo"] == "fecha"   # duplicada


def test_hu04_e1_panel_separado(ana):
    p = ana.get("/api/panel").json()
    assert p["electricidad"]["meses"] == {"2026-09": 100, "2026-10": 150}


def test_hu04_e2_servicio_sin_lecturas(beto):
    p = beto.get("/api/panel").json()
    assert p["agua"]["lecturas"] == 0 and p["agua"]["meses"] == {}


def test_hu05_e1_filtro(ana):
    ls = ana.get("/api/lecturas?servicio=electricidad&desde=2026-09-01&hasta=2026-09-30").json()["lecturas"]
    assert [l["fecha"] for l in ls] == ["2026-09-01"] and ls[0]["consumo"] == 100


def test_hu05_e2_rango_invalido_o_vacio(ana):
    assert ana.get("/api/lecturas?servicio=electricidad&desde=2026-10-01&hasta=2026-09-01").status_code == 422
    assert ana.get("/api/lecturas?servicio=electricidad&desde=2025-01-01&hasta=2025-02-01").json()["lecturas"] == []


def test_hu06_e1_costo(ana):
    ana.post("/api/tarifas", json={"servicio": "electricidad", "vigencia_desde": "2026-01-01", "valor_unitario": 0.6, "cargo_fijo": 10, "igv": 18})
    r = ana.get("/api/costo?periodo=2026-10").json()
    luz = [s for s in r["servicios"] if s["servicio"] == "electricidad"][0]
    assert luz["importe"] == pytest.approx((150 * 0.6 + 10) * 1.18, abs=0.01) and r["total"] == luz["importe"]


def test_hu06_e2_sin_tarifa(ana):
    lectura(ana, "2026-10-01", 110, "agua")
    agua = [s for s in ana.get("/api/costo?periodo=2026-10").json()["servicios"] if s["servicio"] == "agua"][0]
    assert agua["importe"] is None and "tarifa" in agua["mensaje"]


def test_hu07_e1_supera_umbral(ana):
    ana.put("/api/umbrales/electricidad", json={"limite": 160})
    r = lectura(ana, "2026-11-01", 1450)
    assert "supera" in r.json()["alerta"]


def test_hu07_e2_dentro_del_rango(beto):
    beto.put("/api/umbrales/electricidad", json={"limite": 100})
    lectura(beto, "2026-09-01", 10)
    assert lectura(beto, "2026-10-01", 110).json()["alerta"] is None   # igual al límite
    assert beto.get("/api/alertas").json()["alertas"] == []


def test_hu08_e1_recomendacion_por_incremento(ana):
    luz = ana.get("/api/recomendaciones").json()[1]
    assert luz["servicio"] == "electricidad" and luz["condicion"] == "incremento"


def test_hu08_e2_consejos_generales(beto):
    assert all(x["condicion"] == "general" for x in beto.get("/api/recomendaciones").json())


def test_hu09_e1_editar(ana):
    ult = ana.get("/api/lecturas?servicio=electricidad").json()["lecturas"][-1]
    r = ana.put(f"/api/lecturas/{ult['id_lectura']}", json={"fecha": ult["fecha"], "valor": 1350})
    assert r.status_code == 200 and r.json()["consumo_periodo"] == 100 and r.json()["alerta"] is None


def test_hu09_e2_editar_invalida_o_ajena(ana, beto):
    ult = ana.get("/api/lecturas?servicio=electricidad").json()["lecturas"][-1]
    assert ana.put(f"/api/lecturas/{ult['id_lectura']}", json={"fecha": ult["fecha"], "valor": 1}).status_code == 422
    assert beto.put(f"/api/lecturas/{ult['id_lectura']}", json={"fecha": ult["fecha"], "valor": 9999}).status_code == 404
    assert ana.get("/api/lecturas?servicio=electricidad").json()["lecturas"][-1]["valor"] == 1350


def test_hu10_e1_resumen(admin):
    r = admin.get("/api/admin/resumen?desde=2026-01-01&hasta=2026-11-28").json()
    assert r["activos"] == 2 and r["registros"] > 0 and "correo" not in str(r)


def test_hu10_e2_sin_rol(ana):
    assert ana.get("/api/admin/resumen?desde=2026-01-01&hasta=2026-11-28").status_code == 403


PERIODOS = "inicio_desde=2026-09-01&inicio_hasta=2026-09-30&fin_desde=2026-10-01&fin_hasta=2026-10-31"


def test_hu11_e1_comparacion(admin):
    f = admin.get("/api/admin/comparacion?" + PERIODOS).json()
    assert any(x["suficiente"] and x["variacion"] == 50 for x in f)


def test_hu11_e2_datos_insuficientes(admin):
    f = admin.get("/api/admin/comparacion?" + PERIODOS).json()
    assert any(not x["suficiente"] and x["variacion"] is None for x in f)


def test_hu12_e1_encuesta(ana, admin):
    assert ana.post("/api/encuesta", json={"respuestas": [5, 4, 4, 5, 4]}).status_code == 201
    assert admin.get("/api/admin/satisfaccion").json()["satisfaccion"] == 100


def test_hu12_e2_incompleta_o_duplicada(ana, beto, admin):
    assert beto.post("/api/encuesta", json={"respuestas": [5, 4]}).status_code == 422
    assert ana.post("/api/encuesta", json={"respuestas": [1, 1, 1, 1, 1]}).status_code == 409
    assert admin.get("/api/admin/satisfaccion").json()["respuestas"] == 1


def test_hu13_e1_acceso_por_rol(admin, ana):
    assert admin.get("/api/admin/satisfaccion").status_code == 200
    assert admin.get("/api/panel").status_code == 403
    assert ana.get("/api/panel").status_code == 200


def test_hu13_e2_no_autorizado(ana):
    assert cliente().get("/api/lecturas?servicio=agua").status_code == 401
    assert TestClient(app).post("/api/ingreso", json={}).status_code == 403   # sin cabecera anti-CSRF
    assert ana.get("/api/admin/comparacion?" + PERIODOS).status_code == 403


def pdf(paginas):
    w = PdfWriter()
    for _ in range(paginas):
        w.add_blank_page(200, 300)
    b = io.BytesIO()
    w.write(b)
    return b.getvalue()


def test_hu17_recibo_solo_primera_hoja_y_privado(ana, beto):
    datos = {"servicio": "electricidad", "periodo": "2026-10", "importe": "100"}
    assert ana.post("/api/recibos", data=datos, files={"archivo": ("r.pdf", pdf(2), "application/pdf")}).status_code == 201
    i = ana.get("/api/recibos").json()[0]["id_recibo"]
    assert len(PdfReader(io.BytesIO(ana.get(f"/api/recibos/{i}/pdf").content)).pages) == 1
    assert beto.get(f"/api/recibos/{i}/pdf").status_code == 404
    assert ana.post("/api/recibos", data=datos, files={"archivo": ("r.pdf", b"hola", "application/pdf")}).status_code == 422


def test_hu17_un_solo_recibo_por_mes_editar_y_eliminar(ana, beto):
    def subir(periodo):
        return ana.post("/api/recibos", data={"servicio": "agua", "periodo": periodo},
                        files={"archivo": ("r.pdf", pdf(1), "application/pdf")})

    def mios():
        return {r["periodo"]: r["id_recibo"] for r in ana.get("/api/recibos").json() if r["servicio"] == "agua"}

    assert subir("2026-01").status_code == 201 and subir("2026-02").status_code == 201
    assert subir("2026-01").json()["campo"] == "periodo"                    # no reemplaza en silencio
    assert subir("2026-13").status_code == 422
    i = mios()["2026-01"]
    assert ana.put(f"/api/recibos/{i}", json={"periodo": "2026-02"}).status_code == 422   # mes ocupado
    assert beto.put(f"/api/recibos/{i}", json={"periodo": "2026-10"}).status_code == 404
    assert beto.delete(f"/api/recibos/{i}").status_code == 404
    assert ana.put(f"/api/recibos/{i}", json={"periodo": "2026-10", "importe": "55.5"}).status_code == 200
    assert set(mios()) == {"2026-02", "2026-10"} and mios()["2026-10"] == i
    assert ana.delete(f"/api/recibos/{i}").status_code == 200
    assert set(mios()) == {"2026-02"} and subir("2026-10").status_code == 201


def test_hu16_e1_proyeccion_y_tarifas(ana):
    r = ana.get("/api/proyeccion").json()["electricidad"]
    assert r["proyeccion"]["siguiente"] > max(r["meses"]) and r["proyeccion"]["consumo"] >= 0
    assert r["proyeccion"]["importe"] > 0 and any(t["precio"] == 0.6 for t in r["precios"])
    assert ana.get("/api/proyeccion?modelo=movil").status_code == 200
    assert ana.get("/api/proyeccion?modelo=cuadratica").status_code == 422
    assert ana.get("/api/proyeccion?modelo=otro").status_code == 422


def test_hu16_e2_datos_insuficientes(beto, admin):
    r = beto.get("/api/proyeccion").json()
    assert r["electricidad"]["proyeccion"] is None and r["agua"]["precios"] == []
    assert admin.get("/api/proyeccion").status_code == 403


def test_hu18_avance_proyecta_sin_alterar_consumo():
    c = cliente()
    c.post("/api/registro", json={"nombre": "Ava Prueba", "correo": "ava@prueba.pe", "clave": "ClaveAva123"})

    def enviar(fecha, valor, clase, **extra):
        return c.post("/api/lecturas", json={"servicio": "electricidad", "fecha": fecha, "valor": valor, "clase": clase, **extra})

    assert enviar("2026-10-01", 150, "avance").json()["campo"] == "clase"      # sin recibo previo
    assert enviar("2026-09-01", 100, "recibo").status_code == 201
    assert enviar("2026-10-01", 200, "recibo").status_code == 201
    c.put("/api/umbrales/electricidad", json={"limite": 110})
    assert enviar("2026-09-15", 150, "avance").json()["campo"] == "fecha"      # anterior al último recibo
    assert enviar("2026-10-11", 150, "avance").json()["campo"] == "valor"      # el medidor no retrocede
    assert enviar("2026-10-11", 260, "otro").json()["campo"] == "clase"
    r = enviar("2026-10-11", 260, "avance").json()
    assert r["alerta"] is None and r["avance"]["consumido"] == 60 and r["avance"]["dias"] == 10
    p = c.get("/api/panel").json()["electricidad"]
    assert p["meses"] == {"2026-10": 100} and p["lecturas"] == 2
    assert c.get("/api/alertas").json()["alertas"] == []
    h = c.get("/api/lecturas?servicio=electricidad&desde=2026-09-01&hasta=2026-09-30").json()
    assert h["avance"]["valor"] == 260 and h["ultimo_recibo"]["valor"] == 200    # no dependen del filtro
    assert c.get("/api/proyeccion").json()["electricidad"]["avance"]["consumo"] > 60
    # actualizar la misma fila
    r = c.put(f"/api/lecturas/{r['id_lectura']}", json={"fecha": "2026-11-02", "valor": 320, "clase": "avance"})
    assert r.status_code == 200 and r.json()["avance"]["dias"] == 32
    # un avance exagerado no bloquea la lectura oficial; la del mismo día lo sustituye
    assert enviar("2026-11-02", 300, "recibo").status_code == 201
    h = c.get("/api/lecturas?servicio=electricidad").json()
    assert h["avance"] is None and [l["clase"] for l in h["lecturas"]] == ["recibo"] * 3
    assert enviar("2026-11-02", 310, "avance").json()["campo"] == "fecha"


def test_un_recibo_por_mes_y_eliminar_avance():
    c, otro = cliente(), cliente()
    c.post("/api/registro", json={"nombre": "Rita Prueba", "correo": "rita@prueba.pe", "clave": "ClaveRita123"})
    otro.post("/api/registro", json={"nombre": "Otto Prueba", "correo": "otto@prueba.pe", "clave": "ClaveOtto123"})

    def enviar(fecha, valor, clase="recibo", servicio="electricidad"):
        return c.post("/api/lecturas", json={"servicio": servicio, "fecha": fecha, "valor": valor, "clase": clase})

    def lecturas():
        return c.get("/api/lecturas?servicio=electricidad").json()["lecturas"]

    sep = enviar("2026-09-06", 100).json()["id_lectura"]
    octubre = enviar("2026-10-06", 200).json()["id_lectura"]
    r = enviar("2026-10-19", 900)
    assert r.status_code == 422 and r.json()["campo"] == "fecha" and "10/2026" in r.json()["detail"]
    assert enviar("2026-10-01", 150).status_code == 422                        # antes o después en el mismo mes
    assert enviar("2026-10-19", 5, servicio="agua").status_code == 201         # cada servicio por separado
    # editar el propio recibo se permite; moverlo a un mes ocupado, no
    assert c.put(f"/api/lecturas/{octubre}", json={"fecha": "2026-10-08", "valor": 210}).status_code == 200
    assert c.put(f"/api/lecturas/{sep}", json={"fecha": "2026-10-02", "valor": 100}).status_code == 422
    # varios avances en el mes; no se pueden convertir en un segundo recibo
    a1 = enviar("2026-10-20", 250, "avance").json()["id_lectura"]
    a2 = enviar("2026-10-27", 270, "avance").json()["id_lectura"]
    assert c.put(f"/api/lecturas/{a1}", json={"fecha": "2026-10-20", "valor": 250, "clase": "recibo"}).status_code == 422
    # corregir la fecha de un avance guardado, aunque quede antes del último recibo
    assert c.put(f"/api/lecturas/{a1}", json={"fecha": "2026-09-20", "valor": 150}).status_code == 200
    assert c.put(f"/api/lecturas/{a1}", json={"fecha": "2026-09-01", "valor": 50}).json()["campo"] == "fecha"
    # eliminar: solo avances propios
    assert otro.delete(f"/api/lecturas/{a2}").status_code == 404
    assert c.delete(f"/api/lecturas/{octubre}").status_code == 422
    assert c.delete(f"/api/lecturas/{a2}").status_code == 200
    assert c.delete(f"/api/lecturas/{a2}").status_code == 404
    assert [l["id_lectura"] for l in lecturas()] == [sep, a1, octubre]
