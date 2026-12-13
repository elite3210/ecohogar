"""API REST de la plataforma de consumo de agua y electricidad (HU01 a HU15)."""
import hashlib
import io
import re
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Body, Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pypdf import PdfReader, PdfWriter

from . import db, logic
from .logic import Invalido, SERVICIOS

COOKIE = "sesion"
HORAS_SESION = 8
MAX_PDF = 5 * 1024 * 1024
_intentos = {}


@asynccontextmanager
async def ciclo(app):
    db.inicializar()
    yield


app = FastAPI(title="Consumo de agua y electricidad en el hogar", version="1.0.0", lifespan=ciclo)


@app.exception_handler(Invalido)
async def invalido(_, e):
    return JSONResponse({"detail": e.mensaje, "campo": e.campo}, status_code=422)


@app.middleware("http")
async def seguridad(request: Request, call_next):
    # Protección CSRF: toda escritura debe venir de la propia interfaz (cabecera no enviable entre sitios)
    if request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS") \
            and request.headers.get("x-requested-with") != "app":
        return JSONResponse({"detail": "Solicitud no permitida."}, status_code=403)
    r = await call_next(request)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "SAMEORIGIN"
    r.headers["Referrer-Policy"] = "same-origin"
    r.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'"
    r.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
    return r


# ---------- sesión y roles (HU01, HU13) ----------
def conexion():
    with db.pool().connection() as c:
        yield c


def _th(token):
    return hashlib.sha256(token.encode()).hexdigest()


def usuario(request: Request, c=Depends(conexion)):
    token = request.cookies.get(COOKIE)
    u = token and c.execute(
        "SELECT u.id_usuario, u.nombre, u.correo, u.rol, h.id_hogar FROM sesion s JOIN usuario u USING(id_usuario) "
        "LEFT JOIN hogar h USING(id_usuario) WHERE s.token_hash=%s AND s.expira>now() AND u.estado", (_th(token),)).fetchone()
    if not u:
        raise HTTPException(401, "Inicia sesión para continuar.")
    return u


def participante(u=Depends(usuario)):
    if u["rol"] != "usuario" or not u["id_hogar"]:
        raise HTTPException(403, "Acceso denegado: función exclusiva de usuarios con hogar.")
    return u


def administrador(u=Depends(usuario)):
    if u["rol"] != "admin":
        raise HTTPException(403, "Acceso denegado: se requiere rol administrador.")
    return u


def abrir_sesion(c, response, request, id_usuario):
    token = secrets.token_urlsafe(32)
    c.execute("DELETE FROM sesion WHERE expira<now()")
    c.execute("INSERT INTO sesion VALUES(%s,%s,now()+make_interval(hours=>%s))", (_th(token), id_usuario, HORAS_SESION))
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax", max_age=HORAS_SESION * 3600,
                        secure=request.headers.get("x-forwarded-proto") == "https")


def publico(u):
    return {k: u[k] for k in ("nombre", "correo", "rol")}


@app.get("/api/salud")
def salud(c=Depends(conexion)):
    c.execute("SELECT 1")
    return {"estado": "ok"}


@app.post("/api/registro", status_code=201)
def registro(request: Request, response: Response, d: dict = Body(...), c=Depends(conexion)):
    nombre = str(d.get("nombre") or "").strip()
    if not 2 <= len(nombre) <= 80:
        raise Invalido("nombre", "Ingresa tu nombre (2 a 80 caracteres).")
    correo = logic.validar_correo(d.get("correo"))
    clave = logic.validar_clave(d.get("clave"))
    u = c.execute("INSERT INTO usuario(nombre,correo,password_hash) VALUES(%s,%s,%s) ON CONFLICT (correo) DO NOTHING "
                  "RETURNING id_usuario, nombre, correo, rol", (nombre, correo, logic.hash_clave(clave))).fetchone()
    if not u:
        raise Invalido("correo", "Ya existe una cuenta con ese correo.")
    h = c.execute("INSERT INTO hogar(id_usuario) VALUES(%s) RETURNING id_hogar", (u["id_usuario"],)).fetchone()
    for tipo, unidad in SERVICIOS.items():
        c.execute("INSERT INTO medidor(id_hogar,tipo,unidad) VALUES(%s,%s,%s)", (h["id_hogar"], tipo, unidad))
    c.execute("INSERT INTO preferencia(id_usuario) VALUES(%s)", (u["id_usuario"],))
    abrir_sesion(c, response, request, u["id_usuario"])
    return publico(u)


