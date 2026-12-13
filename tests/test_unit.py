"""Pruebas unitarias de las reglas de negocio."""
from datetime import date

import pytest

from backend import logic
from backend.logic import Invalido


def test_numero_valido():
    assert logic.numero("12.5", "valor") == 12.5


@pytest.mark.parametrize("malo", ["", None, "abc", -1, "nan", "inf", True])
def test_numero_invalido(malo):
    with pytest.raises(Invalido):
        logic.numero(malo, "valor")


@pytest.mark.parametrize("malo", ["", "2026-13-01", "1999-01-01", "2030-01-01"])
def test_fecha_invalida(malo):
    with pytest.raises(Invalido):
        logic.fecha(malo, hoy=date(2026, 11, 28))


def test_medidor_acumulativo():
    logic.validar_orden(10, 5, 12)
    for args in ((4, 5, None), (13, None, 12)):
        with pytest.raises(Invalido):
            logic.validar_orden(*args)


def test_consumo_por_mes():
    ls = [{"fecha": date(2026, 3, 6), "valor": 123456}, {"fecha": date(2026, 2, 6), "valor": 122418},
          {"fecha": date(2026, 4, 8), "valor": 124219}]
    assert logic.consumo_por_mes(ls) == {"2026-03": 1038, "2026-04": 763}


def test_costo_contra_recibo_noviembre():
    # Recibo real de 11/2026: 387 kWh; cargo del mes sin redondeos S/ 327.41
    estimado = logic.costo(387, 0.6566, 19.76, 18, 0.011)
    assert abs(estimado - 327.41) / 327.41 <= 0.05


def test_umbral():
    assert logic.supera_umbral(101, 100)
    assert not logic.supera_umbral(100, 100)
    assert not logic.supera_umbral(50, None)


def test_variacion():
    assert logic.variacion(200, 150) == -25
    assert logic.variacion(None, 1) is None
    assert logic.variacion(0, 1) is None


def test_satisfaccion():
    assert logic.satisfaccion([[5, 5, 4, 4, 4], [1, 2, 3, 3, 3]]) == 50
    assert logic.satisfaccion([]) is None


def test_clave_y_correo():
    h = logic.hash_clave("secreto123")
    assert logic.verificar_clave("secreto123", h) and not logic.verificar_clave("otro12345", h)
    assert logic.validar_correo(" A@B.PE ") == "a@b.pe"
    for malo in ("corta1", "soloLetras", "12345678"):
        with pytest.raises(Invalido):
            logic.validar_clave(malo)


def test_regresion_lineal_exacta():
    r = logic.proyectar({"2026-01": 10, "2026-02": 20, "2026-03": 30, "2026-04": 40})
    assert r["siguiente"] == "2026-05" and r["consumo"] == 50 and r["r2"] == 1 and r["mae"] == 0


def test_media_movil_de_cuatro_y_cambio_de_anio():
    r = logic.proyectar({"2026-07": 500, "2026-08": 10, "2026-09": 20, "2026-10": 30, "2026-11": 40, "2026-12": 50}, "movil")
    assert r["siguiente"] == "2027-01" and r["consumo"] == 35 and r["ultimos"] == [20, 30, 40, 50]
    assert r["ajuste"] == [None, None, None, None, 140, 25] and r["pruebas"] == 2 and r["r2"] is None
    assert r["mae"] == 62.5 and r["mae_referencia"] == 10


def test_media_movil_minimo_de_periodos():
    tres = {"2026-01": 1, "2026-02": 2, "2026-03": 3}
    assert logic.proyectar(tres, "movil") is None
    r = logic.proyectar({**tres, "2026-04": 6}, "movil")
    assert r["consumo"] == 3 and r["mae"] is None and r["minimo"] is None and r["baja"]


def test_proyeccion_considera_meses_faltantes():
    assert logic.proyectar({"2026-01": 10, "2026-02": 20, "2026-05": 50})["consumo"] == pytest.approx(60, abs=0.01)


def test_proyeccion_sin_negativos_ni_datos_insuficientes():
    assert logic.proyectar({"2026-01": 300, "2026-02": 200, "2026-03": 10})["consumo"] == 0
    assert logic.proyectar({"2026-01": 1, "2026-02": 2}) is None


def recibo(f, v):
    return {"fecha": date.fromisoformat(f), "valor": v, "clase": "recibo"}


def avance(f, v):
    return {"fecha": date.fromisoformat(f), "valor": v, "clase": "avance"}


RECIBOS = [recibo(*x) for x in (("2025-12-05", 120475), ("2026-01-07", 120925), ("2026-02-06", 122418), ("2026-03-06", 123456),
           ("2026-04-08", 124219), ("2026-05-08", 124917), ("2026-06-05", 126904), ("2026-07-06", 127464),
           ("2026-08-07", 127876), ("2026-09-07", 127917), ("2026-10-06", 128699), ("2026-11-06", 129086))]


def test_avance_no_cuenta_como_consumo_facturado():
    ls = RECIBOS + [avance("2026-11-28", 129500)]
    assert logic.consumo_por_mes(ls)["2026-11"] == 387
    assert logic.consumos(ls)[-1]["consumo"] == 414
    # el siguiente recibo se calcula contra el anterior recibo, no contra el avance
    assert logic.consumo_por_mes(ls + [recibo("2026-12-07", 129650)])["2026-12"] == 564


def test_proyeccion_mixta_del_ejemplo():
    r = logic.proyectar_avance(RECIBOS + [avance("2026-11-20", 129300), avance("2026-11-28", 129500)])
    assert (r["consumido"], r["dias"], r["ciclo"], r["restantes"]) == (414, 22, 31, 9)
    assert r["fecha_recibo"] == date(2026, 12, 7) and r["periodos_historicos"] == 4
    assert r["ritmo_historico"] == pytest.approx(1622 / 123, abs=0.001)
    ritmo = 22 / 31 * 414 / 22 + 9 / 31 * 1622 / 123
    assert r["consumo"] == pytest.approx(414 + 9 * ritmo, abs=0.01) and round(r["consumo"]) == 569
    assert r["regla_tres"] == pytest.approx(414 / 22 * 31, abs=0.01)


def test_proyeccion_mixta_amortigua_los_primeros_dias():
    r = logic.proyectar_avance(RECIBOS + [avance("2026-11-08", 129166)])  # 40 kWh por día durante 2 días
    assert r["regla_tres"] == 1240 and 450 < r["consumo"] < 550


def test_proyeccion_mixta_casos_limite():
    assert logic.proyectar_avance(RECIBOS) is None
    # avance anterior al último recibo, o menor que su marca: no se usa
    assert logic.proyectar_avance(RECIBOS + [avance("2026-10-20", 128800)]) is None
    assert logic.proyectar_avance(RECIBOS + [avance("2026-11-20", 129000)]) is None
    solo = logic.proyectar_avance([recibo("2026-11-01", 100), avance("2026-11-11", 150)])
    assert solo["ciclo"] == 30 and solo["ritmo_historico"] is None and solo["consumo"] == 150
    tarde = logic.proyectar_avance(RECIBOS + [avance("2026-12-20", 129900)])
    assert tarde["restantes"] == 0 and tarde["consumo"] == 814
