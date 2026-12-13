"""Carga la cuenta de demostración a partir de los recibos reales (solo la primera hoja).

Antes de subir cada PDF se censuran de forma definitiva nombre, DNI, dirección, suministro,
medidor, número de recibo, QR y código de barras. Los originales no se modifican.
El agua no tiene recibos: sus lecturas son datos de ejemplo y quedan marcadas como tales.

Uso (en el servidor):  python cargar_demo.py [--sin-censura]    (requiere pymupdf y httpx)
"""
import json
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import httpx
import pymupdf

RAIZ = Path(__file__).resolve().parent.parent
RECIBOS = RAIZ.parent / "documentos" / "recibos"
ENV = dict(l.split("=", 1) for l in (RAIZ / ".env").read_text().splitlines() if "=" in l)
URL = os.getenv("API", "http://127.0.0.1:8030/api/")
# Zonas a censurar, como fracción (x0, y0, x1, y1) de la hoja
ZONAS = [(0.62, 0.024, 1.0, 0.171), (0.0, 0.078, 0.58, 0.112), (0.04, 0.128, 0.105, 0.171)]


def fila(pagina, etiqueta):
    """Número escrito a la derecha de una etiqueta, en la misma línea."""
    r = pagina.search_for(etiqueta)[-1]
    medio = (r.y0 + r.y1) / 2
    for w in sorted(pagina.get_text("words"), key=lambda w: w[0]):
        if w[0] > r.x1 and w[1] <= medio <= w[3] and re.fullmatch(r"-?[\d,]+\.\d+", w[4]):
            return float(w[4].replace(",", ""))
    raise ValueError(f"No se encontró el importe de «{etiqueta}»")


def leer(ruta):
    p = pymupdf.open(ruta)[0]
    t = p.get_text()
    fechas = [date(int(a), int(m), int(d)) for d, m, a in re.findall(r"\((\d\d)/(\d\d)/(\d{4})\)", t)]
    m = re.search(r"\n(\d{5,7})\n(\d{5,7})\nLectura Actual", t)
    kwh, precio = re.search(r"(\d+)kWh al precio de S/ ([\d.]+)", t).groups()
    aporte = fila(p, "Aporte Ley")
    return {"anterior_fecha": min(fechas), "fecha": max(fechas), "actual": int(m.group(1)), "anterior": int(m.group(2)),
            "kwh": int(kwh), "precio": float(precio), "aporte": aporte,
            "fijos": round(fila(p, "Cargo Fijo") + fila(p, "Reposic.") + fila(p, "Alumbrado"), 2),
            "importe_mes": round(fila(p, "SUBTOTAL Mes Actual") + fila(p, "I.G.V.") + aporte, 2), "archivo": ruta}


def primera_hoja(ruta, censurar):
    doc = pymupdf.open(ruta)
    doc.select([0])
    p = doc[0]
    if censurar:
        w, h = p.rect.width, p.rect.height
        for a, b, c, d in ZONAS:
            p.add_redact_annot(pymupdf.Rect(a * w, b * h, c * w, d * h), fill=(0.55, 0.55, 0.55))
        p.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
    doc.set_metadata({})
    return doc.tobytes(garbage=4, deflate=True)