@app.post("/api/ingreso")
def ingreso(request: Request, response: Response, d: dict = Body(...), c=Depends(conexion)):
    correo = str(d.get("correo") or "").strip().lower()
    clave = str(d.get("clave") or "")
    if not correo:
        raise Invalido("correo", "El correo es obligatorio.")
    if not clave:
        raise Invalido("clave", "La contraseña es obligatoria.")
    llave = (correo, request.headers.get("x-real-ip") or request.client.host)
    recientes = [t for t in _intentos.get(llave, []) if t > time.time() - 900]
    if len(recientes) >= 5:
        raise HTTPException(429, "Demasiados intentos. Espera 15 minutos.")
    u = c.execute("SELECT * FROM usuario WHERE correo=%s AND estado", (correo,)).fetchone()
    if not u or len(clave) > 128 or not logic.verificar_clave(clave, u["password_hash"]):
        _intentos[llave] = recientes + [time.time()]
        raise HTTPException(401, "Correo o contraseña incorrectos.")
    _intentos.pop(llave, None)
    abrir_sesion(c, response, request, u["id_usuario"])
    return publico(u)


@app.post("/api/salir")
def salir(request: Request, response: Response, c=Depends(conexion)):
    if request.cookies.get(COOKIE):
        c.execute("DELETE FROM sesion WHERE token_hash=%s", (_th(request.cookies[COOKIE]),))
    response.delete_cookie(COOKIE)
    return {"ok": True}


@app.get("/api/yo")
def yo(u=Depends(usuario)):
    return publico(u)


# ---------- lecturas (HU02, HU03, HU05, HU09) ----------
def servicio_valido(s):
    if s not in SERVICIOS:
        raise Invalido("servicio", "El servicio debe ser agua o electricidad.")
    return s


def lecturas_de(c, id_hogar, servicio):
    filas = c.execute("SELECT l.id_lectura, l.fecha, l.valor::float AS valor, l.origen, l.observacion, l.clase FROM lectura l "
                      "JOIN medidor m USING(id_medidor) WHERE m.id_hogar=%s AND m.tipo=%s ORDER BY l.fecha",
                      (id_hogar, servicio)).fetchall()
    return logic.consumos(filas)


def evaluar_alertas(c, id_hogar, servicio):
    """HU07: una alerta por servicio y mes cuando el consumo supera el umbral."""
    meta = c.execute("SELECT limite::float AS limite FROM meta_consumo WHERE id_hogar=%s AND tipo_servicio=%s",
                     (id_hogar, servicio)).fetchone()
    limite = meta and meta["limite"]
    meses = logic.consumo_por_mes(lecturas_de(c, id_hogar, servicio))
    exceden = [m for m, v in meses.items() if logic.supera_umbral(v, limite)]
    c.execute("DELETE FROM alerta WHERE id_hogar=%s AND tipo=%s AND NOT (periodo = ANY(%s))",
              (id_hogar, servicio, exceden))
    for m in exceden:
        u = SERVICIOS[servicio]
        msg = f"Consumo de {servicio} en {m}: {meses[m]:g} {u}, supera tu umbral de {limite:g} {u}."
        c.execute("INSERT INTO alerta(id_hogar,tipo,periodo,consumo,limite,mensaje) VALUES(%s,%s,%s,%s,%s,%s) "
                  "ON CONFLICT (id_hogar,tipo,periodo) DO UPDATE SET consumo=EXCLUDED.consumo, limite=EXCLUDED.limite, "
                  "mensaje=EXCLUDED.mensaje", (id_hogar, servicio, m, meses[m], limite, msg))
    return meses


