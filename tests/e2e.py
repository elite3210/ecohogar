"""Pruebas de aceptación (HU01, HU02, HU03, HU06), compatibilidad (HU15), tiempos (HU14) y capturas.

Se ejecuta con Playwright contra el entorno de calidad (nunca contra producción).
Variables: BASE, DEMO_EMAIL, DEMO_PASSWORD, ADMIN_EMAIL, ADMIN_PASSWORD, SALIDA.
"""
import json
import os
import time
import uuid
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = os.environ["BASE"]
OUT = Path(os.environ.get("SALIDA", "/out"))
(OUT / "capturas").mkdir(parents=True, exist_ok=True)
resultados = {"aceptacion": [], "compatibilidad": [], "tiempos": []}
CLAVE = "Prueba12345"


def correo():
    return f"qa-{uuid.uuid4().hex[:8]}@prueba.pe"


def registrar(page, mail):
    page.goto(BASE + "/#/registro")
    page.get_by_label("Nombre").fill("Usuario de prueba")
    page.get_by_label("Correo electrónico").fill(mail)
    page.get_by_label("Contraseña", exact=True).fill(CLAVE)
    page.get_by_role("button", name="Registrarme").click()
    expect(page.get_by_role("heading", name="Panel de consumo")).to_be_visible()


def lectura(page, servicio, fecha, valor):
    page.goto(f"{BASE}/#/lecturas/{servicio}")
    expect(page.locator("#ult")).not_to_be_empty()
    page.get_by_label("Tipo de lectura").select_option("recibo")
    page.get_by_label("Fecha de lectura").fill(fecha)
    page.get_by_label("Lectura del medidor").fill(valor)
    page.get_by_role("button", name="Guardar").click()


def hu01_e1(p):
    mail = correo()
    registrar(p, mail)
    p.get_by_role("button", name="opciones de la cuenta").click()
    p.get_by_role("button", name="Salir").click()
    p.get_by_label("Correo electrónico").fill(mail)
    p.get_by_label("Contraseña", exact=True).fill(CLAVE)
    p.get_by_role("button", name="Ingresar").click()
    expect(p.get_by_role("heading", name="Panel de consumo")).to_be_visible()


def hu01_e2(p):
    p.goto(BASE + "/#/ingreso")
    p.get_by_label("Correo electrónico").fill(os.environ["DEMO_EMAIL"])
    p.get_by_label("Contraseña", exact=True).fill("incorrecta1")
    p.get_by_role("button", name="Ingresar").click()
    expect(p.get_by_role("alert")).to_contain_text("Correo o contraseña incorrectos")
    p.goto(BASE + "/#/panel")
    expect(p.get_by_role("heading", name="Panel de consumo")).to_have_count(0)


def valida(servicio, unidad):
    def prueba(p):
        registrar(p, correo())
        lectura(p, servicio, "2026-11-01", "150.5")
        expect(p.locator("#aviso")).to_contain_text(f"Lectura guardada en {unidad}")
        expect(p.locator("#ult")).to_contain_text("150.5")
        p.goto(BASE + "/#/historial")
        p.get_by_label("Servicio").select_option(servicio)
        p.get_by_role("button", name="Aplicar filtro").click()
        expect(p.locator("#res")).to_contain_text("01/11/2026")
    return prueba


def invalida(servicio, fecha, valor, mensaje):
    def prueba(p):
        registrar(p, correo())
        lectura(p, servicio, fecha, valor)
        expect(p.get_by_role("alert")).to_contain_text(mensaje)
        expect(p.get_by_label("Lectura del medidor")).to_have_value(valor)  # conserva lo escrito
        expect(p.locator("#ult")).to_contain_text("Aún no hay registros")
    return prueba


def hu06_e1(p):
    registrar(p, correo())
    for f, v in (("2026-10-01", "100"), ("2026-11-01", "200")):
        lectura(p, "electricidad", f, v)
        expect(p.locator("#aviso")).to_contain_text("Lectura guardada")
        p.locator("#aviso div").evaluate("e => e.remove()")
    p.goto(BASE + "/#/costo")
    p.get_by_label("Vigente desde").fill("2026-01-01")
    p.get_by_label("Precio por unidad").fill("0.60")
    p.get_by_label("Cargos fijos").fill("10")
    p.get_by_role("button", name="Guardar tarifa").click()
    expect(p.locator("#total")).to_have_text("S/ 82.60")  # (100 x 0.60 + 10) x 1.18


