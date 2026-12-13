"""Reglas de negocio puras (sin base de datos): se prueban con pruebas unitarias."""
import hashlib
import hmac
import math
import os
import re
from datetime import date, timedelta

SERVICIOS = {"agua": "m³", "electricidad": "kWh"}


class Invalido(ValueError):
    def __init__(self, campo, mensaje):
        super().__init__(mensaje)
        self.campo = campo
        self.mensaje = mensaje


def numero(valor, campo, minimo=0.0, maximo=1e9):
    if isinstance(valor, bool) or valor is None or (isinstance(valor, str) and not valor.strip()):
        raise Invalido(campo, "Este campo es obligatorio.")
    try:
        n = float(valor)
    except (TypeError, ValueError):
        raise Invalido(campo, "Ingresa un número válido.")
    if not math.isfinite(n):
        raise Invalido(campo, "Ingresa un número válido.")
    if n < minimo:
        raise Invalido(campo, "El valor no puede ser negativo." if minimo == 0 else f"El mínimo es {minimo:g}.")
    if n > maximo:
        raise Invalido(campo, f"El máximo es {maximo:g}.")
    return n


def fecha(valor, campo="fecha", permitir_futuro=False, hoy=None):
    if not valor:
        raise Invalido(campo, "La fecha es obligatoria.")
    try:
        d = date.fromisoformat(str(valor))
    except ValueError:
        raise Invalido(campo, "La fecha no es válida.")
    if d.year < 2000:
        raise Invalido(campo, "La fecha debe ser posterior al año 2000.")
    if not permitir_futuro and d > (hoy or date.today()):
        raise Invalido(campo, "La fecha no puede ser futura.")
    return d


def validar_orden(valor, anterior, siguiente):
    """El medidor es acumulativo: cada lectura queda entre la anterior y la siguiente."""
    if anterior is not None and valor < anterior:
        raise Invalido("valor", f"El medidor es acumulativo: no puede ser menor que la lectura anterior ({anterior:g}).")
    if siguiente is not None and valor > siguiente:
        raise Invalido("valor", f"No puede ser mayor que la lectura posterior ({siguiente:g}).")


def es_avance(lectura):
    return lectura.get("clase") == "avance"


def de_recibo(lecturas):
    """Lecturas oficiales (las del recibo), ordenadas por fecha."""
    return sorted((l for l in lecturas if not es_avance(l)), key=lambda x: x["fecha"])


def consumos(lecturas):
    """lecturas: [{fecha, valor, clase?, ...}] -> agrega 'consumo' (None en la primera).

    Solo las lecturas de recibo encadenan el consumo. En un avance, 'consumo' es lo acumulado
    desde el último recibo anterior a su fecha.
    """
    salida, previa = [], None
    for l in sorted(lecturas, key=lambda x: x["fecha"]):
        c = None if previa is None else round(float(l["valor"]) - float(previa), 3)
        if es_avance(l):
            c = None if c is not None and c < 0 else c
        else:
            previa = l["valor"]
        salida.append({**l, "consumo": c})
    return salida


def consumo_por_mes(lecturas):
    meses = {}
    for l in consumos(lecturas):
        if l["consumo"] is not None and not es_avance(l):
            m = l["fecha"].strftime("%Y-%m")
            meses[m] = round(meses.get(m, 0) + l["consumo"], 3)
    return meses


def costo(consumo, precio_unitario, cargo_fijo=0, igv=18, cargo_unitario_sin_igv=0):
    """(consumo x precio + cargo fijo) x (1 + IGV) + consumo x cargos no afectos al IGV."""
    afecto = consumo * precio_unitario + cargo_fijo
    return round(afecto * (1 + igv / 100) + consumo * cargo_unitario_sin_igv, 2)


def supera_umbral(consumo, limite):
    return limite is not None and consumo > limite


def variacion(inicial, final):
    if inicial is None or final is None or inicial == 0:
        return None
    return round((final - inicial) / inicial * 100, 2)