def guardar_lectura(c, u, d, id_lectura=None, servicio=None):
    servicio = servicio_valido(servicio or d.get("servicio"))
    f = logic.fecha(d.get("fecha"))
    v = round(logic.numero(d.get("valor"), "valor"), 3)
    obs = str(d.get("observacion") or "").strip()[:200] or None
    m = c.execute("SELECT id_medidor FROM medidor WHERE id_hogar=%s AND tipo=%s FOR UPDATE",
                  (u["id_hogar"], servicio)).fetchone()
    previa = id_lectura and c.execute("SELECT fecha, clase FROM lectura WHERE id_lectura=%s", (id_lectura,)).fetchone()
    clase = d.get("clase") or (previa["clase"] if previa else "recibo")
    if clase not in ("recibo", "avance"):
        raise Invalido("clase", "Indica si es una lectura del recibo o un avance.")
    otras = [l for l in lecturas_de(c, u["id_hogar"], servicio) if l["id_lectura"] != id_lectura]
    reemplazar = None
    misma = next((l for l in otras if l["fecha"] == f), None)
    if misma:
        if not (clase == "recibo" and misma["clase"] == "avance"):
            raise Invalido("fecha", "Ya existe una lectura de este servicio en esa fecha.")
        reemplazar = misma["id_lectura"]  # la lectura oficial sustituye al avance de ese día
        otras = [l for l in otras if l["id_lectura"] != reemplazar]
    recibos = logic.de_recibo(otras)
    if clase == "recibo":
        del_mes = next((l for l in recibos if (l["fecha"].year, l["fecha"].month) == (f.year, f.month)), None)
        if del_mes:
            raise Invalido("fecha", f"Ya hay una lectura de recibo en {f:%m/%Y} (del {del_mes['fecha']:%d/%m/%Y}). "
                                    "Solo se permite una por mes; si está mal, corrígela en el Historial.")
    if clase == "avance":
        if not previa or previa["clase"] != clase:  # un avance nuevo debe ser posterior al último recibo
            if not recibos:
                raise Invalido("clase", "Primero registra una lectura del recibo; el avance se calcula desde ella.")
            if f <= recibos[-1]["fecha"]:
                raise Invalido("fecha", f"El avance debe ser posterior al último recibo ({recibos[-1]['fecha']:%d/%m/%Y}).")
        elif previa["fecha"] != f and (not recibos or f <= recibos[0]["fecha"]):  # corregir la fecha de uno guardado
            raise Invalido("fecha", "El avance debe ser posterior a la primera lectura del recibo.")
        comparables = otras  # el medidor no retrocede respecto de ninguna lectura
    else:
        comparables = recibos  # un avance mal escrito no bloquea la lectura oficial
    ant = [l["valor"] for l in comparables if l["fecha"] < f]
    sig = [l["valor"] for l in comparables if l["fecha"] > f]
    logic.validar_orden(v, ant[-1] if ant else None, sig[0] if sig else None)
    if reemplazar:
        c.execute("DELETE FROM lectura WHERE id_lectura=%s", (reemplazar,))
    if id_lectura:
        c.execute("UPDATE lectura SET fecha=%s, valor=%s, observacion=%s, clase=%s WHERE id_lectura=%s",
                  (f, v, obs, clase, id_lectura))
    else:
        id_lectura = c.execute("INSERT INTO lectura(id_medidor,fecha,valor,observacion,clase) VALUES(%s,%s,%s,%s,%s) "
                               "RETURNING id_lectura", (m["id_medidor"], f, v, obs, clase)).fetchone()["id_lectura"]
    meses = evaluar_alertas(c, u["id_hogar"], servicio)
    salida = {"id_lectura": id_lectura, "unidad": SERVICIOS[servicio], "clase": clase,
              "consumo_periodo": None, "alerta": None, "avance": None}
    if clase == "avance":
        salida["avance"] = logic.proyectar_avance(lecturas_de(c, u["id_hogar"], servicio))
    else:
        periodo = f.strftime("%Y-%m")
        al = c.execute("SELECT mensaje FROM alerta WHERE id_hogar=%s AND tipo=%s AND periodo=%s",
                       (u["id_hogar"], servicio, periodo)).fetchone()
        salida.update(consumo_periodo=meses.get(periodo), alerta=al and al["mensaje"])
    return salida


@app.post("/api/lecturas", status_code=201)
def crear_lectura(d: dict = Body(...), u=Depends(participante), c=Depends(conexion)):
    return guardar_lectura(c, u, d)