def hu06_e2(p):
    registrar(p, correo())
    for f, v in (("2026-10-01", "10"), ("2026-11-01", "25")):
        lectura(p, "agua", f, v)
        expect(p.locator("#aviso")).to_contain_text("Lectura guardada")
        p.locator("#aviso div").evaluate("e => e.remove()")
    p.goto(BASE + "/#/costo")
    expect(p.locator("section.agua")).to_contain_text("Configura la tarifa vigente")
    expect(p.locator("section.agua .cifra")).to_have_count(0)


def avance(p):
    registrar(p, correo())
    for f, v in (("2026-10-01", "100"), ("2026-11-01", "200")):
        lectura(p, "electricidad", f, v)
        expect(p.locator("#aviso")).to_contain_text("Lectura guardada")
        p.locator("#aviso div").evaluate("e => e.remove()")
    p.goto(BASE + "/#/historial")
    fila = p.locator("#fa")
    fila.get_by_label("Fecha del avance").fill("2026-11-11")
    fila.get_by_label("Marca del medidor").fill("150")
    p.get_by_role("button", name="Guardar avance").click()
    expect(fila.get_by_role("alert")).to_contain_text("no puede ser menor")
    fila.get_by_label("Marca del medidor").fill("260")
    p.get_by_role("button", name="Guardar avance").click()
    expect(p.locator("#aviso")).to_contain_text("Avance guardado")
    expect(fila).to_contain_text("Consumido desde entonces: 60 kWh")
    fila.get_by_label("Marca del medidor").fill("270")
    p.get_by_role("button", name="Actualizar avance").click()
    expect(fila).to_contain_text("Consumido desde entonces: 70 kWh")
    p.goto(BASE + "/#/panel")
    expect(p.locator("#sec-electricidad .proyeccion h3")).to_contain_text("próximo recibo")
    expect(p.locator("#sec-electricidad .cifra")).to_have_text("100 kWh")  # el avance no es consumo facturado
    # un segundo recibo en el mismo mes se rechaza
    lectura(p, "electricidad", "2026-11-19", "900")
    expect(p.get_by_role("alert")).to_contain_text("Solo se permite una por mes")
    # en Registrar: corregir la fecha del avance y eliminarlo
    p.goto(BASE + "/#/lecturas/electricidad")
    p.get_by_role("button", name="Editar lectura del 11/11/2026").click()
    p.locator("#fe").get_by_label("Fecha").fill("2026-11-12")
    p.get_by_role("button", name="Guardar cambios").click()
    borrar = p.get_by_role("button", name="Eliminar avance del 12/11/2026")
    expect(borrar).to_be_visible()
    expect(p.get_by_role("button", name="Eliminar", exact=False)).to_have_count(1)  # los recibos no se eliminan
    p.once("dialog", lambda d: d.dismiss())
    borrar.click()
    expect(borrar).to_be_visible()
    p.once("dialog", lambda d: d.accept())
    borrar.click()
    expect(borrar).to_have_count(0)
    # en Historial: eliminar el avance vigente
    p.goto(BASE + "/#/historial")
    p.locator("#fa").get_by_label("Fecha del avance").fill("2026-11-13")
    p.locator("#fa").get_by_label("Marca del medidor").fill("230")
    p.get_by_role("button", name="Guardar avance").click()
    p.once("dialog", lambda d: d.accept())
    p.get_by_role("button", name="Eliminar avance").click()
    expect(p.get_by_role("button", name="Guardar avance")).to_be_visible()


