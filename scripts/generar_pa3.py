"""Genera el informe PA3 (Word, Arial 12) y las diapositivas a partir de los resultados reales de las pruebas.

Uso: python generar_pa3.py   (requiere python-docx, python-pptx y pymupdf)
"""
import json
import re
import sys
from pathlib import Path

import pymupdf
from docx import Document
from docx.enum.section import WD_ORIENT  # noqa: F401
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from pptx import Presentation
from pptx.dml.color import RGBColor as PRGB
from pptx.util import Inches, Pt as PPt

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
from backend import logic  # noqa: E402
RES = APP / "resultados"
CAP = RES / "e2e" / "capturas"
OUT = APP.parent / "entregables"
OUT.mkdir(exist_ok=True)
URL = "https://grupoe.heinzsport.com"
ENV = dict(l.split("=", 1) for l in (APP / ".env").read_text().splitlines() if "=" in l)

e2e = json.loads((RES / "e2e" / "e2e.json").read_text())
prec = json.loads((RES / "precision.json").read_text())
carga = [json.loads((RES / "carga" / f"carga_{u}.json").read_text()) for u in (10, 25, 50)]
pt = (RES / "pytest.txt").read_text()
N_PYTEST = int(re.search(r"(\d+) passed", pt).group(1))
COBERTURA = re.search(r"TOTAL\s+\d+\s+\d+\s+(\d+)%", pt).group(1)
AT_OK, AT = sum(x["ok"] for x in e2e["aceptacion"]), len(e2e["aceptacion"])
CO_OK, CO = sum(x["ok"] for x in e2e["compatibilidad"]), len(e2e["compatibilidad"])
TMAX = max(x["segundos"] for x in e2e["tiempos"])
previos = [f for f in prec if "error_previo" in f]
ERR_PREV = sum(f["error_previo"] for f in previos) / len(previos)
DENTRO = sum(f["error_previo"] <= 20 for f in previos)

INTEGRANTES = [("Arroyo García, Renato Mario", "Product Owner"), ("Colque Cornejo, Lucinda Roxana", "Developer"),
               ("Figueroa Espinoza, Mavel Missela", "Developer"), ("Maldonado Laura, Diego Jorge", "Developer"),
               ("Mandujano Condor, Elí Nelson", "Scrum Master"), ("Quintana Limaymanta, Yomar Willians", "Developer")]

# id, título, historia, épica, sprint, release, horas, puntos, tareas, [escenarios (nombre, dado, cuando, entonces)]
HU = [
 ("HU01", "Registro, inicio y cierre de sesión", "Como usuario, quiero crear una cuenta, iniciar y cerrar sesión viendo qué cuenta está activa, para acceder de forma segura a mi información.", "E01", 1, 1, 5, 3,
  "Diseñar formularios; definir validaciones; implementar autenticación y sesión; mostrar temporalmente la contraseña; crear el menú de cuenta con nombre, rol y salida; probar.",
  [("Datos válidos", "el visitante está en el formulario de registro y no tiene cuenta", "ingresa nombre, correo válido y contraseña de 8 o más caracteres con letras y números", "el sistema crea la cuenta, inicia la sesión y muestra el panel de consumo"),
   ("Credenciales incorrectas", "el usuario tiene cuenta y está en el inicio de sesión", "ingresa una contraseña incorrecta o deja un campo vacío", "el sistema niega el acceso, muestra un mensaje comprensible y mantiene protegido el panel"),
   ("Ver la contraseña", "el visitante escribió su contraseña en el ingreso o el registro", "pulsa el icono del ojo", "la contraseña se muestra y vuelve a ocultarse a los 5 segundos, al pulsar otra vez o al enviar el formulario"),
   ("Cuenta y salida", "el usuario inició sesión", "pulsa su nombre o avatar en la barra superior y elige «Salir»", "ve antes su primer nombre y su rol, y la sesión se cierra mostrando el inicio de sesión")]),
 ("HU02", "Registro de lecturas de agua (m³)", "Como usuario, quiero registrar mis lecturas de agua (m³), para controlar mi consumo hídrico.", "E01", 1, 1, 6, 3,
  "Diseñar formulario; exigir el tipo de lectura; validar fecha y valor; guardar; mostrar confirmación e historial.",
  [("Lectura válida", "el usuario inició sesión y está en el formulario de agua", "elige el tipo de lectura, ingresa una fecha válida y una lectura mayor o igual que la anterior y presiona Guardar", "el sistema guarda la lectura en m³, confirma y la muestra en el historial"),
   ("Lectura inválida", "el usuario está en el formulario de agua", "ingresa un valor negativo, no numérico o deja vacío un campo obligatorio", "el sistema no guarda e indica el campo que debe corregirse"),
   ("Sin tipo de lectura", "el usuario está en el formulario de agua", "completa fecha y valor sin indicar si es recibo o avance", "el sistema no guarda y pide indicar el tipo de lectura")]),
 ("HU03", "Registro de lecturas de electricidad (kWh)", "Como usuario, quiero registrar mis lecturas de electricidad (kWh), para controlar mi consumo energético.", "E01", 1, 1, 6, 3,
  "Diseñar formulario; exigir el tipo de lectura; validar fecha y valor; guardar; verificar el historial.",
  [("Lectura válida", "el usuario inició sesión y está en el formulario de electricidad", "elige el tipo de lectura, ingresa una fecha válida y una lectura mayor o igual que la anterior y presiona Guardar", "el sistema guarda la lectura en kWh y la muestra en el historial"),
   ("Lectura inválida o incompleta", "el usuario está en el formulario de electricidad", "ingresa un valor inválido o no completa la fecha", "el sistema rechaza el registro, conserva lo escrito y muestra el mensaje de validación"),
   ("Sin tipo de lectura", "el usuario está en el formulario de electricidad", "completa fecha y valor sin indicar si es recibo o avance", "el sistema no guarda y pide indicar el tipo de lectura")]),
 ("HU04", "Visualización separada del consumo", "Como usuario, quiero visualizar por separado mi consumo de agua y electricidad, para identificar qué recurso utilizo más.", "E01", 2, 1, 5, 3,
  "Diseñar panel; calcular consumo mensual por servicio; generar gráficos; validar con datos de prueba.",
  [("Con lecturas", "el usuario tiene lecturas de ambos servicios", "ingresa al panel", "ve agua (m³) y electricidad (kWh) en secciones diferenciadas con gráficos que coinciden con las lecturas"),
   ("Servicio sin lecturas", "solo hay lecturas de un servicio", "ingresa al panel", "ve el gráfico del servicio con datos y un mensaje en el otro")]),
 ("HU05", "Historial de consumo por fechas", "Como usuario, quiero consultar mi historial por fechas, para comparar mis consumos entre periodos.", "E01", 2, 1, 8, 5,
  "Diseñar filtros de fecha; validar el rango; consultar lecturas por periodo; probar rangos con y sin datos.",
  [("Filtro con resultados", "hay lecturas en distintos meses", "selecciona fecha inicial y final y aplica el filtro", "ve las lecturas del periodo en orden cronológico, identificadas como recibo o avance"),
   ("Rango vacío o inválido", "está en el historial", "elige un periodo sin lecturas o una fecha final anterior a la inicial", "el sistema informa que no hay registros o pide corregir el rango")]),
 ("HU06", "Estimación del costo", "Como usuario, quiero conocer el costo estimado de mis consumos, para anticipar el importe de mis recibos.", "E02", 3, 2, 8, 5,
  "Registrar tarifas; definir la fórmula; programar la estimación; comparar con casos de referencia.",
  [("Con tarifa", "hay tarifa vigente y consumo en el periodo", "consulta el costo estimado", "ve el importe por servicio y el total, con error máximo de 5 % frente al cálculo de referencia"),
   ("Sin tarifa", "no hay tarifa vigente para un servicio", "consulta el costo", "no se muestra importe para ese servicio y se pide configurar la tarifa")]),
 ("HU07", "Alerta por consumo superior al umbral", "Como usuario, quiero recibir una alerta cuando mi consumo supere el umbral, para revisar mis hábitos.", "E02", 3, 2, 6, 3,
  "Definir umbral mensual; comparar el consumo facturado; mostrar el aviso y el icono con contador en la barra superior; probar.",
  [("Sobre el umbral", "hay un umbral definido", "registra una lectura que hace que el consumo del mes lo supere", "aparece una alerta con servicio, consumo y umbral, y el icono de mensajes de la barra superior muestra el número de alertas sin revisar en rojo"),
   ("Dentro del rango", "hay un umbral definido", "registra una lectura y el consumo queda igual o por debajo", "se guarda la lectura y no se genera alerta"),
   ("Revisión desde la barra superior", "hay alertas sin revisar", "pulsa el icono de mensajes y marca una como revisada", "el contador disminuye y el globo desaparece cuando llega a cero")]),
 ("HU08", "Recomendaciones de ahorro", "Como usuario, quiero recibir recomendaciones según mi consumo, para reducir el uso innecesario.", "E02", 4, 2, 5, 3,
  "Definir reglas; relacionarlas con el servicio; mostrarlas; validar escenarios.",
  [("Incremento detectado", "el consumo subió más de 10 % o superó el umbral", "ingresa a Consejos", "ve recomendaciones de ese servicio en lenguaje sencillo"),
   ("Sin variaciones", "el consumo está dentro de lo habitual", "ingresa a Consejos", "ve consejos generales")]),
 ("HU09", "Corrección de una lectura", "Como usuario, quiero corregir una lectura registrada, para mantener mi historial actualizado.", "E02", 4, 2, 5, 3,
  "Diseñar la edición; recuperar la lectura; validar; guardar y recalcular.",
  [("Edición válida", "existe una lectura propia", "modifica el valor por otro válido y guarda", "se actualiza el historial y se recalculan consumo, costo y alertas"),
   ("Edición inválida o ajena", "existe una lectura registrada", "intenta guardar un valor inválido o editar la de otro usuario", "el sistema rechaza y conserva el valor original")]),
 ("HU10", "Resumen de actividad de participantes", "Como administrador, quiero un resumen de actividad, para supervisar la prueba piloto.", "E02", 4, 2, 5, 3,
  "Definir indicadores; consultar registros; construir el resumen; verificar con datos de prueba.",
  [("Resumen por periodo", "el administrador inició sesión", "consulta un periodo", "ve participantes activos y registros, sin datos personales"),
   ("Sin rol", "un usuario sin rol administrador inició sesión", "intenta abrir el resumen", "el sistema deniega el acceso")]),
 ("HU11", "Comparación del consumo inicial y final", "Como administrador, quiero comparar el consumo inicial y final de cada participante, para evaluar el cambio.", "E03", 5, 3, 6, 3,
  "Definir periodos; recuperar lecturas; calcular variación; mostrar la tabla.",
  [("Datos completos", "el participante tiene consumo en ambos periodos", "genera la comparación", "ve ambos consumos y la variación porcentual"),
   ("Datos insuficientes", "falta consumo en un periodo", "genera la comparación", "se indica «Datos insuficientes» y no se calcula variación")]),
 ("HU12", "Satisfacción de los usuarios", "Como administrador, quiero recopilar la satisfacción de los usuarios, para evaluar la aceptación.", "E03", 5, 3, 4, 2,
  "Diseñar encuesta; registrar respuestas; calcular el porcentaje; mostrar el resumen.",
  [("Encuesta respondida", "el participante usó la plataforma", "completa y envía la encuesta", "se registra y se actualiza el porcentaje de satisfacción"),
   ("Incompleta o duplicada", "está en la encuesta", "la envía incompleta o por segunda vez", "no se contabiliza y se muestra el motivo")]),
 ("HU13", "Protección de datos y accesos (RNF)", "Como responsable del proyecto, necesito proteger datos y accesos, para preservar la confidencialidad.", "E03", 5, 3, 6, 3,
  "Definir permisos; restringir datos privados; validar entradas y sesiones; probar accesos.",
  [("Acceso según rol", "un usuario autenticado tiene un rol", "usa las funciones permitidas", "accede solo a la información que le corresponde"),
   ("No autorizado", "no hay sesión o permiso", "intenta acceder a un recurso protegido", "se rechaza la solicitud sin exponer información")]),
 ("HU14", "Tiempo de respuesta (RNF)", "Como usuario, necesito pantallas rápidas, para usar la plataforma sin demoras.", "E03", 5, 3, 5, 3,
  "Definir escenarios; medir tiempos; identificar lentitud; repetir pruebas.",
  [("Carga normal", "la plataforma está en calidad con carga normal", "abre panel, historial o registro", "cada pantalla responde en 3 segundos como máximo"),
   ("Demora o fallo", "una consulta demora o falla", "el usuario espera", "ve «Cargando…» sin recuadro en la esquina inferior derecha, sin cubrir la barra superior, y ante un fallo un mensaje que permite reintentar sin perder lo escrito")]),
 ("HU15", "Navegadores y tamaños de pantalla (RNF)", "Como usuario, necesito que la plataforma se adapte a navegadores y pantallas, para usarla en computadora o celular.", "E03", 5, 3, 5, 3,
  "Definir navegadores y resoluciones; revisar diseño adaptable; ejecutar pruebas; corregir problemas.",
  [("Compatibilidad", "accede desde Chrome, Edge, Firefox o Safari", "navega por las vistas principales", "se muestran correctamente con todas sus funciones"),
   ("Móvil", "accede desde una pantalla angosta", "abre el panel y registra una lectura", "el contenido se reorganiza sin desplazamiento horizontal"),
   ("Barra superior fija", "una pantalla es más alta que la ventana", "se desplaza verticalmente", "la barra superior permanece visible con el menú, las alertas y la cuenta")]),
 ("HU16", "Tendencia, proyección y evolución de tarifas", "Como usuario, quiero ver la tendencia de mi consumo, la proyección del siguiente periodo y el cambio de las tarifas, para anticipar gastos y entender sus causas.", "E02", 5, 3, 8, 5,
  "Programar regresión lineal y medias móviles de 4 periodos; calcular proyección, costo y confiabilidad; graficar estimación y tarifas; plegar las explicaciones; probar.",
  [("Con datos suficientes", "hay al menos 3 periodos con consumo (4 para las medias móviles)", "ingresa al panel y elige un modelo", "ve la línea de estimación sobre el consumo, la proyección del siguiente periodo con su costo y el gráfico de tarifas"),
   ("Datos insuficientes", "no hay periodos suficientes", "ingresa al panel", "se indica cuántos periodos se necesitan y no se muestra una proyección"),
   ("Explicaciones plegadas", "el panel muestra una proyección", "abre «Detalles de la estimación»", "ve el cálculo y sus límites; con el desplegable cerrado solo quedan a la vista el valor, el costo y la advertencia de confiabilidad")]),
 ("HU17", "Gestión de recibos en PDF", "Como usuario, quiero guardar y corregir mis recibos mensuales en PDF, para respaldar mis consumos y contrastar el costo estimado.", "E01", 5, 3, 6, 3,
  "Validar el PDF y conservar la primera hoja; mostrar doce meses por año; editar mes e importe; eliminar con confirmación; proteger el acceso; probar.",
  [("Carga", "el usuario tiene un mes sin recibo", "sube el PDF indicando mes y año", "se guarda solo la primera hoja y únicamente su dueño puede verla"),
   ("Corrección", "hay un recibo cargado", "cambia el mes o el importe, o lo elimina y confirma", "la lista de doce meses refleja el cambio"),
   ("Mes ocupado o ajeno", "ya existe un recibo en el mes, o pertenece a otro usuario", "intenta cargar o mover otro a ese mes, o modificar el ajeno", "el sistema lo rechaza sin reemplazar nada")]),
 ("HU18", "Proyección con avance del medidor", "Como usuario, quiero anotar lo que marca mi medidor antes del recibo, para proyectar con más precisión el consumo del próximo periodo.", "E02", 5, 3, 8, 5,
  "Distinguir recibo y avance; agregar la fila de avance al historial; calcular ciclo y ritmo mixto; excluir el avance del consumo facturado; probar.",
  [("Registro del avance", "existe una lectura de recibo", "anota en la última fila del historial una fecha posterior y la marca del medidor", "ve en el panel la proyección al próximo recibo con su cálculo y costo, sin que el avance sume consumo facturado"),
   ("Actualización", "hay un avance vigente", "cambia la fecha o la marca y presiona «Actualizar avance»", "se actualiza la misma fila y se recalcula la proyección"),
   ("Avance inválido", "existe una lectura de recibo", "ingresa una fecha no posterior al recibo o una marca menor", "el sistema no guarda y explica el motivo"),
   ("Llega el recibo", "hay un avance vigente", "registra la siguiente lectura de recibo", "el avance deja de usarse y el consumo se calcula entre recibos")]),
]