@app.put("/api/lecturas/{id_lectura}")
def editar_lectura(id_lectura: int, d: dict = Body(...), u=Depends(participante), c=Depends(conexion)):
    # Filtra por hogar: una lectura ajena responde igual que una inexistente
    l = c.execute("SELECT m.tipo FROM lectura l JOIN medidor m USING(id_medidor) WHERE l.id_lectura=%s AND m.id_hogar=%s",
                  (id_lectura, u["id_hogar"])).fetchone()
    if not l:
        raise HTTPException(404, "No se encontró la lectura o no tienes permiso para editarla.")
    return guardar_lectura(c, u, d, id_lectura, l["tipo"])


@app.delete("/api/lecturas/{id_lectura}")
def eliminar_lectura(id_lectura: int, u=Depends(participante), c=Depends(conexion)):
    l = c.execute("SELECT l.clase FROM lectura l JOIN medidor m USING(id_medidor) WHERE l.id_lectura=%s AND m.id_hogar=%s",
                  (id_lectura, u["id_hogar"])).fetchone()
    if not l:
        raise HTTPException(404, "No se encontró la lectura o no tienes permiso para eliminarla.")
    if l["clase"] != "avance":  # los avances no generan consumo ni alertas: borrarlos no obliga a recalcular
        raise Invalido("clase", "Solo se pueden eliminar avances; la lectura de un recibo se corrige con Editar.")
    c.execute("DELETE FROM lectura WHERE id_lectura=%s", (id_lectura,))
    return {"ok": True}


@app.get("/api/lecturas")
def historial(servicio: str, desde: str = "", hasta: str = "", u=Depends(participante), c=Depends(conexion)):
    servicio_valido(servicio)
    d1 = logic.fecha(desde, "desde", True) if desde else None
    d2 = logic.fecha(hasta, "hasta", True) if hasta else None
    if d1 and d2 and d2 < d1:
        raise Invalido("hasta", "La fecha final no puede ser anterior a la fecha inicial.")
    todas = lecturas_de(c, u["id_hogar"], servicio)
    filas = [l for l in todas if (not d1 or l["fecha"] >= d1) and (not d2 or l["fecha"] <= d2)]
    recibos = logic.de_recibo(todas)  # no dependen del filtro
    return {"unidad": SERVICIOS[servicio], "lecturas": filas, "ultimo_recibo": recibos[-1] if recibos else None,
            "avance": logic.avance_vigente(todas)}


# ---------- panel (HU04) ----------
@app.get("/api/panel")
def panel(u=Depends(participante), c=Depends(conexion)):
    salida = {}
    for s, unidad in SERVICIOS.items():
        ls = lecturas_de(c, u["id_hogar"], s)
        salida[s] = {"unidad": unidad, "lecturas": len(logic.de_recibo(ls)), "meses": logic.consumo_por_mes(ls)}
    salida["alertas_nuevas"] = c.execute("SELECT count(*) AS n FROM alerta WHERE id_hogar=%s AND estado='nueva'",
                                         (u["id_hogar"],)).fetchone()["n"]
    return salida


# ---------- tarifas y costo estimado (HU06) ----------
@app.get("/api/tarifas")
def tarifas(u=Depends(participante), c=Depends(conexion)):
    return c.execute("SELECT tipo_servicio AS servicio, valor_unitario::float, cargo_fijo::float, igv::float, "
                     "cargo_unitario_sin_igv::float, vigencia_desde FROM tarifa WHERE id_hogar=%s "
                     "ORDER BY vigencia_desde DESC, tipo_servicio", (u["id_hogar"],)).fetchall()


