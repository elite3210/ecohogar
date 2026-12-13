"""Guion (teleprompter) de la exposición, sincronizado con las diapositivas del PA3."""
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from pptx import Presentation

OUT = Path(__file__).resolve().parent.parent.parent / "entregables"
PPM = 130      # palabras por minuto, lectura pausada
CAMBIO = 2     # segundos para pasar de diapositiva
DEMO_S = 100   # demostración: incluye las pausas para hacer clic

R, L, M, D, E, Y = "Renato Arroyo", "Lucinda Colque", "Mavel Figueroa", "Diego Maldonado", "Elí Mandujano", "Yomar Quintana"

# (diapositiva o "DEMO", expositor, [párrafos o ("acción", texto)])
GUION = [
 (1, R, ["Buenos días, profesor. Somos el Grupo E del curso Taller de Proyectos 2. Presentamos EcoHogar, una plataforma web para controlar el consumo de agua y electricidad en el hogar.",
         "Soy Renato Arroyo, Product Owner. Me acompañan Lucinda, Mavel, Diego, Yomar y Elí, nuestro Scrum Master."]),
 (2, R, ["El problema es sencillo: en muchos hogares el consumo se conoce recién cuando llega el recibo, y ya no se puede corregir nada.",
         "No contábamos con una herramienta que reúna agua y luz, que avise a tiempo y que recomiende cómo ahorrar. Además, el recibo es difícil de interpretar."]),
 (3, R, ["Nuestro objetivo es una web adaptable para registrar lecturas, analizar tendencias, estimar el gasto y recibir alertas.",
         "Como meta posterior al curso buscamos reducir un 10 por ciento el consumo evitable; todavía no la hemos medido. Quedan fuera la aplicación nativa, los sensores y la integración con las empresas.",
         "Lucinda explicará cómo organizamos el trabajo."]),
 (4, L, ["Gracias, Renato. Agrupamos el trabajo en tres épicas. La primera, registro y visualización, suma 36 horas. La segunda, analítica y alertas, 45 horas. La tercera, prueba piloto y calidad, 26 horas.",
         "Lo planificamos en cinco Sprints y tres Releases. El producto mínimo viable va de la historia 1 a la 7."]),
 (5, L, ["Al usar la aplicación surgieron solicitudes de cambio. Sumamos tres historias: la 16, de tendencia y tarifas; la 17, de recibos; y la 18, de avance del medidor.",
         "También actualizamos el acceso, el registro de lecturas, las alertas, el indicador de carga y la barra superior. Estos cambios están pendientes de aprobación del Product Owner."]),
 (6, L, ["La arquitectura tiene tres capas. La presentación usa HTML, CSS y JavaScript, con gráficos en Chart.js.",
         "La lógica de negocio es una interfaz de programación en Python con FastAPI, que calcula costos, alertas y proyecciones. Los datos se guardan en PostgreSQL. La comunicación con el navegador viaja cifrada.",
         "Continúa Mavel."]),
 (7, M, ["Gracias, Lucinda. Trabajamos con entornos de desarrollo, calidad y producción.",
         "Definimos seis métricas ágiles, cada una con fórmula y umbral; los umbrales son metas del equipo.",
         "Escribimos 46 escenarios de aceptación con el formato Dado que, Cuando, Entonces, y elegimos pytest, Playwright y Locust para probar."]),
 (8, M, ["Respecto de lo planteado antes, cambiamos parte de la tecnología. Reemplazamos React por HTML y JavaScript, y Node por Python. PostgreSQL se mantiene.",
         "El motivo fue el plazo corto: con un solo lenguaje en el servidor y en las pruebas avanzamos con menos complejidad."]),
 (9, M, ["Este es el panel principal. Muestra el consumo del último periodo de luz y de agua, su variación frente al mes anterior y los gráficos de tendencia."]),
 (10, M, ["La aplicación estima el costo con la tarifa que registra el usuario. Comparado con 11 recibos reales de un suministro, usando la tarifa del mes anterior, el error promedio fue de 7,4 por ciento.",
          "Hubo un caso atípico, porque algunos cargos cambian según el nivel de consumo.",
          "Le dejo la palabra a Diego."]),
 (11, D, ["Gracias, Mavel. El usuario fija un límite mensual para cada servicio. Si lo supera, recibe una alerta y consejos de ahorro según cuánto subió su consumo."]),
 (12, D, ["Para anticipar el siguiente periodo ofrecemos dos modelos: regresión lineal y medias móviles de cuatro periodos.",
          "Para diciembre de 2026 calculan alrededor de 402 y 406 kilovatios hora. En las mismas siete comprobaciones, las medias móviles erraron en promedio 478 kilovatios hora, frente a 642 de la regresión.",
          "El error sigue siendo alto, por eso mostramos la advertencia de confiabilidad baja. También graficamos cómo cambia la tarifa."]),
 (13, D, ["El usuario también puede anotar un avance de su medidor antes de que la empresa tome la lectura.",
          "En nuestro ejemplo se consumieron 414 kilovatios hora en 22 días, con un ciclo promedio de 31 días. Combinamos el ritmo actual con el histórico y proyectamos 569 kilovatios hora, unos 470 soles.",
          "Una regla de tres simple daría 583. El avance no cuenta como consumo facturado, y su precisión aún no está medida."]),
 (14, D, ["Los recibos se organizan en doce meses por año y servicio. Se puede cambiar el mes o el importe, o eliminarlos. Esta mejora surgió al usar la aplicación.",
          "Ahora Elí hará la demostración."]),
 ("DEMO", E, [("acción", "Salir de las diapositivas y abrir https://grupoe.heinzsport.com con la sesión cerrada."),
              "Gracias, Diego. Esta es la aplicación publicada. En el ingreso, el icono del ojo permite ver por unos segundos lo escrito.",
              ("acción", "Pulsar el ojo con un texto inventado, borrarlo, completar la cuenta de demostración (sin mostrar su contraseña) e ingresar."),
              "En el panel vemos la proyección del próximo recibo. Puedo cambiar el modelo de estimación y abrir los detalles del cálculo.",
              ("acción", "Cambiar a «Medias móviles», abrir un desplegable de detalles y luego entrar a «Registrar»."),
              "Al registrar una lectura se indica si es del recibo o un avance.",
              ("acción", "Mostrar «Tipo de lectura» sin guardar. Entrar a «Historial» y bajar hasta la última fila."),
              "En el historial, la última fila permite anotar el avance del medidor.",
              ("acción", "Entrar a «Costo» y luego pulsar el icono de alertas."),
              "Aquí está el costo estimado, y desde este icono, con su contador, revisamos las alertas.",
              ("acción", "Pulsar el nombre en la barra superior, mostrar «Salir» y volver a las diapositivas (diapositiva 15)."),
              "En el menú de la cuenta se identifica al usuario y se cierra la sesión."]),
 (15, E, ["Así evolucionó el panel: de barras con un aviso de alertas, a una vista con línea de estimación, proyección y tarifas."]),
 (16, E, ["Y así cambió la barra superior: ahora tiene alertas con contador, nombre, rol y menú de la cuenta.",
          "Yomar presentará los resultados."]),
 (17, Y, ["Gracias, Elí. Aprobamos 62 pruebas unitarias y de integración, con 96 por ciento de cobertura del código.",
          "Los 12 escenarios de las cuatro historias prioritarias se aprobaron en tres motores de navegador: 36 de 36. El diseño adaptable pasó 72 de 72 comprobaciones."]),
 (18, Y, ["En rendimiento probamos con 10, 25 y 50 usuarios. Con 50, el 95 por ciento de las solicitudes respondió en 24 milisegundos o menos, sin errores.",
          "Es una medición en el mismo servidor, sin la demora de internet, y todavía no conocemos el límite del sistema."]),
 (19, Y, ["Revisamos la usabilidad con las diez heurísticas de Nielsen. Hallamos dos problemas mayores: no se pueden eliminar lecturas y no hay recuperación de contraseña.",
          "También hay problemas menores. La prueba con usuarios reales está pendiente."]),
 (20, Y, ["En conclusión, implementamos las 18 historias, aprobamos los criterios prioritarios y obtuvimos respuestas rápidas en las condiciones probadas.",
          "Sigue probar con usuarios, ejecutar el piloto de tres meses y mejorar la usabilidad. Muchas gracias."]),
]