# ---------------------------------------------------------------- Word
doc = Document()
sec = doc.sections[0]
sec.page_height, sec.page_width = Cm(29.7), Cm(21)
sec.left_margin = sec.right_margin = Cm(2.5)
sec.top_margin = sec.bottom_margin = Cm(2.3)
for nombre in ("Normal", "Heading 1", "Heading 2", "Heading 3", "Title", "List Bullet", "Caption"):
    st = doc.styles[nombre]
    st.font.name = "Arial"
    rf = st.element.get_or_add_rPr().get_or_add_rFonts()
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rf.set(qn(a), "Arial")
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
        rf.attrib.pop(qn(a), None)
    st.font.size = Pt({"Heading 1": 14, "Title": 16, "Caption": 10}.get(nombre, 12))
    if nombre.startswith("Heading") or nombre in ("Title", "Caption"):
        st.font.color.rgb = RGBColor(0x0F, 0x3F, 0x5C)


def H(t, n=1):
    doc.add_heading(t, n)


def P(t, negrita=False, centro=False):
    p = doc.add_paragraph()
    p.add_run(t).bold = negrita
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if centro else WD_ALIGN_PARAGRAPH.JUSTIFY
    return p


def L(items):
    for i in items:
        doc.add_paragraph(i, style="List Bullet")


def salto():
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def sombra(celda, color):
    s = OxmlElement("w:shd")
    s.set(qn("w:val"), "clear")
    s.set(qn("w:fill"), color)
    celda._tc.get_or_add_tcPr().append(s)


def T(filas, anchos, cab=True, tam=10):
    t = doc.add_table(rows=len(filas), cols=len(filas[0]))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, f in enumerate(filas):
        for j, v in enumerate(f):
            c = t.cell(i, j)
            c.width = Cm(anchos[j])
            c.text = str(v)
            for r in c.paragraphs[0].runs:
                r.font.size = Pt(tam)
                r.bold = cab and i == 0
            if cab and i == 0:
                sombra(c, "D9E6F2")
    if cab:
        tr = t.rows[0]._tr.get_or_add_trPr()
        h = OxmlElement("w:tblHeader")
        tr.append(h)
    t.autofit = False
    for g, a in zip(t._tbl.tblGrid.findall(qn("w:gridCol")), anchos):
        g.set(qn("w:w"), str(int(a * 567)))
    doc.add_paragraph()
    return t


def img(nombre, ancho=15.5, alto=19, pie=None):
    ruta = CAP / nombre if isinstance(nombre, str) else nombre
    pm = pymupdf.Pixmap(str(ruta))
    if ancho * pm.height / pm.width > alto:
        ancho = alto * pm.width / pm.height
    doc.add_picture(str(ruta), width=Cm(ancho))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    if pie:
        doc.add_paragraph(pie, style="Caption").alignment = WD_ALIGN_PARAGRAPH.CENTER


def arquitectura():
    d = pymupdf.open()
    p = d.new_page(width=520, height=330)
    capas = [("PRESENTACIÓN", "HTML, CSS y JavaScript adaptable · gráficos con Chart.js", (0.12, 0.31, 0.47)),
             ("LÓGICA DE NEGOCIO", "API REST en Python con FastAPI · cálculos, alertas y recomendaciones", (0.12, 0.48, 0.35)),
             ("DATOS", "PostgreSQL 14 · base propia del proyecto", (0.70, 0.40, 0.10))]
    for i, (a, b, col) in enumerate(capas):
        y = 15 + i * 112
        p.draw_rect(pymupdf.Rect(20, y, 500, y + 76), color=col, fill=col, radius=0.12)
        p.insert_textbox(pymupdf.Rect(20, y + 10, 500, y + 40), a, fontname="hebo", fontsize=15, color=(1, 1, 1), align=1)
        p.insert_textbox(pymupdf.Rect(28, y + 42, 492, y + 70), b, fontsize=11, color=(1, 1, 1), align=1)
        if i < 2:
            p.draw_line((260, y + 80), (260, y + 108), width=2)
            p.insert_text((272, y + 98), "HTTPS · JSON" if i == 0 else "SQL", fontsize=10)
    ruta = RES / "arquitectura.png"
    p.get_pixmap(dpi=180).save(ruta)
    return ruta