@app.post("/api/tarifas", status_code=201)
def guardar_tarifa(d: dict = Body(...), u=Depends(participante), c=Depends(conexion)):
    s = servicio_valido(d.get("servicio"))
    vals = (logic.numero(d.get("valor_unitario"), "valor_unitario", 0.0001, 1000),
            logic.numero(d.get("cargo_fijo", 0), "cargo_fijo", 0, 100000),
            logic.numero(d.get("igv", 18), "igv", 0, 100),
            logic.numero(d.get("cargo_unitario_sin_igv", 0), "cargo_unitario_sin_igv", 0, 1000))
    f = logic.fecha(d.get("vigencia_desde"), "vigencia_desde", True)
    c.execute("INSERT INTO tarifa(id_hogar,tipo_servicio,valor_unitario,cargo_fijo,igv,cargo_unitario_sin_igv,vigencia_desde) "
              "VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (id_hogar,tipo_servicio,vigencia_desde) DO UPDATE SET "
              "valor_unitario=EXCLUDED.valor_unitario, cargo_fijo=EXCLUDED.cargo_fijo, igv=EXCLUDED.igv, "
              "cargo_unitario_sin_igv=EXCLUDED.cargo_unitario_sin_igv", (u["id_hogar"], s, *vals, f))
    return {"ok": True}


@app.get("/api/costo")
def costo_estimado(periodo: str = "", u=Depends(participante), c=Depends(conexion)):
    if periodo and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", periodo):
        raise Invalido("periodo", "Usa el formato AAAA-MM.")
    datos = {s: lecturas_de(c, u["id_hogar"], s) for s in SERVICIOS}
    todos = sorted({m for ls in datos.values() for m in logic.consumo_por_mes(ls)}, reverse=True)
    periodo = periodo or (todos[0] if todos else "")
    salida, total = [], 0
    for s, unidad in SERVICIOS.items():
        item = {"servicio": s, "unidad": unidad, "consumo": logic.consumo_por_mes(datos[s]).get(periodo),
                "importe": None, "mensaje": None, "recibo": None}
        del_mes = [l["fecha"] for l in logic.de_recibo(datos[s]) if l["fecha"].strftime("%Y-%m") == periodo]
        if item["consumo"] is None:
            item["mensaje"] = "No hay consumo calculable en este periodo (se necesitan dos lecturas)."
        else:
            t = c.execute("SELECT * FROM tarifa WHERE id_hogar=%s AND tipo_servicio=%s AND vigencia_desde<=%s "
                          "ORDER BY vigencia_desde DESC LIMIT 1", (u["id_hogar"], s, max(del_mes))).fetchone()
            if not t:
                item["mensaje"] = "Configura la tarifa vigente de este servicio para estimar su costo."
            else:
                item["importe"] = logic.costo(item["consumo"], float(t["valor_unitario"]), float(t["cargo_fijo"]),
                                              float(t["igv"]), float(t["cargo_unitario_sin_igv"]))
                total += item["importe"]
        r = c.execute("SELECT importe::float AS importe FROM recibo WHERE id_hogar=%s AND tipo_servicio=%s AND periodo=%s",
                      (u["id_hogar"], s, periodo)).fetchone()
        item["recibo"] = r and r["importe"]
        salida.append(item)
    return {"periodo": periodo, "periodos": todos, "servicios": salida, "total": round(total, 2)}


# ---------- tendencia, proyección y evolución de tarifas (HU16) ----------
@app.get("/api/proyeccion")
def proyeccion(modelo: str = "lineal", u=Depends(participante), c=Depends(conexion)):
    if modelo not in logic.MODELOS:
        raise Invalido("modelo", "El modelo debe ser lineal o de medias móviles.")
    salida = {}
    for s, unidad in SERVICIOS.items():
        ls = lecturas_de(c, u["id_hogar"], s)
        meses = logic.consumo_por_mes(ls)
        tarifas = c.execute("SELECT valor_unitario::float AS precio, cargo_fijo::float, igv::float, "
                            "cargo_unitario_sin_igv::float AS extra, vigencia_desde FROM tarifa "
                            "WHERE id_hogar=%s AND tipo_servicio=%s ORDER BY vigencia_desde",
                            (u["id_hogar"], s)).fetchall()
        precios = []
        for m in sorted(meses):  # tarifa vigente en la última lectura de cada mes (la misma del costo estimado)
            corte = max(l["fecha"] for l in logic.de_recibo(ls) if l["fecha"].strftime("%Y-%m") == m)
            vigentes = [t for t in tarifas if t["vigencia_desde"] <= corte]
            precios.append({"periodo": m, "precio": vigentes[-1]["precio"] if vigentes else None})
        pr = logic.proyectar(meses, modelo)
        avance = logic.proyectar_avance(ls)
        for p in (pr, avance):
            if p:
                p["tarifa"] = p["importe"] = None
                if tarifas:  # se supone que continúa la última tarifa registrada
                    t = tarifas[-1]
                    p["tarifa"] = t["precio"]
                    p["importe"] = logic.costo(p["consumo"], t["precio"], t["cargo_fijo"], t["igv"], t["extra"])
        salida[s] = {"unidad": unidad, "meses": meses, "precios": precios, "proyeccion": pr,
                     "avance": avance, "minimo_periodos": logic.MODELOS[modelo]}
    return salida