def ojo(p, captura=None):
    for ruta in ("ingreso", "registro"):
        p.goto(f"{BASE}/#/{ruta}")
        expect(p.get_by_role("heading", name="Iniciar sesión" if ruta == "ingreso" else "Crear cuenta")).to_be_visible()
        clave = p.get_by_label("Contraseña", exact=True)
        clave.fill("Ejemplo12345")
        expect(clave).to_have_attribute("type", "password")
        p.get_by_role("button", name="Mostrar contraseña").click()
        expect(clave).to_have_attribute("type", "text")
        expect(clave).to_have_value("Ejemplo12345")
        if captura and ruta == "ingreso":
            p.locator("main .tarjeta").screenshot(path=captura)
        p.get_by_role("button", name="Ocultar contraseña").click()  # se puede ocultar antes
        expect(clave).to_have_attribute("type", "password")
    boton = p.get_by_role("button", name="Mostrar contraseña")
    boton.focus()
    p.keyboard.press("Enter")  # con teclado
    expect(clave).to_have_attribute("type", "text")
    t = time.perf_counter()
    expect(clave).to_have_attribute("type", "password", timeout=8000)  # se oculta sola
    assert 4 <= time.perf_counter() - t <= 7
    expect(p.get_by_role("heading", name="Crear cuenta")).to_be_visible()  # el ojo no envía el formulario
    p.goto(BASE + "/#/ingreso")
    expect(p.get_by_role("heading", name="Iniciar sesión")).to_be_visible()
    p.get_by_label("Correo electrónico").fill("nadie@prueba.pe")
    p.get_by_label("Contraseña", exact=True).fill("incorrecta1")
    p.get_by_role("button", name="Mostrar contraseña").click()
    p.get_by_role("button", name="Ingresar").click()
    expect(p.get_by_label("Contraseña", exact=True)).to_have_attribute("type", "password")  # al enviar se oculta


def contador(p):
    registrar(p, correo())
    expect(p.locator("#campana .globo")).to_be_hidden()
    p.goto(BASE + "/#/alertas")
    p.locator("form[data-s=electricidad] input").fill("50")
    p.locator("form[data-s=electricidad] button").click()
    expect(p.locator("#aviso")).to_contain_text("Umbral guardado")
    for f, v in (("2026-10-01", "100"), ("2026-11-01", "200")):
        lectura(p, "electricidad", f, v)
        expect(p.locator("#res" if f.endswith("11-01") else "#ult")).not_to_be_empty()
    expect(p.locator("#campana .globo")).to_have_text("1")
    p.locator("#campana").click()
    p.get_by_role("button", name="Marcar como revisada").click()
    expect(p.locator("#campana .globo")).to_be_hidden()


def hu01_e4(p):
    registrar(p, correo())
    perfil = p.get_by_role("button", name="opciones de la cuenta")
    expect(p.locator("#u-nombre")).to_have_text("Usuario")
    expect(p.locator("#u-rol")).to_have_text("Usuario")
    perfil.click()
    p.get_by_role("button", name="Salir").click()
    expect(p.get_by_role("heading", name="Iniciar sesión")).to_be_visible()
    expect(p.locator("#usuario")).to_be_hidden()


def sin_tipo(servicio):
    def prueba(p):
        registrar(p, correo())
        p.goto(f"{BASE}/#/lecturas/{servicio}")
        expect(p.locator("#ult")).not_to_be_empty()
        p.get_by_label("Fecha de lectura").fill("2026-11-01")
        p.get_by_label("Lectura del medidor").fill("150.5")
        p.get_by_role("button", name="Guardar").click()
        expect(p.get_by_role("alert")).to_contain_text("Indica si es una lectura del recibo o un avance")
        expect(p.locator("#ult")).to_contain_text("Aún no hay registros")
    return prueba


ACEPTACION = [
    ("HU01", 1, hu01_e1), ("HU01", 2, hu01_e2), ("HU01", 3, ojo), ("HU01", 4, hu01_e4),
    ("HU02", 3, sin_tipo("agua")), ("HU03", 3, sin_tipo("electricidad")),
    ("HU02", 1, valida("agua", "m³")), ("HU02", 2, invalida("agua", "2026-11-01", "-4", "no puede ser negativo")),
    ("HU03", 1, valida("electricidad", "kWh")), ("HU03", 2, invalida("electricidad", "", "300", "fecha es obligatoria")),
    ("HU06", 1, hu06_e1), ("HU06", 2, hu06_e2),
]
VISTAS = {"usuario": ["panel", "lecturas/electricidad", "lecturas/agua", "historial", "costo", "alertas", "recomendaciones", "recibos", "encuesta"],
          "admin": ["admin", "comparacion", "satisfaccion"]}


