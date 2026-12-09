from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app import config
from app.pipeline.docgen import generar_docx
from app.pipeline.matcher import Matcher
from app.pipeline.ocr import extraer_lineas
from app.pipeline.parser import parsear_lineas

log = logging.getLogger("pedidos")


@dataclass
class ResultadoPedido:
    folio: str
    estado: str
    docx: Path | None = None
    items: list[dict] = field(default_factory=list)
    mensaje: str = ""


class ProcesadorPedidos:
    def __init__(self, matcher: Matcher, dms=None, salida: Path | None = None, extractor=extraer_lineas):
        self.matcher = matcher
        self.dms = dms
        self.salida = Path(salida or config.SALIDA_DIR)
        self.extractor = extractor

    def procesar_imagen(self, ruta, remitente: str = "desconocido", usuario: str = "sistema") -> ResultadoPedido:
        ruta = Path(ruta)
        ahora = datetime.now()
        folio = f"PED-{ahora:%Y%m%d-%H%M%S}-{ahora.microsecond // 1000:03d}"
        remitente = re.sub(r"[^\w .+-]", "", remitente)[:60] or "desconocido"

        lineas = self.extractor(ruta)
        items_ocr = parsear_lineas(lineas)
        conf_prom = round(100 * sum(l.confianza for l in lineas) / len(lineas), 2) if lineas else 0.0

        id_imagen = None
        if self.dms:
            r = self.dms.ingest(ruta, "pedidos", usuario, titulo=f"{folio} (imagen)",
                                metadatos={"folio": folio, "remitente": remitente, "tipo": "imagen_original"},
                                texto="\n".join(l.texto for l in lineas))
            id_imagen = r["id"]
            if r["duplicado"]:
                previo = self.dms.pedido_de_imagen(id_imagen)
                if previo:
                    return ResultadoPedido(previo["folio"], "duplicado", mensaje=f"Imagen ya procesada (pedido {previo['folio']})")
                log.info("La imagen ya estaba guardada pero sin pedido; se reprocesa (reintento tras una falla previa)")

        if not items_ocr:
            if self.dms:
                self.dms.registrar_pedido(folio, remitente, id_imagen, None, "error", [], conf_prom)
            return ResultadoPedido(folio, "error", mensaje="No se detectaron líneas de producto en la imagen")

        items = []
        for it in items_ocr:
            c = self.matcher.buscar(it.descripcion)
            items.append({
                "texto_original": it.texto_original, "cantidad": it.cantidad, "unidad": it.unidad,
                "cantidad_inferida": it.cantidad_inferida, "estado": c.estado, "score": round(c.score, 2),
                "clave": c.producto.clave if c.producto else None,
                "descripcion": c.producto.descripcion if c.producto else None,
                "existencia": c.producto.existencia if c.producto else None,
            })

        docx = generar_docx(folio, remitente, items, self.salida / f"{folio}.docx", ahora)
        requiere = any(i["estado"] != "OK" or i["cantidad_inferida"] for i in items)
        estado = "requiere_revision" if requiere else "procesado"

        if self.dms:
            r2 = self.dms.ingest(docx, "pedidos", usuario, titulo=f"{folio} (orden)",
                                 metadatos={"folio": folio, "remitente": remitente, "tipo": "orden_docx",
                                            "origen_imagen_id": id_imagen})
            self.dms.registrar_pedido(folio, remitente, id_imagen, r2["id"], estado, items, conf_prom)
        log.info("%s: %d líneas, estado=%s", folio, len(items), estado)
        return ResultadoPedido(folio, estado, docx, items)