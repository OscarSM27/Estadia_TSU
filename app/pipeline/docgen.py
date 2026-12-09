from __future__ import annotations

from datetime import datetime
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

COLOR = {"OK": None, "REVISAR": "FFF2CC", "SIN_COINCIDENCIA": "F8CBAD"}
ETIQUETA = {"OK": "OK", "REVISAR": "REVISAR", "SIN_COINCIDENCIA": "SIN CLAVE"}


def _sombrear(celda, hex_color: str) -> None:
    pr = celda._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    pr.append(shd)


def _num(v) -> str:
    return "" if v is None else (str(int(v)) if float(v) == int(v) else f"{v:g}")


def generar_docx(folio: str, remitente: str, items: list[dict], destino: Path, fecha: datetime | None = None) -> Path:
    fecha = fecha or datetime.now()
    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Cm(1.5)
    sec.top_margin = sec.bottom_margin = Cm(1.5)
    doc.styles["Normal"].font.name = "Arial"
    doc.styles["Normal"].font.size = Pt(10)

    t = doc.add_heading("ORDEN DE PEDIDO", level=1)
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph(f"Folio: {folio}\nFecha: {fecha:%d/%m/%Y %H:%M}\nRemitente: {remitente}")

    cols = ["#", "Cant.", "Unidad", "Clave", "Descripción", "Exist.", "Estatus"]
    tabla = doc.add_table(rows=1, cols=len(cols))
    tabla.style = "Table Grid"
    for c, nombre in zip(tabla.rows[0].cells, cols):
        c.text = ""
        c.paragraphs[0].add_run(nombre).bold = True
        _sombrear(c, "D9D9D9")

    for n, it in enumerate(items, 1):
        fila = tabla.add_row().cells
        descripcion = it["descripcion"] or f"(no encontrado) «{it['texto_original']}»"
        valores = [str(n), _num(it["cantidad"]), it["unidad"] or "", it["clave"] or "", descripcion,
                   _num(it["existencia"]), ETIQUETA[it["estado"]]]
        for celda, valor in zip(fila, valores):
            celda.text = valor
        if COLOR[it["estado"]]:
            for celda in fila:
                _sombrear(celda, COLOR[it["estado"]])

    pendientes = [i for i in items if i["estado"] != "OK" or i.get("cantidad_inferida")]
    doc.add_paragraph()
    if pendientes:
        p = doc.add_paragraph()
        p.add_run(f"ATENCIÓN: {len(pendientes)} línea(s) requieren confirmación antes de surtir ").bold = True
        p.add_run("(amarillo = coincidencia dudosa, rojo = sin clave, cantidad inferida = no se leyó cantidad).")
    else:
        doc.add_paragraph("Todas las líneas fueron validadas contra el catálogo.")

    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    doc.save(destino)
    return destino