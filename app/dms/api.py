from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse

from app import config
from app.dms import taxonomy
from app.dms.permisos import NoAutenticado, SinPermiso, autorizar
from app.dms.service import DocumentService

app = FastAPI(title="Gestor Documental", version="1.0")
_svc: DocumentService | None = None


def servicio() -> DocumentService:
    global _svc
    if _svc is None:
        _svc = DocumentService()
    return _svc


def requiere(permiso: str):
    def dependencia(x_api_key: str = Header(default="")):
        try:
            return autorizar(x_api_key, permiso, config.api_keys())
        except NoAutenticado as exc:
            raise HTTPException(401, str(exc))
        except SinPermiso as exc:
            raise HTTPException(403, str(exc))
    return dependencia


@app.get("/")
def interfaz():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/salud")
def salud():
    return {"estado": "ok"}


@app.get("/categorias")
def categorias():
    return {k: {"nombre": v["nombre"], "metadatos_obligatorios": v["obligatorios"]} for k, v in taxonomy.CATEGORIAS.items()}


@app.post("/documentos")
def cargar(archivo: UploadFile = File(...), categoria: str = Form(...), titulo: str = Form(""),
           metadatos: str = Form("{}"), grupo: str = Form(""), usuario: str = Depends(requiere("cargar"))):
    try:
        meta = json.loads(metadatos or "{}")
    except json.JSONDecodeError:
        raise HTTPException(400, "metadatos debe ser JSON válido")
    with tempfile.TemporaryDirectory() as tmp:
        destino = Path(tmp) / Path(archivo.filename).name
        with open(destino, "wb") as f:
            shutil.copyfileobj(archivo.file, f)
        try:
            return servicio().ingest(destino, categoria, usuario, titulo or None, meta, grupo=grupo or None)
        except ValueError as exc:
            raise HTTPException(422, str(exc))


@app.get("/buscar")
def buscar(q: str = "", categoria: str | None = None, desde: str | None = None, hasta: str | None = None,
           usuario: str = Depends(requiere("buscar"))):
    return servicio().buscar(q, usuario, categoria=categoria, desde=desde, hasta=hasta)


@app.get("/documentos/{doc_id}")
def detalle(doc_id: int, usuario: str = Depends(requiere("buscar"))):
    doc = servicio().obtener(doc_id, usuario)
    if not doc:
        raise HTTPException(404, "Documento no encontrado")
    return doc


@app.get("/documentos/{doc_id}/descargar")
def descargar(doc_id: int, usuario: str = Depends(requiere("descargar"))):
    meta, respuesta = servicio().abrir_archivo(doc_id, usuario)
    if not meta:
        raise HTTPException(404, "Documento no encontrado")

    def flujo():
        try:
            yield from respuesta.stream(32 * 1024)
        finally:
            respuesta.close()
            respuesta.release_conn()

    return StreamingResponse(flujo(), media_type=meta["mime"] or "application/octet-stream",
                             headers={"Content-Disposition": 'attachment; filename="%s"' % meta["nombre_archivo"].replace('"', "")})


@app.post("/documentos/{doc_id}/archivar")
def archivar(doc_id: int, usuario: str = Depends(requiere("archivar"))):
    servicio().archivar(doc_id, usuario)
    return {"id": doc_id, "estado": "archivado"}


@app.get("/auditoria")
def auditoria(accion: str | None = None, documento_id: int | None = None, limite: int = 100,
              usuario: str = Depends(requiere("auditoria"))):
    return servicio().consultar_auditoria(accion, documento_id, min(max(limite, 1), 1000))


@app.get("/pedidos")
def pedidos(limite: int = 50, usuario: str = Depends(requiere("buscar"))):
    return servicio().listar_pedidos(min(max(limite, 1), 500))


@app.get("/pedidos/{folio}")
def pedido(folio: str, usuario: str = Depends(requiere("buscar"))):
    p = servicio().obtener_pedido(folio)
    if not p:
        raise HTTPException(404, "Pedido no encontrado")
    return p