titulos = [next(x.text_frame.text for x in s.shapes if x.has_text_frame) for s in Presentation(OUT / "PA3_Exposicion_GrupoE.pptx").slides]
assert [g[0] for g in GUION if g[0] != "DEMO"] == list(range(1, len(titulos) + 1)), "el guion no coincide con las diapositivas"


def mmss(s):
    return f"{int(s) // 60}:{int(s) % 60:02d}"


bloques, t = [], 0
for n, quien, partes in GUION:
    palabras = sum(len(p.split()) for p in partes if isinstance(p, str))
    dur = DEMO_S if n == "DEMO" else round(palabras / PPM * 60) + CAMBIO
    bloques.append((n, quien, partes, t, t + dur, palabras))
    t += dur
TOTAL = t

doc = Document()
sec = doc.sections[0]
sec.page_height, sec.page_width = Cm(29.7), Cm(21)
sec.left_margin = sec.right_margin = Cm(2)
sec.top_margin = sec.bottom_margin = Cm(1.8)
for nombre in ("Normal", "Heading 1", "Title"):
    f = doc.styles[nombre].font
    f.name = "Arial"
    rf = doc.styles[nombre].element.get_or_add_rPr().get_or_add_rFonts()
    for a in ("asciiTheme", "hAnsiTheme", "cstheme", "eastAsiaTheme"):
        rf.attrib.pop(qn("w:" + a), None)
