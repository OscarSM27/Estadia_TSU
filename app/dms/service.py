from __future__ import annotations

import hashlib
import logging
import mimetypes
import uuid
from pathlib import Path

from psycopg2.extras import Json

from app.dms import taxonomy

log = logging.getLogger("dms")

EXT_IMAGEN = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def sha256_archivo(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()


def extraer_texto(ruta: Path) -> str:
    ext = ruta.suffix.lower()
    try:
        if ext in {".txt", ".md", ".csv", ".log"}:
            return ruta.read_text(encoding="utf-8", errors="ignore")
        if ext == ".docx":
            import docx

            d = docx.Document(str(ruta))
            partes = [p.text for p in d.paragraphs]
            for t in d.tables:
                for fila in t.rows:
                    partes.append(" | ".join(c.text for c in fila.cells))
            return "\n".join(partes)
        if ext == ".pdf":
            from pypdf import PdfReader

            return "\n".join((p.extract_text() or "") for p in PdfReader(str(ruta)).pages)
        if ext in EXT_IMAGEN:
            from app.pipeline.ocr import extraer_lineas

            return "\n".join(l.texto for l in extraer_lineas(ruta))
    except Exception as exc:
        log.warning("No se pudo extraer texto de %s: %s", ruta.name, exc)
    return ""


class DocumentService:
    def __init__(self, db=None, storage=None, buscador=None):
        from app.dms.db import Database
        from app.dms.search import Buscador
        from app.dms.storage import Storage

        self.db = db or Database()
        self.storage = storage or Storage()
        self.buscador = buscador or Buscador()

    def auditar(self, usuario: str, accion: str, documento_id: int | None = None, detalle: dict | None = None):
        self.db.ejecutar(
            "INSERT INTO auditoria (usuario, accion, documento_id, detalle) VALUES (%s,%s,%s,%s)",
            (usuario, accion, documento_id, Json(detalle or {})),
        )

    def consultar_auditoria(self, accion: str | None = None, documento_id: int | None = None, limite: int = 100) -> list[dict]:
        sql, params = "SELECT id, ts, usuario, accion, documento_id, detalle FROM auditoria WHERE TRUE", []
        if accion:
            sql += " AND accion=%s"; params.append(accion)
        if documento_id:
            sql += " AND documento_id=%s"; params.append(documento_id)
        return self.db.todos(sql + " ORDER BY id DESC LIMIT %s", (*params, limite))

    def ingest(self, ruta, categoria: str, usuario: str, titulo: str | None = None,
               metadatos: dict | None = None, texto: str | None = None, grupo: str | None = None) -> dict:
        ruta = Path(ruta)
        metadatos = dict(metadatos or {})
        taxonomy.validar(categoria, metadatos)

        sha = sha256_archivo(ruta)
        dup = self.db.uno(
            "SELECT id, version FROM documentos WHERE sha256=%s AND categoria=%s AND estado='activo' LIMIT 1",
            (sha, categoria),
        )
        if dup:
            self.auditar(usuario, "duplicado", dup["id"], {"archivo": ruta.name})
            return {"id": dup["id"], "version": dup["version"], "duplicado": True}

        version, previo = 1, None
        if grupo:
            previo = self.db.uno("SELECT id, version FROM documentos WHERE doc_grupo=%s ORDER BY version DESC LIMIT 1", (grupo,))
            if not previo:
                raise ValueError(f"No existe el grupo de documento {grupo}")
            version = previo["version"] + 1
        else:
            grupo = str(uuid.uuid4())

        clave = f"{categoria}/{grupo}/v{version}/{ruta.name}"
        mime = mimetypes.guess_type(ruta.name)[0]
        self.storage.subir(clave, ruta, mime)
        try:
            fila = self.db.uno(
                """INSERT INTO documentos (doc_grupo, version, categoria, titulo, nombre_archivo, mime,
                       tamano_bytes, sha256, objeto_clave, metadatos, vence_en, creado_por)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id, creado_en""",
                (grupo, version, categoria, titulo or ruta.stem, ruta.name, mime, ruta.stat().st_size, sha,
                 clave, Json(metadatos), taxonomy.calcular_vencimiento(categoria, metadatos), usuario),
            )
        except Exception:
            self.storage.eliminar(clave)
            raise

        if texto is None:
            texto = extraer_texto(ruta)
        self.db.ejecutar("UPDATE documentos SET texto_extraido=%s WHERE id=%s", (texto, fila["id"]))
        self._indexar(fila["id"], categoria, titulo or ruta.stem, ruta.name, version, metadatos, texto,
                      fila["creado_en"].isoformat())
        if previo:
            self.buscador.actualizar(previo["id"], {"es_ultima": False})
        self.auditar(usuario, "cargar", fila["id"], {"categoria": categoria, "version": version, "archivo": ruta.name})
        return {"id": fila["id"], "version": version, "grupo": grupo, "duplicado": False}

    def _indexar(self, doc_id, categoria, titulo, archivo, version, metadatos, texto, creado_en):
        try:
            self.buscador.indexar(doc_id, {
                "titulo": titulo, "nombre_archivo": archivo, "contenido": texto or "",
                "metadatos_texto": " ".join(str(v) for v in metadatos.values()),
                "categoria": categoria, "estado": "activo", "es_ultima": True,
                "version": version, "creado_en": creado_en,
            })
            self.db.ejecutar("UPDATE documentos SET indexado=TRUE WHERE id=%s", (doc_id,))
        except Exception as exc:
            log.error("Indexación pendiente para %s: %s", doc_id, exc)

    def reindexar_pendientes(self) -> int:
        filas = self.db.todos(
            "SELECT * FROM documentos WHERE indexado=FALSE AND estado='activo' ORDER BY id")
        for f in filas:
            self._indexar(f["id"], f["categoria"], f["titulo"], f["nombre_archivo"], f["version"],
                          f["metadatos"], f["texto_extraido"], f["creado_en"].isoformat())
        return len(filas)

    def buscar(self, q: str, usuario: str, **filtros) -> list[dict]:
        resultados = self.buscador.buscar(q, **filtros)
        self.auditar(usuario, "buscar", None, {"q": q, **{k: v for k, v in filtros.items() if v}, "n": len(resultados)})
        return resultados

    def obtener(self, doc_id: int, usuario: str) -> dict | None:
        doc = self.db.uno("SELECT id, doc_grupo, version, categoria, titulo, nombre_archivo, mime, tamano_bytes, "
                          "sha256, metadatos, estado, vence_en, creado_por, creado_en FROM documentos WHERE id=%s", (doc_id,))
        if doc:
            doc["versiones"] = self.db.todos(
                "SELECT id, version, creado_por, creado_en FROM documentos WHERE doc_grupo=%s ORDER BY version DESC",
                (doc["doc_grupo"],))
            self.auditar(usuario, "consultar", doc_id)
        return doc

    def abrir_archivo(self, doc_id: int, usuario: str):
        doc = self.db.uno("SELECT nombre_archivo, mime, objeto_clave FROM documentos WHERE id=%s", (doc_id,))
        if not doc:
            return None, None
        self.auditar(usuario, "descargar", doc_id)
        return doc, self.storage.abrir(doc["objeto_clave"])

    def archivar(self, doc_id: int, usuario: str) -> None:
        self.db.ejecutar("UPDATE documentos SET estado='archivado' WHERE id=%s", (doc_id,))
        self.buscador.actualizar(doc_id, {"estado": "archivado"})
        self.auditar(usuario, "archivar", doc_id)

    def aplicar_retencion(self, usuario: str = "sistema") -> int:
        filas = self.db.todos(
            "UPDATE documentos SET estado='archivado' WHERE estado='activo' AND vence_en < current_date RETURNING id")
        for f in filas:
            self.buscador.actualizar(f["id"], {"estado": "archivado"})
            self.auditar(usuario, "archivar_retencion", f["id"])
        return len(filas)

    def pedido_de_imagen(self, doc_id: int) -> dict | None:
        return self.db.uno("SELECT id, folio, estado FROM pedidos WHERE documento_imagen=%s ORDER BY id DESC LIMIT 1", (doc_id,))

    def listar_pedidos(self, limite: int = 20) -> list[dict]:
        return self.db.todos(
            """SELECT folio, remitente, estado, total_items, items_ok, items_revisar, items_sin_match,
                      ocr_conf_prom, creado_en, documento_imagen, documento_docx FROM pedidos ORDER BY id DESC LIMIT %s""", (limite,))

    def registrar_pedido(self, folio, remitente, id_imagen, id_docx, estado, items, conf_prom) -> int:
        cuenta = lambda e: sum(1 for i in items if i["estado"] == e)
        with self.db.cursor() as cur:
            cur.execute(
                """INSERT INTO pedidos (folio, remitente, documento_imagen, documento_docx, estado, total_items,
                       items_ok, items_revisar, items_sin_match, ocr_conf_prom)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                (folio, remitente, id_imagen, id_docx, estado, len(items), cuenta("OK"), cuenta("REVISAR"),
                 cuenta("SIN_COINCIDENCIA"), conf_prom))
            pedido_id = cur.fetchone()["id"]
            for n, i in enumerate(items, 1):
                cur.execute(
                    """INSERT INTO pedido_items (pedido_id, linea, texto_original, cantidad, unidad, clave_aspel,
                           descripcion, existencia, score, estado) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (pedido_id, n, i["texto_original"], i["cantidad"], i["unidad"], i["clave"], i["descripcion"],
                     i["existencia"], i["score"], i["estado"]))
        return pedido_id

    def obtener_pedido(self, folio: str) -> dict | None:
        p = self.db.uno("SELECT * FROM pedidos WHERE folio=%s", (folio,))
        if p:
            p["items"] = self.db.todos(
                """SELECT linea, texto_original, cantidad, unidad, clave_aspel, descripcion, existencia, score, estado
                   FROM pedido_items WHERE pedido_id=%s ORDER BY linea""", (p["id"],))
        return p