# ---------- umbrales, alertas y recomendaciones (HU07, HU08) ----------
@app.get("/api/alertas")
def alertas(u=Depends(participante), c=Depends(conexion)):
    metas = c.execute("SELECT tipo_servicio AS servicio, limite::float FROM meta_consumo WHERE id_hogar=%s",
                      (u["id_hogar"],)).fetchall()
    filas = c.execute("SELECT id_alerta, tipo AS servicio, periodo, consumo::float, limite::float, mensaje, estado "
                      "FROM alerta WHERE id_hogar=%s ORDER BY periodo DESC, tipo", (u["id_hogar"],)).fetchall()
    return {"umbrales": {m["servicio"]: m["limite"] for m in metas}, "alertas": filas}


@app.put("/api/umbrales/{servicio}")
def guardar_umbral(servicio: str, d: dict = Body(...), u=Depends(participante), c=Depends(conexion)):
    servicio_valido(servicio)
    lim = logic.numero(d.get("limite"), "limite", 0.001)
    c.execute("INSERT INTO meta_consumo(id_hogar,tipo_servicio,limite) VALUES(%s,%s,%s) "
              "ON CONFLICT (id_hogar,tipo_servicio) DO UPDATE SET limite=EXCLUDED.limite", (u["id_hogar"], servicio, lim))
    evaluar_alertas(c, u["id_hogar"], servicio)
    return {"ok": True}


@app.post("/api/alertas/{id_alerta}/leida")
def alerta_leida(id_alerta: int, u=Depends(participante), c=Depends(conexion)):
    if not c.execute("UPDATE alerta SET estado='leida' WHERE id_alerta=%s AND id_hogar=%s",
                     (id_alerta, u["id_hogar"])).rowcount:
        raise HTTPException(404, "Alerta no encontrada.")
    return {"ok": True}


@app.get("/api/recomendaciones")
def recomendaciones(u=Depends(participante), c=Depends(conexion)):
    umbral = float(c.execute("SELECT umbral_variacion FROM preferencia WHERE id_usuario=%s",
                             (u["id_usuario"],)).fetchone()["umbral_variacion"])
    salida = []
    for s in SERVICIOS:
        meses = logic.consumo_por_mes(lecturas_de(c, u["id_hogar"], s))
        orden = sorted(meses)
        var = logic.variacion(meses[orden[-2]], meses[orden[-1]]) if len(orden) > 1 else None
        alerta = orden and c.execute("SELECT 1 FROM alerta WHERE id_hogar=%s AND tipo=%s AND periodo=%s",
                                     (u["id_hogar"], s, orden[-1])).fetchone()
        sube = bool(alerta) or (var is not None and var > umbral)
        textos = c.execute("SELECT texto FROM recomendacion WHERE categoria=%s AND regla_asociada=%s ORDER BY 1",
                           (s, "incremento" if sube else "general")).fetchall()
        salida.append({"servicio": s, "condicion": "incremento" if sube else "general", "variacion": var,
                       "periodo": orden[-1] if orden else None, "supera_umbral": bool(alerta),
                       "recomendaciones": [t["texto"] for t in textos]})
    return salida


# ---------- recibos en PDF (solo se conserva la primera hoja) ----------
def primera_hoja(datos):
    try:
        lector = PdfReader(io.BytesIO(datos))
        if lector.is_encrypted or not lector.pages:
            raise ValueError
        salida = PdfWriter()
        salida.add_page(lector.pages[0])
        buf = io.BytesIO()
        salida.write(buf)
        return buf.getvalue()
    except Exception:
        raise Invalido("archivo", "El archivo no es un PDF válido o está protegido.")


MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "setiembre", "octubre",
         "noviembre", "diciembre")