def satisfaccion(respuestas):
    """% de encuestas válidas cuyo promedio es 4 o más (escala 1 a 5)."""
    if not respuestas:
        return None
    ok = sum(1 for r in respuestas if sum(r) / len(r) >= 4)
    return round(ok / len(respuestas) * 100, 1)


def validar_correo(correo):
    c = (correo or "").strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", c) or len(c) > 120:
        raise Invalido("correo", "Ingresa un correo válido.")
    return c


def validar_clave(clave):
    clave = clave or ""
    if len(clave) < 8 or not re.search(r"[A-Za-z]", clave) or not re.search(r"\d", clave) or len(clave) > 128:
        raise Invalido("clave", "Usa al menos 8 caracteres, con letras y números.")
    return clave


def hash_clave(clave, sal=None):
    sal = sal or os.urandom(16)
    h = hashlib.scrypt(clave.encode(), salt=sal, n=2**14, r=8, p=1)
    return f"{sal.hex()}${h.hex()}"


def verificar_clave(clave, guardado):
    sal, _ = guardado.split("$")
    return hmac.compare_digest(hash_clave(clave, bytes.fromhex(sal)), guardado)


# ---------- proyección del consumo (HU16) ----------
VENTANA_MOVIL = 4
# periodos con consumo que cada modelo necesita como mínimo
MODELOS = {"lineal": 3, "movil": VENTANA_MOVIL}


def _resolver(a, b):
    """Sistema lineal pequeño por eliminación de Gauss con pivoteo."""
    n = len(b)
    m = [fila[:] + [v] for fila, v in zip(a, b)]
    for i in range(n):
        p = max(range(i, n), key=lambda f: abs(m[f][i]))
        m[i], m[p] = m[p], m[i]
        for f in range(i + 1, n):
            k = m[f][i] / m[i][i]
            m[f] = [x - k * y for x, y in zip(m[f], m[i])]
    sol = [0.0] * n
    for i in range(n - 1, -1, -1):
        sol[i] = (m[i][n] - sum(m[i][j] * sol[j] for j in range(i + 1, n))) / m[i][i]
    return sol


def ajustar(xs, ys, grado):
    """Mínimos cuadrados: devuelve la función polinómica ajustada."""
    centro = sum(xs) / len(xs)  # centrar mejora la estabilidad numérica
    t = [x - centro for x in xs]
    a = [[sum(v ** (i + j) for v in t) for j in range(grado + 1)] for i in range(grado + 1)]
    b = [sum(y * v ** i for v, y in zip(t, ys)) for i in range(grado + 1)]
    c = _resolver(a, b)
    return lambda x: sum(k * (x - centro) ** i for i, k in enumerate(c))


def indice_mes(periodo):
    return int(periodo[:4]) * 12 + int(periodo[5:]) - 1


def mes_de_indice(i):
    return f"{i // 12:04d}-{i % 12 + 1:02d}"


def proyectar(meses, modelo="lineal", ventana=12):
    """meses: {periodo: consumo}. Usa los últimos 'ventana' periodos y proyecta el mes siguiente.

    lineal: recta por mínimos cuadrados. movil: promedio de los 4 periodos anteriores.
    Devuelve None si no hay datos suficientes. La validación calcula cada periodo solo con los
    anteriores y lo compara con el real, igual que la referencia ingenua «repetir el último valor».
    """
    periodos = sorted(meses)[-ventana:]
    if len(periodos) < MODELOS[modelo]:
        return None
    xs = [indice_mes(p) for p in periodos]
    ys = [float(meses[p]) for p in periodos]
    media = sum(ys) / len(ys)
    r2, errores, base = None, [], []
    if modelo == "movil":
        v = VENTANA_MOVIL
        ajuste = [sum(ys[k - v:k]) / v if k >= v else None for k in range(len(ys))]
        valor = sum(ys[-v:]) / v
        for k in range(v, len(ys)):
            errores.append(abs(ajuste[k] - ys[k]))
            base.append(abs(ys[k - 1] - ys[k]))
        margen = sum(errores) / len(errores) if errores else None
    else:
        f = ajustar(xs, ys, 1)
        ajuste = [f(x) for x in xs]
        sct = sum((y - media) ** 2 for y in ys)
        sce = sum((y - e) ** 2 for y, e in zip(ys, ajuste))
        r2 = round(1 - sce / sct, 3) if sct else None
        for k in range(3, len(ys)):
            errores.append(abs(max(ajustar(xs[:k], ys[:k], 1)(xs[k]), 0) - ys[k]))
            base.append(abs(ys[k - 1] - ys[k]))
        valor = max(f(xs[-1] + 1), 0)  # un consumo no puede ser negativo
        margen = (sce / (len(ys) - 2)) ** 0.5
    mae = sum(errores) / len(errores) if errores else None
    if modelo == "movil":
        baja = mae is None or mae > 0.25 * media
    else:
        baja = r2 is None or r2 < 0.5
    return {"modelo": modelo, "n": len(ys), "periodos": periodos,
            "ajuste": [None if a is None else round(max(a, 0), 2) for a in ajuste],
            "ultimos": ys[-VENTANA_MOVIL:], "siguiente": mes_de_indice(xs[-1] + 1),
            "consumo": round(valor, 2),
            "minimo": None if margen is None else round(max(valor - margen, 0), 2),
            "maximo": None if margen is None else round(valor + margen, 2),
            "r2": r2, "baja": baja,
            "mae": None if mae is None else round(mae, 2),
            "mae_referencia": round(sum(base) / len(base), 2) if base else None,
            "pruebas": len(errores)}