ARQ = arquitectura()

# Carátula
P("UNIVERSIDAD CONTINENTAL", True, True)
P("Facultad de Ingeniería · Ingeniería de Sistemas e Informática", centro=True)
doc.add_paragraph()
P("TALLER DE PROYECTOS 2", True, True)
P("Producto Académico N° 3", True, True)
P("Plataforma web de monitoreo del consumo de agua y electricidad en el hogar (EcoHogar)", centro=True)
doc.add_paragraph()
P("Docente: Dr. Pedro Segundo Castañeda Vargas", centro=True)
P("Grupo E · NRC 37581", centro=True)
doc.add_paragraph()
T([["Apellidos y nombres", "Rol", "Código", "Participación"]] + [[n, r, "[completar]", "[completar] %"] for n, r in INTEGRANTES], [6.8, 3.2, 3, 3])
P("Perú, 2026", centro=True)
salto()

titulo_indice = P("Índice", True, True)  # sin estilo de título, para que no se liste a sí mismo
marca_indice = doc.add_paragraph()
salto()

H("Introducción")
P("Este informe continúa los Productos Académicos 1 y 2. Presenta la versión corregida de la problemática, la organización, las épicas, las historias de usuario, el entorno, las métricas, los criterios de aceptación y los tipos de prueba, y desarrolla lo solicitado en el PA3: interfaces de usuario, pruebas de aceptación de las cuatro historias prioritarias, métricas de rendimiento, acceso a la aplicación, evaluación de usabilidad, conclusiones y video de exposición.")
H("Cambios respecto de los productos anteriores", 2)
T([["Aspecto", "PA1 / PA2", "PA3 (vigente)", "Motivo"],
   ["Alcance de cliente", "Web y aplicación móvil", "Solo web adaptable a celular", "Plazo: el curso concluye el 08/12/2026."],
   ["Interfaz", "React", "HTML, CSS y JavaScript con Chart.js", "Sin compilación ni dependencias pesadas; menor curva de aprendizaje."],
   ["Servidor", "Node.js", "Python con FastAPI", "Validación y documentación de API incorporadas; código breve y legible."],
   ["Base de datos", "PostgreSQL", "PostgreSQL 14", "Se mantiene, en una base propia del proyecto."],
   ["Pruebas", "Jest, Postman/Newman, Playwright, JMeter", "pytest, Playwright, Locust", "Herramientas del mismo lenguaje del servidor."],
   ["Notificaciones", "Correo o push", "Alertas dentro de la plataforma", "Coherencia con HU07."],
   ["Tareas de HU05", "Importación CSV/API", "Filtro por fechas", "Las tareas no correspondían a la historia."],
   ["Horas de épicas", "40 / 50 / 30", " / ".join(str(sum(h[6] for h in HU if h[3] == e)) for e in ("E01", "E02", "E03")), "Suma de sus historias, incluidas las nuevas."],
   ["Análisis visual", "Gráfico de consumo", "Estimación por regresión lineal o medias móviles, proyección y gráfico de tarifas (HU16)", "Solicitud de cambio tras revisar la aplicación."],
   ["Lecturas intermedias", "No previstas", "Avance del medidor antes del recibo", "Afinar la proyección del próximo periodo."],
   ["Recibos", "No previsto", "Recibos PDF por mes, con edición y eliminación", "Respaldo, contraste del costo y corrección de errores de carga."]], [3, 3.5, 4, 5.5])

H("Ítem 1: Problemática")
P("En los hogares peruanos el consumo de electricidad y agua suele conocerse recién al recibir el recibo mensual, cuando ya no es posible corregir desviaciones ni anticipar el importe a pagar. La información resumida del recibo dificulta interpretar tendencias y relacionarlas con los hábitos del hogar.")
T([["Tipo de causa", "Causa"], ["Proceso", "El consumo se revisa de forma reactiva, al recibir el recibo."], ["Proceso", "No hay una herramienta que integre agua y electricidad con análisis fáciles de interpretar."], ["Tecnología", "Falta una alerta temprana ante consumos fuera de lo habitual."], ["Información", "El recibo no se transforma en recomendaciones de ahorro."], ["Usuario", "Escaso conocimiento para interpretar el recibo e identificar qué eleva el consumo."]], [3.5, 12.5])
H("Objetivos", 2)
P("Objetivo general: desarrollar una plataforma web adaptable que permita registrar lecturas de agua y electricidad, analizar tendencias, estimar el gasto y recibir alertas y recomendaciones, para apoyar una reducción del consumo evitable de al menos 10 % durante los tres primeros meses de uso. Esta reducción es una meta posterior al curso: todavía no se ha medido.")
T([["Objetivo específico", "Indicador y meta", "Estado al PA3"],
   ["OE01. Desarrollar la plataforma web de registro y visualización.", "Lecturas válidas almacenadas correctamente ≥ 90 %.", "Verificado en pruebas automáticas; falta medirlo con usuarios."],
   ["OE02. Desarrollar el motor de costos, alertas y recomendaciones.", "Precisión del costo estimado ≥ 80 %.", f"Verificado con {len(prec)} recibos reales (ver Ítem 11)."],
   ["OE03. Ejecutar la prueba piloto.", "Reducción promedio ≥ 10 % y satisfacción ≥ 80 %.", "Pendiente: requiere tres meses con participantes."]], [6, 5, 5])
H("Alcance, restricciones y supuestos", 2)
P("Incluye:", True)
L(["Registro de cuenta, inicio de sesión y roles de usuario y administrador.", "Registro manual de lecturas de agua (m³) y electricidad (kWh), panel, historial y corrección.", "Estimación por regresión lineal o medias móviles, proyección del siguiente periodo, proyección con lecturas de avance y gráfico de evolución de tarifas.", "Estimación de costos con tarifas configurables, alertas por umbral y recomendaciones.", "Recibos en PDF (primera hoja), uno por servicio y mes: carga, consulta, cambio de mes o importe y eliminación.", "Funciones de la prueba piloto: actividad, comparación de periodos y encuesta de satisfacción."])
P("No incluye:", True)
L(["Aplicación móvil nativa.", "Sensores IoT, medidores propios, visitas técnicas ni integración con las empresas prestadoras.", "Notificaciones por correo o push, ni lectura automática de los PDF desde la aplicación.", "La ejecución de la prueba piloto de tres meses."])
P("Restricciones: entrega hasta el 08/12/2026; la precisión depende de los datos ingresados; compatibilidad con Chrome, Edge, Firefox y Safari; servidor compartido con recursos limitados.")
P("Supuestos: los usuarios tienen internet, registran lecturas reales y conocen la tarifa que figura en su recibo.")
H("Requisitos funcionales y no funcionales", 2)
T([["N.º", "Tipo", "Requisito y criterio verificable"],
   ["RQ01", "RF", "Registrar fecha, lectura y servicio, validando campos obligatorios."],
   ["RQ02", "RF", "Mostrar el consumo separado por servicio y su historial por periodo."],
   ["RQ03", "RF", "Estimar el costo con tarifas configuradas y alertar al superar el umbral."],
   ["RQ04", "RNF", "Almacenar correctamente al menos el 90 % de las lecturas válidas."],
   ["RQ05", "RNF", "Las pantallas principales responden en 3 segundos como máximo."],
   ["RQ06", "RNF", "Compatibilidad con cuatro navegadores y diseño adaptable."],
   ["RQ07", "RF", "Gestionar un recibo en PDF por servicio y mes (cargar, ver, cambiar de mes o importe y eliminar); se conserva la primera hoja y solo la ve su dueño."],
   ["RQ08", "RNF", "Contraseñas cifradas con función de derivación, sesiones con caducidad y control por rol."],
   ["RQ09", "RF", "Mostrar la estimación sobre el consumo, proyectar el siguiente periodo y graficar el cambio de las tarifas."],
   ["RQ10", "RF", "Distinguir lecturas de recibo y de avance; el avance no cuenta como consumo facturado y permite proyectar el consumo hasta el próximo recibo."]], [1.5, 1.5, 13])

H("Ítem 2: Organización")
P("El proyecto se gestiona con Scrum: un Product Owner, un Scrum Master y cuatro Developers.")
T([["Rol", "Integrantes", "Responsabilidad"],
   ["Product Owner", "Renato Mario Arroyo García", "Define la visión, prioriza el Product Backlog y acepta las historias."],
   ["Scrum Master", "Elí Nelson Mandujano Condor", "Facilita los eventos y resuelve impedimentos."],
   ["Developers", "Lucinda R. Colque Cornejo, Mavel M. Figueroa Espinoza, Diego J. Maldonado Laura, Yomar W. Quintana Limaymanta", "Diseño, desarrollo, integración y pruebas."]], [3, 6, 7])

def epica(e):
    hs = [h for h in HU if h[3] == e]
    return sum(h[6] for h in hs), sum(h[7] for h in hs)
EP = {e: "{} h · {} PH".format(*epica(e)) for e in ("E01", "E02", "E03")}
H("Ítem 3: Épicas")
T([["Épica", "Propósito", "Rol", "Historias", "Estimación"],
   ["E01", "Registrar y visualizar lecturas de agua y electricidad.", "Usuario", "HU01–HU05, HU17", EP["E01"]],
   ["E02", "Costos, alertas, recomendaciones, corrección y supervisión.", "Usuario y administrador", "HU06–HU10, HU16, HU18", EP["E02"]],
   ["E03", "Prueba piloto, calidad e impacto.", "Administrador", "HU11–HU15", EP["E03"]]], [1.5, 6.5, 3, 2.5, 2.5])