def periodo_valido(periodo):
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", periodo):
        raise Invalido("periodo", "Selecciona el mes y el año del recibo.")
    return periodo


def mes_libre(c, id_hogar, servicio, periodo, excepto=0):
    """Un solo recibo por servicio y mes: nunca se reemplaza uno existente sin eliminarlo o moverlo."""
    if c.execute("SELECT 1 FROM recibo WHERE id_hogar=%s AND tipo_servicio=%s AND periodo=%s AND id_recibo<>%s",
                 (id_hogar, servicio, periodo, excepto)).fetchone():
        raise Invalido("periodo", f"Ya hay un recibo de {servicio} en {MESES[int(periodo[5:]) - 1]} de {periodo[:4]}. "
                                  "Elimínalo o cámbialo de mes primero.")


@app.post("/api/recibos", status_code=201)
def subir_recibo(archivo: UploadFile = File(...), servicio: str = Form(...), periodo: str = Form(...),
                 importe: str = Form(""), u=Depends(participante), c=Depends(conexion)):
    servicio_valido(servicio)
    periodo_valido(periodo)
    mes_libre(c, u["id_hogar"], servicio, periodo)
    monto = logic.numero(importe, "importe", 0, 1e7) if importe.strip() else None
    datos = archivo.file.read(MAX_PDF + 1)
    if len(datos) > MAX_PDF:
        raise Invalido("archivo", "El archivo supera los 5 MB.")
    if not datos.startswith(b"%PDF"):
        raise Invalido("archivo", "Solo se aceptan archivos PDF.")
    nombre = re.sub(r"[^\w.\- ]", "_", Path(archivo.filename or "recibo.pdf").name)[:80]
    if not c.execute("INSERT INTO recibo(id_hogar,tipo_servicio,periodo,importe,nombre_archivo,pdf) "
                     "VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT (id_hogar,tipo_servicio,periodo) DO NOTHING",
                     (u["id_hogar"], servicio, periodo, monto, nombre, primera_hoja(datos))).rowcount:
        mes_libre(c, u["id_hogar"], servicio, periodo)
    return {"ok": True}


@app.put("/api/recibos/{id_recibo}")
def editar_recibo(id_recibo: int, d: dict = Body(...), u=Depends(participante), c=Depends(conexion)):
    r = c.execute("SELECT tipo_servicio FROM recibo WHERE id_recibo=%s AND id_hogar=%s FOR UPDATE",
                  (id_recibo, u["id_hogar"])).fetchone()
    if not r:
        raise HTTPException(404, "Recibo no encontrado.")
    periodo = periodo_valido(str(d.get("periodo") or ""))
    crudo = d.get("importe")
    monto = None if crudo is None or str(crudo).strip() == "" else logic.numero(crudo, "importe", 0, 1e7)
    mes_libre(c, u["id_hogar"], r["tipo_servicio"], periodo, id_recibo)
    c.execute("UPDATE recibo SET periodo=%s, importe=%s WHERE id_recibo=%s", (periodo, monto, id_recibo))
    return {"ok": True}


@app.delete("/api/recibos/{id_recibo}")
def eliminar_recibo(id_recibo: int, u=Depends(participante), c=Depends(conexion)):
    if not c.execute("DELETE FROM recibo WHERE id_recibo=%s AND id_hogar=%s", (id_recibo, u["id_hogar"])).rowcount:
        raise HTTPException(404, "Recibo no encontrado.")
    return {"ok": True}


@app.get("/api/recibos")
def recibos(u=Depends(participante), c=Depends(conexion)):
    return c.execute("SELECT id_recibo, tipo_servicio AS servicio, periodo, importe::float, nombre_archivo, "
                     "octet_length(pdf) AS bytes FROM recibo WHERE id_hogar=%s ORDER BY periodo DESC",
                     (u["id_hogar"],)).fetchall()