def main():
    censurar = "--sin-censura" not in sys.argv
    datos = sorted((leer(r) for r in RECIBOS.glob("*.pdf")), key=lambda d: d["fecha"])
    for a, b in zip(datos, datos[1:]):
        assert a["actual"] == b["anterior"], "Los recibos no son consecutivos"
    for d in datos:
        assert d["actual"] - d["anterior"] == d["kwh"], "Consumo inconsistente"

    def avance_demo(c, ok):
        """Avance de ejemplo posterior al último recibo (valor ilustrativo, no es del medidor real)."""
        ls = ok(c.get("lecturas", params={"servicio": "electricidad"})).json()["lecturas"]
        nuevo = {"servicio": "electricidad", "clase": "avance", "fecha": "2026-11-28", "valor": 129500,
                 "observacion": "Avance (dato de ejemplo)"}
        previa = next((l for l in ls if l["fecha"] == nuevo["fecha"]), None)
        if previa:
            ok(c.put(f"lecturas/{previa['id_lectura']}", json=nuevo))
        else:
            ok(c.post("lecturas", json=nuevo))

    c = httpx.Client(base_url=URL, headers={"X-Requested-With": "app"}, timeout=30)

    def ok(r):
        if r.status_code >= 300:
            sys.exit(f"{r.request.method} {r.request.url}: {r.status_code} {r.text}")
        return r

    cred = {"correo": ENV["DEMO_EMAIL"], "clave": ENV["DEMO_PASSWORD"]}
    if c.post("ingreso", json=cred).status_code != 200:
        ok(c.post("registro", json={"nombre": "Hogar de demostración", **cred}))
    if ok(c.get("lecturas", params={"servicio": "electricidad"})).json()["lecturas"]:
        print("La cuenta ya tiene lecturas: solo se actualizan los recibos.")
    else:
        ok(c.post("lecturas", json={"servicio": "electricidad", "fecha": str(datos[0]["anterior_fecha"]),
                                    "valor": datos[0]["anterior"], "observacion": "Lectura inicial (recibo)"}))
        for d in datos:
            ok(c.post("tarifas", json={"servicio": "electricidad", "vigencia_desde": str(d["anterior_fecha"] + timedelta(1)),
                                       "valor_unitario": d["precio"], "cargo_fijo": d["fijos"], "igv": 18,
                                       "cargo_unitario_sin_igv": round(d["aporte"] / d["kwh"], 4)}))
            ok(c.post("lecturas", json={"servicio": "electricidad", "fecha": str(d["fecha"]), "valor": d["actual"],
                                        "observacion": "Lectura tomada del recibo"}))
        # Agua: datos de ejemplo
        valor = 1520
        fechas = [datos[0]["anterior_fecha"]] + [d["fecha"] for d in datos]
        ok(c.post("tarifas", json={"servicio": "agua", "vigencia_desde": str(fechas[0]), "valor_unitario": 5.0,
                                   "cargo_fijo": 5.0, "igv": 18}))
        for f, consumo in zip(fechas, [0, 16, 17, 15, 16, 18, 15, 14, 15, 16, 17, 22]):
            valor += consumo
            ok(c.post("lecturas", json={"servicio": "agua", "fecha": str(f), "valor": valor,
                                        "observacion": "Dato de ejemplo (sin recibo)"}))
        ok(c.put("umbrales/electricidad", json={"limite": 700}))
        ok(c.put("umbrales/agua", json={"limite": 18}))
    avance_demo(c, ok)
    guardados = {r["periodo"]: r["id_recibo"] for r in ok(c.get("recibos")).json() if r["servicio"] == "electricidad"}
    for d in datos:
        periodo = d["fecha"].strftime("%Y-%m")
        if periodo in guardados:
            ok(c.delete(f"recibos/{guardados[periodo]}"))
        ok(c.post("recibos", data={"servicio": "electricidad", "periodo": periodo, "importe": str(d["importe_mes"])},
                  files={"archivo": (f"recibo-luz-{periodo}.pdf", primera_hoja(d["archivo"], censurar), "application/pdf")}))

    # Precisión del estimador (OE02): con la tarifa del mismo mes y con la del mes anterior
    filas = []
    for previo, d in zip([None] + datos, datos):
        def estimar(t):
            return round((d["kwh"] * t["precio"] + t["fijos"]) * 1.18 + d["kwh"] * round(t["aporte"] / t["kwh"], 4), 2)
        f = {"periodo": d["fecha"].strftime("%Y-%m"), "kwh": d["kwh"], "recibo": d["importe_mes"], "estimado": estimar(d)}
        f["error"] = round(abs(f["estimado"] - f["recibo"]) / f["recibo"] * 100, 2)
        if previo:
            f["estimado_previo"] = estimar(previo)
            f["error_previo"] = round(abs(f["estimado_previo"] - f["recibo"]) / f["recibo"] * 100, 2)
        filas.append(f)
    salida = RAIZ / "resultados"
    salida.mkdir(exist_ok=True)
    (salida / "precision.json").write_text(json.dumps(filas, indent=1))
    for f in filas:
        print(f)


if __name__ == "__main__":
    main()