H("Ítem 4: Historias de usuario")
P("La tabla reúne 18 historias en cinco Sprints y tres Releases: las 15 originales y HU16, HU17 y HU18, añadidas como solicitudes de cambio. Las historias HU01–HU03, HU05, HU07, HU14 y HU15 se actualizaron con los cambios pedidos al usar la aplicación, sin recalcular sus horas ni puntos. El Product Owner debe aprobar los cambios y el equipo confirmar las estimaciones.")
H("Solicitudes de cambio incorporadas", 2)
T([["N.º", "Cambio solicitado sobre la aplicación", "Historias"],
   ["1", "Cargar los recibos en PDF, conservando solo la primera hoja.", "HU17 (nueva)"],
   ["2", "Doce meses por año; cambiar el mes o eliminar un recibo mal cargado.", "HU17"],
   ["3", "Gráfico de tarifas, línea de estimación y proyección del siguiente periodo.", "HU16 (nueva)"],
   ["4", "Ocultar las explicaciones de los gráficos tras un botón.", "HU16"],
   ["5", "Icono de alertas con contador en la barra superior.", "HU07"],
   ["6", "Barra superior fija al desplazarse.", "HU15"],
   ["7", "Indicador de carga sin recuadro, abajo a la derecha.", "HU14"],
   ["8", "Reemplazar la regresión cuadrática por medias móviles.", "HU16"],
   ["9", "Tipo de lectura y avance del medidor en la última fila del historial.", "HU18 (nueva), HU02, HU03, HU05"],
   ["10", "Nombre, rol y avatar con las opciones de la cuenta y «Salir».", "HU01"],
   ["11", "Ver temporalmente la contraseña con un icono de ojo.", "HU01"]], [1.2, 10.3, 4.5])
for h in HU:
    T([[f"{h[0]} · {h[1]}", ""], ["Historia", h[2]], ["Épica · Sprint · Release", f"{h[3]} · Sprint {h[4]} · Release {h[5]}"], ["Estimación", f"{h[6]} h · {h[7]} PH"], ["Tareas", h[8]]], [4, 12], cab=False).cell(0, 0).merge(doc.tables[-1].cell(0, 1))

H("Ítem 5: Configuración del entorno de desarrollo")
H("Arquitectura en tres capas", 2)
img(ARQ, 14, pie="Arquitectura cliente-servidor de EcoHogar")
H("Modelo de datos", 2)
T([["Entidad", "Atributos principales"], ["usuario", "nombre, correo, password_hash, rol, estado, fecha_creacion"], ["sesion", "token_hash, id_usuario, expira"], ["hogar", "id_usuario, nombre, zona_referencial, moneda"], ["medidor", "id_hogar, tipo, unidad, identificador"], ["lectura", "id_medidor, fecha, valor, clase (recibo o avance), origen, observacion"], ["tarifa", "id_hogar, tipo_servicio, valor_unitario, cargo_fijo, igv, cargo_unitario_sin_igv, vigencia_desde"], ["meta_consumo", "id_hogar, tipo_servicio, limite"], ["alerta", "id_hogar, tipo, periodo, consumo, limite, mensaje, estado"], ["preferencia", "id_usuario, umbral_variacion"], ["recomendacion", "categoria, texto, regla_asociada"], ["recibo", "id_hogar, tipo_servicio, periodo, importe, pdf"], ["encuesta", "id_usuario, respuestas, comentario, fecha"]], [3.5, 12.5])
H("Entornos", 2)
T([["Característica", "Desarrollo", "Calidad", "Producción"],
   ["Propósito", "Programar y probar unidades.", "Verificar criterios y rendimiento.", "Uso por usuarios y docente."],
   ["Ejecución", "Código local y Docker.", "Contenedor temporal en 127.0.0.1:8031.", "Contenedor permanente tras nginx."],
   ["Base de datos", "grupoe_test", "grupoe_test (se reinicia)", "grupoe_db"],
   ["Acceso", "Equipo", "Solo desde el servidor", URL],
   ["Salida", "Pruebas unitarias aprobadas.", "Pruebas aprobadas sin defectos altos.", "Versión estable."]], [3, 4, 4.5, 4.5])
P("Desarrollo y calidad comparten la base de pruebas. El control de versiones con Git y GitHub está previsto y aún no se ha publicado el repositorio; las credenciales se definen en variables de entorno, fuera del código. El contenedor de producción corre sin privilegios, con sistema de archivos de solo lectura y límite de memoria de 384 MB.")

H("Ítem 6: Métricas del proyecto")
P("Los umbrales son metas del equipo; no representan resultados medidos. Se calculan con los registros del tablero de cada Sprint.")
M = [("Velocidad del equipo", "Conocer el trabajo terminado por Sprint.", "Suma de PH de las historias aceptadas.", "PH", "Cada Sprint", "Product Backlog", "Referencia ± 20 % del promedio", "Base para planificar el siguiente Sprint.", "Product Owner y Scrum Master"),
     ("Cumplimiento del Sprint", "Medir lo comprometido que se terminó.", "(HU aceptadas / HU comprometidas) × 100", "%", "Cada Sprint", "Sprint Backlog", "Mínimo 80 %, máximo 100 %", "Bajo 80 %: revisar estimación e impedimentos.", "Scrum Master"),
     ("Burndown", "Visualizar el trabajo pendiente.", "PH planificados − PH completados acumulados", "PH", "Diaria", "Tablero", "Desviación máxima de 20 % de la línea ideal", "Línea plana: hay bloqueos.", "Developers"),
     ("Tiempo de ciclo", "Medir cuánto tarda una historia.", "Fecha de término − fecha de inicio", "Días", "Por historia", "Tablero", "Máximo: duración del Sprint", "Valores altos indican historias grandes.", "Developers"),
     ("Tasa de defectos", "Controlar defectos hallados.", "(Defectos / HU probadas) × 100", "Defectos por 100 HU", "Cada ciclo", "Registro de incidencias", "Máximo 20; cero críticos", "Debe disminuir entre Sprints.", "Responsable de calidad"),
     ("Pruebas aprobadas", "Medir casos con el resultado esperado.", "(Casos aprobados / ejecutados) × 100", "%", "Cada ejecución", "Informes de pytest y Playwright", "Mínimo 95 %; 100 % críticos", "Bajo el mínimo no se publica.", "Responsable de calidad")]
for m in M:
    T([["Métrica", m[0]]] + [[a, b] for a, b in zip(("Objetivo", "Fórmula", "Unidad", "Frecuencia", "Fuente", "Umbrales", "Interpretación", "Responsable"), m[1:])], [3.5, 12.5])

H("Ítem 7: Criterios de aceptación")
P("Producto mínimo viable: HU01 a HU07, porque permiten registrar, visualizar, consultar, estimar el costo y alertar. HU08 a HU18 complementan el producto o validan requisitos no funcionales; en esta versión también están implementadas.")
for h in HU:
    P(f"{h[0]} · {h[1]}" + (" (PMV)" if int(h[0][2:]) <= 7 else ""), True)
    T([["Escenario", "Dado que", "Cuando", "Entonces"]] + [[f"{i}. {e[0]}", e[1], e[2], e[3]] for i, e in enumerate(h[9], 1)], [2.8, 3.8, 4.4, 5])

H("Ítem 8: Tipos de prueba")
T([["Tipo", "Herramienta", "Qué verifica", "Resultado obtenido"],
   ["Unitaria", "pytest", "Validaciones, consumo, costo, umbral, variación, satisfacción y claves.", f"Incluidas en las {N_PYTEST} pruebas aprobadas."],
   ["Integración", "pytest + TestClient + PostgreSQL", "API y base de datos: HU01–HU13 y HU16–HU18. Los comportamientos de interfaz se verifican con Playwright.", f"{N_PYTEST} de {N_PYTEST} aprobadas en total; cobertura de código {COBERTURA} %."],
   ["Aceptación y compatibilidad", "Playwright", "Flujo desde la interfaz en Chromium, Firefox y WebKit; ancho de 1280 y 375 px.", f"Aceptación {AT_OK}/{AT}; vistas sin desborde {CO_OK}/{CO}."],
   ["Rendimiento y carga", "Locust", "Respuesta y errores con 10, 25 y 50 usuarios concurrentes.", f"{sum(c['fallos'] for c in carga)} fallos en {sum(c['solicitudes'] for c in carga)} solicitudes."]], [3, 3, 5.5, 4.5])
P("WebKit es el motor de Safari y Chromium el de Chrome y Edge; no se probó en los navegadores comerciales Safari y Edge. HU14 y HU15 se verifican con Locust y Playwright. En HU14, el indicador de carga se verifica con una demora forzada; el escenario de fallo con reintento está implementado, pero no tiene prueba automática.")

H("Ítem 9: Interfaces de usuario")
H("Navegabilidad", 2)
T([["Rol", "Recorrido"], ["Visitante", "Ingreso ↔ Registro → Panel"], ["Usuario", "Menú: Panel · Registrar · Historial · Costo · Alertas · Consejos · Recibos · Encuesta. Cuenta (avatar): Salir"], ["Administrador", "Menú: Actividad · Comparación · Satisfacción. Cuenta (avatar): Salir"]], [3, 13])
P("La barra superior permanece fija al desplazarse. El menú se muestra completo en computadora y se pliega en el botón «Menú» en celular. En el extremo derecho se muestran el primer nombre del usuario, su rol debajo y un avatar que despliega las opciones de la cuenta, con «Salir» identificado por una puerta abierta; se cierra con Escape o al pulsar fuera. El icono de alertas está a su izquierda y ambos siguen visibles en celular junto al botón «Menú». Una sección no permitida para el rol muestra «Acceso denegado».")
IU = [("Registro de cuenta", "HU01", "registro", "Nombre 2–80 caracteres; correo válido y único; contraseña de 8 o más con letras y números.", "Acceso público."),
      ("Inicio de sesión", "HU01, HU13", "ingreso", "Campos obligatorios; mensaje genérico ante error.", "Bloqueo de 15 minutos tras 5 intentos fallidos. El ojo muestra la contraseña 5 segundos y se vuelve a ocultar."),
      ("Panel, proyección y tarifas", "HU04, HU16, HU18", "panel", "Consumo con dos o más lecturas de recibo; proyección con 3 periodos (lineal) o 4 (medias móviles); no admite valores negativos.", "Últimos 12 meses; la proyección es orientativa; los cálculos se muestran solo al abrir los desplegables."),
      ("Registro de agua", "HU02, HU18", "lecturas_agua", "Tipo de lectura obligatorio; fecha no futura y sin repetir; valor no negativo y coherente con las lecturas vecinas.", "Solo el hogar propio."),
      ("Registro de electricidad", "HU03, HU18", "lecturas_electricidad", "Las mismas reglas, en kWh. El avance exige un recibo anterior.", "Solo el hogar propio."),
      ("Historial, avance y corrección", "HU05, HU09, HU18", "historial", "La fecha final no puede ser anterior a la inicial; el avance debe ser posterior al último recibo y no menor que su marca.", "La última fila muestra y actualiza el avance vigente. No permite eliminar lecturas."),
      ("Costo estimado y tarifas", "HU06", "costo", "Precio mayor que cero; IGV 0–100 %.", "No incluye deudas, moras, intereses ni redondeos."),
      ("Alertas", "HU07", "alertas", "Umbral mayor que cero; el icono de la barra superior cuenta las alertas sin revisar.", "Una alerta por servicio y mes; el contador desaparece en cero."),
      ("Recomendaciones", "HU08", "recomendaciones", "Incremento mayor a 10 % o umbral superado.", "Reglas fijas, no personalizadas por equipo."),
      ("Recibos por mes", "HU17", "recibos", "PDF de hasta 5 MB; mes y año obligatorios; no admite dos recibos en el mismo mes; eliminar pide confirmación.", "Se guarda la primera hoja; para cambiar el archivo se elimina y se vuelve a subir."),
      ("Encuesta", "HU12", "encuesta", "Cinco respuestas de 1 a 5.", "Una respuesta por usuario."),
      ("Actividad de participantes", "HU10, HU13", "admin", "Rango de fechas válido.", "Solo administrador; sin datos personales."),
      ("Comparación de periodos", "HU11", "comparacion", "Dos rangos válidos.", "Participantes identificados por código."),
      ("Satisfacción", "HU12", "satisfaccion", "Consolida respuestas válidas.", "Solo administrador.")]