# ---------- proyección con lectura de avance (HU16) ----------
def duracion_ciclo(recibos, intervalos=12, por_defecto=30):
    """Promedio de días entre las últimas lecturas de recibo."""
    fechas = [l["fecha"] for l in recibos][-(intervalos + 1):]
    if len(fechas) < 2:
        return por_defecto
    return max(round((fechas[-1] - fechas[0]).days / (len(fechas) - 1)), 1)


def avance_vigente(lecturas):
    """Avance más reciente posterior al último recibo (y coherente con el medidor), o None."""
    recibos = de_recibo(lecturas)
    if not recibos:
        return None
    ult = recibos[-1]
    validos = [l for l in lecturas if es_avance(l) and l["fecha"] > ult["fecha"] and l["valor"] >= ult["valor"]]
    return max(validos, key=lambda x: x["fecha"]) if validos else None


def proyectar_avance(lecturas):
    """Consumo esperado al próximo recibo a partir del avance vigente.

    ritmo = peso x ritmo_actual + (1 - peso) x ritmo_histórico, con peso = días / ciclo (máx. 1)
    proyección = consumido + días restantes x ritmo
    """
    a = avance_vigente(lecturas)
    if a is None:
        return None
    recibos = de_recibo(lecturas)
    ult = recibos[-1]
    ciclo = duracion_ciclo(recibos)
    dias = (a["fecha"] - ult["fecha"]).days
    consumido = float(a["valor"]) - float(ult["valor"])
    actual = consumido / dias
    recientes = recibos[-(VENTANA_MOVIL + 1):]
    historico = None
    if len(recientes) > 1:
        historico = (float(recientes[-1]["valor"]) - float(recientes[0]["valor"])) / (recientes[-1]["fecha"] - recientes[0]["fecha"]).days
    peso = 1.0 if historico is None else min(dias / ciclo, 1.0)
    ritmo = actual if historico is None else peso * actual + (1 - peso) * historico
    restantes = max(ciclo - dias, 0)
    fecha_recibo = ult["fecha"] + timedelta(days=ciclo)
    return {"fecha": a["fecha"], "valor": float(a["valor"]), "fecha_ultimo_recibo": ult["fecha"],
            "valor_ultimo_recibo": float(ult["valor"]), "consumido": round(consumido, 3), "dias": dias, "ciclo": ciclo,
            "fecha_recibo": fecha_recibo, "restantes": restantes, "ritmo_actual": round(actual, 3),
            "ritmo_historico": None if historico is None else round(historico, 3),
            "periodos_historicos": len(recientes) - 1, "peso": round(peso, 4), "ritmo": round(ritmo, 3),
            "consumo": round(consumido + restantes * ritmo, 2), "regla_tres": round(actual * ciclo, 2)}
