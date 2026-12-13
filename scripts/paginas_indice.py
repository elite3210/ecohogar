"""Lee del PDF del informe la página de cada título y la guarda para el índice.

Uso: convertir el .docx a PDF (LibreOffice), ejecutar este script con la ruta del PDF y volver a generar.
"""
import json
import sys
from pathlib import Path

import pymupdf

paginas = {titulo.strip(): pagina for nivel, titulo, pagina in pymupdf.open(sys.argv[1]).get_toc() if nivel <= 3}
(Path(__file__).resolve().parent.parent / "resultados" / "indice.json").write_text(json.dumps(paginas, indent=1, ensure_ascii=False))
print(len(paginas), "títulos")