P("Las capturas provienen del entorno de calidad. El consumo eléctrico procede de recibos reales; el agua y los participantes de las pantallas de administración son datos de prueba. HU13, HU14 y HU15 son transversales: se observan en el control de acceso, el indicador de carga y la versión móvil.")
for n, (nom, hu, arch, val, res) in enumerate(IU, 1):
    H(f"IU{n:02d}. {nom}", 3)
    doc.paragraphs[-1].paragraph_format.page_break_before = True  # título, ficha y captura juntos
    ficha = T([["Nro", "Descripción", "HU", "Validaciones", "Restricciones"], [str(n), nom, hu, val, res]], [1, 3, 2, 5.5, 4.5], tam=9)
    for fila_ in ficha.rows:  # la ficha queda en la misma página que su captura
        for celda in fila_.cells:
            for parrafo in celda.paragraphs:
                parrafo.paragraph_format.keep_with_next = True
    img(f"escritorio_{arch}.png", 14, {"panel": 19, "alertas": 6, "ingreso": 9}.get(arch, 13))
    if arch == "ingreso":
        img("ingreso_clave.png", 7, 6, "Contraseña visible temporalmente al pulsar el ojo (dato de ejemplo)")
    if arch == "panel":
        img("escritorio_barra_fija.png", 14, 10, "Barra superior fija con la pantalla desplazada hacia abajo")
    if arch == "alertas":
        img("escritorio_barra.png", 15.5, 4, "Icono de alertas con contador junto al nombre, rol y avatar (computadora)")
        img("escritorio_cuenta.png", 15.5, 3, "Opciones de la cuenta desplegadas (computadora)")
        img("movil_barra.png", 5, 2.6, "La misma barra junto al botón «Menú» (celular)")
        img("movil_cuenta.png", 5, 3.2, "Opciones de la cuenta desplegadas (celular)")
    if arch == "panel":
        img("escritorio_panel_avance.png", 14, 19, "Panel con el cálculo de la proyección con avance desplegado")
        img("escritorio_panel_detalles.png", 14, 19, "Panel con los detalles del modelo histórico de electricidad desplegados")
        img("escritorio_panel_movil.png", 14, 19, "El mismo panel con medias móviles de 4 periodos")
H("Versión móvil (HU15)", 2)
fila = doc.add_table(rows=1, cols=3)
for c, a in zip(fila.rows[0].cells, ("panel", "lecturas_agua", "recibos")):
    pagina = pymupdf.open(CAP / f"movil_{a}.png")[0]  # solo la parte superior, para que sea legible
    r = pagina.rect
    recorte = RES / f"recorte_{a}.png"
    pagina.get_pixmap(clip=pymupdf.Rect(0, 0, r.width, min(r.height, r.width * 3)), matrix=pymupdf.Matrix(1 / 0.75, 1 / 0.75)).save(recorte)
    c.paragraphs[0].add_run().add_picture(str(recorte), width=Cm(4.8))
doc.add_paragraph("Panel, registro y recibos en 375 px de ancho (parte superior de cada pantalla)", style="Caption")

H("Ítem 10: Test de aceptación")
P("Se consideran de mayor prioridad HU01, HU02, HU03 (entrada al sistema y datos de origen) y HU06 (responde la necesidad de anticipar el recibo). La priorización debe ser confirmada por el Product Owner.")
ENTRADAS = {
 ("HU01", 1): ("Nombre «Usuario de prueba», correo nuevo, clave de 11 caracteres; abrir las opciones de la cuenta, salir e ingresar otra vez.", "Se muestra «Panel de consumo»."),
 ("HU01", 2): ("Correo existente y clave «incorrecta1».", "Mensaje «Correo o contraseña incorrectos»; el panel no se muestra."),
 ("HU02", 1): ("Tipo «Lectura del recibo». Agua: fecha 01/11/2026, lectura 150.5.", "«Lectura guardada en m³»; aparece en la lista y el historial."),
 ("HU01", 3): ("Contraseña de ejemplo escrita en ingreso y registro; pulsar el ojo, con ratón y teclado.", "Texto visible y oculto otra vez a los 5 segundos o al pulsar."),
 ("HU01", 4): ("Cuenta nueva; pulsar nombre o avatar y elegir «Salir».", "Muestra «Usuario» como nombre y rol; vuelve a «Iniciar sesión»."),
 ("HU02", 3): ("Agua: fecha 01/11/2026, lectura 150.5, sin tipo.", "«Indica si es una lectura del recibo o un avance»; no se guarda."),
 ("HU03", 3): ("Electricidad: fecha 01/11/2026, lectura 150.5, sin tipo.", "«Indica si es una lectura del recibo o un avance»; no se guarda."),
 ("HU02", 2): ("Tipo «Lectura del recibo». Agua: fecha 01/11/2026, lectura -4.", "«El valor no puede ser negativo»; no se guarda."),
 ("HU03", 1): ("Tipo «Lectura del recibo». Electricidad: fecha 01/11/2026, lectura 150.5.", "«Lectura guardada en kWh»; aparece en el historial."),
 ("HU03", 2): ("Tipo «Lectura del recibo». Electricidad: sin fecha, lectura 300.", "«La fecha es obligatoria»; se conserva el 300 escrito."),
 ("HU06", 1): ("Lecturas 100 y 200 kWh; precio 0.60; cargos fijos 10; IGV 18 %.", "Total S/ 82.60 = (100 × 0.60 + 10) × 1.18."),
 ("HU06", 2): ("Lecturas de agua 10 y 25 m³; sin tarifa.", "«Configura la tarifa vigente»; no se muestra importe.")}
for h in HU:
    if h[0] not in ("HU01", "HU02", "HU03", "HU06"):
        continue
    H(f"{h[0]} · {h[1]}", 2)
    P("Descripción: " + h[2])
    for i, e in enumerate(h[9], 1):
        r = [x for x in e2e["aceptacion"] if x["hu"] == h[0] and x["escenario"] == i]
        res = " · ".join(f"{x['motor'].capitalize()}: {'Aprobado' if x['ok'] else 'Falló'} ({x['segundos']} s)" for x in r)
        T([[f"Escenario {i:02d}: {e[0]}", ""], ["Criterio de aceptación", f"Dado que {e[1]}, cuando {e[2]}, entonces {e[3]}."], ["Input", ENTRADAS[h[0], i][0]], ["Output esperado", ENTRADAS[h[0], i][1]], ["Resultado", res]], [4, 12], cab=False).cell(0, 0).merge(doc.tables[-1].cell(0, 1))
        img(f"at_{h[0]}_e{i}.png", 11.5, 8, f"Evidencia {h[0]}, escenario {i} (Chromium)")

H("Ítem 11: Métricas de rendimiento")
fm = [("MR01. Tiempo de respuesta (percentil 95)", "Garantizar respuestas rápidas (HU14).", "Valor bajo el cual está el 95 % de los tiempos de respuesta de la API.", "Antes de cada Release.", "≤ 3000 ms", "p95_ms", "ms"),
      ("MR02. Productividad (throughput)", "Medir la capacidad de atención.", "Solicitudes completadas / segundos de la prueba.", "Antes de cada Release.", "Crecer al aumentar usuarios", "rps", "sol./s"),
      ("MR03. Tasa de errores", "Detectar fallos bajo carga.", "(Solicitudes fallidas / solicitudes totales) × 100", "En cada prueba y semanal en producción.", "≤ 1 %", "error_pct", "%"),
      ("MR04. Índice Apdex (T = 0.5 s)", "Resumir la satisfacción por velocidad.", "(Satisfechas + Toleradas / 2) / Total; satisfecha ≤ 0.5 s, tolerada ≤ 2 s.", "Antes de cada Release.", "≥ 0.85", "apdex", "")]
for m in fm:
    T([["Nombre", m[0]], ["Objetivo", m[1]], ["Fórmula de cálculo", m[2]], ["Frecuencia de medición", m[3]], ["Meta", m[4]]] +
      [[f"Resultado con {c['usuarios']} usuarios", f"{c[m[5]]} {m[6]}".strip()] for c in carga], [5, 11])
P(f"Condiciones: Locust, 60 segundos por nivel, pausas de 1 a 3 s entre acciones, {sum(c['solicitudes'] for c in carga)} solicitudes en total contra el entorno de calidad. El generador y la aplicación se ejecutaron en el mismo servidor, por lo que no se incluye la latencia de internet ni el cifrado HTTPS. Con 50 usuarios no se alcanzó el punto de ruptura: no se ejecutó una prueba de estrés. Tiempo máximo de carga de pantalla medido con Playwright (HU14): {TMAX} s.")
H("Precisión del costo estimado frente a recibos reales (OE02)", 2)
T([["Periodo", "kWh", "Cargo del recibo (S/)", "Estimado con tarifa del mes", "Error", "Estimado con tarifa del mes anterior", "Error"]] +
  [[f["periodo"], f["kwh"], f"{f['recibo']:.2f}", f"{f['estimado']:.2f}", f"{f['error']} %", f"{f['estimado_previo']:.2f}" if "estimado_previo" in f else "—", f"{f['error_previo']} %" if "error_previo" in f else "—"] for f in prec], [2, 1.3, 2.5, 2.7, 1.8, 3.3, 1.8], tam=9)