def entrar(browser, rol, **opciones):
    ctx = browser.new_context(**opciones)
    page = ctx.new_page()
    clave = "ADMIN" if rol == "admin" else "DEMO"
    r = ctx.request.post(BASE + "/api/ingreso", headers={"X-Requested-With": "app"},
                         data={"correo": os.environ[clave + "_EMAIL"], "clave": os.environ[clave + "_PASSWORD"]})
    assert r.ok, r.text()
    return ctx, page


def abrir(page, vista):
    t = time.perf_counter()
    page.goto(f"{BASE}/#/{vista}")
    expect(page.locator("#contenido h1")).to_be_visible()
    expect(page.locator("#cargando")).to_be_hidden()
    page.wait_for_load_state("networkidle")
    return time.perf_counter() - t


with sync_playwright() as pw:
    for motor in ("chromium", "firefox", "webkit"):
        browser = getattr(pw, motor).launch()
        for hu, n, prueba in ACEPTACION:
            ctx = browser.new_context(locale="es-PE", timezone_id="America/Lima")
            page = ctx.new_page()
            page.set_default_timeout(15000)
            t, error = time.perf_counter(), None
            try:
                prueba(page)
                if motor == "chromium":
                    page.evaluate("() => window.scrollTo(0, 0)")  # la barra fija queda en su sitio
                    page.wait_for_timeout(300)
                    page.screenshot(path=OUT / "capturas" / f"at_{hu}_e{n}.png", full_page=True)
            except Exception as e:  # se registra y se continúa
                error = str(e)[:500]
                page.screenshot(path=OUT / "capturas" / f"FALLO_{motor}_{hu}_e{n}.png")
            resultados["aceptacion"].append({"motor": motor, "hu": hu, "escenario": n, "ok": error is None,
                                             "segundos": round(time.perf_counter() - t, 2), "error": error})
            print(motor, hu, n, "OK" if error is None else "FALLO " + error, flush=True)
            ctx.close()
        ctx = browser.new_context()
        page = ctx.new_page()
        contador(page)  # si falla, detiene la ejecución
        print(motor, "contador de alertas OK", flush=True)
        ctx.close()
        ctx = browser.new_context(locale="es-PE", timezone_id="America/Lima")
        avance(ctx.new_page())
        print(motor, "avance de lectura OK", flush=True)
        ctx.close()
        for ancho in (1280, 320):
            ctx = browser.new_context(viewport={"width": ancho, "height": 700})
            pagina = ctx.new_page()
            ojo(pagina, OUT / "capturas" / "ingreso_clave.png" if motor == "chromium" and ancho == 1280 else None)
            assert pagina.evaluate("() => document.documentElement.scrollWidth - window.innerWidth") <= 0
            ctx.close()
        print(motor, "ver contraseña OK", flush=True)
        ctx, page = entrar(browser, "usuario", viewport={"width": 375, "height": 740})
        retenidas = []
        page.route("**/api/proyeccion*", lambda r: retenidas.append(r))  # demora forzada (HU14)
        page.goto(BASE + "/#/panel")
        aviso = page.locator("#cargando")
        expect(aviso).to_be_visible()
        caja = aviso.bounding_box()
        assert caja["x"] > 187 and caja["y"] > 650, caja  # abajo a la derecha
        expect(aviso).to_have_css("background-color", "rgba(0, 0, 0, 0)")
        if motor == "chromium":
            page.screenshot(path=OUT / "capturas" / "movil_cargando.png")
        for _ in range(100):
            if retenidas:
                break
            page.wait_for_timeout(50)
        retenidas[0].continue_()
        expect(aviso).to_be_hidden()
        print(motor, "indicador de carga OK", flush=True)
        ctx.close()
        for ancho, alto, nombre in ((1280, 800, "escritorio"), (375, 740, "movil")):
            for rol, vistas in VISTAS.items():
                ctx, page = entrar(browser, rol, viewport={"width": ancho, "height": alto}, locale="es-PE")
                for v in vistas:
                    seg = abrir(page, v)
                    if v == "panel":  # HU16: proyección, tarifas y cambio de modelo
                        expect(page.locator(".proyeccion h3").first).to_contain_text("próximo recibo (hacia el 07/12/2026)")
                        expect(page.locator("#sec-agua .proyeccion h3")).to_contain_text("Proyección para 2026-12")
                        expect(page.locator("canvas")).to_have_count(4)
                        calculo = page.locator("#sec-electricidad details.info").first
                        expect(calculo.get_by_text("Ritmo mixto")).to_be_hidden()
                        calculo.locator("summary").click()
                        expect(calculo.get_by_text("Ritmo mixto")).to_be_visible()
                        if motor == "chromium":
                            page.evaluate("() => window.scrollTo(0, 0)")
                            page.wait_for_timeout(600)  # redibujo de los gráficos
                            page.screenshot(path=OUT / "capturas" / f"{nombre}_panel_avance.png", full_page=True)
                        calculo.locator("summary").click()
                        bloque = page.locator("#sec-electricidad details.info").nth(1)  # explicaciones plegadas
                        expect(bloque.get_by_text("Rango orientativo")).to_be_hidden()
                        expect(bloque.locator(".etiqueta")).to_be_visible()
                        bloque.locator("summary").click()
                        expect(bloque.get_by_text("Rango orientativo")).to_be_visible()
                        if motor == "chromium":
                            page.evaluate("() => window.scrollTo(0, 0)")
                            page.wait_for_timeout(600)
                            page.screenshot(path=OUT / "capturas" / f"{nombre}_panel_detalles.png", full_page=True)
                        bloque.locator("summary").focus()
                        page.keyboard.press("Enter")  # también con teclado
                        expect(bloque.get_by_text("Rango orientativo")).to_be_hidden()
                        antes = page.locator("#sec-agua .proyeccion .grande").inner_text()
                        luz = page.locator("#sec-electricidad .proyeccion .grande").inner_text()
                        if motor == "chromium":
                            page.screenshot(path=OUT / "capturas" / f"{nombre}_panel.png", full_page=True)
                        page.get_by_label("Modelo de estimación").select_option("movil")
                        expect(page.locator("#sec-agua .proyeccion .grande")).not_to_have_text(antes)
                        expect(page.locator("#sec-electricidad")).to_contain_text("Según el historial (medias móviles de 4 periodos)")
                        expect(page.locator("#sec-electricidad .proyeccion .grande")).to_have_text(luz)  # el avance no depende del modelo
                        if motor == "chromium":
                            page.evaluate("() => window.scrollTo(0, 0)")
                            page.wait_for_timeout(600)  # redibujo de los gráficos
                            page.screenshot(path=OUT / "capturas" / f"{nombre}_panel_movil.png", full_page=True)
                        page.get_by_label("Modelo de estimación").select_option("lineal")
                        expect(page.locator("#sec-agua .proyeccion .grande")).to_have_text(antes)
                    if v == "historial":  # última fila: avance vigente editable
                        expect(page.locator("#fa h3")).to_have_text("Avance actual de tu medidor")
                        expect(page.locator("#fa").get_by_label("Marca del medidor")).to_have_value("129500")
                        expect(page.get_by_role("button", name="Actualizar avance")).to_be_visible()
                    campana = page.locator("#campana")  # icono de alertas en la barra superior
                    if rol == "usuario":
                        expect(campana.locator(".globo")).to_have_text("6")
                        expect(campana).to_have_accessible_name("Alertas: 6 sin revisar")
                        expect(page.get_by_role("link", name="Ver alertas")).to_have_count(0)
                        if v == "panel":
                            perfil = page.locator("#perfil")  # menú de la cuenta
                            expect(perfil).to_have_accessible_name("Hogar, Usuario: opciones de la cuenta")
                            expect(page.locator("#u-nombre")).to_have_text("Hogar")
                            expect(page.locator("#u-rol")).to_be_visible()
                            n_, r_ = page.locator("#u-nombre").bounding_box(), page.locator("#u-rol").bounding_box()
                            assert r_["y"] >= n_["y"] + n_["height"] - 2, "el rol va debajo del nombre"
                            a, b = campana.bounding_box(), perfil.bounding_box()
                            assert a["x"] + a["width"] <= b["x"] and abs((a["y"] + a["height"] / 2) - (b["y"] + b["height"] / 2)) < 4, (a, b)
                            salir = page.locator("#salir")
                            expect(salir).to_be_hidden()
                            perfil.click()
                            expect(salir).to_be_visible()
                            expect(salir).to_be_in_viewport(ratio=1)
                            caja = page.locator("#opciones").bounding_box()
                            assert caja["x"] >= 0 and caja["x"] + caja["width"] <= ancho, caja
                            if motor == "chromium":
                                page.screenshot(path=OUT / "capturas" / f"{nombre}_cuenta.png", clip={"x": 0, "y": 0, "width": ancho, "height": 210})
                            page.keyboard.press("Escape")
                            expect(salir).to_be_hidden()
                            expect(perfil).to_be_focused()
                            page.keyboard.press("Enter")  # abre con teclado
                            expect(salir).to_be_visible()
                            page.mouse.click(4, 400)  # pulsar fuera (margen lateral) lo cierra
                            expect(salir).to_be_hidden()
                            if motor == "chromium":
                                page.screenshot(path=OUT / "capturas" / f"{nombre}_barra.png", clip={"x": 0, "y": 0, "width": ancho, "height": 110})
                            campana.click()
                            expect(page.get_by_role("heading", name="Alertas de consumo")).to_be_visible()
                            abrir(page, v)
                    else:
                        expect(campana).to_be_hidden()
                        expect(page.locator("#u-rol")).to_have_text("Administrador")
                    page.mouse.wheel(0, 4000) if nombre == "escritorio" else page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
                    page.wait_for_timeout(250)  # la barra superior permanece fija al desplazarse
                    assert abs(page.locator("header").bounding_box()["y"]) < 1, f"barra no fija en {v}"
                    if motor == "chromium" and v == "panel" and rol == "usuario":
                        page.screenshot(path=OUT / "capturas" / f"{nombre}_barra_fija.png")
                    if nombre == "movil" and v == "panel":  # menús accesibles con la pantalla desplazada
                        page.get_by_role("button", name="Menú").click()
                        ultimo = page.locator("#menu a").last
                        ultimo.scroll_into_view_if_needed()
                        expect(ultimo).to_be_in_viewport()
                        page.locator("#perfil").click()  # abrir la cuenta cierra el menú
                        expect(ultimo).to_be_hidden()
                        expect(page.locator("#salir")).to_be_in_viewport()
                        page.locator("#perfil").click()
                    page.evaluate("() => window.scrollTo(0, 0)")
                    sobra = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
                    resultados["compatibilidad"].append({"motor": motor, "pantalla": nombre, "vista": v, "ok": sobra <= 0, "desborde_px": sobra})
                    if motor == "chromium":
                        resultados["tiempos"].append({"pantalla": nombre, "vista": v, "segundos": round(seg, 3)})
                        page.screenshot(path=OUT / "capturas" / f"{nombre}_{v.replace('/', '_')}.png", full_page=True)
                ctx.close()
        ctx, page = entrar(browser, "admin", viewport={"width": 320, "height": 640})
        abrir(page, "admin")
        page.locator("#perfil").click()
        expect(page.locator("#salir")).to_be_in_viewport(ratio=1)
        assert page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth") <= 0
        page.locator("#salir").click()
        expect(page.get_by_role("heading", name="Iniciar sesión")).to_be_visible()
        expect(page.locator("#usuario")).to_be_hidden()
        print(motor, "menú de cuenta OK", flush=True)
        ctx.close()
        if motor == "chromium":
            for ancho, nombre in ((1280, "escritorio"), (375, "movil")):
                ctx = browser.new_context(viewport={"width": ancho, "height": 760})
                page = ctx.new_page()
                for v in ("ingreso", "registro"):
                    abrir(page, v)
                    page.screenshot(path=OUT / "capturas" / f"{nombre}_{v}.png", full_page=True)
                ctx.close()
        browser.close()

(OUT / "e2e.json").write_text(json.dumps(resultados, indent=1, ensure_ascii=False))
for k in ("aceptacion", "compatibilidad"):
    print(k, sum(x["ok"] for x in resultados[k]), "/", len(resultados[k]))
print("tiempo máximo", max(x["segundos"] for x in resultados["tiempos"]))