doc.styles["Normal"].font.size = Pt(11)
doc.styles["Heading 1"].font.size = Pt(14)
doc.styles["Heading 1"].font.color.rgb = RGBColor(0x0F, 0x5E, 0x57)


def par(texto, tam=None, negrita=False, color=None, cursiva=False, junto=False, interlineado=None, despues=6):
    p = doc.add_paragraph()
    r = p.add_run(texto)
    r.bold, r.italic = negrita, cursiva
    if tam:
        r.font.size = Pt(tam)
    if color:
        r.font.color.rgb = RGBColor.from_string(color)
    f = p.paragraph_format
    f.keep_with_next, f.keep_together, f.space_after = junto, True, Pt(despues)
    if interlineado:
        f.line_spacing = interlineado
    return p


doc.add_heading("Guion de exposición · EcoHogar · Grupo E", 0).alignment = WD_ALIGN_PARAGRAPH.CENTER
par(f"Duración calculada: {mmss(TOTAL)} (máximo 10:00), a {PPM} palabras por minuto, con {mmss(DEMO_S)} de demostración. El reparto de expositores es una propuesta.")
resumen = {}
for n, quien, _, ini, fin, _ in bloques:
    r = resumen.setdefault(quien, [[], 0])
    r[0].append("Demo" if n == "DEMO" else str(n))
    r[1] += fin - ini
tabla = doc.add_table(rows=1, cols=3)
tabla.style, tabla.alignment = "Table Grid", WD_TABLE_ALIGNMENT.CENTER
for fila, datos in enumerate([("Expositor", "Diapositivas", "Tiempo")] + [(q, ", ".join(v[0]), mmss(v[1])) for q, v in resumen.items()]):
    celdas = tabla.rows[0].cells if fila == 0 else tabla.add_row().cells
    for c, v in zip(celdas, datos):
        c.text = v
        c.paragraphs[0].runs[0].bold = fila == 0
par("")
par("Antes de grabar", negrita=True)
for x in ["Ensayar una vez con cronómetro y ajustar la velocidad.",
          "Leer solo el texto grande. Lo que aparece entre corchetes y en color son indicaciones: no se lee.",
          "En la demostración no guardar, editar ni eliminar datos, y no mostrar contraseñas.",
          "Comprobar antes que la cuenta de demostración ingresa y que el avance del medidor aparece en el panel."]:
    doc.add_paragraph(x, style="List Bullet")
doc.add_paragraph().add_run().add_break(__import__("docx").enum.text.WD_BREAK.PAGE)

for n, quien, partes, ini, fin, _ in bloques:
    titulo = "DEMOSTRACIÓN EN VIVO" if n == "DEMO" else f"Diapositiva {n} · {titulos[n - 1]}"
    h = doc.add_heading(titulo, 1)
    borde = OxmlElement("w:pBdr")
    arriba = OxmlElement("w:top")
    for a, v in (("val", "single"), ("sz", "12"), ("space", "6"), ("color", "0F5E57")):
        arriba.set(qn("w:" + a), v)
    borde.append(arriba)
    h._p.get_or_add_pPr().insert_element_before(borde, "w:shd", "w:tabs", "w:spacing", "w:ind", "w:jc", "w:outlineLvl", "w:rPr")
    par(f"Expone: {quien}     |     {mmss(ini)} – {mmss(fin)}", 12, True, "A85B00", junto=True)
    for i, p in enumerate(partes):
        ultimo = i == len(partes) - 1
        if isinstance(p, str):
            par(p, 18, junto=not ultimo and n != "DEMO", interlineado=1.3, despues=10)
        else:
            par(f"[ {p[1]} ]", 11, color="1565C0", cursiva=True, junto=True)
    siguiente = {"DEMO": None, 14: "[ Pasar a la demostración ]", len(titulos): "[ Fin ]"}.get(n, "[ Pasar diapositiva ▶ ]")
    if siguiente:
        par(siguiente, 11, True, "1565C0", despues=14)

pie = sec.footer.paragraphs[0]
pie.alignment = WD_ALIGN_PARAGRAPH.CENTER
campo = OxmlElement("w:fldSimple")
campo.set(qn("w:instr"), "PAGE")
pie._p.append(campo)
doc.save(OUT / "Guion_Exposicion_GrupoE.docx")
print("Total", mmss(TOTAL), "| palabras", sum(b[5] for b in bloques))
for q, v in resumen.items():
    print(q, v[0], mmss(v[1]))
demo = next(b for b in bloques if b[0] == "DEMO")
print("demo: palabras", demo[5])