P(f"La tarifa del mismo mes solo se conoce cuando llega el recibo, así que esa columna valida la fórmula. La predicción real usa la tarifa del mes anterior: error promedio de {ERR_PREV:.1f} % y {DENTRO} de {len(previos)} periodos con precisión de al menos 80 %. El mayor error se debe a un consumo atípicamente bajo, porque el alumbrado público y otros cargos cambian con el nivel de consumo y el modelo los trata como fijos. El cargo comparado es el subtotal del mes más IGV y el aporte de la Ley 28749; excluye deudas, moras y redondeos. Algunos recibos incluyen en el subtotal intereses compensatorios, que el estimador no contempla. Los datos corresponden a un solo suministro.")

H("Proyección del consumo (HU16 y HU18)", 2)
P("Modelos sobre el historial (últimos 12 periodos). Regresión lineal por mínimos cuadrados: consumo = a + b·mes. Medias móviles: la proyección es el promedio de los 4 periodos anteriores; sustituye a la regresión cuadrática de la versión previa. Ambas proyectan el mes siguiente, no admiten valores negativos y se valorizan con la última tarifa registrada. Cada prueba calcula un periodo usando solo los anteriores y lo compara con el real; la referencia simple es repetir el último valor. El rango orientativo es más y menos el error estándar del ajuste (lineal) o el error medio de las pruebas (medias móviles); no es un intervalo de confianza.")
kwh = {f["periodo"]: f["kwh"] for f in prec}
PR = {k: logic.proyectar(kwh, k) for k in ("lineal", "movil")}
SERIE = [kwh[k] for k in sorted(kwh)]
def error_comun(f, desde):
    e = [abs(f(SERIE[:k]) - SERIE[k]) for k in range(desde, len(SERIE))]
    return sum(e) / len(e)
def media(w):
    return lambda h: sum(h[-w:]) / w
def lineal(h):
    return max(logic.ajustar(list(range(len(h))), h, 1)(len(h)), 0)
ventanas = {w: error_comun(media(w), 6) for w in range(2, 7)}
n_v = len(SERIE) - 6
H("Elección de la ventana móvil", 3)
T([["Periodos promediados"] + [str(w) for w in ventanas], [f"Error medio en los últimos {n_v} meses (kWh)"] + [f"{v:.1f}" for v in ventanas.values()]], [6, 2, 2, 2, 2, 2], tam=9)
P(f"Se eligieron 4 periodos por tener el menor error. La elección se hizo con solo {n_v} comprobaciones sobre un suministro, por lo que debe revisarse al acumular más datos.")
H("Comparación de modelos con los mismos meses", 3)
n_c = len(SERIE) - 4
EC = {"Regresión lineal": error_comun(lineal, 4), "Medias móviles (4)": error_comun(media(4), 4), "Repetir el último mes": error_comun(lambda h: h[-1], 4)}
T([["Método (electricidad, datos reales)", "Proyección " + PR["lineal"]["siguiente"], f"Error medio en {n_c} meses"],
   ["Regresión lineal", f"{PR['lineal']['consumo']} kWh", f"{EC['Regresión lineal']:.1f} kWh"],
   ["Medias móviles (4)", f"{PR['movil']['consumo']} kWh", f"{EC['Medias móviles (4)']:.1f} kWh"],
   ["Repetir el último mes", f"{SERIE[-1]} kWh", f"{EC['Repetir el último mes']:.1f} kWh"]], [6, 4.5, 5.5], tam=9)
P(f"Interpretación: las medias móviles erraron menos que la regresión lineal y que la referencia simple en estos meses, pero el error sigue siendo alto: el consumo varía de {min(SERIE)} a {max(SERIE)} kWh y solo hay {len(SERIE)} periodos. La lineal explica poco la variación (R² {PR['lineal']['r2']}). Ambas proyecciones deben leerse como referencia. La aplicación muestra en cada modelo sus propias pruebas, que pueden cubrir una cantidad de meses distinta de esta tabla.")
H("Proyección con avance del medidor", 3)
AV = json.loads((RES / "avance.json").read_text())
f_ = lambda d: "/".join(reversed(d.split("-")))
P("El usuario anota lo que marca su medidor antes de que la empresa tome la lectura. Ese registro se marca como «Avance»: no suma consumo, no genera alertas ni costo facturado, y deja de usarse cuando se registra el siguiente recibo. El ciclo es el promedio de días entre las lecturas de recibo (hasta 12 intervalos; 30 si no hay historial).")
L(["peso = días transcurridos / días del ciclo (máximo 1)", "ritmo = peso × ritmo actual + (1 − peso) × ritmo de los últimos 4 periodos con recibo", "proyección = consumido + días restantes × ritmo"])
T([["Dato (cuenta de demostración)", "Valor"],
   ["Último recibo", f"{AV['valor_ultimo_recibo']:.0f} kWh el {f_(AV['fecha_ultimo_recibo'])}"],
   ["Avance (valor de ejemplo)", f"{AV['valor']:.0f} kWh el {f_(AV['fecha'])}"],
   ["Consumido y días", f"{AV['consumido']:.0f} kWh en {AV['dias']} días"],
   ["Ciclo y próximo recibo estimado", f"{AV['ciclo']} días; {f_(AV['fecha_recibo'])}"],
   ["Ritmo actual / histórico / mixto", f"{AV['ritmo_actual']:.2f} / {AV['ritmo_historico']:.2f} / {AV['ritmo']:.2f} kWh por día"],
   ["Proyección mixta", f"{AV['consumo']:.2f} kWh (S/ {AV['importe']:.2f} con la última tarifa)"],
   ["Solo regla de tres", f"{AV['regla_tres']:.2f} kWh"]], [7, 9])
P("La regla de tres usa solo el ritmo actual: con pocos días, un consumo puntual se multiplica por todo el ciclo. La mezcla con el historial amortigua ese efecto y converge a la regla de tres al final del ciclo. Es una decisión de diseño: su precisión todavía no se ha podido medir porque no existen avances históricos para compararlos con recibos.")
P("El gráfico de tarifas muestra el precio por unidad sin IGV vigente en cada periodo. La tarifa eléctrica procede de los recibos; la de agua es un dato de ejemplo constante.")

H("Ítem 12: Prototipo de la aplicación")
P(f"Dirección: {URL}")
T([["Cuenta", "Correo", "Contraseña"], ["Usuario de demostración", ENV["DEMO_EMAIL"], ENV["DEMO_PASSWORD"]], ["Administrador", ENV["ADMIN_EMAIL"], ENV["ADMIN_PASSWORD"]]], [4.5, 7, 4.5])
P("La cuenta de demostración contiene 11 recibos eléctricos de 2026 con los datos personales censurados y un avance de ejemplo del 28/11/2026. El docente también puede registrar una cuenta nueva. Las cuentas son temporales y se eliminarán al finalizar el curso.")

H("Evolución de los prototipos")
P("Esta sección compara la aplicación antes y después de cada cambio solicitado durante su construcción. Son prototipos funcionales (versiones de la aplicación en ejecución), no bocetos previos a la programación. Los cambios se realizaron el 28/11/2026 y la numeración coincide con la tabla «Solicitudes de cambio incorporadas». La solicitud 1, la carga de recibos en PDF, no tiene imagen anterior en esta comparación.")
P("Origen de cada imagen (horas de Perú): «respaldo» es una captura guardada en la copia de esa hora, generada por las pruebas automáticas o incluida en la versión del informe respaldada entonces; «del equipo», una captura enviada por un integrante al pedir un cambio; «reconstruida», una captura tomada el mismo día, después de terminar los cambios, al ejecutar en el entorno de pruebas la versión respaldada a las 14:53. Algunas imágenes están recortadas para mostrar la zona modificada.")
R = lambda h: f"respaldo de las {h}"
EVOL = [
 ("Cambio 2 · Recibos organizados por mes", "Corregir un recibo cargado en un mes equivocado y ver doce meses.", "HU17",
  [("c1_antes", "Antes: lista sin edición ni eliminación", R("13:55")), ("c1_despues", "Después: doce meses por año, editar y eliminar", R("14:20"))]),
 ("Cambio 3 · Tendencia, proyección y tarifas", "Gráfico de tarifas, línea de estimación y proyección del siguiente periodo.", "HU16",
  [("c2_antes", "Antes: solo barras de consumo", R("14:20")), ("c2_despues", "Después: línea de estimación y proyección", R("14:35"))]),
 ("Cambio 4 · Explicaciones plegadas", "Mostrar las explicaciones solo al presionar un botón.", "HU16",
  [("c3_antes", "Antes: explicaciones siempre visibles", "del equipo, 14:35"), ("c3_despues", "Después: desplegable «Detalles de la estimación»", R("14:46"))]),
 ("Cambio 5 · Icono de alertas", "Llevar el aviso de alertas a la barra superior, con icono y contador.", "HU07",
  [("c4_antes", "Antes: aviso dentro del panel", "del equipo, 14:46"), ("c4_despues", "Después: icono con contador en la barra", "del equipo, 17:57")]),
 ("Cambio 6 · Barra superior fija", "Mantener la barra visible al desplazarse.", "HU15",
  [("c5_antes", "Antes: al desplazarse, la barra desaparece", "reconstruida"), ("c5_despues", "Después: con la misma vista desplazada, la barra permanece", R("17:32"))]),
 ("Cambio 7 · Indicador de carga", "Mostrar «Cargando…» sin recuadro, abajo a la derecha.", "HU14",
  [("c6", "Vista de celular: recuadro superior (reconstruida) y texto inferior (respaldo de las 17:32)", "")]),
 ("Cambio 8 · Medias móviles", "Reemplazar la regresión cuadrática por medias móviles.", "HU16",
  [("c7_antes", "Antes: regresión cuadrática", R("17:32")), ("c7_despues", "Después: medias móviles, junto con la proyección con avance", R("17:57"))]),
 ("Cambio 9 · Avance del medidor", "Anotar avances en la última fila del historial y distinguir el tipo de lectura.", "HU18, HU02, HU03 y HU05",
  [("c7h_antes", "Antes: historial sin tipo ni avance", R("17:32")), ("c7h_despues", "Después: columna «Tipo» y fila de avance", R("17:57"))]),
 ("Cambio 10 · Menú de la cuenta", "Mostrar nombre, rol y avatar, con la opción «Salir» desplegable.", "HU01",
  [("c8_antes", "Antes: botón «Salir (Hogar)»", "del equipo, 17:57"), ("c8_despues", "Después: nombre, rol, avatar y opciones", R("18:29"))]),
 ("Cambio 11 · Ver la contraseña", "Mostrar por un momento la contraseña con un icono de ojo.", "HU01",
  [("c9_antes", "Antes: campo sin opción para ver", "del equipo, 18:28"), ("c9_despues", "Después: icono de ojo en el campo", R("18:45"))])]