@app.get("/api/recibos/{id_recibo}/pdf")
def ver_recibo(id_recibo: int, u=Depends(participante), c=Depends(conexion)):
    r = c.execute("SELECT pdf, periodo, tipo_servicio FROM recibo WHERE id_recibo=%s AND id_hogar=%s",
                  (id_recibo, u["id_hogar"])).fetchone()
    if not r:
        raise HTTPException(404, "Recibo no encontrado.")
    return Response(bytes(r["pdf"]), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="recibo-{r["tipo_servicio"]}-{r["periodo"]}.pdf"'})


# ---------- encuesta (HU12) ----------
@app.get("/api/encuesta")
def estado_encuesta(u=Depends(participante), c=Depends(conexion)):
    return {"respondida": bool(c.execute("SELECT 1 FROM encuesta WHERE id_usuario=%s", (u["id_usuario"],)).fetchone())}


@app.post("/api/encuesta", status_code=201)
def responder(d: dict = Body(...), u=Depends(participante), c=Depends(conexion)):
    r = d.get("respuestas")
    if not isinstance(r, list) or len(r) != 5 or any(type(x) is not int or not 1 <= x <= 5 for x in r):
        raise Invalido("respuestas", "Responde las cinco preguntas con un valor de 1 a 5.")
    ok = c.execute("INSERT INTO encuesta(id_usuario,respuestas,comentario) VALUES(%s,%s,%s) "
                   "ON CONFLICT (id_usuario) DO NOTHING",
                   (u["id_usuario"], r, str(d.get("comentario") or "").strip()[:500] or None)).rowcount
    if not ok:
        raise HTTPException(409, "Ya respondiste la encuesta; solo se contabiliza una respuesta por participante.")
    return {"ok": True}


# ---------- administración de la prueba piloto (HU10, HU11, HU12) ----------
def rango(desde, hasta, pref=""):
    d1 = logic.fecha(desde, pref + "desde", True)
    d2 = logic.fecha(hasta, pref + "hasta", True)
    if d2 < d1:
        raise Invalido(pref + "hasta", "La fecha final no puede ser anterior a la inicial.")
    return d1, d2


@app.get("/api/admin/resumen")
def resumen(desde: str, hasta: str, u=Depends(administrador), c=Depends(conexion)):
    d1, d2 = rango(desde, hasta)
    base = "FROM lectura l JOIN medidor m USING(id_medidor) WHERE l.fecha BETWEEN %s AND %s"
    tot = c.execute(f"SELECT count(DISTINCT m.id_hogar) AS activos, count(*) AS registros {base}", (d1, d2)).fetchone()
    por = c.execute(f"SELECT to_char(l.fecha,'YYYY-MM') AS periodo, m.tipo AS servicio, count(*) AS registros {base} "
                    "GROUP BY 1,2 ORDER BY 1,2", (d1, d2)).fetchall()
    inscritos = c.execute("SELECT count(*) AS n FROM hogar").fetchone()["n"]
    return {"inscritos": inscritos, **tot, "detalle": por}


@app.get("/api/admin/comparacion")
def comparacion(inicio_desde: str, inicio_hasta: str, fin_desde: str, fin_hasta: str,
                u=Depends(administrador), c=Depends(conexion)):
    a = rango(inicio_desde, inicio_hasta, "inicio_")
    b = rango(fin_desde, fin_hasta, "fin_")
    filas = []
    for h in c.execute("SELECT id_hogar FROM hogar ORDER BY 1").fetchall():
        for s, unidad in SERVICIOS.items():
            ls = lecturas_de(c, h["id_hogar"], s)
            def total(r):
                v = [l["consumo"] for l in logic.de_recibo(ls) if l["consumo"] is not None and r[0] <= l["fecha"] <= r[1]]
                return round(sum(v), 3) if v else None
            ini, fin = total(a), total(b)
            filas.append({"participante": f"P-{h['id_hogar']:03d}", "servicio": s, "unidad": unidad, "inicial": ini,
                          "final": fin, "variacion": logic.variacion(ini, fin),
                          "suficiente": ini is not None and fin is not None})
    return filas


@app.get("/api/admin/satisfaccion")
def resumen_satisfaccion(u=Depends(administrador), c=Depends(conexion)):
    r = [x["respuestas"] for x in c.execute("SELECT respuestas FROM encuesta").fetchall()]
    prom = [round(sum(col) / len(col), 2) for col in zip(*r)] if r else []
    return {"respuestas": len(r), "satisfaccion": logic.satisfaccion(r), "promedios": prom}


app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent / "static", html=True), name="web")