for n_, (titulo, pedido, hus, fotos) in enumerate(EVOL):
    H(titulo, 3)
    # el primero sigue a la introducción y el 5 comparte página con el 4; los demás empiezan página
    doc.paragraphs[-1].paragraph_format.page_break_before = n_ not in (0, 3)
    P(f"Solicitud: {pedido} Historias: {hus}.")
    for archivo, texto, origen in fotos:
        alto = {"c1_antes": 6.2, "c1_despues": 6.2, "c6": 13}.get(archivo, 9.2)
        img(RES / "evolucion" / f"{archivo}.png", 15.5, alto, f"{texto} ({origen})" if origen else texto)

H("Evaluación de usabilidad")
P("Método: inspección heurística según los 10 principios de Nielsen sobre las capturas y el comportamiento de la aplicación. No sustituye las pruebas con usuarios, que están pendientes. Severidad: 0 sin problema, 1 cosmético, 2 menor, 3 mayor.")
T([["Heurística", "Evidencia", "Problema hallado y mejora", "Sev."],
   ["1. Visibilidad del estado", "Indicador «Cargando…» discreto abajo a la derecha, confirmaciones, barra fija con menú resaltado, nombre y rol de la cuenta activa e icono de mensajes con globo rojo y número de alertas, visible en toda la aplicación.", "Sin problema relevante.", "0"],
   ["2. Relación con el mundo real", "Unidades m³, kWh y soles; lenguaje sencillo.", "Salvo en Recibos, los periodos se muestran como 2026-11; usar «noviembre 2026».", "2"],
   ["3. Control y libertad", "Cancelar edición; filtros reversibles; los recibos se pueden mover de mes o eliminar con confirmación.", "Las lecturas se corrigen, pero no se pueden eliminar ni deshacer; añadirlo con confirmación.", "3"],
   ["4. Consistencia", "Mismos botones, colores por servicio y formularios.", "El formato del selector de fecha depende del idioma del navegador y puede diferir del de las tablas.", "1"],
   ["5. Prevención de errores", "Fecha máxima, tipo de lectura obligatorio, validación acumulativa, avance posterior al último recibo y opción de ver la contraseña escrita.", "Falta advertir consumos exageradamente altos por error de digitación.", "2"],
   ["6. Reconocer antes que recordar", "Se muestra el último recibo al registrar y al anotar un avance.", "El usuario debe copiar la tarifa del recibo; explicar dónde figura cada dato.", "2"],
   ["7. Flexibilidad y eficiencia", "Acceso directo a registrar desde el panel.", "No hay carga masiva ni lectura automática del recibo.", "2"],
   ["8. Diseño minimalista", "Una tarea por pantalla; las explicaciones de la estimación y del costo están plegadas y la advertencia «Confiabilidad baja» queda visible.", "En celular las tablas largas y el panel con dos gráficos por servicio obligan a desplazarse mucho; paginar, filtrar por año o usar pestañas.", "2"],
   ["9. Recuperación de errores", "Mensajes junto al formulario, campo señalado y datos conservados.", "No existe recuperación de contraseña.", "3"],
   ["10. Ayuda y documentación", "Textos de apoyo en formularios.", "No hay sección de ayuda ni guía inicial.", "2"]], [3.6, 4.6, 6.6, 1.2], tam=9)
H("Accesibilidad", 2)
P("Se aplicaron etiquetas en todos los campos, enlace «Saltar al contenido», foco visible, campos y botones de formulario de al menos 44 px de alto, avisos con roles de estado y alerta, texto alternativo en los gráficos y señales que no dependen solo del color. No se realizó una auditoría WCAG completa ni pruebas con lector de pantalla.")
H("Impacto en la experiencia del usuario", 2)
P("La información clave (consumo del mes, variación, alertas y costo) se obtiene en uno o dos clics desde el inicio. Los dos problemas de severidad 3 afectan la autonomía: quien se equivoca puede corregir una lectura pero no borrarla, y quien olvida su contraseña no puede recuperarla por sí mismo. Se proponen como prioridad del siguiente Sprint.")
H("Observación durante el uso y mejora aplicada", 2)
P("Un integrante del equipo, al usar la aplicación publicada, cargó en enero el recibo de octubre y no tenía forma de corregirlo. Se añadió la vista de doce meses por año, la edición del mes y del importe, la eliminación con confirmación y el rechazo de un segundo recibo en un mes ocupado (antes se reemplazaba sin aviso). Es una observación puntual, no una prueba formal con usuarios.")
P("En una revisión posterior del panel se pidió que las explicaciones no compitieran con los gráficos. Se aplicó divulgación progresiva con un desplegable nativo, utilizable con mouse, toque y teclado; el valor proyectado, su costo y la etiqueta de confiabilidad permanecen a la vista.")
P("En otra revisión se pidió trasladar el aviso «Ver alertas» del panel a la barra superior. Se reemplazó por un icono de mensajes con contador, disponible en todas las pantallas del usuario, con nombre accesible y actualización al registrar lecturas, cambiar umbrales o revisar una alerta.")
P("También se pidió anticipar el próximo recibo con lecturas propias y reemplazar el modelo cuadrático. Se añadieron el avance en la última fila del historial, el tipo de lectura obligatorio al registrar y las medias móviles.")
P("Luego se pidió identificar la cuenta activa: el botón «Salir (nombre)» se reemplazó por el primer nombre, el rol y un avatar con las opciones de la cuenta.")
P("Después se pidió comprobar lo escrito en la contraseña: se añadió un botón con un ojo, también en el registro, que la muestra 5 segundos; se oculta antes si se vuelve a pulsar o al enviar el formulario.")
H("Plan de prueba con usuarios (pendiente de ejecutar)", 2)
T([["Tarea (máx. 5 personas)", "Éxito esperado", "Éxitos / intentos", "Tiempo promedio", "Observaciones"], ["Crear una cuenta", "Sin ayuda, < 2 min", "", "", ""], ["Registrar una lectura de luz", "Sin ayuda, < 1 min", "", "", ""], ["Encontrar el costo del mes", "Sin ayuda, < 1 min", "", "", ""], ["Definir un umbral de agua", "Sin ayuda, < 1 min", "", "", ""], ["Subir un recibo", "Sin ayuda, < 2 min", "", "", ""]], [4.5, 3.2, 2.6, 2.4, 3.3], tam=9)

H("Conclusiones")
L([f"Funcionalidad: las 18 historias cuentan con implementación; HU01–HU13 y HU16–HU18 se verificaron con pruebas de integración ({N_PYTEST} pruebas aprobadas en total, {COBERTURA} % de cobertura).",
   f"Aceptación: los {AT // 3} escenarios de las 4 historias prioritarias se aprobaron en 3 motores de navegador ({AT_OK}/{AT}).",
   f"Rendimiento: hasta 50 usuarios concurrentes el percentil 95 no superó {max(c['p95_ms'] for c in carga)} ms, sin errores, muy por debajo de la meta de 3 s en las condiciones de prueba. No se conoce aún el límite del sistema.",
   f"Compatibilidad: {CO_OK} de {CO} combinaciones de vista, motor y tamaño se mostraron sin desplazamiento horizontal.",
   f"Calidad del cálculo: con la tarifa del mes anterior el error promedio fue {ERR_PREV:.1f} %, con un caso atípico que muestra la limitación de tratar como fijos cargos que dependen del consumo.",
   f"Proyección: las medias móviles redujeron el error frente a la regresión lineal ({EC['Medias móviles (4)']:.0f} frente a {EC['Regresión lineal']:.0f} kWh en {n_c} meses), pero sigue siendo alto; la proyección con avance usa datos del periodo en curso, aunque su precisión aún no está medida.",
   "Usabilidad: la inspección halló dos problemas mayores (eliminar lecturas y recuperar contraseña) y varios menores; la satisfacción real todavía no se mide.",
   "Pendiente: prueba con usuarios, prueba piloto de tres meses, prueba de estrés y auditoría de accesibilidad."])

H("Ítem 13: Video de exposición")
P("Ruta de YouTube (no listado): [completar]", True)
P("Duración máxima: 10 minutos, con participación de todos los integrantes.")
T([["Min.", "Contenido", "Expone"], ["0:00–1:00", "Problemática y objetivos", "[completar]"], ["1:00–2:30", "Organización, épicas, historias y cambios de tecnología", "[completar]"], ["2:30–4:00", "Arquitectura, entornos y métricas del proyecto", "[completar]"], ["4:00–6:30", "Demostración de la aplicación", "[completar]"], ["6:30–8:00", "Pruebas de aceptación y métricas de rendimiento", "[completar]"], ["8:00–9:30", "Usabilidad y conclusiones", "[completar]"]], [2.5, 10, 3.5])
H("Referencias")
doc.paragraphs[-1].paragraph_format.page_break_before = True
for r in ["AltexSoft. (s. f.). Quality Assurance, Quality Control and Testing: the Basics of Software Quality Management.",
          "FastAPI. (s. f.). FastAPI documentation. https://fastapi.tiangolo.com/",
          "Locust. (s. f.). Locust documentation. https://docs.locust.io/",
          "Microsoft. (s. f.). Playwright for Python. https://playwright.dev/python/",
          "Nielsen, J. (1994). 10 usability heuristics for user interface design. Nielsen Norman Group. https://www.nngroup.com/articles/ten-usability-heuristics/",
          "PostgreSQL Global Development Group. (s. f.). PostgreSQL documentation. https://www.postgresql.org/docs/",
          "pytest. (s. f.). pytest documentation. https://docs.pytest.org/",
          "Schwaber, K., & Sutherland, J. (2020). La Guía de Scrum. https://scrumguides.org/docs/scrumguide/v2020/2020-Scrum-Guide-Spanish-Latin-South-American.pdf",
          "W3C. (2023). Web Content Accessibility Guidelines (WCAG) 2.2. https://www.w3.org/TR/WCAG22/"]:
    P(r)
pie = sec.footer.paragraphs[0]
pie.alignment = WD_ALIGN_PARAGRAPH.CENTER
f = OxmlElement("w:fldSimple"); f.set(qn("w:instr"), "PAGE"); pie._p.append(f)

# ---------- índice (niveles 1 y 2) con enlaces; Word puede actualizarlo (clic derecho > Actualizar campos) ----------
def indice():
    ruta = RES / "indice.json"  # páginas tomadas del documento maquetado (ver scripts/paginas_indice.py)
    paginas = json.loads(ruta.read_text()) if ruta.exists() else {}
    for nivel, sangria in ((1, 0), (2, 0.6)):
        st = doc.styles.add_style(f"toc {nivel}", WD_STYLE_TYPE.PARAGRAPH)
        st.element.styleId = f"TOC{nivel}"
        st.base_style = doc.styles["Normal"]
        st.font.name, st.font.size, st.font.bold = "Arial", Pt(10.5 if nivel == 1 else 10), nivel == 1
        f = st.paragraph_format
        f.left_indent, f.space_before, f.space_after, f.line_spacing = Cm(sangria), Pt(3 if nivel == 1 else 0), Pt(0), 1.0
        f.tab_stops.add_tab_stop(Cm(16), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)

    def run(*hijos):
        r = OxmlElement("w:r"); r.extend(hijos); return r

    def nodo(tag, texto=None, **attrs):
        e = OxmlElement(tag)
        for a, v in attrs.items():
            e.set(qn("w:" + a), v)
        if texto is not None:
            e.set(qn("xml:space"), "preserve"); e.text = texto
        return e

    def campo(instr):
        return [run(nodo("w:fldChar", fldCharType="begin")), run(nodo("w:instrText", instr)), run(nodo("w:fldChar", fldCharType="separate"))]

    fin = lambda: run(nodo("w:fldChar", fldCharType="end"))
    titulos = [h for h in doc.paragraphs if h.style.name in ("Heading 1", "Heading 2")]
    ultimo = None
    for n, h in enumerate(titulos, 1):
        ancla = f"_Toc{n:06d}"
        inicio = nodo("w:bookmarkStart", id=str(n), name=ancla)
        h._p.insert(1 if h._p.pPr is not None else 0, inicio)
        h._p.append(nodo("w:bookmarkEnd", id=str(n)))
        e = marca_indice.insert_paragraph_before("", style=doc.styles[f"toc {h.style.name[-1]}"])
        if n == 1:
            e._p.extend(campo(' TOC \\o "1-2" \\h \\z \\u '))
        enlace = nodo("w:hyperlink", anchor=ancla, history="1")
        enlace.append(run(nodo("w:t", h.text)))
        enlace.append(run(nodo("w:tab")))
        enlace.extend(campo(f" PAGEREF {ancla} \\h "))
        enlace.append(run(nodo("w:t", str(paginas.get(h.text, 0)))))
        enlace.append(fin())
        e._p.append(enlace)
        ultimo = e
    ultimo._p.append(fin())
    marca_indice._p.getparent().remove(marca_indice._p)


indice()
doc.save(OUT / "PA3_Mandujano_Condor_Eli.docx")

# ---------------------------------------------------------------- Diapositivas
pr = Presentation()
pr.slide_width, pr.slide_height = Inches(13.333), Inches(7.5)
AZ = PRGB(0x0F, 0x5E, 0x57)


def lamina(titulo, puntos=(), imagen=None):
    s = pr.slides.add_slide(pr.slide_layouts[6])
    b = s.shapes.add_shape(1, 0, 0, pr.slide_width, Inches(1.15))
    b.fill.solid(); b.fill.fore_color.rgb = AZ; b.line.fill.background()
    b.text_frame.text = titulo
    q = b.text_frame.paragraphs[0]; q.font.size = PPt(30); q.font.bold = True; q.font.name = "Arial"
    if puntos:
        tf = s.shapes.add_textbox(Inches(0.6), Inches(1.5), Inches(5.6 if imagen else 12), Inches(5.6)).text_frame
        tf.word_wrap = True
        for i, x in enumerate(puntos):
            q = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            q.text = "• " + x; q.font.size = PPt(20 if imagen else 22); q.font.name = "Arial"; q.space_after = PPt(10)
    if imagen:
        pm = pymupdf.Pixmap(str(imagen))
        w, h = (6.4, 5.7) if puntos else (12, 5.9)
        k = min(w / pm.width, h / pm.height)
        s.shapes.add_picture(str(imagen), Inches(6.6 if puntos else (13.333 - pm.width * k) / 2), Inches(1.4), Inches(pm.width * k), Inches(pm.height * k))


lamina("EcoHogar · Grupo E", ["Taller de Proyectos 2 · Universidad Continental", "Monitoreo del consumo de agua y electricidad en el hogar", "Productos Académicos 1, 2 y 3"] + [f"{n} ({r})" for n, r in INTEGRANTES])
lamina("PA1 · Problemática", ["El consumo se conoce recién al llegar el recibo", "No hay una herramienta que integre agua y luz", "Sin alerta temprana ni recomendaciones", "Dificultad para interpretar el recibo"])
lamina("PA1 · Objetivos y alcance", ["Web adaptable: registrar, analizar, estimar y alertar", "Meta posterior: reducir 10 % el consumo evitable", "Incluye recibos en PDF y funciones de la prueba piloto", "No incluye app nativa, IoT ni integración con empresas"])
lamina("PA1 · Épicas e historias", [f"E01 Registro y visualización: HU01–HU05 y HU17 ({epica('E01')[0]} h)", f"E02 Analítica y alertas: HU06–HU10, HU16 y HU18 ({epica('E02')[0]} h)", f"E03 Piloto y calidad: HU11–HU15 ({epica('E03')[0]} h)", "5 Sprints, 3 Releases; PMV: HU01–HU07"])
lamina("Historias actualizadas por solicitudes de cambio", ["Nuevas: HU16 tendencia y tarifas, HU17 recibos, HU18 avance", "HU01: ver contraseña, menú de cuenta y salida", "HU02, HU03 y HU05: tipo de lectura", "HU07: icono de alertas con contador", "HU14 y HU15: indicador de carga y barra fija", "Pendiente: aprobación del Product Owner"])
lamina("PA2 · Arquitectura (actualizada)", imagen=ARQ)
lamina("PA2 · Entornos, métricas y pruebas", ["Desarrollo, calidad y producción", "6 métricas ágiles con fórmula y umbrales", f"Criterios Dado que – Cuando – Entonces: {sum(len(h[9]) for h in HU)} escenarios", "pytest, Playwright y Locust"])
lamina("Cambio de tecnología", ["React → HTML y JavaScript con Chart.js", "Node.js → Python con FastAPI", "PostgreSQL se mantiene", "Jest, Postman y JMeter → pytest y Locust", "Motivo: plazo corto y un solo lenguaje de servidor y pruebas"])
lamina("PA3 · Panel de consumo", imagen=CAP / "escritorio_panel.png")
lamina("PA3 · Costo estimado", [f"Error medio de predicción: {ERR_PREV:.1f} %", "Validado con 11 recibos de un suministro", "Un caso atípico por cargos variables"], CAP / "escritorio_costo.png")
lamina("PA3 · Alertas y recomendaciones", ["Umbral mensual por servicio", "Consejos según incremento"], CAP / "escritorio_alertas.png")
lamina("PA3 · Tendencia, proyección y tarifas", ["Regresión lineal o medias móviles (4)", f"Historial {PR['lineal']['siguiente']}: {PR['lineal']['consumo']} kWh (lineal), {PR['movil']['consumo']} kWh (móviles)", f"Error en {n_c} meses: {EC['Medias móviles (4)']:.0f} frente a {EC['Regresión lineal']:.0f} kWh", "Confiabilidad baja con estos datos", "Gráfico de cambio de tarifa"], CAP / "escritorio_panel.png")
lamina("PA3 · Proyección con avance", [f"Avance de ejemplo: {AV['consumido']:.0f} kWh en {AV['dias']} días", f"Ciclo promedio: {AV['ciclo']} días", f"Ritmo mixto: {AV['ritmo']:.2f} kWh por día", f"Próximo recibo: {AV['consumo']:.0f} kWh (S/ {AV['importe']:.2f})", f"Solo regla de tres: {AV['regla_tres']:.0f} kWh", "El avance no cuenta como consumo facturado"], CAP / "escritorio_historial.png")
lamina("PA3 · Recibos por mes", ["Doce meses por año y servicio", "Cambiar mes o importe, o eliminar", "Mejora surgida al usar la aplicación"], CAP / "escritorio_recibos.png")
lamina("Evolución de los prototipos · Panel", imagen=RES / "evolucion" / "diapo_panel.png")
lamina("Evolución de los prototipos · Barra superior", imagen=RES / "evolucion" / "diapo_barra.png")
lamina("PA3 · Pruebas", [f"{N_PYTEST} pruebas unitarias y de integración aprobadas", f"Cobertura de código: {COBERTURA} %", f"Aceptación: {AT_OK}/{AT} en 3 motores", f"Diseño adaptable: {CO_OK}/{CO}"], CAP / "at_HU06_e1.png")
lamina("PA3 · Rendimiento", [f"{c['usuarios']} usuarios: p95 {c['p95_ms']} ms · {c['rps']} sol./s · errores {c['error_pct']} % · Apdex {c['apdex']}" for c in carga] + ["Medido en el mismo servidor, sin latencia de internet", "Límite del sistema aún no determinado"])
lamina("PA3 · Usabilidad", ["Inspección con las 10 heurísticas de Nielsen", "Mayor: no se puede eliminar una lectura (los recibos sí)", "Mayor: no hay recuperación de contraseña", "Menores: formato de periodos, tablas largas en celular, falta ayuda", "Pendiente: prueba con usuarios reales"])
lamina("Conclusiones", ["18 historias implementadas", "Criterios prioritarios aprobados", "Respuesta rápida en las condiciones probadas", "Siguiente: usuarios reales, piloto de 3 meses y mejoras de usabilidad", URL])
pr.save(OUT / "PA3_Exposicion_GrupoE.pptx")
print("Generado en", OUT, "| tablas:", len(doc.tables), "| láminas:", len(pr.slides))
